# Native voice and automatic approval corrections

## Scope and current state

Nima authorized two defects to be fixed and the routine reversible local update
to be applied during his ongoing Codex native voice chat. No call termination,
global muting, unrelated cleanup, remote publication or authentication changes.
Source candidate `ec1f52e` contains the independently reviewed voice correction
`18adfce` (cherry-picked as `852a451`) and the approval correction. Release
metadata is prepared at 0.13.2. Runtime remains 0.13.1 until final gates and
review clear; local installation is not yet claimed.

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
The combined approval review and final house gates are in progress.

Initial voice mutation cohorts are retained as superseded candidates: 237b146
57 killed/4 survived; 18adfce 65 killed/3 survived. The final combined gate covers
all three changed source files from d1e0c1c and will be authoritative. No initial
survivor is silently reported as a kill. Every Python child uses disposable HOME
and CODEX_HOME, scrubbed credentials and disabled/cleared bytecode.

An incidental sandboxed full run had 2701 passes, ten localhost binding failures,
one skip and five existing xfails; it predates four final added cases. Root will
run the final release suite with localhost available. Existing expected failures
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
