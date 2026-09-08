"""Spearcon cache — time-compressed spoken session labels (spec §17.1).

A spearcon is `say -v <voice> -r <rate> -o <key>.aiff "<label>"`, rendered once in
the configured main voice and cached (one voice for everything, owner ruling
2026-08-30 — see `set_voice`). Keying is content-addressed (sha256 of
voice|rate|short_label) so arbitrary folder names can never inject a path, and a
voice/rate change cleanly re-keys. Generation is ALWAYS off the hot path
(non-blocking Popen); a cache miss returns None so the caller falls back to plain
speech this once while the file renders for next time. Zero deps — system `say`
only.
"""
from __future__ import annotations

import hashlib
import itertools
import os
import re
import shlex
import subprocess
from pathlib import Path

# Per-process render sequence: with the pid it makes every render's tmp file
# unique, so concurrent renders can never share (and corrupt) one .part inode.
_RENDER_SEQ = itertools.count()

# path_for()'s "use whatever is published now" default. A distinct sentinel, not
# None: None is a REAL voice value (say's system default), and the two must key
# the same file only by the key formula, never by a defaulting accident.
_PUBLISHED = object()


def _default_voice_lister() -> str:
    """Run `say -v '?'` and return stdout. Raises on any error (non-zero / missing)."""
    result = subprocess.run(
        ["say", "-v", "?"],
        capture_output=True,
        text=True,
        timeout=5,
    )
    if result.returncode != 0:
        raise RuntimeError("say -v '?' exited non-zero")
    return result.stdout


def _voice_is_available(voice: str, lister) -> bool:
    """Return True iff *voice* names a voice in `say -v '?'` output. A line is
    `<name words...> <locale> # <sample>`; the name is everything before the
    locale token, and `sonari voice` lists it BARE (a "(Premium)"/"(Enhanced)"
    qualifier stripped -- platform/macos/tts._parse_listing's rule, mirrored
    here so core stays free of platform imports). Most names are multi-word
    ("Voice 1", "Eddy (English (US))" -- 114 of 185 on the owner's Mac), so a
    first-token match saw none of them and silently dropped -v: the cache then
    rendered the SYSTEM DEFAULT voice (whole-branch review, 2026-08-30). On any
    error (say missing, non-zero exit, parse failure) returns False -- the safe
    fallback (no doomed per-cue Popen)."""
    want = voice.strip().lower()
    try:
        output = lister()
        for line in output.splitlines():
            parts = line.split("#", 1)[0].split()
            if len(parts) < 2:
                continue
            name = " ".join(parts[:-1])
            bare = name.replace("(Premium)", "").replace("(Enhanced)", "").strip()
            if want in (name.lower(), bare.lower()):
                return True
        return False
    except Exception:
        return False


def spearcon_label(folder: str, *, source_name=None) -> str:
    """The short, recognizable label a folder is spoken as in a spearcon: the first
    component on a hyphen/underscore/whitespace split, capped at 12 chars. Real folder
    names are hyphen/underscore-separated, so 'invoice-generator' -> 'invoice', not a
    mid-word 'invoice-gene'. An explicit source prefix stays intact; it is never
    inferred from folder text. Empty/falsy -> ''."""
    if source_name:
        short = spearcon_label(folder) or "another session"
        return "{0} {1}".format(source_name, short)
    if not folder:
        return ""
    parts = re.split(r"[-_\s]+", str(folder).strip())
    return parts[0][:12] if parts else ""


class SpearconCache:
    """The rendered-spearcon store, and a CROSS-THREAD object: `set_voice` runs on
    the speak loop (`host._apply_spearcon_repoint`, off the daemon lock) while
    handlers call `get()`/`path_for()` under it. `self._published` -- the
    (voice, availability, renderable) triple -- IS the whole contract between the
    two: one store on the writer, one read per reader, no lock (delta reviews,
    2026-08-30)."""

    def __init__(self, cache_dir, voice=None, rate: int = 525,
                 popen=None, voice_lister=None) -> None:
        self._dir = Path(cache_dir)
        self._rate = rate
        self._popen = popen or subprocess.Popen
        self._lister = voice_lister or _default_voice_lister
        self._published = (None, False, True)
        self.set_voice(voice)

    @property
    def renderable(self) -> bool:
        """Whether `say` can render this cache's voice at all (False for a Kokoro
        main voice). Read off the published triple, so it can never disagree with
        the voice and availability a render is keyed under -- see `set_voice`."""
        return self._published[2]

    def set_voice(self, voice) -> None:
        """Point the cache at *voice* -- THE configured main voice (one voice for
        everything, owner ruling 2026-08-30; the separate spearcon_voice key is
        retired). None == `say`'s system default. A Kokoro voice cannot be
        rendered by `say`, so the cache becomes unrenderable: get() always misses
        without spawning and every folder cue falls back to plain speech through
        the main voice. Re-keys the cache (voice is part of the key), so a switch
        never replays a stale voice. One `say -v ?` per call, never on the hot
        path."""
        from sonari import kokoro
        if voice is not None and kokoro.is_kokoro_voice(voice):
            renderable, available = False, False
        else:
            # A None voice must never invoke the lister (system default, no -v
            # check needed); a native voice not in the say -v ? listing simply
            # omits -v.
            renderable = True
            available = voice is not None and _voice_is_available(voice, self._lister)
        # Publish AFTER the (blocking) probe, as ONE attribute store: this runs on
        # the speak-loop thread while handlers read get()/path_for() under the
        # daemon lock, and a half-published state (new voice, old availability)
        # would key a render under the new voice without its -v flag -- a wrong-
        # voice file cached for good (whole-branch review, 2026-08-30). A tuple
        # assignment to three attributes is three sequential STORE_ATTRs (_voice
        # first) and publishes exactly that state in between, so the triple lives
        # under ONE name and every reader takes it in a single LOAD_ATTR; assigning
        # _voice last would only move the tear to (old voice, new availability),
        # which caches a wrong-voice file under the OLD key (delta review N-1).
        self._published = (voice, available, renderable)

    def _key(self, label: str, voice, *, source_name=None) -> str:
        short = spearcon_label(label, source_name=source_name)
        raw = "{0}|{1}|{2}".format(voice or "", self._rate, short)
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]

    def path_for(self, label: str, voice=_PUBLISHED, *, source_name=None) -> Path:
        """The cache file *label* is keyed under for *voice* -- by default the
        currently published one. A caller already holding a snapshot passes its own
        voice, so the file it publishes is keyed under the voice it spoke with."""
        if voice is _PUBLISHED:
            voice = self._published[0]
        return self._dir / (self._key(label, voice, source_name=source_name) + ".aiff")

    def get(self, label: str, *, source_name=None) -> "str | None":
        """Cached audio path if it EXISTS, else kick off background generation
        (non-blocking) and return None. Never blocks; never on the hot path.
        A Kokoro main voice makes the cache unrenderable (`say` cannot render
        it): always a miss, and no doomed generation is ever kicked."""
        voice, _available, renderable = self._published    # ONE read (N-1)
        if not renderable:
            return None
        p = self.path_for(label, voice, source_name=source_name)
        if p.exists():
            return str(p)
        self.generate(label, source_name=source_name)
        return None

    def generate(self, label, *, source_name=None):
        """Spawn a non-blocking render of *label*'s short form. `say -o` writes a
        SIBLING temp file (<final>.<render-id>.part) and an atomic same-directory
        rename publishes it — one spawned shell so fire-and-forget is preserved,
        and a killed/failed render can never leave a truncated file that get()
        would treat as a permanent cache hit. The render id (pid + a process
        counter) gives each render its own tmp inode, so two concurrent renders
        of one label race benignly: each mv publishes a COMPLETE file, last
        writer wins. Any spawn error is swallowed (the caller falls back to
        speech). Returns the proc, or None."""
        # ONE read: the voice that keys the file is the voice it speaks with, even
        # if a SET_VOICE lands inside the mkdir below (delta review N-1).
        voice, available, renderable = self._published
        short = spearcon_label(label, source_name=source_name)
        if not short or not renderable:
            return None
        try:
            self._dir.mkdir(parents=True, exist_ok=True)
            p = self.path_for(label, voice, source_name=source_name)
            tmp = p.parent / "{}.{}-{}.part".format(p.name, os.getpid(),
                                                    next(_RENDER_SEQ))
            cmd = ["say"]
            if available:
                cmd += ["-v", voice]
            cmd += ["-r", str(self._rate), "-o", str(tmp), short]
            script = "{0} && mv {1} {2}".format(
                " ".join(shlex.quote(c) for c in cmd),
                shlex.quote(str(tmp)), shlex.quote(str(p)))
            return self._popen(["sh", "-c", script])
        except (OSError, ValueError):
            return None

    def pregenerate(self, labels, *, source_name=None) -> None:
        """Background pre-gen for plain labels, with an optional shared source."""
        self.pregenerate_sources((label, source_name) for label in labels)

    def pregenerate_sources(self, labels) -> None:
        """Warm a (folder, source_name) roster against ONE published snapshot.

        Individual renders retain their own internally consistent voice snapshot;
        a mid-batch voice change must not alter which roster labels need warming.
        """
        voice, _available, renderable = self._published    # ONE read (N-1)
        if not renderable:
            return
        for label, source_name in labels:
            if (spearcon_label(label, source_name=source_name)
                    and not self.path_for(label, voice, source_name=source_name).exists()):
                self.generate(label, source_name=source_name)

    def cleanup(self, max_files: int = 256) -> None:
        """Prune to the *max_files* most-recently-modified .aiff at daemon start
        (stale reclamation; label-keyed orphan detection isn't possible at start —
        no sessions are registered yet). Bounds disk; never raises."""
        # Sweep stale in-flight renders: cleanup runs at daemon start, so any
        # surviving *.part is a dead render (its shell died before the publish).
        try:
            for part in self._dir.glob("*.part"):
                try:
                    part.unlink()
                except OSError:
                    pass
        except OSError:
            pass
        try:
            files = sorted(self._dir.glob("*.aiff"),
                           key=lambda p: p.stat().st_mtime if p.exists() else 0.0,
                           reverse=True)
        except OSError:
            return
        for f in files[max_files:]:
            try:
                f.unlink()
            except OSError:
                pass
