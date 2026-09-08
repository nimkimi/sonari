# Native Codex coordinator implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans. This integrates the accepted complete Codex CLI experience; no separate feature approval is required.

**Goal:** Feed completed native Codex commentary, final answers, plans and questions into shared Sonari history/playback while preserving session identity, native permission fallback and daemon restart continuity.

**Architecture:** One lazy daemon-owned coordinator serializes bounded hook jobs and fair transcript reads. Exact hook-provided file attachments have committed cursors and pure CodexMapper state. File parsing is outside the host lock; accepted cursor/mapper/history state is committed together inside it. A private host apply seam distinguishes validated live hook activity from file ingestion. No detached watcher, product PTY/stdout scraping, app-server, ACP or directory search.

**Prerequisites:** source identity b02554b, routing/labels 218c3ac, mapper 1fcb0db; all integrated into build/codex-cli. Independent static reviews clean after recorded corrections; root owns ongoing separate mutation gates. Narrator class is implemented on another branch and will connect through this coordinator's immutable attachment context.

## Scope and file ownership

Create src/sonari/daemon/codex.py (coordinator), narrowly scoped reader helper if separating file mechanics improves clarity, and tests/test_codex_reader.py plus tests/test_codex_coordinator.py. Modify src/sonari/daemon/host.py, registry/feature registration/protocol as needed, history.py for explicit historical message insertion, and existing decision rendering only for Codex-native advisory semantics. Extend owning history/persistence/dispatch/decision tests and TEST-MAP. Add a narrow mapper bootstrap API only if its existing operations cannot express the validated bootstrap without replay.

Do NOT implement plugin manifest/bin hook entry/installer/doctor or narrator process internals in this task. The next packaging task will produce the tested wire envelope. Do not change existing Claude message semantics or existing session-end/retention policy.

## Wire and worker interfaces

Use a new codex_hook envelope with event name, native payload and attachment metadata nested below the envelope. Do not put an unvalidated raw session at the outer session field: existing handle_message clears quarantine for any truthy session before dispatch. Native payload is the measured Codex JSON; attachment includes exact transcript_path, capture-time size/device/inode where available, effective codex_home, and best-effort terminal identity from the hook process. Missing file stat is a recoverable capture error, never a newest-file lookup.

SpeechDaemon._handle_message_guarded dispatches/enqueues source work outside the transaction, or handles a private source-work sentinel after releasing it. Ordinary dispatch still has a registered handler so protocol completeness remains honest. A socket caller waits on bounded completion outside the host lock. The worker returns the existing captured {session,pending} permission sentinel; only the socket waiter calls _await_permission_decision, never the worker.

Suggested coordinator API: submit_hook(envelope, timeout_s) -> reply-or-pending; snapshot()/validated restoration; source_context(internal_session) -> immutable model/auth-root attachment snapshot; stop()/join(). Constructor has no IO or running threads. Start one worker lazily on first work; no thread per session. Queue capacity and read budgets are explicit constants with test seams. Per-session ordering is strict; other sessions and hotkeys remain serviceable behind a large read barrier.

Capability response adds codex_transcript=1 alongside session_source=1 only when this path exists. Ordinary PING stays exactly {ok:true}. Version fields or socket existence are not capability evidence.

## Attachment and initial bootstrap

Validate native UUID and explicit Codex source before mutating registration. Validate the exact opened regular file's capped session_meta header matches native UUID. Capture initial no-backfill boundary from the HOOK's size/identity, not later daemon EOF. Revalidate file identity around opening/reading. A replaced file with matching header may be reattached under a new generation, but cannot replay pre-boundary content. An incompatible/missing file produces capture degradation, without unregistering its terminal or discarding shared history.

Keep Attachment durable facts: native/source key relationship, exact path/file identity, complete-line committed cursor, mapper snapshot, native-to-integer history turn bindings, effective codex_home. Runtime facts: active flag, generation, partial bytes, queued jobs/deadlines and status. Snapshot only validated durable facts. Read bounded byte chunks; buffer incomplete UTF-8/JSONL without consuming their cursor. Bound record size, per-cycle bytes/records and total pending buffer. Oversized/malformed records are diagnosed consistently and skipped only at a known line boundary; never silently truncate text as successful capture. Do not log transcript bodies or auth.

First attachment reads a capped suffix ending at captured size for metadata only. Do not feed all historical messages through the mapper. A Submit hook supplies its authoritative turn UUID: open that turn, then seed matching task_started collaboration mode and turn_context metadata. Header/context present before SessionStart must not disappear merely because narration starts after the boundary.

SessionStart alone retains no-FLUSH behavior. It registers/identifies the session without inventing a prompt from historical context. If fresh post-boundary output arrives for a turn already started before attachment and no Submit arrives, adopt the verified native turn through a narrow bootstrap path, allocate its history group, and narrate the new output without clearing another session's audio. Tests cover this initial-hook ordering explicitly.

## Hooks, barriers and activity

Ordering-sensitive hooks carry a fixed byte watermark, especially Submit, Stop, Interrupt and PermissionRequest. Read complete records through that watermark before applying the hook; do not chase moving EOF. A partial final line remains pending. Split a large barrier into continuation batches with fairness, keeping later same-session work behind it.

For Submit, foreground refresh and the first turn's FLUSH occur in the same host transaction. File task_started and Submit claim the same applied-turn fact; never increment integer history turn or clear arrived commentary twice. Repeated Submit may refresh terminal/source metadata, but cannot re-FLUSH an already-applied turn. Backlog caught up during restored-reader activation is retained in history without an unsolicited replay before the new prompt boundary.

Give hook queue/barrier jobs a finite deadline. If PermissionRequest cannot be registered within that budget, cancel the EXACT job and return native fallback promptly. Check its cancellation/generation immediately before creating a pending object, so a timed-out socket cannot leave a ghost ask. Captured permissions also expire/release on interruption, superseding prompt, shutdown and session end without auto-approval. Preserve request replacement behavior from the completed permission fix.

Stop runs through the mapper after its barrier; final fallback and later file duplicate/task_complete share state. A stale Stop cannot end the new turn or replay old speech. Interrupt always invalidates the matching question and pending permission and suppresses stale completion. The owner has a pending choice about cancelling already-arrived audio. Implement and test a narrow explicit stop-audio versus keep-audio seam, with NO new shipped default or installation until that choice arrives. Both branches preserve history and other sessions' speech. Do not conflate interruption with permanently muting the session.

Only validated native hook activity clears restoration quarantine and activates a reader. File-generated events use a private application seam that bypasses fresh-activity/lifecycle interception; readable files are not liveness evidence. Existing terminal witness/focus policy remains authoritative.

## Shared history and native advisory rendering

Persist native turn UUID to assigned integer history-turn bindings when first applied. Retain bindings while referenced by retained history or mapper recent turns; bound them by those bounded stores, not a fixed32 limit that could orphan still-retained turns.

Add a narrow complete-message history insertion API with explicit existing turn ordinal, distinct message IDs and sentence sequence. It must not move current_turn, alter the live assembler, clear options or enqueue speech. Do not temporarily overwrite history._turn_id. Preserve turn ordering by assigned ordinal when an older turn's first content arrives late (current turn_ids derives first-occurrence order and needs the narrow adjustment). If an ancient unbound turn is outside retained history/mapper state, do not borrow the current turn; mark that capture gap and leave its original rollout intact.

Live completed text uses shared assembly/history/queue behavior. Late/history-only text uses the explicit insertion path and remains unread for catch-up. No second playback engine. Validate/split text before commit. Native questions use call-ID ownership so stale results cannot clear a newer question; malformed/Default/unknown-mode question attempts cannot claim a live picker.

Codex question rendering includes supplied options plus the measured native None of the above/notes choice, immediate digit selection, arrow navigation between multiple questions, and Escape interrupting the turn. Plans narrate completed Plan text once with contextual native options: implement; clear context and implement; stay in Plan mode. Dismissal is unobservable, so advisory reread cannot claim the picker is still open. Keep the existing terminal advisory frame and reserve Sonari approve/deny exclusively for actual blocking permissions. Claude's existing cues remain unchanged.

## Atomicity, persistence and teardown

SessionState.transaction is a non-reentrant lock, NOT rollback. Stage file decoding, mapper cloning, validation and complete domain events first. Do not recursively call _handle_message_guarded while holding it. Build a commit path whose history/cursor assignments cannot raise from external parsing/IO; external speech effects must be safely contained/deferred after accepted state. Exercise injected apply/parse failures so a snapshot never acknowledges uncaptured text, nor persists captured text with a cursor guaranteed to duplicate it on restore. Avoid introducing a generic transaction framework or copying the entire daemon for each record.

Validate attachment state in restore phase1 alongside source/history/stream candidates, then adopt in phase2. Restore all readers inactive; apply existing staleness removal to their metadata too. Older v1/v2 snapshots without attachments remain valid. Respect the injected SessionManager identity.

Shutdown stops accepting jobs, cancels queued permission registrations, releases captured pending waiters, stops polling and invalidates in-flight generations. Join the worker outside host lock before final persistence flush. Never drain to moving EOF on shutdown. SessionEnd follows existing lifecycle/history clearing and removes its attachment; no new retention policy.

## TDD and delivery

- [ ] Consult TEST-MAP; add pure file-mechanics and integrated coordinator owners, extend existing history/decisions/persistence owners rather than duplicate infrastructure.
- [ ] Red tests: appended commentary/final without MessageDisplay; paired records/Stop exactly once; Plan/null Stop; bootstrap metadata before hook; capture-time versus later EOF; duplicate Submit with already-arrived text; two same-native-ID harnesses; Unicode/partial lines, wrong header, late creation, truncation/rotation, oversized/malformed lines; fair large barriers; cancelled registration never leaves pending permission; file failures preserve liveness/history; restored inactive state and atomic cursor/history; late old-turn insertion/order; all question/plan semantics; both interruption audio branches.
- [ ] Use real temporary files and the actual coordinator worker for ordering tests with deterministic barriers. Use inert speech/terminal/process backends. Every test/helper child has disposable HOME, bytecode disabled/cleared before/after, residue inspected before cleanup. No live audio/auth/config/plugin changes.
- [ ] Run focused affected clusters, report actual failures and state/latency evidence, commit green without AI attribution. Root performs independent review, house red/mutation and final integrated native probes. Stop after coordinator report; packaging/doctor/installation remains a separate dependency of the same complete CLI deliverable.
