"""Codex auth/config isolation uses fake credentials and a captured runner seam."""
import base64
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import threading
import time

import pytest


def auth_document(**overrides):
    claims = base64.urlsafe_b64encode(json.dumps({"exp": time.time()+3600}).encode()).decode().rstrip("=")
    value = {"auth_mode": "chatgpt", "OPENAI_API_KEY": None,
        "last_refresh": datetime.now(timezone.utc).isoformat(),
        "tokens": {"access_token": "fake."+claims+".signature", "id_token": "fake-id",
                   "account_id": "fake-account", "refresh_token": "MUST-NOT-COPY"},
        "unrelated": "MUST-NOT-COPY"}
    value.update(overrides)
    return value


def setup_adapter(tmp_path, monkeypatch, *, auth=None, model="observed-model", output=b"The tests passed.", runner_hook=None, **kwargs):
    import sonari.codex_summarizer as module
    from sonari.subprocess_runner import ProcessResult
    source = tmp_path / "source-codex"
    source.mkdir()
    source_auth = json.dumps(auth_document() if auth is None else auth).encode()
    (source / "auth.json").write_bytes(source_auth)
    binary = tmp_path / "codex"
    binary.write_bytes(b"fake verified executable")
    monkeypatch.setattr(module, "SUPPORTED_BINARY_HASHES", {hashlib.sha256(binary.read_bytes()).hexdigest()})
    records = []
    def runner(argv, **options):
        root = Path(options["cwd"]).parent
        records.append((list(argv), dict(options), root))
        assert Path(options["env"]["HOME"]).is_dir()
        assert Path(options["env"]["CODEX_HOME"]).is_dir()
        if runner_hook:
            result = runner_hook(argv, options, root)
            if result is not None:
                return result
        if argv[1:]==["debug", "models", "--bundled"]:
            catalog = {"models": [{"slug": "observed-model", "apply_patch_tool_type": "freeform",
                "experimental_supported_tools": ["shell"], "tool_mode": "code",
                "multi_agent_version": "v2", "supports_search_tool": True,
                "include_skills_usage_instructions": True, "include_plugin_usage_instructions": True,
                "include_apps_usage_instructions": True}, {"slug": "other-model"}]}
            return ProcessResult(True, json.dumps(catalog).encode(), returncode=0)
        final = Path(argv[argv.index("--output-last-message")+1])
        final.write_bytes(output)
        return ProcessResult(True, returncode=0)
    adapter = module.CodexCliSummarizer(model=model, codex_home=str(source),
        executable=str(binary), runner=runner, **kwargs)
    return adapter, records, source, source_auth


def test_access_only_snapshot_and_isolated_catalog_argv_env_are_deleted(tmp_path, monkeypatch):
    observed = {}
    def inspect(argv, options, root):
        if "exec" not in argv:
            return
        home = Path(options["env"]["CODEX_HOME"])
        observed["auth"] = json.loads((home/"auth.json").read_text())
        observed["catalog"] = json.loads((root/"catalog.json").read_text())
        observed["instructions"] = (root/"instructions.txt").read_text()
        assert (home/"auth.json").stat().st_mode & 0o777 == 0o600
        assert home.stat().st_mode & 0o777 == 0o700
        assert list(Path(options["cwd"]).iterdir()) == []
        observed["args"] = argv
        observed["options"] = options
    adapter, records, source, before = setup_adapter(tmp_path, monkeypatch, runner_hook=inspect,
        env={"OPENAI_API_KEY":"secret", "CODEX_API_KEY":"secret", "HTTP_PROXY":"secret", "PATH":"/evil", "PYTHONPATH":"/evil", "SONARI_CAPTURE":"evil"})
    result = adapter.summarize("Entire pinned slice.\n", timeout_s=5)
    assert result.is_ok and result.text == "The tests passed."
    auth = observed["auth"]
    original = json.loads(before)
    assert auth == {"auth_mode":"chatgpt", "OPENAI_API_KEY":None,
        "last_refresh":original["last_refresh"], "tokens":dict(original["tokens"], refresh_token="")}
    assert (source/"auth.json").read_bytes() == before
    assert sorted(p.name for p in source.iterdir()) == ["auth.json"]
    assert all(not root.exists() for _, _, root in records)
    model = observed["catalog"]["models"]
    assert len(model)==1 and model[0]["slug"]=="observed-model"
    assert {key:model[0][key] for key in ("apply_patch_tool_type","experimental_supported_tools","tool_mode","multi_agent_version","supports_search_tool","include_skills_usage_instructions","include_plugin_usage_instructions","include_apps_usage_instructions")} == {
        "apply_patch_tool_type":None,"experimental_supported_tools":[],"tool_mode":None,
        "multi_agent_version":None,"supports_search_tool":False,"include_skills_usage_instructions":False,
        "include_plugin_usage_instructions":False,"include_apps_usage_instructions":False}
    from sonari.summarizer import NARRATOR_PROMPT
    assert observed["instructions"] == NARRATOR_PROMPT
    argv, options = observed["args"], observed["options"]
    assert options["input_bytes"] == b"Entire pinned slice.\n"
    assert set(options["env"]) == {"HOME", "CODEX_HOME", "PATH", "TERM"}
    assert options["env"]["PATH"] == os.defpath and options["env"]["TERM"]=="dumb"
    assert argv[argv.index("-m")+1] == "observed-model" and argv[-1]=="-"
    for flag in ["--ignore-user-config","--ignore-rules","--ephemeral","--skip-git-repo-check","--json"]:
        assert flag in argv
    settings = [argv[i+1] for i,x in enumerate(argv) if x=="-c"]
    for setting in ['approval_policy="never"','forced_login_method="chatgpt"','model_provider="openai"',
        'cli_auth_credentials_store="file"','model_reasoning_effort="low"','project_doc_max_bytes=0',
        'check_for_update_on_startup=false','web_search="disabled"','include_environment_context=false',
        'include_apps_instructions=false','include_permissions_instructions=false',
        'include_collaboration_mode_instructions=false','tools.experimental_request_user_input.enabled=false',
        'features.skip_host_skill_discovery=true','features.shell_tool=false','features.code_mode=false',
        'features.hooks=false','features.plugins=false','features.apps=false','features.multi_agent=false']:
        assert setting in settings
    skills = next(x for x in settings if x.startswith('skills.config='))
    for name in ["imagegen","openai-docs","plugin-creator","skill-creator","skill-installer"]:
        assert str(Path(options["env"]["CODEX_HOME"])/"skills"/".system"/name/"SKILL.md") in skills
    assert skills.count("enabled=false")==5
    assert records[0][1]["deadline"] == records[1][1]["deadline"]
    assert records[0][1]["max_output_bytes"] == 4*1024*1024


@pytest.mark.parametrize("bad", ["api", "missing", "near_expiry", "expired", "stale", "future_refresh", "naive", "malformed", "wrong_token_type"])
def test_invalid_source_auth_fails_before_any_subprocess(tmp_path, monkeypatch, bad):
    auth=auth_document()
    if bad=="api": auth["auth_mode"]="apikey"
    elif bad=="missing": auth.pop("tokens")
    elif bad in ("near_expiry","expired"):
        exp=time.time()+(60 if bad=="near_expiry" else -1)
        claims=base64.urlsafe_b64encode(json.dumps({"exp":exp}).encode()).decode().rstrip("=")
        auth["tokens"]["access_token"]="fake."+claims+".sig"
    elif bad=="stale": auth["last_refresh"]=(datetime.now(timezone.utc)-timedelta(days=8)).isoformat()
    elif bad=="future_refresh": auth["last_refresh"]=(datetime.now(timezone.utc)+timedelta(minutes=2)).isoformat()
    elif bad=="naive": auth["last_refresh"]="2026-09-08T00:00:00"
    elif bad=="malformed": auth["tokens"]["access_token"]="invalid-jwt"
    elif bad=="wrong_token_type": auth["tokens"]["account_id"]=22
    adapter, records, source, before=setup_adapter(tmp_path, monkeypatch, auth=auth)
    result=adapter.summarize("whole slice")
    assert not result.is_ok and records==[]
    assert (source/"auth.json").read_bytes()==before


@pytest.mark.parametrize("case", ["binary", "model", "no_home", "no_model", "oversized", "cancel"])
def test_preflight_refuses_unproven_or_missing_attachment_without_model_call(tmp_path, monkeypatch, case):
    import sonari.codex_summarizer as module
    adapter, records, _, _=setup_adapter(tmp_path, monkeypatch,
        model="unknown" if case=="model" else "observed-model")
    if case=="binary": monkeypatch.setattr(module,"SUPPORTED_BINARY_HASHES",set())
    if case=="no_home": adapter._codex_home=None
    if case=="no_model": adapter._model=None
    cancel=threading.Event()
    if case=="cancel": cancel.set()
    result=adapter.summarize("é"*70000 if case=="oversized" else "slice",cancel=cancel)
    assert not result.is_ok
    assert not any("exec" in args for args, _, _ in records)
    assert all(not root.exists() for _, _, root in records)


@pytest.mark.parametrize("output", [b"", b"   ", b"x"*16385, b"\xff"])
def test_bad_final_text_is_a_whole_slice_failure(tmp_path, monkeypatch, output):
    adapter, records, _, _=setup_adapter(tmp_path, monkeypatch,output=output)
    assert not adapter.summarize("whole slice").is_ok
    assert all(not root.exists() for _, _, root in records)


def test_cancelled_or_failed_model_cannot_publish_answer(tmp_path, monkeypatch):
    from sonari.subprocess_runner import ProcessResult
    cancel=threading.Event()
    def fail(argv, options, root):
        if "exec" in argv:
            Path(argv[argv.index("--output-last-message")+1]).write_text("Do not speak")
            cancel.set()
            return ProcessResult(True, returncode=0)
    adapter, _, _, _=setup_adapter(tmp_path,monkeypatch,runner_hook=fail)
    assert not adapter.summarize("slice",cancel=cancel).is_ok


def test_constructor_does_no_preflight_io(monkeypatch):
    from sonari.codex_summarizer import CodexCliSummarizer
    def forbidden(*args, **kwargs): raise AssertionError("blocking constructor")
    monkeypatch.setattr(Path,"resolve",forbidden)
    monkeypatch.setattr(Path,"open",forbidden)
    CodexCliSummarizer(model="observed-model",codex_home="/not-read",runner=forbidden)


def test_preflight_time_cannot_consume_access_expiry_margin(tmp_path, monkeypatch):
    import sonari.codex_summarizer as module
    from datetime import datetime as real_datetime
    auth=auth_document()
    clock=[real_datetime.now(timezone.utc)]
    claims=base64.urlsafe_b64encode(json.dumps({"exp":clock[0].timestamp()+361}).encode()).decode().rstrip("=")
    auth["tokens"]["access_token"]="fake."+claims+".signature"
    class Clock(real_datetime):
        @classmethod
        def now(cls, tz=None): return clock[0]
    monkeypatch.setattr(module,"datetime",Clock)
    def preflight(argv, options, root):
        if "debug" in argv: clock[0]+=timedelta(seconds=2)
    adapter, records, _, _=setup_adapter(tmp_path,monkeypatch,auth=auth,runner_hook=preflight)
    assert not adapter.summarize("slice").is_ok
    assert len(records)==1


@pytest.mark.parametrize("length,ok", [(65536, True), (65537, False), (65600, False)])
def test_auth_file_byte_budget_includes_trailing_whitespace(tmp_path, monkeypatch, length, ok):
    """Oversized valid JSON must not sneak through a truncated prefix read."""
    adapter, records, source, before = setup_adapter(tmp_path, monkeypatch)
    (source/"auth.json").write_bytes(before + b" "*(length-len(before)))
    result = adapter.summarize("slice")
    assert result.is_ok is ok
    if not ok:
        assert records == []
    assert (source/"auth.json").stat().st_size == length


@pytest.mark.parametrize("age,ok", [(-60, True), (-60.5, False), (604800, True), (604801, False)])
def test_refresh_age_boundaries_use_fixed_utc_clock(tmp_path, monkeypatch, age, ok):
    import sonari.codex_summarizer as module
    now = datetime(2026, 9, 8, 12, tzinfo=timezone.utc)
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None): return now
    monkeypatch.setattr(module, "datetime", Clock)
    auth = auth_document(last_refresh=(now-timedelta(seconds=age)).isoformat())
    claims = base64.urlsafe_b64encode(b'{"exp":1788883200}').decode().rstrip("=")
    auth["tokens"]["access_token"] = "fake."+claims+".sig"
    adapter, _, _, _ = setup_adapter(tmp_path, monkeypatch, auth=auth)
    assert adapter.summarize("slice").is_ok is ok


@pytest.mark.parametrize("claim,ok", [('{"exp":1788869160}', False),
    ('{"exp":1788869161} ', True), ('{"exp":NaN}', False), ('{"exp":Infinity}', False)])
def test_access_expiry_margin_and_nonfinite_claims(tmp_path, monkeypatch, claim, ok):
    import sonari.codex_summarizer as module
    now = datetime.fromtimestamp(1788868800, timezone.utc)
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None): return now
    monkeypatch.setattr(module, "datetime", Clock)
    auth = auth_document(last_refresh=now.isoformat().replace("+00:00", "Z"))
    auth["tokens"]["access_token"] = "fake."+base64.urlsafe_b64encode(claim.encode()).decode().rstrip("=")+".sig"
    adapter, _, _, _ = setup_adapter(tmp_path, monkeypatch, auth=auth)
    assert adapter.summarize("slice").is_ok is ok


def test_verified_binary_cache_avoids_rehash_until_file_changes(tmp_path, monkeypatch):
    import sonari.codex_summarizer as module
    adapter, _, _, _ = setup_adapter(tmp_path, monkeypatch)
    binary = Path(adapter._executable)
    opened = []
    real_open = Path.open
    def observe(path, *args, **kwargs):
        if path == binary:
            opened.append(path)
        return real_open(path, *args, **kwargs)
    monkeypatch.setattr(Path, "open", observe)
    assert adapter.summarize("one").is_ok
    assert adapter.summarize("two").is_ok
    assert len(opened) == 1
    binary.write_bytes(b"unverified replacement")
    assert not adapter.summarize("three").is_ok
    assert len(opened) == 3  # initial hash, replacement write, replacement hash


def test_argv_values_form_usable_toml_and_point_to_private_files(tmp_path, monkeypatch):
    import tomllib
    def inspect(argv, options, root):
        if "exec" not in argv:
            assert options["input_bytes"] == b""
            return
        assert argv[argv.index("-s")+1] == "read-only"
        assert argv[argv.index("-C")+1] == options["cwd"]
        settings = tomllib.loads("\n".join(argv[i+1] for i, arg in enumerate(argv) if arg == "-c"))
        assert Path(settings["model_instructions_file"]).read_text().startswith("You narrate")
        assert json.loads(Path(settings["model_catalog_json"]).read_text())["models"][0]["slug"] == "observed-model"
        assert all(set(item) == {"path", "enabled"} for item in settings["skills"]["config"])
        assert all(item["enabled"] is False for item in settings["skills"]["config"])
        final = Path(argv[argv.index("--output-last-message")+1])
        assert final.read_bytes() == b""
        assert final.stat().st_mode & 0o777 == 0o600
    adapter, _, _, _ = setup_adapter(tmp_path, monkeypatch, runner_hook=inspect)
    assert adapter.summarize("slice").is_ok


@pytest.mark.parametrize("platform,inherit,want", [("nt", False, True), ("nt", True, True), ("posix", False, False)])
def test_environment_forwards_systemroot_only_on_windows(tmp_path, monkeypatch, platform, inherit, want):
    from types import SimpleNamespace
    import sonari.codex_summarizer as module
    values = {"SYSTEMROOT": "C:\\Windows", "SECRET": "do-not-forward"}
    adapter = module.CodexCliSummarizer(model="x", codex_home="x", env=None if inherit else values)
    monkeypatch.setattr(module, "os", SimpleNamespace(name=platform, defpath=os.defpath, environ=values))
    if inherit:
        # Construct after replacing only this module's os seam (never global os.name).
        adapter = module.CodexCliSummarizer(model="x", codex_home="x")
    env = adapter._child_env(tmp_path)
    assert env.get("SYSTEMROOT") == ("C:\\Windows" if want else None)
    assert set(env) == {"HOME", "CODEX_HOME", "PATH", "TERM"} | ({"SYSTEMROOT"} if want else set())


def test_injected_limits_and_cancellation_reach_both_processes(tmp_path, monkeypatch):
    cancel = threading.Event()
    def inspect(argv, options, root):
        assert options["cancel"] is cancel
        if "exec" in argv:
            assert options["max_input_bytes"] == 6
            assert options["max_output_bytes"] == 25
    adapter, _, _, _ = setup_adapter(tmp_path, monkeypatch, runner_hook=inspect,
        max_input_bytes=6, max_output_bytes=25, max_final_bytes=4, output=b"done")
    result = adapter.summarize("ééé", cancel=cancel)
    assert result.is_ok and result.text == "done"


def test_missing_explicit_executable_uses_codex_resolver(tmp_path, monkeypatch):
    import sonari.codex_summarizer as module
    adapter, _, _, _ = setup_adapter(tmp_path, monkeypatch)
    binary = adapter._executable
    adapter._executable = None
    monkeypatch.setattr(module, "_default_which", lambda name: binary if name == "codex" else None)
    assert adapter.summarize("slice").is_ok


@pytest.mark.parametrize("stage,completed,returncode", [("debug", False, 0), ("debug", True, 1), ("exec", False, 0), ("exec", True, 1)])
def test_process_failure_never_uses_plausible_partial_answer(tmp_path, monkeypatch, stage, completed, returncode):
    from sonari.subprocess_runner import ProcessResult
    def fail(argv, options, root):
        if stage in argv:
            if stage == "exec":
                (root/"final.txt").write_text("Plausible but incomplete")
            return ProcessResult(completed, b'{"models":[{"slug":"observed-model"}]}', returncode=returncode)
    adapter, records, _, _ = setup_adapter(tmp_path, monkeypatch, runner_hook=fail)
    result = adapter.summarize("whole slice")
    assert not result.is_ok and result.text == ""
    assert all(not root.exists() for _, _, root in records)
    if stage == "debug":
        assert len(records) == 1


def test_successful_process_without_final_write_cannot_speak(tmp_path, monkeypatch):
    from sonari.subprocess_runner import ProcessResult
    def no_write(argv, options, root):
        if "exec" in argv:
            return ProcessResult(True, returncode=0)
    adapter, _, _, _ = setup_adapter(tmp_path, monkeypatch, runner_hook=no_write)
    assert not adapter.summarize("slice").is_ok


def test_deadline_equality_prevents_any_preflight_io(tmp_path, monkeypatch):
    from types import SimpleNamespace
    import sonari.codex_summarizer as module
    adapter, records, _, _ = setup_adapter(tmp_path, monkeypatch)
    monkeypatch.setattr(module, "time", SimpleNamespace(monotonic=lambda: 10.0))
    def forbidden(source): raise AssertionError("auth read after deadline")
    monkeypatch.setattr(module, "_auth_snapshot", forbidden)
    assert not adapter.summarize("slice", timeout_s=0).is_ok
    assert records == []


def test_preflight_consumes_the_default_overall_deadline(tmp_path, monkeypatch):
    from types import SimpleNamespace
    import sonari.codex_summarizer as module
    now = [0.0]
    monkeypatch.setattr(module, "time", SimpleNamespace(monotonic=lambda: now[0]))
    def consume(argv, options, root):
        if "debug" in argv:
            now[0] = 30.5
    adapter, records, _, _ = setup_adapter(tmp_path, monkeypatch, runner_hook=consume)
    assert not adapter.summarize("slice").is_ok
    assert len(records) == 1


def test_nonstring_model_is_rejected_before_any_process(tmp_path, monkeypatch):
    adapter, records, _, _ = setup_adapter(tmp_path, monkeypatch, model=123)
    assert not adapter.summarize("slice").is_ok
    assert records == []


def test_malformed_refresh_timezone_is_rejected_before_preflight(tmp_path, monkeypatch):
    stamp = datetime.now(timezone.utc).isoformat().replace("+00:00", "XXZXX")
    adapter, records, source, before = setup_adapter(
        tmp_path, monkeypatch, auth=auth_document(last_refresh=stamp))
    result = adapter.summarize("Whole pinned slice.")
    assert not result.is_ok and result.text == ""
    assert records == []
    assert (source/"auth.json").read_bytes() == before
