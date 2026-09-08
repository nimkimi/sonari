import importlib
import os
from pathlib import Path
from unittest import mock


def _fresh_paths(monkeypatch, home):
    """Reload sonari.paths so the module-level Path.home() constants pick up the patched HOME."""
    monkeypatch.setenv("HOME", str(home))
    import sonari.paths as paths
    return importlib.reload(paths)


def test_constants_end_with_expected_names(monkeypatch, tmp_path):
    paths = _fresh_paths(monkeypatch, tmp_path)
    assert paths.SONARI_DIR.name == ".sonari"
    assert paths.CONFIG_PATH.name == "config.json"
    assert paths.LOCK_PATH.name == "daemon.lock"
    assert paths.LOG_PATH.name == "speechd.log"


def test_paths_are_nested_under_sonari_dir(monkeypatch, tmp_path):
    paths = _fresh_paths(monkeypatch, tmp_path)
    assert paths.CONFIG_PATH.parent == paths.SONARI_DIR
    assert paths.LOCK_PATH.parent == paths.SONARI_DIR
    assert paths.LOG_PATH.parent == paths.SONARI_DIR


def test_phase2_path_constants_names(monkeypatch, tmp_path):
    paths = _fresh_paths(monkeypatch, tmp_path)
    assert paths.KEYMAP_PATH.name == "keymap.json"
    assert paths.HOTKEYD_RESOLVED_PATH.name == "hotkeyd.resolved.json"
    assert paths.HOTKEYD_BIN_PATH.name == "sonari-hotkeyd"


def test_phase2_paths_nested_under_sonari_dir(monkeypatch, tmp_path):
    paths = _fresh_paths(monkeypatch, tmp_path)
    assert paths.KEYMAP_PATH.parent == paths.SONARI_DIR
    assert paths.HOTKEYD_RESOLVED_PATH.parent == paths.SONARI_DIR
    assert paths.HOTKEYD_BIN_PATH.parent == paths.SONARI_DIR


def test_sonari_dir_is_under_home(monkeypatch, tmp_path):
    paths = _fresh_paths(monkeypatch, tmp_path)
    assert paths.SONARI_DIR == Path(tmp_path) / ".sonari"


def test_ensure_sonari_dir_creates_directory(monkeypatch, tmp_path):
    paths = _fresh_paths(monkeypatch, tmp_path)
    assert not paths.SONARI_DIR.exists()
    paths.ensure_sonari_dir()
    assert paths.SONARI_DIR.is_dir()


def test_ensure_sonari_dir_is_idempotent(monkeypatch, tmp_path):
    paths = _fresh_paths(monkeypatch, tmp_path)
    paths.ensure_sonari_dir()
    paths.ensure_sonari_dir()  # must not raise on an existing dir
    assert paths.SONARI_DIR.is_dir()


# ---------------------------------------------------------------------------
# socket_connectable
# ---------------------------------------------------------------------------

def test_socket_connectable_returns_true_when_connect_succeeds():
    import sonari.paths as paths
    with mock.patch("sonari.platform.transport.connectable", return_value=True) as mocked:
        assert paths.socket_connectable() is True
        mocked.assert_called_once_with(paths.LOCK_PATH)


def test_socket_connectable_returns_false_on_oserror():
    import sonari.paths as paths
    with mock.patch("sonari.platform.transport.connectable", return_value=False) as mocked:
        assert paths.socket_connectable() is False
        mocked.assert_called_once_with(paths.LOCK_PATH)


# ---------------------------------------------------------------------------
# repo_root
# ---------------------------------------------------------------------------

def test_repo_root_returns_string():
    import sonari.paths as paths
    root = paths.repo_root()
    assert isinstance(root, str)


def test_repo_root_is_absolute():
    import sonari.paths as paths
    root = paths.repo_root()
    assert os.path.isabs(root)


def test_repo_root_contains_src_subdir():
    """The canonical repo root must have a src/ subdirectory."""
    import sonari.paths as paths
    root = paths.repo_root()
    assert os.path.isdir(os.path.join(root, "src")), (
        f"Expected a src/ directory under repo_root {root!r}"
    )


def test_repo_root_derivation_matches_file_location():
    """repo_root() must be two directory levels above paths.py."""
    import sonari.paths as paths
    paths_file = os.path.abspath(paths.__file__)
    expected = os.path.dirname(os.path.dirname(os.path.dirname(paths_file)))
    assert paths.repo_root() == expected


def test_install_record_path_lives_under_sonari_dir():
    from sonari import paths
    assert paths.INSTALL_RECORD_PATH == paths.SONARI_DIR / "install.json"


def test_app_dir_lives_under_sonari_dir(monkeypatch, tmp_path):
    paths = _fresh_paths(monkeypatch, tmp_path)
    assert paths.APP_DIR == paths.SONARI_DIR / "app"
    assert paths.APP_DIR.name == "app"
    assert paths.APP_DIR.parent == paths.SONARI_DIR


def test_claude_settings_path_is_claude_code_settings_under_home(monkeypatch, tmp_path):
    """BUG-10: doctor's "Claude Code plugin" row reads THIS file. The suite
    always repoints the constant through conftest's isolation fixture, so only
    a fresh module load pins the literal the real daemon resolves — exactly
    ~/.claude/settings.json."""
    paths = _fresh_paths(monkeypatch, tmp_path)
    assert paths.CLAUDE_SETTINGS_PATH == tmp_path / ".claude" / "settings.json"


def test_default_codex_home_is_under_home(tmp_path):
    import subprocess
    import sys
    import tempfile
    # A new interpreter avoids isolate_paths inventing missing base attributes.
    with tempfile.TemporaryDirectory(dir=tmp_path) as scratch:
        home, codex = Path(scratch) / "home", Path(scratch) / "codex"
        home.mkdir()
        codex.mkdir()
        env = dict(os.environ, HOME=str(home), CODEX_HOME=str(codex),
                   PYTHONDONTWRITEBYTECODE="1",
                   PYTHONPATH=str(Path(__file__).resolve().parents[1] / "src"))
        result = subprocess.run(
            [sys.executable, "-B", "-c",
             "from sonari.paths import DEFAULT_CODEX_HOME; print(DEFAULT_CODEX_HOME)"],
            env=env, capture_output=True, text=True, timeout=5)
        assert list(home.rglob("*")) == []
        assert list(codex.rglob("*")) == []
        assert result.returncode == 0, result.stderr
        assert result.stdout.strip() == str(home / ".codex")
