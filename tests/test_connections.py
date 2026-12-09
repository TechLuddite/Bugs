"""Pure fixtures for connection configuration and per-connection isolation.

Temporary home, config and runtime directories only. The relay's overlay-side
snippet runs against a temporary home whose bugs-report is this checkout's.
"""
import importlib.machinery
import importlib.util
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
import bugs_connections as conn  # noqa: E402
import bugs_bridge  # noqa: E402


def load(name):
    loader = importlib.machinery.SourceFileLoader(name.replace('-', '_'), str(SRC / name))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


report = load('bugs-report')
status = load('bugs-status')

TWO = [dict(id='default', name='Desktop Codex', color='#4a90d9', agent='codex'),
       dict(id='portal', name='Portal Claude', color='#d97a4a', agent='claude-code')]


class Config(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'connections.json'

    def write(self, value):
        self.path.write_text(json.dumps(value))

    def test_missing_file_gives_one_default(self):
        self.assertEqual(conn.load(self.path), [conn.FALLBACK])

    def test_valid_config_is_normalized(self):
        self.write(dict(version=1, connections=[dict(id='portal', name=' Portal ', color='#D97A4A')]))
        self.assertEqual(conn.load(self.path), [dict(id='portal', name='Portal', color='#d97a4a', agent='other')])

    def test_antigravity_agent_and_alphabetical_three_harness_config(self):
        three = [
            dict(id='agy', name='Desktop Antigravity', color='#58a6ff', agent='antigravity'),
            dict(id='claude', name='Desktop Claude', color='#d97a4a', agent='claude-code'),
            dict(id='default', name='Desktop Codex', color='#4a90d9', agent='codex'),
        ]
        self.write(dict(version=1, connections=three))
        self.assertEqual(conn.load(self.path), three)

    def test_rejects_bad_configs(self):
        good = dict(id='a', name='A')
        bad = [
            dict(connections=[good]),
            dict(version=1, connections=[]),
            dict(version=1, connections=[good] * 2),
            dict(version=1, connections=[dict(id='Bad', name='A')]),
            dict(version=1, connections=[dict(id='a', name='')]),
            dict(version=1, connections=[dict(id='a', name='A', color='blue')]),
            dict(version=1, connections=[dict(id='a', name='A', agent='gpt')]),
            dict(version=1, connections=[dict(id='c%d' % i, name='A') for i in range(9)]),
        ]
        for value in bad:
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.write(value)
                conn.load(self.path)

    def test_symlinked_config_is_refused(self):
        target = Path(self.temp.name) / 'real.json'
        target.write_text(json.dumps(dict(version=1, connections=[dict(id='a', name='A')])))
        self.path.symlink_to(target)
        with self.assertRaises(ValueError):
            conn.load(self.path)

    def test_naming_rule(self):
        self.assertEqual(conn.status_name('default'), 'bugs-agent-status.json')
        self.assertEqual(conn.status_name('portal'), 'bugs-agent-status-portal.json')
        self.assertEqual(conn.answer_name('portal'), 'bugs-agent-answer-portal.json')
        self.assertEqual(conn.state_root('/r', 'default'), Path('/r'))
        self.assertEqual(conn.state_root('/r', 'portal'), Path('/r/connections/portal'))


class Isolation(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / 'reports'

    def op(self, action, value=None, connection='default'):
        return report.operate(self.root, action, value, connection=connection, connections=TWO)

    def test_reports_and_feeds_stay_with_their_connection(self):
        a = self.op('submit', dict(body='to desktop'))['id']
        b = self.op('submit', dict(body='to portal'), 'portal')['id']
        self.assertEqual([r['id'] for r in self.op('inbox')['reports']], [a])
        self.assertEqual([r['id'] for r in self.op('inbox', connection='portal')['reports']], [b])
        self.assertEqual([r['id'] for r in self.op('list', connection='portal')['reports']], [b])
        stored = json.loads((self.root / 'reports' / b / 'report.json').read_text())
        self.assertEqual(stored['connection'], 'portal')
        with self.assertRaises(ValueError):
            self.op('receipt', dict(id=b, status='delivered'))
        self.op('receipt', dict(id=b, status='delivered'), 'portal')
        self.op('bridge', dict(heartbeat=1, messages=[dict(text='desktop')]))
        self.op('bridge', dict(heartbeat=2, messages=[dict(text='portal')]), 'portal')
        self.assertEqual(json.loads((self.root / 'conversation.json').read_text())['heartbeat'], 1)
        self.assertEqual(json.loads((self.root / 'connections/portal/conversation.json').read_text())['heartbeat'], 2)
        self.op('ack', dict(ids=['x1']), 'portal')
        self.assertEqual(self.op('inbox')['acknowledged'], [])
        self.assertEqual(self.op('inbox', connection='portal')['acknowledged'], ['x1'])

    def test_reports_without_a_connection_belong_to_default(self):
        identity = self.op('submit', dict(body='old'))['id']
        path = self.root / 'reports' / identity / 'report.json'
        item = json.loads(path.read_text())
        del item['connection']
        path.write_text(json.dumps(item))
        self.assertEqual([r['id'] for r in self.op('inbox')['reports']], [identity])
        self.assertEqual(self.op('inbox', connection='portal')['reports'], [])

    def test_unknown_or_invalid_connection_is_refused(self):
        for bad in ('laptop', '../x', 'Default'):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.op('inbox', connection=bad)
        self.assertEqual(self.op('connections')['connections'], TWO)


class Runtime(unittest.TestCase):
    """bugs-status, bugs-ui-state and the relay snippet agree on file names."""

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

    def test_status_answer_roundtrip_per_connection(self):
        with mock.patch('builtins.print'):
            status.main(['Task', 'x', '--ask', 'Pick', '--choice', 'A', '--choice', 'B', '--connection', 'portal'])
        state = json.loads((self.run_dir / conn.status_name('portal')).read_text())
        self.assertFalse((self.run_dir / conn.status_name('default')).exists())
        subprocess.run([sys.executable, str(SRC / 'bugs-ui-state'), 'answer', state['question_id'], '1', 'portal'],
                       env=self.env, check=True)
        answer = json.loads((self.run_dir / conn.answer_name('portal')).read_text())
        self.assertEqual(answer['value'], 'B')
        with mock.patch('sys.stdout') as out:
            status.main(['--read-answer', '--connection', 'portal'])
        self.assertEqual(json.loads(out.write.call_args[0][0])['value'], 'B')

    def test_relay_snippet_pulls_and_pushes_one_connection(self):
        def snippet(request):
            result = subprocess.run([sys.executable, '-c', bugs_bridge.REMOTE], input=json.dumps(request),
                                    env=self.env, capture_output=True, text=True, check=True)
            return json.loads(result.stdout)
        root = self.home / '.local/state/bugs-reports'
        report.operate(root, 'submit', dict(body='for portal'), connection='portal', connections=TWO)
        self.assertEqual(snippet(dict(op='pull', connection='default'))['inbox']['reports'], [])
        pulled = snippet(dict(op='pull', connection='portal'))
        self.assertEqual(len(pulled['inbox']['reports']), 1)
        snippet(dict(op='push', connection='portal', receipts=[], status=dict(task='t'),
                     conversation=dict(heartbeat=5, messages=[])))
        self.assertEqual(json.loads((self.run_dir / conn.status_name('portal')).read_text()), dict(task='t'))
        self.assertFalse((self.run_dir / conn.status_name('default')).exists())
        self.assertTrue((root / 'connections/portal/conversation.json').exists())
        self.assertFalse((root / 'conversation.json').exists())


if __name__ == '__main__':
    unittest.main()
