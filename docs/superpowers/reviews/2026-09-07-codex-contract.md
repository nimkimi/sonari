# Codex CLI integration contract evidence — 2026-09-07

Status: accepted product scope; technical reconciliation in progress. Sonari main c00c104, installed 0.12.1; Codex CLI 0.153.4. Source work is isolated in ../sonari-codex on build/codex-cli. This record supersedes stale assumptions in the August multi-harness plan, not its shared-core product direction.

## Scope already accepted

Complete Codex terminal CLI support using the existing Sonari speech, history, navigation, chooser, catch-up and permission controls, including commentary and final answers. Internal implementation checkpoints are not separate owner commissions. Questions and plans are narrated and answered in the native harness; only actual blocking permissions use Sonari's approve/deny hotkeys. No app-server/ACP driver or product PTY/stdout scraping. No inferred feature removals.

## Measured permission contract

Isolated ordinary Codex TUI using synthetic operations:

- An allow decision on PermissionRequest ran the synthetic marker operation. Event order: PreToolUse(Bash), PermissionRequest(Bash), PostToolUse, Stop.
- A deny decision displayed the hook denial/reason, did not create the marker, and produced no PostToolUse for the denied operation.
- Empty hook stdout exposed Codex's normal three-choice approval prompt. Escape cancelled it without creating the marker.
- A one-second hook timeout with a three-second hook body reported the timeout and exposed the same native prompt. Option three cancelled without creating the marker.
- PermissionRequest lacks tool_use_id even where PreToolUse has it. Sonari must bind the locally-created request object, not borrow an absent native identifier.

Existing Sonari has a real release-before-capture race: on_permission_request returns only session, the daemon unlocks, then its waiter reads the current session pending object. Two overlapping requests can both receive one answer. Root independently reproduced this with a deterministic barrier, inert speech and disposable child HOME. A committed internal plan at ../plans/2026-09-07-permission-request-identity.md binds the object before unlocking; replacement still releases the old request to its native prompt. There is no new FIFO policy.

## Measured question contract

request_user_input is unavailable in exec mode. In ordinary Default-mode TUI, PreToolUse still fires before the tool rejects the call; there is no live picker to narrate. After /plan, the same synthetic question opens the native picker. The hook permission_mode is default in BOTH cases and cannot establish collaboration mode.

The preceding transcript turn_context carries collaboration_mode.mode and a stable turn_id. The observed event_msg types contain no dedicated question-waiting event. Accepted and rejected calls both appear as response_item.function_call; results distinguish them after completion. Therefore a mapper must not blindly announce every PreToolUse request_user_input as a live ask.

In the accepted Plan-mode probe, the native picker auto-added None of the above with optional notes after the two supplied choices. Pressing digit two submitted the second choice immediately; no Enter was required. PostToolUse tool_response was a JSON string containing the selected answer. With two questions, digit two selected the first answer and advanced to question two without a PostToolUse result. Escape on question two interrupted the entire turn, emitted Interrupt, and produced no partial result. Invalidate question options and pending permissions on interruption. Whether interruption also cancels already-arrived Sonari narration is a separately pending owner choice; elapsed time is not approval.

## Completed plans

The native completed plan is event_msg.item_completed with item.type=Plan, a turn_id, and item.text. No AgentMessage was emitted for this plan. A following response_item assistant final_answer repeated the text inside proposed_plan tags but had a different ID; its internal_chat_message_metadata_passthrough.turn_id supplied correlation. Deduplicate this pair by the turn's plan artifact, not equal IDs alone. Both Stop.last_assistant_message and task_complete.last_agent_message were null, so a Stop-only adapter would miss plans entirely.

The measured native picker offers: 1 Yes, implement; 2 Yes, clear context and implement; 3 No, stay in Plan mode. Digit three selected immediately; Escape dismissed the picker. Both returned to the Plan composer without Interrupt or a new turn. No persisted picker-dismissal event was found. Narrate the plan and describe the native controls contextually, without claiming that the picker remains open or making Sonari's permission hotkeys answer it. Synthetic records are in strategy-plan-samples.json alongside the probe findings.

## Confirmed transcript structure and timing

An isolated synthetic exec rollout recorded completed AgentMessage item events and assistant response_item messages for commentary and final_answer. Their IDs and content matched; item_completed preceded its duplicate response_item. The final also appeared in task_complete.last_agent_message. The standalone first timing probe had no hook captures, so it does NOT establish a Stop-versus-file ordering guarantee.

A corrected second timing probe enabled features.hooks and registered capture hooks in its disposable CODEX_HOME/hooks.json. Exactly SessionStart, UserPromptSubmit, Stop and SessionEnd ran; normal user/plugin/Sonari hooks did not run. All four supplied the same exact transcript_path, whose filename and session_meta ID matched session_id. SessionStart, UserPromptSubmit and Stop supplied model; SessionEnd omitted it. Prompt and Stop supplied turn_id. Empty later metadata must preserve the last observed model.

Commentary's duplicate response followed its completed item by 0.192 milliseconds; the final duplicate followed by 0.282 milliseconds. Stop arrived 95.426 milliseconds after the final response was visible in the file. task_complete followed Stop by another 60.141 milliseconds. Stop's final text matched the completed AgentMessage. These are observations on 0.153.4, not a universal ordering guarantee: ingest completed content promptly and use one shared fallback/deduplication path without waiting for task_complete.

The SessionStart hook arrived about 1.77 seconds after session_meta became visible. At that point the file contained startup/context records and no assistant output. Hook standard streams were pipes, while the hook process was a direct Codex child and both had tty ttys005 in ps. CODEX_SESSION_ID and CODEX_THREAD_ID were exposed; inherited CLAUDE_CODE variables were also present, so environment heuristics cannot identify the harness reliably. Explicit hook registration selects the adapter.

Use exact hook transcript_path, session identity, turn identity and message IDs. Do not select the newest file, assume filesystem append ordering from documentation, or attach at daemon-time EOF and silently miss messages generated before registration. Stop.last_assistant_message is a fallback that must share deduplication/turn-close ownership with the reader. Missing/unreadable transcript is source degradation, not evidence that its terminal died.

The first project's local hooks were ignored because that disposable project was not trusted; this does not prove exec lacks project hooks. Bypassing hook-command review does not confer directory trust. Product packaging uses plugin hooks, without a second project/global hook registration.

Remaining empirical gates: safe narrator auth ownership and integrated fresh/resumed reader boundary tests. Scratch evidence is /private/tmp/sonari-codex-hook-probe-20260907/. No live personal transcript bodies belong in fixtures or this record.

## Session identity and migration decision

Keep the shared core's string keys and existing history. Add current explicit source binding to the existing session record, separate from mutable terminal identity. Native Claude/Codex IDs are UUIDs; validate typed input and reject malformed namespace collisions instead of building a universal arbitrary-string key system.

At one ingress boundary, before Ctx.bind, registration, quarantine clearing or permissions:

1. Resolve an established agent/native-ID binding first.
2. An exact unbound legacy raw-ID bucket can continue under either an explicit Claude or Codex claim. This establishes CURRENT binding only; retain unknown historical provenance.
3. Never overwrite a known contradictory binding. A genuinely distinct harness using the same native UUID gets a distinct namespaced key.
4. Ordinary existing Claude raw keys remain stable. New Codex sessions use codex:<native UUID> except when continuing an exact legacy bucket. Untyped compatibility input cannot interpret prefixes or access a known typed namespace accidentally.

Source metadata: agent (unknown/claude/codex), native_session_id, legacy_history, and last nonempty observed model. Keep folder and spoken number semantics. Existing old plugin activity included Codex, so assigning all old history to Claude would be false. Exact-ID continuity avoids splitting every resumed user's pile merely because old versions did not record provenance.

Persist metadata with explicit backward import of v1. Preserve histories, frontiers, stop flags, stable numbers, existing quarantine and existing retention policy. Validate added metadata and key relationships in restore phase 1 using temporary objects; current host assigns history/streams before sessions.load_state, so adding late validation there would violate atomic restoration. Preserve history/streams whose roster entry is missing; unrelated existing orphan defects remain tracked in TEST-MAP.

Use one shared session display label composer for mixed harnesses while retaining folder() as the actual basename. A Claude-only fleet keeps its existing wording. Mixed fleets identify known Codex/Claude sessions where the user chooses or locates them. Unknown history is not retroactively attributed.

## Catch-up decision

Choose the summarizer from the caught-up session's binding, never the foreground/speaking session or whichever executable is found first. Codex summaries must use saved Codex subscription authentication, not Claude or API-key environment fallback.

Use the actual model observed in native hook payloads, with low effort and the existing thirty-second deadline. This avoids inventing a default model or parsing user TOML in Sonari's Python 3.9 stdlib core. Snapshot source/model together with the pinned catch-up slice. Missing/unsupported source or model degrades to the existing digest.

The process must be ephemeral in a neutral temporary directory, without resume/fork, tools, hooks, applications, web, agent recursion, injected project/global instructions or API keys. Exact CLI flags require empirical isolation proof, not inference from read-only sandboxing. Cancel/timeout must terminate and reap the process group. Drain stdout/stderr continuously and bound input/output bytes; the existing Claude runner can block on pipes because it waits for exit before reading. Retain shared digest, speech rendering, cancellation and frontier behavior.

On September 8, a credential-free request capture proved that feature flags alone leave apply_patch/clock/collaboration tools and bundled instructions available on 0.153.4. A sanitized model_catalog_json override, disabling all nonremoved features plus bundled SKILL.md paths and replacing instructions, produced exactly zero tools and only the narrator instruction plus synthetic stdin. Separate ChatGPT-authenticated canary returned Three tests passed in 4.751 seconds (47 input/8 output tokens), with no tool events or saved session. Exact argv, catalog and negative/positive request fixtures: /private/tmp/sonari-narrator-isolation-20260907/. This recipe is version-specific; an unsupported binary/model must degrade to digest. The canary used copied temporary auth, which does not yet establish safe production token-refresh ownership. That final auth lifecycle question is being checked before implementation.

## Packaging and upgrade boundary

There must be ONE Codex hook registration path. This plugin is already enabled through Codex's local marketplace. Do not also write global hooks.json or replace the existing notify setting (used by CUA).

Current official Codex hooks documentation supports a native .codex-plugin/plugin.json hooks override which REPLACES default hooks/hooks.json. The installed plugin-creator skill/validator contradicts this newer contract; runtime proof takes precedence over stale scaffolder assumptions. A disposable plugin containing both a default marker hook and a native manifest override fired exactly the override marker, zero default markers. A second fresh plugin version proved that commands/status.md still migrates into .codex-plugin/migrated-command-skills/source-command-status/SKILL.md with the native manifest present. Existing install/doctor/status/uninstall command migration can therefore continue. No native production manifest has been written yet. Plugin hook environment provides PLUGIN_ROOT/PLUGIN_DATA and Claude-compatible root/data variables; adapter selection remains explicit.

Old Sonari daemons ignore protocol v and extra agent fields; client.ensure_daemon verifies connectivity only. Add an explicit capability check using the existing PING round-trip before emitting typed adapter messages. An old {ok:true} reply lacks the capability and must not receive typed raw UUIDs. A new event envelope alone is not sufficient for prompt fallback latency: old server leaves unhandled messages unanswered until its connection timeout. Installation and doctor must check compatible running source, not just socket existence.

Known independent installer defect to close in integration setup: bounded wait for daemon readiness before its spoken health verdict; current installer sometimes announces failure while startup is still in progress. Normal diagnostic output should not dump raw launchctl state.

## Evidence references

The installed CLI help/generated schema and isolated probes are the version-specific authority. Public supporting contracts: [Codex hooks](https://learn.chatgpt.com/docs/hooks), [noninteractive mode](https://learn.chatgpt.com/docs/non-interactive-mode), [configuration reference](https://learn.chatgpt.com/docs/config-file/config-reference). Transcript contents/availability remain explicitly empirical and unstable.

## Execution notes

The task-specific fresh implementer spawn returned agent thread limit reached despite completed agents. Reused the bounded identity-design agent for the separate permission correction with a committed task brief and isolated checkout; it had performed no implementation. Do not claim a fresh agent was created.

The main full-suite source baseline is 2002 passed, one skipped, five expected failures. All tests/helpers must use disposable child HOME; bytecode disabled and cleared. The first native TUI permission/question probes used disposable CODEX_HOME but inherited OS HOME with user plugins disabled; later probes were instructed to use both isolated OS HOME and CODEX_HOME. This distinction is retained rather than retroactively overstating isolation.
