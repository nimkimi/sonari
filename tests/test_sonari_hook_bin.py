import json
import os
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
HOOK = REPO / "bin" / "sonari-hook"


def _run(event, stdin_bytes, extra_env=None, pythonpath_prefix=None):
    env = dict(os.environ)
    # Force the daemon/send path into a no-op fake so the shim never touches a socket.
    parts = []
    if pythonpath_prefix:
        parts.extend(pythonpath_prefix)
    parts.extend([
        str(REPO / "tests" / "_fakeclient"),
        str(REPO / "src"),
        env.get("PYTHONPATH", ""),
    ])
    env["PYTHONPATH"] = os.pathsep.join(parts)
    if extra_env:
        env.update(extra_env)
    return subprocess.run(
        [sys.executable, str(HOOK), *(event if isinstance(event, list) else [event])],
        input=stdin_bytes,
        capture_output=True,
        env=env,
    )


def test_hook_exists_and_is_executable():
    assert HOOK.exists(), f"missing {HOOK}"
    assert os.access(HOOK, os.X_OK), f"{HOOK} not executable"


def test_hook_sends_messages_and_exits_zero(tmp_path):
    sent_log = tmp_path / "sent.jsonl"
    payload = json.dumps({"session_id": "s1", "delta": "Hi.", "index": 0, "final": True}).encode()
    res = _run("MessageDisplay", payload, {"SONARI_FAKE_SENT_LOG": str(sent_log)})
    assert res.returncode == 0, res.stderr.decode()
    lines = [json.loads(x) for x in sent_log.read_text().splitlines() if x.strip()]
    assert len(lines) == 1
    assert lines[0]["type"] == "prose"
    assert lines[0]["delta"] == "Hi."


def test_hook_invalid_stdin_still_exits_zero(tmp_path):
    sent_log = tmp_path / "sent.jsonl"
    res = _run("MessageDisplay", b"not json at all", {"SONARI_FAKE_SENT_LOG": str(sent_log)})
    assert res.returncode == 0, res.stderr.decode()
    # Empty/invalid stdin -> payload {} -> a prose message with empty delta is still produced.
    lines = [json.loads(x) for x in sent_log.read_text().splitlines() if x.strip()]
    assert len(lines) == 1
    assert lines[0]["type"] == "prose"
    assert lines[0]["delta"] == ""


def test_hook_empty_stdin_exits_zero(tmp_path):
    sent_log = tmp_path / "sent.jsonl"
    res = _run("Stop", b"", {"SONARI_FAKE_SENT_LOG": str(sent_log)})
    assert res.returncode == 0, res.stderr.decode()
    lines = [json.loads(x) for x in sent_log.read_text().splitlines() if x.strip()]
    assert len(lines) == 1
    assert lines[0]["type"] == "earcon"
    assert lines[0]["kind"] == "turn_done"


def test_hook_unknown_event_sends_nothing(tmp_path):
    sent_log = tmp_path / "sent.jsonl"
    res = _run("MadeUp", b"{}", {"SONARI_FAKE_SENT_LOG": str(sent_log)})
    assert res.returncode == 0, res.stderr.decode()
    assert not sent_log.exists() or sent_log.read_text().strip() == ""


def test_hook_capture_dumps_raw_stdin(tmp_path):
    cap = tmp_path / "cap"
    cap.mkdir()
    sent_log = tmp_path / "sent.jsonl"
    raw = b'{"session_id": "s1", "delta": "Cap.", "index": 0, "final": true}'
    res = _run("MessageDisplay", raw, {"SONARI_CAPTURE": str(cap), "SONARI_FAKE_SENT_LOG": str(sent_log)})
    assert res.returncode == 0, res.stderr.decode()
    files = list(cap.glob("MessageDisplay-*.json"))
    assert len(files) == 1
    assert files[0].read_bytes() == raw


def test_hook_send_failure_is_swallowed(tmp_path):
    # When the fake client is told to raise, the shim must still exit 0.
    res = _run("Stop", b"{}", {"SONARI_FAKE_RAISE": "1"})
    assert res.returncode == 0, res.stderr.decode()


def test_hook_partial_batch_send_failure_does_not_drop_subsequent_messages(tmp_path):
    """A transient error on the first send of a two-message event must not
    prevent the second message from being attempted.

    PreToolUse + AskUserQuestion emits [EARCON(choice), CHOICE(...)].
    SONARI_FAKE_RAISE_ON=0 makes the fakeclient raise only on the first send
    (index 0) while the second send (index 1) succeeds and is logged.
    Without a per-send try/except, the exception from send[0] propagates out
    of main() and the second message is never attempted.
    The hook must still exit 0, and the second message must appear in the log.
    """
    sent_log = tmp_path / "sent.jsonl"
    payload = json.dumps({
        "session_id": "s1",
        "tool_name": "AskUserQuestion",
        "tool_input": {"questions": [{"q": "Yes or no?", "options": ["Yes", "No"]}]},
    }).encode()
    res = _run(
        "PreToolUse",
        payload,
        {"SONARI_FAKE_SENT_LOG": str(sent_log), "SONARI_FAKE_RAISE_ON": "0"},
    )
    assert res.returncode == 0, res.stderr.decode()
    # The second message (CHOICE) must have been sent despite the error on the first.
    assert sent_log.exists(), "no messages logged — second send was not attempted"
    lines = [json.loads(x) for x in sent_log.read_text().splitlines() if x.strip()]
    assert len(lines) >= 1, "expected at least the second message to be logged"
    assert lines[0]["type"] == "choice"


def _plant_stale_sonari(stale_dir, init_body):
    """Create a stale 'sonari' package whose hooks_entry crashes if imported."""
    pkg = stale_dir / "sonari"
    pkg.mkdir(parents=True)
    (pkg / "__init__.py").write_text(init_body)
    # A stale hooks_entry that would crash if it were the one imported.
    (pkg / "hooks_entry.py").write_text("raise RuntimeError('stale wins')\n")


def _assert_real_package_won(res, sent_log):
    assert res.returncode == 0, res.stderr.decode()
    lines = [json.loads(x) for x in sent_log.read_text().splitlines() if x.strip()]
    assert len(lines) == 1
    assert lines[0]["type"] == "prose"
    assert lines[0]["delta"] == "Hi."


def test_hook_src_is_first_on_syspath_and_shadows_stale_global(tmp_path):
    """A stale globally-installed 'sonari' must NOT shadow the plugin's own src.

    We plant a fake 'sonari' package (a plain shadowing dir, no extend_path)
    EARLIER on PYTHONPATH than the plugin src and assert the hook still resolves
    the real plugin package (its handle_event produces a real prose message).
    The shim removes any existing src entry and inserts ../src at sys.path[0]
    before importing, so the real package always wins.
    """
    stale = tmp_path / "stale"
    _plant_stale_sonari(stale, "RAISE = True\n")
    sent_log = tmp_path / "sent.jsonl"
    payload = json.dumps({"session_id": "s1", "delta": "Hi.",
                          "index": 0, "final": True}).encode()
    res = _run(
        "MessageDisplay",
        payload,
        extra_env={"SONARI_FAKE_SENT_LOG": str(sent_log)},
        pythonpath_prefix=[str(stale)],
    )
    _assert_real_package_won(res, sent_log)


def test_hook_src_wins_over_stale_extend_path_namespace(tmp_path):
    """A stale 'sonari' using pkgutil.extend_path (the structure of legacy
    editable/develop installs and namespace packages) must ALSO lose to the
    plugin's own src. Its hooks_entry would raise if imported, so if the stale
    copy won the hook would silently send nothing. The shim's unconditional
    insert-at-0 guarantees src wins regardless of the stale package's shape.
    """
    stale = tmp_path / "stale"
    _plant_stale_sonari(
        stale,
        "import pkgutil\n__path__ = pkgutil.extend_path(__path__, __name__)\n",
    )
    sent_log = tmp_path / "sent.jsonl"
    payload = json.dumps({"session_id": "s1", "delta": "Hi.",
                          "index": 0, "final": True}).encode()
    res = _run(
        "MessageDisplay",
        payload,
        extra_env={"SONARI_FAKE_SENT_LOG": str(sent_log)},
        pythonpath_prefix=[str(stale)],
    )
    _assert_real_package_won(res, sent_log)


def test_codex_explicit_route_preserves_payload_and_capture(tmp_path):
    cap = tmp_path / 'capture'
    transcript = tmp_path / 'session with spaces.jsonl'
    transcript.write_bytes(b'captured\n')
    log = tmp_path / 'sent'
    raw = json.dumps({'session_id': 'native', 'transcript_path': str(transcript),
                      'extra': {'unchanged': True}}).encode()
    res = _run(['--agent', 'codex', 'UserPromptSubmit'], raw,
               {'SONARI_FAKE_SENT_LOG': str(log), 'SONARI_CAPTURE': str(cap),
                'CLAUDE_CODE': '1'})
    assert res.returncode == 0 and not res.stdout
    msg = json.loads(log.read_text().splitlines()[0])
    assert msg['type'] == 'codex_hook' and msg['event'] == 'UserPromptSubmit'
    assert msg['payload'] == json.loads(raw)
    stat = transcript.stat()
    assert msg['attachment']['size'] == stat.st_size
    assert msg['attachment']['inode'] == stat.st_ino
    assert msg['attachment']['device'] == stat.st_dev
    assert next(cap.glob('UserPromptSubmit-*.json')).read_bytes() == raw


def test_codex_missing_stat_omits_watermark(tmp_path):
    log = tmp_path / 'sent'
    res = _run(['--agent', 'codex', 'Stop'],
               json.dumps({'session_id': 'n', 'transcript_path': str(tmp_path / 'missing')}).encode(),
               {'SONARI_FAKE_SENT_LOG': str(log)})
    assert res.returncode == 0
    msg = json.loads(log.read_text().splitlines()[0])
    assert not {'size', 'device', 'inode'} & msg['attachment'].keys()


def test_codex_incompatible_daemon_sends_no_typed_event(tmp_path):
    log = tmp_path / 'sent'
    res = _run(['--agent', 'codex', 'Stop'], b'{}',
               {'SONARI_FAKE_SENT_LOG': str(log), 'SONARI_FAKE_OLD': '1'})
    assert res.returncode == 0 and not res.stdout
    assert not log.exists()


def test_claude_hook_sends_without_a_capability_ping(tmp_path):
    # A Claude hook never asks the daemon for source capabilities: it sends as it
    # did before 0.13, so a daemon that cannot answer the ping (SONARI_FAKE_OLD)
    # still receives the Claude event instead of silently losing all speech.
    log = tmp_path / 'sent'
    res = _run('Stop', b'{"session_id": "s1"}',
               {'SONARI_FAKE_SENT_LOG': str(log), 'SONARI_FAKE_OLD': '1'})
    assert res.returncode == 0, res.stderr.decode()
    assert log.exists(), 'the Claude hook was gated on the capability ping and sent nothing'
    lines = [json.loads(x) for x in log.read_text().splitlines() if x.strip()]
    assert len(lines) == 1
    assert lines[0]['type'] == 'earcon' and lines[0]['kind'] == 'turn_done'


def test_codex_watermark_precedes_daemon_start_and_waits_for_ack(monkeypatch, tmp_path):
    import runpy
    from unittest import mock
    from sonari import client
    path = tmp_path / 'native.jsonl'
    path.write_bytes(b'old')
    monkeypatch.setattr(sys, 'argv', ['sonari-hook','--agent','codex','Stop'])
    monkeypatch.setattr(sys, 'stdin', mock.MagicMock(buffer=mock.MagicMock(
        read=lambda: json.dumps({'session_id':'s','transcript_path':str(path)}).encode())))
    sent = []
    monkeypatch.setattr(client, 'ensure_daemon', lambda: path.write_bytes(b'old\nnew data'))
    monkeypatch.setattr(client, 'supports_hooks', lambda agent: True)
    monkeypatch.setattr(client, 'send', lambda msg, **kwargs: sent.append((msg,kwargs)) or {'ok': True})
    monkeypatch.setattr('sonari.install_record.read_install_record', lambda: {'app_path':'/installed'})
    with __import__('pytest').raises(SystemExit):
        runpy.run_path(str(HOOK), run_name='__main__')
    assert sent[0][0]['attachment']['size'] == 3
    assert sent[0][1] == {'expect_reply':True,'timeout':2.5}


@__import__('pytest').mark.parametrize('decision', ['allow','deny',None,'timeout'])
def test_codex_permission_native_stdout(monkeypatch, tmp_path, capsys, decision):
    import runpy
    from unittest import mock
    from sonari import client
    monkeypatch.setattr(sys, 'argv', ['sonari-hook','--agent','codex','PermissionRequest'])
    monkeypatch.setattr(sys, 'stdin', mock.MagicMock(buffer=mock.MagicMock(read=lambda: b'{"session_id":"s"}')))
    monkeypatch.setattr(client, 'ensure_daemon', lambda: None)
    monkeypatch.setattr(client, 'supports_hooks', lambda agent: True)
    def send(msg, **kwargs):
        assert msg['type'] == 'codex_hook'
        assert kwargs == {'expect_reply':True,'timeout':130.0}
        if decision == 'timeout':
            raise TimeoutError()
        return {'decision':decision}
    monkeypatch.setattr(client,'send',send)
    with __import__('pytest').raises(SystemExit):
        runpy.run_path(str(HOOK),run_name='__main__')
    out = capsys.readouterr().out
    assert out == (json.dumps({'hookSpecificOutput': {'hookEventName':'PermissionRequest',
                  'decision':{'behavior':decision}}}) if decision in ('allow','deny') else '')


@__import__('pytest').mark.parametrize('args', [[], ['--agent'], ['--agent','other','Stop'], ['--agent','codex','../Stop']])
def test_malformed_arguments_are_quiet(args, tmp_path):
    log = tmp_path / 'sent'
    result = _run(args,b'private input',{'SONARI_FAKE_SENT_LOG':str(log)})
    assert result.returncode == 0 and not result.stdout and not result.stderr
    assert not log.exists()
