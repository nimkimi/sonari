# Task E report — Bind `skip_pile` by default (⌃⌘⇧↓)

**Worktree:** `/Users/Nima.Hakimi/Projects/private/sonari-fw-e`, branch `fw/e-skip-pile`, based on `build/fix-wave` @ `1edac62`.

**Status: DONE_WITH_CONCERNS**

## Summary

Decision 5 (2026-08-30): `skip_pile` gets a default chord — "drain the pile,
stay quiet" — while the per-item `skip` stays unbound. Bound it exactly as
the plan specified:

- `src/sonari/platform/macos/hotkeys.py` `extra_default_bindings()`: added
  `"skip_pile": {"key": "down", "mods": base + ["shift"]}` (⌃⌘⇧↓ — same
  keycode as `nav_next_response` = ⌃⌘↓, distinct modifiers; mirrors
  `chooser_step_prev` = base chord + Shift), plus the docstring comment line.
- `src/sonari/keymap.py`: `skip_pile`'s `"proposed"` field → `None` (it's no
  longer a *proposed* chord — it's the shipped default; `doc`/`label`/`teach`
  unchanged).
- `README.md` regenerated via `scripts/gen_docs.py`: the only diff is
  `skip_pile` moving out of the "unbound by default" table into the bound
  hotkey table — verified with `git diff README.md`.

**His live install:** `~/.sonari/keymap.json` merges OVER defaults per
action (`load_keymap`), so this new default reaches his install at the next
`sonari install` / hotkeyd resolve without touching his file.

## Deviations from the plan text

1. **Two pre-existing tests outside the plan's file list broke and needed
   fixing** — both pinned "`skip_pile` ships unbound" as a fact, which is
   exactly the fact Decision 5 flips:
   - `tests/test_keymap.py::test_default_keymap_macos_uses_ctrl_cmd` — exact-set
     assertion over `default_keymap().keys()` (in scope, plan-named file).
   - `tests/test_keymap.py::test_unbind_action_non_default_just_drops` — used
     `skip_pile` as the worked example of an action with no default binding
     (in scope, plan-named file).
   - `tests/test_frontier.py::test_skip_pile_is_a_resolvable_unbound_action` —
     **outside** Task E's plan-named file list. Not owned by any other task
     per the worktree table or TEST-MAP.md (tier `D`, no task tag); it is a
     direct, necessary consequence of binding `skip_pile` by default, so I
     fixed it rather than leaving the suite red. Renamed to
     `test_skip_pile_is_a_resolvable_default_bound_action` and added the `mac`
     fixture (the claim is now darwin-specific; the file already had the
     fixture available via `conftest.py`).
   - `tests/test_cli_control.py::test_keymap_listing_is_human` — comment-only
     fix (`# catch_up/skip_pile/learn_mode/query_actions` → drops
     `skip_pile`); the assertion itself (`"unbound" in out`) still holds
     unchanged since `catch_up`/`learn_mode`/`query_actions` remain unbound,
     so this is not a tamper-audit item, just a stale-comment correction.
2. **RED landed as its own checkpoint commit**, not folded into the same
   commit as the fix. The plan's Step 3 models one commit; I split RED (test
   file only) from GREEN+fix (source + doc + remaining test fixes) as two
   checkpoint commits per the dispatch's "commit after each coherent step"
   instruction. Both commits are on `fw/e-skip-pile`; no functional
   difference — this is a commit-granularity choice, not a design deviation.
3. The "per-item `skip`" the plan's Design section mentions as staying
   unbound turns out not to be a `keymap.py` `ACTIONS` entry at all today —
   it exists only as `MsgType.SKIP` (`protocol.py`) and a CLI subcommand
   (`sonari skip`), with no hotkey-bindable action name `"skip"` in the
   registry. The plan's own RED test (`test_skip_stays_unbound_by_default`)
   anticipates exactly this: it asserts `"skip" not in
   keymap.default_keymap()`, which is (and stays) trivially true — nothing to
   add or change for it. No adaptation needed; noting it because the
   assertion is a tautology against current source and will stay that way
   until/unless `"skip"` is ever registered as a keymap action.

Everything else — the exact chord, the docstring comment wording, the test
bodies from the plan's Step 1 block, the regenerate-and-diff check — follows
the plan verbatim.

## TEST-MAP / extend-or-new

Consulted `TEST-MAP.md` (worktree root — the plan's dispatched path,
`scratchpad/e3-review/test-audit/TEST-MAP.md`, does not exist in this
worktree; the file lives at the root, per §11 "Hotkeys / keymap / platform
(macOS)" → `test_keymap.py`). Decision: **extend**, not new. All new test
functions landed in `tests/test_keymap.py`, the plan-named file and the
TEST-MAP-listed owner of keymap tests. No new test FILE was created, so no
TEST-MAP.md row is required. The two forced fixes outside that file
(`test_frontier.py`, `test_cli_control.py`) are pre-existing-test edits, not
new test files either.

## Tamper audit

- `tests/test_keymap.py::test_default_keymap_macos_uses_ctrl_cmd` — old claim:
  the macOS default keymap's key set is exactly the pre-Decision-5 18 actions
  (no `skip_pile`) — new claim: that set plus `"skip_pile"`, with its exact
  binding (`{"key": "down", "mods": ["ctrl", "cmd", "shift"]}`) asserted too —
  why the old claim pinned the bug: it enumerated the *complete* default set
  at a time when `skip_pile` had no default; Decision 5 adds one, so the
  enumeration must grow or the test would wrongly fail on the intended fix.
- `tests/test_keymap.py::test_unbind_action_non_default_just_drops` — old
  claim: `skip_pile` is the worked example of an action with no default
  binding (`unbind_action` should just drop the user override, no explicit
  null) — new claim: same test, same purpose, but `catch_up` (still
  genuinely unbound) is the worked example instead — why the old claim
  pinned the bug: the test's SUBJECT (which action lacks a default) is
  exactly what this task changes for `skip_pile`; swapping to an action that
  is still unbound preserves the test's actual purpose (verify
  `unbind_action`'s no-default branch) without asserting the now-false fact.
- `tests/test_frontier.py::test_skip_pile_is_a_resolvable_unbound_action` —
  old claim: `skip_pile` ships unbound by default, and is only resolvable
  once a user supplies a custom binding — new claim
  (`test_skip_pile_is_a_resolvable_default_bound_action`): `skip_pile` ships
  IN the default keymap and resolves from `resolve_keymap(default_keymap())`
  directly — why the old claim pinned the bug: it asserted the exact
  unbound-by-default fact Decision 5 overturns; the rewrite keeps the same
  underlying guarantee (the action is real and resolvable) but points it at
  the new default-bound reality instead of requiring a synthetic override.

`tests/test_cli_control.py`'s edit is comment-only (no assertion touched) —
listed under Deviations, not here.

## Delta accounting

- Tests added: 2 (`test_skip_pile_default_binding_is_ctrl_cmd_shift_down_on_macos`,
  `test_skip_stays_unbound_by_default`, both in `tests/test_keymap.py`)
- Tests modified (assertion-level, tamper-audited): 3 — see above
- Tests modified (comment-only, not tamper-audited): 2 —
  `tests/test_cli_control.py::test_keymap_listing_is_human`,
  `tests/test_keymap.py::test_catch_up_is_a_valid_unbound_action` (stale
  "like skip_pile" aside → "like learn_mode/query_actions")
- Tests deleted: 0
- Source lines changed: 3 — `src/sonari/platform/macos/hotkeys.py` (+2: one
  binding entry, one comment line), `src/sonari/keymap.py` (1 line:
  `"proposed"` value)
- Docs: `README.md`, generated-island only, via `scripts/gen_docs.py` (1 row
  moved from the unbound table to the bound table)

## Commits (on `fw/e-skip-pile`)

1. `b8ac80d` — `test(keymap): RED — skip_pile default binding not yet wired`
2. `05cf5cf` — `feat(keymap): bind skip_pile to ctrl-cmd-shift-down by default`
3. (this report, committed after this file is written)

## Test runs

Sacrificial HOME: `$TMPDIR/fw-e-home`.

**RED (Step 1), against unchanged source** (`tests/test_keymap.py tests/test_docs_sync.py`):
```
tests/test_keymap.py::test_skip_pile_default_binding_is_ctrl_cmd_shift_down_on_macos FAILED
KeyError: 'skip_pile'
1 failed, 57 passed in 0.28s
```
(`test_skip_stays_unbound_by_default` passed against base too, as expected —
"skip" was never a registered keymap action; the plan's own test anticipates
this — see Deviation 3.)

**After bind + regenerate, before fixing the two forced casualties** (full
`tests/test_keymap.py tests/test_docs_sync.py`):
```
5 failed, 53 passed in 0.28s
```
(the new tests + the two macOS-default tests now GREEN; the three README
island tests red because `README.md` wasn't regenerated yet.)

**GREEN, target files** (`tests/test_keymap.py tests/test_docs_sync.py`):
```
58 passed in 0.24s
```

**Full suite, final:**
```
1818 passed, 1 skipped, 14 xfailed in 52.60s
```
(1816 baseline + 2 net-new tests; 0 xfails flipped by this task — Task E
carries no strict-xfail pins; 0 failed.)

**HOME residue check** (`find "$SAC" -mindepth 1 | wc -l`), run after every
pytest invocation including the red-probe run below: `0` every time.

## Done-gates

1. **Red-probe** —
   `RED_PROBE_CMD="/Users/Nima.Hakimi/Projects/private/sonari/.venv/bin/python -m pytest -x -p no:cacheprovider" HOME="$SAC" ~/.claude/scripts/red-probe.sh build/fix-wave`,
   run from inside this worktree. No sandbox issue — ran to completion:
   ```
   red-probe: passes on base (potentially hollow): tests/test_cli_control.py
   red-probe: fails on base (genuine): tests/test_frontier.py
   red-probe: fails on base (genuine): tests/test_keymap.py
   red-probe: HOLLOW (passes against base — asserts nothing new):
     - tests/test_cli_control.py
   RED-PROBE: checked=3 failed_on_base=2 passed_on_base=1 characterization=0
   ```
   `test_cli_control.py`'s "hollow" flag is correct and expected: my only
   edit there is a comment (see Deviations #1) — the file's actual test
   behavior is unchanged against base, so it cannot and should not fail
   against base. Not rewritten to force a false failure. The two genuine
   files (`test_frontier.py`, `test_keymap.py`) carry every assertion-level
   change and both fail against base as required.
2. **Mutation gate** — not run (relocated to the controller per the dispatch
   instructions; requires an unsandboxed mutmut run under the real HOME).
3. **Suite coherence** — TEST-MAP.md consulted (see above); extend-only, new
   tests landed in the plan-named `tests/test_keymap.py`; no new test file,
   so no TEST-MAP row needed.
4. **Tamper audit** — three assertion-level lines, all above.
5. **Delta accounting** — above (2 added / 3 modified assertion-level + 2
   comment-only / 0 deleted tests vs. 3 source lines across 2 files, plus one
   generated README row-move).

## Concerns for the owner (neither blocks the merge)

1. **Red-probe flagged `tests/test_cli_control.py` as HOLLOW** (passes
   against base). This is a false positive on a comment-only edit: my only
   change to that file is the stale-comment fix in Deviation #1 — the
   assertion itself (`"unbound" in out`) is byte-identical to base
   (verify: `git diff build/fix-wave -- tests/test_cli_control.py`). It
   cannot and should not fail against base since no test behavior changed. Not
   rewritten to force a false failure.
2. **`tests/test_frontier.py` rewrite required judgment beyond the plan's
   text.** The plan's file list for Task E doesn't mention this file; I found
   it broken by the fix (see Deviation #1) and rewrote its assertions myself
   rather than following plan-given test bodies. The old test's
   custom-binding leg (`resolve_keymap({"skip_pile": binding})` with a
   borrowed `where_am_i` chord, proving `skip_pile` was bindable via
   `keymap.json` despite having no default) was dropped as redundant once
   `skip_pile` has a real default of its own — that specific custom-binding
   claim isn't independently re-covered elsewhere, but it was a device for
   proving resolvability with no default, which is now moot; the file's other
   `skip_pile`-behavior tests (`test_skip_pile_advances_frontier_and_announces_count`
   etc.) are untouched and still cover the feature's actual runtime behavior.
