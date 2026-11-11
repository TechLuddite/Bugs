"""Pure fixtures for bugs-status and bugs-inbox in local mode: temporary runtime and home only."""
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import stat
import tempfile
import unittest
from unittest import mock

SRC = Path(__file__).parents[1] / 'src'


def load(name):
    loader = importlib.machinery.SourceFileLoader(name.replace('-', '_'), str(SRC / name))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


status = load('bugs-status')
inbox = load('bugs-inbox')


class Status(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.run = Path(self.temp.name)
        env = mock.patch.dict(os.environ, {'XDG_RUNTIME_DIR': str(self.run), 'BUGS_HOST': ''})
        env.start()
        self.addCleanup(env.stop)

    def read(self):
        return json.loads((self.run / 'bugs-agent-status.json').read_text())

    def test_working_status_is_written_private(self):
        status.main(['Task', 'Doing it'])
        state = self.read()
        self.assertEqual((state['task'], state['progress'], state['status']), ('Task', 'Doing it', 'working'))
        self.assertFalse(state['needs_user'])
        self.assertTrue(state['visible'])
        mode = stat.S_IMODE((self.run / 'bugs-agent-status.json').stat().st_mode)
        self.assertEqual(mode, 0o600)
        self.assertFalse((self.run / 'bugs-agent-status.json.new').exists())

    def test_question_with_choices(self):
        with mock.patch('builtins.print') as out:
            status.main(['Task', 'Need input', '--ask', 'Pick one', '--choice', 'A', '--choice', 'B'])
        state = self.read()
        self.assertEqual(state['status'], 'action')
        self.assertEqual(state['choices'], ['A', 'B'])
        self.assertRegex(state['question_id'], r'^[0-9a-f]{32}$')
        out.assert_called_once_with('Question posted:', state['question_id'])

    def test_rules_match_the_portal_tool(self):
        bad = [
            [],
            ['Task', 'x', '--choice', 'A'],
            ['Task', 'x', '--status', 'pause'],
            ['Task', 'x', '--ask', 'Q', '--status', 'working'],
            ['Task', 'x', '--ask', 'Q'] + ['--choice', 'c'] * 9,
            ['Task', 'x', '--ask', 'Q', '--choice', 'c' * 181],
        ]
        for argv in bad:
            with self.subTest(argv=argv), mock.patch('sys.stderr'), self.assertRaises(SystemExit):
                status.main(argv)
        self.assertFalse((self.run / 'bugs-agent-status.json').exists())

    def test_read_answer(self):
        with mock.patch('sys.stdout') as out:
            status.main(['--read-answer'])
        self.assertEqual(out.write.call_args[0][0].strip(), 'null')
        (self.run / 'bugs-agent-answer.json').write_text('{"answer": "A"}\n')
        with mock.patch('sys.stdout') as out:
            status.main(['--read-answer'])
        self.assertEqual(json.loads(out.write.call_args[0][0]), {'answer': 'A'})

    def test_host_uses_ssh_alias_without_shell_interpolation(self):
        with mock.patch.object(status.subprocess, 'run') as run:
            run.return_value.stdout = ''
            status.main(['Task $(touch bad)', 'x', '--host', 'portal'])
        cmd = run.call_args[0][0]
        self.assertEqual(cmd[:3], ['ssh', 'portal', 'python3'])
        self.assertNotIn('Task $(touch bad)', ' '.join(cmd))
        self.assertIn('Task $(touch bad)', run.call_args[1]['input'])


class Inbox(unittest.TestCase):
    def test_rejects_bad_id(self):
        with mock.patch('sys.stderr'), self.assertRaises(SystemExit):
            inbox.main(['../etc/passwd'])

    def test_local_and_ssh_commands(self):
        with mock.patch.object(inbox.subprocess, 'check_output', return_value='[]') as co, \
                mock.patch('builtins.print'), mock.patch.dict(os.environ, {'BUGS_HOST': ''}):
            inbox.main([])
            self.assertTrue(co.call_args[0][0][0].endswith('/.local/bin/bugs-report'))
            self.assertEqual(co.call_args[0][0][1:], ['list', '--connection', 'default'])
            inbox.main(['20260101T030000Z-aaaaaaaaaaa3', '--host', 'portal'])
            self.assertEqual(co.call_args[0][0], ['ssh', 'portal', '~/.local/bin/bugs-report read 20260101T030000Z-aaaaaaaaaaa3 --connection default'])


if __name__ == '__main__':
    unittest.main()
