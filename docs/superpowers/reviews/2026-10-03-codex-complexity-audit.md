# Codex support — complexity audit (2026-10-03)

Range: `c568f43` (0.12.1, last pre-Codex commit) .. `main` `c25ecdf` (0.13.2, installed 2026-09-11).
Method: workflow `wf_60b92dcc-542` — 5 read-only lenses (footprint, runtime, concepts, design/fragility,
test+doc weight) + 4 adversarial opus verifiers. Raw results: `scratchpad/e3-review/codex-complexity/audit-raw.json` in the main checkout (untracked).
Orchestrator re-verified by hand: narrator hash pin vs installed binary, worker loop lifetime,
Claude-hook capability gate, `_apply_codex_message` dead, UUID validation.
Caveat: the concepts lens returned a file table instead of its concept inventory; its verifier's
"missed" list and the other lenses cover the Claude-path behaviour changes. No concept count is claimed.

## Verdict

Moderate and mostly contained, with sharp edges. ~17% more source, 69% of it in Codex-only files,
near-zero steady-state cost on the Claude path. The real costs: ~400 lines of dead weight today, a
polling thread that never stops once Codex is used, an undocumented fast-moving external format whose
failures are SILENT (worst case for an eyes-free tool), and four new silent-drop paths on the Claude side.

## Size

- src+bin+hooks+manifests: +2,371 / −178 lines, 33 files. src .py 11,899 → 13,976.
  - 1,636 (69%) Codex-only new files: daemon/codex.py 642, adapters/codex.py 396, codex_summarizer.py 251,
    daemon/codex_reader.py 190, hooks/codex.json 92, codex_setup.py 58, .codex-plugin/plugin.json 6, adapters/__init__ 1.
  - +526 / −118 (22%) Codex-driven edits in 23 pre-existing files (sessions.py 145/20, host.py 82/17,
    hooks_entry 40/1, doctor 38/5, spearcon 30/17, bin/sonari-hook 28/10, decisions 26/10, history 25/3, install 25/0).
    ~34 Codex/identity branch sites in 10 files (several are generic identity checks, not Codex-only).
  - +199 / −50 (8%) mixed: subprocess_runner.py 151 (Claude summarizer now runs on it — real pipe-drain fix),
    transport/client absolute deadlines.
  - +10 / −10 pure Claude fix: 610cabc (permission reply bound to its own request).
- Tests: +5,955 lines, +356 test functions; 231 (≈10% of suite) in 6 Codex-only files (3,737 lines;
  coordinator 1,559 = 2.4× its source).
- Docs: +9,090 lines, 98.7% process residue (6,544-line mutation-matrix JSON; 9 reviews 1,165; 7 plans 563;
  TEST-MAP +667 incl. 19 /private/tmp paths). Product docs +114 (CHANGELOG 39, README 49, PRIVACY 26).
- Seam: a naming convention, not a plugin boundary. host.py builds the coordinator unconditionally and calls it
  from ~9 places; the coordinator reaches into private history/speaker/pending internals. File-level removal is
  clean; call-site removal touches ~644 lines in 25 files. ~270 lines are a generic multi-harness identity layer
  every Claude message now passes through (bind_source).

## Runtime (his hard constraint)

- Claude-only: no Codex thread, poll, file I/O or subprocess. Each Claude hook ~+3 ms (59→62 ms median, n=40):
  one extra capability-ping socket exchange under the daemon lock + ~1.2 ms imports (sessions/uuid).
  Daemon per-message bind_source ≈1.3 µs. Boot imports ~1.2k lines of Codex modules (~2.2 ms once).
- After the FIRST Codex hook since daemon start: `sonari-codex` worker wakes every 25 ms (≈35–40/s) and takes
  the daemon lock each wake FOREVER (until daemon restart), even with zero Codex sessions — ≈2 ms CPU/s and a
  permanent 40 Hz wakeup (no CPU idle/App Nap). codex.py:136-172, :378-386.
- While any Codex session is attached: ≈11–13 ms CPU/s total (≈1.2% of a core), flat in N (round-robin, one
  attachment per tick; N only adds latency N×25 ms). Each poll re-opens the rollout and re-parses its header.
  A Codex terminal killed without SessionEnd stays polled until daemon restart.
- Each Codex tool call runs TWO blocking hook processes (Pre+PostToolUse), each ≈65 ms + a `ps` tty probe.
- Pre-existing (not Codex) biggest per-hook lever: client.py imports the whole daemon package into every hook
  process (≈18–20 ms of a ≈25 ms import). Lazy import inside ensure_daemon would save several × the Codex delta.

## Silent-failure risks found

Claude path:
1. Capability gate (bin/sonari-hook:109-110): every Claude hook pings first and silently returns if the ping
   fails/times out (0.5 s) or the daemon lacks `session_source`. A daemon older than the hook (APP_DIR copy vs
   repo hook) drops ALL Claude speech with no cue; the version-drift cue never fires because SESSION_START is
   never sent. Repeats on any future required-capability bump. For Claude the gate protects nothing.
2. Claude session ids must now parse as UUIDs (sessions.py:27-32) or the message is dropped (latent).
3. Restore is all-or-nothing: one bad Codex attachment or roster row → daemon boots EMPTY, Claude piles lost.
4. Restored sessions with unknown harness get the digest instead of Claude narration until their next hook.
5. STATE_VERSION 1→2 bump was unnecessary (v1 loads fine) — it caused the 0.13.1 doctor false-alarm fix and
   makes a downgrade to pre-0.13 boot empty.
Codex path:
6. All Codex speech — finals, tool and PERMISSION announcements — dies silently if the rollout file is missing
   or its session_meta header doesn't match (only signal: doctor "Codex capture" row). ~+10-line fix: still map
   hook-carried events on capture failure.
7. Undocumented turn_context flags: approvals_reviewer rename → Sonari blocks Codex's auto-reviewer up to 120 s;
   realtime_active rename → double audio over Codex's voice; collaboration-mode rename → plan questions silent.
8. Non-UUID Codex session/turn id → hook dropped before any error; doctor reports healthy.

## Trim-actionable list

REMOVABLE now, nothing that runs is lost (≈390–400 src lines):
- Codex catch-up narrator + model provenance + codex_home plumbing ≈345: pinned to Codex 0.153.4's binary hash;
  installed is 0.154.0 since 2026-09-10 (verified: pin b973d440…, installed 4f859826…) → always falls back to the
  digest, silently; breaks again on every Codex upgrade; reads + copies ChatGPT OAuth tokens on each attempt.
- Legacy snapshot recovery for 4-day-old 0.13.0/0.13.1 states ≈35–40 (codex.py:212-229, legacy_history bits).
- Dead/unreachable code ≈25–30 (`_apply_codex_message` host.py:1012; on_codex_hook route + `__codex_work__` sentinel).
- Claude-side capability gate: 1–3 lines (limit bin/sonari-hook:109 to agent=='codex').
SIMPLIFY keeping Codex (≈300–350 lines, medium risk):
- Worker sleeps on the condition with no timeout when nothing is attached; stat-first polling / keep fd /
  validate header once at attach. (Runtime fix — highest value.)
- Drop attachment persistence across daemon restarts ≈70–90 (also removes the restore blast-radius risk).
- Dedup coordinator _effect/_commit vs existing handlers ≈60–80 (one real drift already).
- Simpler worker/queue for 1–3 sessions ≈50–70. Namespacing machinery ≈20–25.
- Restrict the Codex `ps` tty probe to SessionStart/UserPromptSubmit (saves 2 forks per tool call).
- Restore: drop a bad attachment/row alone instead of booting empty.
INHERENT (price of Codex parity): mapper 396 + reader 190 + coordinator core + identity layer — rollout tailing is
needed for commentary, plans, questions and plan-mode detection (finals alone could come from Stop).
GENERAL FIXES to keep whatever happens: 610cabc permission binding; absolute socket deadlines (0d71672);
wait_for_daemon (needs only a plain ping); subprocess_runner's pipe drain for Claude catch-up.
DOCS: archive/delete ≈9k lines of process residue; strip TEST-MAP's audit trail.

## Repo housekeeping seen (not audited)

51 prunable worktree records (their /private/tmp dirs are gone); 25 live non-main worktrees; 70 local branches:
53 fully merged into main, 17 not (old Windows/PR-era branches, plus build/gate-decisions which is
content-identical to squash c568f43, and fix/codex-native-voice +1).
