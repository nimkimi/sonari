# Task B report — Keepalive (BUG-9 / BUG-14)

**Worktree:** `/Users/Nima.Hakimi/Projects/private/sonari-fw-b`
**Branch:** `fw/b-keepalive` (based on `build/fix-wave` @ `1edac62`)
**Commit:** `5241574` — "fix(keepalive): count a failed spawn as one strike; replay an off-then-on toggle as an edge"

## Status: DONE_WITH_CONCERNS

## Steps taken (plan Task B, followed in order)

1. **Baseline**: full suite in this worktree before any change —
   `1816 passed, 1 skipped, 14 xfailed in 55.28s`. Matches the dispatch's stated baseline.

2. **RED — Step 1**: removed both `@pytest.mark.xfail(strict=True, ...)` decorators
   in `tests/test_keepalive_integrity.py` (docstrings kept verbatim). Rewrote
   `test_bug9_...`'s driver from raw `config["keepalive_enabled"] = False/True`
   writes to the product's real write path — two `handle_message` calls with
   `MsgType.SET_KEEPALIVE`, exactly the plan's replacement code. Ran the file:
   both FAILED — `AssertionError: assert 'degraded' == 'running'` (BUG-9) and
   `assert 0 == 1` (BUG-14) — matching the plan's predicted failures exactly.

3. **RED — Step 2**: re-targeted `test_spawn_failure_goes_degraded_not_raise` in
   `tests/test_keepalive_manager.py` to `test_spawn_failure_is_one_strike_and_five_strikes_degrade`
   (plan's code, verbatim). Appended `test_off_then_on_inside_one_utterance_is_replayed_as_an_edge`
   to `tests/test_keepalive_toggle.py` (plan's code, verbatim — the file's existing
   `_msg(t, session="s1", **kw)` helper already matched the plan's call shape, no
   adaptation needed). Ran both files: 2 failed as predicted —
   `assert 0 == 1` (manager) and `assert [True] == [False, True]` (toggle: only
   one `set_enabled` call was happening per recheck, no OFF replay).

4. **`keepalive.py` — Step 3**: replaced `_spawn_locked`'s `except Exception:`
   branch — plan's code verbatim (one strike toward `GIVEUP_N`, `_last_death`
   stamped, degrade only at the fifth).

5. **`control.py` + `host.py` — Step 4**: `on_set_keepalive` now bumps
   `ctx.host._keepalive_off_seq` on an OFF (plan's code + docstring edit,
   verbatim). `host.py.__init__` gained `_keepalive_off_seq` / `_keepalive_off_applied`
   next to `_keepalive_reported` (plan's placement). `_keepalive_recheck`'s
   `if reap:` block: **adapted from the plan's literal text** — see Deviations
   below; ran the four keepalive test files together first (this surfaced the
   need for the adaptation) before the full suite.

6. **GREEN — Step 5**: `tests/test_keepalive_integrity.py tests/test_keepalive_manager.py
   tests/test_keepalive_toggle.py tests/test_keepalive_wiring.py` → `37 passed`,
   including `test_config_is_applied_only_on_the_reaping_tick` and
   `test_handler_never_calls_the_manager` (both named in the plan as "must still
   pass unchanged") — both pass, unmodified.

7. **Full suite**: `1819 passed, 1 skipped, 12 xfailed, 0 failed in 54.60s`.
   Math: baseline 1816 + 2 flipped pins (now passing, no longer xfailed) + 1 new
   toggle test = 1819; 14 − 2 flips = 12 xfailed. Exact match to the dispatch's
   expected line.

8. **Commit** `5241574`, one commit for RED+GREEN (test un-marking + source fix
   together), per the plan's Global Constraints ("strict=True means an XPASS
   would fail the suite, so the un-marking and the fix land in ONE commit") and
   the plan's own Step-5 commit block, which stages all six touched files
   together. `git add` list matched the plan's exactly:
   `src/sonari/daemon/keepalive.py src/sonari/daemon/host.py
   src/sonari/daemon/features/control.py tests/test_keepalive_integrity.py
   tests/test_keepalive_manager.py tests/test_keepalive_toggle.py`.

9. **Red-probe (gate 1)**, run post-commit against `build/fix-wave`:
   ```
   red-probe: fails on base (genuine): tests/test_keepalive_integrity.py
   red-probe: fails on base (genuine): tests/test_keepalive_manager.py
   red-probe: fails on base (genuine): tests/test_keepalive_toggle.py
   RED-PROBE: checked=3 failed_on_base=3 passed_on_base=0 characterization=0
   ```
   All three changed test files fail against base — every new/changed test
   genuinely pins the bug it claims to.

10. **HOME residue**: checked after red-probe (`0`) and again after the final
    full-suite run (`0`).

## DONE-GATES

1. **Red-probe:** ran, PASSED. Verbatim output above (step 9). `checked=3
   failed_on_base=3 passed_on_base=0 characterization=0`.
2. **Mutation gate:** not run (relocated to the controller, per dispatch).
3. **Suite coherence:** the dispatch's named path
   (`scratchpad/e3-review/test-audit/TEST-MAP.md`) does not exist in this
   worktree or in `sonari-fixwave` (the plan's own Global Constraints section
   names the same nonexistent path — an upstream mismatch, not a Task B
   decision). Consulted the actual file, worktree-root `TEST-MAP.md`, §5
   "Keepalive (Bluetooth)": `test_keepalive_manager.py`, `test_keepalive_toggle.py`
   are named U/D-tier owners of `daemon/keepalive.py`.
   **Extend-or-new: EXTEND** — all three touched test files
   (`test_keepalive_integrity.py`, `test_keepalive_manager.py`,
   `test_keepalive_toggle.py`) are pre-existing, plan-named files; no new file
   was created, so no TEST-MAP.md row is required (confirmed:
   `git diff --stat build/fix-wave HEAD -- TEST-MAP.md` is empty).
4. **Tamper audit:**
   - `tests/test_keepalive_integrity.py::test_bug9_keepalive_off_then_on_landing_in_one_utterance_silently_does_nothing`
     — old claim: two raw `config["keepalive_enabled"] = False/True` dict writes drive the
     scenario → new claim: two `daemon.handle_message(SET_KEEPALIVE)` calls drive it — the
     pin's own docstring describes the message path ("Two SET_KEEPALIVE messages that land
     between two rechecks"); raw dict writes bypass the only place an OFF edge can be
     recorded without breaking single-writer discipline, so the old driver could not have
     exercised the fix at all.
   - `tests/test_keepalive_manager.py::test_spawn_failure_goes_degraded_not_raise` →
     renamed/rewritten to `test_spawn_failure_is_one_strike_and_five_strikes_degrade` —
     old claim: one OSError from Popen → `status() == "degraded"` (immediately) → new
     claim: one OSError → strike 1, `status() == "running"`; only `GIVEUP_N` (5) consecutive
     failures → `"degraded"` — the old assertion asserted exactly the behaviour BUG-14 names
     (an immediate, permanent give-up bypassing the 5-strike bound) as correct; it had to be
     inverted to pin the bug rather than the bug's absence.

   (Both lines pre-written in the plan's Task B section; reproduced here verbatim
   per the dispatch's Design paragraph and Step 1/2 text.)

5. **Delta accounting:**
   - Tests added: 1 (`test_off_then_on_inside_one_utterance_is_replayed_as_an_edge`
     in `tests/test_keepalive_toggle.py`).
   - Tests modified: 3 — the two un-xfailed pins in `test_keepalive_integrity.py`
     (decorator removed + BUG-9's driver rewritten) and the one re-targeted test
     in `test_keepalive_manager.py` (rename + rewrite, net-zero file count).
   - Tests deleted: 0.
   - Source lines changed: `src/sonari/daemon/keepalive.py` +11/−3 (14 changed);
     `src/sonari/daemon/features/control.py` +9/−3 (12 changed);
     `src/sonari/daemon/host.py` +26/−4 (30 changed, includes two docstring-only
     additions and the two new `__init__` fields) — 56 source lines changed total.

## Deviations from the plan's text

1. **`_keepalive_recheck`'s `if reap:` block — gated the OFF replay on `want`,
   not unconditional.** The plan's literal code always calls
   `self.keepalive.set_enabled(False)` whenever `seq != self._keepalive_off_applied`,
   before the normal `set_enabled(<config value>)` call. Implemented verbatim
   first; running the four keepalive test files together surfaced that this
   breaks `tests/test_keepalive_wiring.py::test_config_is_applied_only_on_the_reaping_tick`
   — a test the plan's own Step 5 text names as one that "must still pass
   unchanged." Root cause: an OFF-only press (no ON following before the next
   reap) leaves `keepalive_enabled` config at `False`; the plan's unconditional
   replay then calls `set_enabled(False)` twice in that tick (once as the
   replay, once as the normal apply of the still-False config), where the
   wiring test expects exactly one call. Fix: gate the replay-of-`False` on the
   *current* desired value (`want = bool(self.config.get("keepalive_enabled", True))`)
   being `True` — i.e. only force the extra `set_enabled(False)` when an ON
   genuinely followed the OFF inside the same utterance (the scenario BUG-9
   actually names); when the config is still `False` the ordinary apply below
   already delivers that OFF once, so the replay is skipped. The OFF is never
   *lost* on that skip path: the manager's own `_enabled` is genuinely `False`
   after that apply, so a later ON still lands on a real edge next tick.
   Verified against all three constraints simultaneously:
   `test_off_then_on_inside_one_utterance_is_replayed_as_an_edge`
   (`[False, True]` then `[False, True, True]`), `test_bug9_...` (`"running"`
   after one recheck), and `test_config_is_applied_only_on_the_reaping_tick`
   (`[False]` for an OFF-only tick) all pass together. Comment added at the
   gate explaining why (`see test_config_is_applied_only_on_the_reaping_tick`).
   One further ordering change vs. the plan's literal text:
   `_keepalive_off_applied` is written to `seq` AFTER the replay
   `set_enabled(False)` call, not before (the plan's snippet set
   `_keepalive_off_applied = seq` first). This is strictly more
   failure-robust — if the replay call itself raised, the OFF would not be
   marked consumed and a later tick would retry it — and does not change
   behaviour on any passing path.

2. **TEST-MAP.md path.** Same upstream mismatch as other tasks in this wave:
   the dispatch/plan's stated path (`scratchpad/e3-review/test-audit/TEST-MAP.md`)
   does not exist; consulted the actual worktree-root `TEST-MAP.md` instead.
   Not a Task B-local decision — flagging for the controller.

3. Left `import pytest` in `tests/test_keepalive_integrity.py` even though it is
   now unused (both `@pytest.mark.xfail` decorators were the only consumers).
   Not part of the plan's stated diff and no lint gate in this suite enforces
   unused-import cleanliness; left as the minimal diff rather than an
   unrequested tidy.

## Concerns

One, requiring the controller's attention before merge (hence
DONE_WITH_CONCERNS, not DONE): `_keepalive_recheck`'s OFF-replay is gated on
the current config value (`want`), not unconditional as the plan's literal
Step 4 snippet wrote it — the plan's version double-applies `set_enabled(False)`
on an OFF-only tick, breaking `tests/test_keepalive_wiring.py::test_config_is_applied_only_on_the_reaping_tick`
(a test the plan itself names as "must still pass unchanged"). The gating
semantics are verified correct against all three constraints simultaneously
(BUG-9's replayed edge, the OFF-only wiring test, and the new toggle test —
see Deviations item 1), but this changes what the `if reap:` block's code
*is* versus the plan's text, and Task A's controller-side merge lands its own
hunk in the same function's neighbourhood (disjoint lines, per the worktree
table) — worth the controller's eyes on the merged result before trusting it
sight-unseen against the plan.

## Final counts
- Full suite (last run): **1819 passed, 1 skipped, 12 xfailed, 0 failed** (52.70s).
- HOME residue: **0** (checked after red-probe and after the final full-suite run).
