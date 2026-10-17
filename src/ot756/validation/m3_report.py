"""pure native-M3 evidence joins, never a guest driver.

Intended package module ot756.validation.m3_report. PASS is the explicitly
scoped native scenario. It does not certify separate IRQ contracts or G1.
"""
from .m3_timer import TIMER_JOIN_POINTS

NATIVE_SITES = {
    'native_prefix_reset_vector': (0,4,None),
    'native_prefix_reset_handler': (0x03C005AC,4,None),
    'native_prefix_runtime_relocation': (0x03C00868,4,None),
    'native_prefix_kernel_entry': (0x03B7FC50,2,None),
    'frame_initialized': (0x03B81084,2,None),
    'runnable_admission_entry': (0x03B80E30,2,None),
    'runnable_direct_state_published': (0x03B80E58,2,None),
    'pending_node_published': (0x03B80EA4,2,None),
    'pending_selected_switch_call': (0x03B802D0,4,(0x03B802CE,2)),
    'ready_queue_entry': (0x03B8090C,2,None),
    'switch_entry': (0x03B80F0C,2,None),
    'register_frame_restored': (0x03B69FD4,4,None),
    'm3_source0_timer_program_committed': (0x1BD18,2,(0x1BD16,2)),
    'm3_source0_timer_program_updater_returned': (0x16EE6,4,(0x1BD18,2)),
    'm3_source0_irq0_handler_entered': (0x16BD4,2,None),
    'm3_source0_irq0_first_status_retired': (0x16BDA,2,(0x16BD8,2)),
    'm3_source0_irq0_expiry_notification_call': (0x16DA6,4,None),
    'm3_source0_irq0_final_status_retired': (0x16BF0,2,(0x16BEE,2)),
    'm3_source0_irq0_handler_returned': (0x214,2,(0x16BF4,2)),
    'm3_source0_head_delta_zero_retired': (0x03B7DDDC,2,(0x03B7DDDA,2)),
}
NATIVE_SITES.update({'source19_timer_join_'+label:(pc,width,predecessor)
                     for pc,(label,width,predecessor) in TIMER_JOIN_POINTS.items()})


def _integer(value):
    return type(value) is int and value >= 0


def _identity(value):
    return (type(value) is dict and value.get('matches') is True
        and all(_integer(value.get(k)) for k in ('runtime', 'raw', 'size'))
        and value['size'] > 0 and type(value.get('sha256')) is str
        and len(value['sha256']) == 64
        and all(c in '0123456789abcdef' for c in value['sha256']))


def _native_types(value):
    """Bounded exact scalar grammar; native evidence has no float quantities."""
    booleans = {'matches','bootstrap','initialized_shape_valid',
        'dynamic_entry_observer_installed_before_enqueue','restored_values_match_saved_frame',
        'owner_wait_list_matches','before_blocked_bit2','current_blocked_bit2',
        'selected_buffer_matches','previous_matches','freed','completed','remapped',
        'observer_mutates_guest','complete_m3','pre_instruction','guest_mutation'}
    budget = [2_000_000]
    def visit(item, name=None, depth=0):
        budget[0] -= 1
        if budget[0] < 0 or depth > 20:
            return False
        if item is None:
            return True
        if type(item) is bool:
            return name in booleans
        if type(item) is int:
            return item >= 0 and name not in booleans
        if type(item) is str:
            return len(item) <= 4096
        if type(item) in (list,tuple):
            return len(item) <= 4096 and all(visit(v,name,depth+1) for v in item)
        if type(item) is dict:
            return len(item) <= 4096 and all(
                (type(k) is str or type(k) is int and k >= 0)
                and visit(v,k,depth+1) for k,v in item.items())
        return False
    return visit(value)


def _cpu(value):
    return (type(value) is dict and set(value) == {'registers','cpsr'}
        and type(value['registers']) is list and len(value['registers']) == 16
        and all(type(n) is int and 0 <= n <= 0xFFFFFFFF for n in value['registers'])
        and type(value['cpsr']) is int and 0 <= value['cpsr'] <= 0xFFFFFFFF)


PROGRAM_FIELDS = {'generation','loaded','prior_delta','commit_frame','commit_ticks',
    'commit_epoch','duration_frames','due_frame','due_ticks','arm_ticks','arm_epoch',
    'node','handle','tcb','sp','source1_generation'}


def _program(value, generation):
    return (type(value) is dict and set(value) == PROGRAM_FIELDS
        and all(_integer(n) for n in value.values()) and value['generation'] == generation
        and generation > 0 and value['loaded'] <= 0x1FFFFFF
        and value['loaded'] == max(value['prior_delta']-1,0)
        and value['duration_frames'] == value['loaded']+1
        and value['due_frame'] == value['commit_frame']+value['duration_frames']
        and value['due_ticks'] == value['arm_ticks']+value['due_frame']*1024
        and value['commit_ticks'] >= value['arm_ticks']
        and 0 < value['arm_epoch'] <= value['commit_epoch'] <= value['commit_ticks']
        and value['commit_frame'] == (value['commit_ticks']-value['arm_ticks'])//1024
        and 0 < value['source1_generation'] <= value['commit_frame']
        and 0x58E8 <= value['node'] < 0x5E48 and (value['node']-0x58E8)%0x20 == 0
        and value['handle'] <= 0xFFFF
        and value['handle'] & 0xFF == (value['node']-0x58E8)//0x20
        and 0x1A3C <= value['tcb'] < 0x26BC and (value['tcb']-0x1A3C)%0x40 == 0
        and value['sp'] == 0x3C2D0)


def _code_identities(value, coordinates):
    return (type(value) is list and len(value) == len(coordinates)
        and all(_identity(item) for item in value)
        and [(item['runtime'],item['size']) for item in value] == coordinates)


def _stop_receipt(observation):
    stop = observation.get('stop')
    events = observation.get('events')
    if (type(stop) is not dict or type(events) is not list or not events
            or not _context(stop) or stop.get('pre_instruction') is not True
            or stop.get('guest_mutation') is not False
            or not _cpu(stop.get('cpu_before')) or stop.get('cpu_after') != stop['cpu_before']
            or stop.get('checked_record_id') != events[-1].get('record_id')
            or any(not _integer(stop.get(key)) for key in (
                'checked_record_id','board_ticks','board_epoch','instruction_entries'))
            or stop['board_ticks'] < events[-1].get('board_ticks',0)
            or stop['board_epoch'] < events[-1].get('board_epoch',0)
            or stop['instruction_entries'] < events[-1].get('instruction_entries',0)):
        return False
    registers = stop['cpu_before']['registers']
    return all(stop['context'].get(key) == value for key,value in (
        ('pc',registers[15]),('sp',registers[13]),('lr',registers[14]),
        ('cpsr',stop['cpu_before']['cpsr'])))


def _context(event):
    context = event.get('context')
    identity = event.get('original_instruction')
    return (type(context) is dict and all(_integer(context.get(k)) for k in ('pc','sp','lr','cpsr','mode'))
        and context.get('state') in ('ARM','Thumb') and context['mode'] == context['cpsr'] & 31
        and context['state'] == ('Thumb' if context['cpsr'] & 32 else 'ARM')
        and _identity(identity) and identity['runtime'] == context['pc']
        and identity['size'] in (2,4)
        and (context['state'] != 'ARM' or identity['size'] == 4)
        and context['pc'] % (2 if context['state'] == 'Thumb' else 4) == 0)


def _return_proof(event, generation):
    returned = event.get('returned')
    if type(returned) is not dict:
        return False
    window = returned.get('service_window')
    expected = returned.get('expected_cpu')
    raw = returned.get('frame_hex')
    if (type(window) is not dict or not _identity(window.get('vector_identity'))
            or window['vector_identity']['runtime'] != 0x18 or window['vector_identity']['size'] != 4
            or not _integer(window.get('irq_entry')) or not _integer(window.get('vector_sequence'))
            or window['vector_sequence'] >= event['sequence']
            or type(window.get('generations')) is not list or generation not in window['generations']
            or not _cpu(expected) or event.get('actual_cpu') != expected
            or not _integer(returned.get('frame_sp')) or returned['frame_sp'] & 3
            or not _integer(returned.get('irq_entries')) or returned['irq_entries'] < window['irq_entry']
            or not _identity(returned.get('original_instruction'))
            or type(raw) is not str or len(raw) != 0x34*2):
        return False
    try:
        frame = bytes.fromhex(raw)
    except ValueError:
        return False
    words = [int.from_bytes(frame[i:i+4],'little') for i in range(0,0x34,4)]
    cpu = expected['registers']
    return (len(frame) == 0x34 and words[0] & 31 == 0x13
        and expected['cpsr'] == words[0] and cpu[:9] == words[1:10]
        and cpu[12] == words[10] and cpu[13] == returned['frame_sp']+0x34 and cpu[14] == words[11]
        and cpu[15] == (words[12] & (~1 if words[0] & 32 else ~3))
        and returned.get('target') == cpu[15]
        and event['context']['pc'] == cpu[15] and event['context']['sp'] == cpu[13]
        and event['context']['lr'] == cpu[14] and event['context']['cpsr'] == expected['cpsr'])


def _resume_proof(restored, resumed, next_resume):
    before = restored.get('actual_cpu_before_bx')
    resume = resumed.get('resume')
    frame = restored.get('tcb')
    if (not _cpu(before) or type(resume) is not dict or type(frame) is not dict
            or resume.get('frame') != frame or not _cpu(resume.get('expected_cpu'))
            or not _integer(frame.get('saved_sp')) or frame['saved_sp'] & 3
            or type(frame.get('frame_words_r4_to_r12_lr')) is not list
            or len(frame['frame_words_r4_to_r12_lr']) != 10):
        return False
    words = frame['frame_words_r4_to_r12_lr']
    registers = before['registers']
    if (words != registers[4:13]+[registers[14]] or registers[13] != frame['saved_sp']+0x28
            or registers[15] != 0x03B69FD4 or before['cpsr'] & 0x3F != 0x13):
        return False
    expected_registers = list(registers)
    expected_registers[15] = words[-1] & (~1 if words[-1] & 1 else ~3)
    expected = dict(registers=expected_registers,
                    cpsr=(before['cpsr'] & ~32) | (32 if words[-1] & 1 else 0))
    followup = next_resume.get('resume')
    if type(followup) is not dict or followup.get('entered_sequence') != resumed['sequence']:
        return False
    same_candidate = {k:v for k,v in followup.items() if k != 'entered_sequence'}
    return (resume['expected_cpu'] == expected and resumed.get('actual_cpu') == expected
        and resume.get('target') == expected_registers[15] and same_candidate == resume
        and all(resumed['context'].get(k) == value for k,value in (
            ('pc',expected_registers[15]),('sp',expected_registers[13]),
            ('lr',expected_registers[14]),('cpsr',expected['cpsr']))))


def _owner(event):
    task = event.get('tcb')
    return task.get('address') if type(task) is dict else event.get('current_tcb')


def _classify_native_m3(observation):
    """Return durable-record references or a conservative non-PASS result."""
    criteria = {}

    def criterion(name, witnesses=(), missing=None, contradiction=None):
        criteria[name] = dict(status='CONTRADICTION' if contradiction else
            'NOT_OBSERVED' if missing else 'PASS',
            records=[e['record_id'] for e in witnesses],
            reason=contradiction or missing)

    def finish():
        statuses = [c['status'] for c in criteria.values()]
        status = ('FAIL' if 'CONTRADICTION' in statuses else
                  'NOT_OBSERVED' if 'NOT_OBSERVED' in statuses else 'PASS')
        return dict(schema_version=1, status=status, criteria=criteria,
            complete_m3=False,
            supporting_contracts=dict(masked_pending_and_ack_arrivals='SEPARATE_FOCUSED_EVIDENCE_REQUIRED',
                fiq_masked_irq_delivery='SEPARATE_FOCUSED_EVIDENCE_REQUIRED',
                all_gate_windows='SEPARATE_FOCUSED_EVIDENCE_REQUIRED',
                wrap_cancel_replace='SEPARATE_FOCUSED_EVIDENCE_REQUIRED'),
            foundation_gate='G1_SEPARATE_NOT_RUN_BY_THIS_SCENARIO',
            scope='Original-reset native creation/dispatch/IRQ return/timer0-to-software19 wake/callback/free/poll join; no Home pass')

    if type(observation) is not dict:
        criterion('journal', contradiction='Missing typed observation')
        return finish()
    if not _native_types(observation):
        criterion('journal', contradiction='Malformed exact native scalar/container types')
        return finish()
    events = observation.get('events')
    if (type(observation.get('schema_version')) is not int or observation['schema_version'] != 1
            or observation.get('origin') != 'original reset'
            or observation.get('observer_mutates_guest') is not False
            or type(events) is not list or len(events) > 4096):
        criterion('journal', contradiction='Wrong schema/origin or unbounded journal')
        return finish()
    if any(type(observation.get(k)) is not dict or
           any(type(key) is not str or not _integer(value) for key,value in observation[k].items())
           for k in ('counts', 'omitted')):
        criterion('journal', contradiction='Malformed typed counts/omissions')
        return finish()
    if observation.get('observer_errors') or observation.get('counts', {}).get('observer_errors', 0):
        criterion('journal', contradiction='Observer diagnostic errors are preserved')
        return finish()
    last_record = last_sequence = 0
    for event in events:
        if (type(event) is not dict or not _integer(event.get('record_id'))
                or event['record_id'] <= last_record or not _integer(event.get('sequence'))
                or event['sequence'] < last_sequence or type(event.get('event')) is not str):
            criterion('journal', contradiction='Malformed/reordered detailed records')
            return finish()
        if event.get('previous_matches') is False:
            criterion('journal', [event], contradiction='An asserted native predecessor differs')
            return finish()
        if not _context(event):
            criterion('journal', [event], contradiction='Missing/malformed original instruction identity')
            return finish()
        site = NATIVE_SITES.get(event['event'])
        if site is not None:
            pc,width,predecessor = site
            if event['context']['pc'] != pc or event['original_instruction']['size'] != width:
                criterion('journal', [event], contradiction='Named native stage has a different PC/width')
                return finish()
            if predecessor is not None and (
                    type(event.get('expected_previous')) not in (list,tuple)
                    or tuple(event['expected_previous']) != predecessor
                    or type(event.get('previous_instruction')) not in (list,tuple)
                    or tuple(event['previous_instruction']) != predecessor
                    or event.get('previous_matches') is not True):
                criterion('journal', [event], contradiction='Missing or different asserted native predecessor')
                return finish()
        for key in ('original_instruction', 'identity', 'next_identity'):
            identity = event.get(key)
            if key in event and not _identity(identity):
                criterion('journal', [event], contradiction='An original instruction identity differs')
                return finish()
        last_record, last_sequence = event['record_id'], event['sequence']
    if observation.get('omitted', {}).get('critical', 0):
        criterion('journal', missing='Selected critical-route evidence exceeded its bound')
        return finish()
    criterion('journal')

    def matching(name, after=0, **fields):
        return next((e for e in events if e['event'] == name and e['record_id'] > after
                     and all(e.get(k) == value for k, value in fields.items())), None)

    def owned(name, owner, after=0):
        return next((e for e in events if e['event'] == name and e['record_id'] > after
                     and _owner(e) == owner), None)

    start = observation.get('start')
    reset_cpu = start.get('cpu') if type(start) is dict else None
    if (type(start) is not dict or type(reset_cpu) is not dict
            or type(reset_cpu.get('registers')) is not list or len(reset_cpu['registers']) != 16
            or reset_cpu.get('cpsr') != 0xD3 or reset_cpu['registers'][15] != 0
            or any(type(reset_cpu['registers'][i]) is not int for i in range(16))
            or start.get('remapped') is not False
            or any(type(start.get(k)) is not int or start[k] != 0
                   for k in ('quanta','instruction_entries','irq_entries'))
            or not _identity(start.get('reset_identity'))
            or observation.get('firmware_sha256') !=
               'fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880'):
        criterion('native_original_reset_prefix', contradiction='No immutable constructor/reset origin proof')
        return finish()
    prefix = []
    for label, address in (('reset_vector', 0), ('reset_handler', 0x03C005AC),
                           ('runtime_relocation', 0x03C00868), ('kernel_entry', 0x03B7FC50)):
        event = matching('native_prefix_'+label, after=prefix[-1]['record_id'] if prefix else 0)
        if event is None:
            criterion('native_original_reset_prefix', prefix, missing='Missing native '+label)
            return finish()
        if event['original_instruction']['runtime'] != address:
            criterion('native_original_reset_prefix', prefix+[event], contradiction='Reset-prefix instruction differs')
            return finish()
        prefix.append(event)
    copies = prefix[2].get('relocation_copies')
    if (prefix[2].get('remapped') is not True or type(copies) is not list or len(copies) != 4
            or any(not _identity(item) for item in copies)
            or [(c['runtime'],c['raw'],c['size']) for c in copies] !=
               [(0,0xC00000,0x4F4),(0x033C9958,0xFF731C,0x5260),
                (0x3200,0xFEFF54,0xEC),(0xD0C8,0xFCC624,0x1B17C)]):
        criterion('native_original_reset_prefix', prefix, contradiction='No actual verified original scatter-copy prefix')
        return finish()
    criterion('native_original_reset_prefix', prefix)

    route = observation.get('source19_timer_join', {}).get('route')
    if (type(route) is not dict or not _integer(route.get('id'))
            or not _integer(route.get('generation')) or not _integer(route.get('worker'))):
        criterion('owned_timer_route', missing='No exact due-generation/event waiter route')
        return finish()
    route_id, generation, worker = route['id'], route['generation'], route['worker']
    timer_names = (
        'native_event1_producer_call', 'native_type2_record_complete',
        'native_source19_request_retired', 'native_source19_request_clear_retired',
        'native_type2_event1_dispatch_call', 'native_event1_wait_match_call',
        'native_event1_wait_owner_loaded', 'native_event1_wait_bit_clear_retired',
        'native_event1_owner_admission_entered',
    )
    timer_events = []
    for suffix in timer_names:
        event = matching('source19_timer_join_'+suffix,
            after=timer_events[-1]['record_id'] if timer_events else 0,
            route_id=route_id, generation=generation)
        if event is None:
            criterion('owned_timer_route', timer_events, missing='Missing native '+suffix)
            return finish()
        timer_events.append(event)
    dispatch, wait, before, cleared, admission = timer_events[4:]
    if (dispatch.get('record') != route.get('record')
            or dispatch.get('record_fields') != dict(kind=2, event=0x03169D70, mask=1)
            or dispatch.get('event_address') != 0x03169D70 or dispatch.get('mask') != 1
            or type(wait.get('wait')) is not dict or wait['wait'].get('owner') != worker
            or wait['wait'].get('mask') != 1 or wait['wait'].get('mode') != 2
            or before.get('before_blocked_bit2') is not True
            or cleared.get('current_blocked_bit2') is not False
            or admission.get('generic_resume_join_tcb') != worker
            or before['context']['sp'] != dispatch['context']['sp']-0x38
            or before['context']['lr'] != 0x03B7F987
            or not _code_identities(before.get('return_code_identities'), [
                (0x344,0x1C),(0x3A0,0x10),(0x03C00970,8),(0x03C00A00,4)])):
        criterion('owned_timer_route', timer_events, contradiction='Record/event/waiter/admission owners differ')
        return finish()
    criterion('owned_timer_route', timer_events)

    initialized = owned('frame_initialized', worker)
    entered = owned('saved_entry_entered', worker)
    next_entry = next((e for e in events if e['event'] == 'saved_entry_next_instruction'
        and (e.get('previous_entry') or {}).get('tcb') == worker), None)
    queue = next((e for e in events if e['event'] in (
        'runnable_admission_entry', 'ready_queue_entry') and _owner(e) == worker), None)
    if None in (initialized, entered, next_entry, queue):
        criterion('initialized_native_entry', [e for e in (initialized, entered, next_entry, queue) if e],
                  missing='Missing worker initialized-frame/pre-enqueue/entry/next-instruction evidence')
    elif (initialized.get('initialized_shape_valid') is not True
            or not initialized['record_id'] < queue['record_id'] < entered['record_id'] < next_entry['record_id']
            or next_entry['record_id'] >= admission['record_id']
            or not _identity(entered.get('identity')) or not _identity(next_entry.get('next_identity'))
            or entered['identity']['runtime'] != entered['context']['pc']
            or next_entry['next_identity']['runtime'] != next_entry['context']['pc']
            or initialized.get('entry_pointer') != 0x03B7E249
            or entered.get('expected_entry') != initialized['entry_pointer']
            or (initialized.get('tcb') or {}).get('stack_base') != 0x0314B64C
            or (initialized.get('tcb') or {}).get('stack_bytes') != 0x5DC
            or (initialized.get('tcb') or {}).get('saved_sp') != 0x0314B64C+0x5DC-0x28
            or (initialized.get('tcb') or {}).get('frame_words_r4_to_r12_lr') !=
               [0,0,0,0,0,0,0x0314B64C,0,0,0x03B80EE1]
            or prefix[-1]['record_id'] >= initialized['record_id']):
        criterion('initialized_native_entry', [initialized, queue, entered, next_entry],
                  contradiction='Initial native frame/entry order or next instruction differs')
    else:
        criterion('initialized_native_entry', [initialized, queue, entered, next_entry])

    after = admission['record_id']
    publication = next((e for e in events if e['event'] in (
        'runnable_direct_state_published', 'pending_node_published')
        and _owner(e) == worker and e['record_id'] > after), None)
    ready = owned('ready_queue_entry', worker, after)
    pending_selected = owned('pending_selected_switch_call', worker, after)
    switched = next((e for e in events if e['event'] == 'switch_entry'
        and e['record_id'] > after and (e.get('switch') or {}).get('new_tcb') == worker), None)
    switch_id = None if switched is None else switched['switch'].get('switch_id')
    if switched is not None and (not _integer(switch_id) or switch_id == 0):
        criterion('native_woken_task_resume', [switched], contradiction='Native switch identity is not typed/positive')
        return finish()
    restored = next((e for e in events if e['event'] == 'register_frame_restored'
        and _owner(e) == worker and (e.get('switch') or {}).get('switch_id') == switch_id
        and e['record_id'] > after), None)
    resumed = next((e for e in events if e['event'] == 'native_resume_entered'
        and (e.get('resume') or {}).get('tcb') == worker
        and (e['resume'].get('switch') or {}).get('switch_id') == switch_id
        and e['record_id'] > after), None)
    next_resume = next((e for e in events if e['event'] == 'native_resume_next_instruction'
        and (e.get('resume') or {}).get('tcb') == worker
        and resumed is not None and e['record_id'] > resumed['record_id']
        and e['resume'].get('target') == resumed['resume'].get('target')
        and (e['resume'].get('switch') or {}).get('switch_id') == switch_id), None)
    # Native direct admission can switch to the woken task without enqueuing it.
    # The ready call in that path enqueues the OLD task, not the target worker.
    pending_path = publication is not None and publication['event'] == 'pending_node_published'
    selection = None if pending_selected is None else pending_selected.get('selection')
    direct_pending = (pending_path and type(selection) is dict and switched is not None
        and selection.get('target_tcb') == worker
        and selection.get('selected_node') == worker+0x2C
        and selection.get('scheduler_offset') == 0x2C and selection.get('remaining') == 0
        and publication.get('pending_head') == selection['selected_node']
        and selection.get('current_node') == pending_selected.get('current_tcb',-1)+0x2C
        and selection['current_node'] != selection['selected_node']
        and switched['switch'].get('old_tcb') == pending_selected['current_tcb']
        and switched['switch'].get('entry_previous') in ((0x03B802D0,4),[0x03B802D0,4])
        and switched['switch'].get('entry_lr') == 0x03B802D5)
    selected = (publication, pending_selected if direct_pending else ready,
        switched, restored, resumed, next_resume) if pending_path else (
        publication, switched, restored, resumed, next_resume)
    scheduler = [e for e in selected if e]
    if len(scheduler) != len(selected):
        criterion('native_woken_task_resume', scheduler,
                  missing='Missing same-owner publication/ready/switch/frame/actual resume/next instruction')
    elif (not all(a['record_id'] < b['record_id'] for a, b in zip(scheduler, scheduler[1:]))
            or restored.get('restored_values_match_saved_frame') is not True
            or restored.get('restored_registers_r4_to_r12_lr') !=
               (restored.get('tcb') or {}).get('frame_words_r4_to_r12_lr')
            or not _identity(resumed.get('identity')) or not _identity(next_resume.get('next_identity'))
            or resumed['identity']['runtime'] != resumed['context']['pc']
            or next_resume['next_identity']['runtime'] != next_resume['context']['pc']
            or not _cpu(resumed['resume'].get('expected_cpu'))
            or resumed.get('actual_cpu') != resumed['resume']['expected_cpu']
            or not _resume_proof(restored, resumed, next_resume)):
        criterion('native_woken_task_resume', scheduler, contradiction='Native switch/frame/resume linkage differs')
    else:
        criterion('native_woken_task_resume', scheduler)

    source0 = []
    for suffix in ('timer_program_committed', 'timer_program_updater_returned',
                   'irq0_handler_entered', 'irq0_first_status_retired',
                   'irq0_expiry_notification_call', 'irq0_final_status_retired',
                   'irq0_handler_returned'):
        event = matching('m3_source0_'+suffix,
            after=source0[-1]['record_id'] if source0 else 0, generation=generation)
        if event is None:
            criterion('causal_source0_service', source0, missing='Missing native '+suffix)
            break
        source0.append(event)
    else:
        first, last = source0[3], source0[5]
        program = source0[0].get('program') or {}
        if (not _program(program,generation)
                or any(event.get('program') != program for event in source0)
                or timer_events[0].get('active_program') != program
                or program.get('node') != route.get('node') or program.get('handle') != route.get('handle')
                or source0[0]['board_ticks'] < program['commit_ticks']
                or source0[0]['board_epoch'] < program['commit_epoch']
                or any(event['board_ticks'] < program['due_ticks'] for event in source0[2:])
                or last['board_ticks'] <= first['board_ticks']
                or last['board_epoch'] <= first['board_epoch']
                or first.get('result') != 8 or last.get('result') != 0x8000
                or source0[2].get('irq', {}).get('depth') != 0
                or source0[6].get('irq', {}).get('depth') != 0
                or source0[4]['record_id'] >= timer_events[0]['record_id']
                or source0[5]['record_id'] <= timer_events[0]['record_id']):
            criterion('causal_source0_service', source0, contradiction='Program/node/status/notification/gate chronology differs')
        else:
            criterion('causal_source0_service', source0)

    returned = next((e for e in events if e['event'] == 'irq_return_entered'
        and e['record_id'] > timer_events[0]['record_id']
        and generation in ((e.get('returned') or {}).get('service_window') or {}).get('generations', [])), None)
    returned_next = None if returned is None else next((e for e in events
        if e['event'] == 'irq_return_next_instruction' and e['record_id'] > returned['record_id']
        and e.get('returned') == returned.get('returned')), None)
    if returned is None or returned_next is None:
        criterion('native_architectural_irq_return', [e for e in (returned, returned_next) if e],
                  missing='Missing actual full guest-frame IRQ return and next instruction')
    elif (not _return_proof(returned, generation) or not _identity(returned.get('identity'))
            or not _identity(returned_next.get('identity'))
            or returned['identity']['runtime'] != returned['context']['pc']
            or returned_next['identity']['runtime'] != returned_next['context']['pc']):
        criterion('native_architectural_irq_return', [returned, returned_next],
                  contradiction='IRQ return lacks its actual typed frame/CPU/vector-window proof')
    else:
        criterion('native_architectural_irq_return', [returned, returned_next])

    completion = []
    for suffix in ('native_worker1003_event_wait_return', 'native_worker1003_relative_work_call',
                   'native_owned_node_callback_call', 'native_owned_callback_flag_store_retired'):
        event = matching('source19_timer_join_'+suffix,
            after=completion[-1]['record_id'] if completion else admission['record_id'],
            route_id=route_id, generation=generation)
        if event is None:
            criterion('native_callback_retirement_and_poll_exit', completion, missing='Missing native '+suffix)
            break
        completion.append(event)
    else:
        work = completion[1]
        zero = next((e for e in events if e['event'] == 'm3_source0_head_delta_zero_retired'
            and e.get('generation') == generation and e.get('current_tcb') == worker
            and e.get('timer_head') == route.get('node') and e.get('head_delta') == 0
            and completion[1]['record_id'] < e['record_id'] < completion[2]['record_id']), None)
        free = matching('source19_timer_join_native_owned_one_shot_free_store_retired',
            after=completion[-1]['record_id'], route_id=route_id, generation=generation)
        poll = matching('source19_timer_join_native_task1002_flag_poll_exit',
            after=completion[-1]['record_id'], route_id=route_id, generation=generation)
        # The polling task may run before the worker frees its one-shot node.
        if (work['context']['sp'] != 0x0314B64C+0x5DC-0x20
                or work['context']['lr'] != 0x03B7E27D
                or not _code_identities(work.get('return_code_identities'),[
                    (0x03C00968,6),(0x03C009FC,4)])):
            criterion('native_callback_retirement_and_poll_exit', completion,
                      contradiction='Native gate-release work-call return proof differs')
        elif (resumed is None or next_resume is None
                or completion[0]['sequence'] < resumed['sequence']
                or completion[1]['record_id'] <= next_resume['record_id']):
            criterion('native_callback_retirement_and_poll_exit', completion,
                      missing='Worker wait/work is not joined to the selected actual native resume')
        elif (completion[0]['sequence'] == resumed['sequence'] and any(
                completion[0].get(k) != resumed.get(k) for k in
                ('context','instruction_entries','current_tcb','board_ticks','board_epoch'))):
            criterion('native_callback_retirement_and_poll_exit', completion,
                      contradiction='Same-hook wait/resume contexts differ')
        elif any(e['event'] == 'switch_entry' and
                 resumed['record_id'] < e['record_id'] < completion[0]['record_id'] and
                 (e.get('switch') or {}).get('new_tcb') != worker for e in events):
            criterion('native_callback_retirement_and_poll_exit', completion,
                      missing='Different-task dispatch intervenes before the selected worker wait return')
        elif zero is None:
            criterion('native_callback_retirement_and_poll_exit', completion,
                      missing='Original owned head.delta zero store not observed before callback')
        elif free is None or poll is None:
            criterion('native_callback_retirement_and_poll_exit', completion,
                      missing='Both original node free and task1002 poll exit are required')
        elif (route.get('freed') is not True or route.get('completed') is not True
                or completion[3].get('callback_flag') != 1 or poll.get('callback_flag') != 1):
            criterion('native_callback_retirement_and_poll_exit', completion,
                      contradiction='Callback/free/poll owner or native result differs')
        else:
            criterion('native_callback_retirement_and_poll_exit', completion+[zero, free, poll])
    return finish()


def classify_native_m3(observation):
    """Malformed external artifacts always reject; they never crash to a pass."""
    try:
        return _classify_native_m3(observation)
    except (AttributeError, IndexError, KeyError, TypeError, ValueError) as error:
        return dict(schema_version=1, status='FAIL', complete_m3=False,
            criteria={'journal': dict(status='CONTRADICTION', records=[],
                reason='Malformed evidence shape: '+type(error).__name__+': '+str(error))},
            scope='Rejected native-M3 evidence; no guest or milestone claim')


def write_native_m3_reports(output, observation, execution):
    """Host artifact finalizer; caller supplies actual execution/identity fields.

    The CLI must validate these paths against image/profile/storage inputs before
    launch. This function never obtains a machine or synthesizes native events.
    """
    from hashlib import sha256
    import json
    from pathlib import Path
    output = Path(output)
    try:
        detailed = json.dumps(observation, indent=2, sort_keys=True).encode('utf8')
    except (TypeError, ValueError, RecursionError) as error:
        observation = dict(schema_version=1, observer_errors=[dict(
            reason='Observation serialization failed', error_type=type(error).__name__)])
        detailed = json.dumps(observation,indent=2).encode('utf8')
    result = classify_native_m3(observation)
    result['join_status'] = result['status']
    try:
        execution = json.loads(json.dumps(execution))
    except (TypeError, ValueError, RecursionError):
        # Preserve the known original guest result/status, rather than replace
        # it with a serialization exception in an instrumentation finalizer.
        execution = {key:value for key,value in execution.items()
            if key in ('guest_result','guest_exit_status','run_result','run_exit_status')
            and type(value) in (str,int,type(None))} if type(execution) is dict else {}
        result.update(status='FAIL', finalization_error='Execution metadata serialization failed')
    if type(execution) is not dict:
        execution = {}
        result.update(status='FAIL', finalization_error='Execution metadata is not a typed object')
    before = execution.get('code_fingerprint_before')
    if (execution.get('original_reset') is not True or type(before) is not str
            or len(before) != 64 or any(c not in '0123456789abcdef' for c in before)
            or before != execution.get('code_fingerprint_after')):
        result.update(status='FAIL', identity_failure='No unchanged original-reset executable fingerprint')
    result.update(execution=execution, detailed_sha256=sha256(detailed).hexdigest(),
                  evidence_paths=['native-m3-events.json'])
    complete_stop = (execution.get('run_result') == 'native_m3_observed'
        and type(execution.get('run_exit_status')) is int and execution['run_exit_status'] == 0
        and execution.get('validation_host_stop') is True)
    if complete_stop and not _stop_receipt(observation):
        result.update(status='FAIL', finalization_error='Missing typed complete-join pre-instruction stop receipt')
    if (result['status'] == 'PASS' and not complete_stop):
        result['status'] = ('BUDGET_EXHAUSTED' if execution.get('run_exit_status') == 2
            else 'STOPPED' if execution.get('run_exit_status') == 130 else 'FAIL')
    elif result['status'] == 'NOT_OBSERVED':
        result['status'] = ('BUDGET_EXHAUSTED' if execution.get('run_exit_status') == 2
            else 'STOPPED' if execution.get('run_exit_status') == 130 else 'FAIL')
    if execution.get('observer_cleanup_error') is not None:
        result.update(status='FAIL', finalization_error='Observer cleanup failed')
    if (type(execution.get('run_exit_status')) is not int
            or execution['run_exit_status'] not in (0,1,2,130)
            or type(execution.get('validation_host_stop')) is not bool
            or type(execution.get('run_result')) is not str
            or execution['validation_host_stop'] and (
                execution.get('guest_result') is not None or execution.get('guest_exit_status') is not None)
            or not execution['validation_host_stop'] and (
                execution.get('guest_result') != execution['run_result']
                or type(execution.get('guest_exit_status')) is not int
                or execution['guest_exit_status'] != execution['run_exit_status'])):
        result.update(status='FAIL', finalization_error='Execution result/host-stop/guest-status metadata differs')
    try:
        (output/'native-m3-events.json').write_bytes(detailed)
        (output/'native-m3-report.json').write_text(json.dumps(result,indent=2,sort_keys=True),encoding='utf8')
    except (OSError, TypeError, ValueError, RecursionError) as error:
        result.update(status='FAIL', finalization_error='Artifact finalization failed: '+type(error).__name__)
    return result
