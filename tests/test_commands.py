import os

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CMD = os.path.join(REPO, "commands")

# The shipped slash-commands. Files use colon-free names (a colon is illegal on
# some filesystems). stop/skip are pure hotkey mirrors and minqueue is
# config-only since trim wave 1, so those three ship no command file (see
# DROPPED); everything in COMMANDS — install/uninstall included — ships one.
COMMANDS = ("status", "verbosity", "doctor", "keymap", "voice", "rate", "install", "uninstall")
ARG_COMMANDS = ("verbosity", "voice", "rate", "keymap")  # forward $ARGUMENTS
DROPPED = ("stop", "skip", "minqueue")


def _read(name):
    with open(os.path.join(CMD, name), encoding="utf-8") as f:
        return f.read()


def test_all_command_files_exist():
    for verb in COMMANDS:
        assert os.path.exists(os.path.join(CMD, verb + ".md")), verb


def test_no_colon_named_or_dropped_command_files():
    # Colons are illegal on some filesystems: every command file was renamed off the
    # colon form, and the hotkey-mirror / CLI-only verbs ship no file at all. This
    # locks in the colon-free rename so a regression can't reintroduce colon names.
    for verb in COMMANDS + DROPPED:
        assert not os.path.exists(os.path.join(CMD, "sonari:" + verb + ".md")), verb
    for verb in DROPPED:
        assert not os.path.exists(os.path.join(CMD, verb + ".md")), verb


def test_every_command_invokes_its_verb_through_the_launcher():
    for verb in COMMANDS:
        txt = _read(verb + ".md")
        assert 'bin/sonari" {0}'.format(verb) in txt, verb
        assert "Bash tool" in txt, verb
        assert txt.lstrip().startswith("---"), verb   # YAML front-matter
        assert "description:" in txt, verb
        assert "print" in txt.lower(), verb           # surfaces output to the user


def test_argument_commands_forward_arguments():
    for verb in ARG_COMMANDS:
        txt = _read(verb + ".md")
        assert "$ARGUMENTS" in txt, verb


def test_status_and_doctor_surface_output_verbatim():
    for verb in ("status", "doctor"):
        txt = _read(verb + ".md")
        assert "verbatim" in txt.lower(), verb


def _frontmatter_lines(name):
    lines = _read(name).splitlines()
    assert lines[0].strip() == "---", name
    end = lines.index("---", 1)
    return [l.strip() for l in lines[1:end]]


def test_uninstall_is_not_model_invocable():
    # Trim wave 2: an agent must not be able to invoke /sonari:uninstall on its
    # own; the owner's typed /sonari:uninstall still works. The restriction must
    # not silently spread to /sonari:install, /sonari:doctor or any other verb.
    assert "disable-model-invocation: true" in _frontmatter_lines("uninstall.md")
    for verb in COMMANDS:
        if verb == "uninstall":
            continue
        assert not any(l.startswith("disable-model-invocation")
                       for l in _frontmatter_lines(verb + ".md")), verb
