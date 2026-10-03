"""D7b (§5): answerability is the ADMISSION CRITERION for the directive tier.
Only the blocking PERMISSION_REQUEST registers _pending_decisions and announces
answerable (serviceable by the keyboard); CHOICE/PLAN/legacy PERMISSION are
structurally unanswerable (upstream-blocked — see
docs/upstream/claude-code-feature-request-answer-hook.md) and every one of
their announces carries the advisory frame. Behavioral pins plus AST drift
guards in the test_cue_contract idiom, so the rule cannot drift.

The second half of this file is the BEHAVIOURAL half of the chokepoint guard
(trim wave 1, census row 23): the AST scan below matches only a literal True in
the 4th positional slot of an attribute-form `_enqueue(`, so a keyword
`is_decision=True`, a runtime-true name or an alias would walk past it. The
seven playback cues it guards are pinned here by what a stray is_decision=True
would DO -- chirp + call-sign prelude, queue-cap exemption, jump_to_decision
sweep exemption.

red-probe: characterization -- the PLAYBACK_CUE_SITES pins are green against
the unmodified source by construction (the wave changes 0 src lines); their
teeth are the one-line mutants (a site's False flipped to True), demonstrated
by hand in the trim-wave-1 report."""
import ast
import pathlib

import pytest

from sonari.protocol import PROTOCOL_VERSION, MsgType
from sonari.daemon.features.decisions import ADVISORY_SUFFIX
from tests.daemon_helpers import make_daemon

DECISIONS_SRC = (pathlib.Path(__file__).resolve().parents[1]
                 / "src" / "sonari" / "daemon" / "features" / "decisions.py")
FEATURES_DIR = DECISIONS_SRC.parent


def _msg(t, session, **kw):
    return {"v": PROTOCOL_VERSION, "type": t, "session": session, **kw}


def test_choice_plan_and_legacy_permission_carry_the_advisory_frame():
    daemon, queue, speaker, sessions, config = make_daemon(foreground="fg")
    daemon.handle_message(_msg(MsgType.CHOICE, "fg", questions=[
        {"question": "Pick?", "options": [{"label": "A"}]}]))
    daemon.handle_message(_msg(MsgType.PLAN, "fg", text="Step one."))
    daemon.handle_message(_msg(MsgType.PERMISSION, "fg", action="run ls"))
    texts = [queue.pop_next().text for _ in range(3)]
    assert all(t.endswith(ADVISORY_SUFFIX) for t in texts), texts
    assert daemon._pending_decisions == {}          # none of them registers


def test_blocking_permission_is_answerable_and_unframed():
    daemon, queue, speaker, sessions, config = make_daemon(foreground="fg")
    daemon.handle_message(_msg(MsgType.PERMISSION_REQUEST, "fg",
                               tool="Bash", summary="ls"))
    item = queue.pop_next()
    assert not item.text.endswith(ADVISORY_SUFFIX)  # unchanged directive signature
    assert "fg" in daemon._pending_decisions        # registered == answerable
    daemon.handle_message(_msg(MsgType.ANSWER_PERMISSION, "fg", behavior="allow"))
    assert daemon._pending_decisions["fg"]["behavior"] == "allow"   # keyboard-serviceable


def test_reread_carries_the_advisory_frame_too():
    daemon, queue, speaker, sessions, config = make_daemon(foreground="fg")
    daemon.handle_message(_msg(MsgType.CHOICE, "fg", questions=[
        {"question": "Pick?", "options": [{"label": "A"}]}]))
    queue.pop_next()
    daemon.handle_message(_msg(MsgType.REREAD_OPTIONS, "fg"))
    assert queue.pop_next().text.endswith(ADVISORY_SUFFIX)   # options carries the frame


def _decision_functions():
    tree = ast.parse(DECISIONS_SRC.read_text(encoding="utf-8"))
    return {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}


def _functions_in(src_path):
    tree = ast.parse(src_path.read_text(encoding="utf-8"))
    return {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}


def test_the_only_decision_enqueue_lives_in_the_announce_chokepoint():
    # Widened beyond decisions.py to every daemon/features/*.py module: the
    # chokepoint rule ("is_decision=True enqueues ONLY from
    # _announce_decision") is a property of the whole feature surface, not
    # just the file that happens to own the legitimate case. A sibling module
    # (e.g. navigation.py) passing a stray literal True is exactly as
    # dangerous as decisions.py itself doing so -- it would make an ordinary
    # cue exempt from queue-cap eviction and able to block jump_to_decision --
    # and no other module has anywhere near this scrutiny.
    for src_path in sorted(FEATURES_DIR.glob("*.py")):
        is_decisions_file = (src_path == DECISIONS_SRC)
        for name, fn in _functions_in(src_path).items():
            for node in ast.walk(fn):
                if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                        and node.func.attr == "_enqueue"
                        and len(node.args) >= 4
                        and isinstance(node.args[3], ast.Constant)
                        and node.args[3].value is True):
                    assert is_decisions_file and name == "_announce_decision", \
                        "is_decision=True enqueue outside the chokepoint: {0}:{1}".format(
                            src_path.name, name)


def test_answerable_true_is_passed_only_by_the_blocking_permission():
    passers = []
    for name, fn in _decision_functions().items():
        if name == "_announce_decision":
            continue
        for node in ast.walk(fn):
            if isinstance(node, ast.Call):
                for kw in node.keywords:
                    if kw.arg == "answerable" and isinstance(kw.value, ast.Constant):
                        passers.append((name, kw.value.value))
    assert ("on_permission_request", True) in passers
    assert all(v is False for n, v in passers
               if n != "on_permission_request"), passers
    # every producer passes it EXPLICITLY (no defaulting drift)
    assert {n for n, _ in passers} == {"on_choice", "on_plan", "on_permission",
                                      "on_permission_request"}


def test_pending_registration_is_owned_by_the_blocking_permission_alone():
    for name, fn in _decision_functions().items():
        for node in ast.walk(fn):
            if (isinstance(node, ast.Assign) and len(node.targets) == 1
                    and isinstance(node.targets[0], ast.Subscript)
                    and isinstance(node.targets[0].value, ast.Attribute)
                    and node.targets[0].value.attr == "_pending_decisions"):
                assert name == "on_permission_request", name


# --- the behavioural half: the seven playback cues are NOT decisions --------
#
# A cue enqueued with is_decision=True would (1) gain the folder's spearcon as a
# `prelude` and flip `names_session` (host._enqueue, D8), (2) become exempt from
# queue-cap eviction (queue.enqueue), and (3) survive jump_to_decision()'s sweep
# of leading non-decisions. The seven sites below are the ones the AST scan
# above guards by SHAPE only. Each driver sets up the gesture the way its owning
# test does (owners cited per driver) and returns the session the cue landed on
# and the cue's exact text; the three properties then check the consequences.
# Every property carries a POSITIVE CONTROL: the same mechanism applied to a real
# decision visibly acts, so a pin cannot pass merely because the mechanism is off.

CAP = 3


class _Site:
    def __init__(self, daemon, session, cue_text, callsign):
        self.daemon = daemon
        self.session = session
        self.cue_text = cue_text
        self.callsign = callsign          # the armed spearcon path for the session


def _built(foreground, cap):
    daemon, queue, speaker, sessions, config = make_daemon(foreground=foreground)
    if cap is not None:
        daemon._backlog_cap = cap
        daemon._streams.clear()           # rebuild streams under the small cap
    return daemon, speaker, sessions


def _arm(daemon, sessions, session, path):
    """Arm the spearcon cache so a decision enqueue on `session` WOULD chirp."""
    daemon._spearcons.available[sessions.folder(session)] = path
    return path


def _drive_skip_pile_nothing(cap):
    # owner: test_frontier.py (skip-pile "Nothing to skip.")
    daemon, speaker, sessions = _built("fg", cap)
    sessions.set_foreground("fg", cwd="/x/fg")
    cs = _arm(daemon, sessions, "fg", "/sp/fg.aiff")
    daemon.handle_message(_msg(MsgType.SKIP_PILE, "fg"))
    return _Site(daemon, "fg", "Nothing to skip.", cs)


def _drive_skip_pile_confirm(cap):
    # owner: test_daemon_control.py (skip-pile with a recorded pile)
    daemon, speaker, sessions = _built("fg", cap)
    sessions.set_foreground("fg", cwd="/x/fg")
    daemon.history.record("fg", "prose", "piled")
    cs = _arm(daemon, sessions, "fg", "/sp/fg.aiff")
    daemon.handle_message(_msg(MsgType.SKIP_PILE, "fg"))
    return _Site(daemon, "fg", "Skipping 1 item in fg.", cs)


def _drive_resumed(cap):
    # owner: test_repeat_last.py::test_stop_session_resume_...
    daemon, speaker, sessions = _built("fg", cap)
    sessions.set_foreground("fg", cwd="/x/fg")
    daemon.handle_message(_msg(MsgType.STOP_SESSION, "fg"))        # stop
    cs = _arm(daemon, sessions, "fg", "/sp/fg.aiff")
    daemon.handle_message(_msg(MsgType.STOP_SESSION, "fg"))        # resume
    return _Site(daemon, "fg", "Resumed.", cs)


def _drive_resume_announce(cap):
    # owner: test_one_shot_deliverability.py (a session born under stop-all
    # names itself at its first resume; the names_session=True cue)
    daemon, speaker, sessions = _built("A", cap)
    daemon.handle_message(_msg(MsgType.STOP_ALL, "A"))
    for _ in range(3):
        daemon._speak_loop_once()
    daemon.handle_message(_msg(MsgType.SESSION_START, "NEW", cwd="/x/new"))
    for _ in range(3):
        daemon._speak_loop_once()
    assert sessions.workspace() == "NEW"
    cs = _arm(daemon, sessions, "NEW", "/sp/new.aiff")
    daemon.handle_message(_msg(MsgType.STOP_SESSION, "NEW"))
    return _Site(daemon, "NEW", "{0}, new.".format(sessions.number("NEW")), cs)


def _drive_jump_decision_pending(cap):
    # owner: test_jump_decision_miss.py::test_live_pending_but_unqueued_...
    daemon, speaker, sessions = _built("fg", cap)
    sessions.set_foreground("fg", cwd="/x/fg")
    daemon.handle_message(_msg(MsgType.PERMISSION_REQUEST, "fg",
                               tool="Bash", summary="ls"))
    daemon._speak_loop_once()                       # the ask is narrated and gone
    cs = _arm(daemon, sessions, "fg", "/sp/fg.aiff")
    daemon.handle_message(_msg(MsgType.JUMP_DECISION, "fg"))   # miss + pending
    return _Site(daemon, "fg", "Bash: ls", cs)


def _drive_repeat_nothing(cap):
    # owner: test_repeat_last.py (cold repeat)
    daemon, speaker, sessions = _built("fg", cap)
    sessions.set_foreground("fg", cwd="/x/fg")
    cs = _arm(daemon, sessions, "fg", "/sp/fg.aiff")
    daemon.handle_message(_msg(MsgType.REPEAT_LAST, "fg"))
    return _Site(daemon, "fg", "Nothing to repeat.", cs)


def _drive_repeat_content(cap):
    # owner: test_repeat_last.py::test_repeat_speaks_the_last_content_...
    daemon, speaker, sessions = _built("fg", cap)
    sessions.set_foreground("fg", cwd="/x/fg")
    daemon._enqueue("fg", "prose", "content.", False)
    daemon._speak_loop_once()
    cs = _arm(daemon, sessions, "fg", "/sp/fg.aiff")
    daemon.handle_message(_msg(MsgType.REPEAT_LAST, "fg"))
    return _Site(daemon, "fg", "content.", cs)


# id = the hollow-pin audit's mutant id for the site's `False` literal.
PLAYBACK_CUE_SITES = [
    pytest.param(_drive_skip_pile_nothing, id="45-skip_pile-nothing-to-skip"),
    pytest.param(_drive_skip_pile_confirm, id="70-skip_pile-skipping-n"),
    pytest.param(_drive_resumed, id="93-stop_session-resumed"),
    pytest.param(_drive_resume_announce, id="108-stop_session-self-naming-announce"),
    pytest.param(_drive_jump_decision_pending, id="157-jump_decision-pending-respeak"),
    pytest.param(_drive_repeat_nothing, id="220-repeat_last-nothing-to-repeat"),
    pytest.param(_drive_repeat_content, id="230-repeat_last-content"),
]
_NAMES_ITSELF = "108-stop_session-self-naming-announce"


def _cue(site):
    items = [it for it in site.daemon._stream(site.session).queue._items
             if it.text == site.cue_text]
    # the driver really landed the cue it claims to (not a different branch)
    assert len(items) == 1, (site.cue_text, [
        it.text for it in site.daemon._stream(site.session).queue._items])
    return items[0]


def _texts(site):
    return [it.text for it in site.daemon._stream(site.session).queue._items]


@pytest.mark.parametrize("drive", PLAYBACK_CUE_SITES)
def test_playback_cue_carries_no_callsign_prelude(drive, request):
    site = drive(None)
    cue = _cue(site)
    assert cue.prelude == ()
    assert cue.is_decision is False
    if not request.node.callspec.id == _NAMES_ITSELF:
        assert cue.names_session is False
    # positive control: the armed cache WOULD have chirped a decision here
    site.daemon._enqueue(site.session, "permission", "ctrl", True)
    ctrl = [it for it in site.daemon._stream(site.session).queue._items
            if it.text == "ctrl"][0]
    assert ctrl.prelude == (site.callsign,)


@pytest.mark.parametrize("drive", PLAYBACK_CUE_SITES)
def test_playback_cue_is_evicted_by_the_backlog_cap(drive):
    site = drive(CAP)
    _cue(site)                                    # landed, and cap-subject
    daemon, sess = site.daemon, site.session
    daemon._enqueue(sess, "permission", "must survive", True)   # positive control
    for i in range(4):
        daemon._enqueue(sess, "prose", "filler {0}".format(i), False)
    texts = _texts(site)
    assert "must survive" in texts                # decisions ride out the cap
    assert site.cue_text not in texts             # the cue does not


@pytest.mark.parametrize("drive", PLAYBACK_CUE_SITES)
def test_playback_cue_is_swept_by_jump_to_decision(drive):
    site = drive(None)
    _cue(site)
    daemon, sess = site.daemon, site.session
    daemon._enqueue(sess, "permission", "May I?", True)   # behind the cue
    daemon.handle_message(_msg(MsgType.JUMP_DECISION, sess))
    texts = _texts(site)
    assert texts[0] == "May I?"                   # drained to the decision
    assert site.cue_text not in texts             # the cue was a leading non-decision
