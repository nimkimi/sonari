"""D3 fix-waves A, D, and E: who may voice a DEAD session's stream, and how much.

§4d keeps the voice off a dead session's backlog AUTOMATICALLY — keep-going
never adopts one. Three rules compose that, and the whole-branch review plus
its re-review found the seams between them broken in both directions:

1. Automatic flow never adopts dead (T9, `_select_keep_going` — unchanged).
2. A DELIBERATE press may adopt a dead stream and sanctions reading it. Idle
   ⌃⌘W and catch-up delivery (§4f) compose their answer INTO the dead
   destination's own stream; with keep-going refusing it and speaker() None,
   the correct answer was composed and never voiced (WB-C1 CRITICAL, WB-C2).
   Such a press now takes the voice itself and marks the stream consciously
   re-opened.
3. A dead speaker WITHOUT that sanction RELEASES the voice. §4d was
   selection-time only, so a session that died MID-DRAIN was auto-voiced to
   the end of its pile (R-1). Skipping the pop wedges the voice forever
   (probe G); releasing it — `set_speaker(None)`, queue intact — lets the
   bootstrap-from-None path reach a live session, the idiom chooser.py:214
   already uses.

Rule 2's sanction carries a GRAIN, because "may read it" and "how much of it"
are different questions (fix-wave D):

- WHOLE stream, backlog included (the wrinkle, pinned below) when the press is
  a read OF that session: idle ⌃⌘W, ⌃⌘W on a dead speaker, catch-up, and
  navigation — whose seek-and-play clears the queue first, so the whole stream
  IS the requested content (RR-1: rule 3 had silenced it outright).
- ONE front item when the press merely LANDED an answer there because its
  destination falls back to workspace(): the settings readbacks, jump-waiting's
  empty case, the repeat/skip/jump-decision fallbacks, the chooser preview
  (RR-2), the answer-permission approve/deny confirm, and ⌃⌘S-start's
  "Resumed." on a dead MUTED workspace (RR-3/RR-4, fix-wave E). Owner-ruled
  2026-08-15 (wave1-T2), closing the family: the three remaining siblings —
  learn mode and query actions (both `workspace()`-targeted), and re-read
  options (`foreground()`-targeted instead — the different accessor; both of
  its enqueues, the cached-options branch and the "No options right now."
  fallback, are sanctioned) — are wired below too, same grain. A rate nudge
  is not a request to be read a closed session's pile, and neither is
  un-muting one.

Wave1-T4 item E, same day: T2's implementer found, but deliberately left out
of scope, one more single-item site one level down — the learn-mode idle
auto-exit (`_learn_mode_expired`) enqueues its own LEARN_OFF, separately from
the manual toggle T2 just wired, and had the identical `workspace()`-falls-
back gap. Wired below too, same grain, same day.
"""
import threading

from sonari import ttyutil
from sonari.protocol import PROTOCOL_VERSION
from sonari.sessions import Identity
from tests.daemon_helpers import make_daemon, inert_speaker_with_interruption


def _liveness(monkeypatch, dead):
    """Fake tty_alive: empty tty -> live (fail-open); else live iff not in `dead`
    (the tests/test_chooser.py idiom). `dead` is mutated in place by the
    mid-drain tests, so a terminal can close between two speak-loop turns."""
    monkeypatch.setattr(ttyutil, "tty_alive",
                        lambda tty: True if not tty else tty not in dead)


def _ident(sessions, sid, tty):
    sessions.set_identity(sid, Identity(term_program="Apple_Terminal", tty=tty))


def _msg(t, session, **kw):
    return {"v": PROTOCOL_VERSION, "type": t, "session": session, **kw}


def _drain(daemon, n):
    for _ in range(n):
        daemon._speak_loop_once()


def _fake_learn_timer(monkeypatch):
    """Replace threading.Timer with a no-real-thread fake (test_teaching.py's
    own pattern): .fn() fires the idle callback synchronously, so item E's
    120s idle auto-exit is testable without waiting or leaving a live daemon
    timer running past the test."""
    class _FakeTimer:
        def __init__(self, interval, fn):
            self.interval = interval
            self.fn = fn
            self.daemon = False

        def start(self):
            pass

        def cancel(self):
            pass

    monkeypatch.setattr(threading, "Timer", _FakeTimer)


def _dead_workspace(monkeypatch, folder="web", tty="/dev/ttysW"):
    """A one-session fleet whose workspace terminal is gone and whose voice is
    idle — the exact WB-C1/WB-C2 conjunction (a crashed terminal plus the other
    session ending normally, the morning-after fleet state D3 targets)."""
    dead = {tty}
    _liveness(monkeypatch, dead)
    daemon, queue, speaker, sessions, config = make_daemon(foreground=None)
    sessions.register("ws", cwd="/x/" + folder)
    sessions.set_foreground("ws")
    _ident(sessions, "ws", tty)                  # its captured node no longer exists
    sessions.set_speaker(None)                   # the voice is idle (legitimate post-SP3)
    assert sessions.liveness("ws") == "dead"
    return daemon, speaker, sessions


# --- WB-C1 (CRITICAL): the idle where-am-I readout on a dead workspace ---
def test_idle_whereami_on_a_dead_workspace_is_voiced(monkeypatch):
    """The P2 recipe. The readout composes correctly (Task 5 marks it ", closed")
    and lands in the workspace stream because speaker() is None — but T9 taught
    keep-going to skip dead streams, so it sat there forever: no speech, no
    tone, nothing, from the product's primary status verb."""
    daemon, speaker, sessions = _dead_workspace(monkeypatch)
    daemon.handle_message(_msg("where_am_i", "ws"))
    _drain(daemon, 5)
    assert "Nothing playing. Keyboard: web 1, closed." in speaker.spoken


# --- the sanctioned-drain wrinkle: the deliberate read is the WHOLE stream ---
def test_sanctioned_dead_read_also_drains_that_stream_s_backlog(monkeypatch):
    """Consciously pinned (WB-C1's "wrinkle"): the press re-opened THIS stream on
    purpose, so the backlog already sitting in it is read too — deliberate
    reading of a closed session's stored pile, exactly what §4f sanctions. It
    re-opens nothing for any OTHER dead stream, and nothing automatic."""
    daemon, speaker, sessions = _dead_workspace(monkeypatch)
    daemon._enqueue("ws", "prose", "backlog one", False)
    daemon._enqueue("ws", "prose", "backlog two", False)
    daemon.handle_message(_msg("where_am_i", "ws"))
    _drain(daemon, 6)
    assert any(s and "backlog one" in s for s in speaker.spoken)
    assert any(s and "backlog two" in s for s in speaker.spoken)
    # Byte-exact (the grammar-v2 reason): the mark precedes the Keyboard clause's
    # own content clause, and the backlog it counts is the backlog just drained.
    assert "Nothing playing. Keyboard: web 1, closed, 2 waiting." in speaker.spoken


# --- WB-C2 (MAJOR): catch-up's sanctioned recovery read, same conjunction ---
def test_catchup_on_a_dead_workspace_with_idle_voice_is_voiced(monkeypatch):
    """§4f: "reading a closed session's pile is a legitimate recovery act...
    catch-up still PROCEEDS." It proceeded silently — `_cue_dest` routes both
    the ack and the render into the dead target's own stream when speaker() is
    None. The frontier work happened and the user heard nothing."""
    daemon, speaker, sessions = _dead_workspace(monkeypatch, folder="myrepo",
                                                tty="/dev/ttysM")
    for i in range(2):
        daemon.history.record("ws", "prose", "line {0}.".format(i))
    daemon.handle_message(_msg("catch_up", "ws"))
    _drain(daemon, 8)
    assert "Catching up 2 items in myrepo. That session closed." in speaker.spoken
    # summarizer=None -> straight to the digest floor; the RENDER must be voiced
    # too, not just the ack (it lands on the same stream one tick later).
    assert any(s and s.startswith("Summary unavailable.") for s in speaker.spoken)


# --- the third deliberate site, forced out by rule 3 (see the module docstring) ---
def test_whereami_on_a_dead_speaker_is_voiced(monkeypatch):
    """The readout about a dead VOICE session lands in that session's own stream,
    so rule 3 would hand the voice back and strand it — WB-C1's silence one
    branch over. ⌃⌘W is exactly when the user is asking about a fleet in this
    state, so the press sanctions the read; "playing, closed" is the answer.
    Task 5's pointer-mark tests pin the string; this pins that it is HEARD."""
    _liveness(monkeypatch, dead={"/dev/ttysA"})
    daemon, queue, speaker, sessions, config = make_daemon(foreground=None)
    sessions.register("api", cwd="/x/api")
    sessions.set_foreground("api")
    sessions.set_speaker("api")
    _ident(sessions, "api", "/dev/ttysA")
    daemon.handle_message(_msg("where_am_i", "api"))
    _drain(daemon, 3)
    assert "Voice and keyboard: api 1, playing, closed." in speaker.spoken


def _dying_fleet(monkeypatch):
    """A live session auto-adopted by keep-going, mid-drain, with a live third
    session holding its own backlog — the shape R-1 measured. Returns the set the
    test mutates to close B's terminal between two turns."""
    dead = set()
    _liveness(monkeypatch, dead)
    daemon, queue, speaker, sessions, config = make_daemon(foreground="A")
    sessions.register("B", cwd="/x/B"); _ident(sessions, "B", "/dev/ttysB")
    sessions.register("C", cwd="/x/C"); _ident(sessions, "C", "/dev/ttysC")
    for i in range(5):
        daemon._enqueue("B", "prose", "b-item-{0}".format(i), False)
    daemon._enqueue("C", "prose", "c-item", False)      # younger -> B is adopted first
    daemon._speak_loop_once()                            # A idle -> adopt B, speak b-item-0
    assert sessions.speaker() == "B"
    assert any(s and "b-item-0" in s for s in speaker.spoken)
    dead.add("/dev/ttysB")                               # the terminal closes MID-READ
    return daemon, speaker, sessions


# --- R-1 (probe H): §4d was selection-time only; a mid-drain death kept reading ---
def test_speaker_dying_mid_drain_is_silenced_and_its_queue_preserved(monkeypatch):
    """Spec §4d promises "a dead session's backlog is never auto-voiced", but the
    guard only ran at SELECTION: once adopted, the pop branch drained the whole
    pile with no liveness re-check — up to the full backlog_cap of 200 items read
    into an empty room. "I closed the terminal while it was still reading to me"
    is the likelier shape than "it was already closed"."""
    daemon, speaker, sessions = _dying_fleet(monkeypatch)
    _drain(daemon, 6)
    for i in range(1, 5):
        assert not any(s and "b-item-{0}".format(i) in s for s in speaker.spoken)
    # The pile is KEPT, not dropped: it stays discoverable via where-am-I (§4a)
    # and readable via catch-up (§4f) — the release silences, it never destroys.
    assert len(daemon._stream("B").queue) == 4
    assert sessions.speaker() == "C"                     # the live fleet keeps flowing
    assert any(s and "c-item" in s for s in speaker.spoken)


# --- R-1 (probe G): the naive "skip the pop" fix WEDGES the voice; release doesn't ---
def test_release_never_wedges_the_voice_on_a_dead_speaker(monkeypatch):
    """Skipping the pop leaves the dead stream non-empty, so _stream_quiescent stays
    False, so the keep-going gate never opens and the voice is stuck on a dead
    session forever while a live one waits. The voice must leave within one turn."""
    daemon, speaker, sessions = _dying_fleet(monkeypatch)
    daemon._speak_loop_once()                            # exactly ONE turn
    assert sessions.speaker() != "B"
    assert not any(s and "b-item-1" in s for s in speaker.spoken)


# --- composition: sanction beats release while it holds, and only while it holds ---
def test_sanctioned_read_survives_until_its_stream_empties_then_releases(monkeypatch):
    """The two halves meet here. A sanctioned dead read must NOT be cut off
    mid-way by rule 3 (it is the deliberate act rule 3 exists to protect), and
    the sanction must not outlive it — one press re-opens one stream once."""
    daemon, speaker, sessions = _dead_workspace(monkeypatch)
    daemon._enqueue("ws", "prose", "backlog one", False)
    daemon._enqueue("ws", "prose", "backlog two", False)
    daemon.handle_message(_msg("where_am_i", "ws"))
    assert sessions.speaker() == "ws"                    # the press took the idle voice
    for _ in range(3):                                   # backlog one, backlog two, readout
        daemon._speak_loop_once()
        assert sessions.speaker() == "ws", "a sanctioned read was cut off mid-pile"
    daemon._speak_loop_once()                            # the tick after it runs dry
    assert sessions.speaker() is None
    assert daemon._deliberate_dead_read is None          # one-shot: never a standing licence


def _seed_transcript(daemon, session="ws"):
    """Three navigable messages in *session*'s stored transcript — what ⌃⌘← is
    for on a closed session: "read me what that session said"."""
    h = daemon.history
    h.record(session, "prose", "hist 0"); h.end_message(session)
    h.record(session, "prose", "hist 1"); h.end_message(session)
    h.record(session, "prose", "hist 2")


# --- RR-1 (CRITICAL): the release silenced NAVIGATION on a dead workspace ---
def test_nav_on_a_dead_workspace_is_voiced(monkeypatch):
    """Nav is the fourth deliberate site, and the only press that TAKES the voice
    itself (crossed nav calls sessions.focus() on the unguarded workspace) rather
    than relying on keep-going adoption. Pre-release it delivered BECAUSE the pop
    had no liveness check; the release closes that gap, so with no sanction here
    the read composes, the voice lands on the dead session, and the next pop
    hands it back — everything strands. §4g rules nav deliberate transcript
    reading, and workspace() stays on a dead session indefinitely (recon §6), so
    this is the morning-after gesture answered by permanent silence.

    Byte-exact against the pre-release measurement at 2bd7c38 (folder cue first,
    then the seek-and-play transcript). (`first` retired in trim wave 2; measured
    list re-derived for `prev`: from the latest, the cursor lands on hist 1.)"""
    daemon, speaker, sessions = _dead_workspace(monkeypatch)
    _seed_transcript(daemon)
    daemon.handle_message(_msg("nav", "ws", to="prev"))
    _drain(daemon, 6)
    assert [s for s in speaker.spoken if s] == ["web.", "hist 1", "hist 2"]


def test_nav_on_a_dead_workspace_cuts_the_live_read_not_the_nav_read(monkeypatch):
    """The second measured variant: a LIVE session holds the voice when ⌃⌘← lands
    on the dead workspace. Post-release both reads were lost — _nav's cancel cut
    the live one and the release dropped the nav one. Base parity is that the
    live read is the one cut (that is what a deliberate jump means) and the nav
    read is delivered; never both-silent. The live session's remaining backlog
    resumes afterwards via keep-going, so nothing is destroyed either.
    (`first` retired in trim wave 2; measured list re-derived for `prev`: from
    the latest, the cursor lands on hist 1.)"""
    _liveness(monkeypatch, dead={"/dev/ttysW"})
    daemon, queue, speaker, sessions, config = make_daemon(foreground=None)
    sessions.register("ws", cwd="/x/web"); _ident(sessions, "ws", "/dev/ttysW")
    sessions.register("S", cwd="/x/api"); _ident(sessions, "S", "/dev/ttysS")
    sessions.set_foreground("ws")                        # workspace() -> the dead session
    sessions.set_speaker("S")                            # ... while a LIVE session speaks
    daemon._enqueue("S", "prose", "s-live-1", False)
    daemon._enqueue("S", "prose", "s-live-2", False)
    daemon._speak_loop_once()
    assert "s-live-1" in speaker.spoken
    _seed_transcript(daemon)
    daemon.handle_message(_msg("nav", "ws", to="prev"))
    _drain(daemon, 8)
    assert [s for s in speaker.spoken if s] == [
        "s-live-1", "web.", "hist 1", "hist 2", "api. s-live-2"]
    assert speaker.cancels == 1                          # _nav cut S; nothing cut the nav read


# --- RR-2: the SINGLE-ITEM grain — an answer is not a request for the pile ---
def test_settings_readback_on_a_dead_workspace_is_voiced_without_its_backlog(monkeypatch):
    """The grain pin. A rate press on the dead conjunction must be HEARD — the
    confirmation targets workspace() unconditionally (W11: the terminal you're at
    hears its own confirmation), and post-T9 nothing adopts that stream, so it was
    composed into silence. But it must be heard ALONE: a settings press is not the
    deliberate "read me that closed session" act ⌃⌘W/⌃⌘L/nav are, so the whole-
    stream wrinkle would turn a rate nudge into an unrequested backlog reading."""
    daemon, speaker, sessions = _dead_workspace(monkeypatch)
    daemon._enqueue("ws", "prose", "backlog one", False)
    daemon._enqueue("ws", "prose", "backlog two", False)
    daemon.handle_message(_msg("set_rate", "ws", delta=50))
    _drain(daemon, 6)
    assert "Rate 250." in speaker.spoken
    assert not any(s and "backlog" in s for s in speaker.spoken)
    assert len(daemon._stream("ws").queue) == 2           # kept, never destroyed
    assert sessions.speaker() is None                     # released at the next boundary
    assert daemon._deliberate_dead_read is None           # spent by its one item


def test_single_item_grain_never_truncates_a_sanctioned_whole_read(monkeypatch):
    """The two grains compose on one stream. A readback arriving mid-⌃⌘W must not
    narrow the whole read that is already running to a single item — re-sanctioning
    the same stream keeps the WIDER grain."""
    daemon, speaker, sessions = _dead_workspace(monkeypatch)
    daemon._enqueue("ws", "prose", "backlog one", False)
    daemon._enqueue("ws", "prose", "backlog two", False)
    daemon.handle_message(_msg("where_am_i", "ws"))        # whole sanction
    daemon._speak_loop_once()                              # the readout
    daemon.handle_message(_msg("set_rate", "ws", delta=50))  # single, mid-drain
    _drain(daemon, 6)
    assert any(s and "backlog one" in s for s in speaker.spoken)
    assert any(s and "backlog two" in s for s in speaker.spoken)
    assert "Rate 250." in speaker.spoken


def test_a_readback_never_parks_the_voice_on_a_dead_muted_workspace(monkeypatch):
    """Anti-wedge (probe G's shape, one grain over). The single-item sanction takes
    the IDLE voice, so claiming it for a dead MUTED workspace would park it on a
    stream with nothing voiceable while live sessions wait. A muted workspace has
    nothing voiceable whether it is live or dead: the sanction must never make a
    dead stream more audible than the same stream would be alive.

    (Owner ruling D1 rewrote half the original reasoning here, which was that "a
    stopped stream never reaches the pop boundary at all — the held branch
    returns above it — so it would strand there forever". A dead stopped speaker
    now DOES reach it and rule 3 releases the voice, so the wedge is no longer
    literal; the unvoiceable-mute line above is what still forbids the take, and
    it is what this test asserts. Assertions unchanged.)"""
    _liveness(monkeypatch, dead={"/dev/ttysW"})
    daemon, queue, speaker, sessions, config = make_daemon(foreground=None)
    sessions.register("ws", cwd="/x/web"); _ident(sessions, "ws", "/dev/ttysW")
    sessions.register("L", cwd="/x/live"); _ident(sessions, "L", "/dev/ttysL")
    sessions.set_foreground("ws")
    sessions.set_speaker(None)
    daemon._stream("ws").stopped = True                   # muted AND dead
    daemon._enqueue("L", "prose", "l-item", False)
    daemon.handle_message(_msg("set_rate", "ws", delta=50))
    _drain(daemon, 4)
    assert sessions.speaker() == "L"
    assert any(s and "l-item" in s for s in speaker.spoken)


# --- RR-2: one representative per remaining site family ---
def test_verbosity_confirmation_on_a_dead_workspace_is_voiced(monkeypatch):
    daemon, speaker, sessions = _dead_workspace(monkeypatch)
    daemon.handle_message(_msg("cycle_verbosity", "ws"))
    _drain(daemon, 3)
    assert "Verbosity medium." in speaker.spoken


def test_jump_waiting_empty_case_on_a_dead_workspace_is_voiced(monkeypatch):
    daemon, speaker, sessions = _dead_workspace(monkeypatch)
    daemon.handle_message(_msg("jump_waiting", "ws"))
    _drain(daemon, 3)
    assert "No session waiting." in speaker.spoken


def test_repeat_last_on_a_dead_workspace_is_voiced(monkeypatch):
    daemon, speaker, sessions = _dead_workspace(monkeypatch)
    daemon._last_utterance = ("the last line.", None)
    daemon.handle_message(_msg("repeat_last", "ws"))
    _drain(daemon, 3)
    assert "the last line." in speaker.spoken


def test_skip_pile_empty_cue_on_a_dead_workspace_is_voiced(monkeypatch):
    daemon, speaker, sessions = _dead_workspace(monkeypatch)
    daemon.handle_message(_msg("skip_pile", "ws"))
    _drain(daemon, 3)
    assert "Nothing to skip." in speaker.spoken


def test_skip_pile_empty_cue_on_a_dead_workspace_keeps_its_backlog_unread(monkeypatch):
    # RR-2 grain, made observable: the sibling test above never pre-seeds a
    # backlog, so it can't tell single-item from whole-stream drain. Pre-seed
    # one here -- the "Nothing to skip." cue must be the ONLY thing voiced;
    # the dead workspace's own backlog must stay in its queue, unread.
    daemon, speaker, sessions = _dead_workspace(monkeypatch)
    daemon._enqueue("ws", "prose", "backlog one", False)
    daemon._enqueue("ws", "prose", "backlog two", False)
    daemon.handle_message(_msg("skip_pile", "ws"))
    _drain(daemon, 6)
    assert "Nothing to skip." in speaker.spoken
    assert not any(s and "backlog" in s for s in speaker.spoken)
    assert len(daemon._stream("ws").queue) == 2


def test_skip_pile_confirmation_on_a_different_dead_speaker_keeps_its_backlog_unread(monkeypatch):
    # T6 finding 8's cross-session routing: when the piled TARGET diverges
    # from the current SPEAKER, the "Skipping N items..." confirmation lands
    # on the (innocent) speaker's own stream instead -- and if THAT speaker
    # is itself dead with its own separate backlog, the RR-2 single-item
    # grain must still hold: voice the confirmation, leave its backlog alone.
    _liveness(monkeypatch, dead={"/dev/ttysS"})
    daemon, queue, speaker, sessions, config = make_daemon(foreground=None)
    sessions.register("ws", cwd="/x/ws")
    sessions.set_foreground("ws")
    sessions.register("spk", cwd="/x/spk")
    _ident(sessions, "spk", "/dev/ttysS")             # spk's captured node no longer exists
    sessions.set_speaker("spk")                       # diverged: voice is on the dead spk
    assert sessions.liveness("spk") == "dead"
    daemon.history.record("ws", "prose", "piled line")   # ws has an unheard pile
    daemon._enqueue("spk", "prose", "backlog one", False)
    daemon._enqueue("spk", "prose", "backlog two", False)
    daemon.handle_message(_msg("skip_pile", "ws"))
    _drain(daemon, 8)
    assert any(s and s.startswith("Skipping") for s in speaker.spoken)
    assert not any(s and "backlog" in s for s in speaker.spoken)
    assert len(daemon._stream("spk").queue) == 2


def test_jump_decision_miss_on_a_dead_workspace_is_voiced(monkeypatch):
    daemon, speaker, sessions = _dead_workspace(monkeypatch)
    daemon.handle_message(_msg("jump_decision", "ws"))
    _drain(daemon, 3)
    assert "No decision here." in speaker.spoken


def test_jump_decision_miss_on_a_dead_workspace_keeps_its_backlog_unread(monkeypatch):
    # Same RR-2 grain check as skip_pile's sibling above, for JUMP_DECISION's
    # own miss cue.
    daemon, speaker, sessions = _dead_workspace(monkeypatch)
    daemon._enqueue("ws", "prose", "backlog one", False)
    daemon._enqueue("ws", "prose", "backlog two", False)
    daemon.handle_message(_msg("jump_decision", "ws"))
    _drain(daemon, 6)
    assert "No decision here." in speaker.spoken
    assert not any(s and "backlog" in s for s in speaker.spoken)
    assert len(daemon._stream("ws").queue) == 2


def test_chooser_preview_fallback_on_a_dead_workspace_is_voiced(monkeypatch):
    """_deliver_preview's playable-workspace leg: the browse gesture needs a LIVE
    candidate to open at all, but its preview still falls back to the (dead)
    workspace stream when the voice is idle."""
    _liveness(monkeypatch, dead={"/dev/ttysW"})
    daemon, queue, speaker, sessions, config = make_daemon(foreground=None)
    sessions.register("ws", cwd="/x/web"); _ident(sessions, "ws", "/dev/ttysW")
    sessions.register("api", cwd="/x/api"); _ident(sessions, "api", "/dev/ttysA")
    sessions.set_foreground("ws")
    sessions.set_speaker(None)
    daemon.handle_message(_msg("chooser_step", "ws", direction="next"))
    _drain(daemon, 3)
    assert "2, api." in speaker.spoken


# --- RR-3 (fix-wave E): the eighth single-item site, unnamed anywhere in D's own sweep ---
def test_answer_permission_confirmation_on_a_dead_workspace_is_voiced_without_its_backlog(monkeypatch):
    """approve/deny targets workspace() unconditionally (W6/D7a), with no liveness
    consult on the path — an eyes-free approval on the dead conjunction landed
    (behavior set, event fired) but its confirm stranded: an eyes-free approval
    answered by nothing is WB-C1's own argument for wiring ⌃⌘O, one step
    earlier in the same flow. Same grain as the settings readbacks: at_front is
    already unconditional here (a barge-in cue), so the sanction call only
    needs to arm the mark — confirm heard, backlog kept unread."""
    daemon, speaker, sessions = _dead_workspace(monkeypatch)
    daemon._enqueue("ws", "prose", "backlog one", False)
    daemon._enqueue("ws", "prose", "backlog two", False)
    daemon._pending_decisions["ws"] = {"event": threading.Event(), "behavior": None}
    daemon.handle_message(_msg("answer_permission", "ws", behavior="allow"))
    _drain(daemon, 6)
    assert "Approved." in speaker.spoken
    assert not any(s and "backlog" in s for s in speaker.spoken)
    assert len(daemon._stream("ws").queue) == 2           # kept, never destroyed
    assert sessions.speaker() is None                     # released at the next boundary
    assert daemon._deliberate_dead_read is None           # spent by its one item


# --- RR-4 (fix-wave E, re-adjudicated): ⌃⌘S-start on a dead MUTED workspace ---
def test_stop_session_resume_on_a_dead_muted_workspace_is_voiced_single_item(monkeypatch):
    """⌃⌘S-start is a fix-wave-A RELEASE regression, not pre-existing (the
    re-review measured it byte-identical to base pre-release): the start branch
    TAKES the voice itself (sessions.set_speaker(fg)), so R-1's release now
    strands "Resumed." the instant it lands on a dead stream. Single-item, not
    the whole-stream restore-base the controller rejected — proven by seeding a
    second item AFTER the press (content arriving right after the un-mute, the
    same outlived-tty shape RR-3/RR-4 both need): a whole mark would keep
    draining ws and never reach L; the single-item mark releases after
    "Resumed." alone, so it goes unheard, kept, and the voice moves on."""
    _liveness(monkeypatch, dead={"/dev/ttysW"})
    daemon, queue, speaker, sessions, config = make_daemon(foreground=None)
    sessions.register("ws", cwd="/x/web"); _ident(sessions, "ws", "/dev/ttysW")
    sessions.register("L", cwd="/x/live"); _ident(sessions, "L", "/dev/ttysL")
    sessions.set_foreground("ws")
    sessions.set_speaker(None)
    daemon._stream("ws").stopped = True                   # muted AND dead
    daemon._enqueue("ws", "prose", "pre-start pile", False)
    daemon._enqueue("L", "prose", "l-item", False)
    daemon.handle_message(_msg("stop_session", "ws"))
    daemon._enqueue("ws", "prose", "fresh output after unmute", False)
    _drain(daemon, 6)
    assert "Resumed." in speaker.spoken
    assert not any(s and "pre-start pile" in s for s in speaker.spoken)
    assert not any(s and "fresh output" in s for s in speaker.spoken)
    assert sessions.speaker() == "L"                      # released, not wedged
    assert any(s and "l-item" in s for s in speaker.spoken)
    assert daemon._deliberate_dead_read is None           # spent by its one item


# --- T2 (wave1 safety-net closure, owner-ruled 2026-08-15): the three
# remaining family sites — learn mode, query actions, re-read options ---
def test_learn_mode_toggle_on_a_dead_workspace_is_voiced(monkeypatch):
    """teaching.py on_learn_mode composes LEARN_ON/OFF into workspace()
    unconditionally, same RR-2 conjunction as the settings readbacks: with the
    voice idle on a dead workspace, the toggle's own confirmation was composed
    and never voiced. Single-item — the toggle answers itself, it is not a
    request to hear the closed session's pile."""
    daemon, speaker, sessions = _dead_workspace(monkeypatch)
    daemon._enqueue("ws", "prose", "backlog one", False)
    daemon._enqueue("ws", "prose", "backlog two", False)
    daemon.handle_message(_msg("learn_mode", "ws"))
    _drain(daemon, 6)
    assert ("Learn mode. Press any Sonari key to hear what it does. "
            "Press the same key again to exit.") in speaker.spoken
    assert not any(s and "backlog" in s for s in speaker.spoken)
    assert len(daemon._stream("ws").queue) == 2            # kept, never destroyed
    assert sessions.speaker() is None                      # released at the next boundary
    assert daemon._deliberate_dead_read is None            # spent by its one item


def test_query_actions_readout_on_a_dead_workspace_is_voiced(monkeypatch):
    """Same conjunction, teaching.py on_query_actions -> QUERY_DEFAULT."""
    daemon, speaker, sessions = _dead_workspace(monkeypatch)
    daemon._enqueue("ws", "prose", "backlog one", False)
    daemon._enqueue("ws", "prose", "backlog two", False)
    daemon.handle_message(_msg("query_actions", "ws"))
    _drain(daemon, 6)
    assert ("Control Command W says where you are. J jumps to a waiting "
            "session. Hold Tab on the chord to browse sessions.") in speaker.spoken
    assert not any(s and "backlog" in s for s in speaker.spoken)
    assert len(daemon._stream("ws").queue) == 2
    assert sessions.speaker() is None
    assert daemon._deliberate_dead_read is None


def test_reread_options_with_a_cached_prompt_on_a_dead_foreground_is_voiced(monkeypatch):
    """decisions.py on_reread_options targets foreground(), not workspace() (the
    different accessor the brief calls out) — the two coincide here because
    _dead_workspace makes one session both. This is its FIRST enqueue: the
    cached-options ('choice' kind) branch."""
    daemon, speaker, sessions = _dead_workspace(monkeypatch)
    daemon._stream("ws").options = "Option 1: Red."
    daemon._enqueue("ws", "prose", "backlog one", False)
    daemon._enqueue("ws", "prose", "backlog two", False)
    daemon.handle_message(_msg("reread_options", "ws"))
    _drain(daemon, 6)
    assert "Option 1: Red." in speaker.spoken
    assert not any(s and "backlog" in s for s in speaker.spoken)
    assert len(daemon._stream("ws").queue) == 2
    assert sessions.speaker() is None
    assert daemon._deliberate_dead_read is None


def test_reread_options_fallback_on_a_dead_foreground_is_voiced(monkeypatch):
    """on_reread_options's SECOND enqueue: the 'No options right now.' fallback
    when nothing is cached and nothing is pending — also a deliberate-press
    answer, also gets the sanction."""
    daemon, speaker, sessions = _dead_workspace(monkeypatch)
    daemon._enqueue("ws", "prose", "backlog one", False)
    daemon._enqueue("ws", "prose", "backlog two", False)
    daemon.handle_message(_msg("reread_options", "ws"))
    _drain(daemon, 6)
    assert "No options right now." in speaker.spoken
    assert not any(s and "backlog" in s for s in speaker.spoken)
    assert len(daemon._stream("ws").queue) == 2
    assert sessions.speaker() is None
    assert daemon._deliberate_dead_read is None


def test_the_three_closing_sites_are_byte_identical_on_a_live_workspace():
    """Live parity, the family's own contract restated by every wired site: the
    sanction returns False on a live session and at_front stays off, so today's
    path is untouched. A pre-existing item stays at the head (never displaced)
    across all four enqueues (learn on, learn off, query, reread fallback)."""
    daemon, queue, speaker, sessions, config = make_daemon(foreground="fg")
    daemon._enqueue("fg", "prose", "earlier item", False)
    daemon.handle_message({"type": "learn_mode"})
    assert queue._items[0].text == "earlier item"
    assert queue._items[-1].text.startswith("Learn mode.")
    daemon.handle_message({"type": "learn_mode"})           # OFF, tidy state
    assert queue._items[0].text == "earlier item"
    assert queue._items[-1].text == "Learn mode off."
    daemon.handle_message({"type": "query_actions"})
    assert queue._items[0].text == "earlier item"
    assert queue._items[-1].text == (
        "Control Command W says where you are. J jumps to a waiting "
        "session. Hold Tab on the chord to browse sessions.")
    daemon.handle_message({"type": "reread_options"})
    assert queue._items[0].text == "earlier item"
    assert queue._items[-1].text == "No options right now."


# --- item E (wave1-T4, found by T2's implementer, deliberately left for a
# separate task): the idle auto-exit's OWN LEARN_OFF is a SEPARATE enqueue,
# one level below the manual toggle T2 just closed above ---
def test_learn_mode_idle_auto_exit_on_a_dead_workspace_is_voiced(monkeypatch):
    """_learn_mode_expired composes LEARN_OFF into workspace() unconditionally,
    the identical RR-2 conjunction as the manual toggle — but it is its own
    enqueue that T2 never touched (out of its scope). The realistic shape:
    learn mode goes on while the workspace is still live, the terminal closes
    (or the voice simply goes idle) before the 120s idle window elapses, and
    the auto-exit's own announcement then lands on a now-dead stream nothing
    adopts. Unheard, this strands more than silence: learn mode changes what
    every key DOES, so a user who never hears the exit believes keys still
    describe themselves, presses one, and it ACTS instead."""
    _fake_learn_timer(monkeypatch)
    dead = set()
    _liveness(monkeypatch, dead)
    daemon, queue, speaker, sessions, config = make_daemon(foreground=None)
    sessions.register("ws", cwd="/x/web")
    sessions.set_foreground("ws")
    _ident(sessions, "ws", "/dev/ttysW")
    daemon.handle_message(_msg("learn_mode", "ws"))        # ON while ws is still LIVE
    assert daemon._learn_mode is True
    _drain(daemon, 3)                                       # the ON announcement is heard live
    assert any(s and s.startswith("Learn mode.") for s in speaker.spoken)
    speaker.spoken.clear()
    sessions.set_speaker(None)                              # the voice goes idle
    dead.add("/dev/ttysW")                                  # ... and the terminal closes
    assert sessions.liveness("ws") == "dead"
    daemon._enqueue("ws", "prose", "backlog one", False)
    daemon._enqueue("ws", "prose", "backlog two", False)
    daemon._learn_timer.fn()                                # the idle timer fires
    _drain(daemon, 6)
    assert daemon._learn_mode is False
    assert "Learn mode off." in speaker.spoken
    assert not any(s and "backlog" in s for s in speaker.spoken)
    assert len(daemon._stream("ws").queue) == 2             # kept, never destroyed
    assert sessions.speaker() is None                       # released at the next boundary
    assert daemon._deliberate_dead_read is None             # spent by its one item


# --- delta review of b894543 (opus seat, N-3): the automatic release and the
#     drop doctrine meet. Rule 3 keeps a dead speaker's pile ("the release
#     silences, it never destroys") because that pile stays discoverable via
#     where-am-I and readable via catch-up. A READ THROUGH THE MUTE is the one
#     kind of queued item that is neither: it is a RENDERING of lines that
#     already live in history, composed for one delivery, and once the voice
#     leaves it nothing can ever deliver it. Navigation re-composes those lines
#     from history and catch-up serves them; ⌃⌘R does NOT (it replays the last
#     completed utterance, never this queue). So it must die with the release,
#     exactly as it dies at the five deliberate movers (playback.voice_leaves)
#     -- otherwise ⌃⌘W counts as "waiting" lines that cannot be spoken. The
#     SECOND half of the rule is the boundary: ONLY the through-mute items go.
#     Rule 3's ordinary pile is preserved, decisions above all (SpeechQueue.
#     enqueue: "Decision items ... are EXEMPT -- never silently dropped"). ---
def test_a_muted_read_ends_when_the_dead_speaker_releases_the_voice(monkeypatch):
    dead = set()
    _liveness(monkeypatch, dead)
    daemon, _, speaker, sessions, _ = make_daemon(foreground="B")
    sessions.register("B", cwd="/x/bravo")
    _ident(sessions, "B", "/dev/ttysB")
    daemon._stream("B").stopped = True                   # ⌃⌘S: B is muted
    for i in range(3):
        daemon.history.record("B", "prose", "old line {0}".format(i))
        daemon.history.end_message("B")
    daemon.history.start_turn("B")
    daemon.history.record("B", "prose", "the newest line")
    daemon.history.end_message("B")
    daemon.handle_message(_msg("nav", "B", to="prev_response"))
    _drain(daemon, 2)                                    # "Oldest response.", "old line 0"
    daemon._enqueue("B", "prose", "ordinary tail", False, forward=True)
    remainder = [it.text for it in daemon._stream("B").queue._items if it.through_mute]
    assert remainder == ["old line 1", "old line 2"], remainder
    assert sessions.speaker() == "B"

    dead.add("/dev/ttysB")                               # the terminal closes MID-READ
    daemon._speak_loop_once()                            # the release turn

    assert sessions.speaker() is None                    # rule 3's release, not a hand-off
    assert [it.text for it in daemon._stream("B").queue._items if it.through_mute] == [], (
        "the muted read's remainder outlived the voice: nothing can deliver it, "
        "but where-am-I still counts it as waiting"
    )
    assert [it.text for it in daemon._stream("B").queue._items
            if not it.through_mute] == ["ordinary tail"], (
        "rule 3: the release silences, it never destroys -- only the through-mute "
        "rendering goes, never the ordinary pile"
    )


# --- Owner ruling D1 (2026-09-06), from OPUS-5: rule 3 was UNREACHABLE for a
#     stopped speaker with an ordinary head. The held branch returned above the
#     pop boundary for ANY stopped speaker, so a speaker that is BOTH dead and
#     muted kept the voice for the whole fleet: ⌃⌘S the session you are hearing,
#     then close its terminal, and every live session is starved indefinitely
#     while nothing is spoken (S8: speaker after 12 turns = B, spoken = []).
#     The hold now yields to death — a stopped speaker holds only while it is
#     ALIVE — and the release's existing boundary still holds: only a
#     through-mute rendering may ever drop, so the ordinary pile survives. ---
def _dead_muted_fleet(monkeypatch):
    """S8's fleet: the voice is on B, B is muted and then its terminal closes,
    and it holds an ORDINARY pile of its own; live C waits with a pile of its
    own.

    The mute is set STRUCTURALLY (st.stopped, no handler), so `voice_state`
    stays `flowing` — this fixture pins the FLOWING variant of the wedge only.
    It is deliberately NOT the "⌃⌘S the session you are hearing, then close its
    terminal" recipe it once claimed to be: dispatching that gesture through the
    handler also sets `voice_state = "quiet-hold"`, which starves the fleet a
    second way (FABLE-1). `_muted_by_hand_then_dead` below drives the handler
    and owns that half; the two must stay distinct or the recipe's own state is
    never exercised."""
    dead = set()
    _liveness(monkeypatch, dead)
    daemon, _, speaker, sessions, _ = make_daemon(foreground="B")
    sessions.register("B", cwd="/x/bravo"); _ident(sessions, "B", "/dev/ttysB")
    sessions.register("C", cwd="/x/charlie"); _ident(sessions, "C", "/dev/ttysC")
    daemon._stream("B").stopped = True                   # ⌃⌘S on the session being heard
    daemon._enqueue("B", "prose", "b one", False)
    daemon._enqueue("B", "prose", "b two", False)
    daemon._enqueue("C", "prose", "c one", False)
    daemon._enqueue("C", "prose", "c two", False)
    assert sessions.speaker() == "B"
    assert not daemon._stream("B").queue.head_through_mute()   # an ORDINARY head
    dead.add("/dev/ttysB")                               # the terminal closes
    return daemon, speaker, sessions


def _pile(daemon, sid="B"):
    return [(it.id, it.text, it.is_decision, it.through_mute)
            for it in daemon._stream(sid).queue._items]


def test_a_dead_and_muted_speaker_hands_the_voice_to_the_live_fleet(monkeypatch):
    """S8. The mute alone is a legitimate hold; the mute plus a closed terminal
    is a wedge — nothing will ever start that stream again, so holding the voice
    there silences every live session in the fleet forever."""
    daemon, speaker, sessions = _dead_muted_fleet(monkeypatch)
    before = _pile(daemon)

    daemon._speak_loop_once()                            # exactly ONE turn
    assert sessions.speaker() != "B", (
        "the voice stayed on a dead+muted speaker: the held branch returned above "
        "the pop boundary, so rule 3's release never ran and the fleet went silent"
    )
    _drain(daemon, 2)
    assert any(s and "c one" in s for s in speaker.spoken)
    assert any(s and "c two" in s for s in speaker.spoken)
    assert not any(s and ("b one" in s or "b two" in s) for s in speaker.spoken), (
        "the mute was broken to voice the dead pile: the release silences B, it "
        "does not read it"
    )
    assert _pile(daemon) == before, (
        "rule 3: the release silences, it never destroys — only a through-mute "
        "rendering may ever drop, and B's pile is ordinary"
    )


def test_the_release_off_a_dead_muted_speaker_keeps_its_queued_decision(monkeypatch):
    """The M2 blast radius, as a pin. A permission ask waiting in the dead+muted
    stream is exactly what must NOT be collateral of the release (SpeechQueue.
    enqueue: "Decision items … are EXEMPT — never silently dropped"), and ⌃⌘W's
    clauses for B must still count it — the readout may not hide the asks that
    matter just because the voice moved on."""
    daemon, speaker, sessions = _dead_muted_fleet(monkeypatch)
    daemon._enqueue("B", "permission", "Allow rm -rf?", True)
    before = _pile(daemon)

    daemon._speak_loop_once()                            # the release turn
    assert sessions.speaker() == "C"
    assert _pile(daemon) == before, "the release destroyed B's queued decision"

    speaker.spoken.clear()
    daemon.handle_message(_msg("where_am_i", "C"))
    _drain(daemon, 4)
    readout = " ".join(s for s in speaker.spoken if s)
    assert "bravo" in readout, readout
    assert ", decision" in readout, readout
    assert ", muted" in readout, readout
    assert "3 waiting" in readout, readout


# --- FABLE-1 (whole-branch review of build/gate-decisions, 2026-09-06): D1
#     un-starved only the FLOWING variant. The ruling's own recipe — "⌃⌘S the
#     session you are hearing, then close its terminal" — goes through the real
#     handler, and that handler ALSO sets the voice-global enum to `quiet-hold`
#     (playback.py's stop fork). D1's release then hands the voice back
#     (set_speaker(None)) but keep-going is gated on `flowing`, so the fleet
#     stayed starved with speaker None and NOTHING spoken, and the next ⌃⌘W
#     inverted into the error tone (control.py's idle branch: no speaker + a
#     muted workspace = "not playable"). SESSION_END already lifts this exact
#     enum for this exact departure (lifecycle.py's F1/M1 lift, which names the
#     trap verbatim); a dead tty is that departure without the message. A mute
#     is a promise to resume — a closed terminal cannot keep it, so it cannot
#     keep the fleet quiet either. ---
def _muted_by_hand_then_dead(monkeypatch, fleet="items"):
    """The HANDLER recipe, not a hand-set flag: ⌃⌘S dispatched through
    handle_message on the session being heard (so voice_state really becomes
    quiet-hold, as it does for the owner's fingers), and only then does B's
    terminal close.

    *fleet* shapes the REST of the fleet, which is the whole variable DELTA-1
    turned on — the lift hands the voice back either way, but only a session
    with something to say gives it anywhere to LAND:

    - "items" — live C waits with an ordinary pile of its own (FABLE-1's own
      recipe, unchanged: keep-going adopts C and the fleet is fed).
    - "idle"  — C is registered and live but has nothing queued.
    - "solo"  — B is the whole fleet.

    The last two are the COMMON morning-after shape (a quiet fleet), and they
    are the shapes where the released voice stays None with the workspace still
    pointing at the stopped, closed session.
    """
    dead = set()
    _liveness(monkeypatch, dead)
    daemon, _, speaker, sessions, _ = make_daemon(foreground="B")
    sessions.register("B", cwd="/x/bravo"); _ident(sessions, "B", "/dev/ttysB")
    if fleet != "solo":
        sessions.register("C", cwd="/x/charlie"); _ident(sessions, "C", "/dev/ttysC")
    daemon._enqueue("B", "prose", "b one", False)
    daemon._enqueue("B", "prose", "b two", False)
    if fleet == "items":
        daemon._enqueue("C", "prose", "c one", False)
        daemon._enqueue("C", "prose", "c two", False)
    assert sessions.speaker() == "B"
    daemon.handle_message(_msg("stop_session", "B"))     # ⌃⌘S, the real gesture
    assert daemon.voice_state == "quiet-hold"
    _drain(daemon, 1)                                    # its receipt: "Stopped."
    assert speaker.spoken == ["Stopped."], speaker.spoken
    speaker.spoken.clear()
    dead.add("/dev/ttysB")                               # ... then the terminal closes
    return daemon, speaker, sessions


def test_the_muted_speakers_dead_tty_lifts_quiet_hold_and_feeds_the_fleet(monkeypatch):
    """The recipe end to end. The departure of the muted speaker is what
    SESSION_END lifts `quiet-hold` for; a closed terminal is the same departure,
    so the voice must reach the live fleet instead of holding a corpse quiet."""
    daemon, speaker, sessions = _muted_by_hand_then_dead(monkeypatch)
    before = _pile(daemon)

    _drain(daemon, 4)

    assert daemon.voice_state == "flowing", (
        "quiet-hold outlived the muted speaker it was promised for: the enum "
        "stays set with _speaker now None, so keep-going is skipped forever"
    )
    assert sessions.speaker() == "C", sessions.speaker()
    assert "Resumed." in speaker.spoken, speaker.spoken
    assert any(s and "c one" in s for s in speaker.spoken), speaker.spoken
    assert any(s and "c two" in s for s in speaker.spoken), speaker.spoken
    assert not any(s and ("b one" in s or "b two" in s) for s in speaker.spoken), (
        "the mute was broken to voice the dead pile: the lift releases the "
        "VOICE, it never reads the session that was muted"
    )
    assert _pile(daemon) == before, (
        "rule 3: the release silences, it never destroys — B's pile is ordinary"
    )


def test_where_am_i_after_the_recipe_still_speaks_instead_of_error_toning(monkeypatch):
    """The primary status verb must never invert into a tone. Before the lift,
    the recipe left speaker None with the workspace muted, so ⌃⌘W's idle branch
    found nothing playable and answered the owner's "where am I?" with the error
    earcon and total silence.

    SHAPE COVERED: the fleet where ANOTHER session has items, so the lift's
    keep-going adopts it and the press finds a speaker. The idle-fleet shapes —
    where the voice is legitimately still None when the press lands — are
    DELTA-1's, pinned below."""
    daemon, speaker, sessions = _muted_by_hand_then_dead(monkeypatch)
    _drain(daemon, 4)
    speaker.spoken.clear()
    speaker.earcons.clear()

    daemon.handle_message(_msg("where_am_i", "C"))
    _drain(daemon, 4)

    readout = " ".join(s for s in speaker.spoken if s)
    assert "bravo" in readout, readout
    assert ", closed" in readout, readout
    assert "error" not in speaker.earcons, (
        "⌃⌘W answered with the error tone: speaker None + a muted workspace read "
        "as 'nothing playable', so the readout was never composed"
    )


# --- DELTA-1 (whole-branch delta review of build/gate-decisions, 2026-09-06).
#     FABLE-1's fix closed the inversion only where ANOTHER session had items to
#     adopt: the lift releases the voice, keep-going lands on C, and the press
#     finds a speaker. On a QUIET fleet — C registered but idle, or B alone —
#     there is nothing to adopt, so the released voice stays None with the
#     workspace still on the stopped, closed session, and ⌃⌘W's idle branch
#     called that "not playable" and toned. That is the common morning-after
#     shape, and it is the exact inversion FABLE-1 named, one fleet over.
#
#     The idle branch's premise ("a muted workspace has nothing voiceable") is
#     true only while the mute can still be lifted. `_pop_held_control_cue`
#     scans every STOPPED stream before the speaker is even resolved, so a
#     control cue composed into a dead+muted workspace is voiced with speaker
#     None — and a closed terminal can never keep the mute's promise to resume.
#     A LIVE muted workspace still tones (tests/test_chooser.py's
#     test_commit_onto_muted_no_active_reports_via_where_am_i is that boundary):
#     it can be brought back with ⌃⌘S, so "muted, nothing to play" is honest
#     there. ---
_DELTA1_READOUT = "Nothing playing. Keyboard: bravo 1, closed, muted, 2 waiting."


def test_where_am_i_on_a_solo_dead_muted_fleet_speaks_instead_of_toning(monkeypatch):
    """B is the whole fleet. Nothing to adopt, so the released voice is still
    None when the press lands — and the answer to "where am I?" is a readout of
    exactly where he is, not a tone."""
    daemon, speaker, sessions = _muted_by_hand_then_dead(monkeypatch, fleet="solo")
    _drain(daemon, 4)
    # The precondition the whole shape rests on: the lift ran (flowing again),
    # handed the voice back, and had nowhere to land, so it stayed wordless.
    assert daemon.voice_state == "flowing", daemon.voice_state
    assert sessions.speaker() is None, sessions.speaker()
    assert speaker.spoken == [], speaker.spoken
    speaker.earcons.clear()

    daemon.handle_message(_msg("where_am_i", "B"))
    _drain(daemon, 4)

    assert speaker.spoken == [_DELTA1_READOUT], speaker.spoken
    assert speaker.earcons == [], (
        "⌃⌘W inverted into the error tone on the commonest fleet shape: the "
        "idle branch read a DEAD muted workspace as unvoiceable, but the held "
        "control-cue scan reaches every stopped stream with speaker None"
    )


def test_where_am_i_on_an_idle_fleet_speaks_the_quiet_map_instead_of_toning(monkeypatch):
    """Same press, one live-but-idle session alongside. The map's positive
    'All quiet.' is what a quiet fleet is FOR — it must not be replaced by a
    tone that says nothing at all."""
    daemon, speaker, sessions = _muted_by_hand_then_dead(monkeypatch, fleet="idle")
    _drain(daemon, 4)
    assert daemon.voice_state == "flowing", daemon.voice_state
    assert sessions.speaker() is None, sessions.speaker()
    assert speaker.spoken == [], speaker.spoken
    speaker.earcons.clear()

    daemon.handle_message(_msg("where_am_i", "B"))
    _drain(daemon, 4)

    assert speaker.spoken == [_DELTA1_READOUT + " All quiet."], speaker.spoken
    assert speaker.earcons == [], speaker.earcons


def test_two_where_am_i_presses_on_an_idle_fleet_both_answer_and_free_the_voice(monkeypatch):
    """The press takes a WHOLE dead-read mark on a stream that is dead, muted
    and ordinary-headed — the exact unprogressable state OPUS-2 taught the mark
    to expire on. So the second press must answer as fully as the first, and the
    fleet must still be reachable afterwards: a session that speaks up later is
    voiced, not starved behind a standing mark."""
    daemon, speaker, sessions = _muted_by_hand_then_dead(monkeypatch, fleet="idle")
    _drain(daemon, 4)
    before = _pile(daemon)
    speaker.spoken.clear()
    speaker.earcons.clear()

    daemon.handle_message(_msg("where_am_i", "B"))
    _drain(daemon, 4)
    daemon.handle_message(_msg("where_am_i", "B"))
    _drain(daemon, 4)

    readout = _DELTA1_READOUT + " All quiet."
    assert speaker.spoken == [readout, readout], speaker.spoken
    assert speaker.earcons == [], speaker.earcons
    assert daemon._deliberate_dead_read is None, daemon._deliberate_dead_read
    assert sessions.speaker() is None, (
        "the readout press moved the voice onto the corpse and kept it there"
    )
    assert _pile(daemon) == before, (
        "rule 3: the readout silences nothing and destroys nothing — B's two "
        "ordinary items are still queued, still discoverable via catch-up"
    )

    # The expiry made AUDIBLE, not just asserted as state: C speaks up and is
    # heard. Before OPUS-2's expiry a standing whole mark on B would have kept
    # _release_dead_speaker returning early forever, and this would be silence.
    daemon._enqueue("C", "prose", "c one", False)
    _drain(daemon, 4)
    assert any(s and "c one" in s for s in speaker.spoken), speaker.spoken
    assert sessions.speaker() == "C", sessions.speaker()


# --- OPUS-2 (whole-branch review of build/gate-decisions, 2026-09-06;
#     pre-existing, byte-identical at c5717f1). D1 closed the AUTOMATIC route to
#     S8; the WHOLE-SANCTION route needs no race at all — two bound hotkeys in
#     the natural eyes-free order. ⌃⌘W on a dead speaker sanctions a WHOLE read
#     of it (control.py's speaker branch), then ⌃⌘S mutes it. From there the
#     mark keeps _release_dead_speaker returning early forever while the in-lock
#     held re-check puts the ordinary pop straight back, so the stream can never
#     go quiescent and the mark can never expire: total fleet silence,
#     unrecoverable. The mark now expires on the exact unprogressable state —
#     dead AND muted AND an ORDINARY head — which is the same reasoning D1
#     itself gave ("a mute is a promise to resume; a closed terminal cannot keep
#     it"). A THROUGH-MUTE head is the deliberate read itself and still
#     progresses, so it still holds the mark (pinned below). ---
def test_the_diagnostic_gesture_then_a_mute_does_not_wedge_the_fleet(monkeypatch):
    """⌃⌘W then ⌃⌘S on a dead speaker. The gesture that DIAGNOSES the fleet must
    not be the gesture that silences it."""
    dead = set()
    _liveness(monkeypatch, dead)
    daemon, _, speaker, sessions, _ = make_daemon(foreground="B")
    sessions.register("B", cwd="/x/bravo"); _ident(sessions, "B", "/dev/ttysB")
    sessions.register("C", cwd="/x/charlie"); _ident(sessions, "C", "/dev/ttysC")
    daemon._enqueue("B", "prose", "b one", False)
    daemon._enqueue("B", "prose", "b two", False)
    daemon._enqueue("C", "prose", "c one", False)
    daemon._enqueue("C", "prose", "c two", False)
    assert sessions.speaker() == "B"
    dead.add("/dev/ttysB")                          # B's terminal is already gone

    daemon.handle_message(_msg("where_am_i", "B"))  # ⌃⌘W, the diagnostic gesture
    _drain(daemon, 1)
    readout = " ".join(s for s in speaker.spoken if s)
    assert "bravo" in readout and ", closed" in readout, readout
    assert daemon._deliberate_dead_read == "B"
    assert daemon._deliberate_dead_whole is True
    before = _pile(daemon)

    daemon.handle_message(_msg("stop_session", "B"))   # ⌃⌘S, and now mute it
    _drain(daemon, 1)
    assert speaker.spoken[-1] == "Stopped.", speaker.spoken
    speaker.spoken.clear()

    _drain(daemon, 20)

    assert sessions.speaker() == "C", (
        "the whole-sanction mark outlived every way its stream could progress: "
        "dead, muted, ordinary head — the release can never run and the held "
        "re-check re-fronts the pop forever, so the fleet is silent for good"
    )
    assert daemon._deliberate_dead_read is None, daemon._deliberate_dead_read
    assert "Resumed." in speaker.spoken, speaker.spoken
    assert any(s and "c one" in s for s in speaker.spoken), speaker.spoken
    assert any(s and "c two" in s for s in speaker.spoken), speaker.spoken
    assert not any(s and ("b one" in s or "b two" in s) for s in speaker.spoken), (
        "the mute was broken to voice the dead pile: expiring the mark releases "
        "the voice, it does not license a read"
    )
    assert _pile(daemon) == before, "the expiry destroyed B's pile"


def test_cancelled_old_speech_cannot_replace_a_dead_muted_navigation_read(monkeypatch):
    """Stop → terminal closes → previous response before the old speak returns.

    Requeueing that obsolete item poisons the requested read's head: the dead
    stream loses its sanction and the entire requested response is dropped.
    Exercise the real Speaker's cancel/terminate path, not a scripted False.
    """
    dead = set()
    _liveness(monkeypatch, dead)
    daemon, _, _, sessions, _ = make_daemon(foreground="B")
    sessions.register("B", cwd="/x/bravo"); _ident(sessions, "B", "/dev/ttysB")
    sessions.register("C", cwd="/x/charlie"); _ident(sessions, "C", "/dev/ttysC")
    for text in ("old first", "old second", "old third"):
        daemon.history.record("B", "prose", text)
        daemon.history.end_message("B")
    daemon.history.start_turn("B")
    interrupted = daemon.history.record("B", "prose", "newest unfinished")
    daemon.history.end_message("B")
    daemon._enqueue("B", "prose", interrupted.text, False, entry=interrupted)
    daemon._enqueue("C", "prose", "live follower", False)

    def interrupt():
        daemon.handle_message(_msg("stop_session", "B"))
        dead.add("/dev/ttysB")
        daemon.handle_message(_msg("nav", "B", to="prev_response"))

    daemon.speaker, spoken = inert_speaker_with_interruption(interrupt)
    _drain(daemon, 8)

    assert spoken == ["Oldest response.", "old first", "old second", "old third",
                      "Resumed.", "charlie. live follower"]
    assert not interrupted.heard
    assert interrupted in daemon.history.entries_for_message("B", interrupted.msg_id)
    assert interrupted not in daemon._pending_heard.values()
    assert daemon._stream("B").stopped
    assert daemon._deliberate_dead_read is None
    assert sessions.speaker() == "C"


def test_a_whole_mark_on_a_through_mute_head_survives_the_mute(monkeypatch):
    """The boundary of that expiry, and why it is not simply "dead and muted".

    A ⌃⌘↑ read of a session that is muted AND closed is exactly the deliberate
    press rule 2 exists to serve: its items are THROUGH-MUTE, the hold yields to
    them and the pop delivers them, so that stream IS progressing. Expiring its
    mark would silence the read the owner just asked for.

    red-probe: characterization — the mark's survival here is unchanged
    behaviour; the pin exists to hold OPUS-2's expiry to the unprogressable
    state instead of the broader "dead and muted".
    """
    dead = {"/dev/ttysB"}
    _liveness(monkeypatch, dead)
    daemon, _, speaker, sessions, _ = make_daemon(foreground="B")
    sessions.register("B", cwd="/x/bravo"); _ident(sessions, "B", "/dev/ttysB")
    sessions.register("C", cwd="/x/charlie"); _ident(sessions, "C", "/dev/ttysC")
    daemon._stream("B").stopped = True                   # muted AND closed
    for i in range(3):
        daemon.history.record("B", "prose", "old line {0}".format(i))
        daemon.history.end_message("B")
    daemon.history.start_turn("B")
    daemon.history.record("B", "prose", "the newest line")
    daemon.history.end_message("B")
    daemon._enqueue("C", "prose", "c one", False)
    sessions.set_speaker("B")

    daemon.handle_message(_msg("nav", "B", to="prev_response"))   # ⌃⌘↑
    assert daemon._deliberate_dead_read == "B"
    assert daemon._deliberate_dead_whole is True
    _drain(daemon, 1)                                    # its receipt: "Oldest response."
    assert speaker.spoken == ["Oldest response."], speaker.spoken
    # The pop boundary only ever sees the read itself: the receipt above is a
    # control cue, taken by the held scan on a turn that never reaches the
    # release at all. What is left at the head is the press's own content.
    assert daemon._stream("B").queue.head_through_mute()

    _drain(daemon, 1)
    assert any(s and "old line 0" in s for s in speaker.spoken), speaker.spoken
    assert sessions.speaker() == "B", (
        "the deliberate read was cut off: a through-mute head is the press's own "
        "content and pops normally, so this stream was never wedged"
    )
    assert daemon._deliberate_dead_read == "B"

    _drain(daemon, 2)
    assert any(s and "old line 1" in s for s in speaker.spoken), speaker.spoken
    assert any(s and "old line 2" in s for s in speaker.spoken), speaker.spoken

    # And the end of the story, unchanged: once the read runs dry the stream IS
    # quiescent, the mark expires on the pre-existing clause, and the voice goes
    # to the live fleet. The expiry is a question of WHEN, never whether.
    _drain(daemon, 2)
    assert daemon._deliberate_dead_read is None
    assert sessions.speaker() == "C", sessions.speaker()
    assert any(s and "c one" in s for s in speaker.spoken), speaker.spoken


def test_stop_all_survives_the_muted_speakers_dead_tty(monkeypatch):
    """The lift's carve-out, and the reason it is a carve-out: `stopped-all` is
    the MASTER quiet key, and every other session is still individually muted,
    so the one speaker's terminal closing must not undo it for the fleet.
    `quiet-hold` belongs to the speaker that just departed; `stopped-all` does
    not. Same carve-out, same reason, as lifecycle.py's SESSION_END lift."""
    dead = set()
    _liveness(monkeypatch, dead)
    daemon, _, speaker, sessions, _ = make_daemon(foreground="B")
    sessions.register("B", cwd="/x/bravo"); _ident(sessions, "B", "/dev/ttysB")
    daemon._enqueue("B", "prose", "b one", False)
    assert sessions.speaker() == "B"

    daemon.handle_message(_msg("stop_all", "B"))         # ⌃⌘M
    _drain(daemon, 1)
    assert speaker.spoken == ["All stopped."], speaker.spoken
    speaker.spoken.clear()
    dead.add("/dev/ttysB")                               # the speaker's terminal closes

    # A session that arrives AFTER the master quiet has a fresh, un-stopped
    # stream — the one thing keep-going would still be free to adopt.
    sessions.register("D", cwd="/x/delta"); _ident(sessions, "D", "/dev/ttysD")
    daemon._enqueue("D", "prose", "d one", False)

    _drain(daemon, 6)

    assert daemon.voice_state == "stopped-all", daemon.voice_state
    assert not any(s and "d one" in s for s in speaker.spoken), (
        "the master quiet was lifted by a closed terminal: R7's lasting quiet "
        "holds until he brings each session back himself"
    )
    assert "Resumed." not in speaker.spoken, speaker.spoken
