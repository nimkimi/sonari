# fix-wave ledger (append-only)
- 2026-08-30 plan committed 1edac62 on build/fix-wave; worktrees sonari-fw-{a..f} created; baseline 1816/1skip/14xfail (56s), HOME residue 0
- 2026-08-30 dispatch: A fable (concurrency-critical), B-F sonnet; reviewers pipelined per implementer DONE (A: opus, rest sonnet); mutation-gate relocated to controller (unsandboxed)
- 2026-08-30 merged fw/f (PASS) + fw/e (PASS) → build/fix-wave 55477e6; suite 1818/1/14 (+ stress flake, rerun alone); D review FAIL (say -v ? under daemon lock on SET_VOICE) → rework after A/B/C via loop-side single-writer idiom
- 2026-08-30 merged fw/a (PASS, opus) + fw/b (PASS) + fw/c (PASS w/ Important) → 9d36127, suite 1848/1/5; integration fixes d2fdb52 (queue peek guard, single neural probe) → 1850/1/5; D rework 3cad8ff on fw/d (loop-side spearcon re-point); reviewers dispatched for both; version → 0.12.0
