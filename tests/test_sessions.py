import pytest

from sonari.sessions import SessionManager, Identity


def test_set_and_get_identity():
    sm = SessionManager()
    sm.set_identity("s1", Identity(term_program="Apple_Terminal", tty="/dev/ttys005"))
    ident = sm.identity("s1")
    assert ident is not None
    assert ident.term_program == "Apple_Terminal"
    assert ident.tty == "/dev/ttys005"
    assert ident.iterm_session_id == ""


def test_identity_absent_is_none():
    assert SessionManager().identity("nope") is None


def test_set_identity_empty_does_not_clobber_populated():
    # FIX 2: a re-fired SESSION_START (resume/clear/compact) can carry an empty,
    # best-effort identity. Overwriting unconditionally would wipe a good identity
    # and silently kill focus-follow for the session. An all-empty incoming
    # identity must leave the existing one untouched.
    sm = SessionManager()
    sm.set_identity("s1", Identity(term_program="Apple_Terminal", tty="/dev/ttys5"))
    sm.set_identity("s1", Identity())          # all-empty re-fire
    ident = sm.identity("s1")
    assert ident.term_program == "Apple_Terminal"
    assert ident.tty == "/dev/ttys5"


def test_set_identity_merges_per_field_keeping_empties_out():
    # Per-field merge: an EMPTY incoming field keeps the existing value; a NON-empty
    # incoming field updates it. A legit terminal switch (all fields non-empty) still
    # fully updates; only empties are ignored.
    sm = SessionManager()
    sm.set_identity("s1", Identity(term_program="Apple_Terminal",
                                   tty="/dev/ttys5", iterm_session_id=""))
    sm.set_identity("s1", Identity(term_program="Apple_Terminal",
                                   tty="", iterm_session_id="w0:ID"))
    ident = sm.identity("s1")
    assert ident.tty == "/dev/ttys5"           # kept (incoming tty was empty)
    assert ident.iterm_session_id == "w0:ID"   # updated (incoming was non-empty)
    assert ident.term_program == "Apple_Terminal"


def test_unregister_clears_identity():
    sm = SessionManager()
    sm.register("s1")
    sm.set_identity("s1", Identity(term_program="iTerm.app", iterm_session_id="X"))
    sm.unregister("s1")
    assert sm.identity("s1") is None


def test_foreground_starts_none():
    sm = SessionManager()
    assert sm.foreground() is None


def test_set_and_get_foreground():
    sm = SessionManager()
    sm.set_foreground("s1")
    assert sm.foreground() == "s1"
    assert sm.is_foreground("s1") is True
    assert sm.is_foreground("s2") is False


def test_set_foreground_replaces_previous():
    sm = SessionManager()
    sm.set_foreground("s1")
    sm.set_foreground("s2")
    assert sm.foreground() == "s2"
    assert sm.is_foreground("s1") is False
    assert sm.is_foreground("s2") is True


def test_should_speak_true_only_for_foreground():
    sm = SessionManager()
    sm.register("s1")
    sm.register("s2")
    sm.set_foreground("s1")
    assert sm.should_speak("s1") is True
    assert sm.should_speak("s2") is False


def test_should_speak_false_when_no_foreground():
    sm = SessionManager()
    sm.register("s1")
    assert sm.should_speak("s1") is False


def test_register_and_unregister():
    sm = SessionManager()
    sm.register("s1")
    sm.set_foreground("s1")
    assert sm.is_foreground("s1") is True
    sm.unregister("s1")
    # unregistering the foreground session clears foreground
    assert sm.foreground() is None
    assert sm.should_speak("s1") is False


def test_unregister_non_foreground_keeps_foreground():
    sm = SessionManager()
    sm.register("s1")
    sm.register("s2")
    sm.set_foreground("s1")
    sm.unregister("s2")
    assert sm.foreground() == "s1"


def test_unregister_unknown_session_is_noop():
    sm = SessionManager()
    sm.set_foreground("s1")
    sm.unregister("ghost")
    assert sm.foreground() == "s1"


# --- cwd capture + folder name -------------------------------------------

def test_register_records_cwd_basename_posix():
    sm = SessionManager()
    sm.register("s1", cwd="/home/me/myapp")
    assert sm.folder("s1") == "myapp"


def test_register_records_cwd_basename_trailing_x_is_not_truncated():
    # _basename only strips a trailing "/", never other characters — a folder
    # name that happens to end in a literal "X" must survive untouched.
    sm = SessionManager()
    sm.register("s1", cwd="/Users/nima/projectX")
    assert sm.folder("s1") == "projectX"


def test_register_records_cwd_basename_with_a_trailing_separator():
    # The other half of _basename's rstrip("/"): the pin above proves it strips
    # ONLY "/", this one proves it strips it at all. Without the rstrip a cwd
    # ending in a separator resolves to no folder, and the folder label vanishes
    # from every announce and where-am-I readout for that session -- a change the
    # whole session family passed silently before this test existed (independent
    # hollow-pin audit of the p4c wave, 2026-08-30).
    sm = SessionManager()
    sm.register("s1", cwd="/Users/nima/myapp/")
    assert sm.folder("s1") == "myapp"


def test_register_cwd_with_no_path_separator_does_not_crash():
    # A normalized cwd with no separator at all (root "/", or a bare relative
    # name) must resolve to no folder, never raise.
    sm = SessionManager()
    sm.register("s1", cwd="/")
    assert sm.folder("s1") is None


def test_set_foreground_records_cwd_basename_backslash_path():
    sm = SessionManager()
    sm.set_foreground("s1", cwd="C:\\Users\\me\\proj")
    assert sm.folder("s1") == "proj"      # portable: handles backslashes on any host


def test_folder_unknown_session_is_none():
    sm = SessionManager()
    assert sm.folder("nope") is None


def test_empty_cwd_does_not_clobber_known_folder():
    sm = SessionManager()
    sm.register("s1", cwd="/x/myapp")
    sm.set_foreground("s1", cwd="")       # later message with no cwd
    assert sm.folder("s1") == "myapp"     # keep the good name


# --- focus ---------------------------------------------------------------

def test_foreground_returns_last_set_foreground():
    # No pin: foreground() is always the raw last set_foreground session.
    sm = SessionManager()
    sm.set_foreground("s1")
    sm.set_foreground("s2")
    assert sm.foreground() == "s2"


def test_focus_moves_voice_to_target():
    # focus() sets the target as foreground (no pin involved).
    sm = SessionManager()
    sm.set_foreground("a")
    sm.focus("b")
    assert sm.foreground() == "b"


def test_focus_records_cwd_folder():
    sm = SessionManager()
    sm.focus("b", cwd="/work/backend")
    assert sm.folder("b") == "backend"


# --- OS focus tracking (focus-aware navigation) ---------------------------


def test_os_focus_starts_none():
    sm = SessionManager()
    assert sm.focused_session() is None


def test_os_focus_resolves_terminal_by_tty():
    sm = SessionManager()
    sm.register("a"); sm.set_identity("a", Identity(term_program="Apple_Terminal", tty="/dev/ttys001"))
    sm.register("b"); sm.set_identity("b", Identity(term_program="Apple_Terminal", tty="/dev/ttys002"))
    sm.set_os_focus(term_program="Apple_Terminal", tty="/dev/ttys002")
    assert sm.focused_session() == "b"


def test_os_focus_empty_tty_matches_nothing():
    sm = SessionManager()
    sm.register("a"); sm.set_identity("a", Identity(term_program="Apple_Terminal", tty=""))
    sm.set_os_focus(term_program="Apple_Terminal", tty="")
    assert sm.focused_session() is None


def test_os_focus_no_match_returns_none():
    sm = SessionManager()
    sm.register("a"); sm.set_identity("a", Identity(term_program="Apple_Terminal", tty="/dev/ttys001"))
    sm.set_os_focus(term_program="Apple_Terminal", tty="/dev/ttys999")
    assert sm.focused_session() is None


def test_os_focus_false_clears():
    sm = SessionManager()
    sm.register("a"); sm.set_identity("a", Identity(term_program="Apple_Terminal", tty="/dev/ttys001"))
    sm.set_os_focus(term_program="Apple_Terminal", tty="/dev/ttys001")
    assert sm.focused_session() == "a"
    sm.set_os_focus(focused=False)
    assert sm.focused_session() is None


def test_os_focus_resolves_iterm_by_bare_guid():
    sm = SessionManager()
    sm.register("a")
    sm.set_identity("a", Identity(term_program="iTerm.app", iterm_session_id="w0t1p2:ABCD-1234"))
    # watcher sends the BARE guid from `id of current session`
    sm.set_os_focus(term_program="iTerm.app", iterm_session_id="ABCD-1234")
    assert sm.focused_session() == "a"


def test_os_focus_iterm_guid_matches_the_correct_session_among_several():
    # The GUID equality must actually be checked, not just "some identity has
    # a non-empty iterm_session_id" -- with two distinct registered iTerm
    # sessions, the focus signal's own GUID picks the right one.
    sm = SessionManager()
    sm.register("a"); sm.set_identity("a", Identity(term_program="iTerm.app", iterm_session_id="w0:AAA"))
    sm.register("b"); sm.set_identity("b", Identity(term_program="iTerm.app", iterm_session_id="w1:BBB"))
    sm.set_os_focus(term_program="iTerm.app", iterm_session_id="BBB")
    assert sm.focused_session() == "b"


def test_focused_session_none_after_unregister():
    sm = SessionManager()
    sm.register("a"); sm.set_identity("a", Identity(term_program="Apple_Terminal", tty="/dev/ttys001"))
    sm.set_os_focus(term_program="Apple_Terminal", tty="/dev/ttys001")
    assert sm.focused_session() == "a"
    sm.unregister("a")
    assert sm.focused_session() is None


def test_unregister_of_an_unrelated_session_does_not_clear_the_real_pin():
    sm = SessionManager()
    sm.register("a"); sm.set_identity("a", Identity(term_program="Apple_Terminal", tty="/dev/ttys001"))
    sm.register("b")
    sm.set_os_focus(term_program="Apple_Terminal", tty="/dev/ttys001")
    assert sm.focused_session() == "a"
    sm.unregister("b")
    assert sm.focused_session() == "a"


def test_unregister_of_the_focused_session_still_allows_pty_reuse_repair():
    # When the pinned session itself unregisters, _os_focused_session must
    # become real None (not "") so a later set_identity on a DIFFERENT
    # session that reuses the freed pty can retrigger the `is None`
    # late-identity-repair gate and re-pin the workspace correctly.
    sm = SessionManager()
    sm.register("a"); sm.set_identity("a", Identity(term_program="Apple_Terminal", tty="/dev/ttys001"))
    sm.set_os_focus(term_program="Apple_Terminal", tty="/dev/ttys001")
    assert sm.focused_session() == "a"
    sm.unregister("a")                          # session ends; pty freed
    sm.register("c"); sm.set_identity("c", Identity(term_program="Apple_Terminal", tty="/dev/ttys001"))  # reused
    assert sm.focused_session() == "c"


def test_os_focus_retained_and_resolved_when_identity_arrives_late():
    # Live repro (ear pass 2026-07-16): focus lands on a window BEFORE its
    # session's first prompt registers an identity. The watcher dedupes
    # unchanged focus so the signal never re-fires — the manager must retain
    # the raw focus and repair the pin when the identity arrives.
    sm = SessionManager()
    sm.register("a"); sm.set_identity("a", Identity(term_program="Apple_Terminal", tty="/dev/ttys001"))
    sm.set_os_focus(term_program="Apple_Terminal", tty="/dev/ttys002")   # nobody claims it yet
    assert sm.focused_session() is None
    sm.register("b"); sm.set_identity("b", Identity(term_program="Apple_Terminal", tty="/dev/ttys002"))
    assert sm.focused_session() == "b"


def test_os_focus_late_identity_resolves_iterm_guid_too():
    sm = SessionManager()
    sm.set_os_focus(term_program="iTerm.app", iterm_session_id="ABCD-1234")
    assert sm.focused_session() is None
    sm.register("a")
    sm.set_identity("a", Identity(term_program="iTerm.app", iterm_session_id="w0t1p2:ABCD-1234"))
    assert sm.focused_session() == "a"


def test_os_focus_false_also_drops_the_retained_raw_focus():
    # Leaving the terminal app must forget the raw focus too: an identity
    # arriving later must never resurrect a pre-departure pin.
    sm = SessionManager()
    sm.set_os_focus(term_program="Apple_Terminal", tty="/dev/ttys002")
    sm.set_os_focus(focused=False)
    sm.register("b"); sm.set_identity("b", Identity(term_program="Apple_Terminal", tty="/dev/ttys002"))
    assert sm.focused_session() is None


def test_late_identity_repair_never_retouches_mru_on_unrelated_prompts():
    # The repair gate's real teeth (review finding): without the None->match
    # gate, EVERY set_identity — piggybacked on every prompt from any session —
    # would re-resolve the retained raw focus and re-touch MRU for the pinned
    # session, bumping it front on unrelated prompt traffic. Presence comes
    # from the user's own acts, never another session's prompts (spec §8).
    sm = SessionManager()
    sm.register("a"); sm.set_identity("a", Identity(term_program="Apple_Terminal", tty="/dev/ttys001"))
    sm.set_os_focus(term_program="Apple_Terminal", tty="/dev/ttys001")   # pin resolves: MRU-touch "a"
    sm.register("c"); sm.set_foreground("c")                             # deliberate act: "c" to front
    sm.set_identity("c", Identity(term_program="Apple_Terminal", tty="/dev/ttys003"))
    assert sm.mru() == ["c", "a"]


def test_os_focus_late_resolution_never_steals_a_live_pin():
    # Repair is None -> match only: an unrelated identity arriving while the
    # pin is already resolved must not re-adjudicate it.
    sm = SessionManager()
    sm.register("a"); sm.set_identity("a", Identity(term_program="Apple_Terminal", tty="/dev/ttys001"))
    sm.set_os_focus(term_program="Apple_Terminal", tty="/dev/ttys001")
    assert sm.focused_session() == "a"
    sm.register("b"); sm.set_identity("b", Identity(term_program="Apple_Terminal", tty="/dev/ttys002"))
    assert sm.focused_session() == "a"


def test_os_focus_apple_terminal_branch_requires_apple_terminal_not_just_a_tty():
    # A focus signal naming term_program="iTerm.app" that also carries a
    # (spurious, or uniformly-populated) tty must not be hijacked into the
    # Apple_Terminal tty-matching branch -- the GUID branch must resolve it.
    sm = SessionManager()
    sm.register("a"); sm.set_identity("a", Identity(term_program="Apple_Terminal", tty="/dev/ttysA"))
    sm.register("b"); sm.set_identity("b", Identity(term_program="iTerm.app", iterm_session_id="w0:GUID-B"))
    sm.set_os_focus(term_program="iTerm.app", tty="/dev/ttysA", iterm_session_id="GUID-B")
    assert sm.focused_session() == "b"


def test_os_focus_ignores_a_foreign_term_program_even_with_a_populated_guid():
    # A focus signal from an unrecognized term_program must match nothing,
    # even when it happens to carry a populated iterm_session_id field.
    sm = SessionManager()
    sm.register("a"); sm.set_identity("a", Identity(term_program="iTerm.app", iterm_session_id="w0:GUID-A"))
    sm.set_os_focus(term_program="SomeOtherApp", tty="", iterm_session_id="GUID-A")
    assert sm.focused_session() is None


# --- roster (cycle-session) ----------------------------------------------

def test_session_ids_empty_initially():
    assert SessionManager().session_ids() == []


def test_session_ids_returns_insertion_order():
    sm = SessionManager()
    sm.register("a")
    sm.register("b")
    sm.set_foreground("c")          # set_foreground also records the session
    assert sm.session_ids() == ["a", "b", "c"]


def test_session_ids_excludes_unregistered():
    sm = SessionManager()
    sm.register("a")
    sm.register("b")
    sm.unregister("a")
    assert sm.session_ids() == ["b"]


# --- SP1: speaker() / workspace() seam -----------------------------------

def test_speaker_tracks_deliberate_setters():
    sm = SessionManager()
    assert sm.speaker() is None
    sm.set_foreground("a", cwd="/x/a")
    assert sm.speaker() == "a"            # set_foreground sets the speaker
    sm.focus("b", cwd="/x/b")
    assert sm.speaker() == "b"            # focus (jump/cycle/nav) sets the speaker

def test_speaker_equals_foreground_in_sp1():
    sm = SessionManager()
    sm.set_foreground("a")
    assert sm.speaker() == sm.foreground()   # SP1 invariant: no keep-going yet

def test_unregister_clears_speaker():
    sm = SessionManager()
    sm.set_foreground("a")
    sm.unregister("a")
    assert sm.speaker() is None

def test_workspace_prefers_os_focus_then_foreground():
    sm = SessionManager()
    sm.register("a", cwd="/x/a")
    sm.set_identity("a", Identity(term_program="Apple_Terminal", tty="/dev/ttys001"))
    sm.set_foreground("b")                       # b is the voice owner / last-acted
    assert sm.workspace() == "b"                 # no OS focus -> fallback to foreground
    sm.set_os_focus(term_program="Apple_Terminal", tty="/dev/ttys001")
    assert sm.workspace() == "a"                 # OS focus on a -> workspace is a


# --- SP2 T0: set_speaker() ---

def test_set_speaker_moves_voice_only():
    sm = SessionManager()
    sm.set_foreground("a")             # both pointers -> a
    sm.set_speaker("b")                # voice -> b
    assert sm.speaker() == "b"
    assert sm.foreground() == "a"      # set_speaker did NOT move the workspace
    assert sm.workspace() == "a"       # workspace tracks foreground (no OS focus)


# Source identity owns a separate axis from terminal identity and focus.

NATIVE_ID = "11111111-1111-4111-8111-111111111111"


@pytest.mark.parametrize("agent,other", [("codex", "claude"), ("claude", "codex")])
def test_source_exact_legacy_adoption_is_symmetric_and_collision_isolated(agent, other):
    sm = SessionManager()
    sm.register(NATIVE_ID, cwd="/work/original")
    number = sm.number(NATIVE_ID)
    assert sm.bind_source(agent, NATIVE_ID) == NATIVE_ID
    adopted = sm.source(NATIVE_ID)
    assert (adopted.agent, adopted.native_session_id, adopted.legacy_history) == (
        agent, NATIVE_ID, True)
    collision = sm.bind_source(other, NATIVE_ID, cwd="/work/other")
    assert collision == other + ":" + NATIVE_ID
    assert sm.source(collision).agent == other
    assert sm.source(collision).legacy_history is False
    assert sm.number(NATIVE_ID) == number
    assert sm.number(collision) != number
    assert sm.folder(NATIVE_ID) == "original"
    assert sm.bind_source(other, NATIVE_ID) == collision
    assert sm.source(NATIVE_ID) == adopted


@pytest.mark.parametrize("agent,key", [("claude", NATIVE_ID), ("codex", "codex:" + NATIVE_ID)])
def test_source_new_binding_records_without_claiming_voice_or_terminal(agent, key):
    sm = SessionManager()
    sm.set_foreground("active")
    sm.set_identity("active", Identity(term_program="Apple_Terminal", tty="/dev/test"))
    sm.set_os_focus(term_program="Apple_Terminal", tty="/dev/test")
    assert sm.bind_source(agent, NATIVE_ID, cwd="/work/repo", model="first") == key
    assert sm.folder(key) == "repo"
    assert sm.source(key).legacy_history is False
    assert sm.source(key).model == "first"
    assert (sm.foreground(), sm.speaker(), sm.focused_session(), sm.mru()) == (
        "active", "active", "active", ["active"])
    assert sm.identity(key) is None


def test_source_unknown_is_unknown_and_returned_values_cannot_mutate_binding():
    from dataclasses import FrozenInstanceError
    sm = SessionManager()
    sm.register("legacy")
    for key in ("missing", "legacy"):
        value = sm.source(key)
        assert (value.agent, value.native_session_id, value.legacy_history, value.model) == (
            None, None, True, None)
    key = sm.bind_source("codex", NATIVE_ID, model="supported")
    before = sm.source(key)
    with pytest.raises(FrozenInstanceError):
        before.agent = "claude"
    sm.bind_source("codex", NATIVE_ID, model="")
    assert sm.source(key) == before
    sm.bind_source("codex", NATIVE_ID, model="future-unsupported")
    assert sm.source(key).model == "future-unsupported"
    assert before.model == "supported"


@pytest.mark.parametrize("agent", ["claude", "codex"])
def test_source_orphan_history_adoption_keeps_raw_key(agent):
    sm = SessionManager()
    assert sm.bind_source(agent, NATIVE_ID, legacy_exists=True) == NATIVE_ID
    assert sm.source(NATIVE_ID).legacy_history is True


@pytest.mark.parametrize("agent,native,model", [
    ("other", NATIVE_ID, None), (None, NATIVE_ID, None),
    ("codex", "not-a-uuid", None), ("codex", None, None),
    ("codex", 123, None), ("codex", NATIVE_ID, 42),
])
def test_source_rejects_bad_metadata_before_any_roster_mutation(agent, native, model):
    sm = SessionManager()
    sm.register(NATIVE_ID, cwd="/work/keep")
    before = sm.to_state()
    with pytest.raises(ValueError):
        sm.bind_source(agent, native, cwd="/work/changed", model=model)
    assert sm.to_state() == before


@pytest.mark.parametrize("agent", ["claude", "codex"])
def test_source_namespace_occupied_by_untyped_record_rejects_atomically(agent):
    sm = SessionManager()
    sm.register(agent + ":" + NATIVE_ID, cwd="/work/untyped")
    before = sm.to_state()
    with pytest.raises(ValueError):
        sm.bind_source(agent, NATIVE_ID, cwd="/work/new")
    assert sm.to_state() == before


def test_source_namespaced_binding_wins_over_later_raw_legacy_record():
    sm = SessionManager()
    key = sm.bind_source("codex", NATIVE_ID)
    sm.register(NATIVE_ID)
    assert sm.bind_source("codex", NATIVE_ID) == key
    assert sm.source(NATIVE_ID).agent is None


def test_source_preserves_the_native_uuid_string():
    sm = SessionManager()
    native = "AAAAAAAA-AAAA-4AAA-8AAA-AAAAAAAAAAAA"
    key = sm.bind_source("codex", native)
    assert key == "codex:" + native
    assert sm.source(key).native_session_id == native


@pytest.mark.parametrize("key,row", [(17, {"folder": "bad"}), ("bad", []), ("bad", None)])
def test_source_invalid_roster_rows_reject_without_partial_adoption(key, row):
    sm = SessionManager()
    sm.register("existing", cwd="/work/keep")
    before = sm.to_state()
    with pytest.raises(ValueError):
        sm.load_state({"otherwise-valid": {"folder": "new", "number": 2}, key: row})
    assert sm.to_state() == before
    assert not sm.is_provisional("otherwise-valid")


def test_session_manager_carries_no_background_policy():
    # background_policy was assign-only config (nothing read it); retired in trim wave 1.
    assert not hasattr(SessionManager(), "background_policy")
