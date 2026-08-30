"""run() itself: zero coverage anywhere else in the suite (every daemon test
drives the pieces run() wires together -- _restore_state, _speak_loop_once,
_server.bind/serve -- directly, never run() end-to-end). Everything real
run() would spawn (the accept thread, the writer thread, a live SIGTERM
handler on the TEST PROCESS itself) is stubbed out here so this file can
drive the actual startup sequence and its supervisory while-loop without
touching a real socket or a real background thread.

The supervisory loop is the one place a broken mutation can HANG the whole
test process rather than just failing: the FakeServer's is_alive() stays
False forever (as if the accept thread died instantly), so the CORRECT loop
breaks after exactly one join(); a break/continue or is_alive()-polarity bug
spins forever instead. run() is driven on its own daemon=True thread and
joined with a bounded timeout, so a spin FAILS the assertion instead of
hanging pytest -- and _running is cleared in a finally either way, so even a
spinning thread notices the outer while's own condition and exits shortly
after this test ends, rather than burning CPU for the rest of the process."""
import threading
import time

from tests.daemon_helpers import make_daemon


class _FakeHotkey:
    def start(self, dispatch):
        pass


class _FakePlatform:
    def __init__(self):
        self.hotkey = _FakeHotkey()


class _FakeServer:
    """Stands in for daemon._server: no real socket, no real accept thread.
    is_alive() always reports dead (as if the accept thread never came up /
    died instantly) -- the shape the supervisory loop's break exists for."""

    def __init__(self):
        self.bound = False
        self.served = False
        self.stopped = False
        self.join_calls = 0

    def bind(self):
        self.bound = True
        return 0

    def serve(self):
        self.served = True

    def join(self, timeout=None):
        self.join_calls += 1
        time.sleep(0.01)          # bounded, so a busy mutant still yields the GIL

    def is_alive(self):
        return False

    def stop(self):
        self.stopped = True


def test_run_starts_a_daemon_speak_thread_and_exits_when_the_server_dies(monkeypatch):
    daemon = make_daemon(foreground=None)[0]
    daemon._speak_loop = lambda: None            # no real speak-loop work
    daemon._persistence.start = lambda: None     # no real writer thread
    daemon._install_signal_handlers = lambda: None  # never touch the TEST PROCESS's SIGTERM
    monkeypatch.setattr("sonari.platform.get_platform", lambda: _FakePlatform())
    fake_server = _FakeServer()
    daemon._server = fake_server

    created_threads = []
    real_thread_cls = threading.Thread

    class _CapturingThread(real_thread_cls):
        def __init__(self, *a, **kw):
            super().__init__(*a, **kw)
            created_threads.append(self)

    monkeypatch.setattr(threading, "Thread", _CapturingThread)

    result = {}

    def runner():
        daemon.run()
        result["returned"] = True

    t = real_thread_cls(target=runner, daemon=True)   # NOT captured -- this is the test's own driver
    t.start()
    try:
        t.join(timeout=2.0)
        assert not t.is_alive(), (
            "run() never returned -- the supervisory while-loop spun forever")
        assert result.get("returned") is True, (
            "run() raised before returning (see stderr for the traceback)")
        assert fake_server.bound and fake_server.served
        assert daemon._token, "run() must set a real, non-empty token"
        assert len(created_threads) == 1, (
            "expected exactly one real Thread() (the speak thread): {0!r}".format(
                created_threads))
        assert created_threads[0].daemon is True, (
            "the speak thread must be a daemon thread"
        )
        assert created_threads[0].ident is not None, (
            "the speak thread was constructed but never started"
        )
    finally:
        # Safety net for a hung mutant leg: clear _running so even a
        # break/continue-broken loop notices the outer while's own condition
        # and exits shortly, instead of spinning for the rest of the process.
        daemon._running.clear()
