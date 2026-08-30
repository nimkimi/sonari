# tests/test_doctor_fault_log.py
from unittest import mock

from sonari import cli
from tests._fakeplatform import fake_platform, FakeSupervisor, FakeHotkey


def _row(tmp_path, contents=None):
    log = tmp_path / "faulthandler.log"
    if contents is not None:
        log.write_text(contents, encoding="utf-8")
    pb = fake_platform(supervisor=FakeSupervisor(), hotkey=FakeHotkey())
    with mock.patch.object(cli, "_platform", lambda: pb), \
         mock.patch("sonari.paths.FAULTLOG_PATH", log), \
         mock.patch("sonari.client.send", return_value={"ok": True}):
        return {n: (ok, d) for n, ok, d in cli.doctor.doctor()}["fault log"]


def test_no_log_is_clean(tmp_path):
    ok, detail = _row(tmp_path)
    assert ok is True and "no crash" in detail


def test_armed_line_only_is_clean(tmp_path):
    ok, _ = _row(tmp_path, "=== faulthandler armed: pid 42 ===\n")
    assert ok is True


def test_a_dump_after_the_armed_line_is_reported(tmp_path):
    ok, detail = _row(tmp_path,
                      "=== faulthandler armed: pid 42 ===\n"
                      "Current thread 0x00007ff8 (most recent call first):\n"
                      '  File "tts.py", line 194 in speak\n')
    assert ok is False
    assert "crash" in detail


def test_fault_log_survives_invalid_utf8_bytes_in_the_crash_body(tmp_path):
    """errors='replace' substitutes invalid bytes rather than raising -- a
    genuinely non-UTF8 crash body (e.g. a truncated multi-byte sequence in a
    native traceback) must still be READ and reported as a crash, not
    swallowed as 'unreadable'."""
    log = tmp_path / "faulthandler.log"
    log.write_bytes(
        b"=== faulthandler armed: pid 42 ===\n"
        b"Current thread \xff\xfe garbled:\n"
    )
    pb = fake_platform(supervisor=FakeSupervisor(), hotkey=FakeHotkey())
    with mock.patch.object(cli, "_platform", lambda: pb), \
         mock.patch("sonari.paths.FAULTLOG_PATH", log), \
         mock.patch("sonari.client.send", return_value={"ok": True}):
        ok, detail = {n: (ok, d) for n, ok, d in cli.doctor.doctor()}["fault log"]
    assert ok is False, detail
    assert "crash" in detail, detail
    assert "unreadable" not in detail, detail


def test_fault_log_crash_detection_uses_maxsplit_two_not_three(tmp_path):
    """With <=2 '===' markers the two maxsplit values are indistinguishable
    (every OTHER fault-log test). A THIRD marker in the body makes maxsplit=2
    and maxsplit=3 genuinely diverge in the resulting ok value."""
    ok, detail = _row(tmp_path, "=== faulthandler armed: pid 1 ===\n===\n")
    assert ok is False, detail
    assert "crash" in detail, detail
