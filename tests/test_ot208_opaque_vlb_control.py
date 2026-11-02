"""The masked VLB echo cannot promote physical unknown bit3 to known data."""
import hashlib
import os
import struct

import pytest

from ot208 import opaque_vlb_control as opaque
from ot208.afe_config import AFEConfiguration
from phoneemu.errors import Trap


def coefficients():
    return dict(enabled=True, firmware_sha256=opaque.UNLOCKED_SHA256, reads=45, discarded_reads=45,
                expected_reads=45, sequence_pending=False, discarded_register_and_flags_verified=True)


@pytest.fixture
def fixture(monkeypatch):
    image = bytearray(b'\xA5' * 0x400000)
    monkeypatch.setattr(opaque, 'UNLOCKED_SHA256', hashlib.sha256(image).hexdigest())
    sram = bytearray(0xA000)
    struct.pack_into('<I', sram, 0x1024, opaque.SAVED_RETURN)
    state = coefficients()
    registers = {0: 0x80400000, 3: opaque.ADDRESS}
    afe = AFEConfiguration({}, retain_iir_request=True)
    afe.write_override(opaque.ADDRESS, 2, 8)
    memory_reads, updates = [], []
    def read(address, size):
        memory_reads.append((address, size))
        for start, data in ((0x08000000, image), (0x40000000, sram)):
            if start <= address < address + size <= start + len(data):
                return bytes(data[address - start:address - start + size])
        raise AssertionError('opaque guard attempted a device or unknown memory read')
    def record(**arguments):
        updates.append(arguments)
        return afe.record_vlb_masked_clear(**arguments)
    arguments = dict(memory_read=read, afe_snapshot=afe.snapshot, coefficient_snapshot=lambda: state,
                     record_partial=record, word_known_mask=afe.word_known_mask,
                     registers=lambda index: registers[index], enabled=True)
    model = opaque.OpaqueAFEVLBControl(image, **arguments)
    return dict(model=model, afe=afe, image=image, sram=sram, state=state, registers=registers,
                reads=memory_reads, updates=updates, arguments=arguments)


def read(fixture, **changes):
    arguments = dict(address=opaque.ADDRESS, width=2, pc=opaque.READ_PC, sp=0x40001000, r2=0)
    arguments.update(changes)
    return fixture['model'].read_override(**arguments)


def step(fixture, pc, **changes):
    arguments = dict(r0=0, r1=0, r2=0, cpsr=0, sp=0x40001000)
    if pc == 0x080D8D56:
        arguments.update(r0=0x7FFF, r1=0x80400040, cpsr=0x80000000)
    arguments.update(changes)
    fixture['model'].observe_instruction(pc, **arguments)


def store(fixture, *, global_first=False):
    board = lambda: fixture['model'].write_override(opaque.ADDRESS, 2, 0, pc=opaque.STORE_PC, sp=0x40001000)
    observed = lambda: fixture['model'].observe_guest_write(opaque.ADDRESS, 2, 0, pc=opaque.STORE_PC)
    if global_first:
        observed()
        assert fixture['updates'] == []
        assert board()
    else:
        assert board()
        observed()


@pytest.mark.parametrize('global_first', [False, True])
def test_both_callback_orders_mutate_only_in_board_and_leave_bit3_unknown(fixture, global_first):
    model, afe = fixture['model'], fixture['afe']
    assert read(fixture) == 0
    for pc in opaque.FOLLOWING_PCS:
        step(fixture, pc)
        if pc == opaque.STORE_PC:
            store(fixture, global_first=global_first)
    assert fixture['updates'] == [dict(value=0, pc=opaque.STORE_PC)]
    state = model.snapshot()
    assert state['discarded_register_and_flags_verified'] and not state['sequence_pending']
    assert state['board_store_mutated'] and state['global_store_observed']
    assert state['known_mask'] == 0xFFF7 and state['unknown_mask'] == 8
    assert afe.snapshot()['iir_request']['native_zero_overwrites'] == 0
    with pytest.raises(Trap, match='UNKNOWN'):
        afe.read_override(opaque.ADDRESS, 2)
    assert read(fixture) is None
    assert not model.write_override(opaque.ADDRESS, 2, 0, pc=opaque.STORE_PC, sp=0x40001000)
    assert all(0x08000000 <= address < 0x08400000 or 0x40000000 <= address < 0x4000A000
               for address, _ in fixture['reads'])


def test_earlier_fully_known_passive_read_delegates_without_arming(fixture):
    fixture['afe'].write_override(opaque.ADDRESS, 2, 0)
    assert read(fixture, pc=0x0818552A) is None
    assert not fixture['model'].sequence_pending and not fixture['model'].snapshot()['issued']


@pytest.mark.parametrize('changes', [dict(width=1), dict(width=4), dict(width=True), dict(pc=0x080D8D4A),
    dict(r2=1), dict(r2=True), dict(sp=0x40001002), dict(sp=0x50000000), dict(sp=None)])
def test_bad_read_context_cannot_arm(fixture, changes):
    with pytest.raises(Trap):
        read(fixture, **changes)
    assert not fixture['model'].snapshot()['issued']


@pytest.mark.parametrize('failure', ['image_code', 'caller_code', 'saved_return', 'request_count',
    'coefficient_count', 'coefficient_pending', 'r0', 'r3', 'operation'])
def test_unchanged_native_caller_and_prior_known_state_are_required(fixture, failure):
    if failure in ('image_code', 'caller_code'):
        fixture['image'][opaque.HELPER[0] - 0x08000000 if failure == 'image_code'
                         else opaque.CALLER[0] - 0x08000000] ^= 1
    elif failure == 'saved_return':
        fixture['sram'][0x1024] ^= 2
    elif failure == 'request_count':
        fixture['afe'].iir_request_count = 2
    elif failure == 'coefficient_count':
        fixture['state']['discarded_reads'] = 44
    elif failure == 'coefficient_pending':
        fixture['state']['sequence_pending'] = True
    elif failure in ('r0', 'r3'):
        fixture['registers'][int(failure[1])] = 0
    else:
        fixture['afe'].backing[0x80400000] = 1
    with pytest.raises(Trap):
        read(fixture)
    assert not fixture['model'].sequence_pending


@pytest.mark.parametrize('failure', ['pc', 'frame', 'instruction', 'missing_board', 'missing_global', 'extra_write'])
def test_pending_sequence_rejects_divergence_and_missing_or_extra_store(fixture, failure):
    read(fixture)
    if failure in ('pc', 'frame', 'instruction', 'extra_write'):
        if failure == 'instruction':
            fixture['image'][0xD8D4A] ^= 1
        with pytest.raises(Trap):
            if failure == 'extra_write':
                fixture['model'].observe_guest_write(0x40001000, 4, 0, pc=0x080D8D4A)
            else:
                step(fixture, opaque.FOLLOWING_PCS[1] if failure == 'pc' else opaque.FOLLOWING_PCS[0],
                     **({'sp': 0x40002000} if failure == 'frame' else {}))
    else:
        for pc in opaque.FOLLOWING_PCS[:3]:
            step(fixture, pc)
        if failure == 'missing_board':
            fixture['model'].observe_guest_write(opaque.ADDRESS, 2, 0, pc=opaque.STORE_PC)
            assert fixture['updates'] == []
        else:
            assert fixture['model'].write_override(opaque.ADDRESS, 2, 0, pc=opaque.STORE_PC, sp=0x40001000)
        with pytest.raises(Trap):
            step(fixture, 0x080D8D50)
    assert fixture['model'].sequence_pending


@pytest.mark.parametrize('observer', ['board', 'global'])
def test_duplicate_callback_is_diagnostic_without_double_mutation(fixture, observer):
    read(fixture)
    for pc in opaque.FOLLOWING_PCS[:3]:
        step(fixture, pc)
    store(fixture)
    with pytest.raises(Trap):
        if observer == 'board':
            fixture['model'].write_override(opaque.ADDRESS, 2, 0, pc=opaque.STORE_PC, sp=0x40001000)
        else:
            fixture['model'].observe_guest_write(opaque.ADDRESS, 2, 0, pc=opaque.STORE_PC)
    assert len(fixture['updates']) == 1


@pytest.mark.parametrize('changes', [dict(r0=8), dict(r1=0x80400000), dict(r2=1), dict(cpsr=0)])
def test_release_requires_known_register_and_flag_clobbers(fixture, changes):
    read(fixture)
    for pc in opaque.FOLLOWING_PCS[:-1]:
        step(fixture, pc)
        if pc == opaque.STORE_PC:
            store(fixture)
    with pytest.raises(Trap):
        step(fixture, opaque.FOLLOWING_PCS[-1], **changes)
    assert fixture['model'].sequence_pending


def test_strict_default_and_other_registers_are_unowned(fixture):
    model = opaque.OpaqueAFEVLBControl(fixture['image'], **dict(fixture['arguments'], enabled=False))
    assert model.read_override(opaque.ADDRESS, 2, pc=opaque.READ_PC, sp=0x40001000, r2=0) is None
    assert fixture['model'].read_override(0x80400014, 2, pc=opaque.READ_PC, sp=0x40001000) is None


def test_image_identity_and_required_callbacks_are_checked(fixture):
    with pytest.raises(ValueError, match='identity'):
        opaque.OpaqueAFEVLBControl(fixture['image'][:-1], **fixture['arguments'])
    with pytest.raises(ValueError, match='callbacks'):
        opaque.OpaqueAFEVLBControl(fixture['image'], **dict(fixture['arguments'], record_partial=None))


def test_external_raw_masked_echo_discards_value_and_flags_for_all_low_nibbles():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external scatter directory is not configured')
    from ot208.variant import load_unlocked
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE, UC_HOOK_MEM_WRITE
    from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,
                                  UC_ARM_REG_CPSR, UC_ARM_REG_SP)
    image, _ = load_unlocked(path)
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    cpu.mem_map(0x08000000, 0x400000)
    cpu.mem_write(0x08000000, image.data)
    cpu.mem_map(0x80400000, 0x1000)
    pcs, writes = [], []
    cpu.hook_add(UC_HOOK_CODE, lambda cpu, address, size, user: pcs.append(address))
    cpu.hook_add(UC_HOOK_MEM_WRITE, lambda cpu, access, address, size, value, user: writes.append((address, size, value)))
    reference = None
    for initial_flags in range(16):
        for word in range(16):
            pcs.clear(); writes.clear()
            cpu.mem_write(opaque.ADDRESS, struct.pack('<H', word))
            for register, value in ((UC_ARM_REG_R0, 0x80400000), (UC_ARM_REG_R1, 0x1120),
                    (UC_ARM_REG_R2, 0), (UC_ARM_REG_R3, opaque.ADDRESS), (UC_ARM_REG_SP, 0x40007974),
                    (UC_ARM_REG_CPSR, (initial_flags << 28) | 0x3F)):
                cpu.reg_write(register, value)
            cpu.emu_start(opaque.READ_PC | 1, 0x080D8D56, count=20)
            final = tuple(cpu.reg_read(register) for register in (UC_ARM_REG_R0, UC_ARM_REG_R1,
                UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_CPSR))
            assert pcs == [opaque.READ_PC, *opaque.FOLLOWING_PCS[:-1]]
            assert writes == [(opaque.ADDRESS, 2, word & 8)]
            assert final[:4] == (0x7FFF, 0x80400040, 0, opaque.ADDRESS)
            assert final[4] & 0xF0000000 == 0x80000000
            if reference is None:
                reference = final
            assert final == reference


def test_external_native_tail_runs_through_the_guard_and_leaves_generic_read_strict():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external scatter directory is not configured')
    from ot208.variant import load_unlocked
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
    from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,
                                  UC_ARM_REG_CPSR, UC_ARM_REG_SP, UC_ARM_REG_PC)
    image, _ = load_unlocked(path)
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for address, size in ((0x08000000, 0x400000), (0x40000000, 0xA000), (0x80400000, 0x1000)):
        cpu.mem_map(address, size)
    cpu.mem_write(0x08000000, image.data)
    cpu.mem_write(0x40007998, struct.pack('<I', opaque.SAVED_RETURN))
    for register, value in ((UC_ARM_REG_R0, 0x80400000), (UC_ARM_REG_R1, 0x1120),
            (UC_ARM_REG_R2, 0), (UC_ARM_REG_R3, opaque.ADDRESS), (UC_ARM_REG_SP, 0x40007974)):
        cpu.reg_write(register, value)
    afe = AFEConfiguration({}, retain_iir_request=True)
    afe.write_override(opaque.ADDRESS, 2, 8)
    register_ids = {0: UC_ARM_REG_R0, 3: UC_ARM_REG_R3}
    model = opaque.OpaqueAFEVLBControl(image.data, memory_read=cpu.mem_read,
        afe_snapshot=afe.snapshot, coefficient_snapshot=coefficients,
        record_partial=afe.record_vlb_masked_clear, word_known_mask=afe.word_known_mask,
        registers=lambda index: cpu.reg_read(register_ids[index]), enabled=True)
    reads, writes = [], []
    def instruction(cpu, address, size, user):
        if model.sequence_pending:
            model.observe_instruction(address, r0=cpu.reg_read(UC_ARM_REG_R0), r1=cpu.reg_read(UC_ARM_REG_R1),
                r2=cpu.reg_read(UC_ARM_REG_R2), cpsr=cpu.reg_read(UC_ARM_REG_CPSR), sp=cpu.reg_read(UC_ARM_REG_SP))
        if address == 0x080D8D56:
            cpu.emu_stop()
    def read(cpu, access, address, size, value, user):
        if address == opaque.ADDRESS:
            representative = model.read_override(address, size, pc=cpu.reg_read(UC_ARM_REG_PC),
                sp=cpu.reg_read(UC_ARM_REG_SP), r2=cpu.reg_read(UC_ARM_REG_R2))
            cpu.mem_write(address, struct.pack('<H', representative))
            reads.append((address, size))
    def written(cpu, access, address, size, value, user):
        assert address == opaque.ADDRESS
        model.observe_guest_write(address, size, value, pc=cpu.reg_read(UC_ARM_REG_PC))
        assert model.write_override(address, size, value, pc=cpu.reg_read(UC_ARM_REG_PC), sp=cpu.reg_read(UC_ARM_REG_SP))
        writes.append((address, size, value))
    cpu.hook_add(UC_HOOK_CODE, instruction)
    cpu.hook_add(UC_HOOK_MEM_READ, read)
    cpu.hook_add(UC_HOOK_MEM_WRITE, written)
    cpu.emu_start(opaque.READ_PC | 1, 0x080D8D58, count=20)
    assert reads == [(opaque.ADDRESS, 2)] and writes == [(opaque.ADDRESS, 2, 0)]
    assert model.snapshot()['discarded_register_and_flags_verified']
    assert afe.snapshot()['iir_request']['opaque_masked_clears'] == 1
    assert afe.word_known_mask(opaque.ADDRESS) == 0xFFF7
    with pytest.raises(Trap, match='UNKNOWN'):
        afe.read_override(opaque.ADDRESS, 2)
