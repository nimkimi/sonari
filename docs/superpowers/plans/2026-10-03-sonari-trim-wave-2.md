# Sonari trim wave 2 — Codex trim and the shortlist riders

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:test-driven-development per task, superpowers:subagent-driven-development across tasks. One task = one commit. Batches B1→B4 run SEQUENTIALLY in this one worktree; inside a batch the task order below is binding (B1: 1a before 1b before 1c — 1a's test deletions clear the ground 1b and 1f stand on).

**Goal:** Execute exactly the two owner-approved lists — LIST 1 (1a–1g, "keep Codex, trim it hard", ruling Q1=A) and LIST 2 (riders 2a–2e the owner was told would be done unless he objected). Nothing else: the poll-interval/stat-first change, dropping attachment persistence, teaching, Kokoro, Q7–Q17 and the docs residue stay untouched.

**Base:** `8a66357` (= `main`, v0.14.0, wave 1 merged). The audit (`scratchpad/e3-review/codex-complexity/AUDIT.md`) and the shortlist (`scratchpad/e3-review/shortlist/SHORTLIST.md`) cite `c25ecdf`; every line number in THIS plan is re-located at `8a66357` and is the one to trust. **Line drift inside the wave:** `src/sonari/daemon/codex.py` is edited by 1a, 1b, 1c, 1d and 1g; `tests/test_codex_coordinator.py` by 1a, 1b, 1d, 1g and 2a; `tests/test_persistence.py` by 1a, 1b and 1f; `src/sonari/sessions.py` + `tests/test_sessions.py` by 1a, 1b and 2a; `src/sonari/daemon/host.py` by 1a, 1c, 1f and 2e; `README.md` by 1a and 2c; `TEST-MAP.md` by most tasks. Cites stay at `8a66357`; a later task re-locates each by its quoted content, never by the number alone.

**Where work happens:** ONLY `/Users/Nima.Hakimi/Projects/private/sonari-trim` (branch `trim/wave-2`). `/Users/Nima.Hakimi/Projects/private/sonari` is the owner's LIVE plugin root — never edit, stash, checkout or test there. No `git stash` anywhere (shared stash stack). Never touch `~/.sonari`, `~/.claude`, `~/.codex`; never run a `sonari` verb, the `codex` binary, `launchctl`, `say`, `afplay`, an install. Never push or merge. Bash runs sandboxed only — never `dangerouslyDisableSandbox`; a step that needs it (mutmut) is reported blocked.

**Architecture (what changes, in one breath):** the Codex catch-up narrator and the two plumbing lines that feed it (`SessionSource.model`, `codex_home`) go, so `select_summarizer` has one adapter (Claude) and Codex catch-up is always the local digest; the 0.13.0/0.13.1 snapshot recovery and the never-read `legacy_history` flag go; `CODEX_HOOK` loses its registry handler, its sentinel round-trip and `_apply_codex_message` (the socket path already hands it to the coordinator); the Codex worker sleeps on its condition when nothing is attached; only Codex hooks ping for capabilities; restore drops a bad roster row or a bad attachment alone and logs it; a Codex hook whose transcript cannot be captured still speaks what the hook itself carried; nav loses `first`/`last` and two unused history/session accessors; `hooks.json` keeps one `PreToolUse` registration; `best_voice()` goes and install prints the configured voice; `/sonari:uninstall` is not model-invocable; keep-going holds the voice while a chooser is held and previews say ", decision".

---

## Shared recipe (every task)

**Test run (verified by the harness 2026-10-03 in this worktree):**

```bash
cd /Users/Nima.Hakimi/Projects/private/sonari-trim && H=$(mktemp -d "$TMPDIR/sonari-home.XXXXXX") && HOME="$H" PYTHONDONTWRITEBYTECODE=1 /Users/Nima.Hakimi/Projects/private/sonari/.venv/bin/python -m pytest -q -p no:cacheprovider <paths>
find "$H" -mindepth 1 | wc -l      # must print 0 (HOME residue)
```

Baseline at `8a66357`: **2739 passed / 1 skipped / 5 xfailed / 3 failed**, ~86 s. The 3 failures are environmental and NOT ours (Swift toolchain/SDK mismatch + sandbox): `tests/test_hotkeyd_swift.py::test_swift_source_compiles`, `tests/test_raise_swift.py::test_swift_source_compiles`, `tests/test_raise_swift.py::test_usage_exit_code`. Any OTHER failure is a regression. conftest refuses to run under the real HOME — intended.

**Red-probe (after the task's tests are written AND the source is changed, BEFORE `git commit`):**

```bash
cd /Users/Nima.Hakimi/Projects/private/sonari-trim && H=$(mktemp -d "$TMPDIR/sonari-home.XXXXXX") && RED_PROBE_CMD="env HOME=$H PYTHONDONTWRITEBYTECODE=1 /Users/Nima.Hakimi/Projects/private/sonari/.venv/bin/python -m pytest -x -q -p no:cacheprovider" ~/.claude/scripts/red-probe.sh HEAD
```

**Base = `HEAD`, the task's parent commit — never `8a66357` after Task 1.** `red-probe.sh` diffs `<base>` against the WORKING TREE and probes per FILE with `-x`; against `8a66357` every later task would re-probe earlier tasks' files, and a file already red from an earlier task masks a hollow later addition in the same file (`test_codex_coordinator.py` is touched by five tasks, `test_persistence.py` by three). The script never stashes (detached temp worktree of the base). Its default runner is `python3 -m pytest -x` under the real HOME, which conftest refuses — hence the `RED_PROBE_CMD` above is mandatory.

**Edit-only files** (a pin deleted, a parameter dropped, prose reworded — no new assertion) show "passes on base" and make the script exit 1. Expected: the report names each such file as edit-only. NEVER add a `red-probe: characterization` marker to quiet one — the marker is file-wide and only `tests/test_answerability.py` may carry it (this wave adds nothing there). Characterization pins that share a file with a red pin are named in the task report in prose: they are listed per task below. **Stray pre-wave markers (do not add, do not rely on):** `red-probe.sh:249` greps the WHOLE file for the token, and at `8a66357` it also sits in `tests/test_persistence.py:692` and `:797`, `tests/test_codex_coordinator.py:742`, `tests/test_dead_stream_voice.py:1104` (and five files this wave does not touch). An edit-only change to such a file is therefore reported **"characterization (declared)"**, not "passes on base" — name it as edit-only in the report all the same. `:742` leaves with its test in Task 1; `:797` is reworded without the token in Task 2 (it describes the recovery Task 2 retires); `test_persistence.py:692` and `test_dead_stream_voice.py:1104` stay (outside this wave's subjects).

**TEST-MAP counts:** the per-row counts are already stale at `8a66357` (e.g. `:125` says 38 while `test_chooser.py` has 39 `def test_`; `:198` says 34 vs 41; `:139` 21 vs 26; `:242` is a multi-file `~24` row). Every task updates a touched row to the MEASURED post-task number in that row's own unit (`grep -c '^def test_'` for function rows, `pytest --collect-only -q | tail -1` for rows that say "cases"), never to the arithmetic quoted in this plan; the arithmetic below is a sanity check only.

**Mutation gate:** `~/.claude/scripts/mutation-gate.sh 8a66357` needs `mutmut` → `openpty`, which the seatbelt denies. Every task reports **"mutation gate: not run (sandbox) — relocated to the controller"**. Never report it as passed.

**Docs:** README's generated blocks regenerate with `/Users/Nima.Hakimi/Projects/private/sonari/.venv/bin/python scripts/gen_docs.py` run from the worktree (verify with `--check`; `tests/test_docs_sync.py` is the authoritative in-process check). This wave changes no generated block; it changes HAND prose (README, PRIVACY) that 1a and 2c make false, fixed by hand in the same commit. No CHANGELOG entry, no version bump (done at merge).

**Commits:** one per task, short imperative conventional message, NO AI attribution of any kind (no Co-Authored-By, no "Generated with", no session link). Commit from the worktree: `git -C /Users/Nima.Hakimi/Projects/private/sonari-trim add -A && git -C /Users/Nima.Hakimi/Projects/private/sonari-trim commit -m "..."`.

**Test conventions:** read `TESTING-CHARTER.md` + `TEST-MAP.md` first; extend-or-new is stated per task below (every task EXTENDS an existing owner; no new test file in this wave, so the new-file TEST-MAP rule never fires — but `TEST-MAP.md` still changes where a row's file, count or claim changes); never a local `FakeSpeaker` (use `tests/daemon_helpers.py`'s `make_daemon()`); conftest's five autouse fixtures untouched; static hook payloads only in `tests/fixtures/*.json` (2b reuses `PreToolUse-AskUserQuestion.json` / `PreToolUse-ExitPlanMode.json`). Every task report carries delta accounting (tests added/modified/deleted) and, for every pre-existing test deleted or rewritten, a tamper-audit line naming the surviving assertion that subsumes it or the retired behaviour it pinned.

**Hard rule for every Codex-side task (1a, 1b, 1c, 1d, 1g):** `git diff HEAD -- hooks/codex.json .codex-plugin src/sonari/adapters/codex.py src/sonari/daemon/codex_reader.py` must be EMPTY before each commit — the mapper, the reader and the native manifest are not in scope.

**Expected suite after B4:** ≈2683 passed (±8; per-task deltas −59 / −10 / +2 / +2 / +1 / +3 / +5 / −1 / +2 / −5 / +1 / +3 = −56 on 2739, after the review corrections — counts are collected cases, parametrized) / 1 skipped / 5 xfailed / the same 3 environmental failures; residue 0; `gen_docs.py --check` clean.

---

## Batch B1 — deletions (1a, 1b, 1c)

### Task 1 — 1a: delete the inert Codex catch-up narrator and the two plumbing lines that exist only for it

**Current (8a66357):**

The narrator:
- `src/sonari/codex_summarizer.py` (251 lines) — `SUPPORTED_BINARY_HASHES` (:25-27) pins Codex 0.153.4's SHA256; the owner runs 0.154.0, so `_verified_executable` (:75-100) raises "unsupported binary" and `summarize()` returns `failed("error")` (:249-251) on every call → the catch-up always falls back to the digest. It also reads and copies ChatGPT OAuth tokens on each attempt (`_auth_snapshot` :103-108, `_access_only_auth` :111-139).
- `src/sonari/summarizer.py:153-173` — `select_summarizer(config, *, source=None, codex_context=None, …)`: the Codex branch (:162-173) validates `codex_context` and lazily imports `CodexCliSummarizer`. The Claude branch (:174-180) stays. `NARRATOR_PROMPT`, `_default_which`, `SummarizeResult` stay (Claude + `codex_setup.py:7` import `_default_which`).
- `src/sonari/daemon/host.py:1072-1080` — `_summarizer()` builds `context = coordinator.source_context(session)` and passes `codex_context=context`.
- `src/sonari/daemon/codex.py:29-34` (`SourceContext`), `:558-564` (`source_context()`).
- **Stays untouched:** `src/sonari/subprocess_runner.py` and `tests/test_subprocess_runner.py` (its `claude_*` cases; its :309-401 child-isolation drives set a `CODEX_HOME` env var but import nothing from `codex_summarizer` — they are NOT narrator tests), `src/sonari/summarizer.py`'s Claude adapter (`ClaudeCliSummarizer` :109-150 — the pipe-drain/byte-cap hardening is a real Claude fix), `tests/test_summarizer.py`'s Claude cases.

The `codex_home` plumbing (exists only to hand the narrator an auth root):
- `src/sonari/hooks_entry.py:168-169` — `codex_envelope()` puts `"codex_home": os.path.abspath(os.environ.get("CODEX_HOME") or paths.DEFAULT_CODEX_HOME)` into the attachment.
- `src/sonari/paths.py:55-57` — `DEFAULT_CODEX_HOME = Path.home() / ".codex"` (only reader: the line above).
- `src/sonari/daemon/codex.py:43` (`Attachment.codex_home`), `:111-113` (`submit_hook`'s reject path: non-absolute `codex_home` → fallback), `:210` and `:243` (carried into the attachment at activation), `:573` (snapshot), `:592-594` (`restore_candidates` validation).
- `tests/_isolation.py:281` — `_setattr(paths, "DEFAULT_CODEX_HOME", sibling_root / ".codex")`. `_setattr` is `monkeypatch.setattr(..., raising=False)` / plain `setattr` (`:92-101`): once the attribute is gone this line would silently INVENT it (TEST-MAP:868-871 records this exact class — "importlib.reload retains names absent from the base source"), so the line is deleted, not left.

The model provenance (exists only to pin the narrator's `-m <model>`): after the narrator goes, `SessionSource.model` has ZERO readers — `grep -n '\.model\b' src/` at 8a66357 finds `summarizer.py:164-173` (narrator), `codex.py:341/498/563/598` (`_seed_metadata` model half, `_commit`'s observed model, `source_context`, `restore_candidates` pending check) and nothing else.
- `src/sonari/sessions.py:15` (`SessionSource.model`), `:27-34` (`_validate_source(agent, native_session_id, model)` — the `model` parameter and its check :33-34), `:116` + `:145` (`bind_source(..., model=None)` and `model=model or previous...`), `:462` (`model=value.get("model")`), `:465-466` (model type check), `:471` (`_validate_source(..., source.model)`).
- `src/sonari/daemon/host.py:1008` — `_normalize_source` passes `model=msg.get("model")`.
- `src/sonari/hooks_entry.py:153-154` — `typed_claude_event` stamps `message["model"]` from the Claude payload.
- `src/sonari/daemon/codex.py:48-49` (`Attachment.session_model_pending`, `session_model_turn_id`), `:274-288` (`_step`'s hook-model observation + pending provenance), `:300` (`model=model`), `:340-341` + `:345-350` (`_seed_metadata`'s model half — the metadata replay loop `:342-344` STAYS: it seeds `realtime_active`/`approvals_reviewer`/`collaboration_mode`, which are live behaviour), `:418` (`_commit(..., model=None)`), `:493-503` (observed model → `record.source`; `session_model_*` carry), `:509` (`record.source = source`), `:574-575` (snapshot fields), `:595-600` (`restore_candidates` pending validation), `:601-602` (ctor kwargs).
- **Boundary (Deviations D1):** the MAPPER's per-turn `'model'` key (`src/sonari/adapters/codex.py:145, :325-326, :370, :380-381`) and the reader's `_metadata` model sanitising (`src/sonari/daemon/codex_reader.py:44-45`) STAY. `adapters/codex.py:370` makes `'model'` a REQUIRED key of every persisted mapper turn; deleting it would make `CodexMapper.from_state` reject every existing snapshot and drop every attachment at the owner's next restore. It becomes inert retained metadata (schema-stable). The mapper and reader are not touched by this wave (hard rule above).

Docs that become false: `README.md:15` ("via your own logged-in coding-agent CLI"), `:21-23` (the README's own Privacy summary: "Optional catch-up sends the selected session slice through that session's coding-agent CLI using your existing subscription login" — false for a Codex session once no Codex CLI is invoked), `:35-37` ("or Codex CLI … The Codex narrator is verified against Codex 0.153.4; unsupported builds use the local digest."), `:94-99` (the "Catch-up pins the selected session's observed model and Codex auth root…" paragraph), `PRIVACY.md:14-19` ("Codex catch-up pins the observed model and attached Codex auth root; an isolated temporary profile contains the subscription credentials…"). `CHANGELOG.md:43-44` is history — untouched. `tests/test_privacy_doc.py` has no narrator pin (checked: its 8 tests cover uninstall/kept-data claims), so these are hand edits verified by reading.

Tests at 8a66357 that pin the deleted surface (every one named for the tamper audit):
- `tests/test_codex_summarizer.py` — the whole file (21 functions / 49 collected cases, 378 lines): DELETED with its source.
- `tests/test_summarizer.py` — `test_codex_selection_requires_matching_attached_source` (:313-322) DELETED; `test_selector_never_routes_codex_or_unknown_to_claude` (:239-246) STAYS with `SessionSource(agent="codex", model="gpt-6-astra")` → `SessionSource(agent="codex")`; `test_explicit_claude_uses_summary_model_and_preserves_off` (:248-258) `SessionSource(agent="claude", model="opus")` → `SessionSource(agent="claude")` (its assertion is on `summary_model`, unaffected).
- `tests/test_catchup_press.py` — `test_codex_catchup_captures_attachment_model_and_auth_root_before_worker` (:280-310) DELETED — it exists only to prove the narrator receives the pinned model/auth root. `test_native_voice_manual_catchup_uses_unheard_history` (:26-50) is REWRITTEN, not deleted (review correction): its contract — native-voice output that automatic speech suppressed (`queue._items` empty at :42) still reaches a MANUAL catch-up — survives the narrator. Drop the `import sonari.codex_summarizer` + `CodexCliSummarizer.summarize` monkeypatch and the `model=` kwarg at :40; keep `config['summarizer'] = 'claude'` (it now also pins that a global Claude preference does not route a Codex session to Claude); after `posted = daemon._catchup_inbox.get(timeout=2)` assert `posted['ok'] is False and posted['reason'] == 'unavailable'`, then `daemon.handle_message(posted)`, drive `_speak_loop_once()` a few times and assert a spoken line contains `"Last: The voice history is available."` (the digest idiom of `test_codex_target_uses_digest_even_when_claude_speaks_and_is_globally_selected` :243-245 — mirror its exact wording after running it). Rename `test_native_voice_manual_catchup_digests_unheard_history`. `test_codex_target_uses_digest_even_when_claude_speaks_and_is_globally_selected` (:223-245) STAYS (it IS the post-1a contract; drop its `model=` kwargs). `test_catchup_captures_target_source_model_before_worker_and_later_focus_change` (:247-278) → rename `…_target_source_before_worker…`, drop `model=` kwargs and the `calls[0].model == "opus"` clause; its purpose — the source captured at press is the one handed to the selector — survives on `calls == [captured]` and `daemon._catchup["source"] is captured`.
- `tests/test_codex_coordinator.py` — 14 model-provenance tests DELETED: `test_native_hook_models_populate_both_contexts_without_inventing_a_turn` (:696), `test_current_turn_model_metadata_updates_both_contexts_and_old_turns_cannot_revert` (:710), `test_duplicate_submit_does_not_reseed_stale_bootstrap_model` (:729), `test_no_observed_model_keeps_both_contexts_unknown` (:741), `test_session_start_model_survives_older_bootstrap_metadata` (:749), `test_model_and_capture_publish_together_after_history_staging` (:760), `test_new_attachment_bootstrap_model_replaces_previous_turn_model` (:785), `test_model_precedence_tracks_attachment_and_turn_provenance` (:800), `test_pending_sessionstart_model_is_bound_to_its_supplied_turn` (:819), `test_timed_out_sessionstart_cannot_publish_pending_model_provenance` (:828), `test_same_turn_replacement_refreshes_model_without_repeating_submit` (:850), `test_attachment_restore_rejects_relative_auth_root` (:1325), `test_sessionstart_matching_turn_model_precedes_older_bootstrap` (:1333), `test_sessionstart_model_rejects_old_turn_and_accepts_current_session_observation` (:1341). Edited: `test_sessionstart_adopts_preboundary_turn_metadata_only` (:225-237) drops the two `context` lines (its bootstrap-boundary assertions `texts == ['Fresh included.']` / `current_turn == 1` stay); `test_native_lifecycle_without_turn_and_relative_auth_root_rejection` (:876-886) loses the relative-auth-root half (:878-880) and is renamed `test_native_lifecycle_without_turn`; `test_coordinator_context_and_attachment_snapshots_are_immutable` (:975-981) keeps only the `Attachment` half; every `daemon.codex.source_context(KEY) is None` oracle (:318, :394, :550, :693, :1108, :1417) → `KEY not in daemon.codex._attachments`; `:1027` (`is not None`) → `KEY in daemon.codex._attachments`; `:1371` (`.native_session_id == SID`) → `daemon.codex._attachments[KEY].reader.native == SID`.
- `tests/test_persistence.py` — `test_native_observed_model_restores_inactive_and_coherent` (:900-927), `test_pending_session_model_restore_requires_same_attachment_provenance` (:930-957), `test_invalid_pending_model_provenance_rejects_entire_restore` (:960-978), `test_unknown_turnless_native_model_survives_inactive_restore` (:981-996), `test_restore_rejects_pending_model_without_a_pending_observation` (:999-1020) DELETED. `test_source_v1_migration_preserves_pile_frontier_stop_number_and_unknown_orphan` (:593) expected source dict loses `"model": None`; `test_source_v2_round_trip_adopts_into_injected_manager_without_terminal_claim` (:611, :622-623) drops `model="unsupported-future"` and the model element of the tuple; `test_source_malformed_v2_restores_none_of_candidate_state` (:633-638) loses its `{"agent": "codex", "native_session_id": SOURCE_NATIVE_ID, "model": 42}` param (a model of 42 is no longer malformed — it is ignored). `test_codex_restore_inactive_atomic_cursor_history_and_backlog_activation` (:741, review correction — missed by the first draft): `dst.codex.source_context(KEY).transcript_path == str(p)` → `dst.codex._attachments[KEY].reader.path == str(p)` (same fact, read off the attachment the context was built from).
- `tests/test_sessions.py` — `test_source_new_binding_records_without_claiming_voice_or_terminal` (:455-467): drop `model="first"` and `:465`; `test_source_unknown_is_unknown_and_returned_values_cannot_mutate_binding` (:470-487): the tuple at :477 loses `value.model`/`None`, and :479-487 (the model-rebind half) goes — the FrozenInstanceError half stays; `test_source_rejects_bad_metadata_before_any_roster_mutation` (:497-508): drop the `model` column and the `("codex", NATIVE_ID, 42)` row.
- `tests/test_daemon_dispatch.py` — `:82` and `:86` (`"model": "gpt-6-astra"` / `.model ==` assert) removed from `test_source_first_foreground_uses_internal_key_without_changing_wire_message`; `:131` (`{"agent": "codex", "session": NATIVE_ID, "model": 42}` param) removed from `test_source_invalid_ingress_does_not_change_context_quarantine_or_state`.
- `tests/test_hooks_entry.py` — `test_claude_source_metadata_including_first_foreground` (:393-398) drops `'model': 'opus'` and the `m.get('model') == 'opus'` clause; `test_native_attachment_preserves_terminal_context_and_default_auth_home` (:420-432) drops the `codex_home` assert (:429) and is renamed `…_terminal_context`; `test_native_default_auth_home_uses_shared_isolated_path` (:437-451) and `test_native_explicit_auth_home_is_absolute_and_frozen` (:454-460) DELETED.
- `tests/test_paths.py` — `test_default_codex_home_is_under_home` (:134-152) DELETED.
- `tests/test_sonari_hook_bin.py:189-209` — the `assert msg['attachment']['codex_home'] == …` line removed from `test_codex_explicit_route_preserves_payload_and_capture` (the `'CODEX_HOME': str(tmp_path / 'codex')` env entry it passes at :198 is then inert — remove it too; keep `'CLAUDE_CODE': '1'`, which pins that inherited Claude variables do not change the route).

**Failing tests first:**
- `tests/test_summarizer.py` (extend): `test_codex_narrator_module_is_gone` — `with pytest.raises(ImportError): importlib.import_module("sonari.codex_summarizer")`. Red at base.
- `tests/test_summarizer.py` (extend): `test_codex_source_always_takes_the_digest_path` — `select_summarizer({"summarizer": "claude", "summary_model": "haiku"}, source=SessionSource(agent="codex"), which=lambda n: "/c") is None`, and `inspect.signature(select_summarizer).parameters` has no `codex_context`. Red at base (`TypeError`-free but the first assert is green at base when `source.model` is None — so the SECOND assert is the red one; keep both in one test).
- `tests/test_sessions.py` (extend): `test_session_source_carries_no_model` — `assert "model" not in asdict(SessionSource())` and `bind_source("codex", NATIVE_ID, model="x")` raises `TypeError`. Red at base.
- `tests/test_hooks_entry.py` (extend): `test_codex_envelope_carries_no_auth_root` — `"codex_home" not in codex_envelope("Stop", {})["attachment"]`, and `not hasattr(paths, "DEFAULT_CODEX_HOME")`. Red at base.
- `tests/test_codex_coordinator.py` (extend): `test_submit_hook_accepts_an_envelope_without_an_auth_root` — `message = hook(p); message['attachment'].pop('codex_home', None); assert 'codex_home' not in message['attachment']; assert daemon._handle_message_guarded(message) == {'ok': True}`. Red at base (`submit_hook:111-113` rejects a home-less envelope with the fallback). In the same task `tests/test_codex_reader.py:19-23`'s `capture()` helper drops its `codex_home=str(path.parent)` key, so after the change every existing hook test also sends a home-less envelope.

**Minimal change (do it in three green steps inside the one commit — narrator, then `codex_home`, then model — because the model step alone rewrites ~25 tests across 6 files):**
1. `git rm src/sonari/codex_summarizer.py tests/test_codex_summarizer.py`.
2. `summarizer.py:153-173` → `def select_summarizer(config, *, source=None, which=_default_which, popen=subprocess.Popen)`; body: `mode == "off" or source is None → None`; `source.agent != "claude" → None`; Claude branch unchanged. Docstring: "Select only the caught-up source's adapter; unknown and Codex sources use the digest. A global Claude preference never authorizes sending another harness's transcript to Claude."
3. `host.py:1072-1080` → `return select_summarizer(self.config, source=source)` (drop the two `coordinator`/`context` lines).
4. `codex.py`: delete `SourceContext` (:29-34), `source_context` (:558-564), `Attachment.codex_home` (:43), the `codex_home` check in `submit_hook` (:111-113), the `codex_home=` kwargs at :210/:243, the `codex_home=` snapshot field (:573), the `home` validation (:592-594); delete `session_model_pending`/`session_model_turn_id` (:48-49, :286-287, :502-503, :574-575, :595-602); delete the hook-model block (:274-285 — keep `current = mapper.current_turn_id` only if still used; it is not → drop), the `model=model` kwarg (:300), `_seed_metadata`'s model half (:340-341, :345-350 — keep the signature `(attachment, mapper, turn)` and the :342-344 replay loop), `_commit`'s `model` parameter and the observed-model/`record.source` lines (:418, :495-499, :509 — `record = host.sessions._sessions[key]` at :497 is then unused → drop). `_string` import stays only if still used (`_map_records` does not use it; `submit_hook` does not) → check with grep and drop if unused. **`import os` (:10) likewise:** its only users are `:112` and `:593`, both deleted here → drop it (Task 7 re-adds it for its `os.path.isabs` placeholder check). **`:288` `staged = replace(staged, mapper=mapper)` STAYS** — it is the load-bearing publication of the hook-mapped mapper, not part of the model block around it (only `:274-287` go).
5. `hooks_entry.py:168-169` delete the `codex_home` entry (keep `term_program`/`iterm_session_id`/`tty`); `:153-154` delete the model stamping. `paths.py:55-57` delete (comment included). `tests/_isolation.py:281` delete the repoint (and its comment line :280).
6. `sessions.py`: `SessionSource` loses `model`; `_validate_source(agent, native_session_id)`; `bind_source(self, agent, native_session_id, *, cwd=None, legacy_exists=False)`; `:145` dropped; `load_state` :462 `model=` dropped, :465-466 dropped, :471 `_validate_source(source.agent, source.native_session_id)`. `host.py:1008` → `cwd=msg.get("cwd"),` only.
7. Tests: the deletions/edits in the list above; `tests/test_codex_reader.py:19-23` `capture()` drops `codex_home=str(path.parent)`.
8. Docs: `README.md:21-23` → "Sonari stores and speaks session output on your own Mac, with no Sonari servers, telemetry, or analytics. Optional catch-up on a Claude Code session sends the selected session slice through your own `claude` CLI using your existing subscription login; Codex sessions use a local digest."; `README.md:15` → "Catch-up summarizes a Claude Code session via your own logged-in `claude` CLI (no separate API key) and falls back to a plain last-line digest when the summary is unavailable; Codex sessions always get the digest."; `:35-37` → "- Claude Code 2.1.162 or newer, or Codex CLI with native hooks and plugins." (drop the two narrator lines); `:94-99` → one paragraph: "Catch-up on a Codex session speaks the local last-line digest; no Codex CLI is invoked and no Codex credentials are read. `summarizer` and `summary_model` configure Claude summaries only. Codex desktop and generic headless stream capture are not covered."; `PRIVACY.md:14-19` → "Optional catch-up on a Claude Code session sends the selected session slice through your own `claude` CLI using your subscription login; Anthropic processes that request under its own terms and privacy policy. Codex sessions use a local digest: no Codex CLI is invoked and no Codex credentials are read. An explicit `summarizer: off` uses the local digest for every session." (keep "Sonari does not use separate metered API keys for catch-up.").
9. `TEST-MAP.md`: delete row :141 (`test_codex_summarizer.py`); row :139 count → measured (net −1 narrator selection +2 pins; the row says 21 while the file has 26 `def test_` at base — see Shared recipe); row :173 (`test_paths.py`) → measured (net −1); add the wave-2 section (see Final gate).

**Tamper audit (required in the report):** every deleted test above pinned the narrator, its auth root or `SessionSource.model` — surfaces that no longer exist. The surviving contract "a Codex source never reaches Claude" is `test_selector_never_routes_codex_or_unknown_to_claude` (kept) + the new `test_codex_source_always_takes_the_digest_path`; "the source captured at press is what the selector sees" survives in the renamed `test_catchup_captures_target_source_before_worker…`; "voice-suppressed output still reaches a manual catch-up" survives in the rewritten `test_native_voice_manual_catchup_digests_unheard_history` (digest instead of narrator); the mapper-level model key is still pinned by `tests/test_codex_adapter.py` (untouched: `test_turn_context_default_mode_and_model_survive_snapshot_restore`).

**Files:** `src/sonari/codex_summarizer.py` (deleted), `src/sonari/summarizer.py`, `src/sonari/daemon/host.py`, `src/sonari/daemon/codex.py`, `src/sonari/hooks_entry.py`, `src/sonari/paths.py`, `src/sonari/sessions.py`, `README.md`, `PRIVACY.md`, `TEST-MAP.md`, `tests/test_codex_summarizer.py` (deleted), `tests/_isolation.py`, `tests/test_summarizer.py`, `tests/test_catchup_press.py`, `tests/test_codex_coordinator.py`, `tests/test_codex_reader.py`, `tests/test_persistence.py`, `tests/test_sessions.py`, `tests/test_daemon_dispatch.py`, `tests/test_hooks_entry.py`, `tests/test_paths.py`, `tests/test_sonari_hook_bin.py`.

**Expected net:** ≈ −251 (narrator) −75 (codex.py) −20 (summarizer/host/sessions/hooks_entry/paths) −10 docs / ≈ −378 (`test_codex_summarizer.py`) −420 (other tests) +35 (new pins) ≈ **−1,100**. Collected cases ≈ −59 (−49 narrator, −14 coordinator, −5 persistence, −1 catch-up press (one deleted, one rewritten), −1 summarizer, −2 hooks_entry, −1 paths, −1 persistence param, −1 dispatch param, −1 sessions row, +5 pins; the ±: parametrized counts).

**TEST-MAP decision:** EXTEND `tests/test_summarizer.py` (TEST-MAP:139, the selector's owner), `tests/test_sessions.py` (:169), `tests/test_hooks_entry.py` (:198), `tests/test_codex_coordinator.py` (narrative owner, :694-705). `tests/test_codex_summarizer.py` is deleted WITH its source — a file whose only subject is gone has no surviving owner to fold into. No new file.

**Verify:** recipe on `tests/test_summarizer.py tests/test_catchup_press.py tests/test_codex_coordinator.py tests/test_codex_reader.py tests/test_persistence.py tests/test_sessions.py tests/test_daemon_dispatch.py tests/test_hooks_entry.py tests/test_paths.py tests/test_sonari_hook_bin.py tests/test_subprocess_runner.py tests/test_privacy_doc.py tests/test_docs_sync.py tests/test_cli_doctor.py tests/test_codex_setup.py tests/test_no_independent_home_derivation.py tests/test_isolation_helper.py`; red-probe; `grep -rn "codex_summarizer\|CodexCliSummarizer\|SourceContext\|source_context\|codex_context\|codex_home\|DEFAULT_CODEX_HOME\|session_model" src bin hooks tests` → only the new absence pins' own strings (`test_codex_narrator_module_is_gone`'s import string, `test_codex_envelope_carries_no_auth_root`'s two names, the coordinator pin's `pop('codex_home'…)`); `grep -rn "\.model\b\|model=" src/sonari --include=*.py | grep -v "summary_model\|adapters/codex.py\|codex_reader.py\|kokoro_provision.py\|summarizer.py:1[01][0-9]"` → 0; `grep -n "0.153\|narrator\|auth root\|that session's coding-agent" README.md PRIVACY.md` → 0; `git diff HEAD -- hooks/codex.json .codex-plugin src/sonari/adapters/codex.py src/sonari/daemon/codex_reader.py` → empty; `scripts/gen_docs.py --check`.

**Commit:** `chore(codex): remove the inert catch-up narrator and its model/auth-root plumbing`

---

### Task 2 — 1b: delete the legacy 0.13.0/0.13.1 snapshot recovery and the never-read `legacy_history` flag

**Current (8a66357):**
- `src/sonari/daemon/codex.py:211-230` — inside `_step`'s same-identity reactivation branch: `job.historical = not previous.active` (:211, STAYS), then `if not previous.active:` (:212) … "Older snapshots consumed turn_context without retaining these flags. Recover only unknown metadata at the saved scan" (:218-220) — re-reads the file at `size=previous.reader.scan` via `RolloutReader.attach` (:221-222), clones the mapper and back-fills `realtime_active`/`approvals_reviewer` for the current turn (:223-229), `attachment = replace(attachment, mapper=mapper)` (:230). It serves only snapshots written by 0.13.0/0.13.1 (2026-09-08 → 09-11); every snapshot since retains both flags per turn. Delete :212-230.
- `legacy_history` — written and validated, never read: `src/sonari/sessions.py:11` (docstring), `:14` (field), `:143-144` (computed in `bind_source`), `:462-464` (`load_state` reads it and rejects a non-bool), `:468` (the unknown-source contradiction check uses `not source.legacy_history`). `grep -rn legacy_history src/` at 8a66357 → sessions.py only. **Keep** `bind_source`'s `legacy_exists` parameter and the key choice at `:136` (`elif raw is not None or (agent == "codex" and not legacy_exists): key = namespace`) — that is the live raw-UUID binding path that carries Claude traffic; only the FIELD computed from it goes.

Tests at 8a66357 that pin the deleted surface:
- `tests/test_persistence.py`: `test_native_voice_inactive_restore_recovers_current_context_without_replay` (:754-808; params `legacy` × `outside_window`) → the `outside_window` axis exists only to bound the recovery; drop it and rewrite the final expectation: for `legacy=True` the flags stay unknown so the fresh prose IS queued (`automatic == ['After activation.', 'Voice fallback.']`), for `legacy=False` the retained flag suppresses it (`[]`) — rename `…_keeps_persisted_voice_flag_and_never_recovers_legacy_flags`. Its in-test comment at `:796-798` ("# red-probe: characterization for legacy + outside_window. Bounded recovery cannot invent missing metadata…") describes the retired recovery and carries the file-wide red-probe token: replace it with plain prose WITHOUT the token, e.g. "# A legacy snapshot's flags stay unknown (no recovery since trim wave 2), so normal speech applies; new snapshots retain the flag." (review correction — the rule allows the marker only in `test_answerability.py`; `:692` stays, it is outside this wave). `test_native_voice_restore_does_not_regress_to_delayed_hook_watermark` (:810-855): drop the `legacy` param (the `legacy=True` row asserts the recovered flag at :846); keep both `(old_flag, new_flag)` rows. `test_native_reviewer_inactive_restore_recovers_consumed_policy` (:1035-1065): drop the `legacy` param and rename `…_keeps_persisted_reviewer_policy`. `test_native_reviewer_restore_uses_saved_scan_and_preserves_known_voice` (:1068-1104): drop the `legacy` param. `test_native_restore_recovers_one_unknown_field_without_overwriting_other_known_policy` (:1107-1139, 4 params) DELETED — its whole subject is the per-field recovery. `test_source_v1_migration_preserves_pile_frontier_stop_number_and_unknown_orphan` (:593): expected source dict loses `"legacy_history": True`. `test_source_v2_round_trip_adopts_into_injected_manager_without_terminal_claim` (:622-623): the tuple loses `source.legacy_history`/`False`. `test_source_malformed_v2_restores_none_of_candidate_state` (:634, :638): the two `legacy_history` params (`"yes"`, and `{"agent": None, "legacy_history": False}`) are removed — without the field those rows are VALID (unknown keys are ignored) and the test would otherwise go red for the wrong reason.
- `tests/test_sessions.py`: `:443-444` and `:448` (`legacy_history` asserts in `test_source_exact_legacy_adoption_is_symmetric_and_collision_isolated`, :437-452 — keep the test, drop the field from its tuple and the `is False` line), `:464` (in `test_source_new_binding_records_…`, :457), `:477` (tuple element in `test_source_unknown_is_unknown_…`, :471), `:491-494` (`test_source_orphan_history_adoption_keeps_raw_key` asserts `legacy_history is True` → keep the test, assert only the key).
- `tests/test_daemon_dispatch.py:123` — `assert daemon.sessions.source(NATIVE_ID).legacy_history is True` → delete the line (the test's binding assertions stay).
- `tests/test_codex_coordinator.py` — the `legacy` matrices live in `test_persistence.py`; no coordinator test pins the block (checked: no `Older snapshots`/`realtime_active`+restore test there).

**Failing tests first:**
- `tests/test_persistence.py` (extend): `test_legacy_snapshot_flags_stay_unknown_after_activation` — build a snapshot as the existing legacy rows do (pop `realtime_active` and `approvals_reviewer` from every mapper turn and every reader metadata record, while the FILE carries `voice_context(True)` + `reviewer_context('auto_review')` for the current turn), restore into `dst`, send `hook(p)`; assert `dst.codex.snapshot()[KEY]['mapper']['turns'][TURN]['realtime_active'] is None` and `['approvals_reviewer'] is None`, then append `native_response('Fresh.')` + `_poll_one()` → `'Fresh.'` IS queued, and a `PermissionRequest` hook registers a pending decision (`KEY in dst._pending_decisions`). Red at base on all three (the recovery fills `True`/`'auto_review'`).
- `tests/test_sessions.py` (extend): `test_session_source_carries_no_legacy_history` — `"legacy_history" not in asdict(SessionSource())`; `SessionManager().load_state({NATIVE_ID: {"folder": "x", "number": 1, "source": {"agent": None, "native_session_id": None, "legacy_history": "yes"}}})` does NOT raise (the key is ignored). Red at base.

**Minimal change:**
1. `codex.py:212-230` deleted (`:211` stays).
2. `sessions.py`: `:11` docstring → "Explicit harness binding."; `:14` deleted; `:143-144` deleted; `:462` → `SessionSource(agent=value.get("agent"), native_session_id=value.get("native_session_id"))`; `:463-464` deleted; `:468` → `if source.native_session_id is not None:`.
3. Tests per the list above + the two new pins.
4. `TEST-MAP.md`: the 2026-09-11 "Native voice automatic prose policy" (:15-23), "Native automatic approval ownership" (:966-991) and "Approval restore follow-up" (:993-999) paragraphs describe the recovery as live — append one line to each: "(Recovery of 0.13.0/0.13.1 snapshots retired in trim wave 2; the `legacy` rows are gone.)"

**Tamper audit:** the four `legacy=True` rows and the 4-case per-field test pinned the recovery of flags that 0.13.0/0.13.1 did not persist; the retired behaviour is replaced by the explicit "stays unknown" pin. The `legacy=False` rows (persisted flags are authoritative and survive a delayed hook's older watermark) are kept byte-for-byte except for the dropped parameter. `legacy_history` was never read (`grep` evidence above), so no behavioural assertion is lost — only the field's round-trip pins.

**Files:** `src/sonari/daemon/codex.py`, `src/sonari/sessions.py`, `tests/test_persistence.py`, `tests/test_sessions.py`, `tests/test_daemon_dispatch.py`, `TEST-MAP.md`.

**Expected net:** −19 (codex.py) −6 (sessions.py) / ≈ −70 tests +45 pins ≈ **−50**. Collected cases ≈ −10 (−4 per-field, −4 legacy rows, −2 persistence params, +2 pins).

**TEST-MAP decision:** EXTEND `tests/test_persistence.py` (TEST-MAP:170) and `tests/test_sessions.py` (:169). No new file.

**Verify:** recipe on `tests/test_persistence.py tests/test_sessions.py tests/test_daemon_dispatch.py tests/test_codex_coordinator.py tests/test_codex_reader.py`; red-probe; `grep -rn "legacy_history\|Older snapshots" src tests` → only the new absence pin's strings; `git diff HEAD -- src/sonari/adapters/codex.py src/sonari/daemon/codex_reader.py` → empty.

**Commit:** `chore(codex): drop the 0.13.x snapshot recovery and the unread legacy_history flag`

---

### Task 3 — 1c: delete the dead `CODEX_HOOK` registry path

**Current (8a66357):**
- `src/sonari/daemon/host.py:1012-1015` — `SpeechDaemon._apply_codex_message(self, msg)`: `grep -rn _apply_codex_message src tests` → the definition only. Dead.
- `src/sonari/daemon/host.py:1017-1019` — `handle_message`: `if msg.get("type") == MsgType.CODEX_HOOK: return dispatch(self._ctx, msg)` → reaches `on_codex_hook`.
- `src/sonari/daemon/codex.py:76-80` — `@handler(MsgType.CODEX_HOOK) def on_codex_hook(ctx, msg): return {'__codex_work__': msg}` (the sentinel), and the `handler` import at `:17` (its only use).
- `src/sonari/daemon/host.py:1869-1870` — `_handle_message_guarded` consumes the sentinel: `if isinstance(result, dict) and "__codex_work__" in result: result = self.codex.submit_hook(result["__codex_work__"])`. Since `57cd213` the socket path at `:1854-1856` hands `CODEX_HOOK` straight to `self.codex.submit_hook(msg)` BEFORE `handle_message`, so the sentinel never fires from the socket; no in-tree caller sends `CODEX_HOOK` through `handle_message` (grep: `tests/` only build it via `_handle_message_guarded`/`submit_hook`). The `:1866-1867` fail-closed reply for a raising `CODEX_HOOK` STAYS (it guards the socket path).
- **CAUTION (binding):** wave 1's `UNROUTED = frozenset({MsgType.CODEX_HOOK})` exemption (`src/sonari/daemon/__init__.py:8-19`) and its pin `tests/test_daemon_registry.py::test_unrouted_exemption_is_exactly_codex_hook` (:138-142) STAY. After this task `codex_hook` has NO handler anywhere, so the exemption's comment (`__init__.py:11-16`: "daemon/codex.py — which holds its @handler — is imported lazily…") and the registry test's docstring (`:146-150`: "whether its lazily-imported handler is registered depends on whether an earlier test built a SpeechDaemon") become FALSE and are reworded. Wave 1's rule "no test may assert CODEX_HOOK's presence or absence in HANDLERS" was about suite-order dependence; after this task absence is order-independent, so the absence pin below is legal — but red at base only if the test constructs a daemon first (that import is what registers the handler today; verified in a fresh interpreter at 8a66357: `unhandled at import: ['codex_hook']`, `after codex import: []`).
- `MsgType.CODEX_HOOK` (`protocol.py:10`) and `tests/test_protocol.py`'s SPEC entries (`:57`, `:105`) STAY — it is a live wire type.

**Failing tests first:**
- `tests/test_daemon_registry.py` (extend): `test_codex_hook_has_no_registry_handler_even_after_a_daemon_is_built` — `from tests.daemon_helpers import make_daemon; make_daemon(foreground=None)` (imports `daemon/codex.py`), then `import sonari.daemon.registry as reg; assert MsgType.CODEX_HOOK not in reg.HANDLERS`. Red at base.
- `tests/test_codex_coordinator.py` (extend): `test_handle_message_never_routes_a_codex_hook_to_the_coordinator` — monkeypatch `daemon.codex.submit_hook` to record; `with daemon._state.transaction(): result = daemon.handle_message(hook(rollout(tmp_path)))`; assert `result is None` and nothing recorded; `assert not hasattr(daemon, "_apply_codex_message")`. Red at base (returns `{'__codex_work__': …}`; the attribute exists). (Why it is safe after the cut: `_normalize_source` returns a `codex_hook` message unchanged — its type is not in `_SOURCE_MESSAGES` — and `dispatch` falls to `registry._ignore`.)

**Minimal change:**
1. `host.py`: delete `:1012-1015`, `:1018-1019`, `:1869-1870`.
2. `codex.py`: delete `:76-80` and the `handler` import (`:17`).
3. `daemon/__init__.py:10-16` comment → "UNROUTED: types the completeness check must NOT demand a handler for. CODEX_HOOK has no registry handler at all: the socket path (host._handle_message_guarded) hands it straight to the Codex coordinator, which validates and schedules it off the registry. Pinned by tests/test_daemon_registry.py::test_unrouted_exemption_is_exactly_codex_hook and ::test_codex_hook_has_no_registry_handler_even_after_a_daemon_is_built."
4. `tests/test_daemon_registry.py:146-150` docstring → "(CODEX_HOOK is exempt: it has no registry handler; see the absence pin below.)"

**Tamper audit:** no pre-existing test is deleted. The wave-1 docstring/comment rewording records a fact change, not a weakened assertion.

**Files:** `src/sonari/daemon/host.py`, `src/sonari/daemon/codex.py`, `src/sonari/daemon/__init__.py`, `tests/test_daemon_registry.py`, `tests/test_codex_coordinator.py`, `TEST-MAP.md` (row :215: "with the explicit `UNROUTED = {CODEX_HOOK}` exemption" → add "(no handler exists for it since trim wave 2)").

**Expected net:** −13 src / +18 tests ≈ **+5**. Collected cases +2.

**TEST-MAP decision:** EXTEND `tests/test_daemon_registry.py` (TEST-MAP:209) and `tests/test_codex_coordinator.py`. No new file.

**Verify:** recipe on `tests/test_daemon_registry.py tests/test_protocol.py tests/test_daemon_package.py tests/test_codex_coordinator.py tests/test_daemon_dispatch.py tests/test_daemon_conn.py tests/test_daemon_server.py`; red-probe; `grep -rn "__codex_work__\|on_codex_hook\|_apply_codex_message" src tests` → only the new pin's `hasattr` string; `python -c "import sonari.daemon"` under the recipe env (import-time completeness assert must pass).

**Commit:** `chore(codex): delete the unreachable CODEX_HOOK registry path`

---

## Batch B2 — concurrency and the hook gate (1d, 1e)

### Task 4 — 1d: the Codex worker sleeps when nothing is attached

**Current (8a66357):** `src/sonari/daemon/codex.py:136-172` `_run()`: after each job (or none) it calls `self._poll_one()` (:169) and then, under `_condition`, `if not self._jobs and not self._stopping: self._condition.wait(POLL_INTERVAL)` (:170-172) — a 25 ms timed wait FOREVER once the thread exists (it is started lazily by the first `submit_hook`, `:119-121`, and never exits except on `stop()`). `_poll_one()` (:378-402) takes `_condition` (:379-381) then `host._lock` (:384-389) and returns at once when no attachment is `active` (:385-387) — so an attachment-less daemon still wakes 40×/s and takes the host lock each time (audit "Runtime"). `stop()` (:623-638) sets `_stopping` and `notify_all()` under `_condition` (:633) — already correct for an untimed wait. `remove_session()` (:605-621) is called UNDER the host lock (lifecycle) and takes `_condition` inside → the lock order is **host._lock → _condition**, never the reverse; `_poll_one` obeys it by releasing `_condition` before `host._lock`.

Attachments become `active` ONLY on the worker thread (`_step` :210/:242 publish via `_commit` :510) and inactive on the worker (`_degrade` :182), under the host lock from lifecycle (`remove_session` :607), at restore (inactive candidates, `host.py:1975`) and in `stop()`. So "attachment activation must wake it" is satisfied by re-evaluating after every job — the worker is the activator. `submit_hook` already `notify()`s (:122).

Existing pins that STAY untouched: `test_idle_worker_does_not_spin_when_no_hooks_or_file_changes` (`tests/test_codex_coordinator.py:1197-1207`: `< 20` polls in 0.1 s WITH an active attachment — this is the pin that the attached-state 25 ms shape is unchanged, the open owner question), `test_idle_polling_visits_every_native_attachment` (:1067-1082), `test_coordinator_stop_terminates_worker_and_retains_inactive_context` (:1022-1028 — NOTE (review correction): it stops right after an ACTIVE attach, i.e. from the 25 ms TIMED wait, so it does NOT prove `stop()` wakes an untimed wait; the new test's last phase below does), `test_shutdown_releases_captured_permission_and_lazy_worker` (:585-595).

**Failing test first** (extend `tests/test_codex_coordinator.py`, drives the REAL worker thread):

```python
@pytest.mark.parametrize('how', ['session_end', 'degraded'])
def test_worker_sleeps_without_an_active_attachment_wakes_on_a_hook_and_stops_promptly(daemon, tmp_path, monkeypatch, how):
    calls = []
    poll = daemon.codex._poll_one
    monkeypatch.setattr(daemon.codex, '_poll_one', lambda: calls.append(time.monotonic()) or poll())
    p = rollout(tmp_path)
    assert daemon._handle_message_guarded(hook(p)) == {'ok': True}
    if how == 'session_end':
        assert daemon._handle_message_guarded(hook(p, 'SessionEnd')) == {'ok': True}
    else:
        p.write_bytes(line({'type': 'session_meta', 'payload': {'id': TURN2}}))      # header mismatch -> inactive
        assert daemon._handle_message_guarded(hook(p, 'SessionStart')) == {'ok': False}
    time.sleep(.05); calls.clear()        # the reply lands BEFORE the post-job poll (:166 then :169): let that one tick settle
    time.sleep(.2)
    assert calls == [], 'the worker polled with nothing attached'      # red at base: ~8 polls
    if how == 'degraded':
        p.write_bytes(line({'type': 'session_meta', 'payload': {'id': SID}}))
    assert daemon._handle_message_guarded(hook(p, turn=TURN2)) == {'ok': True}   # a hook wakes it (an unwoken worker times out at 2 s -> {'ok': False})
    wait_for(lambda: calls)               # the reply lands before the post-job poll (:166 then :169): never a bare assert here
    # Back to the SLEEPING state, then stop from inside the UNTIMED wait: this is the
    # phase that dies (join times out) if stop() ever stops notifying under _condition.
    assert daemon._handle_message_guarded(hook(p, 'SessionEnd', turn=TURN2)) == {'ok': True}
    time.sleep(.05); calls.clear()
    time.sleep(.1)
    assert calls == [], 'the worker did not return to its untimed sleep'
    daemon.codex.stop(); daemon.codex.join(.5)
    assert not daemon.codex._thread.is_alive(), 'stop() did not wake the untimed wait'
```

Red at base: `calls == []` fails (4–8 polls in 200 ms). The stop-from-sleep phase is green at base (a timed wait also observes `_stopping`); its teeth are the mutation "drop `notify_all()` from `stop()`" against the NEW untimed wait — name it in the report as the shutdown-cannot-hang pin. (Review correction: the first draft stopped only after the wake hook re-activated the attachment, i.e. from a TIMED wait, so no test exercised `stop()` from the untimed one.) The `degraded` row keeps its meaning after 1g (the reply for a degraded non-permission hook stays `{'ok': False}` — see Task 7).

**Minimal change** (`codex.py:169-172`):

```python
            self._poll_one()
            with self.host._lock:
                attached = any(a.active for a in self._attachments.values())
            with self._condition:
                if not self._jobs and not self._stopping:
                    # Nothing attached: sleep until a hook or stop() notifies.
                    # Attached: the 25 ms poll (shape unchanged — an open owner question).
                    self._condition.wait(POLL_INTERVAL if attached else None)
```

Binding rule in the task: the `host._lock` read happens OUTSIDE `_condition` and is released before `_condition` is taken — `remove_session` nests the other way (host lock → `_condition`), so nesting `host._lock` inside `_condition` would deadlock. Add one sentence to the module docstring (`:1-5`): "The worker waits untimed while no attachment is active; submit_hook and stop notify it."

**Files:** `src/sonari/daemon/codex.py`, `tests/test_codex_coordinator.py`.

**Expected net:** +4 src / +29 tests ≈ **+33**. Collected cases +2.

**TEST-MAP decision:** EXTEND `tests/test_codex_coordinator.py` ("drives the actual lazy worker through guarded hooks", TEST-MAP:698). No new file.

**Verify:** recipe on `tests/test_codex_coordinator.py tests/test_persistence.py tests/test_catchup_press.py tests/test_daemon_stop.py tests/test_daemon_run.py` — run `tests/test_codex_coordinator.py` three times (timing-sensitive file); red-probe; `git diff HEAD -- src/sonari/adapters/codex.py src/sonari/daemon/codex_reader.py` → empty.

**Commit:** `perf(codex): sleep the worker while no attachment is active`

---

### Task 5 — 1e: only Codex hooks run the capability ping

**Current (8a66357):**
- `bin/sonari-hook:109-110` — `if not client.supports_hooks(agent): return` runs for EVERY hook, Claude included: one extra socket exchange per Claude hook (~3 ms, audit "Runtime"), and a daemon that answers without `session_source` (or not within 0.5 s) silently drops ALL Claude speech — the version-drift cue never fires because `SESSION_START` is never sent (audit silent-failure #1). The docstring `:5` says "Capture native watermarks before daemon contact, then require source capabilities."
- `src/sonari/client.py:106-117` `supports_hooks(agent="claude", *, timeout=0.5)` STAYS — `src/sonari/cli/install.py:154` (`wait_for_daemon`) and `tests/test_client_send.py:97-105,152-181`, `tests/test_install_summary.py` use it.
- Tests: `tests/test_sonari_hook_bin.py::test_codex_incompatible_daemon_sends_no_typed_event` (:221-226; `SONARI_FAKE_OLD=1` → the fake client's `supports_hooks` (`tests/_fakeclient/sonari/client.py:62-63`) answers False → no send) is the Codex pin and STAYS. `test_codex_watermark_precedes_daemon_start_and_waits_for_ack` (:229) and `test_codex_permission_native_stdout` (:250) monkeypatch `supports_hooks` to True — unaffected.

**Failing test first** (extend `tests/test_sonari_hook_bin.py`): `test_claude_hook_sends_without_a_capability_ping` — `_run("Stop", b'{"session_id": "s1"}', {"SONARI_FAKE_SENT_LOG": str(log), "SONARI_FAKE_OLD": "1"})`; assert `res.returncode == 0`, `log.exists()` and the one logged message is `{"type": "earcon", "kind": "turn_done", …}`. Red at base (the gate returns before any send; no log file).

**Minimal change:** `bin/sonari-hook:109` → `if agent == "codex" and not client.supports_hooks(agent):` with a two-line comment ("Only a native Codex hook needs the typed-source capabilities; a Claude hook sends as it did before 0.13 — a daemon too old to understand it answers with its own version-drift cue, which this ping used to silence."); `:5` docstring → "Codex hooks capture native watermarks before daemon contact, then require source capabilities; Claude hooks send directly."

**Tamper audit:** nothing deleted.

**Files:** `bin/sonari-hook`, `tests/test_sonari_hook_bin.py`, `TEST-MAP.md` (row :200 count 19 → 20).

**Expected net:** +2 src / +10 tests ≈ **+12**. Collected cases +1.

**TEST-MAP decision:** EXTEND `tests/test_sonari_hook_bin.py` (TEST-MAP:200, the subprocess owner of `bin/sonari-hook`). No new file.

**Verify:** recipe on `tests/test_sonari_hook_bin.py tests/test_hook_install_gate.py tests/test_hooks_async.py tests/test_client_send.py tests/test_install_summary.py`; red-probe.

**Commit:** `fix(hook): ping for capabilities only on Codex hooks`

---

## Batch B3 — robustness (1f, 1g)

### Task 6 — 1f: restore drops one bad row alone instead of booting empty

**Current (8a66357):** `src/sonari/daemon/host.py:1926-1987` `_restore_state()`: Phase 1 (:1952-1969) builds `new_history` (:1954-1955), `new_streams` (:1957-1961), `new_sessions.load_state(roster)` (:1963-1964) and `new_codex = self.codex.restore_candidates(codex_data, new_sessions, new_history)` (:1966); ANY raise → the outer `except Exception` (:1976) prints `sonari[restore]: state restore failed, booting empty` (:1983) and leaves the daemon EMPTY — one malformed roster row or one bad attachment loses every Claude pile (audit silent-failure #3). The bounded-staleness loop (:1942-1947) is the existing precedent for dropping ONE session at restore: it pops the id from all four maps (`hist`, `streams`, `roster`, `codex_data`).
- `src/sonari/sessions.py:444-484` `load_state()`: per-row validation (:448-478) raises on the first bad row; the duplicate-binding check uses a per-call `bindings` set (:447, :475-478), so per-row calls from the host would lose it — the drop has to live INSIDE `load_state`.
- `src/sonari/daemon/codex.py:578-603` `restore_candidates()` (after Task 1: no `codex_home`/pending checks): raises on the first attachment whose reader/mapper state, source binding or turn bindings fail validation (:584-591). `:580-581` (data not a dict → raise) is the FILE shape and stays all-or-nothing.
- Everything else stays all-or-nothing by design: a malformed history entry or stream (`new_history.load_state`, `st.load_state`) and a non-int `next_id` (:1968-1969) — `test_restore_fails_open_to_empty_on_malformed_inner_shape` (`tests/test_persistence.py:370-409`) pins that and is NOT touched.

Why a bad ROSTER row drops its whole session (all four maps) rather than only the row: `host.py:997-1003` rejects a typed-namespace message whose roster `source.agent is None` while a pile exists for that key ("session namespace contains an unbound legacy pile") — a `codex:<uuid>` or Claude-bound row dropped with its pile kept would reject that live session's every future hook. The stale-drop loop is the precedent. A bad ATTACHMENT drops only itself: its roster row is valid, its pile stays, and the next hook re-attaches fresh (`_step`'s `previous is None` branch).

Tests at 8a66357 that pin all-or-nothing on a ROW (tamper audit):
- `test_source_duplicate_v2_binding_rejects_entire_restore` (:662-675) → rewritten as `test_source_duplicate_v2_binding_drops_the_later_row`: `session_ids() == [sid]` (first row wins, insertion order), `dict(_streams)` keeps `sid`'s stopped stream, `_next_id == 10`, stderr names `codex:` + sid.
- `test_codex_invalid_attachment_rejects_entire_restore_before_adoption` (:858-876) → rewritten as `test_codex_invalid_attachment_drops_only_that_attachment`: `KEY in session_ids()`, `codex.snapshot() == {}`, stderr names KEY.
- `test_source_malformed_v2_restores_none_of_candidate_state` (:641-659, 6 params after Tasks 1–2) and `test_source_v2_bad_roster_field_does_not_partially_restore` (:678-693, 4 params): single-session files, but they do **NOT** pass unchanged (review correction — the first draft said they did). Both assert `dst._state._next_id == 0` (:659, :693) and the first also `dst.history is original_history` (:655): under the per-row drop Phase 2 still commits, so `self.history = new_history` (a new object) and `_next_id` becomes the file's `19` / `10`. REWRITE both to the new contract (tamper audit): the bad session is absent from `injected.session_ids()`, from `dst.history.unheard(sid)` and from `dict(dst._streams)` (unchanged assertions); `dst._state._next_id == 19` (resp. `== 10`) — the rest of the file IS restored, which is the point of 1f; stderr (`capsys`) contains `"sonari[restore]: dropped session " + sid`; the `dst.history is original_history` clause is replaced by `dst.history.session_ids() == []` (still "nothing of the candidate restored", now observed on the restored object). Rename `…_drops_only_that_session` / `…_drops_that_row_alone`. The retired claim is exactly "a bad row aborts the whole restore", which 1f removes by design.
- `test_restore_fails_open_to_empty_on_malformed_inner_shape` (:370): untouched (history-entry shape, still all-or-nothing).

**Failing tests first** (extend `tests/test_persistence.py`; two scenarios, one bad thing each, everything else restored, the drop logged — use `capsys`):
- `test_restore_drops_one_malformed_roster_row_and_keeps_every_other_pile` — `src` daemon: `a = sessions.bind_source("claude", UUID_A, cwd="/x/alpha")`, `b = sessions.bind_source("claude", UUID_B, cwd="/x/beta")`; record one prose entry on each; `data = src._snapshot_state(); data["sessions"][b]["source"] = "bad"`; save; `dst._restore_state()`; assert `a in dst.sessions.session_ids()`, `[e.text for e in dst.history.unheard(a)] == ["Alpha."]`, `b not in dst.sessions.session_ids()`, `dst.history.unheard(b) == []`, `b not in dst._streams`, and `"sonari[restore]: dropped session " + b` in `capsys.readouterr().err`. Red at base (`a` absent — the whole restore failed).
- `test_restore_drops_one_bad_codex_attachment_and_keeps_the_claude_pile_and_the_codex_row` — like `:858-876` but with a Claude session + pile alongside (`c = bind_source("claude", …)`, one entry) and `data['codex_attachments'][KEY]['bindings'] = {'not-a-uuid': 1}`; assert the Claude pile restored, `KEY in session_ids()`, `dst.codex.snapshot() == {}`, `dst.codex.status_snapshot()['attached'] == 0`, stderr has `"sonari[restore]: dropped codex attachment " + KEY`. Red at base.

**Minimal change:**
1. `sessions.py:444` → `def load_state(self, data, *, dropped=None) -> None:` — wrap the per-row validation (:448-478) in `try: … except ValueError as exc: if dropped is None: raise; dropped.append((key, str(exc))); continue`. Docstring: "`dropped=None` keeps the strict all-or-nothing contract; a list collects `(key, reason)` for each malformed row and skips it (restore uses this). First of two duplicate bindings wins."
2. `codex.py:578` → `def restore_candidates(data, sessions, history, *, dropped=None)`: same shape around the per-key body (:584-602), but the per-row catch is `except (ValueError, TypeError, KeyError)` (review correction): the body indexes `value['reader']` / `value['mapper']` / `value['bindings']`, so a non-dict or key-less attachment raises `TypeError`/`KeyError`, not `ValueError` — catching only `ValueError` would still boot empty on exactly the malformed rows 1f exists for. `load_state` raises only `ValueError` today (every check is explicit), so `except ValueError` stays there. Add one param to the attachment pin: `data['codex_attachments'][KEY] = 'not-a-dict'` (or a dict missing `'mapper'`) drops alone too.
3. `host.py` Phase 1 reorders to (the prints need `import sys` in scope — the module's existing restore diagnostic imports it locally inside `except`; import it at the top of the `try` the same way): roster first — `dropped_rows = []; new_sessions.load_state(roster, dropped=dropped_rows)`; for each `(sid, why)`: `print("sonari[restore]: dropped session {0}: {1}".format(sid, why), file=sys.stderr)` and pop `sid` from `hist`, `streams`, `codex_data` (the roster never had it adopted); then history, streams; then `dropped_att = []; new_codex = self.codex.restore_candidates(codex_data, new_sessions, new_history, dropped=dropped_att)` and a `sonari[restore]: dropped codex attachment {key}: {why}` line each. The prints sit inside the existing try (a print cannot reasonably raise; if it does the whole restore still fails open as today). The docstring (:1927-1950) gains: "A malformed ROSTER row drops that session from every map (its pile would otherwise block the session's next hook as an 'unbound legacy pile'); a Codex attachment that fails validation drops alone — its row and pile stay and the next hook re-attaches. Both are logged to stderr (speechd.log). Everything else stays all-or-nothing."
4. Doctor-visible detail: NOT done — doctor's "restore health" row (`cli/doctor.py:403-427`) reads the file on disk, and a doctor-visible drop would need persisted diagnostic state; stderr satisfies the "and/or" and is where `sonari[restore]` already speaks. Recorded in Deviations D5.

**Files:** `src/sonari/sessions.py`, `src/sonari/daemon/codex.py`, `src/sonari/daemon/host.py`, `tests/test_persistence.py`, `TEST-MAP.md` (row :170: "atomic restore" → "per-row restore: a bad roster row or attachment drops alone (trim wave 2)").

**Expected net:** +18 src / +50 tests ≈ **+68**. Collected cases +3 (two new + one attachment param; four rewritten one-for-one: the duplicate-binding and invalid-attachment pins plus the two single-session malformed-row tests).

**TEST-MAP decision:** EXTEND `tests/test_persistence.py` (TEST-MAP:170 — "v2 source validation and atomic restore into the injected manager"). No new file.

**Verify:** recipe on `tests/test_persistence.py tests/test_sessions.py tests/test_codex_coordinator.py tests/test_doctor_restore_health.py tests/test_daemon_run.py tests/test_daemon_main.py`; red-probe (the four rewritten tests go red on base for their new assertions — `_next_id`, stderr — so the file reports genuine; name them in the tamper audit); `git diff HEAD -- src/sonari/adapters/codex.py src/sonari/daemon/codex_reader.py` → empty.

**Commit:** `fix(restore): drop a malformed roster row or attachment alone, logged`

---

### Task 7 — 1g: hook-carried Codex events still speak when rollout capture fails

**Current (8a66357, after Tasks 1–6):** `src/sonari/daemon/codex.py:184-314` `_step()`:
- capture validation (:188-190, `CaptureError('capture_stat')` when the hook carried no/invalid stat — e.g. the transcript file was missing when `codex_envelope` ran, `hooks_entry.py:177-181`), `SessionEnd` (:191-202, unaffected), activation (:203-246: `previous.reader.read(limit=scan)` re-open → `CaptureError('session_header'|'file_identity'|'file_truncated')` from `codex_reader._open` :57-71 / `read` :130-140, or `OSError` (`FileNotFoundError`) from `os.open` :58 when the file is gone; fresh `RolloutReader.attach` :232 likewise), the per-hook read (:249).
- Any of those raises propagates to `_run` (:154-157): `except (OSError, ValueError, TypeError): self._degrade(native, 'capture_error')` → `_degrade` (:174-182) records the status and, when an attachment exists, replaces it with an INACTIVE copy; the job completes with `job.reply` = the fallback (`{'ok': False}`, or `{'decision': None}` for `PermissionRequest`, :103). NOTHING is spoken: Stop finals (`payload['last_assistant_message']`), tool announcements (`PreToolUse`), permission announcements (`PermissionRequest`) die silently; the only signal is doctor's "Codex capture" row (`cli/doctor.py:356-369`). Audit silent-failure #6.
- `_step:257-263` registers the session (`SESSION_START` via `_live_message`) ONLY after the header validated ("Register only after the exact opened header validated"), and `tests/test_codex_coordinator.py::test_wrong_header_does_not_register_or_unquarantine` (:240-245) pins exactly that. **1g must register from hook evidence** — the session's identity is the hook's UUID-validated `session_id` (`submit_hook` :105); the header check guards the FILE's identity, not the session's. This is behaviour beyond "+10 lines" and is recorded in Deviations D4.
- The mapper is the deciding constraint: `src/sonari/adapters/codex.py:251-291` `hook()` returns `[]` for `PreToolUse`/`PermissionRequest` unless the turn is live AND current in THAT mapper (:272-274); `Stop` closes only a live current turn (:234-247). So the hook-only path must be STATEFUL across hooks — the Submit's turn-open must survive to the PermissionRequest — i.e. it needs a published attachment. Synthesising a turn-open per hook from a fresh mapper is rejected: it fragments history into one turn per hook.
- `_commit` (:418-516) is attachment-centric: it reads `attachment.reader.partial` (:425-426), publishes `self._attachments[key]` (:510) and `mark_dirty()` (:513); `snapshot()` (:571-576) serialises `a.reader.to_state()`. So a published degraded attachment needs a REAL `RolloutReader` value. `RolloutReader` is a frozen dataclass whose constructor opens nothing (`codex_reader.py:82-97`); `from_state` accepts non-negative ints and an absolute path (:176-190).

**The three failure shapes the fallback must catch (state them in the code comment):** (i) the hook carried a stale stat of a file that has since vanished (`capture` has ints; `_step:188-190` passes; `RolloutReader.attach`/`read` → `_open` → `os.open` raises **`FileNotFoundError`, an `OSError`**, `codex_reader.py:58`); (ii) the hook carried NO watermark because the file was already missing when `codex_envelope` ran (`hooks_entry.py:177-181` → `_step:188-190` raises **`CaptureError('capture_stat')`**); (iii) the header does not name this session (**`CaptureError('session_header')`**, `codex_reader.py:66-67`; likewise `file_identity`/`file_truncated`). Hence `except (OSError, CaptureError)`.

**Design — `_hook_only(job)`, called from `_step` when capture fails:**
1. Move the stat check (`:188-190`) BELOW the `SessionEnd` block (`:191-202` — SessionEnd reads no file and keeps today's path untouched), then wrap `:188-190` + `:203-252` (stat check, activation, the per-hook read and `_map_records`) in `try … except (OSError, CaptureError): return self._hook_only(job)`. `_run`'s generic `except` stays for apply errors. The status is the ONE existing word, `'capture_error'`, exactly as `_degrade` writes it (no new status vocabulary; `test_status_capture_degradation_is_separate_from_terminal_liveness` :499 keeps its meaning).
2. `_hook_only`: `with host._lock: previous = self._find(native)`. If `previous`: `attachment = replace(previous, reader=RolloutReader.from_state(previous.reader.to_state()), status='capture_error', active=False)` (the `_degrade` idiom, :181-182). Else, when `capture.get('transcript_path')` is an absolute string (`os.path.isabs` — re-add `import os`, which Task 1 dropped): a PLACEHOLDER reader `RolloutReader(native, path, device, inode, cursor=size, floor=size, scan=size)` using the capture's ints where present else `0` (zeros pass `from_state`; a real file never has inode 0), `attachment = Attachment('codex:' + native, reader, CodexMapper(native), {}, status='capture_error', active=False)`. Else (no previous AND no absolute path) **re-raise** — `_run`'s existing `except` degrades exactly as today. (Review correction: the first draft built a never-published TRANSIENT attachment here and threaded a `publish=False` keyword through `_commit`. That path cannot speak anything: `mapper.hook()` returns `[]` for tool/permission hooks without a live current turn in THAT mapper (`adapters/codex.py:272-274`), and a Stop on a fresh mapper allocates a turn with no history binding, which `_commit` discards as `unbound_turn` (:447-450). It was also untested. Native Codex hooks always carry `transcript_path`, so nothing audible is lost.)
3. `mapper = CodexMapper.from_state(attachment.mapper.to_state()); events = _prepared(mapper.hook(event, payload)); attachment = replace(attachment, mapper=mapper)` — the LAST step is load-bearing (mirrors `_step:288`): `_commit` publishes `attachment.mapper` as-is, so without it the Submit's turn-open is published nowhere and the next PermissionRequest finds no live turn.
4. Under `host._state.transaction()` with `if not self._valid(job): return True` FIRST (exactly `_step:255` / `:291` — this is what keeps `test_guarded_permission_deadline_includes_host_lock_wait[invalid_stat=True]` (:650-675) green: an expired job registers nothing): register ONCE per unregistered session — `if attachment.key not in self._attachments: msg = _live_message(envelope, SESSION_START); normalized = host._normalize_source(msg); attachment = replace(attachment, key=normalized['session']); self._safe(host.handle_message, msg)` (gate on `not in self._attachments`, NOT on `active` as `:259` does — a permanently inactive placeholder would otherwise re-register every hook); then the `_step:295-311` tail verbatim: `SET_FOREGROUND`/`SESSION_START` live message for Submit/SessionStart else `clear_quarantine`; `staged = self._commit(attachment, events)` (publishes the degraded attachment, mark_dirty; `_commit`'s signature is unchanged); `finish_prompt_reset` on Submit; the `PermissionRequest` branch with `on_permission_request(..., register=…)` → `job.reply` becomes the `__await_decision__` sentinel. `self._capture_errors[native] = status` (bounded as `_degrade` does) so `status_snapshot()['degraded']` holds.
5. Reply for every non-permission event stays the fallback `{'ok': False}` ("capture degraded" — the hook bin ignores it; `test_observed_truncation_degrades_and_rotation_recovers_at_hook_boundary` :560 and `test_initial_capture_failure…` :601 pin it); PermissionRequest returns the sentinel so the native reply path works.
6. Recovery is the existing code: a later hook with a readable file finds `previous` (the degraded attachment); identity-equal → the re-open branch (:207-211, `job.historical = True`); identity-different (file reappeared with a new inode, or the placeholder's zeros) → the fresh-attach branch (:231-244) clones `previous.mapper` and bumps `generation` — turn state continuity in both cases.

**Failing tests first** (extend `tests/test_codex_coordinator.py`; REAL `RolloutReader`, nothing mocked on the mapper). The file's `hook()` helper (`:12-15`) calls `capture(p)` → `p.stat()`, so once the file is unlinked every later `hook(p, …)` would raise INSIDE THE TEST. Add a stat-less helper — the shape `codex_envelope` emits when its own stat fails (`hooks_entry.py:177-181`), i.e. `attachment = {'transcript_path': str(p)}` only (the same shape `:629-637` builds by popping the three keys):

```python
def hook_without_stat(path, event='UserPromptSubmit', turn=TURN, **payload):
    return dict(type='codex_hook', event=event,
                payload=dict(session_id=SID, turn_id=turn, cwd='/work/project', **payload),
                attachment=dict(transcript_path=str(path)))


def _break_capture(p, failure):
    """'missing': the hook's stale stat points at a vanished file (OSError inside RolloutReader);
    'header': the file names another session (CaptureError('session_header'))."""
    if failure == 'missing':
        p.unlink()
    else:
        p.write_bytes(line({'type': 'session_meta', 'payload': {'id': TURN2}}))


@pytest.mark.parametrize('failure', ['missing', 'header'])
def test_hook_carried_permission_speaks_and_answers_when_capture_fails(daemon, tmp_path, failure):
    p = rollout(tmp_path)
    submit = hook(p)                                   # the capture stats the VALID file ...
    _break_capture(p, failure)                         # ... then capture fails inside the real reader
    assert daemon._handle_message_guarded(submit) == {'ok': False}          # capture degraded: reply unchanged
    assert KEY in daemon.sessions.session_ids()                              # registered from the hook (red at base)
    assert daemon.codex.status_snapshot() == {'degraded': True, 'attached': 1, 'active': 0}
    later = hook_without_stat if failure == 'missing' else hook               # a vanished file yields no watermark: CaptureError('capture_stat')
    replies = []
    t = threading.Thread(target=lambda: replies.append(daemon._handle_message_guarded(
        later(p, 'PermissionRequest', tool_name='exec_command', tool_input={'command': 'ls'}))))
    t.start()
    wait_for(lambda: KEY in daemon._pending_decisions)                       # the announcement is enqueued (red at base)
    assert any(i.is_decision for i in daemon._stream(KEY).queue._items)
    daemon.sessions.focus(KEY)
    daemon.handle_message({'type': MsgType.ANSWER_PERMISSION, 'session': KEY, 'behavior': 'allow'})   # the native reply path
    t.join(2)
    assert replies == [{'decision': 'allow'}]


@pytest.mark.parametrize('failure', ['missing', 'header'])
def test_hook_carried_tool_and_stop_final_speak_when_capture_fails(daemon, tmp_path, failure):
    daemon.config['verbosity'] = 'everything'
    p = rollout(tmp_path); submit = hook(p)
    _break_capture(p, failure)
    daemon._handle_message_guarded(submit)
    later = hook_without_stat if failure == 'missing' else hook
    daemon._handle_message_guarded(later(p, 'PreToolUse', tool_name='exec_command', tool_use_id='c1',
                                         tool_input={'command': 'git status'}))
    daemon._handle_message_guarded(later(p, 'Stop', last_assistant_message='Done.'))
    assert texts(daemon) == ['Run command', 'Done.']                         # hook payload, no transcript
    assert daemon.speaker.earcons.count('turn_done') == 1
```

The `missing` row therefore exercises BOTH file-side shapes — (i) on the Submit, (ii) on every later hook — and `header` exercises (iii).

(`ANSWER_PERMISSION` answers the WORKSPACE's pending decision — `decisions.py:219-226` — hence the `focus(KEY)`; mirror the idiom the existing answer tests use. If the daemon fixture's `make_daemon(foreground=None)` makes `workspace()` resolve to KEY already after the SET_FOREGROUND, the `focus` line is a no-op — keep it.)

Red at base: registration absent, no pending decision (the `wait_for` fails), `texts == []`.

A third pin for the recovery seam: `test_degraded_attachment_recovers_turn_state_when_the_file_comes_back` — `missing` variant (Submit, then a `hook_without_stat` Stop), then re-create the file with the correct header, `hook(p, 'SessionStart')` (a real stat again) → `{'ok': True}`, `status_snapshot()['active'] == 1`, `daemon.history.current_turn(KEY) == 1` (the hook-only turn was retained, not re-allocated). Red at base (KEY is not even registered).

Pre-existing tests rewritten (tamper audit):
- `test_wrong_header_does_not_register_or_unquarantine` (:240-245) → `test_wrong_header_registers_from_the_hook_but_attaches_nothing`: asserts `{'ok': False}`, `KEY in daemon.sessions.session_ids()`, `texts(daemon) == []`, `status_snapshot()['active'] == 0`. Its old "does not unquarantine" clause was about the OUTER `session` key, which is owned by `test_unvalidated_outer_session_cannot_clear_restore_quarantine` (:298-310, unchanged); a valid hook's own `SET_FOREGROUND`/`clear_quarantine` tail runs in the hook-only path exactly as in the file path, so quarantine semantics are unchanged. State this in the report.
- `test_initial_capture_failure_is_visible_and_successful_retry_clears_it` (:598-606): `attached: 0` → `attached: 1` on the degraded snapshot (the placeholder is an attachment); the retry assertions stay.
- `test_existing_attachment_missing_capture_size_does_not_read_moving_eof` (:321-328) — **review correction, missed by the first draft; it goes RED under 1g.** A `PermissionRequest` whose `size` was popped raises `CaptureError('capture_stat')` → `_hook_only` → the previous attachment's mapper holds `TURN` live and current → a permission event registers, so `submit_hook` returns the `__await_decision__` sentinel and `KEY in daemon._pending_decisions` — both of its assertions fail. Rewrite as `test_existing_attachment_missing_capture_size_announces_from_the_hook_without_reading_moving_eof`: `monkeypatch.setattr(daemon.codex, '_poll_one', lambda: None)` right after the first hook; record `cursor = daemon.codex.snapshot()[KEY]['reader']['cursor']`; `append(p, line(text_record('Past the watermark.')))`; send the size-less PermissionRequest via `daemon.codex.submit_hook(bad)`; assert the reply carries `__await_decision__`, `KEY in daemon._pending_decisions`, `'Past the watermark.' not in texts(daemon)` and the snapshot cursor is unchanged (the test's original subject — no read without a watermark — kept); the fixture's `stop()` releases the waiter. Tamper line: the retired claim is "a size-less permission is silently dropped", which is precisely what 1g reverses.
- `test_guarded_permission_deadline_includes_host_lock_wait[invalid_stat=True]` (:650-675) and `test_existing_attachment_rejects_invalid_capture_watermark` (:1357-1361) stay green unedited (the `_valid` guard / non-permission `{'ok': False}` reply) — run them by name and say so.
- `codex.py:257-258` comment → "Register once per unregistered session, from the hook's own validated identity; file ingestion below bypasses this live-activity chokepoint altogether."

**Files:** `src/sonari/daemon/codex.py`, `tests/test_codex_coordinator.py`, `TEST-MAP.md` (coordinator narrative: add "hook-only speech on capture failure (trim wave 2)"), `README.md:87` (already true: "A missing or unreadable transcript is capture degradation, not evidence that the terminal died." — add "Finals, tool and permission announcements still come from the hook itself; only transcript-only content (commentary, plans, questions) waits for the transcript.").

**Expected net:** +40 src / +70 tests ≈ **+110**. Collected cases +5 (four parametrized hook-only cases + the recovery pin; three tests rewritten one-for-one).

**TEST-MAP decision:** EXTEND `tests/test_codex_coordinator.py` (the owner of "parse and speech failures", TEST-MAP:712). No new file.

**Verify:** recipe on `tests/test_codex_coordinator.py tests/test_persistence.py tests/test_decisions_answer.py tests/test_permission_expiry.py tests/test_cli_doctor.py tests/test_daemon_dispatch.py` (coordinator ×3 for timing); red-probe; `git diff HEAD -- src/sonari/adapters/codex.py src/sonari/daemon/codex_reader.py hooks/codex.json` → empty.

**Commit:** `fix(codex): speak hook-carried events when transcript capture fails`

---

## Batch B4 — the riders (2a–2e)

### Task 8 — 2a: delete unreachable navigation code

**Current (8a66357):**
- `src/sonari/daemon/features/navigation.py:38-41` — `elif to == "first": new = 0` / `elif to == "last": new = n - 1`; docstring `:15-16` ("'first'/'last' jump to the start/end"). Senders: `src/sonari/keymap.py:30/39/48/57` send only `next`/`prev`/`prev_response`/`next_response`; `cli/control.py` has no `nav` verb; `grep -rn '"first"\|"last"' src/` finds no other sender.
- `src/sonari/history.py:85-91` `last_message()`, `:151-166` `nth_last_message()`; header `:6` ("Powers within-turn nav (next/prev/first/last)"). `grep -rn "last_message\|nth_last_message" src/` → definitions + the `:153` docstring only.
- `src/sonari/sessions.py:222-224` `is_foreground()` (sole caller: `should_speak` :260-261), `:260-261` `should_speak()` (zero src callers).
- `src/sonari/protocol.py:23` — `NAV = "nav"  # … msg["to"] in next|prev|first|last`.
- Tests that USE the deleted surface as an oracle or a setup step (every one named — tamper audit): `tests/test_daemon_nav.py::test_first_and_last_jump` (:61-66) DELETED (its subject); `test_next_clamps_at_last_no_wrap` (:49-58) uses `_nav(daemon, "first")` as SETUP → replace with the file's own idiom `for _ in range(5): _nav(daemon, "prev")` (`:40-47` proves it clamps at 0 with the identical drain). In the two anchored-turn tests (`test_within_nav_operates_on_anchored_past_turn` :208, `test_within_nav_falls_back_to_live_when_anchor_turn_evicted` :223) `first` is the ACTION, not setup (review wording fix) — the same 5×prev substitution reproduces both observables (a one-message anchored turn reads `["T0 a."]`; the two-message live fallback reads `["Live one.", "Live two."]` and still clears the anchor, because the eviction check runs on every `_nav`); verify by running. **Missed by the first draft (review correction):** `test_nav_steps_by_paragraph_within_one_message` (:146 `first`, :149 `last`) → `:146` becomes `_nav(daemon, "prev")` (para2 → para1 onward: the same three-item drain), `:149` becomes two `next` presses — `_nav(daemon, "next")` drains `["Para two sentence.", "Para three sentence."]`, a second `next` drains `["Para three sentence."]` (assert both; the paragraph-step subject survives); `test_nav_stays_within_current_turn_after_new_prompt` (:166 `first`) → `_nav(daemon, "prev")` (cursor None over two current-turn messages lands on index 0 — the same `["T2 one.", "T2 two."]` drain, and the never-the-prior-turn assertion is unchanged). The module docstring `:1` ("nav next/prev/first/last") → "nav next/prev". `tests/test_daemon_phase21.py` also uses `last_message` as an oracle (**missed by the first draft**): `:39` (current turn: `entries_for_message("fg", message_ids("fg")[-1])` is exact here), `:79` (a PRIOR-turn assertion while `message_ids("fg") == []` — it MUST use the whole-session `to_state()` oracle below, never `message_ids`), `:86` (after SESSION_END the pile is gone — the to_state oracle returns `[]`); add a test-local `_last()` there identical to `test_history.py`'s. `tests/test_codex_coordinator.py:87` `{'type': 'nav', 'to': 'first', …}` → `'prev'` (the file has ONE message; prev from the latest clamps there — same assertion). `tests/test_dead_stream_voice.py:267` and `:290` send `to="first"` over `_seed_transcript`'s THREE messages (:243-249) and assert byte-exact spoken lists plus `speaker.cancels == 1` (:293). `_nav` calls `speaker.cancel()` unconditionally (`navigation.py:48`), so a second nav would make `cancels == 2` — the gesture that was measured no longer exists. Honest rewrite: ONE `prev` (from the latest, the cursor lands on index 1), expected lists become `["web.", "hist 1", "hist 2"]` (:269) and `["s-live-1", "web.", "hist 1", "hist 2", "api. s-live-2"]` (:292), `cancels == 1` stays; each docstring gains "(`first` retired in trim wave 2; measured list re-derived for `prev`)". Tamper line: the purpose — nav on a dead workspace is voiced, folder cue first, the live read cut and not the nav read — survives verbatim. `tests/test_permission_expiry.py:41` and `:95` (`daemon.history.last_message("fg")` as "history kept" oracle) → `daemon.history.entries_for_message("fg", daemon.history.message_ids("fg")[-1])` (same current-turn group). `tests/test_history.py`: `test_record_and_last_message_groups_by_message_boundary` (:4-10), `test_last_message_returns_whole_group` (:13-18), `test_last_message_empty_session` (:21-23) — rewritten against a test-local helper built on PUBLIC API that returns `HistoryEntry` OBJECTS (`:371` and `:391` compare `== [current]` / `== second` by identity): `def _last(h, s): ents = h.to_state().get(s, {}).get("entries", []); return h.entries_for_message(s, ents[-1]["msg_id"]) if ents else []` — the LAST entry's `msg_id`, exactly `last_message`'s `d[-1].msg_id` (review correction: the first draft used `max(ids)`, which differs whenever a live group still open at a lower id gains entries after an `insert_complete` allocated a higher one, `history.py:45-63`); `test_nth_last_message_walks_back_through_groups` (:74-88) DELETED (its subject); `:41`, `:122`, `:129-131`, `:176`, `:371`, `:391-393` → `_last()`. **False-equivalent warning:** `message_ids()` is CURRENT-turn-only with truncated-head exclusion while `last_message()` is whole-session — `test_empty_current_turn_has_no_nav_or_unheard_but_persists` (:176) asserts the PRIOR turn's "kept" survives while `message_ids` is `[]`; an oracle swap onto `message_ids` would silently change it, which is why `_last()` reads `to_state()`. `tests/test_sessions.py`: `:65-66`, `:74-75`, `:97`, `:101` (`is_foreground` asserts) → `sm.foreground() == "s1"` / `!= "s2"`; `test_should_speak_true_only_for_foreground` (:78-84) and `test_should_speak_false_when_no_foreground` (:87-90) DELETED (subject gone; `foreground()` itself is pinned by `test_set_and_get_foreground` :60-63 and `test_set_foreground_replaces_previous` :69-75). `tests/test_daemon_control.py:147` → `sessions.foreground() == "s9"`.

**Failing tests first:**
- `tests/test_daemon_nav.py` (extend): `test_first_and_last_are_not_nav_targets` — seed as the file does; `_nav(daemon, "first")`; assert nothing drained (`_drain(queue) == []`), `nav_cursor` unchanged, `speaker.cancels == 0`; same for `"last"`. Red at base.
- `tests/test_history.py` (extend): `test_history_has_no_last_message_accessors` — `not hasattr(SessionHistory, "last_message") and not hasattr(SessionHistory, "nth_last_message")`. Red at base.
- `tests/test_sessions.py` (extend): `test_session_manager_has_no_should_speak_chain` — `not hasattr(SessionManager, "should_speak") and not hasattr(SessionManager, "is_foreground")`. Red at base.

**Minimal change:** delete `navigation.py:38-41` (the `else: return` at :42-43 then catches `first`/`last` — the pin above relies on it); docstring `:15-16` → "'next'/'prev' step one message and CLAMP at the ends (no wrap; at the newest, 'next' just re-reads it)."; delete `history.py:85-91`, `:151-166`; `:6` → "Powers within-turn nav (next/prev)"; delete `sessions.py:222-224`, `:260-261`; `protocol.py:23` → `# message-cursor navigation: msg["to"] in next|prev|prev_response|next_response`.

**Files:** `src/sonari/daemon/features/navigation.py`, `src/sonari/history.py`, `src/sonari/sessions.py`, `src/sonari/protocol.py`, `tests/test_daemon_nav.py`, `tests/test_history.py`, `tests/test_sessions.py`, `tests/test_permission_expiry.py`, `tests/test_daemon_control.py`, `tests/test_dead_stream_voice.py`, `tests/test_codex_coordinator.py`, `tests/test_daemon_phase21.py`, `TEST-MAP.md` (rows :115, :169, :172 counts; :211 unchanged — no phase21 test is deleted).

**Expected net:** −32 src / −30 tests +25 pins ≈ **−37**. Collected cases −1 (−1 nav, −1 history, −2 sessions, +3 pins — report the measured number).

**TEST-MAP decision:** EXTEND `tests/test_daemon_nav.py` (TEST-MAP:115), `tests/test_history.py` (:172), `tests/test_sessions.py` (:169). No new file.

**Verify:** recipe on `tests/test_daemon_nav.py tests/test_history.py tests/test_sessions.py tests/test_permission_expiry.py tests/test_daemon_control.py tests/test_dead_stream_voice.py tests/test_codex_coordinator.py tests/test_daemon_phase21.py tests/test_daemon_focus_nav.py tests/test_muted_read_gestures.py tests/test_keymap.py`; `grep -rnE "(_nav\(daemon, |to=|'to': )['\"](first|last)['\"]|[^_]last_message\(|nth_last_message" tests` → only the new absence pins (`test_first_and_last_are_not_nav_targets`'s two `_nav` calls and the `hasattr` strings); red-probe (`test_permission_expiry.py`, `test_daemon_control.py`, `test_dead_stream_voice.py`, `test_codex_coordinator.py`, `test_daemon_phase21.py` are edit-only on base — named; `test_dead_stream_voice.py` reports "characterization (declared)" because of its stray `:1104` token, see Shared recipe); `grep -rn "last_message\|nth_last_message\|should_speak\|is_foreground\|next|prev|first|last" src tests` → only `cli/doctor.py:26`'s unrelated `should_speak(args)` (a different function — doctor's `--speak` flag; keep), `cli/install.py:176,184` (same), and the new pins' `hasattr` strings.

**Commit:** `chore(nav): drop the unreachable first/last targets and unused history/session accessors`

---

### Task 9 — 2b: one `PreToolUse` registration

**Current (8a66357):** `hooks/hooks.json:15-46` — three `PreToolUse` entries: `"matcher": "AskUserQuestion"` (:16-25), `"matcher": "ExitPlanMode"` (:26-35), `"matcher": ""` (:36-45) — all three spawn `sonari-hook PreToolUse` async. Matchers are Claude Code's filter, not Sonari's: `hooks_entry.handle_event` (`:48-72`) branches on `tool_name` itself, so the catch-all already produces the choice/plan messages for those tools — the two specific blocks cause a second spawn per question/plan (shortlist C3-5/P4-6: the live `state.json` shows ONE choice entry per question — the runtime collapses the duplicate; the test is the insurance). `tests/test_hooks_async.py:36` (`every_other_registration_is_async`) iterates registrations and stays green with one. `tests/test_hooks_entry.py:71` and `:98` already load `tests/fixtures/PreToolUse-AskUserQuestion.json` / `PreToolUse-ExitPlanMode.json`.

**Failing tests first:**
- `tests/test_hooks_json.py` (extend): `test_pretooluse_registers_only_the_catch_all` — `[e["matcher"] for e in cfg["hooks"]["PreToolUse"]] == [""]`, its single command ends with `sonari-hook PreToolUse`. Red at base.
- `tests/test_hooks_entry.py` (extend): `test_question_and_plan_payloads_route_through_the_single_catch_all_to_their_announcements` — read `hooks/hooks.json`, take the ONE `PreToolUse` registration (assert `len == 1` and `matcher == ""` — the red half), derive the event from its command (`"PreToolUse"`), then for each fixture (`PreToolUse-AskUserQuestion.json`, `PreToolUse-ExitPlanMode.json`): `msgs = typed_claude_event(event, payload)`; `daemon, queue, speaker, sessions, _ = make_daemon(foreground=<the fixture's session_id>)`; dispatch each message through `daemon.handle_message` under `daemon._state.transaction()`; `_speak_loop_once()` until the queue drains; assert the `choice` (resp. `plan`) earcon fired and the spoken text carries the question (resp. the plan's first words). The routing half is green at base (characterization in prose, no marker); the registration-count half is red.

**Minimal change:** delete `hooks/hooks.json:16-35` (the two blocks) so `PreToolUse` is `[ { "matcher": "", … } ]`.

**Tamper audit:** nothing deleted in tests.

**Files:** `hooks/hooks.json`, `tests/test_hooks_json.py`, `tests/test_hooks_entry.py`, `TEST-MAP.md` (row :199 count 3 → 4; :198 count 41 → 42).

**Expected net:** −20 json / +40 tests ≈ **+20**. Collected cases +2.

**TEST-MAP decision:** EXTEND `tests/test_hooks_json.py` (TEST-MAP:199, "validates hooks/hooks.json shape directly") for the structural pin and `tests/test_hooks_entry.py` (:198, the Claude hook mapper owner, D/B) for the routing drive. No new file.

**Verify:** recipe on `tests/test_hooks_json.py tests/test_hooks_entry.py tests/test_hooks_async.py tests/test_fixtures.py tests/test_sonari_hook_bin.py tests/test_daemon_decisions.py`; red-probe; `python -c "import json; json.load(open('hooks/hooks.json'))"`.

**Commit:** `chore(hooks): keep one PreToolUse registration`

---

### Task 10 — 2c: delete `best_voice()`; install prints the configured voice

**Current (8a66357):**
- `src/sonari/platform/macos/tts.py:205-225` `MacTtsBackend.best_voice()` (runs `say -v ?`, prefers Premium/Enhanced English, falls back to Allison > Samantha > hard-coded "Samantha"); `src/sonari/platform/contracts.py:15` — the `@runtime_checkable` `TtsBackend` Protocol member `def best_voice(self) -> "str": ...`. **Sole caller:** `src/sonari/cli/install.py:130-134` ("7. Voice check … `voice = _platform().tts.best_voice()`; `print(f"Voice: {voice}." if voice else "Voice: default.")`"). The SPEECH path never consults it: `config.DEFAULTS["voice"] = None` (`config.py:10`) → `Speaker.speak` passes `say_voice = voice or self._voice` (`speaker.py:98`) → `say` with no `-v` → the SYSTEM default voice. `cli/doctor.py:151-152` and `tests/test_doctor_voice_row.py:1-10` already document that the row it fed "was green under every condition and reported a voice the owner does not use".
- Tests: `tests/test_macos_tts.py:41-110` — 7 `test_best_voice_*` functions (DELETED, subject gone; the parser `_parse_listing` is still pinned by `list_voices` tests in the same file). `tests/test_cli_install.py:200-201` and `tests/test_macos_supervisor.py:105-106` `monkeypatch.setattr("sonari.platform.macos.tts.MacTtsBackend.best_voice", …)` — default `raising=True`: they RAISE once the method is gone, so both lines go; `tests/test_cli_install.py:225` asserts `"Voice: Ava (Premium)." in out` → rewritten (below). `tests/_fakeplatform.py:66-70` `FakeTts.best_voice` → delete the method; keep the `FakeTts(voice="Aria")` ctor (used by `test_cli_install.py:28,261`). `tests/test_platform_base.py:20-25` asserts `isinstance(MacTtsBackend(), contracts.TtsBackend)` — stays green only if the Protocol member and the impl go TOGETHER (wave-1 Task 7 precedent).
- README: `:237-238` "Sonari defaults to the best enhanced/neural English voice it can find and falls back to **Samantha**." (false today: no speech-path caller; 2c makes the replacement true); `:248` "Run `sonari doctor` to confirm Sonari picks it up, or pin it explicitly:"; `:313` "**Robotic voice.** No enhanced voice is installed; see *Voices* above."

**Failing tests first:**
- `tests/test_cli_install.py` (extend `test_install_macos_stdout_locks_hotkeyd_and_speechd_lines` :183-225 in place): drop the `best_voice` monkeypatch; `from sonari.config import save_config; save_config({"voice": "Zoe (Premium)"})` placed BEFORE the test's `monkeypatch.setattr("sonari.paths.ensure_sonari_dir", lambda: None)` line (:211) — `save_config` calls `ensure_sonari_dir()` itself (`config.py:93-96`) and the isolated dir must really exist for the atomic write; CONFIG_PATH is isolated by conftest. Assert `"Voice: Zoe (Premium)." in out`. Red at base (prints the fake/real `best_voice`). If the ordering fights the fixture, monkeypatch `sonari.cli.install.load_config` instead and say so in the report. Add a sibling `test_install_prints_system_default_when_no_voice_is_configured` (no config → `"Voice: system default." in out`; red at base).
- `tests/test_macos_tts.py` (extend, replacing the 7): `test_tts_backend_has_no_best_voice` — `not hasattr(MacTtsBackend, "best_voice") and "best_voice" not in dir(contracts.TtsBackend)`. Red at base.

**Minimal change:** delete `tts.py:205-225` and `contracts.py:15`; `install.py:130-134` → `from sonari.config import load_config` (top-level import alongside `paths`/`keymap`), `voice = load_config().get("voice")`, `print(f"Voice: {voice}." if voice else "Voice: system default.")` under the same never-break `try`; `_fakeplatform.py:69-70` delete; `doctor.py:151-152` comment → "The row this replaces reported a 'best enhanced voice' probe that was green under every condition (retired in trim wave 2) --"; `tests/test_doctor_voice_row.py:1-10` docstring: add "(best_voice() itself was deleted in trim wave 2.)"; README `:237-238` → "Sonari speaks with the macOS system voice until you pin one with `sonari voice`."; `:248` → "4. Pin it:"; `:313` → "**Robotic voice.** No enhanced voice is pinned; see *Voices* above."

**Tamper audit:** the 7 deleted `test_best_voice_*` tests pinned a function with no speech-path caller; the voice-listing parser they shared is still exercised by the `list_voices` tests in the same file (name them in the report). `test_install_macos_stdout_locks_…` keeps every other assertion; its voice line now pins the configured voice.

**Files:** `src/sonari/platform/macos/tts.py`, `src/sonari/platform/contracts.py`, `src/sonari/cli/install.py`, `src/sonari/cli/doctor.py`, `README.md`, `tests/_fakeplatform.py`, `tests/test_macos_tts.py`, `tests/test_cli_install.py`, `tests/test_macos_supervisor.py`, `tests/test_doctor_voice_row.py`, `TEST-MAP.md` (row :231 count).

**Expected net:** −24 src / −70 tests +25 pins ≈ **−69**. Collected cases −5 (−7 +2).

**TEST-MAP decision:** EXTEND `tests/test_macos_tts.py` (TEST-MAP:231) and `tests/test_cli_install.py` (:202). No new file.

**Verify:** recipe on `tests/test_macos_tts.py tests/test_cli_install.py tests/test_macos_supervisor.py tests/test_platform_base.py tests/test_macos_backend.py tests/test_doctor_voice_row.py tests/test_cli_doctor.py tests/test_install_summary.py tests/test_docs_sync.py`; red-probe (`test_macos_supervisor.py`, `_fakeplatform.py`, `test_doctor_voice_row.py` edit-only — named); `grep -rn "best_voice\|best enhanced\|enhanced/neural" src tests README.md` → only the new absence pin's strings and `doctor.py`/`test_doctor_voice_row.py`'s historical comment; `scripts/gen_docs.py --check`.

**Commit:** `chore(voice): drop best_voice(); install prints the configured voice`

---

### Task 11 — 2d: `/sonari:uninstall` is not model-invocable

**Current (8a66357):** `commands/uninstall.md:1-3` — frontmatter carries only `description:`. `scripts/gen_docs.py:58-70` reads only the `description:` line of each command's frontmatter (so an extra key changes no generated block); `tests/test_commands.py:35-40` checks every command starts with `---`. `grep -rn disable-model-invocation commands` → 0.

**Failing test first** (extend `tests/test_commands.py`): `test_uninstall_is_not_model_invocable` — parse `uninstall.md`'s frontmatter (between the first two `---` lines) and assert a line `disable-model-invocation: true`; and for every OTHER verb in `COMMANDS` assert the key is ABSENT (so the restriction cannot silently spread to `/sonari:install` or `/sonari:doctor`). Red at base.

**Minimal change:** `commands/uninstall.md` frontmatter gains `disable-model-invocation: true` after `description:`.

**Files:** `commands/uninstall.md`, `tests/test_commands.py`, `TEST-MAP.md` (row :242 is a seven-file `~24` row that includes `test_commands.py` — bump it to the measured approximate total, `~25`; review correction: the first draft called it a 5 → 6 single-file row).

**Expected net:** +1 md / +9 tests ≈ **+10**. Collected cases +1.

**TEST-MAP decision:** EXTEND `tests/test_commands.py` (listed in the multi-file row TEST-MAP:242). No new file.

**Verify:** recipe on `tests/test_commands.py tests/test_docs_sync.py`; `scripts/gen_docs.py --check`; red-probe.

**Commit:** `chore(commands): keep agents from invoking /sonari:uninstall`

---

### Task 12 — 2e: the chooser holds the voice; previews say ", decision"

**Current (8a66357):**
- `src/sonari/daemon/features/chooser.py:1-7` docstring: previews "move NOTHING (no voice change, no workspace change, no raise)". `STALE_S = 30.0` (:28); `_state_or_none()` (:95-104) clears a stale open ONLY when the next `CHOOSER_*` message arrives — nothing else ages it. `_preview_text()` (:145-163): `"{number}, {folder}[, muted][, current]."`. `_deliver_preview()` (:166-190): enqueues on the SPEAKER's stream, or on the workspace when `speaker()` is None (:173-181).
- `src/sonari/daemon/host.py:1699-1717` — the keep-going branch: `if item is None and not held and _stream_quiescent(st) and self._state._voice_state == "flowing": next_sess = _select_keep_going(...)` → `set_speaker(next_sess)`. Nothing consults `self._chooser` (`:335` is its only mention in host.py), so while ⌃⌘Tab is held and the speaker idles, keep-going adopts a background session and the voice moves mid-browse (shortlist c4). `host.py:75` imports `chooser` at module level (no cycle risk for a helper call).
- `_pop_held_control_cue()` (:1528-1554) scans STOPPED streams only, so a preview enqueued on a live workspace while `speaker()` is None (`chooser.py:173-181`; reached by `tests/test_chooser.py:204`, `:223`, `:543`, `:552`) is voiced ONLY by keep-going's bootstrap-from-None. A blanket "no keep-going while the chooser is open" would silence the chooser from that state. "Must not move the voice" has no referent when there is no voice → the guard applies only when a speaker exists (`fg is not None`). Deviations D6 records the interpretation and one pre-existing, unfixed consequence.
- `_has_decision(host, session)` (`src/sonari/daemon/features/control.py:62-69`) — the W4 predicate; `_entry_clauses` (:72-85) speaks `", decision"` BEFORE `", muted"` — the preview mirrors that order.
- Provisional-wording convention (in-source): `src/sonari/keymap.py:32-95` uses the literal comment `# wording provisional, pending owner ear-pass`.
- Existing chooser tests that touch keep-going and STAY: `test_commit_onto_muted_keeps_going_to_active` (`tests/test_chooser.py:193-213` — after COMMIT `_chooser is None`, so the guard is off; tick 2 still adopts C), `test_snapshot_anchor_is_workspace_not_the_diverged_speaker` (:56-64), `test_stale_open_is_implicitly_cancelled_then_fresh` (:509-522, monkeypatches `chooser._now`).

**Failing tests first** (extend `tests/test_chooser.py`):
- `test_keep_going_holds_the_voice_while_the_chooser_is_held` — `make_daemon(foreground="A")`; register B; `daemon._enqueue("B", "prose", "b backlog", False)`; `_step(daemon)` (opens on A, previews B); `_speak_loop_once()` twice (the preview plays off A's stream, then A is idle); assert `sessions.speaker() == "A"` and `"b backlog" not in speaker.spoken`. Red at base (keep-going adopts B on the idle tick).
- `test_keep_going_resumes_once_the_held_chooser_is_stale` — same setup with `monkeypatch.setattr(chooser, "_now", lambda: t["v"])`; after the preview tick set `t["v"] = 31.0` (> `STALE_S`) WITHOUT any `CHOOSER_*` message; `_speak_loop_once()` → `sessions.speaker() == "B"` and `"b backlog"` spoken; `daemon._chooser` is still the stale object (the guard ages it, it does not clear it — the next `CHOOSER_*` message does, as today). Green at base on the adoption half (characterization, prose) — its teeth are the boundary against an un-aged guard.
- `test_preview_says_decision_when_the_candidate_has_a_pending_decision` — register B with a queued decision item (`daemon._enqueue("B", "choice", "Pick one.", True)`) or a `_pending_decisions["B"]` entry; `_step(daemon)`; `_speak_loop_once()`; assert `speaker.spoken == ["2, <folder>, decision."]` (and a second variant: B muted AND decision → `"2, <folder>, decision, muted."`). Red at base.

**Minimal change:**
1. `chooser.py` — pure helper (no restore side effect; stale clearing stays with `_state_or_none`):
   ```python
   def is_held(host) -> bool:
       """True while a NON-stale chooser gesture is open. Pure: the stale
       leftover is cleared by the next CHOOSER_* message (_state_or_none), never
       here. The speak loop's keep-going consults this so the voice does not move
       while ⌃⌘Tab is held (previews move NOTHING)."""
       st = host._chooser
       return st is not None and _now() - st.opened_at <= STALE_S
   ```
2. `host.py:1699` → `if item is None and not held and _stream_quiescent(st) and self._state._voice_state == "flowing" and not (fg is not None and chooser.is_held(self)):` with a comment: "A held chooser freezes the VOICE (spec §3: previews move nothing). Guarded only while a speaker exists — with the voice idle (speaker None) the preview itself rides keep-going's bootstrap, so that path stays open. STALE_S-aware because the stale flag is only cleared by the next CHOOSER_* message."
3. `chooser.py:_preview_text` — after `text = …` and before the muted clause: `if _has_decision(host, target): text += ", decision"  # wording provisional, pending owner ear-pass (trim wave 2)`; import `_has_decision` from `control` (chooser.py:19 already imports `CLOSED_WORD` from there). Docstring `:146` → `'{number}, {folder}[, decision][, muted][, current].'`.

**Files:** `src/sonari/daemon/features/chooser.py`, `src/sonari/daemon/host.py`, `tests/test_chooser.py`, `TEST-MAP.md` (row :125 count 39 → 42).

**Expected net:** +14 src / +45 tests ≈ **+59**. Collected cases +3.

**TEST-MAP decision:** EXTEND `tests/test_chooser.py` (TEST-MAP:125, the chooser owner). No new file.

**Verify:** recipe on `tests/test_chooser.py tests/test_chooser_integrity.py tests/test_sp2_keepgoing.py tests/test_keepgoing_preroll.py tests/test_dead_stream_voice.py tests/test_frontier.py tests/test_sp3_ring.py tests/test_identity_eviction.py tests/test_daemon_focus_follow.py`; red-probe; `grep -n "wording provisional" src/sonari/daemon/features/chooser.py` → 1.

**Commit:** `fix(chooser): hold the voice while the chooser is held; previews name a decision`

---

## Final gate (after Task 12)

1. Full suite with the recipe: expect ≈2683 passed (±8) / 1 skipped / 5 xfailed / the same 3 environmental failures; residue 0.
2. `scripts/gen_docs.py --check` clean; `tests/test_docs_sync.py` green.
3. `git diff 8a66357 --stat -- hooks/codex.json .codex-plugin src/sonari/adapters/codex.py src/sonari/daemon/codex_reader.py src/sonari/subprocess_runner.py tests/test_subprocess_runner.py tests/conftest.py` → EMPTY.
4. `git log --format=%B 8a66357..HEAD | grep -ciE "co-authored-by|generated with|claude\.ai|session"` → 0.
5. `TEST-MAP.md` gains one section "### Trim wave 2 — 2026-10-03" listing, per task, the owner extended, cases added/deleted, and the tamper-audit one-liners; row :141 deleted; counts on rows :139, :170, :198-200, :231, :242, :125 updated.
6. Report: per-task delta accounting; "mutation gate: not run (sandbox) — relocated to the controller" ×12; the open owner questions untouched (poll interval, attachment persistence).

---

## Deviations (evidence vs. code at 8a66357 — recorded, never resolved silently)

**D1 — 1a: "model provenance" has a boundary the audit's ≈345 sizing does not draw.** `SessionSource.model` and every writer/reader of it go (zero readers once the narrator is gone — `grep` listed in Task 1). The MAPPER's per-turn `'model'` key (`adapters/codex.py:145/:325/:370/:380`) and the reader's `_metadata` model sanitising (`codex_reader.py:44-45`) STAY: `:370` makes `'model'` a REQUIRED key of every persisted mapper turn, so deleting it would make `CodexMapper.from_state` reject every existing snapshot and drop every attachment on the owner's next restore. It becomes inert retained metadata; the mapper and reader are not touched by this wave. Collateral the audit did not list: `tests/_isolation.py:281`'s `DEFAULT_CODEX_HOME` repoint must be deleted with the attribute (it would otherwise silently re-create it — the class TEST-MAP:868-871 records), and ~25 test functions across six files pin the model (all named in Task 1).

**D2 — 1a makes PRIVACY and README prose false; `subprocess_runner` is NOT narrator code.** `PRIVACY.md:14-19` and `README.md:15/:35-37/:94-99` describe the narrator as live and are rewritten by hand in the same commit (no test pins them). `tests/test_subprocess_runner.py:309-401` sets a `CODEX_HOME` env on child processes but imports nothing from `codex_summarizer` — it is untouched, as the task text requires.

**D3 — 1b: "~35-40 lines" is 19 src lines plus 8 persistence test rows.** The recovery block is `codex.py:212-230` (19 lines); the "legacy_history provenance bits" are 6 lines in `sessions.py`. The test cost is larger than the source cost: four `legacy=True` matrix rows and the 4-case per-field recovery test (named in Task 2) pin exactly the retired recovery. Two params of `test_source_malformed_v2_restores_none_of_candidate_state` become VALID rows once the field is gone and are removed in 1b (not 1f).

**D4 — 1g: "~+10-line fix" requires registering a session from hook evidence, which a test and a source comment forbid today.** `codex.py:257-258` ("Register only after the exact opened header validated") and `test_wrong_header_does_not_register_or_unquarantine` (`tests/test_codex_coordinator.py:240-245`) pin that a hook whose transcript header mismatches registers nothing. 1g cannot speak a PermissionRequest for an unregistered session (no stream, no `_pending_decisions` key), and the mapper (`adapters/codex.py:272-274`) only translates tool/permission hooks for a turn it already holds — so the hook-only path must register from the hook's own UUID-validated `session_id` and keep a published (inactive, degraded) attachment between hooks. The header check guards the FILE's identity; the session's identity was always the hook's. Consequences: `status_snapshot()['attached']` counts the degraded placeholder (1, not 0 — `test_initial_capture_failure_is_visible_and_successful_retry_clears_it` rewritten), `doctor`'s "Codex capture" row still reads degraded. Real size ≈40 src lines. The reply for a degraded non-permission hook stays `{'ok': False}` so no wire semantics change. With no previous attachment AND no absolute `transcript_path` the step re-raises into today's degrade (no transient never-published attachment: it could not speak anything — review correction). One more pre-existing pin flips with 1g and is rewritten: `test_existing_attachment_missing_capture_size_does_not_read_moving_eof` (a size-less permission now announces from the hook; the no-read-past-watermark half is kept). The task text's "missing file, header mismatch, CaptureError" is three exception shapes in code — `FileNotFoundError` (an `OSError`, not a `CaptureError`) from `os.open` on a vanished file, `CaptureError('capture_stat')` when the hook carried no watermark, `CaptureError('session_header')` on a mismatch — so the fallback catches `(OSError, CaptureError)`, and the tests cover all three. *Fix round (4bf5392):* the hook-only path also registers a RESTORED candidate (inactive, status None) once, so a restored session whose first post-restart hook cannot read its transcript still gets SESSION_START and its terminal identity; a degraded placeholder (status 'capture_error') still never re-registers.

**D5 — 1f: doctor-visible detail NOT done; stderr only.** The task allows "stderr and/or a doctor-visible detail". Doctor's "restore health" row (`cli/doctor.py:403-427`) inspects `state.json` on disk, not the daemon's last restore; a doctor-visible drop would need new persisted diagnostic state. The drop is logged to stderr (speechd.log) under the existing `sonari[restore]:` prefix. Also decided here, with reason: a bad ROSTER row drops its whole session (roster + history + stream + attachment, mirroring the stale-drop loop at `host.py:1942-1947`) because `host.py:997-1003` would otherwise reject that session's every future hook as an "unbound legacy pile"; a bad ATTACHMENT drops only itself.

**D6 — 2e: the guard applies only while a speaker exists.** `_pop_held_control_cue` (`host.py:1528-1554`) scans STOPPED streams only, so a preview enqueued on a live workspace while `speaker()` is None (`chooser.py:173-181`) is voiced only by keep-going's bootstrap-from-None. A blanket block would silence the chooser from that state (reached by `tests/test_chooser.py:204/:223/:543/:552`). "Must not move the voice" has no referent without a voice, so the guard is `fg is not None and chooser.is_held(host)`. Observed, pre-existing, NOT fixed: from speaker None, `_select_keep_going` orders by oldest item id, so a preview (the newest id) can queue behind another session's whole backlog — an ear-level issue for a later gate.

**D7 — 2a: two oracle swaps have false equivalents, flagged so nobody takes the shortcut.** `history.message_ids()` is CURRENT-turn-only with truncated-head exclusion while `last_message()` was whole-session (`tests/test_history.py:176` asserts a PRIOR turn's entry) — the replacement oracle reads `to_state()`, not `message_ids()`. `tests/test_dead_stream_voice.py:267/:290` assert byte-exact spoken lists AND `cancels == 1` from `to="first"` over three messages; `_nav` cancels unconditionally (`navigation.py:48`), so two `prev` messages cannot reproduce the measurement — the lists are re-derived for one `prev` (index 1 of 3) and the docstrings say so. The replacement whole-session oracle mirrors `last_message` exactly (the LAST entry's `msg_id`, not the max id), and `tests/test_daemon_phase21.py:79` is a second prior-turn site that needs it.

**D8 — 1c: wave 1's "no test may assert CODEX_HOOK's presence or absence in HANDLERS" is lifted by this wave, not violated.** The rule guarded suite-order dependence (the handler registered only once `daemon/codex.py` was imported). After 1c no handler exists anywhere; the new absence pin constructs a daemon FIRST so it is red at base and order-independent after. The `UNROUTED` exemption stays exactly `{CODEX_HOOK}`; its comment and the registry test's docstring are reworded to the new fact.

**D9 — 2c: README:237 is already false at 8a66357.** `best_voice()` has no speech-path caller: `config.DEFAULTS["voice"] = None` → `say` without `-v` → the macOS system voice. The rewrite ("speaks with the macOS system voice until you pin one") describes today's behaviour; 2c only removes the install line that claimed otherwise.

**D10 — Not this wave, stated so nobody reaches for it:** the Codex poll interval / stat-first polling (Task 4 keeps the 25 ms attached-state shape and its pin `test_idle_worker_does_not_spin…`); dropping attachment persistence (Task 6 keeps persisting and validating them); teaching, Kokoro, Q7–Q17; the 6,544-line mutation-matrix JSON and TEST-MAP's audit-trail prose (only counts/rows that this wave makes false are edited); a CHANGELOG entry and the version bump (merge); the live `~/.claude/plugins` cache copy of `hooks.json` (wave 1 D6 holds).

**D11 — Line-shift ledger (audit/shortlist @c25ecdf → 8a66357):** the 14 wave-1 commits moved nothing in `codex.py` (`:136-172` worker loop, `:212-229` legacy block, `:378-386` poll — all same), `host.py:1012` (`_apply_codex_message`) same, `bin/sonari-hook:109-110` same, `navigation.py:38-41` same, `protocol.py:23` same, `history.py:6/:85/:151` same, `hooks/hooks.json:15-46` (wave 1 removed `Notification`'s second block below it; the `PreToolUse` span is unchanged), README `:237-238/:248/:314` → `:237-238/:248/:313` (one line shorter after wave 1's command-table regeneration), `test_permission_expiry.py:41,95` same; `commands/uninstall.md` unchanged. `daemon/__init__.py` and `test_daemon_registry.py` are wave-1 rewrites (the `UNROUTED` exemption) — cited at 8a66357 only.

---

## Review changelog (adversarial plan review, 2026-10-04, against `8a66357`)

Checks: (a) CODEX_HOOK deletion vs. wave 1's `UNROUTED` exemption and pin; (b) 1d concurrency; (c) 1a removes only narrator-only code; (d) scope is exactly 1a–1g + 2a–2e; (e) every deleted/rewritten pre-existing test is justified; (f) file:line current, batch order conflict-free, each batch green. Every correction below is applied in place above.

**(a) clean.** `daemon/__init__.py:8-19` and `tests/test_daemon_registry.py:138-150` read as wave 1 left them. After Task 3 `codex_hook` has no handler anywhere; `UNROUTED == {CODEX_HOOK}` stays exact, `ROUTED_TYPES` still excludes it, `assert_complete` still passes at import, and `test_every_registered_handler_is_a_msgtype` is unaffected. With the CODEX_HOOK branch gone, `handle_message(codex_hook)` normalizes unchanged (no `agent`, no `session`) and `dispatch` returns `None`; the socket path still goes straight to `submit_hook` (`host.py:1854-1856`). The new absence pin builds a daemon first, so it is red at base and order-independent afterwards. No correction.

**(b) 1d.**
1. *Correction.* No test made `stop()` wake the UNTIMED wait. `test_coordinator_stop_terminates_worker_and_retains_inactive_context` (:1022) stops right after an ACTIVE attach, so the worker is in the 25 ms timed wait. The first draft's new test also stopped only after the wake hook re-activated the attachment. A final phase now returns the worker to sleep with a second SessionEnd, confirms that `calls` stays empty, and then runs `stop(); join(.5)`. That phase is the shutdown-cannot-hang pin: it fails if `notify_all()` leaves `stop()`. The false claim about :1022 is struck.
2. Verified unchanged: `submit_hook` already `notify()`s under `_condition` (:115-122); the worker is the only waiter. Activation happens only on the worker (`_commit` from `_step` and `_poll_one`; restore installs inactive candidates only, `host.py:1975`), so the worker's re-evaluation after each job acts as the activation wake-up. `_stopping` is read at the top of the loop and in the wait predicate, both under `_condition`. A job appended between the `attached` read and the wait is caught by the `not self._jobs` re-check under `_condition`, so no wake-up is lost. The lock order host lock → `_condition` is kept. The attached-state `wait(POLL_INTERVAL)` and the per-tick `_poll_one()` read are untouched, and their pin `test_idle_worker_does_not_spin…` is unedited.

**(c) 1a.**
3. *Correction.* `tests/test_persistence.py:741` (`source_context(KEY).transcript_path`) was missing from the tamper list. It is now `_attachments[KEY].reader.path`.
4. *Correction.* `README.md:21-23` (the README's own Privacy summary: "through that session's coding-agent CLI") becomes false for Codex. It is added to the hand rewrites, and the verify grep now covers the phrase.
5. *Correction.* `codex.py`'s `import os` has only `:112`/`:593` as users, so Task 1 drops it and Task 7 re-adds it. The plan now says explicitly that `codex.py:288 staged = replace(staged, mapper=mapper)` survives the `:274-287` deletion, because it is load-bearing.
6. *Correction (tamper posture).* `test_native_voice_manual_catchup_uses_unheard_history` is rewritten, not deleted: "voice-suppressed output still reaches a manual catch-up" outlives the narrator, so it now asserts the digest. Collected-case delta for Task 1: −59.
7. Verified as narrator-only and safe to delete: `SessionSource.model` has no reader outside the narrator chain; the mapper's per-turn `model` key and the reader's sanitizing stay (D1); `subprocess_runner.py`, `ClaudeCliSummarizer`, `_default_which` (still imported by `codex_setup.py`) and the Claude catch-up path are untouched. Old snapshots keep restoring: `restore_candidates` and `load_state` ignore the retired keys (`codex_home`, `session_model_*`, `model`, `legacy_history`).

**(d) clean.** No task touches the poll interval/stat-first shape, attachment persistence (kept and validated), teaching, Kokoro, Q7–Q17, the mutation-matrix JSON, CHANGELOG or version. The added README:87 sentence (1g) and the TEST-MAP annotations (1b) only describe this wave's own changes.

**(e) tests.**
8. *Correction (1b).* `test_persistence.py:796-798`'s comment, inside the test 1b rewrites, describes the retired recovery and carries the file-wide `red-probe: characterization` token. It is reworded as plain prose without the token.
9. *Correction (1f).* `test_source_malformed_v2_restores_none_of_candidate_state` and `test_source_v2_bad_roster_field_does_not_partially_restore` do NOT pass unchanged, as the first draft claimed. They assert `_next_id == 0`, and the first also `dst.history is original_history`, but under the per-row drop Phase 2 still commits. Both are rewritten to the new contract (the session is absent everywhere, `_next_id` is restored, stderr names the key) with a tamper line.
10. *Correction (1f).* `restore_candidates` indexes `value['reader'|'mapper'|'bindings']`, so its per-row catch is `(ValueError, TypeError, KeyError)`; with `ValueError` alone, a non-dict or key-less attachment would still boot empty. One param pins it. `import sys` for the drop logs is noted.
11. *Correction (1g).* `test_existing_attachment_missing_capture_size_does_not_read_moving_eof` (:321-328) goes red under 1g: a size-less PermissionRequest now announces from the hook. It is added to the tamper list and rewritten, keeping its no-read-past-watermark half.
12. *Correction (1g).* The TRANSIENT never-published branch (no previous attachment and no absolute path) and its `_commit(publish=False)` keyword are dropped. The branch could not speak anything (the mapper needs a live turn; a Stop on a fresh mapper is discarded as `unbound_turn`) and it had no test. That case re-raises into today's degrade. D4 is updated.
13. *Correction (2a).* Sites the first draft missed: `tests/test_daemon_phase21.py:39/:79/:86` (`last_message`; :79 is a prior-turn assertion that needs the whole-session oracle), `tests/test_daemon_nav.py:146/:149` (`first`/`last` in the paragraph test) and `:166` (`first`), plus the `:1` docstring. Re-derivations are given, and the files list and verify grep are updated. The grep was run at base and catches every site.
14. *Correction (2a).* The `_last()` oracle now mirrors `last_message` exactly (the last entry's `msg_id`); the first draft's `max(ids)` diverges when an open live group gains entries after `insert_complete`. The `:208/:223` "setup" wording is fixed: `first` is the action there, and 5×prev still reproduces both observables.

**(f) lines, order, green.**
15. *Correction.* `red-probe.sh:249` greps whole files, and stray pre-wave tokens sit in `test_persistence.py:692`/`:797`, `test_codex_coordinator.py:742` and `test_dead_stream_voice.py:1104`. Edit-only changes there therefore report "characterization (declared)", not "passes on base". The Shared recipe now says so.
16. *Correction.* TEST-MAP row counts are stale at base (`:125` 38 vs 39 `def test_`, `:198` 34 vs 41, `:139` 21 vs 26), and `:242` is a seven-file `~24` row, not a `5 → 6` single-file row. Every task now writes MEASURED counts in each row's own unit, and Task 1's and Task 11's count lines are fixed.
17. Expected totals are re-summed after corrections 6, 9, 10 and 12: ≈2683 passed (±8), not 2681. 1d's net becomes +33 and 1f's +68 / +3 cases.
18. Verified: every cited line in `codex.py`, `host.py` (:997-1019, :1072-1080, :1699, :1854-1870, :1926-1987), `bin/sonari-hook:109`, `navigation.py:38-43`, `history.py:6/:85/:151`, `sessions.py`, `hooks.json:15-46`, `README.md:237-238/:248/:313`, `chooser.py` and `control.py:62-85` matches `8a66357`. The batch order (1a → 1b → 1c, then 1d/1e, then 1f/1g, then 2a–2e) has no write conflicts: each later task re-locates by quoted content as the plan requires. Task 4's `degraded` row keeps its meaning after Task 7, because a capture-failed SessionStart stays an inactive attachment with an `{'ok': False}` reply.

Not changed (recorded, judged sound): D5 (a bad roster row drops its whole session, following the stale-drop precedent) and D6 (the chooser guard applies only while a speaker exists). Both are defensible readings of the approved items and need no owner decision. No item here needs the owner, so the verdict is ready with corrections.
