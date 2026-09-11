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


@pytest.mark.parametrize('flag', [True, False, None, 'true', 1, {}, []])
def test_native_voice_prose_policy_is_per_turn_and_survives_restore(flag):
    mapper = CodexMapper(SID)
    start(mapper, mode='plan')
    mapper.record({'type': 'turn_context', 'payload': {
        'turn_id': T1, 'realtime_active': flag}})
    mapper = CodexMapper.from_state(mapper.to_state())
    prose = mapper.record(response())[0]
    assert prose.get('realtime_active', False) is (flag is True)
    assert prose['disposition'] == 'live'
    assert kinds(pre(mapper)) == ['question']
    closing = hook(mapper, 'Stop', last_assistant_message='Fallback.')
    assert closing[0].get('realtime_active', False) is (flag is True)
    assert kinds(closing) == ['assistant_text', 'question_complete', 'turn_complete']
    hook(mapper, 'UserPromptSubmit', turn=T2)
    assert mapper.record(response(turn=T2))[0].get('realtime_active', False) is False


def test_native_voice_missing_legacy_state_preserves_normal_output():
    # red-probe: characterization of backwards-compatible ordinary speech.
    mapper = CodexMapper(SID)
    start(mapper)
    state = mapper.to_state()
    state['turns'][T1].pop('realtime_active', None)
    restored = CodexMapper.from_state(state)
    assert restored.record(response())[0].get('realtime_active', False) is False


def test_native_voice_matching_boolean_backfill_in_legacy_state_roundtrips():
    mapper = CodexMapper(SID)
    start(mapper)
    state = mapper.to_state()
    state['turns'][T1].pop('realtime_active', None)
    state['turns'][T1]['realtime_active'] = True
    restored = CodexMapper.from_state(state)
    assert restored.to_state() == state
    assert restored.record(response())[0]['realtime_active'] is True


@pytest.mark.parametrize('flag', [1, 'true', {}, []])
def test_native_voice_corrupt_persisted_flag_is_rejected(flag):
    # red-probe: characterization. Old state rejects the unknown field; new
    # state must keep rejecting values that are not booleans or unknown None.
    mapper = CodexMapper(SID)
    start(mapper)
    state = mapper.to_state()
    state['turns'][T1]['realtime_active'] = flag
    with pytest.raises(ValueError):
        CodexMapper.from_state(state)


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


@pytest.mark.parametrize('source', ['completed', 'response'])
def test_each_message_source_emits_multiblock_content_without_its_pair(source):
    mapper = CodexMapper(SID)
    start(mapper)
    record = completed() if source == 'completed' else response()
    payload = record['payload']['item'] if source == 'completed' else record['payload']
    block = 'Text' if source == 'completed' else 'output_text'
    payload['content'] = [{'type': block, 'text': 'First.'},
                          {'type': 'reasoning', 'text': 'Private.'},
                          {'type': block, 'text': 'Second.'}]
    events = mapper.record(record)
    assert kinds(events) == ['assistant_text']
    assert events[0]['text'] == 'First.\nSecond.'
    assert events[0]['phase'] == 'commentary'
    assert events[0]['item_id'] == 'msg_1'


@pytest.mark.parametrize('source', ['native', 'wrapped'])
def test_each_plan_source_preserves_complete_plan_without_its_pair(source):
    mapper = CodexMapper(SID)
    start(mapper, mode='plan')
    text = '# Plan\n1. Inspect source.\n2. Run focused tests.\n3. Review output.'
    record = (event('item_completed', thread_id=SID,
                    item={'type': 'Plan', 'id': 'plan', 'text': '  ' + text + '\n'})
              if source == 'native' else response(
                  '<proposed_plan>\n' + text + '\n</proposed_plan>', 'final_answer', 'plan'))
    events = mapper.record(record)
    assert kinds(events) == ['plan']
    assert events[0]['text'] == text
    assert events[0]['phase'] == 'final_answer'


@pytest.mark.parametrize('text,phase', [
    ('<proposed_plan>Opening tag only with enough body to expose truncation.', 'final_answer'),
    ('Closing tag only with enough body to expose truncation.</proposed_plan>', 'final_answer'),
    ('<proposed_plan>Nested <proposed_plan> opening.</proposed_plan>', 'final_answer'),
    ('<proposed_plan>Nested </proposed_plan> closing.</proposed_plan>', 'final_answer'),
    ('<proposed_plan>This is commentary, not a final plan.</proposed_plan>', 'commentary'),
])
def test_partial_nested_or_commentary_plan_markup_remains_ordinary_prose(text, phase):
    mapper = CodexMapper(SID)
    start(mapper)
    events = mapper.record(response(text, phase))
    assert kinds(events) == ['assistant_text']
    assert events[0]['text'] == text


@pytest.mark.parametrize('questions', [[], tuple(QUESTIONS)])
def test_nonlist_or_empty_question_set_does_not_consume_call(questions):
    mapper = CodexMapper(SID)
    start(mapper, mode='plan')
    before = mapper.to_state()
    assert hook(mapper, 'PreToolUse', tool_name='request_user_input',
                tool_use_id='call_1', tool_input={'questions': questions}) == []
    assert mapper.to_state() == before
    assert kinds(pre(mapper)) == ['question']


@pytest.mark.parametrize('field', ['file_path', 'notebook_path'])
def test_malformed_unicode_path_is_rejected_even_with_valid_description(field):
    mapper = CodexMapper(SID)
    start(mapper)
    before = mapper.to_state()
    assert hook(mapper, 'PreToolUse', tool_name='Edit', tool_use_id='edit',
                tool_input={field: chr(0xd800), 'description': 'Edit file'}) == []
    assert mapper.to_state() == before


@pytest.mark.parametrize('tool,tool_input,want', [
    ('Bash', {'command': 'PRIVATE COMMAND'}, 'Run command'),
    ('exec_command', {'cmd': 'PRIVATE COMMAND'}, 'Run command'),
    ('shell_command', {'command': 'PRIVATE COMMAND'}, 'Run command'),
    ('Write', {'file_path': '/project/INDEX'}, 'INDEX'),
    ('Edit', {'file_path': '/project/app.py/'}, 'app.py'),
    ('MultiEdit', {'file_path': 'app.py'}, 'app.py'),
    ('NotebookEdit', {'notebook_path': '/project/notes.ipynb'}, 'notes.ipynb'),
    ('Edit', {'file_path': '/project/first.py', 'notebook_path': '/project/second.ipynb'}, 'first.py'),
    ('Edit', {}, 'Edit'),
    ('Search', {'file_path': '/project/private'}, 'Search'),
    ('Bash', {'description': '  ' + 'x' * 121 + '  '}, 'x' * 120),
])
def test_tool_summary_is_speakable_and_does_not_expose_full_command_or_path(tool, tool_input, want):
    mapper = CodexMapper(SID)
    start(mapper)
    events = hook(mapper, 'PreToolUse', tool_name=tool, tool_use_id='tool', tool_input=tool_input)
    assert kinds(events) == ['tool']
    assert events[0]['summary'] == want


@pytest.mark.parametrize('pending', [False, True])
def test_item_retention_keeps_512_keys_and_evicts_oldest_unprotected_identity(pending):
    mapper = CodexMapper(SID)
    start(mapper, mode='plan')
    if pending:
        pre(mapper)
    count = 511 if pending else 512
    for index in range(count):
        mapper.record(completed(item_id='item-' + str(index)))
    assert mapper.record(completed(item_id='item-0')) == []
    mapper.record(completed(item_id='newest'))
    assert mapper.record(completed(item_id='item-1')) == []
    assert kinds(mapper.record(completed(item_id='item-0'))) == ['assistant_text']
    if pending:
        assert pre(mapper) == []
        assert kinds(mapper.record(output())) == ['question_complete']


def test_33rd_turn_evicts_oldest_but_preserves_current_live_turn():
    from uuid import UUID
    mapper = CodexMapper(SID)
    start(mapper)
    for index in range(31):
        mapper.record(completed(turn=str(UUID(int=index + 1))))
    assert len(mapper.to_state()['turns']) == 32
    mapper.record(completed(turn=T2))
    state = mapper.to_state()
    assert len(state['turns']) == 32
    assert str(UUID(int=1)) not in state['turns']
    assert mapper.record(completed(item_id='still-live'))[0]['disposition'] == 'live'


@pytest.mark.parametrize('mode', ['plan', 'default'])
def test_task_started_supplies_missing_hook_mode_and_retains_it_on_duplicates(mode):
    mapper = CodexMapper(SID)
    hook(mapper, 'UserPromptSubmit')
    assert start(mapper, mode=mode) == []
    # A later duplicate with a different/unknown mode cannot overwrite native mode.
    assert start(mapper, mode='default' if mode == 'plan' else 'plan') == []
    assert start(mapper, mode='invalid') == []
    restored = CodexMapper.from_state(mapper.to_state())
    assert restored.to_state()['turns'][T1]['mode'] == mode
    assert kinds(pre(restored)) == (['question'] if mode == 'plan' else [])


def test_turn_context_default_mode_and_model_survive_snapshot_restore():
    mapper = CodexMapper(SID)
    start(mapper, mode='plan')
    mapper.record({'type': 'turn_context', 'payload': {
        'turn_id': T1, 'model': 'gpt-6-astra', 'collaboration_mode': {'mode': 'default'}}})
    restored = CodexMapper.from_state(mapper.to_state())
    assert restored.to_state()['turns'][T1]['model'] == 'gpt-6-astra'
    assert pre(restored) == []


@pytest.mark.parametrize('source,reason', [
    ('PostToolUse', 'answered'), ('function_call_output', 'answered'),
    ('Interrupt', 'interrupted'), ('turn_aborted', 'interrupted'),
    ('Stop', 'turn_complete'), ('task_complete', 'turn_complete'),
    ('new_turn', 'superseded'), ('new_question', 'superseded'),
])
def test_each_question_completion_source_independently_closes_matching_question(source, reason):
    mapper = CodexMapper(SID)
    start(mapper, mode='plan')
    pre(mapper)
    if source == 'PostToolUse':
        events = hook(mapper, source, tool_name='request_user_input', tool_use_id='call_1')
    elif source == 'function_call_output':
        events = mapper.record(output())
    elif source in ('Interrupt', 'Stop'):
        events = hook(mapper, source)
    elif source in ('turn_aborted', 'task_complete'):
        events = mapper.record(event(source))
    elif source == 'new_turn':
        events = start(mapper, T2)
    else:
        events = pre(mapper, call_id='next-question')
    assert events[0]['kind'] == 'question_complete'
    assert events[0]['call_id'] == 'call_1'
    assert events[0]['reason'] == reason
    assert mapper.record(output()) == []


@pytest.mark.parametrize('source', ['Interrupt', 'turn_aborted', 'PreToolUse', 'function_call'])
def test_unknown_turn_control_and_questions_are_noops(source):
    mapper = CodexMapper(SID)
    before = mapper.to_state()
    if source == 'function_call':
        events = mapper.record(call())
    elif source == 'turn_aborted':
        events = mapper.record(event(source))
    elif source == 'PreToolUse':
        events = pre(mapper)
    else:
        events = hook(mapper, source)
    assert events == []
    assert mapper.to_state() == before


@pytest.mark.parametrize('source', ['item_completed', 'function_call', 'function_call_output'])
def test_unrelated_record_with_valid_lookalike_payload_does_not_emit_or_consume_identity(source):
    mapper = CodexMapper(SID)
    start(mapper, mode='plan')
    record = completed() if source == 'item_completed' else call() if source == 'function_call' else output()
    record['payload']['type'] = 'unrelated'
    before = mapper.to_state()
    assert mapper.record(record) == []
    assert mapper.to_state() == before
    assert kinds(pre(mapper)) == ['question']


def snapshot_v1(**turn_fields):
    """Committed wire fixture: restoring a prior schema must retain live correlation."""
    return {'schema': 1, 'native_session_id': SID, 'current_turn_id': T1, 'turns': {
        T1: {'status': 'live', 'mode': 'default', 'model': None, 'seen': [],
             'pending_question': None, **turn_fields}}}


@pytest.mark.parametrize('seen,source', [
    (['item:msg_1'], 'item'),
    (['tool:tool_1'], 'tool'),
    (['final:ed251864987c367e9641fbdc89c1d83e9bf0fa2e3eecef8f301c79f619bfac81'], 'final'),
    (['plan:ed251864987c367e9641fbdc89c1d83e9bf0fa2e3eecef8f301c79f619bfac81'], 'plan'),
])
def test_schema_one_retained_identity_fixture_suppresses_replay(seen, source):
    mapper = CodexMapper.from_state(snapshot_v1(seen=seen))
    if source == 'tool':
        events = hook(mapper, 'PreToolUse', tool_name='Bash', tool_use_id='tool_1', tool_input={})
    elif source == 'plan':
        events = mapper.record(event('item_completed', thread_id=SID,
                                    item={'type': 'Plan', 'id': 'plan', 'text': 'Done.'}))
    else:
        events = mapper.record(completed('Done.', 'final_answer' if source == 'final' else 'commentary'))
    assert events == []
    assert mapper.record(completed('Fresh.', item_id='fresh'))[0]['disposition'] == 'live'


def test_empty_schema_one_snapshot_can_restore_and_accept_first_native_start():
    mapper = CodexMapper.from_state({'schema': 1, 'native_session_id': SID,
                                    'current_turn_id': None, 'turns': {}})
    assert kinds(start(mapper)) == ['turn_start']


@pytest.mark.parametrize('corruption', [
    'oversized_turns', 'absent_current', 'bad_turn_uuid', 'nondict_turn',
    'oversized_seen', 'tuple_seen', 'second_live_turn', 'empty_pending', 'closed_pending',
])
def test_restore_rejects_invalid_bounds_identity_and_pending_lifecycle(corruption):
    from uuid import UUID
    state = snapshot_v1()
    turn = state['turns'][T1]
    if corruption == 'oversized_turns':
        for index in range(32):
            state['turns'][str(UUID(int=index + 1))] = {**turn, 'status': 'historical'}
    elif corruption == 'absent_current':
        state['current_turn_id'] = T2
        turn['status'] = 'complete'
    elif corruption == 'bad_turn_uuid':
        state['turns']['bad'] = {**turn, 'status': 'historical'}
    elif corruption == 'nondict_turn':
        state['turns'][T2] = []
    elif corruption == 'oversized_seen':
        turn['seen'] = ['item:' + str(index) for index in range(513)]
    elif corruption == 'tuple_seen':
        turn['seen'] = ('item:one',)
    elif corruption == 'second_live_turn':
        state['turns'][T2] = deepcopy(turn)
    elif corruption == 'empty_pending':
        turn.update(mode='plan', pending_question='', seen=['call:'])
    else:
        turn.update(status='complete', mode='plan', pending_question='call_1', seen=['call:call_1'])
    with pytest.raises(ValueError):
        CodexMapper.from_state(state)


def test_native_default_start_cannot_be_reclassified_by_duplicate_plan_start():
    mapper = CodexMapper(SID)
    start(mapper, mode='default')
    assert start(mapper, mode='plan') == []
    assert pre(mapper) == []
    restored = CodexMapper.from_state(mapper.to_state())
    assert pre(restored) == []


@pytest.mark.parametrize('reviewer', ['auto_review', 'user', None, 'unknown', True, {}, []])
def test_native_permission_reviewer_is_authoritative_per_turn_and_restores(reviewer):
    mapper = CodexMapper(SID)
    start(mapper)
    mapper.record({'type': 'turn_context', 'payload': {
        'turn_id': T1, 'approvals_reviewer': reviewer}})
    mapper = CodexMapper.from_state(mapper.to_state())
    permission = dict(tool_name='exec_command', tool_input={})
    assert kinds(hook(mapper, 'PermissionRequest', **permission)) == (
        [] if reviewer == 'auto_review' else ['permission'])
    start(mapper, T2)
    assert kinds(hook(mapper, 'PermissionRequest', T2, **permission)) == ['permission']


@pytest.mark.parametrize('next_reviewer', ['user', None, 'unknown', True, {}, []])
def test_native_permission_reviewer_explicit_invalid_or_manual_clears_auto(next_reviewer):
    mapper = CodexMapper(SID); start(mapper)
    for reviewer in ['auto_review', next_reviewer]:
        mapper.record({'type': 'turn_context', 'payload': {
            'turn_id': T1, 'approvals_reviewer': reviewer}})
    assert kinds(hook(mapper, 'PermissionRequest', tool_name='exec_command', tool_input={})) == ['permission']


def test_native_permission_ignores_hook_and_other_turn_reviewer_claims():
    mapper = CodexMapper(SID); start(mapper)
    mapper.record({'type': 'turn_context', 'payload': {
        'turn_id': T2, 'approvals_reviewer': 'auto_review'}})
    assert kinds(hook(mapper, 'PermissionRequest', approvals_reviewer='auto_review',
                      tool_name='exec_command', tool_input={})) == ['permission']


@pytest.mark.parametrize('reviewer', ['bogus', True, {}, []])
def test_native_permission_restore_rejects_malformed_reviewer(reviewer):
    mapper = CodexMapper(SID); start(mapper)
    state = mapper.to_state(); state['turns'][T1]['approvals_reviewer'] = reviewer
    with pytest.raises(ValueError): CodexMapper.from_state(state)


def test_native_permission_legacy_snapshot_retains_manual_handling():
    mapper = CodexMapper(SID); start(mapper)
    state = mapper.to_state(); state['turns'][T1].pop('approvals_reviewer', None)
    restored = CodexMapper.from_state(state)
    assert kinds(hook(restored, 'PermissionRequest', tool_name='exec_command', tool_input={})) == ['permission']
