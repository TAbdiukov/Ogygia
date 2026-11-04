"""A native start request remains pending; it supplies no audio/DSP result."""
import copy
import hashlib
import json
import os
from pathlib import Path
import struct

import pytest

from ot208 import afe_pending_audio_start as pending
from ot208.afe_config import AFEConfiguration
from phoneemu.errors import Trap


@pytest.fixture
def context(monkeypatch):
    image, low, sram = bytearray(b'\xA5' * 0x400000), bytearray(0x100000), bytearray(0xA000)
    monkeypatch.setattr(pending, 'UNLOCKED_IMAGE_SHA256', hashlib.sha256(image).hexdigest())
    struct.pack_into('<6I', low, 0x45BAC, 0, 0, 1, 1, 0x08184AF9, 0x20040)
    struct.pack_into('<5I', sram, pending.FRAME_SP - 0x40000000 + 0x14,
                    0x45BAC, 1, 0x580002A4, 0, 0x080D977F)
    registers, reads = {}, []
    def read(address, size):
        reads.append((address, size))
        for start, data in ((0, low), (0x08000000, image), (0x40000000, sram)):
            if start <= address < address + size <= start + len(data):
                return bytes(data[address - start:address - start + size])
        raise AssertionError('pending audio guard attempted an unsupported input read')
    fir = dict(enabled=True, firmware_sha256=pending.UNLOCKED_IMAGE_SHA256,
        captured_halfwords=16, mcu_copy_stores_complete=True,
        captured_writes=[dict(index=index, address=pending.DESTINATION + 2 * index,
            width=2, value=0xA5A5, pc=pending.STORE_PC) for index in range(16)])
    backing = {0x80400000: 0, pending.OPERATION: 0, pending.CONFIGURATION: 0x900}
    args = dict(memory_read=read, registers=registers.__getitem__, fir_snapshot=lambda: copy.deepcopy(fir))
    result = dict(image=image, low=low, sram=sram, regs=registers, reads=reads, fir=fir, backing=backing,
        args=args, policy=pending.AFEPendingAudioStart(image, backing, enabled=True, **args))
    prepare(result, pending.START_PC)
    return result


def prepare(context, pc):
    context['regs'].update({n: 0x12340000 + n for n in range(16)})
    context['regs'].update({0: 0x900 if pc == pending.CONFIG_WRITE_PC else 0,
        1: pending.OPERATION, 2: 0x900 if pc == pending.CONFIG_WRITE_PC else 1,
        3: 1, 4: 0, 5: 2, 6: 64, 7: 64,
        13: pending.FRAME_SP, 14: pending.RETURN_PC | 1, 15: pc})


def start(context, **changes):
    args = dict(address=pending.OPERATION, width=2, value=1,
        pc=pending.START_PC, sp=pending.FRAME_SP)
    args.update(changes)
    return context['policy'].write_override(**args)


def config_read(context, **changes):
    args = dict(address=pending.CONFIGURATION, width=2, pc=pending.CONFIG_READ_PC, sp=pending.FRAME_SP)
    args.update(changes)
    return context['policy'].read_override(**args)


def reassert(context, **changes):
    args = dict(address=pending.CONFIGURATION, width=2, value=0x900,
        pc=pending.CONFIG_WRITE_PC, sp=pending.FRAME_SP)
    args.update(changes)
    return context['policy'].write_override(**args)


def test_intrinsic_default_delegates_without_reading_runtime_context(context):
    policy = pending.AFEPendingAudioStart(context['image'], context['backing'], **context['args'])
    assert not policy.write_override(pending.OPERATION, 2, 1, pc=pending.START_PC, sp=pending.FRAME_SP)
    assert policy.read_override(pending.OPERATION, 2, pc=pending.START_PC) is None
    assert context['reads'] == [] and context['backing'][pending.OPERATION] == 0


def test_request_and_single_followup_remain_pending_without_false_idle_or_outputs(context):
    low, sram, fir = bytes(context['low']), bytes(context['sram']), copy.deepcopy(context['fir'])
    assert start(context)
    assert context['backing'][pending.OPERATION] == 1
    prepare(context, pending.CONFIG_READ_PC)
    assert config_read(context) == 0x900
    prepare(context, pending.CONFIG_WRITE_PC)
    assert reassert(context)
    state = context['policy'].snapshot()
    assert state['mcu_start_requests'] == state['mcu_configuration_reads'] == state['mcu_configuration_reasserts'] == 1
    assert state['pending_engine_request'] and state['shared_operation_bus_word'] == 1
    assert 'UNKNOWN' in state['physical_operation_readback_reset_completion']
    assert 'none generated' in state['dsp_samples_audio_interrupts_mcu_irqs']
    assert 'does not establish response2' in state['dsp_playback_acknowledgement_5800041c']
    assert not context['policy'].sequence_pending
    assert (bytes(context['low']), bytes(context['sram']), context['fir']) == (low, sram, fir)
    state['captured_start']['value'] = 0
    assert context['policy'].snapshot()['captured_start']['value'] == 1
    passive = AFEConfiguration(context['backing'], retain_iir_request=True)
    for action in (lambda: passive.read_override(pending.OPERATION, 2),
                   lambda: passive.write_override(pending.OPERATION, 2, 0),
                   lambda: passive.write_override(pending.CONFIGURATION, 2, 0x900),
                   lambda: passive.write_override(0x80400018, 2, 8)):
        with pytest.raises(Trap): action()
    assert context['backing'][pending.OPERATION] == 1


@pytest.mark.parametrize('changes', [dict(width=1), dict(width=4), dict(width=True), dict(width=2.0),
    dict(value=0), dict(value=True), dict(value=2), dict(address=pending.CONFIGURATION),
    dict(pc=pending.START_PC + 2), dict(sp=pending.FRAME_SP + 4)])
def test_wrong_start_bus_context_cannot_create_or_consume_a_token(context, changes):
    before, backing = context['policy'].snapshot(), dict(context['backing'])
    with pytest.raises(Trap): start(context, **changes)
    assert context['policy'].snapshot() == before and context['backing'] == backing


@pytest.mark.parametrize('register', [0, 1, 2, 3, 4, 5, 6, 7, 13, 14, 15])
def test_relevant_helper_callback_and_dispatcher_registers_are_required(context, register):
    context['regs'][register] ^= 1
    with pytest.raises(Trap): start(context)
    assert context['backing'][pending.OPERATION] == 0


def test_unrelated_interrupted_registers_and_stale_caller_locals_are_not_pinned(context):
    for register in range(8, 13): context['regs'][register] = register
    context['sram'][pending.FRAME_SP - 0x40000000:pending.FRAME_SP - 0x40000000 + 0x14] = b'\xCC' * 0x14
    assert start(context)


@pytest.mark.parametrize('address', [0x45BAC, 0x45BB0, 0x45BB4, 0x45BB8, 0x45BBC, 0x45BC0, 0x45B78])
def test_first_consumed_audio_queue_and_request_packet_must_match(context, address):
    context['low'][address] ^= 1
    with pytest.raises(Trap): start(context)


@pytest.mark.parametrize('offset', [0x14, 0x18, 0x1C, 0x20, 0x24])
def test_saved_dispatcher_frame_proves_actual_callback(context, offset):
    context['sram'][pending.FRAME_SP - 0x40000000 + offset] ^= 1
    with pytest.raises(Trap): start(context)


@pytest.mark.parametrize('address', [window[0] for window in pending.CODE_WINDOWS])
def test_live_helper_caller_dispatcher_and_enqueue_bytes_are_required(context, address):
    context['image'][address - 0x08000000] ^= 1
    with pytest.raises(Trap, match='code changed'): start(context)


@pytest.mark.parametrize('change', ['count', 'complete', 'disabled', 'identity', 'missing', 'payload', 'order', 'bool'])
def test_actual_complete_ordered_fir_output_is_a_prerequisite(context, change):
    state = context['fir']
    if change == 'count': state['captured_halfwords'] = 15
    elif change == 'complete': state['mcu_copy_stores_complete'] = False
    elif change == 'disabled': state['enabled'] = False
    elif change == 'identity': state['firmware_sha256'] = '0' * 64
    elif change == 'missing': state['captured_writes'].pop()
    elif change == 'payload': state['captured_writes'][0]['value'] ^= 1
    elif change == 'order': state['captured_writes'].reverse()
    else: state['captured_writes'][1]['index'] = True
    with pytest.raises(Trap): start(context)
    assert context['backing'][pending.OPERATION] == 0


@pytest.mark.parametrize('address,value', [(0x80400000, 1), (0x80400000, True),
    (pending.OPERATION, 1), (pending.OPERATION, None), (pending.CONFIGURATION, 0x100),
    (pending.CONFIGURATION, True)])
def test_initial_operation_and_configuration_state_must_be_established(context, address, value):
    context['backing'][address] = value
    with pytest.raises(Trap): start(context)


def test_start_does_not_own_unrelated_configuration_or_old_zero_initialization(context):
    assert context['policy'].read_override(pending.OPERATION, 2, pc=0x0818459C) is None
    assert not context['policy'].write_override(pending.OPERATION, 2, 0, pc=0x080D8D30)
    assert not context['policy'].write_override(0x80500204, 2, 0x1120, pc=0)
    assert context['reads'] == []


@pytest.mark.parametrize('width', [1, 2, 4, True])
def test_every_pending_operation_read_stays_diagnostic(context, width):
    assert start(context)
    before = context['policy'].snapshot()
    with pytest.raises(Trap, match='readback'):
        context['policy'].read_override(pending.OPERATION, width, pc=0x0818459C)
    assert context['policy'].snapshot() == before


@pytest.mark.parametrize('value', [0, 1, 2, True])
def test_pending_stop_restart_and_overwrite_never_delegate_to_passive_owner(context, value):
    assert start(context)
    with pytest.raises(Trap, match='stop/restart'):
        start(context, value=value)
    assert context['backing'][pending.OPERATION] == 1


def test_followup_order_and_uniqueness_are_required(context):
    assert start(context)
    prepare(context, pending.CONFIG_WRITE_PC)
    with pytest.raises(Trap, match='reassert'): reassert(context)
    prepare(context, pending.CONFIG_READ_PC)
    assert config_read(context) == 0x900
    with pytest.raises(Trap, match='single'): config_read(context)
    prepare(context, pending.CONFIG_WRITE_PC)
    assert reassert(context)
    # Completed receipts do not own a normal configuration latch forever.
    assert not reassert(context)
    assert config_read(context) is None
    assert context['policy'].snapshot()['pending_engine_request']


@pytest.mark.parametrize('changes', [dict(width=1), dict(width=4), dict(width=True),
    dict(pc=pending.CONFIG_READ_PC + 2), dict(sp=pending.FRAME_SP + 4)])
def test_followup_read_is_exact_native_halfword_and_context(context, changes):
    assert start(context)
    prepare(context, pending.CONFIG_READ_PC)
    with pytest.raises(Trap): config_read(context, **changes)
    assert context['policy'].snapshot()['mcu_configuration_reads'] == 0


@pytest.mark.parametrize('changes', [dict(width=1), dict(width=4), dict(width=True), dict(value=0x100),
    dict(value=True), dict(pc=pending.CONFIG_WRITE_PC + 2), dict(sp=pending.FRAME_SP + 4)])
def test_followup_write_cannot_change_fields_or_bypass_token(context, changes):
    assert start(context)
    prepare(context, pending.CONFIG_READ_PC)
    assert config_read(context) == 0x900
    prepare(context, pending.CONFIG_WRITE_PC)
    before = context['policy'].snapshot()
    with pytest.raises(Trap): reassert(context, **changes)
    assert context['policy'].snapshot() == before


def test_disabling_capture_cannot_restore_idle_or_remove_pending_retirement_guards(context):
    assert start(context)
    context['policy'].enabled = False
    for action in (lambda: start(context, value=0),
        lambda: context['policy'].read_override(pending.OPERATION, 2, pc=pending.START_PC),
        lambda: config_read(context)):
        with pytest.raises(Trap): action()
    assert context['backing'][pending.OPERATION] == 1


@pytest.mark.parametrize('callback', [lambda address, size: None, lambda address, size: b''])
def test_missing_or_partial_memory_is_not_evidence(context, callback):
    context['policy'] = pending.AFEPendingAudioStart(context['image'], context['backing'], enabled=True,
        **(context['args'] | dict(memory_read=callback)))
    with pytest.raises(Trap, match='incomplete'): start(context)


@pytest.mark.parametrize('change', [dict(enabled=1), dict(memory_read=None), dict(registers=None), dict(fir_snapshot=None)])
def test_constructor_requires_explicit_typed_contract(context, change):
    with pytest.raises(ValueError): pending.AFEPendingAudioStart(context['image'], context['backing'], **(context['args'] | change))


def test_wrong_external_image_is_rejected_even_when_disabled(context):
    with pytest.raises(ValueError, match='identity mismatch'):
        pending.AFEPendingAudioStart(context['image'][:-1], context['backing'], **context['args'])


def test_external_native_full_audio_clock_helper_records_request_and_unchanged_configuration():
    path, capture = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_AFE_START_CHECKPOINT')
    if not path or not capture:
        pytest.skip('external unlocked firmware and complete native AFE-start checkpoint are not configured')
    from ot208.variant import load_unlocked
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, arm_const as arm
    image, root = load_unlocked(path)[0].data, Path(capture)
    diagnostic = json.loads((root / 'diagnostic.json').read_text())
    assert diagnostic['registers']['registers'][15] == pending.START_PC
    backing = {int(address, 16): value for address, value in diagnostic['afe_configuration']['registers'].items()}
    passive = AFEConfiguration(backing, retain_iir_request=True)
    before = dict(backing)
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for address, size in ((0, 0x100000), (0x08000000, 0x400000), (0x40000000, 0xA000),
                          (0x80000000, 0x1000), (0x80400000, 0x1000)):
        cpu.mem_map(address, size)
    cpu.mem_write(0x08000000, image)
    cpu.mem_write(0, (root / 'low-ram.bin').read_bytes())
    cpu.mem_write(0x40000000, (root / 'sram.bin').read_bytes())
    ids = [getattr(arm, f'UC_ARM_REG_R{n}') for n in range(13)] + [arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC]
    cpu.reg_write(arm.UC_ARM_REG_CPSR, diagnostic['registers']['cpsr'])
    for register, value in zip(ids, diagnostic['registers']['registers']): cpu.reg_write(register, value)
    policy = pending.AFEPendingAudioStart(image, backing, memory_read=cpu.mem_read,
        registers=lambda n: cpu.reg_read(ids[n]), fir_snapshot=lambda: copy.deepcopy(diagnostic['dsp_upsample_fir_copy']), enabled=True)
    accesses = []
    def read(cpu, access, address, width, value, user):
        pc, sp = cpu.reg_read(ids[15]), cpu.reg_read(ids[13])
        result = policy.read_override(address, width, pc=pc, sp=sp)
        if result is None: result = passive.read_override(address, width)
        assert result is not None
        accesses.append(('read', pc, address, width, result))
        cpu.mem_write(address, result.to_bytes(width, 'little'))
    def write(cpu, access, address, width, value, user):
        pc, sp = cpu.reg_read(ids[15]), cpu.reg_read(ids[13])
        if address != 0x80000328:
            assert policy.write_override(address, width, value, pc=pc, sp=sp)
        else:
            assert (pc, width, value) == (0x08184598, 2, 0x1000)
        accesses.append(('write', pc, address, width, value))
    cpu.hook_add(UC_HOOK_MEM_READ, read, begin=0x80400000, end=0x80400FFF)
    cpu.hook_add(UC_HOOK_MEM_WRITE, write, begin=0x80000000, end=0x80400FFF)
    cpu.emu_start(0x0818458D, pending.RETURN_PC, count=100)
    assert cpu.reg_read(ids[15]) == pending.RETURN_PC
    assert accesses == [('write', 0x08184598, 0x80000328, 2, 0x1000),
        ('read', 0x0818459C, pending.OPERATION, 2, 0),
        ('write', pending.START_PC, pending.OPERATION, 2, 1),
        ('read', pending.CONFIG_READ_PC, pending.CONFIGURATION, 2, 0x900),
        ('write', pending.CONFIG_WRITE_PC, pending.CONFIGURATION, 2, 0x900)]
    assert backing == before | {pending.OPERATION: 1}
    assert policy.snapshot()['pending_engine_request']
    assert policy.snapshot()['mcu_configuration_reasserts'] == 1
    assert bytes(cpu.mem_read(0x08000000, len(image))) == image
    assert diagnostic['dsp_runtime_request']['request_count'] == diagnostic['dsp_runtime_request']['pending_request_count'] == 2220
    for action in (lambda: policy.read_override(pending.OPERATION, 2, pc=0x0818459C),
                   lambda: policy.write_override(pending.OPERATION, 2, 0, pc=0x081845CE)):
        with pytest.raises(Trap): action()
