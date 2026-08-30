# Task E review — Bind skip_pile by default

**Reviewer:** independent (fresh eyes, no authorship of this branch)
**Worktree:** `/Users/Nima.Hakimi/Projects/private/sonari-fw-e`, branch `fw/e-skip-pile` @ `878da82`
**Base:** `build/fix-wave` @ `1edac62`

## Verdict: PASS (mergeable)

## 1. Source diff vs. plan

`git diff --stat build/fix-wave...fw/e-skip-pile` (unfiltered — checked for drive-bys):

```
 .superpowers/sdd/fix-wave/task-E-report.md | 223 +++++++++++++++++++++++++++++
 README.md                                  |   2 +-
 src/sonari/keymap.py                       |   2 +-
 src/sonari/platform/macos/hotkeys.py       |   2 +
 tests/test_cli_control.py                  |   2 +-
 tests/test_frontier.py                     |  10 +-
 tests/test_keymap.py                       |  27 +++-
 7 files changed, 255 insertions(+), 13 deletions(-)
```

Only the report doc (new, additive) sits outside the plan's Task E file list; no drive-by edits anywhere else.

Source changes (3 lines, matches the implementer's `source_lines_changed: 3` claim exactly):
- `src/sonari/keymap.py`: `skip_pile["proposed"]` changed from `{"key": "down", "mods": [...]}` to `None`. Doc/teach/label untouched, as the plan specified.
- `src/sonari/platform/macos/hotkeys.py`: `extra_default_bindings()` gained `"skip_pile": {"key": "down", "mods": base + ["shift"]}`, plus the docstring comment line the plan specified verbatim (`#  - pile-skip = ⌃⌘⇧↓ (Decision 5, 2026-08-30: drain the pile, stay quiet)`).
- `README.md`: the generated island moved `skip_pile`'s row from the unbound table to the bound table, with the exact "Ctrl+Cmd+Shift+↓" combo. Verified by re-running `scripts/gen_docs.py` myself against the worktree — it reported "README.md already current" (zero diff), confirming the checked-in README is genuinely regenerated output, not hand-edited.

Both land exactly where the plan's Task E Step 2 says (`hotkeys.py:115-126`, `keymap.py:191-199`). No touches to `src/sonari/daemon/features/playback.py` (`on_skip_pile` itself, which is pre-existing SP4 machinery) — correctly out of scope.

**Lock discipline / concurrency:** N/A for this task — it's a static keymap-table edit with no shared mutable state, no daemon loop, no lock. Task A's control-cue/lock invariants are untouched (Task E never touches `host.py`, `queue.py`, or any speak-loop code).

**Mechanism check — the resolved hotkeyd JSON (grepped for the pattern the dispatch flagged, ran a probe instead of trusting the assertion):**

I decoded the *actual* `resolve_keymap(default_keymap())` output and dispatched the real wire message through `daemon.handle_message()` exactly as hotkeyd would fire it (script below, run under a sacrificial HOME with the worktree's `src/` on `PYTHONPATH`):

```
skip_pile resolved: {'action': 'skip_pile', 'keyCode': 125, 'modifiers': 4864, 'message': '{"type": "skip_pile"}'}
nav_next_response resolved: {'action': 'nav_next_response', 'keyCode': 125, 'modifiers': 4352, ...}
chooser_step_prev resolved: {'action': 'chooser_step_prev', 'keyCode': 48, 'modifiers': 4864, ...}
19 resolved hotkeys, 19 unique (keyCode, modifiers) pairs — no collision.
skip_pile via the real resolved wire message: OK -- frontier advanced ("Skipping 3 items in s0." queued)
action_for_message round-trip: skip_pile / nav_next_response — distinct, correct
```

Confirms: same physical key (`down`, keyCode 125) as `nav_next_response` per the plan's "mirrors chooser_step_prev = base chord + Shift; distinct Carbon hotkey from nav_next_response" design, but a genuinely distinct Carbon hotkey (`modifiers` 4864 vs. 4352 — the extra Shift bit), matching `chooser_step_prev`'s chord family. `write_resolved()` end-to-end writes the correct entry to a sacrificial `HOTKEYD_RESOLVED_PATH` (never touched real `~/.sonari`). `on_skip_pile`'s pre-existing dispatch logic (target derived from `sessions.workspace()`/`speaker()`, not a message field) is unaffected and correctly exercised by the new default binding — Task E's change is purely "does a chord exist that produces this message," and it does.

**One environment note for later reviewers:** the plan's Global Constraints say "the editable install points at the main checkout" — false in this environment. The venv's editable install actually resolves `sonari` to `/Users/Nima.Hakimi/Projects/private/claude-tts/src/sonari` (a stale/unrelated checkout that lacks `skip_pile` entirely — 18 actions, not 19). A bare `python -c "import sonari"` or ad hoc script without `tests/conftest.py`'s `sys.path` insert (or an explicit `PYTHONPATH=<worktree>/src`) silently imports the wrong code. `pytest` and `scripts/gen_docs.py` both resolve correctly because `conftest.py`/`gen_docs.py` handle the path themselves — only a raw interpreter invocation is at risk. Not a defect in this task; flagging so the next reviewer doesn't lose time to it.

## 2. Test-tamper audit

`git diff build/fix-wave...fw/e-skip-pile -- 'tests/*'` shows 3 files, 5 edits to pre-existing tests:

| Test | Edit | Substantive? |
|---|---|---|
| `test_keymap.py::test_default_keymap_macos_uses_ctrl_cmd` | added `"skip_pile"` to the expected default-action-name set + an exact-binding assertion | Yes |
| `test_keymap.py::test_unbind_action_non_default_just_drops` | swapped the worked example from `skip_pile` to `catch_up` (still genuinely unbound) | Yes |
| `test_keymap.py::test_catch_up_is_a_valid_unbound_action` | comment only: "like skip_pile" → "like learn_mode/query_actions" | No |
| `test_frontier.py::test_skip_pile_is_a_resolvable_unbound_action` → renamed `..._default_bound_action` | dropped the "ships unbound + bindable via a synthetic custom binding" assertions, replaced with "ships bound by default + resolves" | Yes |
| `test_cli_control.py::test_keymap_listing_is_human` | comment only: removed `skip_pile` from the "unbound" example list in a trailing comment | No |

**Tamper-audit rerun** (source-only diff): built a detached worktree at `fw/e-skip-pile`, overlaid `build/fix-wave`'s `tests/` on top of the new source, ran the 3 affected files:

```
3 failed, 101 passed in 0.39s
FAILED tests/test_frontier.py::test_skip_pile_is_a_resolvable_unbound_action
  AssertionError: assert 'skip_pile' not in {...}   # skip_pile IS now in default_keymap()
FAILED tests/test_keymap.py::test_default_keymap_macos_uses_ctrl_cmd
  AssertionError: Extra items in the left set: 'skip_pile'
FAILED tests/test_keymap.py::test_unbind_action_non_default_just_drops
  AssertionError: assert 'skip_pile' not in {'skip_pile': {'key': None, 'mods': []}}
```

Exactly the 3 substantively-edited old tests fail against the new source (the old claims genuinely pin the pre-change behavior and genuinely bite), and nothing else regresses (101 pass). This is the tamper audit passing, not a red flag — it's proof the edits track a real behavior change rather than papering over one. Scratch worktree removed (`git worktree remove --force`) and confirmed gone via `git worktree list`.

The 2 comment-only edits carry no assertion change (verified: `test_cli_control.py`'s assertion `assert "unbound" in out` is byte-identical to base; `test_catch_up_is_a_valid_unbound_action`'s assertions are untouched, only the comment prose changed) — consistent with the implementer's tamper_audit disclosure.

**Verdict on the two disclosed concerns:**
- **`test_cli_control.py` HOLLOW flag from the implementer's red-probe**: confirmed false positive. The edit is comment-only; the assertion is unchanged from base; a comment-only diff necessarily "passes on base" because base's code and assertion are identical. Not a real hollow test.
- **`test_frontier.py` rewrite outside Task E's plan-named file**: `test_frontier.py` is TEST-MAP.md tier D with no task-tag owner (confirmed by reading `TEST-MAP.md:68`), so no other task's implementer would have touched it. The dropped leg (proving `resolve_keymap` can bind `skip_pile` via a synthetic custom binding, borrowing `where_am_i`'s chord) tested generic `resolve_keymap` behavior that doesn't branch on whether an action has a default — and that generic capability is still covered elsewhere (`test_keymap.py:63,70` resolve custom bindings for `stop_session`/`faster`). The file's other 8 `skip_pile`-behavior tests (`test_skip_pile_advances_frontier_and_announces_count`, `..._nothing_to_skip_does_not_nag`, `..._falls_through_to_flowing_speaker...`, etc.) are untouched and still fully cover the feature's runtime logic. This is a justified rewrite, not a coverage loss.

## 3. Full suite

```
1818 passed, 1 skipped, 14 xfailed in 52.78s
```

Matches the plan's formula exactly: 1816 (base) + 2 (added: `test_skip_pile_default_binding_is_ctrl_cmd_shift_down_on_macos`, `test_skip_stays_unbound_by_default`) = 1818. 0 failed. `find "$SAC" -mindepth 1 | wc -l` → `0` (no HOME residue). No xfail flips in this task (14 unchanged), consistent with Task E touching no bug pins.

Guard tests `test_no_two_default_actions_share_a_key` and `test_full_default_keymap_resolves_without_duplicate_hotkeys` (both untouched by this branch) pass, confirming no Carbon-hotkey collision was introduced — independently reconfirmed by my own probe's 19-unique-pairs check above.

## 4. Probe beyond the tests (hotkeyd resolved JSON, end-to-end)

Covered in §1 above — decoded the real `resolve_keymap()` output, dispatched the real wire message (`{"type": "skip_pile"}`) through `daemon.handle_message()` via `make_daemon()`, confirmed frontier-advance + "Skipping N items" cue, confirmed the shared-keyCode/distinct-modifiers Carbon contract holds, confirmed `action_for_message` round-trips correctly for both `skip_pile` and `nav_next_response` despite sharing a keyCode. Also confirmed `write_resolved()` writes the correct 19+witness-entry array to a sacrificial `HOTKEYD_RESOLVED_PATH`, never touching real `~/.sonari`.

## Notes (non-blocking)

1. Branch history includes a standalone RED checkpoint commit (`b8ac80d`) separate from the GREEN/fix commit (`05cf5cf`), where the plan modeled one combined commit. Purely a commit-granularity choice, no functional difference — a bisect nit at most; the controller can squash on merge if it cares.
2. `test_skip_stays_unbound_by_default` (`assert "skip" not in keymap.default_keymap()`) is trivially/permanently true — `"skip"` (the per-item skip, `MsgType.SKIP`) has never been a `keymap.ACTIONS` entry, only a CLI subcommand. This is plan-specified verbatim (Step 1's exact test body), not an implementer invention, so it's fine as landed — flagging only so nobody mistakes it for dead/pointless coverage later.
3. Two of the five pre-existing test edits (in `test_frontier.py` and `test_cli_control.py`) sit outside Task E's plan-named `tests/test_keymap.py` file. Disclosed by the implementer as forced casualties of the default-binding change, verified above as legitimate and complete.

## Global-constraint compliance

- Sacrificial HOME used for every run; `$SAC` residue = 0 after the full-suite run.
- No `~/.sonari`, `~/.claude`, or live daemon touched at any point in this review.
- No edits, no commits made in the worktree during this review (`git status --short` clean throughout).
- Scratch git worktree (`git worktree add --detach ... fw/e-skip-pile` for the tamper-audit rerun) removed with `git worktree remove --force` and confirmed absent from `git worktree list`.
