# Task A review — Control-cue cluster (BUG-1 / BUG-3 / BUG-4 / BUG-6)

**Reviewer:** independent (did not write this code). **Date:** 2026-08-30.
**Worktree:** `/Users/Nima.Hakimi/Projects/private/sonari-fw-a`, branch `fw/a-through-mute`.
**Reviewed tip: `2bdaf82`** (base `build/fix-wave` @ `1edac62`). Working tree clean at review end.

> **The branch moved mid-review.** I opened at `8a6d39c` and found the seam the implementer's
> report flagged as an open concern (`control.py` / `chooser.py` carry sites) sitting UNCOMMITTED
> in the worktree. At 13:01–13:02 the implementer committed it (`ccd61a6` + a revised report
> `2bdaf82`). Everything below is against `2bdaf82`. If further commits land, only the delta needs
> re-review.

## Verdict: **PASS** (mergeable) — one Minor finding, four Notes.

---

## 1. Source diff vs. the plan

`git diff build/fix-wave...2bdaf82 -- src/` touches exactly six files, all in the plan's Task A
fence except the two carry sites (Note 2):

| File | Change | Matches plan |
|---|---|---|
| `src/sonari/queue.py` | `SpeechItem.through_mute` field + `SpeechQueue.head_through_mute()` (`:143`) | verbatim |
| `src/sonari/daemon/host.py` | `_enqueue(..., through_mute=False)`; `_end_through_mute` (`:605`); speak-loop hold check (`:1444`), in-lock `held` re-check, tail `not item.through_mute`; docstring sentence | verbatim |
| `src/sonari/daemon/features/navigation.py` | `:58`, `:107` — `control_cue=st.stopped` → `through_mute=st.stopped` (both seek-and-play loops), comment rewritten | verbatim |
| `src/sonari/daemon/features/playback.py` | `:221` `_end_through_mute(st)` inside `on_stop_all`'s per-stream loop; `:367` `on_repeat_last` carries the flag | verbatim |
| `src/sonari/daemon/features/control.py` | `:497` `on_where_am_i` re-queue carries the flag | **out of the plan's fence** (Note 2) |
| `src/sonari/daemon/features/chooser.py` | `:137` `_restore_and_clear` re-queue carries the flag | **out of the plan's fence** (Note 2) |

No drive-by edits. `grep -rn "control_cue=st.stopped" src/` → 0 hits (both nav sites converted);
the remaining `control_cue=stopped` pair is `decisions.py:275/279` (Note 4). No `spearcon_voice`
or `_touch_mru` touch. Comments were updated everywhere behaviour changed, including the
`_speak_loop_once` docstring paragraph the plan named.

**Enqueue-site sweep (independent of the report's).** Three sites in `src/` copy flags off a
captured item into a fresh `_enqueue` — `playback.py:366` (`on_repeat_last`), `control.py:496`
(`on_where_am_i`), `chooser.py:136` (`_restore_and_clear`) — and all three now carry
`through_mute`. The three `enqueue_front(` sites in `host.py` re-insert the SAME `SpeechItem`
object, so flags survive by identity. `keymap.py`'s `control_cue` entries are hotkey metadata,
not queue items. Nothing else was missed.

**Invariants.**
- *Single writer / lock discipline:* `_end_through_mute` mutates `st.queue` from a handler, and
  handlers run under the dispatch transaction (`handle_message` → the locked dispatch), as its
  docstring claims. The in-lock `held` re-check does the put-back inside the same
  `with self._lock` block that popped — no new locked region, nothing blocking added under the
  lock. One unguarded read remains: Finding 1.
- *Keep-going:* `and not held` correctly prevents the voice drifting off a stopped speaker whose
  sanctioned read ran dry. Verified by probe P1/P3 (below) and by `test_voice_holds_...`.
- *Head/pop agreement:* `head_through_mute()` peeks `_items[0]` and `pop_next()` is a plain
  `popleft()` — no priority pop that could disagree with the peek and reorder the queue via the
  put-back path. Checked explicitly (`queue.py:65-72`).
- *Answerability AST guard:* both changed nav enqueues keep `is_decision` as a positional
  `False` literal; `tests/test_answerability.py` passes.

## 2. Test-tamper audit — **clean, no weakened assertions**

`git diff build/fix-wave...2bdaf82 -- 'tests/*'` is: four `@pytest.mark.xfail(strict=True)`
decorators removed (BUG-1/3 in `test_stopall_integrity.py`, BUG-4 in `test_chooser_integrity.py`,
BUG-6 in `test_muted_read_integrity.py`), the now-unused `import pytest` dropped from those three
files, and **appended** tests only (+95 lines `test_muted_read_gestures.py`, +63 lines
`test_carried_control_cue.py`). Every docstring, body and assertion of the four pins is untouched.
No pre-existing test was deleted, re-targeted, loosened or given a wider tolerance.

**Source-only rerun (the decisive check).** Scratch worktree detached at `2bdaf82`,
`git checkout 1edac62 -- tests/` (base tests, branch source), FULL suite:

```
5 failed, 1815 passed, 1 skipped, 10 xfailed in 53.09s
FAILED test_chooser_integrity.py::test_bug4_...          [XPASS(strict)]
FAILED test_muted_read_integrity.py::test_bug6_...       [XPASS(strict)]
FAILED test_stopall_integrity.py::test_bug1_...          [XPASS(strict)]
FAILED test_stopall_integrity.py::test_bug3_...          [XPASS(strict)]
FAILED test_concurrency_guards.py::test_stress_...       (the known flake — Note 5)
```

All four pins bite as `XPASS(strict)`: the source fix alone closes them, with the original pin
bodies. **No other pre-existing test changed status** — nothing was rescued by a test edit.
Verdict per edit: **justified** (×4, decorator-only; the pin's own RED contract).

## 3. Full suite, re-run by me

`/Users/Nima.Hakimi/Projects/private/sonari-fw-a` @ `2bdaf82`, sacrificial HOME:

```
1 failed, 1825 passed, 1 skipped, 10 xfailed in 54.11s      (the failure = the known flake)
RESIDUE (find "$SAC" -mindepth 1 | wc -l) = 0
```

1826 tests = 1816 base + 6 added + 4 flips; 14 − 4 = 10 xfailed. Exactly the plan's expected shape.
The flake passed 14/15 on solo re-runs; quantified against base in Note 5.

## 4. Probe — compositions the branch's tests do not cover

Ten scenarios driven through `make_daemon()` in throwaway files, run against **both** the branch
and a base worktree, and diffed. (Probe files deleted, scratch worktrees removed.)

| # | Composition | Base | Branch (`2bdaf82`) |
|---|---|---|---|
| P1 | Voice drifted to LIVE A; nav press in the MUTED non-speaker workspace B | folder cue + orientation cue + full read | **identical** — `on_nav`'s crossed branch `focus()`es the voice onto the stopped B, M3's full read is delivered through the ordinary pop |
| P2 | ⌃⌘D away mid read-through-mute | **leaks** `B old 1`, `B old 2` before "Jumping to alpha" | silent; remainder stays queued and inert (BUG-4 class closed beyond the pinned case) |
| P3 | Live A gets a blocking decision while the voice is HELD on muted B post-read | not heard | **identical** (not a regression — the held state is pre-existing and documented by doctor's "held" row) |
| P4 | Two nav presses in a row on a muted session | 2nd clears the 1st's remainder | identical |
| P5 | ⌃⌘. (SKIP) mid muted read | read continues, queue drains | identical |
| P6 | ⌃⌘W mid read-through-mute (real in-flight item, the production shape) | readout, then the read resumes and completes | **identical** — this is exactly the seam `ccd61a6` closes; without it the read is stranded |
| P7 | ⌃⌘S start on the muted session still holding a remainder | queue cleared, only "Resumed." | identical — the plan's "dropped at its next queue clear" claim holds |
| P8 | Voice left mid-read, then ⌃⌘J from A back toward the still-muted B | (already drained by the leak) | ⌃⌘J does not consider a stopped session waiting → "No session waiting."; the remainder stays inert, **never resurrects out of the blue** |
| P9 | FLUSH on the abandoned remainder | cleared | identical |
| P10 | ⌃⌘M while the remainder sits in a NON-speaker muted stream | (already drained) | dropped; only "All stopped." heard — `_end_through_mute` runs over every stream, so BUG-3 holds beyond the pinned scenario |

Nothing in the probe contradicts the design; P2/P6/P10 are strict improvements over base, and the
only behaviour that lingers longer than at base (P8's inert remainder) is dropped by every queue
clear I could reach and is never spoken.

Catch-up was reasoned about rather than run: its render items are enqueued `control_cue=True`
(`catchup.py:60/80/125/183`), a set Task A does not touch, so they keep riding the held branch
ahead of the hold check exactly as before — pre-existing, plan-intended ("a press answers now").

---

## Findings

### Finding 1 — Minor: `head_through_mute()` reads `_items[0]` outside the lock, unguarded

`src/sonari/queue.py:143-147`, called from `src/sonari/daemon/host.py:1444`.

```python
    def head_through_mute(self) -> bool:
        return bool(self._items) and self._items[0].through_mute
```

The call site is between the two `with self._lock:` blocks of `_speak_loop_once` — deliberately
un-locked, like the `st0.stopped` read it sits beside. But `st0.stopped` is a single atomic
attribute read, and this is a **compound** read: a concurrent handler running
`queue.clear()` (mutates the deque in place) or `queue.remove_where()` (rebinds `self._items`,
e.g. Task A's own `_end_through_mute` under ⌃⌘M) landing between `bool(self._items)` and
`self._items[0]` raises `IndexError`.

The codebase already treats this exact race as real and guards it one method away:

```python
    def pop_next(self):
        # The speak loop pops outside the daemon lock while clear() can swap the
        # deque underneath it; treat a lost race as "nothing to say" rather than
        # letting an IndexError kill the speak loop (a mute daemon).
        try: return self._items.popleft()
        except IndexError: return None
```

**Failure scenario:** ⌃⌘M (or a nav/FLUSH) clearing the muted speaker's queue in the microsecond
between the two sub-expressions → `_speak_loop_once` raises → `_speak_loop`'s catch-all prints a
traceback to the daemon log and waits 0.1 s. **Why Minor, not blocking:** nothing has been popped
at that point, so no item is lost, duplicated or resurrected, and the loop is not wedged — the
cost is log noise plus a one-tick hiccup, in a very narrow window. Not reproducible from the
single-threaded harness (and the real-threaded stress guard never mutes the speaker's stream, so
it will not catch it either).

**Remedy (2 lines, mirrors the neighbour):**

```python
        try:
            return bool(self._items) and self._items[0].through_mute
        except IndexError:      # clear() swapped the deque under an un-locked peek
            return False
```

Fine to land at integration; it does not change any test.

### Note 2 — fence: two source lines live outside Task A's declared file set

`src/sonari/daemon/features/control.py:497` and `src/sonari/daemon/features/chooser.py:137`
(commit `ccd61a6`) are outside the plan's Task A fence. The report states the controller
authorized the amendment by message; **the controller should confirm that on the record**, since
I cannot see the message. The seam itself is real and I reproduced its consequence (probe P6):
without the carry, a ⌃⌘W or chooser open+cancel landing mid read-through-mute re-queues the
in-flight line without the flag, the hold check then treats it as ordinary muted content, and the
rest of the read is stranded silently. Both hunks are one keyword each and are in different
functions from Task B's `on_set_keepalive` and Task D's `on_set_voice`, so the textual merge
should be clean — but `control.py` is now a three-task touchpoint, worth a look at integration.

### Note 3 — the branch moved during review

`8a6d39c` → `ccd61a6` → `2bdaf82` at 13:01–13:02 while I was reading. Reviewed tip is `2bdaf82`,
working tree clean, HEAD == branch tip. Re-review only the delta if the implementer commits again.

### Note 4 — `decisions.py:275/279` still enqueues content as `control_cue=stopped`

`on_reread_options` (⌃⌘O) marks the re-read options text `control_cue` when the stream is
stopped — the same three-way overload Task A narrows for nav. It is out of Task A's fence, it is
a single-item answer to a deliberate press (which is what `control_cue` is FOR, unlike a whole
transcript body), and the site carries its own Task-8/T2 ruling in comments. Recording it only so
the controller knows the pattern survives at one more site; no action recommended for this wave.

### Note 5 — the known flake, quantified (not a regression)

`tests/test_concurrency_guards.py::test_stress_no_lost_duplicated_or_resurrected_item`:

- branch `2bdaf82`: **2/20** solo failures
- base `1edac62`: **3/20** solo failures

Same assertion both sides — `AssertionError: keep-going scan never actually selected a background
session; the idle window was empty` (`assert 0 > 0`), i.e. the probabilistic idle window, not a
lost/duplicated/resurrected item. Task A narrows the keep-going window slightly (a stopped speaker
now sets `held` and skips the scan), so this was worth checking; the measured rates say the branch
does not make it worse.

### Note 6 — mutation gate not run here

Relocated to the controller per the dispatch. The implementer's pre-emptive survivor analysis
(in-lock `held` re-check unreachable single-threaded → likely SURVIVOR, justified as the
lock-discipline guard the plan prescribes; a live-side `through_mute=True` mutant in navigation
invisible because only `on_stop_all` reads the flag on a live stream) matches what I read in the
code and is a fair account.

---

## What I verified, and how

- Whole source diff read line by line against the plan's Steps 3–6 text.
- Independent carry-site and old-pattern greps (`control_cue=st.stopped`, `.control_cue,`,
  `enqueue_front(`, `spearcon_voice`, `_touch_mru`).
- Lock discipline read at each mutation site; `handle_message` dispatch confirmed as the
  transaction that makes `_end_through_mute`'s "caller holds `self._lock`" true.
- Test diff audited separately; source-only full-suite rerun with base tests (the 4 pins bite as
  XPASS(strict), nothing else moves).
- Full suite re-run by me (1825 passed / 1 skipped / 10 xfailed / 1 known flake), HOME residue 0.
- Ten-scenario probe on branch vs. base, diffed.
- `~/.sonari`, `~/.claude` and the live daemon untouched; no edits or commits made in the
  worktree; both scratch worktrees removed.
