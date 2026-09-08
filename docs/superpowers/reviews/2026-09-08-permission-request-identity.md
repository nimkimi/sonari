# Permission request identity verification — 2026-09-08

Completed internal dependency of the accepted full Codex CLI integration. Source checkpoint: 610cabc; source base: 3b1210b. No live runtime installation was changed by this checkpoint.

## Change and review

The permission handler captures its exact pending object inside the daemon transaction and passes it through the private sentinel to the socket waiter. The waiter no longer looks up whichever request occupies the session slot after unlocking. An unanswered replaced request falls through to its native prompt; an already-answered old request retains its answer. Existing identity-guarded cleanup prevents a stale waiter from removing or expiring its replacement. No FIFO, automatic approval, focus policy or wire-reply change.

Independent spec/code review by permission_review found no actionable issues, including deterministic race scheduling and the timeout/replacement interleaving. Static review was separate from root-owned execution gates.

## Evidence

- Four deterministic guarded-dispatch cases failed unchanged source by returning the wrong old socket reply: /private/tmp/sonari-codex-permission-red.txt. This establishes the real behavior defect beyond the changed private sentinel signature.
- Root focused run: 61 passed in 0.27 seconds; /private/tmp/sonari-codex-permission-green.txt.
- Full suite: 2007 passed, one skipped, five pre-existing expected failures in 63.29 seconds; /private/tmp/sonari-codex-permission-full-unsandboxed.txt. The first sandboxed attempt had ten localhost socket permission failures and 1997 passes; it is not counted as a passing run.
- House red-probe against 3b1210b: both changed test files fail base, no import/collection errors. The first failures are exact private sentinel assertions. The separate four behavioral failures above are the stronger regression evidence; the new stale-timeout test characterizes the existing cleanup safeguard.
- Diff-scoped house mutation pass: 13 killed, zero survived, zero timeout across decisions.py and host.py. Exit zero. Scope independently cross-checked against git -U0 added-line ranges. Mutation source was a separate disposable worktree, never the implementation checkout.
- Gate artifacts: /private/tmp/sonari-permission-gates-20260908/, chiefly orchestrator-unsandboxed.log, scope.json and per-run result.json files. Initial tooling attempts failed because isolated HOME hid the user-installed mutmut package, then because sandbox blocked the full-suite baseline's sockets. The corrected pass explicitly resolved installed tool packages while retaining disposable HOME and used approved localhost access.

Every test child used disposable HOME. Residue was inspected before cleanup and empty; bytecode was disabled and checkout __pycache__ cleared around runs. Existing tests retained every behavioral assertion: sentinel assertions gained object identity checks, and private waiter calls supplied their captured object. TEST-MAP extends the existing decision/expiry owners. No full-app bug-free claim: the five expected failures remain the separately recorded backlog.

## Execution incident

The implementer's apply_patch calls repeatedly stalled without a returned cell ID or visible user-approval request. It produced the source/tests and verified 38 focused passes before root took over the mechanical runner residue check, TEST-MAP note, checkpoint commit and independent gates. Do not label this an approval rejection or claim the implementer completed the final gates.
