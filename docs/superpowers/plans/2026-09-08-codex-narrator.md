# Codex narrator and bounded process runner implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans. Complete CLI scope and subscription-backed catch-up are already accepted.

**Goal:** Summarize a pinned Codex catch-up slice through the user's subscription with no model tools, unrelated context or credential-refresh authority; bound and cancel both CLI summarizers reliably.

**Architecture:** Add CodexCliSummarizer behind the existing SummarizeResult seam. Its worker performs compatibility/auth preflight, builds disposable homes and invokes a verified tool-free CLI. A shared subprocess runner continuously drains pipes, enforces byte/deadline limits, kills and reaps on failure. Selection/wiring is a separate integration step after per-target source routing lands.

**Create:** src/sonari/codex_summarizer.py, src/sonari/subprocess_runner.py, tests/test_codex_summarizer.py, tests/test_subprocess_runner.py.
**Modify narrowly:** src/sonari/summarizer.py (Claude runner only, preserving selection work on another branch), existing Claude process tests in tests/test_summarizer.py, TEST-MAP.md.

## Proven configuration and auth ownership

Version-specific evidence: /private/tmp/sonari-narrator-isolation-20260907/ and /private/tmp/sonari-narrator-bundled-proof-20260908/. Exact bundled-catalog argv and feature/skill overrides are preserved in the latter. Auth-only canary with an EMPTY refresh token passed in 4.465 seconds using 47 input and 8 output tokens. No product implementation may use a usable refresh token or the source CODEX_HOME as its working home.

The verified executable resolves from /opt/homebrew/bin/codex to /opt/homebrew/Caskroom/codex/0.153.4/bin/codex, SHA256 b973d440acac501fd2594a43e7ca9ce41e0a65b9dfb28d0d7a7837c99e1261e3. Feature flags alone leave tools available on this build. The sanitized catalog is required. Unknown binaries/models fail to the existing digest, without making a network call. Keep this allowlist explicit and documented; adding a build requires repeating the credential-free structural fixture. Hash incrementally and memoize only against resolved path/file identity/size/mtime; do not perform expensive preflight in a daemon transaction.

Read model metadata offline with `codex debug models --bundled`, from disposable HOME/CODEX_HOME and empty cwd; the JSON shape is {models:[...]}. Select the exact observed source.model slug. Sanitize only that model into a one-model catalog, setting apply_patch_tool_type=null, experimental_supported_tools=[], tool_mode=null, multi_agent_version=null, supports_search_tool=false, include_skills_usage_instructions=false, include_plugin_usage_instructions=false and include_apps_usage_instructions=false. The bundled-catalog request fixture confirms zero tools and precisely narrator instruction plus synthetic stdin. Do not depend on a synthetic or user models_cache.json.

Use the exact tested `exec --ignore-user-config --ignore-rules --ephemeral --skip-git-repo-check -s read-only -C <empty cwd> -m <observed model> --json --output-last-message <private final file>` invocation, stdin `-`, low effort, approval_policy=never, forced_login_method=chatgpt, built-in openai provider, file auth, replacement model instructions, project_doc_max_bytes=0, updates/web/context/apps/permissions/collaboration instructions disabled. Preserve all verified feature overrides (every nonremoved feature false, skip_host_skill_discovery true), experimental_request_user_input disabled, and bundled skills disabled by exact temporary SKILL.md paths. A neutral directory alone or a prompt saying not to use tools is insufficient.

CodexCliSummarizer accepts the captured source model and an explicit source codex_home plus an injectable executable/runner seam. The later native hook captures its effective CODEX_HOME (environment or default home) as adapter attachment metadata. Snapshot that directory with the pinned catch-up target, not the voice owner, daemon HOME, newest file or another session. Missing attachment/model/credentials yields digest; no cross-harness auth fallback. Source identity stays in SessionSource; adapter-specific file/auth-root attachment belongs to the coordinator.

Read `<source codex_home>/auth.json` without modifying it. Require recognized ChatGPT auth and typed nonempty access/id/account fields. Decode the access JWT claims for expiry scheduling (not as a cryptographic trust claim); require more than six minutes remaining. Require an unchanged valid timezone-aware last_refresh between seven days ago and one minute ahead. Unsupported, keyring-only, malformed, expired or near-expiry credentials yield failure before model execution.

Write a 0600 auth.json in a 0700 disposable CODEX_HOME containing only auth_mode=chatgpt, OPENAI_API_KEY=null, unchanged last_refresh, tokens.id_token/access_token/account_id, and refresh_token="". Never copy the original object wholesale. Empty refresh attempts may fail on a 401, but cannot rotate the user's refresh chain. Never renew, copy auth back, rewrite timestamps, auto-login, or print tokens. Use a separate empty OS HOME and neutral cwd. A shared CODEX_HOME was empirically rejected: it injects global AGENTS.md and personal skill metadata despite the tested ignore flags.

Use an environment allowlist containing only executable/platform essentials and the disposable HOME/CODEX_HOME, TERM=dumb. No OPENAI_API_KEY, CODEX_API_KEY, provider overrides, PYTHONPATH, SONARI_CAPTURE, inherited harness/nesting/plugin/agent context, proxy credentials or arbitrary user env forwarding. If a supported platform requires a variable, add it deliberately with a test. Clean the entire disposable tree in finally, including Codex's temporary databases and generated bundled skills; ephemeral suppresses rollouts but not all files.

## Shared process runner

Preserve SummarizeResult and existing catch-up rendering/frontier/cancellation behavior. Return failed results for any preflight/process/schema/limit problem so the existing digest covers the WHOLE pinned slice. Never truncate the supplied slice and then claim coverage of all of it.

Suggested limits: 128 KiB UTF-8 input, 512 KiB combined stdout/stderr, 16 KiB final text, and the existing 30-second overall deadline. Constants must be injectable in tests. Reject oversized input before spawn, kill on output overflow, reject oversized/invalid final output. Bound offline preflight command output separately to the measured catalog size with reasonable headroom (4 MiB). The overall summary budget includes preflight, not a fresh 30 seconds for every subprocess.

Feed stdin and drain both output pipes concurrently while observing deadline/cancel. Use a process group/session as the existing runner does. Timeout/cancel/overflow terminates the group, escalates to kill if required, and reaps the direct child. Avoid waiting for exit before pipe reads, blocking stdin writes on the controlling thread, unbounded communicate buffers, or a cancelled worker publishing success. Close owned pipes and join drain helpers with bounded waits. Preserve Windows fallback behavior where process groups differ; do not add a platform dependency.

The Claude summarizer adopts this runner without changing its command, model/auth policy, output parser or target routing. Keep its existing nesting-variable handling. Codex reads its private output-last-message only after successful execution and validates nonempty bounded text; exact format can remain plaintext through the existing SummarizeResult seam. Do not introduce a second speech renderer.

## Verification and delivery

- [ ] Read TEST-MAP and existing summarizer owners. Extend the Claude owner and add separate runner/Codex owners because process mechanics and authentication isolation are independent failure surfaces.
- [ ] TDD with real harmless child-process regressions: output larger than pipe capacity before exit; stdin backpressure; simultaneous stderr; deadline; cancellation; a child/grandchild holding pipes; overflow; nonzero exit; no zombie after kill. Tests must be bounded and never touch audio/network/live HOME.
- [ ] TDD auth/config tests with fake secrets: only allowlisted auth fields survive; refresh is empty; no source writes; near-expiry/stale/malformed/API auth rejected; exact environment; no inherited instructions/tools/config; correct observed model; unsupported binary/model preflight refusal; whole-slice oversized fallback. Never use actual tokens in fixtures.
- [ ] Implement and run focused existing/new tests under disposable child HOME, bytecode disabled and cleared around runs; inspect residue before cleanup. Every helper process follows the same isolation.
- [ ] Reproduce the zero-tool request shape using the credential-free localhost fixture against the implemented argv builder in a disposable test setup. Network binding may require sandbox escalation; no real auth is needed. Compare all tool-bearing fields and input context, not only the presence of flags.
- [ ] Commit green, no AI attribution. Report actual tests, base failures, changed-existing-test audit and evidence paths. Root owns independent review, house red/mutation and integrated final gates. No live install/config/plugin changes and no selector wiring in this task.
