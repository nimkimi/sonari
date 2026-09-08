# Codex coordinator mutation closure — 2026-09-08

Production source is unchanged from independently reviewed `65f354a`. The final
test head is `6288b5e`, following `3df6e50`. The adjacent
`2026-09-08-codex-coordinator-mutation-matrix.json` records every original and
later non-killed mutant individually, including exact patch/log paths and scoped
survivor reasons. Original and delta IDs are separate namespaces.

| Cohort | Original house | Audited non-killed cohort | Final disposition |
| --- | --- | --- | --- |
| `7a51699` → `4467991` | 973 total: 652 killed, 288 survived, 31 suspicious, 2 timeouts | All 321 | 235 killed, 77 justified survivors, 9 obsolete original locations |
| `4467991` → `b5ef9eb` and `b5ef9eb` → `51a7f0a` | 110 total / 83 killed; 57 total / 49 killed | All 27 + 8 survivors | 25 killed, 9 justified survivors, 1 explicitly approved benign alternative |
| Reader `e325503` → `65f354a` | 4 total | No survivors | 4 killed, zero timeouts |

Do not add relocated mutants to the old kill count: the nine obsolete original
locations have explicit replacement coverage, not fabricated old-code replays.
Original106/107 map to final delta2-10/11 zero-watermark kills;121 maps to
house-killed delta2-4;216 to final delta3-13;488 to house-killed delta3-34;
783/784 to house-killed delta2-86/87. Original114 is removed private diagnostic
spelling. Original758's loop continuation was removed by the LF bootstrap fix;
the separate four-mutant reader house covers its replacement.

## Replay integrity and corrections

The first exact replay on `b2980d8` executed315 current sites:155 killed and160
survived. Final mapping onto `65f354a` retained312 unchanged sites and identified
nine rewritten locations. Every final patch was reconstructed from the original
house patch, mapped only through unchanged source lines, and applied in disposable
checkouts. Independent review confirmed every mapped mutation remains in the
same enclosing class/function. Original gate worktrees and caches were untouched.

Final original235 kills comprise218 assertion failures and17 behavioral exceptions
(e.g. a missing reply session key, missing terminal identity, rejected valid
reader state, or an invalid partial-window operation). No collection failure,
missing test node, or unexplained process timeout is counted. Original timeout
IDs605/606 are now explicit worker-termination assertion failures under a bounded
join. The JSON separates assertion failures from behavioral exceptions.

Three apparent kills were corrected: original30 (deferred annotation),563 and694
(private exception spelling) failed unrelated timing-sensitive cases. Those logs
remain retained. Clean exact reruns and runtime-use analysis establish survivors.
Three affected test setups now park polling before the first hook, preventing an
already-running idle poll from consuming later test data. No assertion changed.

Independent review also supplied meaningful final pins for201 (SessionEnd must
publish completion before a following idle poll),480 (restored completion cannot
emit a live turn cue), and753 (a metadata window containing only an unfinished
record). Each passes unchanged source and fails its exact mutant. Waiting for the
in-flight worker step before cleanup exposes603/604 cancellation regressions that
an immediate global stop previously masked. All five were independently replayed
against the final permanent owner cases.

Survivor reasons are scoped: deferred annotations are not evaluated, false/None
flags have truthiness-only consumers, some defaults are unreachable through the
validated constructors, and history IDs require uniqueness/order rather than
contiguous integers. Five-versus-six-second shutdown join and one-byte header
lookahead are explicitly bounded variations, not exact timing/memory equivalence.
The precise shipped queue64, per-read64KiB/128records, record1MiB and total partial
buffer4MiB limits are pinned. Delta3-12 is **not equivalent mapper state**: its
broader filter can learn an explicitly observed matching-current unknown mode.
Root accepted this benign alternative after independent negative controls proved
it neither overwrites known mode nor admits old-turn questions. Source is unchanged.

## Tests and tamper audit

Final focused selection: **295 passed in3.92s**; independent followup:295 passed
in3.93s. The delta audit independently ran510 owners before35 exact replays.
The five existing owners gained71 test functions total: coordinator44, reader19,
history3, decisions-answer3, persistence2. No new owner file was created.
Two original permission tests gain one assertion each (exact reply session and no
orphan decision speech). The followup adds one worker-completion wait and moves
three polling injections earlier. No pre-existing assertion or test was deleted
or weakened. Earlier fixture-only RecordingRaiseService injection, qualified
receipt imports and exact protocol inventories retain their separate TEST-MAP audit.

All96 parameterized cases from the initial68 added functions fail the original
feature base `7a51699`; the three followup cases also fail it. These base failures
primarily establish the absence of coordinator/reader APIs. Boundary cases that
already passed later coordinator checkpoints are explicitly characterization;
exact mutant failures provide their behavioral depth. A mistaken followup red
invocation found no test nodes and is preserved as an invalid run, never counted.
The corrected invocation ran all three cases and failed as expected.

Every product test child used disposable HOME and CODEX_HOME, inert speech and
terminal backends, disabled bytecode, and checkout cache removal before/after.
Every completed run inspected both homes before cleanup and found no residue.
Interrupted setup and invalid invocation evidence is also retained; neither is
reported as a gate pass. No live Codex, auth, install, network, narrator, mapper,
or packaging change was made in this closure lane.

## Evidence

- `/private/tmp/sonari-coordinator-mutation-loop/`: original inventory and all321
  patches; `replay-results.json`, `final-results.json`, `review-pin-results.json`,
  `review-final-results.json`, final per-ID draft, scripts and per-run logs.
  Narrow review results override the corresponding earlier result; no evidence
  files were erased. Final green is `test-to5x6p5h`; initial base red
  `test-c6r_ihti`; followup base red `test-iyptjm1u`.
- `/private/tmp/sonari-coordinator-delta-survivor-independent/`:
  `final-dispositions.json`, `final-results.json`, all35 exact patches/logs,
  `final-report.md`, and `xref-delta2-{4,86,87}.patch`, `xref-delta3-34.patch`.
- `/private/tmp/sonari-coordinator-independent-review/`: independent owner runs,
  exact followup replays, `mutation-context-audit.json`, and original boundary
  probes, including retained noncausal-annotation evidence.
- `/private/tmp/sonari-coordinator-reader-fix-gates-20260908/`:
  `red-probe.log`, `mutation-gate.log`, `scope.json` for the four-mutant LF fix.

The source limitation remains explicit: an unobserved same-inode truncate/regrow
beyond the cursor cannot be inferred from an older captured watermark alone.
Observed shrink degrades capture; verified replacement headers allow recovery
while retaining history and native terminal lifetime.
