# Task F report — BUG-15 MRU ghost

**Worktree:** `/Users/Nima.Hakimi/Projects/private/sonari-fw-f`
**Branch:** `fw/f-mru-ghost` (based on `build/fix-wave` @ `1edac62`)
**Commit:** `76784ad` — "fix(sessions): never MRU-touch an OS-focus match that is not in the roster"

## Status: DONE

## Adjudication verdict (written first, per the plan's instruction)

**Real mechanism, low severity, one-line guard — pinned.** This confirms the plan's
expected verdict, with the reachability chain pinned down more precisely than the
plan's own hedge ("identity-before-register ordering or a re-capture after
unregister"):

- **The class-invariant gap is real.** `_resolve_os_focus()` called `self._touch_mru(match)`
  for *any* identity match with no roster-membership check, while the sibling reader
  `focused_session()` (line 345-349) already gates on `s in self._sessions`. Same class,
  same kind of pointer, asymmetric guarding — exactly the shape the audit's "blind spot"
  language describes.
- **Directly triggerable through `SessionManager`'s public API**, in either order:
  `set_identity("ghost", ...)` then `set_os_focus(...)` matching it (the RED test), or
  the reverse (an identity later resolved by the late-identity-repair path inside
  `set_identity`, `sessions.py:255-256`, which calls `_resolve_os_focus()` the same
  unguarded way). No assertion in the class stops a caller from doing this.
- **Not reachable via today's daemon message flow**, verified by tracing every real
  call site:
  - `grep -rn "set_identity" src/sonari/` (whole `src/` tree, not just
    `daemon/features/*.py`) finds exactly **one** call site outside `sessions.py`
    itself: `daemon/features/lifecycle.py:116`, inside `on_set_foreground`
    (handles both `SESSION_START` and `SET_FOREGROUND`).
  - In that handler, **every** branch (voice-idle/is_speaker at lines 77-104, and
    the else at line 106) calls `register()` or `set_foreground()` — both of which
    insert into `_sessions` via `_record()` — **before** the identity-capture block
    at lines 114-120 runs. So by the time `set_identity` fires from this call site,
    the session id is already in the roster.
  - `unregister()` (`sessions.py:177-191`) pops `_sessions` and `_identities` in the
    same call, so there is no window where an identity survives its session's
    removal from the roster.
  - `host.py` requires `self._lock` held around the whole of `handle_message`
    (comment at `host.py:1001`), so the register-then-identity ordering inside one
    handler invocation cannot be interleaved by a concurrent message for the same
    session.
  - `load_state()` (restore-from-disk) inserts restored ids straight into
    `_sessions` too (with a `_provisional` flag), so restored sessions are never
    ghosts either.
  - Net: under the current single call site, a "ghost" (identity present, session
    id absent from `_sessions`) cannot occur. The gap is a latent class-level bug —
    real, and worth closing — not a bug independently demonstrated in production
    through today's one caller. Any future second caller of `set_identity` (or a
    direct/test-only `SessionManager` use, which is exactly what the new unit test
    does) would have hit it with no guard at all.
- **Consumer path, confirmed as described in the plan:** `chooser.py:_snapshot`
  (`daemon/features/chooser.py:53-68`) iterates `sessions.mru()` and filters by
  `sessions.is_live(s)` only — it never checks `s in sessions.session_ids()`. For
  an id with a captured identity whose tty happens to still be alive,
  `is_live()`/`liveness()` (`sessions.py:261-286`) returns `"live"` (fail-open by
  design — "never hide a live session"), so a ghost with a live tty *would* have
  become a chooser candidate previewed as "another session." Confirmed real if the
  ghost were ever reachable; today it isn't, via the one call site above.
- **Verdict:** guard it (done — matches the plan's `Step 2` verbatim), pin it with a
  test that exercises the `SessionManager` API directly (done), and record that
  production reachability today is zero-probability given the single guarded call
  site — "a guard with no pin is exactly the audit's blind spot," and equally, an
  unpinned invariant with a single lucky caller is exactly the kind of thing a
  second caller (a future feature, a refactor, a test) would silently violate.

## Steps taken (plan Task F, followed verbatim — no source deviations)

1. **RED**: appended `test_os_focus_match_on_an_unregistered_identity_never_enters_mru`
   to `tests/test_session_numbers_mru.py`, exactly as the plan's code block (imports
   and `set_os_focus` signature already matched the file — no adaptation needed).
   Ran `tests/test_session_numbers_mru.py` alone: `1 failed, 11 passed` —
   `AssertionError: assert 'ghost' not in ['ghost']`, exactly the plan's predicted
   failure.
2. **red-probe (gate 1)**, run against the working tree *before* touching source
   (test-only diff at that point, so the base-comparison in the same command was
   valid): `RED_PROBE_CMD="/Users/Nima.Hakimi/Projects/private/sonari/.venv/bin/python -m pytest -x -p no:cacheprovider" HOME="$SAC" ~/.claude/scripts/red-probe.sh build/fix-wave`
   → `red-probe: fails on base (genuine): tests/test_session_numbers_mru.py` /
   `RED-PROBE: checked=1 failed_on_base=1 passed_on_base=0 characterization=0`.
3. **Guard**: replaced `if match is not None:` with
   `if match is not None and match in self._sessions:` in `_resolve_os_focus`
   (`src/sonari/sessions.py`), with the plan's comment, verbatim.
4. **GREEN**: `tests/test_session_numbers_mru.py` → `12 passed`.
5. **Full suite**: `1817 passed, 1 skipped, 14 xfailed in 54.29s` — baseline
   (1816) + 1 added test, 0 flipped pins (Task F flips no xfail).
6. **HOME residue**: `find "$SAC" -mindepth 1 | wc -l` → `0`.
7. **Commit** `76784ad`, one commit for RED+GREEN per the plan's explicit
   Step-3 commit block (`git add src/sonari/sessions.py tests/test_session_numbers_mru.py`
   then the plan's exact message).
8. **Re-ran red-probe post-fix** (same command) as a task-end sanity check —
   identical result (`fails on base (genuine)`, `failed_on_base=1`); residue
   re-checked at `0`.

## DONE-GATES

1. **Red-probe:** ran, PASSED (see step 2/8 above). Verbatim:
   `red-probe: fails on base (genuine): tests/test_session_numbers_mru.py` /
   `RED-PROBE: checked=1 failed_on_base=1 passed_on_base=0 characterization=0`.
2. **Mutation gate:** not run (relocated to the controller, per dispatch).
3. **Suite coherence:** the dispatch's named path
   (`scratchpad/e3-review/test-audit/TEST-MAP.md`) does not exist in this worktree
   or in `sonari-fixwave`; the actual file is at the worktree root,
   `TEST-MAP.md` (§2, row `test_session_numbers_mru.py | 11 | D | sessions.py
   (spoken session-number pool)`). Consulted it before writing the test.
   **Extend-or-new: EXTEND** — `test_session_numbers_mru.py` is the named owning
   cluster for `sessions.py`'s MRU/number logic; the new test fits its existing
   scope (`_resolve_os_focus`'s MRU-touch behaviour) with no new fixtures. No new
   test file, so no TEST-MAP.md row is required — and `TEST-MAP.md` is not in Task
   F's touchable-file list (worktree table), so it was left untouched (see
   Deviations).
4. **Tamper audit:** empty. No pre-existing assertion was edited or deleted —
   only a new test function was appended and one new-source guard line added.
5. **Delta accounting:**
   - Tests added: 1 (`test_os_focus_match_on_an_unregistered_identity_never_enters_mru`).
   - Tests modified: 0. Tests deleted: 0.
   - Source (`src/sonari/sessions.py`) diff: +5/-2 lines (7 changed lines total),
     of which exactly **1** is the functional change (the guard condition,
     `if match is not None:` → `if match is not None and match in self._sessions:`);
     the remaining +4/-1 is the comment, expanded from one line to explain the
     guard (matches the plan's comment verbatim).

## Tamper audit
(none — no pre-existing assertion was touched)

## Deviations from the plan's text

1. The dispatch's TEST-MAP.md path (`.../scratchpad/e3-review/test-audit/TEST-MAP.md`)
   does not exist in this worktree; used the actual location, worktree-root
   `TEST-MAP.md`, which the plan's own Global Constraints section also names
   (`scratchpad/e3-review/test-audit/TEST-MAP.md` is the plan's path too, so this
   mismatch is upstream of Task F — flagging for the controller, not a scope
   decision made here).
2. `TEST-MAP.md`'s `test_session_numbers_mru.py` row still reads `11` (now 12
   tests in the file). Not corrected here: `TEST-MAP.md` is not in Task F's
   touchable-file list (worktree table row F: `src/sonari/sessions.py`, tests only),
   and the plan's TEST-MAP-row requirement is scoped to *new* test files, not counts
   on extended ones. A `p5-testmap`-type pass is presumably where this gets
   regenerated; noting the staleness so it isn't missed.
3. One commit for RED+GREEN (test + source together) instead of two separate
   checkpoint commits, per the plan's own explicit Step-3 commit block (which
   stages and commits both files together) — this also matches the Global
   Constraints' strict-xfail-pin convention ("the un-marking and the fix land in
   ONE commit"), applied here by analogy since Task F's new test isn't a flipped
   pin but follows the same RED→GREEN→one-commit shape the plan wrote out.

## Concerns
None. Both source and test match the plan's code verbatim; the only judgment
call was the adjudication verdict's precision (see above), which the plan
explicitly pre-authorized ("pin it either way").

## Final counts
- Full suite: **1817 passed, 1 skipped, 14 xfailed, 0 failed** (54.29s).
- HOME residue: **0**.
