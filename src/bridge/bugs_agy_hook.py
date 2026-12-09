#!/usr/bin/env python3
"""Deliver Bugs messages to an Antigravity (agy) session through lifecycle hooks.

One script, three hook events, explicit attachment, and one service mode,
selected with --event:

  session-start   SessionStart. Starts the delivery window on first use,
                  records the session and transcript path, and injects any
                  waiting messages via injectSteps.
  pre-invocation  PreInvocation. Marks the connection working and injects any
                  waiting messages or answers before the next model call.
  stop            Stop. Waiting messages keep the turn going (decision
                  "continue"). Otherwise the latest visible reply from the
                  transcript goes to the overlay feed and the connection is
                  marked idle.
  attach          Explicitly attaches a running agy session (PID, conversation
                  ID, and transcript path) so presence immediately tracks it.
  presence        Not a hook: the bugs-agy-presence service. Keeps the
                  heartbeat of every connection whose agy process is still
                  running, tails new visible replies from its transcript, and
                  stops when that process exits. Never claims or delivers
                  messages.

Only visible PLANNER_RESPONSE content reaches the overlay; thinking blocks,
tool calls, and tool outputs are omitted. Messages and question answers are
claimed under an exclusive lock and recorded before returning to Antigravity.
Hook failures print one line on stderr, emit {} on stdout, and exit 0 so they
never stop the session.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bugs_bridge as bridge  # noqa: E402
import bugs_claude_hook as claude_hook  # noqa: E402

ID = re.compile(r'[a-z0-9][a-z0-9-]{0,31}')
CONV_ID = re.compile(r'[A-Za-z0-9_-]{1,128}')
EVENTS = ('session-start', 'pre-invocation', 'stop', 'attach', 'presence')
FEED = 5
TAIL_INITIAL_BYTES = 256 * 1024
TAIL_POLL_BYTES = 1024 * 1024


def find_session(pid=None, proc=Path('/proc'), explicit_pid=None):
    """Find an agy process as {pid, start}, or None.

    When explicit_pid is provided, verify it is an agy process. Otherwise walk
    ancestors from pid (default: parent PID) for the nearest comm == 'agy'.
    """
    if explicit_pid is not None:
        try:
            comm = (proc / str(explicit_pid) / 'comm').read_text().strip()
        except OSError:
            return None
        if comm != 'agy':
            return None
        start = claude_hook.process_start(explicit_pid, proc)
        return dict(pid=explicit_pid, start=start) if start is not None else None
    pid = pid or os.getppid()
    for _ in range(16):
        if pid <= 1:
            return None
        try:
            comm = (proc / str(pid) / 'comm').read_text().strip()
            parent = int((proc / str(pid) / 'stat').read_text().rsplit(')', 1)[1].split()[1])
        except (OSError, ValueError, IndexError):
            return None
        if comm == 'agy':
            start = claude_hook.process_start(pid, proc)
            return dict(pid=pid, start=start) if start is not None else None
        pid = parent
    return None


def safe_transcript_path(raw):
    """Return a validated regular transcript file owned by this user, or None."""
    if not isinstance(raw, str) or not raw.strip():
        return None
    path = Path(raw)
    try:
        info = path.lstat()
    except OSError:
        return None
    if path.is_symlink() or info.st_uid != os.getuid() or not path.is_file():
        return None
    return path


def _parse_transcript_lines(lines):
    """Extract visible assistant replies and latest activity from JSONL lines."""
    replies = []
    task_status = None
    for raw in lines:
        raw = raw.strip()
        if not raw:
            continue
        try:
            record = json.loads(raw)
        except ValueError:
            continue
        if not isinstance(record, dict):
            continue
        step_type = record.get('type')
        if step_type == 'PLANNER_RESPONSE':
            content = record.get('content')
            tool_calls = record.get('tool_calls') or []
            if isinstance(content, str) and content.strip():
                stamp = time.time()
                created = record.get('created_at')
                if isinstance(created, str):
                    try:
                        stamp = datetime.fromisoformat(created.replace('Z', '+00:00')).timestamp()
                    except ValueError:
                        pass
                replies.append((content.strip(), stamp))
                task_status = 'active' if tool_calls else 'idle'
            else:
                task_status = 'active'
        elif step_type in ('USER_INPUT', 'GENERIC'):
            task_status = 'active'
    return replies, task_status


def read_transcript_updates(path, offset=0, inode=None):
    """Bounded read of new lines from an Antigravity transcript.jsonl file.

    Returns (replies, task_status, new_offset, new_inode) where replies is a
    list of (text, unix_timestamp) tuples containing only visible assistant
    content (no thinking blocks, tool calls, or tool outputs).
    """
    path = safe_transcript_path(str(path)) if path else None
    if path is None:
        return [], None, offset, inode
    try:
        info = path.stat()
    except OSError:
        return [], None, offset, inode
    size = info.st_size
    cur_inode = info.st_ino
    if inode is not None and (cur_inode != inode or size < offset):
        offset = 0
    if offset == 0 and size > TAIL_INITIAL_BYTES:
        start = size - TAIL_INITIAL_BYTES
        skip_first = True
    else:
        start = offset
        skip_first = False
    if start >= size:
        return [], None, size, cur_inode
    to_read = min(size - start, TAIL_POLL_BYTES)
    if start + to_read < size:
        # Stay near the tail if more than TAIL_POLL_BYTES accumulated at once.
        start = size - TAIL_POLL_BYTES
        to_read = TAIL_POLL_BYTES
        skip_first = True
    try:
        with path.open('rb') as stream:
            stream.seek(start)
            chunk = stream.read(to_read)
    except OSError:
        return [], None, offset, inode
    # Only consume up to the last complete newline so partial writes wait.
    nl = chunk.rfind(b'\n')
    if nl == -1:
        return [], None, start, cur_inode
    consumed = chunk[:nl + 1]
    new_offset = start + len(consumed)
    lines = consumed.decode('utf-8', errors='replace').splitlines()
    if skip_first and lines:
        lines = lines[1:]
    replies, task_status = _parse_transcript_lines(lines)
    return replies, task_status, new_offset, cur_inode


def receipts_for(reports):
    return [dict(id=r['id'], status='delivered',
                 reply='Received by the Antigravity session. A reply will appear here.')
            for r in reports]


def remember_reply(saved, text, stamp=None):
    text = (text or '').strip()
    if not text:
        return False
    identity = 'agy_' + hashlib.sha256(text.encode()).hexdigest()[:16]
    if any(m['id'] == identity for m in saved['feed']):
        return False
    saved['feed'] = (saved['feed'] + [dict(
        id=identity,
        label='Agent reply',
        text=text[:1200],
        time=stamp if stamp is not None else time.time(),
        report=saved.get('turn_report'),
        topic=bridge.topic_for_text(text) or bridge.DEFAULT_TOPIC,
    )])[-FEED:]
    return True


def own_status(status, kind, progress=None):
    """Keep a fresh explicit question or pause. Otherwise report the session's state."""
    if status.get('status') in {'action', 'pause'} and time.time() - status.get('updated_at', 0) < 900:
        return status
    status = dict(status, status=kind, instructions='', needs_user=False, question_id='', choices=[])
    status['task'] = status.get('task') or 'Antigravity'
    if progress:
        status['progress'] = progress[:500]
    status.setdefault('progress', 'Connected to the Antigravity session')
    status['updated_at'] = time.time()
    return status


def delivery_mode(saved):
    return 'live' if saved.get('task_status') == 'active' else 'next-turn'


def conversation(saved, value, receipts, mode=None):
    return claude_hook.conversation(saved, value, receipts, mode or delivery_mode(saved))


def _update_session_record(saved, hook, host, proc=Path('/proc')):
    session = dict(saved.get('session') or {})
    found = find_session(proc=proc)
    if found:
        session.update(found)
    if host is not None:
        session['host'] = host
    conv_id = hook.get('conversationId')
    if isinstance(conv_id, str) and CONV_ID.fullmatch(conv_id):
        session['conversation_id'] = conv_id
    transcript = safe_transcript_path(hook.get('transcriptPath'))
    if transcript is not None:
        session['transcript_path'] = str(transcript)
    if session:
        saved['session'] = session


def _sync_transcript(saved):
    """Tail any new visible replies from the recorded transcript into saved."""
    session = saved.get('session') or {}
    tpath = session.get('transcript_path')
    if not tpath:
        return None
    replies, task_status, new_offset, new_inode = read_transcript_updates(
        tpath,
        offset=saved.get('transcript_offset', 0),
        inode=saved.get('transcript_inode'),
    )
    saved['transcript_offset'] = new_offset
    saved['transcript_inode'] = new_inode
    for text, stamp in replies:
        remember_reply(saved, text, stamp)
    return task_status


def handle(event, hook, args, store, proc=Path('/proc')):
    """Return (exit code, stdout json, stderr text) for one Antigravity hook event."""
    with store as saved:
        _update_session_record(saved, hook, args.host, proc=proc)
        value = claude_hook.exchange(args.host, dict(op='pull', connection=args.connection))
        reports, answer, status = claude_hook.claim(saved, value)
        text = claude_hook.render(reports, answer, status)
        if event == 'stop':
            if not text:
                _sync_transcript(saved)
                saved['turn_report'] = None
            kind = 'working' if text else 'idle'
        elif event == 'pre-invocation':
            kind = 'working'
        else:
            kind = 'working' if text else (status.get('status') or 'idle')
        saved['task_status'] = 'active' if kind == 'working' else 'idle'
        store.save()
        receipts = receipts_for(reports)
        latest = saved['feed'][-1]['text'] if saved['feed'] and kind == 'idle' else None
        mode = 'live' if kind == 'working' else 'next-turn'
        claude_hook.exchange(
            args.host,
            dict(
                op='push',
                connection=args.connection,
                receipts=receipts,
                status=own_status(status, kind, latest),
                conversation=conversation(saved, value, receipts, mode),
            ),
        )
    if not text:
        return 0, '{}', ''
    if event == 'stop':
        return 0, json.dumps(dict(decision='continue', reason=text)), ''
    return 0, json.dumps(dict(injectSteps=[dict(systemMessage=dict(systemMessage=text))])), ''


def attach(args, store, proc=Path('/proc')):
    """Explicitly attach Bugs presence to one verified running Antigravity session."""
    conv_id = args.conversation_id or os.environ.get('ANTIGRAVITY_CONVERSATION_ID') or ''
    if not CONV_ID.fullmatch(conv_id):
        raise ValueError('Valid Antigravity conversation ID is required')
    if args.transcript:
        transcript_raw = str(args.transcript)
    else:
        app_dir = os.environ.get('ANTIGRAVITY_APP_DATA_DIR') or str(Path.home() / '.gemini/antigravity-cli')
        transcript_raw = str(Path(app_dir) / 'brain' / conv_id / '.system_generated/logs/transcript.jsonl')
    transcript = safe_transcript_path(transcript_raw)
    if transcript is None:
        raise ValueError('Transcript file is missing or unsafe')
    session = find_session(proc=proc, explicit_pid=args.pid)
    if session is None:
        raise ValueError('Running agy process not found')
    with store as saved:
        saved.setdefault('since', claude_hook.now_iso())
        saved['session'] = dict(
            pid=session['pid'],
            start=session['start'],
            host=args.host,
            conversation_id=conv_id,
            transcript_path=str(transcript),
        )
        saved['transcript_offset'] = 0
        saved['transcript_inode'] = None
        tstatus = _sync_transcript(saved)
        saved['task_status'] = tstatus or 'idle'
        store.save()
        value = claude_hook.exchange(args.host, dict(op='pull', connection=args.connection))
        status = value.get('status') or {}
        kind = 'working' if saved['task_status'] == 'active' else 'idle'
        latest = saved['feed'][-1]['text'] if saved['feed'] else None
        claude_hook.exchange(
            args.host,
            dict(
                op='push',
                connection=args.connection,
                receipts=[],
                status=own_status(status, kind, latest),
                conversation=conversation(saved, value, []),
            ),
        )
    summary = dict(
        ok=True,
        connection=args.connection,
        conversation_id=conv_id,
        pid=session['pid'],
        task_status=saved['task_status'],
    )
    return 0, json.dumps(summary), ''


def presence_once(base, proc=Path('/proc')):
    """Heartbeat each connection whose agy process runs and tail visible replies.

    Never claims or delivers messages. Returns the connection IDs served.
    """
    served = []
    for path in sorted(base.glob('*.json')):
        connection = path.stem
        if not ID.fullmatch(connection) or path.is_symlink():
            continue
        store = claude_hook.Store(path)
        try:
            with store as saved:
                session = saved.get('session') or {}
                host = session.get('host', '')
                if not claude_hook.session_alive(session, proc) or \
                        not isinstance(host, str) or host.startswith('-'):
                    continue
                prev_offset = saved.get('transcript_offset', 0)
                prev_feed_len = len(saved.get('feed', []))
                prev_status = saved.get('task_status')
                tstatus = _sync_transcript(saved)
                if tstatus is not None:
                    saved['task_status'] = tstatus
                changed = (
                    saved.get('transcript_offset', 0) != prev_offset
                    or len(saved.get('feed', [])) != prev_feed_len
                    or saved.get('task_status') != prev_status
                )
                if changed:
                    store.save()
                value = claude_hook.exchange(host, dict(op='pull', connection=connection))
                status = value.get('status') or {}
                kind = 'working' if saved.get('task_status') == 'active' else 'idle'
                latest = saved['feed'][-1]['text'] if saved['feed'] else None
                claude_hook.exchange(
                    host,
                    dict(
                        op='push',
                        connection=connection,
                        receipts=[],
                        status=own_status(status, kind, latest),
                        conversation=conversation(saved, value, []),
                    ),
                )
                served.append(connection)
        except Exception as error:
            print('Bugs agy presence skipped %s: %s' % (connection, type(error).__name__),
                  file=sys.stderr, flush=True)
        finally:
            store.lock.close()
    return served


def presence(args, sleep=time.sleep):
    base = args.state.parent if args.state else Path.home() / '.local/state/bugs-agy'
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
    p.add_argument('--state', type=Path, help='delivery record (default: ~/.local/state/bugs-agy/<connection>.json)')
    p.add_argument('--interval', type=float, default=5.0, help='presence: seconds between heartbeats')
    p.add_argument('--conversation-id', help='attach: Antigravity conversation ID')
    p.add_argument('--transcript', type=Path, help='attach: path to transcript.jsonl')
    p.add_argument('--pid', type=int, help='attach: explicit agy process PID')
    args = p.parse_args(argv)
    if not ID.fullmatch(args.connection):
        p.error('invalid connection id')
    if args.host.startswith('-'):
        p.error('expected an SSH alias')
    if args.event == 'presence':
        presence(args)
        return 0
    state = args.state or Path.home() / '.local/state/bugs-agy' / (args.connection + '.json')
    store = claude_hook.Store(state)
    try:
        if args.event == 'attach':
            code, out, err = attach(args, store)
        else:
            raw = (stdin or sys.stdin).read()
            hook = json.loads(raw) if raw.strip() else {}
            code, out, err = handle(args.event, hook, args, store)
    except Exception as error:
        if args.event == 'attach':
            print('Bugs agy attach failed: %s' % error, file=sys.stderr)
            return 1
        # No message body or transcript text is printed on hook failure.
        print('Bugs agy hook skipped: %s' % type(error).__name__, file=sys.stderr)
        print('{}')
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
