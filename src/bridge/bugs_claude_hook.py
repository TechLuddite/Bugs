#!/usr/bin/env python3
"""Deliver Bugs messages to a Claude Code session through command hooks.

One script, four hook events and one service mode, selected with --event:

  session-start  SessionStart. Starts the delivery window on first use and adds
                 any waiting messages as context.
  prompt         UserPromptSubmit. Adds waiting messages as context and marks
                 the connection working.
  stop           Stop. Waiting messages keep the turn going (decision "block").
                 Otherwise the last reply goes to the overlay feed and the
                 connection is marked idle.
  watch          Stop, as an asyncRewake hook. Runs in the background, keeps
                 the overlay's heartbeat fresh, and exits 2 with the message
                 text when one arrives, which wakes an idle session. A newer
                 watcher replaces an older one.
  presence       Not a hook: the bugs-claude-presence service. Keeps the
                 heartbeat of every connection whose Claude Code process is
                 still running, and stops when that process exits. It never
                 claims or delivers messages.

Each hook records the Claude Code process that ran it (its PID and start time,
so a reused PID does not count) and the overlay host. Every published
conversation carries "delivery": "live" while a turn runs or a watcher is
waiting, and "next-turn" when the session is idle with no watcher, so the
overlay can say that a message waits for the next prompt.

Messages and question answers are claimed under a lock and recorded before
they are handed to Claude, so a message is delivered once even when a
watcher and a turn-end hook race. The overlay is reached through the same
pull and push snippet as the Codex relay, locally or over an SSH alias.
Hook failures are reported on stderr with exit 0 and never stop the session.
"""
import argparse
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bugs_bridge as bridge  # noqa: E402

ID = re.compile(r'[a-z0-9][a-z0-9-]{0,31}')
EVENTS = ('session-start', 'prompt', 'stop', 'watch', 'presence')
FEED = 5
BATCH = 5


def exchange(host, request):
    cmd = [sys.executable, '-c', bridge.REMOTE] if not host else \
        ['ssh', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=5', host, 'python3', '-c', shlex.quote(bridge.REMOTE)]
    result = subprocess.run(cmd, input=json.dumps(request), capture_output=True, text=True, timeout=20, check=True)
    if len(result.stdout) > 4 * 1024 * 1024:
        raise ValueError('Bugs inbox exceeded limit')
    return json.loads(result.stdout)


class Store:
    """Per-connection delivery record, held under an exclusive lock."""

    def __init__(self, path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.lock = (path.parent / (path.name + '.lock')).open('w')

    def __enter__(self):
        fcntl.flock(self.lock, fcntl.LOCK_EX)
        if self.path.is_symlink():
            raise ValueError('Unsafe Bugs hook state')
        self.data = json.loads(self.path.read_text()) if self.path.exists() else {}
        self.data.setdefault('delivery', {})
        self.data.setdefault('answers', [])
        self.data.setdefault('feed', [])
        return self.data

    def save(self):
        bridge.atomic(self.path, self.data)

    def __exit__(self, *exc):
        fcntl.flock(self.lock, fcntl.LOCK_UN)


def process_start(pid, proc=Path('/proc')):
    """Start time of a process in clock ticks, or None when it is gone."""
    try:
        return int((proc / str(pid) / 'stat').read_text().rsplit(')', 1)[1].split()[19])
    except (OSError, ValueError, IndexError):
        return None


def find_session(pid=None, proc=Path('/proc')):
    """The nearest ancestor process named claude, as {pid, start}, or None."""
    pid = pid or os.getppid()
    for _ in range(16):
        if pid <= 1:
            return None
        try:
            comm = (proc / str(pid) / 'comm').read_text().strip()
            parent = int((proc / str(pid) / 'stat').read_text().rsplit(')', 1)[1].split()[1])
        except (OSError, ValueError, IndexError):
            return None
        if comm == 'claude':
            start = process_start(pid, proc)
            return dict(pid=pid, start=start) if start is not None else None
        pid = parent
    return None


def session_alive(session, proc=Path('/proc')):
    return bool(session) and process_start(session.get('pid', 0), proc) == session.get('start')


def watcher_alive(saved, proc=Path('/proc')):
    """True while the recorded watcher process is still running this script."""
    token = saved.get('watcher') or ''
    try:
        pid = int(token.split('-', 1)[0])
        return pid > 1 and 'bugs_claude_hook' in (proc / str(pid) / 'cmdline').read_text()
    except (OSError, ValueError):
        return False


def delivery(saved, proc=Path('/proc')):
    """live: a running turn or a waiting watcher takes the message now. next-turn: it waits for a prompt."""
    return 'live' if saved.get('task_status') == 'active' or watcher_alive(saved, proc) else 'next-turn'


def now_iso():
    return datetime.now(timezone.utc).isoformat()


def claim(saved, value):
    """Return the reports and answer not yet delivered, and record them as delivered."""
    saved.setdefault('since', now_iso())
    reports = [r for r in reversed(value['inbox']['reports'])
               if r['id'] not in saved['delivery'] and r['created_at'] > saved['since']][:BATCH]
    for report in reports:
        saved['delivery'][report['id']] = 'delivered'
    if reports:
        saved['turn_report'] = reports[-1]['id']
    answer = value.get('answer') or None
    status = value.get('status') or {}
    if (answer and answer.get('question_id') and answer['question_id'] == status.get('question_id')
            and answer['question_id'] not in saved['answers']):
        saved['answers'] = (saved['answers'] + [answer['question_id']])[-200:]
    else:
        answer = None
    return reports, answer, status


def render(reports, answer, status):
    parts = []
    for report in reports:
        text = f"Bugs {report.get('kind', 'prompt')} [{report['id']}]:\n{report.get('body', '')}"
        if report.get('screen'):
            text += '\nA screenshot is attached in the private Bugs report directory.'
        parts.append(text)
    if answer:
        parts.append('Bugs answer to your question "%s": %s' % (status.get('instructions', ''), answer.get('value', '')))
    if parts:
        parts.append('These came from the person through the Bugs overlay. Act on them, keep the ongoing task, '
                     'and post short progress with bugs-status.')
    return '\n\n'.join(parts)


def receipts_for(reports):
    return [dict(id=r['id'], status='delivered', reply='Received by the Claude Code session. A reply will appear here.')
            for r in reports]


def conversation(saved, value, receipts, mode=None):
    by_id = {r['id']: r for r in value['inbox']['reports']}
    messages = list(saved['feed'])
    for report in reversed(value['inbox']['reports'][:40]):
        receipt = next((r for r in receipts if r['id'] == report['id']), report.get('receipt', {}))
        if receipt.get('reply'):
            stamp = receipt.get('updated_at') or report['created_at']
            revision = hashlib.sha256(json.dumps(receipt, sort_keys=True).encode()).hexdigest()[:12]
            messages.append(dict(id=report['id'] + '_' + revision, report_id=report['id'],
                                 label='Your message · ' + receipt.get('status', 'received'),
                                 topic=bridge.report_topic(dict(report, receipt=receipt)),
                                 choices=receipt.get('choices', []) if receipt.get('status') in {'reviewed', 'backlogged'} else [],
                                 text=receipt['reply'][:700],
                                 time=datetime.fromisoformat(stamp).timestamp()))
    for message in messages:
        if message.get('report') in by_id:
            message['topic'] = bridge.report_topic(by_id[message['report']])
    cards = bridge.topic_cards(messages, set(value['inbox'].get('acknowledged', [])),
                               set(value['inbox'].get('answered', [])))
    return dict(heartbeat=time.time(), connected=True, messages=cards, task_status=saved.get('task_status', 'unknown'),
                delivery=mode or delivery(saved))


def remember_reply(saved, text):
    text = (text or '').strip()
    if not text:
        return
    identity = 'cc_' + hashlib.sha256(text.encode()).hexdigest()[:16]
    if any(m['id'] == identity for m in saved['feed']):
        return
    saved['feed'] = (saved['feed'] + [dict(id=identity, label='Agent reply', text=text[:1200], time=time.time(),
                                          report=saved.get('turn_report'),
                                          topic=bridge.topic_for_text(text) or bridge.DEFAULT_TOPIC)])[-FEED:]


def own_status(status, kind, progress=None):
    """Keep a fresh explicit question or pause. Otherwise report the session's own state."""
    if status.get('status') in {'action', 'pause'} and time.time() - status.get('updated_at', 0) < 900:
        return status
    status = dict(status, status=kind, instructions='', needs_user=False, question_id='', choices=[])
    status['task'] = status.get('task') or 'Claude Code'
    if progress:
        status['progress'] = progress[:500]
    status.setdefault('progress', 'Connected to the Claude Code session')
    status['updated_at'] = time.time()
    return status


def handle(event, hook, args, store):
    """Return (exit code, stdout text, stderr text) for one sync hook event."""
    with store as saved:
        value = exchange(args.host, dict(op='pull', connection=args.connection))
        reports, answer, status = claim(saved, value)
        text = render(reports, answer, status)
        if event == 'stop':
            if not text:
                remember_reply(saved, hook.get('last_assistant_message'))
                saved['turn_report'] = None
            kind = 'working' if text else 'idle'
        else:
            kind = 'working' if event == 'prompt' else (status.get('status') or 'idle')
        saved['task_status'] = 'active' if kind == 'working' else 'idle'
        session = find_session()
        if session:
            saved['session'] = dict(session, host=args.host)
        store.save()
        receipts = receipts_for(reports)
        latest = saved['feed'][-1]['text'] if saved['feed'] and kind == 'idle' else None
        exchange(args.host, dict(op='push', connection=args.connection, receipts=receipts,
                                 status=own_status(status, kind, latest),
                                 conversation=conversation(saved, value, receipts,
                                                           'live' if event == 'stop' else None)))
    if not text:
        return 0, '', ''
    if event == 'stop':
        return 0, json.dumps(dict(decision='block', reason=text)), ''
    name = 'SessionStart' if event == 'session-start' else 'UserPromptSubmit'
    return 0, json.dumps(dict(hookSpecificOutput=dict(hookEventName=name, additionalContext=text))), ''


def watch(args, store, sleep=time.sleep, clock=time.monotonic):
    """Heartbeat until a message arrives (exit 2 with its text), or until replaced or out of time."""
    token = '%d-%d' % (os.getpid(), time.time_ns())
    with store as saved:
        saved['watcher'] = token
        store.save()
    deadline = clock() + args.max_seconds
    while clock() < deadline:
        with store as saved:
            if saved.get('watcher') != token:
                return 0, '', ''
            value = exchange(args.host, dict(op='pull', connection=args.connection))
            reports, answer, status = claim(saved, value)
            text = render(reports, answer, status)
            if text:
                saved['task_status'] = 'active'
                saved['watcher'] = None
            store.save()
            receipts = receipts_for(reports)
            request = dict(op='push', connection=args.connection, receipts=receipts,
                           conversation=conversation(saved, value, receipts, 'live'))
            if text:
                request['status'] = own_status(status, 'working')
            exchange(args.host, request)
        if text:
            return 2, '', text
        sleep(args.interval)
    # Out of time: the session is idle with no watcher, and the overlay is told so.
    with store as saved:
        if saved.get('watcher') == token:
            saved['watcher'] = None
            store.save()
            value = exchange(args.host, dict(op='pull', connection=args.connection))
            exchange(args.host, dict(op='push', connection=args.connection, receipts=[],
                                     conversation=conversation(saved, value, [])))
    return 0, '', ''


def presence_once(base, proc=Path('/proc')):
    """Heartbeat each connection whose Claude Code process runs and has no watcher. Returns the ids served."""
    served = []
    for path in sorted(base.glob('*.json')):
        connection = path.stem
        if not ID.fullmatch(connection) or path.is_symlink():
            continue
        store = Store(path)
        try:
            with store as saved:
                session = saved.get('session') or {}
                host = session.get('host', '')
                if not session_alive(session, proc) or watcher_alive(saved, proc) or \
                        not isinstance(host, str) or host.startswith('-'):
                    continue
                value = exchange(host, dict(op='pull', connection=connection))
                exchange(host, dict(op='push', connection=connection, receipts=[],
                                    conversation=conversation(saved, value, [])))
                served.append(connection)
        except Exception as error:
            print('Bugs presence skipped %s: %s' % (connection, type(error).__name__), file=sys.stderr, flush=True)
        finally:
            store.lock.close()
    return served


def presence(args, sleep=time.sleep):
    base = args.state.parent if args.state else Path.home() / '.local/state/bugs-claude'
    base.mkdir(parents=True, exist_ok=True, mode=0o700)
    while True:
        presence_once(base)
        sleep(args.interval)


def main(argv=None, stdin=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--event', choices=EVENTS, required=True)
    p.add_argument('--host', default=os.environ.get('BUGS_HOST', ''),
                   help='SSH alias of the overlay machine (default: this machine, or $BUGS_HOST)')
    p.add_argument('--connection', default=os.environ.get('BUGS_CONNECTION') or 'default')
    p.add_argument('--state', type=Path, help='delivery record (default: ~/.local/state/bugs-claude/<connection>.json)')
    p.add_argument('--interval', type=float, default=5.0, help='watch: seconds between inbox checks')
    p.add_argument('--max-seconds', type=float, default=3300.0,
                   help='watch: stop after this long; keep it below the hook timeout')
    args = p.parse_args(argv)
    if not ID.fullmatch(args.connection):
        p.error('invalid connection id')
    if args.host.startswith('-'):
        p.error('expected an SSH alias')
    if args.event == 'presence':
        presence(args)
        return 0
    state = args.state or Path.home() / '.local/state/bugs-claude' / (args.connection + '.json')
    store = Store(state)
    try:
        raw = (stdin or sys.stdin).read()
        hook = json.loads(raw) if raw.strip() else {}
        code, out, err = watch(args, store) if args.event == 'watch' else handle(args.event, hook, args, store)
    except Exception as error:
        # No message body or transcript text is printed on failure.
        print('Bugs hook skipped: %s' % type(error).__name__, file=sys.stderr)
        return 0
    finally:
        store.lock.close()
    if out:
        print(out)
    if err:
        print(err, file=sys.stderr)
    return code


if __name__ == '__main__':
    raise SystemExit(main())
