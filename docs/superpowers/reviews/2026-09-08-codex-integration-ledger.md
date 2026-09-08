# Codex CLI integration ledger

This records verified source and the completed authorized local installation. The accepted deliverable
is complete native terminal CLI support with shared Sonari controls. Internal
checkpoints do not reduce that scope. Runtime and both native plugins are installed
at0.13.1, with all live health rows green. Existing CLI sessions need restarting
to load the refreshed plugin hooks.

## Integrated candidate

Production source is independently reviewed and merged into `build/codex-cli`.
After merging all reviewed production and closure tests (`d1e3605`), the full
integrated suite passed: **2596 passed, 1 skipped, 5 existing xfails,
75.38 seconds**. The following `fa8b746` merge adds only the reviewed mutation
report/matrix. Socket cases ran outside the restrictive
sandbox, with disposable HOME/CODEX_HOME and bytecode disabled. Evidence:
`/private/tmp/sonari-integrated-closure-full-20260908.log`. The preceding
`bff7627` full pass (2497 passed) remains in
`/private/tmp/sonari-integrated-full-unsandboxed-20260908.log`.

The earlier sandbox run at `17705e4` honestly retained 13 failures: ten socket
restrictions and three test-owner/isolation inconsistencies. The latter were
corrected by coordinator `e325503` and packaging `f2b464d`/`a461f47`: one qualified
daemon-helper import/receipt registry, exact protocol inventories including
CODEX_HOOK, and hook default-home resolution through the shared paths module.

Integration now includes:

- Source identity and routing through `914c611`; mapper through `23c771d`.
- Narrator source and independently reviewed mutation follow-ups through `c669666`.
- Coordinator source through `65f354a`, including model provenance and LF-only
  JSONL record boundaries. Final additive tests through `6288b5e` and the
  independently reviewed complete matrix/report `0abc130` are now merged.
- Packaging and independently reviewed mutation/path follow-ups through `a461f47`.
- Native hook timeout correction `866c62d`: Interrupt and SessionEnd use the
  actual Codex three-second cap; other hook registrations/timeouts are unchanged.
  The existing manifest owner failed before the change and 15 affected tests
  passed afterward. Independent diff audit preserved all unrelated assertions.
  House red: one genuine file; house mutation explicitly skips JSON configuration.
  Exact separate reversions of each field both fail `10 == 3`, in a disposable
  worktree. Evidence: `/private/tmp/sonari-hook-timeout-gates-43fnridl/`.

## End-to-end evidence

All native probes use the installed Codex 0.153.4 terminal, an isolated local
marketplace with the candidate plugin, real hook subprocesses and authenticated
TCP into the daemon. A local synthetic SSE backend supplies harmless responses;
no user credentials or remote model call are used. Diagnostic PTY/trust controls
are confined to disposable HOME/CODEX_HOME and are not product features.

- Native commentary/final narration and permission allow/deny: **3 passed,
  17.38 seconds**, `sonari-candidate-flow-20260908/run-eucceyrg`. Allow executes
  a harmless marker command; deny prevents execution. Native denial emits no
  PostToolUse, which the diagnostic now checks accurately.
- Native Plan mode: passed in `run-ge__mkcy` case1. A wrapped proposed plan is
  captured once, with no permission-answer state. That same run's question case
  failed because the diagnostic sent a digit before the native question UI
  existed; the Sonari question narration itself had arrived correctly.
- Native question: **1 passed, 7.09 seconds**, `run-v4_thq1n`. After waiting for
  the real question UI, the diagnostic answers through native terminal controls;
  PostToolUse contains the selected Mobile answer, narration completes, and
  Sonari holds no permission decision. No hook-timeout clamp warning remains.
- Combined packaged flows: four cases passed in `run-pxbxc5hm` against the
  earlier combined candidate: both permissions, native-format questions/plans,
  and Codex catch-up while Claude owns speech. The latter pins model/auth-root
  to the Codex target. Final integrated repeat: **4 passed, 3.03 seconds**,
  `run-ik_w3fkr`, with empty disposable homes.
- Native resumed session: **1 passed, 11.59 seconds**, `run-gijs5jff`,
  independently inspected. Two distinct main turns retain one native UUID, Sonari
  key, rollout path, model and auth root; commentary/final each appear twice in
  history and speech, with no replay of already-read output. Three POSTs are
  two main turns plus one native title-generation request, all local synthetic
  SSE. This tests resume after Interrupt and bounded exact-child SIGKILL cleanup
  (exit -9), not graceful SessionEnd retention. Both children were reaped; no
  auth files or bytecode appeared. Earlier diagnostic startup/keypress/request-
  count failures remain retained and are not product regression failures.

Native artifacts live under `/private/tmp/sonari-candidate-flow-20260908/`.
The isolated narrator request proof additionally verifies empty tools and no
ambient apps/skills/session context, with a bounded access-only ChatGPT auth
snapshot and digest fallback for unsupported model/build/auth conditions.
Its artifacts are in `sonari-narrator-bundled-proof-20260908` and
`sonari-implemented-narrator-proof-20260908`.

## Mutation evidence

Mutation targets are separate disposable worktrees. Every child test uses a
fresh HOME, and any possible Codex child also uses a fresh CODEX_HOME. Homes are
inspected before cleanup. Original invalid/failed gate attempts remain visible.
House scripts are under `~/.claude/scripts`.

| Lane | Verified evidence and disposition |
|---|---|
| Permission identity `610cabc` | Full suite 2007 passed; 13 mutants killed, no survivors/timeouts; four behavioral base failures. |
| Source identity | Original 180: 158 killed/22 survived. Additive exact replay kills two more; 20 independently justified equivalents. Effective 160 killed/20 justified. |
| Mapper `23c771d` | Final house 537: 521 killed, 16 explicitly justified equivalents, no timeouts. All 101 original survivors replayed. |
| Routing | Original64: 52 killed/12 survived. Additive exact replay produces 63 killed/one equivalent (ID60). Independently reviewed. |
| Narrator `c669666` | Original478: 336 killed/136 survived/two timeouts/four suspicious. All142 nonkills replayed:92 newly killed,48 justified,two independently bounded hard timeouts. Effective428 killed/48 justified/two confirmed hard timeouts. The last four cases include real lingering-pipe interpreter-exit proofs; independent review clean. |
| Coordinator original `4467991` | Original973:652 killed/288 survived/two timeouts/31 suspicious. All321 nonkills independently audited:235 additional behavioral kills (218 assertions/17 behavioral exceptions),77 justified survivors,9 obsolete sites with replacement references. Final tests6288b5e and complete matrix0abc130 reviewed and merged. Seven critical permanent kill replays independently reproduced. No source change in closure. |
| Coordinator delta2/delta3 | House110:83 killed/27 survived and house57:49 killed/eight survived. All35 exact survivors independently replayed on3df6e50:25 killed,nine justified,one qualified benign alternative (delta3-ID12 accepts additional validated current-turn mode metadata; explicitly not equivalent state). Negative controls exclude stale-turn questions and overriding known mode. Complete per-ID consolidation is committed in0abc130 and independently reviewed. |
| Coordinator reader65f354a | House delta four killed/no survivors/timeouts; behavioral base red. Independent LF/CRLF/window/partial-tail boundary review clean. |
| Packaging `6645def` plus test closure | Finalhouse314:229 killed/73 survived/two timeouts/ten suspicious. All85 nonkills replayed:55 behavioral kills/30 independently justified. Effective284 killed/30 justified; no unresolved timeout/suspicious result. |
| Packaging paths `a461f47` | Corrected house delta e390378→a461f47:four killed/no survivors/timeouts; both changed test files fail base. Default-home test uses a fresh interpreter to avoid module-reload retaining a fixture-invented attribute. Initial invalid owner-name gate is retained, not counted. |

Per-lane committed reports and TEST-MAP contain detailed ownership/dispositions.
All source cohorts and final mutation dispositions are closed and independently
reviewed. Coordinator matrix/report are
`docs/superpowers/plans/2026-09-08-codex-coordinator-mutation-{matrix.json,closure.md}`.
Supplemental35 evidence is in
`/private/tmp/sonari-coordinator-delta-survivor-independent/final-dispositions.json`.

## Corrected source findings

All production corrections below are independently reviewed and integrated:

1. Permission registration deadline starts before waiting for the host lock.
2. SessionEnd does not cancel its own successful current job.
3. Transcript shrink below the captured future watermark degrades truthfully.
4. Submit includes shared resume/deferred-restoration cues.
5. Observed model metadata reaches source context, with matching-turn and
   attachment provenance; replacement cannot reuse the previous turn's model.
   Duplicate same-turn Submit on a replacement preserves model/mode correctly.
6. Native JSONL bootstrap splits on LF, preserving JSON strings containing CR.
7. Capability socket operations share an absolute readiness deadline.
8. Missing/malformed capture status is diagnosed separately from healthy idle.
9. Test isolation and hook default-home resolution share the canonical paths seam.

## Release decisions and retained backlog

- Nima approved Escape stopping the interrupted Codex session's current and
  queued speech, preserving history and other sessions. Source/test `c15df75`
  sets that default and keeps the explicit alternate policy test. Two new native-
  hook owner cases failed base before the change; writer302 and independent301
  owner cases passed. All old assertions remain unchanged. House delta: one
  killed mutant, no survivors/timeouts, and one genuine changed-file base failure;
  `/private/tmp/sonari-interrupt-default-gates-20260908/`.
- Native functional verification, combined packaged flows, independent reviews
  and final full suite are complete. Runtime imports also pass under system Python3.9
  and the installed neural voice Python3.12, using fresh empty homes; evidence
  `/private/tmp/sonari-runtime-imports-fsrmg9l8/`.
- Authorized installation is complete. Runtime and both plugin caches are
  verified at0.13.1. Current history, neural voice environment, notify, global
  hooks and native trust settings are preserved; the original history backup
  additionally retains entries expired by the pre-existing age policy.
- Runtime 0.13.0 and both native plugin caches were installed from `8a092ff`.
  All85 checked cache files matched source. The daemon and hotkey LaunchAgents
  are running; the subsequent live health check passed every row. Main contains
  only pre-existing untracked drafts/ and scratchpad/. No remote push/publication.
- Five existing xfails remain backlog: resume pile bury, aged-out frontier,
  orphan muted stream, unregistered auto-voice, and historyless roster retention.


## Authorized installation and restore diagnostic follow-up

The final approved-default release suite at `8a092ff` passed **2598 tests,
1 skipped, 5 existing xfails, 76.99 seconds**; disposable homes stayed empty.
Evidence: `/private/tmp/sonari-release-default-full-20260908.log`. Actual native
Escape passed in `sonari-candidate-flow-20260908/run-6czu4i_c` (2.77 seconds):
its hook arrived during a 20-second held SSE stream, target queued speech was
cleared, and history/other-session queue stayed unchanged. Current-audio
cancellation is covered by the permanent owner cases. A sentinel added to the
diagnostic after that run was not loaded and is not claimed as tested.

Original pre-upgrade backup:
`~/.sonari/backups/20260908-115015-before-0.13.0/`. It preserves the post-graceful-
stop version1 state with all400 entries, runtime, plugin caches, configuration
and helper binaries. A reviewed one-time maintenance wrapper fenced only
Sonari-owned daemon shims, unloaded the two services, verified graceful shutdown,
ran the native installer, then restored every shim mode. This prevents lazy
hooks/launchd from restarting the daemon during the existing runtime-copy window.
No product installer behavior was added.

The loader migrated successfully to version2. Its existing 24-hour retention
expired one 41.75-hour-old session (200 entries), all retained in the original
backup. The recent session's 200 entries retained every text value; only existing
wall-stamp refresh behavior changed those entries. No restore-failed log appeared.

The immediate installer doctor incorrectly warned that version1 was unreadable.
The loader already accepted exact integer versions1 and2, whereas doctor rejected
1 and accepted floating-point2.0. Fix `3d2b2bb` shares the existing exact-int
predicate without changing migration/retention. Writer165 owners passed; two
new diagnostic tests fail base, while13 loader cases explicitly characterize
unchanged behavior. Independent review passed193 cases, including28 independent
JSON edge cases; six expected diagnostic base failures reproduced. All58
pre-existing test functions and assertions remain unchanged. Review evidence:
`/private/tmp/sonari-restore-health-independent-u01_1toz/final-review.json`.
Version0.13.1 metadata and final test delta `8606964` are independently reviewed
clean. The five authoritative version surfaces agree; all35 prior assertions in
the two final test owners remain, plus one added diagnostic-prefix assertion.
Root seven-owner verification:223 passed0.95s. Independent selection:175 passed
0.84s (`/private/tmp/sonari-release-delta-independent-yydxv072/final-review.json`).

Health house gate `8a092ff`→`3d2b2bb`: one genuine base-failing test file plus one
declared characterization file; no hollow files. Mutation cohort10:9 initial
kills, one diagnostic-prefix survivor. Exact saved survivor2 with the final
additive assertion fails behaviorally; effective10 killed, no survivors/timeouts.
Evidence: `/private/tmp/sonari-restore-health-gates-20260908/final-dispositions.json`.
Initial wrapper exit expectation and patch strip-level mistakes are retained;
they applied no product change and are not counted as test failures or kills.
All disposable homes remained empty and bytecode absent. The original400-entry
backup was preserved, and the patch installation used a distinct backup below.

The first installation's protected-file audit confirms original Codex auth,
Codex configuration (including notify/native trust), global hooks, Claude
settings, voice environment configuration, hotkey map and helper hashes unchanged.


## Final installed result — 2026-09-08

The complete native Codex CLI deliverable is installed at**0.13.1** from
`3b5fa89`, alongside the existing Claude Code integration. Both native plugin
commands updated their Sonari caches; all87 checked source/bin/hook/metadata
files in each cache match source. All78 tracked installed package files match
source. Main is fast-forwarded; only its pre-existing drafts/ and scratchpad/
remain untracked. No remote push/publication. Subsequent ledger commits change
documentation only.

Patch backup: `~/.sonari/backups/20260908-121757-before-0.13.1/`. The already
reviewed maintenance wrapper changed only source/version/new-backup constants.
Both services restarted successfully (speechd60847, hotkeyd60850 at verification),
every fenced shim mode was restored, and all26 final doctor rows passed. Initial
redundant unload messages are expected because the wrapper had already unloaded
the jobs before calling the existing installer. Live Codex capture is healthy
idle; no user transcript was injected to test installation. Native behavior
was tested independently in isolated CLI sessions, as recorded above.

The final audit confirms unchanged Codex auth, complete semantic Codex config
(including notify and native trust), global hooks, Claude settings, voice
environment config, keymap, helper binaries and helper hashes. The version2
live history retains the same200 entries as before the patch, byte-equivalent
after ignoring the existing wall-stamp refresh. The original version1 backup
still contains all400 entries including the older expired session. No source
bytecode remains. Final evidence in the patch backup:
`cache-source-audit.json`, `final-install-audit.json`, `final-doctor.log`,
`maintenance-fence-restored.json`, and the native update/install logs.

Verification closure: full approved-default suite2598 passed/1 skipped/5 known
xfails; targeted final patch223 passed plus independent175; independent shared
version-contract review193 passed; native CLI flows and all mutation cohorts
closed with their explicit qualifications above. Independent read-only audit
confirmed all10 health-patch mutation kills, including the exact replay.
The five known xfails remain cleanup backlog, not a claim of a bug-free app.
Restart existing Codex/Claude terminal sessions to load updated plugin hooks;
no further setup or permission request is required by Sonari's installation.
