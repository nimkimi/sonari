"""Rows 1, 2, 2b, 3: a read gesture on a muted session must deliver the read.

Precedent already cuts this way -- repeat-last re-speaks a whole utterance
through a mute and catch-up reads a whole summary through one. Nav, reread-
options and jump-to-decision are the same gesture class; they were never
enrolled.
Spec: docs/superpowers/specs/2026-08-28-receipts-design.md 4.4 M3, table 5.
"""
from tests.daemon_helpers import make_daemon
from sonari.protocol import MsgType


def _msg(t, session, **kw):
    from sonari.protocol import PROTOCOL_VERSION
    return {"v": PROTOCOL_VERSION, "type": t, "session": session, **kw}


def _muted(daemon, sessions, sid, cwd):
    sessions.register(sid, cwd=cwd)
    daemon._stream(sid).stopped = True


def test_jump_decision_speaks_the_ask_on_a_muted_target():
    """THE reproduced S1. Today: nothing at all, while voice_state reads
    'flowing'. Un-mute and the ask is destroyed; the only thing spoken is
    'Resumed.' The ask is never heard, at any point, ever."""
    # foreground MUST be B: on_jump_decision resolves its target from
    # sessions.workspace(), never from msg["session"]. With foreground="A" the
    # handler takes the MISS path and this test proves nothing at all.
    daemon, _, speaker, sessions, _ = make_daemon(foreground="B")
    _muted(daemon, sessions, "B", "/x/bravo")
    daemon._enqueue("B", "permission",
                    "A question needs your answer. - at the terminal.", True)
    speaker.spoken.clear()
    daemon.handle_message(_msg(MsgType.JUMP_DECISION, "B"))
    for _ in range(4):
        daemon._speak_loop_once()
    assert any("needs your answer" in (s or "") for s in speaker.spoken), (
        "the ask was never heard: {0}".format(speaker.spoken)
    )


def test_jump_decision_does_not_claim_the_head_on_a_live_session():
    """The HIT-path claim in on_jump_decision is gated on `st.stopped` --
    on a LIVE (un-muted) session the head item must NOT be marked as a
    control cue, or the un-muted path stops being byte-identical to today
    (a different held-branch precedence and pop path). Nothing in
    test_jump_decision_miss.py's un-muted HIT test checks this flag."""
    daemon, queue, speaker, sessions, _ = make_daemon(foreground="B")
    daemon._enqueue("B", "permission",
                    "A question needs your answer. - at the terminal.", True)
    assert not daemon._stream("B").stopped
    daemon.handle_message(_msg(MsgType.JUMP_DECISION, "B"))
    head = queue._items[0]
    assert head.is_decision
    assert not head.control_cue, (
        "on_jump_decision claimed the head item as a control cue on a LIVE "
        "session -- the claim must be gated on stopped"
    )


def test_reread_options_answers_on_a_muted_session_with_stored_options():
    """`on_reread_options`'s TEXT branch (options present) -- distinct from
    the fallback branch pinned below, which fires only when `st.options` is
    unset. `daemon._stream(session).options = ...` is the exact seam
    on_reread_options reads (decisions.py:256); the other three write sites
    write it identically."""
    daemon, _, speaker, sessions, _ = make_daemon(foreground="B")
    _muted(daemon, sessions, "B", "/x/bravo")
    daemon._stream("B").options = "1) yes  2) no"
    speaker.spoken.clear()
    daemon.handle_message(_msg(MsgType.REREAD_OPTIONS, "B"))
    for _ in range(3):
        daemon._speak_loop_once()
    assert any("1) yes" in (s or "") for s in speaker.spoken), (
        "ctrl-cmd-O on a muted session with stored options said nothing: {0}"
        .format(speaker.spoken)
    )


def test_reread_options_answers_on_a_muted_session():
    daemon, _, speaker, sessions, _ = make_daemon(foreground="B")
    _muted(daemon, sessions, "B", "/x/bravo")
    speaker.spoken.clear()
    daemon.handle_message(_msg(MsgType.REREAD_OPTIONS, "B"))
    for _ in range(3):
        daemon._speak_loop_once()
    assert speaker.spoken, "ctrl-cmd-O on a muted session said nothing"


def test_nav_answers_and_reads_on_a_muted_session():
    daemon, _, speaker, sessions, _ = make_daemon(foreground="B")
    _muted(daemon, sessions, "B", "/x/bravo")
    # start_turn is the ONLY thing that bumps the turn id -- without it both
    # messages land in one turn, _nav_response takes its `len(turns) < 2`
    # early return, and the test exercises the boundary cue instead of the
    # seek-and-play content this task actually changes.
    daemon.history.record("B", "prose", "the older response")
    daemon.history.end_message("B")
    daemon.history.start_turn("B")
    daemon.history.record("B", "prose", "the newer response")
    daemon.history.end_message("B")
    speaker.spoken.clear()
    daemon.handle_message(_msg(MsgType.NAV, "B", to="prev_response"))
    for _ in range(5):
        daemon._speak_loop_once()
    # `speaker.spoken` truthy alone is satisfied by the orientation cue
    # ("Oldest response.") ALONE -- that cue already became control_cue=True
    # in Task 5, so it is heard through the mute even before this task's fix.
    # Assert the actual seek-and-play CONTENT, which is what this task
    # enrolls; a weaker check here would pass unchanged and prove nothing
    # about the fix this test exists to pin.
    assert any("the older response" in (s or "") for s in speaker.spoken), (
        "nav on a muted session read the cue but not the content: {0}".format(
            speaker.spoken
        )
    )


def test_nav_message_step_reads_on_a_muted_session():
    """Pins `_nav`'s OWN seek-and-play loop (~51) -- distinct from
    `_nav_response`'s (pinned above). to='prev'/'next' steps the message
    cursor within the anchored response rather than jumping a whole response,
    and the brief enrolls it separately; nothing above exercises this path,
    so it was unpinned and unproven without this test."""
    daemon, _, speaker, sessions, _ = make_daemon(foreground="B")
    _muted(daemon, sessions, "B", "/x/bravo")
    daemon.history.record("B", "prose", "the first message")
    daemon.history.end_message("B")
    daemon.history.record("B", "prose", "the second message")
    daemon.history.end_message("B")
    speaker.spoken.clear()
    daemon.handle_message(_msg(MsgType.NAV, "B", to="prev"))
    for _ in range(5):
        daemon._speak_loop_once()
    assert any("the first message" in (s or "") for s in speaker.spoken), (
        "nav (message-step) on a muted session said nothing at all: {0}".format(
            speaker.spoken
        )
    )


def test_nav_empty_history_cue_answers_on_a_muted_session():
    """Pins `_nav`'s empty-history cue (~27) -- distinct from the seek-and-
    play loop above, which never runs when there is nothing to navigate.
    No prose/history recorded at all, so `ids` is empty and the handler
    takes the early-return branch."""
    daemon, _, speaker, sessions, _ = make_daemon(foreground="B")
    _muted(daemon, sessions, "B", "/x/bravo")
    speaker.spoken.clear()
    daemon.handle_message(_msg(MsgType.NAV, "B", to="prev"))
    for _ in range(3):
        daemon._speak_loop_once()
    assert any("Nothing to navigate yet." in (s or "") for s in speaker.spoken), (
        "nav's empty-history cue on a muted session said nothing: {0}".format(
            speaker.spoken
        )
    )


def test_nav_content_on_a_live_session_still_captures_last_utterance():
    """LIVE-path pin (fix round 1). `control_cue` is overloaded in host.py:
    besides "audible through a mute" it ALSO means "chrome, exclude from
    _last_utterance / cross-session prefix" (W12, host.py:1564/669). The
    first cut of this task's nav enrollment set `control_cue=True`
    unconditionally, so on a LIVE (un-muted) session it silently tripped
    that second meaning too -- reviewer's repro: navigate to an older
    response, press ctrl-cmd-R, hear the NEWER one instead. Gating on
    `stopped` (this fix round) restores BASE's behaviour: nav content on a
    live session still captures _last_utterance."""
    daemon, _, speaker, sessions, _ = make_daemon(foreground="B")
    sessions.register("B", cwd="/x/bravo")
    assert not daemon._stream("B").stopped
    daemon.history.record("B", "prose", "the older response")
    daemon.history.end_message("B")
    daemon.history.start_turn("B")
    daemon.history.record("B", "prose", "the newer response")
    daemon.history.end_message("B")
    daemon.handle_message(_msg(MsgType.NAV, "B", to="prev_response"))
    for _ in range(5):
        daemon._speak_loop_once()
    assert daemon._last_utterance is not None, (
        "nav on a LIVE session did not capture _last_utterance at all"
    )
    assert "the older response" in daemon._last_utterance[0], (
        "nav on a LIVE session captured the wrong _last_utterance: {0}".format(
            daemon._last_utterance
        )
    )


def test_nav_message_step_on_a_live_session_still_captures_last_utterance():
    """LIVE-path pin (fix round 1) for `_nav`'s OWN seek-and-play loop --
    distinct from `_nav_response`'s (pinned above). Same reasoning as
    `test_nav_content_on_a_live_session_still_captures_last_utterance`; this
    is `_nav`'s sibling site, gated separately in the source and so needs
    its own mutation-sensitive pin (mirrors the muted-side split between
    `test_nav_answers_and_reads_on_a_muted_session` and
    `test_nav_message_step_reads_on_a_muted_session`)."""
    daemon, _, speaker, sessions, _ = make_daemon(foreground="B")
    sessions.register("B", cwd="/x/bravo")
    assert not daemon._stream("B").stopped
    daemon.history.record("B", "prose", "the first message")
    daemon.history.end_message("B")
    daemon.history.record("B", "prose", "the second message")
    daemon.history.end_message("B")
    daemon.handle_message(_msg(MsgType.NAV, "B", to="prev"))
    for _ in range(5):
        daemon._speak_loop_once()
    # Seek-and-play replays the target item AND every later one, so the LAST
    # utterance spoken -- and thus captured -- is "the second message" (the
    # newest), not the target itself. The point being pinned is that
    # _last_utterance is captured AT ALL on a live session, not which item.
    assert daemon._last_utterance is not None, (
        "nav (message-step) on a LIVE session did not capture _last_utterance"
    )
    assert "the second message" in daemon._last_utterance[0], (
        "nav (message-step) on a LIVE session captured the wrong "
        "_last_utterance: {0}".format(daemon._last_utterance)
    )


def test_reread_options_on_a_live_session_keeps_last_utterance_and_prefix():
    """LIVE-path pin (fix round 1), the on_reread_options twin of the test
    above. Also checks the OTHER axis `control_cue` gates in `_attributed_
    text` (host.py:669): the cross-session folder prefix, and the
    `_last_spoken_session` update that drives it -- both live inside the
    same `elif not item.control_cue:` branch that _last_utterance's capture
    does. `_last_spoken_session` starts pointing at a DIFFERENT session
    ("A"), so a correctly-un-gated (live) item must both prefix its folder
    and reclaim `_last_spoken_session`."""
    daemon, _, speaker, sessions, _ = make_daemon(foreground="B")
    sessions.register("B", cwd="/x/bravo")
    daemon._stream("B").options = "1) yes  2) no"
    daemon._last_spoken_session = "A"
    assert not daemon._stream("B").stopped
    daemon.handle_message(_msg(MsgType.REREAD_OPTIONS, "B"))
    for _ in range(3):
        daemon._speak_loop_once()
    assert daemon._last_utterance is not None, (
        "ctrl-cmd-O on a LIVE session did not capture _last_utterance at all"
    )
    assert daemon._last_utterance[0].startswith("bravo. 1) yes"), (
        "ctrl-cmd-O on a LIVE session dropped the cross-session folder "
        "prefix, or the wrong text was captured: {0}".format(
            daemon._last_utterance
        )
    )
    assert daemon._last_spoken_session == "B"


def test_reread_options_fallback_on_a_live_session_still_captures_last_utterance():
    """LIVE-path pin (fix round 1) for `on_reread_options`'s OTHER enqueue --
    the `else` branch ("No options right now."), gated separately in the
    source (decisions.py:279) from the `text`-present branch (:275) pinned
    above. Reached only when there is NEITHER `st.options` NOR a pending
    decision for the session -- a stored pending prompt would route through
    the SAME :275 branch as the text-present case (the fallback lookup just
    supplies a different `text` value), so it does not exercise :279.
    Mirrors the muted-side split between
    `test_reread_options_answers_on_a_muted_session_with_stored_options` and
    `test_reread_options_answers_on_a_muted_session`."""
    daemon, _, speaker, sessions, _ = make_daemon(foreground="B")
    sessions.register("B", cwd="/x/bravo")
    assert not daemon._stream("B").stopped
    daemon.handle_message(_msg(MsgType.REREAD_OPTIONS, "B"))
    for _ in range(3):
        daemon._speak_loop_once()
    assert daemon._last_utterance is not None, (
        "ctrl-cmd-O's fallback branch on a LIVE session did not capture "
        "_last_utterance at all"
    )
    assert "No options right now." in daemon._last_utterance[0], (
        "ctrl-cmd-O's fallback branch on a LIVE session captured the wrong "
        "_last_utterance: {0}".format(daemon._last_utterance)
    )


def test_a_decision_announcement_stays_silent_on_a_muted_session():
    """REGRESSION PIN, must pass before and after. A decision ARRIVING on a
    muted session is narration, not a gesture answer -- staying silent is what
    the mute is for."""
    daemon, _, speaker, sessions, _ = make_daemon(foreground="B")
    _muted(daemon, sessions, "B", "/x/bravo")
    speaker.spoken.clear()
    daemon._enqueue("B", "permission", "A question needs your answer.", True)
    for _ in range(3):
        daemon._speak_loop_once()
    assert speaker.spoken == [], (
        "a decision arriving on a muted session broke the mute"
    )


def test_jump_decision_miss_respeaks_the_stored_prompt_on_a_muted_target():
    """Spec row 2b, and it had no receipt at all.

    The MISS path: the ask is answerable but already narrated, so the queue
    holds nothing to drain to and on_jump_decision re-speaks the STORED prompt
    off _pending_decisions instead. Flipping playback.py's control_cue on that
    enqueue regresses to SPOKEN == [] -- the exact pre-branch defect this work
    exists to remove -- with the whole suite green: the omnibus receipt's own
    _arm gives the target a queued decision, so its jump_decision row takes the
    HIT path and structurally cannot reach this line.

    The stream is deliberately left with an EMPTY queue. has_decision() scans
    queued items only, so an empty queue is what selects the miss path.
    """
    import threading

    daemon, _, speaker, sessions, _ = make_daemon(foreground="B")
    _muted(daemon, sessions, "B", "/x/bravo")
    daemon._pending_decisions["B"] = {
        "event": threading.Event(), "behavior": None,
        "text": "Allow the write to config.json?", "item_id": 77,
    }
    assert not daemon._stream("B").queue.has_decision()
    speaker.spoken.clear()
    daemon.handle_message(_msg(MsgType.JUMP_DECISION, "B"))
    for _ in range(4):
        daemon._speak_loop_once()
    assert any("Allow the write" in (s or "") for s in speaker.spoken), (
        "the stored prompt was never re-spoken on the muted target -- row 2b "
        "is back to the pre-branch silence: {0}".format(speaker.spoken)
    )


def test_a_crossed_nav_names_the_folder_on_a_muted_target():
    """on_nav's own crossed-folder cue -- the sibling of
    test_a_crossed_jump_decision_names_the_folder_on_a_muted_target below, at a
    different call site (navigation.py's on_nav, not playback.py's
    on_jump_decision). Its control_cue is the entire audibility path for this
    cue on a muted target; nothing else in the suite drives nav's crossed cue
    through the held/stopped speak loop the way it does here."""
    daemon, _, speaker, sessions, _ = make_daemon(foreground="B")
    sessions.register("A", cwd="/x/alpha")
    _muted(daemon, sessions, "B", "/x/bravo")
    daemon.history.record("B", "prose", "the message")
    daemon.history.end_message("B")
    sessions.set_speaker("A")                     # voice elsewhere -> crossed
    speaker.spoken.clear()
    daemon.handle_message(_msg(MsgType.NAV, "B", to="prev"))
    for _ in range(5):
        daemon._speak_loop_once()
    assert any("bravo" in (s or "") for s in speaker.spoken), (
        "the crossed nav named no folder, so the voice moved silently: "
        "{0}".format(speaker.spoken)
    )


def test_a_crossed_jump_decision_names_the_folder_on_a_muted_target():
    """playback.py's crossed-folder cue, another of the four sites where Task
    5's flip created behaviour that never existed before this branch.

    Crossed means the voice is on A while the ask is on B, so ⌃⌘D MOVES the
    voice -- and the folder cue is the only thing that tells him it moved. On a
    muted target it is voiced by the held branch or not at all, and the ask
    that follows it is claimed separately (claim_head_as_control_cue), so the
    ask being audible proves nothing about this cue.
    """
    daemon, _, speaker, sessions, _ = make_daemon(foreground="B")
    sessions.register("A", cwd="/x/alpha")
    _muted(daemon, sessions, "B", "/x/bravo")
    sessions.set_speaker("A")                     # voice elsewhere -> crossed
    daemon._enqueue("B", "permission", "A question needs your answer.", True)
    speaker.spoken.clear()
    daemon.handle_message(_msg(MsgType.JUMP_DECISION, "B"))
    for _ in range(4):
        daemon._speak_loop_once()
    assert any("bravo" in (s or "") for s in speaker.spoken), (
        "the crossed jump named no folder, so the voice moved silently: "
        "{0}".format(speaker.spoken)
    )


# --- Fix wave (BUG-1/3/4/6): a read through the mute is ordinary content ------
# The replayed content rides SpeechItem.through_mute and is delivered by the
# ORDINARY speaker-path pop while its stream is the speaker -- never by the
# held control-cue branch. These three pin the compositions that distinguish
# the two paths: a cut mid-read, live prose landing behind the read, and the
# post-read hold.


def _seed_two_turns(daemon, sid, n_old=3):
    for i in range(n_old):
        daemon.history.record(sid, "prose", "old line {0}".format(i))
        daemon.history.end_message(sid)
    daemon.history.start_turn(sid)
    daemon.history.record(sid, "prose", "the newest line")
    daemon.history.end_message(sid)


def test_skip_mid_muted_read_drops_the_cut_item_and_continues_the_read():
    """A read through the mute is one deliberate read: ⌃⌘. (SKIP) skips the
    item in flight and the read goes on with the next one -- the cut item is
    never replayed, not by the loop (through_mute items never re-queue on a
    cut) and not by ⌃⌘R (a cut item is never captured; the line after it is).
    """
    daemon, _, speaker, sessions, _ = make_daemon(foreground="B")
    _muted(daemon, sessions, "B", "/x/bravo")
    _seed_two_turns(daemon, "B")
    daemon.handle_message(_msg(MsgType.NAV, "B", to="prev_response"))
    daemon._speak_loop_once()          # "Oldest response."
    daemon._speak_loop_once()          # "old line 0"
    speaker.spoken.clear()
    # Simulate ⌃⌘. landing while "old line 1" is in flight. The FakeSpeaker
    # completes synchronously and never inspects cancel_epoch, so a pre-pop
    # cancel() is invisible to it; `complete = False` for exactly this one
    # tick is the fake's honest cut seam (speak() still records the text, so
    # the item shows in .spoken once -- claimed, cut, not completed).
    speaker.complete = False
    daemon._speak_loop_once()          # "old line 1" claimed, cut -> dropped, not re-queued
    speaker.complete = True
    for _ in range(4):
        daemon._speak_loop_once()
    assert speaker.spoken.count("old line 1") == 1, speaker.spoken
    assert "old line 2" in speaker.spoken
    assert daemon._last_utterance == ("old line 2", None), (
        "⌃⌘R would replay the wrong line after a skip mid-read: {0}".format(
            daemon._last_utterance
        )
    )


def test_prose_arriving_behind_a_muted_read_stays_muted():
    """Only the replayed content is sanctioned. Live prose that lands in the
    muted session's queue BEHIND the replay is still muted output: after the
    replay drains, the loop holds and never reads it."""
    daemon, _, speaker, sessions, _ = make_daemon(foreground="B")
    _muted(daemon, sessions, "B", "/x/bravo")
    _seed_two_turns(daemon, "B", n_old=2)
    daemon.handle_message(_msg(MsgType.NAV, "B", to="prev_response"))
    daemon._enqueue("B", "prose", "fresh muted output", False, forward=True)
    queued = list(daemon._stream("B").queue._items)
    assert [it.text for it in queued] == [
        "Oldest response.", "old line 0", "old line 1", "fresh muted output"]
    # The sanction is per item: the orientation cue is the press's answer (a
    # control cue), the two replayed lines are the read's content, and the
    # live prose behind them is neither.
    assert [it.control_cue for it in queued] == [True, False, False, False]
    assert [it.through_mute for it in queued] == [False, True, True, False]
    for _ in range(8):
        daemon._speak_loop_once()
    assert "old line 1" in speaker.spoken
    assert "fresh muted output" not in speaker.spoken
    assert daemon._stream("B").stopped is True


def test_voice_holds_on_the_muted_session_after_the_read_drains():
    """Byte-identical post-read state: the voice stays held on the muted
    session (voice_state 'flowing', speaker stopped) -- keep-going must NOT
    drift the voice off a stopped speaker just because its queue ran dry.
    And the read was delivered as B's OWN content: B is on record as the
    last-spoken session, so a later switch to alpha will be prefixed."""
    daemon, _, speaker, sessions, _ = make_daemon(foreground="B")
    sessions.register("A", cwd="/x/alpha")
    _muted(daemon, sessions, "B", "/x/bravo")
    _seed_two_turns(daemon, "B", n_old=1)
    daemon._enqueue("A", "prose", "alpha has news", False)
    daemon.handle_message(_msg(MsgType.NAV, "B", to="prev_response"))
    for _ in range(6):
        daemon._speak_loop_once()
    assert "old line 0" in speaker.spoken
    assert sessions.speaker() == "B"
    assert "alpha has news" not in speaker.spoken
    assert daemon._last_spoken_session == "B", (
        "the read was not delivered through the ordinary (attributed) path"
    )


# ---------------------------------------------------------------------------
# Whole-branch reviews (2026-08-30): a deliberate move that takes the voice OFF
# a muted read must END the read -- otherwise its remainder strands in the
# muted queue as a phantom "unheard" count for where-am-I (fable seat, Minor 1)
# and can speak unprompted the next time the voice lands there without a queue
# clear, e.g. SET_FOREGROUND before its FLUSH on the next prompt (opus seat, I-2).
# ---------------------------------------------------------------------------

def _remainder(daemon, sid="B"):
    return [it.text for it in daemon._stream(sid).queue._items if it.through_mute]


def _muted_read_in_progress(daemon, sessions, speaker):
    sessions.register("A", cwd="/x/alpha")
    _muted(daemon, sessions, "B", "/x/bravo")
    _seed_two_turns(daemon, "B", n_old=3)
    daemon.handle_message(_msg(MsgType.NAV, "B", to="prev_response"))
    daemon._speak_loop_once()          # "Oldest response."
    daemon._speak_loop_once()          # "old line 0"
    speaker.spoken.clear()
    assert _remainder(daemon) == ["old line 1", "old line 2"]


def test_jump_waiting_off_a_muted_read_ends_the_read():
    daemon, _, speaker, sessions, _ = make_daemon(foreground="B")
    _muted_read_in_progress(daemon, sessions, speaker)
    daemon._enqueue("A", "permission", "A needs an answer", True)
    daemon.handle_message(_msg(MsgType.JUMP_WAITING, "B"))
    assert sessions.speaker() == "A"
    assert _remainder(daemon) == []


def test_chooser_commit_off_a_muted_read_ends_the_read():
    daemon, _, speaker, sessions, _ = make_daemon(foreground="B")
    _muted_read_in_progress(daemon, sessions, speaker)
    daemon.handle_message(_msg(MsgType.CHOOSER_STEP, "B", direction="next"))
    daemon.handle_message(_msg(MsgType.CHOOSER_COMMIT, "B"))
    assert sessions.speaker() == "A"
    assert _remainder(daemon) == []


def test_crossed_nav_off_a_muted_read_ends_the_read():
    daemon, _, speaker, sessions, _ = make_daemon(foreground="B")
    _muted_read_in_progress(daemon, sessions, speaker)
    daemon.history.record("A", "prose", "alpha says hi")
    daemon.history.end_message("A")
    sessions.set_foreground("A")       # the keyboard is on A ...
    sessions.set_speaker("B")          # ... while the voice is still on B's read
    daemon.handle_message(_msg(MsgType.NAV, "A", to="prev"))
    assert sessions.speaker() == "A"
    assert _remainder(daemon) == []


def test_crossed_jump_decision_off_a_muted_read_ends_the_read():
    daemon, _, speaker, sessions, _ = make_daemon(foreground="B")
    _muted_read_in_progress(daemon, sessions, speaker)
    daemon._enqueue("A", "permission", "A needs an answer", True)
    sessions.set_foreground("A")
    sessions.set_speaker("B")
    daemon.handle_message(_msg(MsgType.JUMP_DECISION, "A"))
    assert sessions.speaker() == "A"
    assert _remainder(daemon) == []


def test_set_foreground_onto_a_stranded_muted_read_does_not_resume_it():
    """opus I-2: the voice was RELEASED off the muted read (the chooser's
    commit-onto-muted idiom, not a focus() move), the remainder stranded, and
    a later prompt in that session sends SET_FOREGROUND on one socket and
    FLUSH on another -- a tick in between must not read the abandoned lines."""
    daemon, _, speaker, sessions, _ = make_daemon(foreground="B")
    _muted_read_in_progress(daemon, sessions, speaker)
    sessions.set_speaker(None)                             # Fork-2 release
    daemon.handle_message(_msg(MsgType.SET_FOREGROUND, "B", cwd="/x/bravo"))
    for _ in range(4):
        daemon._speak_loop_once()
    assert not any("old line" in s for s in speaker.spoken)
    assert _remainder(daemon) == []


def test_crossed_stop_session_start_off_a_muted_read_ends_the_read():
    """Delta review D-1: the FIFTH deliberate mover. ⌃⌘S on a muted session the
    keyboard is on takes the asymmetric START fork, which moves the voice with a
    bare `sessions.set_speaker(fg)` -- not a `focus()` call, so it was missed by
    the four-mover sweep. The muted read it takes the voice from strands: two
    lines nothing can ever deliver, still counted as 'waiting'/'unheard' by
    where-am-I. (The queue clear on the next line clears the STARTED session's
    queue, never the old speaker's.)"""
    daemon, _, speaker, sessions, _ = make_daemon(foreground="B")
    _muted_read_in_progress(daemon, sessions, speaker)
    _muted(daemon, sessions, "C", "/x/charlie")
    sessions.set_foreground("C")       # the keyboard is on the muted C ...
    sessions.set_speaker("B")          # ... while the voice still reads B
    daemon.handle_message(_msg(MsgType.STOP_SESSION, "C"))
    assert sessions.speaker() == "C"
    assert _remainder(daemon) == []
