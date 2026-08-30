# Whole-branch review — `build/fix-wave` @ 49f81d2 vs `main` @ 71b5b39

Seat 2 of 2 (Opus, independent of the fable seat). Read + run only; no edits, no commits.
Worktree: `/Users/Nima.Hakimi/Projects/private/sonari-fixwave`.
Scratch worktrees used and removed: `$TMPDIR/wb-opus-probe`, `$TMPDIR/wb-opus-base`.

---

## VERDICT: **NOT MERGE-READY** — one blocker (I-1), one strongly-recommended one-liner (I-2)

Nothing Critical. The six tasks compose correctly: the lock-discipline claims all check
out against the real call graph, the `through_mute` design holds at every enqueue /
re-enqueue / carry site I could drive, doctor is honest end-to-end, and the **test-tamper
audit is clean** — no weakened assertion anywhere, every edit to a pre-existing test
declared in a task report, and every new test RED at base.

The blocker is integration drift of exactly the kind the per-task seats could not see:
**Task D repurposed a parser that cannot handle the input Task D now feeds it**, so the
wave's own headline ruling ("ONE VOICE FOR EVERYTHING") is not delivered by mechanism —
it only *appears* delivered on his Mac by a coincidence of his system settings. An
ear-audition would ratify it for the wrong reason, and the bug would then be closed.
The fix is ~5 lines plus one test.

---

## IMPORTANT

### I-1 (BLOCKER) — the spearcon voice check cannot match his configured voice

`src/sonari/spearcon.py:40-52` (`_voice_is_available`), reached from
`src/sonari/spearcon.py:74-88` (`set_voice`) and `src/sonari/daemon/bootstrap.py:142`.

```python
def _voice_is_available(voice: str, lister) -> bool:
    ...
    for line in output.splitlines():
        parts = line.split()
        if parts and parts[0].lower() == voice.lower():
            return True
```

This matches only the **first whitespace token** of a `say -v ?` line. At main the only
value ever fed to it was the hard-coded `DEFAULTS["spearcon_voice"] = "Samantha"` — a
single token — so the defect was unreachable. Task D changed the input to the user's
arbitrary `config["voice"]`, which makes it reachable.

**Evidence (run against the real system listing on this Mac):**

```
_voice_is_available('Voice 1',  _default_voice_lister) -> False
_voice_is_available('Samantha', _default_voice_lister) -> True
```

because `say -v ?` prints

```
Voice 1             en_US    # Hi, I’m Siri!
```

and `parts[0]` is `'Voice'`, not `'Voice 1'`. Of the **185** voices `say -v ?` lists on
this machine, **114** have multi-word names the first-token parse cannot match — his own
configured voice among them (`~/.sonari/config.json`: `voice = 'Voice 1'`), plus every
locale-qualified voice (`Eddy (English (US))`, `Reed (English (UK))`, `Bad News`, …).

**Consequence:** `set_voice("Voice 1")` leaves `renderable = True` but
`_voice_available = False`, so `generate()` (spearcon.py:138-142) **omits `-v`** and the
spearcon renders in `say`'s *system default* voice — not the configured main voice. The
ruling is silently not applied.

**Why it looks fine right now, and why that is the trap.** On his Mac the system default
happens to *be* `Voice 1`:

```
say -v "Voice 1" -r 525 -o a.aiff "backend"
say            -r 525 -o b.aiff "backend"
cmp a.aiff b.aiff   ->  IDENTICAL
```

So today the audition passes — for the wrong reason. One change in System Settings →
Accessibility → Spoken Content, or one `sonari voice "Eddy (English (US))"`, silently
re-opens the exact bug he ruled on (audition item 4: "the second announcement plays in a
random low-quality voice"), with the bug marked closed in TEST-MAP and no doctor row that
notices.

**Why no test caught it:** every spearcon test in the branch uses a single-token voice
(`"Samantha"`, `"Alex"`, `"af_heart"`), so the suite is structurally blind to it.
`tests/test_spearcon.py:915-923` is the closest and uses `"Alex"`.

**Fix.** The repo already contains the correct parser — reuse it instead of the naive one:
`src/sonari/platform/macos/tts.py:133-159` (`_parse_listing`) strips the `#` sample,
treats the LAST token as the locale and the rest as the name, and strips
`(Premium)`/`(Enhanced)`. Verified: `MacTtsBackend().list_voices()` contains `'Voice 1'`,
`'Eddy (English (US))'`, etc. Make `_voice_is_available` compare case-insensitively
against `[bare for bare, _loc, _prem in _parse_listing(output)]`, or inline the same rule
in `spearcon.py` if the platform import is unwanted there. Add a red test with
`voice="Voice 1"` and a two-column listing line.

Related, same fix: `_voice_row` in `cli/doctor.py` is **not** affected — it goes through
`list_voices()` → `_parse_listing`, and I verified it reports
`('voice', True, 'Voice 1')` for his real config. The parse bug is isolated to
`spearcon.py`.

---

### I-2 — a stranded through-mute remainder can still speak, unprompted, through the mute

`src/sonari/daemon/host.py:1489` (the hold check) + `1513-1523` (the locked re-check),
reached via `src/sonari/daemon/features/lifecycle.py:87` (`on_set_foreground`).

The `through_mute` sanction is granted at enqueue time and is **never revoked when the
voice leaves the stream**. Every path that later makes that muted stream the speaker
clears its queue first — except one.

**Driven repro** (`$TMPDIR/wb-opus-probe/tests/test_wb_opus_strand.py`, output verbatim):

```
[p1] stranded: [('B old line 1', False, True), ('B old line 2', False, True)]
[p1] after SET_FOREGROUND speaker= B B stopped= True
[p1] spoken in the window: ['bravo. B old line 1', 'B old line 2']
[p1] LEAKED READ THROUGH THE MUTE: ['bravo. B old line 1', 'B old line 2']
```

Sequence: B is muted → ⌃⌘↑ starts a read through the mute → mid-read the voice leaves B
(crossed ⌃⌘D, crossed ⌃⌘J, or a chooser commit onto another session) → B's remainder
strands with `through_mute=True` → **minutes later the user types a prompt in B's
terminal.** `src/sonari/hooks_entry.py:93-101` sends UserPromptSubmit as **two separate
messages over two separate socket connections**:

```python
if event == "UserPromptSubmit":
    return [_msg(type=MsgType.SET_FOREGROUND, ...),
            _msg(type=MsgType.FLUSH, session=session)]
```

`SET_FOREGROUND` → `sessions.set_foreground()` (sessions.py:118-122) writes `_speaker`,
making the still-muted B the speaker again **without clearing its queue**. `FLUSH` clears
it — but only on the *next* connection. Any speak-loop tick (100 ms cadence) landing in
that gap sees a `through_mute` head on a stopped speaker and reads the abandoned
remainder aloud. With no tick in the gap, nothing leaks (probe `[p2]`: `spoken: []`).

**This is not a regression.** At main those items were `control_cue=True`, and
`_pop_held_control_cue` scans *every stopped stream regardless of who the speaker is* —
so at main the stranded remainder leaked unconditionally and starved other sessions
(that IS BUG-1). The branch narrows a wide-open hole to a race. But it is the same
class the wave was commissioned to close, and it is a one-liner.

**Fix.** In `lifecycle.py::on_set_foreground`, in the voice-taking branch, when the target
stream is stopped, revoke the sanction — a new prompt supersedes an abandoned read:

```python
st = ctx.host._streams.get(session)
if st is not None and st.stopped:
    ctx.host._end_through_mute(st)      # same call on_stop_all already makes
```

Pin it in `tests/test_muted_read_gestures.py` (SET_FOREGROUND without a following FLUSH,
then tick).

---

## MINOR

### M-1 — `SpearconCache.set_voice` publishes a torn state to concurrent readers
`src/sonari/spearcon.py:74-88`. The cache is now mutated from the **speak-loop thread**
(`host._apply_spearcon_repoint`) while handler threads read it under the daemon lock
(`host._spearcon_path` → `get()`/`generate()`, host.py:598-606). The class has no
synchronization and the three fields are published in sequence:

- Kokoro switch: `self._voice` is already the Kokoro name while `self.renderable` is still
  `True` → a concurrent `get()` kicks one doomed `say -v af_heart` render.
- Native switch: `self.renderable = True` is set, then `_voice_is_available` **blocks for
  ~350 ms (5 s worst case)** with `self._voice` NEW and `self._voice_available` still the
  OLD value → a render in that window can pass `-v <new voice>` before availability is
  known, or omit it when it should be present.

Self-healing (a failed `say` publishes no file; the next `get()` retries), so the cost is
one wasted spawn or one wrong-voice cached file per switch. Fix: compute
`(voice, renderable, available)` into locals and publish in one assignment (or assign
`_voice` LAST), so no reader ever observes a mixed pair. Note this in the class docstring
— it is now a cross-thread object and does not say so.

### M-2 — "neural probed once per run" does not hold on the raising path
`src/sonari/cli/doctor.py:171-176` and `197-208`. When `kp.neural_enabled()` raises,
`neural_exc` is set and `neural_ok` stays `None`, so `_voice_row` builds its own answer
via `_neural_ok()` → `kokoro_provision.neural_healthy(str(paths.APP_DIR))` — spawning the
venv interpreter anyway, which is the cost the memo exists to avoid.

Driven (`test_iv_neural_probe_raises`, `neural_enabled` raising, `voice = af_heart`):

```
voice          FAIL  the configured neural voice, af_heart, cannot load - every utterance will fail. Run: sonari voices install.
neural voices  FAIL  error: uv exploded
SPOKEN VERDICT: 'Sonari is unhealthy. 3 checks failed: keepalive, voice, restore health.'
```

At main the same state produced a **green** voice row (`list_voices()` swallowed the
exception → `installed = []` → the fail-open branch). Failing closed on an unverifiable
neural voice is defensible, but it is an unauditioned wording change: a transient
`uv`/venv hiccup now makes doctor speak `voice` as a failure alongside `neural voices`,
two rows for one probe failure. If that is unwanted, hand `_voice_row` a memoized probe
rather than letting it build its own.

*(A third Minor was drafted for the rewrite of `test_bug9`'s pre-existing pin body — the
one edit on the branch with the shape of a masking edit. It was investigated in depth and
cleared, so it is recorded as **N-11** below rather than as a finding.)*

---

## NOTES

- **N-1** `cli/doctor.py:31-40` — the new singular branch `"" if minutes == 1 else "s"` is
  unreachable: the row only fires above `KEEPALIVE_MAX_PLAYER_AGE_S = 305.0`, so
  `minutes >= 5`. The test's own docstring says so. Dead but harmless.
- **N-2** `cli/doctor.py:116-117` — `since = "for {0} minutes"` was left un-pluralized in
  the very sentence that was pluralized. Also unreachable at 1 (`WEDGE_HOLD_S = 300.0`),
  so it never says "1 minutes". Worth a one-line comment so the asymmetry doesn't read as
  a miss.
- **N-3** Persistence: `session_stream.to_state()` serializes only `{frontier, stopped}`,
  so a through-mute remainder never survives a restart and no SP6 state-version bump is
  needed. Correct by construction; nothing to do.
- **N-4** `control.py:293` / `:310` call `save_config()` — an atomic file write — **under
  the daemon lock**, three lines below new comments asserting "must never run under the
  daemon lock … nothing blocking under the lock". Pre-existing at main, not introduced
  here, but the new comments now overstate the invariant they cite.
- **N-5** `SpearconCache.cleanup()` runs only at daemon start (`bootstrap.py:143`). After a
  runtime `SET_VOICE` re-key the old-voice `.aiff` files linger until the next start, then
  are pruned to the 256 most-recent. His cache holds **71** files today, so a re-key
  roughly doubles it — comfortably inside the bound. No leak.
- **N-6** The new plugin row reads only `~/.claude/settings.json`. **Verified on his
  machine** (read-only): `enabledPlugins = {'sonari@sonari': True}` → the row reads GREEN,
  no false-red on install. But Claude Code also honours project-level
  `.claude/settings.json` / `settings.local.json`; if enablement ever moves there the row
  false-reds and doctor speaks "unhealthy: Claude Code plugin" on every run. Follow-up
  only if it bites.
- **N-7** Doctor's voice row is green for his real config —
  `_voice_row({'voice': 'Voice 1'}, list_voices=MacTtsBackend().list_voices())` returns
  `('voice', True, 'Voice 1')`, because `list_voices` uses the good parser. Task C is
  clean; I-1 is isolated to `spearcon.py`.
- **N-8** `⌃⌘W` on a muted session mid-read says ", muted, 2 waiting" about content that
  is being read aloud right now (`control.py:86`, `k = len(st.queue)`). Pre-existing
  accounting, unchanged in magnitude (main's replay items were queued too). Cosmetic.
- **N-9** A read through the mute is now eligible for the auto folder-prefix and sets
  `_last_spoken_session` / `_last_utterance` (control cues never were). That is the
  intended BUG-6 fix, but it means the first replayed line can be spoken as
  `"bravo. old line 1"` where main said `"old line 1"`. One ear-check.
- **N-10** `skip_pile`'s new chord ⌃⌘⇧↓ is registered globally, so it is live while the
  chooser chord is held (⌃⌘ down + ⇧↓ drains the pile). Same exposure ⌃⌘↓
  (`nav_next_response`) already has; Carbon matches modifiers exactly, so no collision
  with `nav_next_response` or `chooser_step_prev`. Flagged only for his ear-gate.
- **N-11** (investigated, CLEARED) `tests/test_keepalive_integrity.py::test_bug9` — the
  strict-xfail pin's **body** was rewritten, not just its decorator: two raw
  `config["keepalive_enabled"] = False/True` writes → two
  `daemon.handle_message(SET_KEEPALIVE ...)` calls. That is the exact shape a masking edit
  takes, and it is load-bearing: in Probe 1, main's original body is the **single remaining
  `xfailed`** — it still does not pass against the fixed source.
  **Adjudicated legitimate, independently of the reports.** `grep -rn keepalive_enabled
  src/` shows exactly one runtime writer — `control.py:306` (`on_set_keepalive`); the
  other three hits are `config.py:26` (the default), `host.py:274` (bootstrap read) and
  `host.py:1332` (loop read). There is no config-reload writer, so the CLI →
  `SET_KEEPALIVE` → handler path IS the "prescribed `keepalive off` then `keepalive on`
  recovery" the bug names. The rewritten body asserts the identical outcome
  (`daemon.keepalive.status() == "running"`) and is RED at base. Nothing weakened.
  It is also **declared**: `task-B-report.md:93-100` carries the `tamper_audit` entry, and
  `task-B-review.md:57-76` re-ran the same probe and reached the same conclusion. No
  action needed.

---

## Integration seams checked and CLEAN (driven, not read)

All of the following were executed with `make_daemon()` under a sacrificial HOME and the
output captured; each is a composition no per-task test covers.

| Composition | Result |
|---|---|
| ⌃⌘M during a muted read | queue → `[('All stopped.', cue)]`, spoken `['All stopped.']`. Remainder dropped by `_end_through_mute`, in-flight item cut and **not** re-queued (`host.py:1633`). ✔ |
| ⌃⌘S during a muted read | 1st press resumes **and clears** (`playback.py:149`), queue → `['Resumed.']`; 2nd press stops. Spoken `['Resumed.','Stopped.']`. No leak. ✔ (my "re-mute replays the remainder" hypothesis was wrong) |
| skip_pile (⌃⌘⇧↓) during a muted read | queue → `[('Skipping 4 items in bravo.', cue)]`, frontier `None → (4,0)`, B stays muted, `voice_state` stays `flowing`. Count comes from the **history** pile (`unheard_from_frontier`), so the queued replay items don't distort it. ✔ |
| Two `SET_VOICE` inside one tick | `_spearcon_repoint` ends on the LATEST (`'Daniel'`); one `set_voice('Daniel')` on the next loop top; not repeated on later ticks. Main speaker took both under the lock (cheap flag writes). ✔ |
| Crossed ⌃⌘D from a muted read onto a live session's decision | voice moves, decision spoken (`'alpha. A needs an answer now.'`), B's remainder strands silently (→ I-2). ✔ apart from I-2 |
| ⌃⌘D **into** a muted session holding a stranded remainder + a decision | `jump_to_decision()` drops the leading through-mute items, `claim_head_as_control_cue()` claims the ask. Spoken `['bravo.', 'B needs an answer.']`. ✔ |
| Chooser commit onto a muted session with a stranded remainder | Fork-2 releases the voice (`speaker() → None`); the remainder does **not** resume. ✔ |
| SESSION_END of the speaker while a muted stream holds a remainder | `speaker() → None`, keep-going does not adopt the stopped stream. ✔ |
| ⌃⌘J toward a muted session | impossible: `_waiting_target` (`focus.py:22`) excludes `st.stopped`. ✔ |
| ⌃⌘W during a muted read | does not move the voice; the interrupted line is re-queued at_front **with `through_mute` carried**; the status cue leads. ✔ |
| doctor() under a fixture HOME × 5 shapes (Kokoro healthy / Kokoro broken / native + plugin disabled / no settings file / raising neural probe) | rows and spoken verdicts all correct; `"Claude Code plugin"` is in `checkmeta._SPOKEN` and is not warn-class, so it reaches the verdict. ✔ (one wording caveat → M-2) |

### Lock discipline — every claim in the diff verified against the call graph

- `self._lock` is a plain `threading.Lock` (`host.py:206`), **not** reentrant;
  `self._state.transaction()` wraps that same lock (`state.py:19,40-42`).
- `handle_message` runs under the transaction on every path (socket, hotkey, and
  `_drain_catchup_inbox`'s own `with self._state.transaction():`). ✔
- `_apply_spearcon_repoint` (host.py:1408-1421) takes the lock **only** for the tuple swap
  and calls the blocking `set_voice` probe outside it. It runs at the top of
  `_speak_loop_once` after `_drain_catchup_inbox()` has already released — no nesting, no
  deadlock on the non-reentrant lock. ✔
- `on_set_voice` (control.py:251-252) records the field and `_wake.set()` under the lock —
  both O(1), non-blocking; `host._wake` is a read-only property onto `_state._wake`
  (host.py:356). ✔
- `_end_through_mute` (host.py:614-620) is called only from `on_stop_all`, i.e. under the
  lock as its docstring claims; `remove_where` is O(queue), bounded by
  `backlog_cap = 200`. ✔
- `_keepalive_recheck`'s new OFF-edge replay sits inside the existing `if reap:` block on
  the lock-free loop site and remains the **single writer** to the manager
  (`host.py:1331-1345`); the handler only bumps a counter. I traced the
  handler-vs-loop interleavings: a write landing between the `seq` read and the
  `_keepalive_off_applied` write leaves `seq` ahead, so the next reap replays the edge.
  Converges. ✔
- `head_through_mute()` peeks outside the lock and swallows `IndexError`, and the locked
  re-check (`host.py:1513-1523`) puts back anything that is not a through-mute item on a
  stopped speaker — including the `held` flag that stops keep-going from drifting the
  voice off a stopped speaker whose sanctioned read ran dry. ✔

### `through_mute` design coverage

`grep -rn "control_cue=cur\.\|control_cue=c\.\|control_cue=it\.\|control_cue=item\." src/`
finds exactly three carry sites — `chooser.py:136`, `control.py:511`, `playback.py:366` —
and all three now carry `through_mute` as well, each pinned by a new test in
`tests/test_carried_control_cue.py`. `_enqueue`/`enqueue_front` sites: 56 `_enqueue(`
calls, 3 `enqueue_front(` sites (host.py:576, 1521, 1639); the only enqueue sites that set
`through_mute=True` are `navigation.py:58` and `navigation.py:107`, both gated on
`st.stopped`, so the un-muted path is byte-identical. ✔

---

## Test-tamper audit — whole branch

`git diff main...HEAD -- tests/` touches 25 files. New files and pure additions are not
tamper candidates. The edits to **pre-existing** assertions are:

| File / test | Edit | Adjudication |
|---|---|---|
| `test_stopall_integrity.py` (BUG-1, BUG-3) | 2 strict-`xfail` markers removed | ✔ Correct: both XPASS against branch source. |
| `test_chooser_integrity.py` (BUG-4) | strict-`xfail` removed | ✔ XPASS against branch source. |
| `test_muted_read_integrity.py` (BUG-6) | strict-`xfail` removed | ✔ XPASS. |
| `test_doctor_voice_integrity.py` (BUG-7, BUG-10, BUG-11) | 3 strict-`xfail`s removed | ✔ All three XPASS. |
| `test_keepalive_integrity.py` (BUG-14) | strict-`xfail` removed | ✔ XPASS. |
| `test_keepalive_integrity.py::test_bug9` | strict-`xfail` removed **and the body rewritten** (config writes → `SET_KEEPALIVE` messages) | ✔ Cleared — see **N-11**. Load-bearing but faithful (the handler is the sole runtime writer of `keepalive_enabled` and IS the prescribed recovery path); declared in `task-B-report.md:93-100` and re-verified in `task-B-review.md:57-76`. |
| `test_keepalive_manager.py::test_spawn_failure_goes_degraded_not_raise` → `..._is_one_strike_and_five_strikes_degrade` | renamed; `assert mgr.status() == "degraded"` after ONE spawn failure replaced by `_fast_deaths == 1` + `status() == "running"` + a 5-strike loop to `"degraded"` | ✔ **Strengthened, not weakened** — the deliberate BUG-14 behaviour change; the new body is RED at base. |
| `test_frontier.py::test_skip_pile_is_a_resolvable_unbound_action` → `..._default_bound_action(mac)` | `assert "skip_pile" not in default_keymap()` → `in`; the `resolve_keymap({"skip_pile": binding})` bindability probe replaced by `resolve_keymap(km)` | ✔ Intent flip mandated by Decision 5; the dropped probe is re-covered by the new `test_keymap.py::test_skip_pile_default_binding_is_ctrl_cmd_shift_down_on_macos`. RED at base. |
| `test_keymap.py::test_unbind_action_non_default_just_drops` | subject re-targeted `skip_pile` → `catch_up` | ✔ Equal-strength re-target: `skip_pile` now has a default, `catch_up` does not. Same assertion shape. |
| `test_keymap.py::test_default_keymap_macos_uses_ctrl_cmd` | `"skip_pile"` added to the expected set + an exact-binding assert | ✔ Addition only; RED at base. |
| `test_keymap.py::test_catch_up_is_a_valid_unbound_action` | comment only | ✔ |
| `test_config.py::test_spearcon_defaults` | `DEFAULTS["spearcon_voice"] == "Samantha"` → `"spearcon_voice" not in DEFAULTS`; key removed from the documented-keys list | ✔ The key was retired by the ruling; both are RED at base. |
| `test_cli_control.py::test_keymap_listing_is_human` | comment only — the `"unbound" in out` assertion is untouched | ✔ Passes at base too (catch_up/learn_mode/query_actions remain unbound). |
| `test_manifests.py` | `VERSION = "0.11.1"` → `"0.12.0"` | ✔ Release bump, in lockstep with `pyproject.toml`, `plugin.json`, `marketplace.json`, `__init__.py`. |
| `tests/_isolation.py`, `tests/daemon_helpers.py` | additive only (repoint `CLAUDE_SETTINGS_PATH`; `FakeSpearconCache.set_voice`) | ✔ Verified isolating — see the HOME-leak check below. |

**No weakened assertion found anywhere on the branch.**

**Declaration cross-check — every edit above is declared in a task report:**
`task-A-report.md:42-51` (the four xfail removals), `task-B-report.md:93-107` (the two
keepalive rewrites) with an independent re-verification at `task-B-review.md:57-76`,
`task-C-report.md:133-143` (the three doctor xfail removals; correctly noted as
strengthening, not assertion edits), `task-D-report.md:75-90` (the two `test_config`
edits, both pre-planned in the plan text), `task-E-report.md:84-96` (the two
`test_keymap` edits and the `test_frontier` flip, plus the comment-only
`test_cli_control` change), `task-F-report.md:112-124` (empty — correct). The only
tests/ edit with no task-report entry is `test_manifests.py`'s `VERSION` bump, which
belongs to the release commit `30eacee` rather than to any task; it is a version pin, not
an assertion. Task E's report also self-declares that its red-probe flagged
`test_cli_control.py` as HOLLOW — **I independently confirmed that is a false positive**:
the only change there is a stale comment, and the `"unbound" in out` assertion is
byte-identical to base and correctly still passes at base.

### Probe 1 — main's tests against branch source (regression + XPASS probe)

`$TMPDIR/wb-opus-probe`: branch source, `git checkout main -- tests/`.
**18 failed, 274 passed, 1 xfailed.** Every failure accounted for:

18 = **8 + 4 + 6**:

- **8** strict-`xfail` **XPASS**es = the eight bug pins actually fixed: BUG-1, BUG-3
  (`test_stopall_integrity`), BUG-4 (`test_chooser_integrity`), BUG-6
  (`test_muted_read_integrity`), BUG-7, BUG-10, BUG-11 (`test_doctor_voice_integrity`),
  BUG-14 (`test_keepalive_integrity`) — the intended signal.
- **4** `test_manifests.py` version pins (0.11.1 → 0.12.0).
- **6** deliberate behaviour re-targets: `test_config::test_spearcon_defaults`,
  `test_config::test_defaults_has_documented_top_level_keys`,
  `test_frontier::test_skip_pile_is_a_resolvable_unbound_action`,
  `test_keymap::test_default_keymap_macos_uses_ctrl_cmd`,
  `test_keymap::test_unbind_action_non_default_just_drops`,
  `test_keepalive_manager::test_spawn_failure_goes_degraded_not_raise`.
- Plus **1 xfailed** (not a failure): `test_bug9` — main's original body still does not
  pass against branch source. → N-11.

### Probe 2 — branch tests against main source (red probe / hollow-test check)

`$TMPDIR/wb-opus-base`: main source, `git checkout 49f81d2 -- tests/`.
**40 failed, 266 passed**, plus a collection `ImportError: cannot import name
'_claude_plugin_row'` for `tests/test_cli_doctor.py` (also red).

Every new or re-targeted test is RED at base, including the rewritten `test_bug9` and all
three spearcon tests, all three `test_carried_control_cue` through-mute carries, all three
`test_muted_read_gestures` compositions, `test_head_through_mute_*`,
`test_off_then_on_inside_one_utterance_is_replayed_as_an_edge`,
`test_os_focus_match_on_an_unregistered_identity_never_enters_mru`,
`test_set_voice_repoints_the_spearcon_cache`, and every doctor row test.
**No hollow tests.** Two guard-shaped additions pass at base by design and are correctly
scoped as guards, not features: `test_keymap.py::test_skip_stays_unbound_by_default` and
`test_doctor_speech_path.py::test_stalled_speech_path_names_plural_items_and_sessions`
(the plural string is byte-identical at main; its singular sibling is the red one).

---

## Suite, docs, version

```
HOME=$TMPDIR/wb-opus-home  pytest -q -p no:cacheprovider
  -> 1 failed, 1854 passed, 1 skipped, 5 xfailed in 55.13s
     FAILED tests/test_concurrency_guards.py::test_stress_no_lost_duplicated_or_resurrected_item
  rerun alone -> 1 passed in 1.09s          (the known, ratified flake — Decision 4)

find "$TMPDIR/wb-opus-home" -mindepth 1 | wc -l   ->  0      (no HOME leak)
scripts/gen_docs.py --check                        ->  rc=0   (README islands in sync)
python -c "import sonari; print(sonari.__version__)" -> 0.12.0
tests/test_manifests.py                            ->  green (4 surfaces in lockstep)
```

Confirmed the suite runs against **this** worktree's source, not the `.venv`'s editable
install: `conftest.py` inserts the repo's `src/` at `sys.path[0]`, and the 0.12.0
manifests test passes while `/Users/.../sonari/src/sonari/__init__.py` is still 0.11.1.

---

## Item 5 — every user-facing sentence the branch changed or added

He auditions by ear; this is the complete inventory. Nothing outside the rulings' scope.

**Changed (doctor rows — audition item 5, "reword in the fix wave"):**

1. `keepalive` stalled chain —
   was: `the same silent player has been holding the audio device for {N} minutes - the overlap chain stalled and Bluetooth clipping will come back. Run: sonari keepalive off, then sonari keepalive on.`
   now: `the oldest silent player has held the audio device for {N} minutes - …` (rest unchanged).
   *(the singular `1 minute` variant is unreachable — N-1.)*
2. `speech path` stuck —
   was: `{n} items are waiting in {k} live sessions and nothing has been spoken {since} - the speak loop is stuck, not idle. Restart it: sonari install.`
   now: `1 item is waiting in 1 live session and …` / `2 items are waiting in 2 live sessions and …`.
   *(the `{since}` clause still reads "for {N} minutes" unconditionally — unreachable at 1, N-2.)*
3. `restore health` healthy —
   was: `{n} session(s), saved {h}h ago`
   now: `1 session, saved 0.5h ago` / `2 sessions, saved 0.5h ago`.

**Added:**

4. `voice` row, Kokoro family (new failure sentence) —
   `the configured neural voice, af_heart, cannot load - every utterance will fail. Run: sonari voices install.`
5. `Claude Code plugin` — a brand-new **fail-class, spoken** row with five details:
   - `enabled (sonari@sonari)` (green)
   - `the sonari plugin is not enabled in Claude Code, so no hook can reach Sonari and every session is silent - in Claude Code run /plugin and enable sonari`
   - `no Claude Code settings at {path} - in Claude Code run /plugin and enable sonari`
   - `cannot read {path}: {exc}`
   - `error: {exc}`
6. The **spoken verdict** can now name the new row, e.g.
   `Sonari is unhealthy. 3 checks failed: keepalive, restore health, Claude Code plugin.`
   (verified end-to-end through `cli/verdict.py`; the row is in `checkmeta._SPOKEN` and is
   not warn-class, so it is enumerated, not glossed.)

**Changed in the README** (generated island, `gen_docs --check` green): `skip_pile` moved
out of the "unbound by default / suggested binding" table into the bound hotkey table as
`Ctrl+Cmd+Shift+↓ | Settle the unheard backlog without hearing it`.

**No new daemon cue strings.** `skip_pile`'s spoken answer (`Skipping {n} item(s) in
{folder}.`) is pre-existing and unchanged; it only became reachable by chord.

**Two audible changes that are not strings — worth an explicit ear-check:**

- **Every spearcon re-renders.** The cache re-keys on `voice`, so all 71 cached `.aiff`
  files in `~/.sonari/spearcons` become orphans and every folder call-sign is regenerated
  on first use (one plain-speech fallback per folder, then cached). This is the ruling
  itself — but note I-1: what he will actually hear is `say`'s **system default** voice,
  which on his Mac is byte-identical to `Voice 1`, so it will sound right even though the
  mechanism is wrong.
- **A read through the mute is now attributed.** It rides the ordinary pop, so it can take
  the cross-session folder prefix (`"bravo. old line 1"` where main said `"old line 1"`)
  and it now sets `_last_utterance`, which is precisely what makes ⌃⌘R answer with the
  read instead of a stale pre-mute utterance (BUG-6). In scope, but new to the ear.

---

## What I could not determine

- Whether ⌃⌘⇧↓ collides with a macOS system shortcut or a terminal binding on his
  machine — only his ear/hands can settle that (N-10).
- How often the I-2 race actually fires in practice. The window is the gap between two
  socket connections (~ms) against a 100 ms loop cadence, so it should be rare per
  submit — but I could not measure it against the live daemon, and the review's rule is
  read+run only.

---

## Recommended sequence before merge

1. Fix **I-1** in `spearcon.py` (reuse `_parse_listing`), add a `"Voice 1"` red test.
2. Fix **I-2** with the one-line `_end_through_mute` in `on_set_foreground`, add a pin.
3. Land **M-1** in the same commit (publish `set_voice`'s state atomically) — it is three
   lines and the object is now genuinely cross-thread.
4. Re-run the suite + both probes; then merge. M-2 and the Notes are follow-ups, not
   blockers.

Nothing else on the branch needs to change. The tamper audit is clean and fully declared,
the six tasks integrate without drift anywhere else I could drive, and the doctor/keepalive/
skip_pile/MRU work is correct as shipped.
