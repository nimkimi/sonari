# Sonari trim wave 1 — the nine ratified cleanups

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:test-driven-development per task, superpowers:subagent-driven-development across tasks. One task = one commit. Batches B1→B4 run SEQUENTIALLY in this one worktree; inside a batch the task order below is binding (B2: row 15 BEFORE row 11).

**Goal:** Execute the nine Direction-5 Group-A items the owner ratified (census rows 2, 6, 7a, 11, 12, 15, 16c, 23, D5-NEW-2(b)) — dead surface out, hand lists derived, one PATH problem = one doctor failure, the seven shape-guarded playback ids pinned behaviourally. Nothing else.

**Base:** `c25ecdf` (= `main`, v0.13.2). Every census cite in `scratchpad/e3-review/direction-5/CENSUS.md` is at `c5717f1`; every line number in THIS plan is re-located at `c25ecdf` and is the one to trust. **Line drift inside the wave:** several files are edited by more than one task (`config.py`, `bootstrap.py`, `sessions.py`, `host.py`, `doctor.py`, `keymap.py`, `_fakeplatform.py`, `test_config.py`, `test_daemon_main.py`, `test_sessions.py`, `test_commands.py`, `test_cli_doctor.py`, `test_daemon_registry.py`, `test_protocol.py`, `TEST-MAP.md`). Cites stay at `c25ecdf`; a later task re-locates each by its quoted content, never by the number alone.

**Where work happens:** ONLY `/Users/Nima.Hakimi/Projects/private/sonari-trim` (branch `trim/wave-1`). `/Users/Nima.Hakimi/Projects/private/sonari` is the owner's LIVE plugin root — never edit, stash, checkout or test there. No `git stash` anywhere (shared stash stack). Never touch `~/.sonari`, `~/.claude`, `~/.codex`; never run a `sonari` verb, `launchctl`, `say`, `afplay`, an install. Never push or merge.

**Architecture (what changes, in one breath):** `hooks/hooks.json` loses a matcher; `config.DEFAULTS` loses two keys (`background_policy`, `spearcon_rate`) whose readers become a bare constructor and a module constant; Windows prose goes; `SET_MINQUEUE` leaves the wire (config key, batching and STATUS readout stay); the MsgType completeness lists collapse into one reflective derivation with an explicit `CODEX_HOOK` exemption; doctor's two PATH rows become one; doctor's keymap row names the entries `load_keymap` drops; `test_answerability.py` gains the behavioural half of its chokepoint guard.

---

## Shared recipe (every task)

**Test run (verified by the harness 2026-10-03 in this worktree):**

```bash
cd /Users/Nima.Hakimi/Projects/private/sonari-trim && H=$(mktemp -d "$TMPDIR/sonari-home.XXXXXX") && HOME="$H" PYTHONDONTWRITEBYTECODE=1 /Users/Nima.Hakimi/Projects/private/sonari/.venv/bin/python -m pytest -q -p no:cacheprovider <paths>
find "$H" -mindepth 1 | wc -l      # must print 0 (HOME residue)
```

Baseline at `c25ecdf`: **2712 passed / 1 skipped / 5 xfailed / 3 failed**, ~90 s. The 3 failures are environmental and NOT ours (Swift toolchain + sandbox): `tests/test_hotkeyd_swift.py::test_swift_source_compiles`, `tests/test_raise_swift.py::test_swift_source_compiles`, `tests/test_raise_swift.py::test_usage_exit_code`. Any OTHER failure is a regression. conftest refuses to run under the real HOME — intended.

**Red-probe (after the task's tests are written AND the source is changed, BEFORE `git commit`):**

```bash
cd /Users/Nima.Hakimi/Projects/private/sonari-trim && H=$(mktemp -d "$TMPDIR/sonari-home.XXXXXX") && RED_PROBE_CMD="env HOME=$H PYTHONDONTWRITEBYTECODE=1 /Users/Nima.Hakimi/Projects/private/sonari/.venv/bin/python -m pytest -x -q -p no:cacheprovider" ~/.claude/scripts/red-probe.sh HEAD
```

**Base = `HEAD`, the task's parent commit — never `c25ecdf` after Task 1** (review round 2). `red-probe.sh` takes `git diff --name-only <base>` against the WORKING TREE, so run uncommitted with `HEAD` it probes exactly this task's test files against the previous task's source. With `c25ecdf` it would re-run every earlier task's files too, and a file already red from an earlier task masks a hollow later addition in the same file (`test_config.py` T2→T3, `test_sessions.py` T2→T4, `test_commands.py` T4→T5, `test_daemon_registry.py`/`test_protocol.py` T5→T6, `test_cli_doctor.py` T7→T8, `test_keymap.py` T4→T8). The probe is per FILE with `-x`: a file is "genuine" if any test in it fails on base.

`red-probe.sh` never stashes: it adds a detached temp worktree of the base (metadata in the shared `.git/worktrees`, removed on exit) and runs each changed test file there. Its default runner is `python3 -m pytest -x` under the real HOME, which conftest refuses — hence the `RED_PROBE_CMD` above is mandatory.

**Edit-only files** (a pin deleted, a parameter dropped, prose reworded — no new assertion) will show "passes on base" and make the script exit 1. That is expected: the report names each such file as edit-only, no new assertion. NEVER add a `red-probe: characterization` marker to quiet one — the marker is file-wide (`grep -F` on the whole file) and would blanket every future test in it. The marker goes ONLY where a file's new tests are deliberately green on base and nothing else in that change is red: Task 9's `tests/test_answerability.py`. Characterization pins that share a file with a red pin are named in the report in prose, no marker: Task 6's `test_every_routed_type_has_a_handler` / `test_every_registered_handler_is_a_msgtype` (the file is red on base via its structural pins) and Task 5's `test_minqueue_config_is_clamped_to_the_limits`.

**Mutation gate:** `~/.claude/scripts/mutation-gate.sh c25ecdf` needs `mutmut` → `openpty`, which the seatbelt denies. Every task reports **"mutation gate: not run (sandbox) — relocated to the controller"**. Never report it as passed. Never set `dangerouslyDisableSandbox`.

**Docs:** README's generated blocks regenerate with `/Users/Nima.Hakimi/Projects/private/sonari/.venv/bin/python scripts/gen_docs.py` run from the worktree (verify with `--check`). The venv carries an editable install pointing at ANOTHER checkout (`__editable__.sonari-0.5.0.pth` → `claude-tts/src`); `scripts/gen_docs.py:15-18` inserts its own `<repo>/src` at `sys.path[0]`, so run from the worktree it reads the worktree's parser — confirm with `python -c` that `sonari.__file__` resolves under `sonari-trim/src` if in doubt. `tests/test_docs_sync.py` (in-process, under conftest's path shadowing) is the authoritative check. Hand prose that becomes false is fixed by hand.

**Commits:** one per task, short imperative conventional message, NO AI attribution of any kind (no Co-Authored-By, no "Generated with", no session link). Commit from the worktree: `git -C /Users/Nima.Hakimi/Projects/private/sonari-trim add -A && git -C /Users/Nima.Hakimi/Projects/private/sonari-trim commit -m "..."`.

**Test conventions:** read `TESTING-CHARTER.md` + `TEST-MAP.md` first; extend-or-new is stated per task below; never a local `FakeSpeaker` (use `tests/daemon_helpers.py`'s `make_daemon()`); conftest's five autouse fixtures untouched; static hook payloads only in `tests/fixtures/*.json`. Every task report carries delta accounting (tests added/modified/deleted) and, where a pre-existing assertion is weakened or removed, a tamper-audit line naming the surviving assertion that subsumes it.

**Expected suite after B4:** ≈2739 passed (±3; per-task deltas +1 / +1 / 0 / +1 / −2 / +4 / −1 / +2 / +21 = +27 on 2712) / 1 skipped / 5 xfailed / the same 3 environmental failures; residue 0; `gen_docs.py --check` clean.

---

## Batch B1 — config and prose (rows 2, 6, 16c, 7a)

### Task 1 — Row 2: drop the dead `idle_prompt` Notification registration

**Current (c25ecdf):**
- `hooks/hooks.json:47-68` — `Notification` has two matchers: `permission_prompt` (:48-57) and `idle_prompt` (:58-67). Both spawn `bin/sonari-hook Notification`.
- `src/sonari/hooks_entry.py:74-86` — returns `[]` for any `notification_type`/`matcher` other than `permission_prompt`. So the `idle_prompt` registration is one Python spawn per idle that produces nothing.
- Regression pins that STAY: `tests/test_hooks_entry.py:207-209` (`test_notification_idle_prompt`), `:221-223` (`test_notification_idle_prompt_from_fixture`), `tests/fixtures/Notification-idle_prompt.json`.
- `tests/test_hooks_json.py` — 2 tests today (`test_hooks_json_registers_permission_request`, `test_codex_manifest_overrides_default_and_registers_once`). TEST-MAP:199 says 1 — stale count.
- `tests/fixtures/CAPTURE_INSTRUCTIONS.md:49-50` — the idle_prompt capture step; `:69` and `:92` name the fixture file (stay: the fixture stays).

**Failing test first** (extend `tests/test_hooks_json.py`): `test_notification_registers_only_permission_prompt` — load `hooks/hooks.json`, assert `[e["matcher"] for e in cfg["hooks"]["Notification"]] == ["permission_prompt"]` and that its single command is `sonari-hook Notification`. Red at base: the list is `["permission_prompt", "idle_prompt"]`.

**Minimal change:**
1. Delete `hooks/hooks.json:58-67` (the `idle_prompt` entry) and the trailing comma on :57.
2. `tests/fixtures/CAPTURE_INSTRUCTIONS.md:49-50`: keep the step, add one line: "(No longer registered in `hooks/hooks.json` since trim wave 1 — `hooks_entry` answers it with silence; the fixture stays as that regression pin.)"

**Files:** `hooks/hooks.json`, `tests/test_hooks_json.py`, `tests/fixtures/CAPTURE_INSTRUCTIONS.md`, `TEST-MAP.md` (row 199: count 1→3).

**Expected net:** −10 json / +8 test / +2 doc ≈ 0.

**TEST-MAP decision:** EXTEND `tests/test_hooks_json.py` (TEST-MAP:199 — "validates hooks/hooks.json shape directly" — is the owner of this exact invariant). No new file.

**Verify:** recipe on `tests/test_hooks_json.py tests/test_hooks_entry.py tests/test_fixtures.py tests/test_sonari_hook_bin.py`; red-probe; `grep -rn idle_prompt hooks src` → 0 hits.

**Commit:** `chore(hooks): drop the dead idle_prompt registration`

---

### Task 2 — Row 6: remove `background_policy`

**Current (c25ecdf):**
- `src/sonari/config.py:13` — `"background_policy": "earcon_only",`
- `src/sonari/sessions.py:66-67` — `def __init__(self, background_policy: str = "earcon_only")` / `self.background_policy = background_policy` (assign-only; `grep '\.background_policy' src/` finds no reader of the value except the pass-through below).
- `src/sonari/daemon/bootstrap.py:137` — `SessionManager(background_policy=cfg.get("background_policy", "earcon_only"))`
- **NEW since c5717f1:** `src/sonari/daemon/host.py:1963` — `new_sessions = SessionManager(background_policy=self.sessions.background_policy)` (restore Phase 1, added by the 2026-09-07 session-source-identity work). The census's "assign-only, 1 hit" is stale; see Deviations D1.
- Test pins: `tests/test_config.py:10` (key in the expected set), `tests/test_daemon_main.py:29,51` (fake cfg values), `tests/test_blackbox_net.py:83,87` (`make_net(background_policy=...)` PARAMETER + pass-through), `tests/test_e2e_pipeline.py:115` (`SessionManager(background_policy="earcon_only")`), `tests/test_persistence.py:617,620` (NEW: `injected.background_policy = "keep-config"` / `assert injected.background_policy == "keep-config"`).
- `docs/superpowers/phase1-review-followups.md:14` — the open checkbox.

**Failing test first:**
- `tests/test_config.py:5-23` — remove `"background_policy"` from the expected key set. This IS the red pin for the key (set equality fails at base).
- `tests/test_sessions.py` (extend): `test_session_manager_carries_no_background_policy` — `assert not hasattr(SessionManager(), "background_policy")`. Red at base.

**Minimal change:**
1. `config.py:13` delete.
2. `sessions.py:66-67` → `def __init__(self) -> None:` and drop the assign.
3. `bootstrap.py:137` → `sessions = SessionManager()`.
4. `host.py:1963` → `new_sessions = SessionManager()`.
5. Tests: `test_daemon_main.py:29,51` drop the key from the fake cfgs; `test_blackbox_net.py:83,87` drop the parameter and pass nothing; `test_e2e_pipeline.py:115` → `SessionManager()`; `test_persistence.py:617,620` delete both lines.
6. `docs/superpowers/phase1-review-followups.md:14` → `[x]` + "(removed, trim wave 1)".

**Tamper audit (required in the report):** `test_persistence.py::test_source_v2_round_trip_adopts_into_injected_manager_without_terminal_claim` loses its two `background_policy` lines; its purpose — the restore adopts INTO the injected manager — survives on `assert dst.sessions is injected` (:619) and the foreground/mru/source assertions that follow.

**Files:** `src/sonari/config.py`, `src/sonari/sessions.py`, `src/sonari/daemon/bootstrap.py`, `src/sonari/daemon/host.py`, `tests/test_config.py`, `tests/test_sessions.py`, `tests/test_daemon_main.py`, `tests/test_blackbox_net.py`, `tests/test_e2e_pipeline.py`, `tests/test_persistence.py`, `docs/superpowers/phase1-review-followups.md`.

**Expected net:** −5 src / −7 test ≈ −12.

**TEST-MAP decision:** EXTEND `tests/test_sessions.py` (TEST-MAP:169, unit owner of `sessions.py`); value pins deleted in place. No new file.

**Verify:** recipe on `tests/test_config.py tests/test_sessions.py tests/test_daemon_main.py tests/test_blackbox_net.py tests/test_e2e_pipeline.py tests/test_persistence.py`; red-probe; `grep -rn background_policy src` → 0 hits; `grep -rn background_policy tests` → only the new absence pin in `tests/test_sessions.py` (its name and its `hasattr` string). The orphan `"background_policy"` in the owner's live `config.json` is inert (`_deep_merge` has no allowlist, `config.py:60-75`).

**Commit:** `chore(config): remove the dead background_policy key`

---

### Task 3 — Row 16c: `spearcon_rate` becomes a module constant

**Current (c25ecdf):**
- `src/sonari/config.py:20` — `"spearcon_rate": 525,` (and the :18-19 retirement comment for `spearcon_voice` above it).
- Sole reader: `src/sonari/daemon/bootstrap.py:143` — `rate=cfg.get("spearcon_rate", 525),`. Zero hits in `commands/`, `cli/`, `protocol.py`.
- Pins: `tests/test_config.py:15` (key set), `:26-30` (`test_spearcon_defaults` asserts `DEFAULTS["spearcon_rate"] == 525`), `tests/test_daemon_main.py:44-70` (`test_main_builds_the_spearcon_cache_with_the_main_voice` feeds `"spearcon_rate": 525` and asserts `recorded["rate"] == 525` — cannot go red as written).

**Failing test first:**
- `tests/test_daemon_main.py:52` — change the fake cfg to `"spearcon_rate": 999` and keep `assert recorded["rate"] == 525`. Red at base (bootstrap reads 999 from the cfg). This is the pin that proves the constant wins over a persisted key.
- `tests/test_config.py:26-30` — `test_spearcon_defaults` becomes: `assert "spearcon_voice" not in DEFAULTS` and `assert "spearcon_rate" not in DEFAULTS`. Remove the key from the set at :15 (:14 after Task 2 removed `background_policy` at :10). Red at base. (`test_config.py` is a U-tier file — it does NOT import `sonari.daemon`.)
- `tests/test_daemon_main.py` (daemon tier, already imports bootstrap): next to the 999-vs-525 pin, `assert daemon_mod.bootstrap.SPEARCON_RATE == 525` — the constant's value lives with its reader's test.

**Minimal change:**
1. `bootstrap.py`: module constant `SPEARCON_RATE = 525` with a one-line comment ("wpm for the time-compressed folder call-signs; was config `spearcon_rate` — single reader, never moved, retired trim wave 1"); `:143` → `rate=SPEARCON_RATE,`.
2. `config.py:20` delete; fold "and `spearcon_rate` (trim wave 1)" into the :18-19 retirement comment.

**Files:** `src/sonari/config.py`, `src/sonari/daemon/bootstrap.py`, `tests/test_config.py`, `tests/test_daemon_main.py`.

**Expected net:** −1 config / +2 bootstrap / ±3 tests ≈ 0.

**TEST-MAP decision:** EXTEND in place (`test_config.py` TEST-MAP:248, `test_daemon_main.py` TEST-MAP:209). No new file.

**Verify:** recipe on `tests/test_config.py tests/test_daemon_main.py tests/test_spearcon.py`; red-probe; `grep -rn spearcon_rate src tests` → exactly the intended residue: the two retirement comments (`config.py`, `bootstrap.py`), the `"spearcon_rate": 999` persisted-key pin in `tests/test_daemon_main.py`, and the `not in DEFAULTS` assertion in `tests/test_config.py` — no code reader. The orphan key in the live `config.json` is inert.

**Commit:** `chore(spearcon): make the call-sign rate a constant`

---

### Task 4 — Row 7a: delete the stale Windows prose

**Current (c25ecdf):** `grep -rniE 'windows|win32' src/` = 17 hits / 8 files — all comments/docstrings, none semantic:

| file:line | what it says | edit |
|---|---|---|
| `src/sonari/platform/macos/tts.py:9` | "mirrors the Windows backend post-#42 … no Windows change" | drop the sentence |
| `tts.py:11-15` | NOTE block about duplicating `windows/tts.py` (deleted by `3582f7e`, PR #62) | delete the block (−5) |
| `tts.py:54-56` | "Unlike the Windows handle there is no completion timer…" | "wait() blocks on the afplay child directly." |
| `tts.py:112-113` | "(parity with the Windows _play_wav_bytes / the #26 sweep)" | "(the #26 sweep)" |
| `src/sonari/keymap.py:301` | "(macOS: Ctrl+Cmd; Windows: Ctrl+Shift+Alt)" | "(macOS: Ctrl+Cmd)" |
| `keymap.py:327` | "on Windows the base chord already spends Shift…" | drop the clause |
| `src/sonari/kokoro.py:6` | "winsound on Windows" | "afplay on macOS" |
| `src/sonari/cli/doctor.py:243,245` | "Windows: schtasks/…", "Windows: collisions + UIPI/elevation" | drop the Windows halves |
| `src/sonari/daemon/host.py:1120-1122` | "On Windows this spawns an in-process RegisterHotKey thread; on macOS it is a no-op" | "A no-op on macOS (hotkeyd is a separate process)." |
| `host.py:1148-1149` | "Windows does a (thread-joined) stop+start; macOS rewrites…" | keep the macOS half |
| `src/sonari/cli/install.py:72` | "Windows: Task Scheduler + settings.json hooks + sonari.cmd" | drop |
| `install.py:117` | "Windows: deferred to M3, announced in post_install_notes" | drop |
| `src/sonari/daemon/features/hotkeys.py:14` | "joins the Windows hotkey pump thread, which itself needs self._lock" | reword: "may join a hotkey listener thread that itself needs self._lock" (the reason for running off-lock stays) |
| `src/sonari/sessions.py:47` | "(a Windows cwd is named correctly even on a macOS runner)" | "(a backslash-separated cwd is named correctly on any host)" — LIVE behaviour, reworded not removed (Deviations D2) |
| `src/sonari/daemon/bootstrap.py:30` | "segfault in WinRT, ctypes, or winsound" (no "windows" token — outside the census grep; review addition, D2(e)) | "segfault in a C extension, e.g. ctypes" |
| `src/sonari/kokoro.py:100` | "Mirrors the WinRT backend's _require_winrt() (#7)." (same class, review addition, D2(e)) | drop the sentence |

Tests — `grep -rniE 'windows|win32' tests/` = 14 hits / 11 files (review-corrected; the author's 15/13 over-counted); the prose half is 11 edits / 9 files (10 below the line + `tests/test_daemon_loop.py:29`):

| file:line | edit |
|---|---|
| `tests/test_no_os_branch_in_core.py:6-8` | "M3 adds the Windows keytables + a resolver-injection…" → "keymap.py is a documented macOS-coupled module." |
| `tests/test_commands.py:6-7` and `:26-28` | "NTFS-safe … work on Windows too" / "Windows-safe rename" → "colon-free names (a colon is illegal on some filesystems)" — the rule stays |
| `tests/test_daemon_loop.py:227-228` | "Windows may abort (WinError 10053)…" → "a peer may see abort rather than reset; both mean rejected" |
| `tests/test_daemon_loop.py:29` | "(e.g. the WinRT synth chokes on a chunk)" → "(e.g. the synth chokes on a chunk)" — review addition, D2(e) |
| `tests/test_cli_install.py:186` | "the Windows test box" → "any box without launchd" |
| `tests/test_daemon_hotkeys.py:95-96` | drop the "(Windows: thread-joined stop+start; …)" parenthetical, keep the macOS half |
| `tests/test_macos_tts_kokoro.py:153-154` | "(e.g. via config-sync from Windows)" → "(e.g. a copied config.json)" |
| `tests/test_keymap.py:111` | "'ctrl' is valid on both macOS and Windows keytables" → "'ctrl' is a valid macOS modifier" |
| `tests/test_sessions.py:156` | rename `..._windows_path` → `..._backslash_path`; body unchanged |
| `tests/_fakeplatform.py:7` | "test_macos_supervisor / test_win_supervisor / test_macos_hotkeys" → drop the nonexistent `test_win_supervisor` (outside the census grep; Deviations D2) |

NOT touched (Deviations D2): `tests/test_codex_summarizer.py:280-290` (semantic — `codex_summarizer.py:196` branches on `os.name == "nt"`; Codex is out of scope), `tests/test_speaker_cancel_2b.py:12` ("timing windows") and `tests/test_concurrency_guards.py:285` ("windows recur") — the English word.

**Failing test first** (extend `tests/test_no_os_branch_in_core.py`, the banned-pattern scanner, TEST-MAP:268): `test_no_stale_windows_prose_in_src` — walk `src/sonari/**/*.py`, assert no line matches the CASE-SENSITIVE pattern `Windows|win32|WinRT|winsound|windows/` (widened at review round 1 to cover the `WinRT`/`winsound` prose; made case-sensitive at round 2 so the English word "windows" — terminal windows, timing windows; `src/` has 29 `window…` lines today in a terminal-focus app — can never trip it). Red at base: exactly the same 20 lines as the case-insensitive form (the 17 `windows|win32` hits + `tts.py:56`, `bootstrap.py:30`, `kokoro.py:100`; `windows/` catches `tts.py:12`'s lowercase `windows/tts.py` path) — verified at review with `grep -rnE`. `os.name` checks (`codex_summarizer.py:196`, `subprocess_runner.py:28`, `kokoro_provision.py:32`) are semantic and do not match. This guard is the point: the census records this prose was deleted once (`79a2a53`) and regrew.

**Minimal change:** the two tables above. Nothing semantic; `codex_summarizer.py:196` (`os.name == "nt"`) is untouched and does not match the guard.

**Files:** 9 src files (the 8 above + `daemon/bootstrap.py`), 9 test files, `TEST-MAP.md` (row 268: +1 test).

**Expected net:** ≈ −12 src / −2 test prose / +12 guard ≈ 0.

**TEST-MAP decision:** EXTEND `tests/test_no_os_branch_in_core.py` (structural-guard cluster, TEST-MAP:268). No new file.

**Verify:** recipe on `tests/test_no_os_branch_in_core.py tests/test_commands.py tests/test_sessions.py tests/test_keymap.py tests/test_daemon_hotkeys.py tests/test_macos_tts_kokoro.py tests/test_cli_install.py tests/test_daemon_loop.py`; red-probe; `grep -rnE 'Windows|win32|WinRT|winsound|windows/' src/` → 0 (and `grep -rniE 'windows|win32|winrt|winsound' src/` → 0 today); `grep -rniE 'windows|win32|winrt|winsound' tests/` → exactly the 5 untouched lines (test_codex_summarizer ×3, test_speaker_cancel_2b, test_concurrency_guards) PLUS the new guard's own pattern/docstring lines in `tests/test_no_os_branch_in_core.py`.

**Commit:** `chore: drop stale Windows references from comments and test prose`

---

## Batch B2 — the wire (rows 15 then 11)

### Task 5 — Row 15: `minqueue` becomes config-only

**Current (c25ecdf) — the surface that goes:**
- Verb: `src/sonari/cli/__init__.py:89-92` (`sub.add_parser("minqueue", …)`); handler `src/sonari/cli/control.py:68-72` (`_cmd_minqueue`).
- Wire: `src/sonari/protocol.py:31` (`SET_MINQUEUE = "set_minqueue"`); hand-list entry `src/sonari/daemon/__init__.py:32`; daemon handler `src/sonari/daemon/features/control.py:281-289` (`on_set_minqueue`); the now-unused `MINQUEUE_MIN, MINQUEUE_MAX` in `control.py:8`'s import (keep `RATE_MIN, RATE_MAX`; `_clamp_int` stays — `SET_RATE` uses it).
- Slash command: `commands/minqueue.md` (18 lines). README `:272` is the generated row.
- **Stays:** config key `config.py:16`; `src/sonari/daemon/limits.py:9-10` (`MINQUEUE_MIN/MAX` — still read by `host.py:22,691-693`); batching `host.py:691-710` (`_minqueue`, `_buffer_prose`, `_flush_prose_buffer`); STATUS readout `daemon/features/control.py:350`; `session_stream.py:17`, `playback.py:164`, `prose.py:97` comments.
- Tests that go: `tests/test_cli_control.py:62-76` (2 tests), `tests/test_daemon_settings.py:66-89` (3 tests). Hand entries to edit: `tests/test_protocol.py:75` and `:126` (both spec dicts — the spec side, hand-edited on purpose), `tests/test_daemon_registry.py:116` (ALL_TYPES — row 11 derives it next), `tests/test_daemon_package.py:106` (control-module placement list).
- Tests that STAY untouched: `tests/test_daemon_minqueue.py` (batching), STATUS readouts in `test_daemon_settings.py:97-111`, `test_daemon_control.py:242`, `test_blackbox_net.py:230-265,396-402`, `test_cli_control.py:246,271`, `test_daemon_dispatch.py:72`, `test_daemon_streams.py:173-178`, `test_frontier.py:227-241`, `test_sp3_sound.py:39,65`, `test_sp2_keepgoing.py:64`.
- Coupling: `tests/test_docs_sync.py::test_every_slash_command_has_a_cli_verb` ties `commands/minqueue.md` to the argparse verb → both go in this one commit, README regenerated in the same commit.
- Codex: `hooks/codex.json`, `.codex-plugin/`, `daemon/codex.py`, `host._handle_message_guarded` — NOT touched. `commands/*.md` is not a dispatch path.

**Failing tests first:**
- `tests/test_protocol.py:75,126` — remove `SET_MINQUEUE` from both spec dicts. `test_msgtype_defines_no_extra_string_constants` goes red at base (extra constant). This is the "would need editing on any cut" guard TEST-MAP:215 names, edited deliberately.
- `tests/test_cli_control.py` (extend, replacing :62-76): `test_minqueue_is_no_longer_a_cli_verb` — `cli.main(["minqueue", "3"])` raises `SystemExit`, `client.send` never called. Red at base.
- `tests/test_daemon_settings.py` (extend, replacing :66-89): `test_set_minqueue_is_not_a_wire_type` — `"set_minqueue" not in reg.HANDLERS` after `import sonari.daemon`, and `daemon.handle_message(_msg("set_minqueue", minqueue=3))` — built with the file's own `_msg()` helper (`test_daemon_settings.py:7`, the deleted tests' exact shape, so `_normalize_source` accepts it and the assertion cannot pass for the wrong reason) — leaves `config["minqueue"]` unchanged and does not call `save_config` (dispatch falls to `_ignore`). Red at base.
- `tests/test_commands.py:12` — add `"minqueue"` to `DROPPED` so `test_no_colon_named_or_dropped_command_files` asserts `commands/minqueue.md` is absent. Red at base. The header comment (`:6-9`, already reworded by Task 4) says stop/skip "alone ship no command file" — amend it in the same edit: minqueue ships none either, being config-only since trim wave 1.
- `tests/test_daemon_minqueue.py` (extend, review round 2): `test_minqueue_config_is_clamped_to_the_limits` — `daemon.config["minqueue"] = 999` → `daemon._minqueue() == MINQUEUE_MAX`; `= 0` → `== MINQUEUE_MIN` (import both from `sonari.daemon.limits`). Characterization (green at base — `host.py:691-695` already clamps), reported in prose, no marker. Why: the deleted `test_set_minqueue_clamps_out_of_range` is today the ONLY pin on the `MINQUEUE_MIN/MAX` bounds; once the key is config-only, `_minqueue()`'s clamp is the sole guard against a hand-edited `config.json`, and nothing else pins it (`test_daemon_minqueue.py:21-27` pins only the non-numeric fallback).

**Minimal change:** delete the verb block, `_cmd_minqueue`, the MsgType line, the `daemon/__init__.py:32` entry, the handler, `commands/minqueue.md`; trim the `control.py:8` import; delete the 5 old tests; edit `test_daemon_registry.py:116`, `test_daemon_package.py:106`; `scripts/gen_docs.py` → README regenerates (row 272 disappears); `TEST-MAP.md:210` ("rate, minqueue, stop, skip" → "rate, stop, skip; minqueue batching (config-only)" — `test_daemon_minqueue.py` stays in that row, so the word stays with its true meaning; the row's count drops by 1: −3 settings tests, +1 negative pin, +1 minqueue clamp pin; TEST-MAP:241 `test_cli_control.py` drops by 1).

**Tamper audit:** the 5 deleted tests tested a verb/handler that no longer exists. Their config-clamping half survives in two places, both named in the report: the `MINQUEUE_MIN/MAX` bounds in the NEW `tests/test_daemon_minqueue.py::test_minqueue_config_is_clamped_to_the_limits` (against `_minqueue()`, the clamp that now guards the config-only key), and the non-numeric fallback in the existing `tests/test_daemon_minqueue.py:21-27`. (Review round 2: the author's line claimed `:21-27` covered the bounds; it covers only the fallback.)

**Files:** `src/sonari/cli/__init__.py`, `src/sonari/cli/control.py`, `src/sonari/protocol.py`, `src/sonari/daemon/__init__.py`, `src/sonari/daemon/features/control.py`, `commands/minqueue.md` (deleted), `README.md` (generated), `tests/test_protocol.py`, `tests/test_cli_control.py`, `tests/test_daemon_settings.py`, `tests/test_commands.py`, `tests/test_daemon_registry.py`, `tests/test_daemon_package.py`, `tests/test_daemon_minqueue.py`, `TEST-MAP.md`.

**Expected net:** ≈ −23 src / −18 commands / −1 README / −19 tests ≈ −61. Test count −2.

**TEST-MAP decision:** EXTEND in place (`test_cli_control.py` TEST-MAP:241, `test_daemon_settings.py` + `test_daemon_minqueue.py` :210, `test_protocol.py` :215, `test_commands.py` :242). No new file.

**Verify:** recipe on `tests/test_protocol.py tests/test_cli_control.py tests/test_daemon_settings.py tests/test_commands.py tests/test_docs_sync.py tests/test_daemon_registry.py tests/test_daemon_package.py tests/test_daemon_minqueue.py tests/test_daemon_dispatch.py tests/test_blackbox_net.py tests/test_codex_coordinator.py tests/test_sonari_hook_bin.py`; `scripts/gen_docs.py --check`; red-probe; `grep -rn "SET_MINQUEUE\|_cmd_minqueue\|on_set_minqueue" src tests commands` → 0; `git diff c25ecdf --stat -- hooks/codex.json .codex-plugin src/sonari/daemon/codex.py` → empty.

**Commit:** `chore(minqueue): retire the CLI verb and wire type; config key stays`

---

### Task 6 — Row 11: one reflective MsgType derivation, with an explicit `CODEX_HOOK` exemption

**Current (c25ecdf) — three lists, three staleness directions:**
- `src/sonari/protocol.py:9-53` — `MsgType` has 44 string constants (43 at c5717f1 + `CODEX_HOOK` at :10; 43 again after Task 5 removes `SET_MINQUEUE`).
- `src/sonari/daemon/__init__.py:11-53` — `assert_complete([...])`, 41 hand entries (40 after Task 5); missing `ANNOUNCE` (handler `daemon/features/control.py:541`), `SET_KEEPALIVE` (handler `control.py:293`), `CODEX_HOOK` (handler `daemon/codex.py:76-79`).
- `tests/test_daemon_registry.py:108-128` — `ALL_TYPES`, 41 entries (40 after Task 5); missing `ANNOUNCE`, `WITNESS_PING`, `CODEX_HOOK`. Used by `test_all_msgtypes_registered` (:131) and `test_negative_assert_complete_names_missing_type` (:155-166).
- `tests/test_protocol.py:98-150` — the 44-entry spec dict: the spec side of the "no extras" test; STAYS hand-written. Its membership predicate (`not k.startswith("_") and isinstance(v, str)`, :99-103) is the predicate the derivation reuses.
- **CAUTION (binding; review-corrected):** the socket path routes `MsgType.CODEX_HOOK` OUTSIDE the registry — `src/sonari/daemon/host.py:1849-1857` (`_handle_message_guarded`, the branch at :1855-1857) sends it straight to `self.codex.submit_hook(msg)`. `handle_message` itself still dispatches it to the registry (`host.py:1018-1019`) as a sentinel round-trip (`codex.py:76-80` returns `{"__codex_work__": msg}`, consumed at `host.py:1870-1871`); no in-tree caller sends it that way today. **Crucially, `codex.py` is imported LAZILY — only when `SpeechDaemon.__init__` builds the coordinator (`host.py:310`) — so at `import sonari.daemon` time `codex_hook` has NO registered handler** (verified at review in a fresh interpreter: `set(all MsgType values) - set(HANDLERS) == {'codex_hook'}`). Therefore `assert_complete(sorted(all_msg_types()))` WITHOUT the exemption raises at package import and the daemon would not start: `UNROUTED` is load-bearing TODAY, not a courtesy to the next wave. The derivation must NOT require a handler for it. The red pins below are structural, by design.
- **Order-dependence (binding):** whether `codex_hook` is in `reg.HANDLERS` during the suite depends on whether an earlier test constructed a `SpeechDaemon`. No test may assert CODEX_HOOK's presence or absence in `HANDLERS`. Both registry tests below stay order-independent because `ROUTED_TYPES` excludes it and `all_msg_types()` includes it.

**Failing tests first:**
- `tests/test_daemon_registry.py` (extend; replace the hand list):
  - `test_completeness_is_derived_not_hand_listed` — AST-scan `src/sonari/daemon/__init__.py`: no `Call` whose func is `assert_complete` carries a `List`/`Tuple` literal argument. Red at base (the 40-entry literal). This is the pin that the hand list is gone and cannot regrow.
  - `test_unrouted_exemption_is_exactly_codex_hook` — `from sonari.daemon import UNROUTED; assert UNROUTED == frozenset({MsgType.CODEX_HOOK})`. Red at base (ImportError). Pins the exemption list.
  - `test_every_routed_type_has_a_handler` — `missing = [t for t in sorted(ROUTED_TYPES) if t not in reg.HANDLERS]; assert missing == []` — replaces `test_all_msgtypes_registered`; green at base-with-derivation (characterization of the fact that all 42 routed types have handlers), so it is NOT the red pin and the report says so.
  - `test_every_registered_handler_is_a_msgtype` (review addition — the census row 11 sizing names "+1 test that the derived set ⊇ every handler key", which the author's plan omitted): after `import sonari.daemon`, `assert set(reg.HANDLERS) <= protocol.all_msg_types()` — no orphan `@handler` for a retired wire type (this is the pin that would have caught a leftover `on_set_minqueue`). Characterization (green at base; the siblings that register `type_a`/`type_x` save and restore `HANDLERS`).
  - `ALL_TYPES = sorted(ROUTED_TYPES)` keeps `test_negative_assert_complete_names_missing_type` working unchanged.
- `tests/test_protocol.py` (extend): hoist the :105-150 spec dict to a module-level `SPEC` (still hand-written) used by the existing test, and add `test_all_msg_types_is_exactly_the_spec` — `assert protocol.all_msg_types() == frozenset(SPEC.values())`. Red at base (`all_msg_types` missing). Ties the derivation to the spec side.

**Minimal change:**
1. `protocol.py`: `def all_msg_types() -> frozenset:` — `frozenset(v for k, v in vars(MsgType).items() if not k.startswith("_") and isinstance(v, str))` with a docstring: "the ONE reflective enumeration of MsgType — daemon completeness and tests derive from this; `tests/test_protocol.py`'s hand-written SPEC is the other side".
2. `daemon/__init__.py:8-53` →
   ```python
   # Every registry-dispatched MsgType must have a registered handler — a dropped
   # @handler becomes an import-time error, not a silent runtime no-op.
   # UNROUTED: types the completeness check must NOT demand a handler for.
   # CODEX_HOOK: the socket path (host._handle_message_guarded) hands it straight
   # to the Codex coordinator, and daemon/codex.py — which holds its @handler —
   # is imported lazily when SpeechDaemon builds that coordinator, so at package
   # import it has no handler and demanding one would stop the daemon starting.
   # Pinned by
   # tests/test_daemon_registry.py::test_unrouted_exemption_is_exactly_codex_hook.
   UNROUTED = frozenset({MsgType.CODEX_HOOK})
   ROUTED_TYPES = all_msg_types() - UNROUTED
   assert_complete(sorted(ROUTED_TYPES))
   ```
   with `daemon/__init__.py:6` widened to `from sonari.protocol import MsgType, all_msg_types` (review round 2: the snippet uses it; without the import the package fails at import). `__all__` unchanged (the two names are importable without being re-exported).
3. `test_daemon_registry.py:98-128` → the derivation + the four tests above; delete `test_all_msgtypes_registered`.

**Tamper audit:** `test_all_msgtypes_registered` is replaced one-for-one by `test_every_routed_type_has_a_handler` over a STRICTLY LARGER set (adds `ANNOUNCE`, `WITNESS_PING`); nothing weakens.

**Files:** `src/sonari/protocol.py`, `src/sonari/daemon/__init__.py`, `tests/test_daemon_registry.py`, `tests/test_protocol.py`, `TEST-MAP.md` (row 215: note the derivation; row 209: registry test count).

**Expected net:** −33 src / +16 tests ≈ −17. Test count +4 (+2 structural registry pins, +1 handlers ⊆ MsgType, +1 protocol; `test_all_msgtypes_registered` replaced one-for-one).

**TEST-MAP decision:** EXTEND `tests/test_daemon_registry.py` (TEST-MAP:209) and `tests/test_protocol.py` (:215). No new file.

**Verify:** recipe on `tests/test_daemon_registry.py tests/test_protocol.py tests/test_daemon_package.py tests/test_codex_coordinator.py tests/test_daemon_dispatch.py`; red-probe; `python -c "import sonari.daemon"` under the recipe's env (import-time assert must pass); BEFORE committing, `git diff HEAD -- src/sonari/daemon/codex.py src/sonari/daemon/host.py` → empty (review fix: the author's `git diff c25ecdf` form can never be empty here — Tasks 2 and 4 already edited `host.py`).

**Commit:** `refactor(daemon): derive MsgType completeness from the protocol`

---

## Batch B3 — doctor (row 12, D5-NEW-2(b))

### Task 7 — Row 12: one row for the launcher + PATH

**Current (c25ecdf):**
- `src/sonari/platform/macos/supervisor.py:422-433` — inside `doctor_rows()`: the inline "sonari launcher" row (`_launcher_path()` exists AND `_local_bin_on_path()`; detail carries the `export PATH=…` fix).
- `supervisor.py:304-318` — `reachability_row()`: the SAME two predicates, named "reachability", detail names `_local_bin_dir()`.
- `src/sonari/cli/doctor.py:465-468` — appends `reachability_row()` under its own try/except. So one PATH problem speaks as two failures ("1 check failed" becomes "2 checks failed: sonari launcher, reachability").
- `src/sonari/cli/checkmeta.py:22` — `"reachability": "reachability"` spoken name; "sonari launcher" has no entry (falls back to the printed name).
- **`src/sonari/platform/contracts.py:50` (missed by the author; found at review)** — the `@runtime_checkable` `SupervisorBackend` Protocol declares `def reachability_row(self) -> "tuple": ...`. `tests/test_platform_base.py:28` and `tests/test_macos_backend.py:12` assert `isinstance(MacSupervisorBackend(), SupervisorBackend)`; a runtime-checkable Protocol checks that every member exists, so renaming the method without editing the contract turns both RED (verified at review in a fresh interpreter: rename → `isinstance(...) is False`). The member is DELETED, not renamed: after the fold, `doctor_rows()` calls `launcher_row()` internally and nothing outside the backend reaches it through the seam.
- Tests: `tests/test_doctor_reachability.py` (whole file, 2 tests, stubs `reachability_row` on `FakeSupervisor`), `tests/test_cli_doctor.py:377-396` (except-branch test for `reachability_row`), `tests/test_macos_supervisor.py:112-148` (3 unit tests of `reachability_row`), `:99-108` (`test_doctor_rows_include_macos_checks` — does not list the launcher row), `tests/_fakeplatform.py:41-42`, `tests/test_cli_focus_follow.py:40-41`, `tests/test_doctor_voice_integrity.py:141`. `tests/test_cue_contract.py:59` uses "reachability" as an English word — untouched.

**Survivor (the census never names it — Deviations D4):** the row is **"sonari launcher"**, living in `doctor_rows()` among the other platform rows named for the thing checked (say, afplay, swiftc, hotkeyd binary, …). Implementation: rename `reachability_row()` → `launcher_row()` returning `("sonari launcher", ok, detail)`, keep its docstring's rationale ("the launcher can exist while ~/.local/bin is off PATH — every command in the docs then fails with 'command not found', which reads as broken"), and take the better detail of each: off-PATH → `"{launcher} present, but {local_bin} is not on your PATH — 'sonari' will not run from a new shell; add: export PATH=\"$HOME/.local/bin:$PATH\""`; missing → `"missing (run 'sonari install')"`; ok → the launcher path. `doctor_rows()` appends `self.launcher_row()` in place of :422-433. `launcher_row()` stays raise-free (os.path/env only), because `doctor.py:244` extends `doctor_rows()` unguarded — exactly as the inline block is today.

**Failing tests first:**
- `tests/test_cli_doctor.py` (extend, replacing :377-396): `test_doctor_has_no_separate_reachability_row` — with the standard `_patches()`, `"reachability" not in _as_dict(_run(patches))`. Red at base (`FakeSupervisor.reachability_row` is still called and returns a row).
- `tests/test_macos_supervisor.py` (port :112-148): the three tests call `launcher_row()` and assert name `"sonari launcher"`, `ok`, and the detail (missing → contains "sonari install"; off-PATH → contains `str(local_bin)` AND `export PATH`; on-PATH → `(name, ok) == ("sonari launcher", True)`). Red at base (`AttributeError: launcher_row`). Plus extend `test_doctor_rows_include_macos_checks`: `"sonari launcher" in names` and exactly one row with that name.
- `tests/test_check_meta.py` (extend): `test_reachability_has_no_spoken_name_any_more` — `"reachability" not in checkmeta._SPOKEN`. Red at base. (Review-tightened: the author's `spoken_name("sonari launcher") == "launcher"` relabel is dropped — see D4.)

**Minimal change:** supervisor.py as above (−12 inline, method renamed/reworded); `contracts.py:50` deleted (the `reachability_row` Protocol member); `doctor.py:465-468` deleted; `checkmeta.py:22` deleted (no replacement entry — "sonari launcher" keeps speaking under its printed name, as it does today); `_fakeplatform.py:41-42` deleted; `test_cli_focus_follow.py:40-41` deleted; `test_doctor_voice_integrity.py:141` deleted; `tests/test_doctor_reachability.py` DELETED (both of its assertions now live in the ported supervisor tests; its doctor-level routing is covered by `test_doctor_rows_include_macos_checks` + the "no separate row" pin); `TEST-MAP.md:157` drops the file.

**Tamper audit:** deleted `test_doctor_reachability.py::test_on_path_is_healthy` / `::test_off_path_fails_and_names_the_directory` → subsumed by `test_macos_supervisor.py::test_launcher_row_launcher_on_path` / `::test_launcher_row_launcher_off_path` (same predicates, now against the REAL method instead of a stub). Deleted `test_cli_doctor.py::test_reachability_except_branch_…` → the method it guarded no longer exists; the except-branch pattern is still pinned for the other rows in that file.

**Files:** `src/sonari/platform/macos/supervisor.py`, `src/sonari/platform/contracts.py`, `src/sonari/cli/doctor.py`, `src/sonari/cli/checkmeta.py`, `tests/_fakeplatform.py`, `tests/test_cli_doctor.py`, `tests/test_macos_supervisor.py`, `tests/test_check_meta.py`, `tests/test_cli_focus_follow.py`, `tests/test_doctor_voice_integrity.py`, `tests/test_doctor_reachability.py` (deleted), `TEST-MAP.md`.

**Expected net:** ≈ −19 src / −40 tests ≈ −59. Test count −1 (−2 file, −1 cli_doctor, +1 cli_doctor, +1 check_meta, 3 ported, +0 in supervisor's extended test — review-corrected arithmetic; the author wrote −2).

**TEST-MAP decision:** EXTEND `tests/test_macos_supervisor.py` (TEST-MAP:231, unit owner of `platform/macos/*`), `tests/test_cli_doctor.py` (:157), `tests/test_check_meta.py`; DELETE `tests/test_doctor_reachability.py` (its owner cluster keeps `test_cli_doctor.py`). TEST-MAP:157 edited in the same commit.

**Verify:** recipe on `tests/test_cli_doctor.py tests/test_macos_supervisor.py tests/test_check_meta.py tests/test_cli_focus_follow.py tests/test_doctor_voice_integrity.py tests/test_verdict.py tests/test_doctor_speaks.py tests/test_doctor_verdict_delivery.py tests/test_cli_install.py tests/test_platform_base.py tests/test_macos_backend.py` (the last two prove the contract edit); red-probe; `grep -rn "reachability" src tests` → 0 in `src`; in `tests` exactly four hits: the two English-word comments `tests/test_cue_contract.py:59` and `tests/test_cli_doctor.py:318` ("PING (reachability)") — both stay — plus the two new absence pins, `test_cli_doctor.py::test_doctor_has_no_separate_reachability_row` and `test_check_meta.py::test_reachability_has_no_spoken_name_any_more` (name + asserted string; review round 2 — same never-passes class as R9/R10).

**Commit:** `refactor(doctor): fold the launcher and reachability rows into one`

---

### Task 8 — D5-NEW-2(b): the keymap row names the entries it ignores

**Current (c25ecdf):**
- `src/sonari/keymap.py:383-407` — `load_keymap()` silently `continue`s past any user entry whose action is not in `ACTION_MESSAGES` (:400-401; documented :386-389). `_read_user_keymap()` :410-417 returns the raw user dict. `unbind_action` :426-432 REFUSES unknown names, so a stale entry can only be hand-edited.
- `src/sonari/cli/doctor.py:470-474` — the "keymap resolves" row: `resolve_keymap(load_keymap())` → `("keymap resolves", True, "ok")` / `(False, "error: …")`.
- `src/sonari/cli/checkmeta.py:14` — spoken name "keymap".
- Pins: `tests/test_cli_doctor.py:398-416` (`(True, "ok")` on a clean map; except branch), `tests/test_keymap.py:160-170` (`test_load_keymap_drops_unknown_actions`), `tests/test_verdict.py:5,41`.
- Owner's live file (census, read-only fact): `stop`, `repeat`, `skip` are such orphans today. (a) — deleting them — is his hands, out of this plan.

**Failing tests first:**
- `tests/test_keymap.py` (extend beside :160): `test_ignored_user_actions_names_the_unknown_entries` — write `{"stop": …, "skip": …, "stop_session": …}` to the patched `KEYMAP_PATH` (`_patch_keymap_paths`), assert `keymap.ignored_user_actions() == ["skip", "stop"]` (sorted); and `== []` for a missing/corrupt file and for a clean map. Red at base (AttributeError).
- `tests/test_cli_doctor.py` (extend beside :398): `test_keymap_resolves_row_names_ignored_entries` — patch `keymap.load_keymap`/`resolve_keymap` as the existing tests do and `keymap.ignored_user_actions` → `["repeat", "skip", "stop"]`; assert the row is `("keymap resolves", True, "ok; ignoring unknown keymap.json entries: repeat, skip, stop")`. Red at base (detail is "ok"). The existing `(True, "ok")` pin for a clean map stays green.

**Minimal change:**
1. `keymap.py`: `def ignored_user_actions() -> list:` — `sorted(a for a in _read_user_keymap() if a not in ACTION_MESSAGES)`; docstring: "names the keymap.json entries load_keymap() drops (actions Sonari no longer defines) — doctor's keymap row reports them, since unbind_action refuses unknown names and the file is otherwise silent".
2. `doctor.py:470-474`: after a successful resolve, `ignored = keymap.ignored_user_actions()`; detail `"ok"` if none, else `"ok; ignoring unknown keymap.json entries: " + ", ".join(ignored)`. `ok` stays `True` (Deviations D5 — production-behaviour fork, recommendation recorded).

**Files:** `src/sonari/keymap.py`, `src/sonari/cli/doctor.py`, `tests/test_keymap.py`, `tests/test_cli_doctor.py`.

**Expected net:** +12 src / +30 tests ≈ +42. Test count +2 (+1 keymap with three cases inside, +1 doctor).

**TEST-MAP decision:** EXTEND `tests/test_keymap.py` (TEST-MAP:228) and `tests/test_cli_doctor.py` (:157). No new file.

**Verify:** recipe on `tests/test_keymap.py tests/test_cli_doctor.py tests/test_verdict.py tests/test_check_meta.py`; red-probe.

**Commit:** `feat(doctor): name the keymap.json entries the keymap ignores`

---

## Batch B4 — test hygiene (row 23)

### Task 9 — Row 23: behavioural pins for the seven shape-guarded playback sites (TEST-ONLY, 0 src lines)

**Current (c25ecdf):**
- Guard: `tests/test_answerability.py:65-85` — `test_the_only_decision_enqueue_lives_in_the_announce_chokepoint`, an AST scan that fires only on a literal `True` in the 4th positional slot of an attribute-form `._enqueue(` in `daemon/features/*.py`. Hollow-pin audit F1 (`scratchpad/e3-review/test-audit/p4c/playback-hollow-audit.md` §4 F1): the keyword form `is_decision=True`, a runtime-true name, or a bare-name alias all walk past it, and NO test asserts the three runtime consequences. TEST-MAP:291 records the same.
- The seven sites (ids 45/70/93/108/157/220/230; audit §3 cites 102/132/187/214/293/382/406 — all seven UNCHANGED at c25ecdf; review-corrected: :214 is the line holding id 108's `False` literal, inside the `_enqueue(` call that opens at :210), re-located in `src/sonari/daemon/features/playback.py`:

| id | line | handler | cue | lands on | note |
|---|---|---|---|---|---|
| 45 | :102 | `on_skip_pile` | "Nothing to skip." | workspace (`cue_target`, :91) | no pile anywhere |
| 70 | :132 | `on_skip_pile` | "Skipping {n} {item(s)} in {folder}." | `cue_dest` = speaker if diverged else target (:128) — keep CONVERGED | needs a pile: `history.record(...)` |
| 93 | :187 | `on_stop_session` (resume branch) | "Resumed." | fg | second ⌃⌘S |
| 108 | :214 (call opens :210) | `on_stop_session` (resume branch) | "{n}, {folder}." | fg | `names_session=True` BY DESIGN — only the prelude discriminates here |
| 157 | :293 | `on_jump_decision` (miss, pending) | the stored pending text | `sessions.speaker() or target` | needs a drained blocking ask |
| 220 | :382 | `on_repeat_last` | "Nothing to repeat." | `tgt` | nothing spoken yet |
| 230 | :406 | `on_repeat_last` | the last content text | `tgt` | after one `_speak_loop_once()` |

- The three consequences of `is_decision=True`, all outside playback.py: (1) `src/sonari/daemon/host.py:666-675` attaches the folder's spearcon as `prelude` and sets `names_session` when the cache HITS; (2) `src/sonari/queue.py:51-56` — `enqueue()` at cap evicts the first NON-decision, decisions are exempt; (3) `queue.py:99-105` — `jump_to_decision()` drops leading non-decisions. Note: all seven cues pass `at_front=True` (:102, :132, :187, :293, :382, :406) or plain append (:210-214) — `enqueue_front` bypasses the cap on INSERT, so the cap property is about EVICTION BY LATER ENQUEUES, not admission.

**Failing tests first** (extend `tests/test_answerability.py` — the behavioural half of the guard it already holds):

A table `PLAYBACK_CUE_SITES` of seven drivers; each driver builds via `make_daemon()`, registers a folder for the session (`sessions.set_foreground("fg", cwd="/x/fg")` / `register`), ARMS the spearcon (`daemon._spearcons.available["fg"] = "/sp/fg.aiff"`), runs the gesture, and returns `(daemon, stream_queue, cue_text)`. Drivers, in the pattern of the existing owners (cite them in the test file so the next reader finds the shapes): 45 — `SKIP_PILE` on fg with no history (`test_frontier.py`); 70 — `history.record("fg","prose","piled")` then `SKIP_PILE` (`test_daemon_control.py:85-95`); 93 — `STOP_SESSION` ×2 on fg (`test_repeat_last.py::test_stop_session_resume_…`); 108 — `STOP_ALL` A → `SESSION_START NEW` with `cwd` → `STOP_SESSION NEW` (`test_one_shot_deliverability.py`), cue = `"{n}, {folder}."`; 157 — `PERMISSION_REQUEST` fg (tool/summary) → `_speak_loop_once()` until the ask is spoken → `JUMP_DECISION` fg (`test_jump_decision_miss.py:51-55`); 220 — `REPEAT_LAST` fg cold; 230 — enqueue prose, `_speak_loop_once()`, `REPEAT_LAST` fg (`test_repeat_last.py:13-24`).

Three parametrised properties over the table (`pytest.mark.parametrize(..., ids=[...])`), each with a POSITIVE CONTROL so the pin cannot be hollow:

1. `test_playback_cue_carries_no_callsign_prelude[site]` — the cue item has `prelude == ()`; for every site but 108 also `names_session is False`. Positive control in the same test: `daemon._enqueue(sess, "permission", "ctrl", True)` on the same stream → `prelude == ("/sp/fg.aiff",)` (the cache WOULD have hit). Under the mutant (`False`→`True` at the site) the cue gains the prelude → red.
2. `test_playback_cue_is_evicted_by_the_backlog_cap[site]` — before the driver: `daemon._backlog_cap = 3; daemon._streams.clear()` (the `test_daemon_streams.py:201-216` idiom); after the cue lands, enqueue 4 ordinary prose items on the same stream → `cue_text not in [it.text for it in queue._items]`. Positive control: a decision enqueued the same way survives the same four enqueues. Under the mutant the cue is cap-exempt and survives → red.
3. `test_playback_cue_is_swept_by_jump_to_decision[site]` — after the cue lands, `daemon._enqueue(sess, "permission", "May I?", True)` behind it, then `JUMP_DECISION` on that session → `queue._items[0].text == "May I?"` and `cue_text` absent. Under the mutant the cue IS the decision at the head → red. (For 157 this is a second press; for 93/108 the fg stream is un-stopped so the handler acts.)

**Red step, honestly stated:** this task changes 0 source lines, so all 21 pins are GREEN against `c25ecdf` by construction — they are characterization pins (the charter's `red-probe: characterization` marker goes in the file's docstring and the report names them as such; red-probe will list them, not block). Their teeth are the mutants: each property must FAIL when the corresponding site's `False` is flipped to `True`. Because the mutation gate is sandbox-blocked, the implementer DEMONSTRATES this for at least ids 45 (`:102`), 108 (`:214` — flip the `False` on that line, NOT the call's opening line :210; the names_session site — only property 1 can catch it) and 230 (`:406`) with a manual one-line mutation in the worktree, a run of the three properties for that id, and a byte-clean revert (`cp`-snapshot + `diff -r -q`, `__pycache__` cleared — the hollow-pin audit's own mechanic), quoting the failing assertion text in the report. A property that stays green under its mutant is hollow and the task is not done.

**Minimal change:** tests only. `TEST-MAP.md:118` → tier `S/D`, count 6→≈27, text "+ the behavioural half: 7 sites × 3 consequences (prelude, cap eviction, jump sweep), positive-controlled"; `TEST-MAP.md:291` → "the 7 shape-guarded ids are now behaviourally pinned (trim wave 1)".

**Files:** `tests/test_answerability.py`, `TEST-MAP.md`.

**Expected net:** +170 tests (±30) / 0 src. Test count +21 (3 × 7).

**TEST-MAP decision:** EXTEND `tests/test_answerability.py` — the guard and its behavioural half belong in one file so a reader of F1 finds both; the drive owners (`test_frontier.py`, `test_repeat_last.py`, `test_daemon_control.py`, `test_jump_decision_miss.py`) are cited in-file, not extended, because one parametrised table over seven sites reads as one pin family (charter: "family pin, not duplication"). `test_frontier.py`'s local `_FakeSpeaker` is NOT borrowed (charter §Fixture conventions).

**Verify:** recipe on `tests/test_answerability.py tests/test_frontier.py tests/test_repeat_last.py tests/test_daemon_control.py tests/test_jump_decision_miss.py tests/test_one_shot_deliverability.py tests/test_decision_callsign.py tests/test_daemon_streams.py`; red-probe (characterization reported); the three manual mutant demonstrations (ids 45, 108, 230) recorded; after the last revert and BEFORE committing, `git diff HEAD --stat -- src` → empty (review fix: `git diff c25ecdf` cannot be empty after Tasks 1-8 changed src).

**Commit:** `test(playback): pin the three runtime consequences behind the chokepoint guard`

---

## Final gate (after Task 9)

- Full suite with the recipe: expect ≈2739 ± 3 passed / 1 skipped / 5 xfailed / the SAME 3 environmental failures; residue 0.
- `scripts/gen_docs.py --check` clean; `tests/test_docs_sync.py` green.
- `git -C /Users/Nima.Hakimi/Projects/private/sonari-trim log --oneline c25ecdf..HEAD` = the plan's `docs:` commits (plan + its review rounds — 3 at the time of review round 2) followed by exactly 9 task commits, one per task in plan order (review round 2: "10 commits" was already false once the review commits landed), none carrying AI attribution (`git log --format=%B c25ecdf..HEAD | grep -niE 'co-authored|generated|claude'` → 0).
- `git diff c25ecdf --stat -- hooks/codex.json .codex-plugin src/sonari/daemon/codex.py src/sonari/codex_summarizer.py src/sonari/adapters` → empty (no Codex change).
- Mutation gate: reported "not run (sandbox)" for every task; the controller runs `~/.claude/scripts/mutation-gate.sh c25ecdf` outside the sandbox before merge.

---

## Deviations (census vs. code at c25ecdf — recorded, never resolved silently)

**D1 — Row 6 has a fourth reader the census could not see.** `src/sonari/daemon/host.py:1963` passes `self.sessions.background_policy` into the restore-time `SessionManager(...)`, and `tests/test_persistence.py:617,620` pin it (both from the 2026-09-07 session-source-identity work, after c5717f1). Plan: remove the kwarg there too and drop the two pin lines, with the tamper-audit line in Task 2. Behaviour is unchanged (the value was never read). Also `tests/test_blackbox_net.py:83` is a `make_net(background_policy=...)` PARAMETER, not just a value pin — the parameter goes.

**D2 — Row 7a: "28 edits / 18 files, nothing semantic" is 17 src hits but only 10 test edits, and four test hits are not stale OS prose.** (a) `tests/test_codex_summarizer.py:280-290` is SEMANTIC — `src/sonari/codex_summarizer.py:196` branches on `os.name == "nt"` to forward `SYSTEMROOT` — and it is Codex: untouched (out of scope; also outside the guard, which scans `src/` for the words `windows|win32`, not `os.name`). (b) `tests/test_speaker_cancel_2b.py:12` and `tests/test_concurrency_guards.py:285` use the English word: untouched. (c) `src/sonari/sessions.py:47` + `tests/test_sessions.py:156` describe LIVE backslash handling in `_basename` (:45-52): reworded to "backslash-separated", test renamed, behaviour kept. (d) `tests/_fakeplatform.py:7` cites a nonexistent `test_win_supervisor` — outside the census's grep pattern but the same class of staleness; included in Task 4 since the file is touched in Task 7 anyway. (e) *Review addition, same class as (d):* three Windows references carry no `windows|win32` token and escaped the census grep — `src/sonari/daemon/bootstrap.py:30` ("segfault in WinRT, ctypes, or winsound"), `src/sonari/kokoro.py:100` ("Mirrors the WinRT backend's _require_winrt() (#7)"), `tests/test_daemon_loop.py:29` ("the WinRT synth chokes"). All three are prose about the deleted Windows backend; they are edited in Task 4 and the src guard is widened to the case-sensitive `Windows|win32|WinRT|winsound|windows/` so this spelling cannot regrow either (case-sensitive since review round 2, so the English word "windows" stays legal). Test-side count corrected to 14 hits / 11 files.

**D3 — Row 11: three staleness directions, and the derivation cannot go red on behaviour.** At c25ecdf `daemon/__init__.py`'s list lacks `ANNOUNCE`, `SET_KEEPALIVE` AND `CODEX_HOOK`; `ALL_TYPES` lacks `ANNOUNCE`, `WITNESS_PING` AND `CODEX_HOOK`. *Review-corrected:* every one of the 42 routed constants (post-Task 5) has a registered handler at `import sonari.daemon`; `CODEX_HOOK` does NOT — its `@handler` lives in `daemon/codex.py:76`, which is imported lazily by `SpeechDaemon.__init__` (`host.py:310`), so it registers only once a daemon is built (the socket path bypasses the registry anyway: `host.py:1855-1857`; `handle_message` would dispatch it as a sentinel round-trip, `host.py:1018-1019` → `:1870-1871`). The author's "every constant has a handler today, so a derived check is green at base" is therefore false at package import: a derivation WITHOUT the exemption raises there and the daemon would not start. The exemption is load-bearing now, and stays correct after the next wave deletes `on_codex_hook`. A derived check WITH the exemption is green at base, so the red pins are structural (no list literal under `assert_complete`; `UNROUTED == {CODEX_HOOK}`; `all_msg_types()` == the spec), and no test may assert CODEX_HOOK's presence or absence in `HANDLERS` (suite-order dependent).

**D4 — Row 12: the census never names the surviving row.** Its sizing ("doctor.py −4") implies the separate `reachability_row()` append goes and the launcher row stays. Plan follows that: survivor is **"sonari launcher"** inside `doctor_rows()` (named for the thing checked, like its neighbours), implemented by renaming `reachability_row()` → `launcher_row()`, deleting the inline block, and deleting the `reachability_row` member from the `SupervisorBackend` Protocol (`contracts.py:50` — review addition; without it `test_platform_base.py:28` / `test_macos_backend.py:12` go red); `checkmeta._SPOKEN` loses `"reachability"` and gains nothing. The census's "6 test files" is 7 at c25ecdf (`tests/test_check_meta.py` gains a pin; `tests/test_cue_contract.py:59` is the English word and stays). Spoken verdict changes from "2 checks failed: sonari launcher, reachability" to "1 check failed: sonari launcher" for the same PATH fault — that IS the census intent (the count). *Review-tightened:* the author also relabelled the survivor's spoken name to "launcher"; the census ratified 2→1, not a new spoken label, so that relabel is out (check (d): no behaviour beyond the row). If the owner wants the shorter spoken word, it is a one-line `_SPOKEN` entry plus a `test_check_meta.py` value pin — a later taste call, not this wave.

**D5 — D5-NEW-2(b): green-with-names vs. red is a production-behaviour fork the ratified text does not settle.** The text says "NAME the entries it ignores". Plan: the row stays `ok=True` and carries the names in its detail (`"ok; ignoring unknown keymap.json entries: repeat, skip, stop"`). Why: the row's contract is "keymap resolves" and it does; `tests/test_cli_doctor.py:404` pins `(True, "ok")` on a clean map; a red row would make `sonari doctor` exit 1 and SPEAK "1 check failed: keymap" for an install that works. Cost: eyes-free, the names are printed, not spoken — the receipt reaches a sighted read of the doctor output only. Alternative if the owner wants it audible: `ok=False` (spoken, exit 1) — one-line change in `doctor.py` + the two doctor pins; no `_WARN` middle ground exists per-row without widening checkmeta. Owner's call; default is green.

**D6 — Row 2: the cut edits the repo copy only.** Critic gap 10: `~/.claude/plugins/cache/sonari/sonari/0.4.0/hooks/hooks.json` still carries `idle_prompt`, and `hooks_doctor_row` (`supervisor.py:320-325`) reads `paths.repo_root()`, not the served root. Which copy Claude Code serves is not determinable read-only and `~/.claude` is out of bounds for this wave. Nothing to do here; census row 4 (reclaim at a sighted moment) owns it.

**D7 — Row 15 collateral the census lists but the code no longer shows.** `tests/test_daemon_package.py:106` places `SET_MINQUEUE` in a handler-module check (not in the census's 12-file count); `MINQUEUE_MIN/MAX` are imported in BOTH `host.py:22` (kept — `_minqueue()` reads them) and `features/control.py:8` (trimmed). Census T4 note (minqueue>1 + rewind double-speaks, `navigation.py` never touches `prose_buffer`) remains UNFIXED and out of scope — latent at the default of 1, reachable only by hand-editing config.json.

**D8 — Not this wave, stated so nobody reaches for it:** a CHANGELOG entry (the version bump belongs to the release commit; this wave does not bump `plugin.json`); `tests/fixtures/CAPTURE_INSTRUCTIONS.md:76-78`'s example commit text carries a Co-Authored-By line — pre-existing doc text, not a commit, untouched; the live `config.json` orphans (`background_policy`, `spearcon_rate` after this wave; `ready`, `spearcon_voice` before it) are inert and his file; `sonari:minqueue` still appears in this session's skill list because the live plugin root is `/Users/Nima.Hakimi/Projects/private/sonari` — it disappears when this branch reaches `main` and his Claude Code reloads the plugin.

**D9 — Line-shift ledger (census @c5717f1 → c25ecdf):** `hooks.json:58-67` same; `config.py:13/16/20` same; `sessions.py:37-38` → `:66-67`; `bootstrap.py:137/143` same; `daemon/__init__.py:11-53` same span, 41 entries; `test_daemon_registry.py:108-128` same; `protocol.py:10-52` → `:9-53` (+`CODEX_HOOK` at :10); `doctor.py:238/429-432/435-436` → `:244/465-468/470-474`; `supervisor.py:304-318/422-433` same; `cli/__init__.py:89-92`, `cli/control.py:68-72`, `features/control.py:281-289` same; `keymap.py:399-401/386-389/431-432` → `:400-401/386-389/431-432`; `test_answerability.py:78-82` same; playback sites: all seven same (review-corrected — the author's `:214` → `:210` mistook the call's opening line for the mutated `False` literal, which is still at :214); `host.py:595-610` (`_minqueue`) → `:691-710`.

---

## Review changelog (adversarial plan review, 2026-10-03, against the worktree at `be47441`/`c25ecdf`)

Mandatory checks: (a) CODEX_HOOK routing — confirmed in code, plan's exemption kept, its rationale corrected (R3). (b) Row 15 touches no Codex dispatch path; config key `config.py:16`, `host.py:691-710` batching and the STATUS readout `features/control.py:350` are kept — confirmed, no change needed. (c) file:line cites — re-checked against c25ecdf; drift fixed below (R7, R8, R12). (d) behaviour beyond the census row — one relabel removed (R2). (e) test deletions — every deletion maps to its census row (row 6 value pins incl. the D1 `test_persistence.py` lines, row 15's 5 verb/handler tests, row 12's `test_doctor_reachability.py` + except-branch test, row 11's one-for-one replacement); row 2's two idle_prompt tests + fixture STAY — confirmed. (f) batch order — no conflicts in order; one batch would have gone red (R1).

| # | Batch / task | Correction | Why |
|---|---|---|---|
| R1 | B3 / Task 7 | Add `src/sonari/platform/contracts.py:50` to the task: DELETE the `reachability_row` member of the `@runtime_checkable` `SupervisorBackend` Protocol; add `tests/test_platform_base.py tests/test_macos_backend.py` to Verify. | Renaming the method without the contract makes `isinstance(MacSupervisorBackend(), SupervisorBackend)` False — verified in a fresh interpreter — so `test_platform_base.py:28` and `test_macos_backend.py:12` would turn B3 red. Deleted, not renamed: `launcher_row()` is only called inside `doctor_rows()`. |
| R2 | B3 / Task 7, D4 | Drop the new `_SPOKEN["sonari launcher"] = "launcher"` entry; `checkmeta.py:22` is simply deleted; the check_meta pin becomes `"reachability" not in _SPOKEN` (`test_reachability_has_no_spoken_name_any_more`). Spoken verdict for a PATH fault: "1 check failed: sonari launcher". | Check (d): the census ratified one failure instead of two, not a new spoken label. The shorter word stays available as a later one-line taste call (recorded in D4). |
| R3 | B2 / Task 6, D3 | Rewrote the CAUTION, the `daemon/__init__.py` comment and D3: `codex_hook` has NO handler at `import sonari.daemon` (`daemon/codex.py` is imported lazily at `host.py:310`), so the exemption is load-bearing today; `handle_message` does route CODEX_HOOK to the registry (`host.py:1018-1019`) as a sentinel round-trip, so "unreachable"/"next wave deletes it" are removed from the committed source comment. Added a binding rule: no test asserts CODEX_HOOK's presence/absence in `HANDLERS` (suite-order dependent). | Verified in a fresh interpreter: `all MsgType values − HANDLERS == {'codex_hook'}`. The author's "every constant has a handler today" was false at package import; without `UNROUTED` the daemon would fail to import. |
| R4 | B2 / Task 6 | Added `test_every_registered_handler_is_a_msgtype` (`set(HANDLERS) <= all_msg_types()`, characterization). Task 6 tests +3 → +4; net updated. | Census row 11's sizing names "+1 test that the derived set ⊇ every handler key"; the plan omitted it. |
| R5 | B2 / Task 6 | Verify: `git diff c25ecdf -- …/codex.py …/host.py` → `git diff HEAD -- …` before committing. | Tasks 2 and 4 edit `host.py`, so the author's form is never empty. |
| R6 | B4 / Task 9 | Verify: `git diff c25ecdf --stat -- src` → `git diff HEAD --stat -- src` before committing; "two manual mutant demonstrations" → three (ids 45, 108, 230, as the Red step already required). | Same never-empty diff; internal inconsistency. |
| R7 | B4 / Task 9, D9 | id 108 is at `:214` (the `False` literal), unchanged; the call opens at `:210`. The mutation flips line 214. All seven audit sites are unchanged at c25ecdf. | The author's ":214 → :210 shift" read the call's opening line; the hollow-pin audit §3 cites the literal (`L214 False, names_session=True)`). |
| R8 | B1 / Task 4, D2 | Added `src/sonari/daemon/bootstrap.py:30` (WinRT/winsound), `src/sonari/kokoro.py:100` (WinRT backend), `tests/test_daemon_loop.py:29` (WinRT synth); guard regex widened to `(?i)windows|win32|winrt|winsound` (20 src lines red at base); test grep counts corrected 15/13 → 14/11; verify grep now expects the guard's own lines too; file counts 8 src / 10 test → 9 / 9. | Same class of stale Windows prose as the plan's own `_fakeplatform.py:7` extension, missed because they carry no `windows` token. The old verify ("exactly the 5 untouched lines") would fail on the guard's own pattern string. |
| R9 | B1 / Task 2 | Verify grep: `background_policy` → 0 in `src`, and only the new absence pin in `tests`. | The new `test_session_manager_carries_no_background_policy` contains the word; "0 hits in src tests" could never pass. |
| R10 | B1 / Task 3 | Verify grep: `spearcon_rate` expects the two retirement comments, the 999 persisted-key pin and the `not in DEFAULTS` assertion — no code reader. Noted the key-set line is :14 after Task 2. | The plan's own edits leave those four hits; "0 hits" could never pass. |
| R11 | B2 / Task 5 | New negative pin is built with `test_daemon_settings.py`'s `_msg()` helper; `test_commands.py` header comment ("stop/skip … alone ship no command file") amended when `minqueue` joins `DROPPED`; TEST-MAP:210 wording kept truthful ("rate, stop, skip; minqueue batching (config-only)") with counts −2 / TEST-MAP:241 −1. | A hand-built message could be rejected by `_normalize_source` and pass for the wrong reason; the comment would become false; "keepalive" in the author's TEST-MAP wording was not what those files test. |
| R12 | B3 / Task 8, D5 | `tests/test_cli_doctor.py:405` → `:404` (the `(True, "ok")` pin). | Off by one at c25ecdf. |
| R13 | B3 / Task 7 | Test count −2 → −1 (the author's own breakdown sums to −1); net ≈ −59. | Arithmetic. |
| R14 | header | Added the in-wave line-drift rule (cites stay at c25ecdf; later tasks re-locate by content) and listed the multi-task files; red-probe section now names the characterization pins (Task 6 ×2, Task 9 ×21) instead of "none planned"; expected suite ≈2735 → ≈2738 (+1/+1/0/+1/−3/+4/−1/+2/+21). | Consistency with the tasks as corrected. |

Not changed, checked: D5 stays `ok=True` with names in the detail (the plan's recommendation; *review round 2:* the quoted owner acceptance that stood here appears nowhere in the worktree or the census folder, so it is not cited as evidence — the green default rests on the census's own wording for D5-NEW-2 (b), "extend the `keymap resolves` row to name ignored entries", which reads as the same row gaining names, not a new failure; the `ok=False` alternative stays recorded in D5); D6/D7/D8 hold; `tests/test_fixtures.py` does not couple fixtures to `hooks.json` matchers, so keeping `Notification-idle_prompt.json` is safe; no test pins the doctor row count or a "2 checks failed" string from real rows (`test_verdict.py` uses synthetic rows).

## Review changelog — round 2 (adversarial plan review, 2026-10-03, against the worktree at `56e3f98`/`c25ecdf`)

Mandatory checks, re-run independently: (a) CODEX_HOOK — re-confirmed in code: `host._handle_message_guarded` (`host.py:1849-1857`) sends it straight to `self.codex.submit_hook`; `daemon/codex.py` is imported only at `host.py:310` (the sole `daemon.codex` import in `src/`), and a fresh interpreter under the recipe's env gives `all MsgType values − HANDLERS == {'codex_hook'}` and `HANDLERS − MsgType values == ∅` at `import sonari.daemon`. The plan's `UNROUTED` exemption is required and correct; no test demands a handler for it. (b) Row 15 — `grep -rni minqueue` over `src commands README.md hooks .codex-plugin scripts bin`: no Codex file references it; config key `config.py:16`, `limits.py:9-10`, `host.py:691-710` batching and the STATUS readout `features/control.py:350` are all kept. One test-coverage gap found (S2). (c) Every task cite re-checked at `c25ecdf`: all hold (hooks.json, config, sessions, bootstrap, host, protocol, daemon/__init__, cli verb/handler, contracts.py:50, supervisor, doctor :244/:465-468/:470-474, checkmeta :22, keymap :383-417, the seven playback sites, queue.py, the TEST-MAP rows). (d) No task changes behaviour beyond its row; S4 narrows a guard, it changes no runtime. (e) Deletions map to rows (row 6's "value pins in tests" covers `test_persistence.py:617,620`, which already carries the `red-probe: characterization` marker); row 2's two idle_prompt tests + fixture stay. (f) Batch order conflict-free; each batch green as corrected — but the per-task red-probe recipe would have misreported from Task 2 on (S1).

| # | Batch / task | Correction | Why |
|---|---|---|---|
| S1 | header (Shared recipe) | Red-probe base `c25ecdf` → `HEAD`, run uncommitted before each task's commit. Added the edit-only-file rule (expected "passes on base", named in the report, never silenced with a marker) and the marker rule (file-wide; only Task 9's `test_answerability.py` gets one; Task 6's and Task 5's characterization pins are reported in prose). | `red-probe.sh` diffs `<base>` against the working tree and probes per FILE with `-x`. Against `c25ecdf`, every later task re-probes earlier tasks' files, and a file red from an earlier task (T2→T3 `test_config.py`, T2→T4 `test_sessions.py`, T4→T5 `test_commands.py`, T5→T6 `test_daemon_registry.py`/`test_protocol.py`, T7→T8 `test_cli_doctor.py`, T4→T8 `test_keymap.py`) masks a hollow later addition. A marker in `test_daemon_registry.py` would blanket future tests in a file that is red on base anyway. |
| S2 | B2 / Task 5 | Added `tests/test_daemon_minqueue.py::test_minqueue_config_is_clamped_to_the_limits` (999 → `MINQUEUE_MAX`, 0 → `MINQUEUE_MIN` via `_minqueue()`; characterization). Rewrote the tamper-audit line; Task 5 test count −3 → −2, net ≈ −61; TEST-MAP:210 count −2 → −1; file added to Files. | The author's audit claimed `test_daemon_minqueue.py:21-27` keeps the bounds pinned; it pins only the non-numeric fallback. `grep -rn 'MINQUEUE_M' tests` shows the deleted `test_set_minqueue_clamps_out_of_range` is the only bounds pin, and after the cut `_minqueue()`'s clamp is the sole guard on a hand-edited config. |
| S3 | B3 / Task 7 | Verify grep for `reachability`: 0 in `src`, 4 in `tests` (the 2 English-word comments + the 2 new absence pins). | `test_doctor_has_no_separate_reachability_row` and `test_reachability_has_no_spoken_name_any_more` contain the word; "exactly two" could never pass (same class as R9/R10). |
| S4 | B1 / Task 4, D2(e) | Guard pattern `(?i)windows\|win32\|winrt\|winsound` → case-sensitive `Windows\|win32\|WinRT\|winsound\|windows/`; Verify grep updated. | Same 20 red lines at base (verified with `grep -rnE`; `windows/` catches `tts.py:12`), but the English word "windows" stays legal — `src/` has 29 `window…` lines today in a terminal-focus app, so the case-insensitive form would trip on the first "iTerm windows" comment. |
| S5 | B2 / Task 6 | The `daemon/__init__.py` snippet's import: `from sonari.protocol import MsgType, all_msg_types`. | The snippet calls `all_msg_types()`; the file imports only `MsgType` (`:6`). |
| S6 | Final gate, header | Expected suite ≈2738 → ≈2739 (+1/+1/0/+1/−2/+4/−1/+2/+21 = +27). Commit count: the plan's `docs:` commits (3 now) + exactly 9 task commits, not "10". | Follows S2; the two review commits already broke "plan + 9". |
| S7 | "Not changed, checked" (round 1) | Removed the quoted owner acceptance of D5 as evidence; the green default now rests on the census's own (b) wording. | The quote appears nowhere in the worktree or `scratchpad/e3-review/direction-5/`; an unsourced consent claim is not evidence. Not blocking: the census text "extend the row to name ignored entries" reads as green + names, and the `ok=False` alternative stays recorded in D5. |

Not changed, checked at round 2: round 1's R1 (contracts.py member deletion) — `isinstance` users are `test_platform_base.py:28` / `test_macos_backend.py:12`, and no test asserts `FakeSupervisor` against the Protocol, so deleting the member keeps both fakes and the real backend conforming. R2 (no spoken relabel) holds. R3/R4 hold: `test_every_registered_handler_is_a_msgtype` is order-safe because every test that registers `type_a`/`type_x`/`foo` or swaps `ping` (`test_daemon_registry.py`, `test_daemon_dispatch.py:15-44`) restores `HANDLERS` in a `finally`. Task 9's arming idiom `daemon._spearcons.available["fg"]` matches `tests/daemon_helpers.py:8-24`'s `FakeSpearconCache` and `tests/test_decision_callsign.py:69`; all seven sites still pass `False` at the cited lines. Task 8's `ignored_user_actions()` reads through `_read_user_keymap()` (`keymap.py:410-417`), so missing/corrupt files give `[]` as the plan's test expects; `CONTROL_GESTURES` names in a user file are dropped by `load_keymap` too, so naming them as ignored is accurate.
