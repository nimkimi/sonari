# Permission request identity implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan. Steps use checkbox syntax for tracking.

**Goal:** Each blocking permission hook receives only its own request's answer, including when a second request replaces it before its socket waiter starts.

**Architecture:** Bind the pending decision object while the daemon transaction still holds the lock, carry that exact object in the private dispatch sentinel, and await it after releasing the lock. Preserve the existing one-current-request-per-session policy: replacement releases the older request to its harness's normal approval UI.

**Tech Stack:** Existing Python 3.9+ stdlib daemon, threading.Event, pytest daemon-drive tests.

**Spec:** This document's contract below and the accepted complete Codex CLI scope recorded in ../reviews/2026-09-07-runtime-reassessment.md. This is an internal correctness checkpoint of that integration, not a separate feature commission.

## Global constraints

- Python 3.9+; no new runtime dependency.
- No live installation, audio, user configuration, plugin cache, or live history changes during implementation.
- Every test/helper child receives a disposable HOME; disable bytecode and clear checkout __pycache__ around Python runs.
- Extend the existing TEST-MAP decision/permission clusters; no parallel test framework.
- One source/test writer per checkout; run mutation in a separate disposable checkout.
- No AI attribution in commits or PRs.

## Contract and evidence

The native Codex CLI 0.153.4 probe established that PermissionRequest allow/deny stdout is accepted and empty output or hook timeout falls back to its normal terminal approval prompt. PermissionRequest lacks tool_use_id even when PreToolUse includes it; request identity must be allocated locally rather than guessed from an absent field.

Sonari's on_permission_request creates the request under the transaction lock but returns only session. _handle_message_guarded unlocks, then _await_permission_decision looks up the current request by session. Two requests registered before either waiter captures the lookup let both wait on the second request. A deterministic root reproduction using make_daemon, inert speech, and a barrier in the second Event.wait returned allow to BOTH requests after ONE answer. A less constrained schedule returned allow to the first request and None to the second: the same misbinding with a different interleaving.

Required behavior:

1. Every dispatch result retains its own pending object before releasing the lock.
2. Replacement releases the previous pending object with its existing answer if already answered, otherwise None. It must never acquire the replacement's answer.
3. The current focused session remains the hotkey target; no FIFO, new shortcut, or cross-session answering is introduced.
4. Completion/timeout may remove or expire the registry entry only if it is the same object the waiter owns.
5. A stale timeout must not delete or expire a newer request's queued prompt.
6. Handler/wait exceptions still fall through, never allow implicitly.
7. Preserve existing speech confirmation, history retention, expiry cue, cancellation, and focused-session behavior.

## Task 1: Bind the request before unlocking

**Files:**
- Modify: src/sonari/daemon/features/decisions.py
- Modify: src/sonari/daemon/host.py
- Extend: tests/test_decisions_answer.py
- Extend if needed: tests/test_permission_expiry.py
- Update: TEST-MAP.md

**Interfaces:**
- on_permission_request returns {"__await_decision__": True, "session": session, "pending": pending}.
- host._await_permission_decision(session, timeout, *, pending) waits only that object. All private callers pass the captured object explicitly; do not preserve a session-only lookup fallback.
- _handle_message_guarded extracts result["pending"] after the transaction, without looking it up by session.
- Wire replies remain {"decision": "allow" | "deny" | None}; the private object never crosses the socket.

- [ ] **Write the failing regression using the real guarded dispatch.** Pause its first waiter at entry, register the replacement through a second guarded dispatch, answer the replacement, then release the first waiter. Use Events/barriers, bounded joins and finally cleanup, not scheduling sleeps. Assert old=None, new=allow; repeat with deny. The seam wrapper may accept *args/**kwargs so the same regression runs against base and fixed source.

```python
# Core observable assertions after controlled dispatch/replacement/answer:
assert replies["old"] == {"decision": None}
assert replies["new"] == {"decision": behavior}
assert "S1" not in daemon._pending_decisions
assert not old_thread.is_alive()
assert not new_thread.is_alive()
```

- [ ] **Run the new regression against unchanged production source.** It must fail on the wrong reply, not collection/import/fixture failure. Keep its output in the task report.
- [ ] **Change the private sentinel and waiter signature.** Build pending once, assign the same object to registry and sentinel. Await pending["event"] directly; retain the existing identity-guarded pop/expiry cleanup.

```python
pending = {"event": threading.Event(), "behavior": None,
           "text": text, "item_id": item_id}
host._pending_decisions[session] = pending
return {"__await_decision__": True, "session": session, "pending": pending}
# Outside the transaction:
return self._await_permission_decision(
    result["session"], PERMISSION_WAIT_TIMEOUT, pending=result["pending"])
```

- [ ] **Adapt existing private-interface tests without weakening behavior assertions.** Existing exact sentinel equality must additionally verify ret["pending"] is the registered object. Tests calling the waiter directly pass their retained pending object. Record this signature migration in the tamper audit; retain the permission expiry/history/confirmation assertions.
- [ ] **Extend expiry coverage where the existing cluster lacks it.** Drive a timed-out old waiter after a replacement is current and assert the replacement remains registered and its queued item/history survives. Cover an already-answered old request replaced before completion so its original answer is preserved.
- [ ] **Run affected clusters under disposable HOME.** Use the existing interpreter /Users/Nima.Hakimi/Projects/private/sonari-gate/.venv/bin/python with this worktree as cwd (conftest puts this source first). Selected tests: test_decisions_answer.py, test_permission_expiry.py, test_answerability.py, test_concurrency_guards.py. Child env sets HOME to tempfile.mkdtemp under /private/tmp and PYTHONDONTWRITEBYTECODE=1. Inspect the command return code and output, then assert no HOME residue.
- [ ] **Commit source, tests, and TEST-MAP update** as fix: bind permission waiters to their own requests.
- [ ] **Independent task review.** Review exact source diff and base-failing regression evidence. Check release-before-capture, replacement cleanup, same/different-session isolation and preserved answers. Any correction returns to the implementer, then a scoped re-review.
- [ ] **Run house gates in a disposable checkout.** Actual available scripts are ~/.claude/scripts/red-probe.sh and mutation-gate.sh; the ~/.Codex paths in global instructions do not exist. Reuse /private/tmp/sonari-gates.GTPEB5 runner/shim pattern, adjusting base and scope. Every changed source line is in the mutation scope; every mutant receives affected tests and the full suite unless already killed. Inspect actual base assertion failures; classify survivors explicitly, do not report a raw nonzero mutation gate as green.
- [ ] **Record verified checkpoint** in the integration ledger. Do not install or claim complete Codex support from this fix alone.
