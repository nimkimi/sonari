from unittest import mock

import sonari.daemon.bootstrap as daemon_mod


def test_ensure_running_noop_when_socket_connectable():
    with mock.patch("sonari.daemon.bootstrap.socket_connectable", return_value=True) as conn, \
         mock.patch("sonari.daemon.bootstrap.subprocess.Popen") as popen:
        daemon_mod.ensure_running()
    conn.assert_called_once()
    popen.assert_not_called()


def test_ensure_running_spawns_detached_when_socket_absent():
    with mock.patch("sonari.daemon.bootstrap.socket_connectable", return_value=False), \
         mock.patch("sonari.daemon.bootstrap.subprocess.Popen") as popen:
        daemon_mod.ensure_running()
    assert popen.call_count == 1
    args, kwargs = popen.call_args
    # spawned detached
    assert kwargs.get("start_new_session") is True
    # spawns the bin/sonari-daemon shim
    cmd = args[0]
    assert any("sonari-daemon" in str(part) for part in cmd)


def test_main_builds_components_and_runs():
    fake_cfg = {"voice": None, "rate": 200, "verbosity": "everything",
                "earcons": {}}
    # bootstrap.main() builds a real SpearconCache, whose __init__ shells out to
    # `say -v ?` to decide whether the configured voice exists. Constraint 3
    # forbids this suite touching `say` at all, and the answer is irrelevant
    # here: voice is None, so _voice_is_available returns False either way.
    with mock.patch("sonari.daemon.bootstrap.load_config", return_value=fake_cfg), \
         mock.patch("sonari.spearcon._default_voice_lister", return_value=""), \
         mock.patch("sonari.daemon.bootstrap._start_boot_cue"), \
         mock.patch("sonari.daemon.SpeechDaemon.run", autospec=True) as run:
        daemon_mod.main()
    assert run.call_count == 1
    built = run.call_args[0][0]
    assert isinstance(built, daemon_mod.SpeechDaemon)
    assert built.config is fake_cfg


def test_main_builds_the_spearcon_cache_with_the_main_voice():
    """One voice for everything (owner ruling 2026-08-30): the spearcon cache
    follows config["voice"], never the retired spearcon_voice key -- a stale
    persisted spearcon_voice (his real config.json still carries "Samantha")
    must not leak through and re-introduce the mismatched-voice bug."""
    fake_cfg = {"voice": "Voice 1", "rate": 200, "verbosity": "everything",
                "earcons": {},
                "spearcon_voice": "Samantha", "spearcon_rate": 999}
    recorded = {}

    class _RecordingCache:
        def __init__(self, cache_dir, **kwargs):
            recorded["voice"] = kwargs.get("voice")
            recorded["rate"] = kwargs.get("rate")

        def cleanup(self):
            pass

    with mock.patch("sonari.daemon.bootstrap.load_config", return_value=fake_cfg), \
         mock.patch("sonari.spearcon.SpearconCache", _RecordingCache), \
         mock.patch("sonari.daemon.bootstrap._start_boot_cue"), \
         mock.patch("sonari.daemon.SpeechDaemon.run", autospec=True):
        daemon_mod.main()
    assert recorded["voice"] == "Voice 1"
    # the constant wins over a persisted (now-orphan) spearcon_rate key
    assert recorded["rate"] == 525
    assert daemon_mod.SPEARCON_RATE == 525
