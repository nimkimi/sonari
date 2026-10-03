"""One lazy daemon-owned native Codex rollout coordinator.

The condition protects scheduling/cancellation only. The host lock protects durable
attachments together with history. File reads and pure mapping never hold that lock.
The worker waits untimed while no attachment is active; submit_hook and stop notify it.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field, replace
import os
import threading
import time

from sonari.adapters.codex import CodexMapper, _uuid
from sonari.assembler import ProseAssembler, PARAGRAPH_BREAK
from sonari.daemon.codex_reader import RolloutReader, CaptureError
from sonari.history import SessionHistory
from sonari.protocol import MsgType

QUEUE_CAP = 64
HOOK_TIMEOUT = 2.0
POLL_INTERVAL = .025
PENDING_BUFFER_CAP = 4 * 1024 * 1024
EVENTS = {'SessionStart', 'UserPromptSubmit', 'Stop', 'Interrupt', 'PermissionRequest',
          'PreToolUse', 'PostToolUse', 'SessionEnd'}


@dataclass(frozen=True)
class Attachment:
    key: str
    reader: RolloutReader
    mapper: CodexMapper
    bindings: dict
    generation: int = 0
    active: bool = True
    question: str | None = None
    status: str | None = None


@dataclass
class HookJob:
    envelope: dict
    deadline: float
    done: threading.Event = field(default_factory=threading.Event)
    cancelled: bool = False
    reply: object = None
    attachment: Attachment | None = None
    activated: bool = False
    historical: bool = False
    ending: bool = False


def _prepared(events):
    """Validate/split completed prose before any host state can change."""
    out = []
    for event in events:
        event = dict(event)
        if event['kind'] == 'assistant_text':
            event['chunks'] = ProseAssembler().feed(event['text'], 0, True)
        out.append(event)
    return out


class CodexCoordinator:
    def __init__(self, host, *, interrupt_audio=True, queue_cap=QUEUE_CAP):
        self.host = host
        self.interrupt_audio = interrupt_audio
        self.queue_cap = queue_cap
        self.pending_buffer_cap = PENDING_BUFFER_CAP
        self._capture_errors = {}
        self._attachments = {}
        self._condition = threading.Condition()
        self._jobs = deque()
        self._thread = None
        self._stopping = False
        self._poll_index = 0
        self._last_native = None
        self._current_job = None

    def submit_hook(self, envelope, timeout_s=HOOK_TIMEOUT):
        deadline = time.monotonic() + max(0, timeout_s)
        payload = envelope.get('payload')
        capture = envelope.get('attachment')
        fallback = {'decision': None} if envelope.get('event') == 'PermissionRequest' else {'ok': False}
        if (envelope.get('type') != MsgType.CODEX_HOOK or envelope.get('event') not in EVENTS
                or not isinstance(payload, dict) or not _uuid(payload.get('session_id'))
                or not isinstance(capture, dict)
                or any(k in envelope for k in ('session', 'agent'))):
            return fallback
        if envelope['event'] not in ('SessionStart', 'SessionEnd') and not _uuid(payload.get('turn_id')):
            return fallback
        job = HookJob(envelope, deadline, reply=fallback)
        with self._condition:
            if self._stopping or len(self._jobs) >= self.queue_cap:
                return fallback
            self._jobs.append(job)
            if self._thread is None:
                self._thread = threading.Thread(target=self._run, name='sonari-codex', daemon=True)
                self._thread.start()
            self._condition.notify()
        job.done.wait(max(0, job.deadline - time.monotonic()))
        with self._condition:
            if not job.done.is_set():
                job.cancelled = True
                return fallback
            return job.reply

    def _valid(self, job):
        return not self._stopping and not job.cancelled and time.monotonic() < job.deadline

    def _find(self, native):
        return next((a for a in self._attachments.values() if a.reader.native == native), None)

    def _run(self):
        while True:
            with self._condition:
                if self._stopping:
                    return
                job = None
                if self._jobs:
                    index = next((i for i, candidate in enumerate(self._jobs)
                                  if candidate.envelope['payload']['session_id'] != self._last_native), 0)
                    job = self._jobs[index]
                    del self._jobs[index]
                    self._last_native = job.envelope['payload']['session_id']
                self._current_job = job
            if job is not None:
                finished = True
                try:
                    if self._valid(job):
                        finished = self._step(job)
                except (OSError, ValueError, TypeError):
                    self._degrade(job.envelope['payload']['session_id'], 'capture_error')
                except Exception:
                    self._degrade(job.envelope['payload']['session_id'], 'apply_error')
                with self._condition:
                    if not finished and self._valid(job):
                        # Rotate different sessions while preserving strict same-session order.
                        native = job.envelope['payload']['session_id']
                        index = next((i for i, queued in enumerate(self._jobs)
                                      if queued.envelope['payload']['session_id'] == native), len(self._jobs))
                        self._jobs.insert(index, job)
                    else:
                        job.done.set()
            with self._condition:
                self._current_job = None
            self._poll_one()
            with self.host._lock:
                attached = any(a.active for a in self._attachments.values())
            with self._condition:
                if not self._jobs and not self._stopping:
                    # Nothing attached: sleep until a hook or stop() notifies.
                    # Attached: the 25 ms poll (shape unchanged — an open owner question).
                    self._condition.wait(POLL_INTERVAL if attached else None)

    def _degrade(self, native, status):
        with self.host._lock:
            self._capture_errors[native] = status
            while len(self._capture_errors) > QUEUE_CAP:
                self._capture_errors.pop(next(iter(self._capture_errors)))
            old = self._find(native)
            if old:
                reader = RolloutReader.from_state(old.reader.to_state())
                self._attachments[old.key] = replace(old, reader=reader, status=status, active=False)

    def _step(self, job):
        envelope, host = job.envelope, self.host
        payload, event = envelope['payload'], envelope['event']
        native = payload['session_id']
        if event == 'SessionEnd':
            # A validated, already attached native session can depart after its file
            # disappears. SessionEnd follows the existing retention policy, not IO.
            with host._state.transaction():
                known = self._find(native)
                if known is None or not self._valid(job):
                    return True
                self._release_permission(known.key)
                job.ending = True
                host.handle_message({'type': MsgType.SESSION_END, 'agent': 'codex', 'session': native})
                job.reply = {'ok': True}
            return True
        try:
            attachment, batch, mapper, events = self._capture(job)
        except (OSError, CaptureError) as exc:
            # Capture failure must not silence what the hook itself carried. Three
            # shapes reach here: (i) a stale stat of a file that has since vanished
            # (os.open -> FileNotFoundError, an OSError); (ii) no watermark because
            # the file was already missing when the hook stat'ed it
            # (CaptureError('capture_stat')); (iii) a header naming another session,
            # a changed identity or a truncation (CaptureError).
            return self._hook_only(job, exc)
        staged = replace(attachment, reader=batch.reader, mapper=mapper,
                         status=batch.diagnostics[-1] if batch.diagnostics else attachment.status)
        prepared = _prepared(events)
        with host._state.transaction():
            if not self._valid(job):
                return True
            # Register (or re-activate) from the hook's own validated identity — the
            # header check guards only the FILE. File ingestion below bypasses this
            # live-activity chokepoint altogether.
            if attachment.key not in self._attachments or not self._attachments[attachment.key].active:
                msg = self._live_message(envelope, MsgType.SESSION_START)
                normalized = host._normalize_source(msg)
                staged = replace(staged, key=normalized['session'])
                self._safe(host.handle_message, msg)
            staged = self._commit(staged, prepared, historical=job.historical)
            job.attachment = staged
        if not batch.reached:
            return False
        mapper = CodexMapper.from_state(staged.mapper.to_state())
        events = mapper.hook(event, payload)
        if event == 'UserPromptSubmit' and any(e['kind'] == 'turn_start' for e in events):
            # Seed once, AFTER the authoritative native turn opens. A duplicate
            # Submit must not restore older capture-boundary metadata.
            self._seed_metadata(staged, mapper, payload['turn_id'])
        staged = replace(staged, mapper=mapper)
        if not self._apply_hook(job, staged, _prepared(events)):
            return True
        if event != 'PermissionRequest':
            job.reply = {'ok': True}
        return True

    def _capture(self, job):
        """Validate the hook's watermark, (re)open the rollout, read to it, map."""
        envelope, host = job.envelope, self.host
        payload, capture = envelope['payload'], envelope['attachment']
        native = payload['session_id']
        if any(type(capture.get(k)) is not int or capture[k] < 0 for k in ('size', 'device', 'inode')):
            raise CaptureError('capture_stat')
        if not job.activated:
            with host._lock:
                previous = self._find(native)
            identity = (capture.get('transcript_path'), capture.get('device'), capture.get('inode'))
            if previous and (previous.reader.path, previous.reader.device, previous.reader.inode) == identity:
                # Re-open/header validation happens off-lock even for a restored attachment.
                previous.reader.read(limit=previous.reader.scan)
                attachment = replace(previous, active=True, status=None)
                job.historical = not previous.active
            else:
                reader = RolloutReader.attach(native, capture)
                mapper = CodexMapper.from_state(previous.mapper.to_state()) if previous else CodexMapper(native)
                # A replaced attachment cannot donate its old review policy.
                mapper.record({'type': 'turn_context', 'payload': {
                    'turn_id': mapper.current_turn_id, 'approvals_reviewer': None}})
                # A replacement's validated current-turn context is newer than
                # the old attachment, even when Submit does not open a new turn.
                for record in reader.metadata:
                    if record['type'] == 'turn_context' and record['payload']['turn_id'] == mapper.current_turn_id:
                        mapper.record(record)
                attachment = Attachment('codex:' + native, reader, mapper,
                    dict(previous.bindings) if previous else {},
                    generation=previous.generation + 1 if previous else 0)
            job.attachment = attachment
            job.activated = True
        attachment = job.attachment
        # Every ordering-sensitive hook has the capture-time fixed watermark.
        batch = attachment.reader.read(limit=capture.get('size'))
        mapper, events = self._map_records(attachment, batch.records)
        return attachment, batch, mapper, events

    def _apply_hook(self, job, staged, events, *, register=False):
        """Publish one hook's mapped events. Shared by the file and hook-only paths.
        False when the job expired first: it then registers and publishes nothing."""
        envelope, host, event = job.envelope, self.host, job.envelope['event']
        with host._state.transaction():
            if not self._valid(job):
                return False
            existing = self._attachments.get(staged.key)
            if register and (existing is None or (not existing.active and existing.status is None)):
                # Hook-only: register once per unregistered session or restored
                # candidate (inactive, status None), from the hook's own validated
                # identity. A hook-only attachment is published with 'capture_error',
                # so later hooks skip this (gating on `active` alone would re-register
                # — and re-take the voice — on every hook). The published status
                # keeps `degraded` visible.
                msg = self._live_message(envelope, MsgType.SESSION_START)
                normalized = host._normalize_source(msg)
                staged = replace(staged, key=normalized['session'])
                self._safe(host.handle_message, msg)
            # The worker does not await a decision; this exact sentinel belongs
            # to the socket waiter. Cancellation and registration serialize here.
            if event in ('UserPromptSubmit', 'SessionStart'):
                self._safe(host.handle_message, self._live_message(envelope,
                    MsgType.SET_FOREGROUND if event == 'UserPromptSubmit' else MsgType.SESSION_START))
            else:
                host.sessions.clear_quarantine(staged.key)
            staged = self._commit(staged, events)
            if event == 'UserPromptSubmit':
                from sonari.daemon.features.prose import finish_prompt_reset
                self._safe(finish_prompt_reset, host, staged.key)
            if event == 'PermissionRequest' and any(e['kind'] == 'permission' for e in events):
                permission = next(e for e in events if e['kind'] == 'permission')
                msg = dict(type=MsgType.PERMISSION_REQUEST, session=staged.key,
                           tool=permission['tool'], summary=permission['summary'])
                from sonari.daemon.features.decisions import on_permission_request
                host._ctx.bind(msg)
                job.reply = on_permission_request(host._ctx, msg,
                    register=lambda pending: self._register_permission(job, staged.key, pending))
        return True

    def _hook_only(self, job, exc):
        """The rollout cannot be captured: speak what the hook itself carried.

        Finals (Stop), tool and permission announcements come from the payload;
        only rollout-only content (commentary, plans, questions) waits for the
        transcript. The degraded attachment is PUBLISHED (inactive) so the
        mapper's turn state survives from Submit to PermissionRequest/Stop, and a
        later readable hook recovers through the normal activation branches. The
        reply for a non-permission hook stays the fallback ("capture degraded")."""
        envelope, host = job.envelope, self.host
        payload, capture, event = envelope['payload'], envelope['attachment'], envelope['event']
        native = payload['session_id']
        with host._lock:
            previous = self._find(native)
        if previous:
            attachment = replace(previous, reader=RolloutReader.from_state(previous.reader.to_state()),
                                 status='capture_error', active=False)
        else:
            path = capture.get('transcript_path')
            if not isinstance(path, str) or not os.path.isabs(path):
                raise exc  # Nothing to anchor a placeholder to: degrade as before.
            size, device, inode = (capture[k] if type(capture.get(k)) is int and capture[k] >= 0 else 0
                                   for k in ('size', 'device', 'inode'))
            # A placeholder that opens nothing; a real file never has inode 0, so
            # zeros always take the fresh-attach branch once the file is readable.
            reader = RolloutReader(native, path, device, inode, size, size, size)
            attachment = Attachment('codex:' + native, reader, CodexMapper(native), {},
                                    status='capture_error', active=False)
        mapper = CodexMapper.from_state(attachment.mapper.to_state())
        events = mapper.hook(event, payload)
        if event == 'UserPromptSubmit' and any(e['kind'] == 'turn_start' for e in events):
            self._seed_metadata(attachment, mapper, payload['turn_id'])
        # Load-bearing: _commit publishes attachment.mapper as-is, so the Submit's
        # turn-open must ride on it for the next PermissionRequest to find.
        attachment = replace(attachment, mapper=mapper)
        self._apply_hook(job, attachment, _prepared(events), register=True)
        return True

    def _register_permission(self, job, key, pending):
        # Only bounded assignment under the cancellation lock; all rendering is
        # outside it, so a stalled effect cannot extend the socket deadline.
        with self._condition:
            if not self._valid(job):
                return False
            previous = self.host._pending_decisions.get(key)
            if previous is not None:
                previous['event'].set()
            self.host._pending_decisions[key] = pending
            job.reply = {'__await_decision__': True, 'session': key, 'pending': pending}
            job.done.set()
            return True

    @staticmethod
    def _live_message(envelope, kind):
        payload, capture = envelope['payload'], envelope['attachment']
        msg = dict(type=kind, agent='codex', session=payload['session_id'], cwd=payload.get('cwd'))
        msg.update({k: capture[k] for k in ('term_program', 'tty', 'iterm_session_id') if isinstance(capture.get(k), str)})
        return msg

    def _seed_metadata(self, attachment, mapper, turn):
        for record in attachment.reader.metadata:
            if record['payload'].get('turn_id') == turn:
                mapper.record(record)

    def _map_records(self, attachment, records):
        mapper = CodexMapper.from_state(attachment.mapper.to_state())
        events = []
        for record in records:
            if mapper.current_turn_id is None:
                probe = CodexMapper.from_state(mapper.to_state())
                proposed = probe.record(record)
                turn = next((event['turn_id'] for event in proposed
                             if event['kind'] in ('assistant_text', 'plan') and any(
                                 meta['payload'].get('turn_id') == event['turn_id']
                                 for meta in attachment.reader.metadata)), None)
                if turn is None:
                    mapper = probe
                    events += proposed
                    continue
                # Only mapper-validated fresh native output can adopt a pre-boundary
                # turn. A foreign/malformed record cannot invent a prompt.
                bootstrap = mapper.hook('UserPromptSubmit', {
                    'session_id': mapper.native_session_id, 'turn_id': turn})
                for event in bootstrap:
                    event['bootstrap'] = True
                events += bootstrap
                self._seed_metadata(attachment, mapper, turn)
            events += mapper.record(record)
        return mapper, events

    def _poll_one(self):
        with self._condition:
            blocked = {j.envelope['payload']['session_id'] for j in self._jobs}
            stopping = self._stopping
        if stopping:
            return
        with self.host._lock:
            active = [a for a in self._attachments.values() if a.active and a.reader.native not in blocked]
            if not active:
                return
            attachment = active[self._poll_index % len(active)]
            self._poll_index += 1
        try:
            batch = attachment.reader.read()
            if batch.reader.scan == attachment.reader.scan:
                return
            mapper, events = self._map_records(attachment, batch.records)
            prepared = _prepared(events)
            with self.host._state.transaction():
                if self._stopping or self._attachments.get(attachment.key) is not attachment:
                    return
                self._commit(replace(attachment, reader=batch.reader, mapper=mapper,
                    status=batch.diagnostics[-1] if batch.diagnostics else attachment.status), prepared)
        except Exception:
            self._degrade(attachment.reader.native, 'capture_error')

    @staticmethod
    def _safe(fn, *args, **kwargs):
        # Speech/terminal effects cannot undo an accepted history/cursor commit.
        try:
            return fn(*args, **kwargs)
        except Exception:
            return None

    def _release_permission(self, key):
        pd = self.host._pending_decisions.pop(key, None)
        if pd is not None:
            pd['event'].set()
            self._safe(self.host._expire_permission, key, pd)

    def _commit(self, attachment, events, *, historical=False):
        """Stage just this session's bounded history, then publish with its cursor.

        No external parsing, IO, or callbacks after publication may reject capture.
        Existing heard entries retain their identity; the live assembler is untouched.
        """
        host, key = self.host, attachment.key
        pending_bytes = len(attachment.reader.partial) + sum(
            len(a.reader.partial) for k, a in self._attachments.items() if k != key)
        if pending_bytes > self.pending_buffer_cap:
            raise CaptureError('pending_buffer_capacity')
        history = SessionHistory(cap=host.history._cap, clock=host.history._clock)
        for name in ('_entries', '_msg_id', '_message_serial', '_group_seq', '_turn_id'):
            source = getattr(host.history, name)
            if key in source:
                getattr(history, name)[key] = deque(source[key], maxlen=history._cap) if name == '_entries' else source[key]
        bindings = dict(attachment.bindings)
        effects = []
        question = attachment.question
        for event in events:
            kind, turn = event['kind'], event['turn_id']
            live = event['disposition'] == 'live' and not historical
            if kind == 'turn_start':
                if turn not in bindings:
                    history.start_turn(key)
                    history._entries.setdefault(key, deque(maxlen=history._cap))
                    bindings[turn] = history.current_turn(key)
                    effects.append(('start', not event.get('bootstrap') and not historical))
                continue
            ordinal = bindings.get(turn)
            if ordinal is None:
                attachment = replace(attachment, status='unbound_turn')
                continue
            if kind == 'assistant_text':
                groups = [[]]
                for chunk in event['chunks']:
                    if chunk is PARAGRAPH_BREAK:
                        groups.append([])
                    else:
                        groups[-1].append(chunk)
                for chunks in groups:
                    if not chunks:
                        continue
                    if live and ordinal == history.current_turn(key):
                        entries = [history.record(key, 'prose', c) for c in chunks]
                        history.end_message(key)
                        if not event.get('realtime_active', False):
                            effects += [('prose', e) for e in entries]
                    else:
                        history.insert_complete(key, ordinal, 'prose', chunks)
            elif kind in ('question', 'plan', 'tool'):
                from sonari.daemon.features.decisions import _choice_text, _plan_text, ADVISORY_SUFFIX
                if kind == 'question':
                    text = _choice_text(dict(event, native_codex=True)) + ADVISORY_SUFFIX
                    text_kind = 'choice'
                    if live:
                        question = event['call_id']
                elif kind == 'plan':
                    text = _plan_text(dict(event, native_codex=True)) + ADVISORY_SUFFIX
                    text_kind = 'plan'
                else:
                    text, text_kind = event['summary'], 'tool'
                if live and ordinal == history.current_turn(key):
                    entries = [history.record(key, text_kind, text)]
                    history.end_message(key)
                else:
                    entries = history.insert_complete(key, ordinal, text_kind, [text])
                if live:
                    effects.append((text_kind, entries[0]))
            elif kind == 'question_complete' and question == event['call_id']:
                question = None
                effects.append(('clear_question', None))
            elif kind in ('interruption', 'turn_complete') and live:
                effects.append((kind, None))
        retained = {e.turn_id for e in history._entries.get(key, [])}
        recent = attachment.mapper.to_state()['turns']
        bindings = {native: ordinal for native, ordinal in bindings.items() if native in recent or ordinal in retained}
        accepted = replace(attachment, bindings=bindings, question=question)
        # Publication is assignment-only, under the host transaction.
        for name in ('_entries', '_msg_id', '_message_serial', '_group_seq', '_turn_id'):
            target = getattr(host.history, name)
            if key in getattr(history, name):
                target[key] = getattr(history, name)[key]
        self._attachments[key] = accepted
        if accepted.status is None:
            self._capture_errors.pop(accepted.reader.native, None)
        host._persistence.mark_dirty()
        for kind, value in effects:
            self._safe(self._effect, key, kind, value)
        return accepted

    def _effect(self, key, kind, value):
        host, st = self.host, self.host._stream(key)
        if kind == 'start':
            self._release_permission(key)
            if value:
                host._drop_pending(st.queue.clear())
                cur = host._current_item
                if cur is not None and (cur.session == key or host.sessions.speaker() == key):
                    self._safe(host.speaker.cancel)
                st.reset_for_new_prompt()
                if host.config.get('submit_ack_enabled', False):
                    self._safe(host.cue, 'submit_ack')
        elif kind == 'prose':
            if host.config.get('verbosity') != 'quiet':
                host._buffer_prose(key, value.text, value)
        elif kind in ('choice', 'plan'):
            self._safe(host.cue, kind)
            from sonari.daemon.features.decisions import _announce_decision
            host._ctx.bind({'session': key})
            _announce_decision(host._ctx, key, kind, value.text, answerable=False, entry=value)
            st.options = value.text
        elif kind == 'tool':
            if host.config.get('verbosity') == 'everything':
                host._flush_prose_buffer(key)
                host._enqueue(key, 'tool_announce', value.text, False, entry=value, forward=True)
        elif kind == 'clear_question':
            st.options = None
        elif kind == 'turn_complete':
            host._flush_prose_buffer(key)
            host.cue('turn_done')
        elif kind == 'interruption':
            self._release_permission(key)
            st.options = None
            if self.interrupt_audio is True:
                host._drop_pending(st.queue.clear())
                st.prose_buffer.clear()
                cur = host._current_item
                if cur is not None and cur.session == key:
                    host.speaker.cancel()

    def status_snapshot(self):
        return {'degraded': bool(self._capture_errors) or any(a.status is not None for a in self._attachments.values()),
                'attached': len(self._attachments),
                'active': sum(a.active for a in self._attachments.values())}

    def snapshot(self):
        return {key: dict(reader=a.reader.to_state(), mapper=a.mapper.to_state(),
                          bindings=dict(a.bindings))
                for key, a in self._attachments.items()}

    @staticmethod
    def restore_candidates(data, sessions, history, *, dropped=None):
        """`dropped=None` is all-or-nothing; a list collects `(key, reason)` per bad
        attachment and skips it. A non-dict file shape always raises."""
        if not isinstance(data, dict):
            raise ValueError('invalid Codex attachments')
        result = {}
        for key, value in data.items():
            try:
                reader = RolloutReader.from_state(value['reader'])
                mapper = CodexMapper.from_state(value['mapper'])
                source = sessions.source(key)
                if source.agent != 'codex' or source.native_session_id != reader.native or mapper.native_session_id != reader.native:
                    raise ValueError('attachment source mismatch')
                bindings = value['bindings']
                if not isinstance(bindings, dict) or any(not _uuid(k) or type(v) is not int or not 1 <= v <= history.current_turn(key) for k, v in bindings.items()):
                    raise ValueError('invalid turn binding')
            except (ValueError, TypeError, KeyError) as exc:
                # Indexing a non-dict or key-less row raises TypeError/KeyError.
                if dropped is None:
                    raise
                dropped.append((key, repr(exc)))
                continue
            result[key] = Attachment(key, reader, mapper, dict(bindings), active=False)
        return result

    def remove_session(self, key):
        """Existing lifecycle owner calls under host lock; invalidate all source work."""
        attachment = self._attachments.pop(key, None)
        if attachment is None:
            return
        self._capture_errors.pop(attachment.reader.native, None)
        self._release_permission(key)
        with self._condition:
            jobs = list(self._jobs)
            if self._current_job is not None:
                jobs.append(self._current_job)
            for job in jobs:
                if job is self._current_job and job.ending:
                    continue  # Its successful lifecycle publishes the ACK after returning.
                if job.envelope['payload']['session_id'] == attachment.reader.native:
                    job.cancelled = True
                    job.done.set()

    def stop(self):
        with self._condition:
            self._stopping = True
            jobs = list(self._jobs)
            if self._current_job is not None:
                jobs.append(self._current_job)
            for job in jobs:
                job.cancelled = True
                job.done.set()
            self._jobs.clear()
            self._condition.notify_all()
        with self.host._lock:
            for key, attachment in list(self._attachments.items()):
                self._release_permission(key)
                self._attachments[key] = replace(attachment, active=False,
                                                 generation=attachment.generation + 1)

    def join(self, timeout=5.0):
        if self._thread is not None:
            self._thread.join(timeout)
