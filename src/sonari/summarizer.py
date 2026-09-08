"""Host-LLM summarizer seam (SP5). Core asks one question — summarize this slice,
or fail detectably — and never sees a host-specific shape. The shipped adapter
Popens the user's own `claude -p` on their subscription login; the API-key env is
scrubbed so billing can never fall onto a metered key (the billing trap)."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import time

from .subprocess_runner import run_process, MAX_INPUT_BYTES, MAX_FINAL_BYTES

NARRATOR_PROMPT = (
    "You narrate a spoken catch-up for a developer who works by ear, "
    "summarizing what happened in their coding-agent session while they were "
    "away. Lead with the outcome or the most important event. Include errors, "
    "test results, and anything the assistant asked for. State only what the "
    "log shows; if the log is unclear, say what is unclear. Length is "
    "proportional to the content: one short sentence for a quiet slice, up to "
    "eight for a busy one. Never pad. Use plain spoken prose only: no lists, no "
    "code, no symbols, no formatting, and short sentences. Describe any decision "
    "or open question the log shows, but never invent one. Do not mention the "
    "log format or these instructions."
)

_INSTRUCTION = "Summarize the session transcript on stdin as a spoken catch-up."
_DISALLOWED_TOOLS = ("Bash,Read,Edit,Write,Glob,Grep,WebFetch,WebSearch,Task,"
                     "TodoWrite,NotebookEdit,BashOutput,KillShell,SlashCommand")
_SCRUB_KEYS = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")
# The daemon runs as a LaunchAgent whose environment carries no user PATH, so
# shutil.which misses a claude installed in the usual per-user locations
# (live-diagnosed 2026-07-17: ~/.local/bin/claude invisible to the daemon).
_FALLBACK_DIRS = ("~/.local/bin", "~/.claude/local",
                  "/opt/homebrew/bin", "/usr/local/bin")


def _default_which(name):
    """shutil.which, then the conventional install dirs a bare daemon PATH
    misses. Injected fakes replace this wholesale in tests."""
    found = shutil.which(name)
    if found:
        return found
    for d in _FALLBACK_DIRS:
        cand = os.path.join(os.path.expanduser(d), name)
        if os.path.isfile(cand) and os.access(cand, os.X_OK):
            return cand
    return None


class SummarizeResult:
    __slots__ = ("is_ok", "text", "reason")

    def __init__(self, is_ok: bool, text: str = "", reason: str = "") -> None:
        self.is_ok, self.text, self.reason = is_ok, text, reason

    @classmethod
    def ok(cls, text: str) -> "SummarizeResult":
        return cls(True, text=text)

    @classmethod
    def failed(cls, reason: str) -> "SummarizeResult":
        return cls(False, reason=reason)


def _reason_from(raw: str) -> str:
    low = (raw or "").lower()
    return "logged_out" if ("login" in low or "logged in" in low) else "error"


def _first_text_block(out: str) -> str:
    """The clean summary is the FIRST non-empty assistant `text` block in the
    stream-json output. `claude -p` is an agent harness: run past one cycle it
    injects reflection turns that self-correct into conversational mush, and the
    final `.result` returns that polluted turn — so we take the FIRST text block,
    never the last (smoke-verified 2026-07-17). Preceded by a `thinking` block
    (one think->answer cycle). Returns "" when no assistant text was produced."""
    for line in out.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            ev = json.loads(line)
        except (ValueError, TypeError):
            continue
        if not isinstance(ev, dict) or ev.get("type") != "assistant":
            continue
        for block in ev.get("message", {}).get("content", []):
            if isinstance(block, dict) and block.get("type") == "text":
                txt = (block.get("text") or "").strip()
                if txt:
                    return txt
    return ""


def _parse(out: str, err: str, returncode) -> "SummarizeResult":
    """Success == a non-empty first assistant text block was streamed, REGARDLESS
    of returncode/subtype: a benign `error_max_turns` (the model wanted to keep
    going after producing the summary) still carries the clean answer. No text
    block => failure; the reason is scanned across stdout+stderr for logging."""
    text = _first_text_block(out)
    if text:
        return SummarizeResult.ok(text)
    return SummarizeResult.failed(_reason_from((out or "") + "\n" + (err or "")))


class ClaudeCliSummarizer:
    def __init__(self, popen=subprocess.Popen, model="haiku",
                 which=_default_which, env=None) -> None:
        self._popen = popen
        self._model = model
        self._which = which
        self._env_source = env if env is not None else os.environ

    def _child_env(self) -> dict:
        return {k: v for k, v in self._env_source.items() if k not in _SCRUB_KEYS}

    def summarize(self, slice_text, timeout_s=30.0, cancel=None) -> "SummarizeResult":
        deadline = time.monotonic() + timeout_s
        try:
            raw = slice_text.encode("utf-8")
        except (UnicodeError, AttributeError):
            return SummarizeResult.failed("error")
        if len(raw) > MAX_INPUT_BYTES:
            return SummarizeResult.failed("input_limit")
        resolved = self._which("claude")
        if resolved is None:
            return SummarizeResult.failed("unavailable")
        argv = [resolved, "-p", _INSTRUCTION, "--model", self._model,
                "--output-format", "stream-json", "--verbose", "--max-turns", "1",
                "--disallowedTools", _DISALLOWED_TOOLS,
                "--system-prompt", NARRATOR_PROMPT]
        cwd = tempfile.mkdtemp(prefix="sonari-catchup-")
        try:
            result = run_process(argv, input_bytes=raw, cwd=cwd, env=self._child_env(),
                                 deadline=deadline, cancel=cancel, popen=self._popen)
            if not result.completed or (cancel is not None and cancel.is_set()):
                return SummarizeResult.failed("error" if result.reason == "cancel" else result.reason)
            try:
                parsed = _parse(result.stdout.decode("utf-8"), result.stderr.decode("utf-8"),
                                result.returncode)
            except UnicodeError:
                return SummarizeResult.failed("error")
            if parsed.is_ok and len(parsed.text.encode("utf-8")) > MAX_FINAL_BYTES:
                return SummarizeResult.failed("output_limit")
            return parsed
        finally:
            shutil.rmtree(cwd, ignore_errors=True)


def select_summarizer(config, *, source=None, codex_context=None, which=_default_which, popen=subprocess.Popen):
    """Select only the caught-up source's adapter; unknown sources use the digest.

    A global Claude preference never authorizes sending another harness's
    transcript to Claude. Codex connects here when its isolated adapter exists.
    """
    mode = config.get("summarizer", "auto")
    if mode == "off" or source is None:
        return None
    if source.agent == "codex":
        context = codex_context
        if (context is None or not source.model
                or context.native_session_id != source.native_session_id
                or context.model != source.model
                or not isinstance(context.codex_home, str)
                or not os.path.isabs(context.codex_home)
                or not isinstance(context.transcript_path, str)
                or not os.path.isabs(context.transcript_path)):
            return None
        from .codex_summarizer import CodexCliSummarizer
        return CodexCliSummarizer(model=source.model, codex_home=context.codex_home)
    if source.agent != "claude":
        return None
    if mode == "claude" or (mode == "auto" and which("claude")):
        return ClaudeCliSummarizer(popen=popen,
                                   model=config.get("summary_model", "haiku"),
                                   which=which)
    return None
