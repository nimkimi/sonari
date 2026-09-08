import io
import json

from sonari.sessions import SessionSource

from sonari.summarizer import (
    ClaudeCliSummarizer, SummarizeResult, select_summarizer, NARRATOR_PROMPT,
    _DISALLOWED_TOOLS, _INSTRUCTION,
)


class _FakeProc:
    def __init__(self, out, err="", returncode=0):
        self.returncode = returncode
        self.pid = 4242
        self.stdin = io.BytesIO()
        self.stdout = io.BytesIO(out.encode())
        self.stderr = io.BytesIO(err.encode())

    def poll(self):
        return self.returncode      # already complete

    def wait(self, timeout=None):
        return self.returncode


class _FakePopen:
    def __init__(self, out, err="", returncode=0):
        self._out, self._err, self._rc, self.calls = out, err, returncode, []

    def __call__(self, argv, **kwargs):
        self.calls.append({"argv": argv, **kwargs})
        return _FakeProc(self._out, self._err, self._rc)


def _stream(*events):
    """Build a stream-json stdout blob (one JSON object per line)."""
    return "\n".join(json.dumps(e) for e in events)


def _assistant(*blocks):
    return {"type": "assistant", "message": {"content": list(blocks)}}


def _text(t):
    return {"type": "text", "text": t}


def _thinking(t="mulling"):
    return {"type": "thinking", "thinking": t}


def _result(subtype="success", is_error=False):
    return {"type": "result", "subtype": subtype, "is_error": is_error, "num_turns": 1}


def _ok(text="All tests passed."):
    # Real shape: a thinking block, then the clean text block, then a result event.
    return _stream(_assistant(_thinking(), _text(text)), _result())


def test_child_env_scrubs_both_api_keys_and_inherits_the_rest():
    env = {"ANTHROPIC_API_KEY": "sk-secret", "ANTHROPIC_AUTH_TOKEN": "tok",
           "PATH": "/usr/bin", "HOME": "/home/nima"}
    fake = _FakePopen(_ok())
    s = ClaudeCliSummarizer(popen=fake, which=lambda n: "/usr/bin/claude", env=env)
    s.summarize("Slice: 1 item.\nassistant: hi.", timeout_s=5)
    child_env = fake.calls[0]["env"]
    assert "ANTHROPIC_API_KEY" not in child_env
    assert "ANTHROPIC_AUTH_TOKEN" not in child_env
    assert child_env["PATH"] == "/usr/bin" and child_env["HOME"] == "/home/nima"


def test_argv_carries_flags_model_and_stable_narrator_prompt():
    fake = _FakePopen(_ok())
    s = ClaudeCliSummarizer(popen=fake, model="haiku",
                            which=lambda n: "/c", env={})
    s.summarize("x", timeout_s=5)
    argv = fake.calls[0]["argv"]
    assert argv[0] == "/c" and argv[1] == "-p"   # argv[0] = the which()-resolved path
    assert argv[2] == _INSTRUCTION               # the -p prompt is the stable instruction
    assert argv[argv.index("--model") + 1] == "haiku"
    # stream-json + --verbose: we read the FIRST assistant text block, not .result.
    assert argv[argv.index("--output-format") + 1] == "stream-json"
    assert "--verbose" in argv
    assert argv[argv.index("--max-turns") + 1] == "1"
    # The child must stay tool-less: dropping/truncating this list would let the
    # summarizer run Bash/Read/etc. Pin the exact value, adjacent to its flag.
    assert argv[argv.index("--disallowedTools") + 1] == _DISALLOWED_TOOLS
    assert argv[argv.index("--system-prompt") + 1] == NARRATOR_PROMPT
    # Spec §6 non-negotiable #3 pinned: never resume/continue the user's live session.
    assert "--continue" not in argv and "--resume" not in argv
    assert fake.calls[0]["cwd"]                  # neutral temp cwd, not the caller's


def test_first_text_block_is_the_summary():
    out = _ok("The build is green.")
    r = ClaudeCliSummarizer(popen=_FakePopen(out),
                            which=lambda n: "/c", env={}).summarize("x", timeout_s=5)
    assert r.is_ok and r.text == "The build is green."


def test_error_max_turns_with_text_is_still_success():
    # The load-bearing case: the model produced a clean summary, then the harness
    # aborted with error_max_turns (it wanted to keep going). We ALREADY have the
    # answer -> success, ignore the error subtype and the non-zero exit.
    out = _stream(_assistant(_thinking(), _text("All 1105 tests passed.")),
                  _result(subtype="error_max_turns", is_error=True))
    r = ClaudeCliSummarizer(popen=_FakePopen(out, returncode=1),
                            which=lambda n: "/c", env={}).summarize("x", timeout_s=5)
    assert r.is_ok and r.text == "All 1105 tests passed."


def test_first_text_block_wins_over_later_pollution():
    # A later reflection turn ("You're right...") must NOT be what we speak.
    out = _stream(
        _assistant(_thinking(), _text("Tests passed and the build is green.")),
        _assistant(_thinking(), _text("You're right, I was summarizing the transcript.")),
        _result())
    r = ClaudeCliSummarizer(popen=_FakePopen(out),
                            which=lambda n: "/c", env={}).summarize("x", timeout_s=5)
    assert r.is_ok and r.text == "Tests passed and the build is green."


def test_logged_out_no_text_block_is_detected():
    # Logged-out fails before any assistant text; the message may land on stderr.
    r = ClaudeCliSummarizer(popen=_FakePopen("", err="Not logged in · Please run /login",
                                             returncode=1),
                            which=lambda n: "/c", env={}).summarize("x", timeout_s=5)
    assert not r.is_ok and r.reason == "logged_out"


def test_no_text_block_maps_to_error():
    # Only a thinking block + an error result, no text -> failure (=> digest).
    out = _stream(_assistant(_thinking()), _result(subtype="error", is_error=True))
    r = ClaudeCliSummarizer(popen=_FakePopen(out, returncode=1),
                            which=lambda n: "/c", env={}).summarize("x", timeout_s=5)
    assert not r.is_ok and r.reason == "error"


def test_missing_binary_is_unavailable_without_spawning():
    fake = _FakePopen(_ok())
    r = ClaudeCliSummarizer(popen=fake, which=lambda n: None,
                            env={}).summarize("x", timeout_s=5)
    assert not r.is_ok and r.reason == "unavailable"
    assert fake.calls == []


class _HangingPopen:
    def __init__(self):
        self.calls = []

    def __call__(self, argv, **kwargs):
        self.calls.append(kwargs)

        class _P:
            pid, returncode = 4243, None
            stdin, stdout, stderr = io.BytesIO(), io.BytesIO(), io.BytesIO()
            def poll(self): return self.returncode
            def wait(self, timeout=None): return self.returncode

        return _P()


def test_timeout_kills_group_and_returns_timeout(monkeypatch):
    import sonari.summarizer as m
    import sonari.subprocess_runner as runner
    killed = []
    def terminate(proc, force=False):
        killed.append(force)
        proc.returncode = -9 if force else -15
    monkeypatch.setattr(runner, "_signal_group", terminate)
    r = m.ClaudeCliSummarizer(popen=_HangingPopen(), which=lambda n: "/c",
                              env={}).summarize("x", timeout_s=0.05)
    assert not r.is_ok and r.reason == "timeout" and killed == [False, True]


def test_select_summarizer_off_auto_claude():
    assert select_summarizer({"summarizer": "off"}) is None
    assert select_summarizer({"summarizer": "auto"}, source=SessionSource(agent="claude"),
                             which=lambda n: None) is None
    s = select_summarizer({"summarizer": "auto", "summary_model": "haiku"},
                          source=SessionSource(agent="claude"), which=lambda n: "/c")
    assert isinstance(s, ClaudeCliSummarizer)


def test_select_summarizer_explicit_claude_ignores_path_probe():
    # "claude" is an explicit owner choice: the adapter is wired even when the
    # binary is not currently on PATH (summarize() degrades to `unavailable`).
    s = select_summarizer({"summarizer": "claude", "summary_model": "haiku"},
                          source=SessionSource(agent="claude"), which=lambda n: None)
    assert isinstance(s, ClaudeCliSummarizer)


def test_config_defaults_include_summarizer_keys():
    from sonari.config import DEFAULTS
    assert DEFAULTS["summarizer"] == "auto"
    assert DEFAULTS["summary_voice"] == "auto"
    assert DEFAULTS["summary_model"] == "haiku"


def test_default_which_falls_back_to_conventional_dirs(tmp_path, monkeypatch):
    # The daemon runs as a LaunchAgent with a bare PATH: shutil.which misses a
    # claude installed in ~/.local/bin. The default resolver must probe the
    # conventional install dirs before giving up.
    import sonari.summarizer as m
    fake = tmp_path / "claude"
    fake.write_text("#!/bin/sh\n")
    fake.chmod(0o755)
    monkeypatch.setattr(m.shutil, "which", lambda n: None)
    monkeypatch.setattr(m, "_FALLBACK_DIRS", (str(tmp_path),))
    assert m._default_which("claude") == str(fake)


def test_default_which_prefers_path_hit_and_requires_executable(tmp_path, monkeypatch):
    import sonari.summarizer as m
    monkeypatch.setattr(m.shutil, "which", lambda n: "/from/path/claude")
    assert m._default_which("claude") == "/from/path/claude"
    plain = tmp_path / "claude"
    plain.write_text("")               # exists but not executable
    plain.chmod(0o644)
    monkeypatch.setattr(m.shutil, "which", lambda n: None)
    monkeypatch.setattr(m, "_FALLBACK_DIRS", (str(tmp_path),))
    assert m._default_which("claude") is None


def test_select_summarizer_auto_uses_fallback_resolution(tmp_path, monkeypatch):
    import sonari.summarizer as m
    fake = tmp_path / "claude"
    fake.write_text("#!/bin/sh\n")
    fake.chmod(0o755)
    monkeypatch.setattr(m.shutil, "which", lambda n: None)
    monkeypatch.setattr(m, "_FALLBACK_DIRS", (str(tmp_path),))
    s = m.select_summarizer({"summarizer": "auto", "summary_model": "haiku"},
                            source=SessionSource(agent="claude"))
    assert isinstance(s, m.ClaudeCliSummarizer)


def test_selector_never_routes_codex_or_unknown_to_claude():
    for source in (None, SessionSource(), SessionSource(agent="codex", model="gpt-6-astra")):
        for mode in ("auto", "claude", "off"):
            fake = _FakePopen(_ok())
            assert select_summarizer({"summarizer": mode}, source=source,
                                     which=lambda n: "/c", popen=fake) is None
            assert fake.calls == []


def test_explicit_claude_uses_summary_model_and_preserves_off():
    source = SessionSource(agent="claude", model="opus")
    assert select_summarizer({"summarizer": "off"}, source=source,
                             which=lambda n: "/c") is None
    fake = _FakePopen(_ok())
    summary = select_summarizer({"summarizer": "auto", "summary_model": "haiku"},
                                source=source, which=lambda n: "/c", popen=fake)
    assert summary.summarize("hello").is_ok
    argv = fake.calls[0]["argv"]
    assert argv[argv.index("--model") + 1] == "haiku"


def test_claude_drains_large_stream_before_exit_and_reaps(tmp_path):
    import os
    import subprocess
    import sys
    import time
    import threading
    children=[]
    watchdogs=[]
    output=_stream(_assistant(_thinking("x"*100000), _text("The build passed.")), _result())
    home=tmp_path/"child-home"
    home.mkdir()
    def spawn(argv, **kwargs):
        proc=subprocess.Popen([sys.executable,"-B","-c",
            "import os,sys; os.write(2,b'e'*100000); print("+repr(output)+"); sys.stdin.read()"], **kwargs)
        children.append(proc)
        watchdog=threading.Timer(2,proc.kill)
        watchdog.start()
        watchdogs.append(watchdog)
        return proc
    started=time.monotonic()
    result=ClaudeCliSummarizer(popen=spawn,which=lambda n:"/fake/claude",
        env={"HOME":str(home),"PYTHONDONTWRITEBYTECODE":"1"}).summarize("a"*120000,timeout_s=1)
    for watchdog in watchdogs:
        watchdog.cancel()
        watchdog.join()
    assert result.is_ok and result.text=="The build passed."
    assert time.monotonic()-started < 2
    assert list(home.iterdir())==[]
    with __import__('pytest').raises(ChildProcessError):
        os.waitpid(children[0].pid,os.WNOHANG)


def test_claude_rejects_oversized_whole_slice_without_spawn():
    fake=_FakePopen(_ok())
    result=ClaudeCliSummarizer(popen=fake,which=lambda n:"/c",env={}).summarize("é"*70000)
    assert not result.is_ok and fake.calls==[]


def test_daemon_preserves_captured_unknown_provenance_after_live_source_adoption():
    from tests.daemon_helpers import make_daemon
    daemon, _, _, sessions, config = make_daemon(foreground=None)
    native = '22222222-2222-4222-8222-222222222222'
    sessions.register(native, cwd='/work/project')
    captured = sessions.source(native)
    sessions.bind_source('claude', native, cwd='/work/project')
    config['summarizer'] = 'claude'
    # A later live identity must not authorize an earlier unknown-source slice.
    assert daemon._summarizer(native, source=captured) is None
    assert isinstance(daemon._summarizer(native), ClaudeCliSummarizer)


def test_codex_selection_requires_matching_attached_source(tmp_path):
    from types import SimpleNamespace
    from sonari.summarizer import select_summarizer
    from sonari.sessions import SessionSource
    from sonari.codex_summarizer import CodexCliSummarizer
    source = SessionSource('codex', 'native', model='gpt-6-astra')
    context = SimpleNamespace(native_session_id='native', model='gpt-6-astra',
                              codex_home=str(tmp_path), transcript_path='/exact/session')
    adapter = select_summarizer({'summarizer': 'claude'}, source=source, codex_context=context)
    assert isinstance(adapter, CodexCliSummarizer)
    assert adapter._model == source.model and adapter._codex_home == str(tmp_path)
    assert select_summarizer({'summarizer': 'off'}, source=source, codex_context=context) is None
    assert select_summarizer({}, source=source) is None
    context.model = 'other'
    assert select_summarizer({}, source=source, codex_context=context) is None


def test_claude_accepts_exact_input_and_final_byte_limits():
    fake = _FakePopen(_ok("é"*8192))
    result = ClaudeCliSummarizer(popen=fake, which=lambda n:"/c", env={}).summarize("é"*65536)
    assert result.is_ok and result.text == "é"*8192


def test_claude_rejects_final_text_above_utf8_byte_limit():
    fake = _FakePopen(_ok("é"*8192+"x"))
    result = ClaudeCliSummarizer(popen=fake, which=lambda n:"/c", env={}).summarize("slice")
    assert not result.is_ok and result.text == "" and result.reason == "output_limit"


def test_claude_precancellation_and_invalid_input_fail_without_spawn():
    import threading
    cancel = threading.Event()
    cancel.set()
    fake = _FakePopen(_ok())
    adapter = ClaudeCliSummarizer(popen=fake, which=lambda n:"/c", env={})
    result = adapter.summarize("slice", cancel=cancel)
    assert not result.is_ok and result.reason == "error"
    result = adapter.summarize("\ud800")
    assert not result.is_ok and result.reason == "error"
    assert fake.calls == []


def test_claude_invalid_utf8_output_cannot_publish_answer():
    class Invalid(_FakePopen):
        def __call__(self, argv, **kwargs):
            proc = super().__call__(argv, **kwargs)
            proc.stdout = io.BytesIO(b"\xff")
            return proc
    result = ClaudeCliSummarizer(popen=Invalid(""), which=lambda n:"/c", env={}).summarize("slice")
    assert not result.is_ok and result.reason == "error"


def test_explicit_unknown_source_snapshot_cannot_adopt_later_claude_identity():
    from tests.daemon_helpers import make_daemon
    daemon, _, _, sessions, config = make_daemon(foreground=None)
    native = '22222222-2222-4222-8222-222222222222'
    sessions.register(native,cwd='/work/project')
    captured = sessions.source(native)
    sessions.bind_source('claude',native,cwd='/work/project')
    config['summarizer'] = 'claude'
    assert daemon._summarizer(native,source=captured) is None
    assert isinstance(daemon._summarizer(native),ClaudeCliSummarizer)
