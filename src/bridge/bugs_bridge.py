#!/usr/bin/env python3
"""Relay submitted Bugs messages into one existing desktop Codex thread.

Uses the existing trusted SSH alias and local Codex Unix socket. Only agent
commentary/final messages reach the Bugs; tool output and reasoning are omitted.
Delivery intent is persisted before sending: an ambiguous disconnect is never
retried automatically. Drafts and attached screenshots are not downloaded.
"""
import argparse
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
import re
from pathlib import Path
import subprocess
import sys
import time

from codex_link import CodexLink

REMOTE = r'''
import json,os,pathlib,subprocess,sys,time
v=json.load(sys.stdin);h=pathlib.Path.home();helper=str(h/'.local/bin/bugs-report')
c=v.get('connection','default');s='' if c=='default' else '-'+c
def call(action,data=None):
 r=subprocess.run([helper,action,'--connection',c],input=(json.dumps(data)+'\n') if data is not None else None,text=True,capture_output=True,timeout=12,check=True)
 return json.loads(r.stdout)
if v['op']=='pull':
 r=pathlib.Path(os.environ.get('XDG_RUNTIME_DIR') or '/run/user/%s'%os.getuid());p=r/('bugs-agent-status%s.json'%s);a=r/('bugs-agent-answer%s.json'%s)
 print(json.dumps({'inbox':call('inbox'),'status':json.loads(p.read_text()) if p.exists() else {},'answer':json.loads(a.read_text()) if a.exists() else None}))
elif v['op']=='push':
 for receipt in v.get('receipts',[]):call('receipt',receipt)
 call('bridge',v['conversation'])
 if 'status' in v:
  p=pathlib.Path(os.environ.get('XDG_RUNTIME_DIR') or '/run/user/%s'%os.getuid())/('bugs-agent-status%s.json'%s);q=p.with_suffix('.bridge-new')
  q.write_text(json.dumps(v['status'])+'\n');q.chmod(0o600);q.replace(p)
 print(json.dumps({'ok':True}))
'''


def atomic(path, value):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    temporary = path.with_suffix('.new')
    fd = os.open(temporary, os.O_CREAT | os.O_TRUNC | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'w') as stream:
        json.dump(value, stream, ensure_ascii=False)
        stream.flush()
        os.fsync(stream.fileno())
    temporary.replace(path)


def remote(host, request):
    import shlex
    result = subprocess.run(['ssh', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=5', host,
                             'python3', '-c', shlex.quote(REMOTE)],
                            input=json.dumps(request), capture_output=True, text=True, timeout=20, check=True)
    if len(result.stdout) > 4 * 1024 * 1024:
        raise ValueError('Bugs inbox exceeded limit')
    return json.loads(result.stdout)


def agent_messages(items, reports=(), context=None):
    """Keep replies with their request, including after it leaves the RPC window.

    Context persists identifiers, times and topic labels only. A later prompt in
    the same active turn must not relabel replies that started before it.
    """
    by_report = {report['id']: report for report in reports}
    anchors = {entry['id']: dict(entry) for entry in (context or [])}
    for record in reversed(items):
        item = record.get('item', record)
        if item.get('type') != 'userMessage' or not record.get('turnId'):
            continue
        text = '\n'.join(part.get('text', '') for part in item.get('content', [])
                         if isinstance(part, dict) and part.get('type') in {'text', 'inputText'})
        match = re.match(r'^Bugs (?:prompt|issue|feature) \[(\d{8}T\d{6}Z-[a-f0-9]{12})\]:', text)
        report_id = match[1] if match and match[1] in by_report else None
        anchors[item['id']] = dict(id=item['id'], turn=record['turnId'],
            time=(record.get('startedAtMs') or record.get('completedAtMs') or 0) / 1000,
            report=report_id, topic=report_topic(by_report[report_id]) if report_id
            else topic_for_text(text) or DEFAULT_TOPIC)
    anchors = sorted(anchors.values(), key=lambda entry: entry['time'])[-200:]
    if context is not None:
        context[:] = anchors
    messages = []
    for record in reversed(items):
        item = record.get('item', record)
        if item.get('type') != 'agentMessage' or item.get('phase') not in ('commentary', 'final_answer'):
            continue
        text = item.get('text', '')
        if isinstance(text, str) and text.strip():
            stamp = record.get('completedAtMs') or record.get('startedAtMs') or 0
            started = (record.get('startedAtMs') or stamp) / 1000
            anchor = next((entry for entry in reversed(anchors)
                           if entry['turn'] == record.get('turnId') and entry['time'] <= started), None)
            if anchor:
                report = by_report.get(anchor['report'])
                topic = report_topic(report) if report else canonical_topic(anchor['topic'])
            else:
                topic = topic_for_text(text) or DEFAULT_TOPIC
            messages.append(dict(id=item['id'], label='Desktop reply' if item['phase'] == 'final_answer'
                                 else 'Desktop update', text=text[:1200], time=stamp / 1000,
                                 topic=topic))
    return messages[-5:]



DEFAULT_TOPIC = 'Desktop progress'
_topics_cache = {}


def topics_path():
    """Optional topic rules on the adapter's machine. Without the file, messages are grouped by their own subject."""
    configured = os.environ.get('BUGS_TOPICS')
    if configured:
        return Path(configured)
    base = os.environ.get('XDG_CONFIG_HOME') or str(Path.home() / '.config')
    return Path(base) / 'bugs' / 'topics.json'


def load_topics(path=None):
    """Topic rules: {"version": 1, "topics": [{"label", "pattern", "aliases"?, "strong"?, "weak"?}]}.

    A strong topic wins over other matches. A weak topic only applies when it is the
    only match. A missing or invalid file gives no rules. Reloaded when the file changes.
    """
    path = Path(path) if path else topics_path()
    try:
        stamp = path.stat().st_mtime_ns
    except OSError:
        return []
    cached = _topics_cache.get(str(path))
    if cached and cached[0] == stamp:
        return cached[1]
    rules = []
    try:
        data = json.loads(path.read_text())
        for item in data.get('topics', [])[:32]:
            label = ' '.join(str(item['label']).split())[:80]
            if label:
                rules.append(dict(label=label, pattern=re.compile(str(item['pattern'])),
                                  aliases=[str(a).casefold() for a in item.get('aliases', [])],
                                  strong=item.get('strong') is True, weak=item.get('weak') is True))
    except (OSError, ValueError, KeyError, TypeError, AttributeError, re.error) as error:
        print('Bugs topics ignored: %s' % type(error).__name__, file=sys.stderr)
        rules = []
    _topics_cache[str(path)] = (stamp, rules)
    return rules


def canonical_topic(topic):
    topic = ' '.join(str(topic).split())[:80]
    key = topic.casefold()
    if key == DEFAULT_TOPIC.casefold():
        return DEFAULT_TOPIC
    for rule in load_topics():
        if key == rule['label'].casefold() or key in rule['aliases']:
            return rule['label']
    return topic or DEFAULT_TOPIC


def topic_for_text(text):
    # A transport acknowledgement is not the subject of the reply.
    text = re.sub(r'\breplied (?:on|via) (?:the )?bugs(?: bridge)?(?: too)?\.?', '', text, flags=re.I)
    rules = [rule for rule in load_topics() if rule['pattern'].search(text.lower())]
    for rule in rules:
        if rule['strong']:
            return rule['label']
    specific = [rule['label'] for rule in rules if not rule['weak']]
    return specific[0] if len(specific) == 1 else (rules[0]['label'] if len(rules) == 1 else None)


def report_topic(report):
    """Conservative topic buckets; unknown subjects stay separate."""
    explicit = report.get('receipt', {}).get('topic') or report.get('reply_to_topic')
    if isinstance(explicit, str) and explicit.strip():
        return canonical_topic(explicit)
    text = report.get('body', '').lower()
    topic = topic_for_text(text)
    if topic:
        return topic
    title = ' '.join(report.get('body', '').split()).split('\n', 1)[0]
    return (title[:61] + '…') if len(title) > 64 else (title or 'Message ' + report['id'])


def topic_cards(messages, acknowledged, answered=()):
    """Newest topic first; ACK covers every current revision in the card."""
    groups = {}
    for message in sorted(messages, key=lambda m: m.get('time', 0), reverse=True):
        if message['id'] in acknowledged:
            continue
        topic = canonical_topic(message.get('topic', DEFAULT_TOPIC))
        key = topic.casefold()
        group = groups.setdefault(key, dict(id='topic_' + hashlib.sha256(key.encode()).hexdigest()[:16],
                                              label=topic, text='', ack_ids=[], time=message.get('time', 0), snippets=[]))
        group['ack_ids'].append(message['id'])
        if message.get('report_id') and not group.get('question_seen'):
            group['question_seen'] = True
            if message.get('choices') and message['id'] not in answered:
                group.update(question_id=message['id'], choices=message['choices'])
        # Repeated receipt/desktop acknowledgements add no new information.
        text = message['text'].strip()
        if text and text not in group['snippets']:
            group['snippets'].append(text)
    cards = []
    for group in groups.values():
        snippets = group.pop('snippets')
        group.pop('question_seen', None)
        # General progress is transient; topic receipts retain up to three updates.
        maximum = 1 if group['label'] == DEFAULT_TOPIC else 3
        group['text'] = '\n\n'.join(snippets[:maximum])[:1200]
        group['updates'] = len(group['ack_ids'])
        cards.append(group)
    return cards[:8]


def deliver(client, thread, turn, report):
    text = f"Bugs {report['kind']} [{report['id']}]:\n{report['body']}"
    if report.get('screen'):
        text += '\nA user-attached screenshot remains in the private Bugs report directory.'
    text += '\nReply briefly on the Bugs bridge as well as here; preserve the ongoing task.'
    params = dict(threadId=thread, input=[dict(type='text', text=text)])
    if turn.get('status') == 'inProgress':
        params['expectedTurnId'] = turn['id']
        return client.call('turn/steer', params)
    return client.call('turn/start', params)


def cycle(config, saved, path, client):
    thread = config['thread']
    meta = client.call('thread/read', dict(threadId=thread, includeTurns=False))['thread']
    if meta.get('cwd') != config['cwd']:
        raise ValueError('Configured desktop conversation workspace changed')
    turns = client.call('thread/turns/list', dict(threadId=thread, limit=1, itemsView='summary',
                                                sortDirection='desc')).get('data', [])
    turn = turns[0] if turns else {}
    items = client.call('thread/items/list', dict(threadId=thread, limit=60, sortDirection='desc')).get('data', [])
    value = remote(config['host'], dict(op='pull', connection=config.get('connection', 'default')))
    reports = value['inbox']['reports']
    receipts = []
    for report in reversed(reports):
        identity = report['id']
        if identity in saved['delivery']:
            if not report.get('receipt'):
                state = saved['delivery'][identity]
                receipts.append(dict(id=identity, status=state,
                    reply='Received by your desktop conversation.' if state == 'delivered'
                    else 'Delivery uncertain; message retained locally and not automatically resent.'))
            continue
        if report['created_at'] <= config['since']:
            continue
        saved['delivery'][identity] = 'uncertain'
        atomic(path, saved)
        # Persist-before-send means a crash cannot silently send a message twice.
        try:
            deliver(client, thread, turn, report)
        except Exception:
            receipts.append(dict(id=identity, status='uncertain', reply='Delivery could not be confirmed. Retained locally; no automatic duplicate send.'))
            break
        saved['delivery'][identity] = 'delivered'
        atomic(path, saved)
        receipts.append(dict(id=identity, status='delivered', reply='Received by your desktop conversation. A concise reply will appear here.'))
        # Refresh before another message: turn/start may have created a new active turn.
        turns = client.call('thread/turns/list', dict(threadId=thread, limit=1, itemsView='summary', sortDirection='desc')).get('data', [])
        turn = turns[0] if turns else {}
    context = saved.setdefault('topic_context', [])
    previous_context = json.dumps(context, sort_keys=True)
    recent = agent_messages(items, reports, context)
    if json.dumps(context, sort_keys=True) != previous_context:
        atomic(path, saved)
    messages = list(recent)
    for report in reversed(reports[:40]):
        receipt = next((r for r in receipts if r['id'] == report['id']), report.get('receipt', {}))
        if receipt.get('reply'):
            stamp = receipt.get('updated_at') or report['created_at']
            revision = hashlib.sha256(json.dumps(receipt, sort_keys=True).encode()).hexdigest()[:12]
            messages.append(dict(id=report['id'] + '_' + revision, report_id=report['id'], label='Your message · ' + receipt.get('status', 'received'),
                                 topic=report_topic(dict(report, receipt=receipt)),
                                 choices=receipt.get('choices', []) if receipt.get('status') in {'reviewed', 'backlogged'} else [],
                                 text=receipt['reply'][:700],
                                 time=datetime.fromisoformat(stamp).timestamp()))
    acknowledged = set(value['inbox'].get('acknowledged', []))
    messages = topic_cards(messages, acknowledged, set(value['inbox'].get('answered', [])))
    status = value.get('status', {})
    now = time.time()
    # Preserve an explicit fresh pause/question. Otherwise real thread activity owns status.
    explicit = status.get('status') in {'action', 'pause'} and now - status.get('updated_at', 0) < 900
    if not explicit:
        kind = meta.get('status', {}).get('type')
        status.update(status='working' if kind == 'active' else 'idle', instructions='', needs_user=False,
                      question_id='', choices=[])
        status['task'] = 'Desktop agent'
        status['progress'] = recent[-1]['text'][:500] if recent else 'Connected to your desktop conversation'
    status['updated_at'] = now
    remote(config['host'], dict(op='push', connection=config.get('connection', 'default'), receipts=receipts, status=status,
           conversation=dict(heartbeat=now, connected=True, messages=messages,
                             task_status=meta.get('status', {}).get('type', 'unknown'))))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', type=Path, required=True)
    parser.add_argument('--once', action='store_true')
    args = parser.parse_args()
    config = json.loads(args.config.read_text())
    if config['host'].startswith('-'):
        raise ValueError('Expected a trusted SSH alias')
    config.setdefault('connection', 'default')
    if not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,31}', config['connection']):
        raise ValueError('Invalid connection id')
    path = Path(config['state'])
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    lock = (path.parent / 'bridge.lock').open('w')
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    saved = json.loads(path.read_text()) if path.exists() else dict(delivery={})
    client = None
    while True:
        try:
            if client is None:
                client = CodexLink()
            cycle(config, saved, path, client)
        except Exception as error:
            # No report body, token, transcript, tool output or server error is logged.
            print('Bugs bridge reconnecting: ' + type(error).__name__, file=sys.stderr, flush=True)
            if client:
                client.close()
            client = None
            if args.once:
                raise SystemExit(1) from None
        if args.once:
            break
        time.sleep(3)


if __name__ == '__main__':
    main()
