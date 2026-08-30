# Task D report — One voice for everything (spearcons)

**Worktree:** `/Users/Nima.Hakimi/Projects/private/sonari-fw-d`, branch `fw/d-one-voice`, based on `build/fix-wave` @ `1edac62`.

**Status: DONE**

## Summary

The chooser-release "random low-quality voice" was the `{folder}.` landing
cue's spearcon: `bootstrap.py` built `SpearconCache` from `cfg["spearcon_voice"]`
(default `"Samantha"` @ 525 wpm), independent of `cfg["voice"]` (his main voice,
`"Voice 1"`). Fixed per the owner's 2026-08-30 ruling — one voice for
everything:

- `SpearconCache` now takes `voice=None` by default and exposes `set_voice()`,
  which re-keys the cache and computes `renderable`. A Kokoro main voice
  cannot be rendered by `say`, so the cache goes unrenderable: `get()` always
  misses without spawning, `generate()`/`pregenerate()` are no-ops — every
  folder cue then falls back to plain speech through the main (Kokoro) voice.
  Still one voice.
- `bootstrap.py` builds the cache from `cfg.get("voice")`, not
  `cfg.get("spearcon_voice", "Samantha")`.
- `config.py` retires the `"spearcon_voice"` DEFAULTS key (`spearcon_rate`,
  the time-compression, stays).
- `on_set_voice` (`control.py`) re-points the spearcon cache via `set_voice()`
  on every `SET_VOICE`, so a runtime voice change needs no daemon restart.

The SP5 catch-up summary "island voice" (`summary_voice`) is a separately
ear-ratified design and was **not** touched — flagged below for the owner,
per the plan's own note.

## Deviations from the plan text

1. **TEST-MAP.md path in the dispatch prompt is stale.** The dispatch said
   `scratchpad/e3-review/test-audit/TEST-MAP.md` (both in `sonari-fixwave` and
   in this worktree) — that path does not exist in either checkout. The real
   file is at the worktree root, `TEST-MAP.md`. I consulted that one (§ line 57
   groups `test_daemon_spearcon.py` under cluster D; § line 125 groups
   `test_spearcon.py` under cluster D `spearcon.py`). Confirms extend-only,
   matching the plan's file list.
2. **Report delivery path vs. "commit it on your branch" conflict.** The
   dispatched report path, `/Users/Nima.Hakimi/Projects/private/sonari-fixwave/.superpowers/sdd/fix-wave/task-D-report.md`,
   lives in `sonari-fixwave`, which is itself a git repo but checked out on
   `build/fix-wave` (the controller's own checkout) — not my branch, and not a
   checkout I'm scoped to touch ("do not touch any other checkout"). My branch,
   `fw/d-one-voice`, exists only in this worktree. I resolved the conflict by
   doing both: writing this file at the exact dispatched path (uncommitted —
   that repo is not mine to commit into) for the controller's immediate
   read, **and** committing an identical copy inside this worktree at
   `.superpowers/sdd/fix-wave/task-D-report.md` on `fw/d-one-voice` (satisfying
   "commit it on your branch" literally). No other file in `sonari-fixwave`
   was touched.
3. **Pre-flight blast-radius check** (not an explicit plan step, done before
   writing tests per the advisor's steer): `grep -rn "spearcon_voice" src/
   tests/` before touching anything, to rule out a third reader outside
   Task D's file list (e.g. a Task C doctor row, a CLI command). Result: only
   `config.py`, `bootstrap.py`, `test_config.py` referenced the key — exactly
   the plan's file list, nothing in another task's scope.
4. Everything else — signatures, gating order, docstrings, the exact test
   bodies — follows the plan verbatim; no other adaptation was needed.

## TEST-MAP / extend-or-new

Consulted `TEST-MAP.md` (worktree root) before writing any test, per the
global constraint. Decision: **extend**, not new. All test edits landed in
existing files already in the D cluster's file list per the map
(`test_spearcon.py`, `test_config.py`, `test_daemon_spearcon.py`) plus one
file outside that explicit list, `test_daemon_main.py` — chosen because it is
the topical home of the existing `bootstrap.main()`-building test
(`test_main_builds_components_and_runs`) that the plan's own Step 1 points at
("find the existing bootstrap test file"); it is already a TEST-MAP-listed
file (not a new one), just not named in Task D's three-file test list. No new
test FILE was created, so no TEST-MAP.md row is required.

## Tamper audit

Both edits are pre-planned in the plan text itself (Global Constraints /
"the two pre-planned ones"):

- `tests/test_config.py::test_defaults_has_documented_top_level_keys` — old
  claim: `DEFAULTS.keys()` includes `"spearcon_voice"` — new claim: that key
  is no longer expected — why the old claim pinned the bug: the persisted
  key existing at all is what let `bootstrap.py` read a voice independent of
  `cfg["voice"]`; removing it from the expected set is what forces the read
  site to stop existing.
- `tests/test_config.py::test_spearcon_defaults` — old claim:
  `DEFAULTS["spearcon_voice"] == "Samantha"` — new claim:
  `"spearcon_voice" not in DEFAULTS` (and `spearcon_rate` unchanged at 525) —
  why the old claim pinned the bug: it asserted the exact stale default
  (`"Samantha"`) that diverged from the main voice; retiring the key is the
  fix, so the assertion had to invert from "equals the wrong voice" to
  "does not exist."

No other pre-existing assertion was touched. All five new test functions
(`test_default_voice_is_none_and_omits_the_voice_flag`,
`test_set_voice_rekeys_and_switches_the_render_voice`,
`test_a_kokoro_voice_makes_the_cache_unrenderable_and_silent`,
`test_set_voice_repoints_the_spearcon_cache`,
`test_main_builds_the_spearcon_cache_with_the_main_voice`) are net-new
functions in existing files; the `FakeSpearconCache.set_voice` recorder added
to `tests/daemon_helpers.py` is a new method on an existing fixture, not a
new assertion on old behavior.

## Delta accounting

- Tests added: 5 (new test functions, listed above)
- Tests modified: 2 (the two tamper-audit lines above)
- Tests deleted: 0
- Fixture additions: `FakeSpearconCache.set_voice()` recorder + `self.voices`
  list in `tests/daemon_helpers.py` (12 lines)
- Source lines changed: 65 (49 insertions, 16 deletions) across 4 files —
  `src/sonari/spearcon.py` (58 lines: `__init__`/`set_voice` restructure,
  `_key`, `get`/`generate`/`pregenerate` gating, module docstring),
  `src/sonari/daemon/bootstrap.py` (1 line), `src/sonari/config.py` (1 line
  removed + 2-line comment), `src/sonari/daemon/features/control.py`
  (2 lines added)

## Commits (on `fw/d-one-voice`)

1. `67951e8` — `test(voice): RED — spearcon cache follows config voice, not spearcon_voice`
2. `0f532dd` — `fix(voice): render spearcons in the configured main voice`
3. (this report, committed after this file is written)

## Test runs

Sacrificial HOME: `$TMPDIR/fw-d-home`.

**RED (Step 1), against unchanged source:**
```
tests/test_config.py::test_defaults_has_documented_top_level_keys FAILED
tests/test_config.py::test_spearcon_defaults FAILED
tests/test_spearcon.py::test_default_voice_is_none_and_omits_the_voice_flag FAILED
tests/test_spearcon.py::test_set_voice_rekeys_and_switches_the_render_voice FAILED
tests/test_spearcon.py::test_a_kokoro_voice_makes_the_cache_unrenderable_and_silent FAILED
tests/test_daemon_spearcon.py::test_set_voice_repoints_the_spearcon_cache FAILED
tests/test_daemon_main.py::test_main_builds_the_spearcon_cache_with_the_main_voice FAILED
7 failed, 42 passed in 0.69s
```

**GREEN (Step 4), the four target files:**
```
49 passed in 0.60s
```

**Full suite, final** (run 4 times after the final commit for confidence; see
the flake note under Concerns for the one exception):
```
1821 passed, 1 skipped, 14 xfailed in 54.21s
```
(1816 baseline + 5 net-new tests; 0 xfails flipped by this task — Task D
carries no strict-xfail pins; 0 failed. 3 of 4 runs exactly this line; the 4th
had one unrelated flake outside this task's files, see Concerns.)

**HOME residue check** (`find "$SAC" -mindepth 1 | wc -l`), run after every
pytest invocation including the red-probe run below: `0` every time.

## Done-gates

1. **Red-probe** — `RED_PROBE_CMD="/Users/Nima.Hakimi/Projects/private/sonari/.venv/bin/python -m pytest -x -p no:cacheprovider" HOME="$SAC" ~/.claude/scripts/red-probe.sh build/fix-wave`, run from inside this worktree. No sandbox issue — ran to completion:
   ```
   red-probe: helper (not a collectible test), copied but not probed: tests/daemon_helpers.py
   red-probe: fails on base (genuine): tests/test_config.py
   red-probe: fails on base (genuine): tests/test_daemon_main.py
   red-probe: fails on base (genuine): tests/test_daemon_spearcon.py
   red-probe: fails on base (genuine): tests/test_spearcon.py
   RED-PROBE: checked=4 failed_on_base=4 passed_on_base=0 characterization=0
   ```
   All four changed test files fail against `build/fix-wave`; `tests/daemon_helpers.py` is correctly identified as a non-collectible helper, not a test file, and skipped from the probe itself (its new `set_voice` recorder is exercised indirectly by `test_daemon_spearcon.py`, which IS in the failed set).
2. **Mutation gate** — not run (relocated to the controller per the dispatch instructions; requires an unsandboxed mutmut run under the real HOME).
3. **Suite coherence** — TEST-MAP.md consulted (see above); extend-only, all edits landed in existing D-cluster files; no new test file, so no TEST-MAP row needed.
4. **Tamper audit** — two lines, both above, both pre-planned in the plan text.
5. **Delta accounting** — above (5 added / 2 modified / 0 deleted tests vs. 65 source lines across 4 files).

## Concerns for the owner (not blocking, per plan's own flags)

- `summary_voice` (SP5 catch-up summary "island voice") is a separately
  ear-ratified design and was intentionally **not** touched by this task —
  the plan explicitly excludes it.
- His persisted `~/.sonari/config.json` (real install, not touched by this
  worktree) still carries `"spearcon_voice": "Samantha"` on disk. That is now
  simply an unread, inert key — no migration/cleanup of the stale on-disk
  value was attempted (none was asked for, and reading it would reintroduce
  the bug). It will not surface anywhere in doctor or CLI since nothing reads
  it any more.
- **Unrelated pre-existing flake observed, not caused by this task.** One of
  four full-suite runs after the final commit produced
  `1 failed, 1820 passed` — the failure was
  `tests/test_daemon_decisions.py::test_jump_decision_crossed_with_folder_enqueues_folder_cue`,
  a file this task never touches (`daemon/features/decisions.py`/`focus.py`
  territory, not `spearcon.py`/`bootstrap.py`/`config.py`/`control.py`). It
  passed standalone and in two subsequent full-suite reruns (each exactly
  `1821 passed, 1 skipped, 14 xfailed, 0 failed`), with `0` HOME residue every
  time. Logged for the controller's whole-branch review; not something Task D
  owns or should fix under its scope fence.
