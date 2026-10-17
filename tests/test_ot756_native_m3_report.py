"""host-only classifier tests. Synthetic records are never boot evidence.

No firmware, CPU, Unicorn instance, endpoint or native observer is constructed.
The complete journal exercises the evidence schema, not native execution.
"""
from collections import Counter
from copy import deepcopy
from hashlib import sha256
import json

import pytest

from ot756.validation.m3_report import classify_native_m3, write_native_m3_reports


WORKER, GENERATION, ROUTE = 0x1DBC, 4, 14
NODE, HANDLE, RECORD = 0x58E8, 0x100, 0x031667CC
STACK, STACK_SIZE = 0x0314B64C, 0x5DC
ENTRY, TARGET = 0x03B7E249, 0x03B7E26C
TIMER = 'source19_timer_join_'
SOURCE0 = 'm3_source0_'
IMAGE = 'fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880'


def identity(pc, width=2, raw=None):
    """Synthetic identity assertion; deliberately contains no firmware bytes."""
    if raw is None:
        if 0x03800000 <= pc and pc+width <= 0x04000000:
            raw = pc - 0x03000000
        else:
            raw = next((source+pc-base for base, source, size in (
                (0, 0xC00000, 0x4F4), (0x033C9958, 0xFF731C, 0x5260),
                (0x3200, 0xFEFF54, 0xEC), (0xD0C8, 0xFCC624, 0x1B17C))
                if base <= pc and pc+width <= base+size), pc)
    return dict(runtime=pc, raw=raw, size=width, matches=True,
                sha256=sha256(f'synthetic-host:{pc}:{width}'.encode()).hexdigest())


def cpu(pc, *, sp=STACK+STACK_SIZE-0x20, lr=TARGET+1, cpsr=0x33):
    registers = [0] * 16
    registers[10], registers[13], registers[14], registers[15] = STACK, sp, lr, pc
    return dict(registers=registers, cpsr=cpsr)


def context(pc, *, sp=STACK+STACK_SIZE-0x20, lr=TARGET+1, cpsr=0x33):
    return dict(pc=pc, sp=sp, lr=lr, cpsr=cpsr, mode=cpsr & 31,
                state='Thumb' if cpsr & 32 else 'ARM')


def event_named(journal, label):
    return next(e for e in journal['events'] if e['event'] == label)


def reindex(journal):
    """Record IDs are host emission order; hook sequence can have aliases."""
    for i, event in enumerate(journal['events'], 1):
        event['record_id'] = i
    journal['counts'] = dict(Counter(e['event'] for e in journal['events']))
    return journal


def host_observation(*, pending=True, poll_before_free=False, selected=True, same_hook=False):
    """Complete explicitly synthetic HOST journal, independent of collector code."""
    events = []
    time_bias = 2048
    program = dict(generation=GENERATION, loaded=9, prior_delta=10, commit_frame=2,
        commit_ticks=2336, commit_epoch=73, duration_frames=10, due_frame=12,
        due_ticks=12320, arm_ticks=32, arm_epoch=1, node=NODE, handle=HANDLE,
        tcb=0x1FFC, sp=0x3C2D0, source1_generation=2)
    def add(label, pc, width=2, predecessor=None, **fields):
        sequence = (events[-1]['sequence'] + 1) if events else 1
        ticks = time_bias+sequence*32
        item = dict(record_id=len(events)+1, sequence=sequence, event=label,
            context=context(pc, cpsr=0x13 if width == 4 and label.startswith('native_prefix_') else 0x33),
            current_tcb=WORKER, instruction_entries=sequence, board_ticks=ticks,
            board_epoch=ticks//32, control_word=0,
            original_instruction=identity(pc, width))
        if predecessor is not None:
            item.update(previous_instruction=predecessor, expected_previous=predecessor,
                        previous_matches=True)
        item.update({key: deepcopy(value) for key, value in fields.items()}); events.append(item)
        return item
    def timer(label, pc, width=2, predecessor=None, **fields):
        item = add(TIMER+label, pc, width, predecessor,
                   route_id=ROUTE, generation=GENERATION, **fields)
        if not label.startswith(('native_worker1003_', 'native_owned_')):
            item['current_tcb'] = 0x1FFC
        return item
    def source(label, pc, width=2, predecessor=None, **fields):
        nonlocal time_bias
        if label == 'irq0_handler_entered':
            time_bias = 12000
        item = add(SOURCE0+label, pc, width, predecessor, generation=GENERATION,
                   program=program, irq={'depth': 0}, **fields)
        item['current_tcb'] = WORKER if label == 'head_delta_zero_retired' else 0x1FFC
        return item

    add('native_prefix_reset_vector', 0, 4)
    add('native_prefix_reset_handler', 0x03C005AC, 4)
    copies = [identity(pc, n, raw) for pc, raw, n in (
        (0, 0xC00000, 0x4F4), (0x033C9958, 0xFF731C, 0x5260),
        (0x3200, 0xFEFF54, 0xEC), (0xD0C8, 0xFCC624, 0x1B17C))]
    add('native_prefix_runtime_relocation', 0x03C00868, 4,
        relocation_copies=copies, remapped=True)
    add('native_prefix_kernel_entry', 0x03B7FC50)
    initial_words = [0, 0, 0, 0, 0, 0, STACK, 0, 0, 0x03B80EE1]
    task = dict(address=WORKER, stack_base=STACK, stack_bytes=STACK_SIZE,
        saved_sp=STACK+STACK_SIZE-0x28, frame_words_r4_to_r12_lr=initial_words)
    add('frame_initialized', 0x03B81084, tcb=task, entry_pointer=ENTRY,
        initialized_shape_valid=True)
    add('runnable_admission_entry', 0x03B80E30, tcb=task)
    add('saved_entry_entered', ENTRY & ~1, tcb=task, expected_entry=ENTRY,
        identity=identity(ENTRY & ~1))
    add('saved_entry_next_instruction', ENTRY+1, previous_entry={'tcb': WORKER},
        next_identity=identity(ENTRY+1))
    source('timer_program_committed', 0x1BD18, predecessor=(0x1BD16, 2))
    source('timer_program_updater_returned', 0x16EE6, 4, (0x1BD18, 2))
    source('irq0_handler_entered', 0x16BD4)
    source('irq0_first_status_retired', 0x16BDA, predecessor=(0x16BD8, 2), result=8)
    source('irq0_expiry_notification_call', 0x16DA6, 4)
    timer('native_event1_producer_call', 0x03B7DCF4, 4, (0x03B7DCF2, 2), active_program=program)
    timer('native_type2_record_complete', 0x03B76AD6, 4, (0x03B76AD4, 2))
    timer('native_source19_request_retired', 0x03B76ADE, predecessor=(0x03B76ADC, 2))
    source('irq0_final_status_retired', 0x16BF0, predecessor=(0x16BEE, 2), result=0x8000)
    source('irq0_handler_returned', 0x214, predecessor=(0x16BF4, 2))
    timer('native_source19_request_clear_retired', 0x1392C, predecessor=(0x1392A, 2))
    dispatch = timer('native_type2_event1_dispatch_call', 0x139A8, 4, (0x139A6, 2), record=RECORD,
        record_fields={'kind': 2, 'event': 0x03169D70, 'mask': 1},
        event_address=0x03169D70, mask=1)
    dispatch['context'] = context(0x139A8, sp=0x3C2E0, lr=0x1397F)
    timer('native_event1_wait_match_call', 0x03B7F934, 4, (0x03B7F932, 2),
        wait={'owner': WORKER, 'mask': 1, 'mode': 2})
    owner_loaded = timer('native_event1_wait_owner_loaded', 0x03B7F986,
        predecessor=(0x35C, 4), before_blocked_bit2=True,
        return_code_identities=[identity(pc, n) for pc, n in (
            (0x344, 0x1C), (0x3A0, 0x10), (0x03C00970, 8), (0x03C00A00, 4))])
    owner_loaded['context'] = context(0x03B7F986, sp=0x3C2A8, lr=0x03B7F987)
    timer('native_event1_wait_bit_clear_retired', 0x03B7F99E,
        predecessor=(0x03B7F99C, 2), current_blocked_bit2=False)
    timer('native_event1_owner_admission_entered', 0x03B80E30,
        predecessor=(0x03B7F9A0, 4), generic_resume_join_tcb=WORKER)
    publication = add('pending_node_published' if pending else 'runnable_direct_state_published',
        0x03B80EA4 if pending else 0x03B80E58, tcb=task, pending_head=WORKER+0x2C)
    publication['current_tcb'] = 0x1FFC

    # Typed synthetic architectural return from the SAME service generation.
    return_sp, return_pc = 0x0314F520, 0x03CD6738
    returned_cpu = cpu(return_pc, sp=return_sp+0x34, lr=0x03CD6737)
    returned_cpu['registers'][6], returned_cpu['registers'][10] = 0x03162BD4, 0x0314E948
    values = [0x33]+returned_cpu['registers'][:9]+[
        returned_cpu['registers'][12], returned_cpu['registers'][14], return_pc]
    returned = dict(target=return_pc, expected_cpu=returned_cpu,
        frame_sp=return_sp, frame_hex=b''.join(n.to_bytes(4, 'little') for n in values).hex(),
        irq_entries=2, current_tcb=0x1FFC, original_instruction=identity(0, 0x4F4),
        service_window=dict(irq_entry=2, vector_sequence=11, generations=[GENERATION],
                            vector_identity=identity(0x18, 4)))
    item = add('irq_return_entered', return_pc, returned=returned,
        identity=identity(return_pc), actual_cpu=returned_cpu)
    item['context'] = context(return_pc, sp=return_sp+0x34, lr=0x03CD6737)
    item['current_tcb'] = 0x1FFC
    return_next = add('irq_return_next_instruction', return_pc+2, returned=returned,
        identity=identity(return_pc+2))
    return_next['context'] = context(return_pc+2, sp=return_sp+0x34, lr=0x03CD6737)
    return_next['current_tcb'] = 0x1FFC
    if pending and not selected:
        add('ready_queue_entry', 0x03B8090C, tcb=task)
    elif pending:
        selection = add('pending_selected_switch_call', 0x03B802D0, 4, (0x03B802CE, 2),
            selection=dict(target_tcb=WORKER, selected_node=WORKER+0x2C,
                current_node=0x1FFC+0x2C, remaining=0, scheduler_offset=0x2C), tcb=task)
        selection['current_tcb'] = 0x1FFC
    resume_target = TARGET if same_hook else 0x03B80F26
    resume_sp = STACK+STACK_SIZE-0x20 if same_hook else 0x0314BB80
    restored_words = [4, 5, 6, 7, 8, 9, STACK, 11, 12, resume_target+1]
    restored_task = dict(task, saved_sp=resume_sp-0x28,
        frame_words_r4_to_r12_lr=restored_words,
        frame_hex=b''.join(n.to_bytes(4, 'little') for n in restored_words).hex())
    switch = dict(switch_id=300, old_tcb=0x1FFC, new_tcb=WORKER,
                  target_before_restore=deepcopy(restored_task))
    if pending and selected:
        switch.update(entry_previous=(0x03B802D0, 4), entry_lr=0x03B802D5)
    switched = add('switch_entry', 0x03B80F0C, switch=switch)
    switched['current_tcb'] = 0x1FFC
    if pending and selected:
        switched['context']['lr'] = 0x03B802D5
    before_bx = cpu(0x03B69FD4, sp=resume_sp, lr=resume_target+1, cpsr=0x13)
    before_bx['registers'][4:13] = restored_words[:9]
    restored = add('register_frame_restored', 0x03B69FD4, 4, tcb=restored_task, switch=switch,
        restored_values_match_saved_frame=True,
        restored_registers_r4_to_r12_lr=restored_words, actual_cpu_before_bx=before_bx)
    restored['context'] = context(0x03B69FD4, sp=resume_sp, lr=resume_target+1, cpsr=0x13)
    resume_cpu = deepcopy(before_bx)
    resume_cpu['registers'][15], resume_cpu['cpsr'] = resume_target, 0x33
    resume = dict(tcb=WORKER, target=resume_target, switch=switch, frame=restored_task,
                  expected_cpu=resume_cpu)
    if same_hook:
        wait_return = timer('native_worker1003_event_wait_return', TARGET, 4)
        wait_return['context'] = context(TARGET, sp=resume_sp, lr=resume_target+1)
    entered = add('native_resume_entered', resume_target, 4, resume=resume,
                  actual_cpu=resume_cpu, identity=identity(resume_target, 4))
    entered['context'] = context(resume_target, sp=resume_sp, lr=resume_target+1)
    if same_hook:
        # Source19 emits first at the SAME pre-instruction hook.
        for key in ('sequence', 'context', 'instruction_entries', 'board_ticks', 'board_epoch'):
            entered[key] = deepcopy(wait_return[key])
    followup = dict(deepcopy(resume), entered_sequence=entered['sequence'])
    # Both original resume instructions are BLs; their actual callee follows.
    next_pc = 0x03C00960 if same_hook else 0x03B38CCC
    next_resume = add('native_resume_next_instruction', next_pc, resume=followup,
        next_identity=identity(next_pc))
    next_resume['context'] = context(next_pc, sp=resume_sp, lr=resume_target+5)
    if not same_hook:
        timer('native_worker1003_event_wait_return', TARGET, 4)
    work = timer('native_worker1003_relative_work_call', 0x03B7E27C, 4, (0x03C0096C, 2),
        return_code_identities=[identity(pc, n) for pc, n in ((0x03C00968, 6), (0x03C009FC, 4))])
    work['context'] = context(0x03B7E27C, sp=STACK+STACK_SIZE-0x20, lr=0x03B7E27D)
    source('head_delta_zero_retired', 0x03B7DDDC, predecessor=(0x03B7DDDA, 2),
        timer_head=NODE, head_delta=0)
    timer('native_owned_node_callback_call', 0x03B7DE18, 4, (0x03B7DE16, 2))
    timer('native_owned_callback_flag_store_retired', 0x03CD66D0,
        predecessor=(0x03CD66CE, 2), callback_flag=1)
    terminal = [('native_owned_one_shot_free_store_retired', 0x03B7E0C4, (0x03B7E0C2, 2)),
                ('native_task1002_flag_poll_exit', 0x03CD673C, (0x03CD673A, 2))]
    if poll_before_free:
        terminal.reverse()
    for label, pc, previous in terminal:
        timer(label, pc, predecessor=previous, callback_flag=1)
    journal = reindex(dict(schema_version=1, origin='original reset', firmware_sha256=IMAGE,
        observer_mutates_guest=False, complete_m3=False, events=events,
        counts={}, omitted={}, observer_errors=[],
        start=dict(cpu=cpu(0, sp=0, lr=0, cpsr=0xD3), remapped=False,
            quanta=0, instruction_entries=0, irq_entries=0, reset_identity=identity(0, 4, 0xC00000)),
        source19_timer_join={'route': dict(id=ROUTE, generation=GENERATION, worker=WORKER, producer_tcb=0x1FFC,
            record=RECORD, node=NODE, handle=HANDLE, freed=True, completed=True)}))
    final = journal['events'][-1]
    stop_cpu = cpu(final['context']['pc'], sp=final['context']['sp'], lr=final['context']['lr'],
                   cpsr=final['context']['cpsr'])
    stop_cpu['registers'][10] = 0x0314E948 if final['current_tcb'] == 0x1FFC else STACK
    journal['stop'] = dict(context=deepcopy(final['context']),
        original_instruction=deepcopy(final['original_instruction']), checked_record_id=final['record_id'],
        cpu_before=stop_cpu, cpu_after=deepcopy(stop_cpu), board_ticks=final['board_ticks'],
        board_epoch=final['board_epoch'], instruction_entries=final['instruction_entries'],
        pre_instruction=True, guest_mutation=False, accounting='Synthetic host diagnostic stop receipt')
    return journal


@pytest.mark.parametrize('pending,poll_first,selected,same_hook', [
    (False, False, False, True), (True, False, False, True),
    (True, False, True, False), (True, True, True, False),
])
def test_complete_synthetic_host_journal_is_scoped_only(pending, poll_first, selected, same_hook):
    journal = host_observation(pending=pending, poll_before_free=poll_first, selected=selected, same_hook=same_hook)
    protected = deepcopy(journal)
    result = classify_native_m3(journal)
    assert result['status'] == 'PASS'
    assert result['complete_m3'] is False
    assert result['foundation_gate'] == 'G1_SEPARATE_NOT_RUN_BY_THIS_SCENARIO'
    assert set(c['status'] for c in result['criteria'].values()) == {'PASS'}
    assert journal == protected
    json.dumps(result)


@pytest.mark.parametrize('name', [
    'native_prefix_reset_vector', 'native_prefix_runtime_relocation', 'frame_initialized',
    TIMER+'native_type2_event1_dispatch_call', 'pending_node_published',
    'register_frame_restored', 'native_resume_next_instruction',
    SOURCE0+'irq0_final_status_retired', SOURCE0+'head_delta_zero_retired',
    'irq_return_entered', TIMER+'native_owned_one_shot_free_store_retired',
    TIMER+'native_task1002_flag_poll_exit',
])
def test_missing_required_stage_cannot_reuse_another_success(name):
    journal = host_observation()
    journal['events'] = [e for e in journal['events'] if e['event'] != name]
    assert classify_native_m3(reindex(journal))['status'] != 'PASS'


@pytest.mark.parametrize('mutation', [
    'missing-identity', 'wrong-identity-pc', 'identity-truthy', 'numeric-status-float',
    'numeric-mask-bool', 'switch-id-bool', 'frame-word-float', 'cross-generation',
    'cross-switch', 'same-hook-alias', 'unrelated-irq', 'bad-return-frame',
    'actual-cpu-differs', 'missing-reset-start', 'relocation-alias', 'critical-cap',
    'nested-program-generation', 'program-replaced-after-first',
    'pre-due-service', 'same-epoch-final',
    'journal-cap', 'record-reordered', 'predecessor-differs', 'old-node-not-freed',
])
def test_malformed_or_unrelated_host_evidence_never_passes(mutation):
    j = host_observation(same_hook=mutation == 'same-hook-alias')
    get = lambda label: event_named(j, label)
    if mutation == 'missing-identity':
        get('native_resume_entered').pop('original_instruction')
    elif mutation == 'wrong-identity-pc':
        get('native_resume_entered')['original_instruction'] = identity(0)
    elif mutation == 'identity-truthy':
        get('native_resume_entered')['identity']['matches'] = 1
    elif mutation == 'numeric-status-float':
        get(SOURCE0+'irq0_first_status_retired')['result'] = 8.0
    elif mutation == 'numeric-mask-bool':
        get(TIMER+'native_event1_wait_match_call')['wait']['mask'] = True
    elif mutation == 'switch-id-bool':
        get('switch_entry')['switch']['switch_id'] = True
    elif mutation == 'frame-word-float':
        get('register_frame_restored')['restored_registers_r4_to_r12_lr'][0] = 4.0
    elif mutation == 'cross-generation':
        get(TIMER+'native_type2_event1_dispatch_call')['generation'] += 1
    elif mutation == 'cross-switch':
        get('native_resume_next_instruction')['resume']['switch']['switch_id'] += 1
    elif mutation == 'same-hook-alias':
        get(TIMER+'native_worker1003_event_wait_return')['board_ticks'] += 1
    elif mutation == 'unrelated-irq':
        for event in j['events']:
            if event['event'].startswith('irq_return_'):
                event['returned']['service_window']['generations'] = [1]
    elif mutation == 'bad-return-frame':
        get('irq_return_entered')['returned']['frame_hex'] = '00'*0x34
    elif mutation == 'actual-cpu-differs':
        get('native_resume_entered')['actual_cpu']['registers'][0] ^= 1
    elif mutation == 'missing-reset-start':
        j.pop('start')
    elif mutation == 'relocation-alias':
        get('native_prefix_runtime_relocation')['relocation_copies'][0]['raw'] += 4
    elif mutation == 'critical-cap':
        j['omitted']['critical'] = 1
    elif mutation == 'nested-program-generation':
        get(SOURCE0+'timer_program_committed')['program']['generation'] += 1
    elif mutation == 'program-replaced-after-first':
        get(SOURCE0+'irq0_final_status_retired')['program']['handle'] += 1
    elif mutation == 'pre-due-service':
        first = get(SOURCE0+'irq0_handler_entered')
        first['board_ticks'] = first['program']['due_ticks']-32
        first['board_epoch'] = first['board_ticks']//32
    elif mutation == 'same-epoch-final':
        get(SOURCE0+'irq0_final_status_retired')['board_epoch'] = get(SOURCE0+'irq0_first_status_retired')['board_epoch']
    elif mutation == 'journal-cap':
        j['events'] = [deepcopy(j['events'][0]) for _ in range(4097)]
    elif mutation == 'record-reordered':
        j['events'][2]['record_id'] = 1
    elif mutation == 'predecessor-differs':
        get(TIMER+'native_owned_node_callback_call')['previous_instruction'] = (0, 2)
    elif mutation == 'old-node-not-freed':
        j['source19_timer_join']['route']['freed'] = False
    assert classify_native_m3(j)['status'] != 'PASS'


def test_unrelated_early_irq_cannot_replace_the_selected_timer_return():
    j = host_observation()
    returned = [deepcopy(e) for e in j['events'] if e['event'].startswith('irq_return_')]
    for event in returned:
        event['returned']['service_window']['generations'] = [1]
    j['events'] = returned + [e for e in j['events'] if not e['event'].startswith('irq_return_')]
    for i, event in enumerate(j['events'], 1):
        event['sequence'] = i
    assert classify_native_m3(reindex(j))['status'] != 'PASS'


def test_background_omission_does_not_remove_complete_selected_route():
    j = host_observation()
    j['omitted']['background'] = 200
    assert classify_native_m3(j)['status'] == 'PASS'


@pytest.mark.parametrize('execution_change', [
    'complete', 'guest-trap', 'budget', 'interrupted', 'fingerprint', 'reset', 'cleanup', 'serialization',
])
def test_artifact_finalizer_keeps_guest_exit_separate_and_checks_identity(tmp_path, execution_change):
    execution = dict(original_reset=True, run_result='native_m3_observed', run_exit_status=0,
                     validation_host_stop=True, guest_result=None, guest_exit_status=None,
                     code_fingerprint_before='a'*64, code_fingerprint_after='a'*64)
    if execution_change == 'guest-trap':
        execution.update(run_result='strict unsupported access', run_exit_status=1,
            validation_host_stop=False, guest_result='strict unsupported access', guest_exit_status=1)
    elif execution_change in ('budget', 'interrupted'):
        code = 2 if execution_change == 'budget' else 130
        execution.update(run_result=execution_change, run_exit_status=code,
            validation_host_stop=False, guest_result=execution_change, guest_exit_status=code)
    elif execution_change == 'fingerprint':
        execution['code_fingerprint_after'] = 'b'*64
    elif execution_change == 'reset':
        execution['original_reset'] = False
    elif execution_change == 'cleanup':
        execution['observer_cleanup_error'] = 'host-only cleanup failure'
    elif execution_change == 'serialization':
        execution['unserializable_host_metadata'] = object()
    result = write_native_m3_reports(tmp_path, host_observation(), execution)
    expected = {'complete': 'PASS', 'budget': 'BUDGET_EXHAUSTED', 'interrupted': 'STOPPED'}
    assert result['status'] == expected.get(execution_change, 'FAIL')
    assert result['join_status'] == 'PASS'
    if execution_change != 'serialization':
        assert result['execution'] == execution
    else:
        assert result['execution']['run_exit_status'] == 0
        assert result['execution']['guest_exit_status'] is None
    payload = (tmp_path/'native-m3-events.json').read_bytes()
    assert result['detailed_sha256'] == sha256(payload).hexdigest()
    assert json.loads((tmp_path/'native-m3-report.json').read_text()) == result


def test_artifact_write_error_is_host_failure_and_preserves_original_guest_result(tmp_path):
    output = tmp_path/'not-a-directory'; output.write_bytes(b'untouched')
    execution = dict(original_reset=True, run_result='strict guest stop', run_exit_status=1,
        validation_host_stop=False, guest_result='strict guest stop', guest_exit_status=1,
        code_fingerprint_before='a'*64, code_fingerprint_after='a'*64)
    result = write_native_m3_reports(output, host_observation(), execution)
    assert result['status'] == 'FAIL' and result['join_status'] == 'PASS'
    assert result['execution']['guest_result'] == 'strict guest stop'
    assert result['execution']['guest_exit_status'] == 1
    assert output.read_bytes() == b'untouched'
