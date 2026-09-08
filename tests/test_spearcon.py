import shlex
import subprocess
from pathlib import Path

from sonari.spearcon import SpearconCache, spearcon_label


def test_label_splits_on_hyphen_underscore_whitespace():
    # hyphen-separated (typical Claude Code folder names)
    assert spearcon_label("backend-api") == "backend"
    assert spearcon_label("invoice-generator") == "invoice"
    assert spearcon_label("claude-everywhere") == "claude"
    # underscore-separated
    assert spearcon_label("my_project") == "my"
    # whitespace still works
    assert spearcon_label("  spaced name ") == "spaced"
    # no delimiter — whole word returned
    assert spearcon_label("frontend") == "frontend"
    # 12-char cap on a long single component
    assert spearcon_label("averylongfoldername") == "averylongfol"
    # empty / falsy
    assert spearcon_label("") == ""
    assert spearcon_label(None) == ""


def _recording():
    calls = []
    return calls, (lambda cmd: calls.append(cmd))


def _fake_voice_lister():
    """Return a fake voice list with Samantha available (hermetic, no real say shell-out)."""
    return "Samantha            en_US    # Hello, I'm Samantha.\nAlex                en_US    # Hi.\n"


def _tmp_in(script):
    """The `-o <tmp>` target of a spawned render script."""
    toks = shlex.split(script.split(" && ")[0])
    return toks[toks.index("-o") + 1]


def _script(cache, label, observed, *, voice=True):
    """The exact sh script generate() spawns for *label* (tmp render + publish).
    The tmp component is unique per render, so it is taken from the *observed*
    script — after asserting its shape (<final>.<render-id>.part, so cleanup's
    *.part sweep still collects it)."""
    final = cache.path_for(label)
    tmp = _tmp_in(observed)
    assert tmp.startswith(str(final) + ".") and tmp.endswith(".part")
    cmd = ["say"]
    if voice:
        cmd += ["-v", "Samantha"]
    cmd += ["-r", "525", "-o", tmp, spearcon_label(label)]
    return "{0} && mv {1} {2}".format(
        " ".join(shlex.quote(c) for c in cmd),
        shlex.quote(tmp), shlex.quote(str(final)))


def test_key_is_stable_and_voice_rate_sensitive(tmp_path):
    a = SpearconCache(tmp_path, voice="Samantha", rate=525, voice_lister=_fake_voice_lister)
    b = SpearconCache(tmp_path, voice="Alex", rate=525, voice_lister=_fake_voice_lister)
    c = SpearconCache(tmp_path, voice="Samantha", rate=300, voice_lister=_fake_voice_lister)
    assert a.path_for("backend") == a.path_for("backend")     # deterministic
    assert a.path_for("backend") != b.path_for("backend")     # voice in key
    assert a.path_for("backend") != c.path_for("backend")     # rate in key
    assert a.path_for("backend").suffix == ".aiff"


def test_get_miss_kicks_background_generation_and_returns_none(tmp_path):
    calls, popen = _recording()
    cache = SpearconCache(tmp_path, voice="Samantha", rate=525, popen=popen, voice_lister=_fake_voice_lister)
    assert cache.get("backend") is None                       # not generated yet
    # One spawned shell: render to the sibling temp path, atomic-rename on
    # success — a killed say can never leave a truncated cache hit (R1 rider).
    assert calls == [["sh", "-c", _script(cache, "backend", calls[0][2])]]


def test_get_hit_returns_path_and_does_not_regenerate(tmp_path):
    calls, popen = _recording()
    cache = SpearconCache(tmp_path, voice="Samantha", rate=525, popen=popen, voice_lister=_fake_voice_lister)
    p = cache.path_for("backend")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b"FORM....AIFF")                            # simulate a cached file
    assert cache.get("backend") == str(p)
    assert calls == []                                        # no regeneration on a hit


def test_generate_uses_truncated_label_as_say_text(tmp_path):
    calls, popen = _recording()
    cache = SpearconCache(tmp_path, voice="Samantha", rate=525, popen=popen, voice_lister=_fake_voice_lister)
    cache.generate("my project here")
    assert " my && mv " in calls[0][2]                        # spearcon_label applied


def test_pregenerate_skips_already_cached(tmp_path):
    calls, popen = _recording()
    cache = SpearconCache(tmp_path, voice="Samantha", rate=525, popen=popen, voice_lister=_fake_voice_lister)
    hit = cache.path_for("backend")
    hit.parent.mkdir(parents=True, exist_ok=True)
    hit.write_bytes(b"x")
    cache.pregenerate(["backend", "frontend", ""])           # backend cached, "" skipped
    assert len(calls) == 1 and " frontend && mv " in calls[0][2]


def test_cleanup_keeps_newest_by_mtime(tmp_path):
    import os
    cache = SpearconCache(tmp_path, voice="Samantha", rate=525, voice_lister=_fake_voice_lister)
    d = tmp_path
    d.mkdir(parents=True, exist_ok=True)
    paths = []
    for i, name in enumerate(["a", "b", "c"]):
        p = d / "{0}.aiff".format(name)
        p.write_bytes(b"x")
        os.utime(p, (i, i))                                  # a oldest, c newest
        paths.append(p)
    cache.cleanup(max_files=2)
    assert not paths[0].exists()                             # oldest pruned
    assert paths[1].exists() and paths[2].exists()


def test_generate_swallows_popen_error(tmp_path):
    def boom(cmd):
        raise OSError("say missing")
    cache = SpearconCache(tmp_path, voice="Samantha", rate=525, popen=boom,
                          voice_lister=lambda: "Samantha  en_US  # Hi.\n")
    assert cache.generate("backend") is None                # never raises


# ---------------------------------------------------------------------------
# Voice-availability fallback tests (spec §17.1)
# ---------------------------------------------------------------------------

_VOICE_LIST_WITH_SAMANTHA = "Samantha            en_US    # Hello, I'm Samantha.\nAlex                en_US    # Hi.\n"
_VOICE_LIST_WITHOUT_SAMANTHA = "Alex                en_US    # Hi.\nFred                en_US    # Hello.\n"


def test_generate_includes_voice_flag_when_voice_available(tmp_path):
    """Voice found in `say -v '?'` → command carries -v <voice>."""
    calls, popen = _recording()
    cache = SpearconCache(tmp_path, voice="Samantha", rate=525, popen=popen,
                          voice_lister=lambda: _VOICE_LIST_WITH_SAMANTHA)
    cache.generate("backend")
    assert calls[0] == ["sh", "-c", _script(cache, "backend", calls[0][2])]


def test_generate_omits_voice_flag_when_voice_not_in_list(tmp_path):
    """Voice absent from `say -v '?'` → command uses system default (no -v)."""
    calls, popen = _recording()
    cache = SpearconCache(tmp_path, voice="Samantha", rate=525, popen=popen,
                          voice_lister=lambda: _VOICE_LIST_WITHOUT_SAMANTHA)
    cache.generate("backend")
    assert calls[0] == ["sh", "-c", _script(cache, "backend", calls[0][2], voice=False)]


def test_generate_omits_voice_flag_when_voice_lister_raises(tmp_path):
    """voice_lister error (e.g. `say` missing) → fall back to system default."""
    calls, popen = _recording()
    def boom():
        raise OSError("say not found")
    cache = SpearconCache(tmp_path, voice="Samantha", rate=525, popen=popen,
                          voice_lister=boom)
    cache.generate("backend")
    assert calls[0] == ["sh", "-c", _script(cache, "backend", calls[0][2], voice=False)]


# ---------------------------------------------------------------------------
# R1 rider: atomic tmp+rename publish (D2+D7 first commit)
# ---------------------------------------------------------------------------

def _stub_say_env(tmp_path, script_body):
    """A PATH bin dir whose `say` runs *script_body*; returns a popen that uses it."""
    import os
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    stub = bin_dir / "say"
    stub.write_text("#!/bin/sh\n" + script_body)
    stub.chmod(0o755)
    env = dict(os.environ, PATH="{0}:{1}".format(bin_dir, os.environ["PATH"]))
    return lambda cmd: subprocess.Popen(cmd, env=env)


_SAY_PARSE_OUT = (
    'out=""\n'
    'while [ $# -gt 0 ]; do\n'
    '  if [ "$1" = "-o" ]; then out="$2"; shift; fi\n'
    '  shift\n'
    'done\n'
)


def test_failed_render_never_leaves_a_truncated_final_file(tmp_path):
    # `say` writes a partial temp file then dies (exit 1): the && never
    # publishes, so get() can never treat the wreck as a permanent cache hit.
    popen = _stub_say_env(tmp_path, _SAY_PARSE_OUT + 'printf partial > "$out"\nexit 1\n')
    cache = SpearconCache(tmp_path / "cache", voice="Samantha", rate=525,
                          popen=popen, voice_lister=_fake_voice_lister)
    proc = cache.generate("backend")
    proc.wait(timeout=10)
    assert not cache.path_for("backend").exists()             # no truncated hit
    assert cache.get("backend") is None                       # still a MISS


def test_successful_render_publishes_the_final_file(tmp_path):
    popen = _stub_say_env(tmp_path, _SAY_PARSE_OUT + 'printf FORMAIFF > "$out"\nexit 0\n')
    cache = SpearconCache(tmp_path / "cache", voice="Samantha", rate=525,
                          popen=popen, voice_lister=_fake_voice_lister)
    proc = cache.generate("backend")
    proc.wait(timeout=10)
    final = cache.path_for("backend")
    assert final.exists() and final.read_bytes() == b"FORMAIFF"
    assert not list(final.parent.glob("*.part"))              # tmp consumed
    assert cache.get("backend") == str(final)                 # a real hit now


def test_cleanup_sweeps_stale_part_files(tmp_path):
    cache = SpearconCache(tmp_path, voice="Samantha", rate=525, voice_lister=_fake_voice_lister)
    keep = tmp_path / "x.aiff"
    keep.write_bytes(b"x")
    stale = tmp_path / "y.aiff.part"
    stale.write_bytes(b"y")
    cache.cleanup(max_files=10)
    assert keep.exists()
    assert not stale.exists()                                 # stale render swept


def test_concurrent_renders_of_one_label_use_distinct_tmp_files(tmp_path):
    # Two in-window renders of one label sharing a single .part inode can
    # publish a half-written file that get() then serves as a permanent cache
    # hit. Unique tmps make the loser's mv the only casualty. The suffix stays
    # ".part" so cleanup's stale sweep still collects dead renders.
    calls, popen = _recording()
    cache = SpearconCache(tmp_path, voice="Samantha", rate=525, popen=popen,
                          voice_lister=_fake_voice_lister)
    cache.generate("backend")
    cache.generate("backend")

    first, second = _tmp_in(calls[0][2]), _tmp_in(calls[1][2])
    assert first != second
    assert first.endswith(".part") and second.endswith(".part")


# ---------------------------------------------------------------------------
# One voice for everything (owner ruling 2026-08-30): the spearcon cache
# follows config["voice"] directly. spearcon_voice is retired.
# ---------------------------------------------------------------------------

def test_default_voice_is_none_and_omits_the_voice_flag(tmp_path):
    calls, popen = _recording()
    cache = SpearconCache(tmp_path, rate=525, popen=popen,
                          voice_lister=lambda: _VOICE_LIST_WITH_SAMANTHA)
    cache.generate("backend")
    assert calls[0] == ["sh", "-c", _script(cache, "backend", calls[0][2], voice=False)]


def test_set_voice_rekeys_and_switches_the_render_voice(tmp_path):
    calls, popen = _recording()
    cache = SpearconCache(tmp_path, voice="Samantha", rate=525, popen=popen,
                          voice_lister=lambda: "Samantha en_US # x\nAlex en_US # y\n")
    before = cache.path_for("backend")
    cache.set_voice("Alex")
    assert cache.path_for("backend") != before
    cache.generate("backend")
    assert "-v Alex" in calls[0][2]


def test_a_kokoro_voice_makes_the_cache_unrenderable_and_silent(tmp_path):
    calls, popen = _recording()
    cache = SpearconCache(tmp_path, voice="af_heart", rate=525, popen=popen,
                          voice_lister=lambda: "Samantha en_US # x\n")
    assert cache.renderable is False
    assert cache.get("backend") is None
    cache.pregenerate(["backend", "frontend"])
    assert calls == []                      # never a doomed `say -v af_heart`
    cache.set_voice("Samantha")
    assert cache.renderable is True


# ---------------------------------------------------------------------------
# Whole-branch review (opus seat, 2026-08-30): `say -v ?` names are multi-word
# for most voices (114 of 185 on the owner's Mac; his own is "Voice 1"), and a
# first-token match saw none of them -- so the cache silently dropped -v and
# rendered the SYSTEM DEFAULT voice, audible only when that default differs
# from the configured one.
# ---------------------------------------------------------------------------

_VOICE_LIST_MULTIWORD = ("Voice 1             en_US    # Hi, I'm Siri!\n"
                         "Eddy (English (US)) en_US    # Hello.\n"
                         "Samantha (Enhanced) en_US    # Hi.\n"
                         "Alex                en_US    # Most people recognize me.\n")


def test_voice_availability_matches_multi_word_say_names():
    from sonari.spearcon import _voice_is_available
    lister = lambda: _VOICE_LIST_MULTIWORD  # noqa: E731
    assert _voice_is_available("Voice 1", lister) is True
    assert _voice_is_available("Eddy (English (US))", lister) is True
    assert _voice_is_available("Samantha", lister) is True      # the bare name `sonari voice` lists
    assert _voice_is_available("alex", lister) is True          # case-insensitive, as before
    assert _voice_is_available("Voice", lister) is False        # a token is not a name
    assert _voice_is_available("Fred", lister) is False


def test_generate_carries_a_multi_word_voice_flag(tmp_path):
    calls, popen = _recording()
    cache = SpearconCache(tmp_path, voice="Voice 1", rate=525, popen=popen,
                          voice_lister=lambda: _VOICE_LIST_MULTIWORD)
    cache.generate("backend")
    assert "-v 'Voice 1'" in calls[0][2]


def test_generate_renders_one_published_snapshot_across_a_mid_flight_set_voice(tmp_path):
    """Delta review N-1: `set_voice` publishes (voice, availability, renderable)
    for readers on ANOTHER thread, so `generate` must take all three in ONE read.
    Reading them at different points -- `renderable` before the directory mkdir,
    the voice and its `-v` flag after -- lets a `sonari voice` landing in that
    window key the file under the NEW voice while the render speaks with the old
    one's flag (or, switching to a Kokoro voice, none at all): a wrong-voice file
    cached for good, exactly the state set_voice's comment claims to prevent. The
    mkdir is the widest such window (a syscall), so driving it deterministically
    pins the whole class."""
    calls, popen = _recording()
    cache = SpearconCache(tmp_path, voice="Samantha", rate=525, popen=popen,
                          voice_lister=lambda: _VOICE_LIST_WITH_SAMANTHA)
    samantha_path = cache.path_for("backend")

    class _StraddledDir:
        """`tmp_path`, except mkdir() re-points the cache first -- the handler
        thread landing inside generate()'s one syscall."""
        def __init__(self, real):
            self._real = real

        def mkdir(self, **kw):
            cache.set_voice("af_heart")     # Kokoro: unrenderable, availability False
            self._real.mkdir(**kw)

        def __truediv__(self, other):
            return self._real / other

    cache._dir = _StraddledDir(tmp_path)
    cache.generate("backend")

    assert len(calls) == 1
    script = calls[0][2]
    assert "-v Samantha" in script, (
        "the render dropped the -v it was keyed under: {0}".format(script))
    assert str(samantha_path) in script, (
        "the render published under a voice it never spoke with: {0}".format(script))


def test_pregenerate_warms_the_label_set_of_one_published_snapshot(tmp_path):
    """Delta review of a71a6d7, OPUS-3: `pregenerate` was the one reader the
    single-store refactor missed, and the reason given for shipping it without a
    pin -- "unobservable either way" -- is false. It cannot cache a MIS-KEYED file
    (generate re-snapshots, so whatever it writes is internally consistent), but
    the WARM SET differs: reading `renderable` first and then `path_for`'s default
    per label lets a SET_VOICE landing inside the loop decide later labels'
    cache-hit test under the NEW voice, so a label already warm for the new voice
    is skipped for the old one it was asked about, and the first cue in the voice
    actually configured falls back to plain speech."""
    calls, popen = _recording()
    cache = SpearconCache(tmp_path, voice="Samantha", rate=525, popen=popen,
                          voice_lister=lambda: "Samantha en_US # x\nAlex en_US # y\n")
    # "frontend" is already warm for ALEX and cold for Samantha.
    alex = SpearconCache(tmp_path, voice="Alex", rate=525, popen=popen,
                         voice_lister=lambda: "Samantha en_US # x\nAlex en_US # y\n")
    alex.path_for("frontend").write_bytes(b"warm")
    calls.clear()

    class _StraddledDir:
        """`tmp_path`, except the FIRST path build re-points the cache -- the
        handler thread landing between two iterations of pregenerate's loop."""
        def __init__(self, real):
            self._real = real
            self.fired = False

        def __truediv__(self, other):
            if not self.fired:
                self.fired = True
                cache.set_voice("Alex")
            return self._real / other

        def mkdir(self, **kw):
            self._real.mkdir(**kw)

    cache._dir = _StraddledDir(tmp_path)
    cache.pregenerate(["backend", "frontend"])

    warmed = {shlex.split(c[2].split(" && ")[0])[-1] for c in calls}
    assert warmed == {"backend", "frontend"}, (
        "pregenerate skipped a label because it tested the cache under a voice it "
        "was not asked about: {0}".format(warmed))
# ---------------------------------------------------------------------------
# Mutation-gate survivors (fw/mut-spearcon): pins for behavior the existing
# suite exercised only indirectly.
# ---------------------------------------------------------------------------

def test_path_for_explicit_none_voice_keys_system_default_not_published(tmp_path):
    """_PUBLISHED is a distinct sentinel object, never None -- None is a REAL
    voice value (say's system default). An explicit path_for(label, None) must
    key under the system default, not silently fall back to whatever voice is
    currently published."""
    import hashlib
    cache = SpearconCache(tmp_path, voice="Samantha", rate=525, voice_lister=_fake_voice_lister)
    published = cache.path_for("backend")
    explicit_default = cache.path_for("backend", None)
    assert explicit_default != published
    expected_hex = hashlib.sha256("|525|backend".encode("utf-8")).hexdigest()[:16]
    assert explicit_default == tmp_path / (expected_hex + ".aiff")


def test_voice_availability_keeps_scanning_past_a_malformed_line():
    """A line with fewer than 2 whitespace-separated tokens (before the '#') is
    skipped, not treated as end-of-listing -- a single malformed line must never
    hide every voice after it."""
    from sonari.spearcon import _voice_is_available
    lister = lambda: "SomeWeirdLine\nAlex                en_US    # Hi.\n"  # noqa: E731
    assert _voice_is_available("Alex", lister) is True


_VOICE_LIST_PREMIUM = "Ava (Premium)       en_US    # Hi.\n"


def test_voice_availability_matches_premium_bare_name():
    """`sonari voice` lists Premium voices bare (qualifier stripped), same rule
    as (Enhanced)."""
    from sonari.spearcon import _voice_is_available
    lister = lambda: _VOICE_LIST_PREMIUM  # noqa: E731
    assert _voice_is_available("Ava", lister) is True


def test_default_rate_is_525(tmp_path):
    calls, popen = _recording()
    cache = SpearconCache(tmp_path, voice="Samantha", popen=popen, voice_lister=_fake_voice_lister)
    cache.generate("backend")
    assert "-r 525" in calls[0][2]


def test_key_uses_exact_pipe_delimited_voice_rate_label_format(tmp_path):
    """Module docstring: keying is content-addressed sha256 of
    voice|rate|short_label -- exercised through the public path_for surface."""
    import hashlib
    cache = SpearconCache(tmp_path, voice="Samantha", rate=525, voice_lister=_fake_voice_lister)
    expected_hex = hashlib.sha256("Samantha|525|backend".encode("utf-8")).hexdigest()[:16]
    assert cache.path_for("backend") == tmp_path / (expected_hex + ".aiff")


def test_generate_on_unrenderable_cache_never_spawns_even_with_a_label(tmp_path):
    """generate()'s guard is `not short or not renderable` -- either alone must
    bail before ever touching self._dir or spawning `say`. A Kokoro-voiced
    (unrenderable) cache with a real label must still spawn nothing."""
    calls, popen = _recording()
    cache = SpearconCache(tmp_path, voice="af_heart", rate=525, popen=popen,
                          voice_lister=lambda: "Samantha en_US # x\n")
    assert cache.renderable is False
    cache.generate("backend")
    assert calls == []


def test_source_label_keeps_folder_in_spearcon_and_separates_cache_keys(tmp_path):
    from sonari.sessions import SessionManager
    sessions = SessionManager()
    sid = "11111111-1111-4111-8111-111111111111"
    claude = sessions.bind_source("claude", sid, cwd="/x/repo-api")
    codex = sessions.bind_source("codex", sid, cwd="/x/repo-api")
    calls, popen = _recording()
    cache = SpearconCache(tmp_path, voice="Samantha", popen=popen,
                          voice_lister=_fake_voice_lister)
    folder = sessions.folder(codex)
    source_name = sessions.source_name(codex)
    assert spearcon_label(folder, source_name=source_name) == "Codex repo"
    assert spearcon_label(folder, source_name=sessions.source_name(claude)) == "Claude repo"
    codex_path = cache.path_for(folder, source_name=source_name)
    assert codex_path != cache.path_for(folder, source_name=sessions.source_name(claude))
    assert codex_path != cache.path_for(folder)
    assert spearcon_label("Codex old-folder") == "Codex"
    # Real cache miss/generation boundary: preserve both spoken text and publish key.
    assert cache.get(folder, source_name=source_name) is None
    tokens = shlex.split(calls[0][2])
    assert tokens[tokens.index("&&") - 1] == "Codex repo"
    assert tokens[-1] == str(codex_path)
    codex_path.write_bytes(b"cached")
    assert cache.get(folder, source_name=source_name) == str(codex_path)
    cache.pregenerate([folder, "other-api"], source_name=source_name)
    assert len(calls) == 2
    assert shlex.split(calls[-1][2])[-1] == str(cache.path_for("other-api", source_name=source_name))
    assert "Codex other" in shlex.split(calls[-1][2])
