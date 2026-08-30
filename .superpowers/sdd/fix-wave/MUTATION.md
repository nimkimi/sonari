# MUTATION.md — the fix wave's diff-scoped mutation gate

## The gate

The house gate (`~/.claude/scripts/mutation-gate.sh`) is FILE-scoped: it mutates every
changed file whole. For this branch that is 16 files / ~3400 mutants / >13 hours, and ~95%
of them land on lines the fix wave never touched — pre-existing code the P2/P4 audit wave
already scored (`TRIAGE2-*.json`) and whose survivors are p4c's territory, not this gate's.

mutmut 2.5.1 has `--use-patch-file`, which mutates ONLY the lines a diff ADDS. Pointed at
the fix wave's own diff it asks exactly the gate's question — *does the suite notice a
change to a line THIS BRANCH wrote?* — and answers it in one pass:

```
MUTATION-GATE lane=hunks tip=b894543 killed=170 survived=60 timeout=0 suspicious=0 untested=0 rc=1
```

**230 mutants over the 416 lines the branch adds, across all 19 changed source files**,
7785s, HOME residue 0. Runner scope was the WHOLE suite (no per-module scope list), so a
survivor here can never be a scope gap. The patch parse was cross-checked against an
independent `git diff -U0` derivation and the run aborts on any disagreement — a parser
that silently under-reported would make this gate mutate nothing and report green.
Script: `scratchpad/e3-review/test-audit/tools/fw_hunk_lane.sh`; artefacts:
`scratchpad/e3-review/test-audit/fw-mutation/hunks/` (`lane.diff`, `ids.*`, `patches/<id>.patch`).

Because the lane is hunk-scoped, **every one of the 60 survivors is on a line this branch
wrote** — "pre-existing" was not an available excuse for any of them.

## Adjudication

Four groups, each in an isolated worktree, each followed by an INDEPENDENT reviewer that
re-ran the teeth triple for a sample of the kills, hollow-scanned three more, and
**re-derived every equivalence claim from source**. All four verdicts PASS; zero source
changes (test-only); tamper audits clean at 0 deletions.

### doctor-plugin — 16 killed, 1 equivalent, 0 unkillable · review **PASS**
Commits: eda3259, ce0140b · 7 tests added · suite 1873 passed, 1 skipped, 5 xfailed, 0 failed (baseline 1866 + 7 new tests; known concurrency flake passed on this run, no solo rerun needed)
Reviewer re-ran the triple for ids 2, 50, 58, 65, 90, 46, 71, 89 and re-derived equivalences 57.

| id | outcome | mutation | pin / proof |
|---|---|---|---|
| 2 | killed | checkmeta.py:25 — _SPOKEN["Claude Code plugin"] value → "XXClaude Code pluginXX" | `test_check_meta.py::test_claude_plugin_row_spoken_name_is_the_printed_name_verbatim` — mutant: FAIL — AssertionError: assert 'XXClaude Code pluginXX' == 'Claude Code plugin' |
| 46 | killed | doctor.py:215 — FileNotFoundError branch check name → "XXClaude Code pluginXX" | `test_cli_doctor.py::test_claude_plugin_row_missing_settings_name_and_detail_are_exact` — mutant: FAIL — tuple mismatch at index 0: 'XXClaude Code pluginXX' != 'Claude Code plugin' |
| 48 | killed | doctor.py:216 — first detail fragment wrapped in XX...XX | `test_cli_doctor.py::test_claude_plugin_row_missing_settings_name_and_detail_are_exact` — mutant: FAIL — tuple mismatch at index 2 (sentence mangled) |
| 49 | killed | doctor.py:217 — second detail fragment wrapped in XX...XX | `test_cli_doctor.py::test_claude_plugin_row_missing_settings_name_and_detail_are_exact` — mutant: FAIL — tuple mismatch at index 2, '...XXand enable sonariXX' |
| 50 | killed | doctor.py:219 — OSError/ValueError branch check name → "XXClaude Code pluginXX" | `test_cli_doctor.py::test_claude_plugin_row_is_red_when_settings_cannot_be_read` — mutant: FAIL — AssertionError: assert 'XXClaude Code pluginXX' == 'Claude Code plugin' |
| 51 | killed | doctor.py:219 — ok flag False → True (SEMANTIC) | `test_cli_doctor.py::test_claude_plugin_row_is_red_when_settings_cannot_be_read` — mutant: FAIL — assert True is False |
| 52 | killed | doctor.py:219 — "cannot read {0}: {1}" wrapped in XX...XX | `test_cli_doctor.py::test_claude_plugin_row_is_red_when_settings_cannot_be_read` — mutant: FAIL — detail.startswith("cannot read {0}: ".format(tmp_path)) is False |
| 57 | equivalent | doctor.py:222 — k.split("@", 1) → k.split("@", 2) | **equivalent because** str.split(sep, N)[0] is the substring before the FIRST occurrence of sep for every N>=1 (or the whole string if sep absent) — maxsplit only governs how the remainder after that first split subdivides, never element [0]. Verified empirically across zero/one/two '@', a leading '@', and the empty string: [0] identical in every case. No test, however constructed, can observe a difference. |
| 58 | killed | doctor.py:222 — k.split("@", 1)[0] → [1] (SEMANTIC) | `test_cli_doctor.py::test_claude_plugin_row_matches_prefix_not_suffix_of_the_plugin_key` — mutant: FAIL — assert True is False |
| 65 | killed | doctor.py:224 — "enabled ({0})" wrapped in XX...XX | `test_cli_doctor.py::test_claude_plugin_row_enabled_detail_is_exact` — mutant: FAIL — tuple mismatch at index 2: 'XXenabled (sonari@sonari)XX' != 'enabled (sonari@sonari)' |
| 67 | killed | doctor.py:225 — disabled-branch check name → "XXClaude Code pluginXX" | `test_cli_doctor.py::test_claude_plugin_row_disabled_name_and_detail_are_exact` — mutant: FAIL — tuple mismatch at index 0 |
| 69 | killed | doctor.py:226 — first sentence fragment wrapped in XX...XX | `test_cli_doctor.py::test_claude_plugin_row_disabled_name_and_detail_are_exact` — mutant: FAIL — tuple mismatch at index 2 |
| 70 | killed | doctor.py:227 — second sentence fragment wrapped in XX...XX | `test_cli_doctor.py::test_claude_plugin_row_disabled_name_and_detail_are_exact` — mutant: FAIL — tuple mismatch at index 2 |
| 71 | killed | doctor.py:228 — third sentence fragment wrapped in XX...XX | `test_cli_doctor.py::test_claude_plugin_row_disabled_name_and_detail_are_exact` — mutant: FAIL — tuple mismatch at index 2 |
| 89 | killed | doctor.py:427 — doctor()'s except-fallback check name → "XXClaude Code pluginXX" | `test_cli_doctor.py::test_claude_plugin_row_exception_is_caught_and_reported` — mutant: FAIL — KeyError: 'Claude Code plugin' (row now keyed under the mangled name) |
| 90 | killed | doctor.py:427 — except-fallback ok flag False → True (SEMANTIC) | `test_cli_doctor.py::test_claude_plugin_row_exception_is_caught_and_reported` — mutant: FAIL — assert (True, 'error: boom') == (False, 'error: boom') |
| 91 | killed | doctor.py:427 — f"error: {exc}" wrapped in XX...XX | `test_cli_doctor.py::test_claude_plugin_row_exception_is_caught_and_reported` — mutant: FAIL — assert (False, 'XXerror: boomXX') == (False, 'error: boom') |

### doctor-rest — 7 killed, 4 equivalent, 0 unkillable · review **PASS**
Commits: c81efcd, 28c2e06 · 5 tests added · suite 1871 passed, 1 skipped, 5 xfailed, 0 failed (baseline 1866 + 5 new tests)
Reviewer re-ran the triple for ids 4, 8, 28, 30, 35, 36, 78 and re-derived equivalences 3, 9, 11, 73.

| id | outcome | mutation | pin / proof |
|---|---|---|---|
| 3 | equivalent | minutes = int(age // 60) -> int(age / 60) | **equivalent because** Line only runs when age > KEEPALIVE_MAX_PLAYER_AGE_S (305.0), so age is always positive here; for any positive x, int(x // 60) == int(x / 60) (floor division equals truncation for non-negative quotients). Verified empirically across many ages (305.0001, 360, 400, 900, 3661) — never diverged. No input reaching this line can distinguish the two. |
| 4 | killed | int(age // 60) -> int(age // 61) | `tests/test_keepalive_doctor.py::test_keepalive_stall_message_is_exact_for_a_900s_stall` — mutant: FAIL: AssertionError, actual detail '...for 14 minutes - ...', expected '...for 15 minutes - ...' (age=900.0) |
| 8 | killed | 'sonari keepalive on.' -> 'XXsonari keepalive on.XX' | `tests/test_keepalive_doctor.py::test_keepalive_stall_message_is_exact_for_a_900s_stall` — mutant: FAIL: AssertionError, actual detail ended '...off, then XXsonari keepalive on.XX', expected '...off, then sonari keepalive on.' |
| 9 | equivalent | '' if minutes == 1 else 's' -> 'XXXX' if minutes == 1 else 's' | **equivalent because** minutes = int(age // 60) with age > 305.0 as precondition means minutes >= 5 for every possible call (min is int(305.0001//60)=5, confirmed by direct computation). minutes == 1 is False in both original and mutant for every reachable input, so the ternary always yields 's' either way. The mutated value on the dead True-branch is never selected by any input. |
| 11 | equivalent | minutes == 1 -> minutes == 2 | **equivalent because** Same reachability argument as id 9: minutes is provably >= 5 for every call that reaches this line (the age > 305.0 guard forces it), so minutes == 2 is also always False in both original and mutant. Both boundary values (1 and 2) sit below the function's own floor of 5, making this a structurally unreachable branch, not merely an untested one. |
| 28 | killed | kokoro.is_installed() or kokoro_provision.neural_healthy(...) -> ... and ... | `tests/test_doctor_voice_row.py::test_neural_ok_is_true_when_either_source_says_healthy` — mutant: FAIL: assert False is True |
| 30 | killed | neural_ok = _neural_ok() -> neural_ok = None (no-op self-assignment under the `if neural_ok is None` guard) | `tests/test_doctor_voice_row.py::test_voice_row_computes_neural_ok_itself_when_the_caller_does_not_know_it` — mutant: FAIL: AssertionError, actual ('voice', False, '...cannot load...'), expected ('voice', True, 'af_heart') |
| 35 | killed | 'the configured neural voice, {0}, cannot load - every ' -> 'XXthe configured neural voice, {0}, cannot load - every XX' | `tests/test_doctor_voice_row.py::test_voice_row_cannot_load_message_is_exact` — mutant: FAIL: AssertionError, actual string wrapped in XX...XX vs expected unwrapped sentence |
| 36 | killed | 'utterance will fail. Run: sonari voices install.' -> 'XXutterance will fail. Run: sonari voices install.XX' | `tests/test_doctor_voice_row.py::test_voice_row_cannot_load_message_is_exact` — mutant: FAIL: AssertionError, actual string's tail wrapped in XX...XX vs expected unwrapped sentence |
| 73 | equivalent | neural_enabled = neural_healthy = False -> = None (initializers before the try block) | **equivalent because** Both later read sites (the neural_ok assembly and the neural-voices row) check `neural_exc is not None` before reading either variable. If kp.neural_enabled() raises, neural_exc is set and both readers short-circuit past the stale initializers. If it succeeds, neural_enabled is unconditionally overwritten with the real value; if that value is falsy, neural_healthy's assignment is skipped but both readers branch away on neural_enabled's real (False) value before ever reaching a point that reads neural_healthy. No execution path reads either variable while it still holds the mutated initializer. |
| 78 | killed | neural_ok = None -> neural_ok = "" | `tests/test_cli_doctor.py::test_doctor_voice_row_falls_back_to_local_kokoro_when_venv_is_not_provisioned` — mutant: FAIL: AssertionError, actual (False, 'the configured neural voice, af_heart, cannot load - every utterance will fail. Run: sonari voices install.'), expected (True, 'af_heart') |

### spearcon — 8 killed, 5 equivalent, 0 unkillable · review **PASS**
Commits: 6cc3575 · 6 tests added · suite 1872 passed, 1 skipped, 5 xfailed, 0 failed (baseline 1866 passed + 6 new tests; no rerun needed, documented concurrency flake did not trigger)
Reviewer re-ran the triple for ids 171, 179, 184, 185, 190, 209, 210, 225 and re-derived equivalences 174, 193, 194, 195, 201.

| id | outcome | mutation | pin / proof |
|---|---|---|---|
| 171 | killed | _PUBLISHED = object() -> _PUBLISHED = None | `tests/test_spearcon.py::test_path_for_explicit_none_voice_keys_system_default_not_published` — mutant: AssertionError: assert PosixPath('.../0d0fff69ccab6b1a.aiff') != PosixPath('.../0d0fff69ccab6b1a.aiff') -- explicit path_for(label, None) collapsed onto the published-voice path |
| 174 | equivalent | line.split("#", 1)[0] -> line.split("#", 2)[0] | **equivalent because** str.split(sep, maxsplit)[0] is the text before the FIRST occurrence of sep for any maxsplit>=1 (or the whole string if sep never occurs); maxsplit only bounds further splits to the right. Index [0] is identical for maxsplit=1 and maxsplit=2 on every input, so nothing downstream of parts[0] can ever differ. |
| 179 | killed | malformed-line continue -> break | `tests/test_spearcon.py::test_voice_availability_keeps_scanning_past_a_malformed_line` — mutant: AssertionError: assert False is True -- a single malformed first line aborted the scan before reaching the line with the wanted voice |
| 184 | killed | .replace("(Premium)", "") -> .replace("XX(Premium)XX", "") | `tests/test_spearcon.py::test_voice_availability_matches_premium_bare_name` — mutant: AssertionError: assert False is True -- "Ava (Premium)" never bare-matched "ava" since the Premium tag was never stripped |
| 185 | killed | .replace("(Premium)", "") -> .replace("(Premium)", "XXXX") | `tests/test_spearcon.py::test_voice_availability_matches_premium_bare_name (same test, independently re-applied and re-verified against this patch)` — mutant: AssertionError: assert False is True -- bare form became "Ava XXXX" instead of "Ava" |
| 190 | killed | rate: int = 525 -> rate: int = 526 | `tests/test_spearcon.py::test_default_rate_is_525` — mutant: AssertionError: assert '-r 525' in 'say -v Samantha -r 526 -o ... .aiff' |
| 193 | equivalent | __init__ initial self._published = (None, False, True) -> (None, True, True) | **equivalent because** the very next line unconditionally calls self.set_voice(voice), which overwrites self._published without ever reading the prior value; self cannot escape __init__ before it returns, so no caller or thread can observe the initial tuple. grep confirms no external reader of _published. |
| 194 | equivalent | __init__ initial self._published = (None, False, True) -> (None, False, False) | **equivalent because** same dead-store reasoning as 193 -- overwritten unconditionally on the next line before any possible read. |
| 195 | equivalent | __init__ initial self._published = (None, False, True) -> None | **equivalent because** same dead-store reasoning as 193/194 -- overwritten unconditionally on the next line before any possible read, including when the tuple is replaced by a bare None. |
| 201 | equivalent | kokoro branch: renderable, available = False, False -> False, True | **equivalent because** available is read in exactly three places (generate, get, pregenerate) and in all three the read is gated behind renderable; generate() returns before reaching `if available` whenever renderable is False, and get()/pregenerate() discard available entirely (bound as _available). The kokoro branch always pins renderable=False (unaffected by this mutation), so the changed available value is never observable through any exposed path. No external code reads _published directly (grep-verified). |
| 209 | killed | raw = "{0}\|{1}\|{2}".format(...) -> "XX{0}\|{1}\|{2}XX".format(...) | `tests/test_spearcon.py::test_key_uses_exact_pipe_delimited_voice_rate_label_format` — mutant: AssertionError: assert PosixPath('.../805a67ccbb673dc9.aiff') == PosixPath('.../0d0fff69ccab6b1a.aiff') -- hash of wrapped raw string no longer matches sha256('Samantha\|525\|backend') |
| 210 | killed | voice or "" -> voice or "XXXX" | `tests/test_spearcon.py::test_path_for_explicit_none_voice_keys_system_default_not_published (second assertion)` — mutant: AssertionError: assert PosixPath('.../85a373f3c8728d43.aiff') == PosixPath('.../736a4569e8c0af5e.aiff') -- raw string became 'XXXX\|525\|backend' instead of '\|525\|backend' |
| 225 | killed | if not short or not renderable: -> if not short and not renderable: | `tests/test_spearcon.py::test_generate_on_unrenderable_cache_never_spawns_even_with_a_label` — mutant: AssertionError: assert [['sh', '-c', 'say -r 525 -o .../....part .../f89a149daf8d2606.aiff']] == [] -- generate() proceeded to spawn `say` on an unrenderable (Kokoro) cache with a real label |

### core — 16 killed, 3 equivalent, 0 unkillable · review **PASS**
Commits: 375d915, 50b49f3 · 10 tests added · suite 1876 passed, 1 skipped, 5 xfailed, 0 failed (baseline 1866+10 new; known concurrency flake did not trip; sacrificial HOME, PYTHONDONTWRITEBYTECODE=1, no:cacheprovider)
Reviewer re-ran the triple for ids 96, 97, 104, 113, 131, 133, 134, 135, 136, 148, 152, 154, 156, 157, 164, 165 and re-derived equivalences 98, 99, 127.

| id | outcome | mutation | pin / proof |
|---|---|---|---|
| 96 | killed | control.py on_set_keepalive: `if not v:` -> `if v:` (OFF-edge inverted) | `tests/test_keepalive_toggle.py::test_plain_on_press_never_forces_a_replay_edge` — mutant: FAIL: assert [False, True] == [True] (a bare ON press forced a phantom False->True edge, bouncing the live player chain) |
| 97 | killed | control.py: `_keepalive_off_seq += 1` -> `= 1` | `tests/test_keepalive_toggle.py::test_second_off_after_an_applied_first_is_still_replayed_as_an_edge` — mutant: FAIL: assert [False, True, True] == [False, True, False, True] (second same-utterance OFF lost) |
| 98 | equivalent | control.py: `_keepalive_off_seq += 1` -> `-= 1` | **equivalent because** The counter's only reader is `seq != self._keepalive_off_applied` (host.py:1344), and applied is re-synced to seq on every reaping tick (host.py:1358); the bump at control.py:313 is the only writer. Any fixed nonzero per-OFF delta yields an identical inequality trace — never ordered, exposed, or persisted, and Python ints cannot wrap. A white-box pin of the value ==1 after one OFF would assert source, not behavior; rejected as dishonest. |
| 99 | equivalent | control.py: `_keepalive_off_seq += 1` -> `+= 2` | **equivalent because** Same proof as 98: the value is only compared `!=` against a shadow re-synced at each reap, so +1, -1 and +2 are indistinguishable through the sole read. |
| 104 | killed | host.py __init__: `self._spearcon_repoint = None` -> `""` | `tests/test_daemon_spearcon.py::test_startup_records_no_pending_repoint` — mutant: FAIL: AssertionError: assert [''] == [] (first tick called SpearconCache.set_voice("")) |
| 113 | killed | host.py _keepalive_recheck: `config.get("keepalive_enabled", True)` -> default False | `tests/test_keepalive_toggle.py::test_missing_config_key_reads_enabled_at_the_reaping_tick` — mutant: FAIL: assert [False] == [True] |
| 127 | equivalent | host.py _speak_loop_once: initial `held = False` -> `held = None` | **equivalent because** `held` is a function-local read exactly once, at `if item is None and not held and ...` (host.py:1535) — truthiness only. None and False are both falsy; the variable is never identity-compared, returned, or stored, and its only other write is `held = True`. Verified by grep over the whole function: three occurrences total. |
| 131 | killed | host.py held re-check: `(item is None or not item.through_mute)` -> `and` | `tests/test_concurrency_guards.py::test_stop_landing_between_hold_check_and_pop_requeues_and_holds` — mutant: FAIL: assert ['caught by the stop'] == [] (mute leak: the item spoke through the racing stop); also AttributeError: 'NoneType' object has no attribute 'through_mute' in the dry-pop test |
| 133 | killed | host.py held re-check: `if item is not None:` -> `if item is None:` | `tests/test_concurrency_guards.py::test_stop_landing_between_hold_check_and_pop_requeues_and_holds` — mutant: FAIL: assert 0 == 1 (len(st.queue) — the popped item was dropped instead of re-queued) |
| 134 | killed | host.py held re-check: `item = None` -> `item = ""` | `tests/test_concurrency_guards.py::test_stop_landing_between_hold_check_and_pop_requeues_and_holds` — mutant: FAIL: AttributeError: 'str' object has no attribute 'text' (raised out of _speak_loop_once) |
| 135 | killed | host.py held re-check: `held = True` -> `held = False` | `tests/test_concurrency_guards.py::test_stop_racing_an_empty_pop_never_lets_keep_going_steal_the_voice` — mutant: FAIL: AssertionError: assert 'B' == 'A' (keep-going advanced the voice off the just-stopped speaker and spoke B's backlog) |
| 136 | killed | host.py held re-check: `held = True` -> `held = None` | `tests/test_concurrency_guards.py::test_stop_racing_an_empty_pop_never_lets_keep_going_steal_the_voice` — mutant: FAIL: AssertionError: assert 'B' == 'A' |
| 148 | killed | keepalive.py _spawn_locked except-path: `self._last_death = self._clock()` -> `None` | `tests/test_keepalive_manager.py::test_failed_spawn_paces_the_tick_retry_by_backoff` — mutant: FAIL: assert 2 == 1 (tick retried the failed spawn inside the BACKOFF_S window) |
| 152 | killed | keymap.py skip_pile: `"proposed": None,` key -> `"XXproposedXX"` | `tests/test_keymap.py::test_every_action_carries_exactly_the_registry_schema_keys` — mutant: FAIL: AssertionError: skip_pile — Extra items in the left set: 'XXproposedXX' |
| 154 | killed | paths.py: CLAUDE_SETTINGS_PATH `".claude"` -> `"XX.claudeXX"` | `tests/test_paths.py::test_claude_settings_path_is_claude_code_settings_under_home` — mutant: FAIL: PosixPath('.../XX.claudeXX/settings.json') != .../'.claude'/'settings.json' |
| 156 | killed | paths.py: `"settings.json"` -> `"XXsettings.jsonXX"` | `tests/test_paths.py::test_claude_settings_path_is_claude_code_settings_under_home` — mutant: FAIL: PosixPath('.../.claude/XXsettings.jsonXX') != .../'.claude'/'settings.json' |
| 157 | killed | paths.py: `CLAUDE_SETTINGS_PATH = Path.home() / ".claude" / "settings.json"` -> `= None` | `tests/test_paths.py::test_claude_settings_path_is_claude_code_settings_under_home` — mutant: FAIL: assert None == .../'.claude'/'settings.json' |
| 164 | killed | queue.py SpeechItem: `through_mute: bool = False` -> `True` | `tests/test_queue.py::test_speech_item_is_not_through_mute_by_default` — mutant: FAIL: AssertionError: assert True is False |
| 165 | killed | queue.py SpeechItem: `through_mute: bool = False` -> `None` | `tests/test_queue.py::test_speech_item_is_not_through_mute_by_default` — mutant: FAIL: AssertionError: assert None is False |

## Totals

**47 killed with tests · 13 proven equivalent · 0 unkillable = 60.**

## Corrections to earlier rulings

The branch ledger had recorded the in-lock `held` re-check in `_speak_loop_once` and its
`and not held` as *known-justified — a race guard unreachable single-threaded*. The core
group was told to re-derive that hypothesis rather than accept it, and **refuted it**: the
guarded state (a stop landing between the lock-free hold check and the locked pop —
`stopped=True` with the item still queued, because STOP does not clear the queue) is
reachable and deterministically reproducible, and four of its mutants are audible defects
(mute leak 131, dropped utterance 133, crashing tick 134, voice drift 135/136). All are now
pinned. The other pre-recorded justification — a live-side `through_mute=True` mutant in
navigation — did not appear as a survivor in the hunk lane at all.

## Whole-file census lanes (informational, NOT this gate)

Three whole-file lanes ran against base `49f81d2` for the broader picture. They are not part
of the gate's verdict: their survivors on lines the branch never touched are TRIAGE2/p4c
territory. `features` rc=1 with 121 survivors; `host` 535 killed / 146 survived / 2 timeout;
`support` STOPPED EARLY at 146 killed / 71 survived / 1488 untested — only 135 of its 1705
mutants were ever in-hunk and the hunk lane covers all of those, so finishing it meant ~9
more hours mutating code this branch never wrote.

## The incremental lane — CLEAN

The first lane ran at tip `b894543`, so `a71a6d7`'s two-line drop, `pregenerate`'s snapshot
and the comment corrections were not covered by it. A second, incremental lane closed that:

```
fw_hunk_lane.sh 67bfbc4 b894543 hunks-inc
MUTATION-GATE lane=hunks-inc tip=67bfbc4 killed=4 survived=0 timeout=0 suspicious=0 untested=0 rc=0
```

33 added lines across `playback.py`, `host.py` and `spearcon.py`, patch parse cross-checked,
262s, residue 0 — **4 mutants, all killed, nothing survived.** The pins written for those
commits (the drop-doctrine boundary in `test_dead_stream_voice.py` and `pregenerate`'s warm
set in `test_spearcon.py`) hold.

**Together the two lanes cover every line this branch adds, and the gate is closed:**
234 mutants, 174 killed by the suite as it stood, 47 more killed by new pins, 13 proven
equivalent with a per-id proof, 0 unaccounted.
