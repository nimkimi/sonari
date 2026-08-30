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


def spearcon_label(folder: str) -> str:
    """The short, recognizable label a folder is spoken as in a spearcon: the first
    component on a hyphen/underscore/whitespace split, capped at 12 chars. Real folder
    names are hyphen/underscore-separated, so 'invoice-generator' -> 'invoice', not a
    mid-word 'invoice-gene'. Empty/falsy -> ''. (Exact truncation is ear-tunable later.)"""
    if not folder:
        return ""
    parts = re.split(r"[-_\s]+", str(folder).strip())
    return parts[0][:12] if parts else ""


class SpearconCache:
    def __init__(self, cache_dir, voice=None, rate: int = 525,
                 popen=None, voice_lister=None) -> None:
        self._dir = Path(cache_dir)
        self._rate = rate
        self._popen = popen or subprocess.Popen
        self._lister = voice_lister or _default_voice_lister
        self._voice = None
        self._voice_available = False
        self.renderable = True
        self.set_voice(voice)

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
        # Publish AFTER the (blocking) probe, all three fields together: this runs
        # on the speak-loop thread while handlers read get()/path_for() under the
        # daemon lock, and a half-published state (new voice, old availability)
        # would key a render under the new voice without its -v flag -- a wrong-
        # voice file cached for good (whole-branch review, 2026-08-30).
        self._voice, self._voice_available, self.renderable = voice, available, renderable

    def _key(self, label: str) -> str:
        short = spearcon_label(label)
        raw = "{0}|{1}|{2}".format(self._voice or "", self._rate, short)
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]

    def path_for(self, label: str) -> Path:
        return self._dir / (self._key(label) + ".aiff")

    def get(self, label: str) -> "str | None":
        """Cached audio path if it EXISTS, else kick off background generation
        (non-blocking) and return None. Never blocks; never on the hot path.
        A Kokoro main voice makes the cache unrenderable (`say` cannot render
        it): always a miss, and no doomed generation is ever kicked."""
        if not self.renderable:
            return None
        p = self.path_for(label)
        if p.exists():
            return str(p)
        self.generate(label)
        return None

    def generate(self, label):
        """Spawn a non-blocking render of *label*'s short form. `say -o` writes a
        SIBLING temp file (<final>.<render-id>.part) and an atomic same-directory
        rename publishes it — one spawned shell so fire-and-forget is preserved,
        and a killed/failed render can never leave a truncated file that get()
        would treat as a permanent cache hit. The render id (pid + a process
        counter) gives each render its own tmp inode, so two concurrent renders
        of one label race benignly: each mv publishes a COMPLETE file, last
        writer wins. Any spawn error is swallowed (the caller falls back to
        speech). Returns the proc, or None."""
        short = spearcon_label(label)
        if not short or not self.renderable:
            return None
        try:
            self._dir.mkdir(parents=True, exist_ok=True)
            p = self.path_for(label)
            tmp = p.parent / "{}.{}-{}.part".format(p.name, os.getpid(),
                                                    next(_RENDER_SEQ))
            cmd = ["say"]
            if self._voice_available:
                cmd += ["-v", self._voice]
            cmd += ["-r", str(self._rate), "-o", str(tmp), short]
            script = "{0} && mv {1} {2}".format(
                " ".join(shlex.quote(c) for c in cmd),
                shlex.quote(str(tmp)), shlex.quote(str(p)))
            return self._popen(["sh", "-c", script])
        except (OSError, ValueError):
            return None

    def pregenerate(self, labels) -> None:
        """Background pre-gen (SessionStart) for known labels; skips cached ones."""
        if not self.renderable:
            return
        for label in labels:
            if spearcon_label(label) and not self.path_for(label).exists():
                self.generate(label)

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
