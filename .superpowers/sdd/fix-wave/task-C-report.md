# Task C report — Doctor (BUG-7 / BUG-10 / BUG-11 + rewording)

**Worktree:** `/Users/Nima.Hakimi/Projects/private/sonari-fw-c`
**Branch:** `fw/c-doctor` (based on `build/fix-wave` @ `1edac62`)
**Commit:** `ad29288` — "fix(doctor): judge a Kokoro voice by engine health, fail open on an unreadable native listing, observe Claude Code's plugin enablement; reword rows"

## Status: DONE_WITH_CONCERNS

One design decision went beyond the plan's literal text (routing a new path
through `paths.py` + `tests/_isolation.py` instead of a bare `Path.home()`
call, forced by a pre-existing hermeticity guard the plan didn't anticipate —
see Deviation 6). Everything else ran exactly as planned or better than
predicted.

## Steps taken (plan Task C, followed in order)

1. **Baseline**: full suite in this worktree before any change —
   `1816 passed, 1 skipped, 14 xfailed in 54.56s`. Matches the dispatch's
   stated baseline exactly.

2. **RED — Step 1**: removed the three `@pytest.mark.xfail(strict=True, ...)`
   decorators in `tests/test_doctor_voice_integrity.py` (docstrings kept
   verbatim). Ran the file: all 3 FAILED, matching the plan's predicted
   shapes (BUG-7's fail-open assertion, BUG-11's "unhealthy" assertion,
   BUG-10's "not spoken.startswith('Sonari is healthy')" assertion — the last
   one failed with the exact message `'Sonari is healthy. 14 checks passed.'`).

3. **RED — Step 2**: appended the plan's three voice-row tests to
   `tests/test_doctor_voice_row.py` (verbatim). Appended the plan's
   plugin-row tests to `tests/test_cli_doctor.py`, adapted per Deviations
   3 and 7 below. Appended one wording test per changed string to
   `tests/test_keepalive_doctor.py`, `tests/test_doctor_speech_path.py`
   (two tests: singular + plural), `tests/test_doctor_restore_health.py`
   (two tests: singular + plural) — see Deviation 4 for why the keepalive
   wording test is plural-only. Ran all five files: exactly the 4 wording
   tests genuinely failed (`_claude_plugin_row` didn't exist yet, so
   `test_cli_doctor.py` failed at collection — expected, transient); the
   plural speech-path test passed by coincidence (today's hardcoded string
   already says "items"/"sessions", the plural form) but still pins real
   post-fix behavior.

4. **`_voice_row` — Step 3**: implemented `_neural_ok()` and the redesigned
   `_voice_row(st, list_voices=None, neural_ok=None)`, plan's code verbatim.
   Kokoro voices are judged by `kokoro.is_installed() or
   kokoro_provision.neural_healthy(...)`; native voices are judged against
   the listing's non-Kokoro entries, fail-open only when that native subset
   is empty. Did **not** wire cross-row neural-verdict sharing into
   `doctor()` — see Deviation 5.

5. **`_claude_plugin_row` + checkmeta + wiring — Step 4**: implemented
   `_claude_plugin_row(settings_path=None)` (plan's code, with the default
   path source adapted — Deviation 6) and wired it into `doctor()` right
   after `hooks_doctor_row()`. Added `"Claude Code plugin": "Claude Code
   plugin"` to `checkmeta._SPOKEN`; left it out of `_WARN` (fail-class).
   **The controller's predicted "dozen-ish existing doctor tests go red"
   never materialized — see Deviation 2.**

6. **Rewording — Step 5**: three plural/grammar fixes (see `changed_strings`
   below for exact old→new text):
   - `_keepalive_row`'s stall sentence: "the same silent player has been
     holding" → "the oldest silent player has held", plus a plural-aware
     `minute(s)`.
   - `_speech_path_row`'s stuck sentence: plural-aware `item(s)` / `is`-`are`
     / `session(s)`.
   - Restore-health's session count: plural-aware `session(s)`.
   Passed over the other receipts-era rows (`degraded: …`, the voice-row
   sentences, `held (…)`) for plural/grammar defects: none found — none of
   those strings interpolate a count that can be singular (`GIVEUP_N` is
   always > 1; the voice-row and held sentences name a single voice/session
   by construction, never a counted plural).

7. **GREEN + full suite**: doctor/keepalive/checkmeta cluster (20 files,
   132 tests) → all green. Full suite →
   **`1832 passed, 1 skipped, 11 xfailed, 0 failed in 52.92s`**.
   Math: baseline 1816 + 13 new tests + 3 flipped pins (now passing, no
   longer xfailed) = 1832; 14 − 3 flips = 11 xfailed. Exact match to the
   dispatch's expected line. `find "$SAC" -mindepth 1 | wc -l` → `0`.

8. **Commit** `ad29288` — one commit for the whole task (RED+GREEN+rewording
   together), matching the plan's own Task-C structure: every plan-task in
   this fix wave has exactly ONE commit step at its end (Task A's step 8,
   Task B's step 5, Task C's step 6 all read "GREEN + full suite + commit"
   as a single unit), so this is the plan's own checkpoint granularity, not
   a shortcut. `git add` list: the plan's six files
   (`src/sonari/cli/doctor.py src/sonari/cli/checkmeta.py
   tests/test_doctor_voice_integrity.py tests/test_doctor_voice_row.py
   tests/test_cli_doctor.py tests/test_keepalive_doctor.py
   tests/test_doctor_speech_path.py tests/test_doctor_restore_health.py`)
   plus two files the plan did not list (`src/sonari/paths.py`,
   `tests/_isolation.py`) forced by Deviation 6.

## Red-probe (test-integrity gate 1)

```
cd sonari-fw-c && RED_PROBE_CMD="$PY -m pytest -x -p no:cacheprovider" HOME="$SAC" \
  ~/.claude/scripts/red-probe.sh build/fix-wave

red-probe: helper (not a collectible test), copied but not probed: tests/_isolation.py
red-probe: fails on base (genuine): tests/test_cli_doctor.py
red-probe: fails on base (genuine): tests/test_doctor_restore_health.py
red-probe: fails on base (genuine): tests/test_doctor_speech_path.py
red-probe: fails on base (genuine): tests/test_doctor_voice_integrity.py
red-probe: fails on base (genuine): tests/test_doctor_voice_row.py
red-probe: fails on base (genuine): tests/test_keepalive_doctor.py
RED-PROBE: checked=6 failed_on_base=6 passed_on_base=0 characterization=0
```

All 6 changed test files genuinely fail against `build/fix-wave`; zero
passed-on-base (hollow). `tests/_isolation.py` correctly identified as a
non-collectible helper. Residue after this run: `0`.

## Mutation gate (test-integrity gate 2)

**Not run (relocated).** Per dispatch: relocated to the controller (needs an
unsandboxed mutmut run under the real HOME).

## Suite coherence (test-integrity gate 3)

`TEST-MAP.md` lives at the fixwave repo root
(`/Users/Nima.Hakimi/Projects/private/sonari-fixwave/TEST-MAP.md`), not the
`scratchpad/e3-review/test-audit/` path the dispatch gave (that directory
does not exist in this checkout). Consulted it before writing any test:
§6 "Doctor / health diagnostics" names `test_cli_doctor.py`,
`test_doctor_restore_health.py`, `test_doctor_speech_path.py`,
`test_doctor_voice_row.py` as `cli/doctor.py`'s owning cluster, and
`test_keepalive_asset.py, test_keepalive_doctor.py, ...` as
`daemon/keepalive.py`'s (the doctor half of which owns `_keepalive_row`).

**Extend-or-new decision: extend.** Every test I wrote landed in one of the
five plan-named, TEST-MAP-owning files. No new test file was created, so no
new TEST-MAP.md row is needed.

## Tamper audit (test-integrity gate 4)

**Empty — zero pre-existing assertions were edited or deleted.** The three
`@pytest.mark.xfail` decorator removals in `tests/test_doctor_voice_integrity.py`
are not assertion edits (the docstrings and the assertion bodies are
byte-identical to base; only the strict-xfail wrapper is gone, which
*strengthens* the claim — a decorated test tolerates failure, an undecorated
one does not). No other pre-existing test in the suite needed modification:
see Deviation 2 — the controller's predicted settings-fixture repairs never
materialized, because no pre-existing doctor test asserts an all-green
verdict from a real `doctor()` call; every one filters rows by name.

## Delta accounting (test-integrity gate 5)

- Tests added: **13** (`test_doctor_voice_row.py` +3, `test_cli_doctor.py`
  +5, `test_keepalive_doctor.py` +1, `test_doctor_speech_path.py` +2,
  `test_doctor_restore_health.py` +2).
- Tests modified: **3** (the three unmarked `xfail` pins — decorator removed,
  body untouched).
- Tests deleted: **0**.
- Source lines changed (`src/`, added+removed):
  `checkmeta.py` 1, `doctor.py` 82+11=93, `paths.py` 7 → **101 total**.
  Test-support: `tests/_isolation.py` +8 (not counted as "source").

## Deviations from the plan's literal text

1. **TEST-MAP.md path**: found at the fixwave repo root, not the
   `scratchpad/e3-review/test-audit/` path the dispatch gave — that
   directory does not exist in this checkout. Used the repo-root copy.

2. **"Dozen-ish existing doctor tests go red" — did not happen.** Actual
   count: zero pre-existing tests needed a settings.json fixture or any
   other repair. Traced every doctor test that calls `cli.doctor.doctor()`
   for real (`test_cli_doctor.py`, `test_doctor_fault_log.py`,
   `test_doctor_reachability.py`, `test_doctor_restore_health.py`,
   `test_doctor_speech_path.py`, `test_doctor_supervision.py`,
   `test_keepalive_doctor.py`, `test_cli_focus_follow.py`,
   `test_doctor_no_side_effects.py`) — every one of them filters the
   returned rows down to one named check (`rows["speech path"]`,
   `rows["keepalive"]`, etc.) rather than asserting an all-green verdict or
   exact row-list equality, so an additional red "Claude Code plugin" row
   never touches any of their assertions. The only pre-existing test that
   *did* assert on the overall spoken verdict from a real `doctor()` call is
   `test_bug10_...` itself — the pin being flipped, which is supposed to go
   from xfail to pass. Verified this empirically (ran the full doctor
   cluster, 132 tests, all green) rather than trusting the static analysis
   alone.

3. **Checkmeta test strengthened.** The plan's literal test text
   (`assert checkmeta.spoken_name("Claude Code plugin") == "Claude Code
   plugin"` / `assert not checkmeta.is_warn("Claude Code plugin")`) is
   vacuous: `spoken_name()` falls back to the raw check name and `is_warn()`
   returns `False` for any unlisted check, so both assertions hold with zero
   `checkmeta.py` changes — `test_doctor_voice_row.py`'s own existing test
   (`test_the_voice_row_is_spoken_by_name`) names this exact trap in its own
   comment. Rewrote to the suite's established idiom:
   `assert "Claude Code plugin" in checkmeta._SPOKEN` /
   `assert not checkmeta.is_warn("Claude Code plugin")` — a real pin on the
   `_SPOKEN` entry.

4. **Keepalive stall wording test is plural-only, not singular+plural.**
   `KEEPALIVE_MAX_PLAYER_AGE_S` is 305s, so the row only ever fires when
   `age > 305`, meaning `minutes = int(age // 60) >= 5` always — a singular
   "1 minute" render is structurally unreachable. Wrote one test at 400s
   ("6 minutes") to pin the plural form and the "same" → "oldest" wording;
   no singular test exists because there is no reachable state for it.
   Speech-path and restore-health rows *do* have reachable singulars (both
   counts are unbounded integers), so those two got both n=1 and n=2 tests
   as the plan's model specified.

5. **Skipped the plan's cross-row neural-verdict sharing.** The plan
   suggested `doctor()` compute a `neural_ok` value once and feed both the
   voice row and the "neural voices" row, to avoid two `neural_healthy`
   shell-outs when a Kokoro voice is configured. Implemented `_voice_row`'s
   `_neural_ok()` as a fully lazy, per-call computation instead (only
   triggered when the configured voice is actually Kokoro), and left the
   "neural voices" row's own code in `doctor()` completely unchanged. Reason:
   no test anywhere enforces "at most one shell-out per run" (verified by
   grep); sharing would have required either computing the neural-voices
   row earlier in `doctor()` (a bigger structural change with no test
   requiring it) or risking `_neural_ok()`'s `is_installed() OR
   neural_healthy()` formula leaking into the "neural voices" row's own,
   narrower, separately-pinned condition
   (`test_doctor_neural_row_fails_when_venv_unhealthy` pins
   `neural_healthy=False` → red with `is_installed` unmocked — sharing the
   OR'd formula could have silently flipped that row green on a machine
   where `kokoro.is_installed()` happens to be `True`). The cost is a rare
   double shell-out (only when a Kokoro voice is genuinely configured AND
   neural voices are enabled) rather than a shared-value optimization the
   plan itself called "simplest: `neural_ok = None`" as one valid option.

6. **`CLAUDE_SETTINGS_PATH` routed through `paths.py`, not a bare
   `Path.home()` call in doctor.py (files outside Task C's enumerated
   list).** The plan's literal code for `_claude_plugin_row` computes
   `Path.home() / ".claude" / "settings.json"` directly. Running the full
   suite after implementing it exactly that way failed a pre-existing
   hermeticity guard, `tests/test_no_independent_home_derivation.py`,
   which asserts no `src/sonari/` file outside `paths.py` calls
   `Path.home()`/`expanduser()`/reads `$HOME` directly — its own failure
   message states the preferred fix: "derive it from a paths.py constant …
   conftest.py's isolation fixture then protects it automatically."
   Added `CLAUDE_SETTINGS_PATH = Path.home() / ".claude" / "settings.json"`
   to `src/sonari/paths.py` (comment explains why, mirrors the existing
   `SPEECHD_LAUNCH_AGENT_PATH`/`HOTKEYD_LAUNCH_AGENT_PATH` sibling-of-
   `SONARI_DIR` pattern) and one repoint line in `tests/_isolation.py`
   (mirrors the `launch_agents_dir` pattern exactly — a sibling of
   `sonari_dir`, not inside it, since `.claude` is not Sonari-owned).
   `_claude_plugin_row` now defaults to `paths.CLAUDE_SETTINGS_PATH`
   (read live off the module, same pattern as `paths.SPEAK_FAIL_MEMO_PATH`
   elsewhere in this file). Verified this is the better of the two options
   the guard itself offers (the alternative, allowlisting `doctor.py` with
   a one-line reason, would have kept the diff inside the enumerated file
   list but forgone the "protects it automatically" guarantee the guard's
   own message calls preferred, and `_claude_plugin_row` is read-only —
   exactly the existing allowlist precedents' own justification, so either
   choice was defensible).

   **Neither file is claimed by any other fix-wave task** (checked the
   worktree table: A/B/D/E/F touch `host.py`, `control.py`, `spearcon.py`,
   `bootstrap.py`, `config.py`, `hotkeys.py`, `keymap.py`, `sessions.py` —
   none touch `paths.py` or `tests/_isolation.py`), so there is no
   merge-conflict risk, but this is a real scope-fence exception and needs
   the whole-branch reviewer's eyes.

7. **`test_claude_plugin_row_reads_the_home_settings_by_default` adapted
   to pin the wiring directly.** The plan's literal test reconstructs
   `Path(os.environ["HOME"]) / ".claude" / "settings.json"` independently
   of the production code. Rewrote it to write the fixture at
   `sonari.paths.CLAUDE_SETTINGS_PATH` directly — this also pins that the
   row's default argument is actually wired to the new constant (Deviation
   6), not just to "wherever HOME happens to point." Wrapped in
   `try/finally` to remove the fixture file/dir afterward; empirically this
   turned out not to be a real leak risk (`tests/conftest.py`'s autouse
   `_isolate_sonari_dir` fixture repoints `HOME` fresh per test via
   `monkeypatch`, so each test gets its own throwaway `tmp_path`-derived
   HOME reverted at teardown), but the cleanup is cheap, harmless, and
   guards against a future change to that isolation mechanism.

8. **Mutation gate**: not run, per dispatch — relocated to the controller.

## Suite state

**Full suite: `1832 passed, 1 skipped, 11 xfailed, 0 failed in 52.92s`.**
`find "$SAC" -mindepth 1 | wc -l` → `0` (checked after both the full-suite
run and the red-probe run).

## `changed_strings` (every user-facing sentence touched, old → new)

1. Keepalive stall (fail):
   OLD: `"the same silent player has been holding the audio device for {0}
   minutes - the overlap chain stalled and Bluetooth clipping will come
   back. Run: sonari keepalive off, then sonari keepalive on."`
   NEW: `"the oldest silent player has held the audio device for {0}
   minute{1} - the overlap chain stalled and Bluetooth clipping will come
   back. Run: sonari keepalive off, then sonari keepalive on."` (plural-
   aware; the reachable range is 6+ minutes, so this always renders "6
   minutes", "15 minutes", etc.)

2. Speech-path stuck (fail):
   OLD: `"{0} items are waiting in {1} live sessions and nothing has been
   spoken {2} - the speak loop is stuck, not idle. Restart it: sonari
   install."`
   NEW: `"{0} item{1} {2} waiting in {3} live session{4} and nothing has
   been spoken {5} - the speak loop is stuck, not idle. Restart it: sonari
   install."` (plural-aware on both item/session count and is/are)

3. Restore health (ok, session count):
   OLD: `"{n} session(s), saved {age_h:.1f}h ago"`
   NEW: `"{0} session{1}, saved {2:.1f}h ago"` (plural-aware; "session(s)"
   never rendered correctly for either n=1 or n>1 — it always printed the
   literal "(s)")

4. Reviewed for plural/grammar only, changed nothing: the keepalive
   "degraded" sentence, the voice row's Kokoro/native fail sentences, and
   the speech-path "held (…)" sentence — none interpolates a count that can
   be singular or plural (a single voice/session named by construction, or
   a fixed `GIVEUP_N` > 1), so none had a defect to fix.

5. New sentences introduced by the BUG-7/10/11 fixes (not rewordings, but
   new user-facing text worth his audition):
   - Voice row, Kokoro engine unhealthy (fail): `"the configured neural
     voice, {0}, cannot load - every utterance will fail. Run: sonari
     voices install."`
   - Voice row, native listing unreadable (fail-open, unchanged text, now
     reachable under a provisioned neural venv too): `"voice listing
     unavailable"`
   - Claude Code plugin, enabled (ok): `"enabled ({0})"`
   - Claude Code plugin, disabled/absent (fail): `"the sonari plugin is
     not enabled in Claude Code, so no hook can reach Sonari and every
     session is silent - in Claude Code run /plugin and enable sonari"`
   - Claude Code plugin, no settings file at all (fail): `"no Claude Code
     settings at {0} - in Claude Code run /plugin and enable sonari"`
   - Claude Code plugin, settings file unreadable (fail): `"cannot read
     {0}: {1}"`

## Files touched

- `src/sonari/cli/doctor.py` — `_voice_row` redesign + `_neural_ok`,
  `_claude_plugin_row` (new) + wiring, three reword sites.
- `src/sonari/cli/checkmeta.py` — one `_SPOKEN` entry.
- `src/sonari/paths.py` — one new constant (Deviation 6).
- `tests/_isolation.py` — one repoint line (Deviation 6).
- `tests/test_doctor_voice_integrity.py` — 3 xfail decorators removed.
- `tests/test_doctor_voice_row.py` — 3 tests added.
- `tests/test_cli_doctor.py` — 5 tests added.
- `tests/test_keepalive_doctor.py` — 1 test added.
- `tests/test_doctor_speech_path.py` — 2 tests added.
- `tests/test_doctor_restore_health.py` — 2 tests added.
- This report: `.superpowers/sdd/fix-wave/task-C-report.md`.
