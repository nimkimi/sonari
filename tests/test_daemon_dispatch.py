from __future__ import annotations

"""Task 3.5 pins: dispatch-under-lock, unknown-type, and reply-row."""

import pytest

from tests.daemon_helpers import make_daemon


def test_dispatch_under_lock_handle_message_guarded():
    """Dispatch runs while the transaction lock is held (socket path)."""
    daemon, _queue, _speaker, _sessions, _config = make_daemon()
    from sonari.daemon import registry
    recorded = []
    original = registry.HANDLERS["ping"]

    def recording_ping(ctx, msg):
        recorded.append(daemon._lock.locked())
        return original(ctx, msg)

    registry.HANDLERS["ping"] = recording_ping
    try:
        daemon._handle_message_guarded({"type": "ping"})
    finally:
        registry.HANDLERS["ping"] = original
    assert recorded == [True], "expected lock held during dispatch, got: {0}".format(recorded)


def test_dispatch_under_lock_dispatch_hotkey():
    """Dispatch runs while the transaction lock is held (hotkey path)."""
    daemon, _queue, _speaker, _sessions, _config = make_daemon()
    from sonari.daemon import registry
    recorded = []
    original = registry.HANDLERS["ping"]

    def recording_ping(ctx, msg):
        recorded.append(daemon._lock.locked())
        return original(ctx, msg)

    registry.HANDLERS["ping"] = recording_ping
    try:
        daemon._dispatch_hotkey({"type": "ping"})
    finally:
        registry.HANDLERS["ping"] = original
    assert recorded == [True], "expected lock held during hotkey dispatch, got: {0}".format(recorded)


def test_unknown_type_returns_none_no_raise():
    """handle_message with an unrecognized type returns None without raising."""
    daemon, _queue, _speaker, _sessions, _config = make_daemon()
    result = daemon.handle_message({"type": "nonexistent"})
    assert result is None


def test_ping_returns_ok_dict():
    """handle_message for ping returns the reply dict (exception #2: reply row)."""
    daemon, _queue, _speaker, _sessions, _config = make_daemon()
    result = daemon.handle_message({"type": "ping"})
    assert result == {"ok": True}


def test_status_returns_snapshot_dict():
    """handle_message for status returns the config snapshot dict."""
    daemon, _queue, _speaker, _sessions, _config = make_daemon()
    result = daemon.handle_message({"type": "status"})
    assert isinstance(result, dict)
    assert "verbosity" in result
    assert "rate" in result
    assert "voice" in result
    assert "foreground" in result
    assert "queue_len" in result
    assert "minqueue" in result



NATIVE_ID = "11111111-1111-4111-8111-111111111111"


def test_source_first_foreground_uses_internal_key_without_changing_wire_message():
    daemon, _, _, sessions, _ = make_daemon(foreground=None)
    wire = {"type": "set_foreground", "agent": "codex", "session": NATIVE_ID,
            "cwd": "/work/repo", "model": "gpt-6-astra"}
    daemon._handle_message_guarded(wire)
    assert sessions.foreground() == "codex:" + NATIVE_ID
    assert daemon._ctx.session == "codex:" + NATIVE_ID
    assert sessions.source("codex:" + NATIVE_ID).model == "gpt-6-astra"
    assert wire["session"] == NATIVE_ID


def test_source_same_native_uuid_isolates_prose_streams_and_permission_requests():
    daemon, *_ = make_daemon(foreground=None)
    replies = {}
    for agent in ("claude", "codex"):
        daemon._handle_message_guarded({"type": "prose", "agent": agent,
                                       "session": NATIVE_ID, "delta": agent + " prose.", "final": True})
        # Direct dispatch retains the waiter sentinel without blocking the test.
        with daemon._lock:
            replies[agent] = daemon.handle_message({"type": "permission_request", "agent": agent,
                "session": NATIVE_ID, "tool_name": "Bash", "tool_input": {"command": agent}})
    for agent, key in (("claude", NATIVE_ID), ("codex", "codex:" + NATIVE_ID)):
        assert replies[agent]["session"] == key
        texts = [e.text for e in daemon.history.unheard(key)]
        assert agent + " prose." in texts
        assert ("codex" if agent == "claude" else "claude") + " prose." not in texts
        assert len(daemon._streams[key].queue) > 0
        assert all(item.session == key for item in daemon._streams[key].queue._items)
        assert daemon._pending_decisions[key] is replies[agent]["pending"]
    assert replies["claude"]["pending"] is not replies["codex"]["pending"]


@pytest.mark.parametrize("agent", ["claude", "codex"])
@pytest.mark.parametrize("pile", ["history", "stream"])
def test_source_adopts_exact_orphan_pile_without_touching_unrelated_history(agent, pile):
    daemon, *_ = make_daemon(foreground=None)
    daemon.history.record("unrelated", "prose", "Keep unrelated.")
    if pile == "history":
        daemon.history.record(NATIVE_ID, "prose", "Old history.")
    else:
        daemon._stream(NATIVE_ID).stopped = True
    daemon._handle_message_guarded({"type": "prose", "agent": agent,
                                   "session": NATIVE_ID, "delta": "Resumed history.", "final": True})
    assert "Resumed history." in [e.text for e in daemon.history.unheard(NATIVE_ID)]
    assert daemon.sessions.source(NATIVE_ID).legacy_history is True
    assert [e.text for e in daemon.history.unheard("unrelated")] == ["Keep unrelated."]
    assert "unrelated" not in daemon.sessions.session_ids()


@pytest.mark.parametrize("metadata", [
    {"agent": "codex", "session": "bad"},
    {"agent": "other", "session": NATIVE_ID},
    {"agent": "codex", "session": NATIVE_ID, "model": 42},
    {"agent": None, "session": NATIVE_ID},
])
def test_source_invalid_ingress_does_not_change_context_quarantine_or_state(metadata):
    daemon, _, speaker, sessions, _ = make_daemon(foreground=None)
    sessions.load_state({metadata["session"]: {"folder": "keep", "number": 1}})
    daemon._ctx.bind({"session": "original-context"})
    before = sessions.to_state()
    result = daemon._handle_message_guarded({"type": "set_foreground", "cwd": "/work/wrong", **metadata})
    assert result is None
    assert sessions.to_state() == before
    assert sessions.is_provisional(metadata["session"])
    assert sessions.foreground() is None
    assert daemon._ctx.session == "original-context"
    assert dict(daemon._streams) == {}
    assert speaker.spoken == [] and speaker.earcons == []


def test_source_namespace_collision_rejects_before_legacy_quarantine_clear():
    daemon, *_ = make_daemon(foreground=None)
    daemon.sessions.load_state({NATIVE_ID: {"folder": "old", "number": 1},
        "codex:" + NATIVE_ID: {"folder": "arbitrary", "number": 2}})
    daemon._handle_message_guarded({"type": "prose", "agent": "codex", "session": NATIVE_ID,
                                   "delta": "Must not land.", "final": True})
    assert daemon.history.unheard(NATIVE_ID) == []
    assert daemon.history.unheard("codex:" + NATIVE_ID) == []
    assert daemon.sessions.is_provisional(NATIVE_ID)


def test_source_quarantine_clears_resolved_session_and_leaves_raw_foreign_pending():
    daemon, *_ = make_daemon(foreground=None)
    sm = daemon.sessions
    sm.bind_source("claude", NATIVE_ID)
    sm.bind_source("codex", NATIVE_ID)
    sm.load_state(sm.to_state())
    daemon._handle_message_guarded({"type": "prose", "agent": "codex", "session": NATIVE_ID,
                                   "delta": "Back.", "final": True})
    assert sm.is_provisional(NATIVE_ID)
    assert not sm.is_provisional("codex:" + NATIVE_ID)


def test_source_internal_controls_and_untyped_events_keep_raw_routing():
    daemon, *_ = make_daemon(foreground=None)
    daemon._handle_message_guarded({"type": "prose", "session": NATIVE_ID, "delta": "Legacy.", "final": True})
    assert [e.text for e in daemon.history.unheard(NATIVE_ID)] == ["Legacy."]
    assert daemon.handle_message({"type": "ping", "agent": "codex", "session": NATIVE_ID}) == {"ok": True}
    assert daemon.sessions.session_ids() == []


def test_ping_source_capability_requires_explicit_request():
    daemon, *_ = make_daemon()
    assert daemon.handle_message({"type": "ping", "capabilities": True}) == {
        "ok": True, "capabilities": {"session_source": 1, "codex_transcript": 1}}
    assert daemon.handle_message({"type": "ping", "capabilities": False}) == {"ok": True}


@pytest.mark.parametrize("pile", ["history", "stream"])
def test_source_untyped_orphan_namespace_is_never_overwritten(pile):
    daemon, *_ = make_daemon(foreground=None)
    key = "codex:" + NATIVE_ID
    if pile == "history":
        daemon.history.record(key, "prose", "Unbound legacy.")
    else:
        daemon._stream(key).stopped = True
    daemon._handle_message_guarded({"type": "prose", "agent": "codex", "session": NATIVE_ID,
                                   "delta": "Must not land.", "final": True})
    assert daemon.sessions.session_ids() == []
    assert "Must not land." not in [e.text for e in daemon.history.unheard(key)]
    assert daemon.history.unheard(NATIVE_ID) == []


def test_source_invalid_permission_request_returns_terminal_fallback():
    daemon, *_ = make_daemon(foreground=None)
    with daemon._lock:
        result = daemon.handle_message({"type": "permission_request", "agent": "codex",
                                       "session": "invalid"})
    assert result == {"decision": None}
    assert daemon.sessions.session_ids() == []
    assert dict(daemon._streams) == {}


def test_source_untyped_hook_cannot_access_a_known_typed_namespace():
    daemon, *_ = make_daemon(foreground=None)
    key = daemon.sessions.bind_source("codex", NATIVE_ID)
    daemon.sessions.load_state(daemon.sessions.to_state())
    daemon._ctx.bind({"session": "before"})
    daemon._handle_message_guarded({"type": "prose", "session": key,
                                   "delta": "Unbound input.", "final": True})
    assert daemon.history.unheard(key) == []
    assert daemon.sessions.is_provisional(key)
    assert daemon._ctx.session == "before"


def test_source_untyped_arbitrary_legacy_key_is_still_usable():
    daemon, *_ = make_daemon(foreground=None)
    key = "codex:" + NATIVE_ID
    daemon.sessions.register(key)
    daemon._handle_message_guarded({"type": "prose", "session": key,
                                   "delta": "Legacy input.", "final": True})
    assert [e.text for e in daemon.history.unheard(key)] == ["Legacy input."]
    assert daemon.sessions.source(key).agent is None


@pytest.mark.parametrize("kind", ["prose", "choice", "plan", "tool_announce", "permission",
    "earcon", "flush", "session_start", "session_end", "set_foreground", "permission_request"])
def test_source_every_native_event_rejects_invalid_metadata_before_dispatch(kind):
    daemon, _, speaker, sessions, _ = make_daemon(foreground=None)
    sessions.load_state({NATIVE_ID: {"folder": "keep", "number": 1}})
    daemon.history.record(NATIVE_ID, "prose", "Preserve.")
    daemon._ctx.bind({"session": "before"})
    with daemon._lock:
        daemon.handle_message({"type": kind, "agent": "invalid", "session": NATIVE_ID,
                               "delta": "Wrong.", "final": True, "text": "Wrong."})
    assert daemon._ctx.session == "before"
    assert sessions.is_provisional(NATIVE_ID)
    assert [e.text for e in daemon.history.unheard(NATIVE_ID)] == ["Preserve."]
    assert speaker.spoken == [] and speaker.earcons == []
    assert dict(daemon._streams) == {}


def test_source_session_end_removes_only_its_harness():
    daemon, *_ = make_daemon(foreground=None)
    for agent in ("claude", "codex"):
        daemon._handle_message_guarded({"type": "prose", "agent": agent, "session": NATIVE_ID,
                                       "delta": agent + " history.", "final": True})
    daemon._handle_message_guarded({"type": "session_end", "agent": "codex", "session": NATIVE_ID})
    assert daemon.sessions.session_ids() == [NATIVE_ID]
    assert [e.text for e in daemon.history.unheard(NATIVE_ID)] == ["claude history."]
    assert daemon.history.unheard("codex:" + NATIVE_ID) == []
    assert "codex:" + NATIVE_ID not in daemon._streams


@pytest.mark.parametrize("agent,key", [("claude", NATIVE_ID), ("codex", "codex:" + NATIVE_ID)])
def test_source_content_before_start_keeps_its_workspace_name(agent, key):
    daemon, *_ = make_daemon(foreground=None)
    daemon._handle_message_guarded({"type": "prose", "agent": agent, "session": NATIVE_ID,
                                   "cwd": "/work/repo", "delta": "Recovered output.", "final": True})
    assert daemon.sessions.folder(key) == "repo"
    assert [entry.text for entry in daemon.history.unheard(key)] == ["Recovered output."]
