# Task D review — One voice for everything (spearcons)

**Reviewer:** independent, fresh eyes. Worktree `/Users/Nima.Hakimi/Projects/private/sonari-fw-d`, branch `fw/d-one-voice` (712c4e7), base `build/fix-wave` (1edac62). Read + run only, no edits.

**Verdict: FAIL** — one Important finding (below). Everything else checked out clean; this is a small, in-pattern fix away from PASS.

---

## 1. Source diff vs. plan

`git diff --stat build/fix-wave...fw/d-one-voice`:

```
 .superpowers/sdd/fix-wave/task-D-report.md | 194 +++++
 src/sonari/config.py                       |   3 +-
 src/sonari/daemon/bootstrap.py             |   2 +-
 src/sonari/daemon/features/control.py      |   2 +
 src/sonari/spearcon.py                     |  58 ++++---
 tests/daemon_helpers.py                    |   4 +
 tests/test_config.py                       |   5 +-
 tests/test_daemon_main.py                  |  27 ++
 tests/test_daemon_spearcon.py              |  13 ++
 tests/test_spearcon.py                     |  36 ++
 10 files changed, 326 insertions(+), 18 deletions(-)
```

Every touched source file is exactly one the plan named (`spearcon.py`, `bootstrap.py`, `config.py`, `control.py`'s `on_set_voice`) — no drive-by edits. The shipped code is character-for-character the plan's Step 2/3 snippets: `SpearconCache.__init__`/`set_voice`/`_key`/`get`/`generate`/`pregenerate` gating, the `bootstrap.py` one-line voice-source swap, the `config.py` key deletion, and the `control.py` re-point call all match.

`grep -rn "spearcon_voice" src/` after the change: zero hits — the key is fully retired, not just defaulted differently (this matters: his real `~/.sonari/config.json` still carries `"spearcon_voice": "Samantha"` on disk, and the fix has to stop *reading* it, which it does — verified with a `test_daemon_main.py` test that feeds a fake config carrying the stale key and asserts the recorded cache `voice == "Voice 1"`, not `"Samantha"`).

Docstrings were updated everywhere behaviour changed: module docstring, `set_voice`'s own docstring, `get`'s docstring (new "unrenderable" branch documented). `config.py`'s deleted line is replaced with an explanatory comment pointing at the new read site. No comment/doc is stale against the new behaviour.

Grep for other `spearcon_voice` readers outside the plan's file list (the implementer's own stated pre-flight check, and mine independently): none found. `checkmeta.py`/`doctor.py` (Task C's files) don't reference spearcons at all.

## 2. Test-tamper audit

Two pre-existing assertions were edited, both in `tests/test_config.py`, both listed in the implementer's `tamper_audit`:

- `test_defaults_has_documented_top_level_keys` — `"spearcon_voice"` removed from the expected-keys set.
- `test_spearcon_defaults` — `DEFAULTS["spearcon_voice"] == "Samantha"` → `"spearcon_voice" not in DEFAULTS`.

**Source-only rerun** (scratch worktree: `git worktree add --detach "$TMPDIR/rv-D" fw/d-one-voice`, then `git checkout build/fix-wave -- tests/` inside it — new source, old tests):

```
FAILED tests/test_config.py::test_defaults_has_documented_top_level_keys — AssertionError: extra item 'spearcon_voice' in the expected set
FAILED tests/test_config.py::test_spearcon_defaults — KeyError: 'spearcon_voice'
2 failed, 42 passed in 0.67s
```

Both old assertions fail against the new source for exactly the reason the retirement demands — the key no longer exists, so the old pins can't survive unedited. The replacement assertion (`"spearcon_voice" not in DEFAULTS`) pins the fix *harder* than the original (which only pinned a specific stale value), not weaker.

**Tamper-audit verdict: justified.** Scratch worktree removed (`git worktree remove --force`) after the rerun.

`tests/daemon_helpers.py`'s change (a `set_voice` recorder added to `FakeSpearconCache`) is additive-only, not a tamper item — confirmed by inspection, no existing assertion touched.

## 3. Full suite

```
SAC="$TMPDIR/rv-d-home"; mkdir -p "$SAC"
HOME="$SAC" PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m pytest -q -p no:cacheprovider
```

Result: **1821 passed, 1 skipped, 14 xfailed, 0 failed** — exactly `1816 + 5 added`, no flake observed on this run. `find "$SAC" -mindepth 1 | wc -l` → `0` (home residue clean). No Task-D-specific xfail pins existed to flip (confirmed via grep — Task D's xfail-cluster files, if any, are none; this task was pure RED→GREEN on new tests, not an un-marking).

## 4. Probe — the finding

**What the tests don't exercise:** every daemon-level Task D test uses `FakeSpearconCache` (`make_daemon()`), and every `SpearconCache` unit test injects a fake `voice_lister`. No test ever drives a *real* `SpearconCache.set_voice()` — with the real, unmocked `_default_voice_lister` (`subprocess.run(["say", "-v", "?"], timeout=5)`) — through the *real* code path `on_set_voice` actually runs on: dispatched under the daemon's global lock.

`control.py:245-254`:
```python
def on_set_voice(ctx, msg):
    voice = _valid_voice(msg.get("voice"))
    if voice is None:
        return None
    ctx.host.config["voice"] = voice
    ctx.host.speaker.set_voice(voice)          # trivial attribute set, no I/O
    if ctx.host._spearcons is not None:
        ctx.host._spearcons.set_voice(voice)   # <-- control.py:251-252, THIS call
    save_config(ctx.host.config)
    return None
```

Every call into `on_set_voice` (both the CLI socket path `_handle_message_guarded` at `host.py:1595-1602`, and the hotkey path at `host.py:1008-1011`) runs it inside `with self._state.transaction():`, which is `with self._lock:` (`daemon/state.py:40-42`) — the SAME lock `_speak_loop_once` takes at the top of every iteration (`host.py:1396, with self._lock:`) to pop the next queue item, and the same lock every other inbound message (hotkeys, other socket commands) must acquire to dispatch at all.

`spearcon.py`'s `set_voice()`, for any non-Kokoro voice, calls `_voice_is_available(voice, self._lister)`, which — with the real (unmocked) `_default_voice_lister` bootstrap.py actually wires — is a synchronous `subprocess.run(["say", "-v", "?"], capture_output=True, text=True, timeout=5)`. This call is **new**: before this task, `_voice_is_available` ran exactly once, at daemon boot, before any lock contention existed (`SpearconCache.__init__` in `bootstrap.py`, single-threaded, no lock held). This task adds the **only** runtime call site, and it is under the lock.

**Empirically verified** (two throwaway probes, `$TMPDIR`, sacrificial HOME, cleaned up after):

1. `say -v '?'` alone: **0.358s** (`time (say -v "?" >/dev/null 2>&1)`).
2. Reproducing the actual lock interaction — a `SessionState` + a `SpearconCache` constructed exactly as `bootstrap.py` does (no `voice_lister` override, so the real subprocess runs), with a second thread standing in for the speak loop's `with self._lock:` pop, contending for the lock while `on_set_voice`'s transaction is open:
   ```
   on_set_voice's transaction (incl. real say -v '?') held the lock for: 0.350s
   the 'speak loop' thread's next lock-pop was starved for: 0.350s
   ```

So every `SET_VOICE` call — sent only from `src/sonari/cli/control.py:103`, the `sonari voice <name>` CLI command (no hotkey binding exists for it, confirmed by grep) — now freezes the daemon's entire lock-guarded dispatch (queue pop, hotkeys, every other inbound message) for ~350ms typically, and up to the lister's hard 5s timeout in the worst case (a hung/slow `say`), with **zero speech, zero hotkey response, and no visual fallback**, for an eyes-free tool.

This is not a correctness bug — spearcons do end up on the right voice, and nothing is lost or corrupted. It is a lock-discipline regression the plan's own Step 2 comment ("One `say -v ?` per call, never on the hot path") didn't fully reckon with: that framing addresses the *audio* hot path (not per-utterance) but not the *lock* hot path (blocking dispatch). The codebase already has the identical concern solved elsewhere for the exact same subprocess — `_installed_voices()` (`host.py`, near line 918) is explicitly memoized specifically so `say -v ?` "can run under the loop lock" only because it runs *at most once per daemon*. The new `set_voice()` reruns the same subprocess, unmemoized, on every call — including redundant same-voice `SET_VOICE` sends.

**Attribution:** the implementer shipped the plan's Step 2 code verbatim; this is a plan-design gap faithfully implemented, not an implementer deviation. The fix is small and in-pattern (e.g. memoize `_voice_is_available`'s result per cache lifetime the way `_installed_voices()` does, or skip the lister call when the incoming voice equals `self._voice`) — not prescribing further since this review makes no edits.

Everything else the probe touched came back clean: the native→Kokoro→native voice round-trip re-keys consistently with no residue; a Kokoro voice never spawns a doomed `say -v <kokoro-name>`; `from sonari import kokoro` is confirmed cheap (no `kokoro_onnx`/heavy import at module top — `is_kokoro_voice` is a pure dict lookup); `_valid_voice` and `speaker.set_voice` are confirmed non-blocking, so the `_spearcons.set_voice()` call is the *only* new blocking call this task introduces.

---

## Summary

| Check | Result |
|---|---|
| Lands where the plan says, no drive-by edits | Clean |
| Comments/docstrings updated with behaviour | Clean |
| `spearcon_voice` fully retired (no readers left) | Clean |
| Test-tamper audit | Justified (source-only rerun: 2 expected failures, 42 passed) |
| Full suite | 1821 passed / 1 skipped / 14 xfailed / 0 failed, home residue 0 |
| Lock discipline (`on_set_voice` under the daemon lock) | **Important finding — see §4** |

**Recommendation:** small, targeted fix (memoize the lister result, or skip when voice is unchanged) in `spearcon.py::set_voice`, then re-verify with the same probe. Everything else in this task is mergeable as-is.
