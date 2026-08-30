# Task C — Doctor (BUG-7/10/11 + rewording) — Independent Review

**Verdict: PASS (mergeable)**

Worktree: `/Users/Nima.Hakimi/Projects/private/sonari-fw-c`, branch `fw/c-doctor`, base `build/fix-wave` (1edac62).
Commits reviewed: `ad29288`, `ad236b4`.

## 1. Source diff — lands where the plan says, invariants preserved

Files touched: `src/sonari/cli/doctor.py`, `src/sonari/cli/checkmeta.py` — both on the Task C allowlist — plus
`src/sonari/paths.py` (new `CLAUDE_SETTINGS_PATH` constant), which is **not** on the table's file list for Task C.
This is a disclosed, correctly-justified exception, not a drive-by: `tests/test_no_independent_home_derivation.py`
statically forbids any module outside `paths.py` (or its explicit allowlist) from calling `Path.home()`/`expanduser`
directly, and `doctor.py` is not in that allowlist. I read the guard myself — it's real, and its own failure message
names "derive it from a paths.py constant" as the preferred fix. Routing `_claude_plugin_row`'s default path through
`paths.CLAUDE_SETTINGS_PATH` was the only compliant option; a bare `Path.home()` in `doctor.py` (the plan's literal
Step 4 snippet) would have failed that guard. `paths.py` is not claimed by any other task's file list (A/B/D/E/F
touch queue.py, host.py, navigation.py, playback.py, keepalive.py, control.py, spearcon.py, bootstrap.py, config.py,
hotkeys.py, keymap.py, sessions.py — no overlap), so no merge-conflict risk.

`tests/_isolation.py` also gained one `_setattr(paths, "CLAUDE_SETTINGS_PATH", sibling_root / ".claude" /
"settings.json")` line — required by a **second**, independent guard, `tests/test_paths_conftest_isolation.py`,
which regexes every uppercase module-level constant in `paths.py` and fails if it isn't repointed by the isolation
list or explicitly allowlisted. Both guards passed in my full-suite run (below), confirming the routing is correct,
not just plausible.

`doctor()` wiring matches the plan exactly: `_claude_plugin_row()` is appended immediately after
`hooks_doctor_row()`, wrapped in the same `try/except Exception` idiom as every neighbouring row (doctor().md
Global Constraints: "doctor must never raise" — preserved). `_voice_row(st)` is called with no `neural_ok=`
override, so the Kokoro branch is fully lazy per-call, exactly as designed for real invocations. No drive-by edits
anywhere else in `doctor()` — diffed the whole function, every other row is byte-identical except the three named
wording changes (keepalive stall, speech-path stuck, restore-health count).

Comments/docstrings were updated everywhere behavior changed: `_voice_row`'s docstring gained the two-families
paragraph, `_claude_plugin_row` is a full new docstring naming BUG-10 and the verified settings shape, and the
`doctor()` call site carries an inline BUG-10 comment distinguishing it from `hooks_doctor_row()` (own-source-tree
vs. Claude-Code's-own-state). `checkmeta._SPOKEN` gained one line; `_WARN` is untouched, so the new row is
correctly fail-class, not advisory — verified directly (`is_warn("Claude Code plugin")` is `False`).

No lock discipline applies to this task (CLI-only, no daemon state, no `_enqueue` call sites) — confirmed by reading
the whole diff; nothing here touches `daemon/host.py` or any lock.

### 1a. Real finding: the "at most one `neural_healthy` shell-out per doctor run" requirement is violated

The plan is explicit (Task C Design paragraph, and again in Step 3): *"`doctor()` computes the neural verdict ONCE
and feeds both the voice row and the existing 'neural voices' row ... never twice per doctor run."* The shipped
code does not do this. `_voice_row(st)` is called bare at `doctor.py:346` (no shared `neural_ok`), so for a
configured Kokoro voice it calls `_neural_ok()` → `kokoro_provision.neural_healthy(str(paths.APP_DIR))` internally.
Later, the pre-existing "neural voices" row (`doctor.py:415-424`, untouched by this diff) independently calls
`kp.neural_healthy(str(paths.APP_DIR))` again if `kp.neural_enabled()` is true.

I verified this is not just a theoretical reading — I drove `doctor()` end-to-end (see §4) with a counting wrapper
around `kokoro_provision.neural_healthy`, a fixture HOME, `client.send` reporting `voice: "af_heart"` (a Kokoro
voice), and `kp.neural_enabled() == True`: **`neural_healthy` was called exactly twice in one `doctor()` run.**
`neural_healthy` shells out via `subprocess.check_output` to spawn the venv's own Python interpreter and import
`kokoro_onnx`/`numpy` — a real, non-trivial-cost process spawn, not a cheap in-memory check. This doubles that cost
on the single most common path for anyone actually using the neural voice feature (a configured Kokoro voice with
the venv provisioned) — exactly the population the plan's requirement was written to protect.

The implementer disclosed this as a deviation with a defensible rationale (sharing `_neural_ok()`'s OR'd
`is_installed() or neural_healthy()` formula into the narrower, separately-pinned "neural voices" row risked
regressing `test_doctor_neural_row_fails_when_venv_unhealthy`), and correctly noted no test enforces the call-count
bound — so nothing failed, and nothing regressed. But the deviation was **not** escalated into the report's
`concerns` list (only two unrelated items are there), even though it's a violation of an explicit, reasoned plan
requirement with a verified real-world cost. This is a legitimate follow-up, not a blocker: the fix is mechanical
(compute `neural_ok = kp.neural_healthy(...) if kp.neural_enabled() else None` once in `doctor()`, pass it into
`_voice_row(st, neural_ok=...)`, and have the "neural voices" row's `elif` reuse the same value rather than
`is_installed() or neural_healthy()`'s wider OR — which is exactly the restructuring the plan's Step 3 already
sketches: `elif (neural_ok if neural_ok is not None else kp.neural_healthy(...))`). I did not apply this myself
(reviewer, no edits) — recommend a small follow-up commit or a controller-ratified "leave it" call, not a re-do of
Task C.

**Severity: Important, not Critical.** `neural_healthy()` swallows every exception internally and is a pure
function of `app_dir` with no side effects — calling it twice yields the same, correct answer both times (verified
in the same probe: voice row and neural-voices row agreed). This is a latency regression on a diagnostic CLI
command, not a correctness bug, and does not block merge.

### 1b. Residual open item (inherited from the plan, not an implementer defect)

`_claude_plugin_row`'s `enabledPlugins` shape (`{"sonari@<marketplace>": true}`) is taken from the plan's own
"verified on the owner's machine" claim. Neither the implementer nor I could independently re-verify this against a
real `~/.claude/settings.json` (my instructions explicitly forbid touching `~/.claude`; the implementer's sandbox
has none either). If the real shape differs even slightly on Nima's machine, this row will read a working Sonari
install as red. This is worth a real-machine spot-check before or shortly after merge — flagged, not blocking.

## 2. Test-tamper audit

`git diff build/fix-wave...fw/c-doctor -- tests/` touches 7 files. I read every hunk:

- `tests/test_doctor_voice_integrity.py`: three `@pytest.mark.xfail(strict=True, ...)` decorators removed
  (BUG-7/BUG-10/BUG-11 pins), **zero change to any test body, assertion, or docstring**. This is the mandated
  RED-step protocol, not tampering.
- `tests/test_doctor_voice_row.py`, `tests/test_cli_doctor.py`, `tests/test_keepalive_doctor.py`,
  `tests/test_doctor_speech_path.py`, `tests/test_doctor_restore_health.py`: pure additions (new test functions
  appended). No existing assertion in any of these files was touched.
- `tests/_isolation.py`: pure addition (one new `_setattr` call), no existing line changed.

**No pre-existing assertion was modified or weakened anywhere in this diff.** The implementer's `tamper_audit: []`
is accurate. (Their `tests_modified: 3` in the summary counts the three decorator removals — technically a file
edit, but not an assertion change; I'm calling this out so the count isn't misread as 3 weakened tests.)

Because no pre-existing assertion changed, the plan's "re-run modified pre-existing tests against source-only diff"
step has nothing to audit for weakening — but I ran the full source-only-diff check anyway, on all *new/flipped*
assertions, per my task brief (§3 below), which is the stronger check.

## 3. Source-only-diff rerun (RED verification)

Built a detached scratch worktree at `ad236b4` (`git worktree add --detach $TMPDIR/rv-C ad236b4`), then checked out
`tests/` from `ad236b4` (Task C's tests) with `src/` reset to `1edac62` (pre-Task-C source):

```
git checkout ad236b4 -- tests/
git checkout 1edac62 -- src/
```

Ran the six affected test files under a fresh sacrificial HOME. Result: **10 failed, 39 passed** (`test_cli_doctor.py`
correctly fails collection entirely — `ImportError: cannot import name '_claude_plugin_row'` — since the function
doesn't exist in base source; I confirmed the other 4 new plugin-row tests in that file behave the same way when
isolated). The 10 genuine RED failures, all against unmodified base source:

- `test_bug7_...`, `test_bug11_...`, `test_bug10_...` (the three pins) — XPASS(strict) when run against the FIXED
  source with the OLD test file (proving the fix actually flips them), and plain AssertionError-style FAILED when
  run against BASE source with the NEW test file (proving the pin bites before the fix). Both directions checked.
- `test_voice_row_fails_open_for_a_native_voice_when_only_kokoro_names_are_listed`,
  `test_voice_row_is_red_for_a_kokoro_voice_whose_engine_cannot_load`,
  `test_voice_row_is_green_for_a_kokoro_voice_whose_engine_loads` — all fail against base (`_voice_row` takes no
  `neural_ok` kwarg pre-fix / no Kokoro branch exists).
- `test_stalled_chain_names_the_oldest_player_with_a_plural_minute` — fails against base (`'the same silent
  player...'` doesn't start with `'the oldest silent player...'`).
- `test_stalled_speech_path_names_a_singular_item_and_session` — fails against base (base always renders plural
  `"1 items are"`/`"1 sessions"`).
- `test_restore_health_names_a_singular_session`, `test_restore_health_names_plural_sessions` — both fail against
  base (base literal is `"N session(s),"` for every N, matching neither `"1 session,"` nor `"2 sessions,"`).

One new test, `test_stalled_speech_path_names_plural_items_and_sessions` (n=2, k=2), correctly does **not** fail
against base — base's hardcoded plural wording is byte-identical to the new dynamic-plural wording at n=2. This is
expected and correct: the plural case was never broken, only the singular case pins the bug; the test still has
value as a non-regression pin going forward.

Cleaned up: `git worktree remove --force $TMPDIR/rv-C` (confirmed via `git worktree list`, gone).

## 4. Full suite + end-to-end probe

Full suite from the actual `fw/c-doctor` worktree, sacrificial HOME:

```
1832 passed, 1 skipped, 11 xfailed in 51.52s
```

Matches the implementer's claim exactly, and matches the plan's formula (1816 base + 3 flipped pins + 13 new tests
= 1832; 14 − 3 flips = 11 xfailed remaining). `find "$SAC" -mindepth 1 | wc -l` → `0` (no residue).

End-to-end probe (task item 4): drove the **real** `doctor.doctor()` (not just the unit-level row functions) under
a fixture HOME with a real `~/.claude/settings.json` (`{"enabledPlugins": {"sonari@sonari": true}}`), a mocked
`client.send` reporting `voice: "af_heart"`, `kp.neural_enabled() → True`, and a counting wrapper around
`kp.neural_healthy`. Findings:

```
neural_healthy call count: 2
voice row: (False, 'the configured neural voice, af_heart, cannot load - every utterance will fail. Run: sonari voices install.')
neural voices row: (False, 'venv present but Kokoro import failed — re-run: sonari voices install')
Claude Code plugin row: (True, 'enabled (sonari@sonari)')
```

This confirms three things at once: (a) the `Claude Code plugin` row correctly reads a real fixture file end-to-end
through `paths.CLAUDE_SETTINGS_PATH` under isolation, not just in the unit tests that construct
`_claude_plugin_row()` directly; (b) the voice row and neural-voices row agree with each other when a Kokoro voice
is broken (no cross-row inconsistency from the two independent shell-outs); (c) the double-shell-out from §1a is
real, not a misreading of the source.

I did not probe a scenario the plan's own tests already cover well (native-voice fail-open, green Kokoro path) —
the unit tests for those are direct and I traced them by hand against the source above; the probe's marginal value
was specifically the cross-row / real-fixture-file interaction the unit tests can't see individually.

## Summary

The implementation matches the plan closely: BUG-7/10/11 are each independently verified fixed via a real
source-only-diff RED/GREEN check (not just trusting the implementer's claim), the wording changes are correct and
tested for both singular and plural where reachable, no pre-existing test was weakened, the one out-of-allowlist
file (`paths.py`) is a correctly-forced exception with no merge-conflict risk, and the full suite plus my own
independent full-suite run agree exactly. The one real code-quality finding — `neural_healthy` shells out twice
instead of once, against the plan's explicit requirement — is a genuine, empirically-confirmed deviation, but it is
a latency cost on a diagnostic command, not a correctness bug, doesn't regress any test, and is easy to fix in a
small follow-up. It does not block merge.
