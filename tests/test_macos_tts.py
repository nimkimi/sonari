import pytest

from sonari.platform.macos import tts as mod
from sonari.platform.macos.tts import MacTtsBackend, _parse_listing
from sonari import kokoro
from sonari import kokoro_provision as kp


@pytest.fixture(autouse=True)
def _no_neural_venv(monkeypatch):
    """Isolate list_voices() tests from any real ~/.sonari/venv on the dev machine.
    list_voices now gates the Kokoro voices on is_installed() OR neural_enabled() (a
    filesystem check), so a machine that has run `sonari voices install` would append
    the 28 neural voices and break the exact-list assertions here. Default neural OFF;
    the kokoro-specific suite (test_macos_tts_kokoro.py) overrides as needed."""
    monkeypatch.setattr(kp, "neural_enabled", lambda: False)


def test_run_builds_say_command_with_voice_and_rate(monkeypatch):
    calls = {}
    class _P:  # fake Popen
        def __init__(self, cmd): calls["cmd"] = cmd
    monkeypatch.setattr(mod.subprocess, "Popen", _P)
    MacTtsBackend().run("Hi", "Ava", 220)
    assert calls["cmd"] == ["say", "-v", "Ava", "-r", "220", "--", "Hi"]


def test_run_terminates_options_so_leading_hyphen_text_is_spoken(monkeypatch):
    """Narration text can begin with '-'/'--' (a flag reference, a code line);
    `say` would parse that as an option and drop the chunk (silent for an
    eyes-free user). The cmd must end options with `--` immediately before the
    text so the message is spoken verbatim."""
    calls = {}
    class _P:  # fake Popen
        def __init__(self, cmd): calls["cmd"] = cmd
    monkeypatch.setattr(mod.subprocess, "Popen", _P)
    MacTtsBackend().run("--help is a flag", None, 200)
    assert calls["cmd"][-2:] == ["--", "--help is a flag"]


def test_tts_backend_has_no_best_voice():
    """Trim wave 2: best_voice() had no speech-path caller (config voice None ->
    say without -v -> the macOS system voice); its only caller was install's
    misleading "Voice:" line. The Protocol member and the impl go together so
    MacTtsBackend still satisfies TtsBackend (test_platform_base)."""
    from sonari.platform import contracts
    assert not hasattr(MacTtsBackend, "best_voice")
    assert "best_voice" not in dir(contracts.TtsBackend)


# ---------------------------------------------------------------------------
# list_voices tests
# ---------------------------------------------------------------------------

def test_list_voices_returns_all_voice_names(monkeypatch):
    """list_voices must return every voice's bare name regardless of locale."""
    monkeypatch.setattr(kokoro, "is_installed", lambda: False)  # isolate native say parsing
    listing = (
        "Ava (Premium)   en_US  # hello\n"
        "Daniel          en_GB  # hello\n"
        "Amelie          fr_CA  # bonjour\n"
    )
    monkeypatch.setattr(mod.subprocess, "check_output", lambda *a, **k: listing)
    result = MacTtsBackend().list_voices()
    assert result == ["Ava", "Daniel", "Amelie"]


def test_list_voices_returns_empty_list_when_say_errors(monkeypatch):
    """When `say -v ?` fails, list_voices must return an empty list."""
    monkeypatch.setattr(kokoro, "is_installed", lambda: False)  # isolate native say parsing
    def boom(*a, **k): raise FileNotFoundError()
    monkeypatch.setattr(mod.subprocess, "check_output", boom)
    assert MacTtsBackend().list_voices() == []


def test_list_voices_strips_premium_qualifier(monkeypatch):
    """Bare names in list_voices must not contain '(Premium)' or '(Enhanced)'."""
    monkeypatch.setattr(kokoro, "is_installed", lambda: False)  # isolate native say parsing
    listing = (
        "Ava (Premium)      en_US  # hi\n"
        "Siri (Enhanced)    en_AU  # hi\n"
        "Fred               en_US  # hi\n"
    )
    monkeypatch.setattr(mod.subprocess, "check_output", lambda *a, **k: listing)
    result = MacTtsBackend().list_voices()
    assert result == ["Ava", "Siri", "Fred"]
    for name in result:
        assert "(Premium)" not in name
        assert "(Enhanced)" not in name


def test_list_voices_skips_blank_and_malformed_lines(monkeypatch):
    """Blank lines and lines with only one token must be silently skipped."""
    monkeypatch.setattr(kokoro, "is_installed", lambda: False)  # isolate native say parsing
    listing = (
        "\n"
        "BadLine\n"
        "Ava (Premium)   en_US  # hi\n"
    )
    monkeypatch.setattr(mod.subprocess, "check_output", lambda *a, **k: listing)
    assert MacTtsBackend().list_voices() == ["Ava"]


# ---------------------------------------------------------------------------
# _parse_listing unit tests (shared helper)
# ---------------------------------------------------------------------------

def test_parse_listing_basic():
    listing = "Ava (Premium)   en_US  # hello\nDaniel   en_GB  # hello\n"
    result = _parse_listing(listing)
    assert result == [("Ava", "en_US", True), ("Daniel", "en_GB", False)]


def test_parse_listing_empty_string():
    assert _parse_listing("") == []


def test_parse_listing_skips_blank_lines():
    listing = "\n\nSamantha   en_US  # hi\n\n"
    result = _parse_listing(listing)
    assert result == [("Samantha", "en_US", False)]
