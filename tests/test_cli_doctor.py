from unittest import mock
import pytest

from sonari import cli
from sonari import kokoro_provision as kp
from tests._fakeplatform import fake_platform, FakeSupervisor, FakeHotkey


def _patches(rows=None, hooks_row=None, send=None, install_record=None):
    sup = FakeSupervisor(
        rows=rows if rows is not None else [("say", True, "/usr/bin/say"),
                                            ("afplay", True, "/usr/bin/afplay")],
        hooks_row=hooks_row or ("hooks installed", True, "/plug/hooks/hooks.json"),
    )
    return sup, [
        mock.patch.object(cli, "_platform", lambda: fake_platform(supervisor=sup)),
        mock.patch("os.access", return_value=True),
        mock.patch("sonari.paths.ensure_sonari_dir"),
        mock.patch("sonari.client.send",
                   return_value=(send if send is not None else {"ok": True})),
        mock.patch("sonari.install_record.read_install_record",
                   return_value=install_record or {"app_path": "/home/u/.sonari/app"}),
        mock.patch("os.path.exists", return_value=True),
    ]


def _run(patches):
    for p in patches:
        p.start()
    try:
        return cli.doctor.doctor()
    finally:
        for p in reversed(patches):
            p.stop()


def _as_dict(results):
    return {check: (ok, detail) for check, ok, detail in results}


def test_doctor_returns_tuples():
    _, patches = _patches()
    results = _run(patches)
    assert isinstance(results, list)
    for row in results:
        assert len(row) == 3
        check, ok, detail = row
        assert isinstance(check, str) and isinstance(ok, bool) and isinstance(detail, str)


def test_doctor_includes_os_rows_and_neutral_rows():
    _, patches = _patches()
    d = _as_dict(_run(patches))
    # OS rows came from the platform supervisor.
    assert d["say"][0] is True and d["afplay"][0] is True
    # Neutral rows added by cli.
    for key in ("SONARI_DIR writable", "daemon socket", "hooks installed",
                "keymap resolves", "python3", "plugin path resolved"):
        assert key in d, key


def test_doctor_socket_unreachable():
    _, patches = _patches()
    patches[3] = mock.patch("sonari.client.send", side_effect=ConnectionRefusedError())
    d = _as_dict(_run(patches))
    assert d["daemon socket"][0] is False


def test_doctor_hooks_row_comes_from_backend():
    _, patches = _patches(hooks_row=("hooks installed", False, "no Sonari hooks"))
    d = _as_dict(_run(patches))
    assert d["hooks installed"][0] is False


def test_doctor_subcommand_prints_and_returns(capsys):
    with mock.patch("sonari.cli.doctor.doctor",
                    return_value=[("say", True, "/usr/bin/say"),
                                  ("afplay", False, "not found")]):
        rc = cli.main(["doctor"])
    out = capsys.readouterr().out
    assert "say" in out and "afplay" in out
    assert rc == 1  # any failing check -> non-zero


def test_doctor_subcommand_all_ok_returns_zero(capsys):
    with mock.patch("sonari.cli.doctor.doctor", return_value=[("say", True, "ok")]):
        rc = cli.main(["doctor"])
    assert rc == 0
    assert "say" in capsys.readouterr().out


def test_doctor_plugin_path_detail_contains_app_path():
    """The 'plugin path resolved' detail must carry the actual app_path from the
    install record — a hollow reader (returning None) would produce a different
    detail string, proving the patch is load-bearing."""
    _, patches = _patches(install_record={"app_path": "/SENTINEL/app"})
    d = _as_dict(_run(patches))
    assert "/SENTINEL/app" in d["plugin path resolved"][1]


def test_doctor_includes_hotkey_rows(monkeypatch):
    from tests._fakeplatform import fake_platform, FakeSupervisor

    class HK:
        def doctor_rows(self):
            return [("hotkey chords", True, "no collisions")]

    pb = fake_platform(supervisor=FakeSupervisor())
    pb.hotkey = HK()
    monkeypatch.setattr(cli, "_platform", lambda: pb)
    monkeypatch.setattr("os.access", lambda *a, **k: True)
    monkeypatch.setattr("sonari.paths.ensure_sonari_dir", lambda: None)
    monkeypatch.setattr("sonari.client.send", lambda *a, **k: {"ok": True})
    monkeypatch.setattr("sonari.install_record.read_install_record", lambda: {"app_path": "/a"})
    monkeypatch.setattr("os.path.exists", lambda p: True)
    names = {r[0] for r in cli.doctor.doctor()}
    assert "hotkey chords" in names


def _doctor_rows(monkeypatch):
    pb = fake_platform(supervisor=FakeSupervisor(), hotkey=FakeHotkey(ok=True, detail="ok"))
    monkeypatch.setattr(cli, "_platform", lambda: pb)
    return {name: (ok, detail) for name, ok, detail in cli.doctor.doctor()}


def test_doctor_neural_row_ok_and_green_when_absent(monkeypatch):
    monkeypatch.setattr(kp, "neural_enabled", lambda: False)
    rows = _doctor_rows(monkeypatch)
    assert "neural voices" in rows
    ok, detail = rows["neural voices"]
    assert ok is True and "not installed" in detail


def test_doctor_neural_row_fails_when_venv_unhealthy(monkeypatch):
    monkeypatch.setattr(kp, "neural_enabled", lambda: True)
    monkeypatch.setattr(kp, "neural_healthy", lambda app: False)
    rows = _doctor_rows(monkeypatch)
    ok, detail = rows["neural voices"]
    assert ok is False and "voices install" in detail


def test_doctor_neural_row_ready_when_healthy(monkeypatch):
    """Healthy venv -> (True, detail containing "ready") with the venv python path."""
    monkeypatch.setattr(kp, "neural_enabled", lambda: True)
    monkeypatch.setattr(kp, "neural_healthy", lambda app: True)
    monkeypatch.setattr("sonari.paths.kokoro_venv_python", lambda: "/venv/bin/python")
    rows = _doctor_rows(monkeypatch)
    ok, detail = rows["neural voices"]
    assert ok is True and "ready" in detail


# ---------------------------------------------------------------------------
# BUG-10: a fail-class row that observes Claude Code's OWN state -- is the
# sonari plugin enabled in ~/.claude/settings.json at all? Without it, every
# other row can render green while no hook can ever reach the daemon.
# `_patches()` above mocks `os.path.exists` -> True globally, so this row
# must be driven through `open()` (a real fixture file), never through that
# mock -- see the module docstring above `_claude_plugin_row`.
# ---------------------------------------------------------------------------

import json

from sonari.cli.doctor import _claude_plugin_row


def _settings(tmp_path, enabled):
    p = tmp_path / "settings.json"
    p.write_text(json.dumps({"enabledPlugins": enabled}), encoding="utf-8")
    return p


def test_claude_plugin_row_is_green_when_sonari_is_enabled(tmp_path):
    name, ok, detail = _claude_plugin_row(_settings(tmp_path, {"sonari@sonari": True}))
    assert (name, ok) == ("Claude Code plugin", True)
    assert "sonari@sonari" in detail


def test_claude_plugin_row_is_red_when_sonari_is_disabled_or_absent(tmp_path):
    assert _claude_plugin_row(_settings(tmp_path, {"sonari@sonari": False}))[1] is False
    assert _claude_plugin_row(_settings(tmp_path, {"other@x": True}))[1] is False


def test_claude_plugin_row_is_red_with_no_claude_code_settings_at_all(tmp_path):
    name, ok, detail = _claude_plugin_row(tmp_path / "missing.json")
    assert ok is False and "/plugin" in detail


def test_claude_plugin_row_reads_the_home_settings_by_default():
    # sonari.paths.CLAUDE_SETTINGS_PATH is conftest's per-test isolated
    # ~/.claude/settings.json (see tests/_isolation.py's repoint) -- write the
    # fixture there rather than reconstructing the path independently, which
    # also pins that the row's default arg is actually wired to it. Cleaned
    # up regardless: this fixture's own tmp_path is fresh per test, but a
    # left-behind file would still make test_bug10's "no ~/.claude at all"
    # precondition false for any test collected in the same session.
    from sonari import paths
    settings = paths.CLAUDE_SETTINGS_PATH
    claude_dir = settings.parent
    pre_existing = claude_dir.exists()
    claude_dir.mkdir(parents=True, exist_ok=True)
    settings.write_text(
        json.dumps({"enabledPlugins": {"sonari@sonari": True}}), encoding="utf-8")
    try:
        assert _claude_plugin_row()[1] is True
    finally:
        settings.unlink()
        if not pre_existing:
            claude_dir.rmdir()


def test_claude_plugin_row_is_spoken_by_name_and_is_not_warn_class():
    from sonari.cli import checkmeta
    # Membership, not the return value: spoken_name() falls back to the raw
    # check name, so `spoken_name("Claude Code plugin") == "Claude Code
    # plugin"` would hold even with no _SPOKEN entry at all -- see
    # test_doctor_voice_row.py's own comment on the same trap.
    assert "Claude Code plugin" in checkmeta._SPOKEN
    assert not checkmeta.is_warn("Claude Code plugin")


def test_claude_plugin_row_enabled_detail_is_exact(tmp_path):
    """test_claude_plugin_row_is_green_when_sonari_is_enabled above only checks
    `"sonari@sonari" in detail`, which a mangled-but-still-containing-the-key
    detail string ("XXenabled ({0})XX".format(...)) would still satisfy --
    pin the whole sentence."""
    row = _claude_plugin_row(_settings(tmp_path, {"sonari@sonari": True}))
    assert row == ("Claude Code plugin", True, "enabled (sonari@sonari)")


def test_claude_plugin_row_disabled_name_and_detail_are_exact(tmp_path):
    """test_claude_plugin_row_is_red_when_sonari_is_disabled_or_absent above
    only checks the ok flag -- pin the check name and the full three-fragment
    sentence the owner hears when the plugin is off."""
    row = _claude_plugin_row(_settings(tmp_path, {"sonari@sonari": False}))
    assert row == ("Claude Code plugin", False,
                    "the sonari plugin is not enabled in Claude Code, so no hook can "
                    "reach Sonari and every session is silent - in Claude Code run "
                    "/plugin and enable sonari")


def test_claude_plugin_row_matches_prefix_not_suffix_of_the_plugin_key(tmp_path):
    """The real key is "sonari@sonari" (name@marketplace); the row must gate
    on the PREFIX (the plugin name) being "sonari", not on any part of the
    key containing it. A foreign plugin from a marketplace that happens to be
    named "sonari" ("other@sonari") must NOT read as sonari being enabled."""
    row = _claude_plugin_row(_settings(tmp_path, {"other@sonari": True}))
    assert row[1] is False


def test_claude_plugin_row_missing_settings_name_and_detail_are_exact(tmp_path):
    """test_claude_plugin_row_is_red_with_no_claude_code_settings_at_all above
    only checks `"/plugin" in detail`, which survives a mangled fragment of
    the sentence as long as the literal "/plugin" substring is untouched --
    pin the check name and the full formatted sentence instead."""
    missing = tmp_path / "missing.json"
    row = _claude_plugin_row(missing)
    assert row == ("Claude Code plugin", False,
                    "no Claude Code settings at {0} - in Claude Code run /plugin "
                    "and enable sonari".format(missing))


def test_claude_plugin_row_is_red_when_settings_cannot_be_read(tmp_path):
    """The OSError/ValueError branch (settings.json exists but can't be read
    as JSON) was previously uncovered entirely -- distinct from the
    FileNotFoundError branch above. A directory in place of the file raises
    IsADirectoryError, a subclass of OSError, at the `open()` call."""
    name, ok, detail = _claude_plugin_row(tmp_path)
    assert name == "Claude Code plugin"
    assert ok is False
    assert detail.startswith("cannot read {0}: ".format(tmp_path))


def test_claude_plugin_row_exception_is_caught_and_reported():
    """doctor() wraps the _claude_plugin_row() call in try/except so a raise
    from it can never crash the whole health check -- but the fallback row it
    appends must still be unambiguously the "Claude Code plugin" fail-class
    row, with the real exception text, not swallowed into some other row or
    silently marked healthy."""
    _, patches = _patches()
    patches.append(mock.patch("sonari.cli.doctor._claude_plugin_row",
                               side_effect=RuntimeError("boom")))
    d = _as_dict(_run(patches))
    assert d["Claude Code plugin"] == (False, "error: boom")


def test_doctor_probes_neural_health_at_most_once_per_run(monkeypatch):
    """neural_healthy() spawns the venv interpreter. With a Kokoro voice
    configured both the voice row and the neural-voices row need the answer,
    and doctor asks ONCE per run (the plan's 'never twice' requirement)."""
    from sonari import kokoro
    calls = []
    monkeypatch.setattr(kp, "neural_enabled", lambda: True)
    monkeypatch.setattr(kp, "neural_healthy", lambda app: calls.append(app) or True)
    monkeypatch.setattr(kokoro, "is_installed", lambda: False)
    pb = fake_platform(supervisor=FakeSupervisor(), hotkey=FakeHotkey(ok=True, detail="ok"))
    monkeypatch.setattr(cli, "_platform", lambda: pb)
    with mock.patch("sonari.client.send", return_value={"ok": True, "voice": "af_heart"}):
        rows = {n: (ok, d) for n, ok, d in cli.doctor.doctor()}
    assert rows["voice"] == (True, "af_heart")
    assert rows["neural voices"][0] is True
    assert len(calls) == 1


def test_sonari_dir_writable_except_branch_reports_unhealthy_under_the_right_name():
    """A crash inside ensure_sonari_dir() (disk full, permissions) must render
    this row FALSE under its own name -- not silently green, and not vanished
    from the dict (both would defeat downstream checkmeta lookups by name)."""
    _, patches = _patches()
    patches[2] = mock.patch("sonari.paths.ensure_sonari_dir",
                            side_effect=OSError("disk full"))
    d = _as_dict(_run(patches))
    assert d["SONARI_DIR writable"] == (False, "error: disk full")


def test_doctor_sends_well_formed_ping_and_status_messages():
    """client.send is mocked with return_value in EVERY other doctor test, so
    the actual call args -- the wire message shape -- are never asserted
    anywhere. Covers both outgoing messages: PING (reachability) and STATUS
    (speech-path liveness)."""
    from sonari.protocol import PROTOCOL_VERSION, MsgType

    sup = FakeSupervisor(
        rows=[("say", True, "/usr/bin/say")],
        hooks_row=("hooks installed", True, "/plug/hooks/hooks.json"),
    )
    with mock.patch.object(cli, "_platform", lambda: fake_platform(supervisor=sup)), \
         mock.patch("os.access", return_value=True), \
         mock.patch("sonari.paths.ensure_sonari_dir"), \
         mock.patch("sonari.client.send", return_value={"ok": True}) as send, \
         mock.patch("sonari.install_record.read_install_record",
                    return_value={"app_path": "/home/u/.sonari/app"}), \
         mock.patch("os.path.exists", return_value=True):
        cli.doctor.doctor()
    assert send.call_count >= 2
    ping_args, ping_kwargs = send.call_args_list[0]
    assert ping_args[0]["v"] == PROTOCOL_VERSION
    assert ping_args[0]["type"] == MsgType.PING
    assert ping_kwargs["expect_reply"] is True
    status_args, status_kwargs = send.call_args_list[1]
    assert status_args[0]["v"] == PROTOCOL_VERSION
    assert status_args[0]["type"] == MsgType.STATUS
    assert status_kwargs["expect_reply"] is True


def test_daemon_socket_is_unhealthy_when_the_reply_is_not_ok():
    """Every other doctor test's client.send returns exactly {'ok': True}. A
    truthy-but-not-ok reply (e.g. a malformed/stale {'ok': False}) must not be
    misread as a healthy daemon -- and the row must keep its own name and its
    own False literal in that specific branch."""
    _, patches = _patches(send={"ok": False})
    d = _as_dict(_run(patches))
    assert d["daemon socket"] == (False, "no ok reply from daemon")


def test_keepalive_except_branch_reports_unhealthy_under_the_right_name():
    """A crash inside _keepalive_row() itself (not just an unreachable
    daemon) must render this row FALSE under its own name -- the systemic
    except-branch pattern shared by every row in doctor()."""
    _, patches = _patches()
    with mock.patch.object(cli.doctor, "_keepalive_row",
                           side_effect=RuntimeError("boom")):
        d = _as_dict(_run(patches))
    assert d["keepalive"] == (False, "error: boom")


def test_voice_except_branch_reports_unhealthy_under_the_right_name():
    """Companion to the keepalive except-branch pin: a crash inside
    _voice_row() itself must render False under 'voice', not vanish or go
    green."""
    _, patches = _patches()
    with mock.patch.object(cli.doctor, "_voice_row",
                           side_effect=RuntimeError("boom")):
        d = _as_dict(_run(patches))
    assert d["voice"] == (False, "error: boom")


def test_reachability_except_branch_reports_unhealthy_under_the_right_name():
    """Same systemic except-branch pattern, for the supervisor's own
    reachability_row()."""
    class RaisingSupervisor(FakeSupervisor):
        def reachability_row(self):
            raise RuntimeError("boom")

    sup = RaisingSupervisor(
        rows=[("say", True, "/usr/bin/say")],
        hooks_row=("hooks installed", True, "/plug/hooks/hooks.json"),
    )
    with mock.patch.object(cli, "_platform", lambda: fake_platform(supervisor=sup)), \
         mock.patch("os.access", return_value=True), \
         mock.patch("sonari.paths.ensure_sonari_dir"), \
         mock.patch("sonari.client.send", return_value={"ok": True}), \
         mock.patch("sonari.install_record.read_install_record",
                    return_value={"app_path": "/home/u/.sonari/app"}), \
         mock.patch("os.path.exists", return_value=True):
        d = _as_dict(cli.doctor.doctor())
    assert d["reachability"] == (False, "error: boom")


def test_keymap_resolves_row_reports_true_ok_on_success():
    """Real keymap.resolve_keymap() succeeds against the default keymap; the
    row's own ok literal and its 'ok' detail string are both otherwise
    completely unpinned -- only the row's PRESENCE is checked elsewhere."""
    _, patches = _patches()
    d = _as_dict(_run(patches))
    assert d["keymap resolves"] == (True, "ok")


def test_keymap_resolves_except_branch_reports_unhealthy_under_the_right_name():
    """Same systemic except-branch pattern, for keymap.resolve_keymap()."""
    from sonari import keymap as keymap_mod
    _, patches = _patches()
    with mock.patch.object(keymap_mod, "resolve_keymap",
                           side_effect=RuntimeError("keymap broke")):
        d = _as_dict(_run(patches))
    assert d["keymap resolves"] == (False, "error: keymap broke")


def test_neural_voices_except_branch_reports_unhealthy_under_the_right_name():
    """'neural voices' is one of only two entries in checkmeta._WARN -- a
    mislabeled row here ESCAPES its warn-class exemption (spoken as a hard
    failure instead of staying a silent-in-speech advisory) AND breaks
    checkmeta.is_warn lookups."""
    from sonari.cli import checkmeta
    _, patches = _patches()
    with mock.patch.object(kp, "neural_enabled", side_effect=RuntimeError("boom")):
        d = _as_dict(_run(patches))
    assert d["neural voices"] == (False, "error: boom")
    assert checkmeta.is_warn("neural voices") is True


def test_python3_row_reports_the_resolved_path():
    """No existing doctor()-level test checks this row's ok/detail value at
    all -- only its presence."""
    _, patches = _patches()
    with mock.patch("sonari.cli._resolve_python",
                    return_value="/usr/bin/python3.11"):
        d = _as_dict(_run(patches))
    assert d["python3"] == (True, "/usr/bin/python3.11")


def test_python3_except_branch_reports_unhealthy_under_the_right_name():
    """Same systemic except-branch pattern, for _resolve_python()."""
    _, patches = _patches()
    with mock.patch("sonari.cli._resolve_python", side_effect=RuntimeError("boom")):
        d = _as_dict(_run(patches))
    assert d["python3"] == (False, "error: boom")


def test_plugin_path_resolved_against_a_real_filesystem(tmp_path):
    """Every other doctor test mocks os.path.exists globally to True, which
    hides a wrong path-join component (a mutated subdirectory or filename)
    behind an always-true stub. This drives the row against a REAL directory
    tree instead."""
    app_dir = tmp_path / "app"
    (app_dir / "sonari").mkdir(parents=True)
    (app_dir / "sonari" / "__init__.py").write_text("")

    sup = FakeSupervisor(
        rows=[("say", True, "/usr/bin/say")],
        hooks_row=("hooks installed", True, "/plug/hooks/hooks.json"),
    )
    with mock.patch.object(cli, "_platform", lambda: fake_platform(supervisor=sup)), \
         mock.patch("os.access", return_value=True), \
         mock.patch("sonari.paths.ensure_sonari_dir"), \
         mock.patch("sonari.client.send", return_value={"ok": True}), \
         mock.patch("sonari.install_record.read_install_record",
                    return_value={"app_path": str(app_dir)}):
        d = _as_dict(cli.doctor.doctor())
    assert d["plugin path resolved"] == (True, str(app_dir))


def test_plugin_path_resolved_is_false_when_the_app_copy_has_no_sonari_package(tmp_path):
    """Companion to the positive real-filesystem case: the app directory
    genuinely EXISTS but has no sonari/__init__.py -- ok must still be False
    (pins the 'and' between bool(init) and os.path.exists(init), not just the
    two path components)."""
    app_dir = tmp_path / "app"
    app_dir.mkdir()

    sup = FakeSupervisor(
        rows=[("say", True, "/usr/bin/say")],
        hooks_row=("hooks installed", True, "/plug/hooks/hooks.json"),
    )
    with mock.patch.object(cli, "_platform", lambda: fake_platform(supervisor=sup)), \
         mock.patch("os.access", return_value=True), \
         mock.patch("sonari.paths.ensure_sonari_dir"), \
         mock.patch("sonari.client.send", return_value={"ok": True}), \
         mock.patch("sonari.install_record.read_install_record",
                    return_value={"app_path": str(app_dir)}):
        d = _as_dict(cli.doctor.doctor())
    assert d["plugin path resolved"][0] is False


def test_plugin_path_resolved_except_branch_reports_unhealthy_under_the_right_name():
    """Same systemic except-branch pattern, for install_record.read_install_record()."""
    _, patches = _patches()
    patches[4] = mock.patch("sonari.install_record.read_install_record",
                            side_effect=RuntimeError("boom"))
    d = _as_dict(_run(patches))
    assert d["plugin path resolved"] == (False, "error: boom")


def test_doctor_voice_row_fails_open_when_the_neural_probe_raises(monkeypatch):
    """Whole-branch review (opus M-2): if the neural probe itself raises, the
    voice row must not spawn its own second probe and go red on a working
    voice -- the spec's fail-open rule for an UNREADABLE fact applies; the
    neural-voices row still reports the error."""
    from sonari import kokoro
    calls = []

    def boom():
        raise RuntimeError("uv hiccup")

    monkeypatch.setattr(kp, "neural_enabled", boom)
    monkeypatch.setattr(kp, "neural_healthy", lambda app: calls.append(app) or False)
    monkeypatch.setattr(kokoro, "is_installed", lambda: False)
    pb = fake_platform(supervisor=FakeSupervisor(), hotkey=FakeHotkey(ok=True, detail="ok"))
    monkeypatch.setattr(cli, "_platform", lambda: pb)
    with mock.patch("sonari.client.send", return_value={"ok": True, "voice": "af_heart"}):
        rows = {n: (ok, d) for n, ok, d in cli.doctor.doctor()}
    assert rows["voice"][0] is True
    assert rows["neural voices"][0] is False and "error" in rows["neural voices"][1]
    assert calls == []


def test_doctor_voice_row_falls_back_to_local_kokoro_when_venv_is_not_provisioned(monkeypatch):
    """Companion to test_doctor_probes_neural_health_at_most_once_per_run:
    with the venv NOT provisioned (neural_enabled() returns False, no
    exception), doctor's own neural_ok defaults to "unknown" and hands that
    straight to _voice_row, whose OWN lazy probe (_neural_ok(), which also
    checks a locally-importable kokoro package) must still get a chance to
    run -- "the venv isn't there" must not silently become "the voice is
    broken" when kokoro works locally."""
    from sonari import kokoro
    monkeypatch.setattr(kp, "neural_enabled", lambda: False)
    monkeypatch.setattr(kokoro, "is_installed", lambda: True)
    pb = fake_platform(supervisor=FakeSupervisor(), hotkey=FakeHotkey(ok=True, detail="ok"))
    monkeypatch.setattr(cli, "_platform", lambda: pb)
    with mock.patch("sonari.client.send", return_value={"ok": True, "voice": "af_heart"}):
        rows = {n: (ok, d) for n, ok, d in cli.doctor.doctor()}
    assert rows["voice"] == (True, "af_heart")


def test_reachable_old_daemon_is_incompatible():
    _, patches = _patches(send={'ok': True})
    rows = _as_dict(_run(patches))
    assert rows['daemon socket'][0] is True
    assert rows['hook compatibility'][0] is False


def test_codex_only_install_does_not_require_claude_plugin():
    _, patches = _patches(send={'ok': True, 'capabilities': {'session_source': 1, 'codex_transcript': 1},
                               'codex': {'degraded': False, 'attached': 0, 'active': 0}})
    patches += [mock.patch('sonari.codex_setup.inspect_codex', return_value=('enabled', 'native hooks enabled')),
                mock.patch('sonari.cli.doctor._claude_plugin_row', return_value=('Claude Code plugin', False, 'missing'))]
    rows = _as_dict(_run(patches))
    assert rows['Claude Code plugin'][0] is True
    assert rows['Codex CLI plugin'][0] is True
    assert rows['Codex capture'][0] is True
    assert 'no active' in rows['Codex capture'][1]


def test_claude_only_install_keeps_codex_optional():
    _, patches = _patches(send={'ok': True, 'capabilities': {'session_source': 1}})
    patches += [mock.patch('sonari.codex_setup.inspect_codex', return_value=('absent', 'not configured')),
                mock.patch('sonari.cli.doctor._claude_plugin_row', return_value=('Claude Code plugin', True, 'enabled'))]
    rows = _as_dict(_run(patches))
    assert rows['Codex CLI plugin'][0] is True
    assert rows['hook compatibility'][0] is True


def test_codex_capture_degradation_is_not_terminal_death():
    _, patches = _patches(send={'ok':True,'capabilities':{'session_source':1,'codex_transcript':1},
                               'codex':{'degraded':True,'attached':0,'active':0}})
    patches.append(mock.patch('sonari.codex_setup.inspect_codex', return_value=('enabled','enabled')))
    rows = _as_dict(_run(patches))
    assert rows['daemon socket'][0] is True
    assert rows['Codex capture'][0] is False
    assert 'native session remains available' in rows['Codex capture'][1]


def test_unavailable_optional_codex_probe_does_not_break_claude_only_install():
    _, patches = _patches(send={'ok':True,'capabilities':{'session_source':1}})
    patches += [mock.patch('sonari.codex_setup.inspect_codex', return_value=('unknown','cannot verify')),
                mock.patch('sonari.cli.doctor._claude_plugin_row', return_value=('Claude Code plugin',True,'enabled'))]
    rows = _as_dict(_run(patches))
    assert rows['Codex CLI plugin'][0] is True
    assert 'unverified' in rows['Codex CLI plugin'][1]


@pytest.mark.parametrize('capture', [None, 'malformed', [], {},
    {'degraded':False,'attached':0},
    {'degraded':0,'attached':0,'active':0},
    {'degraded':False,'attached':True,'active':0},
    {'degraded':False,'attached':0,'active':False},
    {'degraded':False,'attached':-1,'active':0},
    {'degraded':False,'attached':0,'active':-1},
    {'degraded':False,'attached':1.0,'active':0},
    {'degraded':False,'attached':0,'active':'0'},
])
def test_unknown_or_malformed_codex_capture_is_not_healthy_idle(capture):
    reply = {'ok':True,'capabilities':{'session_source':1,'codex_transcript':1}}
    if capture is not None:
        reply['codex'] = capture
    _, patches = _patches(send=reply)
    patches.append(mock.patch('sonari.codex_setup.inspect_codex',return_value=('enabled','enabled')))
    row = _as_dict(_run(patches))['Codex capture']
    assert row[0] is False
    assert 'unavailable' in row[1] and 'no active' not in row[1]


def test_failed_status_does_not_claim_idle_codex_capture():
    def send(msg, **kwargs):
        if msg['type'] == 'status':
            raise TimeoutError('no status')
        return {'ok':True,'capabilities':{'session_source':1,'codex_transcript':1}}
    _, patches = _patches()
    patches[3] = mock.patch('sonari.client.send',side_effect=send)
    patches.append(mock.patch('sonari.codex_setup.inspect_codex',return_value=('enabled','enabled')))
    rows = _as_dict(_run(patches))
    assert rows['daemon socket'][0] is True
    assert rows['Codex capture'][0] is False
    assert 'unavailable' in rows['Codex capture'][1]


def test_valid_attached_codex_capture_reports_counts():
    _, patches = _patches(send={'ok':True,'codex':{'degraded':False,'attached':2,'active':1}})
    patches.append(mock.patch('sonari.codex_setup.inspect_codex',return_value=('enabled','enabled')))
    row = _as_dict(_run(patches))['Codex capture']
    assert row[0] is True
    assert '2 transcripts attached' in row[1] and '1 readers active' in row[1]


def test_doctor_negotiates_both_capabilities_for_enabled_codex():
    def send(msg, **kwargs):
        reply = {'ok': True, 'codex': {'degraded':False,'attached':0,'active':0}}
        if msg.get('capabilities') is True:
            reply['capabilities'] = {'session_source':1,'codex_transcript':1}
        return reply
    _, patches = _patches()
    patches[3] = mock.patch('sonari.client.send',side_effect=send)
    patches.append(mock.patch('sonari.codex_setup.inspect_codex',return_value=('enabled','enabled')))
    assert _as_dict(_run(patches))['hook compatibility'][0] is True


@pytest.mark.parametrize('codex,claude,codex_ok,claude_ok', [
    ('disabled',True,True,True), ('absent',False,True,False),
    ('unknown',False,False,False), ('hooks_disabled',True,False,True),
])
def test_optional_harness_health_requires_an_enabled_integration(codex,claude,codex_ok,claude_ok):
    _, patches = _patches()
    patches += [mock.patch('sonari.codex_setup.inspect_codex',return_value=(codex,'configuration detail')),
                mock.patch('sonari.cli.doctor._claude_plugin_row',return_value=('Claude Code plugin',claude,'plugin detail'))]
    rows = _as_dict(_run(patches))
    assert rows['Codex CLI plugin'][0] is codex_ok
    assert rows['Claude Code plugin'][0] is claude_ok
