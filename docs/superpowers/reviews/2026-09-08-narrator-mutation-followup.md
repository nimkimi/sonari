# Narrator mutation follow-up — 2026-09-08

This bounded follow-up extends the three existing TEST-MAP owners. Production source is unchanged from `33c4be1`; no live install, configuration, auth, model execution, or network operation occurred.

- Focused suite: **97 passed**, up from 53: Codex 23 → 50, runner 13 → 26, Claude 17 → 21. All original test files are exact preserved prefixes; **44 added cases, zero existing assertions changed or removed**.
- Every original survivor/suspicious patch was replayed in a new disposable worktree, with targeted follow-ups for JWT padding, deadline/model validation, buffered input and the independent-review findings below. Exact results: **92 killed, 48 survived with individual dispositions, 2 confirmed hard timeouts**. All four original suspicious IDs were killed. This is a replay result, not a claim that the root's final house gate has run.
- The original population was 336 killed, 136 survived, 4 suspicious, 2 timeouts. Of the 140 survivor/suspicious patches, 92 now fail and 48 remain. The two timeout patches are separately confirmed, not counted as ordinary assertion kills.
- No implementation defect was found in unchanged source. The strongest added coverage includes exact auth/input/output boundaries, UTC age/expiry margins, nonfinite JWT expiry, usable TOML/private-file argv, Windows environment allowlisting, catalog/model failures with plausible partial output, cancellation during cleanup, descendant termination, graceful TERM, prompt forced kill, and a synchronized real closed-stdin case proving small buffered writes cannot claim whole-slice delivery.
- Real child processes are harmless local Python programs. Every test/helper process that imports Sonari used a fresh disposable HOME and disabled bytecode; checkout caches were cleared before/after, and HOME residue was inspected and empty before cleanup. Fake credentials only. The original gate worktree/cache were not mutated. The initial mutation applications occurred in `/private/tmp/sonari-narrator-survivor-followup/wt`, restored afterward. The four independent-review closeout patches used fresh disposable archive checkouts; no production checkout was mutated.
- Initial broad replays used 90 cases; four narrow auth/deadline replays used 92; the buffered-input replay used 93; independent-review closeout added four cases and the final green suite used 97. No original assertion changed. Root owns the final integrated suite, red-probe, fresh house mutation gate, and independent review.

## Important remaining limits

The 48 remaining dispositions below are **not all equivalence claims**. Default production compatibility hashes are checked against the approved recorded artifact, while executable tests use real fake-file hashing with an injected fake allowlist. ID93 and the three daemon-thread flag mutants are now assertion-killed by the independent-review closeout. The cleanup join mutant increases only the pathological helper-join allowance (0.6 → 3.6 seconds total); it is bounded but not equal latency. These source protections remain unchanged for root review.

Failure-reason text is diagnostic: the consumer uses `ok`/`text` to select the full pinned digest, while `reason` is written only to stderr in `daemon/features/catchup.py:134-139`. No tests were added merely to kill private exception-message or annotation changes.

## Timeout and suspicious evidence

Original timeout #421 removes the helper list and reaches unbounded `proc.wait()` before I/O can be fed/drained. #439 turns the loop's break into continue and cannot leave after completion or deadline. Both exceeded an independent 15-second cap, then a focused 4-second cap on the first runner test whose deadline is 2 seconds. One-second faulthandler stacks locate the respective wait/loop; `timeout-proof.json` records elapsed time and empty HOME residue. These are real loss-of-boundedness mutants, not noisy suite timing.

Suspicious #54 now fails the first successful Codex summary after its 5-second budget expires. #432 and #437 fail the existing bounded cleanup test after approximately 10.37 seconds. #440 fails the existing one-second Claude large-stream success case because its 1.01-second polling interval consumes the budget. Original source passes the final 97-case suite in 4.49 seconds.

## Evidence

Local artifacts: `/private/tmp/sonari-narrator-survivor-followup/` contains `baseline.log`, `results.json`, `results-initial.json`, all `mutant-ID.log` files, `dispositions.json`, the replay helpers, and `timeout-proof-{421,439}.log`/`timeout-proof.json`. Exact patches came from original `mutation-gate.log`; timeout patches were generated from a copied cache, never applied to the evidence checkout.

## Independent-review closeout

Four additive cases close IDs **93, 417, 419 and 420** with no production changes.
The auth case rejects a fresh timestamp ending in `XXZXX` before any preflight call;
the exact ID93 mutation incorrectly accepts it even on Python 3.13. Its earlier
interpreter-only justification was therefore incomplete and has been replaced.

Each shutdown case runs the real runner in an outer interpreter with a real,
self-limited harmless child. One pipe operation duplicates an actual OS descriptor
and blocks against a peer held by the pytest parent. This models an independently
retained helper handle: closing only the public handle cannot release that syscall.
The test confirms the syscall is still blocked after the runner returns and its
child has been reaped, then requires the outer interpreter to exit within three
seconds. Each exact non-daemon mutant holds that interpreter open and fails its
corresponding stdout, stderr or stdin case. The parent releases its pipe peer and
reaps the outer process even on this failure path; only its owned direct outer
process may receive a fallback kill. No detached descendants are created.

The initial same-descriptor FileIO attempt did not create a lingering operation on
macOS and did not kill these mutants; it was replaced by the duplicated OS-handle
drive with an explicit still-blocked assertion. No tests inspect the daemon flag.
Fresh final verification: **97 passed in 4.49s**; ID93 **1 failed**; each shutdown
mutant **1 failed, 2 passed** at the expected interpreter-exit assertion. All test
processes use disposable HOME/CODEX_HOME, disabled bytecode and inspected empty
residue. The prior 7273660 test files remain exact prefixes; zero old assertions
were changed. Combined original population: **428 assertion kills, 48 individually
disposed survivors, 2 confirmed hard timeouts** (478 total).

Closeout evidence: `/private/tmp/sonari-narrator-shutdown-closeout/` contains `run.py`,
exact `mutant-ID.patch` files, `ID.log`/`ID.json`, `green.log`/`green.json`, and merged
`dispositions.json`/`results.json` retaining prior log references. Original evidence
is untouched. Root owns independent delta review and final house/integration gates.

## Per-ID disposition

Each row references `mutant-ID.log` in that artifact directory. `bad_survived` means original survivor, `ok_suspicious` means original suspicious, and `bad_timeout` means original timeout.

| ID | Original | Disposition | Killed by or precise justification |
|---|---|---|---|
| 1 | bad_survived | Survived | Compatibility data, not equivalent: these disable the recorded verified build while remaining fail-closed. Fake binaries necessarily substitute their own hash allowlist. The unchanged production literal was checked against the independently recorded SHA256 in the approved narrator plan, line 16. No live binary execution or artificial hash-preimage test was added. |
| 2 | bad_survived | Survived | Compatibility data, not equivalent: these disable the recorded verified build while remaining fail-closed. Fake binaries necessarily substitute their own hash allowlist. The unchanged production literal was checked against the independently recorded SHA256 in the approved narrator plan, line 16. No live binary execution or artificial hash-preimage test was added. |
| 9 | bad_survived | Killed | tests/test_codex_summarizer.py::test_auth_file_byte_budget_includes_trailing_whitespace[65537-False]; 1 failed, 24 passed in 0.17s |
| 11 | bad_survived | Killed | tests/test_codex_summarizer.py::test_auth_file_byte_budget_includes_trailing_whitespace[65537-False]; 1 failed, 24 passed in 0.18s |
| 37 | bad_survived | Survived | Private ValueError wording only. summarize catches the same exception class and returns the same failed result; the exception text is never propagated or spoken. |
| 38 | bad_survived | Killed | tests/test_codex_summarizer.py::test_deadline_equality_prevents_any_preflight_io; 1 failed, 46 passed in 0.22s |
| 39 | bad_survived | Survived | Private ValueError wording only. summarize catches the same exception class and returns the same failed result; the exception text is never propagated or spoken. |
| 40 | bad_survived | Survived | Equivalent for current call sequence: resolve(strict=False) is followed immediately by path.stat(). Missing paths still raise OSError and fail before any subprocess. Existing paths resolve identically. |
| 44 | bad_survived | Killed | tests/test_codex_summarizer.py::test_verified_binary_cache_avoids_rehash_until_file_changes; 1 failed, 34 passed in 0.19s |
| 49 | bad_survived | Survived | Hash read chunk changes from 1 MiB to 1 MiB + 1 KiB. SHA256 receives identical complete file bytes; incremental memory remains bounded and the same deadline/cancel check runs before each read. No approved exact hash-read chunk size exists. |
| 51 | bad_survived | Survived | Hash read chunk changes from 1 MiB to 1 MiB + 1 KiB. SHA256 receives identical complete file bytes; incremental memory remains bounded and the same deadline/cancel check runs before each read. No approved exact hash-read chunk size exists. |
| 54 | ok_suspicious | Killed | tests/test_codex_summarizer.py::test_access_only_snapshot_and_isolated_catalog_argv_env_are_deleted; 1 failed in 5.15s |
| 58 | bad_survived | Survived | Private ValueError wording only. summarize catches the same exception class and returns the same failed result; the exception text is never propagated or spoken. |
| 60 | bad_survived | Killed | tests/test_codex_summarizer.py::test_verified_binary_cache_avoids_rehash_until_file_changes; 1 failed, 34 passed in 0.20s |
| 62 | bad_survived | Survived | Private ValueError wording only. summarize catches the same exception class and returns the same failed result; the exception text is never propagated or spoken. |
| 66 | bad_survived | Killed | tests/test_codex_summarizer.py::test_auth_file_byte_budget_includes_trailing_whitespace[65537-False]; 1 failed, 24 passed in 0.18s |
| 67 | bad_survived | Survived | One extra look-ahead byte in auth read. Both versions reject every file above the exact 65536-byte admission limit; accepted auth and source writes are unchanged. Allocation remains bounded. |
| 69 | bad_survived | Killed | tests/test_codex_summarizer.py::test_auth_file_byte_budget_includes_trailing_whitespace[65536-True]; 1 failed, 23 passed in 0.17s |
| 70 | bad_survived | Survived | Private ValueError wording only. summarize catches the same exception class and returns the same failed result; the exception text is never propagated or spoken. |
| 76 | bad_survived | Survived | Private ValueError wording only. summarize catches the same exception class and returns the same failed result; the exception text is never propagated or spoken. |
| 80 | bad_survived | Survived | Private ValueError wording only. summarize catches the same exception class and returns the same failed result; the exception text is never propagated or spoken. |
| 87 | bad_survived | Survived | Private ValueError wording only. summarize catches the same exception class and returns the same failed result; the exception text is never propagated or spoken. |
| 92 | bad_survived | Survived | Private ValueError wording only. summarize catches the same exception class and returns the same failed result; the exception text is never propagated or spoken. |
| 93 | bad_survived | Killed | tests/test_codex_summarizer.py::test_malformed_refresh_timezone_is_rejected_before_preflight; 1 failed; exact mutation accepts malformed XXZXX timezone on current Python. Evidence: `/private/tmp/sonari-narrator-shutdown-closeout/93.log`. |
| 94 | bad_survived | Killed | tests/test_codex_summarizer.py::test_access_expiry_margin_and_nonfinite_claims[{"exp":1788869161}-True]; 1 failed, 31 passed in 0.19s |
| 99 | bad_survived | Killed | tests/test_codex_summarizer.py::test_refresh_age_boundaries_use_fixed_utc_clock[-60.5-False]; 1 failed, 27 passed in 0.18s |
| 100 | bad_survived | Killed | tests/test_codex_summarizer.py::test_refresh_age_boundaries_use_fixed_utc_clock[-60-True]; 1 failed, 26 passed in 0.18s |
| 102 | bad_survived | Killed | tests/test_codex_summarizer.py::test_refresh_age_boundaries_use_fixed_utc_clock[604800-True]; 1 failed, 28 passed in 0.18s |
| 103 | bad_survived | Killed | tests/test_codex_summarizer.py::test_refresh_age_boundaries_use_fixed_utc_clock[604801-False]; 1 failed, 29 passed in 0.18s |
| 105 | bad_survived | Killed | tests/test_codex_summarizer.py::test_refresh_age_boundaries_use_fixed_utc_clock[604801-False]; 1 failed, 29 passed in 0.19s |
| 107 | bad_survived | Survived | Private ValueError wording only. summarize catches the same exception class and returns the same failed result; the exception text is never propagated or spoken. |
| 113 | bad_survived | Survived | Private ValueError wording only. summarize catches the same exception class and returns the same failed result; the exception text is never propagated or spoken. |
| 118 | bad_survived | Survived | Equivalent on valid base64url JWT payload lengths: remainder 0 or 2 keeps the same padding; remainder 3 adds three instead of one equals sign, which the actual decoder accepts as surplus padding. Remainder 1 cannot encode a valid byte payload. Malformed payloads still fail parsing. |
| 119 | bad_survived | Killed | tests/test_codex_summarizer.py::test_access_expiry_margin_and_nonfinite_claims[{"exp":1788869161} -True]; 1 failed, 31 passed in 0.21s |
| 128 | bad_survived | Killed | tests/test_codex_summarizer.py::test_access_expiry_margin_and_nonfinite_claims[{"exp":1788869160}-False]; 1 failed, 30 passed in 0.18s |
| 130 | bad_survived | Killed | tests/test_codex_summarizer.py::test_access_expiry_margin_and_nonfinite_claims[{"exp":NaN}-False]; 1 failed, 32 passed in 0.20s |
| 131 | bad_survived | Survived | Private ValueError wording only. summarize catches the same exception class and returns the same failed result; the exception text is never propagated or spoken. |
| 149 | bad_survived | Killed | tests/test_codex_summarizer.py::test_argv_values_form_usable_toml_and_point_to_private_files; 1 failed, 35 passed in 0.20s |
| 151 | bad_survived | Killed | tests/test_codex_summarizer.py::test_argv_values_form_usable_toml_and_point_to_private_files; 1 failed, 35 passed in 0.19s |
| 156 | bad_survived | Killed | tests/test_codex_summarizer.py::test_argv_values_form_usable_toml_and_point_to_private_files; 1 failed, 35 passed in 0.20s |
| 157 | bad_survived | Killed | tests/test_codex_summarizer.py::test_argv_values_form_usable_toml_and_point_to_private_files; 1 failed, 35 passed in 0.20s |
| 159 | bad_survived | Killed | tests/test_codex_summarizer.py::test_argv_values_form_usable_toml_and_point_to_private_files; 1 failed, 35 passed in 0.20s |
| 161 | bad_survived | Killed | tests/test_codex_summarizer.py::test_argv_values_form_usable_toml_and_point_to_private_files; 1 failed, 35 passed in 0.19s |
| 168 | bad_survived | Killed | tests/test_codex_summarizer.py::test_argv_values_form_usable_toml_and_point_to_private_files; 1 failed, 35 passed in 0.20s |
| 169 | bad_survived | Killed | tests/test_codex_summarizer.py::test_argv_values_form_usable_toml_and_point_to_private_files; 1 failed, 35 passed in 0.20s |
| 170 | bad_survived | Killed | tests/test_codex_summarizer.py::test_argv_values_form_usable_toml_and_point_to_private_files; 1 failed, 35 passed in 0.19s |
| 172 | bad_survived | Killed | tests/test_codex_summarizer.py::test_argv_values_form_usable_toml_and_point_to_private_files; 1 failed, 35 passed in 0.19s |
| 199 | bad_survived | Killed | tests/test_codex_summarizer.py::test_argv_values_form_usable_toml_and_point_to_private_files; 1 failed, 35 passed in 0.21s |
| 201 | bad_survived | Killed | tests/test_codex_summarizer.py::test_argv_values_form_usable_toml_and_point_to_private_files; 1 failed, 35 passed in 0.20s |
| 215 | bad_survived | Killed | tests/test_codex_summarizer.py::test_argv_values_form_usable_toml_and_point_to_private_files; 1 failed, 35 passed in 0.20s |
| 227 | bad_survived | Killed | tests/test_codex_summarizer.py::test_argv_values_form_usable_toml_and_point_to_private_files; 1 failed, 35 passed in 0.20s |
| 229 | bad_survived | Killed | tests/test_codex_summarizer.py::test_argv_values_form_usable_toml_and_point_to_private_files; 1 failed, 35 passed in 0.20s |
| 240 | bad_survived | Killed | tests/test_codex_summarizer.py::test_environment_forwards_systemroot_only_on_windows[nt-False-True]; 1 failed, 36 passed in 0.21s |
| 241 | bad_survived | Killed | tests/test_codex_summarizer.py::test_environment_forwards_systemroot_only_on_windows[nt-False-True]; 1 failed, 36 passed in 0.19s |
| 243 | bad_survived | Killed | tests/test_codex_summarizer.py::test_injected_limits_and_cancellation_reach_both_processes; 1 failed, 39 passed in 0.26s |
| 255 | bad_survived | Killed | tests/test_codex_summarizer.py::test_environment_forwards_systemroot_only_on_windows[nt-False-True]; 1 failed, 36 passed in 0.19s |
| 256 | bad_survived | Killed | tests/test_codex_summarizer.py::test_environment_forwards_systemroot_only_on_windows[nt-False-True]; 1 failed, 36 passed in 0.20s |
| 257 | bad_survived | Killed | tests/test_codex_summarizer.py::test_environment_forwards_systemroot_only_on_windows[nt-False-True]; 1 failed, 36 passed in 0.20s |
| 258 | bad_survived | Killed | tests/test_codex_summarizer.py::test_environment_forwards_systemroot_only_on_windows[posix-False-False]; 1 failed, 38 passed in 0.23s |
| 259 | bad_survived | Killed | tests/test_codex_summarizer.py::test_environment_forwards_systemroot_only_on_windows[nt-False-True]; 1 failed, 36 passed in 0.20s |
| 260 | bad_survived | Killed | tests/test_codex_summarizer.py::test_environment_forwards_systemroot_only_on_windows[nt-False-True]; 1 failed, 36 passed in 0.19s |
| 261 | bad_survived | Killed | tests/test_codex_summarizer.py::test_environment_forwards_systemroot_only_on_windows[nt-False-True]; 1 failed, 36 passed in 0.21s |
| 262 | bad_survived | Killed | tests/test_codex_summarizer.py::test_preflight_consumes_the_default_overall_deadline; 1 failed, 47 passed in 0.27s |
| 267 | bad_survived | Killed | tests/test_codex_summarizer.py::test_injected_limits_and_cancellation_reach_both_processes; 1 failed, 39 passed in 0.20s |
| 268 | bad_survived | Survived | Diagnostic wording only, not full result equivalence. The failed status and empty text are unchanged. catchup.py on_catchup_result uses ok/text to select the full pinned digest and uses reason only in stderr diagnostics (lines 134-139, 154-158). No private prose pins added. |
| 272 | bad_survived | Killed | tests/test_codex_summarizer.py::test_nonstring_model_is_rejected_before_any_process; 1 failed, 48 passed in 0.28s |
| 273 | bad_survived | Survived | Diagnostic wording only, not full result equivalence. The failed status and empty text are unchanged. catchup.py on_catchup_result uses ok/text to select the full pinned digest and uses reason only in stderr diagnostics (lines 134-139, 154-158). No private prose pins added. |
| 275 | bad_survived | Killed | tests/test_codex_summarizer.py::test_missing_explicit_executable_uses_codex_resolver; 1 failed, 40 passed in 0.20s |
| 279 | bad_survived | Survived | Diagnostic wording only, not full result equivalence. The failed status and empty text are unchanged. catchup.py on_catchup_result uses ok/text to select the full pinned digest and uses reason only in stderr diagnostics (lines 134-139, 154-158). No private prose pins added. |
| 281 | bad_survived | Survived | Temporary-directory prefix only. TemporaryDirectory still creates a unique private root and deletes it on all paths; no consumer discovers these directories by prefix. |
| 294 | bad_survived | Killed | tests/test_codex_summarizer.py::test_injected_limits_and_cancellation_reach_both_processes; 1 failed, 39 passed in 0.22s |
| 299 | bad_survived | Killed | tests/test_codex_summarizer.py::test_argv_values_form_usable_toml_and_point_to_private_files; 1 failed, 35 passed in 0.20s |
| 304 | bad_survived | Killed | tests/test_codex_summarizer.py::test_process_failure_never_uses_plausible_partial_answer[debug-False-0]; 1 failed, 41 passed in 0.21s |
| 305 | bad_survived | Survived | Diagnostic wording only, not full result equivalence. The failed status and empty text are unchanged. catchup.py on_catchup_result uses ok/text to select the full pinned digest and uses reason only in stderr diagnostics (lines 134-139, 154-158). No private prose pins added. |
| 306 | bad_survived | Survived | Failure reason selection changes diagnostic detail (reason vs unavailable/error/empty). completed/returncode guards still return failure with empty text and whole-slice fallback; reason is logged only. This is not claimed to preserve exact diagnostic text. |
| 311 | bad_survived | Survived | Private ValueError wording only. summarize catches the same exception class and returns the same failed result; the exception text is never propagated or spoken. |
| 318 | bad_survived | Survived | Diagnostic wording only, not full result equivalence. The failed status and empty text are unchanged. catchup.py on_catchup_result uses ok/text to select the full pinned digest and uses reason only in stderr diagnostics (lines 134-139, 154-158). No private prose pins added. |
| 327 | bad_survived | Killed | tests/test_codex_summarizer.py::test_argv_values_form_usable_toml_and_point_to_private_files; 1 failed, 35 passed in 0.21s |
| 328 | bad_survived | Killed | tests/test_codex_summarizer.py::test_argv_values_form_usable_toml_and_point_to_private_files; 1 failed, 35 passed in 0.21s |
| 337 | bad_survived | Killed | tests/test_codex_summarizer.py::test_process_failure_never_uses_plausible_partial_answer[exec-False-0]; 1 failed, 43 passed in 0.23s |
| 338 | bad_survived | Survived | Diagnostic wording only, not full result equivalence. The failed status and empty text are unchanged. catchup.py on_catchup_result uses ok/text to select the full pinned digest and uses reason only in stderr diagnostics (lines 134-139, 154-158). No private prose pins added. |
| 339 | bad_survived | Survived | Failure reason selection changes diagnostic detail (reason vs unavailable/error/empty). completed/returncode guards still return failure with empty text and whole-slice fallback; reason is logged only. This is not claimed to preserve exact diagnostic text. |
| 344 | bad_survived | Survived | One additional final-output look-ahead byte. Exact admission remains max_final_bytes, enforced before decode or success, so no extra byte can become accepted or spoken. Read allocation remains bounded. |
| 346 | bad_survived | Killed | tests/test_codex_summarizer.py::test_injected_limits_and_cancellation_reach_both_processes; 1 failed, 39 passed in 0.21s |
| 347 | bad_survived | Survived | Diagnostic wording only, not full result equivalence. The failed status and empty text are unchanged. catchup.py on_catchup_result uses ok/text to select the full pinned digest and uses reason only in stderr diagnostics (lines 134-139, 154-158). No private prose pins added. |
| 350 | bad_survived | Survived | Diagnostic wording only, not full result equivalence. The failed status and empty text are unchanged. catchup.py on_catchup_result uses ok/text to select the full pinned digest and uses reason only in stderr diagnostics (lines 134-139, 154-158). No private prose pins added. |
| 351 | bad_survived | Survived | Diagnostic wording only, not full result equivalence. The failed status and empty text are unchanged. catchup.py on_catchup_result uses ok/text to select the full pinned digest and uses reason only in stderr diagnostics (lines 134-139, 154-158). No private prose pins added. |
| 352 | bad_survived | Killed | tests/test_subprocess_runner.py::test_default_input_limit_accepts_exact_utf8_byte_budget[131073-False]; 1 failed, 61 passed in 1.31s |
| 354 | bad_survived | Killed | tests/test_subprocess_runner.py::test_default_input_limit_accepts_exact_utf8_byte_budget[131073-False]; 1 failed, 61 passed in 1.31s |
| 356 | bad_survived | Killed | tests/test_subprocess_runner.py::test_default_combined_output_budget_counts_both_streams[524289-False]; 1 failed, 63 passed in 1.33s |
| 358 | bad_survived | Killed | tests/test_subprocess_runner.py::test_default_combined_output_budget_counts_both_streams[524289-False]; 1 failed, 63 passed in 1.35s |
| 364 | bad_survived | Survived | Frozen dataclass enforcement only. All production consumers read the returned ProcessResult; none mutate or share it for later writes. This does not change current runner/adapter output, lifecycle, auth, or coverage behavior; general-purpose immutability is not separately tested. |
| 366 | bad_survived | Killed | tests/test_subprocess_runner.py::test_default_input_limit_accepts_exact_utf8_byte_budget[131073-False]; 1 failed, 61 passed in 1.30s |
| 367 | bad_survived | Killed | tests/test_subprocess_runner.py::test_default_input_limit_accepts_exact_utf8_byte_budget[131073-False]; 1 failed, 61 passed in 1.31s |
| 368 | bad_survived | Killed | tests/test_subprocess_runner.py::test_default_input_limit_accepts_exact_utf8_byte_budget[131073-False]; 1 failed, 61 passed in 1.26s |
| 369 | bad_survived | Killed | tests/test_subprocess_runner.py::test_default_input_limit_accepts_exact_utf8_byte_budget[131073-False]; 1 failed, 61 passed in 1.31s |
| 370 | bad_survived | Survived | Postponed annotation only (from __future__ import annotations). No runtime consumer evaluates ProcessResult.returncode type hints; instantiated values and decisions are unchanged. |
| 371 | bad_survived | Survived | Default returncode changes only early failed ProcessResults. All completed runner results explicitly pass proc.returncode; adapters short-circuit on completed=False for early failures. No current behavioral consumer observes the changed default. |
| 372 | bad_survived | Survived | Default reason changes only callers that omit it (successful synthetic/process results). run_process explicitly provides its reason for real success and failures. Adapter success ignores reason; failed catalog/model calls retain failed status and full digest. Diagnostic fallback wording can differ for injected failure doubles. |
| 373 | bad_survived | Survived | Default reason changes only callers that omit it (successful synthetic/process results). run_process explicitly provides its reason for real success and failures. Adapter success ignores reason; failed catalog/model calls retain failed status and full digest. Diagnostic fallback wording can differ for injected failure doubles. |
| 374 | bad_survived | Killed | tests/test_subprocess_runner.py::test_graceful_term_is_tried_before_forced_kill; 1 failed, 66 passed in 2.62s |
| 375 | bad_survived | Killed | tests/test_subprocess_runner.py::test_termination_signals_descendants_after_leader_exits; 1 failed, 65 passed in 3.25s |
| 376 | bad_survived | Killed | tests/test_subprocess_runner.py::test_termination_signals_descendants_after_leader_exits; 1 failed, 65 passed in 3.23s |
| 377 | bad_survived | Killed | tests/test_subprocess_runner.py::test_default_input_limit_accepts_exact_utf8_byte_budget[131072-True]; 1 failed, 60 passed in 1.25s |
| 384 | bad_survived | Killed | tests/test_subprocess_runner.py::test_expired_deadline_and_spawn_errors_return_empty_failed_results; 1 failed, 64 passed in 1.38s |
| 385 | bad_survived | Killed | tests/test_subprocess_runner.py::test_expired_deadline_and_spawn_errors_return_empty_failed_results; 1 failed, 64 passed in 1.40s |
| 386 | bad_survived | Killed | tests/test_subprocess_runner.py::test_expired_deadline_and_spawn_errors_return_empty_failed_results; 1 failed, 64 passed in 1.37s |
| 387 | bad_survived | Killed | tests/test_subprocess_runner.py::test_closed_child_stdin_cannot_hide_small_slice_in_a_write_buffer; 1 failed, 71 passed, 47 warnings in 3.12s |
| 388 | bad_survived | Killed | tests/test_subprocess_runner.py::test_termination_signals_descendants_after_leader_exits; 1 failed, 65 passed in 3.23s |
| 390 | bad_survived | Killed | tests/test_subprocess_runner.py::test_expired_deadline_and_spawn_errors_return_empty_failed_results; 1 failed, 64 passed in 1.37s |
| 391 | bad_survived | Killed | tests/test_subprocess_runner.py::test_expired_deadline_and_spawn_errors_return_empty_failed_results; 1 failed, 64 passed in 1.38s |
| 396 | bad_survived | Killed | tests/test_subprocess_runner.py::test_default_combined_output_budget_counts_both_streams[524288-True]; 1 failed, 62 passed in 1.34s |
| 399 | bad_survived | Survived | Pipe chunk size 8192 to 8193 only. Total input/output budgets and observed whole-byte contents remain unchanged; reads/writes still occur in separate helpers and cancellation/deadline remains on the controller. No exact per-read/write quantum was approved. |
| 404 | bad_survived | Killed | tests/test_subprocess_runner.py::test_failure_kills_and_reaps_child_with_bounded_output[overflow]; 1 failed, 51 passed in 0.89s |
| 408 | bad_survived | Killed | tests/test_subprocess_runner.py::test_default_combined_output_budget_counts_both_streams[524288-True]; 1 failed, 62 passed in 1.32s |
| 409 | bad_survived | Survived | After output overflow, continue drains until controller cleanup instead of exiting that helper immediately. overflow remains set, remaining is zero, retained output stays capped, and controller terminates/reaps on its next poll. No partial success or output growth becomes possible. |
| 411 | bad_survived | Survived | Pipe chunk size 8192 to 8193 only. Total input/output budgets and observed whole-byte contents remain unchanged; reads/writes still occur in separate helpers and cancellation/deadline remains on the controller. No exact per-read/write quantum was approved. |
| 414 | bad_survived | Survived | Defensive zero-write path only. A blocking nonempty subprocess stdin pipe writes a positive count or raises (including BrokenPipeError); it does not return zero. With an injected zero-returning stream, io_error remains set and controller still fails/kills; the changed helper exit path is outside the concrete blocking-pipe contract. |
| 417 | bad_survived | Killed | tests/test_subprocess_runner.py::test_lingering_pipe_helper_cannot_hold_outer_interpreter_exit[stdout]; 1 failed, 2 passed; outer interpreter exceeds 3-second exit bound after runner returned and child reaped. Parent releases peer and reaps outer. Evidence: `/private/tmp/sonari-narrator-shutdown-closeout/417.log`. |
| 419 | bad_survived | Killed | tests/test_subprocess_runner.py::test_lingering_pipe_helper_cannot_hold_outer_interpreter_exit[stderr]; 1 failed, 2 passed; outer interpreter exceeds 3-second exit bound after runner returned and child reaped. Parent releases peer and reaps outer. Evidence: `/private/tmp/sonari-narrator-shutdown-closeout/419.log`. |
| 420 | bad_survived | Killed | tests/test_subprocess_runner.py::test_lingering_pipe_helper_cannot_hold_outer_interpreter_exit[stdin]; 1 failed, 2 passed; outer interpreter exceeds 3-second exit bound after runner returned and child reaped. Parent releases peer and reaps outer. Evidence: `/private/tmp/sonari-narrator-shutdown-closeout/420.log`. |
| 421 | bad_timeout | Confirmed timeout | Removing helpers blocks in proc.wait with stdin undelivered and output undrained. Independent single-test replay exceeded 4 s despite a 2 s process deadline; faulthandler stack captured. See timeout-proof-421.log and timeout-proof.json. |
| 430 | bad_survived | Survived | Initial local reason sentinel is overwritten by failure_reason on every entered loop iteration before normal cleanup. Normal and failure return values are unchanged. Exceptions before the first check are not newly introduced by this mutation and are not a supported result path. |
| 431 | bad_survived | Survived | Initial local reason sentinel is overwritten by failure_reason on every entered loop iteration before normal cleanup. Normal and failure return values are unchanged. Exceptions before the first check are not newly introduced by this mutation and are not a supported result path. |
| 432 | ok_suspicious | Killed | tests/test_subprocess_runner.py::test_failure_kills_and_reaps_child_with_bounded_output[timeout]; 1 failed, 49 passed in 10.37s |
| 437 | ok_suspicious | Killed | tests/test_subprocess_runner.py::test_failure_kills_and_reaps_child_with_bounded_output[timeout]; 1 failed, 49 passed in 10.37s |
| 439 | bad_timeout | Confirmed timeout | Replacing break with continue leaves the completion/failure loop permanently running. Independent single-test replay exceeded 4 s despite a 2 s process deadline; faulthandler stack captured. See timeout-proof-439.log and timeout-proof.json. |
| 440 | ok_suspicious | Killed | tests/test_summarizer.py::test_claude_drains_large_stream_before_exit_and_reaps; 1 failed, 84 passed in 10.66s |
| 441 | bad_survived | Survived | Sleep arithmetic only: these can round the final sub-10-ms poll sleep up to 10 ms. The controller still checks the absolute deadline each iteration and again after cleanup before success. They cannot publish success after the deadline, and cancellation polling remains bounded by the same 10-ms quantum. |
| 442 | bad_survived | Survived | Sleep arithmetic only: these can round the final sub-10-ms poll sleep up to 10 ms. The controller still checks the absolute deadline each iteration and again after cleanup before success. They cannot publish success after the deadline, and cancellation polling remains bounded by the same 10-ms quantum. |
| 444 | bad_survived | Killed | tests/test_subprocess_runner.py::test_term_resistant_child_cancellation_escalates_promptly; 1 failed, 67 passed in 4.02s |
| 446 | bad_survived | Survived | Bounded cleanup join changes 0.2 s to 1.2 s per helper. On supported owned macOS pipes, group termination closes peers and tested helpers have exited, making join immediate. The approved plan requires bounded joins but gives no numeric join allowance. This is not equal latency for pathological lingering helpers; worst-case join allowance increases from 0.6 to 3.6 s. Source keeps 0.2 s; this precise cleanup-latency limitation is retained for root review. |
| 449 | bad_survived | Killed | tests/test_subprocess_runner.py::test_late_cancel_overrides_overflow_during_cleanup; 1 failed, 68 passed in 3.00s |
| 451 | bad_survived | Killed | tests/test_subprocess_runner.py::test_late_cancel_overrides_overflow_during_cleanup; 1 failed, 68 passed in 3.05s |
| 460 | bad_survived | Killed | tests/test_summarizer.py::test_claude_precancellation_and_invalid_input_fail_without_spawn; 1 failed, 88 passed in 3.17s |
| 461 | bad_survived | Killed | tests/test_summarizer.py::test_claude_accepts_exact_input_and_final_byte_limits; 1 failed, 86 passed in 3.18s |
| 462 | bad_survived | Survived | Diagnostic wording only, not full result equivalence. The failed status and empty text are unchanged. catchup.py on_catchup_result uses ok/text to select the full pinned digest and uses reason only in stderr diagnostics (lines 134-139, 154-158). No private prose pins added. |
| 468 | bad_survived | Killed | tests/test_summarizer.py::test_claude_precancellation_and_invalid_input_fail_without_spawn; 1 failed, 88 passed in 3.25s |
| 470 | bad_survived | Killed | tests/test_summarizer.py::test_claude_precancellation_and_invalid_input_fail_without_spawn; 1 failed, 88 passed in 3.23s |
| 474 | bad_survived | Killed | tests/test_summarizer.py::test_claude_invalid_utf8_output_cannot_publish_answer; 1 failed, 89 passed in 3.32s |
| 476 | bad_survived | Killed | tests/test_summarizer.py::test_claude_accepts_exact_input_and_final_byte_limits; 1 failed, 86 passed in 3.29s |
| 478 | bad_survived | Killed | tests/test_summarizer.py::test_claude_rejects_final_text_above_utf8_byte_limit; 1 failed, 87 passed in 3.27s |
