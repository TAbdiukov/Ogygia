"""The native masked A4 echo preserves, rather than invents, low11 DSP bits."""
import hashlib
import os
import struct

import pytest

from ot208 import opaque_dsp_masked_echo as opaque
from ot208.variant import load_unlocked
from phoneemu.errors import Trap


SP = 0x40005C44
RETURNS = ((0x14, 0x4000323B), (0x2C, 0x400017FB), (0x44, 0x0819A267))


def build_fixture(image):
    low, sram, live = bytearray(0x100000), bytearray(0xA000), bytearray(image)
    for destination, source, size in ((opaque.HELPER, opaque.HELPER_SOURCE, opaque.HELPER_SIZE),
            (opaque.CALLER, opaque.CALLER_SOURCE, opaque.CALLER_SIZE),
            (opaque.OUTER_CALLER, opaque.OUTER_SOURCE, opaque.OUTER_SIZE)):
        sram[destination - 0x40000000:destination - 0x40000000 + size] = image[
            source - 0x08000000:source - 0x08000000 + size]
    for offset, value in RETURNS:
        struct.pack_into('<I', sram, SP - 0x40000000 + offset, value)
    low[0x459EC:0x459EE] = b'\x0c\0'
    regs = {n: 0x1000 + n for n in range(15)}
    regs.update({0: 0, 2: 0xBB428, 4: 0, 5: 0xFFFF, 6: 0x58000020,
                 7: 0x500000A0, 12: 0x08198A2D, 13: SP, 14: 0x4000323B})
    sherif = dict(enabled=True, active=True, firmware_sha256=opaque.UNLOCKED_SHA256)
    calibration = dict(enabled=True, firmware_sha256=opaque.UNLOCKED_SHA256, requests=1,
        sequence_pending=False, request=dict(command=7, address=0x5000008A, width=2, pc=0x080EBC20, state=0),
        invalidated_command_buffer_range=[0x5000008A, 0x500000FE])
    mask, words, reads = [0xFFFF], {opaque.KNOWN_ADDRESS: 0}, []
    def read(address, size):
        reads.append((address, size))
        for base, data in ((0, low), (0x08000000, live), (0x40000000, sram)):
            if base <= address < address + size <= base + len(data):
                return bytes(data[address - base:address - base + size])
        raise AssertionError('guard inspected device/unbounded memory')
    args = dict(memory_read=read, registers=regs.__getitem__, word_known_mask=lambda a: mask[0],
        known_words=lambda: words, sherif_snapshot=lambda: sherif, calibration_snapshot=lambda: calibration)
    model = opaque.OpaqueDSPMaskedFieldEcho(image, enabled=True, **args)
    return dict(model=model, image=live, low=low, sram=sram, regs=regs, sherif=sherif,
                calibration=calibration, mask=mask, words=words, reads=reads, args=args)


@pytest.fixture
def fixture(monkeypatch):
    image = b'\xA5' * 0x400000
    monkeypatch.setattr(opaque, 'UNLOCKED_SHA256', hashlib.sha256(image).hexdigest())
    return build_fixture(image)


def issue(fixture, **changes):
    args = dict(address=opaque.ADDRESS, width=2, pc=opaque.READ_PC, sp=SP)
    args.update(changes)
    return fixture['model'].read_override(**args)


def step(fixture, pc, **changes):
    regs = fixture['regs']
    regs[6] = 0x58000020 if pc <= 0x40002D12 else 0x58000040
    r1 = regs[1] if pc == 0x40002D02 else (0x1F if pc == 0x40002D04 else 0xF800 if pc <= 0x40002D08 else 0)
    args = dict(r0=0, r1=r1, r2=regs[2] if pc <= 0x40002D0A else 0, cpsr=0x40000033, sp=SP)
    args.update(changes)
    fixture['model'].observe_instruction(pc, **args)


def stores(fixture, order='board-first', **changes):
    model = fixture['model']
    args = dict(address=opaque.ADDRESS, width=2, value=0, pc=opaque.STORE_PC, sp=SP)
    args.update(changes)
    def board():
        assert model.write_override(**args)
    def observer():
        other = dict(args)
        other['size'] = other.pop('width')
        other.pop('sp')
        model.observe_guest_write(**other)
    for callback in (board, observer) if order == 'board-first' else (observer, board):
        callback()


def finish(fixture, order='board-first'):
    for pc in opaque.FOLLOWING_PCS:
        step(fixture, pc)
        if pc == opaque.STORE_PC:
            stores(fixture, order)


def test_default_disabled_and_other_sites_delegate_without_guard_reads(fixture):
    fixture['model'] = opaque.OpaqueDSPMaskedFieldEcho(fixture['image'], **fixture['args'])
    assert issue(fixture) is None and not fixture['reads']
    fixture['model'].enabled = True
    assert issue(fixture, pc=opaque.READ_PC + 2) is None
    assert issue(fixture, address=opaque.KNOWN_ADDRESS) is None
    assert not fixture['reads']


@pytest.mark.parametrize('order', ['board-first', 'observer-first'])
def test_only_high5_becomes_known_after_both_callbacks_and_clobber(fixture, order):
    model = fixture['model']
    assert issue(fixture) == 0 and model.sequence_pending
    finish(fixture, order)
    state = model.snapshot()
    assert state['known_mask'] == 0xF800 and state['unknown_mask'] == 0x07FF
    assert state['known_high_field_value'] == 0 and state['physical_initial_word_and_dsp_producer'] == 'UNKNOWN'
    assert state['board_store_validated'] and state['global_store_observed']
    assert state['admitted_reads'] == state['completed_discards'] == 1
    assert state['discarded_register_and_flags_verified'] and not model.sequence_pending
    assert fixture['words'] == {opaque.KNOWN_ADDRESS: 0} and fixture['mask'] == [0xFFFF]
    assert issue(fixture, pc=opaque.READ_PC + 2) is None


def test_exact_repeat_revalidates_and_preserves_partial_metadata_without_learning_low_bits(fixture):
    model = fixture['model']
    for index in range(2):
        fixture['regs'][6] = 0x58000020
        fixture['regs'][1] += index
        assert issue(fixture) == 0
        with pytest.raises(Trap, match='prior clobber'):
            issue(fixture)
        finish(fixture)
    assert model.snapshot()['admitted_reads'] == model.snapshot()['completed_discards'] == 2
    assert model.snapshot()['known_mask'] == 0xF800 and model.snapshot()['unknown_mask'] == 0x07FF
    fixture['regs'][6] = 0x58000020
    fixture['low'][0xBB444] = 1
    with pytest.raises(Trap, match='high field'):
        issue(fixture)
    assert not model.sequence_pending and model.snapshot()['admitted_reads'] == 2


def test_board_rejects_an_unrelated_mmio_write_before_any_other_owner_can_see_it(fixture):
    model = fixture['model']
    assert issue(fixture) == 0
    with pytest.raises(Trap, match='single native masked same-word'):
        model.write_override(0x80000318, 2, 1, pc=0x18, sp=SP)
    assert not model.snapshot()['global_store_observed']
    assert model.snapshot()['known_mask'] == 0 and model.sequence_pending


@pytest.mark.parametrize('failure', ['width', 'bool_width', 'sp', 'device_sp', 'saved_lr', 'middle_lr', 'outer_lr',
    'helper', 'literal', 'source', 'caller', 'outer_caller', 'mode', 'field', 'state', 'sherif', 'request',
    'invalidated', 'mask', 'bool_mask', 'known_value', 'bool_known', 'missing_known', 'r0', 'r2', 'r4',
    'r5', 'r6', 'r7', 'r12', 'r13', 'r14', 'bool_reg'])
def test_read_requires_exact_code_frame_current_fields_and_known_clobber(fixture, failure):
    changes = {}
    if failure in ('width', 'bool_width'):
        changes['width'] = 4 if failure == 'width' else True
    elif failure in ('sp', 'device_sp'):
        changes['sp'] = SP + 1 if failure == 'sp' else opaque.ADDRESS
    elif failure in ('saved_lr', 'middle_lr', 'outer_lr', 'helper', 'literal', 'caller', 'outer_caller'):
        offset = dict(saved_lr=SP + 0x14, middle_lr=SP + 0x2C, outer_lr=SP + 0x44,
            helper=opaque.HELPER, literal=opaque.HELPER + opaque.HELPER_SIZE - 1,
            caller=opaque.CALLER, outer_caller=opaque.OUTER_CALLER)[failure] - 0x40000000
        fixture['sram'][offset] ^= 1
    elif failure == 'source':
        fixture['image'][opaque.HELPER_SOURCE - 0x08000000] ^= 1
    elif failure in ('mode', 'field', 'state'):
        fixture['low'][dict(mode=0xBB42A, field=0xBB444, state=0x459EC)[failure]] ^= 1
    elif failure == 'sherif':
        fixture['sherif']['active'] = False
    elif failure == 'request':
        fixture['calibration']['request']['command'] = 0
    elif failure == 'invalidated':
        fixture['calibration']['invalidated_command_buffer_range'][1] -= 2
    elif failure in ('mask', 'bool_mask'):
        fixture['mask'][0] = 3 if failure == 'mask' else True
    elif failure in ('known_value', 'bool_known', 'missing_known'):
        if failure == 'missing_known':
            fixture['words'].clear()
        else:
            fixture['words'][opaque.KNOWN_ADDRESS] = 1 if failure == 'known_value' else False
    elif failure == 'bool_reg':
        fixture['regs'][3] = False
    else:
        fixture['regs'][int(failure[1:])] ^= 1
    with pytest.raises(Trap):
        issue(fixture, **changes)
    assert not fixture['model'].sequence_pending
    assert fixture['model'].snapshot()['admitted_reads'] == 0


@pytest.mark.parametrize('failure', ['irq', 'r0', 'r1', 'r2', 'sp', 'context', 'slave_base', 'code',
                                    'flags', 'known_value', 'field', 'board_missing', 'observer_missing'])
def test_pending_tail_cannot_escape_unknown_scalar_or_miss_either_store_callback(fixture, failure):
    assert issue(fixture) == 0
    if failure == 'irq':
        with pytest.raises(Trap, match='diverged'):
            step(fixture, 0x18)
        return
    if failure in ('board_missing', 'observer_missing'):
        for pc in opaque.FOLLOWING_PCS[:7]:
            step(fixture, pc)
        model = fixture['model']
        if failure == 'board_missing':
            model.observe_guest_write(opaque.ADDRESS, 2, 0, pc=opaque.STORE_PC)
        else:
            assert model.write_override(opaque.ADDRESS, 2, 0, pc=opaque.STORE_PC, sp=SP)
        with pytest.raises(Trap, match='lacks Board'):
            step(fixture, 0x40002D10)
        return
    for pc in opaque.FOLLOWING_PCS[:-1]:
        step(fixture, pc)
        if pc == opaque.STORE_PC:
            stores(fixture)
    changes = {}
    if failure in ('r0', 'r1', 'r2', 'sp', 'flags'):
        changes[dict(flags='cpsr').get(failure, failure)] = 0xFFFFFFFF
    elif failure == 'context':
        fixture['regs'][3] ^= 1
    elif failure == 'slave_base':
        fixture['regs'][6] = 0
        with pytest.raises(Trap, match='slave-source'):
            fixture['model'].observe_instruction(opaque.CLOBBER_PC, r0=0, r1=0, r2=0, cpsr=0x40000033, sp=SP)
        return
    elif failure == 'code':
        fixture['sram'][opaque.CLOBBER_PC - 0x40000000] ^= 1
    elif failure == 'known_value':
        fixture['words'][opaque.KNOWN_ADDRESS] = 1
    elif failure == 'field':
        fixture['low'][0xBB444] = 1
    with pytest.raises(Trap):
        step(fixture, opaque.CLOBBER_PC, **changes)
    assert fixture['model'].sequence_pending and fixture['model'].snapshot()['completed_discards'] == 0


@pytest.mark.parametrize('callback', ['board', 'observer'])
@pytest.mark.parametrize('failure', ['address', 'width', 'bool_width', 'value', 'pc', 'duplicate'])
def test_only_one_exact_same_word_halfword_echo_is_a_permitted_store(fixture, callback, failure):
    model = fixture['model']
    assert issue(fixture) == 0
    for pc in opaque.FOLLOWING_PCS[:7]:
        step(fixture, pc)
    args = dict(address=opaque.ADDRESS, width=2, value=0, pc=opaque.STORE_PC)
    if failure != 'duplicate':
        args[dict(bool_width='width').get(failure, failure)] = dict(
            address=opaque.ADDRESS + 2, width=4, bool_width=True, value=1, pc=opaque.STORE_PC + 2)[failure]
    def invoke():
        if callback == 'board':
            return model.write_override(**args, sp=SP)
        other = dict(args)
        other['size'] = other.pop('width')
        return model.observe_guest_write(**other)
    if failure == 'duplicate':
        invoke()
    with pytest.raises(Trap):
        invoke()


def external_image():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external scatter directory is not configured')
    return load_unlocked(path)[0].data


def native_cpu(image):
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB
    import unicorn.arm_const as arm
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for address, size in ((0, 0x100000), (0x08000000, 0x400000), (0x40000000, 0xA000),
                          (0x50000000, 0x1000), (0x58000000, 0x1000)):
        cpu.mem_map(address, size)
    cpu.mem_write(0x08000000, image)
    for destination, source, size in ((opaque.HELPER, opaque.HELPER_SOURCE, opaque.HELPER_SIZE),
            (opaque.CALLER, opaque.CALLER_SOURCE, opaque.CALLER_SIZE),
            (opaque.OUTER_CALLER, opaque.OUTER_SOURCE, opaque.OUTER_SIZE)):
        cpu.mem_write(destination, image[source - 0x08000000:source - 0x08000000 + size])
    for offset, value in RETURNS:
        cpu.mem_write(SP + offset, struct.pack('<I', value))
    cpu.mem_write(0x459EC, b'\x0c\0')
    ids = [getattr(arm, 'UC_ARM_REG_R' + str(n)) for n in range(13)] + [arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC]
    for n in range(15):
        cpu.reg_write(ids[n], 0x1000 + n)
    for n, value in {0: 0, 2: 0xBB428, 4: 0, 5: 0xFFFF, 6: 0x58000020, 7: 0x500000A0,
                     12: 0x08198A2D, 13: SP, 14: 0x4000323B}.items():
        cpu.reg_write(ids[n], value)
    return cpu, ids, arm


def test_all2048_unknown_low11_values_are_echoed_only_to_same_word_then_discarded():
    from unicorn import UC_HOOK_MEM_WRITE
    image = external_image()
    cpu, ids, arm = native_cpu(image)
    writes, outputs = [], set()
    cpu.hook_add(UC_HOOK_MEM_WRITE, lambda c, access, address, width, value, user:
                 writes.append((address, width, value)))
    for high in (0, 0xF800):
        for low in range(2048):
            cpu.mem_write(opaque.ADDRESS, struct.pack('<H', high | low))
            for n, value in {0: 0, 1: 0xDEAD1234, 2: 0xBB428, 6: 0x58000020}.items():
                cpu.reg_write(ids[n], value)
            cpu.reg_write(arm.UC_ARM_REG_CPSR, 0xE0000033)
            writes.clear()
            cpu.emu_start(opaque.READ_PC | 1, opaque.CLOBBER_PC, count=12)
            assert writes == [(opaque.ADDRESS, 2, low)]
            outputs.add(tuple(cpu.reg_read(reg) for reg in ids) + (cpu.reg_read(arm.UC_ARM_REG_CPSR),))
    assert len(outputs) == 1
    output = outputs.pop()
    assert output[0:3] == (0, 0, 0) and output[6] == 0x58000040
    assert output[15] == opaque.CLOBBER_PC and output[-1] & 0xF0000000 == 0x40000000


@pytest.mark.parametrize('order', ['board-first', 'observer-first'])
def test_external_native_tail_passes_dual_store_and_known_slave_clobber(order):
    from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
    image = external_image()
    cpu, ids, arm = native_cpu(image)
    model = opaque.OpaqueDSPMaskedFieldEcho(image, enabled=True, memory_read=cpu.mem_read,
        registers=lambda n: cpu.reg_read(ids[n]), word_known_mask=lambda address: 0xFFFF,
        known_words=lambda: {opaque.KNOWN_ADDRESS: 0},
        sherif_snapshot=lambda: dict(enabled=True, active=True, firmware_sha256=opaque.UNLOCKED_SHA256),
        calibration_snapshot=lambda: dict(enabled=True, firmware_sha256=opaque.UNLOCKED_SHA256, requests=1,
            sequence_pending=False, request=dict(command=7, address=0x5000008A, width=2, pc=0x080EBC20, state=0),
            invalidated_command_buffer_range=[0x5000008A, 0x500000FE]))
    path, writes = [], []
    def code(cpu, pc, width, user):
        path.append(pc)
        if model.sequence_pending:
            model.observe_instruction(pc, r0=cpu.reg_read(ids[0]), r1=cpu.reg_read(ids[1]),
                r2=cpu.reg_read(ids[2]), cpsr=cpu.reg_read(arm.UC_ARM_REG_CPSR), sp=cpu.reg_read(ids[13]))
            if not model.sequence_pending:
                cpu.emu_stop()
    def read(cpu, access, address, width, value, user):
        if address == opaque.ADDRESS:
            representative = model.read_override(address, width, pc=cpu.reg_read(ids[15]), sp=cpu.reg_read(ids[13]))
            cpu.mem_write(address, struct.pack('<H', representative))
    def write(cpu, access, address, width, value, user):
        writes.append((address, width, value))
        def board():
            assert model.write_override(address, width, value, pc=cpu.reg_read(ids[15]), sp=cpu.reg_read(ids[13]))
        def observer():
            model.observe_guest_write(address, width, value, pc=cpu.reg_read(ids[15]))
        for callback in (board, observer) if order == 'board-first' else (observer, board):
            callback()
    cpu.hook_add(UC_HOOK_CODE, code)
    cpu.hook_add(UC_HOOK_MEM_READ, read)
    cpu.hook_add(UC_HOOK_MEM_WRITE, write)
    cpu.emu_start(opaque.READ_PC | 1, opaque.CLOBBER_PC + 2, count=20)
    assert path == [opaque.READ_PC, *opaque.FOLLOWING_PCS] and writes == [(opaque.ADDRESS, 2, 0)]
    assert model.snapshot()['completed_discards'] == 1 and model.snapshot()['known_mask'] == 0xF800
