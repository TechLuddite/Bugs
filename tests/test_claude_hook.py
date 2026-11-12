"""Pure fixtures for the Claude Code hook adapter in local mode.

Temporary home, config and runtime directories only. The relay snippet runs
against a temporary home whose bugs-report is this checkout's. No Claude Code
process is started.
"""
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).parents[1]
SRC = ROOT / 'src'
sys.path.insert(0, str(SRC))
sys.path.insert(0, str(SRC / 'bridge'))
import bugs_claude_hook as hook  # noqa: E402

loader = importlib.machinery.SourceFileLoader('bugs_report', str(SRC / 'bugs-report'))
spec = importlib.util.spec_from_loader(loader.name, loader)
report = importlib.util.module_from_spec(spec)
loader.exec_module(report)

TWO = [dict(id='default', name='Desktop Codex', color='#4a90d9', agent='codex'),
       dict(id='portal', name='Portal Claude', color='#d97a4a', agent='claude-code')]


class Hook(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        base = Path(self.temp.name)
        self.run_dir, self.home = base / 'run', base / 'home'
        self.run_dir.mkdir()
        (self.home / '.local/bin').mkdir(parents=True)
        (self.home / '.config/bugs').mkdir(parents=True)
        (self.home / '.config/bugs/connections.json').write_text(json.dumps(dict(version=1, connections=TWO)))
        for name in ('bugs-report', 'bugs_connections.py'):
            (self.home / '.local/bin' / name).symlink_to(SRC / name)
        self.env = dict(os.environ, HOME=str(self.home), XDG_RUNTIME_DIR=str(self.run_dir),
                        XDG_CONFIG_HOME=str(self.home / '.config'), BUGS_HOST='', BUGS_CONNECTION='')
        patch = mock.patch.dict(os.environ, self.env)
        patch.start()
        self.addCleanup(patch.stop)
        self.root = self.home / '.local/state/bugs-reports'
        self.own = self.root / 'connections/portal'

    def event(self, name, payload=None, *extra):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch('sys.stdout', out), mock.patch('sys.stderr', err):
            code = hook.main(['--event', name, '--connection', 'portal'] + list(extra),
                             stdin=io.StringIO(json.dumps(payload or {})))
        return code, out.getvalue(), err.getvalue()

    def submit(self, body, connection='portal'):
        return report.operate(self.root, 'submit', dict(body=body), connection=connection, connections=TWO)['id']

    def status(self):
        return json.loads((self.run_dir / 'bugs-agent-status-portal.json').read_text())

    def receipt(self, identity):
        return json.loads((self.root / 'reports' / identity / 'receipt.json').read_text())

    def test_messages_before_first_use_are_not_delivered(self):
        self.submit('old message')
        self.assertEqual(self.event('session-start')[:2], (0, ''))
        self.assertEqual(self.event('prompt')[1], '')

    def test_prompt_adds_context_once_and_records_receipt(self):
        self.event('session-start')
        identity = self.submit('please check the fan')
        self.submit('for the desktop', 'default')
        code, out, _ = self.event('prompt')
        self.assertEqual(code, 0)
        output = json.loads(out)['hookSpecificOutput']
        self.assertEqual(output['hookEventName'], 'UserPromptSubmit')
        self.assertIn('please check the fan', output['additionalContext'])
        self.assertNotIn('for the desktop', output['additionalContext'])
        self.assertIn(identity, output['additionalContext'])
        self.assertEqual(self.receipt(identity)['status'], 'delivered')
        self.assertEqual(self.status()['status'], 'working')
        self.assertEqual(self.event('prompt')[1], '')

    def test_stop_blocks_for_waiting_message_then_posts_reply_and_idles(self):
        self.event('session-start')
        self.submit('one more thing')
        decision = json.loads(self.event('stop', dict(last_assistant_message='first answer'))[1])
        self.assertEqual(decision['decision'], 'block')
        self.assertIn('one more thing', decision['reason'])
        self.assertEqual(self.status()['status'], 'working')
        code, out, _ = self.event('stop', dict(last_assistant_message='Fan checked, all fine.', stop_hook_active=True))
        self.assertEqual((code, out), (0, ''))
        self.assertEqual(self.status()['status'], 'idle')
        feed = json.loads((self.own / 'conversation.json').read_text())
        texts = '\n'.join(card['text'] for card in feed['messages'])
        self.assertIn('Fan checked, all fine.', texts)
        self.assertNotIn('first answer', texts)
        self.assertFalse((self.root / 'conversation.json').exists())

    def test_explicit_question_is_kept_and_its_answer_delivered_once(self):
        self.event('session-start')
        subprocess.run([sys.executable, str(SRC / 'bugs-status'), 'Task', 'Need input', '--ask', 'Which fan mode?',
                        '--choice', 'Quiet', '--choice', 'Max', '--connection', 'portal'],
                       env=self.env, check=True, capture_output=True)
        question = self.status()['question_id']
        self.event('stop', dict(last_assistant_message='Asked about the fan.'))
        self.assertEqual(self.status()['status'], 'action')
        subprocess.run([sys.executable, str(SRC / 'bugs-ui-state'), 'answer', question, '1', 'portal'],
                       env=self.env, check=True)
        context = json.loads(self.event('prompt')[1])['hookSpecificOutput']['additionalContext']
        self.assertIn('Which fan mode?', context)
        self.assertIn('Max', context)
        self.assertEqual(self.event('prompt')[1], '')

    def test_watch_wakes_with_message_text(self):
        self.event('session-start')
        identity = self.submit('wake up')
        code, out, err = self.event('watch', None, '--interval', '0', '--max-seconds', '5')
        self.assertEqual((code, out), (2, ''))
        self.assertIn('wake up', err)
        self.assertEqual(self.receipt(identity)['status'], 'delivered')
        self.assertEqual(self.event('stop', dict(last_assistant_message='done'))[1], '')

    def test_watch_heartbeats_until_time_runs_out(self):
        self.event('session-start')
        code, out, err = self.event('watch', None, '--interval', '0.01', '--max-seconds', '0.05')
        self.assertEqual((code, out, err), (0, '', ''))
        feed = json.loads((self.own / 'conversation.json').read_text())
        self.assertTrue(feed['connected'])
        self.assertLess(abs(feed['heartbeat'] - __import__('time').time()), 10)

    def test_newer_watcher_replaces_older(self):
        self.event('session-start')
        state = self.home / '.local/state/bugs-claude/portal.json'
        args = mock.Mock(host='', connection='portal', interval=0, max_seconds=60)
        store = hook.Store(state)
        self.addCleanup(store.lock.close)

        def replaced(_seconds):
            data = json.loads(state.read_text())
            data['watcher'] = 'newer'
            state.write_text(json.dumps(data))
        self.assertEqual(hook.watch(args, store, sleep=replaced), (0, '', ''))

    def fake_proc(self, processes):
        """processes: {pid: (comm, parent, start, cmdline)} as a fake /proc tree."""
        proc = Path(self.temp.name) / 'proc'
        for pid, (comm, parent, start, cmdline) in processes.items():
            d = proc / str(pid)
            d.mkdir(parents=True, exist_ok=True)
            (d / 'comm').write_text(comm + '\n')
            fields = ['S', str(parent)] + ['0'] * 17 + [str(start)] + ['0'] * 5
            (d / 'stat').write_text('%d (%s) %s\n' % (pid, comm, ' '.join(fields)))
            (d / 'cmdline').write_text(cmdline)
        return proc

    def test_session_is_the_nearest_claude_ancestor_and_reused_pids_do_not_count(self):
        proc = self.fake_proc({30: ('python3', 20, 9, ''), 20: ('sh', 10, 8, ''), 10: ('claude', 1, 7, 'claude')})
        session = hook.find_session(30, proc)
        self.assertEqual(session, dict(pid=10, start=7))
        self.assertTrue(hook.session_alive(session, proc))
        self.assertFalse(hook.session_alive(dict(pid=10, start=6), proc))
        self.assertFalse(hook.session_alive(dict(pid=11, start=7), proc))
        self.assertIsNone(hook.find_session(20, self.fake_proc({20: ('sh', 1, 1, '')})))

    def test_delivery_is_live_only_with_a_turn_or_a_running_watcher(self):
        proc = self.fake_proc({40: ('python3', 1, 5, 'python3\0bugs_claude_hook.py\0--event\0watch'),
                               41: ('python3', 1, 5, 'python3\0other.py')})
        self.assertEqual(hook.delivery(dict(task_status='active'), proc), 'live')
        self.assertEqual(hook.delivery(dict(task_status='idle', watcher='40-1'), proc), 'live')
        self.assertEqual(hook.delivery(dict(task_status='idle', watcher='41-1'), proc), 'next-turn')
        self.assertEqual(hook.delivery(dict(task_status='idle', watcher=None), proc), 'next-turn')

    def test_expired_watcher_reports_next_turn(self):
        self.event('session-start')
        self.event('watch', None, '--interval', '0.01', '--max-seconds', '0.03')
        feed = json.loads((self.own / 'conversation.json').read_text())
        self.assertEqual(feed['delivery'], 'next-turn')
        self.assertIsNone(json.loads((self.home / '.local/state/bugs-claude/portal.json').read_text())['watcher'])

    def test_presence_heartbeats_open_sessions_only_and_never_delivers(self):
        self.event('session-start')
        identity = self.submit('queued while idle')
        base = self.home / '.local/state/bugs-claude'
        state = base / 'portal.json'
        data = json.loads(state.read_text())
        data.update(session=dict(pid=10, start=7, host=''), task_status='idle', watcher=None)
        state.write_text(json.dumps(data))
        conversation = self.own / 'conversation.json'
        conversation.unlink()
        self.assertEqual(hook.presence_once(base, self.fake_proc({10: ('claude', 1, 8, 'claude')})), [])
        self.assertFalse(conversation.exists())
        self.assertEqual(hook.presence_once(base, self.fake_proc({10: ('claude', 1, 7, 'claude')})), ['portal'])
        feed = json.loads(conversation.read_text())
        self.assertLess(abs(feed['heartbeat'] - __import__('time').time()), 10)
        self.assertEqual(feed['delivery'], 'next-turn')
        self.assertNotIn(identity, json.loads(state.read_text())['delivery'])
        self.assertIn('queued while idle', json.loads(self.event('prompt')[1])['hookSpecificOutput']['additionalContext'])

    def test_failure_is_quiet_and_does_not_block(self):
        state = Path(self.temp.name) / 'state.json'
        state.symlink_to(Path(self.temp.name) / 'elsewhere.json')
        code, out, err = self.event('stop', dict(last_assistant_message='x'), '--state', str(state))
        self.assertEqual((code, out), (0, ''))
        self.assertIn('Bugs hook skipped', err)


if __name__ == '__main__':
    unittest.main()
