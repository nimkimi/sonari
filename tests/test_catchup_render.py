import threading

from sonari.catchup import resolve_summary_voice
from tests.daemon_helpers import make_daemon, stream_queue


def _result(rid, ok, text="", reason=""):
    return {"v": 1, "type": "catchup_result", "request_id": rid,
            "ok": ok, "text": text, "reason": reason}


def _inflight(daemon, target="fg", folder="myrepo",
              digest="Summary unavailable. Last: x."):
    daemon._catchup = {"id": 1, "target": target, "folder": folder,
                       "slice_end": (0, 0), "digest": digest,
                       "cancel": threading.Event(), "phase": "preparing",
                       "render_id": None, "ended": False, "ack_id": None}
    return 1


def _catch_up(session="fg"):
    return {"v": 1, "type": "catch_up", "session": session}


def _drain(daemon, n=4):
    for _ in range(n):
        daemon._speak_loop_once()


def test_resolve_summary_voice_rules():
    # D2 (owner ruling, 2026-09-06): "one voice for everything" covers the
    # SP5 catch-up summary too -- 'auto' now resolves to the main voice
    # unconditionally, even when a distinct curated voice is installed. This
    # line used to assert "Samantha" won over main "Alex"; that is exactly
    # the case D2 retires.
    assert resolve_summary_voice("Daniel", "Alex", ["Alex", "Daniel"]) == "Daniel"
    assert resolve_summary_voice("auto", "Alex", ["Alex", "Samantha"]) == "Alex"
    assert resolve_summary_voice("auto", "Alex", ["Alex"]) == "Alex"
    assert resolve_summary_voice("auto", None, []) is None
    assert resolve_summary_voice("off", "Alex", ["Bob"]) == "Alex"


def test_success_renders_frame_then_body_in_summary_voice():
    daemon, queue, speaker, sessions, config = make_daemon()
    sessions.set_foreground("fg", cwd="/x/myrepo")
    config["summary_voice"] = "Daniel"
    rid = _inflight(daemon, target="fg", folder="myrepo")
    daemon.handle_message(_result(rid, ok=True, text="The build is green."))
    _drain(daemon)
    assert speaker.spoken[:2] == ["Summary:", "The build is green."]
    assert speaker.spoken_voices[0] is None          # frame -> main voice
    assert speaker.spoken_voices[1] == "Daniel"      # body -> summary voice


def test_default_auto_summary_voice_speaks_body_in_main_voice():
    # D2 (owner ruling, 2026-09-06): full-stack regression for the
    # resolve_summary_voice fix -- the DEFAULT config (summary_voice left at
    # "auto") must render the body in the same voice as the frame, never a
    # different one.
    daemon, queue, speaker, sessions, config = make_daemon()
    assert config["summary_voice"] == "auto"         # exercising the real default
    daemon._voices_provider = lambda: ["Alex", "Samantha"]   # a curated voice IS installed
    sessions.set_foreground("fg", cwd="/x/myrepo")
    config["voice"] = "Alex"
    rid = _inflight(daemon, target="fg", folder="myrepo")
    daemon.handle_message(_result(rid, ok=True, text="The build is green."))
    _drain(daemon)
    assert speaker.spoken[:2] == ["Summary:", "The build is green."]
    assert speaker.spoken_voices[1] == "Alex"        # body -> main voice, not a curated pick


def test_pending_decision_appends_tail_last():
    daemon, queue, speaker, sessions, config = make_daemon()
    sessions.set_foreground("fg", cwd="/x/r")
    daemon._pending_decisions["fg"] = {"event": None, "behavior": None,
                                       "text": "?", "item_id": None}
    rid = _inflight(daemon, target="fg", folder="r")
    daemon.handle_message(_result(rid, ok=True, text="Ran tests."))
    _drain(daemon)
    assert speaker.spoken[speaker.spoken.index("Ran tests.") + 1] == "Decision waiting."


def test_no_decision_no_tail():
    daemon, queue, speaker, sessions, config = make_daemon()
    sessions.set_foreground("fg", cwd="/x/r")
    rid = _inflight(daemon, target="fg", folder="r")
    daemon.handle_message(_result(rid, ok=True, text="Ran tests."))
    _drain(daemon)
    assert "Decision waiting." not in speaker.spoken


def test_failure_renders_digest_main_voice_no_frame():
    daemon, queue, speaker, sessions, config = make_daemon()
    sessions.set_foreground("fg", cwd="/x/r")
    config["summary_voice"] = "Daniel"
    rid = _inflight(daemon, folder="r", digest="Summary unavailable. Last: All done.")
    daemon.handle_message(_result(rid, ok=False, reason="timeout"))
    _drain(daemon)
    assert "Summary:" not in speaker.spoken
    assert speaker.spoken[0] == "Summary unavailable. Last: All done."
    assert speaker.spoken_voices[0] is None


def test_empty_summary_falls_to_digest():
    daemon, queue, speaker, sessions, config = make_daemon()
    sessions.set_foreground("fg", cwd="/x/r")
    rid = _inflight(daemon, folder="r", digest="Summary unavailable. Last: x.")
    daemon.handle_message(_result(rid, ok=True, text="```\n\n```"))
    _drain(daemon)
    assert "Summary:" not in speaker.spoken
    assert "Summary unavailable. Last: x." in speaker.spoken


def test_session_ended_midprep_prepends_folder_ended_no_tail():
    daemon, queue, speaker, sessions, config = make_daemon()
    sessions.set_foreground("live", cwd="/x/live")   # a live speaker to voice on
    daemon._pending_decisions["gone"] = {"event": None, "behavior": None,
                                         "text": "?", "item_id": None}
    rid = _inflight(daemon, target="gone", folder="oldrepo")   # 'gone' unregistered
    daemon.handle_message(_result(rid, ok=True, text="It finished the refactor."))
    _drain(daemon)
    assert speaker.spoken[0] == "oldrepo ended."
    assert "Summary:" in speaker.spoken
    assert "Decision waiting." not in speaker.spoken


def test_stale_result_after_cancel_is_dropped():
    daemon, queue, speaker, sessions, config = make_daemon()
    sessions.set_foreground("fg", cwd="/x/r")
    rid = _inflight(daemon)
    daemon._catchup = None                           # a cancel landed first
    daemon.handle_message(_result(rid, ok=True, text="Late summary."))
    _drain(daemon)
    assert "Late summary." not in speaker.spoken and "Summary:" not in speaker.spoken


def test_wrong_request_id_is_dropped():
    daemon, queue, speaker, sessions, config = make_daemon()
    sessions.set_foreground("fg", cwd="/x/r")
    _inflight(daemon)                                # id == 1
    daemon.handle_message(_result(999, ok=True, text="Wrong."))
    _drain(daemon)
    assert "Wrong." not in speaker.spoken


def test_diverged_speaker_render_carries_folder_attribution():
    # The summary can land after the user switched to another session mid-prep;
    # the render then plays on the NEW speaker's stream, where control_cue
    # suppresses the standard folder prefix. The frame must carry the
    # attribution itself — an unattributed cross-session summary reads as the
    # wrong session to an eyes-free user.
    daemon, queue, speaker, sessions, config = make_daemon()
    sessions.set_foreground("fg", cwd="/x/myrepo")
    rid = _inflight(daemon, target="fg", folder="myrepo")
    sessions.set_foreground("other", cwd="/x/other")   # speaker diverges mid-prep
    daemon.handle_message(_result(rid, ok=True, text="The refactor landed."))
    _drain(daemon)
    assert "myrepo. Summary:" in speaker.spoken
    assert "Summary:" not in speaker.spoken            # only the attributed frame


def test_diverged_speaker_digest_carries_folder_attribution():
    daemon, queue, speaker, sessions, config = make_daemon()
    sessions.set_foreground("fg", cwd="/x/myrepo")
    rid = _inflight(daemon, target="fg", folder="myrepo",
                    digest="Summary unavailable. Last: x.")
    sessions.set_foreground("other", cwd="/x/other")
    daemon.handle_message(_result(rid, ok=False, reason="timeout"))
    _drain(daemon)
    assert "myrepo. Summary unavailable. Last: x." in speaker.spoken


def test_converged_render_frame_stays_unprefixed():
    daemon, queue, speaker, sessions, config = make_daemon()
    sessions.set_foreground("fg", cwd="/x/myrepo")
    rid = _inflight(daemon, target="fg", folder="myrepo")
    daemon.handle_message(_result(rid, ok=True, text="Done."))
    _drain(daemon)
    assert "Summary:" in speaker.spoken                # no folder prefix when convergent


def test_failure_reason_is_logged(capsys):
    # A silent fall to the digest floor made the live PATH miss invisible —
    # the failure reason must land in speechd.log (stderr), focus-log idiom.
    daemon, queue, speaker, sessions, config = make_daemon()
    sessions.set_foreground("fg", cwd="/x/r")
    rid = _inflight(daemon, folder="r")
    daemon.handle_message(_result(rid, ok=False, reason="unavailable"))
    assert "sonari[catchup]: summary failed reason=unavailable" in capsys.readouterr().err


def test_auto_summary_voice_never_picks_junk_voices():
    # Live finding: say -v ? starts with "Voice 1" (Siri placeholder) and
    # "Albert" (breathy compact voice) — auto used to pick Albert and whisper
    # the summary. D2 (owner ruling, 2026-09-06) retires the curated-pick
    # branch entirely: 'auto' no longer reads the voice list at all, so a
    # junk-laden install can no longer leak into the summary -- it is always
    # the main voice.
    from sonari.catchup import resolve_summary_voice
    picked = resolve_summary_voice(
        "auto", "Voice 1", ["Voice 1", "Albert", "Whisper", "Samantha", "Daniel"])
    assert picked == "Voice 1"

    # test_auto_summary_voice_prefers_curated_order_and_skips_main deleted
    # (owner ruling D2, 2026-09-06): its entire premise -- 'auto' prefers a
    # curated voice in a fixed order and skips main -- is exactly the
    # mechanism D2 retires. Every input/output pair it checked is now
    # subsumed in kind (not literal values) by test_resolve_summary_voice_rules
    # (explicit-wins / auto-is-main / off-is-main) and this test (auto-is-main
    # even with a junk+curated-laden install) -- no unique regression coverage
    # is lost.
