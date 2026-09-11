"""Bounded, staged reads of one hook-named native rollout; never searches directories."""
from __future__ import annotations

from dataclasses import dataclass, replace
from copy import deepcopy
from sonari.adapters.codex import _uuid, _string
import json
import os
import stat

HEADER_CAP = 64 * 1024
METADATA_CAP = 256 * 1024
BYTE_BUDGET = 64 * 1024
RECORD_CAP = 1024 * 1024
RECORD_BUDGET = 128


class CaptureError(ValueError):
    pass


def _decode(raw):
    try:
        value = json.loads(raw.decode('utf-8'))
        return value if isinstance(value, dict) else None
    except (ValueError, UnicodeError, RecursionError):
        return None



def _metadata(obj):
    if not isinstance(obj, dict) or not isinstance(obj.get('payload'), dict):
        return None
    p = obj['payload']
    if not _uuid(p.get('turn_id')):
        return None
    clean = {'turn_id': p['turn_id']}
    if obj.get('type') == 'turn_context':
        if 'approvals_reviewer' in p:
            reviewer = p['approvals_reviewer']
            clean['approvals_reviewer'] = reviewer if reviewer in ('auto_review', 'user') else None
        if type(p.get('realtime_active')) is bool:
            clean['realtime_active'] = p['realtime_active']
        if _string(p.get('model')):
            clean['model'] = p['model']
        collaboration = p.get('collaboration_mode')
        if isinstance(collaboration, dict) and collaboration.get('mode') in ('plan', 'default'):
            clean['collaboration_mode'] = {'mode': collaboration['mode']}
    elif obj.get('type') == 'event_msg' and p.get('type') == 'task_started':
        clean['type'] = 'task_started'
        if p.get('collaboration_mode_kind') in ('plan', 'default'):
            clean['collaboration_mode_kind'] = p['collaboration_mode_kind']
    else:
        return None
    return {'type': obj['type'], 'payload': clean}

def _open(path, native, device, inode):
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
    f = os.fdopen(fd, 'rb')
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or (st.st_dev, st.st_ino) != (device, inode):
            raise CaptureError('file_identity')
        raw = f.readline(HEADER_CAP + 1)
        header = _decode(raw) if len(raw) <= HEADER_CAP and raw.endswith(b'\n') else None
        if not header or header.get('type') != 'session_meta' or not isinstance(header.get('payload'), dict) or header['payload'].get('id') != native:
            raise CaptureError('session_header')
        return f, st
    except BaseException:
        f.close()
        raise


@dataclass(frozen=True)
class ReadBatch:
    reader: RolloutReader
    records: list
    diagnostics: list
    reached: bool


@dataclass(frozen=True)
class RolloutReader:
    native: str
    path: str
    device: int
    inode: int
    cursor: int
    floor: int
    scan: int
    partial: bytes = b''
    skipping: bool = False
    oversized: bool = False
    metadata: tuple = ()
    byte_budget: int = BYTE_BUDGET
    record_cap: int = RECORD_CAP
    record_budget: int = RECORD_BUDGET

    @classmethod
    def attach(cls, native, capture, **budgets):
        path = capture.get('transcript_path')
        values = [capture.get(k) for k in ('size', 'device', 'inode')]
        if not isinstance(path, str) or not os.path.isabs(path) or any(type(v) is not int or v < 0 for v in values):
            raise CaptureError('capture_stat')
        size, device, inode = values
        f, st = _open(path, native, device, inode)
        with f:
            if st.st_size < size:
                raise CaptureError('file_truncated')
            start = max(0, size - METADATA_CAP)
            f.seek(start)
            suffix = f.read(size - start)
            # Only complete metadata records; no historical assistant replay.
            lines = suffix.split(b'\n')[:-1]
            if start and lines:
                lines.pop(0)
            metadata = []
            for raw in lines:
                obj = _metadata(_decode(raw))
                if obj:
                    metadata.append(obj)
            last = suffix.rfind(b'\n')
            cursor = start + last + 1 if last >= 0 else 0
            if os.stat(path).st_ino != inode:
                raise CaptureError('file_identity')
        return cls(native, path, device, inode, cursor, size, size,
                   skipping=cursor < size, metadata=tuple(metadata), **budgets)

    def read(self, limit=None):
        f, st = _open(self.path, self.native, self.device, self.inode)
        with f:
            required_size = max(self.scan, limit) if limit is not None else self.scan
            if st.st_size < required_size:
                raise CaptureError('file_truncated')
            end = st.st_size if limit is None else min(st.st_size, limit)
            f.seek(self.scan)
            data = f.read(max(0, min(self.byte_budget, end - self.scan)))
            after = os.stat(self.path)
            if (after.st_dev, after.st_ino) != (self.device, self.inode) or after.st_size < max(required_size, self.scan + len(data)):
                raise CaptureError('file_identity')
        cursor, scan, partial = self.cursor, self.scan, self.partial
        skipping, oversized = self.skipping, self.oversized
        records, diagnostics = [], []
        consumed = 0
        for segment in data.splitlines(keepends=True):
            # splitlines also splits CR; only LF commits a native JSONL record.
            consumed += len(segment)
            scan += len(segment)
            if not skipping and not oversized:
                partial += segment
                if len(partial) > self.record_cap:
                    partial = b''
                    oversized = True
            if not segment.endswith(b'\n'):
                continue
            if oversized:
                diagnostics.append('oversized_record')
            elif not skipping:
                obj = _decode(partial)
                if obj is None:
                    diagnostics.append('malformed_record')
                else:
                    records.append(obj)
            partial, skipping, oversized, cursor = b'', False, False, scan
            if len(records) + len(diagnostics) >= self.record_budget:
                break
        updated = replace(self, cursor=cursor, scan=scan, partial=partial,
                          skipping=skipping, oversized=oversized)
        return ReadBatch(updated, records, diagnostics, scan >= end)

    def to_state(self):
        return dict({k: getattr(self, k) for k in ('native', 'path', 'device', 'inode', 'cursor', 'floor')},
                    metadata=deepcopy(list(self.metadata)))

    @classmethod
    def from_state(cls, data):
        if not isinstance(data, dict) or set(data) != {'native', 'path', 'device', 'inode', 'cursor', 'floor', 'metadata'}:
            raise ValueError('invalid reader state')
        if not isinstance(data['path'], str) or not os.path.isabs(data['path']):
            raise ValueError('invalid reader path')
        if any(type(data[k]) is not int or data[k] < 0 for k in ('device', 'inode', 'cursor', 'floor')):
            raise ValueError('invalid reader offset')
        metadata = data['metadata']
        if (not isinstance(metadata, list) or sum(len(json.dumps(m, ensure_ascii=False, separators=(',', ':')).encode('utf-8')) + 1
                    for m in metadata) > METADATA_CAP
                or any(_metadata(m) != m for m in metadata) or not _uuid(data['native'])):
            raise ValueError('invalid reader metadata')
        scan = max(data['cursor'], data['floor'])
        return cls(**dict(data, metadata=tuple(deepcopy(metadata))), scan=scan,
                   skipping=data['cursor'] < data['floor'])
