# Delta review — `b894543` (opus seat: correctness & concurrency, adversarial)

Worktree `/Users/Nima.Hakimi/Projects/private/sonari-fixwave`. Diff under review:
`git diff 8ce9e4f b894543`. Base for every RED / before measurement: `8ce9e4f`.
Read + run only — no edits, no commits, no `git checkout` / `stash` / `reset`, and **no
`git worktree add`**: the base and tip trees were materialised with `git archive` into
`$TMPDIR/opus-delta-b894543/{base,head}`, so the shared worktree registry (and the six live
mutation / pin worktrees in it) was never written. `git worktree list` confirms it unchanged.
Every pytest ran under `HOME=/tmp/claude-501/opus-delta-home`; residue checked **after every
run**, always 0.

**Provenance note.** The branch moved once during this review: `5e66158 docs(fix-wave): ledger
through b894543` landed on top. `git diff --stat b894543 HEAD` is `.superpowers/sdd/fix-wave/
LEDGER.md | 5 +++++` — docs only, no `src/` or `tests/`. The in-worktree suite run below
therefore measured exactly `b894543`'s source and tests.

## VERDICT: **MERGE-READY**

No Critical, no Important. One Minor (a residual torn reader the commit's own comment claims
does not exist) and four Notes. Everything the commit set out to do is closed, and — the part
this seat was asked to press hardest — the two refactors are *non-destructive*: five of the six
D-1 entry compositions are byte-identical before and after, and the spearcon keys are
byte-identical across 120 (voice × rate × label) combinations.

| Item | Verdict |
|---|---|
| D-1 — fifth mover, `playback.py:170` | **CLOSED**, and no regression at any reachable entry |
| N-1 — one-store publish | **CLOSED**; invariant proven under a real thread race |
| D-2 — TEST-MAP counts | **CLOSED**, all five numbers re-measured |
| Sixth mover? | **None deliberate.** One pre-existing automatic site (`host.py:160`) — Note 3 |

---

## 1. N-1 — hunting what the spearcon refactor BROKE

### 1a. `renderable` became a read-only property — nothing assigns it, subclasses it, or pickles it

Exhaustive grep over `src/ tests/ scripts/ hooks/ bin/`:

```
$ grep -rn "\.renderable" src/ tests/ scripts/ hooks/ bin/
src/sonari/spearcon.py:191:        if not self.renderable:
tests/test_spearcon.py:270:    assert cache.renderable is False
tests/test_spearcon.py:275:    assert cache.renderable is True

$ grep -rnE "renderable[[:space:]]*=" src/ tests/ scripts/ hooks/ bin/
src/sonari/spearcon.py:116:            renderable = True                                   # local
src/sonari/spearcon.py:148:        voice, _available, renderable = self._published        # unpack
src/sonari/spearcon.py:169:        voice, available, renderable = self._published        # unpack
```

Three reads, zero assignments — the only three `renderable =` hits are a local and two tuple
unpackings inside `spearcon.py` itself. No `SpearconCache` subclass exists anywhere (`grep -rn
SpearconCache` returns only constructions, two `monkeypatch.setattr`/`mock.patch` *replacements*
of the class in `test_boot_cue.py:64` and `test_daemon_main.py:64`, and the unrelated
`FakeSpearconCache` in `tests/daemon_helpers.py:7`, whose surface is `get / generate /
pregenerate / cleanup / set_voice` — **it never had a `renderable` attribute**, so daemon-level
fakes are untouched by the change). No `pickle`, `deepcopy` or `copy.copy` anywhere in `src/`.

The property really is read-only, and really does read the triple:

```
set_voice          ['LOAD_ATTR is_kokoro_voice', 'LOAD_ATTR _lister', 'STORE_ATTR _published']
get                ['LOAD_ATTR _published', 'LOAD_ATTR path_for', 'LOAD_ATTR exists', 'LOAD_ATTR generate']
generate           ['LOAD_ATTR _published', 'LOAD_ATTR _dir', 'LOAD_ATTR mkdir', 'LOAD_ATTR path_for', ...]
path_for           ['LOAD_ATTR _published', 'LOAD_ATTR _dir', 'LOAD_ATTR _key']
renderable(fget)   ['LOAD_ATTR _published']
pregenerate        ['LOAD_ATTR renderable', 'LOAD_ATTR path_for', 'LOAD_ATTR exists', 'LOAD_ATTR generate']

renderable is a property: True
renderable has a setter : None
assignment raises: AttributeError property 'renderable' of 'SpearconCache' object has no setter
```

`set_voice` compiles to **exactly one** `STORE_ATTR _published` (it was three sequential
`STORE_ATTR`s at `8ce9e4f`, `_voice` first — the state N-1 reported). `get`, `generate`,
`path_for` and the property each take **exactly one** `LOAD_ATTR _published`. `pregenerate` does
not — see Minor 1.

### 1b. `path_for`'s new second parameter changes no key, and no caller's meaning

Every caller: `spearcon.py:151` and `:175` pass `(label, voice)` positionally where the second
positional *is* `voice`, the only added parameter; `spearcon.py:194` (`pregenerate`) and all
eleven test call sites pass one argument and get the sentinel default. No caller can mean
anything different than it did.

Byte-compare of the sha256 keys, both modules loaded side by side in one interpreter
(`$TMPDIR/opus-delta-b894543/keycmp.py`) — 8 voices × 3 rates × 5 labels = 120 key comparisons
plus 24 published-state comparisons:

```
voice                | rate | label        | old key          | new key          | ==
None                 |  525 | 'backend'    | 736a4569e8c0af5e | 736a4569e8c0af5e | OK
'Samantha'           |  525 | 'backend'    | 0d0fff69ccab6b1a | 0d0fff69ccab6b1a | OK
'Voice 1'            |  525 | 'backend'    | 6a49fad4b01b9e56 | 6a49fad4b01b9e56 | OK
'Alex'               |  525 | 'backend'    | 0b434e3e2f4b1b62 | 0b434e3e2f4b1b62 | OK
'af_heart'           |  525 | 'backend'    | f89a149daf8d2606 | f89a149daf8d2606 | OK
'am_michael'         |  525 | 'backend'    | f753b0b7f9e876b1 | f753b0b7f9e876b1 | OK
'Nonexistent Voice'  |  525 | 'backend'    | 7310b6db1a9808e6 | 7310b6db1a9808e6 | OK
''                   |  525 | 'backend'    | 736a4569e8c0af5e | 736a4569e8c0af5e | OK
                              ... 120 rows, all OK ...

REAL None passed explicitly  : 736a4569e8c0af5e.aiff
sentinel default (published) : 736a4569e8c0af5e.aiff
old, voice=None              : 736a4569e8c0af5e.aiff

MISMATCHES: 0
```

A **real `None` voice keys exactly what it keyed before**, and keys identically whether it
arrives explicitly or through the sentinel — the `_PUBLISHED` sentinel is doing what its comment
claims (it distinguishes "unspecified" from "the system default" at the *parameter*, while the
`voice or ""` formula keeps them keying the same file, as it always did). The published triple
`(voice, available, renderable)` also matched `(old._voice, old._voice_available,
old.renderable)` on all 24 (voice, rate) combinations — no reachable state changed shape. **No
cached spearcon on the owner's disk is orphaned by this commit.**

### 1c. Is the snapshot discipline complete? — the invariant, stated exactly

> **The invariant the code now guarantees:** every render `generate()` spawns writes its `.aiff`
> under the sha256 key of the *same* published voice whose availability decided the `-v` flag on
> that same command line — key and flag come out of one `_published` read, so no file can ever be
> published under a voice it did not speak with.

That **is** the invariant the comments claim (`spearcon.py:167-168` "the voice that keys the file
is the voice it speaks with, even if a SET_VOICE lands inside the mkdir below";
`spearcon.py:118-128` "a half-published state (new voice, old availability) would key a render
under the new voice without its `-v` flag"). It is *not* the stronger, false claim "the file is
keyed under the currently-published voice" — a render can still land under a voice that has since
been replaced, which is harmless (it ages out through `cleanup()`) and inherent to any lock-free
publish.

**`get()` snapshots and then calls `generate()`, which snapshots again — can that second read
produce a mis-keyed file or a miss that never renders? No, on both counts.**
`get()`'s snapshot is used only for its own `path_for` existence probe; on a miss it returns
`None` unconditionally, so the caller falls back to speech whatever `generate` then does.
`generate()`'s own snapshot is internally consistent, so the file it publishes still satisfies
the invariant — under the *new* voice if the switch beat it, which is the correct file to render.
Nothing is lost: the next `get()` snapshots the new voice and hits it. The only residue is one
extra cache miss across a voice switch, which is the *point* of putting the voice in the key.

**Driven proof, and proof the probe is sharp.** `$TMPDIR/opus-delta-b894543/racestress.py` runs
four renderer threads against a switcher thread rotating `Samantha → Alex → Voice 1 → af_heart`,
with `_dir.mkdir` replaced by a sleeping proxy (the widest window inside `generate`, and the one
the shipped pin drives deterministically). Every native voice is in the lister, so `available` is
True for all of them: a spawned script **must** carry `-v X` and **must** publish to `key(X)`.

```
--- 8ce9e4f  (base) ---
renders spawned            : 10
renders with NO -v flag    : 4
TORN (flag != keyed voice) : 4
    spoke with -v None         but published under 'af_heart''s key
    spoke with -v None         but published under 'af_heart''s key
    spoke with -v None         but published under 'af_heart''s key
    spoke with -v None         but published under 'af_heart''s key
INVARIANT: *** VIOLATED ***

--- b894543  (tip) ---
renders spawned            : 24
renders with NO -v flag    : 0
TORN (flag != keyed voice) : 0
INVARIANT: HOLDS

base violations: 8  tip violations: 0
```

The base tears under a *real* thread race, not just under the pin's instrumented straddle; the
tip holds. (The tip spawns more and tears none because it short-circuits early whenever its own
snapshot is the Kokoro voice — the correct behaviour.)

### 1d. The pin is not hollow, and it was RED

Both new tests run against the `8ce9e4f` tree (`$TMPDIR/.../base`, the two test files copied
over wholesale — they are append-only, see §5). The tree identity was verified first, because
the venv carries an editable install pointing somewhere else entirely
(`sonari.__file__ = /Users/Nima.Hakimi/Projects/private/claude-tts/src/sonari/__init__.py`);
`tests/conftest.py:1-10` prepends `<repo_root>/src` at position 0, which shadows it:

```
SONARI_FILE= /private/tmp/claude-501/opus-delta-b894543/base/src/sonari/__init__.py
SPEARCON_FILE= /private/tmp/claude-501/opus-delta-b894543/base/src/sonari/spearcon.py
HAS_PUBLISHED= False
HAS_FIVE_MOVERS= False
```

Then:

```
FAILED tests/test_muted_read_gestures.py::test_crossed_stop_session_start_off_a_muted_read_ends_the_read
       - AssertionError: assert ['old line 1', 'old line 2'] == []
FAILED tests/test_spearcon.py::test_generate_renders_one_published_snapshot_across_a_mid_flight_set_voice
       - AssertionError: the render dropped the -v it was keyed under:
         say -r 525 -o .../f89a149daf8d2606.aiff.37120-0.part backend && mv ...
2 failed in 0.12s
--- exit 1 ---
HOME residue: 0
```

Both are **assertion** failures, not collection errors, and each fails for the reason its
docstring claims. Note the base key in that message: `f89a149daf8d2606` is exactly the
`af_heart` key from the table in §1b — at `8ce9e4f` the render published under the Kokoro voice's
key while speaking with **no `-v` at all**. That is the defect, byte-identified.

---

## 2. D-1 — correct at every reachable entry, including the live-speaker non-regression

`src/sonari/daemon/features/playback.py:170` (`voice_leaves(ctx.host, sessions.speaker())`)
immediately before `:171` (`sessions.set_speaker(fg)`).

The whole entry space of that branch was driven with `make_daemon`, reusing the *shipped*
helpers (`_msg`, `_muted`, `_muted_read_in_progress`, `_remainder` imported verbatim from
`tests/test_muted_read_gestures.py`, so the setup is byte-identical to the pin's). The same
probe file was run against **both** commits.

**At `b894543` (after):**

```
=== (a) LIVE speaker B, crossed ctrl-cmd-S start of muted C ===
before: speaker = B  workspace = C  B.stopped = False
before: B queue = [('B live line 1', False), ('B live line 2', False)]
after : speaker = C
after : B queue = [('B live line 1', False), ('B live line 2', False)]
>>> LIVE READ PRESERVED
>>> spoken once the voice returns to B: ['B live line 1', 'B live line 2']

=== (a2) LIVE B mid nav-read, crossed ctrl-cmd-S start of muted C ===
before: B queue = [('old line 1', False), ('old line 2', False)]
after : speaker = C
after : B queue = [('old line 1', False), ('old line 2', False)]

=== (b) speaker() is None ===
before: speaker = None  workspace = C
after : speaker = C  (no exception raised)
after : C queue = [('Resumed.', False)]

=== (c) un-crossed: speaker() == fg, mid read-through-mute ===
before: speaker = B  workspace = B
before: B queue = [('old line 1', True), ('old line 2', True)]  remainder = ['old line 1', 'old line 2']
after : speaker = B  B.stopped = False
after : B queue = [('Resumed.', False)]  remainder = []
>>> spoken: ['Resumed.']

=== (d) crossed, muted B whose queue is ORDINARY backlog ===
before: B queue = [('B backlog 1', False), ('B backlog 2', False)]
after : speaker = C
after : B queue = [('B backlog 1', False), ('B backlog 2', False)]

=== (e) crossed, muted B with a MIXED queue ===
before: B queue = [('old line 1', True), ('old line 2', True), ('B ordinary backlog', False)]
after : speaker = C
after : B queue = [('B ordinary backlog', False)]

=== (f) where-am-I after the crossed ctrl-cmd-S start ===
before: B remainder = ['old line 1', 'old line 2']
after : B remainder = []  speaker = C
>>> ctrl-cmd-W SAID: ['Voice and keyboard: charlie 3, playing. Also: 1 bravo, muted, 4 unheard. Plus one quiet.', 'Resumed.']
```

**At `8ce9e4f` (before) — the same file, same order:**

```
(a)  ... >>> LIVE READ PRESERVED / spoken once the voice returns: ['B live line 1', 'B live line 2']
(a2) after : B queue = [('old line 1', False), ('old line 2', False)]
(b)  after : speaker = C  (no exception raised) / C queue = [('Resumed.', False)]
(c)  after : B queue = [('Resumed.', False)]  remainder = []   >>> spoken: ['Resumed.']
(d)  after : B queue = [('B backlog 1', False), ('B backlog 2', False)]
(e)  after : B queue = [('old line 1', True), ('old line 2', True), ('B ordinary backlog', False)]
(f)  after : B remainder = ['old line 1', 'old line 2']
     >>> ctrl-cmd-W SAID: ['Voice and keyboard: charlie 3, playing. Also: 1 bravo, muted, 2 waiting, 2 unheard. ...']
```

Read the two together, per entry:

| entry | before | after | verdict |
|---|---|---|---|
| (a) **live un-muted speaker mid-read** | preserved, still speaks | preserved, still speaks | **byte-identical — no regression** |
| (a2) live B mid nav-read | preserved | preserved | byte-identical |
| (b) `speaker() is None` | `speaker = C`, no raise | `speaker = C`, no raise | byte-identical |
| (c) un-crossed, `speaker() == fg` | remainder gone (queue clear) | remainder gone (queue clear) | byte-identical |
| (d) muted B, ORDINARY backlog only | untouched | untouched | byte-identical — **no collateral** |
| (e) muted B, MIXED queue | both halves kept | only the through-mute half dropped | **precise: exactly the read, nothing else** |
| (f) ⌃⌘W readout | "2 waiting, 2 unheard" | "4 unheard" | **the phantom is gone, the content is still counted** |

Five of the seven compositions are byte-identical across the commit; the two that change are
exactly the two D-1 named. The live-speaker non-regression the lens asked for is (a) and (a2),
and it holds twice over — B's queue survives *and* the lines still speak when the voice returns.

**Why (c) is safe, mechanically:** `st.stopped = False` is set at `playback.py:163`, seven lines
*before* the new call, so when `speaker() == fg` the `voice_leaves` guard (`st.stopped`) is
already False and the call is a provable no-op — the comment's "A no-op in the un-crossed case"
is true for a slightly different reason than it says (the un-mute, not the identity), and either
way `_drop_pending(st.queue.clear())` on the next line is a strict superset of
`_end_through_mute` for accounting, since `_drop_pending` runs over everything it removes.

---

## 3. Sixth movers — the complete enumeration, each one driven

`sessions._speaker` is written at exactly four places in `src/` (`grep -rn "_speaker\s*="`):
`sessions.py:121` (`set_foreground`), `:131` (`set_speaker`), `:189` (`unregister`), `:293`
(`focus`). Nothing else touches the voice owner — `set_os_focus` moves `workspace()` only, and
`register()` is `_record()` alone. So the mover set is the union of every caller of those four.

| # | site | writes | can a muted read be moved off it without `voice_leaves`? |
|---|---|---|---|
| 1 | `chooser.py:220` `focus(target)` | fg+voice | No — `voice_leaves` at `:219` |
| 2 | `focus.py:116` `focus(target)` (⌃⌘J) | fg+voice | No — `voice_leaves` at `:115` |
| 3 | `navigation.py:137` `focus(target)` (crossed nav) | fg+voice | No — `voice_leaves` at `:136` |
| 4 | `playback.py:307` `focus(target)` (crossed ⌃⌘D) | fg+voice | No — `voice_leaves` at `:306` |
| 5 | `lifecycle.py:95` `set_foreground(session)` (Policy-A take) | fg+voice | No — `voice_leaves` **twice**, `:93` (leaving) and `:94` (taken) |
| 6 | **`playback.py:171` `set_speaker(fg)` (⌃⌘S START)** | voice | **No — `voice_leaves` at `:170`. THIS COMMIT.** |
| 7 | `chooser.py:227` `set_speaker(None)` (Fork-2 release) | voice | No for the old speaker (ended at `:219`); a *pre-existing* strand on the target survives — pre-existing, out of delta scope |
| 8 | `host.py:530` `_sanction_dead_read` `set_speaker(session)` | voice | **No — guarded on `speaker() is None`; driven below** |
| 9 | `host.py:1544` keep-going `set_speaker(next_sess)` | voice | **No — unreachable off a stopped speaker; driven below** |
| 10 | `host.py:160` `_release_dead_speaker` `set_speaker(None)` | voice | **YES — it strands. Automatic, dead session only. Pre-existing → Note 3** |
| 11 | `sessions.py:189` `unregister` (SESSION_END) | voice | No — nulls the speaker only when the *departing* session held it, and clears+pops that session's own stream; driven below |

Driven (`$TMPDIR/opus-delta-b894543/head/tests/test_zz_opus_sixth_mover.py`, at `b894543`):

```
=== keep-going, muted B mid-read, live A with a backlog ===        (site 9)
start : speaker = B  B remainder = ['old line 1', 'old line 2']
  tick 0: speaker=B B remainder=['old line 2']
  tick 1: speaker=B B remainder=[]
  ... ticks 2-9: speaker=B B remainder=[]
>>> spoken: ['old line 1', 'old line 2']
>>> keep-going STRANDED the read: False

=== _sanction_dead_read with the voice already on a muted read ===  (site 8)
before: speaker = B  B remainder = ['old line 1', 'old line 2']
after : _sanction_dead_read('D') -> True  speaker = B  B remainder = ['old line 1', 'old line 2']

=== SESSION_END on an unrelated session ===                         (site 11)
before: speaker = B  B remainder = ['old line 1', 'old line 2']
after : speaker = B  B remainder = ['old line 1', 'old line 2']

=== chooser Fork-2 release onto a muted target ===                  (site 7)
before: speaker = B  B remainder = ['old line 1', 'old line 2']
after : speaker = A  B remainder = []

=== _release_dead_speaker on a muted read (dead B) ===              (site 10)
before: speaker = B  B remainder = ['old line 1', 'old line 2']   liveness(B) = live
after kill: liveness(B) = dead
  tick 0: speaker=None B remainder=['old line 1', 'old line 2']
  tick 1: speaker=None B remainder=['old line 1', 'old line 2']
  tick 2: speaker=None B remainder=['old line 1', 'old line 2']
>>> spoken: []
```

Site 9 is the one the last two reviews reasoned about; this run settles it empirically — keep-going
does not merely refrain from stranding, it **delivers** the read (both lines spoken) and keeps the
voice on B for ten ticks even with a fat live backlog on A begging to be adopted. The `held`
re-check inside the lock (`host.py:1514`) is why: a through-mute head makes `item` non-None, and
anything else sets `held = True`; the keep-going condition needs `item is None and not held`, so
neither shape can open it.

**There is no sixth *deliberate* mover.** The one remaining site that strands is site 10, which is
automatic and dead-session-only — Note 3.

---

## 4. Findings

### Minor 1 — `pregenerate()` is still a three-read torn reader, and `set_voice`'s comment says no reader is

`src/sonari/spearcon.py:189-195`. `set_voice`'s new comment (`:124-126`) claims "the triple lives
under **ONE** name and **every reader** takes it in a single `LOAD_ATTR`". The bytecode says
`pregenerate` takes three-to-four:

```
pregenerate  ['LOAD_ATTR renderable', 'LOAD_ATTR path_for', 'LOAD_ATTR exists', 'LOAD_ATTR generate']
```

— `self.renderable` (read 1, through the property), `self.path_for(label)` with the sentinel
default (read 2), then `self.generate(label)` (read 3). It is the one method the refactor did not
convert.

**Why this is Minor and not Important:** it cannot publish a mis-keyed file. `generate()`
re-snapshots, so whatever it renders is internally consistent; the worst outcome of a `set_voice`
landing between reads 2 and 3 is that a pre-generated file lands under a different key than the
one the existence check probed — a redundant render, or a pre-gen skipped for the new voice that
`get()` then renders lazily on first use. Nothing wrong is ever spoken and nothing wrong is ever
cached. It is a broken *claim* plus a reader that will bite whoever next edits this method
believing the invariant is total.

**Suggested fix** (three lines, the same idiom as `get()`):

```python
def pregenerate(self, labels) -> None:
    """Background pre-gen (SessionStart) for known labels; skips cached ones."""
    voice, _available, renderable = self._published      # ONE read (N-1)
    if not renderable:
        return
    for label in labels:
        if spearcon_label(label) and not self.path_for(label, voice).exists():
            self.generate(label)
```

Alternatively, narrow the comment at `:125` from "every reader" to "every reader on the render
path (`get`, `generate`, `path_for`)" and say why `pregenerate` does not need it.

### Note 1 — `SpearconCache` still has no class docstring naming it a cross-thread object

`src/sonari/spearcon.py:83`. Asked for by the whole-branch opus review and repeated as the tail
of delta N-1; the class still goes straight from `class SpearconCache:` to `def __init__`. The
contract now lives in three inline comments (`set_voice:118`, `generate:167`, the `renderable`
property `:95`), which is materially better than at `8ce9e4f` but still leaves a reader of
`__init__` with no signal that `_published` is a lock-free publish read from another thread. One
sentence — "`set_voice` runs on the speak-loop thread (`host._apply_spearcon_repoint`,
`host.py:1408-1422`) while handlers read `get()`/`path_for()` under the daemon lock; the
`_published` triple is the whole cross-thread contract" — would close it.

### Note 2 — the ⌃⌘S START fork still does not `speaker.cancel()`, so one abandoned line finishes

`src/sonari/daemon/features/playback.py:163-172`. All four `focus()` movers call
`speaker.cancel()` right after the move; this fork never did and still does not. A through-mute
line already *in flight* when the crossed ⌃⌘S lands therefore finishes speaking after the voice
has nominally moved to `fg`. It is never re-queued (`host.py:1637` re-queues a cut item only
`if ... not item.through_mute`), so nothing strands and nothing repeats. Pre-existing and
unchanged by this commit; arguably the better behaviour (no mid-word cut). Recorded only because
the new `voice_leaves` call site now sits in a fork whose in-flight discipline differs from the
four it was copied from, and `voice_leaves`'s docstring lists all five together without saying so.
Same class as delta N-5.

### Note 3 — `_release_dead_speaker` is the one remaining site that strands a muted read, and it does

`src/sonari/daemon/host.py:160`. Driven above: the voice is on a muted B mid read-through-mute,
B's tty dies, and the next speak-loop tick releases the voice with `set_speaker(None)` while B's
remainder stays in the queue for every subsequent tick. Two lines nothing can deliver, still
counted "waiting" by ⌃⌘W — exactly D-1's symptom, at the one site the doctrine deliberately does
not cover.

Not raised higher because (i) it is pre-existing and untouched by this commit, (ii) it is
automatic, not a deliberate press, so the doctrine as written ("a **deliberate** move that takes
the voice off a muted read ends the read") does not claim it, and (iii) the abandoned session is
`liveness() == "dead"`, and if it ever revives it does so through a submit, whose
`on_set_foreground` backstop (`lifecycle.py:94`, `voice_leaves(host, session)` on the session
being *taken*) clears the strand before anything can speak. Previously logged as delta N-6; this
is the first driven evidence for it. If the owner wants the enumeration closed rather than
scoped, `voice_leaves(host, fg)` before `host.sessions.set_speaker(None)` at `host.py:160` is the
one-line completion, with the same no-op safety as everywhere else.

### Note 4 — `_PUBLISHED` is an identity sentinel, so a second import of the module breaks the default

`src/sonari/spearcon.py:29`. `path_for`'s default is compared with `is`, so a `SpearconCache`
built from one import of `sonari.spearcon` and a `_PUBLISHED` taken from another (an
`importlib.spec_from_file_location` load, a `reload`) would not match and the sentinel would be
keyed as a literal voice. Unreachable in the daemon (one import, `bootstrap.py:138`) and in the
suite; recorded only because this review's own key-comparison harness had to load the module
twice, which is exactly the shape that would hit it. No action suggested.

---

## 5. Test-tamper audit

```
$ git diff --numstat 8ce9e4f b894543 -- tests/
18   0   tests/test_muted_read_gestures.py
39   0   tests/test_spearcon.py

$ git diff 8ce9e4f b894543 -- tests/ | grep -c "^-"
2
$ git diff 8ce9e4f b894543 -- tests/ | grep "^-"
--- a/tests/test_muted_read_gestures.py
--- a/tests/test_spearcon.py
```

**Zero deleted lines.** The only two `^-` lines in the whole test diff are the two `--- a/...`
diff headers. No pre-existing test body, assertion, docstring, helper or fixture was touched;
both changes are pure appends of one new test function each. No `xfail`/`skip` marker was added
anywhere, no assertion weakened, no helper repurposed. Nothing in this commit qualifies as a
tamper item.

Both new tests assert on real behaviour, not on a mock: the D-1 pin asserts `sessions.speaker()
== "C"` **and** `_remainder(daemon) == []` where `_remainder` reads `daemon._stream("B")
.queue._items` — the *other* stream, so the `st.queue.clear()` on the following source line
cannot satisfy it. The N-1 pin asserts both halves of the invariant (`-v Samantha` present **and**
the Samantha-keyed path in the published `mv` target), so dropping either the flag or the key
fails it.

---

## 6. Suite, residue, docs

```
$ sh suite.sh                    # cwd = the fixwave worktree, HOME=/tmp/claude-501/opus-delta-home
1865 passed, 1 skipped, 5 xfailed in 55.72s
--- exit 0 ---
HOME residue: 0
worktree dirty? ---
--- end                          # git status --porcelain empty: the run wrote nothing
```

Exactly the author's measured line. The known timing flake
(`test_concurrency_guards.py::test_stress_no_lost_duplicated_or_resurrected_item`) passed
in-suite; no rerun needed. `find "$SAC" -mindepth 1 | wc -l` was **0** after every single run in
this review (RED probe ×2, D-1 drive ×2, sixth-mover drive ×2, count sweeps, race stress, full
suite). Nothing under `~/.sonari`, `~/.local/bin` or `~/.claude` was read or written; `sonari
install` was never run; the shared worktree registry is byte-identical (`git worktree list`
still shows all six mutation/pin worktrees at their own commits).

**D-2, all five numbers re-measured** (`pytest --collect-only`, from the worktree):

| TEST-MAP claim | line | measured | ✓ |
|---|---|---|---|
| **1870** after the fix wave (1865 passed + 5 xfailed) | `:12` | `1870 tests collected` | ✓ |
| the 1 skipped is a MODULE-level skip, not in a collect-only count | `:13-15` | 1870 = 1865 + 5 exactly; the skip adds 0 | ✓ |
| doctor cluster **80** | `:99` | `80 tests collected` | ✓ |
| `test_doctor_speech_path.py` **24 of 80 (30%)** | `:103` | `24 tests collected`, 24/80 = 30% | ✓ |
| voiceout/spearcon cluster **~33** | `:128` | `33 tests collected` | ✓ |

Also spot-checked the row the commit *did not* touch: the muted cluster claims **60**, and
`test_muted_confirmations + test_muted_empty_answers + test_muted_press_receipts +
test_muted_read_gestures` now collect **60** — the prior review's 59 became 60 with this commit's
own new test, so leaving that row alone was correct, not an oversight.

```
$ .venv/bin/python scripts/gen_docs.py --check
gen_docs exit: 0
```

Clean, and `git status --porcelain` stayed empty across it — the `voice_leaves` docstring rewrite
does not desynchronise generated docs.

---

## 7. Seams checked and clean

- **`_published`'s reachable shapes are exactly three** — `(None, False, True)`, `(native,
  True|False, True)`, `(kokoro, False, False)`. `available=True` with `voice=None` is impossible
  (`:117` guards `voice is not None and ...`), so `cmd += ["-v", voice]` can never be handed
  `None`. Confirmed identical to `8ce9e4f` for all 24 (voice, rate) combinations in §1b.
- **`_rate` is not part of the published triple — and does not need to be.** It is written once,
  in `__init__` (`spearcon.py:87`); there is no `set_rate`, and `SET_RATE` re-points the
  `Speaker`, not the cache (`speaker.py:193`). The tear the refactor removed from the voice did
  not silently relocate to the rate.
- **`set_voice` is not a read-modify-write** — it recomputes the triple from its argument, so two
  concurrent calls cannot corrupt each other (last writer wins). In production there is only one
  caller anyway, on one thread: `host._apply_spearcon_repoint` (`host.py:1408-1422`), on the
  speak loop's lock-free top, with the pending voice swapped out under the lock before the probe.
- **`voice_leaves`'s lock contract still holds at the new site.** `on_stop_session` is a
  `@handler`, so `playback.py:170` runs inside the dispatch transaction — the contract
  `_end_through_mute` states (`host.py:616-618`).
- **`voice_leaves`'s grain is unchanged.** `_end_through_mute` removes only `it.through_mute`
  items (`host.py:619`); entry (d) and (e) above are the driven proof that ordinary backlog on the
  abandoned stream survives untouched.
- **The docstring's mover list is now accurate.** Five named, five in the source, and §3's table
  finds no sixth deliberate one.

## 8. Recommended (none blocking)

1. **Minor 1** — convert `pregenerate()` to the one-read idiom, or narrow `set_voice`'s "every
   reader" claim.
2. **Note 1** — one class docstring on `SpearconCache` naming the cross-thread contract.
3. **Note 3** — if the mover enumeration is to be closed rather than scoped, `voice_leaves(host,
   fg)` before `host.py:160`.
