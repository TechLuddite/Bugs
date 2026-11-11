import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import bugs_bridge as bridge

FIXTURE_TOPICS = Path(__file__).parent / 'fixtures' / 'topics.json'


def setUpModule():
    patcher = patch.dict('os.environ', BUGS_TOPICS=str(FIXTURE_TOPICS))
    patcher.start()
    unittest.addModuleCleanup(patcher.stop)


class TopicRuleTests(unittest.TestCase):
    def test_without_rules_messages_keep_their_own_subject(self):
        with tempfile.TemporaryDirectory() as temporary, patch.dict('os.environ', BUGS_TOPICS=str(Path(temporary) / 'none.json')):
            self.assertIsNone(bridge.topic_for_text('Firefox HTTPS checks pass'))
            self.assertEqual(bridge.report_topic(dict(id='a', body='Fan is loud')), 'Fan is loud')
            self.assertEqual(bridge.canonical_topic('cooling'), 'cooling')

    def test_invalid_rules_are_ignored_and_changes_reload(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / 'topics.json'
            path.write_text('{"topics": [{"label": "Broken", "pattern": "("}]}')
            with patch.dict('os.environ', BUGS_TOPICS=str(path)), patch('sys.stderr'):
                self.assertEqual(bridge.load_topics(), [])
                path.write_text(json.dumps(dict(version=1, topics=[dict(label='Fans', pattern=r'\bfan\b')])))
                os.utime(path, ns=(1, 1))
                self.assertEqual(bridge.topic_for_text('the fan spins'), 'Fans')

    def test_example_rules_load(self):
        example = Path(__file__).parents[1] / 'packaging' / 'topics.example.json'
        self.assertEqual(len(bridge.load_topics(example)), 3)


class BridgeTests(unittest.TestCase):
    def test_only_agent_commentary_and_final_are_shared(self):
        items = [dict(item=dict(type='reasoning', text='private')),
                 dict(item=dict(type='commandExecution', text='private')),
                 dict(item=dict(type='agentMessage', id='2', phase='final_answer', text='Ready')),
                 dict(item=dict(type='agentMessage', id='1', phase='commentary', text='Working'))]
        self.assertEqual([m['text'] for m in bridge.agent_messages(items)], ['Working', 'Ready'])

    def test_agent_text_is_bounded(self):
        result = bridge.agent_messages([dict(item=dict(type='agentMessage', id='a',
                                           phase='commentary', text='a' * 5000))])
        self.assertEqual(len(result[0]['text']), 1200)

    def test_topics_condense_newest_first_and_ack_current_revisions_only(self):
        messages=[dict(id='old',topic='Power and cooling',text='Auto fan prepared',time=1),
                  dict(id='other',topic='Joystick lights',text='Buttons prepared',time=2),
                  dict(id='new',topic='Power and cooling',text='Saver installed',time=3)]
        cards=bridge.topic_cards(messages,set())
        self.assertEqual([c['label'] for c in cards],['Power and cooling','Joystick lights'])
        self.assertEqual(cards[0]['ack_ids'],['new','old'])
        self.assertTrue(cards[0]['text'].startswith('Saver installed'))
        ack=set(cards[0]['ack_ids'])
        self.assertEqual([c['label'] for c in bridge.topic_cards(messages,ack)],['Joystick lights'])
        messages.append(dict(id='later',topic='Power and cooling',text='Resume verified',time=4))
        self.assertEqual(bridge.topic_cards(messages,ack)[0]['ack_ids'],['later'])

    def test_related_feed_requests_share_topic_and_unknown_subjects_remain_separate(self):
        report=lambda body,identity='a':dict(body=body,id=identity)
        self.assertEqual(bridge.report_topic(report('add ACK in the feed')),
                         bridge.report_topic(report('group messages by topic')))
        self.assertNotEqual(bridge.report_topic(report('Unknown one','a')),
                            bridge.report_topic(report('Unknown two','b')))
        self.assertEqual(bridge.report_topic(dict(report('Something'),receipt={'topic':'Cooling'})),'Power and cooling')

    def test_firefox_updates_do_not_split_off_for_bridge_or_close_words(self):
        for text in ['Firefox HTTPS checks pass. Replied on the Bugs bridge too.',
                     'Close Firefox for a while before trying again.',
                     'Certificate checks pass; the connection to the desktop bridge is good.']:
            self.assertEqual(bridge.topic_for_text(text), 'Firefox HTTPS errors')
        self.assertIsNone(bridge.topic_for_text('Replied on the Bugs bridge too.'))
        self.assertEqual(bridge.topic_for_text('All eight LED groups accepted the brightness'), 'Joystick lights')

    def test_known_aliases_and_case_variants_merge_with_original_ack_ids(self):
        messages = [dict(id='a', topic='Firefox', text='First', time=1),
                    dict(id='b', topic='  firefox HTTPS errors ', text='Second', time=2)]
        cards = bridge.topic_cards(messages, set())
        self.assertEqual(len(cards), 1)
        self.assertEqual(cards[0]['label'], 'Firefox HTTPS errors')
        self.assertEqual(cards[0]['ack_ids'], ['b', 'a'])
        self.assertEqual(bridge.topic_cards(messages, {'a'})[0]['ack_ids'], ['b'])
        self.assertEqual(bridge.topic_cards(messages, {'a', 'b'}), [])
        custom = [dict(id='c', topic='Custom subject', text='One', time=1),
                  dict(id='d', topic='custom SUBJECT', text='Two', time=2)]
        self.assertEqual(len(bridge.topic_cards(custom, set())), 1)

    @staticmethod
    def prompt(identity, report_id, started, turn='turn'):
        return dict(turnId=turn, startedAtMs=started,
                    item=dict(type='userMessage', id=identity, content=[dict(type='text',
                    text=f'Bugs issue [{report_id}]:\nPlease check this\nReply on the Bugs bridge too.')]))

    @staticmethod
    def update(identity, text, started, completed=None, turn='turn'):
        return dict(turnId=turn, startedAtMs=started, completedAtMs=completed or started,
                    item=dict(type='agentMessage', id=identity, phase='commentary', text=text))

    def test_request_context_beats_incidental_keywords_and_keeps_receipt_options(self):
        report_id = '20260101T030000Z-aaaaaaaaaaa3'
        report = dict(id=report_id, body='Consolidate topics', receipt=dict(topic='Feed and acknowledgements'))
        prompt = self.prompt('u', report_id, 1000)
        update = self.update('a', 'Firefox was incorrectly split into two cards. RGB groups are unrelated.', 2000)
        message = bridge.agent_messages([update, prompt], [report])[0]
        self.assertEqual(message['topic'], 'Feed and acknowledgements')
        self.assertNotIn('report_id', message)  # Only receipts may close a question.
        receipt = dict(id='r', report_id=report_id, topic=message['topic'], time=1,
                       text='Choose', choices=['Proceed', 'Wait'])
        self.assertEqual(bridge.topic_cards([message, receipt], set())[0]['choices'], ['Proceed', 'Wait'])

    def test_multiple_requests_in_one_turn_use_agent_start_time(self):
        firefox = dict(id='20260101T020000Z-aaaaaaaaaaa2', body='Firefox', receipt={})
        lights = dict(id='20260101T010000Z-aaaaaaaaaaa1', body='LED brightness', receipt={})
        records = [self.update('later', 'Verified', 4000),
                   self.prompt('u2', lights['id'], 3000),
                   self.update('earlier', 'Still checking', 2000, completed=3500),
                   self.prompt('u1', firefox['id'], 1000)]
        messages = bridge.agent_messages(records, [firefox, lights])
        self.assertEqual([m['topic'] for m in messages], ['Firefox HTTPS errors', 'Joystick lights'])

    def test_context_survives_rpc_window_but_does_not_bleed_between_turns(self):
        report = dict(id='20260101T020000Z-aaaaaaaaaaa2', body='Firefox', receipt={})
        context = []
        bridge.agent_messages([self.update('a', 'Checking', 2000),
                               self.prompt('u', report['id'], 1000)], [report], context)
        self.assertEqual(len(context), 1)
        self.assertEqual(set(context[0]), {'id', 'turn', 'time', 'report', 'topic'})
        report['receipt'] = {'topic': 'Firefox security'}
        later = bridge.agent_messages([self.update('b', 'Verified', 10000)], [report], context)
        self.assertEqual(later[0]['topic'], 'Firefox HTTPS errors')
        other = bridge.agent_messages([self.update('c', 'Verified', 11000, turn='other')], [report], context)
        self.assertEqual(other[0]['topic'], 'Desktop progress')

    def test_unrelated_desktop_prompt_resets_same_turn_context(self):
        report = dict(id='20260101T020000Z-aaaaaaaaaaa2', body='Firefox', receipt={})
        desktop = dict(turnId='turn', startedAtMs=3000,
                       item=dict(type='userMessage', id='desktop', content=[dict(type='text', text='Something else now')]))
        messages = bridge.agent_messages([self.update('a', 'Checking', 4000), desktop,
                                          self.prompt('u', report['id'], 1000)], [report])
        self.assertEqual(messages[0]['topic'], 'Desktop progress')

    def test_context_history_is_bounded_without_storing_message_bodies(self):
        context = []
        records = [dict(turnId='turn', startedAtMs=i * 1000,
                        item=dict(type='userMessage', id=str(i), content=[dict(type='text', text='Firefox')]))
                   for i in reversed(range(250))]
        bridge.agent_messages(records, context=context)
        self.assertEqual(len(context), 200)
        self.assertEqual(context[0]['id'], '50')
        self.assertTrue(all('text' not in entry and 'body' not in entry for entry in context))

    def test_cycle_publishes_one_firefox_card_for_receipts_and_desktop_reply(self):
        report = dict(id='20260101T020000Z-aaaaaaaaaaa2', body='Firefox startup',
                      created_at='2026-10-21T21:01:02+00:00',
                      receipt=dict(status='reviewed', topic='Firefox security',
                                   reply='Audit complete', updated_at='2026-10-21T21:06:00+00:00'))
        items = [self.update('reply', 'Checks pass. Replied on the Bugs bridge too.', 2000),
                 self.prompt('prompt', report['id'], 1000)]
        config = dict(thread='thread', host='bugs-client', cwd='/project', since='2026-10-20')
        saved = dict(delivery={report['id']: 'delivered'})
        client = Mock()
        def rpc(method, args):
            if method == 'thread/read':
                return dict(thread=dict(cwd='/project', status=dict(type='active')))
            if method == 'thread/turns/list':
                return dict(data=[dict(id='turn', status='inProgress')])
            return dict(data=items)
        client.call.side_effect = rpc
        pushes = []
        def remote(host, request):
            if request['op'] == 'pull':
                return dict(inbox=dict(reports=[report], acknowledged=[]), status={})
            pushes.append(request)
            return dict(ok=True)
        with tempfile.TemporaryDirectory() as directory, patch.object(bridge, 'remote', side_effect=remote):
            path = Path(directory) / 'state.json'
            bridge.cycle(config, saved, path, client)
            cards = pushes[0]['conversation']['messages']
            self.assertEqual(len(cards), 1)
            self.assertEqual(cards[0]['label'], 'Firefox HTTPS errors')
            self.assertEqual(len(cards[0]['ack_ids']), 2)
            self.assertIn('reply', cards[0]['ack_ids'])
            persisted = json.loads(path.read_text())
            self.assertEqual(persisted['delivery'], saved['delivery'])
            self.assertEqual(persisted['topic_context'][0]['report'], report['id'])

    def test_bluetooth_reports_and_single_topic_desktop_replies_share_a_card(self):
        report=dict(id='r',body='Is Blueman a native Omarchy thing?')
        message=bridge.agent_messages([dict(item=dict(type='agentMessage',id='a',phase='commentary',text='Blueman supplies Bluetooth pairing prompts.'))])[0]
        self.assertEqual(message['topic'],bridge.report_topic(report))
        cards=bridge.topic_cards([message,dict(id='r',topic=bridge.report_topic(report),text='Native Bluetooth panel remains')],set())
        self.assertEqual(len(cards),1)
        self.assertEqual(cards[0]['label'],'Bluetooth controls')

    def test_only_latest_topic_receipt_can_offer_options_and_answer_hides_them(self):
        old=dict(id='old',report_id='r1',topic='Cooling',text='Proceed?',time=1,choices=['Yes','No'])
        cards=bridge.topic_cards([old],set())
        self.assertEqual(cards[0]['choices'],['Yes','No'])
        self.assertNotIn('choices',bridge.topic_cards([old],set(),{'old'})[0])
        newer=dict(id='new',report_id='r2',topic='Cooling',text='Resolved',time=2)
        self.assertNotIn('choices',bridge.topic_cards([old,newer],set())[0])

    def test_active_turn_is_steered_without_model_or_permission_override(self):
        client = Mock()
        bridge.deliver(client, 'thread', dict(id='turn', status='inProgress'),
                       dict(id='message', kind='prompt', body='Please check brightness'))
        method, args = client.call.call_args.args
        self.assertEqual(method, 'turn/steer')
        self.assertEqual(args['expectedTurnId'], 'turn')
        self.assertEqual(set(args), {'threadId', 'input', 'expectedTurnId'})

    def test_idle_thread_starts_in_same_thread(self):
        client = Mock()
        bridge.deliver(client, 'thread', dict(status='completed'), dict(id='m', kind='prompt', body='Hello'))
        self.assertEqual(client.call.call_args.args[0], 'turn/start')
        self.assertEqual(client.call.call_args.args[1]['threadId'], 'thread')

    def test_uncertain_delivery_is_persisted_and_not_retried(self):
        report = dict(id='message', kind='prompt', body='Hello', created_at='2026-10-21')
        config = dict(thread='thread', host='bugs-client', cwd='/project', since='2026-10-20')
        saved = dict(delivery={})
        def rpc(method, args):
            if method == 'thread/read':
                return dict(thread=dict(cwd='/project', status=dict(type='active')))
            if method == 'thread/turns/list':
                return dict(data=[dict(id='turn', status='inProgress')])
            return dict(data=[])
        client = Mock(); client.call.side_effect = rpc
        def remote(host, value):
            return dict(inbox=dict(reports=[report]), status={}) if value['op'] == 'pull' else dict(ok=True)
        with tempfile.TemporaryDirectory() as directory, patch.object(bridge, 'remote', side_effect=remote), \
                patch.object(bridge, 'deliver', side_effect=ConnectionError) as deliver:
            path = Path(directory) / 'state.json'
            bridge.cycle(config, saved, path, client)
            self.assertEqual(json.loads(path.read_text())['delivery']['message'], 'uncertain')
            bridge.cycle(config, saved, path, client)
            self.assertEqual(deliver.call_count, 1)


if __name__ == '__main__':
    unittest.main()
