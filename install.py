#!/usr/bin/env python3
"""Install, update, disable and recover Bugs.

The repository root is an Omarchy plugin. On the overlay machine it is added
with Omarchy's own command, which clones it to
~/.config/omarchy/plugins/io.github.techluddite.bugs and validates it:

    omarchy plugin add <git url> --yes
    ~/.config/omarchy/plugins/io.github.techluddite.bugs/install.py overlay

Roles and commands:

  overlay   Link the helpers into ~/.local/bin, install bugs-overlay.service,
            the launcher and the moth icon, enable the plugin and start the
            service. Run from the plugin checkout.
  agent     On a machine where an agent runs: link bugs-status and bugs-inbox,
            link the relay into ~/.local/share/bugs-relay and install
            bugs-relay.service (started only when ~/.config/bugs-relay.json
            exists), and start bugs-claude-presence.service, which keeps
            the heartbeat of open Claude Code sessions. With
            --claude-settings, merge the Claude Code hooks into that
            settings file. Runs from any checkout.
  update    omarchy plugin update, then copy the new overlay QML to
            build/ui-<commit>/, which the running plugin loads from. The shell
            keeps compiled QML per path, so a new path is what loads new code.
  recover   Return the checkout to the commit recorded before the last update
            and load it.
  disable   Stop the overlay service and disable the plugin. Data is kept.
  enable    Enable the plugin and start the overlay service again.
  status    Print what is installed.

Existing regular files in the way are moved to
~/.local/state/bugs-install/backup/<UTC time>/ before a link replaces them.
Messages, answers, settings and connections are never removed.
"""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parent
PLUGIN_ID = 'io.github.techluddite.bugs'
OVERLAY_TOOLS = ('bugs-report', 'bugs_connections.py', 'bugs-ui-state', 'bugs-overlay', 'bugs-open',
                 'bugs-status', 'bugs-inbox')
AGENT_TOOLS = ('bugs-status', 'bugs-inbox')
HOOK = 'bugs_claude_hook.py'
PRESENCE = 'bugs-claude-presence.service'
AGY_HOOK = 'bugs_agy_hook.py'
AGY_PRESENCE = 'bugs-agy-presence.service'
ID = re.compile(r'[a-z0-9][a-z0-9-]{0,31}')


class Installer:
    def __init__(self, home=None, run=subprocess.run, sleep=time.sleep, out=print, root=ROOT):
        self.root = Path(root)
        self.home = Path(home or Path.home())
        self.run_command = run
        self.sleep = sleep
        self.out = out
        self.stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')

    # Paths
    @property
    def plugin_dir(self):
        return self.home / '.config/omarchy/plugins' / PLUGIN_ID

    @property
    def state(self):
        return self.home / '.local/state/bugs-install'

    def record(self):
        path = self.state / 'install.json'
        return json.loads(path.read_text()) if path.exists() else {}

    def save_record(self, value):
        self.state.mkdir(parents=True, exist_ok=True, mode=0o700)
        temporary = self.state / 'install.json.new'
        temporary.write_text(json.dumps(value, indent=2) + '\n')
        temporary.replace(self.state / 'install.json')

    # Commands
    def run(self, *cmd, check=True):
        return self.run_command(list(cmd), check=check, text=True, capture_output=True)

    def git(self, *args):
        return self.run('git', '-C', str(self.root), *args).stdout.strip()

    def shell(self, *args):
        return self.run('omarchy-shell', *args, check=False)

    # Files
    def place_link(self, target, source):
        """Point target at source. A regular file in the way is moved aside first."""
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.is_symlink():
            if Path(os.readlink(target)) == source:
                return
            target.unlink()
        elif target.exists():
            backup = self.state / 'backup' / self.stamp
            backup.mkdir(parents=True, exist_ok=True, mode=0o700)
            shutil.move(str(target), str(backup / target.name))
            self.out('Moved %s to %s' % (target, backup))
        target.symlink_to(source)

    def place_file(self, target, data, mode=0o644):
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_name(target.name + '.bugs-new')
        temporary.write_text(data)
        temporary.chmod(mode)
        temporary.replace(target)

    def link_tools(self, names):
        for name in names:
            self.place_link(self.home / '.local/bin' / name, self.root / 'src' / name)

    # Roles
    def overlay(self):
        if self.root != self.plugin_dir.resolve():
            raise SystemExit('Run overlay from the plugin checkout %s. Add it first with: '
                             'omarchy plugin add <git url> --yes' % self.plugin_dir)
        self.run('omarchy-plugin-validate', str(self.root))
        self.link_tools(OVERLAY_TOOLS)
        units = self.home / '.config/systemd/user'
        self.place_file(units / 'bugs-overlay.service', (self.root / 'packaging/bugs-overlay.service').read_text())
        self.place_file(self.home / '.local/share/applications/bugs.desktop', (self.root / 'packaging/bugs.desktop').read_text())
        icon = (self.root / 'src/ui/moth.svg').read_text().replace('currentColor', '#9a9a9a')
        self.place_file(self.home / '.local/share/icons/hicolor/scalable/apps/bugs-moth.svg', icon)
        self.stage_ui()
        self.shell('shell', 'rescanPlugins')
        self.enable()
        self.save_record(dict(self.record(), role='overlay', head=self.git('rev-parse', 'HEAD'), installed_at=self.stamp))

    def agent(self, host='', connection='default', claude_settings=None, agy_hooks_path=None):
        if not ID.fullmatch(connection):
            raise SystemExit('Invalid connection id')
        if host.startswith('-'):
            raise SystemExit('Expected an SSH alias')
        self.link_tools(AGENT_TOOLS)
        self.place_link(self.home / '.local/share/bugs-relay', self.root / 'src/bridge')
        units = self.home / '.config/systemd/user'
        self.place_file(units / 'bugs-relay.service', (self.root / 'packaging/bugs-relay.service').read_text())
        self.place_file(units / PRESENCE, (self.root / 'packaging' / PRESENCE).read_text())
        self.place_file(units / AGY_PRESENCE, (self.root / 'packaging' / AGY_PRESENCE).read_text())
        self.run('systemctl', '--user', 'daemon-reload')
        # Idle unless a Claude Code or Antigravity session with Bugs hooks is running.
        self.run('systemctl', '--user', 'enable', '--now', PRESENCE)
        self.run('systemctl', '--user', 'restart', PRESENCE)
        self.run('systemctl', '--user', 'enable', '--now', AGY_PRESENCE)
        self.run('systemctl', '--user', 'restart', AGY_PRESENCE)
        if (self.home / '.config/bugs-relay.json').exists():
            self.run('systemctl', '--user', 'enable', '--now', 'bugs-relay.service')
            self.run('systemctl', '--user', 'restart', 'bugs-relay.service')
        else:
            self.out('Codex relay installed, not started: write ~/.config/bugs-relay.json '
                     '(see packaging/config.example.json), then rerun agent.')
        hooks = claude_hooks(self.home / '.local/share/bugs-relay' / HOOK, host, connection)
        if claude_settings:
            merge_hooks(Path(claude_settings), hooks)
            self.out('Claude Code hooks written to %s. Restart or resume the session to load them.' % claude_settings)
        elif not agy_hooks_path:
            self.out('Claude Code hooks, for a settings file or --claude-settings:')
            self.out(json.dumps(dict(hooks=hooks), indent=2))
        if agy_hooks_path:
            ahooks = agy_hooks(self.home / '.local/share/bugs-relay' / AGY_HOOK, host, connection)
            merge_agy_hooks(Path(agy_hooks_path), ahooks)
            self.out('Antigravity hooks written to %s.' % agy_hooks_path)
        self.save_record(dict(self.record(), agent=dict(host=host, connection=connection)))

    # Lifecycle
    def stage_ui(self):
        """Copy the overlay QML to build/ui-<commit>/ and point build/current.json at it.

        The shell keeps compiled QML per file path, so each version gets its
        own directory and src/ui/Service.qml loads whichever one is current.
        The newest two copies are kept.
        """
        revision = self.git('rev-parse', 'HEAD')[:12]
        build = self.root / 'build'
        build.mkdir(exist_ok=True)
        target = build / ('ui-' + revision)
        if not target.is_dir():
            temporary = build / ('.ui-%s.%d' % (revision, os.getpid()))
            shutil.rmtree(temporary, ignore_errors=True)
            temporary.mkdir()
            for source in (self.root / 'src/ui').iterdir():
                if source.suffix in ('.qml', '.svg') and source.name != 'Service.qml':
                    shutil.copy2(source, temporary / source.name)
            temporary.rename(target)
        self.place_file(build / 'current.json', json.dumps(dict(revision=revision)) + '\n')
        copies = sorted((p for p in build.glob('ui-*') if p.is_dir()), key=lambda p: p.stat().st_mtime)
        for old in copies[:-2]:
            if old != target:
                shutil.rmtree(old)
        return revision

    def enable(self):
        self.run('omarchy-plugin-enable', PLUGIN_ID)
        self.run('systemctl', '--user', 'daemon-reload')
        self.run('systemctl', '--user', 'enable', '--now', 'bugs-overlay.service')

    def disable(self):
        self.run('systemctl', '--user', 'disable', '--now', 'bugs-overlay.service', check=False)
        self.run('omarchy-plugin-disable', PLUGIN_ID)

    def update(self):
        before = self.git('rev-parse', 'HEAD')
        self.run('omarchy-plugin-update', PLUGIN_ID, '--yes')
        after = self.git('rev-parse', 'HEAD')
        if after == before:
            self.out('Bugs is up to date at %s.' % after[:12])
            return
        self.save_record(dict(self.record(), previous=before, head=after, updated_at=self.stamp))
        self.refresh()
        self.out('Updated Bugs %s -> %s. Recover with: install.py recover' % (before[:12], after[:12]))

    def recover(self):
        record = self.record()
        previous = record.get('previous')
        if not previous:
            raise SystemExit('No previous version is recorded.')
        if self.git('status', '--porcelain'):
            raise SystemExit('The plugin checkout has local changes; recover refuses to discard them.')
        current = self.git('rev-parse', 'HEAD')
        self.git('reset', '--hard', previous)
        self.save_record(dict(record, head=previous, previous=current, recovered_at=self.stamp))
        self.refresh()
        self.out('Recovered Bugs to %s. Undo with: install.py recover' % previous[:12])

    def refresh(self):
        """After the checkout changes: refresh installed files, then load the code."""
        role = self.record().get('role')
        if role == 'overlay':
            self.overlay()

    def status(self):
        record = self.record()
        self.out(json.dumps(dict(
            checkout=str(self.root), head=self.git('rev-parse', 'HEAD'), record=record,
            tools={name: os.readlink(p) if (p := self.home / '.local/bin' / name).is_symlink()
                   else ('file' if p.exists() else None) for name in OVERLAY_TOOLS},
            overlay=self.run('systemctl', '--user', 'is-active', 'bugs-overlay.service', check=False).stdout.strip(),
            relay=self.run('systemctl', '--user', 'is-active', 'bugs-relay.service', check=False).stdout.strip(),
            presence=self.run('systemctl', '--user', 'is-active', PRESENCE, check=False).stdout.strip(),
            agy_presence=self.run('systemctl', '--user', 'is-active', AGY_PRESENCE, check=False).stdout.strip(),
        ), indent=2))


def claude_hooks(script, host, connection):
    base = 'python3 %s --connection %s%s --event ' % (script, connection, ' --host ' + host if host else '')
    command = lambda event, **extra: dict(type='command', command=base + event, **extra)
    return {
        'SessionStart': [dict(hooks=[command('session-start', timeout=30)])],
        'UserPromptSubmit': [dict(hooks=[command('prompt', timeout=30)])],
        'Stop': [dict(hooks=[command('stop', timeout=60), command('watch', asyncRewake=True, timeout=3600)])],
    }


def merge_hooks(path, hooks):
    """Replace earlier Bugs hook entries and keep every other setting and hook."""
    settings = json.loads(path.read_text()) if path.exists() else {}
    current = settings.setdefault('hooks', {})
    for event, groups in hooks.items():
        kept = []
        for group in current.get(event, []):
            entries = [h for h in group.get('hooks', []) if HOOK not in h.get('command', '')]
            if entries:
                kept.append(dict(group, hooks=entries))
        current[event] = kept + groups
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.bugs-new')
    temporary.write_text(json.dumps(settings, indent=2) + '\n')
    if path.exists():
        temporary.chmod(path.stat().st_mode & 0o777)
    temporary.replace(path)


def agy_hooks(script, host, connection):
    base = 'python3 %s --connection %s%s --event ' % (script, connection, ' --host ' + host if host else '')
    command = lambda event, timeout: dict(type='command', command=base + event, timeout=timeout)
    return {
        'SessionStart': [command('session-start', 30)],
        'PreInvocation': [command('pre-invocation', 30)],
        'Stop': [command('stop', 60)],
    }


def merge_agy_hooks(path, hooks):
    """Replace the 'bugs' named hook in Antigravity hooks.json and keep every other hook."""
    config = json.loads(path.read_text()) if path.exists() else {}
    config['bugs'] = hooks
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.bugs-new')
    temporary.write_text(json.dumps(config, indent=2) + '\n')
    if path.exists():
        temporary.chmod(path.stat().st_mode & 0o777)
    temporary.replace(path)


def main(argv=None, installer=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest='command', required=True)
    for name in ('overlay', 'update', 'recover', 'disable', 'enable', 'status'):
        sub.add_parser(name)
    agent = sub.add_parser('agent')
    agent.add_argument('--host', default='', help='SSH alias of the overlay machine; empty for this machine')
    agent.add_argument('--connection', default='default')
    agent.add_argument('--claude-settings', help='Claude Code settings file to merge the hooks into')
    agent.add_argument('--agy-hooks', help='Antigravity hooks.json file to merge the bugs hook into')
    args = p.parse_args(argv)
    installer = installer or Installer()
    if args.command == 'agent':
        installer.agent(args.host, args.connection, args.claude_settings, args.agy_hooks)
    else:
        getattr(installer, args.command)()
    return 0


if __name__ == '__main__':
    sys.exit(main())
