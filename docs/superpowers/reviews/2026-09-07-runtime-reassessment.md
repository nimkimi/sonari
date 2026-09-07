# Runtime reassessment — 2026-09-07

Status: reliability checkpoint integrated locally and installed. The owner has now approved a complete Codex CLI integration using Sonari's existing behavior and controls, including commentary and final answers. Implementation may be divided into internal tasks; individual features are not separate product commissions.

## Starting state

- Main: `c5717f1`, version 0.12.0, 82 commits ahead of the local remote-tracking branch.
- Reviewed branch: `build/gate-decisions` at `4320fca`, version 0.12.1, 12 commits above main. Working tree initially clean.
- Installed application: 0.11.1 at `~/.sonari/app`; installation source recorded as the main checkout. Codex has a cached 0.12.0 Claude-shaped plugin enabled.
- Codex CLI: 0.153.4. Isolated mapper probes establish that Stop discards `last_assistant_message`, request_user_input becomes generic tool narration, and Interrupt is ignored.
- Codex scope questions remain open: terminal versus desktop and intermediate commentary versus a final-answer-only first release. These do not block verification of existing reliability work.

## Verification

- Full branch suite in a disposable home, using the repository's autouse isolation and live-home canaries: **1989 passed, 10 failed, 1 skipped, 5 xfailed** in 145.59 seconds. Every failure was localhost socket binding denied by the sandbox, or the resulting server-start timeout. Disposable-home residue: zero. Output: `/private/tmp/sonari-review.5BTdPH/pytest.log`.
- A separate localhost bind probe failed inside the sandbox and succeeded outside it. The unrestricted isolated baseline then passed: **1999 passed, 1 skipped, 5 xfailed**, 63.67 seconds. Output: `/private/tmp/sonari-review.58HGDC/pytest.log`.
- Bytecode was cleared before and after the suite; child processes had bytecode writing disabled. The test runs did not touch the live installation.
- Independent reviewer examined release/selection ordering, read sanctions, global stop preservation, held control cues, through-mute cleanup, status routing, and summary voice behavior.

## Cancellation race corrected

Trigger: B is speaking an ordinary item while C has queued content. Stop B, let B's terminal die, then request B's previous response before the cancelled `Speaker.speak` returns. Navigation clears and replaces B's queue with the requested read. The old speech completion subsequently requeues its ordinary item ahead of that read.

The new `_whole_mark_unprogressable` checks only the queue head. It mistakes the resurrected ordinary item for proof that the whole requested read cannot progress, expires the read sanction, and `_release_dead_speaker` removes the requested through-mute items. The orientation cue is heard, followed by C, while the requested response is never heard.

The reviewer reproduced this with the real Speaker cancel-epoch path and inert process runners, without audio or live-state access. Comparing actual base functions: base wedges with the requested lines still queued; the reviewed head releases the voice but deletes the requested rendering. The stale requeue predates this branch; the new release changes its consequence instead of solving it.

Correction: a queue clear advances its generation. The daemon captures that generation alongside the speech claim under the lock. An interrupted ordinary item may requeue only into the original stream with the original generation. Plain stop preserves the generation; navigation, FLUSH and session teardown invalidate it. Completion uses the retained stream instead of creating a new one through `_stream()`.

Source checkpoint: `5ce1449`; strengthened test checkpoint: `1deefea`. The production change is confined to `queue.py` and the speech claim/completion path in `daemon/host.py`.

## Test evidence and test-change audit

- Extended the existing dead-stream and concurrency drive clusters; no new test file. The new helper uses the real Speaker with an inert process boundary, including real cancellation epochs and termination.
- Both new bug regressions failed against the unchanged source: stale ordinary speech replaced the requested navigation read, and STOP followed by FLUSH resurrected an item.
- Retired `test_reentrant_stop_flush_requeues_item_exactly_once`: it explicitly required resurrection after a new prompt's FLUSH. That contradicted FLUSH's existing superseding behavior. Its replacement preserves sticky stop and unheard/navigable history while requiring cleared playback. A separate foreign-session FLUSH characterization preserves legitimate stop requeue, attribution, ordering and heard-marker cleanup.
- The first mutation pass exposed a coverage gap: replacing every increment with `generation = 1` survived. The STOP/FLUSH drive now covers both the first prompt and a later prompt. The later case failed against that mutant, with no source change needed.
- Final full suite: **2002 passed, 1 skipped, 5 xfailed**, 63.24 seconds. The five pre-existing expected failures remain documented in TEST-MAP's integrity backlog; they are not fixed by this checkpoint.
- House red-probe against `08f8c72`: **2 changed test files checked; both fail on base**. Inspected assertion failures, not merely exit codes. Helpers were copied but not counted as tests. The foreign-FLUSH case is explicitly a characterization.
- Final mutation pass on changed source lines: **8 killed, 3 survived, 0 timed out**, two source files. The three survivors are equivalent: initial revision `0 → 1`, increment `+1 → -1`, and increment `+1 → +2`. Only revision equality is observable; each variant still gives every clear a fresh unbounded integer. No assertions on arbitrary counter values were added. The raw house gate exits 1 for these survivors; this review explicitly justifies them rather than claiming a zero-survivor result.
- Mutation scope was cross-checked against an independent zero-context git diff. Every mutant faced the full suite unless a targeted behavior regression already killed it. Mutations ran in a separate disposable checkout; final source diff was clean. Every test child had a disposable HOME, bytecode disabled, and zero home residue; bytecode was cleared around runs.
- Gate artifacts: `/private/tmp/sonari-gates.GTPEB5/`. The configured `~/.Codex/scripts/` paths do not exist; the actual house scripts used were `~/.claude/scripts/red-probe.sh` and `~/.claude/scripts/mutation-gate.sh`.
- Independent re-review found no remaining important defect in the correction or its replacement tests. The full pending branch was also reviewed before this correction.

## Local integration and runtime alignment

- Squash-integrated the verified branch into main as **`c568f43`**. No push or publication. Existing untracked `drafts/` and `scratchpad/` were untouched; the source worktree remains available as a checkpoint.
- Claude's enabled registry pointed to an actual **0.4.0** cache. Codex used **0.12.0**. Updated both through their supported plugin managers from the local marketplace; both now resolve to **0.12.1**. All **71 runtime source files** in each cache matched main before installation. Existing sessions may retain their loaded plugin version until restarted.
- Ran the explicit main-checkout installer. Installed runtime and install record now report **0.12.1**, with source main and the existing neural Python 3.12 interpreter. All **71 installed runtime source files** match main.
- Confirmed the previous daemon was launchd-managed, PID 59362. Installation replaced it with PID **77545**, and hotkeyd with PID **77549**. The follow-up `sonari doctor --quiet` passed every check: socket, speech-path state, keepalive state, witness, neural voice, helpers, hooks, paths and restore health.
- Config, personal keymap, resolved hotkey map and both helper binaries are unchanged. Existing permission grants are preserved by unchanged helper binaries.
- Recent history was preserved: **400 prior entries** retained. **Six older piles** expired under the existing 24-hour restore policy; this was not a new retention change. The full pre-install state and runtime/settings rollback copies are retained privately at `/Users/Nima.Hakimi/.sonari/backups/20260907-174840-before-0.12.1/`.
- The installer checked health before the new socket became ready and announced a temporary failure despite successful startup. The subsequent independent check was fully green. **Follow-up defect:** wait for bounded startup readiness before producing the install health verdict. Also avoid raw launchctl dumps in normal doctor output. No workaround was added to production code in this checkpoint.
- This verifies installed files, live supervision, connectivity, configuration and restore behavior. It does not constitute an ear assessment or a fresh end-to-end test of every physical shortcut. The Swift helpers and resolved bindings were unchanged.

## Codex continuation: evidence before the next design

The old M0 plan should be reconciled rather than executed wholesale. Codex already loads this plugin's hooks, so a second registration path would risk duplicate ingestion. Harness identity must be present at first registration, not supplied after SET_FOREGROUND has already created a session. The session-key contract must distinguish harness identity from Codex subagent identity. Unknown harnesses must not inherit Claude permission-answering behavior or silently invoke Claude for summaries.

Current Codex rollouts expose completed assistant commentary/final messages with IDs and phases, plus matching item-completed events. This supports a passive completed-message reader if in-turn narration is required, but the documented transcript format is unstable. Native Stop provides a final-answer fallback. A disposable timing/deduplication probe should precede any watcher implementation; the older newest-file/agent_message assumptions are stale.

Owner scope is settled: **Codex terminal CLI, complete existing Sonari experience, including commentary and final answers**. Shared speech/history/navigation/chooser/catch-up and permission controls should work together. Questions and plans retain the existing advisory readout plus native harness interaction; this does not reopen the prior exclusion of machine-answering questions/plans. Existing no-driver/no-PTY-ingestion constraints remain. Feature removals still draw from the existing Anatomy map and owner decisions; no keep/cut decisions have been inferred from missing usage data.
