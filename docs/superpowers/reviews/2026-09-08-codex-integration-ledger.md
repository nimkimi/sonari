# Codex CLI integration ledger

This is an in-progress record, not a release approval. The accepted deliverable
is complete native terminal CLI support with shared Sonari controls. Internal
checkpoints do not reduce that scope. Installed runtime remains 0.12.1.

## Integration and verification

- Source identity, mixed-source labels, pure Codex mapper and isolated narrator
  are merged into `build/codex-cli`.
- Full integrated baseline at `1b64bf6`: **2212 passed, 1 skipped, 5 existing
  xfails, 65.46 seconds**. Local socket tests ran outside the restrictive
  sandbox; test HOME was disposable, inspected empty and removed.
- Test-only source follow-up `b8f18c3` and mapper follow-up `23c771d` independently
  reviewed and merged (`be3a988`, `d2d8fab`). Existing test files were preserved
  byte-for-byte with appended cases; no production changes in these follow-ups.
- Post-merge affected owner run passed with empty HOME. Its output is retained
  in `/private/tmp/sonari-integrated-source-mapper-followup-20260908.log`.

## Mutation evidence

All mutation runs use separate disposable worktrees, disabled bytecode, and
fresh test HOME directories whose residue is inspected. Implementation trees
are never mutation targets. The house scripts are under `~/.claude/scripts`.

| Checkpoint | Evidence and current disposition |
|---|---|
| Permission request identity `610cabc` | Full suite 2007 passed; house mutation 13 killed, zero survivors/timeouts. Four behavioral base failures separately reproduced. |
| Source identity `b02554b` | Full suite 2071 passed; initial house mutation 158 killed/22 survived. Exact replay killed 2 with new tests; remaining 20 independently reviewed equivalents. Per-ID report is `2026-09-08-source-identity-verification.md`. |
| Mapper `23c771d` | Final house rerun: **521 killed, 16 explicitly justified equivalents, zero timeouts**, 537 total. House exit 1 accurately retains the equivalents. All 101 original survivors replayed; 85 newly killed. Independent review approved all remaining justifications. |
| Routing `218c3ac` | Initial house mutation 52 killed/12 survived, zero timeouts. Expanding existing test owners kills another 5 (18, 26, 28, 30, 31). Remaining 12, 14, 27, 29, 44, 46, 60 still need final disposition/pins. |
| Narrator `33c4be1` | House run 336 killed/136 survived/2 timeouts/4 suspicious. Dedicated bounded kill-loop is in progress; no final pass claim. |
| Coordinator `4467991` | House baseline run in progress while review corrections are implemented separately. |
| Packaging `6147052` | House baseline run in progress. Its first base-red attempt is invalid as behavioral evidence because a new autouse fixture imports an API absent on the base; correction and real base probes are required. |

Per-lane evidence lives under `/private/tmp/sonari-{source,mapper,routing,narrator,
coordinator,packaging}-gates-20260908/`. Original logs are retained when rerunning.
Mapper survivor replay is additionally under `sonari-mapper-survivor-followup`;
narrator replay is under `sonari-narrator-survivor-followup`.

## Independent review findings being corrected

Coordinator `4467991` had four deterministic failures, independently reproduced
by root with real workers/files and inert test seams:

1. Guarded socket dispatch acquired the host lock before starting the permission
   registration timeout. A stalled effect could delay native fallback.
2. SessionEnd cancelled its own current job and exposed failure before publishing
   successful removal.
3. A file shrinking below a future captured watermark but remaining above the
   old cursor was silently accepted as having reached that watermark.
4. Native Submit omitted shared post-reset resume/deferred-restoration cues.

The coordinator writer has committed corrections through `cf3b886`, with final
verification and independent delta review outstanding. Root reproduction logs:
`/private/tmp/sonari-coordinator-root-review-159gsv5m/`.

Packaging `6147052` had three independently confirmed findings:

1. New unconditional autouse isolation fixture caused all base probes to fail
   during setup instead of exercising behavior.
2. Capability exchange used per-operation socket timeouts; a dribbling response
   was accepted after 33.81 simulated seconds despite the ten-second readiness
   budget.
3. Missing Codex capture status was reported as healthy idle; a malformed string
   could raise instead of producing a diagnostic row.

The packaging reviewer is implementing these fixes after the original writer
could not be resumed due to the tool's agent-thread limit. A separate reviewer
must assess the delta. Root probes: `/private/tmp/sonari-packaging-root-review-20260908/`.

## Remaining release conditions

- One owner behavior choice remains pending: whether Escape also stops that
  turn's arrived speech. Both policy paths are implemented/tested behind an
  explicit seam; no installation/default choice is authorized yet. Recommended
  behavior is stop same-turn speech, retain history and other sessions.
- Complete mutation dispositions, review corrections and independent delta
  reviews, then merge coordinator and packaging and run final integrated checks.
- Run actual native hook/terminal integration with isolated Sonari state and
  harmless synthetic transcripts, including permissions, questions, plans,
  resumed/mixed sessions and catch-up routing.
- Back up and update local runtime/plugin caches only after those gates and the
  pending behavior answer. Preserve native notify/global hooks/trust settings.
- No remote push or publication is part of this work. Existing `drafts/` and
  `scratchpad/` are preserved. Existing five xfails remain disclosed backlog.
