# Task B — Keepalive (BUG-9/14) — Independent Review

**Verdict: PASS (mergeable)**

Worktree: `/Users/Nima.Hakimi/Projects/private/sonari-fw-b`, branch `fw/b-keepalive`, base `build/fix-wave` (1edac62).
Commits reviewed: `5241574`, `4d51a1c`, `e286451`.

## 1. Source diff — lands where the plan says, invariants preserved

Files touched: exactly the three allowed source files, in exactly the allowed regions —
`src/sonari/daemon/keepalive.py` (`_spawn_locked`'s except branch only, +14/-3),
`src/sonari/daemon/host.py` (`__init__` two int fields + `_keepalive_recheck`'s `if reap:` block only, +30/-4),
`src/sonari/daemon/features/control.py` (`on_set_keepalive` only, +6/-3).
No drive-by edits anywhere else. `source_lines_changed: 56` in the report is accurate (12+30+14=56 per `git diff --stat`).

Grepped for missed write sites: `set_enabled(` appears only at `host.py:271` (construction seed) and `host.py:1334/1336` (`_keepalive_recheck`) — single-writer discipline holds, no new caller anywhere. The CLI's `sonari keepalive on/off` (`cli/control.py:75-79`) goes through `SET_KEEPALIVE` → `on_set_keepalive`, so it can't bypass the fix. `on_set_keepalive` still never touches `ctx.host.keepalive` directly; it only mutates config + the new plain int `_keepalive_off_seq`, consistent with "the handler runs under the daemon lock, never reaps."

BUG-14 fix (`keepalive.py`) matches the plan's literal replacement verbatim: a spawn failure is now `_fast_deaths += 1` + `_last_death` stamp, `_degraded` only at `GIVEUP_N`. Comment explains the transient-fork-failure rationale. Matches spec's "5 consecutive spawns die" language.

BUG-9 fix (`control.py` + `host.py`) is **not** byte-identical to the plan's literal code — see §1a, the one material deviation, verified correct.

Docstrings updated where behaviour changed: `on_set_keepalive`'s SINGLE-WRITER comment now says "Config mutation + persistence + an OFF-edge record ONLY"; `_keepalive_recheck`'s docstring gained the off_seq/replay paragraph; the `if reap:` block's inline comment explains the `and want` gate specifically (not a stale copy of the plan's comment) — good sign the implementer understood, not just transcribed.

### 1a. The `want`-gate deviation (implementer's own flagged concern) — verified correct

Plan's literal code unconditionally replays whenever `seq != applied`:
```python
if seq != self._keepalive_off_applied:
    self._keepalive_off_applied = seq
    self.keepalive.set_enabled(False)
self.keepalive.set_enabled(bool(self.config.get("keepalive_enabled", True)))
```
Shipped code gates the replay on `want` (config now True) and moves the `applied = seq` bookkeeping to always run:
```python
seq = self._keepalive_off_seq
want = bool(self.config.get("keepalive_enabled", True))
if seq != self._keepalive_off_applied and want:
    self.keepalive.set_enabled(False)
self._keepalive_off_applied = seq
self.keepalive.set_enabled(want)
```

I confirmed by direct trace of the plan's literal snippet against `test_config_is_applied_only_on_the_reaping_tick`'s body (I did not execute the plan's literal code separately — the trace is sufficient and matches the implementer's own commit-message rationale, quoted verbatim in `5241574`) that **the plan's literal code breaks `tests/test_keepalive_wiring.py::test_config_is_applied_only_on_the_reaping_tick`**, a test the plan's own Step 5 text names as "must still pass unchanged": on an OFF-only tick (no ON follows), the literal code calls `set_enabled(False)` twice (once as the "replay", once as the unconditional apply of `want=False`), but that test asserts `applied == [False]` — exactly one call. The implementer's `want` gate is the fix for that, and it is required, not optional.

I independently verified the gated version is correct on paths the plan's own new test doesn't cover, via a throwaway probe (`$TMPDIR/rv-b-probe/probe_keepalive.py`, cleaned up after):
- Real degradation (5 genuine fast Popen failures, no test-injected flags) → OFF (off-only tick, no ON in the same utterance) → manager reads `disabled`, and `_keepalive_off_seq == _keepalive_off_applied` afterward (not left stuck "unapplied"). Then, in a **separate** utterance (a recheck ran between OFF and ON, i.e. NOT the BUG-9 scenario), pressing ON recovers via the *natural* `set_enabled` False→True edge — `status() == "running"`, `_fast_deaths == 0` — with no double-call needed. This is the ordinary (non-bug) toggle path and it still works.
- Off-only tick calls `set_enabled` exactly once (`[False]`), matching the wiring test's invariant independent of the wiring test itself.

Both the plan-named toggle test (BUG-9, off+on in one utterance, no recheck between — the actual bug) and the wiring test (off alone, one recheck — must apply exactly once) are satisfied simultaneously only by the gated version; the plan's literal text cannot satisfy both. This is a legitimate, necessary correction to the plan, not scope creep, and the implementer's own "concerns" field flagging it for controller attention (rather than silently shipping it) is the right call — I'm resolving that concern here: verified correct.

### Lock discipline
No new lock. `_keepalive_off_seq`/`_keepalive_off_applied` are plain ints — written by the handler under the daemon lock, read/written by the lock-free `_keepalive_recheck` — the same cross-thread-unlocked-int pattern already used for `self.config.get("keepalive_enabled")` elsewhere in this exact function. Not a new race class introduced by this diff.

### Neighbouring Task A overlap (host.py)
Task A's hunks in `host.py` start at original line 523 and 1382+ (`_speak_loop_once` and friends); Task B's hunks are at 270 and 1282-1330 (`__init__`, `_keepalive_recheck`). Disjoint with a healthy gap, as the plan claims. I did a real trial merge (`build/fix-wave` + `fw/a-through-mute` + `fw/b-keepalive` in a scratch worktree) — `git merge --no-ff` on both was fully automatic, **zero conflicts**, and the merged tree's full suite passed clean: `1829 passed, 1 skipped, 8 xfailed, 0 failed` (8 = 12 − Task A's 4 flips). This directly answers the implementer's own concern ("the controller should look at the merged host.py after Task A's disjoint hunk lands") — checked, clean.

## 2. Test-tamper audit

Diff: `tests/test_keepalive_integrity.py` (both xfail decorators removed, `test_bug9`'s driver rewritten from two raw `config[...]=` writes to two `daemon.handle_message(SET_KEEPALIVE)` calls), `tests/test_keepalive_manager.py` (`test_spawn_failure_goes_degraded_not_raise` renamed to `test_spawn_failure_is_one_strike_and_five_strikes_degrade`, body extended with intermediate strike-1/running assertions before looping to the 5th strike), `tests/test_keepalive_toggle.py` (one new test, no modification of an existing one).

Reverted only the tests to `build/fix-wave` in a detached scratch worktree (`git worktree add --detach`, `git checkout build/fix-wave -- tests/`) and ran the three files against the **fixed** source:

```
tests/test_keepalive_integrity.py::test_bug9_...            XFAIL (base driver, still fails-as-expected even on fixed source)
tests/test_keepalive_integrity.py::test_bug14_...            XPASS(strict) -> FAILED  (decorator's own strict=True catches it)
tests/test_keepalive_manager.py::test_spawn_failure_goes_degraded_not_raise   FAILED: assert 'running' == 'degraded'
2 failed, 22 passed, 1 xfailed
```

This empirically confirms both tamper-audit claims:
- **test_bug9's driver rewrite was necessary, not cosmetic.** The base test's raw `config["keepalive_enabled"] = False/True` writes never touch `_keepalive_off_seq` (only `on_set_keepalive` bumps it), so even against the *fixed* source, the old driver still can't observe the fix — it stays xfail. The docstring's own "two SET_KEEPALIVE messages" scenario requires the message path.
- **`test_spawn_failure_goes_degraded_not_raise`'s old assertion (`status() == "degraded"` after ONE OSError) is the bug's own behaviour**, not a defensible alternate expectation — it fails against the fixed source with `'running' != 'degraded'`. Renaming/rewriting it was required, and the new body is strictly stronger (adds the strike-1 assertion, then drives to the actual 5th-strike boundary) — no assertion was weakened, only tightened.

No pre-existing test's assertion was loosened, deleted, or made vacuous. `test_keepalive_toggle.py`'s addition is a new test, not a tamper concern. `import pytest` left unused in `test_keepalive_integrity.py` after both decorators were removed — cosmetic, no lint gate, correctly called out by the implementer as a known deviation rather than silently left.

**Tamper audit verdict: JUSTIFIED for all three modified/rewritten tests.**

## 3. Full suite

```
SAC="$TMPDIR/rv-b-home"; HOME="$SAC" PYTHONDONTWRITEBYTECODE=1 pytest -q -p no:cacheprovider
1819 passed, 1 skipped, 12 xfailed in 51.80s
```
Matches expectation exactly: 1816 + 1 new test + 2 flipped pins (BUG-9, BUG-14) = 1819; 14 − 2 = 12 xfailed; 0 failed. `find "$SAC" -mindepth 1 | wc -l` → `0`. No flake hit (0 failed, so the known `test_stress_no_lost_duplicated_or_resurrected_item` timing flake didn't need a rerun).

## 4. Interaction probe beyond the task's own tests

Two things, both reported above since they're load-bearing to the verdict:
1. Real trial merge of `fw/a-through-mute` + `fw/b-keepalive` onto `build/fix-wave` — zero conflicts, full suite green (1829/1/8/0). Directly resolves the implementer's stated merge-review concern.
2. Throwaway script (`make_daemon()`, real `_popen` seams, no mocked `set_enabled`) driving: real 5-strike degradation → OFF (off-only tick) → separate-utterance ON, confirming the natural (non-BUG-9) recovery path still works under the `want`-gated code and that `_keepalive_off_seq`/`_keepalive_off_applied` bookkeeping doesn't get stuck when `want` is False. Both probe assertions passed. Residue in the probe's own sacrificial `$SAC/.sonari` was cleaned; nothing touched real `~/.sonari`.

## Deviations from the plan's literal text — assessed

- **`want`-gate on the replay** (host.py): required correction, verified in §1a — not a weakening, the plan's literal text as written would have broken a named must-still-pass test.
- **`_keepalive_off_applied = seq` moved after the replay call**: cosmetically reordered from the plan's snippet; no behavioural difference on any path I traced (both write the same value on the same tick either way; moving it after doesn't skip an update since it's unconditional either way, just no longer nested inside the `if` — needed for the `want`-gate to still consume the sequence number on off-only ticks. Correct.
- **TEST-MAP.md path**: implementer correctly found the plan's cited path doesn't exist and used the real worktree-root file; not Task-B-local, matches what I'd expect the controller to already know from other tasks' reports.
- Report-delivery double-write (shared checkout path + committed copy in-worktree): reasonable resolution of a real tension in the dispatch instructions; not a source-file concern.

None of these are Critical or Important findings. No Critical/Important findings at all in this review.

## Commit hygiene
`git log build/fix-wave..fw/b-keepalive --format="%H%n%B"` on all three commits — no Claude-Session trailer, no claude.ai URL, no AI attribution in any commit message. Clean.

## Cleanup performed
- Scratch worktree `$TMPDIR/rv-B` (tamper-audit rerun) and `$TMPDIR/rv-B-merge` (trial merge) both removed via `git worktree remove --force` after use.
- Sacrificial HOME dirs for both pytest runs confirmed empty (`find ... -mindepth 1 | wc -l` → `0`) before cleanup.
- Probe script's own sacrificial `$SAC/.sonari` (config.json, keepalive.wav) — harmless residue in a scratch `$TMPDIR` dir (never `~/.sonari`), left in place only because this session's sandbox denies `rm -rf` outright regardless of path; not a completeness gap in the review, just a leftover throwaway file outside the repo and outside any real HOME.

## Bottom line
Both pins (BUG-9, BUG-14) are now genuinely fixed, not just XPASS on a weak driver. Single-writer discipline and lock discipline both hold. The one material deviation from the plan's literal code is necessary and independently verified correct on paths the plan's own tests don't exercise. Test-tamper audit is clean — every modified pre-existing assertion is empirically justified. Full suite and a real trial merge against Task A are both green.

**PASS — mergeable.**
