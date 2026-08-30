# Task A report — Control-cue cluster (BUG-1 / BUG-3 / BUG-4 / BUG-6)

**Worktree:** `/Users/Nima.Hakimi/Projects/private/sonari-fw-a`, branch `fw/a-through-mute`, based on `build/fix-wave` @ `1edac62`.

**Status: DONE_WITH_CONCERNS** — every gate that can run in this worktree ran green (red-probe 4/4 fail-on-base, full suite exactly at the expected counts, HOME residue 0). The one concern is a seam OUTSIDE Task A's file fence that the plan does not cover (§Concerns, item 1); it was raised to the controller by message before any source edit and left untouched pending a ruling. The mutation gate is relocated to the controller per the dispatch.

## Summary

One root cause, one narrow flag. `navigation.py` marked a muted session's whole seek-and-play replay `control_cue=st.stopped`, and `control_cue` means three things at once in `host.py` (held-branch voicing that outranks a live speaker's queue and survives stop-all; prefix exemption; `_last_utterance` exclusion). The replayed CONTENT now rides `SpeechItem.through_mute`, delivered by the ORDINARY speaker-path pop only while its stream is the speaker:

- `src/sonari/queue.py` — `SpeechItem.through_mute: bool = False`; `SpeechQueue.head_through_mute()` peek.
- `src/sonari/daemon/host.py` — `_enqueue(..., through_mute=False)` carries it into the item; new `_end_through_mute(st)` next to `_drop_pending`; `_speak_loop_once`: (a) the hold check lets a stopped speaker through only when its head is `through_mute`, (b) an in-lock re-check puts anything else back and marks `held` so keep-going cannot drift the voice off a stopped speaker, (c) the tail re-queue skips `through_mute` items (a cut ends that item of the read); docstring sentence added.
- `src/sonari/daemon/features/navigation.py` — both seek-and-play loops (`_nav`, `_nav_response`) pass `through_mute=st.stopped` instead of `control_cue=st.stopped`. The orientation cue, the empty-history cues and the crossed folder cue stay `control_cue` (they ARE the answer to the press).
- `src/sonari/daemon/features/playback.py` — `on_stop_all` calls `_end_through_mute(st)` for every stream inside its existing loop (BUG-3: the master quiet drops the read's remainder; the in-flight item is cut by the existing cancel and never re-queued); `on_repeat_last` carries `through_mute=cur.through_mute` on its re-queue of the interrupted item.

Consequences, all traced and pinned: a live speaker's queue is never starved by a muted replay (BUG-1); ⌃⌘M leaves only "All stopped." audible (BUG-3); a chooser commit away from a muted session leaves its remainder inert (BUG-4); through-mute content is attributed and captured for ⌃⌘R (BUG-6). The live/un-muted nav path is byte-identical (the flag is gated on `stopped`, and the live-path pins in `test_muted_read_gestures.py` are unchanged and green).

## Deviations from the plan text

1. **Step 2, test 1 (skip mid-read) — the cut is simulated with `speaker.complete = False` for one tick**, per the controller note, not with `daemon.speaker.cancel()` as the plan's listing shows. `FakeSpeaker.speak()` returns the plain `self.complete` attribute and never inspects `cancel_epoch`, so a pre-pop `cancel()` is invisible to it. `speak()` still records the text, so the assertion is `count("old line 1") == 1` (claimed once, cut, never replayed), not the plan's `<= 1`. No new seam was added to the fake.
2. **Step 2, all three composition tests — each gained ONE base-distinguishing assertion**, under the plan's own clause ("if one of them PASSES against unchanged source ... rewrite it until it fails"). As listed in the plan, all three pass at base: at base the replay rides the held branch, which ALSO never re-queues on a cut, ALSO holds fresh non-cue prose, and ALSO leaves the voice on the stopped speaker — so the plan's assertions could not tell base from fix. Each addition sits on the test's own claim:
   - test 1: `daemon._last_utterance == ("old line 2", None)` — the cut item is not replayed by ⌃⌘R either; the line after it is what repeat answers with (base: `None`, control cues are never captured).
   - test 2: the queue shape before draining — texts `[cue, old 0, old 1, fresh]`, `control_cue == [True, False, False, False]`, `through_mute == [False, True, True, False]` — literally "only the replayed content is sanctioned" (base: `[True, True, True, False]` on `control_cue`).
   - test 3: `daemon._last_spoken_session == "B"` — the read was delivered as B's own (attributed) content, so a later switch to alpha is prefixed (base: `None`, the held branch never calls `_attributed_text`).
   Verified empirically: the RED run against unmodified source failed all seven (4 pins + 3 new) — see §Test runs.
3. **Step 8 commit shape — Steps 1–7 landed in ONE commit**, not per-step checkpoint commits. The four pins are `strict=True` xfails: an un-marked pin without the fix is a red suite (and the fix without the un-marking is an XPASS, also red), so the plan's "the un-marking and the fix land in ONE commit" (Global Constraints) supersedes the dispatch's checkpoint-commit language here.
4. **Cosmetic, in the three pin files:** the now-unused `import pytest` (it existed only for the removed decorators) was dropped. Not an assertion edit; listed for completeness.
5. **TEST-MAP path:** the dispatch's `/Users/Nima.Hakimi/Projects/private/sonari-fixwave/scratchpad/e3-review/test-audit/TEST-MAP.md` does not exist; the tracked copy at the repo root (`TEST-MAP.md`, identical content: `71b5b39`) was consulted instead.

## TEST-MAP / extend-or-new

**Decision: EXTEND, no new file.** TEST-MAP §1 (Control-cue & mute integrity) names `test_muted_read_gestures.py` as the M3 receipts home ("every declared gesture answers on a muted session"), and the plan names it as the extension target. The three composition tests are appended there under a fix-wave banner, reusing its existing `_msg` / `_muted` helpers plus one new local `_seed_two_turns`. The four pin files (`test_stopall_integrity.py`, `test_chooser_integrity.py`, `test_muted_read_integrity.py`) are pre-existing audit pins flipped in place. No TEST-MAP row is required (no new file); TEST-MAP's "Open — CONFIRMED live bugs" rows 1, 3, 4, 6 are now closed by this branch but the map itself is out of Task A's fence — noted for the controller's integration pass.

## Tamper audit

Every edit to a pre-existing test:

- `tests/test_stopall_integrity.py::test_bug1_muted_sessions_control_cue_backlog_starves_a_live_sessions_blocking_decision` — old claim: strict-xfail ("B's decision IS starved; the suite fails if it isn't") → new claim: passes ("B needs an answer now" is heard within the flood's own length) — the old claim pinned the bug by contract: a strict xfail is the RED step, and un-marking it is the only edit (docstring, body and assertion untouched).
- `tests/test_stopall_integrity.py::test_bug3_ctrl_cmd_m_does_not_silence_a_muted_sessions_nav_replay` — old claim: strict-xfail (the replay leaks past ⌃⌘M) → new claim: passes (`leaked == []`, only "All stopped." is heard) — same: decorator removed, nothing else.
- `tests/test_chooser_integrity.py::test_bug4_chooser_commit_onto_live_session_leaks_the_muted_sessions_backlog` — old claim: strict-xfail (alpha lines leak after the commit) → new claim: passes (`stray == []`) — decorator removed, nothing else.
- `tests/test_muted_read_integrity.py::test_bug6_repeat_after_a_muted_read_answers_with_a_stale_pre_mute_utterance` — old claim: strict-xfail (repeat answers "the newest line") → new claim: passes (`repeated == "old line 1"`, the last line actually heard) — decorator removed, nothing else.

No other pre-existing assertion was changed or deleted. The plan's Step-7 triage list (`test_held_control_cue.py`, `test_control_cue_contract.py`, `test_control_cue_flag.py`, `test_carried_control_cue.py`, `test_muted_press_receipts.py`) needed NO re-targets: none of them asserts the flag on nav content, and the press-receipts' four nav rows still make their sound through the ordinary pop (verified by the green full suite, not by inspection alone).

## Delta accounting

- Tests added: **3** (`test_skip_mid_muted_read_drops_the_cut_item_and_continues_the_read`, `test_prose_arriving_behind_a_muted_read_stays_muted`, `test_voice_holds_on_the_muted_session_after_the_read_drains`) + 1 helper (`_seed_two_turns`).
- Tests modified: **4** (the flipped pins; decorator removal only).
- Tests deleted: **0**.
- Source lines changed (`git diff --numstat build/fix-wave -- src/`): **60 added / 15 removed = 75** across 4 files — `host.py` 36/7, `queue.py` 11/0, `navigation.py` 8/8, `playback.py` 5/0. Roughly half of the added lines are the WHY comments the plan prescribes; the behavioural surface is one field, one peek, one parameter pass-through, one 1-line helper, three conditions in the speak loop, two keyword swaps in navigation, and two call sites in playback.
- Test lines: +95 in `test_muted_read_gestures.py`; −35 across the three pin files (decorators + the unused import).

## Commits (on `fw/a-through-mute`)

- `e7d1f2e` — `fix(mute): deliver a read through the mute via the speaker path, not as control cues` (source + the 4 flips + the 3 receipts; the plan's Step 8 message with a paragraph naming the flips and receipts).
- (this report, committed separately as `.superpowers/sdd/fix-wave/task-A-report.md` on the branch — see the final report line for its hash)

## Test runs

All under `SAC="$TMPDIR/fw-a-home"`, `HOME="$SAC" PYTHONDONTWRITEBYTECODE=1 /Users/Nima.Hakimi/Projects/private/sonari/.venv/bin/python -m pytest -q -p no:cacheprovider`.

**Baseline, this worktree before any edit** (the four target files): `15 passed, 4 xfailed`. Interpreter check: `sonari.__file__` resolves to this worktree's `src/`.

**RED (Steps 1+2), decorators removed + three tests appended, source UNTOUCHED:**
```
7 failed, 15 passed in 4.86s
FAILED tests/test_stopall_integrity.py::test_bug1_...   assert 'B needs an answer now' in ['Oldest response.', 'old line 0', 'old line 1', 'old line 2', 'old line 3']
FAILED tests/test_stopall_integrity.py::test_bug3_...   assert not ['old line 1', 'old line 2', 'old line 3', 'old line 4']
FAILED tests/test_chooser_integrity.py::test_bug4_...   assert not ['alpha line 1', 'alpha line 2', 'alpha line 3']
FAILED tests/test_muted_read_integrity.py::test_bug6_... assert 'the newest line' == 'old line 1'
FAILED tests/test_muted_read_gestures.py::test_skip_mid_muted_read_...          assert None == ('old line 2', None)
FAILED tests/test_muted_read_gestures.py::test_prose_arriving_behind_...        assert [True, True, True, False] == [True, False, False, False]
FAILED tests/test_muted_read_gestures.py::test_voice_holds_on_the_muted_...     assert None == 'B'
```
The four pin failures are exactly the AssertionErrors BUG-PINS-REPORT.md lists.

**GREEN (Step 7), the four target files:** `22 passed in 6.13s`.

**Full suite, final:** `1823 passed, 1 skipped, 10 xfailed in 56.67s` — exactly 1816 + 3 added + 4 flipped; 14 − 4 = 10 xfailed; 0 failed.

**HOME residue check** (`find "$SAC" -mindepth 1 | wc -l`) after the last run (the red-probe): `0`.

## Done-gates

1. **Red-probe** — ran (sandboxed, no permission error): `cd sonari-fw-a && RED_PROBE_CMD="<venv>/python -m pytest -x -p no:cacheprovider" HOME="$SAC" ~/.claude/scripts/red-probe.sh build/fix-wave`:
   ```
   red-probe: fails on base (genuine): tests/test_chooser_integrity.py
   red-probe: fails on base (genuine): tests/test_muted_read_gestures.py
   red-probe: fails on base (genuine): tests/test_muted_read_integrity.py
   red-probe: fails on base (genuine): tests/test_stopall_integrity.py
   RED-PROBE: checked=4 failed_on_base=4 passed_on_base=0 characterization=0
   ```
   The probe is per-file with `-x`; the per-TEST fail-on-base evidence is the RED run above (all 7 individually red).
2. **Mutation gate** — not run (relocated to the controller per the dispatch). Pre-emptive notes for that run, on the changed hunks: the in-lock `held` re-check in `_speak_loop_once` is a race guard (a clear/stop landing between the un-locked hold check and the locked pop); single-threaded tests cannot reach it, so a mutant that deletes it or its `and not held` will likely SURVIVE — that survivor is justified as the L2-style lock-discipline guard the plan explicitly asks for ("guard it under the pop lock"), same class as the existing tail re-check. Every other mutant on the changed lines has a named killer: hold-check condition (BUG-3/6 flips + test 2), tail `not item.through_mute` (test 1's `count == 1`), `_end_through_mute` / its `on_stop_all` call (BUG-3), navigation's `through_mute=st.stopped` on the muted side (test 2's shape, the four pins) — on the LIVE side a mutant `through_mute=True` is invisible to the existing live-path pins because nothing in the live path reads the flag except `on_stop_all`'s drop (⌃⌘M during a live nav replay would then lose the remainder for ⌃⌘S); flagging it here rather than adding a regression pin that cannot fail at base.
3. **Suite coherence** — extend, not new (above). No new test file, no TEST-MAP row needed.
4. **Tamper audit** — above: exactly the four decorator removals.
5. **Delta accounting** — above.

## Concerns for the controller

1. **Two carry sites outside Task A's fence do not carry `through_mute` (raised to `main` by message before any edit; no ruling received at report time).** `src/sonari/daemon/features/control.py:496` (`on_where_am_i`'s re-queue of the interrupted `cur`) and `src/sonari/daemon/features/chooser.py:136` (`_restore_and_clear`'s re-queue of the captured item) both copy `control_cue` off the interrupted item but not the new flag. After Task A, ⌃⌘W or a chooser open+cancel landing mid-way through a read-through-mute re-queues that item at the head of the stopped stream as ordinary muted content; the new hold check then holds, and the rest of that read is stranded (silent until the next queue clear). At base the `control_cue` carry kept it alive. Invisible to the synchronous FakeSpeaker in ordinary flows (no in-flight item exists during a handler), real in production where speech is asynchronous. Fix: `through_mute=cur.through_mute` at control.py:496 and `through_mute=c.through_mute` at chooser.py:136 — one keyword each, disjoint from Task B's `on_set_keepalive` and Task D's `on_set_voice` hunks — plus a pin in `tests/test_carried_control_cue.py` using its `_current_item` idiom. Recommend the controller lands it at integration (or amends the fence and I add it).
2. `on_repeat_last` after a muted read now continues the read after the repeat (the through-mute remainder is still at the head when the repeat's control cue has played). That is the ratified FULL read continuing, not a leak, and BUG-6 pins only `spoken[0]`; mentioned so the audition is not surprised.
3. TEST-MAP's "Open — CONFIRMED live bugs" table still lists the four bugs this branch closes; the map is outside Task A's fence — for the controller's integration pass.
