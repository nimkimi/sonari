"""R5.3: the row it replaces is structurally unfailable.

supervisor.doctor_rows() reported ("enhanced voice", bool(voice), ...) where
best_voice() returns "Samantha" as a hard-coded last resort on every path.
bool("Samantha") is True. Measured on the owner's machine: the row reported
"Samantha" while his config runs "Voice 1" -- not merely unfailable, but
reporting a voice he does not use. Meanwhile a config voice that is GONE makes
`say` exit non-zero on every utterance: total silence, green doctor.
Spec: docs/superpowers/specs/2026-08-28-receipts-design.md 6.3.
(best_voice() itself was deleted in trim wave 2.)
"""
from unittest import mock

from sonari.cli.doctor import _voice_row


def test_voice_row_fails_for_an_uninstalled_voice():
    name, ok, detail = _voice_row({"voice": "Ghost"},
                                  list_voices=lambda: ["Samantha", "Voice 1"])
    assert (name, ok) == ("voice", False)
    assert "Ghost" in detail
    assert "every utterance will fail" in detail
    assert "sonari voice" in detail


def test_voice_row_is_green_for_the_owners_configured_voice():
    """Measured against the live listing on 2026-08-28: "Voice 1" is present.
    This row will not go red on him on day one."""
    name, ok, _ = _voice_row({"voice": "Voice 1"},
                             list_voices=lambda: ["Samantha", "Voice 1"])
    assert (name, ok) == ("voice", True)


def test_voice_row_is_green_for_the_system_default():
    name, ok, detail = _voice_row({"voice": None},
                                  list_voices=lambda: ["Samantha"])
    assert ok is True
    assert detail == "system default"


def test_voice_row_fails_open_on_an_unreadable_listing():
    """A doctor that cries wolf about a working voice is worse than one that
    stays quiet."""
    def boom():
        raise OSError("say: not found")

    name, ok, detail = _voice_row({"voice": "Voice 1"}, list_voices=boom)
    assert name == "voice", name
    assert ok is True
    assert detail == "voice listing unavailable"
    assert _voice_row({"voice": "Voice 1"}, list_voices=lambda: [])[1] is True


def test_voice_row_falls_back_to_load_config_when_status_has_no_voice_key():
    """STATUS carries no 'voice' key (e.g. daemon unreachable, or a
    pre-existing daemon that predates the field) -- the row must then read
    the CONFIGURED voice from load_config(), not silently report "system
    default". Untested until now: no doctor test ever mocked load_config with
    a real configured voice."""
    with mock.patch("sonari.config.load_config", return_value={"voice": "Ghost"}):
        name, ok, detail = _voice_row({}, list_voices=lambda: ["Real1"])
    assert (name, ok) == ("voice", False)
    assert "Ghost" in detail


def test_voice_row_production_wiring_uses_the_real_platforms_list_voices():
    """Every OTHER _voice_row test passes list_voices= explicitly, so the
    PRODUCTION default-wiring (list_voices=None -> get_platform().tts.list_voices)
    is never exercised by any doctor()-level test. If this wiring silently
    breaks, the entire voice check always fail-opens in real use."""
    class FakeTts:
        def list_voices(self):
            return ["Real1"]

    class FakePlatform:
        tts = FakeTts()

    with mock.patch("sonari.platform.get_platform", return_value=FakePlatform()):
        name, ok, detail = _voice_row({"voice": "Ghost"})
    assert (name, ok) == ("voice", False)
    assert "Ghost" in detail


def test_enhanced_voice_row_is_gone():
    from sonari.platform.macos.supervisor import MacSupervisorBackend

    names = {row[0] for row in MacSupervisorBackend().doctor_rows()}
    assert "enhanced voice" not in names


def test_the_voice_row_is_spoken_by_name():
    # Assert MEMBERSHIP, not the return value: spoken_name falls back to the
    # raw check name, so `spoken_name("voice") == "voice"` is true whether or
    # not the _SPOKEN entry was ever added.
    from sonari.cli import checkmeta
    assert "voice" in checkmeta._SPOKEN
    assert "keepalive" in checkmeta._SPOKEN
    assert not checkmeta.is_warn("voice")
    assert not checkmeta.is_warn("keepalive")


def test_voice_row_fails_open_for_a_native_voice_when_only_kokoro_names_are_listed():
    """`say -v ?` failed but the neural venv is provisioned: the union is
    kokoro-only. That is an unreadable NATIVE listing -> fail open."""
    row = _voice_row({"voice": "Voice 1"}, list_voices=lambda: ["af_heart", "bf_emma"])
    assert row == ("voice", True, "voice listing unavailable")


def test_voice_row_is_red_for_a_kokoro_voice_whose_engine_cannot_load():
    row = _voice_row({"voice": "af_heart"},
                     list_voices=lambda: ["Samantha", "af_heart"], neural_ok=False)
    assert row[0] == "voice" and row[1] is False
    assert "af_heart" in row[2] and "sonari voices install" in row[2]


def test_voice_row_is_green_for_a_kokoro_voice_whose_engine_loads():
    row = _voice_row({"voice": "af_heart"},
                     list_voices=lambda: ["Samantha", "af_heart"], neural_ok=True)
    assert row == ("voice", True, "af_heart")


def test_voice_row_cannot_load_message_is_exact():
    """Pins the row's full spoken sentence byte-for-byte: the two literal
    chunks either side of the {0} substitution both carry real words an
    eyes-free owner acts on ("cannot load", "sonari voices install"), so a
    corrupted copy of either half is a real defect, not decoration."""
    row = _voice_row({"voice": "af_heart"},
                     list_voices=lambda: ["Samantha", "af_heart"], neural_ok=False)
    assert row == ("voice", False,
                    "the configured neural voice, af_heart, cannot load - every "
                    "utterance will fail. Run: sonari voices install.")


def test_neural_ok_is_true_when_either_source_says_healthy():
    """_neural_ok() is an OR of two independent healthy-signals (a locally
    importable kokoro package, or a separately-provisioned venv that loads)
    -- BUG-11's fail-open contract needs only ONE of them to be true, not
    both at once."""
    from unittest import mock
    from sonari import kokoro, kokoro_provision
    from sonari.cli.doctor import _neural_ok

    with mock.patch.object(kokoro, "is_installed", return_value=True), \
         mock.patch.object(kokoro_provision, "neural_healthy", return_value=False):
        assert _neural_ok() is True

    with mock.patch.object(kokoro, "is_installed", return_value=False), \
         mock.patch.object(kokoro_provision, "neural_healthy", return_value=True):
        assert _neural_ok() is True

    with mock.patch.object(kokoro, "is_installed", return_value=False), \
         mock.patch.object(kokoro_provision, "neural_healthy", return_value=False):
        assert _neural_ok() is False


def test_voice_row_computes_neural_ok_itself_when_the_caller_does_not_know_it():
    """The lazy path: a caller with no venv to spawn a second probe for
    passes neural_ok=None (the default) and _voice_row must ask _neural_ok()
    itself rather than silently treating "unknown" as "unhealthy"."""
    from unittest import mock
    from sonari import kokoro, kokoro_provision

    with mock.patch.object(kokoro, "is_installed", return_value=True), \
         mock.patch.object(kokoro_provision, "neural_healthy", return_value=False):
        row = _voice_row({"voice": "af_heart"},
                         list_voices=lambda: ["Samantha", "af_heart"])
    assert row == ("voice", True, "af_heart")
