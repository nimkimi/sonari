# Session source identity verification

Scope: `5bb62a5..b02554b` source identity, with additive survivor pins on the
reviewed routing branch `218c3ac`. Independent source review found no defects.
The follow-up changes tests only; it does not change runtime behavior.

The full source-identity baseline passed **2071 tests, 1 skipped, 5 existing
xfails** in 62.97 seconds. The house red probe rejected the changed test owners
against the base. Its first Codex foreground failure used the wrong internal key;
new API absence in other probes is not presented as behavioral evidence.

The house diff-scoped mutation pass completed all 180 mutants across four source
files: **158 killed, 22 survived, zero timeouts**. Every survivor was inspected.
Two behavior-changing survivors received five additive cases in the existing
`test_daemon_dispatch.py` and `test_sessions.py` owners:

- Missing workspace metadata on content arriving before session start: both
  harnesses must retain the folder for subsequent navigation and attribution.
- Invalid roster keys or row values: reject before adopting any valid preceding
  rows, preserving the existing roster and quarantine state.

Both exact mutant patches failed with these tests; the updated owner cluster
passed **159 tests**. All five new cases also failed against base `5bb62a5`.
No pre-existing tests were edited or deleted. This extends existing TEST-MAP
owners rather than adding another test file.

## Survivor dispositions

| Original mutant | Disposition |
|---|---|
| 20 | Equivalent: changes private rejection prose; the typed namespace is still rejected before effects. |
| 24 | Equivalent: changes private rejection prose; invalid native IDs still fail. |
| 35 | Equivalent: changes private rejection prose; legacy namespace collisions still fail. |
| 37 | Killed by the content-before-start workspace regression. |
| 60 | Equivalent at runtime: postponed annotation only; no runtime type-hint consumer. |
| 62 | Equivalent at runtime: postponed annotation only; no runtime type-hint consumer. |
| 66 | Equivalent at runtime: postponed annotation only; no runtime type-hint consumer. |
| 69 | Equivalent at runtime: postponed annotation only; no runtime type-hint consumer. |
| 70 | Equivalent in reachable construction: both SessionRecord call sites explicitly supply folder, so its default is unused. |
| 75 | Equivalent: rejection wording only, unsupported agent remains rejected. |
| 77 | Equivalent: rejection wording only, invalid UUID type remains rejected. |
| 82 | Equivalent: rejection wording only, invalid model type remains rejected. |
| 95 | Equivalent: rejection wording only, occupied namespace remains rejected. |
| 103 | Equivalent: rejection wording only, contradictory native binding remains rejected. |
| 133 | Killed by invalid-roster atomic adoption regression. |
| 134 | Equivalent: rejection wording only, invalid roster row remains rejected. |
| 141 | Equivalent: rejection wording only, invalid folder remains rejected. |
| 152 | Equivalent: rejection wording only, invalid source value remains rejected. |
| 160 | Equivalent: rejection wording only, invalid legacy-history type remains rejected. |
| 164 | Equivalent: rejection wording only, invalid restored model remains rejected. |
| 169 | Equivalent: rejection wording only, contradictory unknown provenance remains rejected. |
| 174 | Equivalent: rejection wording only, mismatched source key remains rejected. |

Effective disposition: **160 killed, 20 explicitly justified equivalents**.
The original house command correctly returned exit 1 for its 22 survivors;
the two later kills are a separate exact-patch replay, not a rewritten score.

Evidence is retained under `/private/tmp/sonari-source-gates-20260908/`:
`orchestrator-unsandboxed.log`, `mutation-gate.log`, `targeted-replay.json`,
`followup-base-result.txt`, and per-run result/log files. Each test child had a
disposable HOME; residue was inspected and empty. Bytecode was disabled and
checkout caches cleared. Mutations occurred only in a disposable checkout.
