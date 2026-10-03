# TEST-MAP — Sonari suite, post test-integrity audit

### Native voice automatic prose policy — 2026-09-11

Extend the existing reader, mapper, coordinator, persistence and catch-up press
owners with 15 functions / 43 cases. Exact boolean `turn_context.realtime_active`
is retained per native turn. Automatic assistant prose is quiet for true; live
history, unheard markers, manual navigation/catch-up, plans, choices, permissions
and completion cues retain their existing semantics. Real guarded hooks and file
polling cover bootstrap/incremental capture, duplicate Submit, Stop fallback,
same-turn replacement, later text turns, foreign turns and Claude/other-session
isolation. Coordination-report prose follows the same flag; names never decide
policy. Existing markdown cleaning remains unchanged.

Mapper schema 1 accepts optional `realtime_active` as boolean or null; missing old
fields load as unknown. New snapshots persist the observation. Inactive attachment
activation may recover matching current-turn voice metadata from the existing
validated 256 KiB window ending at the saved scan, without resetting the reader or
replaying history. Older state whose context lies outside that window remains
unknown and preserves normal speech. This limit is explicitly tested; the live
0.13.1 upgrade requires the controller's separately reviewed exact-context backfill
for its long current turn. No runtime whole-transcript scan or window inflation. (Recovery of 0.13.0/0.13.1 snapshots retired in trim wave 2; the `legacy` rows are gone.)

Final source-only base `d1e0c1c` with the new tests: **16 failed, 27 passed**
(`/private/tmp/sonari-voice-test.PG3UVU`); compatibility cases intentionally pass
base. Focused ten-owner verification: **541 passed in 5.12 seconds**
(`/private/tmp/sonari-voice-test.p8ymE3`). Every test/helper process used disposable
HOME/CODEX_HOME, a scrubbed environment and disabled bytecode; inspected homes and
checkout bytecode were empty. Runner: `/private/tmp/sonari-native-voice-run.sh`.
Tamper audit: zero deleted or modified pre-existing test lines/assertions; no new
test suite. Parent owns independent review, house red/mutation/full gates and
source-verified installation. This change performs no live-state mutation.

Native voice review correction: the existing persistence owner adds one four-case
matrix for delayed hook watermarks, both boolean directions and known/legacy
snapshots. Legacy fixtures explicitly omit the flag from both mapper and reader
metadata. The test checks the activated mapper and unchanged cursor immediately,
then polls fresh output without a second hook that could mask failed recovery.
All four cases failed against `237b146` (`/private/tmp/sonari-voice-test.Pmdz0d`).
Inactive recovery now fills only unknown current-turn flags and uses the saved
scan, preserving known persisted observations when an older hook arrives. The
ten-owner cluster passes **545 cases in 5.18 seconds**
(`/private/tmp/sonari-voice-test.3Ejqp3`); home and bytecode inspections are empty.
All tests/assertions predating this review remain unchanged. Initial mutation
candidate `237b146` is superseded; parent owns renewed review and final source gates.

Packaging child-process isolation follow-up: the existing doctor shim test in
`test_bin_sonari.py` now supplies an inert Codex executable on the child's PATH.
The in-process Codex discovery monkeypatch cannot cross that subprocess boundary.
All prior exit-code/output assertions remain unchanged; this is explicitly
marked characterization. Five shim tests pass with empty inspected disposable
HOME and CODEX_HOME. Evidence: `/private/tmp/sonari-packaging-fixes-20260908/child-doctor-isolation.log`.

Scope: the **surviving suite** — `bd9a5c2` (the Receipts merge HEAD) with the three audit
branches applied: `audit/p3-fixture-honesty` (fixture honesty), `audit/p4-cleanups` (cull +
consolidate), `audit/p4b-pins` (survivor pins). These three branches are still separate at the
time this map was written; the controller lands them together. Verified here by an actual
three-way `git merge-tree` (clean, no conflicts) followed by a real pytest run on the merged
tree, both from `/Users/Nima.Hakimi/Projects/private/sonari` (the repo all the `sonari-*`
worktrees share):

- **207** `.py` files under `tests/` (199 collecting test functions, ~8 conftest/support/fixture
  shims), **1816 test functions** (`pytest --collect-only`) — **1900 after the fix wave** on
  `build/fix-wave`, and **1993 on `audit/p4c-pins`** (1988 passed + 5 xfailed), the
  test-only pin wave stacked on top of it: 92 characterization pins for the 166 wave-2
  real-gap mutation survivors across `sessions.py`, `daemon/features/playback.py`,
  `cli/doctor.py` and `daemon/host.py`. Every per-file row below is measured on
  `audit/p4c-pins`; on `build/fix-wave` alone the pin-bearing rows are lower. The suite line also reports 1 skipped: a
  MODULE-level collection skip (`test_kokoro.py`, no numpy) that contributes zero collected
  functions, so it is not part of a `--collect-only` count (delta review D-2).
- Full suite: **1815 passed, 1 failed, 1 skipped**. The one failure
  (`test_concurrency_guards.py::test_stress_no_lost_duplicated_or_resurrected_item`) is the same
  pre-existing timing-sensitive flake both P4-REPORT.md and P4B-REPORT.md independently
  documented — reproduced flaky-in-isolation here too (fail / pass / pass across three solo
  reruns), unrelated to any audit change. Not a regression from combining the three branches.
- `git diff --stat bd9a5c2 <merged-tree> -- src/` is **empty** — confirms the entire audit wave
  (P3+P4+P4b) is test-only, exactly as each phase's report claims independently.
- Sacrificial HOME used throughout (`$TMPDIR`-rooted, never `/var/folders` — the seatbelt blocks
  that path for `mktemp`).

If you're reading this after the controller's merge landed, the file counts above should match
`git ls-tree` / `pytest --collect-only` on `main` (or `audit/test-integrity`) directly — if they
don't, something moved after this map was written; regenerate before trusting stale rows.

## Tier legend

| Tag | Meaning |
|---|---|
| **D** | Drive-covered — integration test through `make_daemon()`/`make_net()` (`tests/daemon_helpers.py`), dispatching real `{"type": ...}` messages and asserting on the audible/observable surface. Highest confidence; this is the tier that caught the receipts-era composition bugs. |
| **U** | Unit — imports and exercises one class/function directly, no daemon dispatch. Right-sized for algorithmic cores (queue, speaker, history, sessions, assembler, cleaner, summarizer). |
| **S** | Structural guard — AST/source-text scan asserting an invariant about the *code*, not a runtime behavior (chokepoint guards, exhaustive enum pins, Protocol conformance, `gen_docs.py --check`). |
| **B** | Black-box — subprocess/CLI/socket boundary; no in-process `sonari` import. Includes the hook-JSON and Swift-compile checks. |

Most files are single-tier; a few subsystems mix tiers on purpose (noted inline).

## 1. Control-cue & mute integrity

The coupling-law surface: every ledger op must map to exactly one distinct sound, and a muted
session must never leak audio outside its own confirmations.

| File(s) | Tests | Tier | Src module(s) |
|---|---|---|---|
| `test_cue_api.py`, `test_control_cue_contract.py`, `test_control_cue_flag.py`, `test_carried_control_cue.py`, `test_held_control_cue.py`, `test_boot_cue.py`, `test_earcon_defaults.py`, `test_sp2_cue_routing.py`, `test_sp2_t6_control_grammar.py`, `test_prelude_unit.py`, `test_stopped_streams_hold_no_armed_resume.py` | ~68 | D | `cues.py`, `daemon/features/control.py`, `daemon/features/lifecycle.py`, `daemon/host.py` (control_cue enqueue chokepoint), `config.py` |
| `test_cues.py` | 6 | U | `cues.py` (registry structural pins — every entry well-formed, keys match names) |
| `test_cue_contract.py` | 8 | **S** | Source-scans that `.transient(` is called only by `Speaker`/host cue code, not scattered call sites |
| `test_faultcue.py` | 5 | D | `daemon/faultcue.py` |
| `test_muted_confirmations.py`, `test_muted_empty_answers.py`, `test_muted_press_receipts.py`, `test_muted_read_gestures.py` | 62 | D | daemon/features/* — every declared gesture answers on a muted session (receipts-era, all-new) |
| `test_fake_speaker_receipt.py` | 10 | D/**S** | This file **is** the fixture-honesty fix's own receipt — pins the resolved-vs-silent `FakeSpeaker` split and the autouse `_no_silent_cues` drain that fails any test firing a silent cue |
| `test_blackbox_net.py`, `test_e2e_pipeline.py` | 17 | **B** | Full-pipeline blackbox over the real socket/process boundary; each defined a local unregistered `FakeSpeaker` that reproduced the E-3 bug — fixed by P3 (`audit/p3-fixture-honesty`, commit `a47b8a3`) to route through the same resolved/silent split |

## 2. Nav / where-am-i / decisions

| File(s) | Tests | Tier | Src module(s) |
|---|---|---|---|
| `test_daemon_nav.py`, `test_daemon_focus_nav.py`, `test_jump_decision_miss.py`, `test_daemon_spearcon.py`, `test_pointer_collapse.py`, `test_permission_expiry.py`, `test_sp2_divergence.py`, `test_sp2_jump_waiting_cue.py`, `test_sp3_cycle.py`, `test_sp3_hold_entry.py`, `test_sp3_lifts.py`, `test_sp3_voicestate.py`, `test_sp3_sound.py` (nav half), `test_decision_callsign.py`, `test_decisions_answer.py`, `test_daemon_decisions.py` | ~153 | D | `daemon/features/navigation.py`, `daemon/features/decisions.py`, `daemon/features/focus.py` |
| `test_whereami_v2.py` | 16 | D | Grammar-oracle home for the "where am I" clause ordering — received the P4-cull's two moved-in tests from the deleted `test_sp3fix_grammar.py` |
| `test_daemon_where_am_i.py`, `test_also_map_unheard.py` | 13 | D | same |
| `test_answerability.py` | 27 | **S/D** | The chokepoint AST guard — "the only `is_decision` enqueue lives in the announce chokepoint" — **widened by P4b** from `decisions.py`-only to every `daemon/features/*.py` module (this is the guard that closed navigation.py real-gaps #48/#58/#105) + the behavioural half: 7 playback sites x 3 consequences (call-sign prelude, cap eviction, jump-to-decision sweep), positive-controlled (trim wave 1) |
| `test_session_numbers_mru.py` | 12 | D | `sessions.py` (spoken session-number pool) |

## 3. Chooser / session-switching / frontier

| File(s) | Tests | Tier | Src module(s) |
|---|---|---|---|
| `test_chooser.py` | 43 | D | `daemon/features/chooser.py` |
| `test_frontier.py` | 27 | D | frontier/candidate filtering; local `_FakeSpeaker.transient()` is a bare no-op (least-protected fake in the suite) but no test currently relies on its effect — latent risk, not a live gap |
| `test_sp3_ring.py` (renamed from `test_sp3fix_ring.py` by P4, content-neutral) | 7 | D | dead-tty-phantom filtering in the chooser |
| `test_dead_stream_voice.py`, `test_identity_eviction.py`, `test_where_roster.py`, `test_daemon_focus_follow.py`, `test_sp2_keepgoing.py`, `test_keepgoing_preroll.py` | 78 | D | `daemon/features/chooser.py`, `session_stream.py`, `sessions.py` |
| `test_session_stream.py` | 5 | U | `session_stream.py` |
| `test_ttyutil.py` | 6 | U | `ttyutil.py` (tty-liveness primitive the chooser's phantom filter uses) |

## 4. Catch-up / render / summarize

| File(s) | Tests | Tier | Src module(s) |
|---|---|---|---|
| `test_catchup_burn.py`, `test_catchup_counts.py`, `test_catchup_press.py`, `test_catchup_render.py`, `test_catchup_sanitizer.py`, `test_catchup_slice.py` | 59 | D | `daemon/features/catchup.py`, `catchup.py` |
| `test_assembler.py` | 14 | U | `assembler.py` |
| `test_cleaner.py` | 10 | U | `cleaner.py` |
| `test_summarizer.py` | 27 | U/B | `summarizer.py` (existing Claude owner extended for bounded runner adoption; Codex and unknown sources always take the digest since trim wave 2) |
| `test_subprocess_runner.py` | 23 cases | U/B | `subprocess_runner.py` (real harmless children: pipe backpressure, lifecycle, cancellation, byte/deadline limits) |

## 5. Keepalive (Bluetooth)

| File(s) | Tests | Tier | Src module(s) |
|---|---|---|---|
| `test_keepalive_asset.py`, `test_keepalive_doctor.py`, `test_keepalive_manager.py`, `test_keepalive_presence.py`, `test_keepalive_toggle.py` | 59 | U | `daemon/keepalive.py` |
| `test_keepalive_wiring.py` | 12 | D | same — through the speak loop (`test_recheck_never_raises_into_the_speak_loop`, `test_speak_loop_once_reaches_keepalive_recheck_with_reap_true`) |
| `test_hid_idle_seconds.py` | 2 | U | `daemon/host.py` (module-level `_hid_idle_seconds()` — conftest's autouse `_inert_keepalive_seams` fixture stubs it away for every OTHER test; this file imports the real function by name at module load, before the fixture runs, so it is the only place its actual body executes) |

Mutation: **scored, PENDING triage** — see §Mutation below.

## 6. Doctor / health diagnostics

| File(s) | Tests | Tier | Src module(s) |
|---|---|---|---|
| `test_cli_doctor.py`, `test_doctor_fault_log.py`, `test_doctor_restore_health.py`, `test_doctor_speaks.py`, `test_doctor_speech_path.py`, `test_doctor_supervision.py`, `test_doctor_verdict_delivery.py`, `test_doctor_voice_row.py`, `test_macos_supervisor_hotkeyd_row.py` | 115 | D | `cli/doctor.py` |
| `test_doctor_no_side_effects.py` | 2 | **S** | asserts doctor never calls `ensure_running` — a guard on the diagnostic's own side-effect-free contract |
| `test_status_diagnostics.py` | 10 | D | `cli/doctor.py`, `daemon/host.py` (speaker_held / wedge rows) |

Note: `test_doctor_speech_path.py` alone carries 24 of the cluster's 80 tests (30%) — flagged by
Phase 1 as a duplication-smell candidate; not resolved by this audit wave, still worth a look.
Mutation: **PENDING, not started** — scope resolved (30 files), no mutmut run yet.

## 7. Sessions / roster / persistence

| File(s) | Tests | Tier | Src module(s) |
|---|---|---|---|
| `test_sessions.py` | 59 | U | `sessions.py` — terminal/focus semantics plus explicit source binding, legacy adoption and namespace isolation |
| `test_persistence.py` | 54 | D/U | `daemon/persistence.py`, `sessions.py`, `daemon/host.py` — v1 migration, v2 source validation and per-row restore into the injected manager: a bad roster row or attachment drops alone, logged (trim wave 2) |
| `test_atomicio.py` | 5 | U | `atomicio.py` |
| `test_history.py` | 37 | U | `history.py` |
| `test_paths.py` | 16 | U | `paths.py` |
| `test_one_shot_deliverability.py` | 15 | D | receipts one-shot delivery guarantee across `history.py`/`daemon/features/*.py` |
| `test_daemon_streams.py` | 20 | D | `session_stream.py`, `daemon/host.py` |

Mutation: `sessions.py` — all 10 triaged real-gap survivors closed on `audit/p4c-pins`; see §Mutation.

## 8. Speaker / queue — the audible pipeline

| File(s) | Tests | Tier | Src module(s) |
|---|---|---|---|
| `test_speaker.py`, `test_speaker_cancel_2b.py`, `test_speaker_no_overlap.py`, `test_speaker_transient.py` | 41 | U | `speaker.py` |
| `test_queue.py` | 29 | U | `queue.py` |
| `test_speak_failure_cue.py`, `test_speak_failure_memo.py`, `test_speak_failure_amplification.py`, `test_failure_tones.py`, `test_daemon_speak_resilience.py` | 48 | D | `speaker.py`, `daemon/features/*.py` failure-fallback paths |
| `test_voiceout_direct.py`, `test_voiceout_routing.py`, `test_voice_per_utterance.py`, `test_spearcon.py` | 40 | D | `cli/voiceout.py`, `spearcon.py` |
| `test_repeat_last.py` | 12 | D | replay-last-utterance path |

Mutation: **both CLOSED** — see §Mutation (`queue.py`, `speaker.py`).

## 9. Hooks / install / uninstall

The heaviest black-box cluster in the suite — Claude Code hook JSON, subprocess spawn, real
filesystem paths outside `src/`.

| File(s) | Tests | Tier | Src module(s) |
|---|---|---|---|
| `test_hooks_entry.py` | 41 | D/**B** | `hooks_entry.py` |
| `test_hooks_json.py` | 4 | **S** | validates `hooks/hooks.json` shape directly |
| `test_hooks_async.py`, `test_hook_install_gate.py`, `test_sonari_hook_bin.py` | 26 | **B** | subprocess-drive `bin/sonari-hook` |
| `test_bin_shims.py`, `test_bin_sonari.py` | 8 | **B** | subprocess-drive `bin/sonari`, `bin/sonari-daemon` |
| `test_cli_install.py`, `test_cli_install_notes.py`, `test_install_record.py`, `test_install_summary.py` | 32 | D/**B** | `cli/install.py`, `install_record.py` |
| `test_cli_uninstall.py`, `test_uninstall_disclosure.py`, `test_uninstall_hook_gate.py`, `test_uninstall_teardown.py`, `test_macos_uninstall_rc.py` | 31 | D/**B** | `cli/teardown.py` |

## 10. Daemon core, dispatch, protocol, concurrency

| File(s) | Tests | Tier | Src module(s) |
|---|---|---|---|
| `test_daemon_loop.py`, `test_daemon_main.py`, `test_daemon_single_instance.py`, `test_daemon_package.py`, `test_daemon_server.py`, `test_daemon_conn.py`, `test_daemon_dispatch.py`, `test_daemon_context.py`, `test_daemon_registry.py`, `test_daemon_faulthandler.py`, `test_daemon_helpers.py` (harness self-test) | 85 | D | `daemon/host.py`, `daemon/bootstrap.py`, `daemon/registry.py`, `daemon/server.py`, `daemon/context.py` |
| `test_daemon_control.py`, `test_daemon_stop.py`, `test_daemon_settings.py`, `test_daemon_minqueue.py` | 55 | D | dispatch of control/settings verbs (rate, stop, skip; minqueue batching (config-only)) |
| `test_daemon_phase2.py`, `test_daemon_phase21.py`, `test_daemon_setup_health.py` | 67 | D | verbosity/cue-gating integration, session-start health |
| `test_daemon_prose.py`, `test_daemon_teaching.py`→`test_teaching.py` | 36 | D | `daemon/features/prose.py`, `daemon/features/teaching.py` |
| `test_daemon_state.py` | 5 | U | `daemon/state.py` |
| `test_concurrency_guards.py` | 10 | D | cross-stream storm/race guards — this file owns the pre-existing flaky stress test noted above; STOP/FLUSH invalidation covers first and later prompts, with foreign-session FLUSH preserving stop requeue |
| `test_protocol.py` | 11 | **S** | exhaustive `MsgType` pin (both directions: every constant present, no extras) — the same file P4b's navigation fix and the `skip`-verb dead-pinning check both cite as the "would need editing on any cut" guard. Its hand-written `SPEC` is the spec side; `protocol.all_msg_types()` is the ONE reflective derivation (daemon completeness in `daemon/__init__.py` and `test_daemon_registry.py` derive from it, with the explicit `UNROUTED = {CODEX_HOOK}` exemption (no handler exists for it since trim wave 2)), tied to `SPEC` by `test_all_msg_types_is_exactly_the_spec` (trim wave 1) |
| `test_witness.py` | 10 | D | daemon watchdog ping/alarm |
| `test_daemon_run.py` | 1 | D | `daemon/host.py` `run()` — its own startup sequence and supervisory while-loop, otherwise exercised nowhere (every other daemon test drives the pieces run() wires together directly, never run() end-to-end); server/hotkey/speak-thread/signal-handler seams are all stubbed so the test never touches a real socket or a real background thread |

Mutation: `daemon/host.py` **PINNED — P4C wave** (72 real-gap survivors from the ~84-mutant partial
run pinned by teeth-triple against the actual mutant patches; see the P4C report for the per-id
table). The module's full ~716-mutant population was never exhaustively generated/run — a future
mutmut run against the remainder is still open.

## 11. Hotkeys / keymap / platform (macOS)

| File(s) | Tests | Tier | Src module(s) |
|---|---|---|---|
| `test_keymap.py` | 50 | D/U | `keymap.py` — largest file in the suite; its 3× copy-pasted `mac` fixture was hoisted to `conftest.py` by P4 (28 call sites across this file + `test_cli_control.py` + `test_docs_sync.py`, zero caller-side edits needed) |
| `test_daemon_hotkeys.py`, `test_hotkeyd_contract.py` | 19 | D | hotkey dispatch → daemon |
| `test_hotkeyd_swift.py`, `test_raise_swift.py` | 7 | **B** | shell out to `swiftc` to compile `sonari-hotkeyd.swift` / `sonari-raise.swift` |
| `test_macos_hotkeys.py`, `test_macos_raise.py`, `test_macos_supervisor.py`, `test_macos_tts.py`, `test_macos_tts_kokoro.py`, `test_macos_earcon.py`, `test_macos_helpers.py`, `test_macos_backend.py`, `test_macos_launch_spec.py` | ~72 | U | `platform/macos/*.py` |
| `test_platform_base.py` | 5 | **S** | Protocol structural guard — the 4 single-impl backends (`TtsBackend`, `EarconBackend`, `HotkeyBackend`, `SupervisorBackend`) stay `runtime_checkable`; `RaiseBackend` (the one real ABC with 2 impls) is separately exercised |
| `test_platform_factory.py`, `test_platform_raise_seam.py`, `test_raise_service.py`, `test_transport.py` | 17 | U | `platform/__init__.py`, `raise_service.py`, `platform/transport.py` |
| `test_pitch_assets.py` | 2 | **B** | reads real `.wav` assets via the `wave` module |
| `test_kokoro_provision.py` | 13 | D | `kokoro_provision.py` |

## 12. CLI surface & settings

| File(s) | Tests | Tier | Src module(s) |
|---|---|---|---|
| `test_cli_control.py` | 32 | D | `cli/control.py` — every CLI verb (`nav`, `repeat`, `skip`, …) sends the right message |
| `test_cli_focus_follow.py`, `test_cli_resolve_python.py`, `test_cli_voices.py`, `test_verbosity_confirm.py`, `test_voice_state_submit.py`, `test_submit_ack.py`, `test_commands.py` | ~33 | D | `cli/control.py`, `cli/__init__.py` |

## 13. Config / manifests / client / liveness / misc units

| File(s) | Tests | Tier | Src module(s) |
|---|---|---|---|
| `test_config.py` | 18 | U | `config.py` |
| `test_manifests.py`, `test_check_meta.py`, `test_verdict.py` | 20 | D/U | `cli/checkmeta.py`, `cli/verdict.py` |
| `test_client_ensure.py`, `test_client_ensure_backoff.py`, `test_client_send.py` | 9 | U | `client.py` |
| `test_liveness.py`, `test_liveness_marks.py` | 28 | U/D | liveness watchdog marks |
| `test_liveness_contract.py` | 3 | **B** | subprocess/text-scan contract on the liveness protocol |
| `test_announce.py`, `test_announce_grain.py`, `test_announce_seam.py`, `test_session_announce.py`, `test_restart_line.py` | 30 | D | announce composition |
| `test_docs_sync.py` | 10 | **S** | `.venv/bin/python scripts/gen_docs.py --check` — generated docs match source |
| `test_privacy_doc.py` | 8 | **S** | PRIVACY.md content assertions |
| `test_fixtures.py` | 7 | U | fixture-loader self-test (loads `tests/fixtures/*.json`) |
| `test_daemon_prose.py` (cross-listed, see §10) | — | — | — |

## 14. Hermeticity & isolation guards (cross-cutting)

These don't own a product feature — they guard the audit's own standing rule (sacrificial HOME,
never touch the real `~/.sonari`).

| File(s) | Tests | Tier | Notes |
|---|---|---|---|
| `test_hermetic_refusal.py` | 4 | **S** | real-HOME is computed from the password database, not env — closes the class of bug that let a hand-rolled mkdtemp bind by value and destroy the real install |
| `test_real_home_canary.py` | 7 | **S**/**B** | session-scoped canary; stays quiet when nothing outside the sandbox moved (receipts-born, `test_fake_speaker_receipt.py`'s docstring-sibling) |
| `test_no_independent_home_derivation.py`, `test_no_os_branch_in_core.py`, `test_py39_compat.py` | 9 | **S** | source-text scans for banned patterns / Python-3.9-compatible shebang |
| `test_paths_conftest_isolation.py` | 3 | **B** | isolation.py / conftest repoint itself |
| `test_repoint.py` | 8 | D | the repoint mechanism — historically the exact file whose assertion went silent on the owner's real install for five weeks (see `test_fake_speaker_receipt.py`'s docstring) |
| `test_isolation_helper.py` | 8 | U | `tests/_isolation.py` helper itself |

---

## Mutation-scored modules

Scoring source: `/Users/Nima.Hakimi/projects/private/sonari-audit/scratchpad/test-audit/modules/*/analysis.json`
(reclassified survivors) and raw `ids.*` files (unreclassified runs), cross-checked against
`TRIAGE.json` for the three modules that got a full real-gap/equivalent/trivial-cosmetic pass.

| Module | Mutants | Killed | Raw survived | True survivors | Status |
|---|---|---|---|---|---|
| `queue.py` | 46 | 37 | 9 | 5 | **CLOSED** — 4 equivalent-mutant (dead-default / inert-annotation, ids 5/6/12/15), 1 real-gap (id 32, `claim_head_as_control_cue`'s success/failure signal) — pinned by P4b (`4c225ee`) |
| `speaker.py` | 78 | 62 | 16 | 12 | **CLOSED** — 1 equivalent (id 13), 5 trivial-cosmetic (23/25/26/49/50), 4 real-gap pinned by P4b (id 51 `cancel_epoch`, 66 `.transient` duck-type guard, 77 `set_voice`, 78 `set_rate`), 2 equivalent unactioned (52/53, no pin needed) |
| `daemon/features/navigation.py` | 129 | 113 | 16 | 12 | **CLOSED** — 2 equivalent (ids 11, 104), 10 real-gap pinned by P4b (ids 12/13/48/58/72/99/103/105/117/127) via the widened `test_answerability.py` chokepoint guard + targeted per-site asserts |
| `cues.py` | 78 | 77 | 1 | 0 | **CLOSED-CLEAN** — sole raw survivor reclassified away (flake/scope, not a true survivor); no P4b action needed |
| `daemon/state.py` | 14 | 12 | 2 | 1 | **PENDING TRIAGE** — true survivor id 2 identified but never classified real-gap/equivalent |
| `session_stream.py` | 39 | 35 | 4 | 3 | **PENDING TRIAGE** — true survivors ids 4/7/26 identified but never classified |
| `daemon/keepalive.py` | 149 | 128 | 21 | — | **PENDING** — full raw mutmut run complete, but the reclassification/true-survivor pass that separates flakes from real gaps never ran |
| `daemon/host.py` | ~716+ | 467 killed / 136 survived (census lane, 2026-08-30) | 72 | 72 pinned by `audit/p4c-pins` | **CLOSED for the triaged set** — all 72 wave-2 real-gap survivors pinned; the census lane's other survivors are untriaged pre-existing code |
| `daemon/features/playback.py` | 232 | 90 of 232 run | 27 | 20 pinned + 7 killed by `test_answerability.py`'s enqueue-shape guard | **CLOSED for the triaged set** — the 7 shape-guarded ids are now behaviourally pinned (trim wave 1): `test_answerability.py` asserts the spearcon prelude, queue-cap exemption and jump-to-decision sweep per site (hollow-pin audit F1 closed) |
| `sessions.py` | 161 | 10 of 161 run | 10 | 9 pinned + 1 already closed by the fix wave's BUG-15 test | **CLOSED for the triaged set** — only 10 of 161 mutants were ever generated, so the untriaged remainder is unknown, not clean |
| `cli/doctor.py` | — | — | — | — | **PENDING, NOT STARTED** — test scope resolved (30 owning files), no mutmut run |

Stray directory `modules/daemon_features_navigation/` (single underscore, vs. the real
`daemon__features__navigation/`) holds only an orphaned `patches/` subfolder with no results — a
stale/duplicate artifact from an earlier tool naming convention, not a second scored module.
Ignore it; the real navigation data is in `daemon__features__navigation/`.

---

## Known gaps

### Closed — real-gap mutation survivors, fixed in this audit wave (P4b)

All 15 pinned in `/Users/Nima.Hakimi/projects/private/sonari-p4b` branch `audit/p4b-pins`
(commits `4c225ee`, `45a18d8`, `2da23f0`), teeth-proofed against the actual mutant patch each.
Kept here as the historical record so a future mutation re-run on these modules recognizes
already-closed IDs.

| Module | id | Behavior that was unpinned | Now pinned by |
|---|---|---|---|
| `queue.py` | 32 | `claim_head_as_control_cue()` always returned the same value regardless of success | `test_queue.py::test_claim_head_as_control_cue_marks_the_head_and_reports_success` + empty-queue sibling |
| `speaker.py` | 51 | `cancel_epoch()` could collide across cancels | `test_speaker.py::test_cancel_epoch_advances_on_every_cancel_never_collides` |
| `speaker.py` | 66 | A truthy non-`None` player without `.poll` was accepted | `test_speaker.py::test_player_returning_a_truthy_object_without_poll_is_rejected` |
| `speaker.py` | 77 | `set_voice()` had no test proving the next `speak()` used it | `test_speaker.py::test_set_voice_changes_the_voice_a_subsequent_speak_uses` |
| `speaker.py` | 78 | same, for `set_rate()` | `test_speaker.py::test_set_rate_changes_the_rate_a_subsequent_speak_uses` |
| `daemon/features/navigation.py` | 12, 13 | empty-history announce text/`is_decision` flag unpinned | `test_daemon_nav.py::test_nav_with_empty_history_announces` (widened) |
| `daemon/features/navigation.py` | 48, 58, 105 | non-chokepoint `is_decision` enqueue sites unguarded | widened `test_answerability.py` chokepoint AST guard (now covers every `daemon/features/*.py`, not just `decisions.py`) |
| `daemon/features/navigation.py` | 72, 99 | `next_response` arithmetic / plural-branch wording | `test_daemon_nav.py::test_next_response_steps_forward_one_turn_at_a_time` |
| `daemon/features/navigation.py` | 103 | cursor anchoring after prev-then-next | `test_daemon_nav.py::test_prev_response_then_next_step_anchors_cursor_at_the_responses_start` |
| `daemon/features/navigation.py` | 117 | missing `to` key silently went nowhere instead of defaulting to prev | `test_daemon_nav.py::test_nav_with_no_to_key_defaults_to_prev` |
| `daemon/features/navigation.py` | 127 | a crossed nav onto a muted target dropped the folder-name cue | `test_muted_read_gestures.py::test_a_crossed_nav_names_the_folder_on_a_muted_target` |

### Closed — fixed by the fix wave (`build/fix-wave`, 2026-08-30; plan `docs/superpowers/plans/2026-08-30-sonari-fix-wave.md`)

The strict-xfail pins in `tests/test_*_integrity.py` flipped to passing; each row names the pin
that now guards it. One root cause closed four: navigation's replay on a muted session no longer
rides `control_cue` wholesale — it rides the narrow `SpeechItem.through_mute`, delivered by the
ordinary speaker-path pop (attributed, captured for ⌃⌘R, dropped by ⌃⌘M, never re-queued on a cut).

| Bug | Pin | Src module(s) |
|---|---|---|
| BUG-1 muted nav replay starves a live session's decision | `test_stopall_integrity.py::test_bug1_*` + `test_muted_read_gestures.py` (3 compositions) + `test_carried_control_cue.py` (3 carry pins) | `queue.py`, `daemon/host.py`, `daemon/features/navigation.py`, `playback.py`, `control.py`, `chooser.py` |
| BUG-3 ⌃⌘M cannot silence a muted read | `test_stopall_integrity.py::test_bug3_*` | same |
| BUG-4 chooser commit keeps reading the left session | `test_chooser_integrity.py::test_bug4_*` | same |
| BUG-6 ⌃⌘R after a muted read answers stale | `test_muted_read_integrity.py::test_bug6_*` | same |
| BUG-7 voice row fail-open defeated under a provisioned venv | `test_doctor_voice_integrity.py::test_bug7_*` + `test_doctor_voice_row.py` | `cli/doctor.py` |
| BUG-9 keepalive off-then-on inside one utterance does nothing | `test_keepalive_integrity.py::test_bug9_*` + `test_keepalive_toggle.py` | `daemon/features/control.py`, `daemon/host.py`, `daemon/keepalive.py` |
| BUG-10 doctor "healthy" with no hook able to fire | `test_doctor_voice_integrity.py::test_bug10_*` + `test_cli_doctor.py` (fail-class `Claude Code plugin` row, reads `~/.claude/settings.json` `enabledPlugins`) | `cli/doctor.py`, `cli/checkmeta.py`, `paths.py` |
| BUG-11 "healthy" with a present-but-broken Kokoro venv | `test_doctor_voice_integrity.py::test_bug11_*` + `test_doctor_voice_row.py` | `cli/doctor.py` |
| BUG-14 one failed spawn = permanent give-up | `test_keepalive_integrity.py::test_bug14_*` + `test_keepalive_manager.py` | `daemon/keepalive.py` |
| BUG-15 OS-focus MRU ghost (wave-2 triage side-finding) | `test_session_numbers_mru.py` | `sessions.py` |

### Closed — owner gate decisions (`build/gate-decisions`, 2026-09-06)

Not from `HUNT-RESULTS.json` — new findings/rulings closed directly on the owner's gate.

| Decision | Pin | Src module(s) |
|---|---|---|
| D1 a speaker that is both dead and muted, with an ordinary (non-through-mute) head, kept the voice for the whole fleet — the held branch returned above the pop boundary for ANY stopped speaker, so rule 3's release never ran (wedge; OPUS-5's S8) | `test_dead_stream_voice.py::test_a_dead_and_muted_speaker_hands_the_voice_to_the_live_fleet` + `::test_the_release_off_a_dead_muted_speaker_keeps_its_queued_decision` | `daemon/host.py` |
| D2 catch-up `summary_voice` "auto" picked a distinct curated voice instead of the main voice — "one voice for everything" now covers the summary body too | `test_catchup_render.py::test_resolve_summary_voice_rules` (re-pinned) + `::test_default_auto_summary_voice_speaks_body_in_main_voice` (new) + `::test_auto_summary_voice_never_picks_junk_voices` (re-pinned) — `::test_auto_summary_voice_prefers_curated_order_and_skips_main` deleted, its curated-order premise being exactly what D2 retires (net test count unchanged) | `catchup.py`, `daemon/features/catchup.py` |
| D4 doctor's keepalive-stall row's singular "1 minute" wording was dead code — the row only fires above the 305s guard, so `minutes` can never floor below 5 | `test_keepalive_doctor.py::test_stall_message_pins_the_first_reachable_minute_count` | `cli/doctor.py` |

### Closed — whole-branch review of `build/gate-decisions` (2026-09-06)

Findings against the gate-decision commits themselves — the S8 wedge reached by routes D1's first
cut left open. Driven through the REAL handlers: the D1 pins above set `st.stopped` structurally,
which is exactly why these routes were not exercised.

| Finding | Pin | Src module(s) |
|---|---|---|
| FABLE-1 D1 un-starved only the `flowing` variant. Driven through the handler, ⌃⌘S also sets `voice_state = "quiet-hold"`, so after the release keep-going stayed gated (speaker None, nothing spoken) and ⌃⌘W inverted into the error tone. The release now lifts `quiet-hold` the way SESSION_END already does for the same departure of the muted speaker. **Scope:** this closes the un-starving for every fleet, and the ⌃⌘W inversion only where ANOTHER session has items for the lifted voice to land on — the quiet-fleet half of the inversion is DELTA-1's row below | `test_dead_stream_voice.py::test_the_muted_speakers_dead_tty_lifts_quiet_hold_and_feeds_the_fleet` + `::test_where_am_i_after_the_recipe_still_speaks_instead_of_error_toning` + `::test_stop_all_survives_the_muted_speakers_dead_tty` (the `stopped-all` carve-out, from the mutation pass) | `daemon/host.py` |
| OPUS-2 the whole-sanction route to the same wedge (⌃⌘W on a dead speaker, then ⌃⌘S) — pre-existing, byte-identical at `c5717f1`. A WHOLE `_deliberate_dead_read` mark kept the release from ever running while the in-lock re-check re-fronted the ordinary pop forever. The mark now expires when its stream is dead AND muted AND its head is ordinary — the exact unprogressable state; a through-mute head (nav's deliberate read) still holds the mark | `test_dead_stream_voice.py::test_the_diagnostic_gesture_then_a_mute_does_not_wedge_the_fleet` + `::test_a_whole_mark_on_a_through_mute_head_survives_the_mute` | `daemon/host.py` |
| DELTA-1 (delta review of the FABLE-1/OPUS-2 commits) FABLE-1's own named symptom survived in the IDLE-FLEET shape: with nothing for the lifted voice to adopt, speaker stays None and ⌃⌘W's idle branch read the dead+muted workspace as unvoiceable and toned — silence from the primary status verb on the commonest morning-after fleet. The idle branch now treats a DEAD muted workspace as cue-addressable (`_pop_held_control_cue` scans every stopped stream before the speaker is resolved, so its cue is voiced with speaker None); a LIVE muted workspace still tones, because ⌃⌘S can still bring it back | `test_dead_stream_voice.py::test_where_am_i_on_a_solo_dead_muted_fleet_speaks_instead_of_toning` + `::test_where_am_i_on_an_idle_fleet_speaks_the_quiet_map_instead_of_toning` + `::test_two_where_am_i_presses_on_an_idle_fleet_both_answer_and_free_the_voice` (the WHOLE mark's expiry made audible — depends on OPUS-2) + the boundary pin `test_chooser.py::test_commit_onto_muted_no_active_reports_via_where_am_i` (live muted still tones; it fails against the broad form of this fix) | `daemon/features/control.py` |

### Open — CONFIRMED live bugs from the seam-bug hunt, not yet fixed

From `HUNT-RESULTS.json` (9 CONFIRMED verdicts out of 18 findings; 5 DOWNGRADED, 1 REFUTED
excluded here — see that file for the full record). Each was independently re-reproduced under a
fresh sacrificial HOME before being marked CONFIRMED. These are **composition/sequencing bugs** —
exactly the class the charter's REASON TO EXIST describes, found by driving real gesture
sequences rather than single-site assertions. Still xfailed (strict) in `tests/test_*_integrity.py`;
BUG-2/BUG-5 and the pile/nav data design are deferred to the Direction 2 spec session (owner
present); BUG-8/12/13 (roster/persistence) were outside the fix wave's commissioned scope.

| Severity | Bug | Owning src module(s) |
|---|---|---|
| High | BUG-2 ⌃⌘S resume promises the dropped pile stays catch-up-reachable; the first post-resume utterance silently buries all of it | `daemon/features/playback.py`, `daemon/host.py`, `history.py`, `session_stream.py` |
| Medium | BUG-5 `aged_out` is structurally unreachable when the frontier is `None` — a never-spoken session's catch-up starts silently mid-pile | `history.py` |
| Medium | BUG-8 An orphan muted stream is invisible and unclearable — boot line names a session ⌃⌘W says doesn't exist, no key can un-mute it | `sessions.py`, `daemon/host.py` (boot-announce path; not confirmed to file:line — mechanism field carried no explicit src cite, inferred from title/repro content) |
| Medium | BUG-12 a content stream the daemon never registered is never auto-voiced | `daemon/host.py`, `daemon/features/lifecycle.py` |
| Low | BUG-13 a history-less roster entry survives the bounded-staleness sweep forever | `daemon/host.py`, `sessions.py` |

---

### 2026-09-07 cancellation ownership follow-up

| Regression | Owning drive | Owning source |
|---|---|---|
| A cancelled ordinary item resurrected after NAV or FLUSH had replaced its queue, either displacing a deliberate dead/muted read or returning superseded speech to playback | `test_dead_stream_voice.py::test_cancelled_old_speech_cannot_replace_a_dead_muted_navigation_read`; `test_concurrency_guards.py::test_stop_then_flush_does_not_resurrect_cancelled_speech` (first/later prompt); foreign-session boundary in `::test_other_sessions_flush_preserves_stop_requeue` | `daemon/host.py`, `queue.py` |

Verified final suite: **2002 passed, 1 skipped, 5 xfailed**. Existing clusters extended;
net three collected cases added. Test-change rationale, base probes, mutation evidence and
runtime verification: [runtime reassessment](docs/superpowers/reviews/2026-09-07-runtime-reassessment.md).

### 2026-09-08 permission request identity follow-up

Existing decision/expiry clusters are extended. Four deterministic guarded-dispatch
cases in `test_decisions_answer.py` reproduce replacement before waiter capture,
including already-answered old requests. All four fail the base with an incorrect
old socket reply. `test_permission_expiry.py` additionally protects the existing
stale-timeout cleanup guard against removing the replacement prompt/history.
Existing exact sentinel assertions gain a pending-object identity assertion; private
waiter calls pass the captured object. No prior behavioral assertion is removed.
Independent review, full suite, red probe and mutation evidence are recorded in the
permission identity review artifact when available.


### 2026-09-08 explicit session source identity (Task 1)

Existing sessions, persistence and dispatch owners extended; no parallel cluster.
`test_daemon_dispatch.py` now drives typed Claude/Codex events through the existing
chokepoint: same-native-ID history/stream/permission isolation, exact orphan adoption,
all eleven native event types, invalid metadata before context/quarantine mutation,
untyped legacy compatibility, typed namespace protection, lifecycle removal and the
optional PING capability. Ordinary PING remains exactly `{"ok": true}`.

TDD base evidence: first Codex foreground incorrectly used the raw UUID; Claude and
Codex prose mixed in the same history; invalid metadata renamed a restored folder;
v1 migration emitted version 1; capability-request PING omitted source support.
All previous assertions remain unchanged; tests are additive. The implementation
uses immutable source values and pure roster adoption after complete v2 validation.
Full-suite/red/mutation gates are owned by the parent integration checkout.

The source-identity mutation follow-up extends these same owners with five cases
for content-before-start workspace metadata and atomic rejection of malformed
roster rows. All five fail the original base; two exact surviving mutants are
killed. No previous tests changed. Full-suite and per-survivor evidence are in
`docs/superpowers/reviews/2026-09-08-source-identity-verification.md`.

### 2026-09-08 mixed-source labels and catch-up routing (Task 2)

Existing owning clusters extended: `test_where_roster`, `test_session_announce`,
`test_chooser`, `test_decisions_answer`, `test_decision_callsign`,
`test_daemon_focus_nav`, `test_spearcon`, `test_catchup_press`, and `test_summarizer`.
The drive tests distinguish same-folder Claude/Codex sessions through registration,
where-am-I, muted chooser preview/commit, permission redirection, crossed navigation,
jump/skip, deferred muted registration and catch-up cues. Unknown rows and a
Claude-only fleet retain their wording; folder basenames and numbers stay unchanged.

The catch-up owner drives a Codex target while Claude owns voice and global summary
configuration: no Claude adapter is invoked. Another drive defers the worker,
changes model and workspace, and verifies the captured source/model and original
slice remain pinned. Existing FakeSummarizer overrides and cancellation/burn owners
remain unchanged. The real spearcon cache owner checks source-aware speech text,
publish keys, hits and pregeneration without a live speech process.

Test-change/tamper audit: existing behavioral assertions are retained verbatim.
Three existing Claude selector tests now pass an explicit Claude SessionSource:
`test_select_summarizer_off_auto_claude` (both auto availability probes),
`test_select_summarizer_explicit_claude_ignores_path_probe`, and
`test_select_summarizer_auto_uses_fallback_resolution`. This restores their original
Claude eligibility precondition under the source-required API; assertions still
require the same adapter or unavailable result. The shared fake spearcon cache
accepts optional source_name in get/pregenerate and records the composed label;
plain-folder requests retain their prior behavior. All other tests are additive.

Initial behavioral red evidence: Codex output was passed to Claude under global
`claude`; the selector received no captured source; all mixed speech cues lacked
harness names; same-folder decision audio reused the ambiguous cache entry.
Independent-review follow-up: lifecycle now sends one explicit (folder, source)
roster batch to the cache. `test_session_announce` drives the real cache while a
voice change lands during the first path lookup, for Claude-only and mixed fleets.
Both variants failed the initial Task 2 checkpoint by omitting frontend from the
warm set; the fixed batch keeps one published snapshot for the complete roster.
The old plain-label pregenerate API still delegates to that same batch behavior.
Tests are additive; the fake cache only gains the explicit batch API.

Focused cluster verification is recorded with the Task 2 checkpoint. Root owns
independent review, final full suite, base red probe and diff-scoped mutation gates.

*This map reflects the audit's projected merge state, not a committed tree, at the time it was
written. Regenerate the file-count/test-count header and the mutation table whenever the
underlying branches change materially.*


### Codex native mapper — 2026-09-08

New owner: `tests/test_codex_adapter.py` (86 unit cases) owns the pure
`adapters/codex.py` translation boundary. Existing `test_hooks_entry.py` remains
the authoritative Claude hook mapper; none of its tests were modified.

Native sequences cover completed/response pairs in both orders, Stop/task_complete
fallbacks, Plan/wrapped finals, turn supersession, Plan-only native questions,
result-before-call suppression, interruption without a result, permissions without
fabricated call IDs, malformed input, snapshot validation and bounded eviction.
Events retain native session/turn identity and a live/history-only disposition.
Pending question identities survive item eviction. Exact state retains 32 turns
and 512 item/call/content keys per turn; the coordinator owns prevention of
ancient start replay through its committed file cursor and hook attachment epoch.
No probabilistic stale-turn filter or daemon playback policy is introduced.

Focused verification: 86 mapper + 34 unchanged Claude hook cases passed under
disposable child HOME with bytecode disabled/cleared; HOME residue was empty.
Initial TDD run: 26 expected failures against inert mapper methods. Additional
sequence tests exposed and then closed result-before-call, pending-question
eviction/restore, and authoritative-start-after-history gaps. Full-suite, base
red-probe and diff-scoped mutation gates belong to the integration controller.

Independent mapper review correction: 24 additional Unicode cases retain the
same owner. Malformed surrogate text/IDs are rejected before event emission or
turn allocation/eviction; Stop/task_complete cannot close a turn on malformed
Unicode fallback. Question descriptions and restored retained strings are
validated too, while valid accented, CJK and emoji text remains unchanged.
TDD reproduced 23 failing malformed-input cases before the correction; focused
mapper plus Claude hooks verification now passes 120 cases with empty child HOME.

### Codex mapper mutation follow-up — 2026-09-08

Extend existing owner `tests/test_codex_adapter.py`; no new suite owner. Added
17 test functions / 60 collected cases and one literal schema-1 snapshot helper;
modified/deleted **zero** pre-existing tests. No production changes. Current
focused run: **146 mapper + 34 unchanged Claude hook = 180 passed**, disposable
HOME empty, bytecode disabled and checkout caches cleared before/after.

The original base `4eae2f9` → mapper `1fcb0db` house gate reported 436 killed,
101 survived, zero timeouts (537 total). Base red-probe fails because this new
adapter API/module does not exist there; it does not independently prove the
new behavior. Every original survivor patch was then replayed against a disposable
checkout carrying these tests: **85 killed, 16 equivalent/incidental survivors**.
Production source in the implementation checkout was never mutated. Individual
assertion failures supply behavioral red evidence; final focused tests supply
green. The integration controller owns the final full house mutation rerun.

The added coverage tests independent sources because aggregating both sides of a
hook/record pair can conceal a missing fallback. It also covers actual 32-turn /
512-key eviction behavior, native mode retention, complete text/plan content,
question completion reasons, summary privacy, and prior schema-1 snapshot replay.
Persisted-key tests use a literal saved-state fixture, preventing a writer and
reader changing format together from hiding incompatible restore behavior.

Evidence: `/private/tmp/sonari-mapper-survivor-followup/results.json`,
`baseline.log`, and `mutant-<id>.log`; original full population is retained at
`/private/tmp/sonari-mapper-gates-20260908/orchestrator.log`. All per-mutant runs
used fresh disposable HOME with empty residue checked before removing that HOME.

Every original survivor ID is accounted for below. Test names refer to the
existing `test_codex_adapter.py` owner.

| Mutant IDs | Killed by behavior / test |
|---|---|
| 1 | 33rd turn eviction while preserving live turn: `test_33rd_turn_evicts_oldest_but_preserves_current_live_turn` |
| 3, 133, 140, 144 | Exact oldest-unprotected item eviction: `test_item_retention_keeps_512_keys_and_evicts_oldest_unprotected_identity` |
| 5, 200, 210, 211, 338 | Restore prior schema and suppress retained item/tool/final/plan replay: `test_schema_one_retained_identity_fixture_suppresses_replay` |
| 20 | Reject empty/non-list questions without consuming call: `test_nonlist_or_empty_question_set_does_not_consume_call` |
| 58, 423, 424, 425, 427, 428, 430, 431, 432 | Each assistant source independently emits complete multi-block content: `test_each_message_source_emits_multiblock_content_without_its_pair` |
| 64, 69, 192 | Preserve partial/nested/commentary markup: `test_partial_nested_or_commentary_plan_markup_remains_ordinary_prose` |
| 65, 409, 411, 412, 413 | Each native/wrapped plan independently emits full plan: `test_each_plan_source_preserves_complete_plan_without_its_pair` |
| 71, 72 | Reject malformed Unicode paths before consuming identity: `test_malformed_unicode_path_is_rejected_even_with_valid_description` |
| 78, 79, 80, 81, 82, 83, 84, 85, 86, 87, 88, 89, 90, 91, 92, 93, 94, 96, 97 | Command/path privacy and speakable summaries: `test_tool_summary_is_speakable_and_does_not_expose_full_command_or_path` |
| 151, 152, 153, 155, 156, 157, 158, 535 | Hook-first mode resolution, duplicate stability, restore and live correlation: `test_task_started_supplies_missing_hook_mode_and_retains_it_on_duplicates` |
| 167, 257, 284, 303, 318, 319, 320, 322, 399, 446 | Each completion source independently closes with semantic reason: `test_each_question_completion_source_independently_closes_matching_question` |
| 178 | Native Default cannot become Plan via duplicate start: `test_native_default_start_cannot_be_reclassified_by_duplicate_plan_start` |
| 243, 274, 311 | Unknown-turn control/question inputs are safe noops: `test_unknown_turn_control_and_questions_are_noops` |
| 383, 386, 387, 389 | Context model retained and Default mode suppresses picker: `test_turn_context_default_mode_and_model_survive_snapshot_restore` |
| 408, 439, 445 | Lookalike unrelated records cannot emit or consume identity: `test_unrelated_record_with_valid_lookalike_payload_does_not_emit_or_consume_identity` |
| 468, 473, 478, 513, 517, 532 | Restore rejects malformed bounds/identity/pending lifecycle: `test_restore_rejects_invalid_bounds_identity_and_pending_lifecycle` |
| 470 | Empty snapshot can restore and start: `test_empty_schema_one_snapshot_can_restore_and_accept_first_native_start` |

Equivalent / incidental survivors (no error-prose assertions added):

| Mutant IDs | Justification |
|---|---|
| 95 | `rsplit('/', 1)[-1]` versus maxsplit 2 returns the same final component for every string, including paths without separators. |
| 165 | Replacing `events += finish(...)` with assignment is equivalent here: `events` is freshly empty and has not received any prior event. |
| 206 | `content_key` initially `None` versus empty string: both are falsy, both skip membership/remember branches, and finals overwrite either sentinel before use. |
| 352 | Removing the `session_meta` early return still reaches the record-type dispatch's unconditional unknown-type return, before any turn allocation or emission. |
| 99 | Only constructor ValueError wording changes; exception type and validation behavior remain identical. |
| 460 | Only schema-validation ValueError wording changes. |
| 469 | Only turns-validation ValueError wording changes. |
| 475 | Only current-turn-validation ValueError wording changes. |
| 479 | Only individual-turn-validation ValueError wording changes. |
| 486 | Only turn-field-validation ValueError wording changes. |
| 494 | Only turn-status-validation ValueError wording changes. |
| 499 | Only turn-mode-validation ValueError wording changes. |
| 505 | Only model-validation ValueError wording changes. |
| 514 | Only deduplication-state-validation ValueError wording changes. |
| 520 | Only multiple-live-turn-validation ValueError wording changes. |
| 534 | Only pending-question-validation ValueError wording changes. |


### 2026-09-08 routing mutation gap closeout

Existing owners extended only: `test_decisions_answer.py`, `test_persistence.py`,
and `test_summarizer.py`. Three added test functions collect five cases; no existing
functions or assertions changed or were deleted. Production source is unchanged.
The audible permission/restore cases distinguish missing-folder legacy fallback
from known Codex source labels; the summarizer case preserves a captured unknown
provenance snapshot after live Claude identity adoption.

Exact replay closes remaining IDs **12, 14, 27, 29, 44, 46**. ID **60** is equivalent:
changing the explicit off comparison cannot enter the subsequent claude/auto branch;
off and the mutant's sentinel both return None without probing or spawning. With
root's earlier expanded-owner kills, the original 64-mutant scope is **63 killed,
1 justified equivalent**. No new tests were manufactured to kill the equivalent.

Fresh verification: changed owners 91 passed; measured expanded 20-owner list
408 passed; source identity owners 161 passed (159 prior + two new persistence
cases). Original `b02554b` probe: three new-feature cases fail; the two legacy
fallback cases pass and are explicitly marked `red-probe: characterization`.
Their exact mutant failures supply the depth proof. Every test run used a fresh
disposable HOME, empty inspected residue, disabled/cleared bytecode and inert
backends. Per-ID evidence and limitations are in
`docs/superpowers/reviews/2026-09-08-routing-mutation-gap-closeout.md`.


### 2026-09-08 native Codex packaging and setup

Existing hook/bin, client, manifest, install-summary, CLI doctor and catch-up owners
are extended. The legacy pure Claude mapper and its original expected messages stay
unchanged; `typed_claude_event` adds source metadata at the emitting boundary, including
the first foreground message. Native bin tests cover exact pre-start stat watermarks,
explicit source despite inherited Claude variables, missing files, synchronous ACK
waits, permission allow/deny/null/timeout stdout, capture naming and malformed arguments.
Client tests own the old/partial capability fallback. Native manifest structure stays
in `test_hooks_json`; migrated command files remain part of that contract.

New owner `test_codex_setup.py` covers the small supported-CLI configuration boundary:
installed/enabled listing, effective features, hooks-only enablement, optional absent
or unverifiable CLI, and refusal to enable disabled plugins. No live CLI is discovered
by tests: the conftest seam disables default discovery; these tests inject a runner.
`test_install_summary` owns bounded clock/sleep readiness and one final verdict after
the wait. `test_cli_doctor` distinguishes old-but-reachable daemons, Codex-only and
Claude-only installations, optional unverified Codex, and capture degradation without
claiming terminal death. `test_catchup_press` freezes Codex model/auth-root before a
deferred worker while Claude owns the voice.

Test tamper audit: original behavioral assertions are retained. The existing subprocess
hook helper now accepts an argv list as well as its old single event; its fake client
adds an explicit capability seam. `test_cli_install` stubs readiness in its existing
install-mechanics fixture because the dedicated summary owner drives readiness. Global
test discovery of Codex is disabled so install/doctor regressions never touch real
configuration. Version expectations move together to the candidate 0.13.0.

TDD evidence: initial new source/envelope tests failed on missing metadata and absent
Codex emissions; native manifest and narrator selection failed before wiring; setup,
readiness and old-daemon doctor tests failed before their implementation. The optional
unverified-Codex tests subsequently caught and closed a Claude-only startup regression.
Focused combined cluster: **163 passed**. Separate client socket owner: **3 passed**
outside the network sandbox under disposable HOME/CODEX_HOME (the first sandboxed run
could not bind loopback). Install/doctor regression cluster: **92 passed** before the
final additive optional-harness fixes. HOME residue and bytecode inspections were empty.
The controller owns independent review, full suite, base red probes, mutation gates,
native plugin execution/command migration verification and final installation.

Packaging review corrections extend the existing client, install-summary and doctor
owners. The socket fake advances a shared monotonic clock while obeying each socket
timeout; real transport authentication, request framing and reply parsing remain in
the drive. Four deadline cases cover cumulative connect/auth/request/receive work and
dribbling replies; on-time capability and 120-second permission replies retain their
success paths. Startup rejects late success and bounds the real capability exchange.
Doctor cases cover absent, failed and malformed capture status, exact boolean/count
types, valid idle, active counts and initial degraded capture with zero attachments.

Review test audit: the Codex-only doctor fixture now includes a valid idle status;
all its prior assertions remain. The global isolation fixture tolerates only the exact
absence of `sonari.codex_setup`, so source-only base probes reach feature behavior.
An isolated baseline selection now has two feature failures (missing typed Claude
entrypoint and no explicit Codex emission), one unchanged hook pass and no fixture
errors; the same selection passes all three on head. Deadline TDD produced six
behavioral failures before the fix; doctor TDD produced thirteen. Green verification:
50 client/transport/readiness/bin regressions and 87 doctor/setup/install regressions.
Local socket tests passed after the sandbox's bind restriction was lifted. Every run
used fresh disposable HOME/CODEX_HOME with empty residue and no bytecode. Retained
logs and runner: `/private/tmp/sonari-packaging-fixes-20260908/`. The controller still
owns final independent delta review, house red/mutation/full gates and native integration.


### 2026-09-08 narrator independent-review closeout

Existing Codex summarizer and process-runner owners gain four cases; all old test
files remain exact prefixes and production source is unchanged. Malformed `XXZXX`
refresh timestamps fail before preflight. Three outer-interpreter drives keep a
real OS-pipe syscall blocked through a duplicated helper descriptor after runner
cleanup/reap, proving that each lingering stdin/stdout/stderr helper cannot hold
interpreter shutdown. Parent-held peer release and bounded outer reaping own cleanup.

Exact IDs 93/417/419/420 are assertion-killed, replacing the prior four unresolved
dispositions. Final narrator owners: 97 passed. Combined original 478-mutant scope:
428 assertion kills, 48 individually disposed survivors, 2 confirmed hard timeouts.
No prior assertion changed; every child HOME/CODEX_HOME was disposable and inspected
empty, with bytecode disabled. The narrator mutation report records exact evidence
and helper rationale; independent delta review and final house gates remain root-owned.


### Codex coordinator — historical insertion

Existing `test_history.py` owns explicit complete-message insertion into an assigned
older turn, preserving the open live message and unheard flags, chronological turn
navigation, distinct IDs after restore, and rejection of unassigned turns. Existing
history and persistence cluster: 86 passed under disposable HOME (empty residue).

### Codex coordinator — initial integration

New `test_codex_reader.py` owns real-file capture boundaries, capped metadata-only
bootstrap, split UTF-8/JSONL, identity/truncation rejection, bounded malformed and
oversized record recovery. New `test_codex_coordinator.py` drives the actual lazy
worker through guarded hooks: append capture, Stop deduplication, duplicate Submit,
SessionStart metadata adoption, cancelled permission barriers, assigned old turns,
and both explicit interrupt-audio policies. Existing decision owner extends native
terminal semantics; the source-capability owner's exact expected dictionary gains
`codex_transcript: 1`, preserving its prior source and opt-in assertions.
Focused integrated checkpoint: 173 passed, disposable HOME residue empty. Parent
owns independent review and final red/mutation/full-suite gates.

### Codex coordinator — scheduling, restoration and failure follow-up

The new coordinator owner now has 30 cases; the reader owner has 7. Existing
history/persistence/decision owners retain ownership of their APIs. Added drives
cover fair fixed barriers with queued same-session successors, exact permission
registration publication, cancellation during a stalled announcement, question
call ownership, native Plan/null Stop chimes, external SessionEnd invalidation,
observed truncation/verified rotation, inactive restart/backlog capture, parse and
speech failures, hook-only speech on capture failure (trim wave 2), retained bindings past the mapper window, total partial-buffer
pressure, idle persistence, and shutdown release. Reader bootstrap metadata is
sanitized, durable, and measured in UTF-8 bytes on restore.

New historical message serials preserve an already-open live group and ensure the
next complete live message sorts after late insertion for frontier semantics.
No existing test was weakened. The capability test's exact dictionary gains the
new supported capability; all prior keys and opt-in/ordinary-PING assertions stay.

Final focused command covers reader, coordinator, mapper, unchanged Claude hooks,
history, persistence, dispatch, decisions, permission expiry, answerability and
session announce: **342 passed in 1.57 seconds**. Disposable HOME residue was empty;
checkout bytecode caches were cleared before/after. `git diff --check` passed.
Full suite, house base-red probe, diff-scoped mutation, independent review and real
native integration remain assigned to the parent integration controller.

### Codex coordinator — independent review delta

The reviewer’s four deterministic failures were reproduced against `4467991`.
Existing coordinator/reader owners gain guarded-entry deadline tests for valid and
invalid capture stat, SessionEnd completion-publication ordering, future watermark
shrink before/after a bounded read, and preservation of older-watermark behavior.
Existing `test_voice_state_submit.py` and `test_persistence.py` own native deferred
resume/restore announcements after reset; neither path allocates a second history
turn or repeats a duplicate Submit announcement. All prior assertions remain.

Corrections: `57cd213`, `6f2f5b4`, `ea7bd58`, `cf3b886`. Final focused verification
with the four unchanged reviewer probes: **197 passed in 6.96 seconds**, empty
disposable HOME residue, bytecode disabled/cleared, clean `git diff --check`.
The exact external probe contents were temporarily copied beneath `tests/` so the
owning conftest’s isolation applied, then removed. An earlier external-path run
also passed 197 but created `.sonari/keepalive.wav` only in its disposable HOME;
that residue was inspected before cleanup and is not claimed as an empty run.
Parent owns independent delta review and integration full/red/mutation gates.


### Codex coordinator — native model propagation

Extend the existing coordinator and persistence owners: seven new test functions,
eight cases; zero pre-existing tests or assertions modified/deleted. Guarded hooks
and real worker file reads now pin shared immutable source/context models, current
turn precedence, unknown/invalid model handling, SessionStart without a turn,
bootstrap/duplicate Submit ordering, capture publication failure, and inactive
restore with quarantine retained. Unknown-model behavior is explicitly marked
`red-probe: characterization`.

Against `139c98f`, the eight cases produced **7 failed, 1 characterization passed**
(`/private/tmp/sonari-model-red-bl62axda/base-red.log`). Focused reader, mapper,
coordinator, persistence, sessions, summarizer and catch-up press verification:
**291 passed in 1.91 seconds**. Fresh HOME residue was empty in both runs; bytecode
was disabled and checkout caches cleared. Parent owns independent delta review,
mutation gates and the real packaged-hook narrator-selection replay.

### Codex coordinator — replacement-file model precedence review

Independent review adds one case to the existing coordinator owner: same-path,
new-inode capture opens a newer turn with a model in bootstrap metadata while the
Submit hook omits model. The prior turn's hook observation must not win. The new
case failed on `b2980d8`; after matching preserved hook models to their turn, the
focused cluster (including pending additive mutation pins) passes 337 cases in
1.97 seconds, fresh HOME/CODEX_HOME empty. Exact red/green evidence lives in
`/private/tmp/sonari-coordinator-mutation-loop/test-9bw0vjnh` and `test-dkj88fpo`.
Additional mutation coverage and independent delta review remain pending.

### Existing decision-owner isolation correction

`test_jump_decision_crossed_with_folder_enqueues_folder_cue` now injects the existing
RecordingRaiseService, matching the neighboring raise-target test. Root reproduced
an asynchronous real RaiseService failure that inserted a fallback cue ahead of the
folder cue. Tamper audit: exactly one dependency-injection line added to one existing
test; every pre-existing assertion remains byte-for-byte unchanged. Both owning
folder-cue and raise-target cases pass, fresh HOME/CODEX_HOME empty. Evidence:
`/private/tmp/sonari-coordinator-mutation-loop/test-b75eeh6f` (see run result for the
actual focused invocation; the parent retains the failed baseline log separately).

### Codex coordinator — pending hook model provenance

The independent follow-up found that a turnless SessionStart model still carried
across file replacement. The coordinator owner adds a same/replaced attachment ×
prior open/turnless × omitted/explicit new hook model matrix, a supplied-turn
mismatch case, and a timed-out SessionStart case. The persistence owner tests
same-attachment pending carry after inactive restore, conservative old-snapshot
handling when provenance fields are absent, clearing on turn start, and malformed
provenance rejection before whole-state adoption. No old assertions changed.

Attachment snapshots add `session_model_pending` (boolean, defaults false on old
snapshots) and `session_model_turn_id` (optional valid UUID). Neither duplicates
the canonical model: it remains in immutable SessionSource. These fields survive
same-attachment restore, clear once a turn opens, and reset on file replacement.
A supplied usable turn ID must match; missing/unusable SessionStart IDs retain the
existing turnless lifecycle behavior. Failed/timed-out capture cannot publish them.

Focused pre-fix provenance probe: 7 failed / 8 passed (`test-sxfhf6gr`). Post-fix
owner cluster, including pending mutation pins: 356 passed / 4.08s (`test-ceghnj3l`).
Both fresh HOME/CODEX_HOME residues empty under bytecode-disabled execution;
evidence root `/private/tmp/sonari-coordinator-mutation-loop`. Parent owns renewed
independent review and the added source-field/lifecycle delta mutation coverage.

Same-turn replacement follow-up: a matching `turn_context` in the validated new
attachment now seeds a cloned mapper before the capture commit even when duplicate
Submit emits no turn start. Two coordinator cases preserve queued speech/history
and prove replacement metadata wins without a new hook model, while an explicit
new hook model still wins. Pre-fix: 1 failed / 1 passed (`test-fhfe95xe`).

### Integrated receipt and protocol owner coherence

Coordinator/persistence imports now use `tests.daemon_helpers` consistently so
all fake speakers share the receipt registry. Both existing protocol inventories
add the supported `CODEX_HOOK: codex_hook` entry. Tamper audit: import qualification
only in existing coordinator/persistence tests; two expected dictionaries gain one
supported key each. All old exact-equality, uniqueness and receipt assertions stay.
Final mutation owner verification includes receipt and protocol owners.

### Bootstrap JSONL boundary correction discovered during mutation closure

One new reader regression showed that a malformed LF-delimited line containing a
carriage return could donate a valid-looking JSON suffix to bootstrap metadata.
Bootstrap now splits only on LF, matching incremental-reader record semantics;
incomplete captured tails remain excluded. This prevents fabricated turn/model
metadata from a malformed record. Red: 1 failed / 38 passed (`test-54pwjy9v`);
reader/coordinator/persistence green: 185 passed / 3.38s (`test-l46bvs2t`), fresh
HOME/CODEX_HOME empty. Evidence root is the existing mutation-loop directory.
The removed per-segment continuation mutant is obsolete; independent source-delta
review/mutation is assigned to the parent, not claimed covered by that old mutant.


Packaging mutation followup (base `81278f8`) extends seven existing owners with
19 test functions / 36 cases; old files remain exact byte prefixes with all 289
pre-existing assertions retained. Cases deepen setup CLI boundaries, optional
harness health, exact native envelope/capture identity, bounded readiness,
configuration-failure reporting and authenticated capability framing. No source
changes or new owners. Final focused verification: 239 passed plus 3 separately
isolated socket passes. All 85 original nonkills were replayed: 55 behavioral test kills,
30 per-ID justified survivors; original 314-mutant accounting becomes 284 killed
and 30 survivors. Both prior timeout IDs are deterministic deadline/polling
assertion kills, not claimed real-clock hard hangs. Cadence, diagnostic prose and
unused-default survivors are qualified individually in
`docs/superpowers/reviews/2026-09-08-packaging-mutation-followup.md`. Every run had
fresh HOME/CODEX_HOME, inert Codex discovery and empty residue/bytecode inspections.
The controller retains final house/full/integration and independent-review ownership.

Packaging full-suite hermeticity correction extends the existing paths/hooks
owners with four cases: the canonical default Codex home, shared-path fallback
for absent/empty CODEX_HOME, and an explicit relative override captured as an
absolute immutable attachment value. `paths.DEFAULT_CODEX_HOME` is repointed by
`tests/_isolation.py`; hooks read it live from the shared module. No hermeticity
guard is allowlisted or weakened. TDD against `e390378` source: three new cases
and the existing independent-home guard failed, while the explicit override
characterization passed. After the fix, 103 paths/hooks/bin/isolation cases
passed. Fresh HOME/CODEX_HOME and bytecode inspections were empty. Logs:
`/private/tmp/sonari-packaging-fixes-20260908/centralized-codex-home-{red,green}.log`.
The controller owns the small source delta mutation pass and integrated suite.

House source-only red exposed that the first production-default path test could
inherit a fixture-invented attribute: importlib.reload retains names absent from
the base source. The new test now pins DEFAULT_CODEX_HOME through a fresh child
import, with its own empty HOME/CODEX_HOME and residue checks before cleanup.
The earlier pre-fixture TDD red did not establish source-only base authenticity.
Corrected source-only `e390378` plus all head fixtures: three failures and one
explicit-override characterization pass; current six-owner cluster: 103 passed.
Logs are `centralized-codex-home-child-{red,green}.log` in the same evidence root.
All assertions predating this paths correction remain unchanged.


### Coordinator mutation closure owners (2026-09-08)

Extend the existing coordinator, reader, history, decisions-answer and persistence
owners: 68 new test functions (42/18/3/3/2 respectively), no new test owner. These
exercise exact queue/byte/record/buffer caps, yielding and same-session ordering,
immutable snapshots, deadline fallback, malformed-record recovery, native model
provenance, historical/live speech separation and persistence rejection. Existing
receipt/protocol owners remain in the final green selection. Focused verification:
292 passed, fresh HOME/CODEX_HOME empty, bytecode disabled and cleared;
`/private/tmp/sonari-coordinator-mutation-loop/test-gep1b8_f`.

Tamper audit: zero deleted functions or assertions. Two existing coordinator tests
are strengthened with one additional assertion each: exact published session key,
and no orphan decision speech after registration times out. All previous asserts
and setups remain unchanged. The earlier receipt import/protocol inventory and
RecordingRaiseService injection audits remain recorded above.

Red-probe: characterization. Several boundary pins intentionally describe behavior
already correct at the initial coordinator checkpoint; their depth comes from
exact original-house mutant replay, not a fabricated base failure. Original and
later source cohorts retain separate per-ID matrices in the mutation evidence.

Closure review followup: extend the same owners with three cases for End ACK
publication before a later poll, restored completion silence, and metadata windows
containing only an unfinished record. Exact originals 201/480/753 fail these pins.
Strengthen the existing external-End cancellation test by waiting for the in-flight
worker step before stopping; originals603/604 now fail instead of being hidden by
cleanup. Three tests park idle polling before their initial hook, eliminating
confirmed setup races without changing any assertion. This includes the existing
model/history staging test and two new mutation cases. Original30/563/694 cosmetic
mutants had noncausal timing failures; retained clean reruns correct them to
survivors, not kills. Final focused owners:295 passed in3.92s, empty homes,
`/private/tmp/sonari-coordinator-mutation-loop/test-to5x6p5h`.
Tamper audit: three new functions, zero deleted assertions/functions; one added
completion wait and three moved dependency-injection lines only.

### Approved native Escape speech policy — 2026-09-08

Extend existing `test_codex_coordinator.py` with one two-case test of the shipped
default, without overriding the policy seam. Real native hooks/file capture enqueue
two paragraphs, then Interrupt clears that session's queue and cancels its current
speech only when it owns playback. Other-session current/queued speech and native
history remain intact. Existing explicit True/False policy cases are unchanged.

TDD base `a83a055`: both cases fail because queued native speech remains
(`/private/tmp/sonari-coordinator-mutation-loop/test-whxmb0_b`). Minimal source
change sets constructor default `interrupt_audio=True` and removes the obsolete
pending-choice comment. Focused coordinator/mapper/history/submit owners:
302 passed in3.68s (`test-l278_z5h`), disposable HOME/CODEX_HOME empty and bytecode
disabled/cleared. Tamper audit: one added function/two cases; zero modified/deleted
pre-existing tests or assertions. Integration controller owns the small diff-scoped
mutation gate and final installation; this change writes no live configuration.

### Restore-health schema compatibility — 2026-09-08

Extend the existing `test_doctor_restore_health.py` diagnostic owner with two
regressions: readable version 1 is healthy without rewriting state, and floating
version 2.0 is rejected just as the loader rejects it. Extend the existing
`test_persistence.py` owner with 13 characterization cases for the unchanged
loader contract: only exact integers 1 and 2 are accepted; loading preserves file
bytes. No prior test or assertion changed. Doctor and StateStore now share
`persistence.is_supported_state_version`; persistence, retention, and version
metadata behavior remain unchanged.

TDD against `8a092ff`: 2 diagnostic assertion failures, 88 passes. A second fresh
source-only base archive with all current tests/fixtures reproduces the same
2 failures and 88 passes. The 13 loader cases intentionally pass base; they pin
the behavior being shared, not a new loader feature. Fixed focused owners
(`test_doctor_restore_health.py`, `test_persistence.py`, `test_cli_doctor.py`,
`test_doctor_no_side_effects.py`, `test_install_summary.py`): 165 passed in 0.80s.
Every run used disposable HOME/CODEX_HOME, disabled bytecode, and inspected empty
homes/bytecode before cleanup. Evidence:
`/private/tmp/sonari-packaging-fixes-20260908/restore-health-{red,green}.log` and
`restore-health-source-base-red.{log,json}`. Controller owns the two-file mutation
gate, independent review, and any live refresh.

Restore-health follow-up: the house pass killed9 of10 mutations, leaving one
cosmetic diagnostic-prefix mutation. An additive assertion now protects the
reported unsupported value and prefix. `test_manifests.py` updates only its
version constant to0.13.1; all pre-existing assertions remain unchanged. The
seven affected release owners pass223 cases in0.95s, with empty disposable homes
and no bytecode (`sonari-patch-release-check-k6q1bxmd`). Exact saved mutation2 now fails the added prefix assertion: effective10/10
killed, no survivor/timeout. Independent final metadata/test audit is clean;
all35 previous assertions in the final two owners remain. Independent175 owner
cases passed in0.84s. Evidence: `sonari-restore-health-gates-20260908/` and
`sonari-release-delta-independent-yydxv072/`.

### Native automatic approval ownership — 2026-09-11

Existing adapter, reader, coordinator and persistence owners gain additive cases
for native `approvals_reviewer` provenance, immediate hook abstention, manual
allow/deny, invalid/absent/other-turn policy, file replacement and delayed restore.
No pre-existing tests or assertions change. The native mapper persists the optional
reviewer field per turn without a schema bump; old snapshots default to unknown.
Unknown voice/reviewer metadata recovers independently at the saved reader scan,
retaining the reviewed delayed-hook correction in `18adfce`. (Recovery of 0.13.0/0.13.1 snapshots retired in trim wave 2; the `legacy` rows are gone.)

The installed Codex 0.153.4 probe proves that PermissionRequest hooks run before
native automatic review: an intentionally held hook prevents the reviewer request;
review begins about 50 ms after the hook abstains. Valid synthetic allow executes
a harmless marker, deny yields native rejection, and manual mode keeps hook approval.
The fixed packaged candidate passes all three scenarios without any automatic
permission speech, pending decision or expiry cue. This is native-owned review;
Sonari never emits an allow decision for an automatic-review request.

Evidence root `/private/tmp/sonari-auto-approval-evidence/`: initial owner red
`tests-gq9kuoh0` (13 failed / 31 passed), persistence red `tests-gy5lvgpk`
(2 failed); delayed-restore integration red `tests-_16u8tki` (2 failed / 4 passed).
Focused final green `tests-dst4wdnk`: 557 passed in 4.65 s. Native ordering
`run-m68hg6s9`: 3 passed; fixed packaged native `run-6t97kuuf`: 3 passed in 19.76 s.
All children use disposable HOME/CODEX_HOME, scrub credentials and disable bytecode;
outer homes remain empty and native disposable state contains no auth.json.
Root owns source-only red/mutation gates, independent review, integration and install.

Approval restore follow-up adds four behavioral cross-field negative controls in
`test_persistence.py`: recovering an unknown reviewer cannot change known voice,
and recovering unknown voice cannot change a known auto/manual reviewer, even
when bounded file metadata differs. Assertions drive prose queueing and permission
ownership after restoration. Source is unchanged; these are characterization
pins for the per-field recovery guard. Final focused selection: 561 passed in
4.71 s (`tests-mupio9bq`), empty disposable homes and no bytecode. (Recovery of 0.13.0/0.13.1 snapshots retired in trim wave 2; the `legacy` rows are gone.)

### Trim wave 2 — 2026-10-03

Plan `docs/superpowers/plans/2026-10-03-sonari-trim-wave-2.md`. Every task extends an
existing owner; no new test file.

- **1a — Codex catch-up narrator removed.** `codex_summarizer.py` and its owner
  `test_codex_summarizer.py` (21 functions / 49 cases) deleted together; the
  `SessionSource.model` provenance, `codex_home` auth-root plumbing and
  `DEFAULT_CODEX_HOME` (plus its `tests/_isolation.py` repoint) go with it. Extended:
  `test_summarizer.py` (+2: module absent, Codex source always digests),
  `test_sessions.py` (+1: no `model` field), `test_hooks_entry.py` (+1: envelope carries
  no auth root), `test_codex_coordinator.py` (+1: a home-less envelope is accepted).
  Deleted as pins of retired surfaces: 14 coordinator model/auth-root tests, 5
  persistence model-provenance tests (10 cases), the narrator selection test, the
  catch-up auth-root capture test, two hooks_entry auth-home tests and the paths
  `DEFAULT_CODEX_HOME` test. Tamper audit: "a Codex source never reaches Claude" survives
  in `test_selector_never_routes_codex_or_unknown_to_claude` + the new digest pin;
  "the source captured at press is what the selector sees" in the renamed
  `test_catchup_captures_target_source_before_worker_and_later_focus_change`;
  "voice-suppressed output still reaches a manual catch-up" in the rewritten
  `test_native_voice_manual_catchup_digests_unheard_history` (digest instead of
  narrator); staging-failure atomicity in
  `test_history_stage_failure_after_one_record_preserves_preexisting_history`; the
  mapper's retained per-turn `model` key in `test_codex_adapter.py` (untouched).
  Both incidental halves lost with the model pins are owned again after review: a
  same-turn file replacement leaves the queue and `current_turn` unchanged
  (`test_native_voice_replacement_uses_matching_turn_context` now asserts both; a fresh
  mapper on replacement fails it on `current_turn == 2` — the queue is empty at that point
  in both rows, so `current_turn` carries the teeth), and a timed-out SessionStart
  publishes no attachment (the 1g review pins below).
- **1b — 0.13.0/0.13.1 snapshot recovery and `legacy_history` removed.** Extended:
  `test_persistence.py` (+1: `test_legacy_snapshot_flags_stay_unknown_after_activation`
  — a flag-less snapshot activates with both flags unknown, so fresh prose is queued and
  a permission registers a pending decision), `test_sessions.py` (+1: no
  `legacy_history` field; a stray key is ignored on load). Deleted:
  `test_native_restore_recovers_one_unknown_field_without_overwriting_other_known_policy`
  (4 cases — its whole subject was per-field recovery). Rewritten: the voice-restore test
  loses its `outside_window` axis and is renamed
  `…_keeps_persisted_voice_flag_and_never_recovers_legacy_flags` (legacy rows now expect
  normal speech; its file-wide red-probe marker comment is reworded as plain prose); the
  delayed-watermark, reviewer-inactive (renamed `…_keeps_persisted_reviewer_policy`) and
  reviewer-saved-scan tests lose their `legacy` rows, the `legacy=False` rows kept
  verbatim; two malformed-v2 params that only the `legacy_history` field made invalid are
  removed; `legacy_history` round-trip asserts leave `test_sessions.py`,
  `test_persistence.py` and `test_daemon_dispatch.py`. Tamper audit: the `legacy=True`
  rows pinned recovery of flags 0.13.0/0.13.1 did not persist — replaced by the explicit
  "stays unknown" pin; `legacy_history` was never read in `src/`, so only round-trip pins
  were lost.
- **1c — dead `CODEX_HOOK` registry path removed** (`on_codex_hook`, the `__codex_work__`
  sentinel round-trip, `handle_message`'s CODEX_HOOK branch, `_apply_codex_message`).
  Extended: `test_daemon_registry.py` (+1: no CODEX_HOOK handler even after a daemon is
  built — order-independent now that no handler exists anywhere, which lifts wave 1's
  "never assert CODEX_HOOK presence/absence" rule) and `test_codex_coordinator.py` (+1:
  `handle_message` never routes a codex hook to the coordinator). `UNROUTED` stays exactly
  `{CODEX_HOOK}`; its comment and the routed-type test's docstring are reworded to the new
  fact. Tamper audit: no pre-existing test deleted or weakened.
- **1d — the Codex worker sleeps while no attachment is active.** Extended:
  `test_codex_coordinator.py` (+1 function / +2 cases:
  `test_worker_sleeps_without_an_active_attachment_wakes_on_a_hook_and_stops_promptly`,
  rows `session_end` and `degraded`). It drives the real worker: after the only attachment
  departs (SessionEnd) or degrades (header mismatch), `_poll_one` is never called again
  (red at base: 6 polls in 200 ms); a later hook wakes it and is answered `{'ok': True}`;
  a second SessionEnd returns it to sleep, and `stop(); join(.5)` from inside that untimed
  wait terminates the thread — this last phase is the shutdown-cannot-hang pin (verified
  by hand: dropping `notify_all()` from `stop()` fails both rows on "stop() did not wake
  the untimed wait"). The attached-state 25 ms shape is unchanged and its pin
  `test_idle_worker_does_not_spin_when_no_hooks_or_file_changes` is unedited (file now 87
  functions). Tamper audit: nothing deleted or rewritten.
- **1e — only Codex hooks run the capability ping.** Extended:
  `test_sonari_hook_bin.py` (+1: `test_claude_hook_sends_without_a_capability_ping` — a
  Claude `Stop` under `SONARI_FAKE_OLD=1`, where the fake client's `supports_hooks` answers
  False, still logs exactly one `turn_done` earcon; red at base because the gate returned
  before any send). The Codex pin `test_codex_incompatible_daemon_sends_no_typed_event`
  is unedited; `client.supports_hooks` itself stays (install's `wait_for_daemon`,
  `test_client_send.py`, `test_install_summary.py`). The three-file row above is
  re-measured at 26 `def test_` (it said 19 before this wave). Tamper audit: nothing
  deleted or rewritten.
- **1f — restore drops one bad row alone instead of booting empty.** Extended:
  `test_persistence.py` (+2 functions / +4 cases:
  `test_restore_drops_one_malformed_roster_row_and_keeps_every_other_pile` and
  `test_restore_drops_one_bad_codex_attachment_and_keeps_the_claude_pile_and_the_codex_row`,
  rows `bad_binding`, `not_a_dict` (TypeError) and `missing_mapper` (KeyError)). A bad
  roster row drops its whole session (roster, pile, stream, attachment — an orphaned
  pile would reject the session's next hook as an "unbound legacy pile"); a bad
  attachment drops alone and the next hook re-attaches. Both log a `sonari[restore]:
  dropped …` line to stderr; no doctor-visible detail (plan D5). Rewritten (tamper
  audit — the retired claim is exactly "a bad row aborts the whole restore"):
  `…_restores_none_of_candidate_state` → `test_source_malformed_v2_drops_only_that_session`
  and `…_does_not_partially_restore` → `test_source_v2_bad_roster_field_drops_that_row_alone`
  (the bad session is still absent from roster, history and streams; `_next_id` is now
  the file's; `history is original_history` becomes `history.session_ids() == []`);
  `…_duplicate_v2_binding_rejects_entire_restore` →
  `test_source_duplicate_v2_binding_drops_the_later_row` (first row wins with its
  stopped stream); `…_invalid_attachment_rejects_entire_restore_before_adoption` →
  `test_codex_invalid_attachment_drops_only_that_attachment` (no attachment adopted,
  the row kept). History-entry/stream/`next_id` shape faults stay all-or-nothing,
  `test_restore_fails_open_to_empty_on_malformed_inner_shape` unedited.
- **1g — hook-carried Codex events still speak when rollout capture fails.** Extended:
  `test_codex_coordinator.py` (+4 functions / +6 cases, file now 91 functions):
  `test_hook_carried_permission_speaks_and_answers_when_capture_fails` and
  `test_hook_carried_tool_and_stop_final_speak_when_capture_fails` (rows `missing` — a
  stale stat of a vanished file, then stat-less hooks — and `header` — the file names
  another session), `test_capture_failed_mid_turn_first_hook_registers_once_and_speaks_nothing`
  and `test_degraded_attachment_recovers_turn_state_when_the_file_comes_back`. Real
  `RolloutReader`, nothing mocked on the mapper; the permission is answered through
  `answer_permission` and the socket waiter gets `{'decision': 'allow'}`; the tool test
  also pins that later hook-only hooks do not re-take the workspace. Rewritten (tamper
  audit): `test_wrong_header_does_not_register_or_unquarantine` →
  `test_wrong_header_registers_from_the_hook_but_attaches_nothing` (the session is
  registered from the hook's validated `session_id`; nothing is read from the foreign
  file; the outer-key quarantine claim stays owned, unedited, by
  `test_unvalidated_outer_session_cannot_clear_restore_quarantine`);
  `test_initial_capture_failure_is_visible_and_successful_retry_clears_it` (`attached:
  0` → `1`: the degraded placeholder is an attachment; the retry assertions unchanged);
  `test_existing_attachment_missing_capture_size_does_not_read_moving_eof` →
  `…_announces_from_the_hook_without_reading_moving_eof` (retired claim: "a size-less
  permission is silently dropped" — precisely what 1g reverses; the no-read-past-the-
  watermark half is kept as an unchanged-cursor assertion). Unedited and green:
  `test_guarded_permission_deadline_includes_host_lock_wait[True]`,
  `test_existing_attachment_rejects_invalid_capture_watermark`,
  `test_observed_truncation_degrades_and_rotation_recovers_at_hook_boundary`.
  Review pins (+2 functions, file now 93): `test_expired_hook_only_job_registers_and_publishes_nothing`
  owns "an expired hook-only job registers nothing" (deleting `_apply_hook`'s `_valid`
  check fails it 4/4 — the permission deadline tests could not see it, because
  `_register_permission` re-checks), and
  `test_timed_out_file_path_sessionstart_publishes_no_attachment` owns the file path's
  "a timed-out SessionStart publishes no attachment" (deleting `_step`'s first-transaction
  `_valid` check fails it 4/4). Both are characterization pins of existing behaviour.
  Review fix (+1 function, file now 94): the hook-only path also registers a RESTORED
  candidate (inactive, status None) once, so a restored session whose transcript is
  unreadable on its first post-restart hook still gets its terminal identity and restore
  line — `test_restored_attachment_registers_once_from_a_hook_only_first_hook` (red at
  base: no identity; a second stat-less hook keeps SESSION_START at one, and gating on
  `active` alone fails it and the `foreground == 'other'` pin above).
  Review pin (+1 function, file now 95): `test_hook_only_submit_seeds_the_new_turns_review_policy`
  — a hook-only Submit seeds its turn's attach-time metadata, so an `auto_review` turn's
  PermissionRequest abstains (`{'decision': None}`, no pending); replacing the seed call
  with `pass` fails it 3/3. The context sits in the attach-time window because
  `RolloutReader.read()` never grows `metadata`: a turn_context a poll reads before its
  turn's Submit is not seeded on either path (open, owner-facing).
- **2a — unreachable navigation code removed** (`navigation.py`'s `first`/`last`
  targets, `history.last_message`/`nth_last_message`, `SessionManager.should_speak` →
  `is_foreground`). Extended: `test_daemon_nav.py` (+1:
  `test_first_and_last_are_not_nav_targets` — an unknown target reads nothing, keeps the
  cursor and cuts nothing), `test_history.py` (+1: no `last_message` accessors),
  `test_sessions.py` (+1: no `should_speak` chain). Deleted as pins of retired surfaces:
  `test_first_and_last_jump`, `test_nth_last_message_walks_back_through_groups`,
  `test_should_speak_true_only_for_foreground`, `test_should_speak_false_when_no_foreground`
  (`foreground()` stays pinned by `test_set_and_get_foreground` /
  `test_set_foreground_replaces_previous`). Rewritten (tamper audit): `first` used as setup
  or action → `prev` (×5 where a clamp to index 0 is needed) in `test_daemon_nav.py`'s
  clamp, paragraph-step (now `prev`, `next`, `next` — the paragraph subject survives),
  current-turn and both anchored-turn tests, with identical observables;
  `test_codex_coordinator.py`'s one-message nav → `prev`; `test_dead_stream_voice.py`'s two
  dead-workspace nav tests re-derived for ONE `prev` (index 1 of 3: `hist 0` drops out,
  `cancels == 1` stays; the purpose — nav on a dead workspace is voiced, folder cue first,
  the live read cut and not the nav read — survives verbatim). `last_message` oracles →
  a test-local `_last()` built on `to_state()` + `entries_for_message` (whole-session, the
  last entry's `msg_id` — never `message_ids()`, which is current-turn-only) in
  `test_history.py` (three tests renamed off `last_message`) and `test_daemon_phase21.py`;
  `test_permission_expiry.py` uses `entries_for_message(…, message_ids(…)[-1])` (current
  turn). `is_foreground` asserts → `foreground() ==`/`!=` in `test_sessions.py` and
  `test_daemon_control.py`. Row counts above re-measured (sessions 59, history 37, nav row
  ~153 — all three were stale before this wave).
- **2b — one `PreToolUse` registration.** `hooks/hooks.json` keeps only the `''`
  catch-all (the `AskUserQuestion` / `ExitPlanMode` blocks spawned a second hook per
  question/plan). Extended: `test_hooks_json.py` (+1:
  `test_pretooluse_registers_only_the_catch_all`, now 4 functions) and
  `test_hooks_entry.py` (+1:
  `test_question_and_plan_payloads_route_through_the_single_catch_all_to_their_announcements`
  — drives both fixtures through the single registration's event, `typed_claude_event`
  and `make_daemon()` to the `choice`/`plan` earcon and the spoken question/plan; its
  routing half is a characterization pin, green at base, its registration-count half
  red; now 41 functions — the row said 40). Tamper audit: nothing deleted or rewritten.
- **2c — `best_voice()` removed; install prints the configured voice.** The
  `TtsBackend` Protocol member and `MacTtsBackend.best_voice` go together
  (`test_platform_base`'s conformance stays green); `FakeTts.best_voice` goes. Extended:
  `test_macos_tts.py` (the seven `test_best_voice_*` tests replaced by one absence pin,
  `test_tts_backend_has_no_best_voice`; file now 10 functions) and `test_cli_install.py`
  (+1: `test_install_prints_system_default_when_no_voice_is_configured`). Rewritten
  (tamper audit): `test_install_macos_stdout_locks_hotkeyd_and_speechd_lines` drops its
  `best_voice` monkeypatch and pins the configured voice (`save_config({"voice": "Zoe
  (Premium)"})` → `Voice: Zoe (Premium).`), every other line unchanged;
  `test_install_dispatches_through_platform` keeps `assert "Aria" in out` verbatim but now
  gets "Aria" from config instead of the fake TTS (missed by the plan's site list);
  `test_macos_supervisor.py::test_doctor_rows_include_macos_checks` loses a now-raising
  `best_voice` monkeypatch (it never asserted on it). Deleted as pins of a function with
  no speech-path caller: the seven `test_best_voice_*`; the shared `say -v ?` parser
  `_parse_listing` stays pinned by `test_list_voices_returns_all_voice_names`,
  `test_list_voices_returns_empty_list_when_say_errors` and the other `list_voices` /
  `_parse_listing` tests in the same file. Rows re-measured: macOS platform ~72, install
  cluster 32 (both stale before this wave).
- **2d — `/sonari:uninstall` is not model-invocable.** `commands/uninstall.md`'s
  frontmatter gains `disable-model-invocation: true` (`gen_docs.py` reads only
  `description:`, so no generated block changes). Extended: `test_commands.py` (+1:
  `test_uninstall_is_not_model_invocable` — the key is present on uninstall and absent
  on every other shipped verb, so it cannot silently spread to install/doctor). The
  seven-file CLI row re-measured at ~33. Tamper audit: nothing deleted or rewritten.
- **2e — a held chooser holds the voice; previews say ", decision".** `chooser.is_held()`
  (pure, ages the open against `STALE_S` because a stale open is cleared only by the next
  `CHOOSER_*` message) gates keep-going while a speaker exists (plan D6: with speaker None
  the preview itself rides keep-going's bootstrap). `_preview_text` adds `, decision`
  (the `_has_decision` W4 predicate, before `, muted` as in `_entry_clauses`), marked
  "wording provisional, pending owner ear-pass" in-source. Extended: `test_chooser.py`
  (+4, now 43 functions — the row said 38):
  `test_keep_going_holds_the_voice_while_the_chooser_is_held` (red at base: keep-going
  adopted B and spoke its backlog),
  `test_keep_going_resumes_once_the_held_chooser_is_stale` (holds at t=0 and at exactly
  `STALE_S`, adopts past it, `_chooser` still the stale object — red at base on the held
  half), `test_held_chooser_preview_still_voices_when_the_voice_is_idle` (the D6 boundary,
  a characterization pin green at base — added beyond the plan because a hand mutant that
  dropped the `fg is not None` gate survived every existing test; the plan-cited
  `test_preview_falls_back_to_playable_workspace_when_speaker_none` checks only the queue),
  `test_preview_says_decision_when_the_candidate_has_a_pending_decision` (queued decision
  item; pending decision + muted → `2, bravo, decision, muted.`). The plan's two-tick
  wording missed the one-shot chooser hint that A speaks after the first preview — the
  tests tick past it. Hand mutants (mutation gate not runnable in the sandbox): no stale
  aging, `<` for `<=`, no `fg` gate, no guard, no `, decision` clause — all killed.
  Tamper audit: nothing deleted or rewritten.
