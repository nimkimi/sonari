# Delta review — `a71a6d7` (opus seat: the doctrine collision, driven)

Worktree `/Users/Nima.Hakimi/Projects/private/sonari-fixwave`, commit under review `a71a6d7`,
docs-only parent `5e66158`, source parent `b894543`, branch base `71b5b39`.
Read + run only: no edits, no commits, no `git checkout` / `stash` / `reset`, and **no
`git worktree add`**. Every tree was materialised with `git archive <ref> | tar -x -C
$TMPDIR/opusdelta/<dir>`, so the shared worktree registry (and the six live mutation / pin
worktrees in it) was never written. `~/.sonari`, `~/.local/bin`, `~/.claude` and the live
daemon were never touched.

## VERDICT: **MERGE-READY**

No Critical, no Important. Four Minor, four Notes. The substantive change is **right**, and the
author's exception argument is **true in substance** — I drove the content back out of history
after the drop, twice, on a session that is still dead and still muted — with one factual error
in the justification (⌃⌘R does not reach those lines) and one unpinned boundary.

| Item | Verdict |
|---|---|
| Change 1 — the drop at `host.py:160-170` | **CORRECT.** Content provably recoverable after the drop; rule 3's pins intact; the guard is a genuine no-op for a live stream and for a stopped stream holding no through-mute items |
| Speaker-write enumeration | **CLOSED.** 12 call sites over 4 `_speaker` writers; 8 carry `voice_leaves` or are the drop itself, 4 cannot strand structurally |
| Change 2 — `pregenerate` | Correct, but "unobservable" is **false as stated** (Minor OPUS-3); the mis-keying half of the claim is true and driven |
| Change 3 — docstrings, TEST-MAP | Counts verified (70, 33, 1871). One false clause about ⌃⌘R, shipped in three places (Minor OPUS-1) |
| Test integrity | Pin RED at `b894543`, GREEN at `a71a6d7`, dies on the deletion mutant. Tamper audit clean. One call-substitution mutant survives the whole suite (Minor OPUS-2) |

---

## Provenance, checked before any base measurement

The venv carries an editable install pointing at `/Users/Nima.Hakimi/Projects/private/sonari`,
a different checkout. Every extracted-tree run asserts where `sonari` actually resolves before
anything is measured:

```
tree=base  sonari=/tmp/claude-501/opusdelta/base/src/sonari/__init__.py  HAS_FIX=False
tree=tip   sonari=/tmp/claude-501/opusdelta/tip/src/sonari/__init__.py   HAS_FIX=True
tree=mut   sonari=/tmp/claude-501/opusdelta/mut/src/sonari/__init__.py   HAS_FIX=True
```

(`HAS_FIX` = `"_end_through_mute" in inspect.getsource(host._release_dead_speaker)`.) The bare
driver scripts carry the same assertion at import time; a script that resolved `sonari` outside
its own tree would have died on line 6 rather than produced a number.

**HOME residue.** Every pytest ran under a sacrificial `HOME`
(`$TMPDIR/opusdelta-sac{1,2,M,M2,G,suite}`); `find "$SAC" -mindepth 1 | wc -l` was **0 after
every pytest run, including both full suites**. My *bare* driver scripts (not pytest, so no
conftest HOME sandbox) left `.sonari/keepalive.wav` in their own scratch SAC — my harness's
artefact, not the suite's. Graded residue: **0**.

## Suite, at `a71a6d7`

```
1866 passed, 1 skipped, 5 xfailed in 56.46s
RESIDUE: 0
```

Matches the author's measurement exactly. `scripts/gen_docs.py --check` exits **0**. The known
concurrency flake (`test_stress_no_lost_duplicated_or_resurrected_item`) never fired, in either
of the two full-suite runs I made — no rerun needed.

TEST-MAP counts the commit changed, re-collected:

- dead-stream cluster (6 files) → **70 tests collected** ✔ (was `~65`)
- `test_voiceout_direct.py, test_voiceout_routing.py, test_voice_per_utterance.py,
  test_spearcon.py` → **33 tests collected** ✔ (the row is four files; the commit message's
  "33 is the whole file" is loose phrasing for "the whole row", `test_spearcon.py` alone is 21)
- header `1871` = 1866 passed + 5 xfailed ✔

---

# Change 1 — the drop at the automatic release

```python
# src/sonari/daemon/host.py:157-171
    if host.sessions.liveness(fg) != "dead":
        return False
    if st.stopped:
        # ... (10-line doctrine comment)
        host._end_through_mute(st)
    host.sessions.set_speaker(None)
    return True
```

## 1a. Is the author's exception argument TRUE?

The argument has two halves. **The recoverability half is true — driven.** **The "⌃⌘R" half is
false — driven.**

### Driven: the content comes back out of history after the drop

Scenario S5, at `tip`. Muted session B, four messages of history, ⌃⌘← composes a
through-mute read; two lines are consumed, two remain; the terminal closes; the release turn
runs and drops the remainder. B is **still dead and still muted**. Then a fresh nav press:

```
queue after rel    : []
after a fresh NAV  : ['bravo.', 'old line 0', 'old line 1', 'old line 2']
```

Both dropped lines come back, spoken, out of `host.history`, via `_nav`'s seek-and-play — on
the same dead, muted session, with one press. Identical output at `base`. The queue items were
never the only copy of anything.

### Driven: catch-up reaches the same pile, identically at base and tip

Scenario S7:

```
base: SPOKEN ['Catching up 4 items in bravo. That session closed.',
              'Summary unavailable. Last: the newest line.']   queue after: []
tip : SPOKEN ['Catching up 4 items in bravo. That session closed.',
              'Summary unavailable. Last: the newest line.']   queue after: []
```

`_cue_dest` sanctions the dead read, the render is composed from `history.unheard_from_frontier`,
and the catch-up burn empties the queue. Byte-identical either side of the fix — and note that
at **base** the catch-up burn destroys the stranded remainder anyway. The commit is not the
first thing on this branch that drops those items; it is the first thing that drops them at the
moment they become undeliverable.

### Driven: ⌃⌘R does NOT reach those lines (Minor OPUS-1)

`MsgType.REPEAT_LAST` (`protocol.py:45`) is `on_repeat_last` (`playback.py:356`), which replays
`host._last_utterance` — **one** completed utterance captured at `host.py:1659`, not history.
Scenario S10:

```
last_utterance after the read: ('old line 0', None)
SPOKEN after R : []
```

`_last_utterance` holds `old line 0` — a line that was *already spoken*, and is not one of the
two that were dropped. And the press was silent here anyway (the dead + muted workspace is not a
playable destination). The claim is false on both counts: not history-sourced, and not "those
lines". It is shipped in three places — `host.py:164`, the test file's comment block at
`tests/test_dead_stream_voice.py:597`, and the commit message.

### Driven: nothing else in the product reads those queue items

Queue consumers, each checked against `SpeechQueue` and its callers:

| Consumer | Reads through-mute items? | Verdict after the drop |
|---|---|---|
| speak-loop ordinary pop (`host.py:1519`) | yes — the ONLY deliverer | the stream is stopped and no longer the speaker; `_select_keep_going` skips `st.stopped`, so it can never be re-adopted automatically |
| `_pop_held_control_cue` (`host.py:1469`) | no — scans `control_cue` only; a through-mute item is deliberately not a control cue (`queue.py:17-22`) | unaffected |
| `_select_keep_going` (`host.py:178`) | `oldest_id()` only, and skips `st.stopped` | unaffected |
| ⌃⌘W `_entry_clauses` (`control.py:84-88`) | `len(st.queue)` → the `waiting` clause | **this is the phantom the commit removes** — see 1b |
| ⌃⌘W `_has_decision` (`control.py:64`) | `has_decision()`; through-mute items are `is_decision=False` (`navigation.py:59,108` pass `False` explicitly) | unaffected |
| catch-up | `history.unheard_from_frontier`, not the queue | unaffected |
| the three re-enqueue sites (`control.py:512`, `playback.py:397`, `chooser.py:138`) | the **in-flight** item only (`host._current_item`), never queued ones | unaffected |
| restart / `to_state` (`session_stream.py:63-69`) | serializes `{frontier, stopped}` — **no queue** | a through-mute item cannot survive a daemon restart either way |

### Is there any surviving delivery path at base? — no, and every near-miss is the D-1 bug

I walked every route that could put the voice back on a stopped stream holding a stranded
remainder:

- **⌃⌘J** (`focus.py:116`): `_waiting_target` skips `st.stopped` (`focus.py:23`). Driven (S4):
  `SPOKEN after J: ['No session waiting.']`, queue untouched.
- **⌃⌘W idle** (`control.py:433`): `playable = ... not ws_st.stopped` → a muted workspace is not
  playable, so the branch takes `host.cue("error")` and never sanctions. Driven (S6): nothing
  spoken, queue untouched, `sanctioned: None`.
- **catch-up**: takes the voice (`sanctioned: B True`), but the burn clears the queue before the
  head can pop. Driven turn-by-turn (S9) — the stale lines are never spoken at base either.
- **crossed nav**: `_nav`/`_nav_response` `queue.clear()` before the seek-and-play.
- **crossed ⌃⌘D**: refuses a dead target (`playback.py:302`), and on a live one
  `jump_to_decision()` discards leading non-decisions — i.e. discards the stale read.
- **chooser commit**: refuses a non-live target (`chooser.py:211`); on a live muted target it
  `set_speaker(None)` in the same locked handler, so the voice never lands.
- **Policy-A submit**: calls `voice_leaves(host, session)` on the *taken* session explicitly
  (`lifecycle.py:94`) — b894543 already closed this.
- **⌃⌘S start**: un-stops and clears the queue (`playback.py:176`).

So at `b894543` the stranded remainder is, as the author says, undeliverable — and the two paths
that get closest either destroy it silently (catch-up) or would speak it unprompted if the guard
ahead of them were removed. The author's "nothing can ever deliver it" is correct as measured.

## 1b. What the drop actually changes for ⌃⌘W

Driven (S1), mixed queue, before → after the release:

```
base: , muted, 4 waiting                     (queue unchanged)
tip : , muted, 2 waiting, 2 unheard          (only the 2 through-mute items dropped)
```

The count is **conserved**, not lost. `_entry_clauses` computes
`u = max(0, len(pile) - k)` (`control.py:97-99`), so removing 2 from `k` moves 2 from the
`waiting` tier into the `unheard` tier. That is the honest re-tiering: `waiting` promises
imminent delivery from the queue, which is exactly what those lines no longer have; `unheard`
promises catch-up reachability, which S5 and S7 prove they do have. This is a stronger argument
for the change than the one the commit makes, and the commit does not make it.

## 1c. Does it break rule 3's own pins?

No. `tests/test_dead_stream_voice.py` — 27 passed at `tip`, 26 passed + the new pin failing at
`base`.

`test_speaker_dying_mid_drain_is_silenced_and_its_queue_preserved` (line 197) builds its fleet
with `_dying_fleet` (line 177), which never sets `stopped` on B — a normal live drain. `st.stopped`
is False there, the new branch is not entered, and `assert len(daemon._stream("B").queue) == 4`
holds untouched. Driven directly as well (S3): a stopped stream on a **live** terminal returns at
`liveness(fg) != "dead"` before the drop, and the through-mute head pops and speaks exactly as it
did at base.

**Stopped but holding NO through-mute items** (S2): queue byte-identical before and after, at
base and at tip:

```
queue BEFORE : [('p1', ...), ('p2', ...), ('p3', ...)]
queue AFTER  : [('p1', ...), ('p2', ...), ('p3', ...)]
UNCHANGED?   : True
```

— and in fact `_release_dead_speaker` is *never reached* in that state at all; see 1d.

**MIXED queue** (S1): the drop takes **only** the through-mute items. `_end_through_mute` is
`remove_where(lambda it: it.through_mute)` (`host.py:630`, `queue.py:161`), a predicate filter,
not a clear:

```
queue BEFORE death : [('old line 1', True), ('old line 2', True),
                      ('ordinary tail A', False), ('ordinary tail B', False)]
queue AFTER  death : [('ordinary tail A', False), ('ordinary tail B', False)]
```

Rule 3's "the release silences, it never destroys" survives intact for every item class it was
written about. Driven with a queued **permission decision** behind the read as well (S12): the
ask survives the release and ⌃⌘W keeps its `, decision` clause.

## 1d. Reachability: the states in which the drop fires

This is narrower than the commit claims, in the commit's favour. `_release_dead_speaker` is
called at `host.py:1517`, **after** the hold check at `host.py:1501`:

```python
if st0 is not None and st0.stopped and not st0.queue.head_through_mute():
    self._state._wake.wait(...); return          # HELD — the release is never reached
```

So reaching the release with `st.stopped` true requires the head to have been a through-mute item
at the unlocked check. Enumerating:

| State at the release site with `st.stopped` true | Drop is |
|---|---|
| **(a)** stopped stream, through-mute head — the targeted case (a muted read in progress whose terminal just closed) | **right**: exactly the read that just became undeliverable |
| **(b)** race — the head check passed while un-stopped, then ⌃⌘S landed between the unlocked check and the lock | **no-op**: an un-stopped stream cannot be holding through-mute items (every mover drops them before leaving, and ⌃⌘S-start clears), so `remove_where` removes nothing |
| **(c)** race — ⌃⌘M landed in the same gap | **no-op**: `on_stop_all` already called `_end_through_mute` on every stream (`playback.py:250`) |
| **(d)** stopped stream, ordinary head | **unreachable** — the loop holds at `host.py:1501` and never calls the release at all (driven, S2/S8) |
| **(e)** sanctioned dead read (`fg == sanctioned`) | **unreachable** — returns False at `host.py:152` before the drop; driven (S11), the full read completes over 8 turns, identical at base and tip |

### The worst case: a flaky `tty_alive` on a session that is actually alive

Priced honestly. `tty_alive` is the only liveness input, and a single false "dead" reading on one
speak-loop turn is enough to fire the release. The cost of the drop in that blip is:

- **Zero content.** The lines are in `history` — driven, S5: one nav press replays all of them,
  and the press works even while the session is still marked dead.
- **One re-press.** The user's read stops mid-way and does not resume. That is the entire loss.
- **Not a new exposure.** The *release* already fired at `b894543` in the same blip, so the read
  was already dead in the water: the voice left the session, `_select_keep_going` skips
  `st.stopped`, and no automatic path could ever re-adopt it. What `b894543` left behind was two
  lines that count as "waiting" forever and can only be delivered by a later deliberate move onto
  the session **without** a queue clear — which is D-1's unprompted-speech symptom, i.e. the
  branch's own ratified bug, not a feature.

So the flaky-tty price is: an interrupted read that was already interrupted, minus a phantom
count. That is a good trade, and it is the same trade the branch already ratified at the five
deliberate movers.

## 1e. The sweep: is the speaker-write enumeration finally CLOSED?

Yes. `_speaker` is written in exactly four places in `sessions.py` — `set_foreground` (:121),
`set_speaker` (:131), `unregister` (:189), `focus` (:293). Every `src/` caller of each:

| # | Site | Writer | Protection | Verdict |
|---|---|---|---|---|
| 1 | `focus.py:116` ⌃⌘J jump-waiting | `focus()` | `voice_leaves(speaker())` :115 | **CLOSED** (mover 1/5) |
| 2 | `chooser.py:220` chooser commit | `focus()` | `voice_leaves(speaker())` :219 | **CLOSED** (mover 2/5) |
| 3 | `navigation.py:137` crossed nav | `focus()` | `voice_leaves(speaker())` :136 | **CLOSED** (mover 3/5) |
| 4 | `playback.py:313` crossed ⌃⌘D | `focus()` | `voice_leaves(speaker())` :312 | **CLOSED** (mover 4/5) |
| 5 | `playback.py:177` ⌃⌘S START fork | `set_speaker()` | `voice_leaves(speaker())` :175 | **CLOSED** (mover 5/5, b894543's D-1) |
| 6 | `lifecycle.py:95` Policy-A voice take | `set_foreground()` | `voice_leaves(speaker())` **and** `voice_leaves(session)` :93-94 | **CLOSED** (double — leaves the old, un-strands the taken) |
| 7 | `host.py:171` `_release_dead_speaker` | `set_speaker(None)` | `_end_through_mute(st)` inline :170 | **CLOSED by this commit** |
| 8 | `chooser.py:227` commit-onto-muted release | `set_speaker(None)` | runs after site 2's `voice_leaves`; lands *on* the target, leaves nothing | **cannot strand** |
| 9 | `host.py:1555` keep-going adoption | `set_speaker(next)` | gated on `_stream_quiescent(st)` (`host.py:92-100`), which requires `len(st.queue) == 0` | **cannot strand** — the stream left is empty |
| 10 | `host.py:541` `_sanction_dead_read` | `set_speaker(session)` | only when `speaker() is None` — takes an idle voice, leaves no session | **cannot strand** |
| 11 | `lifecycle.py:204` SESSION_END | `unregister()` → :189 | queue cleared (`lifecycle.py:226-227`) and stream popped (:228) | **cannot strand** — destroyed, not left |
| 12 | `SpearconCache`-unrelated: state restore | — | `SessionStream.to_state` serializes `{frontier, stopped}` only, no queue | **cannot strand** — no item survives a restart |

Twelve sites, twelve verdicts, no gap. This is the sweep the previous two reviews each earned a
finding from; with site 7 closed I can find no thirteenth.

---

# Change 2 — `SpearconCache.pregenerate` and the class docstring

## The "unobservable" claim, driven (Minor OPUS-3)

Fake `popen`, real tmp dir, and a `labels` generator that calls `set_voice("Samantha")` between
yields — a SET_VOICE landing mid-iteration, which is exactly the cross-thread window the
docstring describes. The Alex-keyed file for `one` exists on disk; the Samantha-keyed one does
not:

```
base: rendered zero, one, two      (3 renders)
tip : rendered zero,      two      (2 renders — 'one' SKIPPED)
```

- **The mis-keying half of the claim is TRUE.** No wrong-voice file is produced either way, in
  either tree — `generate()` re-snapshots `_published` (`spearcon.py:180`), so the file is always
  keyed under the voice it is spoken with. Driven: the only file on disk at the end is
  `one` keyed under `Alex`, in both trees.
- **"Unobservable" is FALSE as stated.** The *set of labels warmed* differs. `tip` checks the
  pre-repoint key, finds the stale `Alex` file, and skips a label whose post-repoint file is
  absent. The consequence is one cache miss on the next folder cue for that label → one plain-speech
  fallback → `get()` kicks a background render and it self-heals. Benign, and the window is a
  single SET_VOICE landing inside one SESSION_START `pregenerate` loop.

The change is still the right one (one snapshot per reader is the invariant `set_voice`'s comment
asserts, and `pregenerate` was the one reader that broke it). The finding is that "no new pin
because unobservable" rests on a claim that is not quite true.

## The class docstring vs. the actual call graph

Verified against `host._apply_spearcon_repoint` (`host.py:1419-1433`):

- "**`set_voice` runs on the speak loop … off the daemon lock**" — **TRUE**. `with self._lock`
  swaps `_spearcon_repoint` out (:1429-1430) and the lock is released *before*
  `self._spearcons.set_voice(voice)` (:1433). `_apply_spearcon_repoint` is called at the loop's
  lock-free top (:1458). `SpearconCache.__init__` is a second `set_voice` caller (:99) but it runs
  single-threaded at bootstrap, before publication.
- "**handlers call `get()`/`path_for()` under it**" — half right (Note OPUS-6). `get()` is a
  handler-path reader via `host._spearcon_path` (`host.py:639`). `path_for()` is **not** called by
  any handler — it is an internal helper of `get`/`generate`/`pregenerate`. The reader the
  docstring omits is `pregenerate` itself (`lifecycle.py:166`, inside the SESSION_START handler,
  under the lock) — which is precisely the reader this commit just fixed.

---

# Change 3 — docstrings and TEST-MAP

`playback.voice_leaves`'s rewritten docstring is accurate: I verified all six gestures (four
`focus()` movers, the ⌃⌘S START fork, the Policy-A take) and the new "ONE automatic sibling" claim
against the call graph in 1e. The in-flight-cancel clause is correct: the four `focus()` movers
call `speaker.cancel()` immediately after (`focus.py:118`, `chooser.py:221`, `navigation.py` via
`_nav`, `playback.py:331`); the ⌃⌘S START fork does not; and `host.py:1648`'s re-queue branch
excludes `through_mute`, so a cut through-mute item is never replayed.

TEST-MAP counts all re-collected and correct (see the suite section).

---

# Test integrity

## RED at `b894543`

Base source tree + the tip's `tests/test_dead_stream_voice.py` (the canonical red probe):

```
1 failed, 26 passed in 6.53s
E  AssertionError: the muted read's remainder outlived the voice: ...
E  assert ['old line 1', 'old line 2'] == []
```

The 26 pre-existing tests in the file all pass at base with the new file in place — no
pre-existing behaviour was silently changed by the test edit.

## GREEN at `a71a6d7`, and the deletion mutant

```
tip : 1 passed in 0.07s
mut : 1 failed  — assert ['old line 1', 'old line 2'] == []
```

`mut` = `git archive a71a6d7` with the added `if st.stopped: … host._end_through_mute(st)` block
deleted; `diff mut/src/sonari/daemon/host.py base/src/sonari/daemon/host.py` → **IDENTICAL**. The
pin dies on the mutation. Statement-deletion and guard-negation operators are both killed by it.

## Tamper audit

`git diff b894543 a71a6d7 -- tests/` → **one file, 39 insertions, 0 deletions**, appended at EOF
after line 587. No pre-existing assertion, fixture, helper or docstring was touched. **Nothing to
audit** — the list is empty.

## A surviving mutant (Minor OPUS-2)

Mutant **M2**: substitute the call, keeping the guard —
`host._end_through_mute(st)` → `host._drop_pending(st.queue.clear())`.

```
tests/test_dead_stream_voice.py  (the file that OWNS rule 3):  27 passed
full suite:                       1866 passed, 1 skipped, 5 xfailed
```

**The mutant survives the entire suite.** Nothing anywhere pins the boundary this commit exists
to draw — "the release destroys ONLY the through-mute items, and rule 3's ordinary pile is
preserved". `test_speaker_dying_mid_drain_is_silenced_and_its_queue_preserved` guards the pile on
a **live** stream only (`_dying_fleet` never sets `stopped`), so `st.stopped` is False there and
M2 is inert; the new pin filters `if it.through_mute`, so it passes just as happily when the whole
queue is gone.

Blast radius of M2, driven (S12) so the severity is honest — it is bookkeeping, not content:

```
tip : queue AFTER [('Allow rm -rf?', False)]   clauses: , decision, muted, 1 waiting, 3 unheard
M2  : queue AFTER []                           clauses:            , muted,            4 unheard
```

The mutant destroys a queued **permission decision** on the muted stream and drops ⌃⌘W's
`, decision` clause — against `SpeechQueue.enqueue`'s explicit "Decision items … are EXEMPT —
never silently dropped, so a waiting prompt is preserved" and `_has_decision`'s "the readout must
not hide exactly the asks that matter". In production `_pending_decisions` would partly mask it
for a live blocking ask, and the prose content survives in history either way — which is why this
is Minor and not Important. But a one-line "simplification" of `_end_through_mute` into a `clear()`
ships green today, and the shipped line is right.

**Fix (two lines, at the pin's final assertion):** enqueue two ordinary items behind the read and
assert they survive —

```python
    with daemon._lock:
        daemon._enqueue("B", "prose", "ordinary tail", False, forward=True)
    ...
    assert [it.text for it in daemon._stream("B").queue._items
            if not it.through_mute] == ["ordinary tail"], "rule 3: the release silences, it never destroys"
```

I drove exactly this shape (S1) at both base and tip; it passes at `a71a6d7` and kills M2.

---

# Findings

### OPUS-1 (Minor) — the ⌃⌘R justification is false, in three places
`src/sonari/daemon/host.py:164`; also `tests/test_dead_stream_voice.py:597` and the commit message.
`⌃⌘R` is `REPEAT_LAST` (`protocol.py:45` → `playback.py:356`), which replays `host._last_utterance`
— one completed utterance, captured at `host.py:1659` — not history, and not the dropped lines.
Driven (S10): `last_utterance after the read: ('old line 0', None)`; `SPOKEN after R: []`. The
doctrine survives on its other two legs (nav re-composes from history — driven, S5; catch-up reads
`unheard_from_frontier` — driven, S7), so this is a wrong reason for a right rule, sitting in the
comment that will be read the next time someone touches this branch.
**Fix:** "navigation and catch-up reach those lines through history; ⌃⌘R replays only the last
completed utterance."

### OPUS-2 (Minor) — the drop's own boundary is unpinned; a call-substitution mutant survives 1866 tests
`tests/test_dead_stream_voice.py:602-628`. Replacing `host._end_through_mute(st)` with
`host._drop_pending(st.queue.clear())` at `host.py:170` passes the rule-3 file 27/27 and the full
suite 1866/1866. The mutant destroys a queued permission decision and ⌃⌘W's `, decision` clause
(driven, S12). The existing "queue preserved" pin covers only a live stream. Fix as above.

### OPUS-3 (Minor) — `pregenerate`'s "unobservable" claim is false as stated
`src/sonari/spearcon.py:195-203`. With a SET_VOICE landing mid-iteration, `tip` renders 2 labels
where `base` renders 3 — it skips a label whose old-voice file exists but whose new-voice file
does not (driven, S sp). The *mis-keying* half of the claim is true and I verified it. Impact is
one self-healing cache miss. **Fix:** correct the commit-message/comment claim to "no mis-keyed
file is possible either way; the warm-set can differ by one label across a mid-flight SET_VOICE",
or add the two-line pin.

### OPUS-4 (Minor) — the pin asserts `speaker() != "B"` where `is None` is the actual contract
`tests/test_dead_stream_voice.py:624`. `_release_dead_speaker` returns the voice to `None`
(`host.py:171`); `!= "B"` also passes if the voice moved on to some other session. With one
registered session the two are equivalent today, so this is only a strength gap — but the sibling
pins in the same file assert `sessions.speaker() is None` (line 589) and
`assert sessions.speaker() == "C"` (line 210) precisely. **Fix:** `assert sessions.speaker() is None`.

### OPUS-5 (Note) — a dead + MUTED speaker whose head is NOT through-mute wedges the voice for the whole fleet. **Pre-existing; verified at the branch base.**
`src/sonari/daemon/host.py:1501` (the hold) vs `:1517` (the release). The hold returns before the
release is reached, so rule 3's "a dead speaker WITHOUT that sanction RELEASES the voice" never
fires for a muted stream with an ordinary head. Driven (S8) with B dead+muted holding `b1,b2` and
a live C holding `c1,c2`:

```
base       : speaker after 12 turns = B   spoken = []
tip        : speaker after 12 turns = B   spoken = []
71b5b39    : speaker after 12 turns = B   spoken = []
```

The live session is starved indefinitely and the fleet is silent. Reachable by "⌃⌘S the session
you are hearing, then close its terminal". **Not this commit's** — identical at the branch base —
and out of scope here, but it is the other half of the same doctrine and worth an owner ruling.
It also *narrows* this commit favourably: the new drop can only ever fire on a through-mute head.

### OPUS-6 (Note) — the SpearconCache class docstring names the wrong reader
`src/sonari/spearcon.py:84-89`. `path_for()` is never called by a handler (internal helper of
`get`/`generate`/`pregenerate`); the handler-path reader it omits is `pregenerate` itself
(`lifecycle.py:166`, SESSION_START, under the lock) — the very reader this commit fixed. "off the
daemon lock" is correct and verified (`host.py:1429-1433`). **Fix:** "…while handlers call
`get()` and `pregenerate()` under it".

### OPUS-7 (Note) — the commit's own strongest argument is missing from it
The commit justifies the drop as removing a phantom count. What it actually does is **re-tier a
conserved count**: `_entry_clauses`'s `u = max(0, len(pile) - k)` (`control.py:97-99`) moves the
same items from `waiting` (promises imminent queue delivery — false after the release) to
`unheard` (promises catch-up reachability — true, driven). Driven (S1): `, muted, 4 waiting` →
`, muted, 2 waiting, 2 unheard`. Nothing disappears from ⌃⌘W; the readout becomes honest. Worth
one line in the doctrine comment, because it pre-answers "but where did my two lines go".

### OPUS-8 (Note) — `test_spearcon.py` alone is 21, not 33
`TEST-MAP.md:128`. The row's `33` is correct for the four files it lists (re-collected: 33 ✔);
the commit message's "33 is the whole file" reads as a claim about `test_spearcon.py`, which
collects 21. Documentation only, and the table itself is right.

---

# Doctrine verdict

**Extend the drop to the automatic release. Do not document it as an exclusion.** I would rule
for the author.

Rule 3 keeps a dead speaker's pile because that pile stays *reachable* — discoverable via ⌃⌘W and
readable via catch-up. That is the actual justification, and "never destroys" is its shorthand,
not its principle. A read through the mute is the one queued item class for which the
justification does not hold: it is not source content, it is a *rendering* of content that already
lives in history, composed for one delivery on one stream while the voice is on it. When the voice
leaves, the rendering is spent and only the source survives — which is fine, because the source is
what every recovery path reads. I drove that: after the drop, on a session that is still dead and
still muted, one nav press replays every dropped line out of history, and catch-up announces and
summarises the same pile identically at base and tip. Nothing is destroyed that the user cannot
have back for the cost of the press that asked for it in the first place.

The alternative — documenting an exclusion and leaving the remainder — is worse in both
directions. It leaves lines that ⌃⌘W counts as `waiting` when nothing can deliver them, which is
the D-1 symptom the branch already ruled against at five deliberate movers; and the only way they
ever become audible again is a later deliberate move onto that session *without* a queue clear, at
which point they speak unprompted — the exact behaviour the doctrine exists to prevent. An
exclusion would have been documenting a bug as a rule.

Three things make the extension safe rather than merely defensible, and I verified all three by
driving them. The guard is real: a live stream is untouched, a stopped stream with no through-mute
items is untouched, and a mixed queue loses only the through-mute half — including a queued
permission decision, which survives. The sanction wins: a deliberately re-opened dead read returns
at `host.py:152` before the drop and completes in full. And the reachability is narrower than the
commit itself claims — the speak loop holds at `host.py:1501` unless the head is a through-mute
item, so the new branch can only ever fire in precisely the state it was written for.

Two caveats on the record. First, the justification comment is wrong about ⌃⌘R (OPUS-1); the rule
is right but one of its three cited legs does not exist, and a future reader who checks it will
lose confidence in the whole comment. Second, the boundary the extension carves — *only* the
through-mute items — is not pinned anywhere in 1866 tests (OPUS-2). The line as shipped is
correct; what is missing is the guard that keeps it correct. Both are two-line fixes, neither
blocks the merge.
