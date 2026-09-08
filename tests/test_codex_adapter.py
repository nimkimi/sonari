"""Pure mapper sequences, minimized from the synthetic Codex 0.153.4 probes.

These own native correlation/cancellation, not daemon playback or Claude hooks.
"""
from copy import deepcopy
import json

import pytest

from sonari.adapters.codex import CodexMapper

SID = '01a07d26-1777-7431-9597-930ebf311cc1'
T1 = '01a07d26-17c7-7743-af24-04e0efe847a5'
T2 = '01a07d27-3fd1-7cb1-bbaf-54b9d6fb0157'
QUESTIONS = [
    {'header': 'Snack', 'id': 'snack', 'question': 'Which snack?', 'options': [
        {'label': 'Apple', 'description': 'Crisp fruit'},
        {'label': 'Banana', 'description': 'Soft fruit'}]},
    {'header': 'Color', 'id': 'color', 'question': 'Which color?', 'options': [
        {'label': 'Red', 'description': 'Warm color'},
        {'label': 'Blue', 'description': 'Cool color'}]},
]


def event(kind, turn=T1, **fields):
    return {'type': 'event_msg', 'payload': {'type': kind, 'turn_id': turn, **fields}}


def hook(mapper, kind, turn=T1, **fields):
    return mapper.hook(kind, {'session_id': SID, 'turn_id': turn, **fields})


def start(mapper, turn=T1, mode='default'):
    return mapper.record(event('task_started', turn, collaboration_mode_kind=mode))


def completed(text='Working.', phase='commentary', item_id='msg_1', turn=T1):
    return event('item_completed', turn, thread_id=SID, item={
        'type': 'AgentMessage', 'id': item_id, 'phase': phase,
        'content': [{'type': 'Text', 'text': text}]})


def response(text='Working.', phase='commentary', item_id='msg_1', turn=T1):
    return {'type': 'response_item', 'payload': {
        'type': 'message', 'role': 'assistant', 'id': item_id, 'phase': phase,
        'content': [{'type': 'output_text', 'text': text}],
        'internal_chat_message_metadata_passthrough': {'turn_id': turn}}}


def call(turn=T1, call_id='call_1', questions=None):
    return {'type': 'response_item', 'payload': {
        'type': 'function_call', 'id': 'fc_1', 'name': 'request_user_input',
        'call_id': call_id, 'arguments': json.dumps({'questions': questions or QUESTIONS}),
        'internal_chat_message_metadata_passthrough': {'turn_id': turn}}}


def pre(mapper, turn=T1, call_id='call_1'):
    return hook(mapper, 'PreToolUse', turn, tool_name='request_user_input',
                tool_use_id=call_id, tool_input={'questions': deepcopy(QUESTIONS)},
                permission_mode='default')


def output(turn=T1, call_id='call_1'):
    return {'type': 'response_item', 'payload': {
        'type': 'function_call_output', 'call_id': call_id,
        'output': '{"answers":{"snack":{"answers":["Banana"]}}}',
        'internal_chat_message_metadata_passthrough': {'turn_id': turn}}}


def kinds(events):
    return [e['kind'] for e in events]


@pytest.mark.parametrize('reverse', [False, True])
def test_paired_items_stop_and_task_complete_narrate_each_once(reverse):
    mapper = CodexMapper(SID)
    assert kinds(start(mapper)) == ['turn_start']
    assert hook(mapper, 'UserPromptSubmit') == []
    events = []
    for text, phase, iid in [('Working.', 'commentary', 'msg_1'), ('Done.', 'final_answer', 'msg_2')]:
        pair = [completed(text, phase, iid), response(text, phase, iid)]
        for record in pair[::-1] if reverse else pair:
            events += mapper.record(record)
    events += hook(mapper, 'Stop', last_assistant_message='Done.')
    events += mapper.record(event('task_complete', last_agent_message='Done.'))
    events += hook(mapper, 'Stop', last_assistant_message='Done.')
    assert kinds(events) == ['assistant_text', 'assistant_text', 'turn_complete']
    assert [e['text'] for e in events[:2]] == ['Working.', 'Done.']
    assert all(e['native_session_id'] == SID and e['turn_id'] == T1 for e in events)
    assert events[0]['item_id'] == 'msg_1'
    assert events[1]['phase'] == 'final_answer'


@pytest.mark.parametrize('reverse', [False, True])
def test_plan_and_different_id_wrapped_final_with_null_stop(reverse):
    mapper = CodexMapper(SID)
    start(mapper, mode='plan')
    pair = [event('item_completed', thread_id=SID, item={
        'type': 'Plan', 'id': 'turn-plan', 'text': '# Plan\n1. Say HELLO.\n'}),
        response(' \n<proposed_plan>\n# Plan\n1. Say HELLO.\n</proposed_plan>\n',
                 'final_answer', 'different-id')]
    events = []
    for record in pair[::-1] if reverse else pair:
        events += mapper.record(record)
    events += hook(mapper, 'Stop', last_assistant_message=None)
    events += mapper.record(event('task_complete', last_agent_message=None))
    assert kinds(events) == ['plan', 'turn_complete']
    assert events[0]['text'] == '# Plan\n1. Say HELLO.'
    assert 'picker_open' not in events[0]


@pytest.mark.parametrize('fallback', ['Stop', 'task_complete'])
def test_final_fallback_before_records_survives_restore_and_deduplicates(fallback):
    mapper = CodexMapper(SID)
    start(mapper)
    events = (hook(mapper, 'Stop', last_assistant_message='Done.') if fallback == 'Stop'
              else mapper.record(event('task_complete', last_agent_message='Done.')))
    assert kinds(events) == ['assistant_text', 'turn_complete']
    mapper = CodexMapper.from_state(json.loads(json.dumps(mapper.to_state())))
    assert mapper.record(completed('Done.', 'final_answer')) == []
    assert mapper.record(response('Done.', 'final_answer')) == []
    assert hook(mapper, 'Stop', last_assistant_message='Done.') == []


def test_repeated_commentary_is_item_scoped_and_text_repeats_across_turns():
    mapper = CodexMapper(SID)
    start(mapper)
    assert kinds(mapper.record(completed())) == ['assistant_text']
    assert kinds(mapper.record(completed(item_id='msg_2'))) == ['assistant_text']
    hook(mapper, 'Stop', last_assistant_message='Done.')
    start(mapper, T2)
    assert kinds(hook(mapper, 'Stop', T2, last_assistant_message='Done.')) == [
        'assistant_text', 'turn_complete']


def test_new_prompt_supersedes_old_turn_and_delayed_old_events_are_history_only():
    mapper = CodexMapper(SID)
    hook(mapper, 'UserPromptSubmit')
    assert kinds(hook(mapper, 'UserPromptSubmit', T2)) == ['turn_start']
    assert start(mapper, T1, 'plan') == []
    late = hook(mapper, 'Stop', last_assistant_message='Old final.')
    assert kinds(late) == ['assistant_text']
    assert late[0]['turn_id'] == T1 and late[0]['disposition'] == 'history_only'
    assert mapper.record(completed('Old final.', 'final_answer')) == []
    late = mapper.record(completed('Late commentary.', item_id='late'))
    assert late[0]['disposition'] == 'history_only'
    assert mapper.record(completed('New live.', turn=T2))[0]['disposition'] == 'live'
    assert kinds(hook(mapper, 'Stop', T2)) == ['turn_complete']


@pytest.mark.parametrize('reverse', [False, True])
def test_plan_question_hook_record_pair_and_result_pair(reverse):
    mapper = CodexMapper(SID)
    start(mapper, mode='plan')
    events = mapper.record(call()) + pre(mapper) if reverse else pre(mapper) + mapper.record(call())
    assert kinds(events) == ['question']
    assert events[0]['call_id'] == 'call_1'
    assert events[0]['questions'] == QUESTIONS
    assert all('multiSelect' not in q for q in events[0]['questions'])
    events[0]['questions'][0]['question'] = 'external mutation'
    stale = output(call_id='another_call')
    assert mapper.record(stale) == []
    result = lambda: hook(mapper, 'PostToolUse', tool_name='request_user_input',
                          tool_use_id='call_1', tool_response='{"answers":{}}')
    events = mapper.record(output()) + result() if reverse else result() + mapper.record(output())
    assert kinds(events) == ['question_complete']
    assert events[0]['call_id'] == 'call_1' and 'text' not in events[0]
    assert pre(mapper) == []


@pytest.mark.parametrize('mode', ['default', None])
def test_default_or_unknown_mode_never_claims_a_question(mode):
    mapper = CodexMapper(SID)
    start(mapper, mode=mode)
    assert pre(mapper) == []
    assert mapper.record(call()) == []
    assert mapper.record(output()) == []


def test_turn_context_can_supply_plan_mode_but_old_context_cannot_change_new_turn():
    mapper = CodexMapper(SID)
    hook(mapper, 'UserPromptSubmit')
    mapper.record({'type': 'turn_context', 'payload': {
        'turn_id': T1, 'model': 'gpt-6-astra', 'collaboration_mode': {'mode': 'plan'}}})
    assert kinds(pre(mapper)) == ['question']
    start(mapper, T2)
    mapper.record({'type': 'turn_context', 'payload': {
        'turn_id': T1, 'collaboration_mode': {'mode': 'plan'}}})
    assert pre(mapper, T2) == []


@pytest.mark.parametrize('reverse', [False, True])
def test_interrupt_invalidates_multi_question_without_result_and_blocks_live_completion(reverse):
    mapper = CodexMapper(SID)
    start(mapper, mode='plan')
    pre(mapper)
    events = (mapper.record(event('turn_aborted')) + hook(mapper, 'Interrupt') if reverse
              else hook(mapper, 'Interrupt') + mapper.record(event('turn_aborted')))
    assert kinds(events) == ['question_complete', 'interruption']
    assert events[0]['reason'] == 'interrupted'
    mapper = CodexMapper.from_state(mapper.to_state())
    assert mapper.record(output()) == []
    assert pre(mapper, call_id='new_call') == []
    late = hook(mapper, 'Stop', last_assistant_message='Late final')
    assert kinds(late) == ['assistant_text'] and late[0]['disposition'] == 'history_only'
    assert hook(mapper, 'Interrupt') == []


def test_tools_and_independent_permissions_do_not_borrow_native_call_identity():
    mapper = CodexMapper(SID)
    start(mapper)
    fields = {'tool_name': 'Bash', 'tool_input': {
        'command': 'printf SYNTHETIC', 'description': 'Run the synthetic check'}}
    tool = hook(mapper, 'PreToolUse', tool_use_id='call_bash', **fields)
    assert kinds(tool) == ['tool']
    assert tool[0]['call_id'] == 'call_bash'
    assert tool[0]['summary'] == 'Run the synthetic check'
    permissions = hook(mapper, 'PermissionRequest', **fields) + hook(mapper, 'PermissionRequest', **fields)
    assert kinds(permissions) == ['permission', 'permission']
    assert all('call_id' not in e and 'tool_use_id' not in e for e in permissions)


@pytest.mark.parametrize('bad', [None, [], '', 1, {'type': []}, {'type': 'event_msg', 'payload': []},
                               {'type': 'response_item', 'payload': {'type': []}}])
def test_malformed_records_are_noops_without_state_mutation(bad):
    mapper = CodexMapper(SID)
    start(mapper)
    before = mapper.to_state()
    assert mapper.record(bad) == []
    assert mapper.to_state() == before


def test_foreign_session_and_unassignable_items_cannot_borrow_live_turn():
    mapper = CodexMapper(SID)
    start(mapper)
    before = mapper.to_state()
    foreign = completed()
    foreign['payload']['thread_id'] = T2
    missing = response()
    del missing['payload']['internal_chat_message_metadata_passthrough']
    for record in [foreign, missing, {'type': 'session_meta', 'payload': {'id': T2}}]:
        assert mapper.record(record) == []
        assert mapper.to_state() == before
    assert mapper.hook('Stop', {'session_id': T2, 'turn_id': T1}) == []
    assert mapper.to_state() == before


@pytest.mark.parametrize('bad', [None, 3, {'not': 'text'}, [], ''])
def test_malformed_text_and_question_arguments_never_narrate_objects(bad):
    mapper = CodexMapper(SID)
    start(mapper, mode='plan')
    assert mapper.record(completed(bad)) == []
    broken = call()
    broken['payload']['arguments'] = bad
    assert mapper.record(broken) == []
    assert hook(mapper, 'PreToolUse', tool_name='Bash', tool_input=bad) == []


def test_inline_plan_tags_and_long_prose_are_preserved():
    mapper = CodexMapper(SID)
    start(mapper)
    text = 'Explain <proposed_plan>inline</proposed_plan>. ' + ('x' * 10000)
    result = mapper.record(completed(text, 'final_answer'))
    assert kinds(result) == ['assistant_text'] and result[0]['text'] == text


@pytest.mark.parametrize('role', ['user', 'system', 'developer'])
def test_nonassistant_response_is_ignored(role):
    mapper = CodexMapper(SID)
    start(mapper)
    record = response()
    record['payload']['role'] = role
    assert mapper.record(record) == []


@pytest.mark.parametrize('bad', [None, '', 'codex:' + SID, {}, 4])
def test_constructor_rejects_invalid_native_session(bad):
    with pytest.raises(ValueError):
        CodexMapper(bad)


@pytest.mark.parametrize('patch', [None, [], {'schema': 99}, {'native_session_id': 'bad'},
                                  {'turns': []}, {'current_turn_id': 'missing'}])
def test_restore_rejects_invalid_state_atomically(patch):
    mapper = CodexMapper(SID)
    start(mapper)
    state = mapper.to_state()
    corrupt = {**state, **patch} if isinstance(patch, dict) else patch
    with pytest.raises(ValueError):
        CodexMapper.from_state(corrupt)
    assert mapper.record(completed())[0]['disposition'] == 'live'


def test_result_before_call_does_not_open_an_already_answered_question():
    mapper = CodexMapper(SID)
    start(mapper, mode='plan')
    assert mapper.record(output()) == []
    assert pre(mapper) == []
    assert mapper.record(call()) == []
    assert kinds(pre(mapper, call_id='fresh')) == ['question']
    assert mapper.record(output()) == []
    assert kinds(mapper.record(output(call_id='fresh'))) == ['question_complete']


def test_pending_question_survives_item_eviction_and_restore():
    from sonari.adapters.codex import MAX_ITEMS
    mapper = CodexMapper(SID)
    start(mapper, mode='plan')
    pre(mapper)
    for index in range(MAX_ITEMS + 2):
        mapper.record(completed(item_id='item-' + str(index)))
    mapper = CodexMapper.from_state(mapper.to_state())
    assert pre(mapper) == []
    assert kinds(mapper.record(output())) == ['question_complete']


def test_recent_turn_eviction_never_lets_old_content_or_stop_reopen_live_turn():
    from sonari.adapters.codex import MAX_ITEMS, MAX_TURNS
    from uuid import UUID
    mapper = CodexMapper(SID)
    start(mapper)
    for index in range(MAX_TURNS + 2):
        newest = str(UUID(int=index + 1))
        assert kinds(start(mapper, newest)) == ['turn_start']
    assert T1 not in mapper.to_state()['turns']
    late = mapper.record(completed())
    assert late[0]['disposition'] == 'history_only'
    assert hook(mapper, 'Stop') == []
    assert mapper.current_turn_id == newest
    for index in range(MAX_ITEMS + 2):
        mapper.record(completed(turn=newest, item_id='bounded-' + str(index)))
    state = mapper.to_state()
    assert len(state['turns']) <= MAX_TURNS
    assert all(len(t['seen']) <= MAX_ITEMS for t in state['turns'].values())
    mapper = CodexMapper.from_state(state)
    assert mapper.record(completed(turn=newest, item_id='bounded-' + str(MAX_ITEMS + 1))) == []
    fresh = str(UUID(int=10000))
    assert kinds(start(mapper, fresh)) == ['turn_start']
    assert mapper.current_turn_id == fresh


def test_null_completion_emits_once_and_lifecycle_is_noop():
    mapper = CodexMapper(SID)
    assert kinds(start(mapper)) == ['turn_start']
    before = mapper.to_state()
    assert mapper.hook('SessionStart', {'session_id': SID}) == []
    assert mapper.hook('SessionEnd', {'session_id': SID}) == []
    assert mapper.to_state() == before
    assert kinds(mapper.record(event('task_complete', last_agent_message=None))) == ['turn_complete']
    assert hook(mapper, 'Stop', last_assistant_message=None) == []


@pytest.mark.parametrize('change', [
    {'status': []}, {'mode': {}}, {'model': []}, {'seen': [{}]}, {'pending_question': {}},
    {'pending_question': 'phantom'}, {'seen': ['repeat', 'repeat']}, {'surprise': True},
])
def test_corrupt_turn_restore_fails_without_returning_partial_mapper(change):
    mapper = CodexMapper(SID)
    start(mapper)
    state = mapper.to_state()
    state['turns'][T1].update(change)
    with pytest.raises(ValueError):
        CodexMapper.from_state(state)
    assert mapper.record(completed())[0]['disposition'] == 'live'


@pytest.mark.parametrize('change', [
    {'id': []}, {'options': []}, {'question': {}},
    {'options': [{'label': 'Apple', 'description': {}}]},
])
def test_malformed_question_structure_is_rejected_before_call_is_consumed(change):
    mapper = CodexMapper(SID)
    start(mapper, mode='plan')
    bad = deepcopy(QUESTIONS)
    bad[0].update(change)
    assert mapper.record(call(questions=bad)) == []
    assert kinds(mapper.record(call())) == ['question']


def test_question_output_and_snapshot_are_detached_from_callers():
    mapper = CodexMapper(SID)
    start(mapper, mode='plan')
    pre(mapper)
    saved = mapper.to_state()
    restored = CodexMapper.from_state(saved)
    saved['turns'][T1]['status'] = 'complete'
    assert kinds(mapper.record(output())) == ['question_complete']
    assert kinds(restored.record(output())) == ['question_complete']


def test_explicit_fresh_start_can_activate_previously_unassigned_historical_turn():
    mapper = CodexMapper(SID)
    start(mapper)
    assert mapper.record(completed(turn=T2))[0]['disposition'] == 'history_only'
    assert kinds(start(mapper, T2)) == ['turn_start']
    assert mapper.record(completed(turn=T2, item_id='new'))[0]['disposition'] == 'live'


@pytest.mark.parametrize('source', ['completed', 'response', 'plan', 'wrapped_plan', 'Stop', 'task_complete'])
@pytest.mark.parametrize('known_turn', [False, True])
def test_malformed_unicode_prose_is_rejected_before_allocating_or_evicting_turn(source, known_turn):
    from sonari.adapters.codex import MAX_TURNS
    from uuid import UUID
    mapper = CodexMapper(SID)
    for index in range(MAX_TURNS):
        current = str(UUID(int=index + 1))
        start(mapper, current)
    turn = current if known_turn else T1
    before = mapper.to_state()
    bad = chr(0xd800)
    if source == 'completed':
        events = mapper.record(completed(bad, 'final_answer', turn=turn))
    elif source == 'response':
        events = mapper.record(response(bad, 'final_answer', turn=turn))
    elif source == 'plan':
        events = mapper.record(event('item_completed', turn, thread_id=SID,
            item={'type': 'Plan', 'id': 'plan', 'text': bad}))
    elif source == 'wrapped_plan':
        events = mapper.record(response('<proposed_plan>' + bad + '</proposed_plan>',
                                       'final_answer', turn=turn))
    elif source == 'Stop':
        events = hook(mapper, 'Stop', turn, last_assistant_message=bad)
    else:
        events = mapper.record(event('task_complete', turn, last_agent_message=bad))
    assert events == []
    assert mapper.to_state() == before
    assert mapper.record(completed('Valid.', turn=current))[0]['disposition'] == 'live'


@pytest.mark.parametrize('source', ['commentary', 'item_id', 'call_id', 'tool', 'description',
                                    'question_id', 'question_text', 'option_description'])
def test_malformed_unicode_event_fields_never_escape_or_consume_identity(source):
    mapper = CodexMapper(SID)
    start(mapper, mode='plan')
    before = mapper.to_state()
    bad = chr(0xdfff)
    if source == 'commentary':
        events = mapper.record(completed(bad))
    elif source == 'item_id':
        events = mapper.record(completed(item_id=bad))
    elif source == 'call_id':
        events = pre(mapper, call_id=bad)
    elif source in ('tool', 'description'):
        events = hook(mapper, 'PreToolUse', tool_use_id='tool',
                      tool_name=bad if source == 'tool' else 'Bash',
                      tool_input={'description': bad if source == 'description' else 'Check'})
    else:
        questions = deepcopy(QUESTIONS)
        if source == 'question_id':
            questions[0]['id'] = bad
        elif source == 'question_text':
            questions[0]['question'] = bad
        else:
            questions[0]['options'][0]['description'] = bad
        events = mapper.record(call(questions=questions))
    assert events == []
    assert mapper.to_state() == before
    assert kinds(pre(mapper)) == ['question']


def test_valid_non_ascii_text_and_question_descriptions_are_preserved():
    mapper = CodexMapper(SID)
    start(mapper, mode='plan')
    text = 'Blåbær, 日本語, café, 👩🏽‍💻'
    assert mapper.record(completed(text, 'final_answer'))[0]['text'] == text
    questions = deepcopy(QUESTIONS)
    questions[0]['options'][0]['description'] = text
    events = mapper.record(call(questions=questions))
    assert events[0]['questions'][0]['options'][0]['description'] == text
    assert json.dumps(events, ensure_ascii=False).encode('utf-8')


@pytest.mark.parametrize('field', ['model', 'seen', 'pending_question'])
def test_restore_rejects_unencodable_retained_strings(field):
    mapper = CodexMapper(SID)
    start(mapper, mode='plan')
    pre(mapper)
    state = mapper.to_state()
    if field == 'seen':
        state['turns'][T1]['seen'].append(chr(0xd800))
    else:
        state['turns'][T1][field] = chr(0xd800)
        if field == 'pending_question':
            state['turns'][T1]['seen'].append('call:' + chr(0xd800))
    with pytest.raises(ValueError):
        CodexMapper.from_state(state)
    assert kinds(mapper.record(output())) == ['question_complete']
