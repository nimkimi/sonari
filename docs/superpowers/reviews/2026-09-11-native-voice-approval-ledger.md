# Native voice and automatic approval corrections

## Scope and current state

Nima authorized two defects to be fixed and the routine reversible local update
to be applied during his ongoing Codex native voice chat. No call termination,
global muting, unrelated cleanup, remote publication or authentication changes.
Source candidate `ec1f52e` contains the independently reviewed voice correction
`18adfce` (cherry-picked as `852a451`) and the approval correction. Release
metadata is 0.13.2. The source release passed final gates and was installed from
`ee4afe0` on 2026-09-11. A subsequently confirmed legacy-session metadata gap
was recovered separately below. Source tests, native fixtures, and installed
live delivery evidence are recorded distinctly.

## Native evidence and behavior

The actual voice thread has `turn_context.realtime_active = true`; the known
desktop text task has false. Both share source vscode and originator Codex
Desktop. Header `thread_source` differs (voice_chat/user), but current ownership
is per turn; client names and text such as Status/Complete are not classifiers.
Sonari 0.13.1 matches canonical source and drops that per-turn voice flag.

Six real-file/guarded-hook synthetic cases demonstrate identical two-entry
history, prose effects and speech queue for true/false/missing metadata, before
or after the Submit capture boundary. The corrective quiet oracle fails both
true cases while its four controls pass. Private transcript text was not copied
into fixtures. Evidence: `/private/tmp/sonari-native-voice-repro.7OxFKR/`. One
initial scratch observer deadlock was corrected and remains explicitly invalid.

The tool name send_message_to_thread has a separate approval route: at medium
verbosity ordinary tool history is silent, while PermissionRequest creates an
answerable Sonari alert. Five isolated base probes establish this; developer
reports themselves are ignored, while assistant retellings enter normal prose.
Evidence: `/private/tmp/sonari-permission-probe.ZmWbee/`. Nima then clarified that
Approve for me is enabled: these operations should use native automatic review.

On installed Codex 0.153.4 with local synthetic SSE, native automatic review
starts only after the blocking permission hook abstains (roughly 40–50 ms later).
The hook therefore delays the reviewer itself. Three native ordering cases
prove automatic allow, automatic deny, and separate manual approval behavior;
`sonari-auto-approval-evidence/run-m68hg6s9` passed in 24.13 s. The fixed packaged
candidate passes the same three routes in 19.76 s at `run-6t97kuuf`: automatic
requests create no Sonari pending decision, speech or expiry cue; native remains
the decision authority. Manual mode retains its actionable hook. No remote model
or user authentication was used in these probes.

## Source and verification

Reader/mapper/coordinator retain exact per-turn voice state and explicit native
approval reviewer metadata. Voice assistant prose still enters history but has
no automatic speech effect. History navigation and catch-up remain explicit
user controls. Only explicit validated auto_review abstains from PermissionRequest;
user/absent/unknown policy retains existing manual behavior. Each field recovers
independently when unknown; known values remain authoritative, and delayed hook
captures cannot roll back metadata already consumed by the reader.

Voice review found and reproduced that stale-hook restart bug in the initial
237b146 candidate. Four independent cases failed; corrected 18adfce is reviewed
clean, with 532 independent focused tests passing. Full prior test audit preserves
255 functions and 690 assertions. Writer final combined owners pass 561 cases.
The approval delta `18adfce` to `ec1f52e` is independently approved: 551 owner
cases and five independent spoofing/order/bounded-recovery probes passed. All
previous tests and assertions remain unchanged.

Initial voice mutation cohorts are retained as superseded candidates: 237b146
57 killed/4 survived; 18adfce 65 killed/3 survived. The final combined gate covers
all three changed source files from d1e0c1c: **99 killed, three independently
justified equivalent survivors, zero timeouts; raw exit 1**. IDs39/45 change
private ValueError text only; ID85 changes an unreachable missing-field fallback
because every production assistant event carries a boolean voice flag. Five
changed test files fail base genuinely. Final evidence and dispositions:
`/private/tmp/sonari-voice-approval-combined-gates-20260911/`. No initial
survivor is silently reported as a kill. Every Python child uses disposable HOME
and CODEX_HOME, scrubbed credentials and disabled/cleared bytecode.

An incidental sandboxed full run had 2701 passes, ten localhost binding failures,
one skip and five existing xfails; it predates four final added cases. Root final release
suite with localhost available passed **2715 tests, one skipped, five existing
xfails, 77.55 seconds** at ee4afe0; disposable homes empty and no bytecode.
Evidence: `sonari-0.13.2-release-full-ow_rvbkr` under the host temporary directory.
Existing expected failures
remain backlog, not regressions introduced by these corrections.

## Ongoing-turn upgrade

The ongoing voice turn's native context is over 256 KiB behind its saved cursor,
beyond the normal bounded metadata window. New snapshots persist both fields;
this old 0.13.1 snapshot needs a one-time migration during the maintenance pause.
The operational helper reads only the exact validated voice rollout through the
saved scan, bounded to 16 MiB, and prepares a candidate that changes only missing
current-turn realtime_active/approvals_reviewer fields. Existing known fields,
all history, cursors, deduplication and other sessions remain unchanged.

Helper and candidate audits live in
`/private/tmp/sonari-native-voice-upgrade-20260911/`. Pre-pause candidates are
review material only. Regenerate from the final graceful-stop backup, validate
its exact semantic diff and hashes, then atomically apply under the singleton
lock before the new runtime starts. Preserve the unmodified backup for rollback.
No historical speech replay is authorized. Final helper review and installed
source/configuration/health/ongoing-turn evidence remain required.


## Installed 0.13.2 and live follow-up

The reviewed installation wrapper completed from ee4afe0. Backup:
`~/.sonari/backups/20260911-092020-before-0.13.2/`. All78 installed package files
and all87 checked files in each current plugin cache match source. Both plugin
registrations are0.13.2; old Codex0.13.1 cache was retained from the verified
backup solely to keep already-running hook command paths valid. No second
registration was added. All26 live doctor rows passed; daemon speechd59682 and
hotkeyd59685 were running at first verification. Auth, complete semantic Codex
config/global hooks, Claude settings, voice environment and keymap/helper hashes
remain unchanged. All fenced shim modes were restored.

First migration changed only the current voice turn's two missing fields to
true/auto_review, from native context offset506222 at saved cursor1700689.
The frozen backup has883 history entries. All103 prior voice entries remained
as a prefix after new live events arrived; no history session was removed.
Offline full restoration also verified empty speech queues and no old spoken
history. Proof files in the backup: installed-audit.json, applied-migration-audit.json,
migration-validation.log, final-doctor.log and final-status.json.

Live voice evidence subsequently contained new assistant prose retained as
unheard history and no new permission entries. The coordinator independently
measured outgoing messages at6.3 and4.1 seconds; Nima confirmed replies were no
longer spoken twice. A sandboxed status command could not reach the local socket;
unsandboxed status was healthy with two active readers and an empty voice queue.
This was access restriction, not a stopped daemon.

Nima correctly reported remaining audible approval alerts. The saved-state audit
located them in this older Sonari task, under raw key
`01a07c1d-31b4-70d3-aa96-71b3962fa58c`, whose source is Codex with legacy_history
true. Its native attachment exists under that raw key, not a codex-prefixed key.
The current mapper flags were still None because its consumed context is more
than1.7MiB behind the cursor. Two fresh heard permission entries at wall times
1789119240.8988075 and1789119453.8523984 confirm the source; the voice task had
zero fresh permission entries. This is the normal unknown-policy fallback
applied to missing legacy metadata, not failure of explicit auto_review handling.

A targeted legacy-only operational helper differs from the reviewed voice helper
only in UUID, raw key, exact file path, scratch directory, and a32MiB one-time
read bound. It recovers false/auto_review from the matching current context at
offset25133402; it does not infer policy from key prefixes or text.32 synthetic
tests and17 semantic mutation probes pass; root and independent reviewer both
validated the full candidate restoration (five attachments,200 legacy history
entries, no queued/spoken old history). Entire voice attachment remains unchanged.

State-only recovery backup:
`~/.sonari/backups/20260911-094341-before-legacy-policy-recovery/`. Reviewed
restart-only wrapper3674395d26e4c85ee1c9f3a3596a1eb6becb3d15654b49a4b120975e659e41d7
uses the same fence, graceful backup, atomic adoption and protected rollback;
it reloads existing LaunchAgents without copying runtime or changing settings.
The restart-only recovery completed successfully. Its final paused watermark
was27962643; both recovered fields came from context25133402. The source/runtime
remains0.13.2 fromee4afe0; no runtime recopy, plugin update or config change was
part of this second recovery. The original paused snapshot remains unmodified
in the state-only backup. All shims were restored and protected file hashes
remain unchanged.
All investigation, implementation and review agents in this repair were explicitly
dispatched as GPT-6 Astra; the active model requirement remains GPT-6 Astra.


## Final live verification and completion

At2026-09-11T09:50:57Z, all26 unsandboxed doctor rows passed. Both the legacy
text task and the native voice task were live, unstopped, with empty speech
queues. Legacy metadata is false/auto_review; voice metadata is true/auto_review.
Root and independent reviewer tested the legacy helper and complete restore
before application:32 cases passed,17 semantic mutations caught,5 attachments
and200 legacy history entries restored with no queued/spoken old history.

A fresh approval-sensitive send_message_to_thread call from the formerly affected
legacy task completed in3354 ms after recovery. The following live audit compared
entry identities (turn/message/sequence/kind/text digest) against the final paused
backup, avoiding restored timestamps as a false freshness signal. It found:

- Zero new permission history entries across every session.
- A fresh coordination tool entry from the legacy task with false/auto_review.
- A fresh coordination tool entry from the voice task with true/auto_review.
- A fresh assistant prose entry in the voice task retained as unheard history.
- Both native reader cursors advanced, proving fresh capture after recovery.

Evidence in `~/.sonari/backups/20260911-094341-before-legacy-policy-recovery/`:
`installed-legacy-policy-audit.json`, `applied-migration-audit.json`,
`migration-validation.log`, `final-doctor.log`, `final-status.json`, and
`fresh-live-permission-proof.json` (observed2026-09-11T09:52:52Z).

The approved fixes and required local migrations are complete. Ordinary text/CLI
narration and real manual approval/navigation are preserved by the native and
regression tests; no global mute or voice-call restart was used. Five existing
expected failures remain unrelated backlog. No remote publication/push occurred.
All source changes are committed; final ledger commits change documentation only.
