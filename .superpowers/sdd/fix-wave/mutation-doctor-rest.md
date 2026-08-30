# Mutation-gate survivor adjudication — group "doctor-rest"

Branch: `fw/mut-doctor-rest` (from `4928ddd`), worktree `$TMPDIR/fw-mut-doctor-rest`.
File under test: `src/sonari/cli/doctor.py` (the keepalive-age sentence and
the neural/voice rows). Test files: `tests/test_keepalive_doctor.py`,
`tests/test_doctor_voice_row.py`, `tests/test_cli_doctor.py` (all pre-existing
clusters per `TEST-MAP.md` §6 "Doctor / health diagnostics" — extended in
place, no new file).

11 survivors adjudicated: **7 killed**, **4 equivalent**, **0 unkillable**.
`src_changed: false` — `git status --porcelain -- src` is clean at every
checkpoint and at the end. Tamper audit: none — every new test is a newly
appended function; no pre-existing assertion was touched.

Commits: `c81efcd` (kills 4, 8, 28, 30, 35, 36), `28c2e06` (kill 78).

```
SAC="$TMPDIR/mut-doctor-rest-home"
RUN='env HOME='"$SAC"' PYTHONDONTWRITEBYTECODE=1 /Users/Nima.Hakimi/Projects/private/sonari/.venv/bin/python -m pytest -q -p no:cacheprovider'
```

One process note: the first edit of `test_keepalive_doctor.py` was made by
mistake against the **main** `sonari-fixwave` checkout instead of the
worktree (`git status`/`git diff` there showed the stray hunk). Caught before
any test ran; reverted with `git checkout -- tests/test_keepalive_doctor.py`
in the main checkout, confirmed clean, and redone correctly in
`$TMPDIR/fw-mut-doctor-rest`. No other file in the main checkout was touched.

## Per-survivor table

| id | mutation | outcome | test / proof |
|----|----------|---------|---------------|
| 3 | `minutes = int(age // 60)` → `int(age / 60)` | **equivalent** | proof below |
| 4 | `int(age // 60)` → `int(age // 61)` | **killed** | `test_keepalive_stall_message_is_exact_for_a_900s_stall` |
| 8 | `"sonari keepalive on."` → `"XXsonari keepalive on.XX"` | **killed** | `test_keepalive_stall_message_is_exact_for_a_900s_stall` (same test, independently verified against this mutant) |
| 9 | `"" if minutes == 1 else "s"` → `"XXXX" if minutes == 1 else "s"` | **equivalent** | proof below |
| 11 | `minutes == 1` → `minutes == 2` | **equivalent** | proof below |
| 28 | `is_installed() or neural_healthy(...)` → `... and ...` | **killed** | `test_neural_ok_is_true_when_either_source_says_healthy` |
| 30 | `neural_ok = _neural_ok()` → `neural_ok = None` | **killed** | `test_voice_row_computes_neural_ok_itself_when_the_caller_does_not_know_it` |
| 35 | `"the configured neural voice, {0}, cannot load - every "` → `"XXthe configured neural voice, {0}, cannot load - every XX"` | **killed** | `test_voice_row_cannot_load_message_is_exact` |
| 36 | `"utterance will fail. Run: sonari voices install."` → `"XXutterance will fail. Run: sonari voices install.XX"` | **killed** | `test_voice_row_cannot_load_message_is_exact` (same test, independently verified against this mutant) |
| 73 | `neural_enabled = neural_healthy = False` → `= None` | **equivalent** | proof below |
| 78 | `neural_ok = None` → `neural_ok = ""` | **killed** | `test_doctor_voice_row_falls_back_to_local_kokoro_when_venv_is_not_provisioned` |

## Killed — teeth-triple evidence

Base run for each new test PASSED before any mutant was applied. Each mutation
was hand-applied verbatim from its patch file (mutmut's `"XX...XX"` wrapping
applied literally, per the task brief), the named test FAILED with the
assertion text recorded below, then `git checkout -- src` +
`git status --porcelain -- src` empty + re-run PASSED. Full base suite re-run
after every batch: 0 failed.

**ids 4 & 8 — `tests/test_keepalive_doctor.py::test_keepalive_stall_message_is_exact_for_a_900s_stall`**
Pins the whole `_keepalive_row` sentence at `age=900.0` (chosen because
`900 // 60 = 15` and `900 // 61 = 14` disagree — the id-4 divisor bug — and
because the sentence's tail carries the literal restart command, exercising
id-8's string corruption too).
- id 4 mutant (`// 61`): `AssertionError` — actual detail was `"...for 14
  minutes - ..."`, expected `"...for 15 minutes - ..."`.
- id 8 mutant (`"XXsonari keepalive on.XX"`): `AssertionError` — actual detail
  ended `"...off, then XXsonari keepalive on.XX"`, expected `"...off, then
  sonari keepalive on."`.

**id 28 — `tests/test_doctor_voice_row.py::test_neural_ok_is_true_when_either_source_says_healthy`**
Calls `_neural_ok()` directly with `kokoro.is_installed()=True`,
`kokoro_provision.neural_healthy()=False` (and the mirror case).
- Mutant (`and`): `assert False is True` — `_neural_ok()` returned `False`
  when only one source was healthy; the `or` contract requires `True`.

**id 30 — `tests/test_doctor_voice_row.py::test_voice_row_computes_neural_ok_itself_when_the_caller_does_not_know_it`**
Calls `_voice_row({"voice": "af_heart"}, list_voices=...)` with `neural_ok`
left at its default (`None`), and `kokoro.is_installed()` patched `True`.
- Mutant (`neural_ok = None` — the lazy-compute line short-circuited to a
  no-op): `AssertionError: assert ('voice', False, '...cannot load...') ==
  ('voice', True, 'af_heart')` — the row went red despite a locally-installed
  kokoro that would have made `_neural_ok()` return `True`.

**ids 35 & 36 — `tests/test_doctor_voice_row.py::test_voice_row_cannot_load_message_is_exact`**
Pins the "cannot load" sentence exactly, for `neural_ok=False`.
- id 35 mutant: `AssertionError` — actual `"XXthe configured neural voice,
  af_heart, cannot load - every XXutterance will fail. Run: sonari voices
  install."` vs. expected the unwrapped sentence.
- id 36 mutant: `AssertionError` — actual `"...cannot load - every
  XXutterance will fail. Run: sonari voices install.XX"` vs. expected the
  unwrapped sentence.

**id 78 — `tests/test_cli_doctor.py::test_doctor_voice_row_falls_back_to_local_kokoro_when_venv_is_not_provisioned`**
Full `doctor()` run with `kp.neural_enabled()` returning `False` (no
exception) and `kokoro.is_installed()` patched `True`, Kokoro voice
configured. Under the real code `neural_ok` stays `None` (both the
`neural_exc` branch and the `elif neural_enabled` branch are skipped), so
`_voice_row` computes its own `_neural_ok()` and reports green.
- Mutant (`neural_ok = ""`): `AssertionError: assert (False, 'the configured
  neural voice, af_heart, cannot load - every utterance will fail. Run:
  sonari voices install.') == (True, 'af_heart')` — `""` is not `None`, so
  `_voice_row`'s `if neural_ok is None:` lazy-compute never ran, and the
  truthiness check on `""` (falsy) forced the red branch even though the
  voice would actually work.

## Equivalent — proofs

**id 3 (`int(age // 60)` vs `int(age / 60)`).** This line only executes under
the guard `age is not None and age > KEEPALIVE_MAX_PLAYER_AGE_S` (305.0), so
`age` is always a positive real number here. For any positive `x`,
`x // 60` (Python floor division) equals `math.floor(x / 60)`, and `int()`
truncation of a non-negative value also equals its floor — so `int(x // 60)`
and `int(x / 60)` are the same integer for every reachable `age`. Verified
empirically across a spread of ages (305.0001, 360, 400, 900, 3661, ...): the
two expressions never diverged. No test can observe a difference because none
exists over the domain this line can ever see.

**ids 9 & 11 (the `minutes == 1` / `minutes == 2` branches).** Same guard as
id 3: `age > 305.0` is a precondition of this line running, and
`minutes = int(age // 60)`. The smallest possible `minutes` is
`int(305.0001 // 60) = 5` (confirmed by direct computation), and `minutes`
only grows from there — it can never be less than 5 for any input that
reaches this line. Therefore `minutes == 1` (id 9) and `minutes == 2` (id 11)
are `False` in *every* possible call, in both the original and the mutated
code: the ternary always selects the `else` branch (`"s"`) either way. The
mutations change values on a branch that is structurally unreachable from
this function's own guard, so no input — however constructed — can make the
original and mutant produce different output. (This is also why the branch
being dead is noted as a `concerns` item below: it's an observation about
unreachable code, not a defect — the spoken sentence is always correctly
pluralized for every age this row can actually see.)

**id 73 (`neural_enabled = neural_healthy = False` vs `= None` initializers).**
Both later read sites — the `neural_ok` assembly (`if neural_exc is not None:
... elif neural_enabled: ...`) and the "neural voices" row (`if neural_exc is
not None: raise ...; if not neural_enabled: ... elif neural_healthy: ...`) —
check `neural_exc is not None` *before* reading either variable. Case
analysis on the only two ways execution can leave the `try` block:
- `kp.neural_enabled()` itself raises → `neural_exc` is set → both readers
  short-circuit on the `neural_exc` check before ever consulting
  `neural_enabled`/`neural_healthy`, so the stale initializer is never read.
- `kp.neural_enabled()` succeeds → `neural_enabled` is unconditionally
  overwritten with the real return value (never reads the initializer again).
  If it returns falsy, the `if neural_enabled:` body (which would set
  `neural_healthy`) is skipped, leaving `neural_healthy` at its initializer —
  but both readers branch away on `neural_enabled`'s now-real (`False`) value
  *before* reaching the point that would read `neural_healthy`, so its
  initializer is still never read. If `kp.neural_healthy()` itself raises,
  `neural_exc` gets set and the first bullet's short-circuit applies.
Every read site is a truthiness check besides, where `None` and `False` are
indistinguishable anyway. No execution path exists in which the mutated
initializer value is ever observed.

## Verification

Full base suite at HEAD (worktree, sacrificial `HOME`):
`1871 passed, 1 skipped, 5 xfailed, 0 failed` in 55.55s — baseline (1866) + 5
new tests, matching the expected total exactly.

`find "$SAC" -mindepth 1 | wc -l` → `0` (no HOME residue).

`git status --porcelain` in the worktree → empty (fully committed, nothing
left dirty).
