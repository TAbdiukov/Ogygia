"""Native debug-only first use never makes the saved DSP cache known."""
import hashlib
import os
import struct

import pytest

from ot208 import opaque_dsp_debug_cache as control
from phoneemu.errors import Trap


@pytest.fixture
def fixture(monkeypatch):
    image = bytearray(b'\xA5' * 0x400000)
    monkeypatch.setattr(control, 'UNLOCKED_SHA256', hashlib.sha256(image).hexdigest())
    low, sram = bytearray(0x100000), bytearray(0xA000)
    for address, source, size in ((control.CALLER, control.CALLER_SOURCE, control.CALLER_SIZE),
                                 (control.VENEER, control.VENEER_SOURCE, control.VENEER_SIZE)):
        sram[address - 0x40000000:address - 0x40000000 + size] = image[source - 0x08000000:source - 0x08000000 + size]
    sp = 0x40005000
    for offset, value in ((0x1C, 0x4000182B), (0x34, 0x0819A267)):
        struct.pack_into('<I', sram, sp - 0x40000000 + offset, value)
    regs = {n: 0x1000 + n for n in range(15)}
    regs.update({0: 0, 1: 0, 2: 1, 4: 0x5FAA, 5: 0, 6: 0xB9F68, 7: 0x500000A0,
                 12: 0x080ED305, 13: sp, 14: 0x4000182B})
    reads = []
    def read(address, size):
        reads.append((address, size))
        for start, data in ((0, low), (0x08000000, image), (0x40000000, sram)):
            if start <= address < address + size <= start + len(data):
                return bytes(data[address - start:address - start + size])
        raise AssertionError('opaque debug guard must not read a device or unbounded memory')
    state = {'apb': 0x40}
    guard = control.OpaqueDSPDebugCache(image, memory_read=read, registers=regs.__getitem__,
                                       known_apb_value=lambda: state['apb'], enabled=True)
    return dict(image=image, low=low, sram=sram, sp=sp, regs=regs, reads=reads, read=read, state=state, guard=guard)


def issue(fixture, **changes):
    arguments = dict(address=control.ADDRESS, width=2, pc=control.READ_PC, sp=fixture['sp'])
    arguments.update(changes)
    return fixture['guard'].read_override(**arguments)


def step(fixture, step_pc, **changes):
    regs, apb = fixture['regs'], fixture['state']['apb']
    regs[0] = 0x80300000 if step_pc in (0x080ED414, 0x080ED416) else 0
    regs[5] = apb if step_pc in (0x080ED416, 0x080ED418, control.CLOBBER_PC) else 0
    arguments = dict(pc=step_pc, r0=regs[0], r1=regs[1], r2=regs[2], sp=regs[13],
                     cpsr=0x60000033 if step_pc != control.CLOBBER_PC or apb == 0 else 0x80000033)
    arguments.update(changes)
    fixture['guard'].observe_instruction(**arguments)


def complete(fixture):
    assert issue(fixture) == 0
    for pc in control.FOLLOWING_PCS:
        step(fixture, pc)
    return fixture['guard']


def test_first_use_taints_logical_cache_at_merge_even_though_no_store_executed(fixture):
    guard = fixture['guard']
    assert guard.unknown_range == (control.CACHE, control.CACHE_END) and guard.unknown_byte_mask == 0
    assert issue(fixture) == 0
    for pc in control.FOLLOWING_PCS:
        if pc == control.MERGE_PC:
            assert guard.unknown_byte_mask == 0
        step(fixture, pc)
        if pc >= control.MERGE_PC:
            assert guard.unknown_byte_mask == 3
    assert not guard.sequence_pending and fixture['low'][control.CACHE:control.CACHE_END] == b'\0\0'
    state = guard.snapshot()
    assert state['logical_cache_merge_verified'] and state['discarded_register_and_flags_verified']
    assert state['initial_cache_store'] == 'skipped by equality path'
    assert state['physical_dsp_word_and_producer'] == 'UNKNOWN'
    assert not any(0x50000000 <= address < 0x90000000 for address, _ in fixture['reads'])
    with pytest.raises(Trap, match='only the first exact'):
        issue(fixture)


def test_disabled_default_and_unrelated_reads_delegate(fixture):
    guard = control.OpaqueDSPDebugCache(fixture['image'], memory_read=fixture['read'],
        registers=fixture['regs'].__getitem__, known_apb_value=lambda: 0x40)
    assert guard.read_override(control.ADDRESS, 2, pc=control.READ_PC, sp=fixture['sp']) is None
    assert not guard.sequence_pending and guard.unknown_byte_mask == 0
    for changes in (dict(pc=control.READ_PC + 2), dict(address=control.ADDRESS + 2)):
        assert issue(fixture, **changes) is None
    assert not fixture['guard'].snapshot()['issued']


@pytest.mark.parametrize('changes', [dict(width=1), dict(width=4), dict(width=True), dict(width=2.0),
    dict(address=float(control.ADDRESS)), dict(pc=float(control.READ_PC)), dict(sp=None),
    dict(sp=0x40005002), dict(sp=0x50000000)])
def test_initial_access_requires_exact_width_types_and_bounded_frame(fixture, changes):
    before = fixture['guard'].snapshot()
    with pytest.raises(Trap):
        issue(fixture, **changes)
    assert fixture['guard'].snapshot() == before


@pytest.mark.parametrize('failure', ['entry_r1', 'r4', 'r6', 'r7', 'veneer_reg', 'lr', 'cache', 'next_cache',
    'debug', 'helper', 'literal', 'caller', 'veneer', 'source', 'saved_lr', 'outer_lr', 'apb_none', 'apb_bool'])
def test_first_use_requires_exact_live_evidence_and_known_clobber_sources(fixture, failure):
    if failure in ('entry_r1', 'r4', 'r6', 'r7', 'veneer_reg', 'lr'):
        fixture['regs'][dict(entry_r1=1, r4=4, r6=6, r7=7, veneer_reg=12, lr=14)[failure]] ^= 1
    elif failure in ('cache', 'next_cache', 'debug'):
        fixture['low'][dict(cache=control.CACHE, next_cache=control.NEXT_CACHE, debug=0x5FAA)[failure]] = 1
    elif failure in ('helper', 'literal', 'source'):
        fixture['image'][dict(helper=control.HELPER, literal=0x080ED644,
                              source=control.CALLER_SOURCE)[failure] - 0x08000000] ^= 1
    elif failure in ('caller', 'veneer'):
        fixture['sram'][dict(caller=control.CALLER, veneer=control.VENEER)[failure] - 0x40000000] ^= 1
    elif failure in ('saved_lr', 'outer_lr'):
        fixture['sram'][fixture['sp'] - 0x40000000 + (0x1C if failure == 'saved_lr' else 0x34)] ^= 2
    else:
        fixture['state']['apb'] = None if failure == 'apb_none' else True
    before = fixture['guard'].snapshot()
    with pytest.raises(Trap):
        issue(fixture)
    assert fixture['guard'].snapshot() == before


@pytest.mark.parametrize('failure', ['irq', 'order', 'frame', 'r0', 'r1', 'r2', 'r5', 'context', 'flags', 'instruction'])
def test_pending_gate_stops_divergence_before_unknown_can_escape(fixture, failure):
    assert issue(fixture) == 0
    if failure == 'instruction':
        fixture['image'][control.FOLLOWING_PCS[0] - 0x08000000] ^= 1
    elif failure == 'context':
        fixture['regs'][3] ^= 1
    elif failure == 'r5':
        fixture['regs'][5] = 1
    changes = dict(irq={'pc': 0x18}, order={'pc': control.MERGE_PC}, frame={'sp': fixture['sp'] + 4},
        r0={'r0': 1}, r1={'r1': 1}, r2={'r2': 0}, flags={'cpsr': 0}, instruction={}, context={}, r5={})[failure]
    pc = 0x080ED3FA if failure == 'r0' else (0x080ED3FC if failure == 'flags' else control.FOLLOWING_PCS[0])
    if failure in ('r0', 'flags'):
        step(fixture, control.FOLLOWING_PCS[0])
        if failure == 'flags': step(fixture, control.FOLLOWING_PCS[1])
    if failure == 'r5':
        with pytest.raises(Trap):
            fixture['guard'].observe_instruction(control.FOLLOWING_PCS[0], r0=0, r1=0, r2=1,
                                                cpsr=0x60000033, sp=fixture['sp'])
    else:
        with pytest.raises(Trap):
            step(fixture, pc, **changes)
    assert fixture['guard'].sequence_pending


@pytest.mark.parametrize('operation', ['board', 'guest', 'persistent'])
def test_equality_tail_allows_no_guest_or_device_store(fixture, operation):
    issue(fixture)
    for pc in control.FOLLOWING_PCS[:4]: step(fixture, pc)
    with pytest.raises(Trap, match='unexpected'):
        if operation == 'board':
            fixture['guard'].write_override(0x500000A4, 2, 0, pc=control.MERGE_PC, sp=fixture['sp'])
        elif operation == 'guest':
            fixture['guard'].observe_guest_write(0x1234, 1, 0, pc=control.MERGE_PC)
        else:
            fixture['guard'].observe_persistent_write(control.CACHE, 2, 0, pc=control.MERGE_PC)
    assert fixture['guard'].unknown_byte_mask == 3


@pytest.mark.parametrize('address,size', [(control.CACHE, 1), (control.CACHE + 1, 1), (control.CACHE - 1, 2),
    (control.CACHE - 2, 4), (control.CACHE - 7, 8), (control.CACHE - 63, 64), (control.CACHE, 2)])
def test_all_later_architectural_functional_and_fetch_overlaps_stop(fixture, address, size):
    guard = complete(fixture)
    for check in (guard.check_guest_read, guard.check_functional_read, guard.check_code_fetch):
        with pytest.raises(Trap, match='unknown DSP debug-cache'):
            check(address, size)
        check(control.CACHE - 2, 2)
        check(control.CACHE_END, 8)
        check(control.CACHE, 0)


def test_genuine_known_overwrites_release_only_covered_unknown_bytes(fixture):
    guard = complete(fixture)
    guard.observe_persistent_write(control.CACHE - 1, 1, 0x55, pc=0x08100000)
    assert guard.unknown_byte_mask == 3
    guard.observe_persistent_write(control.CACHE, 1, 0xAA, pc=0x08100000)
    assert guard.unknown_byte_mask == 2 and guard.known_overwrite_bytes == 1
    guard.check_guest_read(control.CACHE, 1)
    with pytest.raises(Trap): guard.check_guest_read(control.CACHE + 1, 1)
    guard.observe_persistent_write(control.CACHE + 1, 1, 0xBB, pc=0x08100000)
    assert guard.unknown_byte_mask == 0 and guard.known_overwrite_bytes == 2
    guard.check_functional_read(control.CACHE, 2)
    with pytest.raises(Trap, match='only the first exact'):
        issue(fixture)


@pytest.mark.parametrize('value', [-1, None, True, 0x10000])
def test_invalid_known_overwrite_never_clears_uncertainty(fixture, value):
    guard = complete(fixture)
    with pytest.raises(Trap): guard.observe_persistent_write(control.CACHE, 2, value, pc=0x08100000)
    assert guard.unknown_byte_mask == 3


@pytest.mark.parametrize('failure', ['known_apb', 'cache', 'debug', 'final_r0', 'final_flags'])
def test_final_gate_rechecks_known_sources_and_flags(fixture, failure):
    issue(fixture)
    for pc in control.FOLLOWING_PCS[:-1]: step(fixture, pc)
    changes = {}
    if failure == 'known_apb': fixture['state']['apb'] = 0x70
    elif failure == 'cache': fixture['low'][control.NEXT_CACHE] = 1
    elif failure == 'debug': fixture['low'][0x5FAA] = 1
    elif failure == 'final_r0': changes['r0'] = 1
    else: changes['cpsr'] = 0x60000033
    with pytest.raises(Trap): step(fixture, control.CLOBBER_PC, **changes)
    assert fixture['guard'].sequence_pending and fixture['guard'].unknown_byte_mask == 3


def test_constructor_rejects_wrong_image_and_missing_callbacks(fixture):
    with pytest.raises(ValueError, match='identity mismatch'):
        control.OpaqueDSPDebugCache(fixture['image'][:-1], memory_read=fixture['read'],
            registers=fixture['regs'].__getitem__, known_apb_value=lambda: 0)
    with pytest.raises(ValueError, match='callbacks'):
        control.OpaqueDSPDebugCache(fixture['image'], memory_read=fixture['read'],
            registers=None, known_apb_value=lambda: 0)


@pytest.mark.parametrize('known', [0, 0x40, 0x70, 0xFFFF])
@pytest.mark.parametrize('with_command', [False, True])
def test_external_native_equality_path_protects_logical_cache_without_a_store(known, with_command):
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external scatter directory is not configured')
    from ot208.variant import load_unlocked
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
    from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R4,
        UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R12, UC_ARM_REG_SP, UC_ARM_REG_LR,
        UC_ARM_REG_PC, UC_ARM_REG_CPSR, UC_ARM_REG_R3, UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11)
    image, _ = load_unlocked(path)
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for address, size in ((0, 0x100000), (0x08000000, 0x400000), (0x40000000, 0xA000),
                          (0x50000000, 0x1000), (0x58000000, 0x1000), (0x80300000, 0x1000)):
        cpu.mem_map(address, size)
    cpu.mem_write(0x08000000, image.data)
    for address, source, size in ((control.CALLER, control.CALLER_SOURCE, control.CALLER_SIZE),
                                 (control.VENEER, control.VENEER_SOURCE, control.VENEER_SIZE)):
        cpu.mem_write(address, image.data[source - 0x08000000:source - 0x08000000 + size])
    sp = 0x40005000
    for offset, value in ((0x1C, 0x4000182B), (0x34, 0x0819A267)):
        cpu.mem_write(sp + offset, struct.pack('<I', value))
    regids = (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R4,
              UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R8, UC_ARM_REG_R9,
              UC_ARM_REG_R10, UC_ARM_REG_R11, UC_ARM_REG_R12, UC_ARM_REG_SP, UC_ARM_REG_LR)
    initial = [0x1000 + n for n in range(15)]
    for index, value in {0: 0, 1: 0, 4: 0x5FAA, 5: 0, 6: 0xB9F68, 7: 0x500000A0,
                         12: 0x080ED305, 13: sp, 14: 0x4000182B}.items(): initial[index] = value
    cpu.reg_write(UC_ARM_REG_CPSR, 0x60000033)
    for reg, value in zip(regids, initial): cpu.reg_write(reg, value)
    cpu.mem_write(0x8030000C, struct.pack('<H', known))
    guard = control.OpaqueDSPDebugCache(image.data, memory_read=cpu.mem_read,
        registers=lambda n: cpu.reg_read(regids[n]), known_apb_value=lambda: known,
        known_slave_argument=(lambda: 0) if with_command else None, enabled=True)
    reads, writes = [], []
    def read(cpu, access, address, size, value, user):
        if address in (control.ADDRESS, control.COMMAND_ADDRESS):
            response = guard.read_override(address, size, pc=cpu.reg_read(UC_ARM_REG_PC), sp=cpu.reg_read(UC_ARM_REG_SP))
            assert response == 0
            cpu.mem_write(address, response.to_bytes(size, 'little'))
        elif address >= 0x50000000:
            expected = {0x8030000C: known, 0x58000032: 0, 0x50000028: 0, 0x58000038: 0}[address]
            assert int.from_bytes(cpu.mem_read(address, size), 'little') == expected
        else:
            guard.check_guest_read(address, size)
        reads.append((address, size))
    def write(cpu, access, address, size, value, user):
        guard.observe_guest_write(address, size, value, pc=cpu.reg_read(UC_ARM_REG_PC))
        guard.observe_persistent_write(address, size, value, pc=cpu.reg_read(UC_ARM_REG_PC))
        writes.append((address, size, value))
    def code(cpu, address, size, user):
        guard.observe_instruction(address, r0=cpu.reg_read(UC_ARM_REG_R0), r1=cpu.reg_read(UC_ARM_REG_R1),
            r2=cpu.reg_read(UC_ARM_REG_R2), sp=cpu.reg_read(UC_ARM_REG_SP), cpsr=cpu.reg_read(UC_ARM_REG_CPSR))
        stop = 0x080ED4AC if with_command else control.CLOBBER_PC
        if address == stop: cpu.emu_stop()
    cpu.hook_add(UC_HOOK_MEM_READ, read)
    cpu.hook_add(UC_HOOK_MEM_WRITE, write)
    cpu.hook_add(UC_HOOK_CODE, code)
    cpu.emu_start(control.READ_PC | 1, 0, count=200)
    assert cpu.reg_read(UC_ARM_REG_PC) == (0x080ED4AC if with_command else control.CLOBBER_PC)
    assert guard.snapshot()['discarded_register_and_flags_verified']
    assert guard.unknown_byte_mask == (0x303 if with_command else 3)
    assert writes == ([(control.NEXT_CACHE, 2, known)] if with_command and known else [])
    assert bytes(cpu.mem_read(control.CACHE, 2)) == b'\0\0'
    assert (control.CACHE, 2) in reads and (0x8030000C, 2) in reads
    with pytest.raises(Trap): guard.check_guest_read(control.CACHE, 2)
    if with_command:
        assert bytes(cpu.mem_read(control.COMMAND_CACHE, 2)) == b'\0\0'
        with pytest.raises(Trap): guard.check_guest_read(control.COMMAND_CACHE, 2)
        assert (control.COMMAND_ADDRESS, 2) in reads and (0x58000038, 2) in reads


@pytest.mark.parametrize('which,known', [('a4', 0), ('a4', 0x40), ('a4', 0x70), ('a4', 0xFFFF), ('command', 0)])
def test_external_all_65536_words_converge_but_cache_remains_unknown_and_timing_differs(which, known):
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external scatter directory is not configured')
    from ot208.variant import load_unlocked
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE, UC_HOOK_MEM_WRITE
    from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,
        UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R8, UC_ARM_REG_R9,
        UC_ARM_REG_R10, UC_ARM_REG_R11, UC_ARM_REG_R12, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_CPSR)
    image, _ = load_unlocked(path)
    address, read_pc, cache, known_address, clobber_pc = (
        (0x500000A4, 0x080ED3F6, 0xB9F6E, 0x8030000C, 0x080ED41A) if which == 'a4' else
        (0x5000008A, 0x080ED48A, 0xB9F76, 0x58000038, 0x080ED4AC))
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for mapped, size in ((0, 0x100000), (0x08000000, 0x400000), (0x50000000, 0x1000),
                         (0x58000000, 0x1000), (0x80300000, 0x1000)):
        cpu.mem_map(mapped, size)
    cpu.mem_write(0x08000000, image.data)
    cpu.mem_write(known_address, struct.pack('<H', known))
    regids = (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R4, UC_ARM_REG_R5,
              UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11,
              UC_ARM_REG_R12, UC_ARM_REG_SP, UC_ARM_REG_LR)
    initial = [0x1000 + n for n in range(15)]
    for index, value in {0: 0, 1: 0, 4: 0x5FAA, 5: 0, 6: 0xB9F68, 7: 0x500000A0,
                         12: 0x080ED305, 13: 0x40005000, 14: 0x4000182B}.items(): initial[index] = value
    if which == 'command': initial[0], initial[7] = 0x50000080, 0x58000020
    paths, writes, current = {}, [], []
    def code(cpu, address, size, user):
        if address == clobber_pc: cpu.emu_stop()
        else: current.append(address)
    def write(cpu, access, address, size, value, user):
        assert (cpu.reg_read(UC_ARM_REG_PC), address, size) == (0x080ED410 if which == 'a4' else 0x080ED4A4, cache, 2)
        writes.append(value)
    cpu.hook_add(UC_HOOK_CODE, code)
    cpu.hook_add(UC_HOOK_MEM_WRITE, write)
    baseline = None
    for value in range(65536):
        cpu.mem_write(address, struct.pack('<H', value))
        cpu.mem_write(cache, b'\0\0')
        cpu.reg_write(UC_ARM_REG_CPSR, 0x60000033)
        for reg, initial_value in zip(regids, initial): cpu.reg_write(reg, initial_value)
        writes.clear(); current.clear()
        cpu.emu_start(read_pc | 1, 0, count=30)
        assert cpu.reg_read(UC_ARM_REG_PC) == clobber_pc
        state = tuple(cpu.reg_read(reg) for reg in regids) + (cpu.reg_read(UC_ARM_REG_CPSR) & 0xF0000000,)
        if baseline is None: baseline = state
        assert state == baseline
        assert int.from_bytes(cpu.mem_read(cache, 2), 'little') == value
        assert writes == ([] if value == 0 else [value])
        path_class = value != 0
        if path_class in paths: assert tuple(current) == paths[path_class]
        else: paths[path_class] = tuple(current)
    count = 8 if which == 'a4' else 7
    following = control.FOLLOWING_PCS if which == 'a4' else control.COMMAND_FOLLOWING_PCS
    assert len(paths[False]) == count and len(paths[True]) == count + 4
    assert paths[False] == (read_pc, *following[:-1])


def expanded_fixture(fixture):
    fixture['state']['slave'] = 0
    fixture['guard'] = control.OpaqueDSPDebugCache(fixture['image'], memory_read=fixture['read'],
        registers=fixture['regs'].__getitem__, known_apb_value=lambda: fixture['state']['apb'],
        known_slave_argument=lambda: fixture['state']['slave'], enabled=True)
    return fixture['guard']


def command_issue(fixture, **changes):
    arguments = dict(address=control.COMMAND_ADDRESS, width=2, pc=control.COMMAND_READ_PC, sp=fixture['sp'])
    arguments.update(changes)
    return fixture['guard'].read_override(**arguments)


def command_entry(fixture):
    fixture['regs'][0] = 0x50000080
    fixture['regs'][7] = 0x58000020


def command_step(fixture, step_pc, **changes):
    fixture['regs'][0] = fixture['regs'][5] = 0
    arguments = dict(pc=step_pc, r0=0, r1=fixture['regs'][1], r2=fixture['regs'][2],
                     cpsr=0x60000033, sp=fixture['regs'][13])
    arguments.update(changes)
    fixture['guard'].observe_instruction(**arguments)


def complete_both(fixture):
    guard = expanded_fixture(fixture)
    complete(fixture)
    command_entry(fixture)
    assert command_issue(fixture) == 0
    for pc in control.COMMAND_FOLLOWING_PCS: command_step(fixture, pc)
    return guard


def test_optional_descriptor_preserves_a4_and_adds_independent_command_cache_uncertainty(fixture):
    guard = expanded_fixture(fixture)
    assert guard.unknown_range == (control.CACHE, control.COMMAND_CACHE + 2)
    complete(fixture)
    assert guard.unknown_byte_mask == 3
    command_entry(fixture)
    assert command_issue(fixture) == 0
    assert guard.unknown_byte_mask == 3
    for pc in control.COMMAND_FOLLOWING_PCS:
        command_step(fixture, pc)
        assert guard.unknown_byte_mask == (3 if pc < 0x080ED4A6 else 0x303)
    state = guard.snapshot()
    assert state['known_apb_value'] == 0x40 and state['known_slave_argument'] == 0
    assert [(site['name'], site['issued'], site['merged'], site['discarded'], site['unknown_byte_mask'])
            for site in state['sites']] == [('a4', True, True, True, 3), ('command', True, True, True, 3)]
    assert state['sites'][1]['native_equal_instructions_to_clobber'] == 7
    assert state['sites'][1]['native_unequal_instructions_to_clobber'] == 11
    guard.check_guest_read(control.CACHE_END, control.COMMAND_CACHE - control.CACHE_END)
    for address in (control.CACHE, control.CACHE + 1, control.COMMAND_CACHE, control.COMMAND_CACHE + 1):
        for check in (guard.check_guest_read, guard.check_functional_read, guard.check_code_fetch):
            with pytest.raises(Trap): check(address, 1)
    with pytest.raises(Trap, match='only the first exact'): command_issue(fixture)


def test_a4_only_default_does_not_admit_command_port(fixture):
    complete(fixture)
    command_entry(fixture)
    assert command_issue(fixture) is None
    assert fixture['guard'].unknown_range == (control.CACHE, control.CACHE_END)
    assert fixture['guard'].unknown_byte_mask == 3


@pytest.mark.parametrize('phase', ['before_a4', 'a4_pending', 'different_frame'])
def test_command_descriptor_requires_completed_a4_discard_in_same_frame(fixture, phase):
    guard = expanded_fixture(fixture)
    if phase == 'a4_pending': issue(fixture)
    elif phase == 'different_frame': complete(fixture)
    command_entry(fixture)
    changes = {'sp': fixture['sp'] + 4} if phase == 'different_frame' else {}
    with pytest.raises(Trap): command_issue(fixture, **changes)
    assert not guard.snapshot()['sites'][1]['issued']


@pytest.mark.parametrize('failure', ['r0', 'r1', 'r7', 'cache', 'next_cache', 'slave_none', 'slave_nonzero', 'slave_bool'])
def test_command_descriptor_first_use_keeps_specific_source_cache_and_known_argument_guards(fixture, failure):
    guard = expanded_fixture(fixture)
    complete(fixture)
    command_entry(fixture)
    if failure in ('r0', 'r1', 'r7'): fixture['regs'][int(failure[1:])] ^= 1
    elif failure in ('cache', 'next_cache'):
        fixture['low'][control.COMMAND_CACHE + (2 if failure == 'next_cache' else 0)] = 1
    else: fixture['state']['slave'] = {'slave_none': None, 'slave_nonzero': 7, 'slave_bool': True}[failure]
    before = guard.snapshot()
    with pytest.raises(Trap): command_issue(fixture)
    assert guard.snapshot() == before


def test_unknown_masks_release_per_cache_byte_without_learning_the_other_field(fixture):
    guard = complete_both(fixture)
    guard.observe_persistent_write(control.CACHE, 1, 0xAB, pc=0x08100000)
    assert guard.unknown_byte_mask == 0x302
    guard.observe_persistent_write(control.COMMAND_CACHE + 1, 1, 0xCD, pc=0x08100000)
    assert guard.unknown_byte_mask == 0x102
    guard.check_guest_read(control.CACHE, 1)
    guard.check_guest_read(control.COMMAND_CACHE + 1, 1)
    with pytest.raises(Trap): guard.check_guest_read(control.CACHE + 1, 1)
    with pytest.raises(Trap): guard.check_guest_read(control.COMMAND_CACHE - 63, 64)
    guard.observe_persistent_write(control.CACHE + 1, 8, 0x12345678, pc=0x08100000)
    assert guard.unknown_byte_mask == 0 and guard.known_overwrite_bytes == 4
    guard.check_functional_read(control.CACHE, 10)


@pytest.mark.parametrize('failure', ['irq', 'flags', 'source_change', 'unexpected_store'])
def test_second_descriptor_gate_remains_bounded_and_never_clears_prior_taint(fixture, failure):
    guard = expanded_fixture(fixture)
    complete(fixture)
    command_entry(fixture)
    command_issue(fixture)
    if failure == 'irq':
        with pytest.raises(Trap): command_step(fixture, 0x18)
    elif failure == 'unexpected_store':
        with pytest.raises(Trap): guard.observe_guest_write(control.COMMAND_CACHE, 2, 0, pc=0x080ED4A4)
    else:
        for pc in control.COMMAND_FOLLOWING_PCS[:-1]: command_step(fixture, pc)
        if failure == 'source_change': fixture['state']['slave'] = None
        with pytest.raises(Trap):
            command_step(fixture, control.COMMAND_FOLLOWING_PCS[-1], **({'cpsr': 0} if failure == 'flags' else {}))
    assert guard.sequence_pending and guard.unknown_byte_mask & 3 == 3


def test_optional_slave_callback_must_be_callable(fixture):
    with pytest.raises(ValueError, match='slave-argument callback'):
        control.OpaqueDSPDebugCache(fixture['image'], memory_read=fixture['read'],
            registers=fixture['regs'].__getitem__, known_apb_value=lambda: 0x40, known_slave_argument=0)


def test_command_descriptor_never_answers_polling_or_other_observer_sources(fixture):
    guard = expanded_fixture(fixture)
    complete(fixture)
    command_entry(fixture)
    for address, pc in ((control.COMMAND_ADDRESS, 0x080EBC20), (control.COMMAND_ADDRESS, 0x08197558),
                        (0x58000038, 0x080ED4A6), (0x58000172, 0x080ED5C8),
                        (0x80240004, 0x080ED5E6), (0x500000B0, 0x080EB408)):
        assert guard.read_override(address, 2, pc=pc, sp=fixture['sp']) is None
    assert not guard.snapshot()['sites'][1]['issued']
