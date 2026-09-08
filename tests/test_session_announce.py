"""The new-session announce must survive the REAL hook emission.

SessionStart emits TWO messages (SET_FOREGROUND then SESSION_START) and the
first one registers the session — so any test that sends only the bare
SESSION_START proves nothing about production. These drive
hooks_entry.handle_event's actual output.
"""
import shlex

import pytest

from sonari import hooks_entry
from tests.daemon_helpers import make_daemon


def _spoken(daemon):
    return [i.text for st in daemon._streams.values() for i in st.queue._items]


def _feed(daemon, event, payload):
    for m in hooks_entry.handle_event(event, payload):
        daemon.handle_message(m)


def test_a_new_session_announces_itself_through_the_real_hook_sequence():
    daemon, _q, _sp, _se, _c = make_daemon(foreground=None)
    _feed(daemon, "SessionStart", {"session_id": "s1", "cwd": "/x/myproj"})
    assert any("myproj" in t for t in _spoken(daemon)), (
        "the new-session announce did not fire for the real two-message sequence")


def test_the_announce_does_not_repeat_on_a_second_session_start():
    """Resume/clear/compact re-fire SessionStart for a known id; the announce
    must not repeat. This is the property is_new was there to provide."""
    daemon, _q, _sp, _se, _c = make_daemon(foreground=None)
    _feed(daemon, "SessionStart", {"session_id": "s1", "cwd": "/x/myproj"})
    before = len(_spoken(daemon))
    _feed(daemon, "SessionStart", {"session_id": "s1", "cwd": "/x/myproj"})
    assert len(_spoken(daemon)) == before, "the announce repeated on resume"


def test_a_second_distinct_session_announces_too():
    daemon, _q, _sp, _se, _c = make_daemon(foreground=None)
    _feed(daemon, "SessionStart", {"session_id": "s1", "cwd": "/x/one"})
    _feed(daemon, "SessionStart", {"session_id": "s2", "cwd": "/x/two"})
    spoken = " ".join(_spoken(daemon))
    assert "one" in spoken and "two" in spoken


def test_quiet_verbosity_still_suppresses_the_announce():
    daemon, _q, _sp, _se, _c = make_daemon(verbosity="quiet", foreground=None)
    _feed(daemon, "SessionStart", {"session_id": "s1", "cwd": "/x/myproj"})
    assert not any("myproj" in t for t in _spoken(daemon))


def test_claim_announce_is_a_one_shot_reset_by_unregister():
    from sonari.sessions import SessionManager
    sm = SessionManager()
    sm.register("s1", cwd="/x/myproj")
    assert sm.claim_announce("s1") is True
    assert sm.claim_announce("s1") is False
    sm.unregister("s1")
    sm.register("s1", cwd="/x/myproj")
    assert sm.claim_announce("s1") is True


def test_typed_hook_order_announces_mixed_source_and_keeps_quiet_silent(monkeypatch):
    from sonari.daemon.features import lifecycle
    monkeypatch.setattr(lifecycle, "_setup_health", lambda v: ("ok", None))
    sid = "11111111-1111-4111-8111-111111111111"
    for verbosity, expected in (("everything", ["1, repo.", "2, Codex repo."]),
                                ("quiet", [])):
        daemon, _, speaker, sessions, _ = make_daemon(verbosity=verbosity, foreground=None)
        for agent in ("claude", "codex"):
            for kind in ("set_foreground", "session_start"):
                daemon.handle_message({"type": kind, "agent": agent,
                                       "session": sid, "cwd": "/x/repo"})
            daemon._speak_loop_once()
        assert speaker.spoken == expected
        assert sessions.folder("codex:" + sid) == "repo"


def test_mixed_source_muted_birth_waits_for_resume_and_keeps_source_label(monkeypatch):
    from sonari.daemon.features import lifecycle
    monkeypatch.setattr(lifecycle, "_setup_health", lambda v: ("ok", None))
    daemon, _, speaker, sessions, _ = make_daemon(foreground=None)
    sid = "11111111-1111-4111-8111-111111111111"
    claude = sessions.bind_source("claude", sid, cwd="/x/repo")
    sessions.focus(claude)
    daemon.handle_message({"type": "stop_all"})
    daemon.handle_message({"type": "session_start", "agent": "codex", "session": sid,
                           "cwd": "/x/repo"})
    codex = "codex:" + sid
    assert daemon._stream(codex).announce_deferred
    assert not any("Codex" in text for text in _spoken(daemon))
    sessions.focus(codex)
    daemon.handle_message({"type": "stop_session"})
    for _ in range(4):
        daemon._speak_loop_once()
    assert "2, Codex repo." in speaker.spoken
    assert not daemon._stream(codex).stopped


@pytest.mark.parametrize("mixed", [False, True])
def test_registration_pregenerates_one_roster_snapshot_across_voice_repoint(tmp_path, monkeypatch, mixed):
    from sonari.daemon.features import lifecycle
    from sonari.spearcon import SpearconCache
    monkeypatch.setattr(lifecycle, "_setup_health", lambda v: ("ok", None))
    daemon, _, _, sessions, _ = make_daemon(foreground=None)
    sid = "11111111-1111-4111-8111-111111111111"
    sessions.bind_source("claude", sid, cwd="/x/backend")
    if mixed:
        sessions.bind_source("codex", sid, cwd="/x/frontend")
    else:
        sessions.register("other", cwd="/x/frontend")
    calls = []
    cache = SpearconCache(tmp_path, voice="Samantha", popen=calls.append,
                          voice_lister=lambda: "Samantha en_US # x\nAlex en_US # y\n")
    # Frontend is warm only for the new voice. It must still be included in the
    # batch chosen from Samantha's snapshot, even if Alex lands during backend.
    prefix = "Codex" if mixed else None
    cache.path_for("frontend", "Alex", source_name=prefix).write_bytes(b"warm")

    class RepointingDirectory:
        fired = False
        def __truediv__(self, name):
            if not self.fired:
                self.fired = True
                cache.set_voice("Alex")
            return tmp_path / name
        def mkdir(self, **kwargs):
            tmp_path.mkdir(**kwargs)

    cache._dir = RepointingDirectory()
    daemon._spearcons = cache
    daemon.handle_message({"type": "session_start", "agent": "claude",
                           "session": sid, "cwd": "/x/backend"})
    warmed = {shlex.split(call[2].split(" && ")[0])[-1] for call in calls}
    assert warmed == ({"Claude backend", "Codex frontend"} if mixed
                      else {"backend", "frontend"})
