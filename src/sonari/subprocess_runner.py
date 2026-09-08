"""Bounded CLI I/O. A worker owns all pipes and always reaps its direct child."""
from __future__ import annotations

from dataclasses import dataclass
import os
import signal
import subprocess
import threading
import time

MAX_INPUT_BYTES = 128 * 1024
MAX_OUTPUT_BYTES = 512 * 1024
MAX_FINAL_BYTES = 16 * 1024


@dataclass(frozen=True)
class ProcessResult:
    completed: bool
    stdout: bytes = b""
    stderr: bytes = b""
    returncode: int | None = None
    reason: str = ""


def _signal_group(proc, force=False):
    # The session ID is the original child's PID, even after that child exits.
    # getpgid(pid) would miss descendants holding inherited pipes in that case.
    if os.name == "posix":
        try:
            os.killpg(proc.pid, signal.SIGKILL if force else signal.SIGTERM)
            return
        except OSError:
            pass
    try:
        proc.kill() if force else proc.terminate()
    except OSError:
        pass


def run_process(argv, *, input_bytes, cwd, env, deadline, cancel=None,
                max_input_bytes=MAX_INPUT_BYTES, max_output_bytes=MAX_OUTPUT_BYTES,
                popen=subprocess.Popen):
    """Drain stdout/stderr while feeding stdin, under one absolute deadline.

    A nonzero exit is completed; each adapter decides whether its output is useful.
    Cancellation, byte overflow and timeout can never publish partial success.
    Unbuffered binary pipes avoid Python stream locks during bounded cleanup.
    """
    if len(input_bytes) > max_input_bytes:
        return ProcessResult(False, reason="input_limit")
    if cancel is not None and cancel.is_set():
        return ProcessResult(False, reason="cancel")
    if time.monotonic() >= deadline:
        return ProcessResult(False, reason="timeout")
    try:
        proc = popen(argv, cwd=cwd, env=env, stdin=subprocess.PIPE,
                     stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                     bufsize=0, start_new_session=True)
    except (OSError, ValueError):
        return ProcessResult(False, reason="unavailable")

    lock = threading.Lock()
    overflow = threading.Event()
    io_error = threading.Event()
    chunks = [bytearray(), bytearray()]
    size = 0

    def drain(pipe, index):
        nonlocal size
        try:
            while True:
                block = pipe.read(8192)
                if not block:
                    break
                with lock:
                    remaining = max(0, max_output_bytes-size)
                    chunks[index].extend(block[:remaining])
                    size += len(block)
                    if size > max_output_bytes:
                        overflow.set()
                        break
        except (OSError, ValueError):
            io_error.set()
        finally:
            pipe.close()

    def feed():
        try:
            view = memoryview(input_bytes)
            while view:
                written = proc.stdin.write(view[:8192])
                if not written:
                    io_error.set()
                    break
                view = view[written:]
        except (BrokenPipeError, OSError, ValueError):
            # A partial stdin delivery cannot claim coverage of the pinned slice.
            io_error.set()
        finally:
            proc.stdin.close()

    helpers = [threading.Thread(target=drain, args=(proc.stdout, 0), daemon=True),
               threading.Thread(target=drain, args=(proc.stderr, 1), daemon=True),
               threading.Thread(target=feed, daemon=True)]
    def failure_reason():
        if cancel is not None and cancel.is_set():
            return "cancel"
        if overflow.is_set():
            return "overflow"
        if io_error.is_set():
            return "error"
        if time.monotonic() >= deadline:
            return "timeout"
        return ""

    reason = ""
    try:
        for helper in helpers:
            helper.start()
        while True:
            # Observe child/helper completion FIRST. is_alive synchronizes with
            # thread termination, so a completed helper's final error/overflow
            # cannot arrive after the checks that authorize success below.
            completed = proc.poll() is not None and not any(t.is_alive() for t in helpers)
            reason = failure_reason()
            if reason or completed:
                break
            time.sleep(min(.01, max(0, deadline-time.monotonic())))
    finally:
        if reason:
            _signal_group(proc)
            try:
                proc.wait(timeout=.1)
            except subprocess.TimeoutExpired:
                pass
            # Always kill the group, even if its leader already exited on TERM.
            _signal_group(proc, force=True)
        proc.wait()
        for helper in helpers:
            helper.join(timeout=.2)
        for pipe in (proc.stdin, proc.stdout, proc.stderr):
            try:
                pipe.close()
            except (OSError, ValueError):
                pass
    final_reason = failure_reason()
    if final_reason == "cancel" or not reason:
        reason = final_reason
    with lock:
        return ProcessResult(not reason, bytes(chunks[0]), bytes(chunks[1]),
                             proc.returncode, reason)
