# Session source identity implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox syntax for tracking.

**Goal:** Keep resumed Sonari history continuous while distinguishing Claude and Codex sessions and routing their shared controls and catch-up by explicit source.

**Architecture:** Extend the existing session record, resolve explicit agent/native UUID pairs at the single daemon ingress before registration, and persist the source binding alongside existing roster data. Preserve legacy raw keys with guarded exact-ID adoption; use namespaced keys only where needed for new Codex sessions or a known cross-harness collision.

**Tech Stack:** Python 3.9+ stdlib, dataclasses, existing NDJSON authenticated localhost TCP, pytest.

**Spec:** ../reviews/2026-09-07-codex-contract.md, Session identity and migration decision. Product scope is already accepted. This plan is an internal dependency of the complete Codex CLI integration.

## Global constraints

- Python 3.9+ stdlib core; no runtime dependency.
- Keep history/frontiers/stops/numbers, quarantine, retention policy and terminal focus behavior.
- Every helper/test process has a disposable child HOME; bytecode disabled and cleared around runs.
- No live app/cache/config/auth/history changes; isolated worktree only.
- Extend TEST-MAP's existing owners; no separate test framework.
- No AI attribution in commits/PRs. Commit checkpoints promptly.

## Task 1: Explicit binding and atomic restoration

**Files:**
- Modify: src/sonari/sessions.py
- Modify: src/sonari/daemon/host.py
- Modify: src/sonari/daemon/persistence.py
- Modify: src/sonari/daemon/features/control.py
- Extend: tests/test_sessions.py, tests/test_persistence.py, tests/test_daemon_dispatch.py
- Update: TEST-MAP.md

**Interfaces:**

```python
from __future__ import annotations
from dataclasses import dataclass, field

@dataclass(frozen=True)
class SessionSource:
    agent: str | None = None
    native_session_id: str | None = None
    legacy_history: bool = True
    model: str | None = None

@dataclass
class SessionRecord:
    folder: str | None = None
    source: SessionSource = field(default_factory=SessionSource)

# SessionManager methods (call under the existing daemon lock):
def bind_source(self, agent, native_session_id, *, cwd=None, model=None,
                legacy_exists=False) -> str: ...
def source(self, session) -> SessionSource: ...
def label(self, session) -> str | None: ...
def adopt_restored(self, validated_manager) -> None: ...
```

Use future annotations as the project does; no runtime evaluation of PEP604 on Python3.9. `_sessions` remains the only roster mapping, now internal key to SessionRecord. Retain number/identity maps and folder() semantics. source() returns an immutable value. A missing source returns unknown, never Claude.

Wire contract: recognized explicit agent values are claude and codex, and session is that agent's native UUID. Validate typed UUIDs with uuid.UUID before mutation; preserve their native string rather than guessing source from syntax. Untyped existing messages retain v1 raw-ID routing. Source-bearing message types are prose, choice, plan, tool_announce, permission, earcon, flush, session_start, session_end, set_foreground and permission_request. Internal catch-up/hotkey controls are not reinterpreted as native source events.

Resolve established namespaced binding first; otherwise exact raw record if unbound or same agent. A raw record known to another agent forces a namespaced key for the requesting agent. New Codex defaults to codex:<UUID>; new Claude defaults to raw UUID. Collision with a malformed/untyped arbitrary legacy key in that namespace is rejected without mutation. Typed source updates never change a known agent/native binding. Empty model preserves previous; any new nonempty model replaces previous (do not silently reuse a stale supported model after observing an unsupported one).

Exact unbound legacy adoption is symmetric. `legacy_history` stays true even after binding, describing unknown earlier provenance. New typed sessions have false. `legacy_exists` allows host history/stream presence to establish continuity even when the old roster entry is absent; it does not sweep, delete or relabel unrelated orphan piles.

Ingress normalization happens before Ctx.bind, quarantine clearing, learning interception and dispatch. Build a copied message with resolved internal session; the original wire dictionary is unchanged. Rejected metadata changes no state. The binding may register metadata but must not take foreground, voice or OS focus before the existing lifecycle policy decides.

Add optional capability response through existing PING: ordinary PING remains {"ok":true}; PING with capabilities=true adds {"capabilities":{"session_source":1}}. Old daemons return no capability. A later hook task must check before typed emission; version numbers alone are insufficient because old receivers ignore v. This checkpoint does not yet advertise Codex transcript support.

Persist schema version2, accepting versions1 and2 on load. v1 keys/history/frontiers/queues/numbers stay intact; absent source imports unknown with legacy_history=true. v2 roster values add a source object with agent, native_session_id, legacy_history and model. Validate known source UUID/key consistency, string/boolean field types and contradictory binding before committing any restored state. Build a temporary SessionManager during phase1. In phase2 adopt its already-validated roster/number/provisional dictionaries into the existing injected manager using adopt_restored, then assign validated history, streams and next_id. adopt_restored performs only dictionary/set updates, with no parsing or I/O. Preserve the injected manager identity, its configuration and existing transient focus behavior as well as restoration quarantine. Do not let v2 validation fail after history has already been assigned.

- [ ] **Add failing existing-cluster tests.** Use fixed native UUIDs. Cover both exact legacy adoptions, two harnesses with the same native UUID, first SET_FOREGROUND metadata, immutable source identity, nonempty model refresh, malformed namespace collision with no state mutation, and unknown source behavior.

```python
sid = "11111111-1111-4111-8111-111111111111"
sessions.register(sid, cwd="/tmp/sonari")
assert sessions.bind_source("codex", sid) == sid
assert sessions.source(sid).agent == "codex"
assert sessions.source(sid).legacy_history is True
other = sessions.bind_source("claude", sid)
assert other != sid
assert sessions.source(other).agent == "claude"
```

- [ ] **Add migration/atomicity regressions in test_persistence.py.** Save a v1 snapshot with nonempty history, frontier, held stop, number and unknown orphan entry; load then savev2/reload; assert retained facts. A malformed v2 source must restore none of the candidate history/streams/roster. A valid source survives round trip without gaining a live terminal claim.
- [ ] **Run new tests on unchanged source and inspect failures.** Missing new APIs can establish initial red, but final house probe must also exercise behavioral failures on the base via source-routing/migration drives.
- [ ] **Implement records, resolver and normalization.** Reuse `_record` for folder/number semantics. Existence checks and resolver candidate lookups stay O(1); do not scan all sessions for each hook. Distinct source identities must isolate permission keys, history and streams through normal guarded dispatch.
- [ ] **Implement version import and atomic restore.** Use `new_sessions = SessionManager(background_policy=self.sessions.background_policy)` in phase1 and load/validate there. Phase2 adopts validated roster data into the existing manager (no second validation) and assigns validated objects only. Existing tests that deliberately malformed old state retain their assertions; adaptations document the schema change.
- [ ] **Implement optional PING capability and extend its existing cluster.** Verify ordinary exact reply unchanged and requested capabilities present; unknown future capability is not inferred from ok=true.
- [ ] **Run sessions/persistence/dispatch/context/source-related drive clusters under disposable HOME; audit changed existing assertions.** Commit as feat: track explicit harness identity for Sonari sessions.
- [ ] **Independent task review, then root-owned red probe and diff-scoped mutation in a disposable checkout.** Actual gate scripts are ~/.claude/scripts/red-probe.sh and mutation-gate.sh. Do not mutate a working implementation checkout.

## Task 2: Shared labels and target-specific catch-up selection

**Files:**
- Modify: src/sonari/sessions.py (shared label composer)
- Modify display callsites: src/sonari/daemon/host.py, src/sonari/daemon/features/lifecycle.py, src/sonari/daemon/features/control.py, src/sonari/daemon/features/chooser.py, src/sonari/daemon/features/decisions.py, src/sonari/daemon/features/catchup.py
- Modify: src/sonari/summarizer.py
- Extend owning tests: test_where_roster.py, test_session_announce.py, test_chooser.py, test_decisions_answer.py, test_summarizer.py, existing TEST-MAP catch-up clusters

**Interfaces:** source(session) from Task1; label(session) returns folder wording with source only when the registered fleet contains a known non-Claude agent. Unknown rows retain their folder wording. folder() always returns the actual basename for non-display uses. Daemon._summarizer(session) selects from source(session), passing immutable source/model into selection; the test override remains supported. select_summarizer(config, *, source=None, which=..., popen=...) treats absent source as unknown/digest. Existing explicit summarizer=off remains off. The Codex class is added in its own implementation task; until then Codex/unknown correctly yield digest instead of invoking Claude.

- [ ] **Add mixed-fleet drive regressions before source edits.** Same folder for Claude/Codex yields distinct known labels and stable numbers; a Claude-only fleet preserves existing wording. Cover registration, chooser, where-am-I, permission redirection and catch-up target cue. Preserve silence/quiet/mute behavior, not merely generated strings.
- [ ] **Add target-routing regression.** Catch up Codex while Claude owns voice/workspace; assert no Claude subprocess is selected. Snapshot target source/model with the pinned slice so a later session/model change cannot redirect an in-flight summary. Unknown source yields digest; explicit off remains off.

```python
# The selector is passed the caught-up source, never the voice owner's source.
source = SessionSource(agent="codex", native_session_id=sid,
                       legacy_history=False, model="gpt-6-astra")
assert select_summarizer({"summarizer": "auto"}, source=source,
                         which=lambda name: "/bin/claude" if name == "claude" else None) is None
```

- [ ] **Implement one label composer and replace speech-only folder uses.** Do not replace folder use for terminal focusing, file identity or persistence. A source label must not change shortcut numbers or user-trained clause order. Keep the source naming table small; do not enforce a blanket no-harness-literal relocation across the whole repository.
- [ ] **Route catch-up by captured target metadata.** Explicit global claude configuration does not permit sending a Codex or unknown transcript to Claude. Preserve Claude summary_model=haiku semantics only for explicitly Claude sessions. The later Codex summarizer connects at this seam.
- [ ] **Run affected existing clusters in disposable HOME, commit checkpoint, request independent review, and include changes in final house gates.** Full Codex support is not complete until native ingestion, Codex summary, packaging/doctor and integrated gates also pass.
