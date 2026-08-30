# Independent review — mutation survivor group `core`

**Branch** `fw/mut-core` @ `50b49f3` · **Base** `4928ddd` · **Worktree** `$TMPDIR/fw-mut-core`
**Reviewer** independent (read + run only; no edits, no commits)
**Verdict: PASS**

The implementer's report is accurate on every claim I could test. 16/16 "killed" ids
re-verified with the full teeth triple (the mandate was 5 + a 3-id hollow scan; the
per-id cycles were ~1 s each so I re-ran the whole set). 3/3 "equivalent" claims
re-derived independently from source and additionally probed against the entire
1876-test suite. No hollow pin, no tamper, no src change, no residue.

---

## 1. Scope — tests only (PASS)

```
git diff 4928ddd...fw/mut-core --stat
 tests/test_concurrency_guards.py | 50 ++++++
 tests/test_daemon_spearcon.py    | 10 ++++
 tests/test_keepalive_manager.py  | 27 ++++
 tests/test_keepalive_toggle.py   | 48 ++++++
 tests/test_keymap.py             | 10 ++++
 tests/test_paths.py              |  9 ++++
 tests/test_queue.py              |  9 ++++
 7 files changed, 163 insertions(+)
```

`git diff 4928ddd...fw/mut-core --name-only | grep -v '^tests/'` → empty. **No src/ change.**
Independently reconfirmed at the end of every mutant cycle: `git diff 4928ddd -- src` = 0 lines.

**163 insertions, 0 deletions.** No new test file was created, so TESTING-CHARTER rule 5
("a new test file requires a TEST-MAP.md update in the same commit") is not triggered.
10 tests added, matching the report's `tests_added: 10`
(concurrency_guards 2, keepalive_toggle 3, daemon_spearcon 1, keepalive_manager 1,
keymap 1, paths 1, queue 1).

## 2 + 3. Teeth triple and hollow scan (PASS — 16/16)

Protocol per id, run by `$TMPDIR/triple.sh`:
base PASS → `git apply -p0 <patch>` → **`git diff --stat` confirms the mutant actually
landed** (an unapplied patch would make the FAIL leg vacuous) → named test must FAIL →
`git checkout -- src` → porcelain empty → PASS again. Every invocation
`HOME=$SAC PYTHONDONTWRITEBYTECODE=1 python3.13 -m pytest -p no:cacheprovider`.
Worktree held 0 `__pycache__` dirs throughout (checked before and after).

Mandated sample was 5 teeth (96, 113, 131, 148, 157) + 3 hollow (104, 152, 164 — 152
swapped in so `keymap.py` was not the one src file with zero re-verification). All 16
were then run to completion.

| id | file | mutation | base | mutant (my own run) | revert |
|----|------|----------|------|---------------------|--------|
| 96 | control.py | `if not v:` → `if v:` | PASS | FAIL `assert [False, True] == [True]` | PASS |
| 97 | control.py | `+= 1` → `= 1` | PASS | FAIL toggle.py:149 | PASS |
| 104 | host.py | `_spearcon_repoint = None` → `""` | PASS | FAIL `assert [''] == []` | PASS |
| 113 | host.py | `get("keepalive_enabled", True)` → `False` | PASS | FAIL `assert [False] == [True]` | PASS |
| 131 | host.py | hold re-check `or` → `and` | PASS | FAIL `assert ['caught by the stop'] == []` | PASS |
| 133 | host.py | `if item is not None:` → `is None` | PASS | FAIL guards.py:640 | PASS |
| 134 | host.py | `item = None` → `""` | PASS | FAIL `AttributeError: 'str' object has no attribute 'text'` (host.py:692) | PASS |
| 135 | host.py | `held = True` → `False` | PASS | FAIL `assert 'B' == 'A'` | PASS |
| 136 | host.py | `held = True` → `None` | PASS | FAIL `assert 'B' == 'A'` | PASS |
| 148 | keepalive.py | `_last_death = self._clock()` → `None` | PASS | FAIL `assert 2 == 1` | PASS |
| 152 | keymap.py | `"proposed"` → `"XXproposedXX"` | PASS | FAIL `AssertionError: skip_pile` | PASS |
| 154 | paths.py | `".claude"` → `"XX.claudeXX"` | PASS | FAIL path mismatch (`XX.claudeXX` in the assert) | PASS |
| 156 | paths.py | `"settings.json"` → `"XXsettings.jsonXX"` | PASS | FAIL path mismatch | PASS |
| 157 | paths.py | constant → `None` | PASS | FAIL `assert None == …/.claude/settings.json` | PASS |
| 164 | queue.py | `through_mute: bool = False` → `True` | PASS | FAIL `assert True is False` | PASS |
| 165 | queue.py | `through_mute: bool = False` → `None` | PASS | FAIL `assert None is False` | PASS |

Every failure message matches the implementer's reported message. **No hollow pin: not one
mutant passed its named test.** Porcelain empty after all 16 reverts.

## 4. Equivalence claims re-derived independently (PASS — 3/3 agree)

I re-derived each from source rather than accepting the report, then ran the **entire suite**
under each mutant as a second, empirical leg. All three: `1876 passed, 1 skipped, 5 xfailed`
— identical to the clean baseline, confirming these are genuine survivors of the whole suite
and not mis-triaged.

**98 — `_keepalive_off_seq += 1` → `-= 1`. AGREE (equivalent).**
My own greps: the counter is written in exactly two places (`host.py:291` init `0`,
`control.py:313` the bump) and read in exactly one (`host.py:1344`, `seq != self._keepalive_off_applied`),
with the shadow re-synced `= seq` at `host.py:1358` on every reaping tick; it appears in no
snapshot, status payload or serialization (`grep -rn "off_seq" src/` returns only those lines,
and `_snapshot_state` does not reach it). After *k* OFF presses since the last reap,
`seq == applied ± k`, which differs from `applied` iff `k > 0` — identical inequality trace for
any fixed nonzero delta, and Python ints do not wrap. One sentence: *the value is never read,
only its inequality against a shadow resynced each tick, so any nonzero step is
indistinguishable.* I also agree with the implementer's **rejection** of a `== 1` pin: that
would assert the source literal, not behavior, and this suite's own charter treats that as
dishonest. Correct call.

**99 — `+= 1` → `+= 2`. AGREE (equivalent).** Same proof: `seq == applied + 2k ≠ applied` iff `k > 0`.

**127 — `held = False` → `held = None`. AGREE (equivalent).**
`grep -n '\bheld\b' src/sonari/daemon/host.py` gives exactly three occurrences inside
`_speak_loop_once` (1439–1664): the initialization at 1524, `held = True` at 1534, and the sole
read at 1535, `if item is None and not held and …` — pure truthiness. `held` is never
identity-compared, returned, stored, or closed over. `None` and `False` are both falsy, so the
mutant replaces an already-falsy initializer. Note the contrast the implementer drew is right and
worth keeping: 136 (`held = True` → `None`) is *killed* precisely because there the mutant makes a
truthy value falsy; 127 is a no-op only because it substitutes falsy for falsy.

**No equivalence was wrongly accepted.** None of the three touches a user-audible sentence or a
safety flag.

## 5. Tamper audit (PASS — nothing to audit)

`git diff 4928ddd...fw/mut-core -- 'tests/*'` is **163 insertions and 0 deletions**. Every hunk
is a new function appended at the end of its file. No pre-existing assertion was edited,
weakened, deleted, renamed, or `xfail`-ed. The implementer's empty `tamper_audit: []` is correct
and now independently confirmed by the deletion count.

**Honesty spot-checks on the new tests** (a test can be untampered and still hollow):

- The two concurrency tests drive the real `daemon._speak_loop_once()` and assert on the
  observable surface the charter demands (`speaker.spoken`, `st.queue`, `sessions.speaker()`),
  not on internals. The `st.queue.pop_next` injection is the same class of deterministic race
  harness as the file's pre-existing `_ReentrantSpeaker` (guards.py:388), whose docstring
  establishes the idiom.
- **I independently re-derived the reachability of the guarded state**, since the ledger had
  hypothesised this branch was dead. `on_stop_session`'s stopping branch (`playback.py:217`) sets
  `st.stopped = True`, cancels only an in-flight item, and enqueues `"Stopped."` — **it does not
  clear the queue.** So `stopped=True` with a non-through-mute item still queued is a real
  production state, and the ledger hypothesis is genuinely **REFUTED**, not hand-waved. Four of
  its mutants are audible defects (131 mute leak, 133 dropped utterance, 134 raising tick,
  135/136 voice drift off a stopped speaker onto another session's backlog).
- **Id 164's informational finding is accurate and correctly *downgraded*.** I verified
  `grep -rn "SpeechItem(" src/` returns exactly one hit — `host.py:554`, inside the `_enqueue`
  chokepoint — and that it passes `through_mute=through_mute` explicitly from `_enqueue`'s own
  `False` default (`host.py:546`). So the flipped dataclass default is **not** a live mute leak
  today; it is an API-contract hole for any future bare construction. The implementer resisted
  inflating a scary-sounding mutant into a false Critical. That is the right call.

## 6. Full suite (PASS)

Run last, on the pristine tree (`git status --porcelain` empty, `git diff 4928ddd -- src` = 0),
in `$TMPDIR/fw-mut-core`, sacrificial `HOME="$TMPDIR/rv-mut-core"`:

```
HOME=$SAC PYTHONDONTWRITEBYTECODE=1 python3.13 -m pytest -p no:cacheprovider -q
1876 passed, 1 skipped, 5 xfailed in 56.25s
```

Exactly matches the implementer's claimed line (baseline 1866 + 10 new). Five full-suite runs
total (one clean baseline, three equivalence probes, this definitive final one) — 1876/1/5 every
time. The known flake
(`test_concurrency_guards.py::test_stress_no_lost_duplicated_or_resurrected_item`) **did not trip
in any of the five full-suite runs**.

**Sacrificial-HOME residue: 0** (`find "$SAC" -mindepth 1 | wc -l`), checked after every mutant
cycle (all 16 triples and all 3 equivalence probes) and after the final suite run.

## 7. Hygiene (PASS)

- `git status --porcelain` → empty (checked before, between, and after every mutant cycle).
- `git ls-files | grep -E '__pycache__|\.orig$|\.rej$'` → empty (no committed junk; porcelain
  alone would miss gitignored pycache).
- `find . -name '*.orig' -o -name '*.rej' -o -name '__pycache__'` → empty (no untracked
  leftovers; `git apply` was used rather than `patch(1)` specifically to avoid these).
- Worktree bytecode caches: 0, before and after.

---

## Findings

**No Critical. No Important.**

**Minor — TEST-MAP.md per-file counts are now stale (doc drift, not a charter violation).**
The map tracks test counts per file/cluster and this branch actively maintains them
(`046f9b9 docs(test-map): correct four counts this branch never touched`). The 10 new tests were
not reflected. Verified by collection, not arithmetic:

| TEST-MAP row | says | actual |
|---|---|---|
| `test_paths.py` (L115) | 15 | **16** |
| `test_queue.py` (L126) | 28 | **29** |
| `test_concurrency_guards.py` (L156) | 6 | **8** |
| `test_keymap.py` (L167) | 48 | **49** |
| keepalive cluster (L90) | 51 | **55** |
| nav cluster (L60, incl. `test_daemon_spearcon.py`) | ~136 | +1 (row is approximate) |

Not a gate failure: TESTING-CHARTER rule 5 mandates a TEST-MAP update only for a **new test
file**, and none was added; no test enforces these counts (`grep -rn "TEST-MAP" tests/` is empty),
which is why the suite is green. Recommendation for the **controller, not this group**: the four
sibling mutation groups are all appending tests to overlapping files, so reconcile every count in
one pass at merge rather than having each group race the same rows.

**Note — "red-probe" is inapplicable to this wave, by construction, and its absence is correct.**
`src_changed: false`, so base source ≡ HEAD source and every new test *must* pass at base — that
is precisely what "survivor" means. The red evidence for a mutation-kill wave is the mutant leg,
which I re-ran for all 16. Flagging this only so the controller does not read the missing
red-probe line as a skipped gate.

**Note — group `core` claims 16 killed + 3 equivalent + 0 unkillable = 19 ids**, matching the 19
patch files I was pointed at. Nothing in the group is unaccounted for.

## Bottom line

Nothing in this group needs rework. The two concurrency tests are the substantive win: they
convert a guard the ledger had written off as unreachable into a permanently pinned one, on a
state I confirmed is reachable from the real STOP path, covering a mute leak and a cross-session
voice-drift — both directly audible to the owner. The equivalence justifications are real
arguments with the greps to back them, and the one place the implementer could have inflated a
finding (164) they correctly deflated instead.
