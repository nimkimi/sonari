# Sonari Fix Wave Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Close the fix-wave scope commissioned by the 2026-08-30 audition rulings (`scratchpad/e3-review/test-audit/AUDITION-LOG.md` §FIX-WAVE SCOPE): flip the in-scope strict-xfail bug pins to passing, make every spoken label use the one configured voice, reword the doctor rows, bind `skip_pile`, and adjudicate BUG-15.

**Architecture:** Six independent tasks on disjoint file sets, each on its own branch off `build/fix-wave` in its own worktree, merged back by the controller in order A→F. The control-cue cluster (Task A) replaces the too-coarse "mark a muted session's whole replay `control_cue`" with a narrow per-item `through_mute` flag that is delivered through the ORDINARY speaker path (attributable, repeatable, ⌃⌘M-stoppable, never outranking a live speaker). Everything else is a scoped, local fix.

**Tech Stack:** Python 3.9+ (stdlib only), pytest. Test harness = `tests/daemon_helpers.py` (`make_daemon()`, `FakeSpeaker`, `FakeSpearconCache`), autouse isolation in `tests/conftest.py`.

**Spec:** the rulings in `scratchpad/e3-review/test-audit/AUDITION-LOG.md`, the pins' own docstrings in `tests/test_*_integrity.py` (each names mechanism + ratified basis), and `scratchpad/e3-review/test-audit/BUG-PINS-REPORT.md`. Ratified read-through-mute behaviour: `docs/superpowers/specs/2026-08-28-receipts-design.md` §4.4 M3 (content IS delivered through a mute — his 2026-08-30 ruling: the FULL read).

## Global Constraints

- **Sacrificial HOME for every pytest run**: `SAC="$TMPDIR/<task>-home"; mkdir -p "$SAC"; HOME="$SAC" PYTHONDONTWRITEBYTECODE=1 /Users/Nima.Hakimi/Projects/private/sonari/.venv/bin/python -m pytest -q -p no:cacheprovider <args>`. Never `/var/folders` (`mktemp -d` is sandbox-blocked). After the last run: `find "$SAC" -mindepth 1 | wc -l` must print `0`.
- **Never touch** `~/.sonari`, `~/.local/bin`, the live daemon, `~/.claude`. Never run `sonari install`. Never `git add -A` — add files by name. No AI attribution / Claude-Session trailer in any commit message.
- **Interpreter**: `/Users/Nima.Hakimi/Projects/private/sonari/.venv/bin/python` (the editable install points at the main checkout, but `tests/conftest.py` inserts THIS worktree's `src/` at `sys.path[0]`, so tests import the worktree's code — verify once with `-c "import sonari; print(sonari.__file__)"` from inside a pytest run if in doubt: `python -m pytest tests/test_queue.py -q` then check a deliberate edit is seen).
- **Strict xfail pins are the RED step**: remove the `@pytest.mark.xfail(...)` decorator (whole decorator, keep the docstring) and run the test → it must FAIL for the documented reason before you touch source. `strict=True` means an XPASS would fail the suite, so the un-marking and the fix land in ONE commit.
- **Extend, don't fork**: consult `scratchpad/e3-review/test-audit/TEST-MAP.md` for the owning cluster; new tests go into the named existing file. A new test FILE requires a TEST-MAP.md row in the same commit. Never `_fix`/`_v2` files.
- **Tamper audit**: every edit that changes or deletes a PRE-EXISTING assertion is listed in the task report as `file::test — old claim → new claim — why the old claim pinned the bug`.
- **Delta accounting** in the report: tests added / modified / deleted vs. lines of source changed.
- **Never define a local FakeSpeaker**; use `make_daemon()`.
- **`tests/test_answerability.py`** is an AST guard over every `_enqueue(` call in `daemon/features/*.py`: keep `is_decision` a positional `False` literal at every new/changed enqueue site.
- Full suite at task end must be **N passed / 1 skipped / (14 − your flips) xfailed / 0 failed** where N ≥ 1816 + your additions. Report the exact counts.

---

## Task worktrees (controller creates; implementer works ONLY there)

| Task | Worktree | Branch | Files it may touch |
|---|---|---|---|
| A control-cue cluster | `~/projects/private/sonari-fw-a` | `fw/a-through-mute` | `src/sonari/queue.py`, `src/sonari/daemon/host.py` (speak loop, `_enqueue`, `_end_through_mute`), `src/sonari/daemon/features/navigation.py`, `src/sonari/daemon/features/playback.py`, tests |
| B keepalive | `~/projects/private/sonari-fw-b` | `fw/b-keepalive` | `src/sonari/daemon/keepalive.py`, `src/sonari/daemon/host.py` (`__init__` counters + `_keepalive_recheck` ONLY), `src/sonari/daemon/features/control.py` (`on_set_keepalive` ONLY), tests |
| C doctor | `~/projects/private/sonari-fw-c` | `fw/c-doctor` | `src/sonari/cli/doctor.py`, `src/sonari/cli/checkmeta.py`, tests |
| D one voice | `~/projects/private/sonari-fw-d` | `fw/d-one-voice` | `src/sonari/spearcon.py`, `src/sonari/daemon/bootstrap.py`, `src/sonari/config.py`, `src/sonari/daemon/features/control.py` (`on_set_voice` ONLY), tests |
| E skip_pile | `~/projects/private/sonari-fw-e` | `fw/e-skip-pile` | `src/sonari/platform/macos/hotkeys.py`, `src/sonari/keymap.py` (the `skip_pile` ACTIONS entry ONLY), `README.md` (generated island only), tests |
| F BUG-15 | `~/projects/private/sonari-fw-f` | `fw/f-mru-ghost` | `src/sonari/sessions.py`, tests |

A and B both touch `host.py` in different functions; B and D both touch `control.py` in different handlers — disjoint hunks, merged textually by the controller.

---

### Task A: Control-cue cluster — BUG-1, BUG-3, BUG-4, BUG-6 (one root cause)

**Tier:** fable — escalation flag: concurrency-critical (speak-loop lock discipline) + cross-cutting.

**Files:**
- Modify: `src/sonari/queue.py` (SpeechItem field + one peek method)
- Modify: `src/sonari/daemon/host.py:524-571` (`_enqueue`), `:1370-1577` (`_speak_loop_once`), new `_end_through_mute`
- Modify: `src/sonari/daemon/features/navigation.py:55-58, 104-107`
- Modify: `src/sonari/daemon/features/playback.py:206-229` (`on_stop_all`), `:355-365` (`on_repeat_last` re-enqueue)
- Test (flip): `tests/test_stopall_integrity.py` (BUG-1, BUG-3), `tests/test_chooser_integrity.py` (BUG-4), `tests/test_muted_read_integrity.py` (BUG-6)
- Test (extend): `tests/test_muted_read_gestures.py` (the M3 cluster home per TEST-MAP §1)

**Interfaces:**
- Produces: `SpeechItem.through_mute: bool = False`; `SpeechQueue.head_through_mute() -> bool`; `SpeechDaemon._enqueue(..., through_mute: bool = False)`; `SpeechDaemon._end_through_mute(st) -> None`.

**Why this design (read before coding).** Today `navigation.py` marks EVERY replayed transcript entry on a muted session `control_cue=True`. `control_cue` means three things at once in host.py: (1) voiced by the held branch `_pop_held_control_cue`, which scans every stopped stream BEFORE the speaker's own queue and therefore outranks a live session's queued decision (BUG-1), keeps playing after ⌃⌘M because stop-all silences by setting `stopped=True`, exactly the state the held branch drains (BUG-3), and keeps reading a session he deliberately left via the chooser (BUG-4); (2) exempt from `_attributed_text`'s folder prefix; (3) excluded from the `_last_utterance` capture, so ⌃⌘R answers stale (BUG-6). The read-through-mute CONTENT is not "the answer to a deliberate press" (queue.py:14-16) — only the orientation cue and the crossed folder cue are. So: content items get a NEW flag `through_mute` and are delivered by the ORDINARY speaker-path pop, which the hold check lets through only while (a) the speaker IS that stopped stream and (b) its head item is `through_mute`. Consequences, all intended: a live speaker's queue is never starved (the held scan only sees real control cues); ⌃⌘M drops the remainder (`on_stop_all` removes `through_mute` items) and the ONLY thing heard is "All stopped."; a chooser commit / jump that moves the voice elsewhere leaves the remainder inert in the muted stream (dropped at its next queue clear — ⌃⌘S-start, FLUSH, the next nav — the same fate as any pre-start pile); content is attributed and captured for ⌃⌘R like any content. After the read drains the voice HOLDS on the muted session exactly as today (doctor's "held (the voice is on a muted session…)" row documents that state) — do NOT let keep-going drift the voice off a stopped speaker; guard it under the pop lock.

- [ ] **Step 1: RED — un-mark the four pins**

Remove the `@pytest.mark.xfail(...)` decorators from `test_bug1_...`, `test_bug3_...` (`tests/test_stopall_integrity.py`), `test_bug4_...` (`tests/test_chooser_integrity.py`), `test_bug6_...` (`tests/test_muted_read_integrity.py`). Keep every docstring.

Run: `HOME="$SAC" PYTHONDONTWRITEBYTECODE=1 $PY -m pytest -q -p no:cacheprovider tests/test_stopall_integrity.py tests/test_chooser_integrity.py tests/test_muted_read_integrity.py`
Expected: 4 FAILED with the AssertionErrors listed in BUG-PINS-REPORT.md (`'B needs an answer now' in [...]`, `assert not ['old line 1', ...]`, `assert not stray`, `'the newest line' == 'old line 1'`).

- [ ] **Step 2: RED — write the three composition tests (extend `tests/test_muted_read_gestures.py`)**

Append to `tests/test_muted_read_gestures.py`:

```python
def _seed_two_turns(daemon, sid, n_old=3):
    for i in range(n_old):
        daemon.history.record(sid, "prose", "old line {0}".format(i))
        daemon.history.end_message(sid)
    daemon.history.start_turn(sid)
    daemon.history.record(sid, "prose", "the newest line")
    daemon.history.end_message(sid)


def test_skip_mid_muted_read_drops_the_cut_item_and_continues_the_read():
    """A read through the mute is one deliberate read: ⌃⌘. (SKIP) skips the
    item in flight and the read goes on with the next one -- the cut item is
    never replayed (through_mute items never re-queue on a cut)."""
    daemon, _, speaker, sessions, _ = make_daemon(foreground="B")
    _muted(daemon, sessions, "B", "/x/bravo")
    _seed_two_turns(daemon, "B")
    daemon.handle_message(_msg(MsgType.NAV, "B", to="prev_response"))
    daemon._speak_loop_once()          # "Oldest response."
    daemon._speak_loop_once()          # "old line 0"
    speaker.spoken.clear()
    # Simulate ⌃⌘. landing while "old line 1" is in flight: the FakeSpeaker
    # completes synchronously, so drive the cut through the daemon's own
    # cancel discipline -- cancel BEFORE the pop makes the next speak() report
    # not-completed (see FakeSpeaker.speak's cancel_epoch check).
    daemon.speaker.cancel()
    daemon._speak_loop_once()          # "old line 1" claimed, cut -> dropped, not re-queued
    for _ in range(4):
        daemon._speak_loop_once()
    assert speaker.spoken.count("old line 1") <= 1
    assert "old line 2" in speaker.spoken


def test_prose_arriving_behind_a_muted_read_stays_muted():
    """Only the replayed content is sanctioned. Live prose that lands in the
    muted session's queue BEHIND the replay is still muted output: after the
    replay drains, the loop holds and never reads it."""
    daemon, _, speaker, sessions, _ = make_daemon(foreground="B")
    _muted(daemon, sessions, "B", "/x/bravo")
    _seed_two_turns(daemon, "B", n_old=2)
    daemon.handle_message(_msg(MsgType.NAV, "B", to="prev_response"))
    daemon._enqueue("B", "prose", "fresh muted output", False, forward=True)
    for _ in range(8):
        daemon._speak_loop_once()
    assert "old line 1" in speaker.spoken
    assert "fresh muted output" not in speaker.spoken
    assert daemon._stream("B").stopped is True


def test_voice_holds_on_the_muted_session_after_the_read_drains():
    """Byte-identical post-read state: the voice stays held on the muted
    session (voice_state 'flowing', speaker stopped) -- keep-going must NOT
    drift the voice off a stopped speaker just because its queue ran dry."""
    daemon, _, speaker, sessions, _ = make_daemon(foreground="B")
    sessions.register("A", cwd="/x/alpha")
    _muted(daemon, sessions, "B", "/x/bravo")
    _seed_two_turns(daemon, "B", n_old=1)
    daemon._enqueue("A", "prose", "alpha has news", False)
    daemon.handle_message(_msg(MsgType.NAV, "B", to="prev_response"))
    for _ in range(6):
        daemon._speak_loop_once()
    assert "old line 0" in speaker.spoken
    assert sessions.speaker() == "B"
    assert "alpha has news" not in speaker.spoken
```

Check `FakeSpeaker.speak` in `tests/daemon_helpers.py` for how a cancel is observed (it compares `cancel_epoch` against `self.cancels`, or similar). If a pre-pop `cancel()` does NOT make the next `speak()` report not-completed, replace the first test's cut with whatever seam the fake offers (e.g. a `fail_next`/`interrupt` attribute) and say so in the report; if no seam exists, add the smallest honest one to `FakeSpeaker` (e.g. `self.cut_next = True` → the next `speak()` returns False and records the text) and document it in the report.

Run: `HOME="$SAC" PYTHONDONTWRITEBYTECODE=1 $PY -m pytest -q -p no:cacheprovider tests/test_muted_read_gestures.py`
Expected: the three new tests FAIL (today the skipped item replays / "fresh muted output" is read as a control cue-neighbour / etc.). If one of them PASSES against unchanged source, its scenario does not pin anything — rewrite it until it fails, or delete it and say why.

- [ ] **Step 3: `queue.py` — the flag and the peek**

In `SpeechItem`, after `control_cue`:

```python
    through_mute: bool = False  # a deliberate read's CONTENT on a muted stream
                                # (navigation's seek-and-play): delivered by the
                                # ordinary speaker-path pop while its stream is
                                # the speaker, never by the held branch. Not a
                                # control cue: prefixed, captured for repeat,
                                # dropped by stop-all, never re-queued on a cut.
```

In `SpeechQueue`, after `oldest_control_cue_id`:

```python
    def head_through_mute(self) -> bool:
        """True iff the head item is a through-mute read item -- the speak
        loop's hold check on a STOPPED speaker lets exactly that pop through."""
        return bool(self._items) and self._items[0].through_mute
```

- [ ] **Step 4: `host.py` — `_enqueue` carries it; `_end_through_mute`; the speak loop**

`_enqueue`: add parameter `through_mute: bool = False` (after `control_cue`) and pass `through_mute=through_mute` into `SpeechItem(...)`.

New method next to `_drop_pending`:

```python
    def _end_through_mute(self, st) -> None:
        """Revoke a read-through-mute on *st*: drop its queued remainder. The
        master quiet (⌃⌘M) calls this for every stream -- under stop-all
        NOTHING may speak but the acknowledgment (R7 'lasting quiet'). Caller
        holds self._lock (handlers run under the dispatch transaction)."""
        self._drop_pending(st.queue.remove_where(lambda it: it.through_mute))
```

`_speak_loop_once` — three edits:

(a) the hold check after the held branch:

```python
        fg0 = self.sessions.speaker()
        st0 = self._state._streams.get(fg0)
        if st0 is not None and st0.stopped and not st0.queue.head_through_mute():
            # Held: no control cue anywhere and no sanctioned read at the
            # head -- wait until woken (a new cue, a start, a stream change).
            # A through-mute head is a deliberate read's own content: it
            # pops below through the ORDINARY path (attributed, captured for
            # repeat, stoppable), never through the held scan above.
            self._state._wake.wait(self._poll_interval)
            self._state._wake.clear()
            return
```

(b) inside the locked pop block, immediately after `item = st.queue.pop_next() if st is not None else None`:

```python
            held = False
            if st is not None and st.stopped and (item is None or not item.through_mute):
                # Re-check INSIDE the lock: a clear/stop can land between the
                # hold check above and this pop. A stopped speaker yields only
                # its through-mute head; anything else goes back and the loop
                # holds -- keep-going must never drift the voice off a stopped
                # speaker just because its sanctioned read ran dry.
                if item is not None:
                    st.queue.enqueue_front(item)
                item = None
                held = True
            if item is None and not held and _stream_quiescent(st) and self._state._voice_state == "flowing":
```

(the existing keep-going `if` gains `and not held`).

(c) the tail re-queue:

```python
            if not completed and self._stream(item.session).stopped and not item.through_mute:
```

and extend that branch's comment: `A through-mute item is never re-queued: a cut (skip, stop-all, a barge-in) ends that item of the read -- re-queuing it would replay it through the mute on the next tick.`

Update the `_speak_loop_once` docstring paragraph that says the held branch voices "every gesture's answer": add one sentence — "A deliberate read's CONTENT on a muted session (SpeechItem.through_mute) is not a control cue; the ordinary pop delivers it while that stream is the speaker (see the hold check)."

- [ ] **Step 5: `navigation.py` — narrow the flag**

In `_nav` (lines 49-58) replace the comment + loop with:

```python
    # Seek-and-play: enqueue the target item AND every later one. On a MUTED
    # session the content rides `through_mute` (M3 "a press delivers what it
    # asked for" -- the FULL read, owner ruling 2026-08-30), NOT control_cue:
    # control_cue would make a whole transcript body immune to ⌃⌘M, invisible
    # to ⌃⌘R and higher-priority than a live session's decision (BUG-1/3/4/6).
    # Gated on `stopped` so the live/un-muted path stays byte-identical.
    for mid in ids[new:]:
        for e in ctx.host.history.entries_for_message(session, mid):
            ctx.host._enqueue(session, e.kind, e.text, False, entry=e,
                              through_mute=st.stopped)
```

In `_nav_response` (lines 103-107): same substitution (`through_mute=st.stopped`), comment "Gated on `stopped`, same reasoning as `_nav`'s seek-and-play loop above." stays.

- [ ] **Step 6: `playback.py` — stop-all revokes; repeat carries**

`on_stop_all`: inside the `for st in ctx.host._streams.values():` loop, after `st.announce_resume = False` add:

```python
        # BUG-3: a read through the mute is NOT exempt from the master quiet.
        # Drop its queued remainder here, under the lock; the in-flight item
        # (if any) is cut by the cancel below and never re-queued.
        ctx.host._end_through_mute(st)
```

`on_repeat_last`: in the `host._enqueue(cur.session, cur.kind, cur.text, cur.is_decision, ...)` re-enqueue of the cut item, add `through_mute=cur.through_mute,` (a captured through-mute item keeps its provenance, exactly as `control_cue` is carried).

- [ ] **Step 7: GREEN**

Run: `HOME="$SAC" PYTHONDONTWRITEBYTECODE=1 $PY -m pytest -q -p no:cacheprovider tests/test_stopall_integrity.py tests/test_chooser_integrity.py tests/test_muted_read_integrity.py tests/test_muted_read_gestures.py`
Expected: all PASS (4 flips + 3 new + the existing M3 tests).

Then the full suite. Expected breakage to triage (each is a tamper-audit line): tests that pinned `control_cue=True` on replayed content — look in `tests/test_held_control_cue.py`, `tests/test_control_cue_contract.py`, `tests/test_control_cue_flag.py`, `tests/test_carried_control_cue.py`, `tests/test_muted_press_receipts.py`. Where a test asserted the flag itself on a nav content item, re-target it to `through_mute`; where it asserted audible delivery, it must still pass unchanged (M3 is preserved). Any test that only passes with the OLD flag is pinning the bug — say so.

- [ ] **Step 8: Commit**

```bash
git add src/sonari/queue.py src/sonari/daemon/host.py src/sonari/daemon/features/navigation.py src/sonari/daemon/features/playback.py tests/test_stopall_integrity.py tests/test_chooser_integrity.py tests/test_muted_read_integrity.py tests/test_muted_read_gestures.py  # + any test you re-targeted
git commit -m "fix(mute): deliver a read through the mute via the speaker path, not as control cues

navigation marked a muted session's whole replay control_cue, which made it
immune to stop-all, invisible to repeat and higher-priority than a live
session's decision (BUG-1/3/4/6). Replayed content now rides a narrow
through_mute flag: popped by the ordinary path only while its stream is the
speaker, dropped by stop-all, never re-queued on a cut."
```

---

### Task B: Keepalive — BUG-9 (off-then-on edge lost) and BUG-14 (one failed spawn = permanent give-up)

**Tier:** sonnet.

**Files:**
- Modify: `src/sonari/daemon/keepalive.py:220-231` (`_spawn_locked`)
- Modify: `src/sonari/daemon/host.py` (`__init__`: two int fields; `_keepalive_recheck` `if reap:` block ONLY)
- Modify: `src/sonari/daemon/features/control.py:284-299` (`on_set_keepalive`)
- Test (flip): `tests/test_keepalive_integrity.py` (both pins; BUG-9's driver is rewritten — see Step 1)
- Test (extend): `tests/test_keepalive_manager.py` (`test_spawn_failure_goes_degraded_not_raise` is re-targeted), `tests/test_keepalive_toggle.py`

**Interfaces:**
- Produces: `SpeechDaemon._keepalive_off_seq: int`, `SpeechDaemon._keepalive_off_applied: int` (host-private).

**Design.** Single-writer discipline stays binding: the handler never touches the manager. BUG-9: the handler RECORDS an OFF request (`_keepalive_off_seq += 1`); the loop's reaping recheck REPLAYS it (`set_enabled(False)` once per unapplied OFF, then `set_enabled(<config>)`), so the manager observes the False→True edge that forgives a give-up even when both presses landed inside one utterance. A monotonic sequence number (not a bool) survives the handler-vs-loop race (a bump after the read is applied on the next tick). BUG-14: a spawn that cannot start is ONE strike toward `GIVEUP_N` with `_last_death` stamped (so the tick path backs off `BACKOFF_S`), degraded only at the fifth — the spec's own parenthetical ("afplay missing … If 5 consecutive spawns die within 2s each").

- [ ] **Step 1: RED — un-mark both pins; correct BUG-9's driver**

Remove both `@pytest.mark.xfail` decorators in `tests/test_keepalive_integrity.py`. In `test_bug9_...`, replace the two raw config writes

```python
    config["keepalive_enabled"] = False
    config["keepalive_enabled"] = True
```

with the product's real write path (the docstring's own scenario is "two SET_KEEPALIVE messages that land between two rechecks"):

```python
    from sonari.protocol import MsgType, PROTOCOL_VERSION
    daemon.handle_message({"v": PROTOCOL_VERSION, "type": MsgType.SET_KEEPALIVE,
                           "session": "A", "enabled": False})
    daemon.handle_message({"v": PROTOCOL_VERSION, "type": MsgType.SET_KEEPALIVE,
                           "session": "A", "enabled": True})
```

(`save_config` is repointed by conftest's isolation; if the handler's `save_config` writes anywhere, the residue check at the end will catch it.) Tamper-audit line for the report: "test_bug9 driver: raw dict writes → two SET_KEEPALIVE messages — the pin's docstring describes the message path; raw writes bypass the only place an OFF edge can be recorded without breaking single-writer discipline."

Run: `HOME="$SAC" PYTHONDONTWRITEBYTECODE=1 $PY -m pytest -q -p no:cacheprovider tests/test_keepalive_integrity.py`
Expected: 2 FAILED (`'degraded' == 'running'`; `assert 0 == 1`).

- [ ] **Step 2: RED — extend the unit pins**

`tests/test_keepalive_manager.py`: re-target `test_spawn_failure_goes_degraded_not_raise` (it pins the bug — tamper line: "old claim: one OSError → degraded; new claim: one OSError → strike 1, not degraded; GIVEUP_N failures → degraded; the old assertion asserted exactly the behaviour BUG-14 names"):

```python
def test_spawn_failure_is_one_strike_and_five_strikes_degrade():
    FakeTimer.instances = []
    def popen(cmd):
        raise OSError("no afplay")
    mgr = KeepAliveManager(popen=popen, timer_factory=FakeTimer,
                           clock=lambda: 0.0)
    mgr.set_active(True)                          # must not raise
    assert mgr._fast_deaths == 1
    assert mgr.status() == "running"
    for _ in range(KeepAliveManager.GIVEUP_N - 1):
        mgr.set_active(True)                      # ensure-branch retries, one strike each
    assert mgr.status() == "degraded"
```

`tests/test_keepalive_toggle.py`, append:

```python
def test_off_then_on_inside_one_utterance_is_replayed_as_an_edge():
    """Both presses land before the loop's next reaping recheck (the voice is
    mid-utterance). The handler records the OFF; the ONE writer replays it so
    the manager sees False->True and forgives a give-up."""
    daemon, _, _, sessions, config = make_daemon(foreground="A")
    sessions.register("A", cwd="/x/a")
    calls = []
    daemon.keepalive.set_enabled = lambda on: calls.append(on)
    daemon.handle_message(_msg(MsgType.SET_KEEPALIVE, "A", enabled=False))
    daemon.handle_message(_msg(MsgType.SET_KEEPALIVE, "A", enabled=True))
    assert calls == []                           # handler never touched the manager
    daemon._keepalive_recheck(reap=True)
    assert calls == [False, True]
    daemon._keepalive_recheck(reap=True)
    assert calls == [False, True, True]          # the OFF is replayed exactly once
```

(Adapt `_msg`/imports to that file's existing helpers.)

Run: `HOME="$SAC" ... $PY -m pytest -q -p no:cacheprovider tests/test_keepalive_manager.py tests/test_keepalive_toggle.py`
Expected: the two tests FAIL.

- [ ] **Step 3: `keepalive.py` — one strike, not a latch**

Replace `_spawn_locked`'s except branch:

```python
        except Exception:
            # A player that cannot even START is one strike toward the
            # GIVEUP_N bound -- the spec's own "afplay missing" case -- not an
            # immediate, permanent give-up: a transient fork failure (EAGAIN
            # under load, a momentarily unreadable SONARI_DIR) must not latch
            # _degraded until the next presence edge, which never arrives
            # while the owner is actively working. _last_death paces the tick
            # path's retry by BACKOFF_S, exactly like an observed fast death.
            self._fast_deaths += 1
            self._last_death = self._clock()
            if self._fast_deaths >= self.GIVEUP_N:
                self._degraded = True
            return
```

- [ ] **Step 4: `control.py` + `host.py` — record the OFF, replay it once**

`on_set_keepalive`, after `ctx.host.config["keepalive_enabled"] = v`:

```python
    if not v:
        # BUG-9: an OFF press must survive to the loop's next reaping recheck
        # even when the ON follows inside the same utterance. Recording a
        # sequence number (not a level) keeps single-writer discipline: the
        # manager is still touched only by _keepalive_recheck.
        ctx.host._keepalive_off_seq += 1
```

Update the handler's docstring comment: "Config mutation + persistence + an OFF-edge record ONLY".

`host.py` `__init__`: next to the other keepalive fields add `self._keepalive_off_seq = 0` and `self._keepalive_off_applied = 0` (find the `_keepalive_reported = False` line and put them beside it). In `_keepalive_recheck`, replace the `if reap:` set_enabled block:

```python
            if reap:
                seq = self._keepalive_off_seq
                if seq != self._keepalive_off_applied:
                    # Replay the recorded OFF so the ON below is an observed
                    # False->True EDGE (set_enabled forgives a give-up on the
                    # edge, never the level). This site is lock-free, so the
                    # reap inside set_enabled(False) stalls only this tick.
                    self._keepalive_off_applied = seq
                    self.keepalive.set_enabled(False)
                self.keepalive.set_enabled(
                    bool(self.config.get("keepalive_enabled", True)))
```

Add to the SINGLE-WRITER paragraph of the docstring: "SET_KEEPALIVE's handler additionally bumps `_keepalive_off_seq` on an OFF; this block replays each unapplied OFF once, so an off-then-on pair that landed inside one utterance still reaches the manager as an edge (BUG-9)."

- [ ] **Step 5: GREEN + full suite + commit**

Run the four keepalive files, then the full suite. `tests/test_keepalive_wiring.py::test_config_is_applied_only_on_the_reaping_tick` and `test_handler_never_calls_the_manager` must still pass unchanged.

```bash
git add src/sonari/daemon/keepalive.py src/sonari/daemon/host.py src/sonari/daemon/features/control.py tests/test_keepalive_integrity.py tests/test_keepalive_manager.py tests/test_keepalive_toggle.py
git commit -m "fix(keepalive): count a failed spawn as one strike; replay an off-then-on toggle as an edge

_spawn_locked latched degraded on the first Popen error, bypassing the
5-strike bound (BUG-14). SET_KEEPALIVE off then on inside one utterance
collapsed into one same-value set_enabled(True), so the forgiving edge was
never observed (BUG-9); the handler now records the OFF and the loop's
single writer replays it once."
```

---

### Task C: Doctor — BUG-7, BUG-10, BUG-11 + row rewording

**Tier:** sonnet.

**Files:**
- Modify: `src/sonari/cli/doctor.py` (`_keepalive_row`, `_speech_path_row` wording, `_voice_row`, new `_claude_plugin_row`, `doctor()` wiring, restore-health wording)
- Modify: `src/sonari/cli/checkmeta.py` (`_SPOKEN` entry)
- Test (flip): `tests/test_doctor_voice_integrity.py` (all three pins)
- Test (extend): `tests/test_doctor_voice_row.py`, `tests/test_cli_doctor.py`, `tests/test_keepalive_doctor.py`, `tests/test_doctor_speech_path.py`, `tests/test_doctor_restore_health.py`

**Interfaces:**
- Produces: `_voice_row(st, list_voices=None, neural_ok=None)`; `_claude_plugin_row(settings_path=None) -> tuple`; new row name `"Claude Code plugin"` (fail-class, spoken as "Claude Code plugin").

**Design.**
- BUG-7/BUG-11 share `_voice_row`; the ORDER of checks is what satisfies both pins. A configured **Kokoro** voice is judged by neural HEALTH (`kokoro.is_installed() or kokoro_provision.neural_healthy(str(paths.APP_DIR))`) — the venv's mere presence is what the daemon raises on (BUG-11). A configured **native** voice is judged against the NATIVE entries of the listing; a listing with ZERO native entries means `say -v ?` failed (a Mac always has native voices), so that is the spec's "unreadable listing" → fail-open green (BUG-7). `doctor()` computes the neural verdict ONCE and feeds both the voice row and the existing "neural voices" row (`neural_healthy` shells out to the venv python — never twice per doctor run).
- BUG-10: a new neutral, fail-class row reads Claude Code's own record of the plugin: `~/.claude/settings.json` → `enabledPlugins` has a key whose name before `@` is `sonari` and whose value is true (verified on the owner's machine: `{"sonari@sonari": true}`). Path via `pathlib.Path.home()` so the sacrificial HOME governs tests. `hooks_doctor_row` is untouched.
- Rewording (owner ruling, audition item 5): fix plurals, "the same silent player" → "the oldest silent player", pass over the receipts-era rows. Every changed string is listed in the report for his audition.

- [ ] **Step 1: RED — un-mark the three pins**

Remove the three decorators in `tests/test_doctor_voice_integrity.py`.
Run: `HOME="$SAC" ... $PY -m pytest -q -p no:cacheprovider tests/test_doctor_voice_integrity.py`
Expected: 3 FAILED.

- [ ] **Step 2: RED — wording + plugin-row tests**

Append to `tests/test_doctor_voice_row.py`:

```python
def test_voice_row_fails_open_for_a_native_voice_when_only_kokoro_names_are_listed():
    """`say -v ?` failed but the neural venv is provisioned: the union is
    kokoro-only. That is an unreadable NATIVE listing -> fail open."""
    row = _voice_row({"voice": "Voice 1"}, list_voices=lambda: ["af_heart", "bf_emma"])
    assert row == ("voice", True, "voice listing unavailable")


def test_voice_row_is_red_for_a_kokoro_voice_whose_engine_cannot_load():
    row = _voice_row({"voice": "af_heart"},
                     list_voices=lambda: ["Samantha", "af_heart"], neural_ok=False)
    assert row[0] == "voice" and row[1] is False
    assert "af_heart" in row[2] and "sonari voices install" in row[2]


def test_voice_row_is_green_for_a_kokoro_voice_whose_engine_loads():
    row = _voice_row({"voice": "af_heart"},
                     list_voices=lambda: ["Samantha", "af_heart"], neural_ok=True)
    assert row == ("voice", True, "af_heart")
```

Append to `tests/test_cli_doctor.py` (adapt to its `_patches`/`_run` helpers; note `_patches` mocks `os.path.exists` → True, so drive the plugin row by writing a real fixture file under the sacrificial HOME):

```python
import json, os, pathlib
from sonari.cli.doctor import _claude_plugin_row


def _settings(tmp_path, enabled):
    p = tmp_path / "settings.json"
    p.write_text(json.dumps({"enabledPlugins": enabled}), encoding="utf-8")
    return p


def test_claude_plugin_row_is_green_when_sonari_is_enabled(tmp_path):
    name, ok, detail = _claude_plugin_row(_settings(tmp_path, {"sonari@sonari": True}))
    assert (name, ok) == ("Claude Code plugin", True)
    assert "sonari@sonari" in detail


def test_claude_plugin_row_is_red_when_sonari_is_disabled_or_absent(tmp_path):
    assert _claude_plugin_row(_settings(tmp_path, {"sonari@sonari": False}))[1] is False
    assert _claude_plugin_row(_settings(tmp_path, {"other@x": True}))[1] is False


def test_claude_plugin_row_is_red_with_no_claude_code_settings_at_all(tmp_path):
    name, ok, detail = _claude_plugin_row(tmp_path / "missing.json")
    assert ok is False and "/plugin" in detail


def test_claude_plugin_row_reads_the_home_settings_by_default():
    home = pathlib.Path(os.environ["HOME"])          # conftest's sacrificial HOME
    (home / ".claude").mkdir(exist_ok=True)
    (home / ".claude" / "settings.json").write_text(
        json.dumps({"enabledPlugins": {"sonari@sonari": True}}), encoding="utf-8")
    assert _claude_plugin_row()[1] is True


def test_claude_plugin_row_is_spoken_by_name_and_is_not_warn_class():
    from sonari.cli import checkmeta
    assert checkmeta.spoken_name("Claude Code plugin") == "Claude Code plugin"
    assert not checkmeta.is_warn("Claude Code plugin")
```

Wording tests — add ONE test per changed string in the file that already owns the row (`test_keepalive_doctor.py` for the keepalive row, `test_doctor_speech_path.py` for the stuck-loop sentence, `test_doctor_restore_health.py` for the session count), asserting the exact new detail for n=1 and n=2, e.g.:

```python
def test_stalled_chain_names_the_oldest_player_with_a_singular_minute():
    _, ok, detail = _keepalive_row({"keepalive": "running", "keepalive_oldest_player_age_s": 400.0})
    assert ok is False
    assert detail.startswith("the oldest silent player has held the audio device for 6 minutes")
```

Run the five files. Expected: new tests FAIL (`_claude_plugin_row` undefined; strings differ).

- [ ] **Step 3: `_voice_row`**

```python
def _neural_ok() -> bool:
    """Can the daemon actually synthesize a Kokoro voice? Importable here, or
    healthy in the provisioned venv -- PRESENCE of the venv is not enough
    (BUG-11): tts.py raises on every utterance when the import fails."""
    from sonari import kokoro, kokoro_provision
    return bool(kokoro.is_installed()
                or kokoro_provision.neural_healthy(str(paths.APP_DIR)))


def _voice_row(st, list_voices=None, neural_ok=None):
    """The configured voice must actually be usable. (Docstring: keep the
    existing paragraph, then add:)

    Two voice families, two questions. A Kokoro voice is usable iff the neural
    engine LOADS (neural_ok) -- the venv's presence alone is what made this row
    green over a daemon raising on every utterance (BUG-11). A native voice is
    usable iff it appears among the listing's NATIVE entries; a listing with
    no native entry at all means `say -v ?` failed (a Mac always has native
    voices), which is the spec's unreadable-listing case: fail open (BUG-7 --
    the old guard fired only on an EMPTY union, which the Kokoro names defeat).
    """
    from sonari import kokoro
    voice = st.get("voice")
    if voice is None:
        from sonari.config import load_config
        try:
            voice = load_config().get("voice")
        except Exception:
            voice = None
    if not voice:
        return ("voice", True, "system default")
    if kokoro.is_kokoro_voice(voice):
        if neural_ok is None:
            neural_ok = _neural_ok()
        if neural_ok:
            return ("voice", True, voice)
        return ("voice", False,
                "the configured neural voice, {0}, cannot load - every "
                "utterance will fail. Run: sonari voices install.".format(voice))
    if list_voices is None:
        from sonari.platform import get_platform
        list_voices = get_platform().tts.list_voices
    try:
        installed = list(list_voices() or [])
    except Exception:
        installed = []
    native = [v for v in installed if not kokoro.is_kokoro_voice(v)]
    if not native:
        # Fail open. A doctor that cries wolf about a working voice is worse
        # than one that stays quiet.
        return ("voice", True, "voice listing unavailable")
    if voice in native:
        return ("voice", True, voice)
    return ("voice", False,
            "the configured voice, {0}, is not installed - every utterance "
            "will fail. Run: sonari voice, to hear what is installed, then: "
            "sonari voice {1}.".format(voice, "<a name>"))
```

In `doctor()`: compute `neural_ok` once before the voice row — `neural_enabled = kp.neural_enabled()`; `neural_ok = _neural_ok() if (needed) else ...` — simplest: `neural_ok = None` and let `_voice_row` compute lazily ONLY for a Kokoro voice, and have the "neural voices" row reuse it: restructure that row to `elif (neural_ok if neural_ok is not None else kp.neural_healthy(...))`. Keep it readable; the requirement is "at most one `neural_healthy` shell-out per doctor run".

- [ ] **Step 4: `_claude_plugin_row` + checkmeta + wiring**

```python
def _claude_plugin_row(settings_path=None):
    """Is the sonari plugin ENABLED in Claude Code? Every hook Sonari hears
    comes from Claude Code firing this plugin's hooks/hooks.json -- so a
    disabled (or never-installed) plugin is the single most probable cause of
    total silence, and the only row on this path that observes Claude Code's
    own state (BUG-10). Reads ~/.claude/settings.json's enabledPlugins map
    (verified shape: {"sonari@<marketplace>": true}). Fail-class, not warn:
    with no hook firing, doctor must not speak 'healthy'."""
    import json
    from pathlib import Path
    path = Path(settings_path) if settings_path is not None else (
        Path.home() / ".claude" / "settings.json")
    try:
        with open(str(path), "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except FileNotFoundError:
        return ("Claude Code plugin", False,
                "no Claude Code settings at {0} - in Claude Code run /plugin "
                "and enable sonari".format(path))
    except (OSError, ValueError) as exc:
        return ("Claude Code plugin", False, "cannot read {0}: {1}".format(path, exc))
    enabled = data.get("enabledPlugins") if isinstance(data, dict) else None
    on = [k for k, v in (enabled or {}).items()
          if isinstance(k, str) and k.split("@", 1)[0] == "sonari" and v]
    if on:
        return ("Claude Code plugin", True, "enabled ({0})".format(on[0]))
    return ("Claude Code plugin", False,
            "the sonari plugin is not enabled in Claude Code, so no hook can "
            "reach Sonari and every session is silent - in Claude Code run "
            "/plugin and enable sonari")
```

`doctor()`: append `results.append(_claude_plugin_row())` right after the `hooks_doctor_row()` line, wrapped in the same `try/except Exception` idiom as its neighbours. `checkmeta._SPOKEN["Claude Code plugin"] = "Claude Code plugin"`; NOT in `_WARN`.

Expect existing doctor tests that asserted an all-green verdict under the sacrificial HOME to go red — for each, write the fixture `settings.json` (helper in that test file) rather than mocking the row away; list each edit as a tamper line ("added the Claude Code enablement fixture the row now requires").

- [ ] **Step 5: rewording**

- `_keepalive_row`: `"the oldest silent player has held the audio device for {0} minute{1} - the overlap chain stalled and Bluetooth clipping will come back. Run: sonari keepalive off, then sonari keepalive on."` with `minutes = int(age // 60)`, `s = "" if minutes == 1 else "s"`.
- `_speech_path_row` stuck sentence: `"{n} item{s1} {verb} waiting in {k} live session{s2} and nothing has been spoken {since} - the speak loop is stuck, not idle. Restart it: sonari install."` (`verb` = "is"/"are").
- restore health: `"{n} session{s}, saved {age_h:.1f}h ago"`.
- Pass over the other receipts-era rows (`degraded: …`, the voice-row sentences, `held (…)`) for plural/grammar only — do NOT change meaning; list every touched string in the report.

- [ ] **Step 6: GREEN + full suite + commit**

```bash
git add src/sonari/cli/doctor.py src/sonari/cli/checkmeta.py tests/test_doctor_voice_integrity.py tests/test_doctor_voice_row.py tests/test_cli_doctor.py tests/test_keepalive_doctor.py tests/test_doctor_speech_path.py tests/test_doctor_restore_health.py  # + any fixture-adjusted test
git commit -m "fix(doctor): judge a Kokoro voice by engine health, fail open on an unreadable native listing, observe Claude Code's plugin enablement; reword rows

The voice row was green over a present-but-broken Kokoro venv (BUG-11) and
red over a working native voice whenever say -v ? failed under a provisioned
venv (BUG-7). Nothing on doctor's path observed whether Claude Code can fire
a hook at all (BUG-10): a fail-class 'Claude Code plugin' row now reads
~/.claude/settings.json's enabledPlugins. Plurals fixed; 'the same silent
player' -> 'the oldest silent player' (audition ruling, 2026-08-30)."
```

---

### Task D: One voice for everything — spearcons render in the configured voice

**Tier:** sonnet.

**Files:**
- Modify: `src/sonari/spearcon.py` (`SpearconCache.__init__`, new `set_voice`, `_key`, `generate`, `get`/`pregenerate` gating)
- Modify: `src/sonari/daemon/bootstrap.py:138-146`
- Modify: `src/sonari/config.py` (`DEFAULTS`: retire `spearcon_voice`)
- Modify: `src/sonari/daemon/features/control.py:244-252` (`on_set_voice`)
- Test (extend): `tests/test_spearcon.py`, `tests/test_config.py`, `tests/test_daemon_spearcon.py` (or the control-handler test file that owns `SET_VOICE`)

**Interfaces:**
- Produces: `SpearconCache(cache_dir, voice=None, rate=525, popen=None, voice_lister=None)`; `SpearconCache.set_voice(voice) -> None`; `SpearconCache.renderable: bool`.

**Design / evidence.** The chooser-release announcement he heard in "a random low-quality voice" is the `{folder}.` landing cue's spearcon: `bootstrap.py` builds the cache with `cfg["spearcon_voice"]` = `"Samantha"` @ 525 wpm while his main voice is `"Voice 1"` (Siri). Verified 2026-08-30 that `say -v "Voice 1" -r 525 -o x.aiff "sonari"` renders (0.23 s, 10 KB) outside the sandbox. Ruling: ONE VOICE FOR EVERYTHING → the spearcon voice IS `config["voice"]`; `spearcon_voice` is retired (his persisted config.json still carries `"spearcon_voice": "Samantha"`, so merely changing the default would not fix him — the key must stop being READ). `spearcon_rate` (the time-compression) stays. A Kokoro main voice cannot be rendered by `say` → the cache is not renderable: `get()` returns None without spawning, `pregenerate` is a no-op, and every folder cue falls back to plain speech through the main (Kokoro) voice — still one voice. Keying stays `voice|rate|label` (`""` for a None voice) so the change re-keys cleanly and stale Samantha files age out via `cleanup()`. `SET_VOICE` at runtime re-points the cache (`set_voice`) so no daemon restart is needed. The SP5 catch-up summary "island voice" (`summary_voice`) is a separately ear-ratified design and is NOT touched here — flagged for the owner in the report.

- [ ] **Step 1: RED — tests**

`tests/test_config.py`: remove `"spearcon_voice"` from the expected-keys set; change `test_spearcon_defaults` to `assert "spearcon_voice" not in DEFAULTS` + `assert DEFAULTS["spearcon_rate"] == 525` (tamper line: "key retired by the one-voice ruling 2026-08-30").

`tests/test_spearcon.py`, append (reuse that file's `_recording()`/`_script()` helpers; read them first):

```python
def test_default_voice_is_none_and_omits_the_voice_flag(tmp_path):
    calls, popen = _recording()
    cache = SpearconCache(tmp_path, rate=525, popen=popen,
                          voice_lister=lambda: _VOICE_LIST_WITH_SAMANTHA)
    cache.generate("backend")
    assert calls[0] == ["sh", "-c", _script(cache, "backend", calls[0][2], voice=False)]


def test_set_voice_rekeys_and_switches_the_render_voice(tmp_path):
    calls, popen = _recording()
    cache = SpearconCache(tmp_path, voice="Samantha", rate=525, popen=popen,
                          voice_lister=lambda: "Samantha en_US # x\nAlex en_US # y\n")
    before = cache.path_for("backend")
    cache.set_voice("Alex")
    assert cache.path_for("backend") != before
    cache.generate("backend")
    assert "-v Alex" in calls[0][2]


def test_a_kokoro_voice_makes_the_cache_unrenderable_and_silent(tmp_path):
    calls, popen = _recording()
    cache = SpearconCache(tmp_path, voice="af_heart", rate=525, popen=popen,
                          voice_lister=lambda: "Samantha en_US # x\n")
    assert cache.renderable is False
    assert cache.get("backend") is None
    cache.pregenerate(["backend", "frontend"])
    assert calls == []                      # never a doomed `say -v af_heart`
    cache.set_voice("Samantha")
    assert cache.renderable is True
```

`tests/test_daemon_spearcon.py`, append (uses `make_daemon`'s `FakeSpearconCache` — add a `set_voice(v)` recorder to that fake in `tests/daemon_helpers.py`: `self.voices: list = []` and `def set_voice(self, v): self.voices.append(v)`):

```python
def test_set_voice_repoints_the_spearcon_cache():
    daemon, _, _, sessions, config = make_daemon(foreground="A")
    sessions.register("A", cwd="/x/a")
    daemon.handle_message({"v": PROTOCOL_VERSION, "type": MsgType.SET_VOICE,
                           "session": "A", "voice": "Alex"})
    assert daemon._spearcons.voices == ["Alex"]
    assert config["voice"] == "Alex"
```

Bootstrap wiring test: find the existing bootstrap test file (`grep -ln "SpearconCache" tests/*.py`) and add a test that the cache is constructed with `voice=cfg["voice"]` (patch `sonari.spearcon.SpearconCache` with a recorder and call the bootstrap builder with a config whose `voice` is `"Voice 1"` and a stale `spearcon_voice: "Samantha"`; assert the recorded `voice == "Voice 1"`). If bootstrap is not unit-testable without side effects, say so and cover it with a source-text structural assertion (`"spearcon_voice" not in bootstrap.py source`) — state the choice.

Run the four files. Expected: new tests FAIL.

- [ ] **Step 2: `spearcon.py`**

```python
class SpearconCache:
    def __init__(self, cache_dir, voice=None, rate: int = 525,
                 popen=None, voice_lister=None) -> None:
        self._dir = Path(cache_dir)
        self._rate = rate
        self._popen = popen or subprocess.Popen
        self._lister = voice_lister or _default_voice_lister
        self._voice = None
        self._voice_available = False
        self.renderable = True
        self.set_voice(voice)

    def set_voice(self, voice) -> None:
        """Point the cache at *voice* -- THE configured main voice (one voice for
        everything, owner ruling 2026-08-30; the separate spearcon_voice key is
        retired). None == `say`'s system default. A Kokoro voice cannot be
        rendered by `say`, so the cache becomes unrenderable: get() always misses
        without spawning and every folder cue falls back to plain speech through
        the main voice. Re-keys the cache (voice is part of the key), so a switch
        never replays a stale voice. One `say -v ?` per call, never on the hot path."""
        from sonari import kokoro
        self._voice = voice
        if voice is not None and kokoro.is_kokoro_voice(voice):
            self.renderable = False
            self._voice_available = False
            return
        self.renderable = True
        self._voice_available = (voice is not None
                                 and _voice_is_available(voice, self._lister))
```

`_key`: `raw = "{0}|{1}|{2}".format(self._voice or "", self._rate, short)`.
`get`: `if not self.renderable: return None` before the exists check. `generate`: `if not short or not self.renderable: return None`. `pregenerate`: `if not self.renderable: return` first. Update the module docstring's first paragraph: "rendered once in the configured main voice and cached".

Verify `from sonari import kokoro` is cheap (no kokoro_onnx import at module import time) — `grep -n "^import\|^from" src/sonari/kokoro.py`; if it is heavy, import `is_kokoro_voice` lazily inside `set_voice` (as written above) and note it.

- [ ] **Step 3: `bootstrap.py`, `config.py`, `control.py`**

bootstrap: `SpearconCache(SONARI_DIR / "spearcons", voice=cfg.get("voice"), rate=cfg.get("spearcon_rate", 525))`. config: delete the `"spearcon_voice": "Samantha",` line (leave `spearcon_rate`). control `on_set_voice`, after `ctx.host.speaker.set_voice(voice)`:

```python
    if ctx.host._spearcons is not None:
        ctx.host._spearcons.set_voice(voice)     # one voice for everything
```

- [ ] **Step 4: GREEN + full suite + commit**

```bash
git add src/sonari/spearcon.py src/sonari/daemon/bootstrap.py src/sonari/config.py src/sonari/daemon/features/control.py tests/test_spearcon.py tests/test_config.py tests/test_daemon_spearcon.py tests/daemon_helpers.py  # + bootstrap test file
git commit -m "fix(voice): render spearcons in the configured main voice

The folder call-signs (chooser landing, crossed nav/jump cues, decision
preludes) rendered in a separate spearcon_voice (Samantha @ 525 wpm) -- the
'random low-quality voice' heard on chooser release. The cache now follows
config['voice'] (re-pointed on SET_VOICE) and is silent for a Kokoro main
voice, which say cannot render; spearcon_voice is retired."
```

---

### Task E: Bind `skip_pile` by default (⌃⌘⇧↓)

**Tier:** sonnet.

**Files:**
- Modify: `src/sonari/platform/macos/hotkeys.py:115-126` (`extra_default_bindings`)
- Modify: `src/sonari/keymap.py:191-199` (`skip_pile` `proposed` → `None`; doc unchanged)
- Modify: `README.md` — ONLY via `.venv/bin/python scripts/gen_docs.py` (generated island)
- Test (extend): `tests/test_keymap.py`

**Design.** Decision 5 (2026-08-30): `skip_pile` gets a default chord ("drain pile, stay quiet"); the per-item `skip` stays unbound (optional — not spent without his ear). The chord is the one the docs have advertised as the suggested binding: **Ctrl+Cmd+Shift+↓** (mirrors `chooser_step_prev` = base chord + Shift; distinct Carbon hotkey from `nav_next_response` = ⌃⌘↓). His live `~/.sonari/keymap.json` merges OVER defaults per action (`load_keymap`), so a new default applies to his install at the next `sonari install`/hotkeyd resolve without touching his file — say this in the report.

- [ ] **Step 1: RED**

Append to `tests/test_keymap.py`:

```python
def test_skip_pile_default_binding_is_ctrl_cmd_shift_down_on_macos(mac):
    km = keymap.default_keymap()
    assert km["skip_pile"] == {"key": "down", "mods": ["ctrl", "cmd", "shift"]}
    resolved = {e["action"]: e for e in keymap.resolve_keymap(km)}
    assert "skip_pile" in resolved
    assert resolved["skip_pile"]["keyCode"] == resolved["nav_next_response"]["keyCode"]
    assert resolved["skip_pile"]["modifiers"] != resolved["nav_next_response"]["modifiers"]


def test_skip_stays_unbound_by_default():
    assert "skip" not in keymap.default_keymap()
```

(Check the exact mods spelling `extra_default_bindings` uses for `chooser_step_prev` — `base + ["shift"]` — and match it.)

Run: `HOME="$SAC" ... $PY -m pytest -q -p no:cacheprovider tests/test_keymap.py tests/test_docs_sync.py`
Expected: the new test FAILS; `test_docs_sync` still passes (README not yet stale).

- [ ] **Step 2: bind + regenerate**

`hotkeys.py` `extra_default_bindings`: add `"skip_pile": {"key": "down", "mods": base + ["shift"]},` with a comment line in the docstring list: `#  - pile-skip = ⌃⌘⇧↓ (Decision 5, 2026-08-30: drain the pile, stay quiet)`. `keymap.py` `skip_pile`: `"proposed": None,` (bound now; the README table renders bound rows from the default keymap). Regenerate: `/Users/Nima.Hakimi/Projects/private/sonari/.venv/bin/python scripts/gen_docs.py` then `git diff README.md` — the only change must be `skip_pile` moving from the unbound table to the bound table.

- [ ] **Step 3: GREEN + full suite + commit**

`test_no_two_default_actions_share_a_key`, `test_full_default_keymap_resolves_without_duplicate_hotkeys`, `test_docs_sync.py` must pass.

```bash
git add src/sonari/platform/macos/hotkeys.py src/sonari/keymap.py README.md tests/test_keymap.py
git commit -m "feat(keymap): bind skip_pile to ctrl-cmd-shift-down by default

Decision 5 (2026-08-30): the pile-skip gets a default chord so a muted
session's backlog can be settled without reading it; the per-item skip
stays unbound."
```

---

### Task F: BUG-15 adjudication — MRU ghost from an unregistered OS-focus match

**Tier:** sonnet.

**Files:**
- Modify: `src/sonari/sessions.py:316-343` (`_resolve_os_focus`)
- Test (extend): `tests/test_session_numbers_mru.py`

**Adjudication to perform first (write the verdict into the report).** `_resolve_os_focus()` calls `_touch_mru(match)` for ANY identity match, with no roster-membership guard (`focused_session()` has one; `mru()` does not). Reachability: `set_identity()` can record an identity for a session id that is not (or no longer) in `_sessions` — check every `set_identity` caller in `daemon/features/*.py` and whether SESSION_END's `unregister` pops `_identities` (it does — `sessions.py:180`), so the ghost needs identity-before-register ordering or a re-capture after unregister. Consumer: `chooser.py:_snapshot` iterates `sessions.mru()` filtered by `is_live()`; for an unregistered id with a live tty `liveness()` can return "live" (fail-open), so the ghost becomes a chooser CANDIDATE previewed as "another session" — audible, if reachable. Verdict expected: real mechanism, low severity, one-line guard; pin it either way (a guard with no pin is exactly the audit's blind spot).

- [ ] **Step 1: RED**

Append to `tests/test_session_numbers_mru.py` (read the file's existing `Identity` import/helpers and the `set_os_focus` signature first):

```python
def test_os_focus_match_on_an_unregistered_identity_never_enters_mru():
    """BUG-15: a set_identity'd-but-never-registered id matched by OS focus
    was _touch_mru'd and lived in mru() forever (focused_session() guards
    roster membership; the MRU touch did not) -- a ghost the chooser could
    surface as 'another session'."""
    sm = SessionManager()
    sm.register("real", cwd="/x/real")
    sm.set_identity("ghost", Identity(term_program="Apple_Terminal", tty="/dev/ttys777"))
    sm.set_os_focus(term_program="Apple_Terminal", tty="/dev/ttys777")
    assert "ghost" not in sm.mru()
    assert sm.focused_session() is None
```

Run: `HOME="$SAC" ... $PY -m pytest -q -p no:cacheprovider tests/test_session_numbers_mru.py`
Expected: FAIL (`'ghost' in ['ghost']`).

- [ ] **Step 2: guard**

In `_resolve_os_focus`, replace the final `if match is not None: self._touch_mru(match)` with:

```python
        if match is not None and match in self._sessions:
            # A resolved click IS presence (spec §8): the user was demonstrably
            # there. Roster-guarded like focused_session(): an identity captured
            # for an id that is not (or no longer) registered must not become
            # an MRU ghost the chooser can surface (BUG-15).
            self._touch_mru(match)
```

- [ ] **Step 3: GREEN + full suite + commit**

```bash
git add src/sonari/sessions.py tests/test_session_numbers_mru.py
git commit -m "fix(sessions): never MRU-touch an OS-focus match that is not in the roster

An identity captured for an unregistered session id was touched into the
MRU on a matched click and persisted there forever (BUG-15)."
```

---

## Controller integration (after all six reports)

1. Merge in order A, B, C, D, E, F into `build/fix-wave` (`git merge --no-ff fw/<x>`), full suite after each merge (expected final: ≥1816+adds passed / 1 skipped / **5 xfailed** (BUG-2, 5, 8, 12, 13 remain by scope) / 0 failed).
2. `~/.claude/scripts/red-probe.sh main` with `RED_PROBE_CMD="/Users/Nima.Hakimi/Projects/private/sonari/.venv/bin/python -m pytest -x -p no:cacheprovider"` — every flipped pin and new test must fail at base.
3. `~/.claude/scripts/mutation-gate.sh main` — file-scoped; run UNSANDBOXED under the real HOME with the untracked `setup.cfg` runner carrying `env HOME=<SAC> PYTHONDONTWRITEBYTECODE=1` (JOURNAL.md env gotchas). host.py carries ~150 known TRUE survivors at base (TRIAGE2-daemon__host.json) — justify those by id as pre-existing/p4c, kill only survivors NEW to this diff.
4. Tamper audit: collate every task report's tamper lines; `tests/test_keepalive_manager.py::test_spawn_failure_goes_degraded_not_raise` retarget and `test_config.py` key retirement are the two pre-planned ones.
5. Whole-branch review: fable + opus (diversity), then version bump (0.11.1 → 0.12.0: a default keybinding and a retired config key are user-visible) + TEST-MAP.md rows for changed clusters + CHANGELOG if the repo keeps one.
6. Park at his gate: merge → `sonari install` → push → audition (chooser release voice, ⌃⌘M mid-read, doctor sentences, ⌃⌘⇧↓).
