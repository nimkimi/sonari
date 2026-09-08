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
    context = daemon.codex.source_context(KEY)
    assert context.model == 'gpt-6'
    assert context.codex_home == str(p.parent)


def test_wrong_header_does_not_register_or_unquarantine(daemon, tmp_path):
    p = rollout(tmp_path)
    p.write_bytes(line(dict(type='session_meta', payload=dict(id=TURN))))
    assert daemon._handle_message_guarded(hook(p)) == {'ok': False}
    assert daemon.sessions.source(KEY).agent is None
    assert texts(daemon) == []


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
    assert daemon.codex.source_context(KEY) is None
    assert texts(daemon) == []


def test_existing_attachment_missing_capture_size_does_not_read_moving_eof(daemon, tmp_path):
    p = rollout(tmp_path)
    daemon._handle_message_guarded(hook(p))
    bad = hook(p, 'PermissionRequest', tool_name='exec_command', tool_input={})
    bad['attachment'].pop('size')
    assert daemon.codex.submit_hook(bad) == {'decision': None}
    assert KEY not in daemon._pending_decisions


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
    assert daemon.codex.source_context(KEY) is None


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
    assert daemon.codex.source_context(KEY) is None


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
    assert daemon.codex.status_snapshot() == {'degraded': True, 'attached': 0, 'active': 0}
    p.write_bytes(line({'type': 'session_meta', 'payload': {'id': SID}}))
    assert daemon._handle_message_guarded(hook(p)) == {'ok': True}
    assert daemon.codex.status_snapshot() == {'degraded': False, 'attached': 1, 'active': 1}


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
    assert daemon.codex.source_context(KEY) is None


def test_native_hook_models_populate_both_contexts_without_inventing_a_turn(daemon, tmp_path):
    p = rollout(tmp_path)
    start = hook(p, 'SessionStart', model='gpt-6-astra')
    start['payload'].pop('turn_id')
    assert daemon._handle_message_guarded(start) == {'ok': True}
    assert daemon.history.current_turn(KEY) == 0
    assert daemon.sessions.source(KEY).model == 'gpt-6-astra'
    assert daemon.codex.source_context(KEY).model == 'gpt-6-astra'
    assert daemon._handle_message_guarded(hook(p, model='gpt-6-astra')) == {'ok': True}
    assert daemon.sessions.source(KEY).model == daemon.codex.source_context(KEY).model == 'gpt-6-astra'
    daemon._handle_message_guarded(hook(p, 'Stop', model='future-unsupported-model'))
    assert daemon.sessions.source(KEY).model == daemon.codex.source_context(KEY).model == 'future-unsupported-model'


def test_current_turn_model_metadata_updates_both_contexts_and_old_turns_cannot_revert(daemon, tmp_path):
    p = rollout(tmp_path)
    append(p, line(started()) + line({'type': 'turn_context', 'payload': {
        'turn_id': TURN, 'model': 'gpt-6-astra'}}))
    daemon._handle_message_guarded(hook(p))
    assert daemon.sessions.source(KEY).model == daemon.codex.source_context(KEY).model == 'gpt-6-astra'
    daemon._handle_message_guarded(hook(p, turn=TURN2, model='current-model'))
    daemon._handle_message_guarded(hook(p, 'Stop', model='old-hook-model'))
    append(p, line({'type': 'turn_context', 'payload': {'turn_id': TURN, 'model': 'old-file-model'}}))
    daemon._handle_message_guarded(hook(p, 'SessionStart', turn=TURN2))
    assert daemon.sessions.source(KEY).model == daemon.codex.source_context(KEY).model == 'current-model'
    append(p, line({'type': 'turn_context', 'payload': {'turn_id': TURN2, 'model': 'new-file-model'}}))
    wait_for(lambda: daemon.sessions.source(KEY).model == 'new-file-model')
    assert daemon.codex.source_context(KEY).model == 'new-file-model'
    for empty in ('', '   ', None, '\ud800'):
        daemon._handle_message_guarded(hook(p, turn=TURN2, model=empty))
        assert daemon.sessions.source(KEY).model == daemon.codex.source_context(KEY).model == 'new-file-model'


def test_duplicate_submit_does_not_reseed_stale_bootstrap_model(daemon, tmp_path):
    p = rollout(tmp_path)
    append(p, line(started()) + line({'type': 'turn_context', 'payload': {
        'turn_id': TURN, 'model': 'bootstrap-model'}}))
    daemon._handle_message_guarded(hook(p))
    daemon._handle_message_guarded(hook(p, 'SessionStart', model='new-hook-model'))
    append(p, line(text_record('Keep the latest model.')))
    daemon._handle_message_guarded(hook(p, model=''))
    assert daemon.sessions.source(KEY).model == daemon.codex.source_context(KEY).model == 'new-hook-model'
    assert texts(daemon) == ['Keep the latest model.']


def test_no_observed_model_keeps_both_contexts_unknown(daemon, tmp_path):
    # red-probe: characterization — unknown sources already fail closed.
    p = rollout(tmp_path)
    daemon._handle_message_guarded(hook(p))
    assert daemon.sessions.source(KEY).model is None
    assert daemon.codex.source_context(KEY).model is None


def test_session_start_model_survives_older_bootstrap_metadata(daemon, tmp_path):
    p = rollout(tmp_path)
    append(p, line(started()) + line({'type': 'turn_context', 'payload': {
        'turn_id': TURN, 'model': 'older-file-model'}}))
    start = hook(p, 'SessionStart', model='newer-hook-model')
    start['payload'].pop('turn_id')
    daemon._handle_message_guarded(start)
    daemon._handle_message_guarded(hook(p))
    assert daemon.sessions.source(KEY).model == daemon.codex.source_context(KEY).model == 'newer-hook-model'


def test_model_and_capture_publish_together_after_history_staging(daemon, tmp_path, monkeypatch):
    from sonari.history import SessionHistory
    p = rollout(tmp_path)
    daemon._handle_message_guarded(hook(p, model='accepted-model'))
    captured_source = daemon.sessions.source(KEY)
    captured_context = daemon.codex.source_context(KEY)
    monkeypatch.setattr(daemon.codex, '_poll_one', lambda: None)
    cursor = daemon.codex.snapshot()[KEY]['reader']['cursor']
    append(p, line({'type': 'turn_context', 'payload': {
        'turn_id': TURN, 'model': 'file-model'}}) + line(text_record('Commit with the model.')))
    original = SessionHistory.record
    def fail(*args, **kwargs):
        raise ValueError('history staging rejected')
    monkeypatch.setattr(SessionHistory, 'record', fail)
    assert daemon._handle_message_guarded(hook(p, 'Stop', model='hook-model')) == {'ok': False}
    assert daemon.sessions.source(KEY).model == daemon.codex.source_context(KEY).model == 'accepted-model'
    assert daemon.codex.snapshot()[KEY]['reader']['cursor'] == cursor
    assert texts(daemon) == []
    monkeypatch.setattr(SessionHistory, 'record', original)
    assert daemon._handle_message_guarded(hook(p, 'Stop', model='hook-model')) == {'ok': True}
    assert daemon.sessions.source(KEY).model == daemon.codex.source_context(KEY).model == 'hook-model'
    assert texts(daemon) == ['Commit with the model.']
    assert captured_source.model == captured_context.model == 'accepted-model'


def test_new_attachment_bootstrap_model_replaces_previous_turn_model(daemon, tmp_path):
    p = rollout(tmp_path)
    assert daemon.codex.submit_hook(hook(p, model='previous-turn-model')) == {'ok': True}
    folder = tmp_path / 'replacement'; folder.mkdir()
    replacement = rollout(folder)
    append(replacement, line(started(TURN2)) + line({'type': 'turn_context', 'payload': {
        'turn_id': TURN2, 'model': 'current-turn-model'}}))
    replacement.replace(p)
    assert daemon.codex.submit_hook(hook(p, turn=TURN2)) == {'ok': True}
    assert daemon.sessions.source(KEY).model == daemon.codex.source_context(KEY).model == 'current-turn-model'


@pytest.mark.parametrize('previous_turn', [False, True])
@pytest.mark.parametrize('replacement', [False, True])
@pytest.mark.parametrize('hook_model', [None, 'latest-hook-model'])
def test_model_precedence_tracks_attachment_and_turn_provenance(daemon, tmp_path, previous_turn, replacement, hook_model):
    p = rollout(tmp_path)
    message = hook(p, 'UserPromptSubmit' if previous_turn else 'SessionStart', model='previous-model')
    if not previous_turn:
        message['payload'].pop('turn_id')
    assert daemon.codex.submit_hook(message) == {'ok': True}
    if replacement:
        folder = tmp_path / 'replacement'; folder.mkdir()
        fresh = rollout(folder)
    else:
        fresh = p
    append(fresh, line(started(TURN2)) + line({'type': 'turn_context', 'payload': {
        'turn_id': TURN2, 'model': 'new-turn-model'}}))
    if replacement:
        fresh.replace(p)
    assert daemon.codex.submit_hook(hook(p, turn=TURN2, model=hook_model)) == {'ok': True}
    assert daemon.sessions.source(KEY).model == daemon.codex.source_context(KEY).model == (hook_model or 'new-turn-model')


def test_pending_sessionstart_model_is_bound_to_its_supplied_turn(daemon, tmp_path):
    p = rollout(tmp_path)
    append(p, line(started(TURN2)) + line({'type': 'turn_context', 'payload': {
        'turn_id': TURN2, 'model': 'new-turn-model'}}))
    assert daemon.codex.submit_hook(hook(p, 'SessionStart', model='other-turn-model')) == {'ok': True}
    assert daemon.codex.submit_hook(hook(p, turn=TURN2)) == {'ok': True}
    assert daemon.sessions.source(KEY).model == daemon.codex.source_context(KEY).model == 'new-turn-model'


def test_timed_out_sessionstart_cannot_publish_pending_model_provenance(daemon, tmp_path, monkeypatch):
    from sonari.daemon.codex_reader import RolloutReader
    p = rollout(tmp_path)
    entered, release = threading.Event(), threading.Event()
    original = RolloutReader.read
    def paused(self, limit=None):
        entered.set(); release.wait(2)
        return original(self, limit)
    monkeypatch.setattr(RolloutReader, 'read', paused)
    replies = []
    message = hook(p, 'SessionStart', model='late-model'); message['payload'].pop('turn_id')
    waiter = threading.Thread(target=lambda: replies.append(daemon.codex.submit_hook(message, timeout_s=.05)))
    waiter.start(); assert entered.wait(1)
    waiter.join(.3)
    release.set(); waiter.join(2)
    daemon.codex.stop(); daemon.codex.join()
    assert replies == [{'ok': False}]
    assert daemon.codex.snapshot() == {}
    assert daemon.sessions.source(KEY).model is None


@pytest.mark.parametrize('hook_model', [None, 'hook-model'])
def test_same_turn_replacement_refreshes_model_without_repeating_submit(daemon, tmp_path, hook_model):
    p = rollout(tmp_path)
    assert daemon.codex.submit_hook(hook(p, model='previous-model')) == {'ok': True}
    append(p, line(text_record('Already arrived.')))
    assert daemon.codex.submit_hook(hook(p, 'SessionStart')) == {'ok': True}
    queued = list(daemon._stream(KEY).queue._items)
    folder = tmp_path / 'replacement'; folder.mkdir()
    fresh = rollout(folder)
    append(fresh, line(started()) + line({'type': 'turn_context', 'payload': {
        'turn_id': TURN, 'model': 'replacement-model'}}))
    fresh.replace(p)
    assert daemon.codex.submit_hook(hook(p, model=hook_model)) == {'ok': True}
    assert daemon.sessions.source(KEY).model == daemon.codex.source_context(KEY).model == (hook_model or 'replacement-model')
    assert texts(daemon) == ['Already arrived.']
    assert daemon.history.current_turn(KEY) == 1
    assert list(daemon._stream(KEY).queue._items) == queued
