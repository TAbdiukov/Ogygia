"""Prepared explicit test triplets remain default-off and never complete DSP requests."""
import copy
import hashlib
import json
import os
from pathlib import Path
import struct

import pytest

from ot208 import virtual_receive_underflow as virtual
from phoneemu.errors import Trap


def request_state(low):
    requests = []
    for slot in range(4):
        record = struct.pack('<3I', 0x8302 | (slot << 16), 0x731586 + 0x30000 * slot, 0)
        low[0xBB628 + 12 * slot:0xBB634 + 12 * slot] = record
        requests.append(dict(sequence=slot + 1, slot=slot, address=0x5000008A + 4 * slot,
            width=2, command=3, pc=0x080EE04E, queue_producer=4, queue_consumer=slot + 1,
            queue_record_sha256=hashlib.sha256(record).hexdigest()))
    struct.pack_into('<2I', low, 0xBB620, 8, 4)
    return dict(firmware_sha256=virtual.UNLOCKED_IMAGE_SHA256, request_count=4,
        pending_request_count=4, pending=True, sequence_pending=False, requests=requests)


@pytest.fixture
def context(monkeypatch):
    image, low, sram = bytearray(b'\xA5' * 0x400000), bytearray(0x100000), bytearray(0xA000)
    image[0x26DBBE] = 1
    struct.pack_into('<i', image, 0x26DE30, -6000)
    monkeypatch.setattr(virtual, 'UNLOCKED_IMAGE_SHA256', hashlib.sha256(image).hexdigest())
    for destination, source, size in virtual.COPIES:
        sram[destination - 0x40000000:destination - 0x40000000 + size] = image[source - 0x08000000:source - 0x08000000 + size]
    sp = 0x40005C1C
    for offset, value in ((0x14, 0xB9F28), (0x18, 0xB9EE8), (0x1C, 0xB9E28), (0x20, 1),
        (0x24, 0x08230D24), (0x28, 0x08230C28), (0x2C, 0x400018D1), (0x54, 0x400017B3), (0x6C, 0x0819A267)):
        struct.pack_into('<I', sram, sp - 0x40000000 + offset, value)
    low[0xBB5F2] = 4
    low[0xBB5FC:0xBB600] = bytes(range(4))
    for address, code, values in ((0xBB5F4, '<4H', (0, 1, 2, 3)),
        (0xBB600, '<4H', (168, 168, 168, 168)), (0xBB61C, '<2H', (3, 168)),
        (0xBB544, '<HHII', (0, 2, 5000, 256)), (0xB9E3C, '<2I', (0x123, 0x120)),
        (0xB9EBC, '<2I', (0x08183581, 6)), (0xB9E54, '<2I', (0x08183655, 3)),
        (0xBAA2C, '<4h', (-608, -608, -608, -608))):
        struct.pack_into(code, low, address, *values)
    struct.pack_into('<I', low, 0xB9F3C, 0x080EE571)
    struct.pack_into('<I', low, 0xB9F24, 0x080EF275)
    struct.pack_into('<2I', low, 0x45864, 8, 0)
    struct.pack_into('<8I', low, 0x4586C, *([0x444CC] * 8))
    struct.pack_into('<7I', low, 0x444CC, 0x080E3845, 0x081A63A5, 0x080F8289, 0x224, 0xAB4, 8, 0)
    requests, registers, reads = request_state(low), {}, []
    timing = dict(wrap=4999, register_bias=0, event_validation_position=4939, event_enable1=0,
        instructions_per_qbit=32, epoch_instruction=0, counter=3395, last_instruction=108268641,
        timed_events=dict(enabled=0x3007, validation_count=677, total_qbits=3383395,
            dsp_interrupt_request=dict(enabled=True, asserted=False, pulse_end_qbit=None,
                programmed_position=2, active_position=2, event_counts=dict(asserted=2, withdrawn=2))))
    clock = {'now': 108268641}
    def read(address, size):
        reads.append((address, size))
        for start, data in ((0, low), (0x08000000, image), (0x40000000, sram)):
            if start <= address < address + size <= start + len(data):
                return bytes(data[address - start:address - start + size])
        raise AssertionError('virtual policy guard attempted a device or unbounded source read')
    args = dict(memory_read=read, registers=registers.__getitem__, request_snapshot=lambda: requests,
                timing_snapshot=lambda: timing, device_clock=lambda: clock['now'])
    policy = virtual.VirtualReceiveUnderflowInputs(image, enabled=True, **args)
    result = dict(image=image, low=low, sram=sram, sp=sp, regs=registers, requests=requests,
                  timing=timing, clock=clock, reads=reads, args=args, policy=policy)
    prepare(result, 0, 0)
    return result


def prepare(context, slot, stage):
    context['regs'].update({0: 0x500000A0 + 32 * slot, 1: 0xBB544,
        2: 0x500000A0 if stage == 0 else 0, 3: virtual.READ_OFFSETS[stage], 4: slot, 5: 3,
        6: 0xBB544 if slot == 0 and stage < 2 else 0, 7: 0x08230C28 if slot == 0 else 0x080EE571,
        8: 1, 9: 0, 10: 0x400054B0, 11: 0x2948C,
        12: 0x400017A5 if slot == 0 else 0 if slot == 1 else 2,
        13: context['sp'], 14: 0x081835AD if slot == 0 else 0x080EF2B7, 15: virtual.READ_PCS[stage]})


def issue(context, **changes):
    slot, stage = context['regs'][4], virtual.READ_PCS.index(context['regs'][15])
    args = dict(address=0x500000A0 + 32 * slot + virtual.READ_OFFSETS[stage], width=2,
                pc=virtual.READ_PCS[stage], sp=context['sp'])
    args.update(changes)
    return context['policy'].read_override(**args)


def completed_prefix(context, slot):
    # Independent prior native-result fixture for unit admission tests. The
    # external regression below executes all callbacks without these mutations.
    struct.pack_into('<I', context['low'], 0x458AC, slot)
    context['low'][0x458B4:0x458B4 + 6 * slot] = struct.pack('<3H', 0, 0, 2) * slot
    struct.pack_into('<4h', context['low'], 0xBAA2C,
                     *(-887 if index < slot else -608 for index in range(4)))


def test_default_off_never_reads_runtime_context_or_returns_a_test_word(context):
    context['policy'] = virtual.VirtualReceiveUnderflowInputs(context['image'], **context['args'])
    assert issue(context) is None and context['reads'] == []
    assert context['policy'].snapshot()['issued_test_words'] == 0
    assert 'default off' in context['policy'].snapshot()['selection']


def test_three_ordered_triplets_preserve_pending_requests_and_require_real_prior_effects(context):
    requests = copy.deepcopy(context['requests'])
    for slot in range(3):
        completed_prefix(context, slot)
        for stage in range(3):
            prepare(context, slot, stage)
            assert issue(context) == 0
            assert context['policy'].snapshot()['verified_prior_native_records'] == slot
    state = context['policy'].snapshot()
    assert state['issued_test_words'] == 9 and state['delivered_test_triplets'] == 3
    assert not state['sequence_pending'] and context['requests'] == requests
    assert 'not physical' in state['classification']
    state['values'][0]['value'] = 1
    assert context['policy'].snapshot()['values'][0]['value'] == 0
    with pytest.raises(Trap, match='already supplied'):
        issue(context)


@pytest.mark.parametrize('changes', [dict(width=1), dict(width=4), dict(width=True), dict(width=2.0),
    dict(address=0x500000B6), dict(sp=0x40005C1E), dict(sp=0x40009F94)])
def test_wrong_width_order_or_frame_stops_before_output(context, changes):
    with pytest.raises(Trap):
        issue(context, **changes)
    assert context['policy'].snapshot()['issued_test_words'] == 0


@pytest.mark.parametrize('register', range(16))
def test_every_required_read_context_register_is_checked(context, register):
    context['regs'][register] ^= 1
    if register == 15:
        context['regs'][15] = virtual.READ_PCS[0] + 2
        with pytest.raises(Trap):
            context['policy'].read_override(0x500000B0, 2, pc=virtual.READ_PCS[0], sp=context['sp'])
    else:
        with pytest.raises(Trap):
            issue(context)
    assert context['policy'].snapshot()['issued_test_words'] == 0


@pytest.mark.parametrize('address', [0xBB5F2, 0xBB5FC, 0xBB5F4, 0xBB600, 0xBB61C,
    0xBB544, 0xB9F3C, 0xB9F24, 0xB9E3C, 0xB9E40, 0xB9EBC, 0xB9E54,
    0x458AC, 0x458B0, 0xBAA2C, 0xBB620, 0x45864, 0x4586C, 0x444CC])
def test_changed_batch_channel_gain_callback_queue_or_filter_remains_diagnostic(context, address):
    context['low'][address] ^= 1
    with pytest.raises(Trap):
        issue(context)
    assert context['policy'].snapshot()['issued_test_words'] == 0


@pytest.mark.parametrize('failure', ['consumer', 'converter', 'copied', 'offset', 'ordering', 'return'])
def test_changed_code_rom_data_or_saved_return_cannot_supply_test_words(context, failure):
    if failure in ('consumer', 'converter', 'offset', 'ordering'):
        address = dict(consumer=0x08183580, converter=0x080EE368, offset=0x0826DE30, ordering=0x0826DBBE)[failure]
        context['image'][address - 0x08000000] ^= 1
    else:
        address = 0x4000230C if failure == 'copied' else context['sp'] + 0x2C
        context['sram'][address - 0x40000000] ^= 1
    with pytest.raises(Trap):
        issue(context)


@pytest.mark.parametrize('failure', ['not_pending', 'count', 'bool_count', 'command', 'slot', 'hash', 'history'])
def test_actual_four_pending_request_provenance_is_required(context, failure):
    state = context['requests']
    if failure == 'not_pending': state['pending'] = False
    elif failure == 'count': state['pending_request_count'] = 3
    elif failure == 'bool_count': state['request_count'] = True
    elif failure == 'command': state['requests'][0]['command'] = 7
    elif failure == 'slot': state['requests'][1]['slot'] = 0
    elif failure == 'hash': state['requests'][0]['queue_record_sha256'] = 'old'
    else:
        assert issue(context) == 0
        prepare(context, 0, 1)
        state['requests'][0]['extra_history'] = 'changed'
    with pytest.raises(Trap):
        issue(context)


@pytest.mark.parametrize('failure', ['validation', 'dtirq_active', 'dtirq_count', 'counter', 'frame', 'clock', 'bool_clock', 'clock_relation'])
def test_timing_epoch_and_clock_provenance_cannot_be_substituted(context, failure):
    timing = context['timing']
    if failure == 'validation': timing['timed_events']['validation_count'] += 1
    elif failure == 'dtirq_active': timing['timed_events']['dsp_interrupt_request']['asserted'] = True
    elif failure == 'dtirq_count': timing['timed_events']['dsp_interrupt_request']['event_counts']['withdrawn'] = 1
    elif failure == 'counter': timing['counter'] = 4941
    elif failure == 'frame': timing['timed_events']['total_qbits'] += 5000
    elif failure == 'clock': context['clock']['now'] -= 1
    elif failure == 'bool_clock': context['clock']['now'] = True
    else:
        timing['counter'] += 1
        timing['timed_events']['total_qbits'] += 1
    with pytest.raises(Trap):
        issue(context)
    assert context['policy'].snapshot()['issued_test_words'] == 0


def test_later_triplet_requires_native_queue_and_filter_effects_and_timing_never_regresses(context):
    for stage in range(3):
        prepare(context, 0, stage)
        assert issue(context) == 0
    prepare(context, 1, 0)
    with pytest.raises(Trap, match='preceding native'):
        issue(context)
    completed_prefix(context, 1)
    context['timing']['last_instruction'] -= 1
    context['clock']['now'] -= 1
    with pytest.raises(Trap, match='regressed'):
        issue(context)
    assert context['policy'].snapshot()['issued_test_words'] == 3


@pytest.mark.parametrize('address,pc', [(0x50000110, 0x0818365E), (0x50000116, 0x08183676),
    (0x50000118, 0x0818367A), (0x500000B0, 0x080EB408), (0x500000B2, virtual.READ_PCS[0])])
def test_deferred_slot3_other_consumers_and_other_words_are_never_overridden(context, address, pc):
    assert context['policy'].read_override(address, 2, pc=pc, sp=context['sp']) is None
    assert not context['policy'].write_override(address, 2, 0, pc=pc)
    assert context['policy'].snapshot()['issued_test_words'] == 0


@pytest.mark.parametrize('change', [dict(enabled=1), dict(memory_read=None), dict(registers=None),
    dict(request_snapshot=None), dict(timing_snapshot=None), dict(device_clock=False)])
def test_constructor_requires_explicit_boolean_and_callable_metadata(context, change):
    with pytest.raises(ValueError):
        virtual.VirtualReceiveUnderflowInputs(context['image'], **(context['args'] | change))


def test_external_identity_and_optional_clock_do_not_create_unknown_reset_values(context):
    with pytest.raises(ValueError, match='identity'):
        virtual.VirtualReceiveUnderflowInputs(context['image'][:-1], **context['args'])
    with pytest.raises(ValueError, match='external'):
        virtual.VirtualReceiveUnderflowInputs(None, **context['args'])
    context['policy'] = virtual.VirtualReceiveUnderflowInputs(context['image'], enabled=True,
        **(context['args'] | dict(device_clock=None)))
    assert issue(context) == 0
    assert context['policy'].snapshot()['first_device_tick'] == 108268641


def test_external_native_nine_reads_execute_unchanged_callbacks_and_only_virtual_test_inputs():
    path, capture = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_RECEIVE_CHECKPOINT')
    if not path or not capture:
        pytest.skip('external unlocked firmware and receive checkpoint are not configured')
    from ot208.variant import load_unlocked
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE, UC_HOOK_MEM_READ, arm_const as arm
    image = load_unlocked(path)[0].data
    root = Path(capture)
    diagnostic = json.loads((root / 'diagnostic.json').read_text())
    low, sram = (root / 'low-ram.bin').read_bytes(), (root / 'sram.bin').read_bytes()
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for address, size in ((0, 0x100000), (0x08000000, 0x400000), (0x40000000, 0xA000), (0x50000000, 0x1000)):
        cpu.mem_map(address, size)
    cpu.mem_write(0x08000000, image); cpu.mem_write(0, low); cpu.mem_write(0x40000000, sram)
    ids = [getattr(arm, f'UC_ARM_REG_R{n}') for n in range(13)] + [arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC]
    initial = diagnostic['registers']['registers']
    cpu.reg_write(arm.UC_ARM_REG_CPSR, diagnostic['registers']['cpsr'])
    for register, value in zip(ids, initial): cpu.reg_write(register, value)
    requests = copy.deepcopy(diagnostic['dsp_runtime_request'])
    timing = copy.deepcopy(diagnostic['tdma_clock'])
    clock = {'now': diagnostic['device_clock_ticks'] - 1}
    def timing_snapshot():
        timing['last_instruction'] = clock['now']
        timing['counter'] = (clock['now'] // 32) % 5000
        timing['timed_events']['total_qbits'] = clock['now'] // 32
        return timing
    policy = virtual.VirtualReceiveUnderflowInputs(image, memory_read=cpu.mem_read,
        registers=lambda n: cpu.reg_read(ids[n]), request_snapshot=lambda: requests,
        timing_snapshot=timing_snapshot, device_clock=lambda: clock['now'], enabled=True)
    reads = []
    def code(cpu, pc, width, user):
        if pc == 0x400018D0:
            cpu.emu_stop()
        else:
            clock['now'] += 1
    def read(cpu, access, address, width, value, user):
        pc, sp = cpu.reg_read(ids[15]), cpu.reg_read(ids[13])
        result = policy.read_override(address, width, pc=pc, sp=sp)
        assert result == 0
        reads.append((address, pc, width))
        cpu.mem_write(address, result.to_bytes(width, 'little'))
    cpu.hook_add(UC_HOOK_CODE, code)
    cpu.hook_add(UC_HOOK_MEM_READ, read, begin=0x50000000, end=0x50000FFF)
    cpu.emu_start(0x081835CF, 0, count=100000)
    assert cpu.reg_read(ids[15]) == 0x400018D0
    assert reads == [(address, pc, 2) for address, pc, _ in virtual.READS]
    assert policy.snapshot()['issued_test_words'] == 9 and policy.snapshot()['verified_prior_native_records'] == 2
    assert requests == diagnostic['dsp_runtime_request'] and requests['pending_request_count'] == 4
    assert bytes(cpu.mem_read(0x458B4, 18)) == struct.pack('<3H', 0, 0, 2) * 3
    assert bytes(cpu.mem_read(0x458AC, 8)) == struct.pack('<2I', 3, 0)
    assert struct.unpack('<4h', cpu.mem_read(0xBAA2C, 8)) == (-887, -887, -887, -608)
    assert bytes(cpu.mem_read(0x08000000, len(image))) == image
