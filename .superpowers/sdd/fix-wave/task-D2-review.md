# Task D2 review — one voice (spearcons), rework of `3cad8ff`

Reviewer: independent (read-only). Repo: `/Users/Nima.Hakimi/Projects/private/sonari-fw-d`, branch
`fw/d-one-voice`, rework commit `3cad8ff`. First review that failed the original commit:
`/Users/Nima.Hakimi/Projects/private/sonari-fixwave/.superpowers/sdd/fix-wave/task-D-review.md`
(finding: `on_set_voice` called `SpearconCache.set_voice()` inline — a synchronous `say -v ?` probe,
~350 ms typical / 5 s worst case — while holding the daemon lock).

## Verdict: **PASS**

The Important finding from the first review is closed. The fix moves the blocking probe off the
daemon lock via a pending-field handoff to the speak loop's lock-free top, matching the codebase's
existing "never block under the daemon lock" discipline. Full test suite green, trial merge clean,
and a targeted probe confirms the fix holds even in a genuine mid-utterance-interrupt scenario the
tests don't cover. One narrow theoretical race remains in the clear-after-apply logic; documented
below as a Minor, non-blocking finding with a cheap hardening suggestion.

---

## 1. Finding closure: no blocking call remains under the daemon lock

`git show 3cad8ff` (full diff read). Changes: `src/sonari/daemon/features/control.py` (+10/-2),
`src/sonari/daemon/host.py` (+19), `tests/test_daemon_spearcon.py` (+9/-1).

**`on_set_voice` (control.py:245-258)** no longer calls into the spearcon cache. It now does:
```python
ctx.host._spearcon_repoint = voice
ctx.host._wake.set()
```
both O(1), non-blocking field/Event writes.

**Caller graph, verified exhaustively** (`grep -rn "set_voice" src/`, `grep -rn "_spearcons\." src/`):
the ONLY call site of `SpearconCache.set_voice()` anywhere in `src/` post-rework is
`host.py:1384`, inside the new `_apply_spearcon_repoint()`. The only other `_spearcons` touch is
`lifecycle.py:158` (`pregenerate`, unrelated, unchanged) and `host.py:613` (`.get`, unrelated).
`SpearconCache(...)` is instantiated exactly once, at daemon bootstrap (`bootstrap.py:140`,
pre-lock, out of scope for this finding). Its constructor's own `set_voice(voice)` call
(`spearcon.py:76`) runs at startup, never under the running daemon's lock.

**Lock context confirmed for every `handle_message` path** — `handle_message` itself (host.py:865)
holds no lock directly; all three callers wrap it:
- `_drain_catchup_inbox` — `with self._state.transaction(): self.handle_message(msg)` (host.py:946-947)
- `_dispatch_hotkey` — `with self._state.transaction(): self.handle_message(message)` (host.py:1013-1014)
- `_handle_message_guarded` (socket path) — `with self._state.transaction(): result = self.handle_message(msg)` (host.py:1620-1621)

So `on_set_voice` always runs under `self._state.transaction()` — confirmed to be the exact same
lock the speak loop's item-claim sections use: `SpeechDaemon.__init__` does
`self._lock = threading.Lock()` then `self._state = SessionState(self._lock)` (host.py:206-207),
and `SessionState.transaction()` is `with self._lock: yield` (state.py:40-41). One lock, shared.

**`_apply_spearcon_repoint()` runs lock-free**, at the very top of `_speak_loop_once`
(host.py:1407-1408), before `_check_witness()`, before `_keepalive_recheck(reap=True)`, and before
the first `with self._lock:` block at host.py:1418. This is the same position `_drain_catchup_inbox`
and the reaping half of `_keepalive_recheck` already occupy — an established "lock-free top of tick"
zone in this file. The blocking `say -v ?` probe (confirmed present at `spearcon.py:29-37`,
`subprocess.run(["say","-v","?"], timeout=5)`) now only ever runs there.

**Finding: CLOSED.** No call into the spearcon cache remains under the daemon lock.

## 2. `_wake` is the correct event for prompt idle application

`ctx.host._wake` is a property (host.py:350-351): `return self._state._wake`. That is the exact
`threading.Event` the speak loop waits on while idle — `_state._wake.wait(self._poll_interval)`
followed by `.clear()` at host.py:1454-1455 (foreground-empty branch), 1547-1548 (normal idle
branch), and 1611-1612 (`_back_off_after_failure`). `on_set_voice` calling `ctx.host._wake.set()`
therefore wakes the loop out of any of these waits immediately, so the repoint is applied on the
very next tick rather than waiting out `self._poll_interval`. Confirmed directly in the probe below
(§4): the repoint lands on the tick immediately following `SET_VOICE`, including while the stream is
held/stopped.

## 3. `None` `_spearcons` (no cache wired) is safe

`_apply_spearcon_repoint` (host.py:1373-1386):
```python
voice = self._spearcon_repoint
if voice is None or self._spearcons is None:
    return
```
Safe. One behavioral note, not a defect: the rework also **removed** the
`if ctx.host._spearcons is not None:` guard that used to sit around the handler's inline call
(compare the diff's `-` lines). `on_set_voice` now unconditionally sets `_spearcon_repoint` and
calls `_wake.set()` even on a daemon with no spearcon cache configured. Effect: one extra harmless
loop wake per `SET_VOICE`, and `_spearcon_repoint` is left permanently non-`None` (re-checked and
no-op'd every tick thereafter) on such a daemon. No functional impact — just noting the guard moved
from the handler to the applier rather than being preserved in both places.

## 4. Latest-write-wins / clear logic — the race the task asked me to hunt for

```python
def _apply_spearcon_repoint(self) -> None:
    voice = self._spearcon_repoint
    if voice is None or self._spearcons is None:
        return
    self._spearcons.set_voice(voice)
    if self._spearcon_repoint == voice:
        self._spearcon_repoint = None
```

**The big window is handled correctly.** A newer `SET_VOICE` landing *during* the multi-hundred-ms
`say -v ?` probe (the realistic, likely-to-actually-happen case) is NOT lost: the compare-then-clear
means the field is only nulled if it still names the voice just applied. If a fresher voice arrived
mid-probe, the field now holds that fresher voice, the `==` check fails, nothing is cleared, and the
next tick applies the fresher voice. This is the correct, intended behavior and is exactly why the
guard exists instead of an unconditional clear.

**Residual, narrow theoretical race (Minor, does not block):** between `self._spearcons.set_voice(voice)`
returning and the following `self._spearcon_repoint = None`, there are two bare bytecode ops with no
I/O — CPython *can* still switch threads there (time-sliced GIL release, not just I/O-triggered). If
`on_set_voice` (under `self._lock`, a genuinely fast critical section) writes a *new* voice into
`_spearcon_repoint` in that exact gap, the speak loop's subsequent unconditional `= None` clobbers it,
silently dropping that newer repoint. Impact if triggered: spearcons keep speaking in the
previously-applied voice until the next explicit `SET_VOICE`, i.e. a stale-voice UX inconsistency,
self-healing on the next voice change — not a crash, not data loss, not a stall. The window is orders
of magnitude narrower than the 350 ms–5 s deterministic lock hold the first review failed (this one
requires a second `SET_VOICE` to land inside a same-thread, no-I/O, two-opcode gap), so I'm not
treating it as blocking.

Cheap hardening, for the record (not required for PASS): grab-and-clear the field under `self._lock`
*before* the blocking call, instead of comparing after it —
```python
with self._lock:
    voice, self._spearcon_repoint = self._spearcon_repoint, None
if voice is None or self._spearcons is None:
    return
self._spearcons.set_voice(voice)
```
This is the same lock `on_set_voice` already writes `_spearcon_repoint` under (verified §1), the
critical section is O(1), and it closes the residual window entirely: a `SET_VOICE` that lands after
the swap simply waits for the *next* tick instead of racing a clear.

One documentation nit: the commit's comments describe this as "the same single-writer idiom
`_keepalive_recheck` uses for SET_KEEPALIVE" (control.py:256, host.py:1376). That analogy is loose —
`_keepalive_recheck`'s reap branch re-reads `config["keepalive_enabled"]` idempotently every tick
(host.py:1311-1313), with no pending field to clear at all, whereas this is a pending-field-with-clear
handoff. The discipline that *does* transfer cleanly is narrower and accurate: "only the lock-free
loop site ever invokes the blocking call" (host.py:1004's `_dispatch_hotkey` docstring makes the same
point about `self._lock` for the hotkey path). Worth a one-line comment fix so a future reader doesn't
over-trust the SET_KEEPALIVE comparison for the clear semantics specifically — not required for PASS.

## 5. Test-tamper audit

`git diff 0f532dd..3cad8ff -- tests/` — the only test change is
`tests/test_daemon_spearcon.py::test_set_voice_repoints_the_spearcon_cache`, retargeted exactly as
described: from asserting the repoint applied inline, to asserting it applies on the next
`_speak_loop_once()` tick, once (not per tick — the second tick call is asserted to be a no-op).

RED check against pre-rework source (`0f532dd`): built a worktree at `0f532dd`
(`git worktree add $TMPDIR/rv-d2 0f532dd`), copied the rework's `tests/test_daemon_spearcon.py` over
it (`git show 3cad8ff:tests/test_daemon_spearcon.py > .../tests/test_daemon_spearcon.py`), ran it:

```
FAILED test_daemon_spearcon.py::test_set_voice_repoints_the_spearcon_cache
AssertionError: assert ['Alex'] == []
1 failed, 8 passed in 0.08s
```

Confirms the retargeted test correctly fails against the pre-rework inline-apply source (the old code
applies `voices == ["Alex"]` immediately in `handle_message`, before any `_speak_loop_once()` call —
exactly the behavior this test now asserts is gone). Worktree removed after
(`git worktree remove --force`, confirmed absent from `git worktree list` and clean after
`git worktree prune -v`).

## 6. Trial merge + full suite

Note: the task's dispatch prompt named `build/fix-wave` tip `d2fdb52`, but that branch is being
actively advanced by concurrent reviewers/mergers in this same session — its tip had already moved to
**`a60dc18`** ("docs(fix-wave): per-task reviews and ledger") by the time I ran this step, and the
branch was also already checked out in another worktree (`sonari-fixwave`), so I built a detached
scratch worktree directly off that SHA: `git worktree add --detach $TMPDIR/rv-d2m a60dc18`.

```
git merge --no-commit --no-ff fw/d-one-voice
Auto-merging src/sonari/daemon/features/control.py
Auto-merging src/sonari/daemon/host.py
Automatic merge went well; stopped before committing as requested
```

No conflicts, as expected — host.py's hunks (the new `__init__` field + `_apply_spearcon_repoint` +
the loop's first lines) are disjoint from tasks A/B/C's edits elsewhere in the file.

Full suite, `HOME` pointed at an empty scratch dir:
```
1855 passed, 1 skipped, 5 xfailed in 54.60s
```
0 failures. The count (1855 vs. the task's expected ~1850) is explained by the moved base tip — other
already-merged fix-wave tasks contributed their own new tests to `a60dc18`; the operative result is
still 0 failed. `find "$SAC" -mindepth 1 | wc -l` → `0` (no leaked files under the scratch HOME).

Cleanup: `git merge --abort` then `git worktree remove --force $TMPDIR/rv-d2m`. The `merge --abort`
itself errored (`fatal: Unable to read current working directory`) because, by the time it ran, the
worktree directory no longer existed — almost certainly a collision on the shared, non-session-scoped
`$TMPDIR` (`/tmp/claude-501`, NOT the session-scoped scratchpad) with another concurrent reviewer
agent in this same multi-agent session reusing the same `rv-d2m` path name. This is a process note,
not a Task D finding: `git worktree list` and `git worktree prune -v` both confirmed afterward that no
`rv-d2m` entry or stale admin data remains — the repo's worktree metadata is clean, nothing is
dangling or half-merged. (Recommendation for future concurrent reviews in this session: scratch paths
should be namespaced under the session-scoped scratchpad, not bare `$TMPDIR`, to avoid this collision.)

## 7. Probe: SET_VOICE while genuinely mid-utterance (interrupted, requeued item)

The mandated test doesn't cover a real in-flight interruption, so I built one beyond the literal
"enqueue + set voice + tick" recipe: an item that gets popped, attempted, and interrupted
mid-utterance (the real `host.py:1581` "a stop requeues the WHOLE item" path — `not completed and
stream.stopped` → `enqueue_front`), with `SET_VOICE` landing while that item sits re-queued and the
stream held. Script:
`/private/tmp/claude-501/-Users-Nima-Hakimi/b696aca6-f0fa-4be0-9266-02704d2d6795/scratchpad/probe_spearcon_repoint.py`,
run against the exact `fw/d-one-voice` source (`sys.path` pointed at
`sonari-fw-d/src` + `sonari-fw-d`, `HOME` in an isolated scratch dir — no `~/.sonari` or live daemon
touched).

Sequence and result (all 12 assertions passed):
1. Enqueue "original in-flight message" for session A.
2. Tick 1, with the fake speaker marking A's stream `stopped=True` *during* its own `speak()` call
   and returning "not completed" — simulating a real hotkey-stop landing exactly as the utterance
   starts. Result: item requeued to the front of A's queue, same object, untouched; stream now
   stopped; no repoint recorded yet.
3. `SET_VOICE "Alex"` lands (`handle_message`) while the stream sits stopped with the interrupted
   item still at its front. Result: `_spearcon_repoint == "Alex"`, cache untouched (nothing applied
   inline), and the in-flight item's identity/text unchanged.
4. Tick 2: the stream is still stopped, so the loop takes the "held" branch (host.py:1451-1456) — but
   `_apply_spearcon_repoint()` runs *before* that branch is even reached. Result:
   `daemon._spearcons.voices == ["Alex"]` — **the repoint lands even while the stream is held** — the
   field is cleared (applied once), and the interrupted item is still sitting at the front, same
   object, same text, not popped, not spoken again.
5. Resume the stream, tick 3: the original item is finally spoken, text intact
   (`speaker.spoken == ["original in-flight message", "original in-flight message"]` — the same string
   both times, from the interrupted attempt and the successful one), and the repoint was not
   reapplied (`voices` still length 1).

This directly answers the task's question: **the re-point lands promptly on the next tick — even one
where the loop is otherwise blocked on a held/stopped stream — and never touches, mutates, or reorders
the in-flight item.**

---

## Summary

| Check | Result |
|---|---|
| No blocking call under the daemon lock | Closed — only caller is the lock-free `_apply_spearcon_repoint` |
| `_wake` wakes the loop promptly | Confirmed — same Event the idle waits use |
| `None` `_spearcons` safe | Confirmed — early return; harmless unconditional wake noted |
| Lost-update race in clear logic | Big window (mid-probe) handled correctly; narrow two-opcode residual window is Minor, non-blocking, hardening suggested |
| Test tamper audit | Clean — one test, correctly retargeted, RED-confirmed against `0f532dd` |
| Trial merge onto `build/fix-wave` | Clean, no conflicts (base moved to `a60dc18` under concurrent activity) |
| Full suite | 1855 passed, 1 skipped, 5 xfailed, 0 failed |
| Mid-utterance probe | Pass — repoint applies on next tick without touching the in-flight/requeued item |

**Verdict: PASS.**
