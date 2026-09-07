"""STATUS carries keepalive state; doctor renders it as a row that only fails
on 'degraded' (idle/hold/disabled are all healthy-by-policy)."""
from unittest import mock

from sonari import cli
from sonari.protocol import PROTOCOL_VERSION, MsgType
from tests._fakeplatform import fake_platform, FakeSupervisor, FakeHotkey
from tests.daemon_helpers import make_daemon
from tests.test_keepalive_manager import FakeProc, FakeTimer


def _msg(t, session="s1", **kw):
    m = {"v": PROTOCOL_VERSION, "type": t, "session": session}
    m.update(kw)
    return m


def test_status_reply_carries_keepalive_state():
    daemon, queue, speaker, sessions, config = make_daemon(foreground=None)
    daemon.keepalive._popen = lambda cmd: FakeProc(cmd)
    daemon.keepalive._timer_factory = FakeTimer
    reply = daemon.handle_message(_msg(MsgType.STATUS))
    assert reply["keepalive"] == "idle"
    daemon.handle_message(_msg(MsgType.SESSION_START))
    reply = daemon.handle_message(_msg(MsgType.STATUS))
    assert reply["keepalive"] == "running"


def test_doctor_row_ok_for_policy_states_fail_for_degraded():
    from sonari.cli.doctor import _keepalive_row
    assert _keepalive_row({"keepalive": "running"}) == ("keepalive", True, "running")
    assert _keepalive_row({"keepalive": "idle"}) == ("keepalive", True, "idle")
    assert _keepalive_row({"keepalive": "hold"}) == ("keepalive", True, "hold")
    assert _keepalive_row({"keepalive": "disabled"}) == ("keepalive", True, "disabled")
    name, ok, detail = _keepalive_row({"keepalive": "degraded"})
    assert (name, ok) == ("keepalive", False)
    assert "degraded" in detail
    name, ok, detail = _keepalive_row({})
    assert (name, ok) == ("keepalive", False)     # old daemon / no field = surface it


def test_unreachable_daemon_row_reads_as_no_state_not_a_python_error():
    """The exact scenario doctor exists for: the daemon is DOWN. STATUS raises,
    so the keepalive row must still find a dict to read — an unbound `st` here
    rendered "error: cannot access local variable 'st'", which _cmd_doctor
    PRINTS as this row's detail. The spoken verdict names only the failing
    check, so an eyes-free user hears "1 check failed: keepalive" and the
    Python traceback text sits on a screen he is not reading."""
    with mock.patch("sonari.client.send", side_effect=OSError("down")):
        pb = fake_platform(supervisor=FakeSupervisor(), hotkey=FakeHotkey())
        with mock.patch.object(cli, "_platform", lambda: pb):
            rows = cli.doctor.doctor()
    assert [r for r in rows if r[0] == "keepalive"] == [
        ("keepalive", False, "daemon reported no keepalive state")]


def test_keepalive_fails_on_a_player_older_than_305s():
    """Each player plays 300s and its successor is armed at 295s, so no live
    player may ever be older than 305s. Older means the chain stalled -- a
    state status() reports as "running"."""
    from sonari.cli.doctor import _keepalive_row

    name, ok, detail = _keepalive_row(
        {"keepalive": "running", "keepalive_oldest_player_age_s": 900.0})
    assert (name, ok) == ("keepalive", False)
    assert "overlap chain stalled" in detail
    assert "sonari keepalive off" in detail
    assert "15 minutes" in detail, detail


def test_keepalive_stays_green_inside_the_overlap_invariant():
    from sonari.cli.doctor import _keepalive_row

    assert _keepalive_row(
        {"keepalive": "running",
         "keepalive_oldest_player_age_s": 120.0})[1] is True


def test_stalled_chain_names_the_oldest_player_with_a_plural_minute():
    """Owner ruling 2026-08-30 (rewording): 'the same silent player' ->
    'the oldest silent player' -- the row names WHICH player stalled the
    chain, not that it is identical to some other one. Minutes is always
    plural here: the threshold (305s) already exceeds one minute, so a
    stalling player is never one minute old."""
    from sonari.cli.doctor import _keepalive_row

    _, ok, detail = _keepalive_row(
        {"keepalive": "running", "keepalive_oldest_player_age_s": 400.0})
    assert ok is False
    assert detail.startswith(
        "the oldest silent player has held the audio device for 6 minutes")


def test_keepalive_stays_green_exactly_at_the_max_player_age_boundary():
    """KEEPALIVE_MAX_PLAYER_AGE_S is exactly 305.0s -- existing tests use 120
    and 900, far from the boundary, so a flipped operator (>=) or a shifted
    constant survives them both."""
    from sonari.cli.doctor import _keepalive_row

    assert _keepalive_row(
        {"keepalive": "running",
         "keepalive_oldest_player_age_s": 305.0})[1] is True


def test_the_threshold_is_the_overlap_invariant_and_not_a_free_number():
    """The two tests above pin only the (120, 900) window, so 305 -> 500 passes
    them both. The threshold is not a tuning knob: it is exactly the ceiling
    the chain's own geometry guarantees, SILENCE_S + OVERLAP_S. If either
    constant moves, the doctor row's literal must move with it, and this is
    what says so.

    Asserted here rather than derived in doctor.py on purpose. cli/doctor.py
    importing sonari.daemon.keepalive would execute sonari/daemon/__init__.py,
    which imports the whole host -- measured at +15.6 ms and +31 modules on
    every `sonari doctor`, to read two floats. The test can pay that; the CLI
    should not."""
    from sonari.cli.doctor import KEEPALIVE_MAX_PLAYER_AGE_S
    from sonari.daemon.keepalive import SILENCE_S, KeepAliveManager

    assert KEEPALIVE_MAX_PLAYER_AGE_S == SILENCE_S + KeepAliveManager.OVERLAP_S


def test_keepalive_stall_message_is_exact_for_a_900s_stall():
    """Pins the row's whole spoken sentence byte-for-byte at a value chosen
    to expose two separate arithmetic mistakes at once: 900 // 60 (15) and
    900 // 61 (14) disagree, so a wrong divisor changes the number the owner
    hears; and the trailing 'Run: sonari keepalive off, then sonari
    keepalive on.' is the literal restart command he is meant to type, not
    decoration -- a corrupted copy of it is a real defect, not cosmetic."""
    from sonari.cli.doctor import _keepalive_row

    row = _keepalive_row(
        {"keepalive": "running", "keepalive_oldest_player_age_s": 900.0})
    assert row == ("keepalive", False,
                    "the oldest silent player has held the audio device for "
                    "15 minutes - the overlap chain stalled and Bluetooth "
                    "clipping will come back. Run: sonari keepalive off, "
                    "then sonari keepalive on.")


def test_stall_message_pins_the_first_reachable_minute_count():
    """red-probe: characterization -- the row only fires for age >
    KEEPALIVE_MAX_PLAYER_AGE_S (305.0s), so `minutes = int(age // 60)` can
    never be smaller than 5 -- every age in (305.0, 360.0) floors to 5. That
    makes 5 the guard's own boundary: the smallest 'minutes' the row can
    ever say, and proof the row's singular ('1 minute') wording is
    unreachable, not merely untested. This passes against base source
    c5717f1 (the sentence is unchanged there for every reachable case,
    which is exactly the point) and is a deliberate characterization pin,
    not a hollow test. Pins the whole sentence at that floor so a divisor
    or guard-comparison regression that let a smaller count through would
    fail here."""
    from sonari.cli.doctor import _keepalive_row

    row = _keepalive_row(
        {"keepalive": "running", "keepalive_oldest_player_age_s": 305.5})
    assert row == ("keepalive", False,
                    "the oldest silent player has held the audio device for "
                    "5 minutes - the overlap chain stalled and Bluetooth "
                    "clipping will come back. Run: sonari keepalive off, "
                    "then sonari keepalive on.")
