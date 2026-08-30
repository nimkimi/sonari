"""D2 §6.4/§6.5: ONE factual restart line — sessions with unheard output +
restored mutes.
Queue-ordered (it follows the off-queue boot cue, R2 untouched); forward=False
so it can never advance a restored frontier; content-only (no liveness claims);
deferred to first activity when every restored session is muted."""
from sonari.protocol import PROTOCOL_VERSION, MsgType
from tests.daemon_helpers import make_daemon


def _msg(t, session, **kw):
    return {"v": PROTOCOL_VERSION, "type": t, "session": session, **kw}


def _restart(src):
    with src._lock:
        src._store.save(src._snapshot_state())
    dst, q, speaker, sessions, config = make_daemon(foreground=None)
    dst._restore_state()
    dst._announce_restored()
    return dst, speaker, sessions


def _seed_pile(daemon, sid):
    """A restored PILE: history extends past the frontier (catch-up-reachable)."""
    daemon.sessions.register(sid, cwd="/x/" + sid)
    daemon.history.record(sid, "prose", "heard")
    daemon.history.end_message(sid)
    daemon._stream(sid).advance_frontier((0, 0))
    daemon.history.record(sid, "prose", "unheard")


def _texts(speaker):
    """Spoken TEXT entries only. Keep-going may bind a prelude to the line
    (Task 12's crossing marker on a cache miss); the FakeSpeaker records a
    prelude play as a None text entry — filter it so these pins survive."""
    return [s for s in speaker.spoken if s]


def test_one_session_unheard_line_speaks_after_restore():
    src, *_ = make_daemon(foreground=None)
    _seed_pile(src, "s1")
    dst, speaker, sessions = _restart(src)
    dst._speak_loop_once()                               # keep-going adopts the line
    assert _texts(speaker) == ["One session has unheard output."]


def test_two_unheard_sessions_and_a_muted_session_compose():
    src, *_ = make_daemon(foreground=None)
    _seed_pile(src, "s1")
    _seed_pile(src, "s2")
    src.sessions.register("ws", cwd="/x/ws")
    src._stream("ws").stopped = True
    dst, speaker, sessions = _restart(src)
    dst._speak_loop_once()
    assert _texts(speaker) == ["Two sessions have unheard output. ws is muted."]


def test_nothing_restored_stays_silent():
    dst, _q, speaker, sessions, config = make_daemon(foreground=None)
    dst._restore_state()                                 # no state file at all
    dst._announce_restored()
    dst._speak_loop_once()
    assert speaker.spoken == []
    assert dst._restore_pending is False


def test_restart_line_never_advances_a_restored_frontier():
    src, *_ = make_daemon(foreground=None)
    _seed_pile(src, "s1")
    dst, speaker, sessions = _restart(src)
    dst._speak_loop_once()
    assert _texts(speaker) == ["One session has unheard output."]
    assert dst._streams["s1"].frontier == (0, 0)         # content-only: untouched


def test_all_muted_defers_the_line_and_the_submit_delivers_it():
    src, *_ = make_daemon(foreground=None)
    src.sessions.register("ws", cwd="/x/ws")
    src._stream("ws").stopped = True
    dst, speaker, sessions = _restart(src)
    assert dst._restore_pending is True                  # no playable stream at boot
    dst._speak_loop_once()
    assert speaker.spoken == []
    # First activity: the user submits ON the muted session (the E4b drive) —
    # the real hook pair, SET_FOREGROUND then FLUSH.
    dst.handle_message(_msg(MsgType.SET_FOREGROUND, "ws", cwd="/x/ws"))
    dst.handle_message(_msg(MsgType.FLUSH, "ws"))
    assert dst._restore_pending is False
    dst._speak_loop_once()                               # held branch: pause-exempt line
    assert "ws is muted." in speaker.spoken
    assert dst._streams["ws"].stopped is True            # the mute itself held


def test_all_muted_defer_omits_stale_claim_after_early_resume():
    """F2 (whole-branch review, comprehensive lens): the DEFERRED line must be
    RECOMPOSED at delivery, not replayed verbatim from boot. A muted session
    that gets ⌃⌘S-resumed before its first submit must not have the daemon
    speak a mute claim that is no longer true — empirically, the reviewer
    observed ['Resumed.', 'ws is muted.'] spoken back to back after submit."""
    src, *_ = make_daemon(foreground=None)
    src.sessions.register("ws", cwd="/x/ws")
    src._stream("ws").stopped = True
    dst, speaker, sessions = _restart(src)
    assert dst._restore_pending is True
    # Navigate the workspace onto the muted session so ⌃⌘S's asymmetric
    # target (host.py's on_stop_session) resolves to it, then resume it —
    # BEFORE the first submit reaches on_flush.
    dst.handle_message(_msg(MsgType.SET_FOREGROUND, "ws", cwd="/x/ws"))
    dst.handle_message(_msg(MsgType.STOP_SESSION, "ws"))
    assert dst._streams["ws"].stopped is False            # the resume landed
    dst.handle_message(_msg(MsgType.FLUSH, "ws"))         # first submit
    assert dst._restore_pending is False                  # delivery consumed the flag
    dst._speak_loop_once()
    # The only claim ever queued was the mute; it is no longer true, so
    # recompose yields nothing at all to say (the empty-recompose case).
    assert speaker.spoken == []


def _restore_only(src):
    """Like _restart, but stops BEFORE _announce_restored -- so a caller can
    assert on the pre-announce restored shape (_announce_restored's own
    _enqueue lazily creates a stream for its target, which would otherwise
    contaminate a "no persisted stream yet" assertion)."""
    with src._lock:
        src._store.save(src._snapshot_state())
    dst, q, speaker, sessions, config = make_daemon(foreground=None)
    dst._restore_state()
    return dst, speaker, sessions


def test_compose_restore_line_handles_a_history_only_session_with_no_stream():
    """_snapshot_state only serializes a stream when its frontier is not None
    or it is stopped -- a session that was never advanced and never muted
    restores with NO entry in _state._streams at all, while still showing up
    in history.session_ids(). _compose_restore_line must not crash on that
    shape, and must count it as unheard (frontier None == everything
    unheard)."""
    src, *_ = make_daemon(foreground=None)
    src.sessions.register("s1", cwd="/x/s1")
    src.history.record("s1", "prose", "unheard")
    dst, speaker, sessions = _restore_only(src)
    assert "s1" not in dst._streams        # confirms the no-persisted-stream shape
    assert dst._compose_restore_line() == "One session has unheard output."


def test_compose_restore_line_does_not_count_an_already_heard_session_as_a_pile():
    """A session whose frontier genuinely advanced past all its history (fully
    heard) must NOT be reported as a pile with unheard output at restore."""
    src, *_ = make_daemon(foreground=None)
    src.sessions.register("s1", cwd="/x/s1")
    src.history.record("s1", "prose", "heard")
    src.history.end_message("s1")
    src._stream("s1").advance_frontier((0, 0))   # fully heard; frontier is persisted
    dst, speaker, sessions = _restart(src)
    assert "s1" in dst._streams and dst._streams["s1"].frontier == (0, 0)
    assert dst._compose_restore_line() is None


def test_announce_restored_prefers_the_primary_non_stopped_stream_target():
    """_announce_restored's PRIMARY search (any restored non-stopped STREAM)
    must win over the FALLBACK (first history-only session), when the two
    would pick different sessions -- forcing the primary search away silently
    retargets the restore line at a different session."""
    src, *_ = make_daemon(foreground=None)
    # s2: history only, registered FIRST -- no stream ever persisted (never
    # advanced, never stopped), so it is what the FALLBACK search would pick.
    src.sessions.register("s2", cwd="/x/s2")
    src.history.record("s2", "prose", "s2 content")
    # s1: a real restored STREAM (advanced frontier -> serialized) with a
    # pile of its own -- the PRIMARY search's only candidate.
    _seed_pile(src, "s1")
    dst, speaker, sessions = _restore_only(src)
    assert "s2" not in dst._streams          # confirms the fallback-only shape
    dst._announce_restored()
    assert [i.text for i in dst._streams["s1"].queue._items], (
        "the primary target (s1, a real stream) did not receive the line"
    )
    assert "s2" not in dst._streams, (
        "the line was enqueued to the fallback session instead of the "
        "primary target -- _enqueue lazily creates a stream, so s2 gaining "
        "one means it wrongly won"
    )


def test_announce_restored_fallback_lands_the_line_on_the_audible_session_not_the_muted_one():
    """The clearest silence failure mode this audit is watching for: with one
    muted session and one audible history-only session both restored, the
    fallback search must pick the AUDIBLE one -- not the one already known
    muted, which would bury the line until the user manually un-mutes it."""
    src, *_ = make_daemon(foreground=None)
    src.sessions.register("muted", cwd="/x/muted")
    src.history.record("muted", "prose", "muted content")
    src._stream("muted").stopped = True
    src.sessions.register("aud", cwd="/x/aud")
    src.history.record("aud", "prose", "aud content")
    dst, speaker, sessions = _restore_only(src)
    assert "aud" not in dst._streams         # audible session has no persisted stream
    assert dst._streams["muted"].stopped is True
    dst._announce_restored()
    assert list(dst._streams["muted"].queue._items) == [], (
        "the restore line landed in the MUTED session's queue"
    )
    assert [i.text for i in dst._streams["aud"].queue._items], (
        "the restore line never reached the audible fallback session"
    )


def test_announce_restored_enqueue_flags():
    """is_decision=False and control_cue=True on the restore-line enqueue --
    spied at the real _announce_restored call site."""
    src, *_ = make_daemon(foreground=None)
    _seed_pile(src, "s1")
    dst, speaker, sessions = _restore_only(src)
    calls = []
    real_enqueue = dst._enqueue
    dst._enqueue = lambda *a, **kw: (calls.append((a, kw)), real_enqueue(*a, **kw))[1]
    dst._announce_restored()
    assert len(calls) == 1
    args, kwargs = calls[0]
    assert args[3] is False, "is_decision must be False for the restore line"
    assert kwargs.get("control_cue") is True


def test_all_muted_line_also_delivers_on_session_start():
    src, *_ = make_daemon(foreground=None)
    src.sessions.register("ws", cwd="/x/ws")
    src._stream("ws").stopped = True
    dst, speaker, sessions = _restart(src)
    dst.handle_message(_msg(MsgType.SET_FOREGROUND, "n1", cwd="/x/n1"))
    dst.handle_message(_msg(MsgType.SESSION_START, "n1", cwd="/x/n1"))
    assert dst._restore_pending is False
    texts = [it.text for it in dst._stream("n1").queue._items]
    assert "ws is muted." in texts
