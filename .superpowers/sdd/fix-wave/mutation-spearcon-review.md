# Mutation-survivor review — group "spearcon"

Independent reviewer. Worktree `$TMPDIR/fw-mut-spearcon`, base `4928ddd`, branch
`fw/mut-spearcon` (tip `6cc3575`). Read + run only — no edits, no commits; every
mutant applied below was hand-reverted (`git checkout -- src`) before the next step,
and the worktree finishes this review byte-identical to `6cc3575`.

## VERDICT: **PASS**

All 8 claimed kills independently reproduced (5-item teeth-triple + 3-item hollow
scan — together covering every "killed" id in the report, not just the required 8).
All 5 "equivalent" claims independently re-derived and agreed, on source reasoning,
a whole-repo grep for external readers, and a differential full-file test run per
mutant. Diff is tests-only and purely additive (0 deleted lines) — no tamper
surface exists. Full suite reproduces the reported line exactly. One environmental
gotcha surfaced and was worked around (see §4); one Note-grade documentation-drift
finding (§5), not blocking.

---

## 1. Diff scope

```
git diff 4928ddd...fw/mut-spearcon --stat
 tests/test_spearcon.py | 67 ++++++++++++++++++++++++++++++++++++++++++++++++++
 1 file changed, 67 insertions(+)
```

Tests-only, single file, no new file added — no TEST-MAP row is owed under the
brief's rule ("plus a TEST-MAP row if a file was added"). See §5 for a pre-existing
count this branch made stale without being asked to touch it.

## 2. Teeth triple (5 ids, spread across the range)

Base PASS confirmed first: `tests/test_spearcon.py` — **27 passed** on unmodified
`6cc3575`. Each id below: mutant applied (from the id's patch, or by hand where the
patch's context had drifted — see note) → named test **FAILED** → `git checkout --
src` → **PASSED** again.

| id | mutation | named test | mutant | revert |
|---|---|---|---|---|
| 171 | `_PUBLISHED = object()` → `= None` | `test_path_for_explicit_none_voice_keys_system_default_not_published` | FAILED — `assert .../0d0f...aiff != .../0d0f...aiff` (both sides collapse to the published path) | PASSED |
| 184 | `.replace("(Premium)","")` → `.replace("XX(Premium)XX","")` | `test_voice_availability_matches_premium_bare_name` | FAILED — `assert False is True` | PASSED |
| 190 | `rate: int = 525` → `= 526` | `test_default_rate_is_525` | FAILED — `assert '-r 525' in '...-r 526...'` | PASSED |
| 209 | `"{0}\|{1}\|{2}".format(...)` → `"XX{0}\|{1}\|{2}XX".format(...)` | `test_key_uses_exact_pipe_delimited_voice_rate_label_format` | FAILED — hash mismatch, wrong path | PASSED |
| 225 | `not short or not renderable` → `not short and not renderable` | `test_generate_on_unrenderable_cache_never_spawns_even_with_a_label` | FAILED — `assert [['sh','-c','say -r 525 -o ...']] == []` (spawned on a Kokoro cache) | PASSED |

All five match the implementer's per-id claim exactly, including the assertion text.

**Patch-context drift, id 190 only.** `190.patch`'s hunk context (`class
SpearconCache:` immediately followed by `def __init__`) predates commit `a71a6d7`
("fix(review): a muted read also ends when the dead speaker releases the voice"),
which added the class's docstring — a commit that is itself an ancestor of base
`4928ddd` (`git log`: `4928ddd` ← `046f9b9` ← `a71a6d7` ← …). So the mutation
*patches* directory is stale relative to the group's own base for this one id;
`git apply` refuses it (`patch does not apply`). This is a pre-existing artifact of
the mutation-gate pipeline, not something this implementer touched or could have
fixed from inside a tests-only branch. I applied the same one-line semantic change
(`rate: int = 525` → `526`) by hand at its current line (91) and it reproduced the
implementer's exact reported failure. Flagging for whoever owns the patches
directory; not a finding against this branch.

## 3. Hollow scan (3 further "killed" ids)

| id | mutation | pin | result |
|---|---|---|---|
| 179 | malformed-line `continue` → `break` | `test_voice_availability_keeps_scanning_past_a_malformed_line` | FAILED under the mutant — `assert False is True` (not hollow) |
| 185 | `.replace("(Premium)","")` → `.replace("(Premium)","XXXX")` | `test_voice_availability_matches_premium_bare_name` | FAILED under the mutant — `assert False is True` (not hollow) |
| 210 | `voice or ""` → `voice or "XXXX"` | `test_path_for_explicit_none_voice_keys_system_default_not_published` (2nd assertion) | FAILED under the mutant — hash mismatch (not hollow) |

Combined with §2, **all 8 of the report's "killed" ids** were independently
reproduced (not just the minimum 5+3). None hollow.

### A methodology note worth recording

Mid-triple (id 190, first pass) I hit a real false signal: after `git checkout --
src` the file's text was back to `525`, `git status --porcelain` was clean, yet the
named test still failed with `-r 526` in the command line. Cause: `git checkout`
gave the reverted file the *same whole-second mtime* as the `.pyc` CPython had just
written for the mutant version, so Python's default mtime-based bytecode
invalidation treated the stale `.pyc` as current and reused the mutant's compiled
code. `find src tests -name __pycache__ -exec rm -rf {} +` before every phase (plus
`-p no:cacheprovider`) made the signal honest again, and id 190's triple was
re-run clean (§2 above reports the clean run). I re-verified every subsequent id
with this discipline. This is exactly the class the owner's own
`mutation-harness-false-verdicts.md` memory warns about — recorded here as
independent confirmation from a second lane, not a defect in this branch (nothing
in the branch's own suite run was affected; a normal `pytest -q` full-suite
invocation, which I also ran clean in §6, recompiles unconditionally on that scale
and was never at risk).

## 4. Equivalence re-derivation (all 5 claims)

**174** — `line.split("#", 1)[0]` → `line.split("#", 2)[0]`. Agree, independently
confirmed empirically:
```
python3: for s in ['a#b#c','noHash','x#','#y','a#b#c#d#e']:
  s.split('#',1)[0] == s.split('#',2)[0] == s.split('#',10)[0]   for every s
```
`str.split(sep, maxsplit)[0]` is the text before the first `sep` for any
`maxsplit >= 1` — `maxsplit` only bounds splits to the *right* of index 0. No input
can make the two forms disagree at `[0]`. Genuinely equivalent, and it isn't an
audible-string case: this reshapes how a `say -v ?` listing line is tokenized
before comparison, never a string sonari speaks.

**193 / 194 / 195** — `self._published`'s `__init__`-time placeholder value
(`(None, True, True)`, `(None, False, False)`, and bare `None`, respectively).
Agree. `__init__` is:
```python
self._published = (None, False, True)   # <- the three mutated lines
self.set_voice(voice)                    # <- unconditional, next line, no read between
```
`set_voice` never reads `self._published` (confirmed by re-reading its body — it
only computes a fresh `(voice, available, renderable)` and stores it) and no other
code runs between the two statements — `self` cannot escape `__init__` to another
thread before it returns, so nothing can observe the placeholder. Grepped the whole
tree (`src/`, `tests/`) for `_published` and `.renderable`: every direct read of
`_published` is inside `spearcon.py` itself, at the four documented sites (plus two
test *names* that merely contain the word "published" as English, not an access).
`.renderable` (the public property) does have three genuine external reads —
`tests/test_spearcon.py:270,275,412` (`assert cache.renderable is False/True`) — but
all three run against a fully-constructed cache, strictly after `__init__` (and its
unconditional `set_voice` call) has returned, so they read the *published* triple's
slot `[2]`, never the `__init__`-time placeholder these three mutants touch.
Verified `self._published = None` (195) is likewise never dereferenced as `None[i]`
before the overwrite. Also ran the **full** `test_spearcon.py` (not just the
report's target test) with each of the three mutants applied — 27/27 passed
unchanged in all three cases, i.e. nothing in the existing suite's coverage can
distinguish any of the three placeholder values either. Agree: dead stores, no
counter-test exists.

**201** — Kokoro branch: `renderable, available = False, False` → `False, True`.
Agree. `available`'s only three readers are `get()`, `pregenerate()` (both discard
it as `_available`) and `generate()`, which reads it but only *after*
`if not short or not renderable: return None`. The kokoro branch's `renderable` is
pinned `False` and is **not** touched by this mutation, so `generate()` always
returns before the mutated `available` value could matter, for every kokoro voice,
regardless of `short`. Traced the actual runtime consumer too:
`src/sonari/daemon/host.py` calls only `.get(folder)` and `.set_voice(voice)` on
the cache — never touches `_published`, `available`, or `renderable` directly. Full
`test_spearcon.py` run with the mutant applied: 27/27 unchanged. Agree: unreachable,
no counter-test exists.

No equivalence claim here touches a user-audible string or a safety flag — all
five concern internal parsing-invariance or dead/unreachable state, verified above
rather than waved through on "it's only a string."

## 5. Tamper audit

```
git diff 4928ddd...fw/mut-spearcon -- 'tests/*'
```
67 insertions, **0 deletions** (confirmed both via `--stat` in §1 and by reading
the full diff — every changed line is a `+`, appended after the pre-existing file's
last line). No pre-existing assertion, docstring, or test body was touched. Nothing
to audit for weakening.

**Note (not blocking):** `TEST-MAP.md:128` lists the row `test_voiceout_direct.py`,
`test_voiceout_routing.py`, `test_voice_per_utterance.py`, `test_spearcon.py` with
count **33**. Actual current count (`grep -c '^def test_'` across the four files):
3 + 6 + 3 + 27 = **39** — stale by exactly the 6 tests this branch added (33 was
correct before them: 3+6+3+21). The task brief's TEST-MAP rule ("a row if a file
was added") wasn't triggered here since no file was added, so this isn't a
violation of this review's checklist — flagging only because this codebase visibly
tracks count freshness elsewhere on this branch (a recent commit is titled
`docs(test-map): correct four counts this branch never touched`).

## 6. Full suite

Environment note, confirmed independently (matches the implementer's flagged
concern): the shared venv's editable `sonari` install resolves to a **third**
checkout —
```
cat .venv/.../__editable__.sonari-0.5.0.pth  ->  /Users/Nima.Hakimi/Projects/private/claude-tts/src
```
— which is a symlink (`claude-tts -> .../projects/private/sonari`, lower-case
`projects`) to the **main** `sonari` repo, not this worktree. Without
`PYTHONPATH=<worktree>/src` prepended, `import sonari` silently resolves outside
the worktree and every mutant/revert step above would have been invisible. Used
`PYTHONPATH="$TMPDIR/fw-mut-spearcon/src"` throughout and verified
`sonari.__file__` resolves inside the worktree before every phase.

```
SAC="$TMPDIR/rv-mut-spearcon"; mkdir -p "$SAC"
HOME="$SAC" PYTHONPATH="$TMPDIR/fw-mut-spearcon/src" python3 -m pytest -q
1872 passed, 1 skipped, 5 xfailed in 55.95s
```

Matches the implementer's reported line exactly. The known concurrency flake
(`test_concurrency_guards.py::test_stress_no_lost_duplicated_or_resurrected_item`)
did not trigger — passed in-suite.

```
find "$SAC" -mindepth 1 | wc -l   ->  0     (sacrificial-HOME residue)
git status --porcelain            ->  (clean)
find . -name '*.orig' -o -name '*.rej'   -> (none)
git ls-files | grep -i pycache    -> (none tracked)
```

Worktree left byte-identical to `6cc3575` (this review's own scratch `__pycache__`
directories were removed before the final `git status`).

---

## 7. Summary for the ledger

- 8/8 killed ids independently reproduced (teeth-triple 5 + hollow-scan 3, no
  overlap needed — full coverage of the report's kill list).
- 5/5 equivalence claims independently re-derived and agreed; none hollow, none
  touch audible output.
- 0 tampered assertions (diff is purely additive).
- Suite: 1872 passed, 1 skipped, 5 xfailed, 0 failed — reproduced exactly.
- 0 residue, clean tree, no `.orig`/`.rej`, no tracked `__pycache__`.
- Not blocking: `190.patch`'s stale context (pipeline artifact, not this branch's
  fault); `TEST-MAP.md:128` count stale by 6 (this branch's own addition, outside
  this review's required checklist).

**PASS — merge-ready as a mutation-gate result.**

### Findings (ranked)

1. **Important — wave-level, not a spearcon-branch defect.** The shared venv's
   editable `sonari` install resolves outside every fix-wave worktree (to the main
   `sonari` repo via a `claude-tts -> sonari` symlink). The task brief's RUN
   template (HOME override only) silently imports the wrong tree, making every
   hand-applied mutant invisible and every kill verification meaningless. This
   lane and the implementer both independently found and worked around it
   (`PYTHONPATH=<worktree>/src` prepended, `sonari.__file__` verified in-worktree
   before every phase). Flagging Important rather than Critical because it did not
   corrupt *this* group's verdict — but any sibling mutation-gate lane that ran the
   brief's template verbatim, without an equivalent check, may have produced false
   "killed" verdicts and should be asked to confirm.
2. **Minor.** `TEST-MAP.md:128`'s combined-row count is stale by 6 (33 → should be
   39) after this branch's 6 new tests — outside this review's required checklist
   (no new file was added) but worth a follow-up docs commit.
3. **Note.** `hunks/patches/190.patch`'s context predates commit `a71a6d7` (which
   added `SpearconCache`'s class docstring, itself an ancestor of base `4928ddd`),
   so `git apply` refuses it. Applied the same one-line semantic change by hand;
   reproduced the implementer's exact claimed failure. Pipeline artifact, not this
   branch's fault.
4. **Note.** Mid-review this lane independently reproduced a stale-`.pyc`
   mtime-collision false signal (id 190, first pass) — confirms the exact class the
   owner's `mutation-harness-false-verdicts.md` memory documents. Handled by
   clearing `__pycache__` before every apply/revert phase; all reported results
   above are from the clean re-run.
