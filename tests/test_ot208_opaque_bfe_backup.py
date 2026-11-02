"""Opaque CALRCOUT lanes remain guarded after the initial native RAM save."""
import hashlib
import os
import struct

import pytest

from ot208 import opaque_bfe_backup as opaque
from ot208.variant import load_unlocked
from phoneemu.errors import Trap


@pytest.fixture
def fixture(monkeypatch):
    image = bytearray(b'\xA5' * 0x400000)
    monkeypatch.setattr(opaque, 'UNLOCKED_SHA256', hashlib.sha256(image).hexdigest())
    low, sram = bytearray(0x100000), bytearray(0xA000)
    struct.pack_into('<I', sram, 0x1044, opaque.SAVED_RETURN)
    struct.pack_into('<I', sram, 0x106C, opaque.OUTER_RETURN)
    sram[0x1868:0x191C] = image[0x27DDF8:0x27DEAC]
    low[0xE0000:0xE0002] = b'\x9c\0'
    struct.pack_into('<I', low, 0x45A00, 0x12345678)
    registers = {0: 0x80500400, 4: 0x459EC}
    control, misc = [0x1249], [0xABCD]
    def read(address, size):
        for start, data in ((0, low), (0x08000000, image), (0x40000000, sram)):
            if start <= address < address + size <= start + len(data):
                return bytes(data[address - start:address - start + size])
        raise AssertionError('backup guard attempted an unknown/device memory read')
    args = dict(memory_read=read, registers=lambda n: registers[n],
                known_calrc_control=lambda: control[0], known_misc_value=lambda: misc[0])
    model = opaque.OpaqueBFEBackup(image, enabled=True, **args)
    return dict(model=model, image=image, low=low, sram=sram, registers=registers,
                control=control, misc=misc, arguments=args)


def issue(model, **changes):
    args = dict(address=opaque.ADDRESS, width=2, pc=opaque.READ_PC, sp=0x40001000, r2=0)
    args.update(changes)
    return model.read_override(**args)


def step(model, pc, **changes):
    args = dict(r0=0x12345678, r1=0x12, r2=0, cpsr=0x00000033, sp=0x40001000)
    args.update(changes)
    model.observe_instruction(pc, **args)


def save(model, pc, *, control=0x1249, misc=0xABCD, persistent_first=False):
    address, value = (opaque.SHADOW, control) if pc == opaque.STORE_PC else (opaque.SHADOW + 2, misc)
    args = dict(address=address, size=2, value=value, pc=pc)
    callbacks = (model.observe_persistent_write, model.observe_guest_write)
    if not persistent_first:
        callbacks = callbacks[::-1]
    for callback in callbacks:
        callback(**args)


def complete(fixture, *, persistent_first=False):
    model = fixture['model']
    assert issue(model) == fixture['control'][0]
    for pc in opaque.FOLLOWING_PCS:
        step(model, pc)
        if pc in (opaque.STORE_PC, opaque.MISC_STORE_PC):
            save(model, pc, control=fixture['control'][0], misc=fixture['misc'][0],
                 persistent_first=persistent_first)
    return model


def test_disabled_default_never_resolves_a_calibration_read_or_installs_uncertainty(fixture):
    def unexpected():
        raise AssertionError('disabled guard accessed BFE configuration')
    model = opaque.OpaqueBFEBackup(fixture['image'], **(fixture['arguments'] | dict(known_calrc_control=unexpected)))
    assert issue(model) is None and not model.sequence_pending
    assert model.unknown_byte_mask == 0 and model.snapshot()['unknown_bit_mask'] == 0
    model.check_guest_read(opaque.SHADOW, 2)
    assert not model.write_override(opaque.SHADOW, 2, 0, pc=opaque.STORE_PC)


@pytest.mark.parametrize('persistent_first', [False, True])
def test_both_hook_orders_preserve_exact_unknown_lanes_after_known_register_clobber(fixture, persistent_first):
    model = complete(fixture, persistent_first=persistent_first)
    state = model.snapshot()
    assert not model.sequence_pending and state['discarded_register_and_flags_verified']
    assert state['initial_stores_observed'] == 2
    assert model.unknown_range == (0x45A08, 0x45A0A)
    assert model.unknown_byte_mask == 2 and state['unknown_bit_mask'] == 0xE000
    assert state['calrcout_physical_high3'] == 'UNKNOWN' and state['calibration_results'] == 'not supplied'
    with pytest.raises(Trap, match='single exact'):
        issue(model)


@pytest.mark.parametrize('changes', [dict(width=1), dict(width=4), dict(width=True),
    dict(sp=None), dict(sp=0x50000000), dict(sp=0x40001002), dict(sp=0x40009F94)])
def test_initial_read_requires_exact_width_pc_and_bounded_frame(fixture, changes):
    with pytest.raises(Trap):
        issue(fixture['model'], **changes)
    assert not fixture['model'].sequence_pending and fixture['model'].unknown_byte_mask == 0


def test_earlier_404_ro_echo_and_other_native_readers_delegate_to_existing_bfe_owner(fixture):
    model = fixture['model']
    for pc in (0x080EC25A, opaque.READ_PC + 2, 0):
        assert issue(model, pc=pc) is None
    assert not model.sequence_pending and model.unknown_byte_mask == 0
    complete(fixture)
    assert issue(model, pc=0x080EC25A) is None


@pytest.mark.parametrize('failure', ['helper', 'caller', 'saved_lr', 'outer_lr', 'source_register',
    'shadow_register', 'state', 'native_assert', 'control_ro', 'control_bool', 'misc_unknown'])
def test_native_sources_caller_state_and_known_configuration_are_required(fixture, failure):
    if failure == 'helper':
        fixture['image'][0xEB304] ^= 1
    elif failure == 'caller':
        fixture['sram'][0x1868] ^= 1
    elif failure in ('saved_lr', 'outer_lr'):
        fixture['sram'][0x1044 if failure == 'saved_lr' else 0x106C] ^= 2
    elif failure == 'source_register':
        fixture['registers'][0] = 0x80500000
    elif failure == 'shadow_register':
        fixture['registers'][4] = 0
    elif failure == 'state':
        fixture['low'][0x459EC] = 1
    elif failure == 'native_assert':
        fixture['low'][0xE0000] = 0
    elif failure == 'control_ro':
        fixture['control'][0] = 0x2000
    elif failure == 'control_bool':
        fixture['control'][0] = False
    else:
        fixture['misc'][0] = None
    with pytest.raises(Trap):
        issue(fixture['model'])
    assert fixture['model'].unknown_byte_mask == 0


@pytest.mark.parametrize('failure', ['irq', 'frame', 'missing_first', 'wrong_store', 'extra_write', 'missing_second',
                                    'clobber_r0', 'clobber_r1', 'clobber_flags', 'known_source_changed'])
def test_pending_sequence_cannot_escape_or_discard_without_both_exact_ram_stores(fixture, failure):
    model = fixture['model']
    issue(model)
    if failure == 'irq':
        with pytest.raises(Trap, match='diverged'):
            step(model, 0x18)
        return
    if failure == 'frame':
        with pytest.raises(Trap, match='diverged'):
            step(model, opaque.STORE_PC, sp=0x40002000)
        return
    step(model, opaque.STORE_PC)
    if failure == 'missing_first':
        with pytest.raises(Trap, match='not observed'):
            step(model, 0x080EB3C4)
        return
    if failure in ('wrong_store', 'extra_write'):
        with pytest.raises(Trap, match='unexpected write'):
            model.observe_guest_write(opaque.SHADOW if failure == 'wrong_store' else 0x80000000,
                                      2, 0, pc=opaque.STORE_PC)
        return
    save(model, opaque.STORE_PC)
    step(model, 0x080EB3C4)
    step(model, opaque.MISC_STORE_PC)
    if failure == 'missing_second':
        with pytest.raises(Trap, match='not observed'):
            step(model, 0x080EB3C8)
        return
    save(model, opaque.MISC_STORE_PC)
    step(model, 0x080EB3C8)
    step(model, 0x080EB3CA)
    changes = {}
    if failure == 'known_source_changed':
        fixture['low'][0x45A00] ^= 1
    else:
        changes[dict(clobber_r0='r0', clobber_r1='r1', clobber_flags='cpsr')[failure]] = 0xFFFFFFFF
    with pytest.raises(Trap):
        step(model, 0x080EB3CC, **changes)
    assert model.sequence_pending and model.unknown_byte_mask == 2


@pytest.mark.parametrize('kind', ['check_guest_read', 'check_functional_read', 'check_code_fetch'])
@pytest.mark.parametrize('start,size', [(0x45A09, 1), (0x45A08, 2), (0x45A06, 4), (0x459CA, 64)])
def test_all_overlapping_consumption_remains_diagnostic_including_bulk_and_fetch(fixture, kind, start, size):
    model = complete(fixture)
    with pytest.raises(Trap, match='unknown CALRCOUT'):
        getattr(model, kind)(start, size)
    getattr(model, kind)(0x45A08, 1)
    getattr(model, kind)(0x45A0A, 4)


@pytest.mark.parametrize('start,size', [(0x45A09, 1), (0x45A08, 2), (0x45A06, 4), (0x459CA, 64)])
def test_known_overwrite_of_unknown_byte_releases_only_that_lane(fixture, start, size):
    model = complete(fixture)
    model.observe_persistent_write(0x45A08, 1, 0xFF, pc=0)
    assert model.unknown_byte_mask == 2
    model.observe_persistent_write(start, size, 0, pc=0)
    assert model.unknown_byte_mask == 0 and model.known_overwrite_bytes == 1
    model.check_guest_read(opaque.SHADOW, 2)


def test_persistent_hook_neither_clears_initial_unknown_lanes_nor_accepts_unexpected_pending_write(fixture):
    model = fixture['model']
    issue(model)
    step(model, opaque.STORE_PC)
    args = dict(address=opaque.SHADOW, size=2, value=0x1249, pc=opaque.STORE_PC)
    model.observe_persistent_write(**args)
    model.observe_guest_write(**args)
    model.observe_persistent_write(**args)
    assert model.unknown_byte_mask == 2
    with pytest.raises(Trap, match='unexpected write'):
        model.observe_persistent_write(opaque.SHADOW + 1, 1, 0, pc=0)


def test_real_external_native_initial_save_marks_unknown_lanes_and_discards_registers():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external scatter directory is not configured')
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
    from unicorn.arm_const import UC_ARM_REG_PC, UC_ARM_REG_SP, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R4, UC_ARM_REG_CPSR
    image, _ = load_unlocked(path)
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for address, size in ((0, 0x100000), (0x08000000, 0x400000), (0x40000000, 0xA000), (0x80500000, 0x1000)):
        cpu.mem_map(address, size)
    cpu.mem_write(0x08000000, image.data)
    cpu.mem_write(opaque.CALLER, image.data[0x27DDF8:0x27DEAC])
    cpu.mem_write(0x40005044, struct.pack('<I', opaque.SAVED_RETURN))
    cpu.mem_write(0x4000506C, struct.pack('<I', opaque.OUTER_RETURN))
    cpu.mem_write(0xE0000, b'\x9c\0')
    cpu.mem_write(0x45A00, struct.pack('<I', 0x12345678))
    cpu.mem_write(0x80500408, struct.pack('<H', 0xABCD))
    cpu.reg_write(UC_ARM_REG_R0, 0x80500400)
    cpu.reg_write(UC_ARM_REG_R4, 0x459EC)
    cpu.reg_write(UC_ARM_REG_SP, 0x40005000)
    cpu.reg_write(UC_ARM_REG_CPSR, 0x80000033)
    model = opaque.OpaqueBFEBackup(image.data, enabled=True, memory_read=cpu.mem_read,
        registers=lambda n: cpu.reg_read({0: UC_ARM_REG_R0, 4: UC_ARM_REG_R4}[n]),
        known_calrc_control=lambda: 0x1249, known_misc_value=lambda: 0xABCD)
    def read(cpu, access, address, size, value, user):
        model.check_guest_read(address, size)
        if address == opaque.ADDRESS:
            value = model.read_override(address, size, pc=cpu.reg_read(UC_ARM_REG_PC), sp=cpu.reg_read(UC_ARM_REG_SP))
            cpu.mem_write(address, struct.pack('<H', value))
    def write(cpu, access, address, size, value, user):
        model.observe_persistent_write(address, size, value, pc=cpu.reg_read(UC_ARM_REG_PC))
        model.observe_guest_write(address, size, value, pc=cpu.reg_read(UC_ARM_REG_PC))
    def code(cpu, pc, size, user):
        if model.sequence_pending:
            model.observe_instruction(pc, r0=cpu.reg_read(UC_ARM_REG_R0), r1=cpu.reg_read(UC_ARM_REG_R1),
                r2=cpu.reg_read(UC_ARM_REG_R2), cpsr=cpu.reg_read(UC_ARM_REG_CPSR), sp=cpu.reg_read(UC_ARM_REG_SP))
            if not model.sequence_pending:
                cpu.emu_stop()
    cpu.hook_add(UC_HOOK_MEM_READ, read)
    cpu.hook_add(UC_HOOK_MEM_WRITE, write)
    cpu.hook_add(UC_HOOK_CODE, code)
    cpu.emu_start(opaque.READ_PC | 1, 0, count=20)
    assert cpu.reg_read(UC_ARM_REG_PC) == 0x080EB3CC
    assert cpu.mem_read(opaque.SHADOW, 4) == struct.pack('<HH', 0x1249, 0xABCD)
    assert model.snapshot()['discarded_register_and_flags_verified']
    assert model.unknown_byte_mask == 2
    with pytest.raises(Trap):
        model.check_guest_read(opaque.SHADOW, 2)
