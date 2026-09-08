from __future__ import annotations

import threading
import unittest.mock as mock

import pytest

from sonari.protocol import MsgType
from tests.daemon_helpers import make_daemon


def _dispatch(daemon, msg):
    return daemon._handle_message_guarded(msg)


def test_permission_request_enqueues_prompt_and_registers_pending():
    daemon, queue, speaker, sessions, config = make_daemon()
    sessions.set_foreground("S1", cwd="/x/alpha")
    # call the handler directly under a transaction to inspect the sentinel
    with daemon._state.transaction():
        ret = daemon.handle_message(
            {"type": MsgType.PERMISSION_REQUEST, "session": "S1",
             "tool": "Bash", "summary": "rm -rf build"})
    assert ret == {"__await_decision__": True, "session": "S1",
                   "pending": daemon._pending_decisions["S1"]}
    assert ret["pending"] is daemon._pending_decisions["S1"]
    assert "S1" in daemon._pending_decisions
    # the prompt was enqueued as a decision item on S1
    st = daemon._stream("S1")
    assert any(it.is_decision and "rm -rf build" in it.text for it in st.queue._items)


def test_await_returns_behavior_when_signalled():
    daemon, *_ = make_daemon()
    daemon._pending_decisions["S1"] = {"event": threading.Event(), "behavior": None}
    daemon._pending_decisions["S1"]["behavior"] = "allow"
    daemon._pending_decisions["S1"]["event"].set()
    pending = daemon._pending_decisions["S1"]
    assert daemon._await_permission_decision("S1", 1.0, pending=pending) == {"decision": "allow"}
    assert "S1" not in daemon._pending_decisions   # popped after resolution


def test_await_times_out_to_none():
    daemon, *_ = make_daemon()
    daemon._pending_decisions["S1"] = {"event": threading.Event(), "behavior": None}
    pending = daemon._pending_decisions["S1"]
    assert daemon._await_permission_decision("S1", 0.05, pending=pending) == {"decision": None}
    assert "S1" not in daemon._pending_decisions


def test_answer_sets_behavior_and_confirms_for_focused_session():
    daemon, queue, speaker, sessions, config = make_daemon()
    sessions.set_foreground("S1", cwd="/x/alpha")
    ev = threading.Event()
    daemon._pending_decisions["S1"] = {"event": ev, "behavior": None}
    _dispatch(daemon, {"type": MsgType.ANSWER_PERMISSION, "behavior": "allow"})
    assert daemon._pending_decisions["S1"]["behavior"] == "allow"
    assert ev.is_set()
    assert speaker.cancels > 0          # barge-in happened
    st = daemon._stream("S1")
    confirm = next(it for it in st.queue._items if "Approved." in it.text)
    # always-confirm-fired: the cue must pierce a ⌃⌘S-stopped session and never
    # be folder-prefixed (control_cue) — matches the ⌃⌘W status-cue grammar.
    assert confirm.control_cue


def test_answer_on_session_without_pending_is_error_no_route():
    daemon, queue, speaker, sessions, config = make_daemon()
    sessions.set_foreground("A", cwd="/x/a")     # focused/foreground = A (no pending)
    other = threading.Event()
    daemon._pending_decisions["B"] = {"event": other, "behavior": None}  # B has the prompt
    _dispatch(daemon, {"type": MsgType.ANSWER_PERMISSION, "behavior": "allow"})
    assert daemon._pending_decisions["B"]["behavior"] is None   # B was NOT answered
    assert not other.is_set()
    assert "error_misdirected" in speaker.earcons   # W6: misdirected-answer tone played


def test_stale_prev_decision_released_on_new_request():
    # A second PERMISSION_REQUEST for the same session must release the stale waiter
    # (so it unblocks with None / fail-closed) and replace the entry with a new one.
    daemon, *_ = make_daemon()
    with daemon._state.transaction():
        daemon.handle_message(
            {"type": MsgType.PERMISSION_REQUEST, "session": "S1",
             "tool": "Bash", "summary": "first cmd"})
    prev_pd = daemon._pending_decisions["S1"]
    prev_event = prev_pd["event"]
    # Second request for the same session — should release the stale waiter.
    with daemon._state.transaction():
        daemon.handle_message(
            {"type": MsgType.PERMISSION_REQUEST, "session": "S1",
             "tool": "Bash", "summary": "second cmd"})
    assert prev_event.is_set()                                  # stale waiter released
    assert prev_pd["behavior"] is None                          # behavior still None → fail-closed
    assert daemon._pending_decisions["S1"] is not prev_pd       # replaced with a new entry


def test_handle_message_guarded_permission_request_raises_returns_fail_closed():
    # Fix 1: if on_permission_request itself raises (bad handler path), the guarded
    # wrapper must return {"decision": None} immediately so the blocking hook doesn't
    # wait its full 130 s socket timeout before falling through.
    daemon, *_ = make_daemon()
    with mock.patch.object(daemon, "handle_message", side_effect=RuntimeError("boom")):
        result = daemon._handle_message_guarded(
            {"type": MsgType.PERMISSION_REQUEST, "session": "S1"})
    assert result == {"decision": None}


def test_answer_binds_the_chirp_as_the_confirms_prelude():
    daemon, queue, speaker, sessions, config = make_daemon()
    sessions.set_foreground("S1", cwd="/x/alpha")
    daemon._pending_decisions["S1"] = {"event": threading.Event(), "behavior": None}
    _dispatch(daemon, {"type": MsgType.ANSWER_PERMISSION, "behavior": "allow"})
    confirm = daemon._stream("S1").queue._items[0]           # at_front
    assert confirm.text == "Approved."
    assert confirm.prelude == ("/pitch/up.wav",)             # FakeSpeaker.pitch_asset
    assert confirm.control_cue      # flag unchanged
    assert speaker.cancels > 0                               # barge cleared the channel


def test_deny_binds_the_down_chirp():
    daemon, queue, speaker, sessions, config = make_daemon()
    sessions.set_foreground("S1", cwd="/x/alpha")
    daemon._pending_decisions["S1"] = {"event": threading.Event(), "behavior": None}
    _dispatch(daemon, {"type": MsgType.ANSWER_PERMISSION, "behavior": "deny"})
    confirm = daemon._stream("S1").queue._items[0]
    assert confirm.text == "Denied."
    assert confirm.prelude == ("/pitch/down.wav",)


def test_barge_then_chirp_then_confirm_strictly_ordered():
    daemon, queue, speaker, sessions, config = make_daemon()
    sessions.set_foreground("S1", cwd="/x/alpha")
    daemon._pending_decisions["S1"] = {"event": threading.Event(), "behavior": None}
    _dispatch(daemon, {"type": MsgType.ANSWER_PERMISSION, "behavior": "allow"})
    daemon._speak_loop_once()
    assert speaker.audio_paths == ["/pitch/up.wav", None]    # chirp, then the word
    assert speaker.spoken[-1] == "Approved."


def test_blocking_round_trip_request_then_answer():
    daemon, queue, speaker, sessions, config = make_daemon()
    sessions.set_foreground("S1", cwd="/x/alpha")
    out = {}

    def asker():
        out["reply"] = daemon._handle_message_guarded(
            {"type": MsgType.PERMISSION_REQUEST, "session": "S1",
             "tool": "Bash", "summary": "deploy"})

    t = threading.Thread(target=asker)
    t.start()
    # wait until the request has registered its pending decision, then answer
    deadline = threading.Event()
    for _ in range(200):
        if "S1" in daemon._pending_decisions:
            break
        deadline.wait(0.01)
    daemon._handle_message_guarded({"type": MsgType.ANSWER_PERMISSION, "behavior": "deny"})
    t.join(timeout=5.0)
    assert out["reply"] == {"decision": "deny"}


@pytest.mark.parametrize("previous_answer, behavior", [
    (None, "allow"), (None, "deny"), ("allow", "deny"), ("deny", "allow"),
])
def test_replacement_before_waiter_capture_never_shares_the_new_answer(
        monkeypatch, previous_answer, behavior):
    """A socket paused after dispatch must retain ITS request, even on replacement."""
    daemon, _, _, sessions, _ = make_daemon()
    sessions.set_foreground("S1", cwd="/x/alpha")
    entered = {name: threading.Event() for name in ("old", "new")}
    release = {name: threading.Event() for name in ("old", "new")}
    replies = {}
    real_wait = daemon._await_permission_decision

    def scheduled_wait(session, timeout, *args, **kwargs):
        name = threading.current_thread().name
        entered[name].set()
        assert release[name].wait(5.0), "test did not release the socket waiter"
        return real_wait(session, 1.0, *args, **kwargs)

    monkeypatch.setattr(daemon, "_await_permission_decision", scheduled_wait)

    def request(name):
        replies[name] = _dispatch(daemon, {
            "type": MsgType.PERMISSION_REQUEST, "session": "S1",
            "tool": "Bash", "summary": name + " command"})

    old = threading.Thread(target=request, args=("old",), name="old")
    new = threading.Thread(target=request, args=("new",), name="new")
    try:
        old.start()
        assert entered["old"].wait(5.0)
        if previous_answer is not None:
            _dispatch(daemon, {"type": MsgType.ANSWER_PERMISSION,
                               "behavior": previous_answer})
        new.start()
        assert entered["new"].wait(5.0)
        current = daemon._pending_decisions["S1"]
        _dispatch(daemon, {"type": MsgType.ANSWER_PERMISSION, "behavior": behavior})
        # Let the old socket finish first: a session-only lookup steals the new
        # answer and removes its slot before the new socket can read it.
        release["old"].set()
        old.join(5.0)
        assert not old.is_alive()
        assert replies["old"] == {"decision": previous_answer}
        assert daemon._pending_decisions.get("S1") is current
        release["new"].set()
        new.join(5.0)
        assert not old.is_alive()
        assert not new.is_alive()
        assert replies["new"] == {"decision": behavior}
        assert "S1" not in daemon._pending_decisions
    finally:
        for gate in release.values():
            gate.set()
        with daemon._state.transaction():
            for pending in daemon._pending_decisions.values():
                pending["event"].set()
        for thread in (old, new):
            if thread.ident is not None:
                thread.join(5.0)


def test_mixed_source_permission_redirection_names_actual_asker():
    daemon, _, speaker, sessions, _ = make_daemon(foreground=None)
    sid = "11111111-1111-4111-8111-111111111111"
    claude = sessions.bind_source("claude", sid, cwd="/x/repo")
    codex = sessions.bind_source("codex", sid, cwd="/x/repo")
    sessions.focus(claude)
    with daemon._state.transaction():
        daemon.handle_message({"type": MsgType.PERMISSION_REQUEST, "agent": "codex",
                               "session": sid, "tool": "Bash", "summary": "Deploy?"})
    pending = daemon._pending_decisions[codex]
    _dispatch(daemon, {"type": MsgType.ANSWER_PERMISSION, "behavior": "allow"})
    daemon._speak_loop_once()
    assert any("Codex repo" in text for text in speaker.spoken)
    assert pending["behavior"] is None and not pending["event"].is_set()
    assert "error_misdirected" in speaker.earcons


@pytest.mark.parametrize('agent, expected', [
    # red-probe: characterization — legacy fallback predates routing; exact mutants 12/14 fail it.
    (None, 'No ask here — another session is asking.'),
    ('codex', 'No ask here — Codex another session is asking.'),
])
def test_misdirected_permission_without_folder_keeps_audible_source_and_fallback(agent, expected):
    daemon, _, speaker, sessions, _ = make_daemon(foreground=None)
    sessions.set_foreground('keyboard', cwd='/work/editor')
    native = '22222222-2222-4222-8222-222222222222'
    request = {'type': MsgType.PERMISSION_REQUEST, 'session': native,
               'tool': 'Bash', 'summary': 'Deploy?'}
    if agent:
        request['agent'] = agent
    with daemon._state.transaction():
        sentinel = daemon.handle_message(request)
    _dispatch(daemon, {'type': MsgType.ANSWER_PERMISSION, 'behavior': 'allow'})
    daemon._speak_loop_once()
    assert speaker.spoken[-1] == expected
    assert sentinel['pending']['behavior'] is None
    assert not sentinel['pending']['event'].is_set()


@pytest.mark.parametrize('count', [1, 2])
def test_native_question_advisory_names_digit_escape_and_multiple_question_navigation(count):
    from sonari.daemon.features.decisions import _choice_text
    question = {'question': 'Which target?', 'options': [{'label': 'Mobile', 'description': 'Touch.'}]}
    expected = ' '.join(['Which target? Option 1: Mobile. Touch. Option 2: None of the above; add notes.'] * count)
    expected += ' Digit selection is immediate. Escape interrupts the turn.'
    if count > 1:
        expected += ' Use arrow keys to move between questions.'
    assert _choice_text({'native_codex': True, 'questions': [question] * count}) == expected


def test_native_plan_advisory_names_all_native_actions_and_possible_picker_expiry():
    from sonari.daemon.features.decisions import _plan_text
    assert _plan_text({'native_codex': True, 'text': 'Build it.'}) == (
        'Plan ready. Build it. Native options: implement; clear context and implement; '
        'stay in Plan mode. The native picker may have closed since this advisory.')


def test_rejected_permission_registration_returns_native_fallback_and_clears_prompt():
    from sonari.daemon.features.decisions import on_permission_request
    daemon, *_ = make_daemon()
    message = {'type': MsgType.PERMISSION_REQUEST, 'session': 'S1', 'tool': 'Bash', 'summary': 'Read file'}
    with daemon._state.transaction():
        daemon._ctx.bind(message)
        assert on_permission_request(daemon._ctx, message, register=lambda pending: False) == {'decision': None}
    assert 'S1' not in daemon._pending_decisions
    assert not any(i.is_decision for i in daemon._stream('S1').queue._items)
