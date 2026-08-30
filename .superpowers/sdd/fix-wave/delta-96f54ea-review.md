# Delta review — `96f54ea` (the whole-branch-review answer commit)

Seat: opus delta reviewer. Worktree `/Users/Nima.Hakimi/Projects/private/sonari-fixwave`
(tip `8ce9e4f` = `96f54ea` + a docs-only commit; `git diff --stat 96f54ea 8ce9e4f -- src/ tests/`
is empty, so everything below is measured against the fix's own source).
Base for every RED/before measurement: `49f81d2`.
Read + run only — no edits, no commits, nothing touched under `~/.sonari` or `~/.claude`.
All scratch under `$TMPDIR/dr-*`; sacrificial `HOME` on every run.

## VERDICT: **MERGE-READY**

Five of the six findings are CLOSED, verified by driving the original repros before and after.
One (fable Minor 1) is **partially closed** — a fifth deliberate mover was missed — but the
residue is exactly the class fable itself ruled non-blocking: a wrong number in one ⌃⌘W
readout, **nothing speaks**. Three note-grade items, including three residual TEST-MAP
miscounts in the very rows this commit refreshed.

| Finding | Status |
|---|---|
| opus **I-1** (BLOCKER) spearcon first-token voice match | **CLOSED** |
| opus **I-2** stranded remainder resumes on SET_FOREGROUND | **CLOSED** |
| opus **M-1** torn `set_voice` publish | **substantially closed**, residual note N-1 |
| opus **M-2** neural-probe raise → second probe | **CLOSED** |
| fable **Minor 1** phantom unheard/waiting count | **PARTIALLY CLOSED** → finding D-1 (Minor) |
| fable **Minor 2** TEST-MAP counts | **substantially closed** → finding D-2 (Note) |

---

## 1. Finding-by-finding

### I-1 (BLOCKER) — spearcon voice availability — **CLOSED**

`src/sonari/spearcon.py:41-64`. The parser now mirrors
`src/sonari/platform/macos/tts.py:133-159` (`_parse_listing`).

Byte-compare of the rule, statement by statement:

| step | `tts._parse_listing` | `spearcon._voice_is_available` |
|---|---|---|
| strip sample | `line.split("#", 1)[0].rstrip()` | `line.split("#", 1)[0]` |
| tokenize | `.split()` | `.split()` |
| guard | `if len(parts) < 2: continue` | identical |
| name | `" ".join(parts[:-1])` | identical |
| bare | `.replace("(Premium)","").replace("(Enhanced)","").strip()` | identical |
| compare | returns `bare` | `want in (name.lower(), bare.lower())` |

The `rstrip()` difference is immaterial — `str.split()` already discards trailing whitespace.
The only real divergence is the extra tolerance for the **qualified** form (see N-2).

**Empirical closure, against the real `say -v '?'` on this Mac (185 voices):**

```
voices listed: 185
'Voice 1'            -> True      (False at 49f81d2 — the reported defect)
'Eddy (English (US))'-> True
'Bad News'           -> True
'Samantha'           -> True
'Nonexistent Voice'  -> False
parse_listing bare names NOT matched by spearcon: 0  []
```

Every one of the 185 names `MacTtsBackend().list_voices()` reports now passes the spearcon
check — the two parsers agree on the whole real corpus, which is the strongest form of the
"mirror `_parse_listing`" claim. `-v` is no longer silently dropped, so the configured main
voice actually reaches the render (`spearcon.py:155-156`).

RED-verified at `49f81d2`: both new spearcon tests fail there
(`assert _voice_is_available('Voice 1', lister) is True` → False;
`assert "-v 'Voice 1'" in calls[0][2]` → the command line has no `-v` at all).

### I-2 — stranded through-mute remainder speaks on the SET_FOREGROUND/FLUSH gap — **CLOSED**

Re-driven exactly as the opus seat drove it: the strand is produced by the chooser's
**commit-onto-muted RELEASE** (`chooser.py:227`, `set_speaker(None)` — not a `focus()` move),
then `SET_FOREGROUND` lands on one socket, the speak loop ticks, `FLUSH` arrives on the next
(`hooks_entry.py:93-101`).

**At `49f81d2` (before):**

```
read in progress; B remainder = ['B old line 1', 'B old line 2']
after chooser commit-onto-muted: speaker = None workspace = A
B remainder now                = ['B old line 1', 'B old line 2']
after SET_FOREGROUND: speaker = B  B.stopped = True
SPOKEN IN THE GAP              = ['B old line 1', 'B old line 2']
>>> LEAKED THROUGH THE MUTE    = ['B old line 1', 'B old line 2']
```

**At `96f54ea` (after):**

```
read in progress; B remainder = ['B old line 1', 'B old line 2']
after chooser commit-onto-muted: speaker = None workspace = A
B remainder now                = []                <-- ended by chooser.py:219
after SET_FOREGROUND: speaker = B  B.stopped = True
SPOKEN IN THE GAP              = []
>>> LEAKED THROUGH THE MUTE    = NONE
```

Closed twice over: the chooser's `voice_leaves` (`chooser.py:219`) prevents the strand from
forming at all, and `lifecycle.py:94-95` backstops any strand produced elsewhere. Both halves
matter — D-1 below reaches the daemon only through the backstop.

### M-1 — torn `set_voice` publish — **substantially closed** (residual: N-1)

`spearcon.py:113`. The dominant term is genuinely gone: the blocking `say -v '?'` probe
(~350 ms, 5 s worst case) now completes **before** any store, so the window shrank from
hundreds of milliseconds of I/O to a few adjacent bytecodes. That was the whole practical
risk. Residual imprecision is recorded as N-1.

### M-2 — "neural probed once per run" on the raising path — **CLOSED**

`cli/doctor.py:360-372`.

Healthy path is byte-equivalent: with `neural_exc is None` the old
`if neural_enabled and neural_exc is None:` and the new `elif neural_enabled:` select the same
branch with the same body. Nothing else in the function changed.

Raising path, driven by the new test (green in the suite, RED at `49f81d2` with
`assert rows["voice"][0] is True` → `assert False is True`):

- `rows["voice"][0] is True` — the voice row fails open, restoring `main`'s behaviour.
- `rows["neural voices"]` is still `(False, "error: uv hiccup")` — the error is reported once,
  in the row that owns it.
- `calls == []` — `kp.neural_healthy` is never invoked, so the second venv spawn the memo
  exists to avoid is gone.

Scope check: `neural_ok` is consulted only inside `_voice_row`'s
`if kokoro.is_kokoro_voice(voice)` branch (`doctor.py:172-179`), so the `True` fail-open cannot
affect a native-voice configuration.

### fable Minor 1 — phantom "waiting" count — **PARTIALLY CLOSED**

The primary path fable drove — mid read-through-mute on a muted session, ⌃⌘J away, chooser
back, then ⌃⌘W — is **closed**. Re-driven end to end (muted B mid-read with 3 lines left, ⌃⌘J
to live A, chooser commit back onto B, ⌃⌘W):

**At `49f81d2` (before):**

```
mid read-through-mute; B remainder = ['B old line 1', 'B old line 2', 'B old line 3']
heard after ctrl-cmd-J             = ['Jumping to alpha. Bring it forward to type.', 'A needs an answer now']
speaker = A   B remainder          = ['B old line 1', 'B old line 2', 'B old line 3']
heard after chooser-back           = ['bravo.', <crossing prelude>, 'Hold the chord and tap Tab to browse. …']
B remainder                        = ['B old line 1', 'B old line 2', 'B old line 3']
>>> ctrl-cmd-W SAID = 'Voice: alpha 2, playing. Keyboard: bravo 1, muted, 3 waiting, 2 unheard.'
```

**At `96f54ea` (after):**

```
mid read-through-mute; B remainder = ['B old line 1', 'B old line 2', 'B old line 3']
heard after ctrl-cmd-J             = ['Jumping to alpha. Bring it forward to type.', 'A needs an answer now']
speaker = A   B remainder          = []                <-- ended by focus.py:115
heard after chooser-back           = ['bravo.', <crossing prelude>, 'Hold the chord and tap Tab to browse. …']
B remainder                        = []
>>> ctrl-cmd-W SAID = 'Voice: alpha 2, playing. Keyboard: bravo 1, muted, 5 unheard.'
```

The phantom "3 waiting" is gone, and nothing else about the jump or the landing changed — the
same two lines are heard on the way out, the same landing cue on the way back.

**On the 2 → 5 unheard shift: that is the fix working, not a new bug.** The three dropped lines
were never delivered, so they stay behind the history frontier and are still counted as
unheard (2 + 3 = 5) — and still browsable via catch-up and nav, exactly as fable noted ("no
lost content"). The number that was lying is the one that went away: "waiting" means
deliverable, and those three items could never be delivered by any path. After the fix both
numbers are honest — nothing is claimed to be queued, and the content is still accounted for
as unheard.

What remains open is a **different** mover, recorded as D-1.

---

## 2. Findings

### D-1 (MINOR, not blocking) — a fifth deliberate mover still strands a muted read

`src/sonari/daemon/features/playback.py:163` (`on_stop_session`, the START branch).

The commit's own doctrine — "a deliberate move that takes the voice OFF a muted read ends the
read" — is applied at every `sessions.focus()` site and at `set_foreground()`. It is **not**
applied at `on_stop_session`'s start branch, which takes the voice with a bare
`sessions.set_speaker(fg)`:

```python
st.stopped = False
ctx.host.voice_state = "flowing"
sessions.set_speaker(fg)          # <-- takes the voice off whatever was reading
ctx.host._drop_pending(st.queue.clear())   # clears fg's queue, not the old speaker's
```

Reachable through the ordinary crossed shape the branch was written for (its own comment:
"a chooser commit onto a mute leaves workspace=muted, speaker=active"): the keyboard is on a
muted C while the voice is still reading muted B. `fg` resolves to C, and B's remainder is
abandoned.

Driven with real gestures (a click via `set_os_focus`, then ⌃⌘S) — **identical before and
after `96f54ea`**:

```
mid read-through-mute; B remainder = ['B old line 1', 'B old line 2']
after the click: speaker = B  workspace = C
after crossed ctrl-cmd-S-start: speaker = C
B remainder (STRANDED?)            = ['B old line 1', 'B old line 2']   <-- both commits
```

and the phantom count is audible (C2, click back into B, then ⌃⌘W) — again identical before
and after:

```
>>> ctrl-cmd-W SAID = 'Voice: charlie 2, playing. Keyboard: bravo 1, muted, 2 waiting, 2 unheard.'
```

Two lines nothing can ever deliver, counted as "waiting".

**It cannot speak.** The re-entry path that made this leak at base is closed by the commit:

| | `49f81d2` | `96f54ea` |
|---|---|---|
| `SET_FOREGROUND(B)` + tick | `['B old line 1', 'B old line 2']` | `[]` |
| LEAKED | `['B old line 1', 'B old line 2']` | **NONE** |

So the severity is exactly fable Minor 1's own: "a wrong number in one readout; no lost
content". Not blocking — but fable Minor 1 must be recorded as **partially** closed, not
closed, and the four-mover enumeration in `voice_leaves`'s docstring
(`playback.py:12-14`) is incomplete as written.

**Concrete fix** — one line, the same idiom, immediately before `playback.py:163`:

```python
voice_leaves(ctx.host, sessions.speaker())   # a muted read ends when the voice leaves it
sessions.set_speaker(fg)
```

Safe in the non-crossed case (`speaker() == fg`): the very next line clears `fg`'s queue
anyway, so the call is a no-op there. Pin it in `tests/test_muted_read_gestures.py` with the
crossed ⌃⌘S-start shape above; update the docstring's mover list to five.

### D-2 (NOTE) — three residual miscounts in the TEST-MAP rows this commit refreshed

fable Minor 2 asked for a recount. Three of the six refreshed rows are right, three are not.

| row | claimed | actual (`--collect-only`) |
|---|---|---|
| `test_queue.py` (`:123`) | 28 | **28** ✓ |
| `test_keymap.py` (`:164`) | 48 | **48** ✓ |
| keepalive cluster (`:87`) | 51 | **51** ✓ |
| `test_muted_*` cluster (`:49`) | **60** | **59** (5 + 5 + 26 + 23) ✗ |
| doctor cluster (`:96`) | **~77** | **80** (18+3+2+6+5+24+3+4+9+6) ✗ |
| header total (`:12`) | **1869** "(`pytest --collect-only`)" | **1868** ✗ |

The header one is a metric mix-up worth stating precisely: `--collect-only` reports **1868**
node ids. The extra unit in "1863 passed + 1 skipped + 5 xfailed" is a **module-level**
collection skip —

```
SKIPPED [1] tests/test_kokoro.py:5: could not import 'numpy': No module named 'numpy'
```

— which contributes **zero** collected test functions, so it must not be added to a
collect-only count. The accurate sentence is *1868 collected (1863 passed + 5 xfailed), plus
one module-level skip*.

The `~`-marked cluster rows carrying "(nav half)" / "(audible half)" qualifiers are
deliberately partial and not mechanically checkable; they are excluded above.

Documentation only. Not blocking.

---

## 3. Notes

- **N-1 — `set_voice`'s "one assignment" is three stores, `_voice` first.**
  `spearcon.py:113`. The comment says "all three fields together" and names the state it
  prevents: "(new voice, old availability) … a wrong-voice file cached for good". `dis` on the
  compiled method shows what actually ships:
  `STORE_ATTR ['_voice', '_voice_available', 'renderable']` — `_voice` **first**, which is the
  order opus explicitly advised against ("assign `_voice` LAST"). Between store 1 and store 2 a
  reader observes exactly (new voice, old availability); `_key` includes `self._voice`
  (`spearcon.py:117`), so such a reader keys the file under the NEW voice and renders it
  WITHOUT `-v` — the described state, still reachable in principle.
  The reader is non-atomic too: `generate()` reads `renderable`, then `path_for` → `_voice`,
  then `_voice_available`, then `_voice` again, straddling a `mkdir` syscall
  (`spearcon.py:147-157`).
  Why this is a note and not a finding: the window went from ~350 ms of blocking I/O to two
  adjacent bytecodes (roughly eight orders of magnitude), and it needs a manual `sonari voice`
  to land in that instant. Also worth recording — opus's own suggestion is not a complete fix
  either: `_voice` last just relocates the torn pair to (old voice, new availability), which
  caches a wrong-voice file under the OLD key. The only complete fix is a single-store
  snapshot (publish one tuple attribute, readers take one `LOAD_ATTR`) or a lock.
  Finally, opus asked for a class docstring saying `SpearconCache` is now a cross-thread
  object; the class still has no docstring — the note lives inline in `set_voice`.

- **N-2 — the spearcon parser accepts the qualified form; `_parse_listing` does not.**
  `spearcon.py:60` matches `name` OR `bare`, so `"Samantha (Enhanced)"` passes there, while
  doctor's `_voice_row` (which compares against bare `list_voices()`, `doctor.py:182-195`)
  would call the same value not installed. `_valid_voice` (`control.py:212-214`) accepts any
  non-empty string, so a hand-typed qualified name is storable. Unreachable on this machine:
  `say -v '?' | grep -cE '\((Premium|Enhanced)\)'` = **0**. Harmless permissiveness; flagged
  only because the docstring claims exact parity with `_parse_listing`.
  A name containing `#` truncates identically in both parsers (both split on the first `#`), so
  there is no divergence there; zero such lines in the real listing.

- **N-3 — `on_nav` reads `speaker()` after `_sanction_dead_read` may have written it.**
  `navigation.py:134` runs before `navigation.py:136`, and `_sanction_dead_read` takes an idle
  voice (`host.py:527-530`, `set_speaker(session)` when `speaker()` is None). In that case
  `voice_leaves` is handed the **target**, not a session the voice is leaving. Benign: there was
  no previous speaker to leave, and `_nav`/`_nav_response` clear the target's queue in the same
  dispatch (`navigation.py:49`, `:102`), so the outcome is identical either way. A
  `prev = sessions.speaker()` captured beside the existing `crossed` computation (`:122`) would
  make the intent unambiguous — cosmetic.

- **N-4 — the first `voice_leaves` in `on_set_foreground` is provably inert.**
  `lifecycle.py:94`. A stream holding through-mute items has a non-empty queue, so
  `_stream_quiescent` is False, so `_voice_busy_elsewhere` (`host.py:445-462`) returns True and a
  *different* session's submit never reaches this branch at all. The line therefore fires only
  when `speaker() == session` (duplicating line 95) or on a quiescent/None speaker (nothing to
  drop). Belt-and-braces, not wrong — worth a word in the comment.
  The same guard is the **non-regression that matters most here**, and it holds (driven):

  ```
  LIVE muted read on B, remainder: ['B old line 1', 'B old line 2']  speaker: B
  after A's SET_FOREGROUND -> speaker: B  B remainder: ['B old line 1', 'B old line 2']
  VERDICT: live read PRESERVED
  ```

  An unrelated session's `UserPromptSubmit` does not destroy a muted read in progress.

- **N-5 — in-flight items are out of scope for `voice_leaves`.** `_end_through_mute`
  (`host.py:614-619`) drops queued items only. The four `focus()` movers all
  `speaker.cancel()` right after; `on_set_foreground` does not, so a through-mute line already
  in flight finishes speaking. It is never re-queued (`host.py:1637` excludes `through_mute`).
  Unchanged by this commit; cosmetic.

- **N-6 — `_release_dead_speaker` can still strand.** `host.py:160` hands the voice back with
  `set_speaker(None)` on a dead speaker. Not a deliberate move, and the abandoned session is
  dead (no further prompts, so the `SET_FOREGROUND` backstop is unreachable by definition).
  Pre-existing; the pile stays discoverable via where-am-I per D3 §4a.

---

## 4. Seams checked and clean

**Is `sessions.speaker()` the right stream to end?** Yes. The speak loop plays the *speaker's*
stream (`host.py:1488` `fg0 = self.sessions.speaker()`, `:1504` the locked re-read), and
through-mute items are only ever created for the stream being read. `foreground()` /
`workspace()` would be wrong in precisely the crossed cases the fix targets — composition C
above has `workspace = C` while `speaker = B`.

**Every mover enumerated.** `grep` across `src/` for `sessions.focus(`, `set_foreground(`,
`set_speaker(`:

| site | verdict |
|---|---|
| `chooser.py:220`, `focus.py:116`, `navigation.py:137`, `playback.py:299` (`focus()`) | covered |
| `lifecycle.py:95` (`set_foreground()`) | covered, twice |
| `chooser.py:227` Fork-2 release | old speaker already ended at `:219`; a pre-existing strand on the *target* survives but cannot speak (speaker is None; keep-going skips stopped streams) and is backstopped at re-entry |
| `host.py:530` `_sanction_dead_read` | takes an **idle** voice only (`if self.sessions.speaker() is None`) — never moves it off a stream |
| `host.py:160` `_release_dead_speaker` | automatic, dead target — N-6 |
| `host.py:1544` keep-going | **provably cannot fire off a stopped speaker**: a through-mute head is popped (`item` non-None, `held` False) and a non-through-mute head sets `held = True` — the keep-going condition `item is None and not held` fails either way (`host.py:1512-1524`) |
| `playback.py:163` ⌃⌘S start | **D-1, the gap** |

**`through_mute` provenance — confirmed nav-only.** Two creation sites,
`navigation.py:59` and `:108`, both `through_mute=st.stopped`. The three other occurrences
(`chooser.py:138`, `control.py:512`, `playback.py:383`) copy an existing item's flag on a
documented re-queue of a captured item. So `voice_leaves` can only ever drop nav-created read
remainder — never a control cue, a decision, or live prose.

**Import cycle — none.** The new edges form a DAG:
`control` (leaf; imports nothing from `features`) ← `playback` ← {`chooser`, `focus`,
`lifecycle`, `navigation`}. Verified by loading the registry in a fresh interpreter
(43 handlers) and by the structural guards:
`test_no_os_branch_in_core.py`, `test_answerability.py`, `test_cue_contract.py`,
`test_doctor_no_side_effects.py` → **19 passed**.

**`voice_leaves`'s lock claim holds.** All five call sites are inside `@handler` functions,
which run under the dispatch transaction, matching the `_end_through_mute` contract
(`host.py:617-618`).

---

## 5. Test-tamper audit

`git diff --numstat 49f81d2 96f54ea -- tests/`:

```
23   0   tests/test_cli_doctor.py
79   0   tests/test_muted_read_gestures.py
33   0   tests/test_spearcon.py
```

**Zero deleted lines** across all three files (the only `^-` lines in the diff are the three
`--- a/...` headers). No pre-existing test body, assertion, or docstring was touched; every
change is an append. 8 new tests + 2 module-local helpers (`_remainder`,
`_muted_read_in_progress`) + one fixture constant (`_VOICE_LIST_MULTIWORD`).

**RED probe at `49f81d2`** (`git worktree add --detach "$TMPDIR/dr-red" 49f81d2`, the three
files copied over, worktree removed afterwards):

```
FAILED tests/test_muted_read_gestures.py::test_jump_waiting_off_a_muted_read_ends_the_read
FAILED tests/test_muted_read_gestures.py::test_chooser_commit_off_a_muted_read_ends_the_read
FAILED tests/test_muted_read_gestures.py::test_crossed_nav_off_a_muted_read_ends_the_read
FAILED tests/test_muted_read_gestures.py::test_crossed_jump_decision_off_a_muted_read_ends_the_read
FAILED tests/test_muted_read_gestures.py::test_set_foreground_onto_a_stranded_muted_read_does_not_resume_it
FAILED tests/test_spearcon.py::test_voice_availability_matches_multi_word_say_names
FAILED tests/test_spearcon.py::test_generate_carries_a_multi_word_voice_flag
FAILED tests/test_cli_doctor.py::test_doctor_voice_row_fails_open_when_the_neural_probe_raises
8 failed, 53 passed in 4.50s
```

All 8 RED, and every failure is an **assertion** failure, not an import or collection error —
the four mute tests on `assert _remainder(daemon) == []` →
`['old line 1', 'old line 2']`, the fifth on the leak itself
(`assert not any("old line" in s ...)` → `assert not True`), the spearcon pair on the parse and
on the missing `-v`, the doctor one on `assert False is True`. Each fails for the reason its
docstring claims.

GREEN at `96f54ea`: the three files together → **61 passed**.

---

## 6. Suite

```
HOME=$TMPDIR/dr-home PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m pytest -q -p no:cacheprovider
1863 passed, 1 skipped, 5 xfailed in 55.78s          (exit 0)
find "$SAC" -mindepth 1 | wc -l  ->  0
```

Exactly the expected counts, zero sacrificial-HOME leakage. The known timing flake
(`test_concurrency_guards.py::test_stress_no_lost_duplicated_or_resurrected_item`) passed
in-suite despite three mutmut lanes loading the machine, and passed again alone
(`6 passed in 1.29s`) — no rerun was needed.

Structural guards, separately: 19 passed.

---

## 7. Recommended (none blocking)

1. **D-1** — add `voice_leaves(ctx.host, sessions.speaker())` before `playback.py:163`, pin the
   crossed ⌃⌘S-start shape in `tests/test_muted_read_gestures.py`, and extend
   `voice_leaves`'s docstring mover list from four to five.
2. **D-2** — muted cluster 60 → 59, doctor cluster ~77 → 80, header 1869 → "1868 collected
   (1863 passed + 5 xfailed), plus one module-level skip".
3. **N-1** — if the residual is to be closed rather than accepted, publish one tuple attribute
   and have `get()`/`generate()` snapshot it once; add the cross-thread class docstring opus
   asked for.
