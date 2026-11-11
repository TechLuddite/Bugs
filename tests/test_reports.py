"""Pure storage fixtures: no compositor, capture process, input or audio devices."""
import importlib.machinery
import importlib.util
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import Mock

loader = importlib.machinery.SourceFileLoader('bugs_report', str(Path(__file__).parents[1] / 'src' / 'bugs-report'))
spec = importlib.util.spec_from_loader(loader.name, loader)
report = importlib.util.module_from_spec(spec)
loader.exec_module(report)


class Reports(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / 'reports'

    def test_text_roundtrip_and_no_capture(self):
        text = 'Dictated words\nUnicode: 日本語\n`touch bad` $(touch worse)'
        report.operate(self.root, 'save', dict(body=text, kind='feature'))
        self.assertEqual(report.operate(self.root, 'load')['draft']['body'], text)
        capture = Mock()
        saved = report.operate(self.root, 'submit', dict(body=text, kind='feature'), capture)
        capture.assert_not_called()
        path = self.root / 'reports' / saved['id'] / 'report.json'
        self.assertEqual(json.loads(path.read_text())['body'], text)
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(path.parent.stat().st_mode & 0o777, 0o700)
        self.assertEqual(report.operate(self.root, 'load')['draft']['body'], '')

    def test_screen_is_attached_only_on_explicit_request(self):
        def capture(path): path.write_bytes(b'fixture-image')
        saved = report.operate(self.root, 'submit', dict(body='Screen problem', screen=True), capture)
        path = self.root / 'reports' / saved['id']
        self.assertEqual((path / 'screen.png').stat().st_mode & 0o777, 0o600)
        self.assertEqual(json.loads((path / 'report.json').read_text())['screen'], 'screen.png')

    def test_capture_failure_preserves_draft_and_does_not_submit_partial_report(self):
        value = dict(body='Keep these words', kind='issue', screen=True)
        report.operate(self.root, 'save', value)
        with self.assertRaises(OSError):
            report.operate(self.root, 'submit', value, Mock(side_effect=OSError('fixture')))
        self.assertEqual(report.operate(self.root, 'load')['draft']['body'], value['body'])
        self.assertEqual(report.operate(self.root, 'list')['reports'], [])
        self.assertEqual(list((self.root / 'reports').iterdir()), [])

    def test_empty_invalid_and_oversized_reports_rejected(self):
        for value in [dict(body=' '), dict(body=12), dict(body='x', kind='shell'),
                      dict(body='日' * 11000), dict(body='x', screen='yes')]:
            with self.subTest(value_type=type(value.get('body')).__name__):
                with self.assertRaises(ValueError): report.operate(self.root, 'submit', value)

    def test_load_and_list_never_capture(self):
        self.assertEqual(report.operate(self.root, 'load')['draft']['body'], '')
        self.assertEqual(report.operate(self.root, 'list')['reports'], [])

    def test_submitted_prompt_has_linked_reply_and_draft_stays_private(self):
        saved = report.operate(self.root, 'submit', dict(kind='prompt', body='Check the buttons'))
        report.operate(self.root, 'save', dict(body='Unsent draft', kind='prompt'))
        report.operate(self.root, 'receipt', dict(id=saved['id'], status='reviewed', reply='Preparing a fix'))
        inbox = report.operate(self.root, 'inbox')['reports']
        self.assertEqual(inbox[0]['receipt']['reply'], 'Preparing a fix')
        self.assertNotIn('Unsent draft', json.dumps(inbox))

    def test_receipt_cannot_address_paths_or_missing_messages(self):
        for identity in ['../../draft', '20261020T000000Z-0123456789ab']:
            with self.assertRaises(ValueError):
                report.operate(self.root, 'receipt', dict(id=identity, status='reviewed', reply='Reply'))

    def test_oversized_bridge_summary_is_rejected(self):
        for messages in [[dict(text='x'*1201)], [dict(text='x')]*13]:
            with self.assertRaises(ValueError):
                report.operate(self.root, 'bridge', dict(messages=messages))

    def test_topic_response_queues_exact_choice_once_and_preserves_draft(self):
        report.operate(self.root,'save',dict(body='Unsent draft',kind='feature'))
        report.operate(self.root,'bridge',dict(heartbeat=time.time(),messages=[dict(id='topic-a',question_id='question-a',label='Cooling',text='Keep Auto fan?',choices=['Yes','No'])]))
        result=report.operate(self.root,'respond',dict(question_id='question-a',choice='Yes'))
        self.assertTrue(result['ok'])
        inbox=report.operate(self.root,'inbox')
        self.assertEqual(len(inbox['reports']),1)
        self.assertEqual(inbox['reports'][0]['reply_to_topic'],'Cooling')
        self.assertTrue(inbox['reports'][0]['body'].endswith('Selected: Yes'))
        self.assertEqual(report.operate(self.root,'load')['draft']['body'],'Unsent draft')
        self.assertEqual(inbox['answered'],['question-a'])
        with self.assertRaises(ValueError):report.operate(self.root,'respond',dict(question_id='question-a',choice='No'))

    def test_topic_response_rejects_stale_missing_or_changed_options(self):
        for heartbeat,question,choice in [(time.time()-30,'q','Yes'),(time.time(),'gone','Yes'),(time.time(),'q','Proceed')]:
            report.operate(self.root,'bridge',dict(heartbeat=heartbeat,messages=[dict(id='topic',question_id='q',text='Confirm?',choices=['Yes','No'])]))
            with self.assertRaises(ValueError):report.operate(self.root,'respond',dict(question_id=question,choice=choice))
        self.assertEqual(report.operate(self.root,'list')['reports'],[])

    def test_topic_ack_is_atomic_and_does_not_ack_future_updates(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            result=report.operate(root,'ack',dict(ids=['reply_one','reply_two']))
            self.assertTrue(result['ok'])
            self.assertEqual(set(report.operate(root,'inbox')['acknowledged']),{'reply_one','reply_two'})
            with self.assertRaises(ValueError):
                report.operate(root,'ack',dict(ids=['reply_three','../invalid']))
            self.assertNotIn('reply_three',report.operate(root,'inbox')['acknowledged'])

    def test_ack_dismisses_feed_item_without_deleting_submitted_message(self):
        saved = report.operate(self.root, 'submit', dict(kind='prompt', body='Keep the report'))
        identity = saved['id'] + '_revision'
        report.operate(self.root, 'ack', dict(id=identity))
        inbox = report.operate(self.root, 'inbox')
        self.assertIn(identity, inbox['acknowledged'])
        self.assertEqual(inbox['reports'][0]['body'], 'Keep the report')
        with self.assertRaises(ValueError):
            report.operate(self.root, 'ack', dict(id='../../draft.json'))


if __name__ == '__main__': unittest.main()
