# Changelog

## 0.13.1 — 2026-09-08

- Make restore health use the loader's exact version rule: legacy version 1 is
  readable; noninteger versions are rejected. This corrects an upgrade warning
  without changing history migration or retention.

## 0.13.0 — 2026-09-08

- Add Codex CLI native plugin hooks for transcript-backed commentary and finals,
  questions, plans, tools, permissions and session lifecycle.
- Keep Claude and Codex session identity separate, including mixed-session labels
  and catch-up routing. Claude's existing hook mapping remains compatible.
- Use shared allow/deny hotkeys for Codex permissions; questions and plans are
  narrated and re-readable, with answers handled by Codex's native controls.
- Capture transcript watermarks before contacting the daemon; require advertised
  source and transcript capabilities before sending typed Codex events.
- Route Codex catch-up through the target's observed model and attached auth root,
  using the verified isolated narrator profile or the local digest fallback.
- Setup enables native hooks only for an already-enabled Sonari Codex plugin,
  then waits for bounded daemon readiness before its health verdict. Doctor reports
  old-runtime incompatibility and capture degradation separately from reachability.
- Restart the coding-agent CLI after plugin/runtime upgrades and rerun Sonari setup.
  Escape also stops the interrupted Codex session's current and queued speech,
  preserving history and other sessions.

Codex desktop and generic headless stream capture are not covered.
