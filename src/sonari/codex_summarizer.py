"""Subscription narrator for the explicitly attached Codex source.

Compatibility is deliberately fail-closed. The 0.153.4 build below was verified
with a credential-free request capture: a sanitized bundled model catalog PLUS
all feature/skill overrides are required for zero tools and zero ambient context.
New builds require repeating that fixture before adding their SHA256 here.
"""
from __future__ import annotations

import base64
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import tempfile
import threading
import time

from .subprocess_runner import (MAX_INPUT_BYTES, MAX_OUTPUT_BYTES, MAX_FINAL_BYTES,
                                run_process)
from .summarizer import NARRATOR_PROMPT, SummarizeResult, _default_which

SUPPORTED_BINARY_HASHES = {
    "b973d440acac501fd2594a43e7ca9ce41e0a65b9dfb28d0d7a7837c99e1261e3",
}
MAX_CATALOG_BYTES = 4 * 1024 * 1024
MAX_AUTH_BYTES = 64 * 1024
_HASH_CACHE = {}
_HASH_LOCK = threading.Lock()
# Every nonremoved feature in the verified build. Do not query a newer executable
# for flags and assume that suppressing them produces the same request shape.
_DISABLED_FEATURES = """
apply_patch_preserve_line_endings apply_patch_streaming_events apps artifact
 auth_elicitation background_paginated_rollout_migration bedrock_setup_wizard
 browser_use browser_use_external browser_use_full_cdp_access chronicle code_mode
 code_mode_host code_mode_interrupt code_mode_only code_mode_prewarm
 compaction_image_budget computer_use concurrent_reasoning_summaries content_item_kinds
 context_management current_time_reminder cwd_relative_turn_diffs
 default_mode_request_user_input deferred_executor deferred_tool_world_state
 enable_mcp_apps enable_request_compression exec_permission_approvals
 executed_tool_call_metadata executor_capability_discovery external_agent_memory_import
 fast_mode goals guardian_approval guardian_enhanced_node_repl_transcripts guardian_ext
 guardian_node_repl_transcript_images guardian_reuse_parent_compaction guardianv2 hooks
 image_generation image_resize_notice in_app_browser in_app_chat in_app_dictation
 in_app_local_automation in_app_updates local_thread_store_compression mcp_2026_07_28
 mcp_oauth_refresh_coordination memories mentions_v2 multi_agent multi_agent_v2
 network_proxy non_prefixed_mcp_tool_names omit_app_server_notification_media personality
 plugin_sharing plugins powershell_shell_version prevent_idle_sleep psp
 realtime_conversation recommended_plugins remote_compaction_v2 remote_plugin
 request_permissions_tool respect_system_proxy retain_client_developer_messages
 rollout_budget runtime_metrics secret_auth_storage shell_snapshot shell_snapshot_v2
 shell_tool shell_zsh_fork skill_mcp_dependency_install skill_search sleep_tool
 standalone_web_search step_model_switching terminal_visualization_instructions
 token_budget tool_call_mcp_elicitation tool_suggest transcript_v2
 unbounded_connection_retries unified_exec unified_image_budget use_agent_identity
 use_legacy_landlock view_image web_search_cached web_search_request
 workspace_dependencies write_stdin_approval
""".split()
_BUNDLED_SKILLS = ("imagegen", "openai-docs", "plugin-creator", "skill-creator", "skill-installer")
_MODEL_OVERRIDES = dict(apply_patch_tool_type=None, experimental_supported_tools=[],
    tool_mode=None, multi_agent_version=None, supports_search_tool=False,
    include_skills_usage_instructions=False, include_plugin_usage_instructions=False,
    include_apps_usage_instructions=False)


def _check_budget(deadline, cancel):
    if cancel is not None and cancel.is_set():
        raise ValueError("cancel")
    if time.monotonic() >= deadline:
        raise ValueError("timeout")


def _verified_executable(candidate, deadline, cancel):
    path = Path(candidate).resolve(strict=True)
    info = path.stat()
    identity = (str(path), info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns)
    with _HASH_LOCK:
        digest = _HASH_CACHE.get(identity)
    if digest is None:
        hasher = hashlib.sha256()
        with path.open("rb") as stream:
            while True:
                _check_budget(deadline, cancel)
                chunk = stream.read(1024*1024)
                if not chunk:
                    break
                hasher.update(chunk)
        after = path.stat()
        if (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns) != identity[1:]:
            raise ValueError("changed binary")
        digest = hasher.hexdigest()
        with _HASH_LOCK:
            # Only cache this executable's latest file identity; keep memory bounded.
            _HASH_CACHE.clear()
            _HASH_CACHE[identity] = digest
    if digest not in SUPPORTED_BINARY_HASHES:
        raise ValueError("unsupported binary")
    return str(path)


def _auth_snapshot(source):
    with (Path(source)/"auth.json").open("rb") as stream:
        raw = stream.read(MAX_AUTH_BYTES+1)
    if len(raw) > MAX_AUTH_BYTES:
        raise ValueError("auth size")
    return _access_only_auth(json.loads(raw))


def _access_only_auth(auth):
    if not isinstance(auth, dict) or auth.get("auth_mode") != "chatgpt":
        raise ValueError("auth mode")
    tokens = auth.get("tokens")
    if not isinstance(tokens, dict):
        raise ValueError("tokens")
    for key in ("id_token", "access_token", "account_id"):
        if not isinstance(tokens.get(key), str) or not tokens[key].strip():
            raise ValueError("token shape")
    now = datetime.now(timezone.utc)
    refreshed = auth.get("last_refresh")
    if not isinstance(refreshed, str):
        raise ValueError("refresh timestamp")
    stamp = datetime.fromisoformat(refreshed.replace("Z", "+00:00"))
    if stamp.tzinfo is None or not -60 <= (now-stamp).total_seconds() <= 7*86400:
        raise ValueError("refresh age")
    # JWT claims schedule expiry only; this is not a signature/trust assertion.
    parts = tokens["access_token"].split(".")
    if len(parts) != 3:
        raise ValueError("access token")
    claims = json.loads(base64.urlsafe_b64decode(parts[1]+"="*(-len(parts[1]) % 4)))
    expiry = claims.get("exp") if isinstance(claims, dict) else None
    if (type(expiry) not in (int, float) or not math.isfinite(expiry)
            or expiry-now.timestamp() <= 360):
        raise ValueError("access expiry")
    return {"auth_mode": "chatgpt", "OPENAI_API_KEY": None,
            "last_refresh": refreshed,
            "tokens": {key: tokens[key] for key in ("id_token", "access_token", "account_id")}
            | {"refresh_token": ""}}


def _private_text(path, text):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        stream.write(text)


def _toml(value):
    if isinstance(value, dict):
        return "{"+",".join(key+"="+_toml(item) for key, item in value.items())+"}"
    if isinstance(value, list):
        return "["+",".join(_toml(item) for item in value)+"]"
    return json.dumps(value)


def _build_argv(executable, model, root):
    root = Path(root)
    argv = [executable, "exec", "--ignore-user-config", "--ignore-rules",
            "--ephemeral", "--skip-git-repo-check", "-s", "read-only",
            "-C", str(root/"work"), "-m", model, "--json",
            "--output-last-message", str(root/"final.txt")]
    settings = {"features."+name: False for name in _DISABLED_FEATURES}
    settings.update({
        "features.skip_host_skill_discovery": True,
        "approval_policy": "never", "forced_login_method": "chatgpt",
        "project_doc_max_bytes": 0, "check_for_update_on_startup": False,
        "web_search": "disabled", "model_reasoning_effort": "low",
        "model_provider": "openai", "model_instructions_file": str(root/"instructions.txt"),
        "include_environment_context": False, "include_apps_instructions": False,
        "include_permissions_instructions": False, "include_collaboration_mode_instructions": False,
        "cli_auth_credentials_store": "file", "tools.experimental_request_user_input.enabled": False,
        "skills.config": [{"path": str(root/"codex-home"/"skills"/".system"/name/"SKILL.md"),
                           "enabled": False} for name in _BUNDLED_SKILLS],
        "model_catalog_json": str(root/"catalog.json"),
    })
    for key, value in settings.items():
        argv += ["-c", key+"="+_toml(value)]
    return argv+["-"]


class CodexCliSummarizer:
    def __init__(self, *, model, codex_home, executable=None, runner=run_process,
                 env=None, max_input_bytes=MAX_INPUT_BYTES,
                 max_output_bytes=MAX_OUTPUT_BYTES, max_final_bytes=MAX_FINAL_BYTES):
        # Constructed in the coordinator transaction: no filesystem, hash or CLI I/O.
        self._model, self._codex_home = model, codex_home
        self._executable, self._runner = executable, runner
        self._env = os.environ if env is None else env
        self._max_input_bytes = max_input_bytes
        self._max_output_bytes = max_output_bytes
        self._max_final_bytes = max_final_bytes

    def _child_env(self, root):
        env = {"HOME": str(root/"os-home"), "CODEX_HOME": str(root/"codex-home"),
               "PATH": os.defpath, "TERM": "dumb"}
        if os.name == "nt" and self._env.get("SYSTEMROOT"):
            env["SYSTEMROOT"] = self._env["SYSTEMROOT"]
        return env

    def summarize(self, slice_text, timeout_s=30.0, cancel=None):
        deadline = time.monotonic()+timeout_s
        try:
            _check_budget(deadline, cancel)
            raw = slice_text.encode("utf-8")
            if len(raw) > self._max_input_bytes:
                return SummarizeResult.failed("input_limit")
            if not isinstance(self._model, str) or not self._model or not self._codex_home:
                return SummarizeResult.failed("unavailable")
            snapshot = _auth_snapshot(self._codex_home)
            candidate = self._executable or _default_which("codex")
            if not candidate:
                return SummarizeResult.failed("unavailable")
            executable = _verified_executable(candidate, deadline, cancel)
            with tempfile.TemporaryDirectory(prefix="sonari-codex-narrator-") as temp:
                root = Path(temp)
                for name in ("os-home", "codex-home", "work"):
                    (root/name).mkdir(mode=0o700)
                env = self._child_env(root)
                common = dict(cwd=str(root/"work"), env=env, deadline=deadline, cancel=cancel)
                catalog_result = self._runner([executable, "debug", "models", "--bundled"],
                    input_bytes=b"", max_output_bytes=MAX_CATALOG_BYTES, **common)
                if not catalog_result.completed or catalog_result.returncode != 0:
                    return SummarizeResult.failed(catalog_result.reason or "unavailable")
                catalog = json.loads(catalog_result.stdout)
                models = catalog.get("models") if isinstance(catalog, dict) else None
                if not isinstance(models, list):
                    raise ValueError("model catalog")
                matches = [m for m in models if isinstance(m, dict) and m.get("slug")==self._model]
                if len(matches) != 1:
                    return SummarizeResult.failed("unavailable")
                model = dict(matches[0], **_MODEL_OVERRIDES)
                _private_text(root/"catalog.json", json.dumps({"models": [model]}))
                _private_text(root/"instructions.txt", NARRATOR_PROMPT)
                _private_text(root/"final.txt", "")
                _private_text(root/"codex-home"/"auth.json", json.dumps(_access_only_auth(snapshot)))
                _check_budget(deadline, cancel)
                result = self._runner(_build_argv(executable, self._model, root),
                    input_bytes=raw, max_input_bytes=self._max_input_bytes,
                    max_output_bytes=self._max_output_bytes, **common)
                _check_budget(deadline, cancel)
                if not result.completed or result.returncode != 0:
                    return SummarizeResult.failed(result.reason or "error")
                with (root/"final.txt").open("rb") as stream:
                    final = stream.read(self._max_final_bytes+1)
                if len(final) > self._max_final_bytes:
                    return SummarizeResult.failed("output_limit")
                text = final.decode("utf-8").strip()
                return SummarizeResult.ok(text) if text else SummarizeResult.failed("error")
        except (OSError, ValueError, TypeError, OverflowError):
            # No exception text: malformed auth may embed credential material.
            return SummarizeResult.failed("error")
