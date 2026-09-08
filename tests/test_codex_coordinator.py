"""Native hooks plus real file worker through the daemon's guarded socket seam."""
import threading
import time
import pytest
from daemon_helpers import make_daemon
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
    daemon._handle_message_guarded(hook(p))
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
