"""M2: a press can land anywhere, including a stopped stream that is not --
or is no longer -- the speaker.

Counterfactual C1: Fork-2's commit-onto-muted does set_speaker(None) and THEN
enqueues the landing cue to the muted target, so the speaker-scoped scan could
never reach its own landing cue. Flipping the flag on every item in that
queue and ticking twenty times still produced SPOKEN=[].
Spec: docs/superpowers/specs/2026-08-28-receipts-design.md 4.4 M2.
"""
from tests.daemon_helpers import make_daemon
from sonari.protocol import MsgType
from sonari.queue import SpeechItem, SpeechQueue


def _msg(t, session, **kw):
    from sonari.protocol import PROTOCOL_VERSION
    return {"v": PROTOCOL_VERSION, "type": t, "session": session, **kw}


def test_oldest_control_cue_id_peeks_without_removing():
    q = SpeechQueue()
    q.enqueue(SpeechItem(id=7, session="A", kind="prose", text="narration",
                         is_decision=False))
    q.enqueue(SpeechItem(id=9, session="A", kind="prose", text="Stopped.",
                         is_decision=False, control_cue=True))
    assert q.oldest_control_cue_id() == 9
    assert len(q) == 2
    assert SpeechQueue().oldest_control_cue_id() is None


def test_oldest_control_cue_id_returns_the_one_pop_would_take():
    """The ordering itself, which nothing pinned: returning the LAST control
    cue instead of the first survived the whole suite.

    Two control cues, and the newer one is at the FRONT -- the shape 26
    at_front=True enqueue sites produce. The contract is not "lowest id"; it is
    "the id pop_control_cue will actually pop". _pop_held_control_cue ranks
    STREAMS by this id and then pops from the winner, so if the two disagree it
    ranks a stream by one cue and voices a different one.
    """
    q = SpeechQueue()
    q.enqueue(SpeechItem(id=7, session="A", kind="prose", text="narration",
                         is_decision=False))
    q.enqueue(SpeechItem(id=9, session="A", kind="prose", text="Stopped.",
                         is_decision=False, control_cue=True))
    q.enqueue_front(SpeechItem(id=12, session="A", kind="prose",
                               text="Oldest response.", is_decision=False,
                               control_cue=True))
    assert q.oldest_control_cue_id() == 12, "front-to-back, not lowest id"
    peeked = q.oldest_control_cue_id()
    assert q.pop_control_cue().id == peeked, (
        "the peek and the pop disagree -- the selector would rank a stream by "
        "one cue and then voice another")


def test_a_control_cue_on_a_stopped_non_speaker_stream_is_voiced():
    """C1, directly. speaker() is None; the cue must still be heard."""
    daemon, _, speaker, sessions, _ = make_daemon(foreground="A")
    sessions.register("B", cwd="/x/bravo")
    daemon._stream("B").stopped = True
    sessions.set_speaker(None)
    daemon._enqueue("B", "prose", "bravo.", False, control_cue=True)
    daemon._speak_loop_once()
    assert speaker.spoken == ["bravo."], (
        "a control cue on a stopped non-speaker stream was never reached"
    )


def test_the_oldest_control_cue_wins_across_two_stopped_streams():
    """Oldest-first by the daemon-global monotonic id -- the same ordering key
    _select_keep_going already uses, so there is no new ordering concept."""
    daemon, _, speaker, sessions, _ = make_daemon(foreground="A")
    for s in ("B", "C"):
        sessions.register(s, cwd="/x/" + s)
        daemon._stream(s).stopped = True
    sessions.set_speaker(None)
    daemon._enqueue("C", "prose", "charlie first", False, control_cue=True)
    daemon._enqueue("B", "prose", "bravo second", False, control_cue=True)
    daemon._speak_loop_once()
    daemon._speak_loop_once()
    assert speaker.spoken == ["charlie first", "bravo second"]


def test_ordinary_content_on_a_stopped_stream_is_still_held():
    """M2 widens WHICH stopped streams are scanned, not WHAT is eligible.
    Narration on a muted session stays silent -- that is what the mute is for.
    """
    daemon, _, speaker, sessions, _ = make_daemon(foreground="A")
    sessions.register("B", cwd="/x/bravo")
    daemon._stream("B").stopped = True
    sessions.set_speaker(None)
    daemon._enqueue("B", "prose", "narration", False)
    daemon._speak_loop_once()
    assert speaker.spoken == []
    assert len(daemon._stream("B").queue) == 1


def test_a_held_control_cue_on_a_background_stream_preempts_a_live_speaker():
    """The rollback lever, pinned. Spec risk-register row 3 (design doc
    ~line 899) sanctions M2's widened scan with a NAMED rollback: narrow
    _pop_held_control_cue back to {speaker(), workspace()}. All five of this
    file's other cases run with speaker() is None, so none of them reaches
    the actual claim -- that a control cue on a STOPPED stream that is
    NEITHER the speaker NOR the workspace preempts a LIVE speaker's own
    queued content on this very tick. Here A is speaker() (and workspace())
    with real queued content, D is a third, unrelated stopped stream holding
    only a control cue. If the scan were narrowed to {speaker(), workspace()}
    it would never look at D, and A's queued content would be spoken instead
    -- this assertion is exactly the one that flips under that rollback.
    """
    daemon, _, speaker, sessions, _ = make_daemon(foreground="A")
    sessions.set_speaker("A")
    sessions.register("D", cwd="/x/delta")
    daemon._stream("D").stopped = True
    daemon._enqueue("A", "prose", "speaker content", False)
    daemon._enqueue("D", "prose", "delta cue", False, control_cue=True)
    daemon._speak_loop_once()
    assert speaker.spoken == ["delta cue"], (
        "a held control cue on a stopped stream that is neither speaker() "
        "nor workspace() did not preempt the live speaker's own content"
    )
    assert len(daemon._stream("A").queue) == 1, (
        "the live speaker's queued content was popped even though the "
        "control cue preempted this tick -- it must stay queued for the "
        "next one, untouched by the preemption"
    )


def test_current_item_is_claimed_while_a_control_cue_is_mid_play():
    """The claim under the lock (self._state._current_item = item) is a THIRD
    PARTY's (e.g. a concurrent STATUS query's) only view of "what's playing"
    while a control cue is on the wire -- note_spoken resets it to None right
    after, so the window only shows up inside speak() itself."""
    daemon, _, speaker, sessions, _ = make_daemon(foreground="A")
    sessions.register("B", cwd="/x/bravo")
    daemon._stream("B").stopped = True
    sessions.set_speaker(None)
    daemon._enqueue("B", "prose", "bravo.", False, control_cue=True)
    seen = []
    orig_speak = speaker.speak

    def spying_speak(text=None, audio_path=None, cancel_epoch=None, voice=None):
        seen.append(daemon._state._current_item)
        return orig_speak(text=text, audio_path=audio_path,
                          cancel_epoch=cancel_epoch, voice=voice)

    speaker.speak = spying_speak
    daemon._speak_loop_once()
    assert len(seen) == 1
    assert seen[0] is not None and seen[0].text == "bravo."


def test_a_control_cue_carrying_a_voice_is_actually_spoken_not_swallowed():
    """catchup.py sets both control_cue=True and voice=voice on every render
    segment; any of those that drains via the held branch (its destination
    stream stopped/muted) must reach speaker.speak with a real voice kwarg,
    not raise and get swallowed into an error earcon."""
    daemon, _, speaker, sessions, _ = make_daemon(foreground="A")
    sessions.register("B", cwd="/x/bravo")
    daemon._stream("B").stopped = True
    sessions.set_speaker(None)
    daemon._enqueue("B", "prose", "summary segment", False, control_cue=True,
                    voice="Alex")
    daemon._speak_loop_once()
    assert speaker.spoken == ["summary segment"]
    assert speaker.earcons == []
    # The VALUE, not just the key name. Asserting only that something was spoken
    # catches a renamed kwarg (speak() would raise TypeError and the cue would be
    # swallowed into an error earcon) but not a LOST one: mutating the branch to
    # pass voice=None left the whole suite green, so every catch-up render segment
    # could fall back to the main voice instead of the summary voice with nothing
    # noticing. The sibling ordinary-content branch already asserts its mirror of
    # this (test_voice_per_utterance.py, test_catchup_render.py); this branch had
    # no mirror. Found by the independent hollow-pin audit, 2026-08-30.
    assert speaker.spoken_voices == ["Alex"]


def test_a_failed_control_cue_prelude_aborts_the_whole_item():
    """ATOMIC UNIT (the control-cue branch's own docstring rule): a prelude
    that fails/cancels must abandon the main content too, not speak it
    anyway."""
    daemon, _, speaker, sessions, _ = make_daemon(foreground="A")
    sessions.register("B", cwd="/x/bravo")
    daemon._stream("B").stopped = True
    sessions.set_speaker(None)
    daemon._enqueue("B", "prose", "bravo.", False, control_cue=True,
                    prelude=("/pre.wav",))
    calls = []

    def failing_prelude_speak(text=None, audio_path=None, cancel_epoch=None,
                              voice=None):
        calls.append((text, audio_path))
        return False   # the prelude itself fails/is cancelled

    speaker.speak = failing_prelude_speak
    daemon._speak_loop_once()
    assert calls == [(None, "/pre.wav")], (
        "the main content's speak() ran even though the prelude failed"
    )


def test_a_control_cue_carrying_audio_path_is_actually_spoken():
    """A control cue with a pre-recorded audio segment must reach
    speaker.speak with that audio_path -- not be dropped to silence."""
    daemon, _, speaker, sessions, _ = make_daemon(foreground="A")
    sessions.register("B", cwd="/x/bravo")
    daemon._stream("B").stopped = True
    sessions.set_speaker(None)
    daemon._enqueue("B", "prose", "bravo.", False, control_cue=True,
                    audio_path="/clip.wav")
    daemon._speak_loop_once()
    assert speaker.audio_paths == ["/clip.wav"], (
        "the control-cue branch's audio_path speak() call never ran"
    )


def test_a_non_stopped_background_stream_is_untouched():
    """KEEP-GREEN sanity check, NOT part of the RED set.

    This passes before the restructure too (today the held branch is gated on
    the speaker's own stream, so B is never scanned either way). It is here to
    pin that M2 does not start draining live background streams -- D8 law 1,
    verbal never bypasses the queue.
    """
    daemon, _, speaker, sessions, _ = make_daemon(foreground="A")
    sessions.register("A", cwd="/x/alpha")
    sessions.register("B", cwd="/x/bravo")
    daemon._enqueue("B", "prose", "background cue", False, control_cue=True)
    daemon._enqueue("A", "prose", "speaker content", False)
    daemon._speak_loop_once()
    assert speaker.spoken == ["speaker content"], (
        "a control cue on a LIVE background stream jumped the queue"
    )
