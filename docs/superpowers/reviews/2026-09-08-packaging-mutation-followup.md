# Packaging mutation followup — 2026-09-08

## Scope and result

Test-only followup from `81278f8`, with additive test checkpoint `37426da`. Seven existing owners gain 19 test functions / 36 collected cases. No production source changes are included. All seven test files retain their exact `81278f8` byte prefixes, including all 289 pre-existing assertions. The final small adjustment supplies fake sleep alongside fake clock in the new zero-budget readiness case.

The original house gate (`1b64bf6` → `6645def`) remains untouched: **314 mutants = 229 killed, 73 survived, 2 timeout, 10 suspicious**. Every one of its 85 nonkills was replayed with its exact source patch in a new disposable worktree. Final replay: **55 assertion kills, 30 justified survivors, zero timeout/suspicious**. Combined accounting is therefore **284 killed + 30 individually disposed survivors = 314**. This is a bounded followup of original nonkills, not a new full mutation sweep or independent approval.

All ten originally suspicious cases and both originally timed-out cases now fail behavioral assertions. ID 91 allows a zero-budget readiness probe; ID 99 suppresses sleep in the final ≤1 second and spins. A bounded fake-clock read guard makes both fail deterministically. In particular, ID 99 is CPU/polling evidence, not evidence of an unbounded real-clock production hang.

## Cases and verification

Existing owners cover exact native event envelopes and watermarks; source identity captured before later environment changes; supported setup CLI argument and text/bytes boundaries; optional versus enabled harness doctor health; failure-only install reporting; zero, boundary and capped readiness budgets; and authenticated capability framing. No mock-only daemon flags or unrelated new owners were added.

Final focused verification: **239 passed, 3 deselected** across the twelve original owners (`green.log`, 19.70 seconds). The three deselected local-socket cases separately passed in 0.07 seconds under the approved isolated runner. Together these cover all **242** collected focused cases. The corrected fake-clock case also passed alone. The controller owns final house red/full gates, integration and independent review; this followup does not claim those have been rerun.

Every pytest child used a fresh disposable HOME and CODEX_HOME, an inert Codex PATH executable, and disabled bytecode. Post-run HOME/CODEX_HOME residue and bytecode inspections were empty in every final result. Three socket cases used only local listeners; no native auth, model call, live configuration or installation was performed.

## Reproduction and evidence

- Original immutable gate: `/private/tmp/sonari-packaging-gates-20260908/`.
- Followup runner, metadata, exact patches, per-ID logs, final results and detailed dispositions: `/private/tmp/sonari-packaging-mutation-followup/`.
- Disposable replay worktree: `/private/tmp/sonari-packaging-mutation-followup/wt` (production files restored after the replay).
- Focused green: `/private/tmp/sonari-packaging-mutation-followup/green.json` and `green.log`.
- Socket green: `/private/tmp/sonari-packaging-fixes-20260908/packaging-mutation-socket-green.log`.
- Corrected-clock green: `/private/tmp/sonari-packaging-fixes-20260908/packaging-zero-budget-green.log`.

The runner reads the original SQLite cache read-only. Original exported patches are replayed with whitespace normalization and `git apply --recount`; absent timeout patches 91/99 were retrieved using a copied cache. Patches 224/225/226 require an inert extra EOF newline in the disposable setup source to satisfy old patch context; their mutation itself is unchanged. ID 287 retains a trailing original gate banner that git apply ignores after its hunk.

Each mutant runs its relevant original owner(s), recorded exactly in `results.json`, with a 40-second outer cap. An initial broad ID 89 replay exposed a new-test fake-clock/real-sleep mixture; the test now advances the same fake clock through injected sleep, and the exact mutant produces an assertion failure in the bounded narrow replay. Final results replace that harness timeout; no claim is made that each ID was executed exactly once. IDs 91/99 likewise use the bounded readiness owner. All 55 final kill logs contain a named `FAILED tests/...` assertion, not fixture/import-only errors.

## Per-ID dispositions

“Justified survivor” means the stated approved contract is preserved, not that all observable text, exit codes or timing are identical. IDs 85, 93, 98, 100 and 287 explicitly disclose their numeric, scheduling or unused-default differences. ID 189 is limited to supported unique-feature CLI output. The original production values are unchanged.

| ID | Original result | Final disposition | Reason / behavioral evidence |
| --- | --- | --- | --- |
| 7 | survived | killed | Behavioral test assertion failed: tests/test_cli_doctor.py::test_doctor_negotiates_both_capabilities_for_enabled_codex |
| 8 | survived | killed | Behavioral test assertion failed: tests/test_cli_doctor.py::test_doctor_negotiates_both_capabilities_for_enabled_codex |
| 16 | survived | killed | Behavioral test assertion failed: tests/test_cli_doctor.py::test_doctor_negotiates_both_capabilities_for_enabled_codex |
| 17 | survived | killed | Behavioral test assertion failed: tests/test_cli_doctor.py::test_doctor_negotiates_both_capabilities_for_enabled_codex |
| 27 | survived | justified survivor | Changes only the successful native-hook diagnostic detail by adding XX markers; capability requirements and pass/fail verdict are unchanged. Exact prose is not a contract. |
| 28 | survived | justified survivor | Changes only the incompatible-daemon diagnostic detail by adding XX markers; the failing capability verdict remains unchanged. |
| 44 | survived | justified survivor | Changes only the unavailable-capture diagnostic detail; missing or malformed STATUS.codex still fails health validation. |
| 49 | survived | justified survivor | Changes only the degraded-capture diagnostic detail; validated degraded status still produces an unhealthy verdict. |
| 50 | survived | justified survivor | Changes only the no-active-turn diagnostic detail; valid zero-count idle remains distinct from failed capture. |
| 56 | survived | justified survivor | Wraps the attached/active diagnostic detail in XX markers while preserving both interpolated counts and the health verdict. |
| 63 | survived | killed | Behavioral test assertion failed: tests/test_cli_doctor.py::test_optional_harness_health_requires_an_enabled_integration[disabled-True-True-True] |
| 67 | survived | killed | Behavioral test assertion failed: tests/test_cli_doctor.py::test_optional_harness_health_requires_an_enabled_integration[unknown-False-False-False] |
| 68 | survived | killed | Behavioral test assertion failed: tests/test_cli_doctor.py::test_optional_harness_health_requires_an_enabled_integration[unknown-False-False-False] |
| 71 | survived | justified survivor | Adds XX markers to optional unverified-Codex diagnostic prose; optional classification and the failure behavior when no integration is enabled remain unchanged. |
| 77 | survived | killed | Behavioral test assertion failed: tests/test_cli_doctor.py::test_optional_harness_health_requires_an_enabled_integration[absent-False-True-False] |
| 80 | survived | justified survivor | Adds XX markers to optional Claude diagnostic prose; optional classification and effective integration health remain unchanged. |
| 83 | survived | killed | Behavioral test assertion failed: tests/test_cli_install.py::test_codex_configuration_failure_is_printed_and_fails_install |
| 85 | survived | justified survivor | Changes the configuration-failure exit code from 1 to 2. This is not numeric equivalence: both are nonzero failures, skip readiness/post-install success notes, and retain the same diagnostic. The approved contract does not prescribe a particular nonzero code; production remains 1. |
| 86 | survived | justified survivor | Changes the default requested readiness timeout from 10 to 11 seconds, but min(10.0, max(0.0, timeout)) still clamps the effective deadline to ten seconds. |
| 88 | survived | killed | Behavioral test assertion failed: tests/test_install_summary.py::test_readiness_zero_budget_never_probes_and_large_budget_is_capped |
| 89 | survived | killed | Behavioral test assertion failed: tests/test_install_summary.py::test_readiness_zero_budget_never_probes_and_large_budget_is_capped |
| 91 | timeout | killed | Behavioral test assertion failed: tests/test_install_summary.py::test_readiness_zero_budget_never_probes_and_large_budget_is_capped The <= loop permits a forbidden zero-budget probe; the fake clock read guard stops its subsequent zero-progress loop. This is deterministic deadline behavior evidence, not proof of an unbounded real-clock production hang. |
| 92 | survived | killed | Behavioral test assertion failed: tests/test_install_summary.py::test_readiness_requires_codex_capability_even_when_claude_hooks_work |
| 93 | survived | justified survivor | Changes the per-capability probe allowance from min(0.5, remaining) to min(1.5, remaining). This changes probe cadence and possible detection latency, not the absolute ten-second readiness bound, which also bounds transport connect/auth/send/receive. The approved plan fixes the total bound, not this internal numeric cadence; production remains 0.5. |
| 95 | survived | killed | Behavioral test assertion failed: tests/test_install_summary.py::test_readiness_deadline_equality_rejects_success |
| 98 | survived | justified survivor | Changes remaining > 0 to remaining >= 0. At exact deadline equality it adds only sleep(0); no positive wait or extra probe is added. A scheduler yield can differ, so this is deadline-contract preservation rather than identical scheduling. |
| 99 | timeout | killed | Behavioral test assertion failed: tests/test_install_summary.py::test_readiness_zero_budget_never_probes_and_large_budget_is_capped Suppressing sleep during the final <=1 second produces CPU/polling spin. The fake clock read guard converts that lack of progress into an assertion; a real monotonic loop would busy-spin until its deadline, not necessarily hang without bound. |
| 100 | survived | justified survivor | Changes polling sleep from min(0.1, remaining) to min(1.1, remaining). Detection cadence can differ, but sleep remains limited to the remaining absolute ten-second budget. The approved plan does not fix a polling interval; production remains 0.1. |
| 102 | ok_suspicious | killed | Behavioral test assertion failed: tests/test_install_summary.py::test_install_waits_before_single_health_verdict_and_timeout_fails |
| 107 | survived | justified survivor | Changes the failed startup row label from daemon startup to XXdaemon startupXX. The false verdict, timeout detail, failed check classification and failure result remain; this is diagnostic-label variance, not string equivalence. |
| 108 | survived | killed | Behavioral test assertion failed: tests/test_install_summary.py::test_startup_timeout_is_spoken_as_unhealthy |
| 109 | survived | justified survivor | Adds XX markers to the startup timeout diagnostic detail; failed startup status and final unhealthy spoken verdict remain unchanged. |
| 115 | survived | justified survivor | Changes supports_hooks default agent from claude to XXclaudeXX. Only the codex branch adds native_codex_hooks_v1; both defaults follow the same session_source_v1 requirements. Shipped explicit known-agent callers remain unchanged. |
| 142 | survived | killed | Behavioral test assertion failed: tests/test_codex_setup.py::test_features_output_requires_effective_plugins_and_ignores_unrelated_lines[\nignored\nhooks stable true\nplugins stable true\n-enabled] |
| 145 | survived | justified survivor | Changes only a private ValueError message. The same exception class is caught and converted to the same unknown configuration outcome. |
| 146 | survived | killed | Behavioral test assertion failed: tests/test_codex_setup.py::test_default_discovery_resolves_codex_for_inspection_and_enablement |
| 150 | survived | killed | Behavioral test assertion failed: tests/test_codex_setup.py::test_missing_codex_is_optional_without_any_command |
| 151 | survived | justified survivor | Adds XX markers to missing-Codex-executable optional diagnostic detail; unavailable executable status and absence of configuration actions remain unchanged. |
| 161 | survived | justified survivor | Changes only a private invalid-plugin-listing ValueError message; it is caught and produces the same unknown configuration outcome. |
| 168 | survived | killed | Behavioral test assertion failed: tests/test_codex_setup.py::test_configuration_listing_failures_never_enable_hooks[listing1-absent] |
| 171 | survived | killed | Behavioral test assertion failed: tests/test_codex_setup.py::test_configuration_listing_failures_never_enable_hooks[listing0-absent] |
| 172 | survived | justified survivor | Adds XX markers to plugin-absent diagnostic detail; no plugin is installed or enabled and the absent state remains unchanged. |
| 178 | survived | justified survivor | Adds XX markers to plugin-disabled diagnostic detail; configuration still refuses to enable the disabled plugin. |
| 189 | survived | justified survivor | Changes recognition of false feature-list values to XXfalseXX. For supported CLI output with one row per feature, ignoring a false row leaves the key absent; downstream .get(...) is not True treats absent and False identically. This is equivalence within supported unique-feature output, not for malformed duplicate rows or invented XXfalseXX output. |
| 190 | survived | killed | Behavioral test assertion failed: tests/test_codex_setup.py::test_features_output_requires_effective_plugins_and_ignores_unrelated_lines[\nignored\nhooks stable true\nplugins stable true\n-enabled] |
| 200 | survived | killed | Behavioral test assertion failed: tests/test_codex_setup.py::test_features_output_requires_effective_plugins_and_ignores_unrelated_lines[hooks stable true\nplugins stable false\n-disabled] |
| 201 | survived | justified survivor | Adds XX markers to plugins-disabled diagnostic detail; state and refusal to modify plugin enablement remain unchanged. |
| 206 | survived | justified survivor | Adds XX markers to hooks-disabled diagnostic detail; state and hooks-only enablement behavior remain unchanged. |
| 208 | survived | justified survivor | Adds XX markers to enabled/restart-and-trust diagnostic detail; enabled state and lack of trust-setting mutations remain unchanged. |
| 209 | survived | killed | Behavioral test assertion failed: tests/test_codex_setup.py::test_configuration_listing_failures_never_enable_hooks[listing3-unknown] |
| 210 | survived | justified survivor | Adds XX markers to unknown-configuration diagnostic detail; unknown state and safe refusal to configure remain unchanged. |
| 211 | survived | killed | Behavioral test assertion failed: tests/test_codex_setup.py::test_default_discovery_resolves_codex_for_inspection_and_enablement |
| 224 | survived | justified survivor | Adds XX markers to successful hooks-enablement diagnostic detail; enabled state and the exact supported features enable hooks operation remain unchanged. |
| 225 | survived | killed | Behavioral test assertion failed: tests/test_codex_setup.py::test_failed_feature_enablement_reports_failure |
| 226 | survived | justified survivor | Adds XX markers to failed hooks-enablement diagnostic detail; failure state and absence of success reporting remain unchanged. |
| 227 | survived | killed | Behavioral test assertion failed: tests/test_summarizer.py::test_explicit_unknown_source_snapshot_cannot_adopt_later_claude_identity |
| 239 | survived | killed | Behavioral test assertion failed: tests/test_hooks_entry.py::test_missing_claude_native_identity_stays_empty |
| 247 | survived | killed | Behavioral test assertion failed: tests/test_hooks_entry.py::test_every_native_event_preserves_exact_path_and_native_payload[SessionStart] |
| 249 | survived | killed | Behavioral test assertion failed: tests/test_hooks_entry.py::test_every_native_event_preserves_exact_path_and_native_payload[PreToolUse] |
| 250 | survived | killed | Behavioral test assertion failed: tests/test_hooks_entry.py::test_every_native_event_preserves_exact_path_and_native_payload[PostToolUse] |
| 253 | survived | killed | Behavioral test assertion failed: tests/test_hooks_entry.py::test_every_native_event_preserves_exact_path_and_native_payload[Interrupt] |
| 254 | survived | killed | Behavioral test assertion failed: tests/test_hooks_entry.py::test_every_native_event_preserves_exact_path_and_native_payload[SessionEnd] |
| 258 | survived | killed | Behavioral test assertion failed: tests/test_hooks_entry.py::test_unknown_native_event_is_not_emitted - ... |
| 261 | survived | killed | Behavioral test assertion failed: tests/test_hooks_entry.py::test_native_attachment_preserves_terminal_context_and_default_auth_home[False] |
| 263 | survived | killed | Behavioral test assertion failed: tests/test_hooks_entry.py::test_native_attachment_preserves_terminal_context_and_default_auth_home[False] |
| 264 | survived | killed | Behavioral test assertion failed: tests/test_hooks_entry.py::test_native_attachment_preserves_terminal_context_and_default_auth_home[True] |
| 265 | survived | killed | Behavioral test assertion failed: tests/test_hooks_entry.py::test_native_attachment_preserves_terminal_context_and_default_auth_home[False] |
| 266 | survived | killed | Behavioral test assertion failed: tests/test_hooks_entry.py::test_native_attachment_preserves_terminal_context_and_default_auth_home[False] |
| 267 | survived | killed | Behavioral test assertion failed: tests/test_hooks_entry.py::test_native_attachment_preserves_terminal_context_and_default_auth_home[True] |
| 268 | survived | killed | Behavioral test assertion failed: tests/test_hooks_entry.py::test_native_attachment_preserves_terminal_context_and_default_auth_home[False] |
| 269 | survived | killed | Behavioral test assertion failed: tests/test_hooks_entry.py::test_native_attachment_preserves_terminal_context_and_default_auth_home[False] |
| 274 | survived | killed | Behavioral test assertion failed: tests/test_hooks_entry.py::test_every_native_event_preserves_exact_path_and_native_payload[SessionStart] |
| 275 | survived | killed | Behavioral test assertion failed: tests/test_hooks_entry.py::test_every_native_event_preserves_exact_path_and_native_payload[SessionStart] |
| 284 | survived | killed | Behavioral test assertion failed: tests/test_client_send.py::test_zero_exchange_budget_cannot_authenticate_or_succeed |
| 286 | survived | justified survivor | Changes only the private transport TimeoutError message; the same deadline exception and socket cleanup behavior remain. |
| 287 | survived | justified survivor | Changes transport.connect default timeout from 2 to 3 seconds. This is not generic API latency equivalence: every shipped production call supplies its timeout explicitly (client.send and connectable), so the changed default is unused in the production call graph. Production remains 2. |
| 294 | ok_suspicious | killed | Behavioral test assertion failed: tests/test_client_send.py::test_capability_reply_within_deadline_is_accepted |
| 295 | ok_suspicious | killed | Behavioral test assertion failed: tests/test_client_send.py::test_capability_exchange_authenticates_with_exact_token_line |
| 296 | ok_suspicious | killed | Behavioral test assertion failed: tests/test_client_send.py::test_capability_reply_within_deadline_is_accepted |
| 297 | ok_suspicious | killed | Behavioral test assertion failed: tests/test_summarizer.py::test_select_summarizer_off_auto_claude - ass... |
| 298 | ok_suspicious | killed | Behavioral test assertion failed: tests/test_summarizer.py::test_codex_selection_requires_matching_attached_source |
| 300 | ok_suspicious | killed | Behavioral test assertion failed: tests/test_summarizer.py::test_selector_never_routes_codex_or_unknown_to_claude |
| 301 | ok_suspicious | killed | Behavioral test assertion failed: tests/test_summarizer.py::test_select_summarizer_off_auto_claude - ass... |
| 304 | ok_suspicious | killed | Behavioral test assertion failed: tests/test_summarizer.py::test_selector_never_routes_codex_or_unknown_to_claude |
| 305 | ok_suspicious | killed | Behavioral test assertion failed: tests/test_summarizer.py::test_codex_selection_requires_matching_attached_source |
