import json
import os


def test_hooks_json_registers_permission_request():
    """Verify hooks.json registers the PermissionRequest event with sonari-hook."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    cfg = json.load(open(os.path.join(root, "hooks", "hooks.json")))
    entries = cfg["hooks"]["PermissionRequest"]
    cmds = [h["command"] for e in entries for h in e["hooks"]]
    assert any("sonari-hook PermissionRequest" in c for c in cmds)


def test_codex_manifest_overrides_default_and_registers_once():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    manifest = json.loads((root / '.codex-plugin/plugin.json').read_text())
    assert manifest['hooks'] == './hooks/codex.json'
    hooks = json.loads((root / 'hooks/codex.json').read_text())['hooks']
    assert set(hooks) == {'SessionStart', 'UserPromptSubmit', 'PreToolUse', 'PostToolUse',
                          'PermissionRequest', 'Stop', 'Interrupt', 'SessionEnd'}
    for event, entries in hooks.items():
        assert len(entries) == 1 and len(entries[0]['hooks']) == 1
        hook = entries[0]['hooks'][0]
        assert hook['command'] == '"${CLAUDE_PLUGIN_ROOT}/bin/sonari-hook" --agent codex ' + event
        assert not hook.get('async', False)
        # Native Codex caps terminal teardown hooks at three seconds.
        assert hook['timeout'] == {'PermissionRequest': 135, 'Interrupt': 3,
                                   'SessionEnd': 3}.get(event, 10)
    assert {p.stem for p in (root / 'commands').glob('*.md')} >= {'install', 'doctor', 'status', 'uninstall'}


def test_notification_registers_only_permission_prompt():
    """idle_prompt is answered with silence by hooks_entry; registering it only spawns Python for nothing."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    cfg = json.load(open(os.path.join(root, "hooks", "hooks.json")))
    entries = cfg["hooks"]["Notification"]
    assert [e["matcher"] for e in entries] == ["permission_prompt"]
    cmds = [h["command"] for e in entries for h in e["hooks"]]
    assert len(cmds) == 1 and cmds[0].endswith("sonari-hook Notification")


def test_pretooluse_registers_only_the_catch_all():
    """Matchers are Claude Code's filter, not Sonari's: hooks_entry branches on
    tool_name itself, so the '' catch-all already produces the question/plan
    messages. A per-tool block beside it spawned a second hook per question or
    plan (trim wave 2)."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    cfg = json.load(open(os.path.join(root, "hooks", "hooks.json")))
    entries = cfg["hooks"]["PreToolUse"]
    assert [e["matcher"] for e in entries] == [""]
    cmds = [h["command"] for e in entries for h in e["hooks"]]
    assert len(cmds) == 1 and cmds[0].endswith("sonari-hook PreToolUse")
