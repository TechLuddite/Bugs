import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

from attach_current import attach


class AttachmentTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root / 'config.json'
        self.config = dict(thread='old-thread', cwd=str(self.root), host='fixture',
                           state=str(self.root / 'state/delivery.json'), since=123)
        self.path.write_text(json.dumps(self.config))
        self.client = Mock()
        self.client.call.return_value = dict(thread=dict(id='current-thread', cwd=str(self.root), status=dict(type='active')))

    def test_only_verified_current_identity_changes_and_ledger_is_untouched(self):
        ledger = Path(self.config['state'])
        ledger.parent.mkdir()
        ledger.write_text('{"delivery":{"one":"uncertain"},"topic_context":[]}')
        original = ledger.read_bytes()
        result = attach(self.path, 'current-thread', self.root, self.client)
        self.assertEqual(json.loads(self.path.read_text()), dict(self.config, thread='current-thread'))
        self.assertEqual(json.loads(Path(result['backup']).read_text()), self.config)
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(Path(result['backup']).stat().st_mode & 0o777, 0o600)
        self.assertEqual(ledger.read_bytes(), original)
        self.client.call.assert_called_once_with('thread/read', dict(threadId='current-thread', includeTurns=False))

    def test_wrong_workspace_or_unloaded_identity_never_changes_config(self):
        before = self.path.read_bytes()
        for meta in [dict(id='current-thread', cwd='/other', status=dict(type='active')),
                     dict(id='wrong-thread', cwd=str(self.root), status=dict(type='active')),
                     dict(id='current-thread', cwd=str(self.root), status=dict(type='notLoaded'))]:
            self.client.call.return_value = dict(thread=meta)
            with self.assertRaises(ValueError):
                attach(self.path, 'current-thread', self.root, self.client)
            self.assertEqual(self.path.read_bytes(), before)
        with self.assertRaises(ValueError):
            attach(self.path, None, self.root, self.client)

    def test_repeated_attachment_does_not_rewrite_config(self):
        self.config['thread'] = 'current-thread'
        self.path.write_text(json.dumps(self.config))
        modified = self.path.stat().st_mtime_ns
        self.assertEqual(attach(self.path, 'current-thread', self.root, self.client), dict(changed=False))
        self.assertEqual(self.path.stat().st_mtime_ns, modified)
        self.assertFalse((self.root / 'state').exists())


if __name__ == '__main__':
    unittest.main()
