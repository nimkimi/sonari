# Whole-branch review — `build/fix-wave` @ `49f81d2` vs `main` @ `71b5b39` (seat 1, fable)

**Reviewer:** independent whole-branch reviewer (fable seat). **Date:** 2026-08-30.
**Worktree:** `/Users/Nima.Hakimi/Projects/private/sonari-fixwave`. Read + run only: no edits, no
commits; `~/.sonari`, `~/.local/bin`, `~/.claude` and the live daemon untouched. Scratch worktree
`$TMPDIR/wb-fable` removed (`git worktree list` clean of it); every sacrificial HOME checked at 0
residue or deleted.

## VERDICT: **MERGE-READY**

No Critical or Important findings. Two Minors (one behavioural honesty seam the plan accepted by
design, one map-hygiene item), the rest Notes for the owner's audition. Every cross-task seam I
could name was traced in source AND driven empirically; the four requested compositions plus three
extra behaved as the design claims.

---

## 0. Gates (all run by me, not copied from reports)

| Gate | Result |
|---|---|
| Full suite, `HOME=$TMPDIR/wb-fable-home` | **1855 passed, 1 skipped, 5 xfailed, 0 failed** (53.9 s); the known stress flake did not fire this run. HOME residue `0`. |
| `scripts/gen_docs.py --check` | exit 0 (README islands in sync; the only README delta is `skip_pile` moving from the unbound table to the bound table as `Ctrl+Cmd+Shift+↓`). |
| Version | `sonari.__version__ == "0.12.0"`; `pyproject.toml`, `.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json` all `0.12.0`; `tests/test_manifests.py` green inside the suite. |
| Tamper audit (main's `tests/` over HEAD's `src/`, scratch worktree) | **18 failed / 274 passed / 1 xfailed** — every failure is a pre-announced flip (table in §2). |
| Compositions (§4) | 7 scenarios driven under a sacrificial HOME; transcripts below. |

---

## 1. Integration-drift hunt (the seams the per-task reviews could not see)

### 1a. Lock discipline — every claim checked against the call graph

- `handle_message` runs under `self._state.transaction()` (`host.py:1676`), and `SessionState` is
  built on `self._lock` (`host.py:206-207`) — so every handler edit in this branch (`on_set_voice`,
  `on_set_keepalive`, `on_stop_all`, the three carry sites) runs under the one daemon lock.
- **A × D at the speak loop's top** (`host.py:1446-1451`): `_drain_catchup_inbox` →
  `_apply_spearcon_repoint` → `_check_witness` → `_keepalive_recheck(reap=True)`. All four are
  lock-free sites. `_apply_spearcon_repoint` (`host.py:1418-1422`) swaps the pending voice out under
  the lock in O(1) and runs the blocking `say -v ?` probe outside it — the D2 review's residual
  two-opcode race is closed by `384123a`. `on_set_voice` (`control.py:258-259`) only records + wakes;
  it never probes. The probe (≤5 s worst case) delays the next pop only; it can never land inside an
  utterance because the top runs between utterances.
- **A × B in `host.py`**: Task A's edits are confined to `_speak_loop_once` (hold check `:1490`,
  in-lock put-back `:1513-1523`, tail re-queue `:1637`) plus `_end_through_mute` (`:614`); Task B's
  to `__init__` (`:279-280`) and `_keepalive_recheck`'s `if reap:` block (`:1330-1348`). No shared
  hunk; the merge is textually clean and the behaviours are orthogonal (the OFF replay's reap runs
  on the same lock-free tick as before; nothing in A introduces a lock hold around it).
- **B × D in `control.py`**: `on_set_voice` (`:244-261`) and `on_set_keepalive` (`:288-314`) are
  different handlers; A's carry at `:512` is in `on_where_am_i`. Three-task touchpoint, zero overlap.
- `_end_through_mute` is called from exactly one site (`playback.py:221`, inside `on_stop_all`, under
  the lock) — its "caller holds self._lock" docstring is true.
- `head_through_mute()` is the one lock-free compound read; it is try/except-guarded (integration
  review's probe: 0 errors in 3.1 M peeks) and the in-lock re-check (`:1513-1523`) puts back anything
  that is not a through-mute item on a stopped speaker, so a lost race is "nothing sanctioned".
- Nothing blocking runs under the lock: `SpearconCache.get()` under the lock (chooser commit, decision
  prelude) is a `Path.exists()` + non-blocking `Popen` kick, as before.

### 1b. `through_mute` end-to-end (every site, by grep + read)

| Concern | Where | Verdict |
|---|---|---|
| Enqueue sites | `navigation.py:57-58` (`_nav`), `:106-107` (`_nav_response`), both `through_mute=st.stopped` | The only producers; the live path is byte-identical (flag False). |
| Carry sites (captured item re-queued) | `playback.py:367` (⌃⌘R), `control.py:512` (⌃⌘W), `chooser.py:137` (cancel / stale / no-op commit) | All three carry the flag; pinned by `test_carried_control_cue.py` (3 pins). The `enqueue_front` sites in `host.py` re-insert the same object. No other re-enqueue idiom exists in `src/`. |
| Stop-all | `playback.py:221` → `_end_through_mute` per stream; in-flight item cut and never re-queued (`host.py:1637`) | ⌃⌘M leaves only "All stopped." (driven, §4 vi). Non-TM content on other muted streams is kept for ⌃⌘S resume, as before. |
| Stop-session start (⌃⌘S on a muted workspace) | `playback.py:149` `queue.clear()` | Remainder dropped, "Resumed." only (driven, §4 i). |
| STOP (foreground clear), FLUSH, SESSION_END, nav re-seek, skip_pile, catch-up, jump_decision | `playback.py:16`, the FLUSH handler's `queue.clear()`, `lifecycle.py:238`, `navigation.py:35`, `playback.py:87`, catch-up's pile drop, `queue.jump_to_decision()` | All clear or drop the remainder (every clear goes through `_drop_pending(queue.clear())`, which is flag-agnostic); none re-flags it. |
| Chooser commit / ⌃⌘J away from a muted read | `chooser._commit`, `focus.on_jump_waiting` | Voice leaves; remainder stays queued, inert (driven, §4 i) — see Minor 1. |
| Voice returning to the muted stream | chooser commit-onto-muted releases the speaker to None (`chooser.py:225`); `_waiting_target` skips stopped streams; `jump_decision` drops items before the ask; OS focus / SET_FOREGROUND never move the speaker | No path resumes a dormant remainder without a fresh nav press. |
| Keep-going drift | in-lock `held` flag (`host.py:1513-1524`) | Voice holds on the muted speaker after the read drains (pinned by `test_voice_holds_on_the_muted_session_after_the_read_drains`). |
| Persistence | `session_stream.to_state` persists `frontier` + `stopped` only; queues are transient | No persistence gap — a TM item cannot be restored flag-less. |
| where-am-I counts | `control.py:88` "N waiting" = queue length | TM items count as waiting (they did as control cues too). See Minor 1 for the dormant case. |
| ⌃⌘R capture | `host.py:1642-1648` captures completed non-control-cue items | TM content is captured (BUG-6 flip; driven: `_last_utterance == ('A line 3', None)`). |
| Attribution | `_attributed_text` prefixes non-control-cue content on a session switch | TM content is attributed like any content (pinned via `_last_spoken_session == "B"`). |
| AST guard `test_answerability.py` | every `_enqueue(` keeps `is_decision` a positional literal | Green in the suite. |

### 1c. One-voice (D) end-to-end

- **Bootstrap, voice None:** `Speaker(voice=None)` → `say` without `-v` (`tts.py:189-190`);
  `SpearconCache(voice=None)` → no `-v`, no `say -v ?` probe (`spearcon.py:82-90`, driven: argv
  `say -r 525 -o …`). One voice (the system default) on both paths.
- **Bootstrap, native voice:** one `say -v ?` probe at construction (as at base for "Samantha"), then
  `-v <voice>` on every render. A native name absent from the listing omits `-v` (spearcons in the
  default voice while `say -v <bad>` fails on content) — pre-existing edge, not a regression.
- **Bootstrap, Kokoro voice:** `renderable=False`; `get()` returns None without spawning, `pregenerate`
  is a no-op; every folder cue is spoken as text through the Kokoro speaker. Driven (§4 iii).
- **SET_VOICE idle / mid-utterance:** handler records + wakes; the loop applies on its next top —
  after the in-flight utterance completes. Driven: `_spearcon_repoint` = `af_heart` before the tick,
  `None` and `renderable=False` after; `set_voice` applied once, not per tick.
- **Stale files after the re-key:** old-voice `.aiff` files are never read again (key includes the
  voice) and are pruned only by `cleanup(max_files=256)` at daemon start, by mtime rank — see Note 5.
- **`spearcon_voice` readers:** `grep -rn spearcon_voice` outside `src/`/`tests/` hits only the
  2026-06-27 plan (historical). His on-disk `"spearcon_voice": "Samantha"` is now inert.

### 1d. Doctor (C) end-to-end

- `paths.CLAUDE_SETTINGS_PATH` is the one home-derived constant (guarded by
  `test_no_independent_home_derivation.py`); `tests/_isolation.py` repoints it beside the sandbox
  `.sonari`, so no test can read the real `~/.claude`.
- Real shape `{"enabledPlugins": {"sonari@sonari": true}}` → `('Claude Code plugin', True, 'enabled
  (sonari@sonari)')`; `false`, another plugin only, or no `enabledPlugins` key → the red row; missing
  file / bad JSON → distinct red rows. Spoken via `cli/verdict.py`: **"Sonari is unhealthy. 1 check
  failed: Claude Code plugin."** (fail-class, named). Driven (§4 v).
- `neural_healthy` (a venv-python spawn) runs at most once per doctor run on every reachable path
  (integration review traced all six; `test_doctor_probes_neural_health_at_most_once_per_run` pins it).
- `_voice_row` on a native voice ignores `neural_ok`; on a Kokoro voice never consults the listing.

### 1e. Keepalive (B)

- Single-writer discipline holds: the handler never touches the manager (`test_handler_never_calls_the_manager`
  unchanged); `_keepalive_off_seq` is bumped under the daemon lock, read lock-free on the reaping
  tick; a bump landing mid-tick is replayed on the next tick (`applied` is written from the value
  read, so a newer OFF is never marked consumed). The `want` gate is correct: an OFF-only tick applies
  the OFF once via the ordinary path (driven: `[('set_enabled', False)]` → `disabled`).
- Strike path: five failed spawns on the 10 Hz ensure path → `degraded` after the 5th tick (driven:
  `running` ×4 then `degraded`), bounded exactly as the class docstring promises.

### 1f. E and F seams

- `skip_pile` = `⌃⌘⇧↓`: same key code as `nav_next_response`, different modifier mask (pinned);
  `chooser_step_prev` (`⌃⌘⇧Tab`) is the precedent for a shift variant, so the hotkey backend already
  handles it. README island regenerated; `sonari keymap` listing still shows "unbound" for `catch_up`
  (`test_cli_control.py` comment-only edit, assertion byte-identical — it PASSES in the tamper run).
- `_resolve_os_focus` guard: `_os_focused_session` still records the ghost (harmless; `focused_session()`
  guards the roster); only the MRU touch is gated. `chooser._snapshot` can no longer surface the ghost.

### 1g. Fence exceptions — confirmed, reviewed, in-pattern

- Task A: `control.py:512`, `chooser.py:137` (carry sites the plan's fence missed; without them a
  ⌃⌘W / chooser-cancel mid-read strands the read — pinned).
- Task C: `paths.py:52` + `tests/_isolation.py` (forced by the home-derivation guard; mirrors the
  LaunchAgent-plist pattern).

---

## 2. Test-tamper audit — fully accounted, no weakened assertion

Method: `git worktree add --detach $TMPDIR/wb-fable HEAD`; inside it `git checkout main -- tests/`
(HEAD source, main tests; `sonari.__file__` confirmed under the scratch worktree); ran the 24 test
files the branch touches. **18 failed / 274 passed / 1 xfailed.**

| # | Failing at HEAD-src + main-tests | Task | Justification (collated from the task reports) |
|---|---|---|---|
| 1–4 | `test_stopall_integrity.py::test_bug1_*`, `::test_bug3_*`, `test_chooser_integrity.py::test_bug4_*`, `test_muted_read_integrity.py::test_bug6_*` — XPASS(strict) | A | Strict-xfail pins: the decorator is the RED contract; only the decorator was removed. |
| 5–7 | `test_doctor_voice_integrity.py::test_bug7_*`, `::test_bug11_*`, `::test_bug10_*` — XPASS(strict) | C | Same. |
| 8 | `test_keepalive_integrity.py::test_bug14_*` — XPASS(strict) | B | Same. |
| 9 | `test_keepalive_manager.py::test_spawn_failure_goes_degraded_not_raise` | B | Pre-planned retarget: the old assertion asserted BUG-14's exact behaviour as correct. |
| 10–11 | `test_config.py::test_defaults_has_documented_top_level_keys`, `::test_spearcon_defaults` | D | Pre-planned: `spearcon_voice` retired by the one-voice ruling. |
| 12 | `test_frontier.py::test_skip_pile_is_a_resolvable_unbound_action` | E | Retargeted to "default-bound" (Decision 5); listed in E's report. |
| 13–14 | `test_keymap.py::test_default_keymap_macos_uses_ctrl_cmd`, `::test_unbind_action_non_default_just_drops` | E | Expected-set gains `skip_pile`; the unbind probe moved to `catch_up` (still an unbound action). Listed in E's report. |
| 15–18 | `test_manifests.py::test_plugin_json_version`, `::test_pyproject_version`, `::test_marketplace_plugin_version`, `::test_package_version_matches_manifests` | integration | Version pin 0.11.1 → 0.12.0 (`30eacee`). |

The one **xfailed** entry is `test_bug9_*` with main's raw-dict driver — see Note 3. `test_cli_control.py`'s
edit is comment-only and passes unchanged. All other touched files are pure appends. No assertion
was loosened anywhere on the branch.

---

## 3. Findings

### Minor 1 — a deliberately-left muted read leaves an undeliverable remainder that ⌃⌘W still counts as "waiting"

`chooser.py:192-239` (`_commit`), `focus.py:114` (`on_jump_waiting`), `control.py:88`.

Evidence (composition i): mid read-through-mute on muted A (3 lines left), ⌃⌘J to live B, chooser
back onto A:

```
heard after J + 6 ticks: ['Jumping to bravo. Bring it forward to type.', 'B needs an answer now']
A queue (dormant?):      [('A line 1','TM'), ('A line 2','TM'), ('A line 3','TM')]
heard after commit-back: ['alpha.', <crossing prelude>, 'Hold the chord and tap Tab to browse. …']
ctrl-cmd-W:              'Voice: bravo 2, playing. Keyboard: alpha 1, muted, 3 waiting, 2 unheard.'
ctrl-cmd-S start on A:   heard ['Resumed.'] | A queue: []
```

The design holds — nothing from A leaks after the move (BUG-4 closed), and no path resumes the
remainder without a fresh nav press. But the three items are now *phantoms*: ⌃⌘S-start drops them,
⌃⌘M drops them, a new nav replaces them, and nothing can ever deliver them — yet ⌃⌘W reports "3
waiting". At base the same items were voiced by the held branch (the bug), so the count was true; the
fix makes it stale. Audible cost: a wrong number in one readout; no lost content (the lines remain in
history, browsable).

**Fix (one line at each `sessions.focus()` mover that can take the voice off a stopped speaker —
chooser `_commit` (`chooser.py:218`), `on_jump_waiting` (`focus.py:114`), and `on_jump_decision`'s
crossed path (`playback.py:283`, whose `jump_to_decision()` drop clears only the TARGET's queue, not
the old speaker's)):** capture `prev = sessions.speaker()` before `sessions.focus(target)`, and when
`prev` is a stopped stream other than the target, call `host._end_through_mute(host._stream(prev))` —
"a deliberate move ends the read", exactly the semantics the plan already states for stop-all. Pin it by extending `test_chooser_integrity.py`'s
BUG-4 test with `assert not [it for it in stream_queue(daemon,"A")._items if it.through_mute]`.
Not blocking: the plan explicitly accepted "inert … dropped at its next queue clear".

### Minor 2 — TEST-MAP per-file counts not refreshed for rows the branch extended

`TEST-MAP.md:123` (`test_queue.py` 27 → actual 28), `:164` (`test_keymap.py` 46 → actual 48), `:49`
(the `test_muted_*` cluster row, +3 from `test_muted_read_gestures.py`). Only
`test_session_numbers_mru.py` (`:61`) was bumped. The new "Closed — fixed by the fix wave" table and
the Open-bugs rewrite are correct and complete. **Fix:** recount the rows for every file in the
branch's `tests/` diff stat.

### Notes (no action required to merge; several are for the owner's ear)

1. **Catch-up / skip_pile mid-read count the lines already read through the mute.** Browse items are
   `forward=False`, so the frontier never advances during a nav replay; after hearing "Oldest
   response. A line 0", ⌃⌘⇧↓ says **"Skipping 5 items in alpha."** and ⌃⌘L (unbound; suggested
   `⌃⌘L` — the dispatch's "⌃⌘S?" is `stop_session`) says **"Catching up 5 items in alpha."** then
   ends the read (remainder dropped, pile burned, frontier `(5, 0)`). Identical at base; recorded
   because the owner now has a default chord that reaches it.
2. **Off-then-on inside one utterance on a HEALTHY chain tears the player down and respawns it**
   (driven: old player `terminated=True`, one new spawn, status `running`). That is what the lever
   means, but at base the pair was a silent no-op; now it costs a sub-second device release.
3. **BUG-9's fix is message-path-only.** With main's raw `config["keepalive_enabled"]` writes the pin
   still xfails at HEAD (my tamper run). The only production writer is `cli/control.py:78`
   (`SET_KEEPALIVE`), so the fix covers it; a future direct config writer would silently reopen BUG-9.
   The rewritten driver matches the pin's own docstring ("two SET_KEEPALIVE messages").
4. **`Claude Code plugin` reads `~/.claude/settings.json` only.** A plugin enabled at project scope or
   in `settings.local.json` would read red with "every session is silent". The verified real shape is
   user-scope, so this is a false-alarm risk only for a non-default setup.
5. **Stale Samantha spearcons survive on disk** until the cache holds >256 files (`cleanup` is
   count-based, at daemon start). ~10 KB each; never played again (the key changed).
6. **`summary_voice: auto` still deliberately picks a voice ≠ main for SP5 catch-up summaries.** The
   plan excluded it as a separately ear-ratified design; the ruling's wording is "ONE VOICE FOR
   EVERYTHING" — for the owner to confirm at audition.
7. **One-tick window:** a chooser landing cue computed under the lock between SET_VOICE and the loop's
   next top can still play the OLD voice's cached spearcon once (≤ poll interval).
8. `decisions.py:275/279` (`reread_options`) keeps `control_cue=stopped` — a single-item answer to a
   press, which is what `control_cue` is for (A-review Note 4). Pattern noted, no action.
9. `tests/test_keepalive_integrity.py` keeps an unused `import pytest` (B report deviation 3).
10. The `_speak_loop_once` in-lock put-back (`held`) is a race guard single-threaded tests cannot
    reach; expect it to survive the mutation gate — justified as the L2-style guard the plan asks for.

---

## 4. Compositions driven (script: `$TMPDIR/wb-fable-comp.py`, `HOME=$TMPDIR/wb-fable-home3`, conftest's isolation + inert keep-alive seams replicated; scratch HOME deleted after)

**(i) muted read → ⌃⌘J → chooser back onto the muted one** — transcript in Minor 1. Also: the
chooser preview said "1, alpha, muted."; after commit-onto-muted the speaker is `None`, workspace A,
`voice_state flowing`; keep-going adopted B (the crossing prelude + chooser teaching hint). ⌃⌘S-start
on A: "Resumed." only, A queue `[]`.

**(i-b) ⌃⌘W mid-read (A line 1 in flight):** queue after the press
`[('Voice and keyboard: alpha 1, on hold. All quiet.','CC'), ('A line 1','TM'), ('A line 2','TM'), ('A line 3','TM')]`;
heard: the readout, then A line 1, 2, 3; `_last_utterance == ('A line 3', None)`. The carry works.

**(ii) catch_up / skip_pile mid-read** — Note 1. Both drop the remainder; frontier `None → (5, 0)`;
A stays muted, `voice_state quiet-hold`, `_catchup None` afterwards.

**(iii) real `SpearconCache` + SET_VOICE Kokoro → native → chooser commits:**
```
boot voice None: commit A->B -> ('bravo.', None) … popen argv 'say -r 525 -o …' (no -v)
SET_VOICE af_heart: before tick renderable True / repoint 'af_heart'; after tick renderable False / repoint None
commit B->A (Kokoro): [('alpha.', None)]  popen calls unchanged (no doomed say -v af_heart)
SET_VOICE Alex + tick: renderable True, voice_available True
commit A->B (miss): [('bravo.', None)]; popen argv 'say -v Alex -r 525 -o …/988997a64e745464.aiff.<pid>-2.part bravo && mv …'
after the render lands: commit A->B -> ('bravo.', '…/988997a64e745464.aiff')   (hit, afplay path)
any af_heart in popen argv? False ; config.json on disk (sacrificial HOME): voice = Alex
```

**(iv) keepalive degraded → off/on inside one utterance, with players:**
```
ticks 0-4 (popen raising): running/1, running/2, running/3, running/4, degraded/5
two SET_KEEPALIVE (off, on), no tick: status degraded, events [], off_seq 1, applied 0, config True
tick 1: status running, events [set_enabled False, set_enabled True], players 1, applied 1
tick 2: events + [set_enabled True] (OFF replayed exactly once)
healthy off/on in one utterance: old player terminated True, players 1, spawned total 2, running
OFF-only tick: [set_enabled False] -> disabled ; ON later: [.., set_enabled True] -> running, players 1
```

**(v) doctor rows + verdict** — §1d; also the voice rows: native with kokoro-only listing → fail-open
"voice listing unavailable"; native absent → the "not installed … sonari voice <a name>." sentence;
Kokoro broken → "the configured neural voice, af_heart, cannot load - every utterance will fail. Run:
sonari voices install."; two failures → "Sonari is unhealthy. 2 checks failed: voice, Claude Code plugin."

**(vi) ⌃⌘R then ⌃⌘M mid muted read:** ⌃⌘R → heard `['A line 0', 'A line 1', 'A line 2']` (the
repeat, then the read continues — A report concern 1, by design). ⌃⌘M → heard `['All stopped.']`
only; A queue `[]`; B's live prose kept queued for its own ⌃⌘S; `voice_state stopped-all`.

---

## 5. User-facing sentences the branch changed or added (for the ear audition)

Doctor rows (`src/sonari/cli/doctor.py`, `checkmeta.py`):
1. keepalive stall (fail): "the same silent player has been holding the audio device for {n} minutes - …" → **"the oldest silent player has held the audio device for {n} minute{s} - the overlap chain stalled and Bluetooth clipping will come back. Run: sonari keepalive off, then sonari keepalive on."** (reachable only at ≥6 minutes, so always plural in practice).
2. speech path stuck (fail): "{n} items are waiting in {k} live sessions and nothing has been spoken {since} - …" → **"{n} item{s} {is|are} waiting in {k} live session{s} and nothing has been spoken {since} - the speak loop is stuck, not idle. Restart it: sonari install."**
3. restore health (ok): "{n} session(s), saved {h}h ago" → **"{n} session{s}, saved {h:.1f}h ago"**.
4. voice, Kokoro engine broken (fail, new): **"the configured neural voice, {voice}, cannot load - every utterance will fail. Run: sonari voices install."**
5. voice, native listing unreadable (fail-open, existing text, now also reachable under a provisioned venv): **"voice listing unavailable"**.
6. Claude Code plugin (new row, spoken name **"Claude Code plugin"**, fail-class): ok **"enabled ({sonari@marketplace})"**; disabled/absent **"the sonari plugin is not enabled in Claude Code, so no hook can reach Sonari and every session is silent - in Claude Code run /plugin and enable sonari"**; no file **"no Claude Code settings at {path} - in Claude Code run /plugin and enable sonari"**; unreadable **"cannot read {path}: {error}"**.
7. Spoken verdict now can say **"Sonari is unhealthy. 1 check failed: Claude Code plugin."** (`verdict.py` unchanged; the new name flows through `_SPOKEN`).

Keymap / README (`hotkeys.py`, `keymap.py`, generated README island):
8. **`Ctrl+Cmd+Shift+↓` — "Settle the unheard backlog without hearing it"** moves from the unbound table to the bound table (doc string unchanged; the on-press cue "Skipping {n} item(s) in {folder}." is pre-existing).

Cues: no spoken cue text changed. Through-mute content is now attributed (folder-prefixed on a
session switch) and captured for ⌃⌘R, exactly like live content; the chooser-release "{folder}." cue
now renders in the configured main voice (or as plain speech under a Kokoro voice).

Nothing changed outside the rulings' scope: rulings 1 (control-cue cluster), 2 (one voice), 3
(rewording), 4 (bind skip_pile; per-item `skip` stays unbound), 5 (BUG-6/7/9/10/11/14), 6 (BUG-15).

---

## 6. What I checked and how (for the record)

Read the full `src/` and `tests/` diffs; every enqueue/carry/clear site by grep; `_speak_loop_once`,
`_keepalive_recheck`, `_enqueue`, `note_spoken`, `_attributed_text`, `_voice_busy_elsewhere`,
`playback.py`, `chooser.py`, `focus.py`, `lifecycle.py` SESSION_END, `keepalive.py`, `spearcon.py`,
`bootstrap.py`, `tts.py` voice handling, `kokoro_provision.py`, `verdict.py`, `session_stream.py`
persistence, `paths.py`, `tests/_isolation.py`, `conftest.py`. All eight task reports/reviews, the
D2 and integration reviews, the plan, AUDITION-LOG rulings, TEST-MAP diff. Full suite, README check,
version check, tamper worktree run, seven composition drives.
