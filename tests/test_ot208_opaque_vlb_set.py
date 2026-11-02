"""The native OR8 kills unknown bit3 without proving its hardware readback."""
import hashlib
import os
import struct

import pytest

from ot208 import opaque_vlb_set as opaque
from phoneemu.errors import Trap


@pytest.fixture
def fixture(monkeypatch):
    image = bytearray(b'\xA5' * 0x400000)
    monkeypatch.setattr(opaque, 'UNLOCKED_SHA256', hashlib.sha256(image).hexdigest())
    ram, sram = bytearray(0x100000), bytearray(0xA000)
    sp, tcb = 0x27FF4, 0x280AC
    for offset, value in opaque.SAVED_RETURNS:
        struct.pack_into('<I', ram, sp + offset, value)
    struct.pack_into('<I', ram, sp + 0x10, 0x8330)
    struct.pack_into('<I', ram, 0x8330, 0x62374)
    struct.pack_into('<I', sram, 0x6594, tcb)
    for offset, value in ((0xC, 0x5441534B), (0x24, 0x274B0), (0x30, 0xBF8), (0x5C, 0x081ED355)):
        struct.pack_into('<I', ram, tcb + offset, value)
    ram[tcb + 0x10:tcb + 0x14] = b'MED\0'
    ram[0x45BA8] = 1
    for index, source in enumerate(opaque.SOURCES):
        ram[source:source + 90] = bytes((17 * index + byte) & 255 for byte in range(90))
    regs = [0x8043, 3, opaque.ADDRESS, 0, 0, 45, 0x58000220, 0x8330,
            0, 0, 0x274B0, 0x280A4, 0, sp, 0x0819CD1F, opaque.READ_PC]
    afe = dict(registers={'80400000': 0, '80400018': 0, '80400020': 0},
        iir_request=dict(enabled=True, requests=1, native_zero_overwrites=0,
            known_mask=opaque.KNOWN_MASK, unknown_mask=8, current_bus_word=0,
            opaque_masked_clears=1, opaque_masked_sets=0))
    copy = dict(enabled=True, firmware_sha256=opaque.UNLOCKED_SHA256, writes=90,
        expected_writes=90, complete=True, completed_copies=1, total_writes=90,
        frame_sp=sp, words_per_stage=45, sources=list(opaque.SOURCES),
        destinations=list(opaque.DESTINATIONS), captured_sha256_le16=[
            hashlib.sha256(ram[source:source + 90]).hexdigest() for source in opaque.SOURCES])
    reads, updates = [], []
    def memory(address, size):
        reads.append((address, size))
        for base, data in ((0, ram), (0x40000000, sram), (0x08000000, image)):
            if base <= address < address + size <= base + len(data):
                return bytes(data[address - base:address - base + size])
        raise AssertionError('guard attempted an unknown/device memory read')
    def record(**kwargs):
        updates.append(kwargs)
        assert kwargs == dict(value=8, pc=opaque.STORE_PC)
        assert len(updates) == 1
        afe['registers']['80400018'] = 8
        afe['iir_request'].update(requests=2, current_bus_word=8, opaque_masked_sets=1)
    arguments = dict(memory_read=memory, afe_snapshot=lambda: afe, runtime_copy_snapshot=lambda: copy,
        record_partial=record, word_known_mask=lambda address: afe['iir_request']['known_mask'],
        registers=lambda index: regs[index], enabled=True)
    model = opaque.OpaqueAFEVLBSet(image, **arguments)
    return dict(model=model, image=image, ram=ram, sram=sram, sp=sp, tcb=tcb, regs=regs,
                afe=afe, copy=copy, reads=reads, updates=updates, arguments=arguments)


def read(f, **changes):
    kwargs = dict(address=opaque.ADDRESS, width=2, pc=opaque.READ_PC, sp=f['sp'], r2=opaque.ADDRESS)
    kwargs.update(changes)
    return f['model'].read_override(**kwargs)


def step(f, pc, **changes):
    kwargs = dict(r0=0 if pc < opaque.STORE_PC else 8,
        r1=3 if pc == opaque.FOLLOWING_PCS[0] else 8,
        r2=opaque.ADDRESS, cpsr=0x20000033, sp=f['sp'])
    kwargs.update(changes)
    f['model'].observe_instruction(pc, **kwargs)


def store(f, global_first=False):
    board = lambda: f['model'].write_override(opaque.ADDRESS, 2, 8, pc=opaque.STORE_PC, sp=f['sp'])
    global_write = lambda: f['model'].observe_guest_write(opaque.ADDRESS, 2, 8, pc=opaque.STORE_PC)
    if global_first:
        global_write()
        assert not f['updates']
        assert board()
    else:
        assert board()
        global_write()


@pytest.mark.parametrize('global_first', [False, True])
def test_actual_or8_becomes_known_before_store_without_learning_physical_bit(fixture, global_first):
    f = fixture
    before = (bytes(f['ram']), bytes(f['sram']), tuple(f['regs']))
    assert read(f) == 0
    for pc in opaque.FOLLOWING_PCS:
        step(f, pc)
        if pc == opaque.STORE_PC:
            store(f, global_first)
    assert before == (bytes(f['ram']), bytes(f['sram']), tuple(f['regs']))
    assert len(f['updates']) == 1
    assert f['afe']['iir_request']['known_mask'] == 0xFFF7
    assert f['afe']['iir_request']['unknown_mask'] == 8
    assert f['model'].snapshot()['completed']
    assert f['model'].snapshot()['board_store_mutated']
    assert f['model'].snapshot()['global_store_observed']
    assert read(f) is None  # Single-use guard never silently supplies another value.


def test_disabled_and_earlier_known_passive_reads_delegate(fixture):
    f = fixture
    disabled = opaque.OpaqueAFEVLBSet(f['image'], **dict(f['arguments'], enabled=False))
    assert disabled.read_override(opaque.ADDRESS, 2, pc=opaque.READ_PC, sp=f['sp']) is None
    assert f['model'].read_override(0x80400014, 2, pc=opaque.READ_PC, sp=f['sp']) is None
    f['afe']['iir_request']['known_mask'] = 0xFFFF
    assert read(f) is None
    assert not f['updates'] and not f['reads']


@pytest.mark.parametrize('changes', [dict(width=1), dict(width=4), dict(width=True),
    dict(pc=0x08185528), dict(r2=0x80400000), dict(sp=0x27FF5), dict(sp=0x40007974)])
def test_exact_access_and_caller_frame_required(fixture, changes):
    with pytest.raises(Trap):
        read(fixture, **changes)
    assert not fixture['updates']


@pytest.mark.parametrize('field,value', [('known_mask', 0), ('known_mask', 0xFFF3),
    ('unknown_mask', 0), ('current_bus_word', 8), ('requests', 2),
    ('native_zero_overwrites', 1), ('opaque_masked_clears', 0)])
def test_no_unknown_lane_or_provenance_expansion(fixture, field, value):
    fixture['afe']['iir_request'][field] = value
    with pytest.raises(Trap):
        read(fixture)


@pytest.mark.parametrize('field,value', [('complete', False), ('writes', 89), ('completed_copies', 0),
    ('completed_copies', 2), ('total_writes', 180), ('frame_sp', 0x28000), ('sources', [0, 0]),
    ('captured_sha256_le16', ['wrong', 'wrong'])])
def test_completed_real_pair_required(fixture, field, value):
    fixture['copy'][field] = value
    with pytest.raises(Trap):
        read(fixture)


@pytest.mark.parametrize('address', [0x8330, 0x45BA8, 0x6248E, 0x626AA,
    0x27FF4 + 12, 0x27FF4 + 0x14, 0x27FF4 + 0x24, 0x27FF4 + 0x4C,
    0x280AC + 0xC, 0x280AC + 0x10, 0x280AC + 0x24, 0x280AC + 0x5C])
def test_live_sources_caller_and_med_identity_are_readonly_guards(fixture, address):
    fixture['ram'][address] ^= 1
    with pytest.raises(Trap):
        read(fixture)


@pytest.mark.parametrize('address,size', opaque.CODE_WINDOWS)
def test_all_native_code_and_literal_windows_unchanged(fixture, address, size):
    fixture['image'][address - 0x08000000 + size - 1] ^= 1
    with pytest.raises(Trap):
        read(fixture)


@pytest.mark.parametrize('kwargs', [dict(r0=0), dict(r1=0), dict(cpsr=0), dict(cpsr=0x30000033),
    dict(r2=0x80400000), dict(sp=0x28000)])
def test_known_request_and_flags_must_converge_before_any_store(fixture, kwargs):
    read(fixture)
    step(fixture, opaque.FOLLOWING_PCS[0])
    step(fixture, opaque.FOLLOWING_PCS[1])
    with pytest.raises(Trap):
        step(fixture, opaque.STORE_PC, **kwargs)
    assert not fixture['updates']


def test_unrelated_register_and_instruction_divergence_stay_diagnostic(fixture):
    read(fixture)
    fixture['regs'][3] = 1
    with pytest.raises(Trap):
        step(fixture, opaque.FOLLOWING_PCS[0])
    fixture['regs'][3] = 0
    with pytest.raises(Trap):
        step(fixture, opaque.FOLLOWING_PCS[1])


def test_board_preflight_rejects_unrelated_write_before_any_other_owner_mutation(fixture):
    read(fixture)
    for pc in opaque.FOLLOWING_PCS[:3]:
        step(fixture, pc)
    with pytest.raises(Trap, match='unrelated write'):
        fixture['model'].write_override(0x80400020, 2, 1, pc=opaque.STORE_PC, sp=fixture['sp'])
    assert not fixture['updates']
    assert fixture['afe']['registers']['80400020'] == 0
    assert fixture['afe']['iir_request']['requests'] == 1


@pytest.mark.parametrize('observer', ['board', 'global'])
def test_duplicate_store_callback_rejected_without_second_mutation(fixture, observer):
    read(fixture)
    for pc in opaque.FOLLOWING_PCS[:3]:
        step(fixture, pc)
    store(fixture)
    with pytest.raises(Trap):
        if observer == 'board':
            fixture['model'].write_override(opaque.ADDRESS, 2, 8, pc=opaque.STORE_PC, sp=fixture['sp'])
        else:
            fixture['model'].observe_guest_write(opaque.ADDRESS, 2, 8, pc=opaque.STORE_PC)
    assert len(fixture['updates']) == 1


@pytest.mark.parametrize('missing', ['board', 'global'])
def test_release_requires_both_store_callbacks(fixture, missing):
    read(fixture)
    for pc in opaque.FOLLOWING_PCS[:3]:
        step(fixture, pc)
    if missing == 'board':
        fixture['model'].observe_guest_write(opaque.ADDRESS, 2, 8, pc=opaque.STORE_PC)
    else:
        fixture['model'].write_override(opaque.ADDRESS, 2, 8, pc=opaque.STORE_PC, sp=fixture['sp'])
    with pytest.raises(Trap):
        step(fixture, opaque.FOLLOWING_PCS[-1])


def test_physical_bit_must_remain_unknown_after_board_update(fixture):
    read(fixture)
    for pc in opaque.FOLLOWING_PCS[:3]:
        step(fixture, pc)
    def bad_record(**kwargs):
        fixture['arguments']['record_partial'](**kwargs)
        fixture['afe']['iir_request']['known_mask'] = 0xFFFF
    fixture['model']._record = bad_record
    with pytest.raises(Trap):
        fixture['model'].write_override(opaque.ADDRESS, 2, 8, pc=opaque.STORE_PC, sp=fixture['sp'])


def test_image_and_callbacks_are_required(fixture):
    with pytest.raises(ValueError, match='identity'):
        opaque.OpaqueAFEVLBSet(fixture['image'][:-1], **fixture['arguments'])
    with pytest.raises(ValueError, match='callbacks'):
        opaque.OpaqueAFEVLBSet(fixture['image'], **dict(fixture['arguments'], record_partial=None))


def test_external_native_or8_converges_for_both_legal_values_and_all_initial_flags():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external scatter directory is not configured')
    from ot208.variant import load_unlocked
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE, UC_HOOK_MEM_WRITE
    from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_CPSR
    image, _ = load_unlocked(path)
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    cpu.mem_map(0x08000000, 0x400000)
    cpu.mem_write(0x08000000, image.data)
    cpu.mem_map(0x80400000, 0x1000)
    pcs, writes = [], []
    cpu.hook_add(UC_HOOK_CODE, lambda uc, address, size, user: pcs.append(address))
    cpu.hook_add(UC_HOOK_MEM_WRITE, lambda uc, access, address, size, value, user:
                 writes.append((address, size, value)))
    for flags in range(16):
        results = []
        for value in (0, 8):
            pcs.clear(); writes.clear()
            cpu.mem_write(opaque.ADDRESS, struct.pack('<H', value))
            for reg, word in ((UC_ARM_REG_R0, 0x8043), (UC_ARM_REG_R1, 3),
                    (UC_ARM_REG_R2, opaque.ADDRESS), (UC_ARM_REG_CPSR, flags << 28 | 0x33)):
                cpu.reg_write(reg, word)
            cpu.emu_start(opaque.READ_PC | 1, opaque.STORE_PC, count=3)
            assert pcs == [opaque.READ_PC, *opaque.FOLLOWING_PCS[:2]]
            assert not writes
            result = tuple(cpu.reg_read(reg) for reg in (UC_ARM_REG_R0, UC_ARM_REG_R1,
                                                         UC_ARM_REG_R2, UC_ARM_REG_CPSR))
            assert result[:3] == (8, 8, opaque.ADDRESS)
            assert result[3] & 0xF0000000 == (flags & 3) << 28
            results.append(result)
        assert results[0] == results[1]


@pytest.mark.parametrize('global_first', [False, True])
def test_external_native_request_uses_real_afe_owner_once_and_keeps_generic_read_strict(fixture, monkeypatch, global_first):
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external scatter directory is not configured')
    from ot208.variant import load_unlocked
    from ot208.afe_config import AFEConfiguration
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
    from unicorn import arm_const as arm
    image, _ = load_unlocked(path)
    monkeypatch.setattr(opaque, 'UNLOCKED_SHA256', image.sha256)
    fixture['copy']['firmware_sha256'] = image.sha256
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for base, data in ((0, fixture['ram']), (0x40000000, fixture['sram']), (0x08000000, image.data)):
        cpu.mem_map(base, len(data))
        cpu.mem_write(base, bytes(data))
    cpu.mem_map(0x80400000, 0x1000)
    ids = [getattr(arm, f'UC_ARM_REG_R{index}') for index in range(13)]
    ids += [arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC]
    for register, value in zip(ids, fixture['regs']):
        cpu.reg_write(register, value)
    cpu.reg_write(arm.UC_ARM_REG_CPSR, 0x20000033)
    afe = AFEConfiguration({}, retain_iir_request=True)
    afe.write_override(opaque.ADDRESS, 2, 8)
    afe.record_vlb_masked_clear()
    model = opaque.OpaqueAFEVLBSet(image.data, memory_read=cpu.mem_read, afe_snapshot=afe.snapshot,
        runtime_copy_snapshot=lambda: fixture['copy'], record_partial=afe.record_vlb_masked_set,
        word_known_mask=afe.word_known_mask, registers=lambda index: cpu.reg_read(ids[index]), enabled=True)
    reads, writes = [], []
    def instruction(uc, address, size, user):
        if model.sequence_pending:
            model.observe_instruction(address, r0=cpu.reg_read(ids[0]), r1=cpu.reg_read(ids[1]),
                r2=cpu.reg_read(ids[2]), cpsr=cpu.reg_read(arm.UC_ARM_REG_CPSR), sp=cpu.reg_read(ids[13]))
        if address == opaque.FOLLOWING_PCS[-1]:
            cpu.emu_stop()
    def read_word(uc, access, address, size, value, user):
        assert address == opaque.ADDRESS
        representative = model.read_override(address, size, pc=cpu.reg_read(ids[15]),
            sp=cpu.reg_read(ids[13]), r2=cpu.reg_read(ids[2]))
        cpu.mem_write(address, struct.pack('<H', representative))
        reads.append((address, size))
    def write_word(uc, access, address, size, value, user):
        def board():
            assert model.write_override(address, size, value, pc=cpu.reg_read(ids[15]), sp=cpu.reg_read(ids[13]))
        def observed():
            model.observe_guest_write(address, size, value, pc=cpu.reg_read(ids[15]))
        if global_first:
            observed(); board()
        else:
            board(); observed()
        writes.append((address, size, value))
    cpu.hook_add(UC_HOOK_CODE, instruction)
    cpu.hook_add(UC_HOOK_MEM_READ, read_word)
    cpu.hook_add(UC_HOOK_MEM_WRITE, write_word)
    cpu.emu_start(opaque.READ_PC | 1, 0, count=12)
    assert model.snapshot()['completed']
    assert reads == [(opaque.ADDRESS, 2)]
    assert writes == [(opaque.ADDRESS, 2, 8)]
    assert afe.snapshot()['iir_request']['requests'] == 2
    assert afe.snapshot()['iir_request']['opaque_masked_sets'] == 1
    assert afe.snapshot()['iir_request']['unknown_mask'] == 8
    with pytest.raises(Trap, match='UNKNOWN'):
        afe.read_override(opaque.ADDRESS, 2)
