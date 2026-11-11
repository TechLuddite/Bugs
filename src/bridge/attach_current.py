#!/usr/bin/env python3
"""Explicitly attach the Bugs relay to this agent's verified conversation.

Does not discover/select another conversation, inject messages, or change the
delivery ledger. Run from the authorized Bugs conversation and then restart
only bugs-relay.service to read the updated private configuration.
"""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re

from codex_link import CodexLink
from bugs_bridge import atomic


def attach(path, thread, cwd, client):
    if not isinstance(thread, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", thread):
        raise ValueError("Current conversation identity is unavailable")
    info = path.lstat()
    if path.is_symlink() or info.st_uid != os.getuid() or info.st_size > 65536:
        raise ValueError("Unsafe relay configuration")
    original = path.read_bytes()
    config = json.loads(original)
    if Path(config['cwd']).resolve() != Path(cwd).resolve():
        raise ValueError("Run from the configured Bugs workspace")
    meta = client.call('thread/read', dict(threadId=thread, includeTurns=False))['thread']
    if meta.get('id') != thread or Path(meta.get('cwd', '')).resolve() != Path(cwd).resolve():
        raise ValueError("Current conversation workspace does not match")
    if meta.get('status', {}).get('type') not in {'active', 'idle'}:
        raise ValueError("Current conversation is not loaded")
    if config.get('thread') == thread:
        return dict(changed=False)
    # Backup contains only the old private configuration, never thread content.
    bank = Path(config['state']).parent / 'attachments' / datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    bank.mkdir(parents=True, mode=0o700)
    backup = bank / 'config.json'
    fd = os.open(backup, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, 'wb') as out:
        out.write(original)
    if path.read_bytes() != original:
        raise ValueError("Relay configuration changed; preserve the newer selection")
    config['thread'] = thread
    atomic(path, config)
    return dict(changed=True, backup=str(backup), status=meta['status']['type'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', type=Path, default=Path.home() / '.config/bugs-relay.json')
    args = parser.parse_args()
    client = CodexLink()
    try:
        result = attach(args.config, os.environ.get('CODEX_THREAD_ID'), Path.cwd(), client)
    finally:
        client.close()
    print(json.dumps(result))


if __name__ == '__main__':
    main()
