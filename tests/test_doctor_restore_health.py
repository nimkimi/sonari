# tests/test_doctor_restore_health.py
import json
from unittest import mock

from sonari import cli
from sonari.daemon import persistence
from tests._fakeplatform import fake_platform, FakeSupervisor, FakeHotkey


def _rows(tmp_path, payload=None, write=True):
    state = tmp_path / "state.json"
    if write:
        state.write_text(json.dumps(payload), encoding="utf-8")
    pb = fake_platform(supervisor=FakeSupervisor(), hotkey=FakeHotkey())
    with mock.patch.object(cli, "_platform", lambda: pb), \
         mock.patch("sonari.paths.STATE_PATH", state), \
         mock.patch("sonari.client.send", return_value={"ok": True}):
        return {n: (ok, d) for n, ok, d in cli.doctor.doctor()}


def test_absent_state_is_reported_but_not_a_failure(tmp_path):
    ok, detail = _rows(tmp_path, write=False)["restore health"]
    assert ok is True
    assert "no saved state" in detail


def test_unparseable_state_fails_loudly(tmp_path):
    state = tmp_path / "state.json"
    state.write_text("{not json", encoding="utf-8")
    pb = fake_platform(supervisor=FakeSupervisor(), hotkey=FakeHotkey())
    with mock.patch.object(cli, "_platform", lambda: pb), \
         mock.patch("sonari.paths.STATE_PATH", state), \
         mock.patch("sonari.client.send", return_value={"ok": True}):
        rows = {n: (ok, d) for n, ok, d in cli.doctor.doctor()}
    assert rows["restore health"][0] is False


def test_version_mismatch_warns_that_the_pile_will_be_dropped(tmp_path):
    bad = {"version": persistence.STATE_VERSION + 1, "sessions": {}}
    ok, detail = _rows(tmp_path, bad)["restore health"]
    assert ok is False
    assert "dropped" in detail


def test_healthy_state_reports_the_session_count(tmp_path):
    good = {"version": persistence.STATE_VERSION,
            "sessions": {"a": {}, "b": {}}}
    ok, detail = _rows(tmp_path, good)["restore health"]
    assert ok is True
    assert "2" in detail


def test_restore_health_names_a_singular_session(tmp_path):
    good = {"version": persistence.STATE_VERSION, "sessions": {"a": {}}}
    ok, detail = _rows(tmp_path, good)["restore health"]
    assert ok is True
    assert detail.startswith("1 session,")


def test_restore_health_reports_the_exact_age_in_hours(tmp_path):
    """age_h's formula and divisor are otherwise unpinned -- only the session
    count substring is checked elsewhere, never the age text itself."""
    import os
    import time as time_mod

    good = {"version": persistence.STATE_VERSION, "sessions": {"a": {}, "b": {}}}
    state = tmp_path / "state.json"
    state.write_text(json.dumps(good), encoding="utf-8")
    old = time_mod.time() - 240 * 3600.0
    os.utime(state, (old, old))
    ok, detail = _rows(tmp_path, good, write=False)["restore health"]
    assert ok is True
    assert "240.0h ago" in detail, detail


def test_restore_health_names_plural_sessions(tmp_path):
    good = {"version": persistence.STATE_VERSION,
            "sessions": {"a": {}, "b": {}}}
    ok, detail = _rows(tmp_path, good)["restore health"]
    assert ok is True
    assert detail.startswith("2 sessions,")


def test_restore_health_accepts_readable_legacy_state_without_rewriting(tmp_path):
    payload = {"version": 1, "sessions": {"legacy": {}}}
    state = tmp_path / "state.json"
    state.write_text(json.dumps(payload), encoding="utf-8")
    before = state.read_bytes()
    assert persistence.StateStore(state).load() == payload

    ok, detail = _rows(tmp_path, write=False)["restore health"]

    assert ok is True
    assert detail.startswith("1 session,")
    assert "dropped" not in detail
    assert state.read_bytes() == before


def test_restore_health_rejects_noninteger_current_version(tmp_path):
    payload = {"version": float(persistence.STATE_VERSION), "sessions": {}}
    ok, detail = _rows(tmp_path, payload)["restore health"]
    assert persistence.StateStore(tmp_path / "state.json").load() is None
    assert ok is False
    assert "dropped" in detail
    assert detail.startswith("unsupported state version 2.0; ")
