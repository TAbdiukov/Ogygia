"""The unapproved deferred triplet is independent of the approved initial pass."""
import copy
import hashlib
import json
import os
from pathlib import Path
import struct

import pytest

from ot208 import virtual_deferred_receive_underflow as virtual
from phoneemu.errors import Trap


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


@pytest.fixture
def context(monkeypatch):
    image, low, sram = bytearray(b'\xA5' * 0x400000), bytearray(0x100000), bytearray(0xA000)
    image[0x26DBBE] = 1
    struct.pack_into('<i', image, 0x26DE30, -6000)
    monkeypatch.setattr(virtual, 'UNLOCKED_IMAGE_SHA256', hashlib.sha256(image).hexdigest())
    for destination, source, size in virtual.COPIES:
        sram[destination - 0x40000000:destination - 0x40000000 + size] = image[source - 0x08000000:source - 0x08000000 + size]
    for offset, value in ((0, 0xB9E28), (4, 1), (8, 0x08230D24), (12, 0x08230C28),
                          (16, 0x400018D1), (0x38, 0x400017B3), (0x50, 0x0819A267)):
        struct.pack_into('<I', sram, 0x5C38 + offset, value)
    for address, code, values in (
        (0xBB61C, '<2H', (3, 168)), (0xBB5F4, '<4H', (4, 5, 6, 7)),
        (0xBB600, '<4H', (168, 168, 168, 168)), (0xBB544, '<HHII', (0, 2, 5000, 256)),
        (0xBB620, '<2I', (12, 8)), (0xB9F3C, '<I', (0x080EE571,)),
        (0xB9F24, '<I', (0x080EF275,)), (0xB9E3C, '<2I', (0x126, 0x123)),
        (0xB9E54, '<8I', (0x08183655, 3, 0x08183581, 6, 0x08197419, 0, 0, 0)),
        (0x45864, '<2I', (12, 3)), (0x4586C, '<12I', (0x444CC,) * 12),
        (0x444CC, '<7I', (0x080E3845, 0x081A63A5, 0x080F8289, 0x224, 0xAB4, 12, 3)),
        (0x458AC, '<2I', (3, 3)), (0xBAA2C, '<4h', (-887, -887, -887, -608)),
        (0x1CD54, '<8H', (6550, 6550, 6550, 0, 0, 0, 0, 0))):
        struct.pack_into(code, low, address, *values)
    low[0xBB5FC:0xBB600] = bytes(range(4))
    low[0x458B4:0x458C6] = struct.pack('<3H', 0, 0, 2) * 3
    requests = []
    for index in range(8):
        slot, batch = index % 4, index // 4 + 1
        request = dict(sequence=index + 1, slot=slot, address=0x5000008A + 4 * slot,
            width=2, command=3, pc=0x080EE04E, queue_producer=4 * batch,
            queue_consumer=index + 1, queue_record_address=0xBB628 + 12 * slot,
            queue_record_sha256=hashlib.sha256(bytes([index])).hexdigest())
        if batch == 2:
            request.update(logical_serial=index + 1, batch=2, queue_ring_index=slot)
        requests.append(request)
    request_state = dict(enabled=True, firmware_sha256=virtual.UNLOCKED_IMAGE_SHA256,
        request_count=8, pending_request_count=8, native_request_limit=8, captured_batch_count=2,
        complete_mcu_output_batches=2, second_batch_enabled=True, pending=True,
        sequence_pending=False, requests=requests)
    initial = dict(enabled=True, firmware_sha256=virtual.UNLOCKED_IMAGE_SHA256,
        sequence_pending=False, issued_test_words=9, delivered_test_triplets=3,
        frame_sp=0x40005C1C, last_device_tick=108269065, pending_request_digest=digest(requests[:4]))
    marker = dict(enabled=True, firmware_sha256=virtual.UNLOCKED_IMAGE_SHA256,
        sequence_pending=False, repeated_requests_enabled=True, issued_test_inputs=2,
        consumed_observed_requests=2, frame_sp=0x40005C44, address=0x50000232,
        read_pc=0x0819741E, value=0x1234)
    timing = dict(wrap=4999, register_bias=0, event_validation_position=4939,
        event_enable1=0, instructions_per_qbit=32, epoch_instruction=0,
        counter=3393, last_instruction=108428587,
        timed_events=dict(enabled=0x3007, validation_count=678, total_qbits=3388393,
            dsp_interrupt_request=dict(enabled=True, asserted=False, pulse_end_qbit=None,
                programmed_position=2, active_position=2, event_counts=dict(asserted=3, withdrawn=3))))
    registers, reads, clock = {}, [], {'now': 108428587}
    def read(address, size):
        reads.append((address, size))
        for start, data in ((0, low), (0x08000000, image), (0x40000000, sram)):
            if start <= address < address + size <= start + len(data):
                return bytes(data[address - start:address - start + size])
        raise AssertionError('candidate inspected a device or unbounded memory region')
    args = dict(memory_read=read, registers=registers.__getitem__, request_snapshot=lambda: request_state,
        initial_policy_snapshot=lambda: initial, timing_snapshot=lambda: timing,
        marker_snapshot=lambda: marker, device_clock=lambda: clock['now'])
    result = dict(image=image, low=low, sram=sram, regs=registers, reads=reads,
        requests=request_state, initial=initial, marker=marker, timing=timing, clock=clock, args=args,
        policy=virtual.VirtualDeferredReceiveUnderflowInputs(image, enabled=True, **args))
    prepare(result, 0)
    return result


def prepare(context, stage):
    pc = virtual.READS[stage][1]
    context['regs'].update({0: 0x50000100, 1: 0x60 if stage == 0 else 0,
        2: 0x123 if stage == 0 else 1, 3: (0x10, 0x16, 0x18)[stage],
        4: 0xB9E28, 5: 0 if stage == 2 else 1, 6: 0x08230D24, 7: 0x08230C28,
        8: 0xFF, 9: 0x1C54C, 10: 0x400054B0, 11: 0x21F24, 12: 0x400017A5,
        13: 0x40005C38 if stage == 0 else 0x40005C24, 14: 0x400018D1, 15: pc})


def issue(context, stage=0, **changes):
    address, pc, _ = virtual.READS[stage]
    args = dict(address=address, pc=pc, sp=context['regs'][13], width=2)
    args.update(changes)
    return context['policy'].read_override(**args)


def test_default_off_never_inspects_context_or_returns_input(context):
    context['policy'] = virtual.VirtualDeferredReceiveUnderflowInputs(context['image'], **context['args'])
    assert issue(context) is None and context['reads'] == []
    assert context['policy'].snapshot()['issued_test_words'] == 0
    assert 'new separate approval required' in context['policy'].snapshot()['selection']


def test_single_ordered_triplet_keeps_all_requests_and_approved_policy_unchanged(context):
    before = copy.deepcopy((context['requests'], context['initial'], context['marker'], context['low'], context['sram']))
    for stage in range(3):
        prepare(context, stage)
        assert issue(context, stage) == 0
    assert before == (context['requests'], context['initial'], context['marker'], context['low'], context['sram'])
    state = context['policy'].snapshot()
    assert state['issued_test_words'] == 3 and not state['sequence_pending']
    assert (state['source_batch'], state['source_slot'], state['source_request_sequence']) == (1, 3, 4)
    assert state['first_read_sp'] == 0x40005C38 and state['companion_sp'] == 0x40005C24
    assert 'all eight requests remain pending' in state['dsp_completion_readiness_irqs']
    state['values'][0]['value'] = 9
    assert context['policy'].snapshot()['values'][0]['value'] == 0
    with pytest.raises(Trap, match='already supplied'):
        issue(context, 2)


@pytest.mark.parametrize('address,pc', [(0x500000B0, 0x081835CE), (0x50000110, 0x08183660),
    (0x50000112, 0x0818365E), (0x50000110, 0x081835CE), (0x50000130, 0x0818365E)])
def test_other_immediate_future_or_unknown_consumers_delegate_strictly(context, address, pc):
    assert issue(context, address=address, pc=pc) is None
    assert not context['policy'].write_override(address, 2, 0, pc=pc)
    assert not context['policy'].sequence_pending and context['reads'] == []


@pytest.mark.parametrize('changes', [dict(width=1), dict(width=4), dict(width=True), dict(width=2.0),
    dict(address=0x50000116), dict(sp=0x40005C24), dict(sp=0x40005C3A)])
def test_wrong_width_order_or_pre_sub_frame_stops_before_output(context, changes):
    with pytest.raises(Trap):
        issue(context, **changes)
    assert context['policy'].snapshot()['issued_test_words'] == 0


@pytest.mark.parametrize('register', range(16))
def test_every_captured_register_is_required(context, register):
    context['regs'][register] ^= 1
    with pytest.raises(Trap):
        issue(context)


def test_companion_read_requires_native_stack_allocation(context):
    assert issue(context) == 0
    prepare(context, 1)
    with pytest.raises(Trap):
        issue(context, 1, sp=0x40005C38)
    assert issue(context, 1) == 0
    prepare(context, 2)
    context['regs'][5] = 1
    with pytest.raises(Trap):
        issue(context, 2)


@pytest.mark.parametrize('address', [0xBB61C, 0xBB61E, 0xBB5F4, 0xBB5FC, 0xBB600,
    0xBB544, 0xBB620, 0xBB624, 0xB9F3C, 0xB9F24, 0xB9E3C, 0xB9E40, 0xB9E54,
    0xB9E5C, 0x45864, 0x45868, 0x4586C, 0x444CC, 0x458AC, 0x458B0, 0x458B4,
    0xBAA2C, 0xBAA32, 0x1CD54, 0x1CD5A])
def test_old_deferred_source_and_new_batch_queue_filter_job_proofs_cannot_change(context, address):
    context['low'][address] ^= 1
    with pytest.raises(Trap):
        issue(context)


@pytest.mark.parametrize('offset', [0, 4, 8, 12, 16, 0x38, 0x50])
def test_saved_native_caller_frame_is_required(context, offset):
    context['sram'][0x5C38 + offset] ^= 1
    with pytest.raises(Trap):
        issue(context)


@pytest.mark.parametrize('failure', ['consumer', 'converter', 'underflow', 'queue', 'ordering', 'offset', 'table', 'copied'])
def test_code_and_native_rom_tables_are_unchanged(context, failure):
    address = dict(consumer=0x08183654, converter=0x080EE570, underflow=0x080EE368,
        queue=0x080EF274, ordering=0x0826DBBE, offset=0x0826DE30, table=0x0826EA28,
        copied=0x4000230C)[failure]
    data, base = (context['sram'], 0x40000000) if failure == 'copied' else (context['image'], 0x08000000)
    data[address - base] ^= 1
    with pytest.raises(Trap):
        issue(context)


@pytest.mark.parametrize('owner,key,value', [('requests', 'enabled', False),
    ('requests', 'pending', False), ('requests', 'pending_request_count', 7),
    ('requests', 'request_count', True), ('requests', 'second_batch_enabled', False),
    ('requests', 'captured_batch_count', 1), ('requests', 'complete_mcu_output_batches', 1),
    ('initial', 'enabled', False), ('initial', 'issued_test_words', 8),
    ('initial', 'delivered_test_triplets', 2), ('initial', 'frame_sp', 0x40005C38),
    ('initial', 'pending_request_digest', 'stale'), ('initial', 'last_device_tick', 108428588),
    ('marker', 'enabled', False), ('marker', 'issued_test_inputs', 1),
    ('marker', 'consumed_observed_requests', 1), ('marker', 'repeated_requests_enabled', False),
    ('marker', 'frame_sp', 0x40005C38), ('marker', 'value', 0),
    ('marker', 'address', 0x50000234), ('marker', 'read_pc', 0x08197420)])
def test_actual_completed_prefix_marker_and_pending_two_batches_are_required(context, owner, key, value):
    context[owner][key] = value
    with pytest.raises(Trap):
        issue(context)


@pytest.mark.parametrize('index,key,value', [(0, 'command', 7), (3, 'queue_consumer', 8),
    (4, 'logical_serial', 1), (7, 'batch', 1), (7, 'queue_ring_index', 2),
    (7, 'queue_record_address', 0xBB628), (7, 'queue_record_sha256', 'unknown')])
def test_first_batch_deferred_record_is_not_newest_slot_three(context, index, key, value):
    context['requests']['requests'][index][key] = value
    with pytest.raises(Trap):
        issue(context)


def test_pending_history_is_frozen_across_the_triplet(context):
    assert issue(context) == 0
    prepare(context, 1)
    context['requests']['requests'][7]['later_metadata'] = 'changed'
    with pytest.raises(Trap, match='history changed'):
        issue(context, 1)


def test_output_capture_job_capacity_does_not_change_the_actual_eight_request_input_scope(context):
    context['requests'].update(native_request_limit=2740, job_batches_enabled=True)
    before = copy.deepcopy(context['requests'])
    for stage in range(3):
        prepare(context, stage)
        assert issue(context, stage) == 0
    assert context['requests'] == before
    assert context['requests']['pending_request_count'] == 8
    assert context['policy'].snapshot()['issued_test_words'] == 3


def test_request_capture_capacity_requires_its_exact_typed_matching_capability(context):
    for limit, capability in ((2740, False), (8, True), (2741, True), (2740.0, True), (2740, 1)):
        context['requests'].update(native_request_limit=limit, job_batches_enabled=capability)
        with pytest.raises(Trap):
            issue(context)
        assert context['policy'].snapshot()['issued_test_words'] == 0


def test_job_capacity_does_not_allow_a_ninth_actual_pending_request(context):
    context['requests'].update(native_request_limit=2740, job_batches_enabled=True,
                               request_count=9, pending_request_count=9)
    with pytest.raises(Trap):
        issue(context)
    assert context['policy'].snapshot()['issued_test_words'] == 0


@pytest.mark.parametrize('failure', ['validation', 'dtirq_active', 'dtirq_count', 'position',
    'dtirq_float', 'enable', 'counter', 'frame', 'clock', 'bool_clock', 'relation', 'regression'])
def test_timing_proof_is_a_fresh_bounded_native_epoch(context, failure):
    timing, events = context['timing'], context['timing']['timed_events']
    if failure == 'validation': events['validation_count'] += 1
    elif failure == 'dtirq_active': events['dsp_interrupt_request']['asserted'] = True
    elif failure == 'dtirq_count': events['dsp_interrupt_request']['event_counts']['withdrawn'] = 2
    elif failure == 'dtirq_float': events['dsp_interrupt_request']['event_counts']['withdrawn'] = 3.0
    elif failure == 'position': events['dsp_interrupt_request']['active_position'] = 3
    elif failure == 'enable': timing['event_enable1'] = 1
    elif failure == 'counter': timing['counter'] = 4941
    elif failure == 'frame': events['total_qbits'] += 5000
    elif failure == 'clock': context['clock']['now'] -= 1
    elif failure == 'bool_clock': context['clock']['now'] = True
    elif failure == 'relation': events['total_qbits'] += 1
    else:
        assert issue(context) == 0
        prepare(context, 1)
        timing['last_instruction'] -= 1
        context['clock']['now'] -= 1
    with pytest.raises(Trap):
        issue(context, 1 if failure == 'regression' else 0)


@pytest.mark.parametrize('change', [dict(enabled=1), dict(memory_read=None), dict(registers=None),
    dict(request_snapshot=None), dict(initial_policy_snapshot=None), dict(timing_snapshot=None),
    dict(marker_snapshot=None), dict(device_clock=1)])
def test_constructor_rejects_partial_policy_proof(context, change):
    with pytest.raises(ValueError):
        virtual.VirtualDeferredReceiveUnderflowInputs(context['image'], **(context['args'] | change))


def test_image_identity_is_required_even_when_disabled(context):
    with pytest.raises(ValueError, match='identity mismatch'):
        virtual.VirtualDeferredReceiveUnderflowInputs(context['image'][:-1], **context['args'])


def test_external_native_deferred_callback_executes_three_reads_and_its_own_effects():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    capture = os.environ.get('OT208_DEFERRED_RECEIVE_CHECKPOINT')
    if not path or not capture:
        pytest.skip('external unlocked firmware and deferred receive checkpoint are not configured')
    from ot208.variant import load_unlocked
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE, UC_HOOK_MEM_READ, arm_const as arm
    image = load_unlocked(path)[0].data
    root = Path(capture)
    diagnostic = json.loads((root / 'diagnostic.json').read_text())
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for address, size in ((0, 0x100000), (0x08000000, 0x400000), (0x40000000, 0xA000), (0x50000000, 0x1000)):
        cpu.mem_map(address, size)
    cpu.mem_write(0x08000000, image)
    cpu.mem_write(0, (root / 'low-ram.bin').read_bytes())
    cpu.mem_write(0x40000000, (root / 'sram.bin').read_bytes())
    ids = [getattr(arm, f'UC_ARM_REG_R{n}') for n in range(13)] + [arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC]
    cpu.reg_write(arm.UC_ARM_REG_CPSR, diagnostic['registers']['cpsr'])
    for register, value in zip(ids, diagnostic['registers']['registers']):
        cpu.reg_write(register, value)
    requests = copy.deepcopy(diagnostic['dsp_runtime_request'])
    initial = copy.deepcopy(diagnostic['virtual_receive_underflow'])
    marker = copy.deepcopy(diagnostic['virtual_frame_marker'])
    timing = copy.deepcopy(diagnostic['tdma_clock'])
    clock = {'now': diagnostic['device_clock_ticks'] - 1}
    def timing_snapshot():
        timing['last_instruction'] = clock['now']
        timing['counter'] = (clock['now'] // 32) % 5000
        timing['timed_events']['total_qbits'] = clock['now'] // 32
        return timing
    policy = virtual.VirtualDeferredReceiveUnderflowInputs(image, memory_read=cpu.mem_read,
        registers=lambda n: cpu.reg_read(ids[n]), request_snapshot=lambda: requests,
        initial_policy_snapshot=lambda: initial, timing_snapshot=timing_snapshot,
        marker_snapshot=lambda: marker, device_clock=lambda: clock['now'], enabled=True)
    reads, callbacks = [], []
    def code(cpu, pc, width, user):
        if pc == 0x400018D0:
            cpu.emu_stop()
        else:
            clock['now'] += 1
        if pc == 0x080EF274:
            callbacks.append(tuple(cpu.reg_read(ids[n]) for n in range(4)))
    def read(cpu, access, address, width, value, user):
        pc, sp = cpu.reg_read(ids[15]), cpu.reg_read(ids[13])
        result = policy.read_override(address, width, pc=pc, sp=sp)
        assert result == 0
        reads.append((address, pc, width, sp))
        cpu.mem_write(address, result.to_bytes(width, 'little'))
    cpu.hook_add(UC_HOOK_CODE, code)
    cpu.hook_add(UC_HOOK_MEM_READ, read, begin=0x50000000, end=0x50000FFF)
    cpu.emu_start(0x0818365F, 0, count=10000)
    assert cpu.reg_read(ids[15]) == 0x400018D0
    assert reads == [(address, pc, 2, 0x40005C38 if stage == 0 else 0x40005C24)
                     for stage, (address, pc, _) in enumerate(virtual.READS)]
    # A high stack halfword survives in R1. The native six-byte callback copies
    # its low halfword, rather than a test harness forcing full R1 to category2.
    assert callbacks == [(0, 0x58000002, 0x080EF275, 0x40005C24)]
    assert policy.snapshot()['issued_test_words'] == 3
    assert requests == diagnostic['dsp_runtime_request'] and requests['pending_request_count'] == 8
    assert initial == diagnostic['virtual_receive_underflow'] and marker == diagnostic['virtual_frame_marker']
    assert bytes(cpu.mem_read(0x458AC, 8)) == struct.pack('<2I', 4, 3)
    assert bytes(cpu.mem_read(0x458B4, 24)) == struct.pack('<3H', 0, 0, 2) * 4
    assert struct.unpack('<4h', cpu.mem_read(0xBAA2C, 8)) == (-887,) * 4
    assert bytes(cpu.mem_read(0x1CD54, 16)) == struct.pack('<8H', 6550, 6550, 6550, 0, 0, 0, 0, 0)
    assert bytes(cpu.mem_read(0x45864, 8)) == struct.pack('<2I', 12, 3)
    assert bytes(cpu.mem_read(0x08000000, len(image))) == image
