"""Read-only health diagnostics (`sonari doctor`)."""
from __future__ import annotations

import os
import time

from sonari import paths
from sonari import keymap
from sonari import install_record
from sonari.protocol import MsgType, PROTOCOL_VERSION

# I3: how long a recorded speak failure (SPEAK_FAIL_MEMO_PATH) still FAILs the
# speech-path row. See the full justification inline in doctor(), next to
# where this is read — module-level so tests derive the window from source
# rather than pinning the literal (tests/test_uninstall_teardown.py's style).
SPEAK_FAIL_FRESH_S = 24 * 3600.0

WEDGE_S = 120.0        # lifted from doctor()'s locals, unchanged; the
                       # claimed-but-stalled branch below needs it at module
                       # scope now that the branch itself lives out here
WEDGE_HOLD_S = 300.0   # nothing claimed, yet live streams are holding

KEEPALIVE_MAX_PLAYER_AGE_S = 305.0   # SILENCE_S + OVERLAP_S


def should_speak(args) -> bool:
    """Speak when a human is at a terminal; stay silent when piped or scripted.

    The standard convention (git, ls, grep). It also keeps the test suite and
    every scripted invocation silent WITHOUT threading a flag through them.
    --quiet wins over --speak: the quieter reading of a contradictory command.
    """
    import sys
    if getattr(args, "quiet", False):
        return False
    if getattr(args, "speak", False):
        return True
    try:
        return bool(sys.stdout.isatty())
    except Exception:  # noqa: BLE001 - a detached stdout must not break doctor
        return False


def _keepalive_row(st):
    """Render STATUS's 'keepalive' field as a doctor row. idle/hold/disabled
    are healthy-by-policy (not errors — the manager is doing its job); only
    'degraded' (spawns kept dying), a stalled overlap chain, or a missing
    field (old daemon / STATUS unreachable) fails the row."""
    state = st.get("keepalive")
    age = st.get("keepalive_oldest_player_age_s")
    if age is not None and age > KEEPALIVE_MAX_PLAYER_AGE_S:
        # The guard above only fires once age exceeds KEEPALIVE_MAX_PLAYER_AGE_S
        # (305.0s), so `minutes` is always >= 5 -- never singular. D4: the old
        # singular branch ("1 minute") was dead code; removed rather than kept
        # unreachable.
        minutes = int(age // 60)
        return ("keepalive", False,
                "the oldest silent player has held the audio device for "
                "{0} minutes - the overlap chain stalled and Bluetooth "
                "clipping will come back. Run: sonari keepalive off, then "
                "sonari keepalive on.".format(minutes))
    if state in ("running", "idle", "hold", "disabled"):
        return ("keepalive", True, state)
    if state == "degraded":
        return ("keepalive", False,
                "degraded: silent-stream spawns kept dying; Bluetooth clipping "
                "is back — run 'sonari keepalive off' then 'on' to retry")
    return ("keepalive", False, "daemon reported no keepalive state")


def _speech_path_row(st, memo_row):
    """Render the claimed/drained STATUS facts as the speech-path row.

    Two independent wedge shapes share this row: nothing CLAIMED while live
    streams hold queued items and nothing drains (the assembler wedge — an
    unterminated streamed block leaves the keep-going gate shut and every
    other session silenced indefinitely), and something CLAIMED that never
    drains (the existing claimed-and-stalled shape). memo_row — a recorded
    SpeakFailure, see doctor()'s own comment where it is built — wins over
    both, since it names a confirmed failure rather than an inferred one.
    """
    if memo_row is not None:
        return memo_row
    age = st.get("last_drain_age_s")
    claimed = bool(st.get("current_item"))
    if not claimed:
        # Stop-all and quiet-hold are excluded by voice_state; a STARVED
        # session's own backlog by `not stopped`; dead-session backlog by
        # `live`. A genuinely idle daemon has no queued items and stays green
        # below.
        #
        # `voice_state` does NOT exclude every deliberate mute, and believing
        # it did was this row's one shipped defect. ⌃⌘D and crossed nav are
        # ratified "deliberate re-engage" lifts: they set voice_state =
        # "flowing" and then focus() the voice ONTO a stopped stream, so the
        # loop holds every tick and the starved sessions — which are not
        # themselves stopped — all count. That is a mute, not a wedge, and
        # `speaker_held` is the only field that tells the two apart.
        held = [s for s in st.get("sessions", [])
                if s.get("queue_len") and not s.get("stopped")
                and s.get("live")]
        n = sum(s["queue_len"] for s in held)
        if (held and st.get("voice_state") == "flowing"
                and (age is None or age > WEDGE_HOLD_S)):
            if st.get("speaker_held"):
                # Absent on a pre-0.11.1 daemon, which reads falsy and keeps
                # the old behaviour rather than inventing a green.
                return ("speech path", True,
                        "held (the voice is on a muted session - un-mute it "
                        "to resume)")
            # Today this renders GREEN. It is the state the assembler wedge
            # produces: has_pending() stays true forever, the keep-going gate
            # never opens, and every other session is silenced indefinitely.
            # `age is None` is the never-drained-since-boot wedge: the loop
            # jammed on its FIRST item, so there is no measured age to name.
            # Rendering it as "0 minutes" would say "nothing has been spoken
            # for 0 minutes - the speak loop is stuck" in one breath.
            since = ("since the daemon started" if age is None
                     else "for {0} minutes".format(int(age // 60)))
            k = len(held)
            return ("speech path", False,
                    "{0} item{1} {2} waiting in {3} live session{4} and "
                    "nothing has been spoken {5} - the speak loop is "
                    "stuck, not idle. Restart it: sonari install.".format(
                        n, "" if n == 1 else "s", "is" if n == 1 else "are",
                        k, "" if k == 1 else "s", since))
        return ("speech path", True, "idle (nothing claimed by the speak loop)")
    if age is not None and age > WEDGE_S:
        # I2: `age` is last_drain_age_s — time since anything last DRAINED,
        # NOT how long the current item has been claimed. STATUS carries no
        # claim timestamp, so name what was measured: after a quiet spell the
        # drain age is already large the instant the next item is claimed.
        return ("speech path", False,
                f"wedged: nothing has drained for {age:.0f}s "
                f"while an utterance is claimed")
    return ("speech path", True, "draining normally")


def _neural_ok() -> bool:
    """Can the daemon actually synthesize a Kokoro voice? Importable here, or
    healthy in the provisioned venv -- PRESENCE of the venv is not enough
    (BUG-11): tts.py raises on every utterance when the import fails."""
    from sonari import kokoro, kokoro_provision
    return bool(kokoro.is_installed()
                or kokoro_provision.neural_healthy(str(paths.APP_DIR)))


def _voice_row(st, list_voices=None, neural_ok=None):
    """The configured voice must actually be usable.

    The row this replaces reported ("enhanced voice", bool(best_voice()), ...)
    and best_voice() hard-codes "Samantha" as its last resort on every path --
    so it was green under every condition, and reported a voice the owner does
    not use. Meanwhile a config voice that is gone makes `say` exit non-zero on
    EVERY utterance: total silence, green doctor.

    Two voice families, two questions. A Kokoro voice is usable iff the neural
    engine LOADS (neural_ok) -- the venv's presence alone is what made this row
    green over a daemon raising on every utterance (BUG-11). A native voice is
    usable iff it appears among the listing's NATIVE entries; a listing with no
    native entry at all means `say -v ?` failed (a Mac always has native
    voices), which is the spec's unreadable-listing case: fail open (BUG-7 --
    the old guard fired only on an EMPTY union, which the Kokoro names defeat).
    """
    from sonari import kokoro
    voice = st.get("voice")
    if voice is None:
        from sonari.config import load_config
        try:
            voice = load_config().get("voice")
        except Exception:
            voice = None
    if not voice:
        return ("voice", True, "system default")
    if kokoro.is_kokoro_voice(voice):
        if neural_ok is None:
            neural_ok = _neural_ok()
        if neural_ok:
            return ("voice", True, voice)
        return ("voice", False,
                "the configured neural voice, {0}, cannot load - every "
                "utterance will fail. Run: sonari voices install.".format(voice))
    if list_voices is None:
        from sonari.platform import get_platform
        list_voices = get_platform().tts.list_voices
    try:
        installed = list(list_voices() or [])
    except Exception:
        installed = []
    native = [v for v in installed if not kokoro.is_kokoro_voice(v)]
    if not native:
        # Fail open. A doctor that cries wolf about a working voice is worse
        # than one that stays quiet.
        return ("voice", True, "voice listing unavailable")
    if voice in native:
        return ("voice", True, voice)
    return ("voice", False,
            "the configured voice, {0}, is not installed - every utterance "
            "will fail. Run: sonari voice, to hear what is installed, then: "
            "sonari voice {1}.".format(voice, "<a name>"))


def _claude_plugin_row(settings_path=None):
    """Is the sonari plugin ENABLED in Claude Code? Every hook Sonari hears
    comes from Claude Code firing this plugin's hooks/hooks.json -- so a
    disabled (or never-installed) plugin is the single most probable cause of
    total silence, and the only row on this path that observes Claude Code's
    own state (BUG-10). Reads ~/.claude/settings.json's enabledPlugins map
    (verified shape: {"sonari@<marketplace>": true}). Fail-class, not warn:
    with no hook firing, doctor must not speak 'healthy'."""
    import json
    from pathlib import Path
    path = Path(settings_path) if settings_path is not None else paths.CLAUDE_SETTINGS_PATH
    try:
        with open(str(path), "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except FileNotFoundError:
        return ("Claude Code plugin", False,
                "no Claude Code settings at {0} - in Claude Code run /plugin "
                "and enable sonari".format(path))
    except (OSError, ValueError) as exc:
        return ("Claude Code plugin", False, "cannot read {0}: {1}".format(path, exc))
    enabled = data.get("enabledPlugins") if isinstance(data, dict) else None
    on = [k for k, v in (enabled or {}).items()
          if isinstance(k, str) and k.split("@", 1)[0] == "sonari" and v]
    if on:
        return ("Claude Code plugin", True, "enabled ({0})".format(on[0]))
    return ("Claude Code plugin", False,
            "the sonari plugin is not enabled in Claude Code, so no hook can "
            "reach Sonari and every session is silent - in Claude Code run "
            "/plugin and enable sonari")


def doctor() -> list:
    """Return a list of (check, ok, detail) health-check tuples."""
    from sonari.cli import _platform, _resolve_python
    results = []
    from sonari.codex_setup import inspect_codex
    codex_state, codex_detail = inspect_codex()
    codex_enabled = codex_state == "enabled"

    # Platform-specific rows supplied by the OS backend (macOS: say/afplay/
    # swiftc/LaunchAgents/...; Windows: schtasks/Task/pythonw/neural voice/...).
    results.extend(_platform().supervisor.doctor_rows())
    # Hotkey diagnostics (Windows: collisions + UIPI/elevation; macOS: none here).
    results.extend(_platform().hotkey.doctor_rows())
    results.extend(_platform().raise_backend.doctor_rows())

    # Neutral rows (portable, keep inline).
    try:
        paths.ensure_sonari_dir()
        writable = os.access(str(paths.SONARI_DIR), os.W_OK)
        results.append(("SONARI_DIR writable", writable,
                        str(paths.SONARI_DIR) if writable
                        else f"{paths.SONARI_DIR} is not writable"))
    except Exception as exc:  # noqa: BLE001
        results.append(("SONARI_DIR writable", False, f"error: {exc}"))

    try:
        from sonari import client
        reply = client.send({"v": PROTOCOL_VERSION, "type": MsgType.PING, "capabilities": True},
                            expect_reply=True)
        ok = isinstance(reply, dict) and reply.get("ok") is True
        caps = reply.get("capabilities", {}) if isinstance(reply, dict) else {}
        required = ("session_source", "codex_transcript") if codex_enabled else ("session_source",)
        compatible = (ok and isinstance(caps, dict)
                      and all(type(caps.get(k)) is int and caps[k] >= 1 for k in required))
        results.append(("hook compatibility", compatible,
                        "native hook capabilities supported" if compatible else
                        "daemon lacks required hook capabilities; restart with sonari install"))
        if ok:
            # The PING already PROVED the daemon is reachable. Supervision is
            # advisory on top of that, so its probe gets its own guard: without
            # one, a raising launchctl (PermissionError — anything but the
            # FileNotFoundError the helper handles) fell to the outer except and
            # reported "not reachable ... (run 'sonari install')", sending an
            # eyes-free user to reinstall a system that was working fine.
            try:
                supervised = _platform().supervisor.daemon_is_launchd_job()
                detail = ("reachable (supervised by launchd)" if supervised else
                          "reachable, but running as a detached orphan — "
                          "'launchctl' cannot stop it")
            except Exception as exc:  # noqa: BLE001 - advisory, never fails the row
                detail = f"reachable; supervision unknown ({exc})"
            results.append(("daemon socket", True, detail))
        else:
            results.append(("daemon socket", False, "no ok reply from daemon"))
    except Exception as exc:  # noqa: BLE001
        results.append(("daemon socket", False,
                        f"not reachable: {exc} (run 'sonari install')"))

    # Speech-path liveness. PING is answered by the socket thread, so a wedged
    # speak loop still reports "reachable" — this row is the one that can tell
    # a wedge from silence. STATUS already carries both facts we need.
    # I3: a broken audio device (say/afplay exits nonzero, e.g. AudioQueueStart
    # failures) plays NOTHING and drains promptly doing it — STATUS alone can't
    # see it (last_drain_age_s advances on every drain, completed or not; a
    # daemon that fails every utterance instantly still looks "draining
    # normally"). Speaker.speak() raises SpeakFailure for that shape, which
    # SpeechDaemon._signal_speak_failure (host.py) records to
    # SPEAK_FAIL_MEMO_PATH (mtime-based, matching DAEMON_FAIL_MEMO_PATH).
    # Unlike that 30s memo — sized only to skip a redundant retry-timeout
    # within the same hook burst — this one has to survive until a silent,
    # eyes-free user gets suspicious enough to run `sonari doctor`, which can
    # be a long time after the actual failure. 24h mirrors this codebase's
    # existing "is a recorded fact still meaningful" boundary (persistence's
    # restore_max_age_hours default, below) and is cleared early anyway the
    # moment any utterance next completes (SpeechDaemon.note_spoken) — it only
    # lingers this long when nothing has spoken successfully since.
    # Bound BEFORE the try: an unreachable daemon (the exact case doctor exists
    # for) raises inside it, and the keepalive row below reads `st`. Unbound, it
    # raised UnboundLocalError there and the row rendered "error: cannot access
    # local variable 'st'..." — a sentence _cmd_doctor PRINTS as that row's
    # detail. (Not spoken: verdict() names only the failing CHECKS, so the ear
    # gets "1 check failed: keepalive" and the diagnosis stays on screen — which
    # for an eyes-free user is the same as not being told at all.)
    st = {}
    # Read the memo BEFORE the STATUS probe rather than inside it. The memo is
    # a local file; STATUS is a socket round-trip that an unreachable daemon —
    # a state a dead audio path can itself produce — makes raise. Read inside,
    # the whole chain below was skipped and the row said only "cannot read
    # daemon status", withholding the on-disk record of WHY that was sitting
    # right there. Built once here and appended from both arms so the wording
    # stays identical whichever way STATUS goes.
    fail_age = None
    try:
        fail_age = time.time() - paths.SPEAK_FAIL_MEMO_PATH.stat().st_mtime
    except OSError:
        pass              # no memo, or can't read it -> behave as if there's none
    memo_row = None
    if fail_age is not None and 0 <= fail_age < SPEAK_FAIL_FRESH_S:
        mins = int(fail_age // 60)
        memo_row = ("speech path", False,
                    f"speech failure recorded {mins}m ago — "
                    f"see {paths.SPEAK_FAIL_MEMO_PATH}")
    try:
        from sonari import client
        st = client.send({"v": PROTOCOL_VERSION, "type": MsgType.STATUS},
                         expect_reply=True) or {}
        results.append(_speech_path_row(st, memo_row))
    except Exception as exc:  # noqa: BLE001 - doctor must never raise
        if memo_row is not None:
            results.append(memo_row)
        else:
            results.append(("speech path", False,
                            f"cannot read daemon status: {exc}"))

    # Bluetooth keep-alive state. idle/hold/disabled are healthy-by-policy;
    # only 'degraded' (the silent-stream spawn giving up), a stalled overlap
    # chain, or a missing field (old daemon / STATUS unreachable) fails the row.
    try:
        results.append(_keepalive_row(st))
    except Exception as exc:  # noqa: BLE001 - doctor must never raise
        results.append(("keepalive", False, f"error: {exc}"))

    if codex_enabled:
        capture = st.get("codex") if isinstance(st, dict) else None
        valid = (isinstance(capture, dict)
                 and type(capture.get("degraded")) is bool
                 and all(type(capture.get(key)) is int and capture[key] >= 0
                         for key in ("attached", "active")))
        if not valid:
            results.append(("Codex capture", False, "transcript capture status unavailable; cannot verify capture"))
        else:
            degraded = capture["degraded"]
            results.append(("Codex capture", not degraded,
                            "transcript capture degraded; native session remains available" if degraded else
                            "no active Codex transcript attached yet" if capture["attached"] == capture["active"] == 0 else
                            "{0} transcripts attached; {1} readers active".format(capture["attached"], capture["active"])))

    # Neural facts, probed ONCE per run: neural_healthy() spawns the venv
    # interpreter, and both the voice row (a configured Kokoro voice) and the
    # neural-voices row below need the same answer. `neural_exc` carries a
    # raising probe to the neural row, which reports it exactly as before.
    from sonari import kokoro_provision as kp
    neural_enabled = neural_healthy = False
    neural_exc = None
    try:
        neural_enabled = kp.neural_enabled()
        if neural_enabled:
            neural_healthy = kp.neural_healthy(str(paths.APP_DIR))
    except Exception as exc:  # noqa: BLE001 - doctor must never raise
        neural_exc = exc

    # The configured voice must actually be installed, or every utterance
    # fails silently (say exits non-zero; STATUS still looks "draining").
    try:
        from sonari import kokoro
        # None (lazy) when the venv is absent: _voice_row's own probe is then
        # cheap (no venv python to spawn) and keeps the row's unit contract.
        # A probe that RAISED is an unreadable fact: fail open (the listing
        # rule, spec 6.3) rather than let the voice row spawn a second probe
        # and go red on a working voice -- the neural row reports the error.
        neural_ok = None
        if neural_exc is not None:
            neural_ok = True
        elif neural_enabled:
            neural_ok = bool(kokoro.is_installed() or neural_healthy)
        results.append(_voice_row(st, neural_ok=neural_ok))
    except Exception as exc:  # noqa: BLE001 - doctor must never raise
        results.append(("voice", False, f"error: {exc}"))

    # Restore health (P17): you can lose the whole backlog to the crash/upgrade
    # path and still get an all-green doctor today.
    try:
        from sonari.daemon import persistence
        state_path = paths.STATE_PATH
        if not os.path.exists(str(state_path)):
            results.append(("restore health", True,
                            "no saved state yet (nothing to restore)"))
        else:
            import json as _json
            with open(str(state_path), "r", encoding="utf-8") as fh:
                blob = _json.load(fh)
            ver = blob.get("version")
            n = len(blob.get("sessions") or {})
            age_h = (time.time() - os.path.getmtime(str(state_path))) / 3600.0
            if ver != persistence.STATE_VERSION:
                results.append(("restore health", False,
                                f"state version {ver} != {persistence.STATE_VERSION}; "
                                f"the restored pile will be dropped at next boot"))
            else:
                results.append(("restore health", True,
                                "{0} session{1}, saved {2:.1f}h ago".format(
                                    n, "" if n == 1 else "s", age_h)))
    except Exception as exc:  # noqa: BLE001 - doctor must never raise
        results.append(("restore health", False, f"unreadable: {exc}"))

    # Did the daemon die natively since it last armed? bootstrap.py opens the
    # log mode 'w', so anything after the arming line belongs to THIS boot.
    try:
        fl = str(paths.FAULTLOG_PATH)
        if not os.path.exists(fl):
            results.append(("fault log", True, "no crash log"))
        else:
            with open(fl, "r", encoding="utf-8", errors="replace") as fh:
                body = fh.read()
            after = body.split("===", 2)[-1] if "===" in body else body
            if after.strip():
                results.append(("fault log", False,
                                f"a native crash was recorded — see {fl}"))
            else:
                results.append(("fault log", True, "armed, no crash recorded"))
    except Exception as exc:  # noqa: BLE001 - doctor must never raise
        results.append(("fault log", False, f"unreadable: {exc}"))

    results.append(_platform().supervisor.hooks_doctor_row())

    # BUG-10: the row above only checks the plugin's OWN source tree. This one
    # is the sole row that observes Claude Code's own state -- is the plugin
    # actually ENABLED, so a hook can fire at all.
    try:
        claude_row = _claude_plugin_row()
        codex_ok = codex_state in ("enabled", "absent", "disabled")
        if codex_state == "unknown" and claude_row[1]:
            codex_ok = True
            codex_detail = "optional Codex integration unverified; " + codex_detail
        results.append(("Codex CLI plugin", codex_ok, codex_detail))
        if codex_enabled and not claude_row[1]:
            claude_row = ("Claude Code plugin", True, "not enabled (optional; Codex configured)")
        results.append(claude_row)
    except Exception as exc:  # noqa: BLE001 - doctor must never raise
        results.append(("Claude Code plugin", False, f"error: {exc}"))

    try:
        results.append(_platform().supervisor.reachability_row())
    except Exception as exc:  # noqa: BLE001 - doctor must never raise
        results.append(("reachability", False, f"error: {exc}"))

    try:
        keymap.resolve_keymap(keymap.load_keymap())
        results.append(("keymap resolves", True, "ok"))
    except Exception as exc:  # noqa: BLE001
        results.append(("keymap resolves", False, f"error: {exc}"))

    try:
        if neural_exc is not None:
            raise neural_exc
        if not neural_enabled:
            results.append(("neural voices", True, "not installed (optional)"))
        elif neural_healthy:
            results.append(("neural voices", True,
                            f"ready ({paths.kokoro_venv_python()})"))
        else:
            results.append(("neural voices", False,
                            "venv present but Kokoro import failed — "
                            "re-run: sonari voices install"))
    except Exception as exc:  # noqa: BLE001 - doctor must never raise
        results.append(("neural voices", False, f"error: {exc}"))

    # python3 >= 3.9 resolved.
    try:
        py = _resolve_python()
        results.append(("python3", py is not None,
                        py or "no python3 >= 3.9 found"))
    except Exception as exc:  # noqa: BLE001
        results.append(("python3", False, f"error: {exc}"))

    # plugin path resolved (install.json -> src contains sonari/__init__.py).
    try:
        rec = install_record.read_install_record()
        app = rec.get("app_path") if rec else None
        init = os.path.join(app, "sonari", "__init__.py") if app else None
        ok = bool(init) and os.path.exists(init)
        results.append(("plugin path resolved", ok,
                        app if ok else "install.json missing or app copy has no "
                                       "sonari package (run 'sonari install')"))
    except Exception as exc:  # noqa: BLE001
        results.append(("plugin path resolved", False, f"error: {exc}"))

    return results


def _cmd_doctor(args=None) -> int:
    from sonari.cli import voiceout
    from sonari.cli.verdict import verdict

    rows = doctor()
    all_ok = True
    speech_path_ok = True
    for check, ok, detail in rows:
        mark = "ok " if ok else "FAIL"
        print(f"[{mark}] {check}: {detail}")
        all_ok = all_ok and ok
        if check == "speech path" and not ok:
            speech_path_ok = False

    if should_speak(args):
        # A red speech-path row means the daemon cannot carry the sentence;
        # go straight to the fallback rather than waiting out a socket timeout.
        voiceout.speak(verdict(rows), prefer_daemon=speech_path_ok)
    return 0 if all_ok else 1
