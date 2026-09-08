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
- Routing follow-ups `04497f0`/`914c611` and packaging through `81278f8` are now
  reviewed and merged. Integration head is `b0c015a`; coordinator remains
  separate while its final model correction and mutation work finish.
- Affected integrated runs: source/mapper 339 passed; routing 307 passed;
  packaging 170 passed. Each inspected HOME/CODEX_HOME was empty.
- Real packaged hook subprocesses, authenticated TCP, daemon, speech queue and
  hotkey dispatch passed both allow/deny flows (2 passed, 1.63 seconds) against
  coordinator `b2980d8` and packaging `81278f8`. Commentary/final are captured
  exactly once, model/auth-root reaches source context, and the legacy Claude
  route stays isolated. This used synthetic native-format records, not a model
  turn in the native TUI. Evidence: `sonari-candidate-flow-20260908/run-563a1ojw`.

## Mutation evidence

All mutation runs use separate disposable worktrees, disabled bytecode, and
fresh test HOME directories whose residue is inspected. Implementation trees
are never mutation targets. The house scripts are under `~/.claude/scripts`.

| Checkpoint | Evidence and current disposition |
|---|---|
| Permission request identity `610cabc` | Full suite 2007 passed; house mutation 13 killed, zero survivors/timeouts. Four behavioral base failures separately reproduced. |
| Source identity `b02554b` | Full suite 2071 passed; initial house mutation 158 killed/22 survived. Exact replay killed 2 with new tests; remaining 20 independently reviewed equivalents. Per-ID report is `2026-09-08-source-identity-verification.md`. |
| Mapper `23c771d` | Final house rerun: **521 killed, 16 explicitly justified equivalents, zero timeouts**, 537 total. House exit 1 accurately retains the equivalents. All 101 original survivors replayed; 85 newly killed. Independent review approved all remaining justifications. |
| Routing `218c3ac` | Original house 52 killed/12 survived. Exact replays with additive existing-owner tests produce 63 killed/1 justified equivalent (ID60), independently reviewed. Report: `2026-09-08-routing-mutation-gap-closeout.md`. |
| Narrator `33c4be1` | Original house 336 killed/136 survived/2 timeouts/4 suspicious. Test-only follow-ups through `c669666` report 428 assertion kills/48 disposed equivalents/2 independently confirmed hard timeouts. Final four-case closure (malformed auth timestamp and lingering subprocess helper shutdown) is undergoing independent review. |
| Coordinator `4467991` | Original house 973 total: 652 killed/288 survived/2 timeouts/31 suspicious. All 321 nonkills are being audited/replayed against fixed `b2980d8`; obsolete sites require explicit replacement evidence. Delta house attempt `4467991`→`b2980d8` produced **zero mutants, exit 2**, because its unmutated suite hit a real-OS-focus test race. It is invalid mutation evidence; retain logs and rerun against the corrected test/final model fix. |
| Packaging `6645def` | Final house 314 total: 229 killed/73 survived/2 timeouts/10 suspicious. Bounded exact replay/test closure in progress. The original fixture import prevented behavioral base-red; `8e2e575` makes the fixture base-safe, and independent probes establish actual failures for deadline/status corrections. |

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

All four corrections independently reproduce green. Packaged TCP testing then
found that observed model metadata never reached session source; `b2980d8`
corrected publication. Independent review found a further provenance error:
same-path/new-inode reattachment could overwrite a new turn's model with the
previous turn's model. Root independently reproduced that assertion failure;
`3e6f723` is the proposed correction and still needs independent delta review.
Evidence: `/private/tmp/sonari-coordinator-root-review-159gsv5m/`,
`sonari-coordinator-root-green-ha9sx4u8`, and
`sonari-coordinator-independent-review/root-model-precedence.log`.

Packaging `6147052` had three independently confirmed findings:

1. New unconditional autouse isolation fixture caused all base probes to fail
   during setup instead of exercising behavior.
2. Capability exchange used per-operation socket timeouts; a dribbling response
   was accepted after 33.81 simulated seconds despite the ten-second readiness
   budget.
3. Missing Codex capture status was reported as healthy idle; a malformed string
   could raise instead of producing a diagnostic row.

All packaging corrections through `81278f8` passed a separate review: 175 owner
regressions, 13 independent probes, and 5 isolated doctor-child tests. Shared
absolute deadlines now span connect/auth/write/read; unknown or malformed capture
status is distinct from healthy idle. All previous assertions were preserved.
Root probes: `/private/tmp/sonari-packaging-root-review-20260908/`.

## Remaining release conditions

- One owner behavior choice remains pending: whether Escape also stops that
  turn's arrived speech. Both policy paths are implemented/tested behind an
  explicit seam; no installation/default choice is authorized yet. Recommended
  behavior is stop same-turn speech, retain history and other sessions.
- Complete mutation dispositions, review corrections and independent delta
  reviews, then merge coordinator/narrator test follow-ups and run final
  integrated checks. Packaging is already merged.
- Run actual native hook/terminal integration with isolated Sonari state and
  harmless synthetic transcripts, including permissions, questions, plans,
  resumed/mixed sessions and catch-up routing.
- Back up and update local runtime/plugin caches only after those gates and the
  pending behavior answer. Preserve native notify/global hooks/trust settings.
- No remote push or publication is part of this work. Existing `drafts/` and
  `scratchpad/` are preserved. Existing five xfails remain disclosed backlog.
