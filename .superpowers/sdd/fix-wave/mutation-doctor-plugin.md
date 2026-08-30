# Mutation gate: doctor-plugin — survivor adjudication

Group: `doctor-plugin` (src/sonari/cli/doctor.py's `_claude_plugin_row` / its
`doctor()` call site, src/sonari/cli/checkmeta.py's `_SPOKEN` entry).
Branch: `fw/mut-doctor-plugin`, based on `4928ddd`.
Worktree: `$TMPDIR/fw-mut-doctor-plugin`.

17 survivors: 16 killed, 1 equivalent (id 57), 0 unkillable.

## Harness-integrity check (done before any test was written)

The venv's editable install (`sonari.egg-link` / `__editable__.sonari-0.5.0.pth`)
resolves `import sonari` to `/Users/Nima.Hakimi/projects/private/sonari`
(the `claude-tts` symlink target), NOT this worktree — a naive
`python -c "import sonari"` prints that other path. That is a red herring,
not a harness defect: `tests/conftest.py` inserts this worktree's own
`src/` at `sys.path[0]` before pytest imports anything, so a pytest run
from inside the worktree imports the worktree's own source regardless of
what the bare interpreter would resolve.

Proved directly with a canary, not just reasoned about: temporarily
changed `checkmeta._SPOKEN["SONARI_DIR writable"]` to `"MUTATED_CANARY"`
in the worktree's `src/`, ran
`tests/test_check_meta.py::test_known_check_has_a_short_spoken_name` under
pytest — it FAILed on the mutated value (`AssertionError: assert
'MUTATED_CANARY' == 'storage'`) — then reverted and it PASSed again. Every
kill below is real: the worktree `src/` is what pytest actually exercises.

## Per-id table

| id | file:line | mutation | outcome | test | evidence |
|----|-----------|----------|---------|------|----------|
| 2 | checkmeta.py:25 | `_SPOKEN["Claude Code plugin"]` value → `"XXClaude Code pluginXX"` | killed | `test_check_meta.py::test_claude_plugin_row_spoken_name_is_the_printed_name_verbatim` | `AssertionError: assert 'XXClaude Code pluginXX' == 'Claude Code plugin'` |
| 46 | doctor.py:215 | FileNotFoundError branch's check name → `"XXClaude Code pluginXX"` | killed | `test_cli_doctor.py::test_claude_plugin_row_missing_settings_name_and_detail_are_exact` | tuple mismatch at index 0: `'XXClaude Code pluginXX'` != `'Claude Code plugin'` |
| 48 | doctor.py:216 | first detail fragment wrapped in `XX...XX` | killed | same test | tuple mismatch at index 2, mangled sentence (still contains `/plugin` — this is exactly why the pre-existing substring-only test missed it) |
| 49 | doctor.py:217 | second detail fragment wrapped in `XX...XX` | killed | same test | tuple mismatch at index 2, `...XXand enable sonariXX` |
| 50 | doctor.py:219 | OSError/ValueError branch's check name → `"XXClaude Code pluginXX"` | killed | `test_cli_doctor.py::test_claude_plugin_row_is_red_when_settings_cannot_be_read` | `AssertionError: assert 'XXClaude Code pluginXX' == 'Claude Code plugin'` |
| 51 | doctor.py:219 | ok flag `False` → `True` (SEMANTIC) | killed | same test | `assert True is False` — an unreadable/erroring settings file would otherwise report the plugin healthy |
| 52 | doctor.py:219 | `"cannot read {0}: {1}"` wrapped in `XX...XX` | killed | same test | `detail.startswith("cannot read {0}: ".format(tmp_path))` is False under the mutant |
| 57 | doctor.py:222 | `k.split("@", 1)` → `k.split("@", 2)` | **equivalent** | — | see proof below |
| 58 | doctor.py:222 | `k.split("@", 1)[0]` → `[1]` (SEMANTIC) | killed | `test_cli_doctor.py::test_claude_plugin_row_matches_prefix_not_suffix_of_the_plugin_key` | `assert True is False` — key `"other@sonari"` (foreign plugin, suffix "sonari") falsely reads as sonari enabled under the mutant |
| 65 | doctor.py:224 | `"enabled ({0})"` wrapped in `XX...XX` | killed | `test_cli_doctor.py::test_claude_plugin_row_enabled_detail_is_exact` | tuple mismatch at index 2: `'XXenabled (sonari@sonari)XX'` != `'enabled (sonari@sonari)'` |
| 67 | doctor.py:225 | disabled-branch check name → `"XXClaude Code pluginXX"` | killed | `test_cli_doctor.py::test_claude_plugin_row_disabled_name_and_detail_are_exact` | tuple mismatch at index 0 |
| 69 | doctor.py:226 | first sentence fragment wrapped in `XX...XX` | killed | same test | tuple mismatch at index 2 |
| 70 | doctor.py:227 | second sentence fragment wrapped in `XX...XX` | killed | same test | tuple mismatch at index 2 |
| 71 | doctor.py:228 | third sentence fragment wrapped in `XX...XX` | killed | same test | tuple mismatch at index 2 |
| 89 | doctor.py:427 | `doctor()`'s except-fallback check name → `"XXClaude Code pluginXX"` | killed | `test_cli_doctor.py::test_claude_plugin_row_exception_is_caught_and_reported` | `KeyError: 'Claude Code plugin'` — dict lookup by the real name fails because the row is now keyed under the mangled name |
| 90 | doctor.py:427 | except-fallback ok flag `False` → `True` (SEMANTIC) | killed | same test | `assert (True, 'error: boom') == (False, 'error: boom')` — a raised exception from `_claude_plugin_row` would otherwise report healthy |
| 91 | doctor.py:427 | `f"error: {exc}"` wrapped in `XX...XX` | killed | same test | `assert (False, 'XXerror: boomXX') == (False, 'error: boom')` |

## id 57 — equivalent mutant, proof

`k.split("@", 1)[0]` vs `k.split("@", 2)[0]`: `str.split(sep, maxsplit)[0]`
is the substring of `k` before the *first* occurrence of `sep` for every
`maxsplit >= 1` (or the whole string if `sep` is absent) — `maxsplit` only
governs how the *remainder after that first split* gets subdivided; it
cannot change what ends up in element `[0]`. So `[0]` is identical for
`maxsplit=1` and `maxsplit=2` on every possible input, and no test —
however constructed — can observe a difference. Verified empirically
(not just argued) across the input space that matters here:

```
'sonari@sonari' -> split(1)[0]='sonari' split(2)[0]='sonari'  (equal)
'sonari'        -> 'sonari'            'sonari'                (equal, no '@')
'sonari@a@b'    -> 'sonari'            'sonari'                (equal, two '@')
'@sonari'       -> ''                  ''                      (equal, leading '@')
'other@sonari'  -> 'other'             'other'                 (equal)
''              -> ''                  ''                      (equal, empty)
```

This is a true equivalent mutant, not a "just cosmetic" dodge: the two
programs compute the identical function on every input.

## Note on id 58's real-code behavior (not a concern — recorded for completeness)

Under the id-58 *mutant* (`k.split("@", 1)[1]`), a key with no `@` at all
(e.g. `{"sonari": True}`) would raise `IndexError` inside doctor() — but
that's the mutant's behavior, not HEAD's. The shipped code
(`k.split("@", 1)[0]`) is safe for `@`-less keys: `split` with no
separator present returns a one-element list, so `[0]` is always the
whole string and the `== "sonari"` comparison just evaluates to `False`
harmlessly. No bug in the source; nothing to flag as a concern.

## Commits

- `eda3259` — `test(mut-doctor-plugin): kill survivors 2 46 48 49 50 51 52 58`
  (`tests/test_check_meta.py`, `tests/test_cli_doctor.py`)
- `ce0140b` — `test(mut-doctor-plugin): kill survivors 65 67 69 70 71 89 90 91`
  (`tests/test_cli_doctor.py`)

7 new test functions total (1 in `test_check_meta.py`, 6 in
`test_cli_doctor.py`), covering all 16 killable ids; each was verified with
the full teeth triple (base PASS → hand-applied mutant FAIL, with the
assertion text recorded above → `git checkout -- src` → `git status
--porcelain -- src` empty → re-run PASS) before being folded into a
commit. `src_changed` is false throughout: no source file was ever
committed in a mutated state, and no bug was found in the shipped source.

## Suite / environment

- Baseline at `4928ddd` (sacrificial HOME, `PYTHONDONTWRITEBYTECODE=1`):
  1 failed (the documented flake,
  `test_concurrency_guards.py::test_stress_no_lost_duplicated_or_resurrected_item`),
  1865 passed, 1 skipped, 5 xfailed.
- Final full run on `fw/mut-doctor-plugin` (same HOME/flags): **1873
  passed, 1 skipped, 5 xfailed, 0 failed** — the flake passed on this run
  (no solo rerun needed) and 1865 + 1 + 7 new = 1873, exactly accounting
  for the 7 added tests.
- `find "$SAC" -mindepth 1 | wc -l` → 0 (sacrificial HOME left clean).
- `git status --porcelain -- src` empty at every checkpoint and at the
  end (no mutant ever survived into a commit).
- No `__pycache__` under the worktree.

## Tamper audit

None. Every new assertion lives in a new test function; no pre-existing
assertion (including the intentionally-weak `"sonari@sonari" in detail`,
`"/plugin" in detail`, and `[1] is False`-only checks) was edited.

## Concerns

None. No mutant revealed a defect in the shipped source; ids 51, 90, and
58 confirmed real bug classes that the *existing* source correctly guards
against (an unreadable/erroring settings file does NOT report healthy;
a foreign plugin whose marketplace suffix is "sonari" does NOT read as
sonari being enabled) — these are now pinned by tests, not fixed, since
they were never broken.
