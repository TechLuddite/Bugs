"""Bounded JSON-RPC client for the user's existing local Codex Unix socket.

No server, token handling, subprocess execution or model/provider override.
Only the methods needed by the explicitly configured Bugs conversation.
"""
import base64
import hashlib
import json
import os
from pathlib import Path
import socket
import stat
import struct

LIMIT = 8 * 1024 * 1024
METHODS = {'thread/read', 'thread/turns/list', 'thread/items/list', 'turn/start', 'turn/steer'}


class CodexLink:
    def __init__(self, path=None):
        path = Path(path or Path.home() / '.codex/app-server-control/app-server-control.sock')
        info = path.stat()
        if info.st_uid != os.getuid() or not stat.S_ISSOCK(info.st_mode):
            raise ValueError('Expected the current user’s Codex socket')
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.settimeout(15)
        self.sock.connect(str(path))
        self.buffer = b''
        self.sequence = 0
        key = base64.b64encode(os.urandom(16)).decode()
        self.sock.sendall(('GET / HTTP/1.1\r\nHost: localhost\r\nUpgrade: websocket\r\n'
                           'Connection: Upgrade\r\nSec-WebSocket-Version: 13\r\n'
                           f'Sec-WebSocket-Key: {key}\r\n\r\n').encode())
        while b'\r\n\r\n' not in self.buffer:
            self.buffer += self.sock.recv(4096)
            if len(self.buffer) > 16384:
                raise ValueError('Invalid handshake')
        header, self.buffer = self.buffer.split(b'\r\n\r\n', 1)
        expected = base64.b64encode(hashlib.sha1((key + '258EAFA5-E914-47DA-95CA-C5AB0DC85B11').encode()).digest())
        if not header.startswith(b'HTTP/1.1 101 ') or expected.lower() not in header.lower():
            raise ValueError('Codex WebSocket handshake refused')
        self._call('initialize', {'clientInfo': {'name': 'bugs_bridge', 'version': '0.1.0'},
                                 'capabilities': {'experimentalApi': True}})
        self.send({'method': 'initialized'})

    def close(self):
        self.sock.close()

    def exact(self, count):
        while len(self.buffer) < count:
            chunk = self.sock.recv(min(65536, count - len(self.buffer)))
            if not chunk:
                raise ConnectionError('Codex disconnected')
            self.buffer += chunk
        result, self.buffer = self.buffer[:count], self.buffer[count:]
        return result

    def frame(self, value, opcode=1):
        mask = os.urandom(4)
        size = len(value)
        if size > LIMIT:
            raise ValueError('Codex message exceeded limit')
        header = bytes([0x80 | opcode])
        header += (bytes([0x80 | size]) if size < 126 else bytes([0x80 | 126]) + struct.pack('!H', size)
                   if size < 65536 else bytes([0x80 | 127]) + struct.pack('!Q', size))
        self.sock.sendall(header + mask + bytes(c ^ mask[i % 4] for i, c in enumerate(value)))

    def send(self, value):
        self.frame(json.dumps(value, ensure_ascii=False).encode())

    def receive(self):
        result = b''
        while True:
            first, second = self.exact(2)
            size = second & 127
            if size == 126:
                size = struct.unpack('!H', self.exact(2))[0]
            elif size == 127:
                size = struct.unpack('!Q', self.exact(8))[0]
            if size + len(result) > LIMIT or second & 128:
                raise ValueError('Invalid Codex frame')
            payload = self.exact(size)
            opcode = first & 15
            if opcode == 8:
                raise ConnectionError('Codex closed connection')
            if opcode == 9:
                self.frame(payload, 10)
                continue
            if opcode == 10:
                continue
            if opcode not in (0, 1):
                raise ValueError('Expected a text frame')
            result += payload
            if first & 128:
                return json.loads(result)

    def _call(self, method, params):
        self.sequence += 1
        identity = self.sequence
        self.send({'id': identity, 'method': method, 'params': params})
        for _ in range(20000):
            value = self.receive()
            if value.get('id') == identity:
                if 'error' in value:
                    raise ValueError(str(value['error'])[:500])
                return value.get('result', {})
        raise ValueError('Codex response unavailable')

    def call(self, method, params):
        if method not in METHODS:
            raise ValueError('Unsupported Codex method')
        return self._call(method, params)
