"""Exact captured-file boundary, bounded incremental JSONL, and identity checks."""
import json
import pytest

SID = '11111111-1111-4111-8111-111111111111'
TURN = '22222222-2222-4222-8222-222222222222'


def line(record):
    return (json.dumps(record, ensure_ascii=False) + '\n').encode()


def rollout(tmp_path):
    path = tmp_path / 'rollout.jsonl'
    path.write_bytes(line({'type': 'session_meta', 'payload': {'id': SID}}))
    return path


def capture(path):
    st = path.stat()
    return dict(transcript_path=str(path), size=st.st_size, device=st.st_dev, inode=st.st_ino,
                codex_home=str(path.parent))


def reader(path, **kw):
    from sonari.daemon.codex_reader import RolloutReader
    return RolloutReader.attach(SID, capture(path), **kw)


def append(path, data):
    with path.open('ab') as f:
        f.write(data)


@pytest.mark.parametrize('flag', [True, False, None, 'true', 1, {}, []])
def test_native_voice_metadata_accepts_only_boolean_and_survives_restore(tmp_path, flag):
    # Nonboolean cases characterize the existing conservative sanitization.
    from sonari.daemon.codex_reader import RolloutReader
    path = rollout(tmp_path)
    append(path, line({'type': 'turn_context', 'payload': {
        'turn_id': TURN, 'realtime_active': flag, 'unrelated': 'discard'}}))
    r = reader(path)
    expected = {'turn_id': TURN}
    if type(flag) is bool:
        expected['realtime_active'] = flag
    assert r.metadata == ({'type': 'turn_context', 'payload': expected},)
    assert RolloutReader.from_state(r.to_state()).metadata == r.metadata


def test_capture_size_not_later_eof_and_metadata_only_bootstrap(tmp_path):
    from sonari.daemon.codex_reader import RolloutReader
    path = rollout(tmp_path)
    append(path, line({'type': 'turn_context', 'payload': {'turn_id': TURN, 'model': 'gpt-6'}}))
    cap = capture(path)
    append(path, line({'fresh': 'héllo 世界'}))
    r = RolloutReader.attach(SID, cap)
    assert r.metadata[-1]['payload']['model'] == 'gpt-6'
    batch = r.read()
    assert batch.records == [{'fresh': 'héllo 世界'}]
    assert r.cursor == cap['size']  # staged read, caller owns commit
    assert batch.reader.cursor == path.stat().st_size


def test_partial_utf8_and_fixed_watermark_do_not_consume_incomplete_line(tmp_path):
    path = rollout(tmp_path)
    r = reader(path, byte_budget=9)
    start = r.cursor
    data = line({'text': 'Æ 世界'})
    append(path, data[:-2])
    for _ in range(10):
        b = r.read(limit=path.stat().st_size)
        assert b.records == []
        r = b.reader
    assert r.cursor == start
    watermark = path.stat().st_size
    append(path, data[-2:] + line({'later': True}))
    assert r.read(limit=watermark).records == []
    records = []
    for _ in range(10):
        b = r.read(); r = b.reader; records += b.records
    assert records == [{'text': 'Æ 世界'}, {'later': True}]


def test_invalid_header_and_replaced_or_truncated_file_rejected(tmp_path):
    from sonari.daemon.codex_reader import CaptureError, RolloutReader
    path = rollout(tmp_path)
    cap = capture(path)
    with pytest.raises(CaptureError):
        RolloutReader.attach(TURN, cap)
    r = reader(path)
    path.unlink(); path.write_bytes(line({'type': 'session_meta', 'payload': {'id': SID}}))
    with pytest.raises(CaptureError):
        r.read()
    r = reader(path)
    path.write_bytes(b'')
    with pytest.raises(CaptureError):
        r.read()


def test_malformed_oversized_records_skip_at_boundary_with_bounded_memory(tmp_path):
    path = rollout(tmp_path)
    r = reader(path, byte_budget=16, record_cap=32)
    append(path, b'x' * 100 + b'\n{bad}\n' + line({'ok': 1}))
    records, diagnoses = [], []
    for _ in range(20):
        b = r.read(); r = b.reader
        assert len(r.partial) <= 32
        records += b.records; diagnoses += b.diagnostics
    assert records == [{'ok': 1}]
    assert diagnoses == ['oversized_record', 'malformed_record']
    assert r.cursor == path.stat().st_size


def test_capture_inside_old_line_never_backfills_its_tail(tmp_path):
    path = rollout(tmp_path)
    append(path, b'{"old":')
    r = reader(path)
    append(path, b'true}\n' + line({'new': True}))
    b = r.read()
    assert b.records == [{'new': True}]
    assert b.reader.cursor == path.stat().st_size


def test_bootstrap_metadata_survives_restore_without_file_io(tmp_path):
    from sonari.daemon.codex_reader import RolloutReader
    path = rollout(tmp_path)
    append(path, line({'type': 'turn_context', 'payload': {'turn_id': TURN, 'model': 'gpt-6'}}))
    r = reader(path)
    state = r.to_state()
    path.unlink()
    restored = RolloutReader.from_state(state)
    assert restored.metadata == r.metadata


def test_unicode_bootstrap_metadata_snapshot_uses_utf8_byte_budget(tmp_path, monkeypatch):
    from sonari.daemon import codex_reader
    monkeypatch.setattr(codex_reader, 'METADATA_CAP', 256)
    path = rollout(tmp_path)
    append(path, line({'type': 'turn_context', 'payload': {'turn_id': TURN, 'model': '界' * 30}}))
    r = reader(path)
    restored = codex_reader.RolloutReader.from_state(r.to_state())
    assert restored.metadata == r.metadata


@pytest.mark.parametrize('during_read', [False, True])
def test_future_capture_watermark_rejects_observed_shrink_above_cursor(tmp_path, monkeypatch, during_read):
    from sonari.daemon import codex_reader
    p = rollout(tmp_path)
    r = reader(p, byte_budget=len(line({'one': 1})))
    append(p, line({'one': 1}) + line({'two': 2}))
    watermark = capture(p)['size']
    shortened = p.read_bytes()[:-len(line({'two': 2}))]
    if during_read:
        original_stat = codex_reader.os.stat
        def shrink_then_stat(path, *args, **kwargs):
            p.write_bytes(shortened)
            return original_stat(path, *args, **kwargs)
        monkeypatch.setattr(codex_reader.os, 'stat', shrink_then_stat)
    else:
        p.write_bytes(shortened)
    with pytest.raises(codex_reader.CaptureError):
        r.read(limit=watermark)
    assert r.cursor < len(shortened) < watermark


def test_older_hook_watermark_does_not_rewind_committed_reader(tmp_path):
    p = rollout(tmp_path)
    r = reader(p)
    old = r.cursor
    append(p, line({'fresh': 1}))
    r = r.read().reader
    batch = r.read(limit=old)
    assert batch.records == [] and batch.reached
    assert batch.reader.cursor == r.cursor > old


def test_bootstrap_does_not_adopt_json_fragment_after_carriage_return(tmp_path):
    p = rollout(tmp_path)
    bad = {'type': 'turn_context', 'payload': {'turn_id': TURN, 'model': 'fragment-model'}}
    good = {'type': 'turn_context', 'payload': {'turn_id': TURN, 'model': 'complete-model'}}
    append(p, b'not-json\r' + line(bad) + line(good))
    assert reader(p).metadata == (good,)


@pytest.mark.parametrize('extra', [0, 1])
def test_native_header_size_limit_includes_final_newline(tmp_path, extra):
    from sonari.daemon.codex_reader import CaptureError
    p = rollout(tmp_path)
    header = p.read_bytes()
    p.write_bytes(header[:-1] + b' ' * (65536 + extra - len(header)) + b'\n')
    if extra:
        with pytest.raises(CaptureError):
            reader(p)
    else:
        assert reader(p).cursor == 65536


def test_default_read_slice_limits_bytes_and_counts_malformed_records(tmp_path):
    p = rollout(tmp_path)
    r = reader(p)
    append(p, b'x' * 65537)
    batch = r.read()
    assert batch.reader.scan - r.scan == 65536
    assert not batch.reached
    p = tmp_path / 'many.jsonl'
    p.write_bytes(line({'type': 'session_meta', 'payload': {'id': SID}}))
    r = reader(p)
    append(p, b'{bad}\n' * 128 + line({'next': True}))
    batch = r.read()
    assert len(batch.diagnostics) == 128 and batch.records == []
    assert not batch.reached
    assert batch.reader.read().records == [{'next': True}]


@pytest.mark.parametrize('extra', [0, 1])
def test_default_record_memory_limit_accepts_boundary_and_discards_larger(tmp_path, extra):
    p = rollout(tmp_path)
    r = reader(p, byte_budget=1048578)
    prefix = b'{"text":"'
    raw = prefix + b'x' * (1048576 + extra - len(prefix) - 3) + b'"}\n'
    append(p, raw)
    batch = r.read()
    assert batch.reached
    assert batch.reader.partial == b''
    assert len(batch.records) == (0 if extra else 1)
    assert bool(batch.diagnostics) is bool(extra)


@pytest.mark.parametrize('mode', ['plan', 'default'])
def test_bootstrap_retains_supported_modes_and_skips_malformed_records(tmp_path, mode):
    p = rollout(tmp_path)
    append(p, b'{bad}\n' + line({'type': 'turn_context', 'payload': {
        'turn_id': TURN, 'collaboration_mode': {'mode': mode}, 'model': 'native-model'}})
        + line({'type': 'event_msg', 'payload': {'type': 'task_started',
              'turn_id': TURN, 'collaboration_mode_kind': mode}}))
    assert reader(p).metadata == (
        {'type': 'turn_context', 'payload': {'turn_id': TURN,
         'model': 'native-model', 'collaboration_mode': {'mode': mode}}},
        {'type': 'event_msg', 'payload': {'type': 'task_started',
         'turn_id': TURN, 'collaboration_mode_kind': mode}})


def test_metadata_window_never_reads_past_capture_time(tmp_path):
    from sonari.daemon.codex_reader import RolloutReader
    p = rollout(tmp_path)
    old = line({'type': 'turn_context', 'payload': {'turn_id': TURN, 'model': 'old'}})
    append(p, old + b' ' * (262144 - len(old)) + b'\n')
    cap = capture(p)
    append(p, line({'type': 'turn_context', 'payload': {'turn_id': TURN, 'model': 'too-late'}}))
    r = RolloutReader.attach(SID, cap)
    assert r.metadata == ()
    assert r.read().records[-1]['payload']['model'] == 'too-late'


@pytest.mark.parametrize('extra', [0, 1])
def test_restored_metadata_byte_limit_accepts_exact_utf8_boundary(tmp_path, extra):
    from sonari.daemon.codex_reader import RolloutReader
    state = reader(rollout(tmp_path)).to_state()
    record = {'type': 'turn_context', 'payload': {'turn_id': TURN, 'model': 'x'}}
    size = len(json.dumps(record, ensure_ascii=False, separators=(',', ':')).encode()) + 1
    record['payload']['model'] += 'x' * (262144 + extra - size)
    state['metadata'] = [record]
    if extra:
        with pytest.raises(ValueError):
            RolloutReader.from_state(state)
    else:
        assert RolloutReader.from_state(state).metadata == (record,)


@pytest.mark.parametrize('change', [
    {'extra': 1}, {'path': 'relative.jsonl'}, {'cursor': -1}, {'floor': True},
    {'device': 1.5}, {'metadata': ()},
])
def test_restored_reader_rejects_invalid_shape_without_io(tmp_path, change):
    from sonari.daemon.codex_reader import RolloutReader
    state = reader(rollout(tmp_path)).to_state()
    state.update(change)
    with pytest.raises(ValueError):
        RolloutReader.from_state(state)


def test_zero_offsets_restore_and_snapshot_objects_are_immutable(tmp_path):
    from dataclasses import FrozenInstanceError
    from sonari.daemon.codex_reader import RolloutReader
    state = reader(rollout(tmp_path)).to_state()
    state.update(device=0, inode=0, cursor=0, floor=0)
    r = RolloutReader.from_state(state)
    assert r.scan == 0 and not r.skipping
    with pytest.raises(FrozenInstanceError):
        r.cursor = 1
    batch = reader(rollout(tmp_path)).read()
    with pytest.raises(FrozenInstanceError):
        batch.reached = False


def test_fifo_capture_rejects_promptly_without_waiting_for_writer(tmp_path):
    import os
    import threading
    from sonari.daemon.codex_reader import RolloutReader, CaptureError
    p = tmp_path / 'fifo'
    os.mkfifo(p)
    errors = []
    def attach_fifo():
        try:
            RolloutReader.attach(SID, capture(p))
        except Exception as exc:
            errors.append(exc)
    worker = threading.Thread(target=attach_fifo, daemon=True)
    worker.start(); worker.join(.2)
    blocked = worker.is_alive()
    if blocked:
        fd = os.open(p, os.O_WRONLY | os.O_NONBLOCK)
        os.close(fd)
        worker.join(1)
    assert not blocked, 'file capture waited for a FIFO writer'
    assert len(errors) == 1 and isinstance(errors[0], CaptureError)


@pytest.mark.parametrize('invalid', [
    {'type': 'event_msg', 'payload': {'type': 'task_complete', 'turn_id': TURN}},
    {'type': 'unrelated', 'payload': {'type': 'task_started', 'turn_id': TURN}},
])
def test_bootstrap_rejects_non_start_event_metadata(tmp_path, invalid):
    p = rollout(tmp_path); append(p, line(invalid))
    assert reader(p).metadata == ()


def test_capture_zero_watermark_remains_valid_after_header_arrives(tmp_path):
    from sonari.daemon.codex_reader import RolloutReader
    p = rollout(tmp_path); cap = capture(p); cap['size'] = 0
    r = RolloutReader.attach(SID, cap)
    assert r.cursor == r.floor == r.scan == 0
    assert r.read().records == [{'type': 'session_meta', 'payload': {'id': SID}}]


@pytest.mark.parametrize('field,value', [('size', -1), ('size', False), ('inode', 1.0), ('device', -1)])
def test_capture_stat_rejects_non_integer_or_negative_values(tmp_path, field, value):
    from sonari.daemon.codex_reader import RolloutReader, CaptureError
    p = rollout(tmp_path); cap = capture(p); cap[field] = value
    with pytest.raises(CaptureError):
        RolloutReader.attach(SID, cap)


def test_capture_requires_absolute_path_and_exact_device(tmp_path, monkeypatch):
    from sonari.daemon.codex_reader import RolloutReader, CaptureError
    p = rollout(tmp_path); cap = capture(p)
    monkeypatch.chdir(tmp_path)
    cap['transcript_path'] = p.name
    with pytest.raises(CaptureError):
        RolloutReader.attach(SID, cap)
    cap = capture(p); cap['device'] += 1
    with pytest.raises(CaptureError):
        RolloutReader.attach(SID, cap)


def test_zero_read_budget_at_fixed_watermark_never_observes_later_byte(tmp_path):
    p = rollout(tmp_path); r = reader(p)
    append(p, b'x')
    batch = r.read(limit=r.scan)
    assert batch.reader.scan == r.scan
    assert batch.reader.partial == b'' and batch.reached


def test_carriage_return_in_record_does_not_end_the_native_jsonl_line(tmp_path):
    p = rollout(tmp_path); r = reader(p)
    append(p, b'{\r"text":"kept"}\n' + line({'next': True}))
    batch = r.read()
    assert batch.records == [{'text': 'kept'}, {'next': True}]


def test_bootstrap_last_newline_at_first_window_byte_preserves_exact_cursor(tmp_path):
    path = rollout(tmp_path); boundary = path.stat().st_size
    append(path, b'x' * (262144 - 1))
    r = reader(path)
    assert r.cursor == boundary
    assert r.skipping and r.partial == b''


def test_ignored_preboundary_tail_does_not_consume_record_buffer_or_report_oversized(tmp_path):
    path = rollout(tmp_path); append(path, b'old unfinished')
    r = reader(path, record_cap=8)
    append(path, b'x' * 20 + b'\n' + b'{}\n')
    batch = r.read()
    assert batch.records == [{}]
    assert batch.diagnostics == []
    assert batch.reader.partial == b''


def test_oversized_partial_releases_all_record_buffer_bytes(tmp_path):
    path = rollout(tmp_path); r = reader(path, record_cap=1, byte_budget=1)
    append(path, b'xx')
    first = r.read(); second = first.reader.read()
    assert len(first.reader.partial) <= 1
    assert second.reader.oversized
    assert second.reader.partial == b''


def test_old_partial_record_longer_than_metadata_window_is_skipped(tmp_path):
    path = rollout(tmp_path)
    append(path, b'x' * (262144 + 100))
    r = reader(path)
    assert r.metadata == () and r.skipping
    assert r.floor == path.stat().st_size


@pytest.mark.parametrize('reviewer', ['auto_review', 'user', None, 'unknown', True, {}, []])
def test_native_permission_reviewer_metadata_is_bounded_and_validated(tmp_path, reviewer):
    from sonari.daemon.codex_reader import RolloutReader
    p = rollout(tmp_path)
    append(p, line({'type': 'turn_context', 'payload': {
        'turn_id': TURN, 'approvals_reviewer': reviewer, 'private': 'discard'}}))
    r = reader(p)
    expected = reviewer if reviewer in ('auto_review', 'user') else None
    assert r.metadata == ({'type': 'turn_context', 'payload': {
        'turn_id': TURN, 'approvals_reviewer': expected}},)
    assert RolloutReader.from_state(r.to_state()).metadata == r.metadata
