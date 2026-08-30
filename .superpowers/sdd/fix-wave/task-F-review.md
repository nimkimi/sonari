# Task F review — BUG-15 MRU ghost (fw/f-mru-ghost)

**Reviewer:** independent (fresh eyes, no involvement in implementation)
**Worktree reviewed:** `/Users/Nima.Hakimi/Projects/private/sonari-fw-f`, branch `fw/f-mru-ghost`
**Base:** `build/fix-wave` (1edac62)
**Commits reviewed:** `76784ad` (fix), `52f8229` (docs — task report)

## Verdict: PASS (mergeable)

## 1. Diff read

`git diff build/fix-wave...fw/f-mru-ghost --stat`:
```
 .superpowers/sdd/fix-wave/task-F-report.md | 154 +++++++
 src/sonari/sessions.py                     |   7 +-
 tests/test_session_numbers_mru.py          |  13 +++
```

Source change, in full, is the one-line guard the plan's Step 2 specifies, verbatim, plus an expanded comment (also verbatim from the plan):

```python
-        if match is not None:
-            # A resolved click IS presence (spec §8): the user was demonstrably there.
+        if match is not None and match in self._sessions:
+            # A resolved click IS presence (spec §8): the user was demonstrably
+            # there. Roster-guarded like focused_session(): an identity captured
+            # for an id that is not (or no longer) registered must not become
+            # an MRU ghost the chooser can surface (BUG-15).
             self._touch_mru(match)
```
(`src/sonari/sessions.py:341-346`, inside `_resolve_os_focus`.)

No drive-by edits: the only files touched are `sessions.py` (the named target), the new test, and the report doc. Lands exactly where the plan says (`sessions.py:316-343` per the plan's Files section — the actual hunk is at 341-346, inside that range).

**Scope check — other `_touch_mru` call sites.** Grepped all three call sites in `src/sonari/`:
- `sessions.py:122` (`set_foreground`) — always preceded by `self._record(session, cwd)` in the same method, which unconditionally inserts into `_sessions`. Cannot be a ghost.
- `sessions.py:294` (`focus`) — same pattern, `_record()` immediately before.
- `sessions.py:346` (`_resolve_os_focus`) — the only call site fed by an *external* match (identity lookup, not a caller-supplied session id) — the one this patch guards.

So the fix closes the only real gap; no other unguarded `_touch_mru` site was missed.

**Lock discipline / reachability (independently re-verified, not just trusted from the report):**
- `grep -rn "set_identity(" src/sonari/` → exactly one call site outside `sessions.py`: `daemon/features/lifecycle.py:116`, inside `on_set_foreground`.
- Read `on_set_foreground` in full (`lifecycle.py:63-140`): every branch — `voice_idle or is_speaker` → `register()` (81) or `set_foreground()` (87); the `else` (105) → `register()` (106) — happens *before* the identity-capture block at line 114-120. So by construction, this call site can never call `set_identity` for a session id that is not already in `_sessions`.
- `unregister()` (`sessions.py:177-191`) pops `_sessions` and `_identities` in the same call — no window for a stale identity to survive its session's removal.
- Both real dispatch paths — the socket path (`_handle_message_guarded`, `host.py:1595-1609`) and the hotkey path (`_dispatch_hotkey`, `host.py:994-1013`) — wrap `handle_message` in `self._state.transaction()`, which is `with self._lock:` (`daemon/state.py:39-42`, `self._state = SessionState(self._lock)` at `host.py:206-207` — same lock object). So the register-then-identity ordering inside one handler invocation cannot be interleaved by a concurrent message for the same session.
- `load_state()` inserts restored ids straight into `_sessions` with a `_provisional` flag — restored sessions are never ghosts either.

This all matches the implementer's adjudication precisely, and I found no gap in it: **under today's single call site, the ghost cannot occur in production** — the gap is a real class-invariant hole (asymmetric guarding vs. `focused_session()`), directly triggerable through `SessionManager`'s public API (exactly what the new unit test does, and exactly what a second future caller of `set_identity` would hit with zero guard), but not independently demonstrated through the one real caller today. That is the correct, precise verdict — matches the plan's own hedge ("pin it either way") with more rigor than the hedge required.

**Consumer path (chooser), re-verified by reading the source directly** (`daemon/features/chooser.py:53-68`, `_snapshot`):
```python
for s in sessions.mru():
    if s != origin and s not in out and sessions.is_live(s):
        out.append(s)
```
Confirmed: filters `mru()` by `is_live()` only, with **no** `s in sessions.session_ids()` check on that loop. `liveness()`/`is_live()` (`sessions.py:261-286`) never checks roster membership either — it reads `_provisional`, `_tty_evicted`, `_identities.get(session)`. So a ghost identity whose tty happens to still be alive genuinely would have become a chooser candidate pre-fix. The severity call ("low severity" — because unreachable via today's one caller, but a real class-invariant gap) is accurate, not hand-waved.

## 2. Test-tamper audit

`git diff build/fix-wave...fw/f-mru-ghost -- 'tests/*'`: one hunk, a single new test function **appended** to `tests/test_session_numbers_mru.py`. No pre-existing assertion was touched, deleted, or weakened. `tamper_audit: []` in the report is accurate — nothing to re-run under a source-only diff (the audit-rerun step is scoped to *modified* pre-existing tests; none exist here).

## 3. Full suite (my own run)

```
SAC="$TMPDIR/rv-f-home"; ... pytest -q -p no:cacheprovider
```
Result: **1 failed, 1816 passed, 1 skipped, 14 xfailed** — the failure was `tests/test_concurrency_guards.py::test_stress_no_lost_duplicated_or_resurrected_item`, exactly the pre-documented known flake (unrelated to `sessions.py`, which has zero threading). Re-ran it alone:
```
tests/test_concurrency_guards.py::test_stress_no_lost_duplicated_or_resurrected_item PASSED (1.08s)
```
Confirms flake, not a regression. Combined this matches the implementer's reported `1817 passed, 1 skipped, 14 xfailed` (1816 + this test passing = 1817). Expected baseline (1816 + 1 added test) is satisfied.

HOME residue: `find "$SAC" -mindepth 1 | wc -l` → **0** on both runs.

## 4. Probes beyond the tests

**(a) Manual mutation-kill check.** Since the delta is exactly one guarded condition, I hand-verified the new test actually pins it (rather than trusting the report's claim): built a detached scratch worktree at commit `76784ad` (`git worktree add --detach "$TMPDIR/rv-F-mut" 76784ad`), reverted the guard to the pre-fix `if match is not None:`, and re-ran `tests/test_session_numbers_mru.py`:
```
FAILED tests/test_session_numbers_mru.py::test_os_focus_match_on_an_unregistered_identity_never_enters_mru
AssertionError: assert 'ghost' not in ['ghost']
```
The mutant is killed exactly as expected — the new test is not vacuous. Scratch worktree removed afterward (`git worktree remove --force`); residue confirmed 0.

**(b) End-to-end chooser probe** (task instruction: "Task F: the chooser snapshot"). Drove the real daemon composition (`tests/daemon_helpers.make_daemon()` → real `SessionManager` + real `daemon/features/chooser._snapshot`) through the plan's adjudicated scenario, not just the isolated `SessionManager` the unit test uses:
```python
daemon, queue, speaker, sessions, config = make_daemon()
sessions.register("real", cwd="/x/real")
sessions.set_identity("ghost", Identity(term_program="Apple_Terminal", tty="/dev/ttys777"))
sessions.set_os_focus(term_program="Apple_Terminal", tty="/dev/ttys777")
origin, candidates = chooser_mod._snapshot(sessions)
```
Result: `mru() = ['fg']`, `session_ids() = ['fg', 'real']`, `focused_session() = None`, `chooser candidates = ['fg', 'real']` — **"ghost" never appears anywhere**, confirmed through the real chooser code path, not a reimplementation. This also confirms the fix is airtight regardless of whether the ghost's tty resolves as "live": the guard removes it from `mru()` at the source, before `is_live()` is ever consulted by the chooser loop — so even a ghost with a genuinely-alive tty (the exact leak scenario the report's adjudication describes) cannot surface.

**(c) External-access check.** `grep -rn "_os_focused_session\b" src/sonari/` outside `sessions.py`: zero hits — the private field is never read directly by any other module; the only external read is `focused_session()`, which was already roster-guarded before this patch and is unchanged. No second leak path exists.

## Findings

No Critical or Important findings.

**Note (non-blocking):** `TEST-MAP.md:61` still reads `test_session_numbers_mru.py | 11 | ...` — the file now has 12 tests. Honestly disclosed by the implementer as a deviation. Correctly out of scope for Task F (not in the worktree table's touchable-file list for Task F; the plan's TEST-MAP-row requirement is scoped to *new* test files, not counts on extended ones). Flagging so a later `p5-testmap`-type pass picks it up — does not affect mergeability of this branch.

**Note (upstream, not a Task F issue):** the plan's own Global Constraints reference `scratchpad/e3-review/test-audit/TEST-MAP.md`, which does not exist in this worktree or in `sonari-fixwave` — the real file is at the worktree root. Also, `AUDITION-LOG.md` (cited in the plan's Spec line and in this review's dispatch) lives in `~/Projects/private/sonari/scratchpad/e3-review/test-audit/`, not under `sonari-fixwave`. Both are pre-existing path drift in the plan text, unrelated to and predating Task F's work; the BUG-15 side-finding itself is corroborated in that location's `JOURNAL.md:277-281`.

## Commit hygiene

- No AI attribution / Claude-Session trailer in either commit message (checked `git log --format="%H%n%B"`).
- Working tree clean (`git status --porcelain` empty) after review; no stray files.
- Global Constraints' sacrificial-HOME and residue-zero disciplines were honored in the implementer's own run and independently reproduced in mine.

## Summary

Small, surgical, plan-verbatim fix: one guard clause closing a real (if today-unreachable) class-invariant gap between `focused_session()`'s roster guard and `_resolve_os_focus()`'s unguarded `_touch_mru`. Independently re-verified every load-bearing claim in the implementer's adjudication (single call site, ordering, lock discipline, unregister atomicity, chooser consumer behavior) by reading the source directly rather than trusting the report, and additionally ran a manual mutation-kill check and an end-to-end chooser probe neither the plan nor the new unit test covers. Full suite reproduces cleanly modulo the pre-documented `test_stress_no_lost_duplicated_or_resurrected_item` flake. No tamper audit needed (only a new test was added). Mergeable as-is.
