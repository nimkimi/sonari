# Mutation-survivor review — group "doctor-rest"

Independent reviewer. Worktree `$TMPDIR/fw-mut-doctor-rest`, base `4928ddd`, branch
`fw/mut-doctor-rest` (tip `28c2e06`). Read + run only — no edits, no commits; every
mutant applied below was hand-reverted (`git checkout -- src`) before the next step,
and the worktree finishes this review byte-identical to `28c2e06`.

## VERDICT: **PASS**

All 7 "killed" ids independently reproduced with the full teeth-triple (base PASS →
mutant applied by hand from its patch → named test FAILED → `git checkout -- src` →
PASSED again) — exceeding both the 5-id teeth-triple and 3-id hollow-scan
requirements, since only 7 "killed" ids exist in total and a full triple is strictly
stronger than a hollow scan. All 4 "equivalent" claims (ids 3, 9, 11, 73)
independently re-derived and agreed: by static trace of every branch, by 200k-sample
+ boundary-case empirical checks, and by running the full doctor/keepalive test
subset under each mutant with no failure. Diff is tests-only, three files, 84
insertions, 0 deletions — every hunk is a pure addition, no pre-existing assertion
touched, no tamper surface. Full suite reproduces the reported line exactly:
**1871 passed, 1 skipped, 5 xfailed, 0 failed**. Residue 0, worktree clean, no
.orig/.rej, no __pycache__ committed. No findings.

---

## 1. Diff scope

```
git diff 4928ddd...fw/mut-doctor-rest --stat
 tests/test_cli_doctor.py       | 18 ++++++++++++++++
 tests/test_doctor_voice_row.py | 48 ++++++++++++++++++++++++++++++++++++++++++
 tests/test_keepalive_doctor.py | 18 ++++++++++++++++
 3 files changed, 84 insertions(+)
```

Tests-only, three files modified (name-status: all `M`), no new file added — no
TEST-MAP row owed. `git diff 4928ddd HEAD -- src/` is empty: src is byte-identical to
base, confirming the report's `src_changed: false`.

## 2. Teeth triple — all 7 "killed" ids (report required 5, spread across the range)

Base PASS confirmed first: `tests/test_keepalive_doctor.py tests/test_doctor_voice_row.py
tests/test_cli_doctor.py` — **39 passed** under HOME repointed to a sacrificial
directory (real HOME pytest's user-site not reachable there, so
`PYTHONPATH=<real ~/Library/Python/3.14/site-packages>` was added alongside
`HOME=$SAC` for every run — no other repointing). Each id below: mutant applied via
`git apply -p0 <id>.patch` → named test **FAILED**, message matched → `git checkout
-- src` → `git status --porcelain -- src` empty → named test **PASSED** again.

| id | mutation | named test | mutant result | revert |
|---|---|---|---|---|
| 4 | `int(age // 60)` → `int(age // 61)` | `test_keepalive_stall_message_is_exact_for_a_900s_stall` | FAILED — `...for 14 minutes...` vs expected `...15 minutes...` | PASSED |
| 8 | `"sonari keepalive on."` → `"XXsonari keepalive on.XX"` | `test_keepalive_stall_message_is_exact_for_a_900s_stall` | FAILED — tail wrapped in `XX...XX` | PASSED |
| 28 | `is_installed() or neural_healthy(...)` → `... and ...` | `test_neural_ok_is_true_when_either_source_says_healthy` | FAILED — `assert False is True` | PASSED |
| 30 | `neural_ok = _neural_ok()` → `neural_ok = None` (no-op) | `test_voice_row_computes_neural_ok_itself_when_the_caller_does_not_know_it` | FAILED — `('voice', False, ...)` vs expected `('voice', True, 'af_heart')` | PASSED |
| 35 | `"...cannot load - every "` → `"XX...every XX"` | `test_voice_row_cannot_load_message_is_exact` | FAILED — sentence head wrapped in `XX...XX` | PASSED |
| 36 | `"utterance...install."` → `"XXutterance...install.XX"` | `test_voice_row_cannot_load_message_is_exact` | FAILED — sentence tail wrapped in `XX...XX` | PASSED |
| 78 | `neural_ok = None` → `neural_ok = ""` | `test_doctor_voice_row_falls_back_to_local_kokoro_when_venv_is_not_provisioned` | FAILED — `(False, 'cannot load...')` vs expected `(True, 'af_heart')` | PASSED |

All seven match the implementer's per-id claim exactly, including the assertion
text. No hollow test found — every mutant reproduced FAILED before revert, and every
revert reproduced PASSED.

## 3. Hollow scan (report required 3 further ids)

Only 7 "killed" ids exist in this group total; the teeth triple above already covers
all 7 with the strictly-stronger full-triple procedure (which subsumes "apply mutant,
run pin, check it fails" — the hollow scan's exact check). No further ids remained to
scan separately; none of the 7 were hollow.

## 4. Re-deriving the 4 "equivalent" claims

**id 3** — `minutes = int(age // 60)` → `int(age / 60)`. The line only runs inside
`if age is not None and age > KEEPALIVE_MAX_PLAYER_AGE_S` (305.0), so `age` is always
positive here. For positive `x`, floor division and truncation coincide
(`x // 60 == int(x / 60)` for all `x > 0`). Verified empirically: 200,000 random ages
in `[305.0001, 100305)`, plus boundary cases (`305.0001`, `math.nextafter(305.0,
inf)` = `305.00000000000006`, `360.0`, `899.9999999999`, `1e15+0.5`) — zero
mismatches. Also ran the full `-k keepalive` suite (69 tests) under the mutant: all
pass. **Agree — equivalent.**

**id 9** — `"" if minutes == 1 else "s"` → `"XXXX" if minutes == 1 else "s"`.
`minutes = int(age // 60)` with the same `age > 305.0` guard. Computed the floor
bound directly: at `age = math.nextafter(305.0, inf)`, `minutes == 5`; scanned
500,000 ages just above the threshold — minimum observed `minutes` is exactly 5.
`minutes == 1` is therefore unreachable for any input that reaches this line, in both
original and mutant. Independently corroborated by a **pre-existing** test in this
same file predating this branch's diff
(`test_stalled_chain_names_the_oldest_player_with_a_plural_minute`), whose docstring
states verbatim: *"Minutes is always plural here: the threshold (305s) already
exceeds one minute, so a stalling player is never one minute old."* Ran the full
`-k keepalive` suite (69 tests) under the mutant: all pass. **Agree — equivalent.**

**id 11** — same ternary, target `minutes == 2` instead of `== 1`. Same reachability
argument: the floor of 5 sits above both boundary values. Ran `-k keepalive` (69
tests) under the mutant: all pass. **Agree — equivalent.**

**id 73** — `neural_enabled = neural_healthy = False` → `= None` (both initializers,
before the `try` block in `doctor()`). Traced every path by hand:
- If `kp.neural_enabled()` raises: `neural_exc` is set: both later readers
  (`neural_ok` assembly at ~line 358, and the "neural voices" row at ~line 441) check
  `neural_exc is not None` *first* and short-circuit away from reading either stale
  variable.
- If it returns `False`: `neural_enabled` is overwritten with the real value `False`
  before any read; the `elif neural_enabled:` / `if not neural_enabled:` guards at
  both read sites are false/true respectively on the *real* value, and neither
  reaches the `neural_healthy` read on this path.
- If it returns `True` and the follow-up `kp.neural_healthy(...)` call succeeds:
  `neural_healthy` is overwritten with its real value before either reader can see
  it.
- If it returns `True` and `kp.neural_healthy(...)` raises: `neural_exc` is set,
  covering both readers again via the same short-circuit as case 1.

Every one of the four reachable cases either short-circuits via `neural_exc` before
touching the stale variable, or has already overwritten it with a real value by the
time it's read. No execution path reads either variable while it still holds the
mutated `None`. Confirmed empirically too: applied the mutant and ran every
doctor-related test (`-k doctor`, 102 tests) — **101 passed, 1 skipped**, no
failures. **Agree — equivalent.**

No wrongly-accepted equivalence found among the four.

## 5. Tamper audit

```
git diff 4928ddd...fw/mut-doctor-rest -- 'tests/*'
```

Every hunk in all three files is a pure `@@ ... +N ...` addition — zero `-` lines.
No pre-existing assertion, fixture, or test body was touched, weakened, or deleted.
No tamper.

## 6. Full suite

```
SAC="$TMPDIR/rv-mut-doctor-rest"; mkdir -p "$SAC"
HOME="$SAC" PYTHONPATH=<real user site-packages> python3 -m pytest tests/ -q
```

Result: **1871 passed, 1 skipped, 5 xfailed in 54.67s** — 0 failed, matching the
report's claimed line exactly (baseline 1866 + 5 new tests = 1871). One transient
`FAILED` substring appeared mid-run inside a test's own captured log output (a test
exercising a crash/raise scenario prints that text as simulated log content); the
actual pytest summary and a `grep -iE "^FAILED"` pass confirm zero real failures.
The known flake (`tests/test_concurrency_guards.py::test_stress_no_lost_duplicated_or_resurrected_item`)
passed both in the full run and in isolation.

`find "$SAC" -mindepth 1 | wc -l` → **0** both before and after. No home residue.

## 7. Hygiene

- `git status --porcelain` → clean, both mid-review (after every mutant revert) and
  at the end.
- No `.orig` / `.rej` files anywhere in the worktree.
- `git ls-files | grep -i pycache` → empty; `__pycache__/` and `*.pyc` are in
  `.gitignore`.

## Note on the implementer's process disclosure

The report's `concerns` list mentions a stray edit that briefly landed in the main
`sonari-fixwave` checkout (wrong absolute path) before being caught and reverted.
This session's own git-status snapshot of that repo (taken at session start, before
any action here) shows it `(clean)` — corroborating the implementer's claim that the
revert was complete and no residue remains there. Not independently re-verified
beyond that snapshot, since this review's scope and worktree are the
`fw-mut-doctor-rest` checkout only.

## Environment note (not a finding against the branch)

The worktree's own `python3 -m pytest` isn't directly usable under a sacrificial
`$HOME`: pytest lives in the real user's `~/Library/Python/3.14/lib/python/site-packages`,
which `site.getusersitepackages()` resolves from `$HOME` at interpreter start — so
repointing `HOME` alone makes `python3 -m pytest` report "No module named pytest".
Fix: keep `HOME=$SAC` for the suite's own hermeticity guard, and add the real site-packages
path to `PYTHONPATH` so the interpreter can still find pytest. This is a pre-existing
property of the dev machine's pytest install, not something introduced by this
branch, and it did not affect any result above (all mutant/revert/suite runs used the
same invocation).
