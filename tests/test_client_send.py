import json
import socket
import threading
import pytest

from sonari import paths
from sonari.client import send
from sonari.platform import transport
from sonari.protocol import PROTOCOL_VERSION, encode


def _reply_server(lock_path, ready, captured, token="tok"):
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    transport.write_lockfile(lock_path, "127.0.0.1", srv.getsockname()[1], token, 1)
    ready.set()
    conn, _ = srv.accept()
    try:
        with conn:
            buf = b""
            while b"\n" not in buf:
                try:
                    data = conn.recv(4096)
                except OSError:
                    break
                if not data:
                    break
                buf += data
            # strip the token handshake line; the payload is the second line
            token_line, _, buf = buf.partition(b"\n")
            captured["token"] = token_line.decode("utf-8")
            while b"\n" not in buf:
                try:
                    data = conn.recv(4096)
                except OSError:
                    break
                if not data:
                    break
                buf += data
            if buf:
                line = buf.split(b"\n", 1)[0]
                captured["recv"] = json.loads(line)
            try:
                conn.sendall(encode({"ok": True, "pong": "yes"}))
            except OSError:
                # Client closed without reading (e.g. expect_reply=False); ignore.
                pass
    finally:
        srv.close()


def test_send_no_reply(tmp_path, monkeypatch):
    lock_path = tmp_path / "daemon.lock"
    monkeypatch.setattr(paths, "LOCK_PATH", lock_path, raising=False)
    import sonari.client as client_mod
    monkeypatch.setattr(client_mod, "LOCK_PATH", lock_path, raising=False)

    ready = threading.Event()
    captured = {}
    t = threading.Thread(target=_reply_server, args=(lock_path, ready, captured), daemon=True)
    t.start()
    assert ready.wait(2.0)

    msg = {"v": PROTOCOL_VERSION, "type": "ping"}
    result = send(msg, expect_reply=False)
    assert result is None
    t.join(timeout=2.0)
    assert captured["token"] == "tok"
    assert captured["recv"] == msg


def test_send_round_trip_reply(tmp_path, monkeypatch):
    lock_path = tmp_path / "daemon.lock"
    import sonari.client as client_mod
    monkeypatch.setattr(client_mod, "LOCK_PATH", lock_path, raising=False)

    ready = threading.Event()
    captured = {}
    t = threading.Thread(target=_reply_server, args=(lock_path, ready, captured), daemon=True)
    t.start()
    assert ready.wait(2.0)

    reply = send({"v": PROTOCOL_VERSION, "type": "ping"}, expect_reply=True, timeout=2.0)
    assert reply == {"ok": True, "pong": "yes"}
    t.join(timeout=2.0)


def test_typed_hook_capability_gate_rejects_old_or_partial_daemon(monkeypatch):
    from sonari import client
    calls = []
    reply = {'ok': True}
    def ping(msg, **kwargs):
        calls.append((msg, kwargs))
        return reply
    monkeypatch.setattr(client, 'send', ping)
    assert not client.supports_hooks('claude')
    assert not client.supports_hooks('codex')
    reply['capabilities'] = {'session_source': 1}
    assert client.supports_hooks('claude')
    assert not client.supports_hooks('codex')
    reply['capabilities']['codex_transcript'] = 1
    assert client.supports_hooks('codex')
    reply['capabilities']['session_source'] = True
    assert not client.supports_hooks('codex')
    assert all(m == {'type':'ping','capabilities':True} and
               k == {'expect_reply':True,'timeout':0.5} for m,k in calls)


def _timed_wire(monkeypatch, *, connect=0, auth=0, request=0, receive=0,
                reply=b'{"ok":true,"capabilities":{"session_source":1,"codex_transcript":1}}\n',
                chunk_size=4096):
    """Socket operations obey their current timeout; all production framing runs."""
    from sonari import client
    now = [0.0]
    class Wire:
        closed = False
        sent = []
        timeout = None
        remaining = reply
        def settimeout(self, timeout): self.timeout = timeout
        def advance(self, duration):
            if duration > self.timeout:
                now[0] += self.timeout
                raise TimeoutError('operation timed out')
            now[0] += duration
        def connect(self, address): self.advance(connect)
        def sendall(self, data):
            self.advance(auth if not self.sent else request)
            self.sent.append(data)
        def recv(self, count):
            self.advance(receive)
            result, self.remaining = self.remaining[:chunk_size], self.remaining[chunk_size:]
            return result
        def close(self): self.closed = True
    wire = Wire()
    monkeypatch.setattr(client.time, 'monotonic', lambda: now[0])
    monkeypatch.setattr(transport, 'read_lockfile', lambda path: {'host':'127.0.0.1','port':1,'token':'tok'})
    monkeypatch.setattr(transport.socket, 'socket', lambda *args: wire)
    return now, wire


@pytest.mark.parametrize('delays', [
    {'connect':0.3,'auth':0.3},
    {'connect':0.2,'auth':0.2,'request':0.2},
    {'connect':0.1,'auth':0.1,'request':0.1,'receive':0.3},
    {'receive':0.2,'chunk_size':1},
])
def test_capability_exchange_has_one_deadline_including_auth(monkeypatch, delays):
    from sonari import client
    now, wire = _timed_wire(monkeypatch, **delays)
    assert client.supports_hooks('codex', timeout=0.5) is False
    assert now[0] <= 0.5
    assert wire.closed


def test_capability_reply_within_deadline_is_accepted(monkeypatch):
    from sonari import client
    now, wire = _timed_wire(monkeypatch, connect=0.1,auth=0.1,request=0.1,receive=0.1)
    assert client.supports_hooks('codex', timeout=0.5) is True
    assert now[0] == 0.4 and wire.closed


def test_permission_wait_retains_130_second_outer_budget(monkeypatch):
    now, wire = _timed_wire(monkeypatch, connect=1,auth=1,request=1,receive=120,
                            reply=b'{"decision":"allow"}\n')
    assert send({'type':'permission_request'}, expect_reply=True, timeout=130) == {'decision':'allow'}
    assert now[0] == 123 and wire.closed


def test_zero_exchange_budget_cannot_authenticate_or_succeed(monkeypatch):
    from sonari import client
    _, wire = _timed_wire(monkeypatch)
    assert client.supports_hooks('codex',timeout=0) is False
    assert wire.sent == [] and wire.closed


def test_capability_exchange_authenticates_with_exact_token_line(monkeypatch):
    from sonari import client
    _, wire = _timed_wire(monkeypatch)
    assert client.supports_hooks('codex') is True
    assert wire.sent[0] == b'tok\n'
