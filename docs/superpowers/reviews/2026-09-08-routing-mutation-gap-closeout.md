# Routing mutation gap closeout

Scope: original routing change `b02554b..218c3ac`; follow-up checkout
`build/session-source` at `b8f18c3`. Test checkpoint: `04497f0`.
No production source changed. The already reviewed source-identity follow-up and
its report were preserved.

Consulted TEST-MAP and extended three existing owners. Added **3 test functions /
5 collected cases**; modified **0 existing functions/assertions**; deleted **0**.
The two source-less legacy fallback parameters are marked
`red-probe: characterization`: the behavior predates routing and passes the old
base, but its exact mutation fails an audible assertion.

## Exact remaining mutation replay

All seven original patches were extracted from the preserved mutation-gate log
and applied/reversed individually in a new disposable detached worktree at
`/private/tmp/sonari-routing-gap.QVK0gR/mutation-wt`. Original gate worktrees/logs
were untouched. Each replay ran the complete three changed owners (91 cases).

| ID | Outcome | Observable assertion | Run result under evidence root |
|---|---|---|---|
| 12 | Killed: 2 failed, 89 passed | A permission with no folder identifies another session, with Codex prefix only when known. | `run-gto15sx8/result.json` |
| 14 | Killed: 1 failed, 90 passed | Legacy missing-folder permission says “another session”, never fabricated label text. | `run-a4619720/result.json` |
| 27 | Killed: 1 failed, 90 passed | Captured unknown-source history cannot acquire Claude eligibility from later live identity adoption; ordinary current-source selection still works. | `run-dyobhl0_/result.json` |
| 29 | Killed: 1 failed, 90 passed | Deferred restart announcement preserves the legacy “Another session is muted.” fallback. | `run-baqtddu5/result.json` |
| 44 | Killed: 1 failed, 90 passed | Deferred restart announcement retains “Codex another session” when the source is known but the folder is missing. | `run-csmnz3oi/result.json` |
| 46 | Killed: 1 failed, 90 passed | Audible misdirected permission identifies “Codex another session” through the real spearcon label path. | `run-m1hyp859/result.json` |
| 60 | Survives: 91 passed; equivalent | See proof below. | `run-nxq3t4ki/result.json` |

Evidence root: `/private/tmp/sonari-routing-gap.QVK0gR`.
Machine-readable matrix: `remaining-replay.json`; exact patches: `mutant-N.patch`.
The mutation worktree has no source diff after reversal; copied test pins remain
there for audit. Base probe worktree is separate at `base-wt`.

ID 60 changes `mode == "off"` to `mode == "XXoffXX"`. For either differing value,
the next branch (`mode == "claude" or mode == "auto" and which(...)`) is false.
Both implementations therefore return None without calling `which`, constructing
an adapter or spawning a process. All other mode values and source guards are
unchanged. This is behaviorally equivalent over the selector's string-valued
configuration domain, so no incidental test is added to force a kill.

Combining the preserved original **52 kills**, root's expanded-owner kills
**18/26/28/30/31**, and this loop's **12/14/27/29/44/46** gives **63 killed + 1
justified equivalent** for the original 64-mutant scope. This is one pinning loop,
not a claim of a new full mutation campaign or source-wide coverage.

## Fresh green and base-red evidence

- Three changed owners: **91 passed in 0.52s** — `run-hj9j85qf/result.json`.
- Exact expanded 20-owner list from the preserved routing runner:
  **408 passed in 4.69s** — `run-13bdygi5/result.json`.
- Source identity owners (sessions, persistence, dispatch):
  **161 passed in 0.42s** — `run-jvbl8ah1/result.json`.
- Five new cases against original `b02554b`: **3 failed, 2 passed in 0.13s** —
  `run-58mjk6m4/result.json`. The Codex permission and restart cases fail audible
  label assertions; the captured-source case fails because the base has no source
  argument on that host API. The two passing legacy fallback cases are intentional
  characterization, killed by exact mutants 12/14 and 29 respectively.

All test processes used `/Users/Nima.Hakimi/Projects/private/sonari-gate/.venv/bin/python`
from the relevant checkout with fresh disposable HOME and inert backends.
Bytecode was disabled and checkout caches cleared before/after each run. HOME
residue was inspected before cleanup and empty in every completed test run.
`git diff --check` is clean. No live auth/config, installation, native CLI, network,
coordinator, packaging, narrator or mapper changes were made.
