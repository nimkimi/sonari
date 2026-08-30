# Integration review — `d2fdb52` (build/fix-wave)

**Reviewer:** independent (did not write this code). **Date:** 2026-08-30.
**Worktree:** `/Users/Nima.Hakimi/Projects/private/sonari-fixwave`, branch `build/fix-wave`.
**Reviewed commit:** `d2fdb52370e20dc687337b00c9a5dc6c4dcc0289`, parent `9d36127` (post fw/c-doctor merge).
Read-only throughout: no edits or commits in the reviewed worktree; `~/.sonari`, `~/.claude` and the
live daemon untouched. All scratch worktrees and sacrificial `$HOME`s removed after use.

## Verdict: **PASS** (mergeable) — both closed findings verified fixed; two Notes, non-blocking.

---

## Scope

`d2fdb52` closes exactly two prior review findings and nothing else:

- **Task A review, Minor:** `SpeechQueue.head_through_mute()` peeked `self._items[0]` outside the
  daemon lock as a compound read (`bool(self._items) and self._items[0].through_mute`); a
  concurrent `clear()`/`remove_where()` landing in the gap could raise `IndexError` into the speak
  loop.
- **Task C review, Important:** `doctor()` called `kokoro_provision.neural_healthy()` — a real
  venv-interpreter subprocess spawn — twice per run for a configured Kokoro voice (once from
  `_voice_row`'s internal `_neural_ok()`, once from the pre-existing "neural voices" row).

`git show --stat d2fdb52`: 4 files, `src/sonari/cli/doctor.py` (+29/-6), `src/sonari/queue.py`
(+13/-2), `tests/test_cli_doctor.py` (+18/-0), `tests/test_queue.py` (+18/-0). No drive-by edits;
nothing outside `queue.py`/`doctor.py`/their two test files moved.

---

## 1. `queue.py` — Finding 1 (Minor) closed

```python
def head_through_mute(self) -> bool:
    """...
    A lost race reads as "nothing sanctioned"; the loop
    re-checks under the lock before it pops."""
    try:
        return self._items[0].through_mute
    except IndexError:
        return False
```

- **Same shape as `pop_next()`'s guard** (`queue.py:65-72`): both are a bare `try: return <one
  expression>` / `except IndexError: return <empty sentinel>`. Confirmed byte-for-byte structural
  match — this is the exact remedy Task A review's Finding 1 prescribed ("mirrors the neighbour").
- The old compound `bool(self._items) and self._items[0].through_mute` is gone entirely, replaced
  by a direct index that either succeeds or raises — cleaner than re-adding a length check, since
  the length check itself would have been racy against the same concurrent mutation.
- **Docstring claim, checked against `host.py`:** `head_through_mute()` is called once, unlocked,
  at `_speak_loop_once` `host.py:1470`: `if st0 is not None and st0.stopped and not
  st0.queue.head_through_mute():`. The decisive re-check is the `held` logic inside the *next*
  `with self._lock:` block, `host.py:1483-1503`:
  ```python
  item = st.queue.pop_next() if st is not None else None
  held = False
  if st is not None and st.stopped and (item is None or not item.through_mute):
      if item is not None:
          st.queue.enqueue_front(item)
      item = None
      held = True
  ```
  This *is* the guarantee the docstring is naming — nothing reaches `note_spoken`/the speaker
  unless this in-lock condition passes — but mechanically `pop_next()` runs first (line 1492) and
  the re-check (line 1494) runs *after*, put-backing the item via `enqueue_front` when it fails.
  The docstring's literal wording, **"the loop re-checks under the lock before it pops"**, has the
  order backwards: the recheck happens after the pop (with a conditional un-pop), not before it.
  The safety property described is correct; the sentence describing the mechanism is not. See Note
  1 below — cosmetic, not a correctness issue, but the task specifically asked me to verify this
  exact claim so I'm recording it as false-as-written.

### Empirical race probe (task item 4)

Two-thread-plus-refiller race, `SpeechQueue.clear()` vs. two concurrent `head_through_mute()`
callers vs. a refiller keeping the deque non-empty, run for 1s under a sacrificial `$HOME`
(script: `probe_race.py`, deleted after use — not part of any repo):

```
peek_count=3159587 clear_count=1468655 errors=0
PASS: no exception escaped head_through_mute() under a concurrent clear() race
```

**Differential check that the probe is meaningful** — same probe against `queue.py` extracted from
`d2fdb52^` (pre-fix), imported from an isolated scratch package so the reviewed worktree's source
was never touched:

```
errors=3
  peeker: IndexError: deque index out of range   (x3)
CONFIRMED: pre-fix code raises under this race (probe is meaningful)
```

The probe reproduces the exact `IndexError` race against base source in under a second, and
produces zero errors across 3.1M peek attempts against `d2fdb52`. Finding 1 is closed.

---

## 2. `doctor.py` — Finding (Important) closed for every reachable path

New shared probe, computed once (`doctor.py:343-355`):

```python
from sonari import kokoro_provision as kp
neural_enabled = neural_healthy = False
neural_exc = None
try:
    neural_enabled = kp.neural_enabled()
    if neural_enabled:
        neural_healthy = kp.neural_healthy(str(paths.APP_DIR))
except Exception as exc:
    neural_exc = exc
```

Fed into the voice row (`doctor.py:357-368`):

```python
neural_ok = None
if neural_enabled and neural_exc is None:
    neural_ok = bool(kokoro.is_installed() or neural_healthy)
results.append(_voice_row(st, neural_ok=neural_ok))
```

and into the neural-voices row (`doctor.py:435-448`), which now branches on the shared
`neural_exc`/`neural_enabled`/`neural_healthy` instead of calling `kp.neural_enabled()` /
`kp.neural_healthy()` itself.

**`_voice_row` gets `neural_ok=None` (lazy) exactly when the venv is absent or the probe raised,
and the OR'd value otherwise** — confirmed directly from the four-line block above: `neural_ok`
stays `None` unless `neural_enabled and neural_exc is None`, i.e. unless the venv exists *and*
nothing raised; only then is it set to `bool(kokoro.is_installed() or neural_healthy)`. Exactly as
claimed.

This is also the implementer choosing NOT to follow the plan's literal Step-3 sketch (`elif
(neural_ok if neural_ok is not None else kp.neural_healthy(...))`), and instead implementing
exactly the remedy Task C review's §1a itself recommended: a separate shared *raw* `neural_healthy`
value feeds the "neural voices" `elif`, while the *OR'd* `neural_ok` feeds only `_voice_row`. This
correctly avoids the regression Task C review flagged as the reason the implementer didn't reuse
the OR'd value originally (`test_doctor_neural_row_fails_when_venv_unhealthy` would have broken had
the neural-voices row used the wider OR). Good call, and it's disclosed in the commit message.

### Path-by-path trace, "neural voices" row byte-identical to pre-commit

I drove `doctor()` end-to-end for all 5 requested paths (a configured Kokoro voice, `af_heart`),
against both `d2fdb52` and `d2fdb52^` (isolated worktree, no edits), with monkeypatched
`kokoro_provision.neural_enabled`/`neural_healthy` and a counting wrapper on `neural_healthy`:

| Path | neural voices row (both commits, byte-identical) | `neural_healthy` calls, pre → post |
|---|---|---|
| venv absent | `(True, "not installed (optional)")` | 1 → 1 (post: 0 in the shared block, guarded by `if neural_enabled:`; 1 from `_voice_row`'s lazy `_neural_ok()` fallback — cheap, no venv python to spawn, matching the code's own comment) |
| venv present, healthy | `(True, "ready (<venv python>)")` | **2 → 1** |
| venv present, unhealthy | `(False, "venv present but Kokoro import failed — re-run: sonari voices install")` | **2 → 1** |
| `neural_enabled()` raises | `(False, "error: boom-enabled")` | 1 → 1 |
| `neural_healthy()` raises, `is_installed()` False | `(False, "error: boom-healthy")` | 2 → 2 (see Note 2) |
| `neural_healthy()` raises, `is_installed()` True | `(False, "error: boom-healthy")` | 1 → 1 |

The two rows the plan's requirement actually targets — a configured Kokoro voice with the venv
present, healthy or unhealthy, which is the real-world "someone is using the neural voice feature"
population — go from **2 calls to 1**, with the row text unchanged. `_voice_row`'s own text is
untouched by this diff (function body not modified at all), so its output is unaffected in every
case above.

**Count requirement, empirically confirmed, not just read:**
- Kokoro voice, venv healthy: the new test `test_doctor_probes_neural_health_at_most_once_per_run`
  asserts `len(calls) == 1` and passes against `d2fdb52`.
- Native voice, `neural_enabled=True`: my own probe (`probe_doctor_native.py`) — `neural_healthy
  call count for a NATIVE voice, neural_enabled=True: 1` (`_voice_row` never enters the Kokoro
  branch for a native voice, so the only call is the one shared probe). ≤ 1, confirmed.

### Note 2 — one narrow, currently-unreachable double-call edge

When `neural_healthy()` itself raises **and** `kokoro.is_installed()` is False, the shared probe
catches the raise into `neural_exc`, `_voice_row` then falls back to its lazy `_neural_ok()` (since
`neural_ok` stayed `None`), and `_neural_ok()`'s own `kokoro.is_installed() or
kokoro_provision.neural_healthy(...)` calls the still-raising `neural_healthy()` a second time —
2 calls, matching what pre-fix code already did in the same synthetic scenario (verified above,
both columns show 2 → 2, not a regression). This is only reachable via monkeypatching:
`kokoro_provision.neural_healthy()`'s real implementation (`kokoro_provision.py:96-103`) wraps its
`subprocess.check_output` call in a bare `except Exception: return False` — it cannot raise in
production — and `neural_enabled()` (`kokoro_provision.py:21-23`) is a bare `os.path.exists()`,
equally non-raising. Not a blocker: unreachable with real code, and not a regression even in the
synthetic case where it is reached.

---

## 3. Test-tamper audit — clean

`git show d2fdb52 -- tests/`: `tests/test_cli_doctor.py` +18/-0, `tests/test_queue.py` +18/-0. Pure
appends, one new test function per file, no existing line touched.

**RED verification** (task item 2): worktree at `d2fdb52^` (`$TMPDIR/rv-int`), the two new test
files from `d2fdb52` copied over pre-fix `src/`, run under a sacrificial `$HOME`:

```
FAILED tests/test_cli_doctor.py::test_doctor_probes_neural_health_at_most_once_per_run
  AssertionError: assert 2 == 1    (calls == [<app_dir>, <app_dir>])
FAILED tests/test_queue.py::test_head_through_mute_is_false_when_empty_and_survives_a_concurrent_clear
  IndexError: cleared underneath the peek   (uncaught, escapes the test)
2 failed, 43 passed in 0.20s
```

Both new tests fail against base source, each in exactly the way that proves the corresponding fix:
the doctor test counts 2 calls (the bug), the queue test lets the injected `IndexError` escape
uncaught (the bug). Worktree removed (`git worktree remove --force`, confirmed gone from `git
worktree list`).

---

## 4. Full suite

```
cd /Users/Nima.Hakimi/Projects/private/sonari-fixwave
HOME=$SAC PYTHONDONTWRITEBYTECODE=1 .../python -m pytest -q -p no:cacheprovider
1 failed, 1849 passed, 1 skipped, 5 xfailed in 53.76s
FAILED tests/test_concurrency_guards.py::test_stress_no_lost_duplicated_or_resurrected_item
```

Solo re-run: `1 passed in 1.09s` — the known probabilistic flake (idle-window timing, documented in
Task A review's Note 5), not a regression. 1849 + 1 = 1850, matching the expected shape (1 skipped
/ 5 xfailed / 0 genuine failures). `find "$SAC" -mindepth 1 | wc -l` → `0`, both for the official
run and for every scratch probe run in this review.

---

## Findings

**No blocking findings.** Both closed review items are verified fixed by direct code reading, a
byte-for-byte pre/post trace of every reachable branch, RED-verified new tests, and an empirical
concurrency probe with a differential control against pre-fix source.

### Note 1 — docstring mechanism description is backwards (cosmetic)

`src/sonari/queue.py:150-151`: "the loop re-checks under the lock before it pops" describes the
in-lock `held` guard (`src/sonari/daemon/host.py:1492-1503`) as running *before* `pop_next()`. It
actually runs *after* — `pop_next()` executes first, and the re-check conditionally reverses it via
`enqueue_front`. The safety guarantee itself (nothing is delivered/spoken unless the in-lock
recheck passes) is real and correctly implemented; only the sentence describing *how* is ordered
wrong. No functional impact. Worth a one-word-order fix (e.g. "before it is delivered" or "and
un-pops on a lost race") whenever this file is next touched; not worth a standalone commit.

### Note 2 — see §2 above (narrow, unreachable-in-production double-call edge, not a regression)

---

## What I verified, and how

- Whole `d2fdb52` diff read line by line (`git show d2fdb52`), all 4 touched files.
- `queue.py`: try/except shape diffed structurally against `pop_next()`; the docstring's
  under-lock-recheck claim traced into `host.py`'s `_speak_loop_once` (both the outer unlocked hold
  check at `:1470` and the in-lock `held` re-check at `:1483-1503`).
- `doctor.py`: every one of 5 requested neural-fact scenarios (venv absent / present+healthy /
  present+unhealthy / `neural_enabled()` raising / `neural_healthy()` raising, the last split into
  `is_installed()` True/False sub-cases) driven end-to-end through the real `doctor()` on both
  `d2fdb52` and an isolated `d2fdb52^` worktree, comparing row text byte-for-byte and counting
  `neural_healthy()` invocations with a counting wrapper. `_voice_row`'s `neural_ok` derivation read
  and matched against its exact stated contract.
- Test-tamper audit: full tests/ diff read (pure additions only); RED-verified both new tests
  against `d2fdb52^` source in an isolated worktree, removed after use.
- Full suite run from the actual reviewed worktree under a sacrificial `$HOME`; known flake
  confirmed via solo re-run; `$HOME` residue checked at 0 after the official run and after every ad
  hoc probe.
- Empirical concurrency probe (2 peeker threads + 1 clearer + 1 refiller, 1s) against `d2fdb52`
  (0 errors / 3.16M peeks) and, as a differential control, against `queue.py` extracted from
  `d2fdb52^` in an isolated scratch package (3 `IndexError`s inside 1s) — confirms the probe is
  discriminating, not just silent.
- `~/.sonari`, `~/.claude` and the live daemon: not touched. No edits or commits made anywhere in
  the reviewed worktree. All scratch worktrees (`rv-int`, `rv-int2`) removed and confirmed gone from
  `git worktree list`; all sacrificial `$HOME`s were scratch-only and left with the expected
  contents (see the one exception noted below).
- One of my own ad hoc probes (`probe_doctor_native.py`, the native-voice call-count check) did not
  mock `paths.ensure_sonari_dir`/`os.path.exists` the way `tests/test_cli_doctor.py`'s harness does,
  so the real `doctor()` created one empty `.sonari/` directory inside that probe's own sacrificial
  `$HOME` (`$TMPDIR/rv-int-home5`). This is my own probe's artifact, fully contained in scratch
  space under `$TMPDIR`, and unrelated to any code under review — noted for completeness, not a
  finding.
