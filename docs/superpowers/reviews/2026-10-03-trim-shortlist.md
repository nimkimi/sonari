# Sonari trim — feature shortlist (round 3), 2026-10-03

Source: workflow `wf_56c9b279-33d` (4 cluster finders + 4 adversarial verifiers, opus; completeness
critic, fable), all claims re-verified at `c25ecdf` (v0.13.2). Raw: `scratchpad/e3-review/shortlist/research-raw.json` in the main checkout (untracked).
25 raw candidates → deduped/merged into 11 owner questions + delegated riders.
Usage evidence is STRUCTURAL throughout — no per-chord or per-action fire counter exists.
None of the recommendations reverses a CENSUS.md line-6 owner ruling. Spec statements they touch
are named per item.

## Owner questions (asked as Q7–Q17 in chat)

| Q | Item (raw ids) | Recommendation | Size (approx) | Why / main objection |
|---|---|---|---|---|
| Q7 | Terminal commands as the hotkey backup (CLI-twin principle; H1, H6, P4-1) | A: keep a WORKING terminal path for quiet / speed / headset: `sonari stop` = stop everything (today it only cuts the current reply; keep-going moves the voice on), a second `sonari stop` un-stops; `sonari rate N` announces the new rate (1 line, census RL4 defect); `sonari keepalive` stays (only mid-session Bluetooth recovery while he keeps typing) | ~±20 | Claude can run CLI verbs for him (he dictates; agents can't press chords); CLI survives a dead hotkeyd. Rejected: census 13 "keep, honest text"; E-2 MAP:416 merge-3-stops (Decision 5 kept skip; ⌃⌘M one-way); hotkeys-only cut. |
| Q8 | Teaching: first-time tips, "What can I do?" key, learn mode, "press the option's number" cue, held bind-verb (C3-1, C3-2, critic) | A: cut it all | −~240 src, −~500 test | Dark twice (no chord; tips only at 'everything', he runs 'medium'); HIS INSTRUMENT ruling. Objection: learn mode is the only one-key eyes-free "what does this key do"; E-3 wanted a one-week trial (option B). |
| Q9 | Kokoro neural voices (H2 + P4-5) | A: cut the add-on now | −~470 src, ~500 MB (kokoro 337M + venv 161M) | Never spoke to him; voice is native "Voice 1"; under ONE VOICE a Kokoro main voice makes call-sign spearcons unrenderable. This shortlist is the deferred D0+D1 "later gate" (on-disk spec, untracked). Both cut and census-19a move the daemon to system Python 3.9.6: compile+import verified by the critic; SPEAKING path must be boot-verified in the build. Option B = audition af_heart vs Voice 1 first. |
| Q10 | Reply-by-reply nav ⌃⌘↑/↓ broken by tool lines filling the 200-item history (c1) | A: fix — evict tool lines before prose | +25–45 src, +5–10 tests | C9 root cause; only way to re-hear an earlier reply. Pulls Direction 2's booked "kind-aware retention floor" forward (Direction 5 was ruled before 2 — say so). "Arrows read tool lines at medium" is NOT included: spec §9 lets deliberate presses pull past verbosity — an ear question. Touches Codex insert_complete/turn_ids → coordinate with the Codex wave. |
| Q11 | Ghost sessions never leave the roster (c3) | A: prune at restore using roster ∪ stream ∪ history keys; empty-entries rows have no age signal | +10–20 src, 2–4 tests | Numbers >9 can't be dialled (hotkeyd registers 1–9 only) yet announces still teach them; ⌃⌘1 answers with an error tone. Risk: an idle live session may get a new number after a restart. Do BEFORE Q12. |
| Q12 | Landing cues drop the session number; ⌃⌘W speaks digits in two orders (c2) | B: fix only ⌃⌘W's two word orders now; keep landing cues number-free; re-measure collisions after Q11 | small | Option A (digit in every landing cue) reverses chooser spec §6/§7 and makes every jump a beat longer; most collisions were ghosts + sessions started in $HOME. Wording to his ear. |
| Q13 | ⌃⌘O "Re-read the options" vs ⌃⌘D "Jump to the decision" (C3-3) | C: keep both keys; fix both defects (⌃⌘O targets workspace() not foreground(); ⌃⌘D re-reads a live already-heard ask instead of "No decision here.") | +~12 src | Merge (A) saves ~20 lines but retires a bound daily-recovery key (AskUserQuestion is the daily ask; arbitration spec §8 "No hotkey is a cut candidate"). |
| Q14 | Config keys (H3/C3-4a, c6, riders) | Retire `summary_voice` (finishes ONE VOICE; replaces census B4); merge history_cap+backlog_cap into one constant ONLY if Q10 = fix (else the knob is his only C9 workaround); KEEP summary_model, restore_max_age_hours, focus_follow, keepalive_enabled, submit_ack_enabled | −~45 src | summary_voice leftovers are dead code (host._installed_voices etc.). |
| Q15 | Sentence batching (minqueue mechanism; H5) | A: cut the mechanism (read every sentence immediately) | −~45 src / 9 files incl. 4 Codex sites | No-op at his value 1; above 1 rewinds double-speak (T4). Partially reverses E-2's "keep the key" (weeks old); new evidence = 4 Codex sites grew around it. Land with/after wave 1's verb removal. |
| Q16 | "Prompt received" chime (H4) | B: one listen, then on-by-default or cut | ±12 src | Only cue for "did my dictated prompt land?"; parked for an audition that never ran. Cutting settles an ear question without his ear. |
| Q17 | Doctor cleanup (P4-2, P4-3, P4-4) | Yes: drop 4 rows that can't fail (say, afplay, swiftc shim, hooks installed — fold a REAL `xcode-select -p` check into the hotkeyd row); one row per process (orphan daemon must stay a failure); make "try sonari doctor" re-arm after a recovered utterance (+1 line) | −~35 src | "N checks passed" becomes all rows that can actually fail. |

## Delegated riders (no question; stated to him in one line each)

- c5: delete unreachable nav code (`first`/`last` targets, `last_message`/`nth_last_message`, `sessions.should_speak → is_foreground` chain); update protocol.py:23 / history.py:6 comments; tamper-audit test_permission_expiry.py:41,95 oracles.
- C3-5/P4-6: replace the two duplicate PreToolUse matcher blocks in hooks/hooks.json with a test pinning that AskUserQuestion/ExitPlanMode route through the catch-all (live state.json shows ONE choice entry per question — the runtime already collapses them; the test is the insurance).
- H7: drop `best_voice()` and install's fake "best enhanced voice" line; print the configured voice; fix README:237-238, :248, :314.
- P4-7: `disable-model-invocation: true` on commands/uninstall.md (keeps his /sonari:uninstall; agents can't invoke it).
- c4: chooser contract — voice must not move while ⌃⌘Tab is held (STALE_S-aware guard on keep-going), previews say ", decision" (wording to his ear).
- Census 7b: keep the four one-impl platform Protocols (census KEEP; zero user surface). Census 24: don't build usage counters.

## Sequencing and overlaps

- Order: Q11 (ghosts) before Q12 (names); Q15 (batching) before Q10 (nav — T4 vanishes by deletion, same handler); Q10 before Q14's cap constant.
- Codex-wave overlaps (coordinate): Q10 (history eviction touches Codex insert_complete/turn_ids), Q11 (Codex attachments pruned alongside), Q16 (codex.py submit_ack gate), Q15 (codex.py 4 sites), Q13 (README:90-92 Codex re-read paragraph; codex.py st.options).
- Wave-1 overlaps: Q15 after the minqueue verb removal; hooks.json rider after the idle_prompt edit; Q17 after the doctor launcher/reachability fold.
- If Q7=A and Q13=C: census row 10 ("foreground() retires as a gesture target") closes for ⌃⌘O by the targeting fix.
- If Q8=A and census 21 (⌃⌘L default) ever executes, every ACTION has a default chord and the unbound-action machinery goes vacuous (cleanup rider then).
