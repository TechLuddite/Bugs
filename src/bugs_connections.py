"""Bugs connection configuration and per-connection storage names.

The overlay's machine reads ~/.config/bugs/connections.json:

    {"version": 1, "connections": [
        {"id": "agy", "name": "Desktop Antigravity", "color": "#58a6ff", "agent": "antigravity"},
        {"id": "claude", "name": "Desktop Claude", "color": "#d97a4a", "agent": "claude-code"},
        {"id": "default", "name": "Desktop Codex", "color": "#4a90d9", "agent": "codex"}]}

Without the file there is one connection, "default". The first entry is the
composer's initial destination.

Storage rule, which depends only on the id so agent-side snippets can apply it
without reading this file: "default" uses the original single-connection paths,
and any other id uses its own subdirectory and suffixed runtime files.
"""
import json
import os
from pathlib import Path
import re

DEFAULT = 'default'
AGENTS = ('antigravity', 'claude-code', 'codex', 'other')
MAX_CONNECTIONS = 8
ID = re.compile(r'[a-z0-9][a-z0-9-]{0,31}')
COLOR = re.compile(r'#[0-9a-fA-F]{6}')
FALLBACK = dict(id=DEFAULT, name='Agent', color='#4a90d9', agent='other')


def config_path():
    base = os.environ.get('XDG_CONFIG_HOME') or str(Path.home() / '.config')
    return Path(base) / 'bugs' / 'connections.json'


def valid_id(value):
    return isinstance(value, str) and ID.fullmatch(value) is not None


def validate(value):
    if not isinstance(value, dict) or value.get('version') != 1:
        raise ValueError('connections.json needs "version": 1')
    items = value.get('connections')
    if not isinstance(items, list) or not 1 <= len(items) <= MAX_CONNECTIONS:
        raise ValueError('Configure between 1 and %d connections' % MAX_CONNECTIONS)
    result, seen = [], set()
    for item in items:
        if not isinstance(item, dict):
            raise ValueError('Each connection must be an object')
        identity = item.get('id')
        if not valid_id(identity):
            raise ValueError('Connection id must be lowercase letters, digits or hyphens, up to 32')
        if identity in seen:
            raise ValueError('Duplicate connection id: ' + identity)
        seen.add(identity)
        name = item.get('name')
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 40:
            raise ValueError('Connection name must be 1 to 40 characters: ' + identity)
        color = item.get('color', FALLBACK['color'])
        if not isinstance(color, str) or not COLOR.fullmatch(color):
            raise ValueError('Connection color must be #rrggbb: ' + identity)
        agent = item.get('agent', 'other')
        if agent not in AGENTS:
            raise ValueError('Connection agent must be one of ' + ', '.join(AGENTS) + ': ' + identity)
        result.append(dict(id=identity, name=name.strip(), color=color.lower(), agent=agent))
    return result


def load(path=None):
    path = Path(path) if path else config_path()
    if not path.exists():
        return [dict(FALLBACK)]
    if path.is_symlink() or path.stat().st_uid != os.getuid() or path.stat().st_size > 65536:
        raise ValueError('Unsafe connections configuration')
    return validate(json.loads(path.read_text()))


def require(identity, connections):
    if not valid_id(identity) or identity not in {c['id'] for c in connections}:
        raise ValueError('Unknown connection: %s' % identity)
    return identity


def state_root(root, identity):
    """Directory for one connection's conversation, acknowledgments and answers."""
    return Path(root) if identity == DEFAULT else Path(root) / 'connections' / identity


def status_name(identity):
    return 'bugs-agent-status.json' if identity == DEFAULT else 'bugs-agent-status-%s.json' % identity


def answer_name(identity):
    return 'bugs-agent-answer.json' if identity == DEFAULT else 'bugs-agent-answer-%s.json' % identity
