# Mutation adjudication — group "core" (concurrency-critical)

Survivor ids: 96 97 98 99 104 113 127 131 133 134 135 136 148 152 154 156 157 164 165
(19 total). Worktree `fw/mut-core` at base `4928ddd`; branch tip `50b49f3`.

**Outcome: 16 killed, 3 equivalent, 0 unkillable. 10 tests added, all extending
existing owning files (no new files, no TEST-MAP row needed). src untouched
(test-only wave). Tamper audit: empty — every test is a pure append; no
pre-existing assertion edited.**

Baseline at 4928ddd: `1866 passed, 1 skipped, 5 xfailed` (verified this run).
Final at 50b49f3: `1876 passed, 1 skipped, 5 xfailed` (baseline + 10, 0 failed;
the known `test_stress_no_lost_duplicated_or_resurrected_item` flake did not trip).
Sacrificial-HOME residue: 0. All runs `PYTHONDONTWRITEBYTECODE=1 -p no:cacheprovider`,
`src/sonari/__pycache__` cleared before the wave.

Protocol per kill (the teeth triple): test PASSes at HEAD → mutation hand-applied
exactly as the patch renders it → the named test FAILs (assertion recorded below) →
`git checkout -- src`, porcelain-empty, re-run PASS.

## Commits

| Commit | Ids | Files |
|---|---|---|
| `375d915` test(mut-core): kill survivors 96 97 113 131 133 134 135 136 | 8 | tests/test_keepalive_toggle.py, tests/test_concurrency_guards.py |
| `50b49f3` test(mut-core): kill survivors 104 148 152 154 156 157 164 165 | 8 | tests/test_daemon_spearcon.py, tests/test_keepalive_manager.py, tests/test_keymap.py, tests/test_paths.py, tests/test_queue.py |

## Per-id table

### control.py — SET_KEEPALIVE's OFF-seq record (96–99)

| id | Mutation | Outcome | Test / proof |
|---|---|---|---|
| 96 | `if not v:` → `if v:` (OFF-edge test inverted) | **killed** | `test_keepalive_toggle.py::test_plain_on_press_never_forces_a_replay_edge`. The discriminator is a bare ON press: at HEAD it reaches the manager as one `set_enabled(True)`; the mutant records a phantom OFF, so the next reaping tick forces a `False→True` edge — tearing down and respawning the live player chain on a redundant ON. Mutant FAIL: `assert [False, True] == [True]`. (Why the existing BUG-9 test missed it: OFF-then-ON produces `[False, True]` under both HEAD and mutant — the bump merely moves from the OFF to the ON; only an unpaired press distinguishes.) |
| 97 | `_keepalive_off_seq += 1` → `= 1` | **killed** | `test_keepalive_toggle.py::test_second_off_after_an_applied_first_is_still_replayed_as_an_edge`. The record is a monotonic sequence, not a level: after the first OFF is applied (`_keepalive_off_applied == 1`), a second same-utterance off-then-on pair must still replay as an edge. The mutant's constant re-assignment makes `seq == applied`, so the second OFF vanishes. Mutant FAIL: `assert [False, True, True] == [False, True, False, True]`. |
| 98 | `+= 1` → `-= 1` | **equivalent** | The counter has exactly one reader: `_keepalive_recheck`'s `seq != self._keepalive_off_applied`, and `applied` is re-synced to `seq` on every reaping tick (`host.py:1342/1344/1358`; the bump at `control.py:313` is the only writer). Any fixed nonzero per-OFF delta therefore produces an identical inequality trace — the value is never compared for order, exposed, or persisted, and Python ints cannot wrap. |
| 99 | `+= 1` → `+= 2` | **equivalent** | Same proof as 98: only `!=` against a shadow that is re-synced at each reap; +1, −1 and +2 are indistinguishable through that read. |

### host.py — spearcon repoint seed and keepalive default (104, 113)

| id | Mutation | Outcome | Test / proof |
|---|---|---|---|
| 104 | `self._spearcon_repoint = None` → `""` (init) | **killed** | `test_daemon_spearcon.py::test_startup_records_no_pending_repoint`. `_apply_spearcon_repoint` only skips on `voice is None`, so the truthy-but-blank seed makes the loop's FIRST tick call `SpearconCache.set_voice("")` — a blocking `say -v ?` probe with an empty voice before any press ever landed. Mutant FAIL: `assert [''] == []`. (Why it survived before: the existing repoint test issues SET_VOICE first, whose handler overwrites the seeded `""` before any tick.) |
| 113 | recheck's `config.get("keepalive_enabled", True)` → default `False` | **killed** | `test_keepalive_toggle.py::test_missing_config_key_reads_enabled_at_the_reaping_tick`. The default is live for any pre-keepalive config file (key absent): `__init__` seeds enabled, then the mutant's first reaping tick silently disables keep-alive. Mutant FAIL: `assert [False] == [True]`. |

### host.py — the in-lock `held` re-check (127, 131, 133–136)

The ledger's hypothesis was that this re-check is an unreachable single-threaded race
guard. Re-derived: the guarded STATE is reachable and observable. A STOP_SESSION sets
`stream.stopped` without clearing the queue (the `_ReentrantSpeaker` contract), so a
stop landing between the lock-free hold check (which read `stopped == False`) and the
locked pop leaves exactly: `stopped=True`, item still queued. The two new tests inject
that interleaving deterministically at the pop itself (the first in-lock queue touch),
the same class of deterministic race injection as the file's existing `_ReentrantSpeaker`.
Five of the six mutants are observable defects; one is a genuine falsy-for-falsy no-op.

| id | Mutation | Outcome | Test / proof |
|---|---|---|---|
| 127 | initial `held = False` → `held = None` | **equivalent** | `held` is a local read exactly once, at `if item is None and not held and …` (host.py:1535) — truthiness only. `None` and `False` are both falsy; the variable is never identity-compared, returned, or stored, and its only other write is `held = True`. |
| 131 | `(item is None or not item.through_mute)` → `and` | **killed** | `test_concurrency_guards.py::test_stop_landing_between_hold_check_and_pop_requeues_and_holds` — a non-through-mute item popped under a racing stop must go back and hold; the mutant's `and` lets it SPEAK through the stop (the mute-leak). Mutant FAIL: `assert ['caught by the stop'] == []`. Also fails the empty-pop test: `item is None and not item.through_mute` dereferences None → `AttributeError: 'NoneType' object has no attribute 'through_mute'`. |
| 133 | `if item is not None:` → `if item is None:` | **killed** | Same requeue test. The re-queue is skipped, so the popped item is silently DROPPED — an utterance the owner would simply never hear on resume. Mutant FAIL: `assert 0 == 1` (queue length after the hold). |
| 134 | `item = None` → `item = ""` | **killed** | Same requeue test. `""` is not None, so the claim/attribution path runs on a str; the tick raises out of `_speak_loop_once`. Mutant FAIL: `AttributeError: 'str' object has no attribute 'text'`. |
| 135 | `held = True` → `held = False` | **killed** | `test_concurrency_guards.py::test_stop_racing_an_empty_pop_never_lets_keep_going_steal_the_voice` — the stop races a DRY pop; ungated, keep-going treats the stopped speaker as a live idle edge and advances the voice onto a background session's backlog, resuming speech the press just silenced. Mutant FAIL: `assert 'B' == 'A'` (speaker drifted). |
| 136 | `held = True` → `held = None` | **killed** | Same test — `None` is falsy, so it un-gates keep-going exactly like 135 (unlike 127, where the mutant replaces an already-falsy value). Mutant FAIL: `assert 'B' == 'A'`. |

### keepalive.py — failed-spawn pacing (148)

| id | Mutation | Outcome | Test / proof |
|---|---|---|---|
| 148 | `_spawn_locked` except-path `self._last_death = self._clock()` → `None` | **killed** | `test_keepalive_manager.py::test_failed_spawn_paces_the_tick_retry_by_backoff`. `tick()` gates respawn on `now - (self._last_death or 0.0) >= BACKOFF_S`; losing the stamp turns one paced strike per second into a retry on the very next tick (a 10 Hz fork storm racing GIVEUP_N). Fake clock: fail at t=10.0, tick at t=10.5 must NOT retry, t=11.0 must. Mutant FAIL: `assert 2 == 1` (retry inside the backoff window). |

### keymap.py — registry schema (152)

| id | Mutation | Outcome | Test / proof |
|---|---|---|---|
| 152 | skip_pile's `"proposed": None,` key → `"XXproposedXX"` | **killed** | `test_keymap.py::test_every_action_carries_exactly_the_registry_schema_keys` — exact-schema pin (all 22 entries verified to share exactly `{message, label, teach, doc, proposed, control_cue}` at HEAD). A mangled key reads as None through `.get()` at every consumer, so only a schema pin can notice. Mutant FAIL: `AssertionError: skip_pile … Extra items in the left set: 'XXproposedXX'`. |

### paths.py — CLAUDE_SETTINGS_PATH literal (154, 156, 157)

| id | Mutation | Outcome | Test / proof |
|---|---|---|---|
| 154 | `".claude"` → `"XX.claudeXX"` | **killed** | `test_paths.py::test_claude_settings_path_is_claude_code_settings_under_home` — the file's existing `_fresh_paths` reload idiom, which is the ONE read path conftest's repoint cannot mask: it re-executes the module under a controlled HOME and pins the full literal `~/.claude/settings.json` (the path doctor's BUG-10 row actually reads). Mutant FAIL: `…/XX.claudeXX/settings.json == …/'.claude'/'settings.json'`. |
| 156 | `"settings.json"` → `"XXsettings.jsonXX"` | **killed** | Same test. Mutant FAIL: `…/.claude/XXsettings.jsonXX == …`. |
| 157 | whole constant → `None` | **killed** | Same test. Mutant FAIL: `assert None == …/'.claude'/'settings.json'`. |

### queue.py — SpeechItem.through_mute default (164, 165)

| id | Mutation | Outcome | Test / proof |
|---|---|---|---|
| 164 | `through_mute: bool = False` → `True` | **killed** | `test_queue.py::test_speech_item_is_not_through_mute_by_default`. Mutant FAIL: `assert True is False`. **Why it survived the whole suite — important finding:** this is NOT a live mute leak. The daemon has exactly one production `SpeechItem(` construction site (`host.py:554`, the `_enqueue` chokepoint), and it always passes `through_mute` explicitly from `_enqueue`'s own `through_mute: bool = False` parameter — so the dataclass default is dead on every runtime path today. It is an API-contract hole: any FUTURE bare construction would silently inherit speak-through-mute. The default pin closes it. |
| 165 | → `None` | **killed** | Same test, identity assertion. Mutant FAIL: `assert None is False`. (Behaviorally `None` is falsy at every current read, but the pinned contract is the bool `False`.) |

## Tamper audit

None. All ten tests are appended; no pre-existing test or assertion was modified.

## Concerns / findings (no source bugs, no src changes)

- **164 context (above):** the gate's worst-case reading ("every queued item speaks
  through a mute") does not hold — the single production constructor passes the flag
  explicitly. Reported as analysis, not a bug.
- **Ledger hypothesis on the `held` re-check refuted in the operative sense:** the
  re-check is not dead code — the state it guards (stop landing between the lock-free
  hold check and the locked pop) is a real interleaving, deterministically reproducible,
  and four of its mutants are audible defects (a mute leak, a dropped utterance, a
  crashing tick, a voice drift off a stopped speaker). The two new concurrency-guard
  tests make the guard permanent.
- 96's phantom-edge behavior under the mutant would also have been a real defect shape:
  every redundant ON press would bounce the live keep-alive player chain.
