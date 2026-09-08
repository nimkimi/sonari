# Codex event translation implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans. This is an internal checkpoint of the already-approved complete CLI integration.

**Goal:** Translate measured Codex rollout records and native hooks into one deterministic sequence of speech/history events, without duplicate commentary, finals, plans or completion cues.

**Architecture:** A pure, serializable per-session mapper owns native turn/item deduplication. A later daemon-owned file coordinator supplies validated records and ordered hooks, then commits mapper state and shared history together. This task builds the mapper only; it does not start processes, read files, emit socket messages or change playback.

**Tech stack:** Python 3.9+ stdlib, existing pytest conventions. No new runtime dependencies.

**Contract:** ../reviews/2026-09-07-codex-contract.md. Synthetic measured evidence lives under /private/tmp/sonari-codex-hook-probe-20260907/, especially timing2-out and out/strategy-*-samples.json. Copy only minimal synthetic records into tests, removing machine paths and unrelated prompt/context material.

## Task: Native event mapper

**Create:** src/sonari/adapters/__init__.py, src/sonari/adapters/codex.py, tests/test_codex_adapter.py. Update TEST-MAP.md with this new pure-mapping owner; existing Claude hooks_entry tests remain authoritative for Claude.

Suggested public interface (small equivalent names are acceptable if documented):

```python
class CodexMapper:
    def __init__(self, native_session_id): ...
    def record(self, record: dict) -> list[dict]: ...
    def hook(self, event: str, payload: dict) -> list[dict]: ...
    def to_state(self) -> dict: ...
    @classmethod
    def from_state(cls, state: dict): ...
```

Output is an internal domain-event list, not the public socket protocol. Each session-scoped event carries native session and turn identity. Kinds cover assistant text, plan, tool, question, question completion, turn start, turn completion and interruption. Include phase, stable item/call ID and original validated question structure where relevant. Add a live/history-only disposition for late content; the mapper must not directly decide how Sonari cancels queued audio. Source/model and terminal registration belong to the later coordinator/shared session layer.

### Turn identity and ordering

- Validate the constructor session UUID. A session_meta with a different ID or an item_completed thread_id contradicting it is rejected without state mutation. No UUID-based harness guessing.
- task_started carries turn_id and collaboration_mode_kind. turn_context provides turn_id, model and collaboration_mode.mode. The hook's permission_mode does not identify Plan mode.
- UserPromptSubmit and task_started for the same turn open it once. A new turn supersedes the prior live turn. A delayed old hook/record must not reopen it or reset the new turn's options/queue.
- Emit turn completion once across Stop and task_complete, including null final text. Preserve nonempty final fallback through the same assistant/plan deduplication path. A duplicate Stop must not emit another cue.
- Interrupt and turn_aborted for the same turn emit one interruption event. An interrupted turn cannot later emit live prose/questions/completion cues. Invalidate its pending question even without PostToolUse. Whether already-arrived audio stops remains an owner choice outside this pure task.
- A newly observed assistant item from an older closed turn can be retained as history-only, with its original turn identity. It cannot close or narrate over the current turn. Known duplicates remain suppressed. An unassignable/malformed record cannot borrow the current turn merely to produce output.

### Assistant text and plans

- Prefer measured event_msg.item_completed AgentMessage content, supporting its actual Text blocks, commentary and final_answer phases. Ignore user/system/developer messages, reasoning, token counts and unrelated item types.
- response_item message with role=assistant is a fallback. Its metadata turn_id and matching message ID deduplicate the completed-item pair in either arrival order. Two distinct commentary items with identical text are both valid; do not globally hash-deduplicate prose.
- event_msg.item_completed Plan uses item.text and turn_id. The duplicate response_item final is wrapped in proposed_plan tags and has a DIFFERENT ID. Recognize the exact wrapped-plan shape, normalize wrapper/boundary whitespace, and deduplicate this plan pair by turn and plan content in either arrival order. Do not strip arbitrary inline XML-like content from ordinary prose.
- A normal final and Stop.last_assistant_message with the same text in the same turn produce one final. task_complete.last_agent_message is the same fallback class. If only fallback exists, it must be emitted. Later matching completed/response records are duplicates. Content from different turns never deduplicates solely because text repeats.
- Empty/nontext content is ignored; malformed field types must not stringify dictionaries into narration. No arbitrary text truncation hidden as successful ingestion.

### Tools and native questions

- PreToolUse ordinary tools yields a short, speakable tool summary using the measured tool_input structure; full commands need not enter the spoken summary. Reuse or narrowly share the existing pure summary helper where appropriate without moving unrelated Claude implementation.
- For request_user_input, use PreToolUse (tool_use_id) or response_item.function_call (call_id), JSON-decode arguments defensively, and narrate only when that SAME turn is known to be in Plan mode. Default/unknown mode cannot claim a live picker. Deduplicate by call identity across hook/record in either order.
- Preserve supplied question IDs, headers, text, options and descriptions after shape validation. Do not invent multiSelect. The later shared renderer adds the measured native extra choice and control cue; mapper output remains semantic.
- PostToolUse for a matching request_user_input closes that question; tool_response can be a JSON string. function_call_output is the fallback completion signal. Do not record answers as assistant prose or narrate raw JSON. A stale result cannot clear another call's question.
- PermissionRequest produces a permission domain event with turn identity and validated tool summary; it has NO native tool_use_id in measured payloads. Do not fabricate one or use the last PreToolUse ID. The daemon creates the exact pending object. Hook retransmission is not grounds to share independent permissions by text.
- SessionStart/SessionEnd remain coordinator lifecycle operations; the mapper may expose validated metadata but must not discard shared history or make foreground changes.

### State, failure and bounds

- Serialize enough current/recent turn state to preserve deduplication and cancellation across a daemon snapshot. from_state validates types, schema and native UUID before returning a usable mapper. No partially-applied restore.
- Use exact bounded recent-turn/item tracking; choose explicit constants with comments and tests. Do not use probabilistic filters: a false positive must not suppress a genuinely new turn. Only an explicit fresh start boundary can open a turn; unmatched content, Stop or Interrupt cannot do so. The later coordinator owns ancient-start replay prevention through its monotonic committed file cursor, attachment epoch and expiration of queued hook work. Retained recent starts are deduplicated exactly. Document this ownership precondition rather than retaining unbounded tombstones or guessing order from UUID syntax.
- Pure mapper calls have no imports that touch HOME, filesystem, subprocesses, speech or sockets. No broad exception that hides programming errors; malformed external records return no events or a structured diagnostic consistently.

### Execution and verification

- [ ] Inspect TEST-MAP and minimal synthetic fixtures; state the new-owner decision.
- [ ] Write failing table/sequence tests before implementation. Exercise full sequences, not only one field at a time: paired commentary/final plus Stop/task_complete; Plan/wrapped final/null Stop; hook-before-record and record-before-hook; repeated text across items/turns; new prompt plus delayed old Stop; question in Default versus Plan; multi-question interrupted before result; invalid session/type/JSON; restore between duplicate records.
- [ ] Implement the mapper and state validation; keep it independent of the daemon's evolving source-identity branch.
- [ ] Run its focused tests and existing hooks_entry tests using disposable child HOME, bytecode disabled/cleared before and after. Inspect HOME residue before cleanup. No live runtime/config/auth changes.
- [ ] Commit green with no AI attribution. Report actual red failures, tested invariants, changed-test audit and any unresolved contract ambiguity. Root owns independent review, house red-probe and diff-scoped mutation before release.

## Integration constraints for the subsequent coordinator task

The mapper is not installed alone. The daemon will own a single lazy bounded worker, exact hook-provided file attachment, partial UTF-8/JSONL buffering, fair read budgets and state persistence. Start/submit hooks capture a file offset before contacting the daemon; initial attach must not seek a later EOF and lose output. Existing saved cursors can continue after fresh live activity; a new install does not automatically backfill an old rollout. The file header must match the source UUID. Missing/unreadable/truncated/rotated files are capture degradation, not terminal death.

Native hook processing and background file polling share one ordered owner. The worker performs file I/O outside the daemon lock, commits accepted event batches and their acknowledged cursor/mapper snapshot under the same transaction, and never blocks waiting for a permission answer. Socket waiters receive the already-captured pending object. Restored readers remain inactive until fresh harness activity; no synthetic liveness claim clears quarantine. Cancel/shutdown must join the worker before the final persistence flush. Capability checks precede all typed hook emission; old daemons fall through promptly to native permission UI.
