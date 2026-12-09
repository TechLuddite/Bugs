"""Pure fixtures for the Antigravity (agy) hook adapter in local mode.

Temporary home, config, transcript, and runtime directories only. No live agy
process is started or contacted.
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
import time
import unittest
from unittest import mock

ROOT = Path(__file__).parents[1]
SRC = ROOT / 'src'
sys.path.insert(0, str(SRC))
sys.path.insert(0, str(SRC / 'bridge'))
import bugs_agy_hook as agy  # noqa: E402

loader = importlib.machinery.SourceFileLoader('bugs_report', str(SRC / 'bugs-report'))
spec = importlib.util.spec_from_loader(loader.name, loader)
report = importlib.util.module_from_spec(spec)
loader.exec_module(report)

THREE = [
    dict(id='agy', name='Desktop Antigravity', color='#58a6ff', agent='antigravity'),
    dict(id='claude', name='Desktop Claude', color='#d97a4a', agent='claude-code'),
    dict(id='default', name='Desktop Codex', color='#4a90d9', agent='codex'),
]


class AgyHook(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        base = Path(self.temp.name)
        self.run_dir, self.home = base / 'run', base / 'home'
        self.run_dir.mkdir()
        (self.home / '.local/bin').mkdir(parents=True)
        (self.home / '.config/bugs').mkdir(parents=True)
        (self.home / '.config/bugs/connections.json').write_text(json.dumps(dict(version=1, connections=THREE)))
        for name in ('bugs-report', 'bugs_connections.py'):
            (self.home / '.local/bin' / name).symlink_to(SRC / name)
        self.env = dict(os.environ, HOME=str(self.home), XDG_RUNTIME_DIR=str(self.run_dir),
                        XDG_CONFIG_HOME=str(self.home / '.config'), BUGS_HOST='', BUGS_CONNECTION='')
        patch = mock.patch.dict(os.environ, self.env)
        patch.start()
        self.addCleanup(patch.stop)
        self.root = self.home / '.local/state/bugs-reports'
        self.own = self.root / 'connections/agy'
        self.transcript = base / 'transcript.jsonl'
        self.transcript.write_text('')

    def append_transcript(self, *records):
        with self.transcript.open('a') as out:
            for rec in records:
                out.write(json.dumps(rec) + '\n')

    def event(self, name, payload=None, *extra):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch('sys.stdout', out), mock.patch('sys.stderr', err):
            code = agy.main(['--event', name, '--connection', 'agy'] + list(extra),
                            stdin=io.StringIO(json.dumps(payload or {})))
        return code, out.getvalue(), err.getvalue()

    def submit(self, body, connection='agy'):
        return report.operate(self.root, 'submit', dict(body=body), connection=connection, connections=THREE)['id']

    def status(self):
        return json.loads((self.run_dir / 'bugs-agent-status-agy.json').read_text())

    def receipt(self, identity):
        return json.loads((self.root / 'reports' / identity / 'receipt.json').read_text())

    def fake_proc(self, processes):
        proc = Path(self.temp.name) / 'proc'
        for pid, (comm, parent, start, cmdline) in processes.items():
            d = proc / str(pid)
            d.mkdir(parents=True, exist_ok=True)
            (d / 'comm').write_text(comm + '\n')
            fields = ['S', str(parent)] + ['0'] * 17 + [str(start)] + ['0'] * 5
            (d / 'stat').write_text('%d (%s) %s\n' % (pid, comm, ' '.join(fields)))
            (d / 'cmdline').write_text(cmdline)
        return proc

    def test_messages_before_first_use_are_not_delivered(self):
        self.submit('old message')
        code, out, _ = self.event('session-start', dict(conversationId='conv-1', transcriptPath=str(self.transcript)))
        self.assertEqual((code, json.loads(out)), (0, {}))
        code, out, _ = self.event('pre-invocation', dict(conversationId='conv-1', transcriptPath=str(self.transcript)))
        self.assertEqual((code, json.loads(out)), (0, {}))

    def test_pre_invocation_injects_waiting_message_once_and_records_receipt(self):
        self.event('session-start', dict(conversationId='conv-1', transcriptPath=str(self.transcript)))
        identity = self.submit('check steam update')
        self.submit('for codex', 'default')
        code, out, _ = self.event('pre-invocation', dict(conversationId='conv-1', transcriptPath=str(self.transcript)))
        self.assertEqual(code, 0)
        steps = json.loads(out)['injectSteps']
        msg = steps[0]['systemMessage']['systemMessage']
        self.assertIn('check steam update', msg)
        self.assertNotIn('for codex', msg)
        self.assertIn(identity, msg)
        self.assertEqual(self.receipt(identity)['status'], 'delivered')
        self.assertEqual(self.status()['status'], 'working')
        self.assertEqual(json.loads(self.event('pre-invocation')[1]), {})

    def test_stop_continues_for_waiting_message_then_posts_visible_reply_only(self):
        self.event('session-start', dict(conversationId='conv-1', transcriptPath=str(self.transcript)))
        self.submit('also check friends height')
        code, out, _ = self.event('stop', dict(conversationId='conv-1', transcriptPath=str(self.transcript)))
        self.assertEqual(code, 0)
        decision = json.loads(out)
        self.assertEqual(decision['decision'], 'continue')
        self.assertIn('also check friends height', decision['reason'])
        self.assertEqual(self.status()['status'], 'working')

        self.append_transcript(
            dict(type='PLANNER_RESPONSE', thinking='private internal reasoning',
                 tool_calls=[dict(name='run_command', args={})]),
            dict(type='GENERIC', content='raw tool output must stay out'),
            dict(type='PLANNER_RESPONSE', thinking='more secret thoughts',
                 content='Steam Friends height capped at 619px.',
                 created_at='2026-12-09T08:10:00Z'),
        )
        code, out, _ = self.event('stop', dict(conversationId='conv-1', transcriptPath=str(self.transcript)))
        self.assertEqual((code, json.loads(out)), (0, {}))
        self.assertEqual(self.status()['status'], 'idle')
        feed = json.loads((self.own / 'conversation.json').read_text())
        texts = '\n'.join(card['text'] for card in feed['messages'])
        self.assertIn('Steam Friends height capped at 619px.', texts)
        self.assertNotIn('private internal reasoning', texts)
        self.assertNotIn('raw tool output must stay out', texts)
        self.assertEqual(feed['delivery'], 'next-turn')
        self.assertFalse((self.root / 'conversation.json').exists())

    def test_explicit_question_is_kept_and_answer_delivered_once(self):
        self.event('session-start', dict(conversationId='conv-1', transcriptPath=str(self.transcript)))
        subprocess.run([sys.executable, str(SRC / 'bugs-status'), 'Task', 'Need input', '--ask', 'Apply O3?',
                        '--choice', 'Yes', '--choice', 'No', '--connection', 'agy'],
                       env=self.env, check=True, capture_output=True)
        question = self.status()['question_id']
        self.event('stop', dict(conversationId='conv-1', transcriptPath=str(self.transcript)))
        self.assertEqual(self.status()['status'], 'action')
        subprocess.run([sys.executable, str(SRC / 'bugs-ui-state'), 'answer', question, '0', 'agy'],
                       env=self.env, check=True)
        out = json.loads(self.event('pre-invocation')[1])
        msg = out['injectSteps'][0]['systemMessage']['systemMessage']
        self.assertIn('Apply O3?', msg)
        self.assertIn('Yes', msg)
        self.assertEqual(json.loads(self.event('pre-invocation')[1]), {})

    def test_attach_and_presence_tail_transcript_without_delivering(self):
        self.append_transcript(
            dict(type='USER_INPUT', content='hello'),
            dict(type='PLANNER_RESPONSE', content='Initial reply from agy.',
                 created_at='2026-12-09T08:11:00Z'),
        )
        proc = self.fake_proc({55: ('agy', 1, 777, 'agy')})
        base = self.home / '.local/state/bugs-agy'
        state_path = base / 'agy.json'
        store = agy.claude_hook.Store(state_path)
        self.addCleanup(store.lock.close)
        args = mock.Mock(host='', connection='agy', conversation_id='7842eb10-76a7-455a-bb06-7db3693514f6',
                         transcript=self.transcript, pid=55)
        code, out, _ = agy.attach(args, store, proc=proc)
        self.assertEqual(code, 0)
        summary = json.loads(out)
        self.assertTrue(summary['ok'])
        self.assertEqual(summary['pid'], 55)
        self.assertEqual(summary['task_status'], 'idle')
        feed = json.loads((self.own / 'conversation.json').read_text())
        self.assertIn('Initial reply from agy.', '\n'.join(c['text'] for c in feed['messages']))

        # Submit a message while idle; presence must heartbeat and tail replies, never claim the report.
        identity = self.submit('queued while idle')
        self.append_transcript(
            dict(type='USER_INPUT', content='next'),
            dict(type='PLANNER_RESPONSE', tool_calls=[dict(name='read_file', args={})]),
        )
        self.assertEqual(agy.presence_once(base, proc=proc), ['agy'])
        self.assertEqual(self.status()['status'], 'working')
        feed = json.loads((self.own / 'conversation.json').read_text())
        self.assertEqual(feed['delivery'], 'live')
        self.assertNotIn(identity, json.loads(state_path.read_text())['delivery'])

        # New visible reply transitions back to idle and appears on feed.
        self.append_transcript(
            dict(type='PLANNER_RESPONSE', content='Second live reply.',
                 created_at='2026-12-09T08:12:00Z'),
        )
        self.assertEqual(agy.presence_once(base, proc=proc), ['agy'])
        self.assertEqual(self.status()['status'], 'idle')
        feed = json.loads((self.own / 'conversation.json').read_text())
        self.assertIn('Second live reply.', '\n'.join(c['text'] for c in feed['messages']))
        self.assertEqual(feed['delivery'], 'next-turn')
        self.assertLess(abs(feed['heartbeat'] - time.time()), 10)

        # Reused PID with a different start time is ignored.
        reused = self.fake_proc({55: ('agy', 1, 888, 'agy')})
        self.assertEqual(agy.presence_once(base, proc=reused), [])

    def test_find_session_walks_ancestors_for_agy(self):
        proc = self.fake_proc({30: ('python3', 20, 9, ''), 20: ('sh', 10, 8, ''), 10: ('agy', 1, 7, 'agy')})
        self.assertEqual(agy.find_session(30, proc), dict(pid=10, start=7))
        self.assertEqual(agy.find_session(proc=proc, explicit_pid=10), dict(pid=10, start=7))
        self.assertIsNone(agy.find_session(proc=proc, explicit_pid=20))

    def test_failure_is_quiet_and_emits_empty_json(self):
        state = Path(self.temp.name) / 'state.json'
        state.symlink_to(Path(self.temp.name) / 'elsewhere.json')
        code, out, err = self.event('stop', {}, '--state', str(state))
        self.assertEqual((code, json.loads(out)), (0, {}))
        self.assertIn('Bugs agy hook skipped', err)


if __name__ == '__main__':
    unittest.main()
