# Codex hooks, setup and release integration plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans. Complete CLI scope is accepted. No live installation/publication in this implementation task.

**Goal:** Register one explicit Codex hook path, connect target-specific catch-up, and make setup/doctor verify a compatible running daemon before announcing success.

**Architecture:** A native .codex-plugin manifest overrides the Claude default hook file. The existing thin bin entry selects an explicit adapter and verifies daemon capabilities before typed emission. Codex uses the coordinator envelope; Claude keeps its existing mapped event behavior with explicit source. Shared CLI/setup remains the user-facing surface.

**Files:** .codex-plugin/plugin.json, hooks/codex.json, bin/sonari-hook, src/sonari/hooks_entry.py, a small native envelope helper if useful, client.py capability helper if useful, cli/install.py, cli/doctor.py and existing platform hook-doctor seam as needed; narrowly wire host._summarizer/select_summarizer to CodexCliSummarizer. Extend existing hook/bin/install/doctor/summarizer tests and TEST-MAP; add native hook-envelope owner if needed. Update version metadata/README/CHANGELOG accurately for the complete candidate release0.13.0.

## Native hook contract (coordinator interface fixed)

```json
{
  "type": "codex_hook",
  "event": "UserPromptSubmit",
  "payload": "<unaltered parsed native payload object>",
  "attachment": {
    "transcript_path": "<exact absolute native payload path>",
    "size": "<capture-time stat.st_size>",
    "device": "<stat.st_dev>",
    "inode": "<stat.st_ino>",
    "codex_home": "<effective absolute CODEX_HOME, or default user .codex>",
    "term_program": "<TERM_PROGRAM or empty>",
    "tty": "<best-effort controlling tty>",
    "iterm_session_id": "<ITERM_SESSION_ID or empty>"
  }
}
```

Types in the illustration are descriptive: real payload is a dict and size/device/inode are nonnegative integers. No outer session or agent field. Stat the exact supplied path BEFORE contacting/starting the daemon. Missing stat is recoverable degradation; omit unavailable numbers rather than inventing zero or searching directories. Preserve native payload unchanged. Events: SessionStart, UserPromptSubmit, PreToolUse, PostToolUse, PermissionRequest, Stop, Interrupt, SessionEnd.

Coordinator normal completion replies {ok:true}; registration failure for permission returns {decision:null}; successful permission internally captures its pending object and the socket eventually receives {decision:allow|deny|null}. Hook normal requests use bounded ACK waits so synchronous native hooks keep ordering without a guaranteed socket-timeout delay. Permission socket waits use existing130-second outer/120-second daemon semantics, while coordinator registration itself is bounded2seconds. Any failure prints no decision, returns zero and exposes the native prompt. Never auto-allow or fall back to simulated keys.

## Packaging and compatibility

- Native manifest hooks="./hooks/codex.json" replaces hooks/hooks.json; isolated runtime probe verified this, and commands/*.md still migrate into Codex skills. Use the proven native schema rather than the stale plugin-creator validator's rejection of hooks. Preserve migrated install/doctor/status/uninstall commands.
- Codex commands invoke `bin/sonari-hook --agent codex <Event>` using supported plugin-root expansion. Quote root paths safely, including spaces. Keep existing `bin/sonari-hook <Event>` as Claude compatibility. Parse arguments without exposing raw stdin or breaking SONARI_CAPTURE's event naming; catch malformed inputs and exit zero as before.
- Register each native event once, synchronously with appropriate bounded native hook timeouts. No overlapping PreToolUse matchers causing duplicate tool/choice announcements. Do not also write global/project hooks.json or replace notify. No production hook-trust bypass flags or automatic project-directory trust changes.
- Typed Claude mapped messages include agent=claude and native session/model metadata where present, including the FIRST foreground message. Do not infer source from inherited CLAUDE_CODE variables. Preserve actual Claude prose/permission/control behavior.
- Before sending typed Claude messages require session_source>=1; Codex requires both session_source>=1 and codex_transcript>=1 via requested PING capabilities. An old {ok:true} alone is incompatible. Fail quietly/promptly to native behavior; never deliver typed raw UUIDs to an old daemon. Preserve uninstall's existing gate against respawning an intentionally removed app.
- Native hooks feature must be enabled for configured Codex integration. Inspect the installed CLI's supported configuration/plugin commands; prefer its configuration command over ad-hoc TOML rewriting. Any setup update is scoped to enabling hooks for an already-enabled Sonari Codex plugin, preserves all other configuration, and is tested in disposable HOME/CODEX_HOME. Do not run it against live config in this task. Native trust stays a normal Codex user control.

## Catch-up and diagnostics

Wire Codex selection only for an explicitly Codex pinned target with its observed model and coordinator source_context.codex_home. The coordinator context is immutable, with native_session_id/model/codex_home/transcript_path. Construct CodexCliSummarizer(model=...,codex_home=...,executable=...) cheaply; summarize performs all IO/preflight on its worker. Source/model and auth root must be captured together before worker launch. No daemon HOME, executable-order or another session fallback. Unknown/missing attachment/source/model still uses digest; explicit summarizer=off remains off; Claude-only summary_model remains unchanged. No process-runner changes in this task.

Doctor must distinguish a reachable old daemon from one supporting new hook capabilities. Report Codex capture degradation/status without treating a missing transcript as terminal death. A freshly installed system with no active Codex session is not broken merely because no file is attached. Verify plugin/config enabled state using supported read-only outputs or narrowly validated configuration, never cache existence alone. Preserve Claude-only installations as a valid configuration; do not require every optional harness.

Installer waits for bounded daemon readiness before its spoken health verdict. Poll the capability PING after successful start using injectable clock/sleep and a finite deadline (ten seconds maximum), then run the existing doctor verdict once. A startup timeout reports failure honestly; optional unconfigured harnesses are not startup failures. Do not emit an early false failure followed by success or dump raw launchctl state during ordinary diagnostics.

## Candidate release and verification

Update all existing version sources together to0.13.0 and describe Claude Code plus Codex CLI support accurately. README should explain shared controls, native questions/plans, both commentary and finals, restart after plugin/runtime upgrade, and the version-specific safe narrator profile/digest fallback. Do not promise desktop-app support, generic headless stream capture, remote publication or removal of unused features. The owner's pending interruption-audio choice remains pending; do not invent a shipped default or perform live installation.

- [ ] TDD: existing Claude entry remains compatible; explicit Codex routing despite inherited Claude variables; exact early stat watermark; malformed/no-stat/space-containing root; both capability requirements and old-daemon quick fallback; permission allow/deny/null/timeout stdout; one hook registration; command migration manifest fixture; no global hooks/notify mutation; uninstall gate.
- [ ] TDD: target model/auth-root snapshot reaches Codex class while Claude owns voice; missing attachment uses digest; global off preserved; startup becomes ready after bounded delay without false verdict; timeout honest; old reachable daemon detected; Claude-only doctor remains valid; Codex plugin disabled/configured states truthful.
- [ ] Every test/helper child disposable HOME, and CODEX_HOME for any Codex invocation. Disable/clear bytecode before/after; inspect HOME residue before cleanup. Use existing test interpreter/owners; no live audio/auth/config/plugin/cache changes.
- [ ] Run focused affected clusters, commit green without AI attribution, report interfaces/test tamper audit and actual evidence. Root handles independent review, full suite/red/mutation, native synthetic end-to-end probes, backup and final authorized installation. Do not publish or push.
