"""Opt-in state1 failure restore echoes only saved unknown read-only lanes."""
import os
import struct

import pytest

from ot208 import opaque_bfe_backup as opaque
from ot208.bfe_config import BFEConfiguration
from ot208.variant import load_unlocked
from phoneemu.errors import Trap
from test_ot208_opaque_bfe_backup import fixture, complete


def failure_metadata(frame, image_hash):
    return dict(enabled=True, firmware_sha256=image_hash, issued_test_words=3,
        frame_sp=frame, sequence_pending=False,
        values=[dict(address=a, pc=pc, value=value) for a, pc, value in (
            (0x500000B0, 0x080EB408, 0x7FFF), (0x500000B6, 0x080EB410, 0),
            (0x500000B8, 0x080EB414, 0))])


@pytest.fixture
def restore(fixture):
    model = complete(fixture)
    fixture['low'][0x459EC:0x459EE] = b'\1\0'
    fixture['low'][0x459C8:0x459CA] = b'\xFF\x7F'
    struct.pack_into('<2H', fixture['low'], opaque.SHADOW, fixture['control'][0], fixture['misc'][0])
    regs = fixture['registers']
    regs.update({n: 0x1000 + n for n in range(16)})
    regs.update({0: 0x80500400, 4: 0x459EC, 5: 0x080EB305, 6: 0xE0000,
                 13: 0x40001000, 14: opaque.SAVED_RETURN, 15: opaque.RESTORE_READ_PC})
    state = failure_metadata(0x40001000, opaque.UNLOCKED_SHA256)
    fixture.update(model=model, failure=state)
    return fixture


def admit(restore, *, enabled=True):
    restore['model'].configure_failure_restore(lambda: restore['failure'], enabled=enabled)
    restore['model'].check_guest_read(opaque.SHADOW, 2)


def step(restore, pc, **changes):
    args = dict(r0=0x80500400, r1=restore['misc'][0] if pc == 0x080EB4B4 else restore['model']._control,
                r2=restore['registers'][2], cpsr=0xA0000033, sp=0x40001000)
    args.update(changes)
    restore['model'].observe_instruction(pc, **args)


def echo(restore, *, board_first=True, actual_owner=True):
    model = restore['model']
    value = model._control
    def board():
        assert model.write_override(opaque.ADDRESS, 2, value, pc=opaque.RESTORE_STORE_PC, sp=0x40001000) is False
        if actual_owner:
            restore['control'][0] = value  # Separate BFE writable-field owner.
    def global_observer():
        model.observe_guest_write(opaque.ADDRESS, 2, value, pc=opaque.RESTORE_STORE_PC)
    for callback in (board, global_observer) if board_first else (global_observer, board):
        callback()


def test_restore_is_strict_by_default_and_disabled_configuration_does_not_consult_faults(restore):
    model = restore['model']
    with pytest.raises(Trap, match='unknown CALRCOUT'):
        model.check_guest_read(opaque.SHADOW, 2)
    def unexpected():
        raise AssertionError('disabled restore inspected virtual-failure metadata')
    model.configure_failure_restore(unexpected)
    with pytest.raises(Trap, match='unknown CALRCOUT'):
        model.check_guest_read(opaque.SHADOW, 2)
    assert not model.sequence_pending and not model.snapshot()['failure_restore']['issued']


@pytest.mark.parametrize('board_first', [False, True])
def test_exact_readonly_echo_both_callback_orders_keep_unknown_ram_and_clobber_r1(restore, board_first):
    model = restore['model']
    saved = bytes(restore['low'][opaque.SHADOW:opaque.SHADOW + 4])
    admit(restore)
    assert model.sequence_pending
    step(restore, opaque.RESTORE_STORE_PC)
    echo(restore, board_first=board_first)
    step(restore, 0x080EB4B2)
    step(restore, 0x080EB4B4)
    state = model.snapshot()
    assert not model.sequence_pending and state['failure_restore']['discarded_register_verified']
    assert state['failure_restore']['board_echo_validated'] and state['failure_restore']['global_echo_observed']
    assert model.unknown_byte_mask == 2 and state['unknown_bit_mask'] == 0xE000
    assert model.known_overwrite_bytes == 0 and saved == restore['low'][opaque.SHADOW:opaque.SHADOW + 4]
    for method in (model.check_guest_read, model.check_functional_read, model.check_code_fetch):
        with pytest.raises(Trap):
            method(opaque.SHADOW, 2)


@pytest.mark.parametrize('failure', ['not_all_inputs', 'disabled_inputs', 'different_values', 'different_image',
    'input_frame', 'state', 'measurement', 'companion', 'saved_control', 'saved_misc', 'source_base',
    'shadow_base', 'callback', 'native_assert', 'frame', 'caller', 'helper', 'return', 'pending_flag', 'bool_pc'])
def test_restore_requires_exact_native_failure_provenance_and_unchanged_backup(restore, failure):
    model = restore['model']
    state, regs, low, sram = restore['failure'], restore['registers'], restore['low'], restore['sram']
    if failure == 'not_all_inputs': state['issued_test_words'] = 2
    elif failure == 'disabled_inputs': state['enabled'] = False
    elif failure == 'different_values': state['values'][0]['value'] = 0
    elif failure == 'different_image': state['firmware_sha256'] = '0' * 64
    elif failure == 'input_frame': state['frame_sp'] += 4
    elif failure == 'state': low[0x459EC] = 12
    elif failure == 'measurement': low[0x459C8] = 0
    elif failure == 'companion': low[0x459B8] = 1
    elif failure in ('saved_control', 'saved_misc'): low[opaque.SHADOW + (2 if failure == 'saved_misc' else 0)] ^= 1
    elif failure == 'source_base': regs[0] ^= 4
    elif failure == 'shadow_base': regs[4] ^= 4
    elif failure == 'callback': regs[5] ^= 4
    elif failure == 'native_assert': regs[6] ^= 4
    elif failure == 'frame': regs[13] += 4
    elif failure == 'caller': sram[opaque.CALLER - 0x40000000] ^= 1
    elif failure == 'helper': restore['image'][opaque.RESTORE_READ_PC - 0x08000000] ^= 1
    elif failure == 'return': sram[0x1044] ^= 1
    elif failure == 'pending_flag': state['sequence_pending'] = True
    else: regs[15] = float(opaque.RESTORE_READ_PC)
    model.configure_failure_restore(lambda: state, enabled=True)
    with pytest.raises(Trap):
        model.check_guest_read(opaque.SHADOW, 2)
    assert not model.sequence_pending and model.unknown_byte_mask == 2


@pytest.mark.parametrize('address,size,pc', [(opaque.SHADOW + 1, 1, opaque.RESTORE_READ_PC),
    (opaque.SHADOW - 2, 4, opaque.RESTORE_READ_PC), (opaque.SHADOW, 4, opaque.RESTORE_READ_PC),
    (opaque.SHADOW, 2, opaque.RESTORE_READ_PC + 2)])
def test_no_other_width_address_or_restore_caller_is_exempted(restore, address, size, pc):
    restore['model'].configure_failure_restore(lambda: restore['failure'], enabled=True)
    restore['registers'][15] = pc
    with pytest.raises(Trap, match='unknown CALRCOUT'):
        restore['model'].check_guest_read(address, size)
    assert not restore['model'].sequence_pending


@pytest.mark.parametrize('kind', ['wrong_width', 'wrong_value', 'wrong_pc', 'wrong_frame', 'other_mmio', 'duplicate'])
def test_board_preflight_rejects_bad_echo_before_any_bfe_owner_mutation(restore, kind):
    admit(restore)
    step(restore, opaque.RESTORE_STORE_PC)
    model = restore['model']
    arguments = dict(address=opaque.ADDRESS, width=2, value=model._control,
                     pc=opaque.RESTORE_STORE_PC, sp=0x40001000)
    if kind == 'wrong_width': arguments['width'] = 4
    elif kind == 'wrong_value': arguments['value'] ^= 1
    elif kind == 'wrong_pc': arguments['pc'] += 2
    elif kind == 'wrong_frame': arguments['sp'] += 4
    elif kind == 'other_mmio': arguments['address'] += 4
    else: assert model.write_override(**arguments) is False
    with pytest.raises(Trap, match='Board write'):
        model.write_override(**arguments)
    assert model.unknown_byte_mask == 2


@pytest.mark.parametrize('failure', ['missing_board', 'missing_global', 'missing_owner', 'irq', 'wrong_r1',
                                    'flags', 'context', 'saved_ram_write', 'functional_read'])
def test_restore_cannot_escape_without_causal_roecho_known_clobber_and_persistent_taint(restore, failure):
    admit(restore)
    model = restore['model']
    if failure == 'irq':
        with pytest.raises(Trap, match='diverged'): step(restore, 0x18)
        return
    if failure == 'functional_read':
        with pytest.raises(Trap, match='functional'): model.check_functional_read(opaque.SHADOW, 2)
        return
    step(restore, opaque.RESTORE_STORE_PC)
    if failure == 'saved_ram_write':
        with pytest.raises(Trap): model.observe_persistent_write(opaque.SHADOW, 2, model._control, pc=opaque.RESTORE_STORE_PC)
        return
    restore['control'][0] = 1  # The live field differs until its separate owner accepts the restore.
    if failure == 'missing_board':
        model.observe_guest_write(opaque.ADDRESS, 2, model._control, pc=opaque.RESTORE_STORE_PC)
    elif failure == 'missing_global':
        model.write_override(opaque.ADDRESS, 2, model._control, pc=opaque.RESTORE_STORE_PC, sp=0x40001000)
    else:
        echo(restore, actual_owner=failure != 'missing_owner')
    if failure.startswith('missing'):
        with pytest.raises(Trap): step(restore, 0x080EB4B2)
        return
    step(restore, 0x080EB4B2)
    changes = {}
    if failure == 'wrong_r1': changes['r1'] = 0
    elif failure == 'flags': changes['cpsr'] = 0
    else: restore['registers'][7] ^= 1
    with pytest.raises(Trap): step(restore, 0x080EB4B4, **changes)
    assert model.sequence_pending and model.unknown_byte_mask == 2


def test_all_eight_real_native_ro_lanes_restore_same_writable_controls_and_clobber_r1():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external scatter directory is not configured')
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_MEM_WRITE
    import unicorn.arm_const as arm
    image = load_unlocked(path)[0].data
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for address, size in ((0, 0x100000), (0x08000000, 0x400000), (0x80500000, 0x1000)):
        cpu.mem_map(address, size)
    cpu.mem_write(0x08000000, image)
    ids = [getattr(arm, 'UC_ARM_REG_R' + str(n)) for n in range(13)] + [arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC]
    control, misc, results, bus = 0x1249, 0x0F00, [], []
    bfe = BFEConfiguration({})
    def store(cpu, access, address, width, value, user):
        assert (address, width) == (opaque.ADDRESS, 2)
        assert bfe.write_override(address, width, value)
        bus.append(value)
    cpu.hook_add(UC_HOOK_MEM_WRITE, store, begin=0x80500000, end=0x80500FFF)
    for high3 in range(8):
        cpu.mem_write(opaque.SHADOW, struct.pack('<2H', control | high3 << 13, misc))
        for n in range(15): cpu.reg_write(ids[n], 0x1000 + n)
        cpu.reg_write(ids[0], 0x80500400); cpu.reg_write(ids[4], 0x459EC)
        cpu.reg_write(arm.UC_ARM_REG_CPSR, 0xA0000033)
        cpu.emu_start(opaque.RESTORE_READ_PC | 1, opaque.RESTORE_FOLLOWING_PCS[-1], count=4)
        results.append(tuple(cpu.reg_read(reg) for reg in ids) + (cpu.reg_read(arm.UC_ARM_REG_CPSR),))
        assert bfe.calrcout_control_value() == control
        assert cpu.mem_read(opaque.SHADOW, 4) == struct.pack('<2H', control | high3 << 13, misc)
    assert all(result == results[0] for result in results)
    assert results[0][1] == misc and results[0][15] == 0x080EB4B4
    assert bus == [control | high3 << 13 for high3 in range(8)]
