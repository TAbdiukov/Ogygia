"""One native ROM-to-DSP configuration copy is output, never a DSP result."""
import hashlib
import json
import os
from pathlib import Path
import struct

import pytest

from ot208 import dsp_upsample_fir_copy as fir
from phoneemu.errors import Trap


@pytest.fixture
def context(monkeypatch):
    image, low, sram = bytearray(b'\xA5' * 0x400000), bytearray(0x100000), bytearray(0xA000)
    # Synthetic words check exact unsigned bus payloads; supplied coefficients
    # are read only from the external firmware in the native regression below.
    words = [0, 1, 0x7FFF, 0x8000, 0xFFFF] + [index * 0x1011 & 0xFFFF for index in range(11)]
    struct.pack_into('<16H', image, fir.SOURCE - 0x08000000, *words)
    monkeypatch.setattr(fir, 'UNLOCKED_IMAGE_SHA256', hashlib.sha256(image).hexdigest())
    struct.pack_into('<4I', low, fir.FRAME_SP, 0x6B634, 0, 0, fir.CALLER_RETURN)
    struct.pack_into('<I', low, fir.FRAME_SP + 0x1C, 0x0816CC6D)
    struct.pack_into('<2I', low, fir.FRAME_SP + 0x28, 0x0813D2F9, 0x0813D36D)
    registers, reads = {}, []
    def read(address, size):
        reads.append((address, size))
        for start, data in ((0, low), (0x08000000, image), (0x40000000, sram)):
            if start <= address < address + size <= start + len(data):
                return bytes(data[address - start:address - start + size])
        raise AssertionError('FIR guard attempted a device or unbounded source read')
    args = dict(memory_read=read, registers=registers.__getitem__)
    result = dict(image=image, low=low, regs=registers, reads=reads, words=words, args=args,
        policy=fir.DSPUpsampleFIRCopy(image, enabled=True, **args))
    prepare(result, 0)
    return result


def prepare(context, index):
    context['regs'].update({n: 0x12340000 + n + index for n in range(16)})
    context['regs'].update({0: 15 - index, 1: fir.SOURCE + 2 * (index + 1),
        2: fir.DESTINATION + 2 * index, 3: context['words'][index], 4: 64, 5: 2,
        13: fir.FRAME_SP, 14: fir.CALLER_RETURN, 15: fir.STORE_PC})


def issue(context, index=0, **changes):
    args = dict(address=fir.DESTINATION + 2 * index, width=2,
        value=context['words'][index], pc=fir.STORE_PC, sp=fir.FRAME_SP)
    args.update(changes)
    return context['policy'].write_override(**args)


def test_intrinsic_default_is_disabled_without_runtime_reads(context):
    context['policy'] = fir.DSPUpsampleFIRCopy(context['image'], **context['args'])
    assert not issue(context) and context['reads'] == []
    assert context['policy'].snapshot()['captured_halfwords'] == 0


def test_all_sixteen_ordered_native_words_are_preserved_without_dsp_output(context):
    before = bytes(context['low']), bytes(context['image'])
    for index in range(16):
        prepare(context, index)
        assert issue(context, index)
    state = context['policy'].snapshot()
    assert state['captured_halfwords'] == 16 and state['mcu_copy_stores_complete'] is True
    assert [record['value'] for record in state['captured_writes']] == context['words']
    assert not state['sequence_pending'] and context['policy'].sequence_pending is False
    assert 'not DSP completion' in state['dsp_execution_outputs_acknowledgements_completion_irqs']
    assert (bytes(context['low']), bytes(context['image'])) == before
    assert all(address < 0x50000000 for address, _ in context['reads'])
    state['captured_writes'][0]['value'] = 1
    assert context['policy'].snapshot()['captured_writes'][0]['value'] == context['words'][0]
    with pytest.raises(Trap, match='already captured'):
        issue(context, 15)


@pytest.mark.parametrize('changes', [dict(width=1), dict(width=4), dict(width=True), dict(width=2.0),
    dict(value=-1), dict(value=0x10000), dict(value=True), dict(value=1),
    dict(address=fir.DESTINATION + 2), dict(pc=fir.STORE_PC + 2), dict(sp=fir.FRAME_SP + 4)])
def test_wrong_width_value_order_pc_or_frame_is_diagnostic_before_capture(context, changes):
    before = context['policy'].snapshot()
    with pytest.raises(Trap): issue(context, **changes)
    assert context['policy'].snapshot() == before


@pytest.mark.parametrize('register', [0, 1, 2, 3, 4, 5, 13, 14, 15])
def test_native_loop_operands_and_actual_caller_arguments_are_required(context, register):
    context['regs'][register] ^= 1
    with pytest.raises(Trap): issue(context)
    assert context['policy'].snapshot()['captured_halfwords'] == 0


def test_unrelated_saved_register_values_do_not_define_copy_operands(context):
    for register in range(6, 13): context['regs'][register] = register
    assert issue(context)


@pytest.mark.parametrize('offset', [0, 4, 8, 12, 0x1C, 0x28, 0x2C])
def test_actual_med_caller_stack_is_checked(context, offset):
    context['low'][fir.FRAME_SP + offset] ^= 1
    with pytest.raises(Trap, match='MED caller'): issue(context)


@pytest.mark.parametrize('address', [fir.COPY_CODE[0], fir.CALLER_CODE[0], fir.SOURCE])
def test_live_copy_caller_and_source_must_match_external_image(context, address):
    context['image'][address - 0x08000000] ^= 1
    with pytest.raises(Trap, match='external image'): issue(context)


def test_skipping_or_replaying_one_store_cannot_reuse_a_previous_index(context):
    assert issue(context)
    prepare(context, 1)
    with pytest.raises(Trap): issue(context, 0)
    assert issue(context, 1)
    prepare(context, 3)
    with pytest.raises(Trap): issue(context, 3)
    assert context['policy'].snapshot()['captured_halfwords'] == 2


def test_no_general_bank_readback_or_other_native_invocation_is_added(context):
    assert not context['policy'].write_override(fir.DESTINATION + 32, 2, 0, pc=fir.STORE_PC + 2)
    assert context['policy'].read_override(fir.DESTINATION, 2, pc=fir.STORE_PC) is None
    assert context['policy'].read_override(0x68100000, 4) is None
    assert context['reads'] == []
    with pytest.raises(Trap): issue(context, address=0x68100000)


@pytest.mark.parametrize('callback', [lambda address, size: None, lambda address, size: b''])
def test_incomplete_ordinary_memory_capture_stays_diagnostic(context, callback):
    context['policy'] = fir.DSPUpsampleFIRCopy(context['image'], enabled=True,
        **(context['args'] | dict(memory_read=callback)))
    with pytest.raises(Trap, match='incomplete'): issue(context)


@pytest.mark.parametrize('change', [dict(enabled=1), dict(memory_read=None), dict(registers=None)])
def test_constructor_rejects_incomplete_contract(context, change):
    with pytest.raises(ValueError): fir.DSPUpsampleFIRCopy(context['image'], **(context['args'] | change))


def test_external_image_identity_is_required_even_when_disabled(context):
    with pytest.raises(ValueError, match='identity mismatch'):
        fir.DSPUpsampleFIRCopy(context['image'][:-1], **context['args'])


def test_external_native_sixteen_halfword_copy_is_configuration_only():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    capture = os.environ.get('OT208_UPSAMPLE_FIR_CHECKPOINT')
    if not path or not capture:
        pytest.skip('external unlocked firmware and native upsampling FIR checkpoint are not configured')
    from ot208.variant import load_unlocked
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE, UC_HOOK_MEM_WRITE, UC_HOOK_MEM_READ, arm_const as arm
    image, root = load_unlocked(path)[0].data, Path(capture)
    diagnostic = json.loads((root / 'diagnostic.json').read_text())
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for address, size in ((0, 0x100000), (0x08000000, 0x400000), (0x40000000, 0xA000), (0x68107000, 0x1000)):
        cpu.mem_map(address, size)
    cpu.mem_write(0x08000000, image)
    cpu.mem_write(0, (root / 'low-ram.bin').read_bytes())
    cpu.mem_write(0x40000000, (root / 'sram.bin').read_bytes())
    ids = [getattr(arm, f'UC_ARM_REG_R{n}') for n in range(13)] + [arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC]
    cpu.reg_write(arm.UC_ARM_REG_CPSR, diagnostic['registers']['cpsr'])
    for register, value in zip(ids, diagnostic['registers']['registers']): cpu.reg_write(register, value)
    policy = fir.DSPUpsampleFIRCopy(image, memory_read=cpu.mem_read,
        registers=lambda n: cpu.reg_read(ids[n]), enabled=True)
    writes = []
    def code(cpu, pc, width, user):
        if pc == fir.LOOP_EXIT_PC: cpu.emu_stop()
    def write(cpu, access, address, width, value, user):
        assert policy.write_override(address, width, value, pc=cpu.reg_read(ids[15]), sp=cpu.reg_read(ids[13]))
        writes.append((address, width, value))
    def read(cpu, access, address, width, value, user):
        raise AssertionError('native FIR copy unexpectedly requested DSP input')
    cpu.hook_add(UC_HOOK_CODE, code)
    cpu.hook_add(UC_HOOK_MEM_WRITE, write, begin=0x68107000, end=0x68107FFF)
    cpu.hook_add(UC_HOOK_MEM_READ, read, begin=0x68107000, end=0x68107FFF)
    cpu.emu_start(fir.STORE_PC | 1, 0, count=1000)
    source_words = struct.unpack_from('<16H', image, fir.SOURCE - 0x08000000)
    assert cpu.reg_read(ids[15]) == fir.LOOP_EXIT_PC
    assert writes == [(fir.DESTINATION + 2 * index, 2, value) for index, value in enumerate(source_words)]
    assert policy.snapshot()['captured_halfwords'] == 16 and policy.snapshot()['mcu_copy_stores_complete'] is True
    assert cpu.reg_read(ids[0]) == 0xFFFFFFFF
    assert cpu.reg_read(ids[1]) == fir.SOURCE + 32 and cpu.reg_read(ids[2]) == fir.DESTINATION + 32
    assert bytes(cpu.mem_read(0x08000000, len(image))) == image
    assert policy.read_override(fir.DESTINATION, 2) is None
