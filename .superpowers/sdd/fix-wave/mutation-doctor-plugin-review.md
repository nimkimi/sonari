# Mutation-survivor review — group "doctor-plugin"

Independent reviewer. Worktree `$TMPDIR/fw-mut-doctor-plugin`, base `4928ddd`, branch
`fw/mut-doctor-plugin` (tip `ce0140b`). Read + run only — no edits, no commits; every
mutant applied below was hand-reverted (`git checkout -- src`) before the next step,
and the worktree finishes this review byte-identical to `ce0140b`.

## VERDICT: **PASS**

8 of the report's 16 "killed" ids independently resampled per spec (5-item
teeth-triple + 3-item hollow scan), all reproducing the implementer's exact claimed
assertion text. The one "equivalent" claim independently re-derived and agreed, with
its own empirical probe of boundary cases. Diff is tests-only and purely additive (0
deleted lines) — no tamper surface exists. Full suite reproduces the reported line
exactly. One environmental gotcha hit twice during review (self-inflicted, not a
branch defect — §3) and one Note-grade TEST-MAP staleness (§5), not blocking.

---

## 1. Diff scope

```
git diff 4928ddd...fw/mut-doctor-plugin --stat
 tests/test_check_meta.py | 10 ++++++++
 tests/test_cli_doctor.py | 65 ++++++++++++++++++++++++++++++++++++++++++++++++
 2 files changed, 75 insertions(+)
```

Tests-only, two files, no new file added — no TEST-MAP row is owed under the brief's
rule ("plus a TEST-MAP row if a file was added"). See §5 for pre-existing counts this
branch made stale without being asked to touch them.

Read the full diff (`git diff 4928ddd...fw/mut-doctor-plugin -- tests/`): every
changed line is a `+`; no pre-existing line was touched. The 7 new tests
(`test_claude_plugin_row_spoken_name_is_the_printed_name_verbatim` in
`test_check_meta.py`; `test_claude_plugin_row_enabled_detail_is_exact`,
`test_claude_plugin_row_disabled_name_and_detail_are_exact`,
`test_claude_plugin_row_matches_prefix_not_suffix_of_the_plugin_key`,
`test_claude_plugin_row_missing_settings_name_and_detail_are_exact`,
`test_claude_plugin_row_is_red_when_settings_cannot_be_read`,
`test_claude_plugin_row_exception_is_caught_and_reported` in `test_cli_doctor.py`)
match the implementer's `per_id.test` fields exactly.

## 2. Teeth triple (5 ids, spread across the range)

Patch directory confirmed: all 17 patches for this group's ids (2, 46, 48–52, 57, 58,
65, 67, 69–71, 89–91) exist under
`.../fw-mutation/hunks/patches/`, and each patch's content matches the
implementer's per-id mutation description exactly (read all 17 before applying any).

Patches use bare `--- src/...` / `+++ src/...` headers (no `a/`/`b/` prefix), so
`git apply` needs **`-p0`**, not the `-p1` default — my first attempt (id 2, `-p1`)
silently failed with "No such file or directory" and the test then reported PASS,
which would have read as a false-negative hollow hit had the apply not errored
loudly first. Every run below uses `-p0` and confirms `git diff --stat` shows the
mutation actually landed before running the pin.

Base PASS confirmed first for every named test on unmodified `ce0140b`. Each id:
mutant applied → named test **FAILED** with the implementer's claimed assertion →
`git checkout -- src` → **PASSED** again.

| id | mutation | named test | mutant result | revert |
|---|---|---|---|---|
| 2 | `_SPOKEN["Claude Code plugin"]` value → `"XXClaude Code pluginXX"` | `test_check_meta.py::test_claude_plugin_row_spoken_name_is_the_printed_name_verbatim` | FAILED — `AssertionError: assert 'XXClaude Code pluginXX' == 'Claude Code plugin'` | PASSED |
| 50 | FileNotFoundError branch's OSError/ValueError sibling — check name → `"XXClaude Code pluginXX"` | `test_cli_doctor.py::test_claude_plugin_row_is_red_when_settings_cannot_be_read` | FAILED — `AssertionError: assert 'XXClaude Code pluginXX' == 'Claude Code plugin'` | PASSED |
| 58 | `k.split("@", 1)[0]` → `[1]` (prefix→suffix gate flip) | `test_cli_doctor.py::test_claude_plugin_row_matches_prefix_not_suffix_of_the_plugin_key` | FAILED — `assert True is False` | PASSED |
| 65 | `"enabled ({0})"` wrapped in `XX...XX` | `test_cli_doctor.py::test_claude_plugin_row_enabled_detail_is_exact` | FAILED — tuple mismatch at index 2, `'XXenabled (sonari@sonari)XX'` vs `'enabled (sonari@sonari)'` | PASSED |
| 90 | `doctor()`'s except-fallback `ok` flag `False` → `True` | `test_cli_doctor.py::test_claude_plugin_row_exception_is_caught_and_reported` | FAILED — `assert (True, 'error: boom') == (False, 'error: boom')` | PASSED |

All five match the implementer's per-id claim exactly, including the assertion text.

## 3. Hollow scan (3 further "killed" ids)

| id | mutation | pin | result |
|---|---|---|---|
| 46 | FileNotFoundError branch check name → `"XXClaude Code pluginXX"` | `test_claude_plugin_row_missing_settings_name_and_detail_are_exact` | FAILED under the mutant — tuple mismatch at index 0 (not hollow) |
| 71 | third sentence fragment wrapped in `XX...XX` (disabled branch) | `test_claude_plugin_row_disabled_name_and_detail_are_exact` | FAILED under the mutant — tuple mismatch at index 2 (not hollow) |
| 89 | `doctor()`'s except-fallback check name → `"XXClaude Code pluginXX"` | `test_claude_plugin_row_exception_is_caught_and_reported` | FAILED under the mutant — `KeyError: 'Claude Code plugin'` (row now keyed under the mangled name; not hollow) |

Together with §2 this resamples **8 of the report's 16 "killed" ids** — exactly the
task's required 5+3, not the full set (unlike the sibling spearcon review, which had
only 8 killed ids total and so happened to cover 8/8; this group has 16, and this
review samples half). One completeness fact the sample does support: across the 8
ids resampled, all **7** of the branch's added tests were each driven red by at least
one mutant (test_claude_plugin_row_exception_is_caught_and_reported alone by both 89
and 90) — no added test sat unexercised in this review.

### A methodology note worth recording — two false-signal shapes, both self-inflicted

**False non-apply (id 2, first attempt).** Using `git apply` with its default `-p1`
against these prefix-less patches failed to locate the file and errored loudly
("No such file or directory") rather than applying — but had that error been missed,
the subsequent unmutated test run would have "passed" and read as a hollow-scan hit
against the implementer for a mutation that was never actually applied. Fixed by
using `-p0` throughout (confirmed in §2 above) and by checking `git diff --stat`
non-empty after every apply, before running the pin.

**Stale-.pyc false survive (id 58, first chained run).** Running the teeth-triple
for several ids back-to-back without clearing `__pycache__/` between phases produced
a **false SURVIVE** on id 58: `git checkout -- src` restored the source text (clean
`git status --porcelain`), but the compiled `.pyc` CPython had just written for the
mutant version shared the same whole-second mtime as the reverted file, so Python's
default mtime-based bytecode cache reused the *mutant's* compiled code for one phase
and the *original's* for another, scrambling the observed sequence — the chained run
showed id 58's mutant test **PASSING**, which would have been reported as a Critical
hollow-scan hit against the implementer. Re-running the same id in isolation (still
without cache-clearing) reproduced the correct FAILED result, confirming the first
result was an artifact, not a real hollow test. All runs from that point on inserted
`find . -name __pycache__ -exec rm -rf {} +` before every base/mutant/revert phase;
id 58's triple in §2 above is the clean re-run and it fails correctly.

This is independent, second-lane confirmation of the owner's own
`mutation-harness-false-verdicts.md` memory finding — recorded here as methodology,
not as a defect in this branch. Nothing in the branch's own reported suite run was
at risk: a normal `pytest -q` full-suite invocation (§6) compiles at a scale where
this particular mtime collision does not occur, and I reproduced the branch's exact
reported line with a fresh `__pycache__` regardless.

## 4. Equivalence re-derivation (1 claim)

**57** — `k.split("@", 1)[0]` → `k.split("@", 2)[0]` (maxsplit 1→2, index unchanged).
Agree, independently confirmed empirically:

```python
for s in ["", "sonari", "sonari@sonari", "sonari@sonari@extra", "@sonari",
          "other@sonari", "@", "sonari@", "a@b@c@d"]:
    for maxsplit in [1, 2, 3, 5]:
        assert s.split("@", maxsplit)[0] == s.split("@", 1)[0]   # holds for every case
```

`str.split(sep, maxsplit)[0]` is the substring before the *first* occurrence of
`sep`, for any `maxsplit >= 1` — this is documented Python semantics (`maxsplit`
only bounds how many splits happen, all to the right of index 0), not a CPython
implementation quirk, so it holds for any conformant interpreter. I specifically
probed the boundary cases the implementer's one-line reasoning didn't spell out
(leading `@`, no `@` at all, empty string, more than 2 `@`s) and every one agrees at
`[0]`. No test, however constructed, can distinguish maxsplit=1 from maxsplit=2 at
index `[0]`. Genuinely equivalent, and — as the group's briefing requires checking —
it doesn't touch an audible string or a safety flag: it reshapes how the
`enabledPlugins` dict *key* is tokenized before the prefix comparison, never
something Sonari's user hears.

## 5. Tamper audit

```
git diff 4928ddd...fw/mut-doctor-plugin -- 'tests/*'
```
75 insertions, **0 deletions** (confirmed both via `--stat` in §1 and by reading the
full diff — every changed line is a `+`, appended after each file's pre-existing
content). No pre-existing assertion, docstring, or test body was touched. Nothing to
audit for weakening.

**Note (not blocking):** `TEST-MAP.md:99`'s row (`test_cli_doctor.py` +9 sibling
doctor test files) lists count **80**; actual current count
(`grep -c '^def test_' tests/<file>.py` summed across the 10 files) is **86** —
stale by exactly the **6** tests this branch added to `test_cli_doctor.py`.
`TEST-MAP.md:188`'s row (`test_manifests.py`, `test_check_meta.py`,
`test_verdict.py`) lists count **18**; actual is **19** — stale by exactly the **1**
test this branch added to `test_check_meta.py`. Combined, both rows are stale by
precisely this branch's 7 added tests. The task brief's TEST-MAP rule ("a row if a
file was added") wasn't triggered here since no file was added, so this isn't a
violation of this review's checklist — flagging only because the codebase visibly
tracks count freshness elsewhere on this branch's ancestry (a recent commit is
titled `docs(test-map): correct four counts this branch never touched`), matching
the same pattern already flagged (and left non-blocking) in the sibling
`mutation-spearcon-review.md`.

## 6. Full suite

```
SAC="$TMPDIR/rv-mut-doctor-plugin"; mkdir -p "$SAC"
find . -name __pycache__ -exec rm -rf {} +   # clean cache before the real run
HOME="$SAC" pytest -q
1873 passed, 1 skipped, 5 xfailed in 55.52s
```

Matches the implementer's reported line exactly (1873 passed, 1 skipped, 5 xfailed,
0 failed). The known concurrency flake
(`test_concurrency_guards.py::test_stress_no_lost_duplicated_or_resurrected_item`)
did not trigger in-suite; re-run in isolation afterward, also passed (1 passed).

One line of console output mid-run reads `sonari[focus]: raise FAILED session=C
folder=C` and could be mistaken for a failure marker at a glance — confirmed by grep
(`src/sonari/daemon/host.py:429`) that this is a literal string a test asserts
`host.py` prints as part of its own log-format contract, not a pytest failure; the
run's final tally (1873 passed, 0 failed) and exit code confirm it.

**On shadow-install risk:** unlike the sibling spearcon review (which found the
shared venv's editable install resolving to a *different* sonari checkout entirely,
requiring an explicit `PYTHONPATH` override), this worktree's `tests/conftest.py`
inserts `<worktree>/src` at `sys.path[0]` and plain `pytest` (from `/opt/homebrew/bin`,
no project venv/editable install in the way) resolved it correctly with no override
needed. The airtight proof isn't a static `find_spec` check (which I ran under a
different Python minor version than pytest's own 3.13.6, so it isn't dispositive on
its own) — it's the kill runs themselves in §2/§3: mutating `<worktree>/src/...`
visibly flipped each named test's outcome every time, which is impossible if some
other installed copy of `sonari` were the one actually being imported.

```
git status --porcelain            ->  (clean)
find . -name '*.orig' -o -name '*.rej'   -> (none)
git ls-files | grep -i pycache    -> (none tracked)
find "$SAC" -mindepth 1 | wc -l   ->  0     (sacrificial-HOME residue)
```

Worktree left byte-identical to `ce0140b` (this review's own scratch `__pycache__`
directories were removed before the final `git status`).

---

## 7. Summary for the ledger

- 8 of 16 "killed" ids independently resampled (teeth-triple 5 + hollow-scan 3, per
  the task's required minimum) — all reproduced the implementer's exact claimed
  assertion text; none hollow. All 7 of the branch's added tests were each driven
  red by at least one sampled mutant.
- 1/1 equivalence claim (id 57) independently re-derived and agreed, with its own
  boundary-case probe; doesn't touch audible output or a safety flag.
- 0 tampered assertions (diff is purely additive, 0 deletions).
- Suite: 1873 passed, 1 skipped, 5 xfailed, 0 failed — reproduced exactly.
- 0 residue, clean tree, no `.orig`/`.rej`, no tracked `__pycache__`.
- Two self-inflicted false-signal shapes hit and resolved during review (missing
  `-p0` on patch apply; stale `.pyc` after chained `git checkout`) — recorded as
  methodology in §3, not findings against the branch; second independent
  confirmation (after the spearcon review) of the owner's
  `mutation-harness-false-verdicts.md` memory.
- Not blocking: `TEST-MAP.md` rows at lines 99 and 188 stale by exactly this
  branch's 7 added tests (no row owed — no file was added), same pattern already
  flagged non-blocking in the sibling spearcon review.

**PASS — merge-ready as a mutation-gate result.**
