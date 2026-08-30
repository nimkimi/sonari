# Mutation-gate survivor adjudication — group "spearcon"

Branch: `fw/mut-spearcon` (from `4928ddd`), worktree `$TMPDIR/fw-mut-spearcon`.
File under test: `src/sonari/spearcon.py`. Test file: `tests/test_spearcon.py`
(existing cluster per `TEST-MAP.md` §"Catch-up..." row `test_voiceout_direct.py,
test_voiceout_routing.py, test_voice_per_utterance.py, test_spearcon.py` — D
tier for `cli/voiceout.py`, `spearcon.py`; extended in place, no new file).

13 survivors adjudicated: **8 killed**, **5 equivalent**, **0 unkillable**.
`src_changed: false` — `git diff 4928ddd -- src` is empty throughout.
Tamper audit: none — every pre-existing assertion in `test_spearcon.py` is
untouched; only new tests were appended.

## Setup notes (load-bearing, not in the original brief)

The shared venv (`/Users/Nima.Hakimi/Projects/private/sonari/.venv`) has
`sonari` editable-installed against a **third** checkout
(`/Users/Nima.Hakimi/Projects/private/claude-tts/src/sonari`), not the
worktree and not even the main `sonari` repo. Running pytest with only `HOME`
overridden silently imports that other tree — every hand-applied mutant would
have been invisible and every "kill" meaningless. Fix: prepend
`PYTHONPATH=$TMPDIR/fw-mut-spearcon/src` to every RUN invocation. Verified via
`python -c "import sonari; print(sonari.__file__)"` before writing any test.

```
SAC="$TMPDIR/mut-spearcon-home"
RUN='env HOME='"$SAC"' PYTHONPATH='"$TMPDIR/fw-mut-spearcon/src"' PYTHONDONTWRITEBYTECODE=1 /Users/Nima.Hakimi/Projects/private/sonari/.venv/bin/python -m pytest -q -p no:cacheprovider'
```

`__pycache__` cleared under `src/` and `tests/` before every mutant apply and
every revert-then-rerun, per the mutation-harness-false-verdict gotcha.

## Per-survivor table

| id | mutation | outcome | test / proof |
|----|----------|---------|---------------|
| 171 | `_PUBLISHED = object()` → `_PUBLISHED = None` | **killed** | `test_path_for_explicit_none_voice_keys_system_default_not_published` |
| 174 | `line.split("#", 1)[0]` → `line.split("#", 2)[0]` | **equivalent** | proof below |
| 179 | malformed-line `continue` → `break` | **killed** | `test_voice_availability_keeps_scanning_past_a_malformed_line` |
| 184 | `.replace("(Premium)", "")` → `.replace("XX(Premium)XX", "")` | **killed** | `test_voice_availability_matches_premium_bare_name` |
| 185 | `.replace("(Premium)", "")` → `.replace("(Premium)", "XXXX")` | **killed** | `test_voice_availability_matches_premium_bare_name` (same test, independently verified against this mutant) |
| 190 | `rate: int = 525` → `rate: int = 526` | **killed** | `test_default_rate_is_525` |
| 193 | init `self._published = (None, False, True)` → `(None, True, True)` | **equivalent** | proof below |
| 194 | init `self._published = (None, False, True)` → `(None, False, False)` | **equivalent** | proof below |
| 195 | init `self._published = (None, False, True)` → `None` | **equivalent** | proof below |
| 201 | kokoro branch `renderable, available = False, False` → `False, True` | **equivalent** | proof below |
| 209 | `raw = "{0}|{1}|{2}".format(...)` → `"XX{0}|{1}|{2}XX".format(...)` | **killed** | `test_key_uses_exact_pipe_delimited_voice_rate_label_format` |
| 210 | `voice or ""` → `voice or "XXXX"` | **killed** | `test_path_for_explicit_none_voice_keys_system_default_not_published` (second assertion) |
| 225 | `if not short or not renderable:` → `if not short and not renderable:` | **killed** | `test_generate_on_unrenderable_cache_never_spawns_even_with_a_label` |

## Killed — teeth-triple evidence

All six new tests live in `tests/test_spearcon.py` under the new section
`# Mutation-gate survivors (fw/mut-spearcon): ...` (after the existing
"whole-branch review" section). For each: base run PASSED before any mutant
was applied; the mutation was hand-applied to `src/sonari/spearcon.py`
(patches don't apply cleanly via `git apply` — line offsets shifted); the
specific test FAILED with the assertion text below; `git checkout -- src` +
`git status --porcelain -- src` empty + re-run PASSED.

**171** — `test_path_for_explicit_none_voice_keys_system_default_not_published`
Base: PASS. Mutant (`_PUBLISHED = None`): FAILED —
`AssertionError: assert PosixPath('.../0d0fff69ccab6b1a.aiff') != PosixPath('.../0d0fff69ccab6b1a.aiff')`
(explicit `path_for(label, None)` collapsed onto the published-voice path,
because `voice is _PUBLISHED` now matches real `None`). Revert: PASS.

**179** — `test_voice_availability_keeps_scanning_past_a_malformed_line`
Base: PASS. Mutant (`break`): FAILED — `AssertionError: assert False is True`
(a single-token first line aborted the scan before ever reaching the line
with the wanted voice). Revert: PASS.

**184** — `test_voice_availability_matches_premium_bare_name`
Base: PASS. Mutant (`.replace("XX(Premium)XX", "")`): FAILED —
`AssertionError: assert False is True` (the Premium tag was never stripped,
so `"Ava (Premium)"` never bare-matched `"Ava"`). Revert: PASS.

**185** — same test, independently re-verified against its own patch.
Mutant (`.replace("(Premium)", "XXXX")`): FAILED — identical
`AssertionError: assert False is True` (bare form became `"Ava XXXX"`, not
`"Ava"`). Revert: PASS.

**190** — `test_default_rate_is_525` (constructs `SpearconCache` without
passing `rate=`, so it hits the parameter default directly)
Base: PASS. Mutant (`rate: int = 526`): FAILED —
`AssertionError: assert '-r 525' in 'say -v Samantha -r 526 -o ... .aiff'`.
Revert: PASS.

**209** — `test_key_uses_exact_pipe_delimited_voice_rate_label_format`
Base: PASS. Mutant (`"XX{0}|{1}|{2}XX"`): FAILED —
`AssertionError: assert PosixPath('.../805a67ccbb673dc9.aiff') == PosixPath('.../0d0fff69ccab6b1a.aiff')`
(hash of the wrapped raw string no longer matches
`sha256("Samantha|525|backend")`). Revert: PASS.

**210** — `test_path_for_explicit_none_voice_keys_system_default_not_published`
(second assertion, pinning the exact hash for a `None` voice)
Base: PASS. Mutant (`voice or "XXXX"`): FAILED —
`AssertionError: assert PosixPath('.../85a373f3c8728d43.aiff') == PosixPath('.../736a4569e8c0af5e.aiff')`
(raw string became `"XXXX|525|backend"` instead of `"|525|backend"`).
Revert: PASS.

**225** — `test_generate_on_unrenderable_cache_never_spawns_even_with_a_label`
Base: PASS. Mutant (`and` in place of `or`): FAILED —
`AssertionError: assert [['sh', '-c', 'say -r 525 -o .../....part .../f89a149daf8d2606.aiff']] == []`
— **this is the interesting one**: with a Kokoro voice (`renderable=False`)
and a real label (`short` truthy), `not short and not renderable` evaluates
`False and True = False`, so the guard no longer bails and `generate()`
proceeds to `mkdir`, build a path, and spawn `say` with no `-v` flag (since
`available` is also False) — a doomed/wrong-voice render that the original
`or` guard exists specifically to prevent. (Advisor flagged in advance that
`result is None` would NOT discriminate here since the recording `popen`
returns `None` regardless — the `calls == []` assertion is the only one that
does; confirmed empirically.) Revert: PASS.

## Equivalent — proofs

**174** — `line.split("#", 1)[0]` → `line.split("#", 2)[0]`.
`str.split(sep, maxsplit)[0]` is the text before the *first* occurrence of
`sep` (or the whole string if `sep` never occurs) for **any** `maxsplit >= 1`
— `maxsplit` only bounds how many *further* splits happen to the right of
that first piece. `[0]` never depends on it. `"a#b#c".split("#",1) ==
['a','b#c']`; `"a#b#c".split("#",2) == ['a','b','c']` — index `[0]` is `'a'`
either way. No input can make `parts` (from `.split("#", N)[0].split()`, N∈{1,2})
differ between the two mutants, so nothing downstream can differ either. No
honest test can kill this.

**193 / 194 / 195** — `SpearconCache.__init__` sets
`self._published = (None, False, True)` and, on the very next line, calls
`self.set_voice(voice)`, which unconditionally overwrites
`self._published = (voice, available, renderable)` with no read of the old
value in between (`set_voice`'s body only ever *writes* `self._published`,
never reads it). `self` cannot escape `__init__` before it returns — no other
thread or caller holds a reference to the half-constructed instance, and
nothing in this codebase subclasses `SpearconCache` or otherwise hooks
`set_voice`. So whatever the initial tuple is set to (correct value, a
different bool, or `None` entirely) is dead: overwritten before any read is
possible, in every one of the three separate mutants. Verified no other
consumer of `_published` exists (`grep -rn "_published\b" src/ tests/` outside
`spearcon.py` returns nothing).

**201** — kokoro branch: `renderable, available = False, False` →
`False, True`. `available` is read in exactly three places, and in every one
the read is gated behind `renderable`:
- `generate()`: `voice, available, renderable = self._published; ... if not
  short or not renderable: return None` — `available` is only touched *after*
  this guard, in `if available: cmd += ["-v", voice]`. When `renderable` is
  `False` (true in both the original and the mutant — the mutation only
  touches `available`, not `renderable`), `generate()` returns before ever
  reaching that line.
- `get()` and `pregenerate()`: both unpack `_available` (the underscore
  marking it deliberately discarded) and only branch on `renderable`.
- The `renderable` property reads index `[2]`, never `[1]`.
No external code reads `self._published` or an `.available` attribute either
(`grep -rn "_published\b" src/ tests/` and `grep -rn "\.renderable\b"
src/ tests/` confirm the only external reader is the `renderable` property
itself, used only in the existing `test_a_kokoro_voice_...` test which reads
the property, not the tuple). So when a Kokoro voice pins `renderable=False`,
the value of `available` is unobservable through any path this class or its
callers expose — the mutation is dead code.

## Verification

```
$ cd $TMPDIR/fw-mut-spearcon
$ find src tests -name __pycache__ -exec rm -rf {} +
$ env HOME=$TMPDIR/mut-spearcon-home PYTHONPATH=$TMPDIR/fw-mut-spearcon/src \
      PYTHONDONTWRITEBYTECODE=1 \
      /Users/Nima.Hakimi/Projects/private/sonari/.venv/bin/python -m pytest -q -p no:cacheprovider
1872 passed, 1 skipped, 5 xfailed in 55.33s
```
(baseline was 1866 passed / 1 skipped / 5 xfailed; +6 new tests, 0 failed,
no rerun needed — the documented concurrency flake did not trigger this run)

```
$ git diff 4928ddd -- src | wc -l
0
$ git status --porcelain
(clean)
$ find $TMPDIR/mut-spearcon-home -mindepth 1 | wc -l
0
```

## Commit

`fw/mut-spearcon` @ `6cc3575`:
```
test(mut-spearcon): kill survivors 171 179 184 185 190 209 210 225

Pins path_for's explicit-None-vs-published-sentinel distinction, the
say -v ? parser's continue-past-malformed-lines and Premium-stripping
behavior, the 525 default rate, the exact voice|rate|label key format,
and generate()'s not-short-or-not-renderable guard against a Kokoro
cache with a real label.
```
1 file changed (`tests/test_spearcon.py`, +67), added by name (no `git add -A`).

## Concerns

No mutant revealed an actual bug in `src/sonari/spearcon.py` — every "killed"
mutant is a genuine behavioral divergence caught by a new pin, and every
"equivalent" mutant is dead code by the proofs above (confirmed by direct
hand-application, not merely inferred).

Environmental note (not a source bug, but worth flagging for sibling lanes):
see "Setup notes" above — the shared venv imports `sonari` from a third,
unrelated checkout (`.../claude-tts/src/sonari`) unless `PYTHONPATH` is
pointed at the worktree's own `src/`. The task brief's RUN template omits
this. Any other mutation-gate lane using that template verbatim should verify
`sonari.__file__` resolves inside its own worktree before trusting a kill.
