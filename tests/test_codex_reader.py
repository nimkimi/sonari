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
