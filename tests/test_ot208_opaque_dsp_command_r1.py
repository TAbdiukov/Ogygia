"""A longer native command observer discards nonzero R1 without a DSP reply."""
import os
import struct

import pytest

from ot208 import opaque_dsp_debug_cache as control
from phoneemu.errors import Trap
from test_ot208_opaque_dsp_debug_cache import fixture, issue, command_issue, command_entry
from test_ot208_opaque_dsp_debug_cache_reuse import repeated_fixture, finish_repeat


def ready(fixture, *, entry_r1=0x11, flag_word=2):
    guard = repeated_fixture(fixture)
    guard.configure_repeated_reads(enabled=True, known_tdma_enable1=lambda: fixture['state']['tdma'])
    fixture['state']['tdma'] = 0
    struct.pack_into('<H', fixture['low'], control.COMMAND_FLAG_WORD, flag_word)
    struct.pack_into('<H', fixture['low'], control.COMMAND_R1_CACHE, 0)
    assert issue(fixture) == 0
    finish_repeat(fixture, control.A4_READ)
    command_entry(fixture)
    fixture['regs'][1] = entry_r1
    return guard


def command_step(fixture, pc, **changes):
    guard, regs = fixture['guard'], fixture['regs']
    regs[15] = pc
    regs[0] = 0x50000080 if pc == 0x080ED48C else 0
    if pc == 0x080ED4C6:
        regs[0] = guard._command_tail_proof[0]
    elif pc in (0x080ED4C8, 0x080ED4EE):
        regs[0] = (guard._command_tail_proof[0] << 18) & 0xFFFFFFFF
    elif pc >= 0x080ED4F0:
        regs[0] = 0x80200140
    regs[5] = control.COMMAND_FLAG_WORD if pc >= 0x080ED4C4 else 0
    if pc >= 0x080ED4F2:
        regs[7] = 0
    if pc >= 0x080ED4F4:
        regs[1] = 0
    flags = (control.OpaqueDSPDebugCache._command_shift_flags(guard._command_tail_proof[0])
             if 0x080ED4C8 <= pc <= 0x080ED4F4 else 0x60000000)
    arguments = dict(r0=regs[0], r1=regs[1], r2=regs[2], cpsr=flags | 0x33, sp=regs[13])
    arguments.update(changes)
    guard.observe_instruction(pc, **arguments)
    if pc == control.COMMAND_R1_FOLLOWING_PCS[0]:
        guard.check_guest_read(control.COMMAND_CACHE, 2)


@pytest.mark.parametrize('entry_r1', [1, 0x11, 0xB9F68, 0x80000000, 0xFFFFFFFF])
@pytest.mark.parametrize('flag_word', [0, 2, 0x4000, 0x8000, 0xC001])
def test_extended_command_preserves_r1_until_native_known_load_and_cache_uncertainty(fixture, entry_r1, flag_word):
    guard = ready(fixture, entry_r1=entry_r1, flag_word=flag_word)
    assert command_issue(fixture) == 0
    for pc in control.COMMAND_R1_FOLLOWING_PCS:
        command_step(fixture, pc)
        if pc < 0x080ED4F4:
            assert fixture['regs'][1] == entry_r1
        if pc == 0x080ED4AC:
            assert guard.sequence_pending
        assert guard.unknown_byte_mask == 0x303
    assert not guard.sequence_pending and fixture['regs'][1] == fixture['regs'][7] == 0
    assert fixture['regs'][0] == 0x80200140 and fixture['regs'][5] == 0xBB544
    state = guard.snapshot()['sites'][1]
    assert state['extended_r1_count'] == 1 and state['last_discard_pc'] == 0x080ED4F6
    assert state['last_native_equal_instructions_to_clobber'] == 16
    assert state['last_native_unequal_instructions_to_clobber'] == 20
    assert state['last_command_flag_word'] == flag_word and state['last_tdma_enable1'] == 0
    assert guard.known_overwrite_bytes == 0
    for check in (guard.check_guest_read, guard.check_functional_read, guard.check_code_fetch):
        with pytest.raises(Trap, match='unknown DSP debug-cache'):
            check(control.COMMAND_CACHE, 2)


@pytest.mark.parametrize('failure', ['no_callback', 'unknown_tdma', 'bool_tdma', 'nonzero_tdma',
    'nonzero_slave', 'unknown_slave', 'bool_slave', 'next_cache', 'r1_cache', 'flag_branch'])
def test_extended_command_requires_genuinely_known_tdma_slave_and_cache_sources(fixture, failure):
    guard = ready(fixture)
    if failure == 'no_callback': guard._known_tdma_enable1 = None
    elif failure.endswith('tdma'): fixture['state']['tdma'] = dict(unknown_tdma=None, bool_tdma=False, nonzero_tdma=1)[failure]
    elif failure.endswith('slave'): fixture['state']['slave'] = dict(nonzero_slave=1, unknown_slave=None, bool_slave=False)[failure]
    elif failure == 'next_cache': fixture['low'][control.COMMAND_READ.next_cache] = 1
    elif failure == 'r1_cache': fixture['low'][control.COMMAND_R1_CACHE] = 1
    else: struct.pack_into('<H', fixture['low'], control.COMMAND_FLAG_WORD, 0x2002)
    before = guard.snapshot()
    with pytest.raises(Trap):
        command_issue(fixture)
    assert guard.snapshot() == before


@pytest.mark.parametrize('failure', ['early_r1', 'late_r1', 'r5', 'r7', 'r0', 'flags', 'known_changed', 'cache_changed', 'branch'])
def test_every_extended_context_transition_and_final_authority_is_checked(fixture, failure):
    guard = ready(fixture)
    assert command_issue(fixture) == 0
    target = dict(early_r1=0x080ED4C2, late_r1=0x080ED4F4, r5=0x080ED4C4,
        r7=0x080ED4F2, r0=0x080ED4C6, flags=0x080ED4C8,
        known_changed=0x080ED4F6, cache_changed=0x080ED4F6, branch=0x080ED4EE)[failure]
    for pc in control.COMMAND_R1_FOLLOWING_PCS:
        if pc == target:
            if failure == 'early_r1': fixture['regs'][1] = 0
            if failure == 'known_changed': fixture['state']['tdma'] = 1
            if failure == 'cache_changed': fixture['low'][control.COMMAND_R1_CACHE] = 1
            if failure in ('r5', 'r7'):
                original = guard._regs
                wrong_index = 5 if failure == 'r5' else 7
                guard._regs = lambda n: 1 if n == wrong_index else original(n)
            changes = {'r1': 0x11} if failure == 'late_r1' else {'r0': 0} if failure == 'r0' else {'cpsr': 0x60000033} if failure == 'flags' else {}
            with pytest.raises(Trap):
                command_step(fixture, pc + 2 if failure == 'branch' else pc, **changes)
            break
        command_step(fixture, pc)
    assert guard.sequence_pending and guard.unknown_byte_mask == 0x303


def test_command_extension_does_not_read_the_unrelated_apb_configuration(fixture):
    guard = ready(fixture)
    guard._known_apb = lambda: (_ for _ in ()).throw(AssertionError('8030000C is not read by this command tail'))
    assert command_issue(fixture) == 0
    for pc in control.COMMAND_R1_FOLLOWING_PCS:
        command_step(fixture, pc)
    assert not guard.sequence_pending


@pytest.mark.parametrize('bad', [False, 0, 'zero'])
def test_tdma_authority_callback_must_be_callable(fixture, bad):
    with pytest.raises(ValueError, match='TDMA EVTENA1'):
        fixture['guard'].configure_repeated_reads(True, known_tdma_enable1=bad)


@pytest.mark.parametrize('entry_r1', [0x11, 0xB9F68, 0xFFFFFFFF])
def test_external_all_65536_command_values_converge_after_native_r1_clobber(entry_r1):
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE') or os.environ.get('OT208_UNLOCKED_DIR')
    if not path:
        pytest.skip('external unlocked firmware input is not configured')
    from ot208.variant import load_unlocked
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE, UC_HOOK_MEM_WRITE, arm_const as arm
    image = load_unlocked(path)[0].data
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for base, size in ((0, 0x100000), (0x08000000, 0x400000),
                       (0x50000000, 0x1000), (0x58000000, 0x1000), (0x80200000, 0x1000)):
        cpu.mem_map(base, size)
    cpu.mem_write(0x08000000, image)
    cpu.mem_write(control.COMMAND_FLAG_WORD, struct.pack('<H', 2))
    ids = [getattr(arm, f'UC_ARM_REG_R{index}') for index in range(13)] + [arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR]
    initial = [0x1000 + index for index in range(15)]
    for index, value in {0: 0x50000080, 1: entry_r1, 2: 4, 4: 0x5FAA, 5: 0x101,
        6: 0xB9F68, 7: 0x58000020, 12: 0x080ED305, 13: 0x40005C54, 14: 0x4000182B}.items(): initial[index] = value
    expected = list(initial)
    for index, value in {0: 0x80200140, 1: 0, 5: 0xBB544, 7: 0}.items(): expected[index] = value
    paths, current, writes = {}, [], []
    def code(cpu, pc, width, user):
        if pc == 0x080ED4F6: cpu.emu_stop()
        else: current.append(pc)
    def write(cpu, access, address, width, value, user):
        assert (cpu.reg_read(arm.UC_ARM_REG_PC), address, width) == (0x080ED4A4, control.COMMAND_CACHE, 2)
        writes.append(value)
    cpu.hook_add(UC_HOOK_CODE, code)
    cpu.hook_add(UC_HOOK_MEM_WRITE, write)
    for value in range(65536):
        # Both equal and unequal old/new relations are exercised for every
        # source value, with old cache independent of any presumed reset0.
        for equal in (True, False):
            old = value if equal else value ^ 0xFFFF
            cpu.mem_write(control.COMMAND_ADDRESS, struct.pack('<H', value))
            cpu.mem_write(control.COMMAND_CACHE, struct.pack('<H', old))
            cpu.reg_write(arm.UC_ARM_REG_CPSR, 0x60000033)
            for register, initial_value in zip(ids, initial): cpu.reg_write(register, initial_value)
            current.clear(); writes.clear()
            cpu.emu_start(control.COMMAND_READ_PC | 1, 0, count=40)
            assert cpu.reg_read(arm.UC_ARM_REG_PC) == 0x080ED4F6
            assert [cpu.reg_read(register) for register in ids] == expected
            assert cpu.reg_read(arm.UC_ARM_REG_CPSR) & 0xF0000000 == 0x60000000
            assert int.from_bytes(cpu.mem_read(control.COMMAND_CACHE, 2), 'little') == value
            assert writes == ([] if equal else [value])
            if equal in paths: assert tuple(current) == paths[equal]
            else: paths[equal] = tuple(current)
    assert paths[True] == (control.COMMAND_READ_PC, *control.COMMAND_R1_FOLLOWING_PCS[:-1])
    assert len(paths[True]) == 16 and len(paths[False]) == 20
    assert bytes(cpu.mem_read(0x08000000, len(image))) == image
