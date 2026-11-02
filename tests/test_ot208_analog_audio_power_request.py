"""A queued power setting is MCU output; no physical power result is supplied."""
import copy
import hashlib
import json
import os
from pathlib import Path
import struct

import pytest

from ot208 import analog_audio_power_request as analog
from ot208.afe_config import AFEConfiguration
from phoneemu.errors import Trap


@pytest.fixture
def context(monkeypatch):
    image, low, sram = bytearray(b'\xA5' * 0x400000), bytearray(0x100000), bytearray(0xA000)
    monkeypatch.setattr(analog, 'UNLOCKED_IMAGE_SHA256', hashlib.sha256(image).hexdigest())
    struct.pack_into('<4I', low, 0x45B7C, 1, 1, analog.PORT, 0xFF)
    struct.pack_into('<6I', low, 0x45BAC, 0x10, 0, 1, 1, 0x08184AF9, 0x20040)
    struct.pack_into('<6I', sram, analog.FRAME_SP - 0x40000000 + 0x10,
        analog.PORT, 0xFF, 0x45BAC, 1, 0x580002A4, analog.RETURN_PC | 1)
    registers = {n: 0x12340000 + n for n in range(16)}
    registers.update({0: 0xFF, 1: analog.PORT, 3: analog.FRAME_SP,
        4: 0x45B24, 5: 0x45B64, 6: 0, 13: analog.FRAME_SP, 14: analog.RETURN_PC | 1, 15: analog.STORE_PC})
    reads = []
    def read(address, size):
        reads.append((address, size))
        for start, data in ((0, low), (0x08000000, image), (0x40000000, sram)):
            if start <= address < address + size <= start + len(data):
                return bytes(data[address - start:address - start + size])
        raise AssertionError('analog output guard attempted a device/status read')
    afe = dict(enabled=True, firmware_sha256=analog.UNLOCKED_IMAGE_SHA256,
        mcu_start_requests=1, pending_engine_request=True, mcu_configuration_reads=1,
        mcu_configuration_reasserts=1, shared_operation_bus_word=1,
        captured_start=dict(address=0x80400020, width=2, value=1, pc=0x081845A2),
        captured_configuration_read=dict(address=0x80400024, width=2, value=0x900, pc=0x081845A4),
        captured_configuration_reassert=dict(address=0x80400024, width=2, value=0x900, pc=0x081845B0))
    vbi = dict(enabled=True, firmware_sha256=analog.UNLOCKED_IMAGE_SHA256,
        mcu_notification_requests=1, pending_notification=True,
        captured_request=dict(address=0x80320004, width=2, value=0x838, pc=0x08184B86,
            proof=dict(afe_start_pending=True)))
    backing = {0x80400000: 0, 0x80400020: 1, 0x80400024: 0x900,
               0x80500200: 0x77, 0x80500204: 0x1120, analog.PORT: 0}
    args = dict(memory_read=read, registers=registers.__getitem__,
        afe_start_snapshot=lambda: copy.deepcopy(afe), vbi_snapshot=lambda: copy.deepcopy(vbi))
    return dict(image=image, low=low, sram=sram, regs=registers, reads=reads, afe=afe,
        vbi=vbi, backing=backing, args=args,
        policy=analog.AnalogAudioPowerRequest(image, backing, enabled=True, **args))


def issue(context, **changes):
    args = dict(address=analog.PORT, width=2, value=0xFF, pc=analog.STORE_PC, sp=analog.FRAME_SP)
    args.update(changes)
    return context['policy'].write_override(**args)


def test_intrinsic_default_delegates_without_consulting_native_state(context):
    context['policy'] = analog.AnalogAudioPowerRequest(context['image'], context['backing'], **context['args'])
    assert not issue(context)
    assert context['policy'].read_override(analog.PORT, 2) is None
    assert context['reads'] == [] and context['backing'][analog.PORT] == 0


def test_exact_first_queued_output_is_retained_as_pending_without_physical_results(context):
    before = (bytes(context['low']), bytes(context['sram']), copy.deepcopy(context['afe']), copy.deepcopy(context['vbi']))
    backing = dict(context['backing'])
    assert issue(context)
    assert context['backing'] == backing | {analog.PORT: 0xFF}
    state = context['policy'].snapshot()
    assert state['mcu_power_requests'] == 1 and state['pending_analog_power_request']
    assert state['authored_configuration_word'] == 0xFF
    assert state['documented_rw_control_mask'] == 0x1F
    assert state['requested_undocumented_reserved_lanes'] == 0xE0
    assert 'UNKNOWN' in state['physical_readback_power_stabilization']
    assert 'none generated' in state['audio_samples_dsp_results_interrupts_acknowledgements']
    assert not context['policy'].sequence_pending
    assert (bytes(context['low']), bytes(context['sram']), context['afe'], context['vbi']) == before
    state['captured_request']['value'] = 0
    assert context['policy'].snapshot()['captured_request']['value'] == 0xFF
    passive = AFEConfiguration(context['backing'])
    for action in (lambda: passive.read_override(analog.PORT, 2), lambda: passive.write_override(analog.PORT, 2, 0)):
        with pytest.raises(Trap): action()
    assert context['backing'][analog.PORT] == 0xFF


@pytest.mark.parametrize('changes', [dict(width=1), dict(width=4), dict(width=True), dict(width=2.0),
    dict(value=0), dict(value=0x1C), dict(value=0x1F), dict(value=True), dict(value=0xFF + 0.0),
    dict(address=analog.PORT + 4), dict(pc=analog.STORE_PC + 2), dict(sp=analog.FRAME_SP + 4)])
def test_output_width_value_port_pc_and_frame_are_exact(context, changes):
    before = copy.deepcopy(context['policy'].snapshot()), dict(context['backing'])
    with pytest.raises(Trap): issue(context, **changes)
    assert (context['policy'].snapshot(), context['backing']) == before


@pytest.mark.parametrize('register', [0, 1, 3, 4, 5, 6, 13, 14, 15])
def test_native_queue_operands_and_caller_registers_are_required(context, register):
    context['regs'][register] ^= 1
    with pytest.raises(Trap): issue(context)


def test_unrelated_registers_and_stale_stack_locals_are_not_pinned(context):
    for register in (2, 7, 8, 9, 10, 11, 12): context['regs'][register] = register
    offset = analog.FRAME_SP - 0x40000000
    context['sram'][offset:offset + 0x10] = b'\xCC' * 0x10
    assert issue(context)


@pytest.mark.parametrize('address', [0x45B7C, 0x45B80, 0x45B84, 0x45B88,
    0x45BAC, 0x45BB0, 0x45BB4, 0x45BB8, 0x45BBC, 0x45BC0, 0x45B75, 0x45B77, 0x45B78])
def test_first_register_queue_audio_packet_and_following_operation_guards_are_exact(context, address):
    context['low'][address] ^= 1
    with pytest.raises(Trap): issue(context)


@pytest.mark.parametrize('offset', [0x10, 0x14, 0x18, 0x1C, 0x20, 0x24])
def test_copied_queue_item_and_native_saved_frame_are_required(context, offset):
    context['sram'][analog.FRAME_SP - 0x40000000 + offset] ^= 1
    with pytest.raises(Trap): issue(context)


@pytest.mark.parametrize('address', [window[0] for window in analog.CODE_WINDOWS])
def test_live_queue_helper_manager_and_callback_code_must_match_external_image(context, address):
    context['image'][address - 0x08000000] ^= 1
    with pytest.raises(Trap, match='code changed'): issue(context)


@pytest.mark.parametrize('failure', ['afe_done', 'afe_count', 'afe_request', 'afe_read', 'afe_reassert',
    'vbi_done', 'vbi_value', 'vbi_proof'])
def test_actual_afe_and_vbi_predecessors_are_required_and_remain_pending(context, failure):
    if failure == 'afe_done': context['afe']['pending_engine_request'] = False
    elif failure == 'afe_count': context['afe']['mcu_start_requests'] = True
    elif failure == 'afe_request': context['afe']['captured_start']['value'] = 0
    elif failure == 'afe_read': context['afe']['captured_configuration_read']['pc'] ^= 2
    elif failure == 'afe_reassert': context['afe']['captured_configuration_reassert']['width'] = 4
    elif failure == 'vbi_done': context['vbi']['pending_notification'] = False
    elif failure == 'vbi_value': context['vbi']['captured_request']['value'] ^= 1
    else: context['vbi']['captured_request']['proof']['afe_start_pending'] = False
    with pytest.raises(Trap): issue(context)
    assert context['backing'][analog.PORT] == 0


@pytest.mark.parametrize('address', [0x80400000, 0x80400020, 0x80400024, 0x80500200, 0x80500204, analog.PORT])
def test_known_afe_and_mixed_configuration_must_precede_request(context, address):
    context['backing'][address] ^= 1
    with pytest.raises(Trap): issue(context)


@pytest.mark.parametrize('width', [1, 2, 4])
def test_full_port_readback_is_withheld_after_request_even_with_known_rw_control_fields(context, width):
    assert context['policy'].read_override(analog.PORT, width) is None
    assert issue(context)
    with pytest.raises(Trap, match='readback'):
        context['policy'].read_override(analog.PORT, width)


@pytest.mark.parametrize('value', [0, 0xFF, 0x1C, 0x1F])
def test_future_stop_retry_and_reconfiguration_are_strict_after_disable(context, value):
    assert issue(context)
    context['policy'].enabled = False
    with pytest.raises(Trap, match='stop/retry'): issue(context, value=value)
    with pytest.raises(Trap, match='readback'): context['policy'].read_override(analog.PORT, 2)
    assert context['backing'][analog.PORT] == 0xFF


def test_other_ports_and_prior_zero_initialization_keep_existing_owners(context):
    assert not context['policy'].write_override(analog.PORT, 2, 0, pc=0x080D8D36)
    assert not context['policy'].write_override(analog.PORT + 4, 2, 0xFF, pc=0)
    assert context['policy'].read_override(analog.PORT + 4, 2) is None
    assert context['policy'].read_override(0x5800041C, 2) is None
    assert context['reads'] == []


@pytest.mark.parametrize('callback', [lambda address, size: None, lambda address, size: b''])
def test_missing_or_partial_ordinary_memory_stays_diagnostic(context, callback):
    context['policy'] = analog.AnalogAudioPowerRequest(context['image'], context['backing'], enabled=True,
        **(context['args'] | dict(memory_read=callback)))
    with pytest.raises(Trap, match='incomplete'): issue(context)


@pytest.mark.parametrize('change', [dict(enabled=1), dict(memory_read=None), dict(registers=None),
    dict(afe_start_snapshot=None), dict(vbi_snapshot=None)])
def test_constructor_requires_explicit_typed_contract(context, change):
    with pytest.raises(ValueError): analog.AnalogAudioPowerRequest(context['image'], context['backing'], **(context['args'] | change))


def test_wrong_external_image_is_rejected_even_when_disabled(context):
    with pytest.raises(ValueError, match='identity mismatch'):
        analog.AnalogAudioPowerRequest(context['image'][:-1], context['backing'], **context['args'])


def test_external_native_pending_store_through_complete_remaining_queue_helper():
    path, capture = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_ANALOG_AUDIO_POWER_CHECKPOINT')
    if not path or not capture:
        pytest.skip('external unlocked image and complete queued analog-power checkpoint are not configured')
    from ot208.variant import load_unlocked
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, arm_const as arm
    image, root = load_unlocked(path)[0].data, Path(capture)
    diagnostic = json.loads((root / 'diagnostic.json').read_text())
    assert diagnostic['registers']['registers'][15] == analog.STORE_PC
    backing = {int(address, 16): value for address, value in diagnostic['afe_configuration']['registers'].items()}
    before_backing = dict(backing)
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for address, size in ((0, 0x100000), (0x08000000, 0x400000), (0x40000000, 0xA000), (0x80500000, 0x1000)):
        cpu.mem_map(address, size)
    cpu.mem_write(0x08000000, image)
    cpu.mem_write(0, (root / 'low-ram.bin').read_bytes())
    cpu.mem_write(0x40000000, (root / 'sram.bin').read_bytes())
    ids = [getattr(arm, f'UC_ARM_REG_R{n}') for n in range(13)] + [arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC]
    cpu.reg_write(arm.UC_ARM_REG_CPSR, diagnostic['registers']['cpsr'])
    for register, value in zip(ids, diagnostic['registers']['registers']): cpu.reg_write(register, value)
    afe, vbi = copy.deepcopy(diagnostic['afe_pending_audio_start']), copy.deepcopy(diagnostic['vbi_pending_audio_notification'])
    policy = analog.AnalogAudioPowerRequest(image, backing, memory_read=cpu.mem_read,
        registers=lambda n: cpu.reg_read(ids[n]), afe_start_snapshot=lambda: afe, vbi_snapshot=lambda: vbi, enabled=True)
    before_low, before_sram = bytes(cpu.mem_read(0, 0x100000)), bytes(cpu.mem_read(0x40000000, 0xA000))
    writes = []
    def write(cpu, access, address, width, value, user):
        assert policy.write_override(address, width, value, pc=cpu.reg_read(ids[15]), sp=cpu.reg_read(ids[13]))
        writes.append((address, width, value))
    def read(cpu, access, address, width, value, user):
        raise AssertionError('native analog queue helper unexpectedly requested physical device readback')
    cpu.hook_add(UC_HOOK_MEM_WRITE, write, begin=0x80500000, end=0x80500FFF)
    cpu.hook_add(UC_HOOK_MEM_READ, read, begin=0x80500000, end=0x80500FFF)
    cpu.emu_start(analog.STORE_PC | 1, analog.RETURN_PC, count=100)
    assert cpu.reg_read(ids[15]) == analog.RETURN_PC
    assert writes == [(analog.PORT, 2, 0xFF)]
    assert backing == before_backing | {analog.PORT: 0xFF}
    assert bytes(cpu.mem_read(0, 0x100000)) == before_low and bytes(cpu.mem_read(0x40000000, 0xA000)) == before_sram
    assert cpu.reg_read(ids[13]) == analog.FRAME_SP + 0x28
    assert policy.snapshot()['pending_analog_power_request']
    assert afe == diagnostic['afe_pending_audio_start'] and vbi == diagnostic['vbi_pending_audio_notification']
    assert diagnostic['dsp_runtime_request']['request_count'] == diagnostic['dsp_runtime_request']['pending_request_count'] == 2228
    assert bytes(cpu.mem_read(0x08000000, len(image))) == image
