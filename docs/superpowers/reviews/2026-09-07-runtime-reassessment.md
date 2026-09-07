# Runtime reassessment — 2026-09-07

Status: in progress. User authorized starting the continuation strategy and critically improving earlier solutions. This record covers the current reliability checkpoint, before Codex implementation.

## Starting state

- Main: `c5717f1`, version 0.12.0, 82 commits ahead of the local remote-tracking branch.
- Reviewed branch: `build/gate-decisions` at `4320fca`, version 0.12.1, 12 commits above main. Working tree initially clean.
- Installed application: 0.11.1 at `~/.sonari/app`; installation source recorded as the main checkout. Codex has a cached 0.12.0 Claude-shaped plugin enabled.
- Codex CLI: 0.153.4. Isolated mapper probes establish that Stop discards `last_assistant_message`, request_user_input becomes generic tool narration, and Interrupt is ignored.
- Codex scope questions remain open: terminal versus desktop and intermediate commentary versus a final-answer-only first release. These do not block verification of existing reliability work.

## Verification so far

- Full branch suite in a disposable home, using the repository's autouse isolation and live-home canaries: **1989 passed, 10 failed, 1 skipped, 5 xfailed** in 145.59 seconds. Every failure was localhost socket binding denied by the sandbox, or the resulting server-start timeout. Disposable-home residue: zero. Output: `/private/tmp/sonari-review.5BTdPH/pytest.log`.
- A separate localhost bind probe failed inside the sandbox and succeeded outside it. Full suite rerun with that restriction lifted is pending. This is not yet a passing baseline.
- Bytecode was cleared before and after the suite; child processes had bytecode writing disabled. No live installation change.
- Independent reviewer examined release/selection ordering, read sanctions, global stop preservation, held control cues, through-mute cleanup, status routing, and summary voice behavior.

## Confirmed unresolved cancellation race

Trigger: B is speaking an ordinary item while C has queued content. Stop B, let B's terminal die, then request B's previous response before the cancelled `Speaker.speak` returns. Navigation clears and replaces B's queue with the requested read. The old speech completion subsequently requeues its ordinary item ahead of that read.

The new `_whole_mark_unprogressable` checks only the queue head. It mistakes the resurrected ordinary item for proof that the whole requested read cannot progress, expires the read sanction, and `_release_dead_speaker` removes the requested through-mute items. The orientation cue is heard, followed by C, while the requested response is never heard.

The reviewer reproduced this with the real Speaker cancel-epoch path and inert process runners, without audio or live-state access. Comparing actual base functions: base wedges with the requested lines still queued; the reviewed head releases the voice but deletes the requested rendering. The stale requeue predates this branch; the new release changes its consequence instead of solving it.

Correction scope: prevent an obsolete in-flight item from re-entering a queue that an intervening operation has replaced. Preserve intentional stop-only requeue, unread transcript history, global stop behavior, and a complete deliberate muted replay. Do not merely loosen the dead-read predicate and restore the old wedge. Prefer an existing ownership mechanism if it suffices; otherwise use a small queue invalidation mechanism with behavior tests.

## Next work

1. Establish the unrestricted isolated-suite baseline.
2. Independently reproduce the cancellation race; extend the owning drive-test cluster in TEST-MAP.md. Prove the new regression fails before the production fix.
3. Implement the smallest correction to stale requeue ownership, review its related queue-replacement cases, and verify it independently.
4. Run test-authenticity and diff-scoped mutation checks. The configured `~/.Codex/scripts/` paths do not exist; the actual house scripts are `~/.claude/scripts/red-probe.sh` and `~/.claude/scripts/mutation-gate.sh`. Do not mutate a checkout while another process is reading or testing it.
5. Update this record with exact evidence and limitations. Integrate and align the installed runtime only after the corrected branch is verified.

Feature removals still draw from the existing Anatomy map and owner decisions. No new keep/cut decisions have been inferred from missing usage data.
