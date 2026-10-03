"""Native hooks plus real file worker through the daemon's guarded socket seam."""
import threading
import time
import pytest
from tests.daemon_helpers import make_daemon
from test_codex_reader import SID, TURN, append, capture, line, rollout

TURN2 = '33333333-3333-4333-8333-333333333333'
KEY = 'codex:' + SID


def hook(path, event='UserPromptSubmit', turn=TURN, **payload):
    return dict(type='codex_hook', event=event,
                payload=dict(session_id=SID, turn_id=turn, cwd='/work/project', **payload),
                attachment=capture(path))


def text_record(text, turn=TURN, item='item1', phase='commentary'):
    return dict(type='event_msg', payload=dict(type='item_completed', thread_id=SID,
                turn_id=turn, item=dict(type='AgentMessage', id=item, phase=phase,
                content=[dict(type='Text', text=text)])))


def started(turn=TURN):
    return dict(type='event_msg', payload=dict(type='task_started', turn_id=turn,
                collaboration_mode_kind='plan'))


def wait_for(predicate, timeout=2):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if predicate():
            return
        time.sleep(.005)
    assert predicate(), 'coordinator did not commit before test deadline'


def texts(d):
    with d._lock:
        return [e.text for e in d.history._entries.get(KEY, [])]


def voice_context(flag=True, turn=TURN):
    return dict(type='turn_context', payload=dict(turn_id=turn, realtime_active=flag))


def native_response(text, item='native', phase='commentary', turn=TURN):
    return dict(type='response_item', payload=dict(type='message', role='assistant',
        id=item, phase=phase, content=[dict(type='output_text', text=text)],
        internal_chat_message_metadata_passthrough=dict(turn_id=turn)))


@pytest.mark.parametrize('boundary', ['bootstrap', 'incremental'])
@pytest.mark.parametrize('flag', [True, False, None, 'true', 1])
def test_native_voice_keeps_history_but_suppresses_automatic_prose(daemon, tmp_path, boundary, flag):
    p = rollout(tmp_path)
    if boundary == 'bootstrap':
        append(p, line(started()) + line(voice_context(flag)))
    daemon._handle_message_guarded(hook(p))
    if boundary == 'incremental':
        append(p, line(started()) + line(voice_context(flag)))
    append(p, line(native_response('send_message_to_thread reported completion.')) +
           line(native_response('Native final.', item='final', phase='final_answer')))
    wait_for(lambda: len(texts(daemon)) == 2)
    daemon._handle_message_guarded(hook(p, 'Stop', last_assistant_message='Native final.'))
    # Existing markdown cleaning removes paired underscores before history.
    assert texts(daemon) == ['sendmessageto_thread reported completion.', 'Native final.']
    assert [i.text for i in daemon._stream(KEY).queue._items] == (
        [] if flag is True else ['sendmessageto_thread reported completion.', 'Native final.'])
    assert daemon._stream(KEY).prose_buffer == []
    assert daemon.history.current_turn(KEY) == 1
    assert [e.heard for e in daemon.history._entries[KEY]] == [False, False]
    assert daemon.speaker.earcons.count('turn_done') == 1
    daemon._handle_message_guarded(hook(p, turn=TURN2))
    append(p, line(native_response('Following text.', turn=TURN2)))
    daemon._handle_message_guarded(hook(p, 'Stop', turn=TURN2))
    assert [i.text for i in daemon._stream(KEY).queue._items] == ['Following text.']


def test_native_voice_stop_fallback_and_manual_history_read(daemon, tmp_path):
    p = rollout(tmp_path)
    append(p, line(started()) + line(voice_context()))
    daemon._handle_message_guarded(hook(p))
    daemon._handle_message_guarded(hook(p, 'Stop', last_assistant_message='Voice fallback.'))
    assert texts(daemon) == ['Voice fallback.']
    assert [i.text for i in daemon._stream(KEY).queue._items] == []
    daemon.handle_message({'type': 'nav', 'to': 'prev', 'session': KEY})
    assert any('Voice fallback.' in i.text for i in daemon._stream(KEY).queue._items)


def test_native_voice_sessionstart_bootstraps_only_fresh_output(daemon, tmp_path):
    p = rollout(tmp_path)
    append(p, line(started()) + line(voice_context()) + line(native_response('Before attachment.')))
    daemon._handle_message_guarded(hook(p, 'SessionStart'))
    append(p, line(native_response('Fresh voice output.', item='fresh')))
    daemon._handle_message_guarded(hook(p, 'Stop'))
    assert texts(daemon) == ['Fresh voice output.']
    assert not any(i.text == 'Fresh voice output.' for i in daemon._stream(KEY).queue._items)
    assert daemon.history.current_turn(KEY) == 1


def test_native_voice_duplicate_submit_cannot_restore_stale_bootstrap(daemon, tmp_path, monkeypatch):
    monkeypatch.setattr(daemon.codex, '_poll_one', lambda: None)
    p = rollout(tmp_path)
    append(p, line(started()) + line(voice_context(False)))
    daemon._handle_message_guarded(hook(p))
    append(p, line(voice_context(True)))
    daemon._handle_message_guarded(hook(p))
    append(p, line(native_response('Voice after duplicate.')))
    daemon._handle_message_guarded(hook(p, 'Stop'))
    assert texts(daemon) == ['Voice after duplicate.']
    assert list(daemon._stream(KEY).queue._items) == []


@pytest.mark.parametrize('flag', [True, False])
def test_native_voice_replacement_uses_matching_turn_context(daemon, tmp_path, flag):
    p = rollout(tmp_path)
    append(p, line(started()) + line(voice_context(not flag)))
    daemon._handle_message_guarded(hook(p))
    replacement = tmp_path / 'replacement.jsonl'
    replacement.write_bytes(line(dict(type='session_meta', payload=dict(id=SID))) +
        line(started()) + line(voice_context(flag)))
    replacement.replace(p)
    queued = list(daemon._stream(KEY).queue._items)
    daemon._handle_message_guarded(hook(p))
    # red-probe: characterization — a same-turn replacement does not repeat the Submit.
    assert list(daemon._stream(KEY).queue._items) == queued
    assert daemon.history.current_turn(KEY) == 1
    append(p, line(native_response('Replacement output.')))
    daemon._handle_message_guarded(hook(p, 'Stop'))
    assert texts(daemon) == ['Replacement output.']
    assert [i.text for i in daemon._stream(KEY).queue._items] == (
        [] if flag else ['Replacement output.'])


def test_native_voice_observation_affects_only_later_matching_assistant_prose(daemon, tmp_path, monkeypatch):
    monkeypatch.setattr(daemon.codex, '_poll_one', lambda: None)
    p = rollout(tmp_path)
    daemon._handle_message_guarded(hook(p))
    append(p, line(voice_context(turn=TURN2)) +
           line(native_response('Before observed voice.', item='before')) +
           line(voice_context()) +
           line(native_response('During observed voice.', item='during')) +
           line(voice_context(False)) +
           line(native_response('After observed voice.', item='after')))
    daemon._handle_message_guarded(hook(p, 'Stop'))
    assert texts(daemon) == ['Before observed voice.', 'During observed voice.', 'After observed voice.']
    assert [i.text for i in daemon._stream(KEY).queue._items] == [
        'Before observed voice.', 'After observed voice.']


def test_native_voice_does_not_suppress_claude_or_other_native_session(daemon, tmp_path):
    from test_daemon_prose import _prose
    p = rollout(tmp_path)
    append(p, line(started()) + line(voice_context()))
    daemon._handle_message_guarded(hook(p))
    daemon.handle_message(dict(type='session_start', agent='claude', session=SID))
    daemon.handle_message(dict(_prose(SID, 'Claude CLI still speaks.', 0, True), agent='claude'))
    other_sid = '44444444-4444-4444-8444-444444444444'
    other = tmp_path / 'other.jsonl'
    other.write_bytes(line(dict(type='session_meta', payload=dict(id=other_sid))))
    envelope = hook(other, turn=TURN2)
    envelope['payload']['session_id'] = other_sid
    assert daemon._handle_message_guarded(envelope) == {'ok': True}
    append(other, line(native_response('Other native text.', turn=TURN2)))
    envelope = dict(envelope, event='Stop', attachment=capture(other))
    daemon._handle_message_guarded(envelope)
    append(p, line(native_response('This native voice stays quiet.')))
    daemon._handle_message_guarded(hook(p, 'Stop'))
    assert texts(daemon) == ['This native voice stays quiet.']
    assert list(daemon._stream(KEY).queue._items) == []
    assert [i.text for i in daemon._stream(SID).queue._items if i.forward] == ['Claude CLI still speaks.']
    assert [i.text for i in daemon._stream('codex:' + other_sid).queue._items] == ['Other native text.']


def test_native_voice_preserves_permission_choice_plan_and_completion_semantics(daemon, tmp_path):
    from test_codex_adapter import QUESTIONS
    p = rollout(tmp_path)
    append(p, line(started()) + line(voice_context()))
    daemon._handle_message_guarded(hook(p))
    daemon._handle_message_guarded(hook(p, 'PreToolUse', tool_name='request_user_input',
        tool_input={'questions': QUESTIONS}, tool_use_id='voice-question'))
    assert daemon._stream(KEY).options is not None
    assert any(i.is_decision for i in daemon._stream(KEY).queue._items)
    pending = daemon.codex.submit_hook(hook(p, 'PermissionRequest',
        tool_name='send_message_to_thread', tool_input={}))['pending']
    assert pending is daemon._pending_decisions[KEY]
    assert any('send_message_to_thread' in i.text for i in daemon._stream(KEY).queue._items)
    append(p, line(native_response('<proposed_plan>Keep the plan.</proposed_plan>',
        phase='final_answer')))
    daemon._handle_message_guarded(hook(p, 'Stop'))
    assert any('Keep the plan.' in i.text for i in daemon._stream(KEY).queue._items)
    assert daemon._stream(KEY).options is None
    assert daemon.speaker.earcons.count('turn_done') == 1


@pytest.fixture
def daemon():
    d, *_ = make_daemon(foreground=None)
    yield d
    coordinator = getattr(d, 'codex', None)
    if coordinator:
        coordinator.stop(); coordinator.join()


def test_appended_native_text_and_stop_pair_exactly_once(daemon, tmp_path):
    p = rollout(tmp_path)
    daemon._handle_message_guarded(hook(p))
    append(p, line(text_record('Commentary arrived.')))
    wait_for(lambda: 'Commentary arrived.' in texts(daemon))
    append(p, line(text_record('Final arrived.', item='final', phase='final_answer')))
    daemon._handle_message_guarded(hook(p, 'Stop', last_assistant_message='Final arrived.'))
    assert texts(daemon) == ['Commentary arrived.', 'Final arrived.']
    assert daemon.history.current_turn(KEY) == 1
    daemon._handle_message_guarded(hook(p, 'Stop', last_assistant_message='Final arrived.'))
    assert texts(daemon) == ['Commentary arrived.', 'Final arrived.']


def test_duplicate_submit_preserves_arrived_queue_and_turn(daemon, tmp_path):
    p = rollout(tmp_path)
    daemon._handle_message_guarded(hook(p))
    append(p, line(text_record('Arrived.')))
    wait_for(lambda: 'Arrived.' in texts(daemon))
    daemon._handle_message_guarded(hook(p))
    assert daemon.history.current_turn(KEY) == 1
    assert 'Arrived.' in [i.text for i in daemon._stream(KEY).queue._items]


def test_sessionstart_adopts_preboundary_turn_metadata_only(daemon, tmp_path):
    p = rollout(tmp_path)
    append(p, line(started()) + line(dict(type='turn_context', payload=dict(turn_id=TURN, model='gpt-6')))
           + line(text_record('Old excluded.')))
    envelope = hook(p, 'SessionStart')
    append(p, line(text_record('Fresh included.', item='fresh')))
    daemon._handle_message_guarded(envelope)
    wait_for(lambda: 'Fresh included.' in texts(daemon))
    assert texts(daemon) == ['Fresh included.']
    assert daemon.history.current_turn(KEY) == 1


def test_wrong_header_registers_from_the_hook_but_attaches_nothing(daemon, tmp_path):
    # Trim wave 2 (1g): the session's identity is the hook's validated session_id;
    # the header guards only the FILE, so nothing is read from it.
    p = rollout(tmp_path)
    p.write_bytes(line(dict(type='session_meta', payload=dict(id=TURN))))
    assert daemon._handle_message_guarded(hook(p)) == {'ok': False}
    assert KEY in daemon.sessions.session_ids()
    assert texts(daemon) == []
    assert daemon.codex.status_snapshot()['active'] == 0


def test_cancelled_permission_barrier_never_registers_ghost(daemon, tmp_path, monkeypatch):
    from sonari.daemon.codex_reader import RolloutReader
    p = rollout(tmp_path)
    daemon._handle_message_guarded(hook(p))
    entered, release = threading.Event(), threading.Event()
    original = RolloutReader.read
    def blocked(self, limit=None):
        entered.set(); release.wait(2)
        return original(self, limit)
    monkeypatch.setattr(RolloutReader, 'read', blocked)
    append(p, line(text_record('Barrier.')))
    result = []
    t = threading.Thread(target=lambda: result.append(daemon.codex.submit_hook(
        hook(p, 'PermissionRequest', tool_name='exec_command', tool_input={'command': 'true'}), timeout_s=.05)))
    t.start(); assert entered.wait(1); t.join(1)
    assert result == [{'decision': None}]
    assert daemon._lock.acquire(timeout=.1)
    daemon._lock.release()
    release.set()
    daemon._handle_message_guarded(hook(p, 'Stop'))
    assert KEY not in daemon._pending_decisions


def test_history_only_old_turn_keeps_assigned_order_and_new_turn(daemon, tmp_path):
    p = rollout(tmp_path)
    daemon._handle_message_guarded(hook(p))
    daemon._handle_message_guarded(hook(p, turn=TURN2))
    append(p, line(text_record('New.', turn=TURN2)) + line(text_record('Late old.', item='late')))
    daemon._handle_message_guarded(hook(p, 'Stop', turn=TURN2))
    assert daemon.history.turn_ids(KEY) == [1, 2]
    assert daemon.history.current_turn(KEY) == 2
    assert [(e.text, e.turn_id) for e in daemon.history._entries[KEY]] == [('New.', 2), ('Late old.', 1)]
    assert 'Late old.' not in [i.text for i in daemon._stream(KEY).queue._items]


@pytest.mark.parametrize('stop_audio', [True, False])
def test_interrupt_audio_policy_preserves_history_and_other_speech(daemon, tmp_path, stop_audio):
    p = rollout(tmp_path)
    daemon.codex.interrupt_audio = stop_audio
    daemon._handle_message_guarded(hook(p))
    append(p, line(text_record('Arrived.')))
    wait_for(lambda: 'Arrived.' in texts(daemon))
    daemon._enqueue('other', 'prose', 'Other survives.', False)
    daemon._handle_message_guarded(hook(p, 'Interrupt'))
    assert texts(daemon) == ['Arrived.']
    assert bool(daemon._stream(KEY).queue._items) is not stop_audio
    assert daemon._stream('other').queue._items[0].text == 'Other survives.'
    assert not daemon._stream(KEY).stopped


def test_unvalidated_outer_session_cannot_clear_restore_quarantine(daemon, tmp_path):
    p = rollout(tmp_path)
    daemon._handle_message_guarded(hook(p))
    data = daemon._snapshot_state()
    daemon.codex.stop(); daemon.codex.join()
    daemon._store.save(data)
    dst, *_ = make_daemon(foreground=None)
    dst._restore_state()
    assert dst.sessions.is_provisional(KEY)
    bad = hook(p); bad['session'] = KEY
    dst._handle_message_guarded(bad)
    assert dst.sessions.is_provisional(KEY)


def test_session_end_ack_removes_attachment_and_never_resurrects(daemon, tmp_path):
    p = rollout(tmp_path)
    assert daemon._handle_message_guarded(hook(p)) == {'ok': True}
    assert daemon._handle_message_guarded(hook(p, 'SessionEnd')) == {'ok': True}
    append(p, line(text_record('Must stay gone.')))
    daemon.codex._poll_one()
    assert KEY not in daemon.codex._attachments
    assert texts(daemon) == []


def test_existing_attachment_missing_capture_size_announces_from_the_hook_without_reading_moving_eof(daemon, tmp_path, monkeypatch):
    p = rollout(tmp_path)
    daemon._handle_message_guarded(hook(p))
    monkeypatch.setattr(daemon.codex, '_poll_one', lambda: None)
    cursor = daemon.codex.snapshot()[KEY]['reader']['cursor']
    append(p, line(text_record('Past the watermark.')))
    bad = hook(p, 'PermissionRequest', tool_name='exec_command', tool_input={})
    bad['attachment'].pop('size')
    reply = daemon.codex.submit_hook(bad)
    assert reply.get('__await_decision__') is True
    assert KEY in daemon._pending_decisions
    assert 'Past the watermark.' not in texts(daemon)
    assert daemon.codex.snapshot()[KEY]['reader']['cursor'] == cursor


def test_barrier_is_fair_even_with_same_session_successor_queued(daemon, tmp_path, monkeypatch):
    from dataclasses import replace
    from sonari.daemon.codex_reader import RolloutReader
    p = rollout(tmp_path)
    daemon._handle_message_guarded(hook(p))
    # Polling is parked so the queued hook, rather than the idle poll, owns this barrier.
    monkeypatch.setattr(daemon.codex, '_poll_one', lambda: None)
    with daemon._lock:
        a = daemon.codex._attachments[KEY]
        daemon.codex._attachments[KEY] = replace(a, reader=replace(a.reader, record_budget=1))
    append(p, b''.join(line(text_record(f'Line {i}.', item=str(i))) for i in range(12)))
    entered, release = threading.Event(), threading.Event()
    original = RolloutReader.read
    first = True
    def paused(self, limit=None):
        nonlocal first
        batch = original(self, limit)
        if self.native == SID and batch.records and first:
            first = False; entered.set(); release.wait(2)
        return batch
    monkeypatch.setattr(RolloutReader, 'read', paused)
    stop = threading.Thread(target=lambda: daemon.codex.submit_hook(hook(p, 'Stop')))
    stop.start(); assert entered.wait(1)
    successor = threading.Thread(target=lambda: daemon.codex.submit_hook(hook(p, turn=TURN2)))
    successor.start()
    wait_for(lambda: len(daemon.codex._jobs) == 1)
    other_id = '44444444-4444-4444-8444-444444444444'
    other = tmp_path / 'other.jsonl'
    other.write_bytes(line({'type': 'session_meta', 'payload': {'id': other_id}}))
    env = hook(other); env['payload']['session_id'] = other_id
    counts = []
    commit = daemon.codex._commit
    def observe(attachment, events, **kwargs):
        result = commit(attachment, events, **kwargs)
        if attachment.reader.native == other_id:
            counts.append(len(daemon.history._entries.get(KEY, [])))
        return result
    monkeypatch.setattr(daemon.codex, '_commit', observe)
    second = threading.Thread(target=lambda: daemon.codex.submit_hook(env))
    second.start(); wait_for(lambda: len(daemon.codex._jobs) == 2)
    release.set()
    second.join(1); stop.join(2); successor.join(2)
    assert counts and counts[0] < 12


def test_external_session_end_invalidates_inflight_capture(daemon, tmp_path, monkeypatch):
    from sonari.daemon.codex_reader import RolloutReader
    p = rollout(tmp_path)
    daemon._handle_message_guarded(hook(p))
    entered, release = threading.Event(), threading.Event()
    original = RolloutReader.read
    def paused(self, limit=None):
        batch = original(self, limit)
        if batch.records:
            entered.set(); release.wait(2)
        return batch
    monkeypatch.setattr(RolloutReader, 'read', paused)
    append(p, line(text_record('Must not resurrect.')))
    assert entered.wait(1)
    daemon._handle_message_guarded({'type': 'session_end', 'agent': 'codex', 'session': SID})
    release.set()
    daemon.codex.stop(); daemon.codex.join()
    assert texts(daemon) == []
    assert KEY not in daemon.codex._attachments


def test_permission_deadline_remains_bounded_during_slow_announcement(daemon, tmp_path, monkeypatch):
    from sonari.daemon.features import decisions
    p = rollout(tmp_path)
    daemon._handle_message_guarded(hook(p))
    entered, release = threading.Event(), threading.Event()
    announce = decisions._announce_decision
    def slow(*args, **kwargs):
        entered.set(); release.wait(2)
        return announce(*args, **kwargs)
    monkeypatch.setattr(decisions, '_announce_decision', slow)
    replies = []
    request = hook(p, 'PermissionRequest', tool_name='exec_command', tool_input={})
    t = threading.Thread(target=lambda: replies.append(daemon.codex.submit_hook(request, timeout_s=.05)))
    t.start(); assert entered.wait(1)
    t.join(.2)
    timely = not t.is_alive()
    release.set(); t.join(2)
    daemon._handle_message_guarded(hook(p, 'Stop'))
    assert not any(i.is_decision for i in daemon._stream(KEY).queue._items)
    assert timely, 'registration timeout blocked behind an external effect'
    assert replies == [{'decision': None}]
    assert KEY not in daemon._pending_decisions


def test_questions_keep_exact_call_ownership_and_interrupt_releases_permission(daemon, tmp_path):
    p = rollout(tmp_path)
    append(p, line(started()))
    daemon._handle_message_guarded(hook(p))
    question = {'questions': [{'id': 'target', 'header': 'Target', 'question': 'Which target?',
                 'options': [{'label': 'Mobile', 'description': 'Touch.'}]}]}
    daemon._handle_message_guarded(hook(p, 'PreToolUse', tool_name='request_user_input',
                                      tool_input=question, tool_use_id='q1'))
    first = daemon._stream(KEY).options
    assert 'None of the above' in first
    daemon._handle_message_guarded(hook(p, 'PreToolUse', tool_name='request_user_input',
                                      tool_input=question, tool_use_id='q2'))
    daemon._handle_message_guarded(hook(p, 'PostToolUse', tool_name='request_user_input', tool_use_id='q1'))
    assert daemon._stream(KEY).options == first
    sentinel = daemon.codex.submit_hook(hook(p, 'PermissionRequest', tool_name='exec_command', tool_input={}))
    pending = sentinel['pending']
    daemon._handle_message_guarded(hook(p, 'Interrupt'))
    assert daemon._stream(KEY).options is None
    assert pending['event'].is_set() and pending['behavior'] is None
    assert KEY not in daemon._pending_decisions


def test_apply_parse_failure_does_not_acknowledge_text_but_effect_failure_keeps_capture(daemon, tmp_path, monkeypatch):
    import sonari.daemon.codex as coordinator
    p = rollout(tmp_path)
    daemon._handle_message_guarded(hook(p))
    monkeypatch.setattr(daemon.codex, '_poll_one', lambda: None)
    cursor = daemon.codex.snapshot()[KEY]['reader']['cursor']
    append(p, line(text_record('Recover me.')))
    original = coordinator._prepared
    def fail(events):
        if any(e['kind'] == 'assistant_text' for e in events):
            raise ValueError('injected parse failure')
        return original(events)
    monkeypatch.setattr(coordinator, '_prepared', fail)
    assert daemon._handle_message_guarded(hook(p, 'Stop')) == {'ok': False}
    assert texts(daemon) == []
    assert daemon.codex.snapshot()[KEY]['reader']['cursor'] == cursor
    monkeypatch.setattr(coordinator, '_prepared', original)
    monkeypatch.setattr(daemon, '_buffer_prose', lambda *a: (_ for _ in ()).throw(RuntimeError('speaker unavailable')))
    assert daemon._handle_message_guarded(hook(p, 'Stop')) == {'ok': True}
    assert texts(daemon) == ['Recover me.']
    assert daemon.codex.snapshot()[KEY]['reader']['cursor'] == p.stat().st_size
    daemon._handle_message_guarded(hook(p, 'Stop'))
    assert texts(daemon) == ['Recover me.']


def test_permission_registration_publishes_exact_reply_before_returning_to_worker(daemon, tmp_path, monkeypatch):
    p = rollout(tmp_path)
    daemon._handle_message_guarded(hook(p))
    registered, release = threading.Event(), threading.Event()
    original = daemon.codex._register_permission
    def pause_after(job, key, pending):
        result = original(job, key, pending)
        registered.set(); release.wait(2)
        return result
    monkeypatch.setattr(daemon.codex, '_register_permission', pause_after)
    replies = []
    t = threading.Thread(target=lambda: replies.append(daemon.codex.submit_hook(
        hook(p, 'PermissionRequest', tool_name='exec_command', tool_input={}), timeout_s=.05)))
    t.start(); assert registered.wait(1); t.join(.2)
    release.set(); t.join(2)
    assert replies[0].get('__await_decision__') is True
    assert replies[0]['pending'] is daemon._pending_decisions[KEY]
    assert replies[0]['session'] == KEY


def test_unverified_foreign_record_cannot_bootstrap_native_turn(daemon, tmp_path):
    p = rollout(tmp_path)
    append(p, line(started()))
    daemon._handle_message_guarded(hook(p, 'SessionStart'))
    foreign = text_record('Foreign.'); foreign['payload']['thread_id'] = TURN2
    append(p, line(foreign))
    daemon._handle_message_guarded(hook(p, 'SessionStart'))
    assert daemon.history.current_turn(KEY) == 0
    assert texts(daemon) == []


def test_status_capture_degradation_is_separate_from_terminal_liveness(daemon, tmp_path):
    assert daemon.handle_message({'type': 'status'})['codex'] == {
        'degraded': False, 'attached': 0, 'active': 0}
    p = rollout(tmp_path)
    daemon._handle_message_guarded(hook(p))
    p.unlink()
    daemon.codex._poll_one()
    status = daemon.handle_message({'type': 'status'})['codex']
    assert status == {'degraded': True, 'attached': 1, 'active': 0}
    assert KEY in daemon.sessions.session_ids()


def test_native_plan_pair_and_null_stop_chime_once(daemon, tmp_path):
    p = rollout(tmp_path)
    append(p, line(started()))
    daemon._handle_message_guarded(hook(p))
    before = list(daemon.speaker.earcons)
    plan = {'type': 'event_msg', 'payload': {'type': 'item_completed', 'thread_id': SID,
            'turn_id': TURN, 'item': {'type': 'Plan', 'id': 'plan1', 'text': 'Build it.'}}}
    append(p, line(plan) + line(plan))
    daemon._handle_message_guarded(hook(p, 'Stop', last_assistant_message=None))
    entries = [e for e in daemon.history._entries[KEY] if e.kind == 'plan']
    assert len(entries) == 1
    assert daemon.speaker.earcons[len(before):].count('plan') == 1
    assert daemon.speaker.earcons[len(before):].count('turn_done') == 1


def test_history_bindings_outlive_mapper_window_while_history_retains_turn(daemon, tmp_path):
    from uuid import UUID
    p = rollout(tmp_path)
    for n in range(40):
        turn = str(UUID(int=n + 1))
        daemon._handle_message_guarded(hook(p, turn=turn))
        append(p, line(text_record(f'Turn {n}.', turn=turn, item=str(n))))
        daemon._handle_message_guarded(hook(p, 'Stop', turn=turn))
    first = str(UUID(int=1))
    assert first not in daemon.codex.snapshot()[KEY]['mapper']['turns']
    append(p, line(text_record('Retained old turn.', turn=first, item='late')))
    daemon._handle_message_guarded(hook(p, 'Stop', turn=str(UUID(int=40))))
    assert daemon.history._entries[KEY][-1].turn_id == 1
    assert daemon.history.current_turn(KEY) == 40
    assert daemon.history.turn_ids(KEY) == list(range(1, 41))


def test_session_end_removes_existing_attachment_even_when_capture_file_disappears(daemon, tmp_path):
    p = rollout(tmp_path)
    daemon._handle_message_guarded(hook(p))
    end = hook(p, 'SessionEnd')
    p.unlink()
    assert daemon._handle_message_guarded(end) == {'ok': True}
    assert KEY not in daemon.sessions.session_ids()
    assert KEY not in daemon.codex._attachments


def test_observed_truncation_degrades_and_rotation_recovers_at_hook_boundary(daemon, tmp_path):
    p = rollout(tmp_path)
    daemon._handle_message_guarded(hook(p))
    append(p, line(text_record('Kept history.')))
    daemon._handle_message_guarded(hook(p, 'SessionStart'))
    generation = daemon.codex._attachments[KEY].generation
    p.write_bytes(line({'type': 'session_meta', 'payload': {'id': SID}}))
    assert daemon._handle_message_guarded(hook(p, 'SessionStart')) == {'ok': False}
    assert daemon.codex.status_snapshot()['degraded'] is True
    assert texts(daemon) == ['Kept history.']
    replacement = tmp_path / 'replacement'
    replacement.write_bytes(line({'type': 'session_meta', 'payload': {'id': SID}})
                            + line(text_record('Rotation old excluded.', item='rot-old')))
    replacement.replace(p)
    envelope = hook(p, 'SessionStart')
    append(p, line(text_record('After rotation.', item='after-rotate')))
    assert daemon._handle_message_guarded(envelope) == {'ok': True}
    wait_for(lambda: 'After rotation.' in texts(daemon))
    assert texts(daemon) == ['Kept history.', 'After rotation.']
    assert daemon.codex._attachments[KEY].generation == generation + 1
    assert KEY in daemon.sessions.session_ids()


def test_file_event_never_clears_quarantine_on_an_active_attachment(daemon, tmp_path):
    p = rollout(tmp_path)
    daemon._handle_message_guarded(hook(p))
    daemon.sessions._provisional.add(KEY)
    append(p, line(text_record('Capture is not liveness.')))
    wait_for(lambda: 'Capture is not liveness.' in texts(daemon))
    assert daemon.sessions.is_provisional(KEY)


def test_shutdown_releases_captured_permission_and_lazy_worker(daemon, tmp_path):
    p = rollout(tmp_path)
    assert daemon.codex._thread is None
    daemon._handle_message_guarded(hook(p))
    sentinel = daemon.codex.submit_hook(hook(p, 'PermissionRequest', tool_name='exec_command', tool_input={}))
    worker = daemon.codex._thread
    daemon.codex.stop(); daemon.codex.join()
    assert not worker.is_alive()
    assert sentinel['pending']['event'].is_set()
    assert sentinel['pending']['behavior'] is None
    assert daemon.codex.submit_hook(hook(p)) == {'ok': False}


def test_initial_capture_failure_is_visible_and_successful_retry_clears_it(daemon, tmp_path):
    p = rollout(tmp_path)
    p.write_bytes(line({'type': 'session_meta', 'payload': {'id': TURN2}}))
    assert daemon._handle_message_guarded(hook(p)) == {'ok': False}
    assert daemon.codex.status_snapshot() == {'degraded': True, 'attached': 1, 'active': 0}
    p.write_bytes(line({'type': 'session_meta', 'payload': {'id': SID}}))
    assert daemon._handle_message_guarded(hook(p)) == {'ok': True}
    assert daemon.codex.status_snapshot() == {'degraded': False, 'attached': 1, 'active': 1}


def hook_without_stat(path, event='UserPromptSubmit', turn=TURN, **payload):
    """The envelope codex_envelope emits when its own stat of the transcript fails."""
    return dict(type='codex_hook', event=event,
                payload=dict(session_id=SID, turn_id=turn, cwd='/work/project', **payload),
                attachment=dict(transcript_path=str(path)))


def _break_capture(p, failure):
    """'missing': the hook's stale stat points at a vanished file (OSError inside RolloutReader);
    'header': the file names another session (CaptureError('session_header'))."""
    if failure == 'missing':
        p.unlink()
    else:
        p.write_bytes(line({'type': 'session_meta', 'payload': {'id': TURN2}}))


@pytest.mark.parametrize('failure', ['missing', 'header'])
def test_hook_carried_permission_speaks_and_answers_when_capture_fails(daemon, tmp_path, failure):
    p = rollout(tmp_path)
    submit = hook(p)                                   # the capture stats the VALID file ...
    _break_capture(p, failure)                         # ... then capture fails inside the real reader
    assert daemon._handle_message_guarded(submit) == {'ok': False}          # capture degraded: reply unchanged
    assert KEY in daemon.sessions.session_ids()                              # registered from the hook
    assert daemon.codex.status_snapshot() == {'degraded': True, 'attached': 1, 'active': 0}
    later = hook_without_stat if failure == 'missing' else hook               # a vanished file yields no watermark: CaptureError('capture_stat')
    replies = []
    t = threading.Thread(target=lambda: replies.append(daemon._handle_message_guarded(
        later(p, 'PermissionRequest', tool_name='exec_command', tool_input={'command': 'ls'}))))
    t.start()
    wait_for(lambda: KEY in daemon._pending_decisions)                       # the announcement is enqueued
    assert any(i.is_decision for i in daemon._stream(KEY).queue._items)
    daemon.sessions.focus(KEY)
    daemon.handle_message({'type': 'answer_permission', 'session': KEY, 'behavior': 'allow'})   # the native reply path
    t.join(2)
    assert replies == [{'decision': 'allow'}]


@pytest.mark.parametrize('failure', ['missing', 'header'])
def test_hook_carried_tool_and_stop_final_speak_when_capture_fails(daemon, tmp_path, failure):
    daemon.config['verbosity'] = 'everything'
    p = rollout(tmp_path)
    submit = hook(p)
    _break_capture(p, failure)
    daemon._handle_message_guarded(submit)
    daemon.sessions.focus('other')                     # the owner moves on; later hooks must not pull him back
    later = hook_without_stat if failure == 'missing' else hook
    daemon._handle_message_guarded(later(p, 'PreToolUse', tool_name='exec_command', tool_use_id='c1',
                                         tool_input={'command': 'git status'}))
    daemon._handle_message_guarded(later(p, 'Stop', last_assistant_message='Done.'))
    assert texts(daemon) == ['Run command', 'Done.']                         # hook payload, no transcript
    assert [i.text for i in daemon._stream(KEY).queue._items] == ['Run command', 'Done.']
    assert daemon.speaker.earcons.count('turn_done') == 1
    assert daemon.sessions.foreground() == 'other'     # registered once, not re-registered per hook


def test_expired_hook_only_job_registers_and_publishes_nothing(daemon, tmp_path):
    # red-probe: characterization — the hook-only path's only expiry gate is
    # _apply_hook's _valid check; deleting it fails this test.
    p = rollout(tmp_path)
    submit = hook(p)
    p.unlink()                                   # capture fails -> hook-only
    daemon.sessions.focus('other')
    replies = []
    daemon._lock.acquire()
    t = threading.Thread(target=lambda: replies.append(daemon.codex.submit_hook(submit, timeout_s=.05)))
    try:
        t.start(); t.join(.3)
    finally:
        daemon._lock.release()
    t.join(2)
    wait_for(lambda: daemon.codex._current_job is None and not daemon.codex._jobs)
    time.sleep(.1)
    assert replies == [{'ok': False}]
    assert KEY not in daemon.sessions.session_ids()
    assert daemon.codex.snapshot() == {}
    assert daemon.sessions.foreground() == 'other'


def test_timed_out_file_path_sessionstart_publishes_no_attachment(daemon, tmp_path, monkeypatch):
    # red-probe: characterization — the file path's first transaction checks
    # _valid before registering; deleting that check fails this test. (A zero
    # timeout would expire the job before _step runs and never reach the gate.)
    p = rollout(tmp_path)
    entered, release = threading.Event(), threading.Event()
    step = daemon.codex._step
    def paused(job):
        entered.set(); release.wait(2)
        return step(job)
    monkeypatch.setattr(daemon.codex, '_step', paused)
    replies = []
    t = threading.Thread(target=lambda: replies.append(
        daemon.codex.submit_hook(hook(p, 'SessionStart'), timeout_s=.05)))
    try:
        t.start(); assert entered.wait(1)
        t.join(1)
    finally:
        release.set()
    wait_for(lambda: daemon.codex._current_job is None and not daemon.codex._jobs)
    assert replies == [{'ok': False}]
    assert daemon.codex.snapshot() == {}
    assert KEY not in daemon.sessions.session_ids()


def test_capture_failed_mid_turn_first_hook_registers_once_and_speaks_nothing(daemon, tmp_path):
    # A daemon that never saw this session's Submit (e.g. restarted mid-turn) gets
    # a tool hook whose transcript is gone: the session joins the roster from the
    # hook's own identity, but no turn exists in the mapper, so nothing is spoken.
    p = rollout(tmp_path)
    _break_capture(p, 'missing')
    assert daemon._handle_message_guarded(hook_without_stat(
        p, 'PreToolUse', tool_name='exec_command', tool_use_id='c1', tool_input={'command': 'ls'})) == {'ok': False}
    assert KEY in daemon.sessions.session_ids()
    assert texts(daemon) == []
    assert daemon.codex.status_snapshot() == {'degraded': True, 'attached': 1, 'active': 0}


def test_restored_attachment_registers_once_from_a_hook_only_first_hook(daemon, tmp_path, monkeypatch):
    # After a restart the attachment is a restored candidate (inactive, status None).
    # If its transcript is unreadable on the first hook, the hook-only path must still
    # register it once (terminal identity, restore line); later hook-only hooks must not.
    monkeypatch.setattr(daemon.codex, '_poll_one', lambda: None)
    p = rollout(tmp_path)
    assert daemon.codex.submit_hook(hook(p)) == {'ok': True}
    daemon.codex._attachments = daemon.codex.restore_candidates(
        daemon.codex.snapshot(), daemon.sessions, daemon.history)
    assert daemon.sessions.identity(KEY) is None
    starts = []
    handle = daemon.handle_message
    def spy(msg):
        if msg.get('type') == 'session_start':
            starts.append(msg['session'])
        return handle(msg)
    monkeypatch.setattr(daemon, 'handle_message', spy)
    p.unlink()
    stop = hook_without_stat(p, 'Stop', last_assistant_message='Done.')
    stop['attachment']['tty'] = '/dev/ttys123'
    assert daemon.codex.submit_hook(stop) == {'ok': False}                  # capture degraded
    assert daemon.sessions.identity(KEY).tty == '/dev/ttys123'
    assert starts == [SID]
    daemon.codex.submit_hook(hook_without_stat(p, 'PreToolUse', tool_name='exec_command',
                                               tool_use_id='c1', tool_input={'command': 'ls'}))
    assert starts == [SID]                                                  # registered once


def test_hook_only_submit_seeds_the_new_turns_review_policy(daemon, tmp_path):
    # red-probe: characterization — a hook-only Submit seeds its turn's validated
    # metadata; replacing _hook_only's _seed_metadata call with `pass` fails this test.
    p = rollout(tmp_path)
    append(p, line(reviewer_context(turn=TURN2)))      # in the attach-time metadata window
    assert daemon._handle_message_guarded(hook(p)) == {'ok': True}
    assert any(r['payload'].get('turn_id') == TURN2
               for r in daemon.codex._attachments[KEY].reader.metadata)
    p.unlink()                                         # capture fails -> hook-only
    assert daemon.codex.submit_hook(hook_without_stat(p, turn=TURN2)) == {'ok': False}
    reply = daemon.codex.submit_hook(hook_without_stat(p, 'PermissionRequest', turn=TURN2,
                                                       tool_name='exec_command', tool_input={}))
    assert reply == {'decision': None}                 # the auto-reviewer owns it
    assert KEY not in daemon._pending_decisions


def test_degraded_attachment_recovers_turn_state_when_the_file_comes_back(daemon, tmp_path):
    p = rollout(tmp_path)
    submit = hook(p)
    _break_capture(p, 'missing')
    assert daemon._handle_message_guarded(submit) == {'ok': False}
    daemon._handle_message_guarded(hook_without_stat(p, 'Stop', last_assistant_message='Done.'))
    assert daemon.history.current_turn(KEY) == 1
    rollout(tmp_path)                                  # the file comes back (new inode, right header)
    assert daemon._handle_message_guarded(hook(p, 'SessionStart')) == {'ok': True}
    assert daemon.codex.status_snapshot()['active'] == 1
    assert daemon.history.current_turn(KEY) == 1       # the hook-only turn was retained, not re-allocated


def test_total_partial_buffer_pressure_degrades_without_advancing_cursor(daemon, tmp_path):
    p = rollout(tmp_path)
    daemon._handle_message_guarded(hook(p))
    daemon.codex.pending_buffer_cap = 16
    cursor = daemon.codex.snapshot()[KEY]['reader']['cursor']
    append(p, b'{"pending":"' + b'x' * 30)
    wait_for(lambda: daemon.codex.status_snapshot()['degraded'])
    assert daemon.codex.snapshot()[KEY]['reader']['cursor'] == cursor
    assert daemon.codex._attachments[KEY].reader.partial == b''
    assert texts(daemon) == []


def test_idle_reader_does_not_rewrite_persistent_state(daemon, tmp_path, monkeypatch):
    p = rollout(tmp_path)
    daemon._handle_message_guarded(hook(p))
    dirty = []
    monkeypatch.setattr(daemon._persistence, 'mark_dirty', lambda: dirty.append(True))
    daemon.codex._poll_one()
    assert dirty == []


def test_session_end_capture_stat_error_still_releases_known_native_session(daemon, tmp_path):
    p = rollout(tmp_path)
    daemon._handle_message_guarded(hook(p))
    envelope = hook(p, 'SessionEnd')
    for field in ('size', 'device', 'inode'):
        envelope['attachment'].pop(field)
    p.unlink()
    assert daemon._handle_message_guarded(envelope) == {'ok': True}
    assert KEY not in daemon.sessions.session_ids()


def test_daemon_stop_releases_native_permission_before_final_persistence(daemon, tmp_path):
    p = rollout(tmp_path)
    daemon._handle_message_guarded(hook(p))
    sentinel = daemon.codex.submit_hook(hook(p, 'PermissionRequest', tool_name='exec_command', tool_input={}))
    daemon.stop()
    assert sentinel['pending']['event'].is_set()
    assert daemon.codex.submit_hook(hook(p)) == {'ok': False}


@pytest.mark.parametrize('invalid_stat', [False, True])
def test_guarded_permission_deadline_includes_host_lock_wait(daemon, tmp_path, monkeypatch, invalid_stat):
    p = rollout(tmp_path)
    daemon._handle_message_guarded(hook(p))
    original = daemon.codex.submit_hook
    monkeypatch.setattr(daemon.codex, 'submit_hook', lambda envelope: original(envelope, timeout_s=.05))
    request = hook(p, 'PermissionRequest', tool_name='exec_command', tool_input={})
    if invalid_stat:
        request['attachment'].pop('size')
    replies = []
    daemon._lock.acquire()
    thread = threading.Thread(target=lambda: replies.append(daemon._handle_message_guarded(request)))
    try:
        thread.start(); thread.join(.2)
        timely = not thread.is_alive()
    finally:
        daemon._lock.release()
    # A valid follow-up is serialized after the expired job; no delayed ask may
    # appear once the transaction becomes available again.
    daemon.codex.submit_hook(hook(p, 'SessionStart'))
    ghost = KEY in daemon._pending_decisions
    daemon.codex.stop(); thread.join(2)
    assert timely, 'guarded entry blocked before its registration deadline started'
    assert replies == [{'decision': None}]
    assert not ghost


def test_session_end_publishes_ack_after_its_own_lifecycle_finishes(daemon, tmp_path, monkeypatch):
    p = rollout(tmp_path)
    assert daemon._handle_message_guarded(hook(p)) == {'ok': True}
    removed, release = threading.Event(), threading.Event()
    original = daemon.codex.remove_session
    def paused(key):
        original(key)
        removed.set(); release.wait(2)
    monkeypatch.setattr(daemon.codex, 'remove_session', paused)
    replies = []
    thread = threading.Thread(target=lambda: replies.append(daemon._handle_message_guarded(hook(p, 'SessionEnd'))))
    thread.start(); assert removed.wait(1)
    thread.join(.1)
    early = list(replies)
    release.set(); thread.join(2)
    assert early == [], 'SessionEnd completed its waiter before lifecycle returned'
    assert replies == [{'ok': True}]
    assert KEY not in daemon.codex._attachments


@pytest.mark.parametrize('field,value', [('agent', 'codex'), ('session', SID), ('event', 'Unknown')])
def test_ambiguous_or_unknown_native_envelope_never_registers(daemon, tmp_path, field, value):
    message = hook(rollout(tmp_path))
    message[field] = value
    assert daemon.codex.submit_hook(message) == {'ok': False}
    assert daemon.sessions.session_ids() == []


def test_submit_hook_accepts_an_envelope_without_an_auth_root(daemon, tmp_path):
    message = hook(rollout(tmp_path))
    message['attachment'].pop('codex_home', None)
    assert 'codex_home' not in message['attachment']
    assert daemon._handle_message_guarded(message) == {'ok': True}


def test_handle_message_never_routes_a_codex_hook_to_the_coordinator(daemon, tmp_path, monkeypatch):
    recorded = []
    monkeypatch.setattr(daemon.codex, 'submit_hook', lambda envelope, *a, **k: recorded.append(envelope))
    with daemon._state.transaction():
        result = daemon.handle_message(hook(rollout(tmp_path)))
    assert result is None
    assert recorded == []
    assert not hasattr(daemon, '_apply_codex_message')


def test_native_lifecycle_without_turn(daemon, tmp_path):
    p = rollout(tmp_path)
    message = hook(p, 'SessionStart'); message['payload'].pop('turn_id')
    assert daemon.codex.submit_hook(message) == {'ok': True}
    message = hook(p, 'SessionEnd'); message['payload'].pop('turn_id')
    assert daemon.codex.submit_hook(message) == {'ok': True}
    assert daemon.sessions.session_ids() == []


def test_native_terminal_identity_and_folder_are_registered_at_hook_boundary(daemon, tmp_path):
    from sonari.sessions import Identity
    message = hook(rollout(tmp_path))
    message['attachment'].update(term_program='iTerm.app', tty='/dev/ttys123', iterm_session_id='native-pane')
    assert daemon.codex.submit_hook(message) == {'ok': True}
    assert daemon.sessions.folder(KEY) == 'project'
    assert daemon.sessions.identity(KEY) == Identity('iTerm.app', '/dev/ttys123', 'native-pane')


@pytest.mark.parametrize('verbosity', ['quiet', 'normal', 'everything'])
def test_native_tool_history_and_forward_speech_follow_verbosity(daemon, tmp_path, verbosity):
    daemon.config.update({'verbosity': verbosity})
    p = rollout(tmp_path)
    daemon.codex.submit_hook(hook(p))
    daemon.codex.submit_hook(hook(p, 'PreToolUse', tool_name='exec_command',
        tool_input={'command': 'git status'}, tool_use_id='tool1'))
    entries = list(daemon.history._entries[KEY])
    assert len(entries) == 1 and entries[0].kind == 'tool'
    assert entries[0].text == 'Run command'
    queued = [i for i in daemon._stream(KEY).queue._items if i.text == entries[0].text]
    assert bool(queued) == (verbosity == 'everything')
    if queued:
        assert not queued[0].is_decision and queued[0].forward
        assert queued[0].kind == 'tool_announce'
    append(p, line(text_record('Native prose.')))
    daemon.codex.submit_hook(hook(p, 'Stop'))
    assert any(e.kind == 'prose' and e.text == 'Native prose.' for e in daemon.history._entries[KEY])
    assert ('Native prose.' in [i.text for i in daemon._stream(KEY).queue._items]) == (verbosity != 'quiet')


def test_post_tool_completion_clears_only_matching_native_question(daemon, tmp_path):
    p = rollout(tmp_path); append(p, line(started()))
    daemon.codex.submit_hook(hook(p))
    question = {'questions': [{'id': 'target', 'header': 'Target', 'question': 'Which target?',
        'options': [{'label': 'Mobile', 'description': 'Touch.'}]}]}
    daemon.codex.submit_hook(hook(p, 'PreToolUse', tool_name='request_user_input', tool_input=question, tool_use_id='q'))
    assert daemon._stream(KEY).options
    daemon.codex.submit_hook(hook(p, 'SessionStart'))
    assert daemon._stream(KEY).options
    assert daemon.codex.submit_hook(hook(p, 'PostToolUse', tool_name='request_user_input', tool_use_id='q')) == {'ok': True}
    assert daemon._stream(KEY).options is None


def test_native_permission_replacement_releases_exact_previous_waiter(daemon, tmp_path):
    p = rollout(tmp_path); daemon.codex.submit_hook(hook(p))
    first = daemon.codex.submit_hook(hook(p, 'PermissionRequest', tool_name='exec_command', tool_input={'command': 'pwd'}))
    second = daemon.codex.submit_hook(hook(p, 'PermissionRequest', tool_name='exec_command', tool_input={'command': 'git status'}))
    assert first['pending']['event'].is_set() and first['pending']['behavior'] is None
    assert second['session'] == KEY and second['pending'] is daemon._pending_decisions[KEY]
    assert not second['pending']['event'].is_set()
    assert second['pending']['text'] == 'exec_command: Run command'


@pytest.mark.parametrize('current_session,speaker_session,expected', [(KEY, 'other', True), ('other', KEY, True), ('other', 'other', False)])
def test_native_submit_cancels_only_speech_owned_by_current_session(daemon, tmp_path, current_session, speaker_session, expected):
    from types import SimpleNamespace
    p = rollout(tmp_path); daemon.codex.submit_hook(hook(p))
    daemon.sessions.register('other')
    daemon.sessions.set_speaker(speaker_session)
    daemon._current_item = SimpleNamespace(session=current_session)
    before = daemon.speaker.cancels
    daemon.codex.submit_hook(hook(p, turn=TURN2))
    assert (daemon.speaker.cancels > before) is expected
    daemon._current_item = None


@pytest.mark.parametrize('stop_audio,current_session,expected', [(True, KEY, True), (True, 'other', False), (False, KEY, False)])
def test_native_interrupt_policy_applies_to_current_speech(daemon, tmp_path, stop_audio, current_session, expected):
    from types import SimpleNamespace
    p = rollout(tmp_path); daemon.codex.submit_hook(hook(p))
    daemon.codex.interrupt_audio = stop_audio
    daemon._current_item = SimpleNamespace(session=current_session)
    before = daemon.speaker.cancels
    daemon.codex.submit_hook(hook(p, 'Interrupt'))
    assert (daemon.speaker.cancels > before) is expected
    daemon._current_item = None


def test_native_submit_ack_is_opt_in_and_does_not_repeat_for_duplicates(daemon, tmp_path):
    p = rollout(tmp_path)
    daemon.config.update({'submit_ack_enabled': True})
    daemon.codex.submit_hook(hook(p))
    assert daemon.speaker.earcons.count('submit_ack') == 1
    daemon.codex.submit_hook(hook(p))
    assert daemon.speaker.earcons.count('submit_ack') == 1


def test_coordinator_attachment_snapshots_are_immutable(daemon, tmp_path):
    from dataclasses import FrozenInstanceError
    p = rollout(tmp_path); daemon.codex.submit_hook(hook(p))
    with pytest.raises(FrozenInstanceError):
        daemon.codex._attachments[KEY].active = False


def test_default_global_partial_buffer_cap_spans_sessions(daemon, tmp_path, monkeypatch):
    from uuid import UUID
    monkeypatch.setattr(daemon.codex, '_poll_one', lambda: None)
    for n in range(5):
        native = str(UUID(int=n + 1))
        p = tmp_path / f'{n}.jsonl'
        p.write_bytes(line({'type': 'session_meta', 'payload': {'id': native}}))
        message = hook(p); message['payload']['session_id'] = native
        assert daemon.codex.submit_hook(message) == {'ok': True}
        append(p, b'x' * (1048576 if n < 4 else 1))
        message = hook(p, 'SessionStart'); message['payload']['session_id'] = native
        assert daemon.codex.submit_hook(message) == {'ok': n < 4}
    assert daemon.codex.status_snapshot()['degraded']


def test_default_hook_queue_capacity_rejects_next_waiter_without_losing_accepted_jobs(daemon, tmp_path, monkeypatch):
    p = rollout(tmp_path)
    entered, release = threading.Event(), threading.Event()
    step = daemon.codex._step
    def paused(job):
        entered.set(); release.wait(3)
        return step(job)
    monkeypatch.setattr(daemon.codex, '_step', paused)
    replies = []
    threads = [threading.Thread(target=lambda: replies.append(daemon.codex.submit_hook(hook(p)))) for _ in range(65)]
    try:
        threads[0].start(); assert entered.wait(1)
        for t in threads[1:]: t.start()
        wait_for(lambda: len(daemon.codex._jobs) >= 64)
        assert daemon.codex.submit_hook(hook(p), timeout_s=.1) == {'ok': False}
        assert len(daemon.codex._jobs) == 64
    finally:
        release.set()
        for t in threads:
            if t.ident is not None: t.join(3)
    assert replies == [{'ok': True}] * 65


def test_coordinator_stop_terminates_worker_and_retains_inactive_context(daemon, tmp_path):
    p = rollout(tmp_path); daemon.codex.submit_hook(hook(p))
    daemon.codex.stop(); daemon.codex.join(.2)
    assert not daemon.codex._thread.is_alive()
    assert daemon.codex.status_snapshot()['active'] == 0
    assert KEY in daemon.codex._attachments
    assert daemon.codex.submit_hook(hook(p)) == {'ok': False}


def test_fresh_native_start_and_unpunctuated_text_are_captured_in_one_batch(daemon, tmp_path, monkeypatch):
    p = rollout(tmp_path)
    daemon.codex.submit_hook(hook(p, 'SessionStart'))
    monkeypatch.setattr(daemon.codex, '_poll_one', lambda: None)
    append(p, line(started()) + line(text_record('Unpunctuated tail')))
    assert daemon.codex.submit_hook(hook(p, 'Stop')) == {'ok': True}
    assert texts(daemon) == ['Unpunctuated tail']
    assert daemon.history.current_turn(KEY) == 1
    assert any(i.text == 'Unpunctuated tail' for i in daemon._stream(KEY).queue._items)


def test_history_stage_failure_after_one_record_preserves_preexisting_history(daemon, tmp_path, monkeypatch):
    from sonari.history import SessionHistory
    p = rollout(tmp_path); daemon.codex.submit_hook(hook(p))
    append(p, line(text_record('Already committed.')))
    daemon.codex.submit_hook(hook(p, 'SessionStart'))
    monkeypatch.setattr(daemon.codex, '_poll_one', lambda: None)
    previous = daemon.codex.snapshot()[KEY]['reader']['cursor']
    append(p, line(text_record('Candidate only.', item='candidate')) + line(text_record('Reject batch.', item='reject')))
    original = SessionHistory.record
    def record(self, session, kind, text):
        if text == 'Reject batch.':
            raise RuntimeError('rejected staging')
        return original(self, session, kind, text)
    monkeypatch.setattr(SessionHistory, 'record', record)
    start = time.monotonic()
    assert daemon.codex.submit_hook(hook(p, 'Stop'), timeout_s=.5) == {'ok': False}
    assert time.monotonic() - start < .2, 'failed apply kept retrying the same batch'
    assert daemon.codex.status_snapshot()['degraded']
    assert texts(daemon) == ['Already committed.']
    assert daemon.codex.snapshot()[KEY]['reader']['cursor'] == previous
    monkeypatch.setattr(SessionHistory, 'record', original)
    assert daemon.codex.submit_hook(hook(p, 'Stop')) == {'ok': True}
    assert texts(daemon) == ['Already committed.', 'Candidate only.', 'Reject batch.']


@pytest.mark.parametrize('count', [2, 3])
def test_idle_polling_visits_every_native_attachment(daemon, tmp_path, monkeypatch, count):
    from uuid import UUID
    poll = daemon.codex._poll_one
    monkeypatch.setattr(daemon.codex, '_poll_one', lambda: None)
    keys = []
    for n in range(count):
        native = str(UUID(int=n + 1)); keys.append('codex:' + native)
        p = tmp_path / f'{n}.jsonl'
        p.write_bytes(line({'type': 'session_meta', 'payload': {'id': native}}))
        message = hook(p); message['payload']['session_id'] = native
        daemon.codex.submit_hook(message)
        record = text_record(f'From session {n}.'); record['payload']['thread_id'] = native
        append(p, line(record))
    for _ in range(count): poll()
    assert [daemon.history._entries[k][0].text for k in keys] == [f'From session {n}.' for n in range(count)]


def test_external_end_cancels_current_hook_before_file_barrier_returns(daemon, tmp_path, monkeypatch):
    from sonari.daemon.codex_reader import RolloutReader
    p = rollout(tmp_path); daemon.codex.submit_hook(hook(p))
    monkeypatch.setattr(daemon.codex, '_poll_one', lambda: None)
    original = RolloutReader.read
    entered, release = threading.Event(), threading.Event()
    def paused(self, limit=None):
        entered.set(); release.wait(2)
        return original(self, limit)
    monkeypatch.setattr(RolloutReader, 'read', paused)
    replies = []
    request = threading.Thread(target=lambda: replies.append(daemon.codex.submit_hook(hook(p, 'SessionStart'))))
    request.start(); assert entered.wait(1)
    try:
        daemon._handle_message_guarded({'type': 'session_end', 'agent': 'codex', 'session': SID})
        request.join(.2)
        timely = not request.is_alive()
    finally:
        release.set(); request.join(2)
    wait_for(lambda: daemon.codex._current_job is None)
    daemon.codex.stop(); daemon.codex.join()
    assert timely and replies == [{'ok': False}]
    assert KEY not in daemon.sessions.session_ids()
    assert KEY not in daemon.codex._attachments


def test_constructor_interrupt_audio_policy_controls_native_speech(daemon, tmp_path):
    from sonari.daemon.codex import CodexCoordinator
    from types import SimpleNamespace
    daemon.codex = CodexCoordinator(daemon, interrupt_audio=True)
    p = rollout(tmp_path); daemon.codex.submit_hook(hook(p))
    daemon._current_item = SimpleNamespace(session=KEY)
    before = daemon.speaker.cancels
    daemon.codex.submit_hook(hook(p, 'Interrupt'))
    assert daemon.speaker.cancels > before
    daemon._current_item = None


def test_permission_at_exact_deadline_cannot_publish_a_pending_decision(daemon, tmp_path, monkeypatch):
    from types import SimpleNamespace
    from sonari.daemon import codex
    from sonari.daemon.codex_reader import RolloutReader
    p = rollout(tmp_path); daemon.codex.submit_hook(hook(p))
    monkeypatch.setattr(daemon.codex, '_poll_one', lambda: None)
    clock = [10.0]
    monkeypatch.setattr(codex, 'time', SimpleNamespace(monotonic=lambda: clock[0]))
    original = RolloutReader.read
    entered, release = threading.Event(), threading.Event()
    def paused(self, limit=None):
        entered.set(); release.wait(2)
        return original(self, limit)
    monkeypatch.setattr(RolloutReader, 'read', paused)
    replies = []
    message = hook(p, 'PermissionRequest', tool_name='exec_command', tool_input={})
    waiter = threading.Thread(target=lambda: replies.append(daemon.codex.submit_hook(message, timeout_s=1)))
    waiter.start(); assert entered.wait(1)
    clock[0] = 11.0
    release.set(); waiter.join(2)
    assert replies == [{'decision': None}]
    assert KEY not in daemon._pending_decisions


def test_default_native_hook_budget_bounds_a_stalled_capture(daemon, tmp_path, monkeypatch):
    from sonari.daemon.codex_reader import RolloutReader
    p = rollout(tmp_path); daemon.codex.submit_hook(hook(p))
    monkeypatch.setattr(daemon.codex, '_poll_one', lambda: None)
    original = RolloutReader.read
    release = threading.Event()
    def paused(self, limit=None):
        release.wait(4)
        return original(self, limit)
    monkeypatch.setattr(RolloutReader, 'read', paused)
    start = time.monotonic()
    try:
        assert daemon.codex.submit_hook(hook(p, 'PermissionRequest', tool_name='exec_command', tool_input={})) == {'decision': None}
        elapsed = time.monotonic() - start
    finally:
        release.set()
    assert elapsed < 2.3, 'default native hook exceeded its two-second capture budget'


def test_completed_turn_late_output_stays_historical_with_native_plan_wording(daemon, tmp_path, monkeypatch):
    from sonari.daemon.features.decisions import ADVISORY_SUFFIX
    p = rollout(tmp_path); append(p, line(started()))
    daemon.codex.submit_hook(hook(p))
    monkeypatch.setattr(daemon.codex, '_poll_one', lambda: None)
    plan = {'type': 'event_msg', 'payload': {'type': 'item_completed', 'thread_id': SID,
        'turn_id': TURN, 'item': {'type': 'Plan', 'id': 'plan', 'text': 'Build it.'}}}
    append(p, line(plan))
    assert daemon.codex.submit_hook(hook(p, 'Stop')) == {'ok': True}
    expected = ('Plan ready. Build it. Native options: implement; clear context and implement; '
        'stay in Plan mode. The native picker may have closed since this advisory.') + ADVISORY_SUFFIX
    assert [e.text for e in daemon.history._entries[KEY]] == [expected]
    assert any(i.text == expected and i.forward for i in daemon._stream(KEY).queue._items)
    daemon._stream(KEY).queue.clear()
    plan['payload']['item'].update(id='late-plan', text='Later revision.')
    append(p, line(text_record('Late current-turn prose.', item='late')) + line(plan))
    assert daemon.codex.submit_hook(hook(p, 'SessionStart')) == {'ok': True}
    assert [(e.kind, e.turn_id) for e in daemon.history._entries[KEY]] == [('plan', 1), ('prose', 1), ('plan', 1)]
    assert 'Later revision.' in daemon.history._entries[KEY][-1].text
    assert not daemon._stream(KEY).queue._items


def test_empty_paragraphs_do_not_drop_later_native_output_or_earlier_speech(daemon, tmp_path, monkeypatch):
    p = rollout(tmp_path); daemon.codex.submit_hook(hook(p))
    monkeypatch.setattr(daemon.codex, '_poll_one', lambda: None)
    append(p, line(text_record('\n\nFirst.\n\n\n\nSecond.')))
    assert daemon.codex.submit_hook(hook(p, 'Stop')) == {'ok': True}
    assert texts(daemon) == ['First.', 'Second.']
    assert [i.text for i in daemon._stream(KEY).queue._items] == ['First.', 'Second.']


def test_idle_worker_does_not_spin_when_no_hooks_or_file_changes(daemon, tmp_path, monkeypatch):
    calls = []
    poll = daemon.codex._poll_one
    def counted():
        calls.append(time.monotonic())
        return poll()
    monkeypatch.setattr(daemon.codex, '_poll_one', counted)
    daemon.codex.submit_hook(hook(rollout(tmp_path)))
    calls.clear()
    time.sleep(.1)
    assert len(calls) < 20, 'idle worker repeatedly polls without yielding'


@pytest.mark.parametrize('how', ['session_end', 'degraded'])
def test_worker_sleeps_without_an_active_attachment_wakes_on_a_hook_and_stops_promptly(daemon, tmp_path, monkeypatch, how):
    calls = []
    poll = daemon.codex._poll_one
    monkeypatch.setattr(daemon.codex, '_poll_one', lambda: calls.append(time.monotonic()) or poll())
    p = rollout(tmp_path)
    assert daemon._handle_message_guarded(hook(p)) == {'ok': True}
    if how == 'session_end':
        assert daemon._handle_message_guarded(hook(p, 'SessionEnd')) == {'ok': True}
    else:
        p.write_bytes(line({'type': 'session_meta', 'payload': {'id': TURN2}}))  # header mismatch -> inactive
        assert daemon._handle_message_guarded(hook(p, 'SessionStart')) == {'ok': False}
    time.sleep(.05); calls.clear()  # the reply lands BEFORE the post-job poll: let that one tick settle
    time.sleep(.2)
    assert calls == [], 'the worker polled with nothing attached'
    if how == 'degraded':
        p.write_bytes(line({'type': 'session_meta', 'payload': {'id': SID}}))
    assert daemon._handle_message_guarded(hook(p, turn=TURN2)) == {'ok': True}  # a hook wakes it (an unwoken worker times out at 2 s -> {'ok': False})
    wait_for(lambda: calls)  # the reply lands before the post-job poll: never a bare assert here
    # Back to the SLEEPING state, then stop from inside the UNTIMED wait: this is the
    # phase that dies (join times out) if stop() ever stops notifying under _condition.
    assert daemon._handle_message_guarded(hook(p, 'SessionEnd', turn=TURN2)) == {'ok': True}
    time.sleep(.05); calls.clear()
    time.sleep(.1)
    assert calls == [], 'the worker did not return to its untimed sleep'
    daemon.codex.stop(); daemon.codex.join(.5)
    assert not daemon.codex._thread.is_alive(), 'stop() did not wake the untimed wait'


def test_queued_submit_waits_for_earlier_same_session_capture_without_per_batch_delay(daemon, tmp_path, monkeypatch):
    from dataclasses import replace
    from sonari.daemon.codex_reader import RolloutReader
    p = rollout(tmp_path); daemon.codex.submit_hook(hook(p))
    monkeypatch.setattr(daemon.codex, '_poll_one', lambda: None)
    a = daemon.codex._attachments[KEY]
    daemon.codex._attachments[KEY] = replace(a, reader=replace(a.reader, record_budget=1))
    append(p, b''.join(line(text_record(f'Row {i}.', item=str(i))) for i in range(128)))
    entered, release = threading.Event(), threading.Event()
    read = RolloutReader.read
    def paused(self, limit=None):
        if self.scan == a.reader.scan and limit != self.scan:
            entered.set(); release.wait(2)
        return read(self, limit)
    monkeypatch.setattr(RolloutReader, 'read', paused)
    counts = []
    commit = daemon.codex._commit
    def observed(attachment, events, **kw):
        if any(e['kind'] == 'turn_start' and e['turn_id'] == TURN2 for e in events):
            counts.append(len(daemon.history._entries.get(KEY, [])))
        return commit(attachment, events, **kw)
    monkeypatch.setattr(daemon.codex, '_commit', observed)
    replies = []
    first = threading.Thread(target=lambda: replies.append(daemon.codex.submit_hook(hook(p, 'Stop'), timeout_s=1)))
    second = threading.Thread(target=lambda: replies.append(daemon.codex.submit_hook(hook(p, turn=TURN2), timeout_s=1)))
    try:
        first.start(); assert entered.wait(1)
        second.start(); wait_for(lambda: bool(daemon.codex._jobs))
    finally:
        release.set(); first.join(2)
        if second.ident is not None: second.join(2)
    assert replies == [{'ok': True}, {'ok': True}]
    assert counts == [128]


def test_unknown_session_end_finishes_without_capture_degradation(daemon, tmp_path):
    before = time.monotonic()
    assert daemon.codex.submit_hook(hook(rollout(tmp_path), 'SessionEnd'), timeout_s=.5) == {'ok': False}
    assert time.monotonic() - before < .2
    assert not daemon.codex.status_snapshot()['degraded']


def test_capture_time_stop_excludes_later_bytes_and_poll_recovers_them_silently(daemon, tmp_path, monkeypatch):
    poll = daemon.codex._poll_one
    monkeypatch.setattr(daemon.codex, '_poll_one', lambda: None)
    p = rollout(tmp_path); daemon.codex.submit_hook(hook(p))
    envelope = hook(p, 'Stop')
    append(p, line(text_record('After captured stop.')))
    assert daemon.codex.submit_hook(envelope) == {'ok': True}
    assert texts(daemon) == []
    poll()
    assert texts(daemon) == ['After captured stop.']
    assert not daemon._stream(KEY).queue._items


@pytest.mark.parametrize('idle', [False, True])
def test_malformed_record_diagnostic_keeps_valid_capture_active(daemon, tmp_path, monkeypatch, idle):
    p = rollout(tmp_path); daemon.codex.submit_hook(hook(p))
    poll = daemon.codex._poll_one
    monkeypatch.setattr(daemon.codex, '_poll_one', lambda: None)
    append(p, b'broken json\n' + line(text_record('Valid after malformed.')))
    if idle:
        poll()
    else:
        assert daemon.codex.submit_hook(hook(p, 'SessionStart')) == {'ok': True}
    assert texts(daemon) == ['Valid after malformed.']
    assert daemon.codex.status_snapshot()['degraded']
    assert daemon.codex.status_snapshot()['active'] == 1
    append(p, line(text_record('Still captured.', item='next')))
    poll()
    assert texts(daemon) == ['Valid after malformed.', 'Still captured.']


def test_repeated_sessionstart_refreshes_native_terminal_identity(daemon, tmp_path):
    p = rollout(tmp_path); daemon.codex.submit_hook(hook(p))
    message = hook(p, 'SessionStart'); message['attachment']['tty'] = '/dev/ttys123'
    assert daemon.codex.submit_hook(message) == {'ok': True}
    assert daemon.sessions.identity(KEY).tty == '/dev/ttys123'


def test_old_turn_permission_never_registers_or_degrades_current_turn(daemon, tmp_path):
    p = rollout(tmp_path); daemon.codex.submit_hook(hook(p))
    daemon.codex.submit_hook(hook(p, turn=TURN2))
    assert daemon.codex.submit_hook(hook(p, 'PermissionRequest', tool_name='exec_command', tool_input={})) == {'decision': None}
    assert KEY not in daemon._pending_decisions
    assert not daemon.codex.status_snapshot()['degraded']


@pytest.mark.parametrize('bootstrap', [False, True])
def test_unbound_output_does_not_hide_following_bound_output_or_diagnostic(daemon, tmp_path, monkeypatch, bootstrap):
    p = rollout(tmp_path)
    if bootstrap: append(p, line(started(TURN2)))
    monkeypatch.setattr(daemon.codex, '_poll_one', lambda: None)
    daemon.codex.submit_hook(hook(p, 'SessionStart'))
    content = line(text_record('Unbound.'))
    if not bootstrap: content += line(started(TURN2))
    append(p, content + line(text_record('Bound.', turn=TURN2, item='bound')))
    assert daemon.codex.submit_hook(hook(p, 'SessionStart')) == {'ok': True}
    assert texts(daemon) == ['Bound.']
    assert daemon.history.current_turn(KEY) == 1
    assert daemon.codex.status_snapshot()['degraded']


def test_preboundary_turn_bootstrap_preserves_arrived_control_cue(daemon, tmp_path, monkeypatch):
    p = rollout(tmp_path); append(p, line(started()))
    daemon.codex.submit_hook(hook(p, 'SessionStart'))
    monkeypatch.setattr(daemon.codex, '_poll_one', lambda: None)
    daemon._stream(KEY).queue.clear()
    daemon._enqueue(KEY, 'control', 'Preserve cue.', False)
    before = daemon.speaker.cancels
    append(p, line(text_record('Fresh bootstrap.')))
    assert daemon.codex.submit_hook(hook(p, 'SessionStart')) == {'ok': True}
    assert [i.text for i in daemon._stream(KEY).queue._items] == ['Preserve cue.', 'Fresh bootstrap.']
    assert daemon.speaker.cancels == before


@pytest.mark.parametrize('event,expected', [('PermissionRequest', {'decision': None}), ('SessionStart', {'ok': False})])
def test_guarded_native_coordinator_failure_returns_event_specific_fallback(daemon, tmp_path, monkeypatch, event, expected):
    def fail(*args, **kwargs):
        raise RuntimeError('capture unavailable')
    monkeypatch.setattr(daemon.codex, 'submit_hook', fail)
    assert daemon._handle_message_guarded(hook(rollout(tmp_path), event)) == expected


@pytest.mark.parametrize('size', [True, -1])
def test_existing_attachment_rejects_invalid_capture_watermark(daemon, tmp_path, size):
    p = rollout(tmp_path); daemon.codex.submit_hook(hook(p))
    message = hook(p, 'SessionStart'); message['attachment']['size'] = size
    assert daemon._handle_message_guarded(message) == {'ok': False}


def test_zero_capture_watermark_before_valid_header_is_observed(daemon, tmp_path):
    p = tmp_path / 'empty.jsonl'; p.touch()
    message = hook(p, 'SessionStart')
    append(p, line({'type': 'session_meta', 'payload': {'id': SID}}))
    assert daemon._handle_message_guarded(message) == {'ok': True}
    assert daemon.codex._attachments[KEY].reader.native == SID


def test_restored_backlog_stays_silent_across_multiple_capture_batches(daemon, tmp_path, monkeypatch):
    from dataclasses import replace
    p = rollout(tmp_path); daemon.codex.submit_hook(hook(p))
    monkeypatch.setattr(daemon.codex, '_poll_one', lambda: None)
    state = daemon.codex.snapshot()
    daemon.codex._attachments = daemon.codex.restore_candidates(state, daemon.sessions, daemon.history)
    a = daemon.codex._attachments[KEY]
    daemon.codex._attachments[KEY] = replace(a, reader=replace(a.reader, record_budget=1))
    append(p, b''.join(line(text_record(f'Recovered {i}.', item=str(i))) for i in range(3)))
    daemon._stream(KEY).queue.clear()
    assert daemon.codex.submit_hook(hook(p, 'PreToolUse', tool_name='exec_command', tool_input={})) == {'ok': True}
    assert texts(daemon)[:3] == ['Recovered 0.', 'Recovered 1.', 'Recovered 2.']
    assert not any(i.kind == 'prose' for i in daemon._stream(KEY).queue._items)


def test_attachment_restore_rejects_other_source_with_same_native_uuid(daemon, tmp_path):
    p = rollout(tmp_path); daemon.codex.submit_hook(hook(p))
    state = daemon.codex.snapshot()[KEY]
    key = daemon.sessions.bind_source('claude', SID)
    state['bindings'] = {}
    with pytest.raises(ValueError):
        daemon.codex.restore_candidates({key: state}, daemon.sessions, daemon.history)


def test_idle_read_returning_after_external_end_cannot_degrade_or_resurrect(daemon, tmp_path, monkeypatch):
    from sonari.daemon.codex_reader import RolloutReader
    p = rollout(tmp_path); daemon.codex.submit_hook(hook(p))
    poll = daemon.codex._poll_one
    monkeypatch.setattr(daemon.codex, '_poll_one', lambda: None)
    entered, release = threading.Event(), threading.Event()
    original = RolloutReader.read
    def paused(self, limit=None):
        entered.set(); release.wait(2)
        return original(self, limit)
    monkeypatch.setattr(RolloutReader, 'read', paused)
    append(p, line(text_record('Late poll.')))
    thread = threading.Thread(target=poll)
    try:
        thread.start(); assert entered.wait(1)
        daemon._handle_message_guarded({'type': 'session_end', 'agent': 'codex', 'session': SID})
    finally:
        release.set(); thread.join(2)
    assert not daemon.codex.status_snapshot()['degraded']
    assert KEY not in daemon.codex._attachments
    assert texts(daemon) == []


def test_duplicate_submit_preserves_fresher_native_plan_mode(daemon,tmp_path):
    path=rollout(tmp_path)
    append(path,line(started())+line({'type':'turn_context','payload':{
        'turn_id':TURN,'collaboration_mode':{'mode':'default'}}}))
    assert daemon._handle_message_guarded(hook(path)) == {'ok':True}
    append(path,line({'type':'turn_context','payload':{
        'turn_id':TURN,'collaboration_mode':{'mode':'plan'}}}))
    assert daemon._handle_message_guarded(hook(path)) == {'ok':True}
    question={'questions':[{'id':'target','header':'Target','question':'Which target?',
        'options':[{'label':'Mobile','description':'Touch.'}]}]}
    assert daemon._handle_message_guarded(hook(path,'PreToolUse',tool_name='request_user_input',
        tool_input=question,tool_use_id='q1')) == {'ok':True}
    assert 'Which target?' in daemon._stream(KEY).options
    assert daemon.history.current_turn(KEY) == 1


def test_active_replacement_stop_does_not_retake_idle_foreground(daemon,tmp_path,monkeypatch):
    path=rollout(tmp_path)
    assert daemon._handle_message_guarded(hook(path)) == {'ok':True}
    monkeypatch.setattr(daemon.codex,'_poll_one',lambda:None)
    daemon._stream(KEY).queue.clear()
    daemon.sessions.set_foreground('other',cwd='/work/other')
    assert daemon.sessions.foreground() == daemon.sessions.speaker() == 'other'
    directory=tmp_path/'replacement';directory.mkdir()
    replacement=rollout(directory);replacement.replace(path)
    assert daemon._handle_message_guarded(hook(path,'Stop')) == {'ok':True}
    assert daemon.sessions.foreground() == daemon.sessions.speaker() == 'other'


def test_sessionend_ack_is_published_before_following_idle_poll(daemon, tmp_path, monkeypatch):
    p = rollout(tmp_path)
    assert daemon.codex.submit_hook(hook(p)) == {'ok': True}
    release = threading.Event()
    def delayed_poll():
        if KEY not in daemon.sessions.session_ids():
            release.wait(.3)
    monkeypatch.setattr(daemon.codex, '_poll_one', delayed_poll)
    try:
        assert daemon.codex.submit_hook(hook(p, 'SessionEnd'), timeout_s=.1) == {'ok': True}
    finally:
        release.set()


def test_restored_backlog_completion_does_not_emit_live_turn_cue(daemon, tmp_path, monkeypatch):
    monkeypatch.setattr(daemon.codex, '_poll_one', lambda: None)
    p = rollout(tmp_path)
    assert daemon.codex.submit_hook(hook(p)) == {'ok': True}
    saved = daemon.codex.snapshot()
    daemon.codex._attachments = daemon.codex.restore_candidates(saved, daemon.sessions, daemon.history)
    append(p, line({'type': 'event_msg', 'payload': {'type': 'task_complete', 'turn_id': TURN}}))
    daemon.speaker.earcons.clear()
    assert daemon.codex.submit_hook(hook(p, 'SessionStart')) == {'ok': True}
    assert 'turn_done' not in daemon.speaker.earcons


@pytest.mark.parametrize('current_session', [KEY, 'other'])
def test_native_escape_default_cancels_only_its_session_speech(daemon, tmp_path, monkeypatch, current_session):
    monkeypatch.setattr(daemon.codex, '_poll_one', lambda: None)
    path = rollout(tmp_path)
    assert daemon._handle_message_guarded(hook(path)) == {'ok': True}
    append(path, line(text_record('First paragraph.\n\nSecond paragraph.')))
    assert daemon._handle_message_guarded(hook(path, 'SessionStart')) == {'ok': True}
    daemon._enqueue('other', 'prose', 'Other current.', False)
    daemon._enqueue('other', 'prose', 'Other queued.', False)
    daemon._current_item = daemon._stream(current_session).queue.pop_next()
    before = daemon.speaker.cancels
    other_queue = list(daemon._stream('other').queue._items)
    try:
        assert daemon._handle_message_guarded(hook(path, 'Interrupt')) == {'ok': True}
        assert not daemon._stream(KEY).queue._items
        assert (daemon.speaker.cancels > before) is (current_session == KEY)
        assert list(daemon._stream('other').queue._items) == other_queue
        assert texts(daemon) == ['First paragraph.', 'Second paragraph.']
        assert not daemon._stream(KEY).stopped
    finally:
        daemon._current_item = None


def reviewer_context(reviewer='auto_review', turn=TURN):
    return dict(type='turn_context', payload=dict(turn_id=turn, approvals_reviewer=reviewer))


@pytest.mark.parametrize('boundary', ['bootstrap', 'incremental'])
@pytest.mark.parametrize('voice', [True, False])
def test_native_auto_reviewer_abstains_without_wait_speech_or_expiry(daemon, tmp_path, monkeypatch, boundary, voice):
    p = rollout(tmp_path)
    monkeypatch.setattr(daemon.codex, '_poll_one', lambda: None)
    if boundary == 'bootstrap':
        append(p, line(started()) + line(reviewer_context()) + line(voice_context(voice)))
    daemon._handle_message_guarded(hook(p))
    if boundary == 'incremental':
        append(p, line(reviewer_context()) + line(voice_context(voice)))
    def forbidden_wait(*args, **kwargs):
        pytest.fail('automatic reviewer must receive hook abstention without a Sonari wait')
    monkeypatch.setattr(daemon, '_await_permission_decision', forbidden_wait)
    reply = daemon._handle_message_guarded(hook(p, 'PermissionRequest',
        tool_name='send_message_to_thread', tool_input={}))
    assert reply == {'decision': None}
    assert KEY not in daemon._pending_decisions
    assert not any(i.is_decision for i in daemon._stream(KEY).queue._items)
    assert not any(e.kind == 'permission' for e in daemon.history._entries.get(KEY, []))
    # Native can finish review/tool execution before the speech queue is drained.
    daemon._handle_message_guarded(hook(p, 'PostToolUse',
        tool_name='send_message_to_thread', tool_input={}, tool_response='Native approved.'))
    daemon._handle_message_guarded(hook(p, 'Stop'))
    while len(daemon._stream(KEY).queue): daemon._speak_loop_once()
    assert not any('send_message' in (s or '') for s in daemon.speaker.spoken)
    assert 'permission' not in daemon.speaker.earcons
    assert 'permission_expired' not in daemon.speaker.earcons


@pytest.mark.parametrize('reviewer', ['user', None, 'unknown', True, {}, []])
@pytest.mark.parametrize('behavior', ['allow', 'deny'])
def test_native_manual_or_unknown_reviewer_preserves_actionable_permission(daemon, tmp_path, reviewer, behavior):
    p = rollout(tmp_path)
    append(p, line(started()) + line(reviewer_context(reviewer)) + line(voice_context()))
    daemon._handle_message_guarded(hook(p))
    reply = daemon.codex.submit_hook(hook(p, 'PermissionRequest', tool_name='exec_command', tool_input={}))
    pending = reply['pending']
    assert pending is daemon._pending_decisions[KEY]
    assert any(i.is_decision for i in daemon._stream(KEY).queue._items)
    daemon.handle_message({'type': 'jump_decision', 'session': KEY})
    daemon.handle_message({'type': 'answer_permission', 'session': KEY, 'behavior': behavior})
    assert daemon._await_permission_decision(KEY, 0, pending=pending) == {'decision': behavior}


@pytest.mark.parametrize('new_reviewer', ['auto_review', 'user', None])
def test_native_reviewer_replacement_does_not_inherit_old_policy(daemon, tmp_path, monkeypatch, new_reviewer):
    monkeypatch.setattr(daemon.codex, '_poll_one', lambda: None)
    p = rollout(tmp_path); append(p, line(started()) + line(reviewer_context()))
    daemon.codex.submit_hook(hook(p))
    replacement = tmp_path / 'replacement.jsonl'
    replacement.write_bytes(line(dict(type='session_meta', payload=dict(id=SID))))
    if new_reviewer is not None:
        append(replacement, line(reviewer_context(new_reviewer)))
    replacement.replace(p)
    reply = daemon.codex.submit_hook(hook(p, 'PermissionRequest', tool_name='exec_command', tool_input={}))
    assert (reply == {'decision': None}) is (new_reviewer == 'auto_review')
    assert (KEY in daemon._pending_decisions) is (new_reviewer != 'auto_review')
