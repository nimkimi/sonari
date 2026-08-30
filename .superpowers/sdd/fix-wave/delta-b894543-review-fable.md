# Delta review — `b894543` (fable seat: spec conformance, user-audible behaviour, test integrity)

Seat: fable, of a two-seat delta review. Worktree `/Users/Nima.Hakimi/Projects/private/sonari-fixwave`.
Commit under review: `b894543` (parent `8ce9e4f`). Spec for the commit:
`.superpowers/sdd/fix-wave/delta-96f54ea-review.md` findings D-1, D-2 and note N-1.
Read + run only — no edits, no commits in this worktree; scratch worktrees under `$TMPDIR`
(`fable-red` at `8ce9e4f`, `fable-tip` at `b894543`), both removed after; every pytest under a
sacrificial `HOME`, residue checked 0 after every batch.

Note on the branch tip: during this review a docs-only child `5e66158`
("ledger through b894543", `LEDGER.md` +5, nothing under `src/` or `tests/`) landed on
`build/fix-wave`. `git diff b894543 5e66158 --stat` touches only the ledger, so the in-place
suite/collect runs below measured exactly `b894543`'s code.

## VERDICT: **MERGE-READY**

No Critical, no Important. Both new pins are honest — RED at the parent for exactly their
stated reasons, GREEN at the tip, and every mutation of the fix kills its pin (including a
finer-grained one beyond the brief). The tamper audit is empty. Every number D-2 changed in
TEST-MAP.md is independently correct, and the one related row the commit did NOT change became
correct as a side effect. Five note-grade observations, none blocking.

---

## 1. What a user hears differently after this commit — and whether each difference is right

### D-1 (the fifth mover) — one sentence changes, and it stops lying

Driven end to end in both scratch trees with the exact crossed shape (muted B mid
read-through-mute with 2 lines left; identities bound; an OS click into muted C via
`set_os_focus`; ⌃⌘S; click back into B; ⌃⌘W), liveness pinned live:

**At `8ce9e4f` (before):**
```
BEFORE ctrl-cmd-S: B remainder = ['old line 1', 'old line 2']
AFTER  ctrl-cmd-S: speaker = C  B remainder = ['old line 1', 'old line 2']
heard after ctrl-cmd-S-start: ['Resumed.']
>>> ctrl-cmd-W SAID = ['Voice: charlie 3, playing. Keyboard: bravo 1, muted, 2 waiting, 2 unheard. All quiet.']
```

**At `b894543` (after):**
```
BEFORE ctrl-cmd-S: B remainder = ['old line 1', 'old line 2']
AFTER  ctrl-cmd-S: speaker = C  B remainder = []
heard after ctrl-cmd-S-start: ['Resumed.']
>>> ctrl-cmd-W SAID = ['Voice: charlie 3, playing. Keyboard: bravo 1, muted, 4 unheard. All quiet.']
```

Plainly: after a crossed ⌃⌘S-start off a muted read, where-am-I used to say
**"2 waiting, 2 unheard"** about the abandoned session; it now says **"4 unheard"**. That is
the entire audible delta of D-1, and it is right on both edges:

- **"waiting" stops lying.** "Waiting" means deliverable, and I proved nothing could ever
  deliver those two lines even at the parent: driving B's next-prompt re-entry
  (`SET_FOREGROUND(B)` + speak-loop ticks in the gap before FLUSH — the exact I-2 leak shape)
  at `8ce9e4f` gives `LEAKED IN THE GAP = []` — the backstop from `96f54ea`
  (`lifecycle.py:93-94`) already dropped the strand silently at re-entry. So at the parent the
  strand was pure phantom accounting; nothing audible is lost by ending it at the mover.
- **"unheard" stays honest.** 2 + 2 = 4: the two dropped lines were never delivered, their
  history entries stay behind the frozen frontier, still counted unheard and still reachable by
  catch-up/nav. `_end_through_mute` (`host.py:614-619`) drops **only** `through_mute` queue
  items (`remove_where(lambda it: it.through_mute)`) and `_drop_pending` unwinds the
  pending-heard accounting for exactly those — a muted session's ordinary pile, decisions and
  permission asks are untouched. No content loss is possible through this call.
- **Everything else is identical.** The sequence still speaks exactly `['Resumed.']`; the voice
  still lands on C; an in-flight through-mute utterance still finishes (this fork never
  cancelled cross-session speech before either — unchanged, consistent with opus N-5's scope).
- **The everyday un-crossed path is byte-identical.** Driven at both trees: ⌃⌘S-start on the
  muted session mid its own read gives `heard: ['Resumed.'], remainder: [], speaker: B` at both
  parent and tip. The new `voice_leaves` runs after `st.stopped = False`
  (`playback.py:163→170`), so on the started session itself it is a no-op twice over — the
  stream is no longer stopped, and the very next line clears its queue anyway. The comment's
  "no-op in the un-crossed case" claim is true, and structurally so.

### N-1 (single-store publish) — nothing changes in normal operation; a permanent wrong-voice cue class is closed

In steady state a user hears nothing different: same keys, same `-v`, same fallback-to-speech
behaviour (the full suite and all 20 pre-existing spearcon tests agree). What the change
removes is a race whose *audible* consequence was the worst kind — durable: a `sonari voice`
landing inside a render's window could cache a spearcon **keyed under the new voice but spoken
by a different one** (at the parent, driven: rendered with **no `-v` at all** — the system
default voice — under the new voice's key). Because `get()` treats an existing file as a
permanent hit, every later folder cue for that label would replay the wrong voice **forever**,
surviving restarts, until the cache file is deleted or the voice/rate re-keys it. After the
commit, `generate()` snapshots `(voice, available, renderable)` in one `LOAD_ATTR` and keys the
file with the same voice it renders with — the class is gone. The threading story is real:
`set_voice` runs on the speak-loop thread (`host.py:1408-1422` `_apply_spearcon_repoint`,
probing `say -v '?'` off the handler path) while `get()`/`path_for()` run on handler threads
under the daemon lock.

### D-2 — nothing audible; documentation counts only.

### Spec conformance check (⌃⌘S rules in `docs/`)

- **R7 / Fork D2** (`docs/superpowers/specs/2026-06-29-sonari-voice-arbitration-design.md:60,
  :371`): ⌃⌘S-start is a quiet resume — pre-start pile stays behind the frozen frontier, not
  auto-drained, counts as re-engage → flowing. The commit conforms: the dropped through-mute
  remainder's entries stay behind the **abandoned** session's frontier (proved by the 2+2=4
  arithmetic above), the started session's own clear was already ratified
  (`2026-08-28-receipts-design.md:250`), and voice-state handling is untouched.
- **The asymmetric-target rule** (START the navigated-to mute, else STOP the speaker) is
  untouched — the diff adds one call inside the START branch only.
- **One letter-level tension, pre-existing (Note 3):** VA-design §7:404 says "Stop / restart
  never drop queued content … every transcript + marker + queued item survives stop /
  stop-all". Read literally, that sentence was already contradicted by the ratified
  through-mute doctrine this fix wave built (⌃⌘M's BUG-3 drop, the four movers at `96f54ea`,
  the ratified ⌃⌘S-resume queue clear) — the invariant survives in substance (transcripts and
  markers survive; content stays browsable) but "queued item survives" predates `through_mute`.
  This commit extends established practice by one more site; the drift belongs to the spec, not
  to this commit. Likewise the fix-wave plan's line
  (`docs/superpowers/plans/2026-08-30-sonari-fix-wave.md:58` — "remainder inert … dropped at
  its next queue clear") describes the pre-review design that the whole-branch reviews and
  delta review deliberately superseded with "a deliberate move ends the read". No live doc
  forbids ending a muted read on the START fork.
- The `voice_leaves` docstring's five-mover enumeration matches the call-site census exactly:
  `playback.py:170` (⌃⌘S START), `playback.py:306` (crossed ⌃⌘D), `chooser.py:219`,
  `focus.py:115` (⌃⌘J), `navigation.py:136` (crossed nav), plus `lifecycle.py:93-94`'s
  Policy-A/backstop pair.

---

## 2. Test integrity

### RED at `8ce9e4f` — both pins, for exactly their stated reasons

Scratch worktree `git worktree add --detach $TMPDIR/fable-red 8ce9e4f`, the two tip test files
copied over (`git show b894543:tests/... >`), pins run under sacrificial HOME:

```
FAILED tests/test_muted_read_gestures.py::test_crossed_stop_session_start_off_a_muted_read_ends_the_read
       - AssertionError: assert ['old line 1', 'old line 2'] == []
FAILED tests/test_spearcon.py::test_generate_renders_one_published_snapshot_across_a_mid_flight_set_voice
       - AssertionError: the render dropped the -v it was keyed under:
         say -r 525 -o .../f89a149daf8d2606.aiff.<pid>-0.part backend && mv ...
2 failed in 0.12s
```

The D-1 pin dies on the stranded remainder; the N-1 pin dies on a render with **no `-v` flag at
all**, keyed under `f89a…` — the af_heart key it never spoke (the second assertion,
`samantha_path in script`, would fail too; pytest stops at the first). Both are assertion
failures, not import/collection errors.

**Import-path trap checked:** the venv's editable install points at
`…/claude-tts/src` (a symlink to the main repo), so a bare `python -c "import sonari"` imports
the WRONG tree — but `tests/conftest.py:8-10` inserts the scratch tree's own `src/` at
`sys.path[0]` before any test import, and I verified `sonari.spearcon.__file__` resolves to
`/private/tmp/claude-501/fable-red/src/sonari/spearcon.py` under that insertion. The observed
base behaviour (no `-v`; stranded remainder) is consistent only with `8ce9e4f` source. RED is
sound.

### GREEN at `b894543`

Both pins pass in the tip scratch tree (`2 passed in 0.11s`), and in the full suite.

### Mutations — every one kills its pin

| mutation | scope | result |
|---|---|---|
| **A** — delete only the `voice_leaves(...)` call line in `on_stop_session` (docstring/comment kept) | `playback.py` | D-1 pin **dies on the remainder assertion** (`['old line 1','old line 2'] == []` at test line 564) — and notably NOT on `speaker() == "C"`, which still passes after the revert, so the pin's kill is the substance, not the scaffolding |
| **B** — full revert of the single-store publish (`git show 8ce9e4f:src/sonari/spearcon.py` over the tip copy; the N-1 change is the whole spearcon diff, so this is the required "revert the single-store publish" and near-equivalent to the RED probe — both were run as asked) | `spearcon.py` | N-1 pin **dies** on the missing `-v` |
| **C** (beyond the brief) — keep the single `_published` store, but move `generate()`'s snapshot to AFTER the `mkdir` | `spearcon.py` | N-1 pin **dies** — it polices the reader seam itself, not just the base file layout |

Neither pin is hollow. Source restored (`git checkout --`, `0 dirty src files`) after each.

### Judgement on the `_StraddledDir` scaffolding — legitimate, and here is why

The N-1 pin drives the race by substituting `cache._dir` with an object whose `mkdir()` calls
`set_voice("af_heart")` before delegating to the real directory. My judgement: **a legitimate
deterministic stand-in for the real interleave**, not a test proving its own scaffolding.

- The injection point is a real seam: `generate()` genuinely calls `self._dir.mkdir` between
  its snapshot read and its command build, and `mkdir` is a GIL-releasing syscall — the widest
  real window in the function, exactly where a speak-loop-thread `set_voice` can complete in
  full while a handler thread sits inside `generate()`. The docstring's claim matches the code.
- `SpearconCache` takes no locks, so a same-thread reentrant `set_voice` at that point is
  behaviourally indistinguishable from the cross-thread landing it models — the interpreter
  state `generate()` observes afterwards is identical either way.
- Everything else in the path is real: `__truediv__` delegates to the real `tmp_path`, the
  produced `Path`, key, and `sh -c` script are the production ones; only the injected
  side-effect is fake.
- It fails at the parent for the genuine torn-read reason (a render spawned with no `-v` under
  a key it never spoke) and dies under mutation C, which changes nothing about the scaffolding
  and only moves the reader's snapshot.
- One scope caveat, worth stating: the pin covers **reader-side** snapshot coherence. The
  writer-side tear N-1 also described (three sequential `STORE_ATTR`s in the old `set_voice`)
  is not directly drivable without bytecode-level tricks; the same single-store fix eliminates
  both, and the pin kills the fix's revert, so the writer side is covered transitively.

### Tamper audit — empty

```
git diff --numstat 8ce9e4f b894543 -- tests/
18  0  tests/test_muted_read_gestures.py
39  0  tests/test_spearcon.py
```

Zero deleted lines; both hunks are pure end-of-file appends (`@@ -544,3 +544,21 @@`,
`@@ -306,3 +306,42 @@`). No pre-existing assertion, test body, or docstring was touched.
**Tamper list: none.**

---

## 3. D-2 recount — every changed number independently verified

`pytest --collect-only` in the fixwave worktree (code = `b894543`), sacrificial HOME:

| number the commit changed | claimed | measured | verdict |
|---|---|---|---|
| header total (`TEST-MAP.md:12`) | 1870 collected (1865 passed + 5 xfailed) | **1870** node ids | ✓ |
| header skip note | module-level `test_kokoro.py` skip excluded from collect count | 1870 = 1865+5 exactly; the skip contributes 0 collected functions | ✓ |
| doctor cluster (`:99`) | 80 | 18+3+2+6+5+24+3+4+9+6 = **80** | ✓ |
| `test_doctor_speech_path` share (`:103`) | 24 of 80 (30%) | **24**; 24/80 = 30% | ✓ |
| audible-half row (`:128`) | ~33 | 3+6+3+21 = **33** | ✓ (see Note 2) |

Unchanged rows checked for the same class of error:

- `test_queue.py` **28** ✓, `test_keymap.py` **48** ✓, keepalive cluster **51** ✓,
  `test_keepalive_wiring.py` **11** ✓.
- **The muted cluster row (`:49`, claims 60) — deliberately unedited, and now correct.** At the
  parent it was wrong (actual 59: 5+5+26+23, per D-2). This commit's one new muted-gesture test
  makes the actual count 5+5+26+**24** = **60** — the unedited row became right as a side
  effect. Recorded here so a future recount doesn't "correct" it back to 59.
- The suite line matches the header: **1865 passed, 1 skipped, 5 xfailed** (below).

---

## 4. Suite and hygiene

```
HOME=$TMPDIR/fable-sac-suite PYTHONDONTWRITEBYTECODE=1 \
  /Users/Nima.Hakimi/Projects/private/sonari/.venv/bin/python -m pytest -q -p no:cacheprovider
1865 passed, 1 skipped, 5 xfailed in 55.91s
```

Exactly the author's counts, at baseline speed despite the mutation fleets grinding. The known
flake (`test_concurrency_guards.py::test_stress_no_lost_duplicated_or_resurrected_item`) passed
in-suite — no rerun needed. `find "$SAC" -mindepth 1 | wc -l` = **0** after every pytest batch
(both sacrificial HOMEs). `scripts/gen_docs.py --check` exit **0**. Both scratch worktrees
removed; the fixwave worktree left clean (this review file excepted, per the brief).

Structural safety of the `renderable` property: `grep -rnE '\.renderable\s*=[^=]' src/ tests/`
finds **no attribute assignment anywhere** — the setterless property cannot break any caller;
all external uses (`host.py`, tests) are reads.

---

## 5. Findings

### Note 1 — `pregenerate` is still a multi-read consumer of `_published`
`src/sonari/spearcon.py:189-195`. It reads `self.renderable` (one snapshot) then
`self.path_for(label)` (a second, per label) instead of taking one triple and passing the voice
through. **Benign**: `generate()` re-snapshots internally, so a `set_voice` landing mid-loop can
never produce a wrong-voice file — worst case a redundant render or a skipped pre-gen (which
`get()` repairs on first miss). Suggested fix, for symmetry only: snapshot once at the top and
call `self.path_for(label, voice)` / skip via that snapshot. Not blocking.

### Note 2 — the "(audible half)" qualifier on the `test_spearcon.py` row is now a whole
`TEST-MAP.md:128`. The row's ~33 is exact only when ALL 21 of `test_spearcon.py`'s tests are
counted (3+6+3+21 = 33), and no other TEST-MAP row counts any part of `test_spearcon.py` — so
"(audible half)" is a stale qualifier, not a partition. Pre-existing wording; the commit's +1
kept the arithmetic honest. Suggested fix: drop "(audible half)" or re-word to "(whole file)".

### Note 3 — VA-design §7's "every queued item survives stop" predates `through_mute`
`docs/superpowers/specs/2026-06-29-sonari-voice-arbitration-design.md:404`. The letter of
"Stop / restart never drop queued content … every transcript + marker + queued item survives"
is contradicted by the now-ratified through-mute doctrine (⌃⌘M's drop, the five movers, the
⌃⌘S-resume clear) that this commit completes. The substance (transcripts + markers survive;
content stays browsable) still holds. Pre-existing doc drift, not this commit's defect.
Suggested fix: one reconciliation sentence in §7 scoping the guarantee to non-`through_mute`
items (replayed history never re-queues; its entries persist behind the frontier).

### Note 4 — the muted-cluster TEST-MAP row healed without an edit
`TEST-MAP.md:49`. Wrong at the parent (claimed 60, actual 59), correct at the tip (actual 60)
because the D-1 pin added one test to `test_muted_read_gestures.py`. Recorded so the number's
history is legible; no action needed.

### Note 5 — the docstring's count word doesn't match its own list
`src/sonari/daemon/features/playback.py:14-18`. "every one of the five deliberate movers:" is
followed by SIX gestures (⌃⌘J, chooser commit, crossed nav, crossed ⌃⌘D, ⌃⌘S START, Policy-A
voice take). Coverage is right — the enumeration matches the call-site census exactly — the
count is only consistent if Policy-A is excluded from "deliberate movers" (opus D-1's counting,
carried forward). Wording only. Suggested fix: "five deliberate movers … plus the Policy-A
voice take", or say "six".

---

## 6. Structured summary

- Seat: fable. Verdict: **MERGE-READY** (0 Critical, 0 Important, 0 Minor, 5 Notes).
- Suite: `1865 passed, 1 skipped, 5 xfailed in 55.91s`; HOME residue 0; gen_docs --check exit 0.
- RED verified: both pins fail at `8ce9e4f` for their stated reasons (stranded
  `['old line 1','old line 2']`; render with no `-v` keyed under a voice it never spoke), pass
  at `b894543`; mutations A (voice_leaves call deleted), B (single-store publish reverted) and
  C (snapshot moved after mkdir) each kill their pin.
- Tamper audit: empty — 0 deleted test lines, both hunks end-of-file appends.
