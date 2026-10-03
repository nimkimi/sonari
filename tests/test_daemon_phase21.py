from sonari.protocol import MsgType, PROTOCOL_VERSION
from tests.daemon_helpers import make_daemon, stream_queue


def _msg(mtype, session=None, **extra):
    d = {"v": PROTOCOL_VERSION, "type": mtype}
    if session is not None:
        d["session"] = session
    d.update(extra)
    return d


def _prose(daemon, session, text, index=0, final=True):
    daemon.handle_message(_msg(MsgType.PROSE, session, delta=text, index=index,
                               final=final))


def _last(h, s):
    """Whole-session oracle for the most recent message group (trim wave 2
    deleted history.last_message; this mirrors it exactly, as test_history.py's
    _last does). Reads to_state(), NOT the current-turn-only message_ids()."""
    ents = h.to_state().get(s, {}).get("entries", [])
    return h.entries_for_message(s, ents[-1]["msg_id"]) if ents else []


def _drain_one(daemon, queue, speaker):
    """Pop one queued item and run it through the speak-loop bookkeeping."""
    item = queue.pop_next()
    assert item is not None
    completed = speaker.speak(item.text)
    daemon.note_spoken(item, completed)
    return item


# --- recording -------------------------------------------------------------

def test_prose_chunks_recorded_per_session():
    daemon, queue, speaker, sessions, config = make_daemon(foreground="fg")
    _prose(daemon, "fg", "One. Two. ")
    assert [e.text for e in daemon.history.unheard("fg")] == ["One.", "Two."]


def test_final_closes_the_message_group():
    daemon, queue, speaker, sessions, config = make_daemon(foreground="fg")
    _prose(daemon, "fg", "First. ")
    _prose(daemon, "fg", "Second. ")
    assert [e.text for e in _last(daemon.history, "fg")] == ["Second."]


# --- heard marking ----------------------------------------------------------

def test_completed_speech_marks_heard():
    daemon, queue, speaker, sessions, config = make_daemon(foreground="fg")
    _prose(daemon, "fg", "Hello there. ")
    _drain_one(daemon, queue, speaker)
    assert daemon.history.unheard("fg") == []


def test_interrupted_sentence_stays_unheard():
    daemon, queue, speaker, sessions, config = make_daemon(foreground="fg")
    _prose(daemon, "fg", "Hello there. ")
    speaker.complete = False                      # simulate cancel mid-sentence
    _drain_one(daemon, queue, speaker)
    assert [e.text for e in daemon.history.unheard("fg")] == ["Hello there."]


def test_stop_leaves_entries_unheard():
    daemon, queue, speaker, sessions, config = make_daemon(foreground="fg")
    _prose(daemon, "fg", "A. B. ")
    daemon.handle_message(_msg(MsgType.STOP))
    assert len(queue) == 0
    assert [e.text for e in daemon.history.unheard("fg")] == ["A.", "B."]


def test_user_prompt_flush_persists_prior_turn_and_snaps_to_live():
    # Stage 4 (was test_user_prompt_flush_resets_history): a new prompt (FLUSH) no
    # longer WIPES history. The prior turn's transcript PERSISTS (navigable later in
    # Stage 5); FLUSH opens a fresh turn, so the current-turn views are empty
    # (snapped to the live edge) but the prior turn is retained.
    daemon, queue, speaker, sessions, config = make_daemon(foreground="fg")
    _prose(daemon, "fg", "Old stuff. ")
    daemon.handle_message(_msg(MsgType.FLUSH, "fg"))
    # current turn is empty -> nothing to navigate yet, nothing unheard (live edge)
    assert daemon.history.message_ids("fg") == []
    assert daemon.history.unheard("fg") == []
    # but the prior turn PERSISTS (Stage 3 wiped it here; Stage 4 keeps it)
    assert [e.text for e in _last(daemon.history, "fg")] == ["Old stuff."]


def test_session_end_still_clears_history():
    daemon, queue, speaker, sessions, config = make_daemon(foreground="fg")
    _prose(daemon, "fg", "Some text. ")
    daemon.handle_message(_msg(MsgType.SESSION_END, "fg"))
    assert _last(daemon.history, "fg") == []
    assert daemon.history.unheard("fg") == []
    assert daemon.history.message_ids("fg") == []


def test_history_cap_comes_from_config():
    daemon, queue, speaker, sessions, config = make_daemon(foreground="fg")
    assert daemon.history._cap == config["history_cap"] == 200


def _direct_daemon(**cfg_overrides):
    """A SpeechDaemon built WITHOUT make_daemon's blanket config, so a
    NON-DEFAULT config value actually distinguishes real wiring from a
    hardcoded fallback that happens to coincide with config.DEFAULTS."""
    from sonari.config import DEFAULTS
    from sonari.daemon import SpeechDaemon
    from sonari.sessions import SessionManager
    from tests.daemon_helpers import FakeSpeaker

    config = {k: (v.copy() if isinstance(v, dict) else v) for k, v in DEFAULTS.items()}
    config["summarizer"] = "off"
    config.update(cfg_overrides)
    daemon = SpeechDaemon(FakeSpeaker(), SessionManager(), config)
    daemon._voices_provider = lambda: []
    return daemon


def test_history_cap_honors_a_non_default_config_value():
    """config.DEFAULTS also happens to be 200 (the hardcoded __init__ fallback),
    so the test above can't distinguish real config wiring from a fallback that
    coincidentally matches. A non-default value can."""
    daemon = _direct_daemon(history_cap=42)
    assert daemon.history._cap == 42


def test_backlog_cap_honors_a_non_default_config_value():
    """Sibling of the history_cap pin above: the ONE existing backlog_cap test
    (test_daemon_streams.py) sets daemon._backlog_cap directly post-construction,
    bypassing __init__'s own config.get(...) line entirely."""
    daemon = _direct_daemon(backlog_cap=42)
    assert daemon._backlog_cap == 42


def test_backlog_cap_is_an_int_not_none_on_default_config():
    """queue.py treats cap=None as UNBOUNDED. __init__'s int(config.get(...))
    call must actually run -- a dropped int() coercion would silently make
    every session's backlog unbounded even under the DEFAULT config."""
    daemon = _direct_daemon()
    assert daemon._backlog_cap == 200
    assert isinstance(daemon._backlog_cap, int)


def test_restore_max_age_hours_honors_a_non_default_config_value():
    """Sibling of the history_cap/backlog_cap pins: restore_max_age_hours also
    reads via config.get(...) with a hardcoded-24 fallback that config.DEFAULTS
    coincidentally matches too. Per the staleness check's own comment, the
    measure is "AT THE LAST SAVE" -- how far the pile's newest entry trails a
    FRESH saved_wall, i.e. a session untouched across restarts while the file
    keeps getting re-saved. A 2h-untouched pile survives the DEFAULT (24h)
    window but must be DROPPED under a configured, aggressive 1h window --
    round-tripped through the real StateStore (_restore_state reads no
    argument; it loads from self._store)."""
    import time

    daemon = _direct_daemon(restore_max_age_hours=1)
    fresh_save = time.time()
    stale_entry = fresh_save - 2 * 3600.0   # untouched for 2h as of THIS save
    data = {
        "version": 1,
        "sessions": {},
        "streams": {},
        "history": {
            "ghost": {
                "msg_id": 1, "group_seq": 1, "turn_id": 1,
                "entries": [{"text": "hi", "kind": "prose", "msg_id": 1,
                            "seq": 0, "turn_id": 0, "heard": False,
                            "wall_stamp": stale_entry}],
            },
        },
        "saved_wall": fresh_save,
        "next_id": 5,
    }
    daemon._store.save(data)
    daemon._restore_state()
    assert daemon.history.session_ids() == []


# --- _installed_voices: every OTHER test masks this via make_daemon's blanket
# `_voices_provider = lambda: []` hermeticity override (SP5), so the real
# provider/cache branches below have never run under test. -----------------

class _FakeTts:
    def __init__(self, voices=None, raises=False):
        self._voices = voices if voices is not None else ["Alex", "Samantha"]
        self._raises = raises
        self.calls = 0

    def list_voices(self):
        self.calls += 1
        if self._raises:
            raise RuntimeError("say -v ? failed")
        return self._voices


class _FakePlatform:
    def __init__(self, tts):
        self.tts = tts


def _pristine_voices_daemon(**cfg_overrides):
    """Like _direct_daemon, but does NOT touch _voices_provider/_voices_cache
    after construction -- exercises the raw __init__ defaults, which
    _direct_daemon (and make_daemon) both blanket-override for hermeticity
    before any test ever sees this path."""
    from sonari.config import DEFAULTS
    from sonari.daemon import SpeechDaemon
    from sonari.sessions import SessionManager
    from tests.daemon_helpers import FakeSpeaker

    config = {k: (v.copy() if isinstance(v, dict) else v) for k, v in DEFAULTS.items()}
    config["summarizer"] = "off"
    config.update(cfg_overrides)
    return SpeechDaemon(FakeSpeaker(), SessionManager(), config)


def test_installed_voices_uses_the_provider_override_not_the_cache_path(monkeypatch):
    daemon = _direct_daemon()
    daemon._voices_provider = lambda: ["Provided"]
    tts = _FakeTts()
    monkeypatch.setattr("sonari.platform.get_platform", lambda: _FakePlatform(tts))
    assert daemon._installed_voices() == ["Provided"]
    assert tts.calls == 0   # the provider branch must never reach list_voices()


def test_installed_voices_provider_and_cache_start_unset_and_populate(monkeypatch):
    """__init__'s PRISTINE defaults, nothing overwriting them afterward."""
    daemon = _pristine_voices_daemon()
    assert daemon._voices_provider is None
    assert daemon._voices_cache is None
    tts = _FakeTts(voices=["Alex", "Samantha"])
    monkeypatch.setattr("sonari.platform.get_platform", lambda: _FakePlatform(tts))
    assert daemon._installed_voices() == ["Alex", "Samantha"]
    assert tts.calls == 1
    # Second call reuses the cache -- list_voices() must not run again.
    assert daemon._installed_voices() == ["Alex", "Samantha"]
    assert tts.calls == 1


def test_installed_voices_falls_back_to_empty_list_on_a_raising_backend(monkeypatch):
    daemon = _pristine_voices_daemon()
    tts = _FakeTts(raises=True)
    monkeypatch.setattr("sonari.platform.get_platform", lambda: _FakePlatform(tts))
    assert daemon._installed_voices() == []


# --- per-stream accumulation (was: voice continuity / capture) --------------

# Removed test_foreground_session_acquires_free_voice: voice-acquisition concept
# retired in the Stage 2 flip; foreground-enqueue is covered by
# test_enqueue_lands_in_the_sessions_own_stream_queue (tests/test_daemon_streams.py).


def test_nonforeground_response_accumulates_in_its_own_stream():
    # The flip: background "b" prose is no longer captured/dropped — it accumulates
    # in b's own stream (foreground "a" is unaffected).
    daemon, queue, speaker, sessions, config = make_daemon(foreground="a")
    _prose(daemon, "b", "Background. ")
    assert [i.text for i in stream_queue(daemon, "b")._items] == ["Background."]
    assert len(queue) == 0                                  # foreground a untouched
    assert [e.text for e in daemon.history.unheard("b")] == ["Background."]


def test_owner_keeps_voice_after_foreground_moves():
    # The flip: there is no voice owner. After foreground moves to b, a's continued
    # deltas accumulate in a's OWN stream (not lost, not auto-played).
    daemon, queue, speaker, sessions, config = make_daemon(foreground="a")
    _prose(daemon, "a", "A speaking. ", final=False)        # lands in a's stream
    sessions.set_foreground("b")                            # user prompts in b
    _prose(daemon, "a", "Still a. ", index=1, final=False)  # a keeps talking
    assert len(stream_queue(daemon, "a")) == 2              # accumulated, not lost


# Removed test_response_landing_on_busy_voice_stays_captured_to_its_end: capture +
# the H1 voice-busy hold are retired; a background session's output now accumulates
# in its own stream instead of being captured-to-history-only.


def test_backlog_accumulates_and_is_never_autostarted_for_background():
    # Was test_voice_frees_but_never_autostarts_nonforeground_backlog. The backlog
    # is no longer captured-and-silent: it sits in b's own stream, and the speak loop
    # (foreground a) never auto-plays it.
    daemon, queue, speaker, sessions, config = make_daemon(foreground="a")
    _prose(daemon, "b", "B backlog. ")                      # accumulates in b's stream
    assert len(stream_queue(daemon, "b")) == 1
    daemon._speak_loop_once()
    assert speaker.spoken == []                             # never auto-plays background
    assert len(queue) == 0                                  # foreground a has nothing


def test_choice_for_background_session_enqueues_to_its_own_stream():
    # Was test_choice_for_nonowner_is_captured_and_options_stored. The background "b"
    # choice now enqueues into b's own stream (not captured); options still stored.
    daemon, queue, speaker, sessions, config = make_daemon(foreground="a")
    _prose(daemon, "a", "A talking. ", final=False)
    sessions.set_foreground("b")
    daemon.handle_message(_msg(MsgType.CHOICE, "b", questions=[
        {"question": "Pick one?", "options": [{"label": "X"}, {"label": "Y"}]}
    ]))
    assert len(stream_queue(daemon, "b")) == 1              # b's choice -> b's stream
    assert [i.text for i in queue._items] == ["A talking."]  # a's prose stays in a's stream
    assert "Pick one?" in daemon._stream("b").options       # reread works on return
    assert daemon.history.unheard("b")


# --- reread_options ----------------------------------------------------------

def _choice(daemon, session, questions):
    daemon.handle_message(_msg(MsgType.CHOICE, session, questions=questions))


def test_choice_speaks_descriptions_and_numbers():
    daemon, queue, speaker, sessions, config = make_daemon(foreground="fg")
    _choice(daemon, "fg", [{
        "question": "Auth method?",
        "options": [
            {"label": "OAuth", "description": "Use Google sign-in"},
            {"label": "Magic link"},
        ],
    }])
    item = queue.pop_next()
    assert "Option 1: OAuth. Use Google sign-in." in item.text
    assert "Option 2: Magic link." in item.text


def test_multiselect_announced_up_front():
    daemon, queue, speaker, sessions, config = make_daemon(foreground="fg")
    _choice(daemon, "fg", [{
        "question": "Pick features.",
        "multiSelect": True,
        "options": [{"label": "A"}, {"label": "B"}],
    }])
    item = queue.pop_next()
    assert "This is a multi-select; you can pick more than one." in item.text


def test_reread_speaks_current_options_not_queue_tail():
    # REREAD reads from the dedicated _options slot, not from whatever text is
    # currently at the queue tail. Drain the original choice item (queue tail
    # moves on), then reread — the slot still holds the choice text.
    daemon, queue, speaker, sessions, config = make_daemon(foreground="fg")
    _choice(daemon, "fg", [{"question": "Q?", "options": [{"label": "X"}]}])
    while len(queue):
        _drain_one(daemon, queue, speaker)
    # Enqueue unrelated prose WITHOUT final=True so the options slot stays open.
    daemon.handle_message(_msg(MsgType.PROSE, "fg", delta="Other speech. ",
                               index=0, final=False))
    while len(queue):
        _drain_one(daemon, queue, speaker)
    daemon.handle_message(_msg(MsgType.REREAD_OPTIONS))
    item = queue.pop_next()
    assert "Option 1: X." in item.text                       # the options, not the tail


def test_reread_with_no_active_options_says_so():
    daemon, queue, speaker, sessions, config = make_daemon(foreground="fg")
    daemon.handle_message(_msg(MsgType.REREAD_OPTIONS))
    item = queue.pop_next()
    assert item.text == "No options right now."


def test_reread_after_flush_says_no_options():
    daemon, queue, speaker, sessions, config = make_daemon(foreground="fg")
    _choice(daemon, "fg", [{"question": "Q?", "options": [{"label": "X"}]}])
    daemon.handle_message(_msg(MsgType.FLUSH, "fg"))
    daemon.handle_message(_msg(MsgType.REREAD_OPTIONS))
    item = queue.pop_next()
    assert item.text == "No options right now."


def test_reread_is_per_session():
    daemon, queue, speaker, sessions, config = make_daemon(foreground="a")
    _choice(daemon, "b", [{"question": "B q?", "options": [{"label": "BB"}]}])
    daemon.handle_message(_msg(MsgType.REREAD_OPTIONS))      # fg=a has none
    item = queue.pop_next()
    assert item.text == "No options right now."


# --- permission text fallback ----------------------------------------------

def test_permission_uses_message_when_action_empty():
    daemon, queue, speaker, sessions, config = make_daemon(foreground="fg")
    daemon.handle_message(_msg(MsgType.PERMISSION, "fg", action="",
                               message="Claude needs your permission."))
    item = queue.pop_next()
    assert "Claude needs your permission." in item.text
    daemon.handle_message(_msg(MsgType.REREAD_OPTIONS))
    assert "Claude needs your permission." in queue.pop_next().text


def test_permission_falls_back_to_generic_cue_without_action_or_message():
    daemon, queue, speaker, sessions, config = make_daemon(foreground="fg")
    daemon.handle_message(_msg(MsgType.PERMISSION, "fg", action="", message=""))
    item = queue.pop_next()
    assert "Permission needed." in item.text
