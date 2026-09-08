"""Process mechanics own real, harmless children; no harness/audio/network."""
import os
import subprocess
import sys
import threading
import time

import pytest


def run_child(tmp_path, code, *, text=b"", timeout=2, cancel=None, limit=512*1024, popen=subprocess.Popen):
    from sonari.subprocess_runner import run_process
    home = tmp_path / "child-home"
    home.mkdir(exist_ok=True)
    result = run_process(
        [sys.executable, "-B", "-c", code], input_bytes=text, cwd=str(tmp_path),
        env={"HOME": str(home), "PYTHONDONTWRITEBYTECODE": "1"},
        deadline=time.monotonic()+timeout, cancel=cancel,
        max_output_bytes=limit, popen=popen,
    )
    assert list(home.iterdir()) == []
    return result


def test_drains_both_pipes_before_exit_and_feeds_backpressured_stdin(tmp_path):
    result = run_child(tmp_path,
        "import os,sys; os.write(1,b'o'*100000); os.write(2,b'e'*100000); "
        "data=sys.stdin.buffer.read(); os.write(1,str(len(data)).encode())",
        text=b"i"*120000)
    assert result.completed and result.returncode == 0
    assert result.stdout == b"o"*100000+b"120000"
    assert result.stderr == b"e"*100000


def test_nonzero_exit_preserves_output_for_adapter_policy(tmp_path):
    result = run_child(tmp_path, "import sys; print('answer'); sys.exit(7)")
    assert result.completed and result.returncode == 7
    assert result.stdout == b"answer\n"


@pytest.mark.parametrize("failure", ["timeout", "cancel", "overflow"])
def test_failure_kills_and_reaps_child_with_bounded_output(tmp_path, failure):
    children = []
    def spawn(*args, **kwargs):
        child = subprocess.Popen(*args, **kwargs)
        children.append(child)
        return child
    cancel = threading.Event()
    timer = threading.Timer(.15, cancel.set) if failure == "cancel" else None
    if timer:
        timer.start()
    code = "import time; time.sleep(10)"
    if failure == "overflow":
        code = "import os,time; os.write(1,b'x'*200000); time.sleep(10)"
    started = time.monotonic()
    try:
        result = run_child(tmp_path, code, text=b"a"*120000, timeout=.4,
                           cancel=cancel, limit=1000, popen=spawn)
    finally:
        if timer:
            timer.join()
    assert not result.completed and result.reason == failure
    assert len(result.stdout)+len(result.stderr) <= 1000
    assert time.monotonic()-started < 2
    assert children[0].returncode is not None
    if os.name == "posix":
        with pytest.raises(ChildProcessError):
            os.waitpid(children[0].pid, os.WNOHANG)


@pytest.mark.skipif(os.name != "posix", reason="fork/process group regression")
def test_exited_child_with_grandchild_holding_pipes_is_bounded(tmp_path):
    result = run_child(tmp_path,
        "import os,time; pid=os.fork(); "
        "time.sleep(10) if pid==0 else os._exit(0)", timeout=.3)
    assert not result.completed and result.reason == "timeout"


def test_rejects_whole_oversized_input_and_precancel_before_spawn(tmp_path):
    from sonari.subprocess_runner import run_process
    calls = []
    def no_spawn(*args, **kwargs):
        calls.append(args)
        raise AssertionError("spawn forbidden")
    cancelled = threading.Event()
    cancelled.set()
    kwargs = dict(cwd=str(tmp_path), env={}, deadline=time.monotonic()+1, popen=no_spawn)
    oversized = run_process(["unused"], input_bytes=b"123", max_input_bytes=2, **kwargs)
    precancelled = run_process(["unused"], input_bytes=b"x", cancel=cancelled, **kwargs)
    assert oversized.reason == "input_limit" and not oversized.completed
    assert precancelled.reason == "cancel" and not precancelled.completed
    assert calls == []


def test_cancellation_during_reap_cannot_publish_success(tmp_path):
    import io
    from sonari.subprocess_runner import run_process
    cancel=threading.Event()
    class Proc:
        pid=4242
        returncode=0
        stdin=io.BytesIO()
        stdout=io.BytesIO(b"answer")
        stderr=io.BytesIO()
        def poll(self): return 0
        def wait(self, timeout=None):
            cancel.set()
            return 0
    result=run_process(["fake"],input_bytes=b"slice",cwd=str(tmp_path),env={},
        deadline=time.monotonic()+1,cancel=cancel,popen=lambda *a,**k:Proc())
    assert not result.completed and result.reason=="cancel"


def test_child_that_closes_stdin_before_full_slice_cannot_claim_success(tmp_path):
    result=run_child(tmp_path,"import os; os.close(0); print('partial answer')",text=b'x'*120000)
    assert not result.completed and result.reason=="error"


@pytest.mark.parametrize("failure", ["overflow", "input", "read", "deadline"])
def test_poll_releases_final_io_failure_before_reporting_exit(tmp_path, monkeypatch, failure):
    """poll crosses the completion boundary only after every helper has exited."""
    import io
    from types import SimpleNamespace
    import sonari.subprocess_runner as runner

    release = threading.Event()
    helpers = []
    now = [0.0]
    real_thread = threading.Thread
    def thread(*args, **kwargs):
        helper = real_thread(*args, **kwargs)
        helpers.append(helper)
        return helper
    monkeypatch.setattr(runner.threading, "Thread", thread)
    monkeypatch.setattr(runner, "time", SimpleNamespace(monotonic=lambda: now[0]))
    signals = []
    monkeypatch.setattr(runner, "_signal_group", lambda proc, force=False: signals.append(force))

    class Output(io.BytesIO):
        def read(self, size=-1):
            assert release.wait(1), "poll did not release the drain"
            if failure == "read":
                raise OSError("synthetic read failure")
            return super().read(size)

    class Input(io.BytesIO):
        def write(self, data):
            assert release.wait(1), "poll did not release the writer"
            if failure == "input":
                raise BrokenPipeError("synthetic incomplete input")
            return super().write(data)

    class Proc:
        pid = 4242
        returncode = 0
        stdin = Input()
        stdout = Output(b"x"*32 if failure == "overflow" else b"answer")
        stderr = io.BytesIO()
        def poll(self):
            release.set()
            for helper in helpers:
                helper.join(1)
                assert not helper.is_alive(), "helper did not finish at the barrier"
            if failure == "deadline":
                now[0] = 5.0
            return 0
        def wait(self, timeout=None):
            return 0

    result = runner.run_process(["inert"], input_bytes=b"whole slice", cwd=str(tmp_path),
        env={}, deadline=5, max_output_bytes=8, popen=lambda *args, **kwargs: Proc())
    assert not result.completed
    assert result.reason == {"overflow":"overflow", "input":"error", "read":"error", "deadline":"timeout"}[failure]
    assert len(result.stdout)+len(result.stderr) <= 8
    assert signals == [False, True]


@pytest.mark.parametrize("size,ok", [(131072, True), (131073, False)])
def test_default_input_limit_accepts_exact_utf8_byte_budget(tmp_path, size, ok):
    from sonari.subprocess_runner import run_process
    home = tmp_path/"home"
    home.mkdir()
    result = run_process([sys.executable, "-B", "-c", "import sys; print(len(sys.stdin.buffer.read()))"],
        input_bytes=b"i"*size, cwd=str(tmp_path), env={"HOME":str(home), "PYTHONDONTWRITEBYTECODE":"1"},
        deadline=time.monotonic()+2)
    assert result.completed is ok
    assert result.stdout == (b"131072\n" if ok else b"")
    assert result.stderr == b""
    assert list(home.iterdir()) == []


@pytest.mark.parametrize("size,ok", [(524288, True), (524289, False)])
def test_default_combined_output_budget_counts_both_streams(tmp_path, size, ok):
    from sonari.subprocess_runner import run_process
    home = tmp_path/"home"
    home.mkdir()
    result = run_process([sys.executable, "-B", "-c",
        "import os; os.write(1,b'a'*262144); os.write(2,b'b'*"+str(size-262144)+")"],
        input_bytes=b"", cwd=str(tmp_path), env={"HOME":str(home), "PYTHONDONTWRITEBYTECODE":"1"},
        deadline=time.monotonic()+2)
    assert result.completed is ok
    assert len(result.stdout)+len(result.stderr) == 524288
    if ok:
        assert result.stdout == b"a"*262144
        assert result.stderr == b"b"*262144
    assert list(home.iterdir()) == []


def test_expired_deadline_and_spawn_errors_return_empty_failed_results(tmp_path, monkeypatch):
    from types import SimpleNamespace
    import sonari.subprocess_runner as runner
    monkeypatch.setattr(runner, "time", SimpleNamespace(monotonic=lambda: 5))
    def forbidden(*args, **kwargs): raise AssertionError("spawn after deadline")
    result = runner.run_process(["inert"], input_bytes=b"", cwd=str(tmp_path), env={}, deadline=5, popen=forbidden)
    assert not result.completed and result.reason == "timeout"
    assert result.stdout == b"" and result.stderr == b""
    def missing(*args, **kwargs): raise FileNotFoundError("not installed")
    result = runner.run_process(["inert"], input_bytes=b"", cwd=str(tmp_path), env={}, deadline=6, popen=missing)
    assert not result.completed and result.reason == "unavailable"
    assert result.stdout == b"" and result.stderr == b""


@pytest.mark.skipif(os.name != "posix", reason="POSIX group lifecycle")
def test_termination_signals_descendants_after_leader_exits(tmp_path):
    """A descendant surviving group cleanup would create an observable late write."""
    marker = tmp_path/"late-write"
    code = (
        "import os,signal,time,pathlib\n"
        "signal.signal(signal.SIGTERM, signal.SIG_IGN)\n"
        "if os.fork(): os._exit(0)\n"
        "time.sleep(.8)\n"
        "pathlib.Path("+repr(str(marker))+").write_text('survived cleanup')\n"
    )
    result = run_child(tmp_path, code, timeout=.2)
    assert not result.completed and result.reason == "timeout"
    time.sleep(.85)
    assert not marker.exists()


@pytest.mark.skipif(os.name != "posix", reason="POSIX signal handling")
def test_graceful_term_is_tried_before_forced_kill(tmp_path):
    marker = tmp_path/"term-received"
    code = (
        "import signal,time,pathlib,sys\n"
        "def term(*args):\n"
        " pathlib.Path("+repr(str(marker))+").write_text('term')\n"
        " sys.exit(0)\n"
        "signal.signal(signal.SIGTERM,term)\n"
        "time.sleep(10)\n"
    )
    result = run_child(tmp_path, code, timeout=.25)
    assert not result.completed
    assert marker.read_text() == "term"


@pytest.mark.skipif(os.name != "posix", reason="POSIX signal handling")
def test_term_resistant_child_cancellation_escalates_promptly(tmp_path):
    started = time.monotonic()
    result = run_child(tmp_path,
        "import signal,time; signal.signal(signal.SIGTERM,signal.SIG_IGN); time.sleep(10)", timeout=.2)
    assert not result.completed
    assert time.monotonic()-started < .8


def test_late_cancel_overrides_overflow_during_cleanup(tmp_path, monkeypatch):
    import io
    import sonari.subprocess_runner as runner
    cancel = threading.Event()
    class Proc:
        pid = 4242
        returncode = 0
        stdin = io.BytesIO()
        stdout = io.BytesIO(b"overflow")
        stderr = io.BytesIO()
        def poll(self): return 0
        def wait(self, timeout=None):
            cancel.set()
            return 0
    monkeypatch.setattr(runner, "_signal_group", lambda *args, **kwargs: None)
    result = runner.run_process(["inert"], input_bytes=b"", cwd=str(tmp_path), env={},
        deadline=time.monotonic()+1, cancel=cancel, max_output_bytes=1, popen=lambda *a, **kw: Proc())
    assert not result.completed and result.reason == "cancel"


def test_closed_child_stdin_cannot_hide_small_slice_in_a_write_buffer(tmp_path):
    """Synchronize a real peer close before feeding a slice smaller than one buffer."""
    def spawn(*args, **kwargs):
        child = subprocess.Popen(*args, **kwargs)
        assert child.stdout.readline() == b"ready\n"
        return child
    result = run_child(tmp_path,
        "import os,time; os.close(0); print('ready',flush=True); time.sleep(.05); print('partial answer')",
        text=b"whole slice", popen=spawn)
    assert not result.completed and result.reason == "error"
