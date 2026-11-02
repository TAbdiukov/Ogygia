"""Frame debug-marker policy remains bounded and delegates known SHERIF data."""
import hashlib
import os
import struct

import pytest

from ot208 import opaque_frame_marker as opaque
from ot208.variant import load_unlocked
from phoneemu.errors import Trap


SP = 0x40005000


@pytest.fixture
def fixture(monkeypatch):
    image = bytearray(b'\xA5' * 0x400000)
    monkeypatch.setattr(opaque, 'UNLOCKED_SHA256', hashlib.sha256(image).hexdigest())
    low, sram = bytearray(0x100000), bytearray(0xA000)
    sram[0x31F8:0x32EC] = image[0x27F788:0x27F87C]
    sram[0x17A4:0x1868] = image[0x27DD34:0x27DDF8]
    struct.pack_into('<I', sram, 0x5014, 0x400017FB)
    struct.pack_into('<I', sram, 0x502C, 0x0819A267)
    low[0xBB4C0] = 1
    regs = {4: 0xBB468, 5: 0xBB4B8, 6: 0x50000220}
    mask = [0]
    state = dict(enabled=True, active=True, firmware_sha256=opaque.UNLOCKED_SHA256)
    def read(a, n):
        for start, data in ((0, low), (0x08000000, image), (0x40000000, sram)):
            if start <= a < a + n <= start + len(data):
                return bytes(data[a - start:a - start + n])
        raise AssertionError('guard attempted to read device/unknown data')
    args = dict(memory_read=read, registers=lambda n: regs[n], word_known_mask=lambda a: mask[0],
                sherif_snapshot=lambda: state)
    model = opaque.OpaqueDSPFrameMarker(image, enabled=True, **args)
    return dict(model=model, image=image, low=low, sram=sram, regs=regs, mask=mask, state=state, args=args)


def issue(model, **changes):
    args = dict(address=opaque.ADDRESS, width=2, pc=opaque.READ_PC, sp=SP)
    args.update(changes)
    return model.read_override(**args)


def step(model, pc, **changes):
    args = dict(r0=1, r1=1, r2=0, cpsr=0x20000033, sp=SP)
    args.update(changes)
    model.observe_instruction(pc, **args)


def up_to_store(fixture):
    model = fixture['model']
    assert issue(model) == 0
    for pc in opaque.FOLLOWING_PCS[:5]:
        step(model, pc)
    return model


def board_store(fixture):
    assert not fixture['model'].write_override(opaque.ADDRESS, 2, 1, pc=opaque.STORE_PC, sp=SP)
    fixture['mask'][0] = 0xFFFF  # The actual separate authoritative SHERIF store.


def global_store(fixture):
    fixture['model'].observe_guest_write(opaque.ADDRESS, 2, 1, pc=opaque.STORE_PC)


def test_disabled_default_and_full_known_word_never_issue_an_opaque_read(fixture):
    model = opaque.OpaqueDSPFrameMarker(fixture['image'], **fixture['args'])
    assert issue(model) is None and not model.sequence_pending
    fixture['mask'][0] = 0xFFFF
    assert issue(fixture['model']) is None and not fixture['model'].sequence_pending
    assert fixture['model'].snapshot()['representative'] is None
    fixture['mask'][0] = 0
    assert issue(fixture['model'], pc=opaque.READ_PC + 2) is None


@pytest.mark.parametrize('board_first', [False, True])
def test_native_full_overwrite_and_known_clobber_are_required_in_both_callback_orders(fixture, board_first):
    model = up_to_store(fixture)
    callbacks = (board_store, global_store) if board_first else (global_store, board_store)
    for fn in callbacks:
        fn(fixture)
    for pc in opaque.FOLLOWING_PCS[5:]:
        step(model, pc)
    state = model.snapshot()
    assert not model.sequence_pending and state['discarded_register_and_flags_verified']
    assert state['board_store_validated'] and state['global_store_observed']
    assert state['physical_marker_and_dsp_producer'] == 'UNKNOWN'
    assert issue(model) is None  # Now-known data belongs to the ordinary SHERIF owner.


@pytest.mark.parametrize('failure', ['width', 'callee', 'caller', 'saved_lr', 'outer_lr', 'frame', 'r4', 'r5',
    'r6', 'debug0', 'debug1', 'boot', 'sherif', 'partial_mask', 'invalid_mask'])
def test_initial_opaque_read_is_bound_to_exact_native_source_and_nonessential_guards(fixture, failure):
    changes = {}
    if failure == 'width':
        changes['width'] = 4
    elif failure in ('callee', 'caller', 'saved_lr', 'outer_lr'):
        fixture['sram'][dict(callee=0x31F8, caller=0x17A4, saved_lr=0x5014, outer_lr=0x502C)[failure]] ^= 1
    elif failure == 'frame':
        changes['sp'] = 0x50000000
    elif failure in ('r4', 'r5', 'r6'):
        fixture['regs'][int(failure[1:])] = 0
    elif failure in ('debug0', 'debug1', 'boot'):
        fixture['low'][dict(debug0=0x5FA0, debug1=0x5FA1, boot=0xBB4C0)[failure]] ^= 1
    elif failure == 'sherif':
        fixture['state']['active'] = False
    else:
        fixture['mask'][0] = 4 if failure == 'partial_mask' else False
    with pytest.raises(Trap):
        issue(fixture['model'], **changes)
    assert not fixture['model'].sequence_pending


@pytest.mark.parametrize('failure', ['missing_board', 'missing_global', 'missing_authority'])
def test_no_clobber_without_actual_authoritative_full_word_write(fixture, failure):
    model = up_to_store(fixture)
    if failure != 'missing_global':
        global_store(fixture)
    if failure != 'missing_board':
        board_store(fixture)
    if failure == 'missing_authority':
        fixture['mask'][0] = 0
    with pytest.raises(Trap):
        step(model, 0x400032B2)
    assert model.sequence_pending


@pytest.mark.parametrize('failure', ['irq', 'extra_write', 'wrong_value', 'wrong_width', 'clobber_r0',
                                    'clobber_r1', 'clobber_flags', 'debug_changed'])
def test_divergence_unknown_store_or_missing_register_discard_stays_diagnostic(fixture, failure):
    model = up_to_store(fixture)
    if failure == 'irq':
        with pytest.raises(Trap, match='diverged'):
            step(model, 0x18)
        return
    if failure in ('extra_write', 'wrong_value', 'wrong_width'):
        with pytest.raises(Trap):
            model.observe_guest_write(0x50000230 if failure == 'extra_write' else opaque.ADDRESS,
                                      4 if failure == 'wrong_width' else 2,
                                      0 if failure == 'wrong_value' else 1, pc=opaque.STORE_PC)
        return
    board_store(fixture); global_store(fixture)
    step(model, 0x400032B2); step(model, 0x400032B4)
    changes = {}
    if failure == 'debug_changed':
        fixture['low'][0x5FA0] = 1
    else:
        changes[dict(clobber_r0='r0', clobber_r1='r1', clobber_flags='cpsr')[failure]] = 0xFFFFFFFF
    with pytest.raises(Trap):
        step(model, 0x400032B6, **changes)
    assert model.sequence_pending


def test_real_external_marker_paths_converge_but_magic_admits_four_more_instructions():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external scatter directory is not configured')
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE
    import unicorn.arm_const as arm
    image, _ = load_unlocked(path)
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for a, n in ((0, 0x100000), (0x40000000, 0xA000), (0x50000000, 0x1000)):
        cpu.mem_map(a, n)
    cpu.mem_write(opaque.CALLEE, image.data[0x27F788:0x27F87C])
    cpu.mem_write(0xBB4C0, b'\1')
    ids = [getattr(arm, 'UC_ARM_REG_R' + str(i)) for i in range(13)] + [arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC]
    pcs = []
    cpu.hook_add(UC_HOOK_CODE, lambda cpu, pc, size, user: pcs.append(pc))
    results, paths = [], []
    for marker in (0, 0x1234):
        cpu.reg_write(arm.UC_ARM_REG_CPSR, 0xA0000033)
        for i, reg in enumerate(ids[:15]):
            cpu.reg_write(reg, 0x1000 + i)
        cpu.reg_write(ids[4], 0xBB468); cpu.reg_write(ids[5], 0xBB4B8); cpu.reg_write(ids[6], 0x50000220)
        cpu.mem_write(opaque.ADDRESS, struct.pack('<H', marker)); pcs.clear()
        cpu.emu_start(opaque.READ_PC | 1, 0x400032B6, count=30)
        results.append(tuple(cpu.reg_read(reg) for reg in ids) + (cpu.reg_read(arm.UC_ARM_REG_CPSR),))
        paths.append(tuple(pcs))
        assert cpu.mem_read(opaque.ADDRESS, 2) == b'\1\0'
    assert results[0] == results[1]
    assert [len(p) for p in paths] == [8, 12]
    assert 0x4000329A not in paths[0] and 0x4000329A in paths[1]


def test_real_external_nonmagic_tail_passes_guard_and_authoritative_write():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external scatter directory is not configured')
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
    import unicorn.arm_const as arm
    image, _ = load_unlocked(path)
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for a, n in ((0, 0x100000), (0x40000000, 0xA000), (0x50000000, 0x1000)):
        cpu.mem_map(a, n)
    cpu.mem_write(opaque.CALLEE, image.data[0x27F788:0x27F87C])
    cpu.mem_write(opaque.CALLER, image.data[0x27DD34:0x27DDF8])
    cpu.mem_write(SP + 0x14, struct.pack('<I', 0x400017FB))
    cpu.mem_write(SP + 0x2C, struct.pack('<I', 0x0819A267))
    cpu.mem_write(0xBB4C0, b'\1')
    ids = [getattr(arm, 'UC_ARM_REG_R' + str(i)) for i in range(13)] + [arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC]
    for n, v in {4: 0xBB468, 5: 0xBB4B8, 6: 0x50000220, 13: SP}.items():
        cpu.reg_write(ids[n], v)
    mask = [0]
    model = opaque.OpaqueDSPFrameMarker(image.data, enabled=True, memory_read=cpu.mem_read,
        registers=lambda n: cpu.reg_read(ids[n]), word_known_mask=lambda a: mask[0],
        sherif_snapshot=lambda: dict(enabled=True, active=True, firmware_sha256=opaque.UNLOCKED_SHA256))
    def code(cpu, pc, size, user):
        if model.sequence_pending:
            model.observe_instruction(pc, r0=cpu.reg_read(ids[0]), r1=cpu.reg_read(ids[1]), r2=cpu.reg_read(ids[2]),
                cpsr=cpu.reg_read(arm.UC_ARM_REG_CPSR), sp=cpu.reg_read(ids[13]))
            if not model.sequence_pending:
                cpu.emu_stop()
    def read(cpu, access, a, n, value, user):
        if a == opaque.ADDRESS:
            value = model.read_override(a, n, pc=cpu.reg_read(ids[15]), sp=cpu.reg_read(ids[13]))
            cpu.mem_write(a, struct.pack('<H', value))
    def write(cpu, access, a, n, value, user):
        if a == opaque.ADDRESS:
            model.observe_guest_write(a, n, value, pc=cpu.reg_read(ids[15]))
            assert not model.write_override(a, n, value, pc=cpu.reg_read(ids[15]), sp=cpu.reg_read(ids[13]))
            mask[0] = 0xFFFF
    cpu.hook_add(UC_HOOK_CODE, code); cpu.hook_add(UC_HOOK_MEM_READ, read); cpu.hook_add(UC_HOOK_MEM_WRITE, write)
    cpu.emu_start(opaque.READ_PC | 1, 0, count=30)
    assert cpu.reg_read(ids[15]) == 0x400032B6
    assert model.snapshot()['discarded_register_and_flags_verified']
