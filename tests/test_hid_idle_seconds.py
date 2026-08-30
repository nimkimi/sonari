"""Direct unit coverage for host._hid_idle_seconds(), which every OTHER test in
the suite never exercises: conftest's autouse _inert_keepalive_seams fixture
monkeypatches sonari.daemon.host._hid_idle_seconds to a stub for every test
(see conftest.py), so the real function body has zero coverage anywhere else.

Importing the real function by NAME at module load time (below), before any
per-test fixture runs, binds this test file's own reference to the original
function object -- monkeypatch's per-test `setattr(daemon_host, "_hid_idle_seconds", ...)`
only rebinds the ATTRIBUTE on the host module, it can never reach back and
change a name a different module already imported. That is exactly the seam
this file exists to close.
"""
import subprocess

from sonari.daemon.host import _hid_idle_seconds as real_hid_idle_seconds


class _FakeCompletedProcess:
    def __init__(self, stdout):
        self.stdout = stdout


def test_hid_idle_seconds_uses_the_exact_ioreg_argv_and_kwargs_and_picks_the_min(monkeypatch):
    calls = []

    def fake_run(argv, **kwargs):
        calls.append((argv, kwargs))
        return _FakeCompletedProcess(
            stdout='"HIDIdleTime" = 5000000000\n"HIDIdleTime" = 2000000000\n')

    monkeypatch.setattr(subprocess, "run", fake_run)

    result = real_hid_idle_seconds()

    assert calls == [
        (["ioreg", "-c", "IOHIDSystem", "-d", "4", "-r"],
         {"capture_output": True, "text": True, "timeout": 1.0}),
    ]
    # The SMALLEST nanosecond value, converted to seconds -- not the first match,
    # not summed, not the wrong magnitude.
    assert result == 2.0


def test_hid_idle_seconds_returns_none_when_stdout_has_no_match(monkeypatch):
    monkeypatch.setattr(subprocess, "run",
                        lambda argv, **kw: _FakeCompletedProcess(stdout="nothing here\n"))
    assert real_hid_idle_seconds() is None
