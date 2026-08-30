"""W12 (spec §13): "say that again" — the single most frequent by-ear need.
Captures the last COMPLETED non-control_cue utterance AS SPOKEN (prefix
included); replays it with the ⌃⌘W capture-park-resume discipline; idempotent."""
from sonari.protocol import PROTOCOL_VERSION
from sonari.queue import SpeechItem
from tests.daemon_helpers import make_daemon, stream_queue


def _msg(t, session, **kw):
    return {"v": PROTOCOL_VERSION, "type": t, "session": session, **kw}


def test_repeat_speaks_the_last_content_utterance_verbatim_including_prefix():
    daemon, queue, speaker, sessions, config = make_daemon()
    sessions.register("b", cwd="/x/b")
    daemon._enqueue("fg", "prose", "first thing.", False)
    daemon._speak_loop_once()
    sessions.set_speaker("b")
    daemon._enqueue("b", "prose", "second thing.", False)
    daemon._speak_loop_once()
    assert speaker.spoken[-1] == "b. second thing."    # prefixed: the voice switched
    daemon.handle_message(_msg("repeat_last", "b"))
    daemon._speak_loop_once()
    assert speaker.spoken[-1] == "b. second thing."    # verbatim = what your ear got


def test_repeat_is_idempotent_across_presses():
    daemon, queue, speaker, sessions, config = make_daemon()
    daemon._enqueue("fg", "prose", "content.", False)
    daemon._speak_loop_once()
    for _ in range(3):
        daemon.handle_message(_msg("repeat_last", "fg"))
        daemon._speak_loop_once()
    assert speaker.spoken[-3:] == ["content."] * 3     # the repeat never becomes the target


def test_control_cues_are_never_the_repeat_target():
    daemon, queue, speaker, sessions, config = make_daemon()
    daemon._enqueue("fg", "prose", "content.", False)
    daemon._speak_loop_once()
    daemon.handle_message(_msg("where_am_i", "fg"))
    daemon._speak_loop_once()                          # the ⌃⌘W readout (control_cue)
    daemon.handle_message(_msg("repeat_last", "fg"))
    daemon._speak_loop_once()
    assert speaker.spoken[-1] == "content."            # chrome excluded


def test_stop_session_resume_does_not_become_the_repeat_target():
    # ⌃⌘S-start's "Resumed." is enqueued control_cue=True precisely so it is
    # excluded from the W12 capture at host.py's completion site (the same
    # `elif completed and not item.control_cue:` this file's sibling test
    # above exercises for ⌃⌘W). If control_cue ever slips to False here,
    # "Resumed." silently becomes the next ⌃⌘R target instead of the real
    # content that was actually last heard.
    daemon, queue, speaker, sessions, config = make_daemon(foreground="A")
    daemon._enqueue("A", "prose", "real content.", False)
    daemon._speak_loop_once()                          # captures _last_utterance
    assert daemon._last_utterance == ("real content.", None)
    daemon.handle_message(_msg("stop_session", "A"))    # stop
    daemon.handle_message(_msg("stop_session", "A"))    # resume: speaks "Resumed."
    daemon._speak_loop_once()
    assert speaker.spoken[-1] == "Resumed."             # setup: the resume actually spoke
    assert daemon._last_utterance == ("real content.", None)   # unchanged by the resume


def test_interrupted_utterance_is_not_captured():
    daemon, queue, speaker, sessions, config = make_daemon()
    daemon._enqueue("fg", "prose", "content.", False)
    daemon._speak_loop_once()                          # captured
    speaker.complete = False
    daemon._enqueue("fg", "prose", "cut off.", False)
    daemon._speak_loop_once()                          # NOT completed -> not captured
    speaker.complete = True
    daemon.handle_message(_msg("repeat_last", "fg"))
    daemon._speak_loop_once()
    assert speaker.spoken[-1] == "content."


def test_repeat_parks_and_resumes_the_interrupted_item():
    daemon, queue, speaker, sessions, config = make_daemon()
    daemon._enqueue("fg", "prose", "earlier content.", False)
    daemon._speak_loop_once()                          # captured as last utterance
    inflight = SpeechItem(id=999, session="fg", kind="prose",
                          text="interrupted.", is_decision=False)
    daemon._current_item = inflight                    # simulate mid-utterance
    daemon.handle_message(_msg("repeat_last", "fg"))
    assert speaker.cancels == 1                        # barge-in
    texts = [it.text for it in queue._items]
    assert texts[0] == "earlier content."              # the repeat leads
    assert texts[1] == "interrupted."                  # parked DEEPER — resumes after


def test_repeat_requeues_the_interrupted_item_ahead_of_existing_backlog():
    # The test above starts from an empty queue, so it can't tell an at_front
    # requeue from an appended one -- both land as [interrupted.] either way.
    # Pre-seed real backlog behind fg first: the requeue MUST still land ahead
    # of it (at_front=True), or the entire pre-existing backlog would play
    # before the interrupted utterance resumes, violating the handler's own
    # documented contract ("the ear hears repeat, then the resumed utterance").
    daemon, queue, speaker, sessions, config = make_daemon()
    daemon._enqueue("fg", "prose", "earlier content.", False)
    daemon._speak_loop_once()                          # captured as last utterance
    daemon._enqueue("fg", "prose", "backlog item", False)   # already queued behind fg
    inflight = SpeechItem(id=999, session="fg", kind="prose",
                          text="interrupted.", is_decision=False)
    daemon._current_item = inflight
    daemon.handle_message(_msg("repeat_last", "fg"))
    texts = [it.text for it in queue._items]
    assert texts.index("interrupted.") < texts.index("backlog item")


def test_repeat_rethreads_the_interrupted_items_pending_heard_entry():
    # The interrupted item's history entry must survive the barge-in requeue
    # under a NEW pending_heard id (the requeued item gets a fresh id via
    # _alloc_id) -- otherwise the original entry is permanently orphaned and
    # can never be marked heard again by any future skip/jump/completion.
    daemon, queue, speaker, sessions, config = make_daemon()
    daemon._enqueue("fg", "prose", "earlier content.", False)
    daemon._speak_loop_once()                          # captured as last utterance
    entry = daemon.history.record("fg", "prose", "interrupted.")
    inflight = SpeechItem(id=daemon._alloc_id(), session="fg", kind="prose",
                          text="interrupted.", is_decision=False)
    daemon._current_item = inflight
    daemon._pending_heard[inflight.id] = entry
    before_ids = set(daemon._pending_heard)
    daemon.handle_message(_msg("repeat_last", "fg"))
    new_ids = set(daemon._pending_heard) - before_ids
    assert len(new_ids) == 1
    assert daemon._pending_heard[new_ids.pop()] is entry


def test_nothing_to_repeat_is_a_spoken_cue_not_an_error():
    daemon, queue, speaker, sessions, config = make_daemon()
    daemon.handle_message(_msg("repeat_last", "fg"))
    daemon._speak_loop_once()
    assert speaker.spoken[-1] == "Nothing to repeat."
    assert speaker.earcons == []                       # an empty repeat is not a mis-press


def test_nothing_to_repeat_jumps_ahead_of_queued_content():
    # Same barge-in-class contract as the confirmation cues elsewhere in the
    # module: with no _last_utterance, "Nothing to repeat." must land AHEAD
    # of whatever is already queued, not behind it.
    daemon, queue, speaker, sessions, config = make_daemon()
    daemon._enqueue("fg", "prose", "queued content.", False)   # already queued
    daemon.handle_message(_msg("repeat_last", "fg"))
    assert queue._items[0].text == "Nothing to repeat."


def test_no_speaker_routes_to_a_playable_workspace():
    daemon, queue, speaker, sessions, config = make_daemon()
    daemon._enqueue("fg", "prose", "content.", False)
    daemon._speak_loop_once()
    sessions.set_speaker(None)                         # voice released
    daemon.handle_message(_msg("repeat_last", "fg"))
    assert [it.text for it in queue._items] == ["content."]   # fg = playable workspace


def test_no_speaker_and_muted_workspace_plays_error_tone():
    daemon, queue, speaker, sessions, config = make_daemon()
    daemon._enqueue("fg", "prose", "content.", False)
    daemon._speak_loop_once()
    sessions.set_speaker(None)
    daemon._stream("fg").stopped = True
    daemon.handle_message(_msg("repeat_last", "fg"))
    assert speaker.earcons == ["error"]                # mirror ⌃⌘W's None-speaker branch
