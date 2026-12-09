"""Pure fixtures for install.py: temporary home, recorded commands, no shell or systemd."""
import importlib.util
import json
import os
import shutil
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).parents[1]
spec = importlib.util.spec_from_file_location('bugs_install', ROOT / 'install.py')
install = importlib.util.module_from_spec(spec)
spec.loader.exec_module(install)


class Fake:
    def __init__(self, heads=None):
        self.calls = []
        self.heads = list(heads or ['a' * 40])
        self.dirty = ''
        self.unloaded = False

    def __call__(self, cmd, check=True, text=True, capture_output=True):
        self.calls.append(cmd)
        out = ''
        if cmd[:1] == ['git']:
            if 'rev-parse' in cmd:
                out = self.heads[0] if len(self.heads) == 1 else self.heads.pop(0)
            elif 'status' in cmd:
                out = self.dirty
            elif 'reset' in cmd:
                self.heads = [cmd[-1]]
        elif cmd[:2] == ['systemctl', '--user'] and cmd[2] == 'is-active':
            out = 'active\n'
        elif cmd[:3] == ['omarchy-shell', 'bugs', 'status']:
            out = '' if self.unloaded else '{"visible": true}'
        elif cmd[:4] == ['omarchy-shell', 'shell', 'setPluginEnabled', install.PLUGIN_ID]:
            self.unloaded = cmd[4] == 'false'
        return subprocess.CompletedProcess(cmd, 0, out, '')

    def ran(self, *prefix):
        return [c for c in self.calls if c[:len(prefix)] == list(prefix)]


class Install(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)
        self.output = []
        self.as_plugin_checkout()

    def installer(self, fake):
        return install.Installer(home=self.home, run=fake, sleep=lambda _: None, out=self.output.append,
                                 root=self.checkout)

    @property
    def checkout(self):
        return self.home / '.config/omarchy/plugins' / install.PLUGIN_ID

    def as_plugin_checkout(self):
        self.checkout.mkdir(parents=True)
        for name in ('src', 'packaging'):
            shutil.copytree(ROOT / name, self.checkout / name, ignore=shutil.ignore_patterns('__pycache__'))
        shutil.copy2(ROOT / 'manifest.json', self.checkout)

    def test_overlay_refuses_outside_the_plugin_checkout(self):
        outside = install.Installer(home=self.home, run=Fake(), out=self.output.append, root=ROOT)
        with self.assertRaises(SystemExit):
            outside.overlay()

    def test_overlay_links_tools_installs_files_and_enables(self):
        bin_dir = self.home / '.local/bin'
        bin_dir.mkdir(parents=True)
        (bin_dir / 'bugs-report').write_text('old copy')
        fake = Fake()
        self.installer(fake).overlay()
        for name in install.OVERLAY_TOOLS:
            self.assertEqual(Path(os.readlink(bin_dir / name)), self.checkout / 'src' / name)
        moved = list((self.home / '.local/state/bugs-install/backup').glob('*/bugs-report'))
        self.assertEqual([p.read_text() for p in moved], ['old copy'])
        self.assertTrue((self.home / '.config/systemd/user/bugs-overlay.service').is_file())
        self.assertIn('Exec=bugs-open', (self.home / '.local/share/applications/bugs.desktop').read_text())
        icon = (self.home / '.local/share/icons/hicolor/scalable/apps/bugs-moth.svg').read_text()
        self.assertNotIn('currentColor', icon)
        self.assertTrue(fake.ran('omarchy-plugin-validate'))
        self.assertTrue(fake.ran('omarchy-plugin-enable', install.PLUGIN_ID))
        self.assertTrue(fake.ran('systemctl', '--user', 'enable', '--now', 'bugs-overlay.service'))
        self.assertEqual(self.installer(Fake()).record()['role'], 'overlay')
        self.installer(Fake()).overlay()  # idempotent: links already in place
        self.assertEqual(len(moved), 1)

    def test_update_records_previous_and_stages_a_fresh_copy(self):
        build = self.checkout / 'build'
        self.installer(Fake(heads=['a' * 40])).overlay()
        self.assertTrue((build / ('ui-' + 'a' * 12) / 'Bugs.qml').is_file())
        self.assertFalse((build / ('ui-' + 'a' * 12) / 'Service.qml').exists())
        fake = Fake(heads=['a' * 40, 'b' * 40, 'b' * 40])
        self.installer(fake).update()
        record = self.installer(Fake()).record()
        self.assertEqual((record['previous'], record['head']), ('a' * 40, 'b' * 40))
        self.assertEqual(json.loads((build / 'current.json').read_text()), dict(revision='b' * 12))
        self.assertTrue((build / ('ui-' + 'b' * 12) / 'Dashboard.qml').is_file())

    def test_update_without_changes_does_nothing_more(self):
        fake = Fake()
        self.installer(fake).update()
        self.assertFalse(fake.ran('omarchy-shell'))
        self.assertIn('up to date', self.output[-1])

    def test_recover_returns_to_previous_and_can_be_undone(self):
        self.installer(Fake()).save_record(dict(role='overlay', previous='a' * 40, head='b' * 40))
        fake = Fake(heads=['b' * 40])
        self.installer(fake).recover()
        self.assertIn(['git', '-C', str(self.checkout), 'reset', '--hard', 'a' * 40], fake.calls)
        record = self.installer(Fake()).record()
        self.assertEqual((record['head'], record['previous']), ('a' * 40, 'b' * 40))

    def test_recover_refuses_local_changes_or_missing_record(self):
        with self.assertRaises(SystemExit):
            self.installer(Fake()).recover()
        self.installer(Fake()).save_record(dict(previous='a' * 40))
        fake = Fake()
        fake.dirty = ' M src/ui/Dashboard.qml'
        with self.assertRaises(SystemExit):
            self.installer(fake).recover()
        self.assertFalse(fake.ran('git', '-C', str(self.checkout), 'reset'))

    def test_disable_keeps_data(self):
        data = self.home / '.local/state/bugs-reports/reports'
        data.mkdir(parents=True)
        fake = Fake()
        self.installer(fake).disable()
        self.assertTrue(fake.ran('omarchy-plugin-disable', install.PLUGIN_ID))
        self.assertTrue(data.is_dir())

    def test_agent_links_relay_and_waits_for_relay_config(self):
        fake = Fake()
        self.installer(fake).agent(host='odin2', connection='claude')
        self.assertEqual(Path(os.readlink(self.home / '.local/share/bugs-relay')), self.checkout / 'src/bridge')
        self.assertFalse(fake.ran('systemctl', '--user', 'enable', '--now', 'bugs-relay.service'))
        self.assertTrue(fake.ran('systemctl', '--user', 'enable', '--now', 'bugs-claude-presence.service'))
        self.assertTrue((self.home / '.config/systemd/user/bugs-claude-presence.service').is_file())
        self.assertTrue(fake.ran('systemctl', '--user', 'enable', '--now', 'bugs-agy-presence.service'))
        self.assertTrue((self.home / '.config/systemd/user/bugs-agy-presence.service').is_file())
        printed = json.loads(self.output[-1])
        self.assertIn('--connection claude --host odin2 --event watch', printed['hooks']['Stop'][0]['hooks'][1]['command'])
        (self.home / '.config/bugs-relay.json').write_text('{}')
        fake = Fake()
        self.installer(fake).agent()
        self.assertTrue(fake.ran('systemctl', '--user', 'enable', '--now', 'bugs-relay.service'))

    def test_agent_rejects_bad_connection_or_host(self):
        for kwargs in (dict(connection='Bad'), dict(host='-oProxyCommand=x')):
            with self.subTest(kwargs=kwargs), self.assertRaises(SystemExit):
                self.installer(Fake()).agent(**kwargs)

    def test_hook_merge_keeps_other_settings_and_replaces_old_bugs_hooks(self):
        path = self.home / 'settings.json'
        other = dict(type='command', command='notify-send done')
        old = dict(type='command', command='python3 /x/bugs_claude_hook.py --event stop')
        path.write_text(json.dumps(dict(model='x', hooks=dict(Stop=[dict(hooks=[other, old])],
                                                               PreToolUse=[dict(matcher='Bash', hooks=[other])]))))
        hooks = install.claude_hooks('/h/bugs_claude_hook.py', '', 'default')
        install.merge_hooks(path, hooks)
        install.merge_hooks(path, hooks)
        merged = json.loads(path.read_text())
        self.assertEqual(merged['model'], 'x')
        self.assertEqual(merged['hooks']['PreToolUse'], [dict(matcher='Bash', hooks=[other])])
        stop = [h['command'] for g in merged['hooks']['Stop'] for h in g['hooks']]
        self.assertEqual(stop.count('notify-send done'), 1)
        self.assertEqual(sum('bugs_claude_hook' in c for c in stop), 2)
        self.assertFalse(any('/x/' in c for c in stop))

    def test_agy_hook_merge_keeps_other_hooks_and_replaces_bugs_hook(self):
        path = self.home / 'hooks.json'
        path.write_text(json.dumps(dict(lint=dict(PostToolUse=[dict(matcher='run_command', hooks=[])]),
                                        bugs=dict(Stop=[dict(type='command', command='old')]))))
        hooks = install.agy_hooks('/h/bugs_agy_hook.py', 'odin2', 'agy')
        install.merge_agy_hooks(path, hooks)
        merged = json.loads(path.read_text())
        self.assertIn('lint', merged)
        self.assertEqual(sorted(merged['bugs'].keys()), ['PreInvocation', 'SessionStart', 'Stop'])
        self.assertIn('--connection agy --host odin2 --event pre-invocation',
                      merged['bugs']['PreInvocation'][0]['command'])

    def test_repository_root_is_a_valid_plugin(self):
        manifest = json.loads((ROOT / 'manifest.json').read_text())
        self.assertEqual(manifest['id'], install.PLUGIN_ID)
        self.assertTrue((ROOT / manifest['entryPoints']['service']).is_file())
        links = [p for p in ROOT.rglob('*') if p.is_symlink() and '.git' not in p.parts]
        self.assertEqual(links, [])


if __name__ == '__main__':
    unittest.main()
