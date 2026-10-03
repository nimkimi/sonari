"""Guard: the portable core must never branch on the OS or import a concrete
backend. The ONLY sys.platform branch in the whole codebase lives in
platform/__init__.py's get_platform() factory.

keymap.py is intentionally NOT in CORE: it re-exports KEY_CODES/MOD_MASKS from
platform.macos.keytables (a concrete-backend import). keymap.py is a documented macOS-coupled module.
"""
import pathlib
import re

CORE = [
    "assembler.py", "cleaner.py", "queue.py", "history.py", "sessions.py",
    "protocol.py", "hooks_entry.py", "speaker.py", "config.py",
]
SRC = pathlib.Path(__file__).resolve().parents[1] / "src" / "sonari"


def test_core_modules_have_no_sys_platform_branch():
    for name in CORE:
        text = (SRC / name).read_text(encoding="utf-8")
        assert "sys.platform" not in text, "{0} branches on sys.platform".format(name)


def test_core_modules_do_not_import_macos_backend():
    for name in CORE:
        text = (SRC / name).read_text(encoding="utf-8")
        assert "platform.macos" not in text, \
            "{0} imports a concrete backend".format(name)


def test_only_factory_branches_on_platform():
    factory = (SRC / "platform" / "__init__.py").read_text(encoding="utf-8")
    assert "sys.platform" in factory  # the one allowed branch


# Case-sensitive on purpose: the English word "windows" (terminal windows, timing
# windows) is legal in a terminal-focus app; only the OS/backend names are banned.
_STALE_WINDOWS = re.compile(r"Windows|win32|WinRT|winsound|windows/")


def test_no_stale_windows_prose_in_src():
    """The Windows backend is gone (3582f7e); its prose regrew once after 79a2a53 deleted it."""
    hits = []
    for path in sorted(SRC.rglob("*.py")):
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if _STALE_WINDOWS.search(line):
                hits.append("{0}:{1}: {2}".format(path.relative_to(SRC), n, line.strip()))
    assert hits == []
