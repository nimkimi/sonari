# Changelog

## 0.15.0 — 2026-10-04

- Codex catch-up always uses the local digest. The summarizer was pinned to
  Codex 0.153.4 and never ran on 0.154, so it is gone.
- The Codex helper sleeps while no Codex session is open instead of polling.
- Claude Code hooks skip the capability check, so a daemon older than the hooks
  plays its version-drift cue instead of going silent.
- A malformed saved session is dropped on its own at restore instead of
  emptying the whole restore; the drop is logged.
- Codex permission prompts, tool lines and final replies still speak when the
  transcript can't be read, for any turn Sonari saw start.
- Holding ⌃⌘Tab keeps the voice where it is; chooser previews say ", decision"
  for a session waiting on one.
- Agents can no longer invoke `/sonari:uninstall`.
- Install names the configured voice (or the system default) instead of
  guessing a "best" voice.

## 0.14.0 — 2026-10-03

- Remove the `sonari minqueue` command and `/sonari:minqueue`. `minqueue` stays
  a config-file setting.
- Doctor reports a missing or off-PATH launcher as one row instead of two, and
  names keymap.json entries that Sonari ignores.
- Stop registering the unused `idle_prompt` notification hook.
- Remove the unused `background_policy` setting. The call-sign speaking rate is
  now fixed, so the `spearcon_rate` setting is gone.
- Internal: message-type completeness is derived from the protocol, stale
  Windows references are gone, and playback cue tests check behaviour instead
  of source shape.

## 0.13.2 — 2026-09-11

- Preserve native Codex voice metadata so Sonari keeps assistant replies in
  history without automatically repeating Codex audio. Manual history controls
  and subsequent ordinary text/CLI narration continue to work.
- Let Codex handle requests assigned to its automatic reviewer immediately,
  avoiding Sonari's unnecessary permission announcement and manual timeout.
  Manual or unknown review policies keep Sonari's existing approval controls.
- Preserve consumed turn metadata across delayed restart hooks and recover
  missing legacy fields within the existing bounded metadata window.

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
