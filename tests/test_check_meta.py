from sonari.cli import checkmeta


def test_known_check_has_a_short_spoken_name():
    assert checkmeta.spoken_name("SONARI_DIR writable") == "storage"


def test_unknown_check_falls_back_to_its_printed_name():
    assert checkmeta.spoken_name("some new row") == "some new row"


def test_neural_voices_is_advisory_not_a_failure():
    assert checkmeta.is_warn("neural voices") is True


def test_daemon_socket_is_a_hard_failure():
    assert checkmeta.is_warn("daemon socket") is False


def test_claude_plugin_row_spoken_name_is_the_printed_name_verbatim():
    """Pins the _SPOKEN entry's VALUE, not just presence -- an entry mapping
    "Claude Code plugin" to a mangled string would make doctor's spoken
    verdict announce that mangled string instead of the check's real name
    (test_cli_doctor.py's own membership-only check deliberately avoids this
    exact assertion, since spoken_name() falls back to the raw check name for
    any check with NO entry at all -- see its comment)."""
    assert checkmeta.spoken_name("Claude Code plugin") == "Claude Code plugin"


def test_reachability_has_no_spoken_name_any_more():
    assert "reachability" not in checkmeta._SPOKEN
