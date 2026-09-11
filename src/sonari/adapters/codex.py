"""Pure Codex 0.153.4 native event mapper; no socket or playback operations.

Events carry kind, native_session_id, turn_id and disposition (live/history_only).
Text adds phase/item_id; questions carry call_id and validated native questions.
Permissions deliberately have no call ID. The coordinator owns exact request objects.

Only task_started/UserPromptSubmit can open turns. The coordinator must prevent
ancient start replay using its committed file cursor and hook attachment epoch.
This mapper suppresses duplicate starts within its exact recent-turn window.
Malformed external input is ignored; invalid constructor/restore raises ValueError.
"""
from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import json
from uuid import UUID

# Bound metadata, not narrated text. Ancient replay is a coordinator concern.
MAX_TURNS = 32
MAX_ITEMS = 512
SCHEMA = 1


def _unicode(value):
    if not isinstance(value, str):
        return False
    try:
        value.encode('utf-8')
    except UnicodeEncodeError:
        return False
    return True


def _string(value):
    return _unicode(value) and bool(value.strip())


def _uuid(value):
    if not isinstance(value, str):
        return False
    try:
        return str(UUID(value)) == value
    except ValueError:
        return False


def _object(value):
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except (ValueError, RecursionError):
            return None
    return value if isinstance(value, dict) else None


def _questions(value):
    if not isinstance(value, list) or not value:
        return None
    result = []
    ids = set()
    for question in value:
        if not isinstance(question, dict):
            return None
        if any(not _string(question.get(k)) for k in ('id', 'header', 'question')):
            return None
        if question['id'] in ids:
            return None
        ids.add(question['id'])
        options = question.get('options')
        if not isinstance(options, list) or not options:
            return None
        clean = []
        for option in options:
            if not isinstance(option, dict) or any(
                    not _unicode(option.get(k)) for k in ('label', 'description')):
                return None
            if not option['label'].strip():
                return None
            clean.append({k: option[k] for k in ('label', 'description')})
        result.append({**{k: question[k] for k in ('id', 'header', 'question')},
                       'options': clean})
    return result


def _text(content, block_type):
    if not isinstance(content, list):
        return None
    parts = [block['text'] for block in content if isinstance(block, dict)
             and block.get('type') == block_type and isinstance(block.get('text'), str)]
    text = '\n'.join(parts)
    return text if text.strip() else None


def _wrapped_plan(text):
    stripped = text.strip()
    opening, closing = '<proposed_plan>', '</proposed_plan>'
    if stripped.startswith(opening) and stripped.endswith(closing):
        body = stripped[len(opening):-len(closing)]
        # A single whole-message wrapper, never arbitrary inline XML.
        if opening not in body and closing not in body:
            return body.strip()
    return None


def _summary(tool, tool_input):
    # Do not import hooks_entry: its terminal-probing dependencies are not pure.
    for key in ('description', 'file_path', 'notebook_path'):
        value = tool_input.get(key)
        if isinstance(value, str) and not _unicode(value):
            return None
    description = tool_input.get('description')
    if _string(description):
        return description.strip()[:120]
    if tool in ('Bash', 'exec_command', 'shell_command'):
        return 'Run command'
    if tool in ('Write', 'Edit', 'MultiEdit', 'NotebookEdit'):
        path = tool_input.get('file_path') or tool_input.get('notebook_path')
        if _string(path):
            return path.rstrip('/').rsplit('/', 1)[-1]
    return tool


class CodexMapper:
    """Serializable per-native-session translator; callers serialize invocations."""

    def __init__(self, native_session_id):
        if not _uuid(native_session_id):
            raise ValueError('invalid native session UUID')
        self.native_session_id = native_session_id
        self.current_turn_id = None
        self._turns = {}

    def _event(self, kind, turn_id, **fields):
        live = (turn_id == self.current_turn_id
                and self._turns[turn_id]['status'] == 'live')
        return {'kind': kind, 'native_session_id': self.native_session_id,
                'turn_id': turn_id, 'disposition': 'live' if live else 'history_only', **fields}

    def _turn(self, turn_id):
        if turn_id not in self._turns:
            if len(self._turns) >= MAX_TURNS:
                oldest = next(t for t in self._turns if t != self.current_turn_id)
                del self._turns[oldest]
            self._turns[turn_id] = {'status': 'historical', 'mode': None, 'model': None,
                                    'seen': [], 'pending_question': None, 'realtime_active': None,
                                    'approvals_reviewer': None}
        return self._turns[turn_id]

    @staticmethod
    def _remember(turn, key):
        if key in turn['seen']:
            return False
        turn['seen'].append(key)
        while len(turn['seen']) > MAX_ITEMS:
            protected = 'call:' + turn['pending_question'] if turn['pending_question'] else None
            turn['seen'].pop(1 if turn['seen'][0] == protected else 0)
        return True

    def _open(self, turn_id, mode=None):
        if turn_id in self._turns and self._turns[turn_id]['status'] != 'historical':
            if mode in ('plan', 'default') and self._turns[turn_id]['mode'] is None:
                self._turns[turn_id]['mode'] = mode
            return []
        events = []
        if self.current_turn_id is not None:
            old = self._turns[self.current_turn_id]
            if old['status'] == 'live':
                events += self._finish_question(self.current_turn_id, 'superseded')
                old['status'] = 'superseded'
        turn = self._turn(turn_id)
        turn['status'] = 'live'
        turn['mode'] = mode if mode in ('plan', 'default') else None
        self.current_turn_id = turn_id
        return events + [self._event('turn_start', turn_id)]

    def _assistant(self, turn_id, text, phase, item_id=None, plan=False):
        if not _string(text) or phase not in ('commentary', 'final_answer'):
            return []
        if not plan and phase == 'final_answer':
            wrapped = _wrapped_plan(text)
            if wrapped is not None:
                plan, text = True, wrapped
        if not text.strip():
            return []
        if plan:
            text = text.strip()
        turn = self._turn(turn_id)
        item_key = 'item:' + item_id if _string(item_id) else None
        if item_key and item_key in turn['seen']:
            return []
        # Finals share the Stop/task_complete fallback path; commentary never
        # deduplicates on text because repeated distinct items are intentional.
        content_key = None
        if plan or phase == 'final_answer':
            content_key = ('plan:' if plan else 'final:') + sha256(text.encode()).hexdigest()
        duplicate = content_key in turn['seen'] if content_key else False
        if item_key:
            self._remember(turn, item_key)
        if content_key:
            self._remember(turn, content_key)
        if duplicate:
            return []
        return [self._event('plan' if plan else 'assistant_text', turn_id,
                            text=text, phase=phase, item_id=item_id,
                            realtime_active=turn['realtime_active'] is True)]

    def _finish_question(self, turn_id, reason, call_id=None):
        turn = self._turns.get(turn_id)
        if turn is None:
            return []
        if call_id is not None:
            self._remember(turn, 'call:' + call_id)
        if turn['pending_question'] is None:
            return []
        pending = turn['pending_question']
        if call_id is not None and pending != call_id:
            return []
        turn['pending_question'] = None
        return [self._event('question_complete', turn_id, call_id=pending, reason=reason)]

    def _close(self, turn_id, text=None, interrupted=False):
        # Reject malformed fallback text before closing or allocating any turn.
        if isinstance(text, str) and not _unicode(text):
            return []
        turn = self._turns.get(turn_id)
        if interrupted and (turn is None or turn['status'] != 'live'):
            return []
        events = [] if interrupted else self._assistant(turn_id, text, 'final_answer')
        turn = self._turns.get(turn_id)
        if turn is None or turn['status'] != 'live' or turn_id != self.current_turn_id:
            return events
        events += self._finish_question(turn_id, 'interrupted' if interrupted else 'turn_complete')
        events.append(self._event('interruption' if interrupted else 'turn_complete', turn_id))
        turn['status'] = 'interrupted' if interrupted else 'complete'
        return events

    def _question(self, turn_id, call_id, arguments):
        turn = self._turns.get(turn_id)
        if (turn is None or turn['status'] != 'live' or turn_id != self.current_turn_id
                or turn['mode'] != 'plan' or not _string(call_id)):
            return []
        obj = _object(arguments)
        questions = _questions(obj.get('questions')) if obj is not None else None
        if questions is None or not self._remember(turn, 'call:' + call_id):
            return []
        events = self._finish_question(turn_id, 'superseded')
        turn['pending_question'] = call_id
        return events + [self._event('question', turn_id, call_id=call_id, questions=questions)]

    def hook(self, event, payload):
        if not isinstance(payload, dict) or payload.get('session_id') != self.native_session_id:
            return []
        turn_id = payload.get('turn_id')
        if not _uuid(turn_id):
            return []
        if event == 'UserPromptSubmit':
            return self._open(turn_id)
        if event == 'Stop':
            return self._close(turn_id, payload.get('last_assistant_message'))
        if event == 'Interrupt':
            return self._close(turn_id, interrupted=True)
        turn = self._turns.get(turn_id)
        if turn is None or turn['status'] != 'live' or turn_id != self.current_turn_id:
            return []
        tool = payload.get('tool_name')
        if not _string(tool):
            return []
        call_id = payload.get('tool_use_id')
        if event == 'PostToolUse' and tool == 'request_user_input':
            return self._finish_question(turn_id, 'answered', call_id) if _string(call_id) else []
        if event not in ('PreToolUse', 'PermissionRequest'):
            return []
        tool_input = _object(payload.get('tool_input'))
        if tool_input is None:
            return []
        summary = _summary(tool, tool_input)
        if summary is None:
            return []
        if event == 'PermissionRequest':
            # Native Codex invokes this blocking hook BEFORE its automatic
            # reviewer. Abstain without opening a human decision so native
            # review can run; only validated current-turn metadata owns policy.
            if turn['approvals_reviewer'] == 'auto_review':
                return []
            return [self._event('permission', turn_id, tool=tool, summary=summary)]
        if tool == 'request_user_input':
            return self._question(turn_id, call_id, tool_input)
        if not _string(call_id) or not self._remember(turn, 'tool:' + call_id):
            return []
        return [self._event('tool', turn_id, tool=tool, summary=summary, call_id=call_id)]

    def record(self, record):
        if not isinstance(record, dict) or not isinstance(record.get('payload'), dict):
            return []
        payload = record['payload']
        record_type, kind = record.get('type'), payload.get('type')
        if record_type == 'session_meta':
            return []  # Lifecycle/header validation is also enforced by coordinator.
        if record_type == 'event_msg':
            if kind == 'item_completed' and payload.get('thread_id') != self.native_session_id:
                return []
            turn_id = payload.get('turn_id')
        elif record_type == 'turn_context':
            turn_id = payload.get('turn_id')
        elif record_type == 'response_item':
            metadata = payload.get('internal_chat_message_metadata_passthrough')
            turn_id = metadata.get('turn_id') if isinstance(metadata, dict) else None
        else:
            return []
        if not _uuid(turn_id):
            return []
        if record_type == 'turn_context':
            turn = self._turns.get(turn_id)
            if turn is not None:
                if 'approvals_reviewer' in payload:
                    reviewer = payload['approvals_reviewer']
                    turn['approvals_reviewer'] = reviewer if reviewer in ('auto_review', 'user') else None
                if type(payload.get('realtime_active')) is bool:
                    turn['realtime_active'] = payload['realtime_active']
                collaboration = payload.get('collaboration_mode')
                mode = collaboration.get('mode') if isinstance(collaboration, dict) else None
                if mode in ('plan', 'default'):
                    turn['mode'] = mode
                if _string(payload.get('model')):
                    turn['model'] = payload['model']
            return []
        if record_type == 'event_msg':
            if kind == 'task_started':
                return self._open(turn_id, payload.get('collaboration_mode_kind'))
            if kind == 'task_complete':
                return self._close(turn_id, payload.get('last_agent_message'))
            if kind == 'turn_aborted':
                return self._close(turn_id, interrupted=True)
            item = payload.get('item')
            if kind != 'item_completed' or not isinstance(item, dict) or not _string(item.get('id')):
                return []
            if item.get('type') == 'Plan':
                return self._assistant(turn_id, item.get('text'), 'final_answer', item['id'], plan=True)
            if item.get('type') == 'AgentMessage':
                return self._assistant(turn_id, _text(item.get('content'), 'Text'),
                                       item.get('phase'), item['id'])
        elif kind == 'message' and payload.get('role') == 'assistant' and _string(payload.get('id')):
            return self._assistant(turn_id, _text(payload.get('content'), 'output_text'),
                                   payload.get('phase'), payload['id'])
        elif kind == 'function_call' and payload.get('name') == 'request_user_input':
            return self._question(turn_id, payload.get('call_id'), payload.get('arguments'))
        elif kind == 'function_call_output' and _string(payload.get('call_id')):
            return self._finish_question(turn_id, 'answered', payload['call_id'])
        return []

    def to_state(self):
        return {'schema': SCHEMA, 'native_session_id': self.native_session_id,
                'current_turn_id': self.current_turn_id, 'turns': deepcopy(self._turns)}

    @classmethod
    def from_state(cls, state):
        if (not isinstance(state, dict) or type(state.get('schema')) is not int
                or state['schema'] != SCHEMA):
            raise ValueError('invalid mapper schema')
        mapper = cls(state.get('native_session_id'))
        turns, current = state.get('turns'), state.get('current_turn_id')
        if not isinstance(turns, dict) or len(turns) > MAX_TURNS:
            raise ValueError('invalid mapper turns')
        if current is not None and (not _uuid(current) or current not in turns):
            raise ValueError('invalid current turn')
        for turn_id, turn in turns.items():
            if not _uuid(turn_id) or not isinstance(turn, dict):
                raise ValueError('invalid turn')
            if set(turn) - {'realtime_active', 'approvals_reviewer'} != {'status', 'mode', 'model', 'seen', 'pending_question'}:
                raise ValueError('invalid turn fields')
            if turn.get('approvals_reviewer') not in (None, 'auto_review', 'user'):
                raise ValueError('invalid approval reviewer')
            if turn.get('realtime_active') is not None and type(turn['realtime_active']) is not bool:
                raise ValueError('invalid realtime flag')
            if turn['status'] not in ('live', 'complete', 'interrupted', 'superseded', 'historical'):
                raise ValueError('invalid turn status')
            if turn['mode'] not in (None, 'plan', 'default'):
                raise ValueError('invalid turn mode')
            if turn['model'] is not None and not _string(turn['model']):
                raise ValueError('invalid model')
            seen, pending = turn['seen'], turn['pending_question']
            if (not isinstance(seen, list) or len(seen) > MAX_ITEMS
                    or any(not _string(key) for key in seen) or len(set(seen)) != len(seen)):
                raise ValueError('invalid deduplication state')
            if turn['status'] == 'live' and turn_id != current:
                raise ValueError('multiple live turns')
            if pending is not None and (not _string(pending) or turn['status'] != 'live'
                    or turn['mode'] != 'plan' or 'call:' + pending not in seen):
                raise ValueError('invalid pending question')
        mapper.current_turn_id = current
        mapper._turns = deepcopy(turns)
        for turn in mapper._turns.values():
            turn.setdefault('realtime_active', None)
            turn.setdefault('approvals_reviewer', None)
        return mapper
