"""One lazy daemon-owned native Codex rollout coordinator.

The condition protects scheduling/cancellation only. The host lock protects durable
attachments together with history. File reads and pure mapping never hold that lock.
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
from sonari.daemon.registry import handler
from sonari.history import SessionHistory
from sonari.protocol import MsgType

QUEUE_CAP = 64
HOOK_TIMEOUT = 2.0
POLL_INTERVAL = .025
EVENTS = {'SessionStart', 'UserPromptSubmit', 'Stop', 'Interrupt', 'PermissionRequest',
          'PreToolUse', 'PostToolUse', 'SessionEnd'}


@dataclass(frozen=True)
class SourceContext:
    native_session_id: str
    model: str | None
    codex_home: str
    transcript_path: str


@dataclass(frozen=True)
class Attachment:
    key: str
    reader: RolloutReader
    mapper: CodexMapper
    bindings: dict
    codex_home: str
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


def _prepared(events):
    """Validate/split completed prose before any host state can change."""
    out = []
    for event in events:
        event = dict(event)
        if event['kind'] == 'assistant_text':
            event['chunks'] = ProseAssembler().feed(event['text'], 0, True)
        out.append(event)
    return out


@handler(MsgType.CODEX_HOOK)
def on_codex_hook(ctx, msg):
    # Honest ordinary dispatch registration: guarded socket dispatch consumes this
    # sentinel after unlocking. No unvalidated outer session enters activity logic.
    return {'__codex_work__': msg}


class CodexCoordinator:
    def __init__(self, host, *, interrupt_audio=None, queue_cap=QUEUE_CAP):
        self.host = host
        # Owner policy seam; packaging must supply the separately approved choice.
        self.interrupt_audio = interrupt_audio
        self.queue_cap = queue_cap
        self._attachments = {}
        self._condition = threading.Condition()
        self._jobs = deque()
        self._thread = None
        self._stopping = False
        self._poll_index = 0

    def submit_hook(self, envelope, timeout_s=HOOK_TIMEOUT):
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
        home = capture.get('codex_home')
        if not isinstance(home, str) or not os.path.isabs(home):
            return fallback
        job = HookJob(envelope, time.monotonic() + max(0, timeout_s), reply=fallback)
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
                job = self._jobs.popleft() if self._jobs else None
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
            self._poll_one()
            with self._condition:
                if not self._jobs and not self._stopping:
                    self._condition.wait(POLL_INTERVAL)

    def _degrade(self, native, status):
        with self.host._lock:
            old = self._find(native)
            if old:
                self._attachments[old.key] = replace(old, status=status, active=False)

    def _step(self, job):
        envelope, host = job.envelope, self.host
        payload, capture, event = envelope['payload'], envelope['attachment'], envelope['event']
        native = payload['session_id']
        if not job.activated:
            with host._lock:
                previous = self._find(native)
            identity = (capture.get('transcript_path'), capture.get('device'), capture.get('inode'))
            if previous and (previous.reader.path, previous.reader.device, previous.reader.inode) == identity:
                # Re-open/header validation happens off-lock even for a restored attachment.
                previous.reader.read(limit=previous.reader.scan)
                attachment = replace(previous, active=True, status=None, codex_home=capture['codex_home'])
                job.historical = not previous.active
            else:
                reader = RolloutReader.attach(native, capture)
                attachment = Attachment('codex:' + native, reader,
                    previous.mapper if previous else CodexMapper(native),
                    dict(previous.bindings) if previous else {}, capture['codex_home'],
                    generation=previous.generation + 1 if previous else 0)
            job.attachment = attachment
            job.activated = True
        attachment = job.attachment
        if event == 'SessionEnd':
            with host._state.transaction():
                with self._condition:
                    if not self._valid(job):
                        return True
                    self._release_permission(attachment.key)
                    host.handle_message({'type': MsgType.SESSION_END, 'agent': 'codex', 'session': native})
                    self._attachments.pop(attachment.key, None)
            return True
        # Every ordering-sensitive hook has the capture-time fixed watermark.
        batch = attachment.reader.read(limit=capture.get('size'))
        mapper, events = self._map_records(attachment, batch.records)
        staged = replace(attachment, reader=batch.reader, mapper=mapper)
        with host._state.transaction():
            with self._condition:
                if not self._valid(job):
                    return True
                # Register only after the exact opened header validated. File ingestion
                # below bypasses this live-activity chokepoint altogether.
                if attachment.key not in self._attachments or not self._attachments[attachment.key].active:
                    msg = self._live_message(envelope, MsgType.SESSION_START)
                    normalized = host._normalize_source(msg)
                    staged = replace(staged, key=normalized['session'])
                    self._safe(host.handle_message, msg)
                staged = self._commit(staged, _prepared(events), historical=job.historical)
                job.attachment = staged
        if not batch.reached:
            return False
        mapper = CodexMapper.from_state(staged.mapper.to_state())
        events = mapper.hook(event, payload)
        if event == 'UserPromptSubmit':
            # Seed matching metadata only AFTER the authoritative native turn opens.
            for record in staged.reader.metadata:
                if record['payload'].get('turn_id') == payload['turn_id']:
                    mapper.record(record)
        staged = replace(staged, mapper=mapper)
        events = _prepared(events)
        with host._state.transaction():
            with self._condition:
                if not self._valid(job):
                    return True
                # The worker does not await a decision; this exact sentinel belongs
                # to the socket waiter. Cancellation and registration serialize here.
                if event in ('UserPromptSubmit', 'SessionStart'):
                    self._safe(host.handle_message, self._live_message(envelope,
                        MsgType.SET_FOREGROUND if event == 'UserPromptSubmit' else MsgType.SESSION_START))
                else:
                    host.sessions.clear_quarantine(staged.key)
                staged = self._commit(staged, events)
                if event == 'PermissionRequest' and any(e['kind'] == 'permission' for e in events):
                    permission = next(e for e in events if e['kind'] == 'permission')
                    msg = dict(type=MsgType.PERMISSION_REQUEST, session=staged.key,
                               tool=permission['tool'], summary=permission['summary'])
                    job.reply = host._apply_codex_message(msg)
        if event != 'PermissionRequest':
            job.reply = {'ok': True}
        return True

    @staticmethod
    def _live_message(envelope, kind):
        payload, capture = envelope['payload'], envelope['attachment']
        msg = dict(type=kind, agent='codex', session=payload['session_id'], cwd=payload.get('cwd'))
        msg.update({k: capture[k] for k in ('term_program', 'tty', 'iterm_session_id') if isinstance(capture.get(k), str)})
        return msg

    def _map_records(self, attachment, records):
        mapper = CodexMapper.from_state(attachment.mapper.to_state())
        events = []
        for record in records:
            payload = record.get('payload', {})
            turn = payload.get('turn_id') if isinstance(payload, dict) else None
            if mapper.current_turn_id is None and turn and any(
                    meta['payload'].get('turn_id') == turn for meta in attachment.reader.metadata):
                # SessionStart does not invent a prompt. Only fresh verified output
                # adopts a pre-boundary turn; this path never flushes another voice.
                bootstrap = mapper.hook('UserPromptSubmit', {'session_id': mapper.native_session_id, 'turn_id': turn})
                for e in bootstrap:
                    e['bootstrap'] = True
                events += bootstrap
                for meta in attachment.reader.metadata:
                    if meta['payload'].get('turn_id') == turn:
                        mapper.record(meta)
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
            mapper, events = self._map_records(attachment, batch.records)
            prepared = _prepared(events)
            with self.host._state.transaction():
                if self._stopping or self._attachments.get(attachment.key) is not attachment:
                    return
                self._commit(replace(attachment, reader=batch.reader, mapper=mapper), prepared)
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

    def source_context(self, internal_session):
        # Caller already holds host lock (catch-up request capture).
        attachment = self._attachments.get(internal_session)
        if attachment is None:
            return None
        state = attachment.mapper.to_state()
        turn = state['turns'].get(state['current_turn_id'], {})
        return SourceContext(attachment.reader.native, turn.get('model'),
                             attachment.codex_home, attachment.reader.path)

    def snapshot(self):
        return {key: dict(reader=a.reader.to_state(), mapper=a.mapper.to_state(),
                          bindings=dict(a.bindings), codex_home=a.codex_home)
                for key, a in self._attachments.items()}

    @staticmethod
    def restore_candidates(data, sessions, history):
        if not isinstance(data, dict):
            raise ValueError('invalid Codex attachments')
        result = {}
        for key, value in data.items():
            reader = RolloutReader.from_state(value['reader'])
            mapper = CodexMapper.from_state(value['mapper'])
            source = sessions.source(key)
            if source.agent != 'codex' or source.native_session_id != reader.native or mapper.native_session_id != reader.native:
                raise ValueError('attachment source mismatch')
            bindings = value['bindings']
            if not isinstance(bindings, dict) or any(not _uuid(k) or type(v) is not int or not 1 <= v <= history.current_turn(key) for k, v in bindings.items()):
                raise ValueError('invalid turn binding')
            home = value['codex_home']
            if not isinstance(home, str) or not os.path.isabs(home):
                raise ValueError('invalid Codex home')
            result[key] = Attachment(key, reader, mapper, dict(bindings), home, active=False)
        return result

    def stop(self):
        with self._condition:
            self._stopping = True
            for job in self._jobs:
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
