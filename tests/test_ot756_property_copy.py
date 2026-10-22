"""Configured F804 input and bounded memory-import readthrough, not boot.

The whole original B5FC16 prefix computes its source address from original
material bytes. Tests stop after the copy, before the unrelated hash call.
"""
from copy import deepcopy
from dataclasses import replace
from types import SimpleNamespace

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756.property_word import ADDRESS, PropertyWordInput
from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from test_ot756_machine import firmware  # noqa: F401
from test_ot756_rom_library import (
    controlled_library, architectural_state, DESTINATION,
)  # noqa: F401
from test_ot756_rom_memory_general import abi
from test_ot756_flash_execute import until


FRAME, WORD = 0x51000, 0x2564


def configured(m, word=WORD):
    m.profile = replace(m.profile, virtual_property_word=word)
    return m


def capture(m):
    return (architectural_state(m), m.read(DESTINATION-8, 0x200),
            deepcopy(m.rom_library.summary()), list(m.board.transactions),
            m.flash.snapshot(), m.board.interrupts.snapshot(), m.pending,
            m.device_transaction, m.board.timers.elapsed_ticks, m.board.timers.epochs)


def native_prefix(m):
    # Original PUSH/SUB, byte loads/XOR, MOV count1, original BL and copied
    # veneer execute. Outer argument/stack inputs are controlled prerequisites.
    m.write(FRAME, b'G'*0x30)
    for register, value in ((0, 0x52000), (1, 7), (10, 0xDEAD),
                            (13, FRAME+0x30), (14, 0x50201)):
        m.cpu.set_reg(register, value)
    m.uc.reg_write(UC_ARM_REG_CPSR, 0x60000033)
    m.cpu.branch(0x03B5FC17)


@pytest.mark.parametrize('mode,thumb,depth', ((0x13, True, 0), (0x12, False, 2), (0x10, True, 3)))
def test_property_data_is_independent_of_caller_task_mode_and_gate(
        controlled_library, monkeypatch, mode, thumb, depth):
    m = configured(controlled_library)
    m.uc.reg_write(UC_ARM_REG_CPSR, 0xA0000000|mode|(0x20 if thumb else 0))
    for register, value in ((10, 0xDEAD), (13, 0x123), (14, 0x777), (15, 0x50300)):
        m.cpu.set_reg(register, value)
    m.board.interrupts.depth = depth
    before = capture(m)
    with monkeypatch.context() as patch:
        patch.setattr(m, 'read', lambda *args: pytest.fail('property input read caller or guest data'))
        assert m.board.property_word.read(ADDRESS, 2) == WORD
        assert m.board.property_word.read(ADDRESS, 2) == WORD
    assert capture(m) == before


def test_original_material_prefix_computes_f804_and_copies_exactly_one_bus_halfword(
        controlled_library, monkeypatch):
    m = configured(controlled_library)
    native_prefix(m)
    transaction_count = len(m.board.transactions)
    original = m.read(FRAME+0xB, 4)
    prepare, observed = m.rom_library.prepare, []

    def observe(address, width):
        if address != 0x10EA6:
            return prepare(address, width)
        before, transactions = architectural_state(m), list(m.board.transactions)
        packet = prepare(address, width)
        assert packet['input_word'] == WORD and list(m.board.transactions) == transactions
        assert architectural_state(m) == before
        assert (m.cpu.reg(13), m.cpu.reg(0), m.cpu.reg(1), m.cpu.reg(2), m.cpu.reg(14)) == (
            FRAME, FRAME+0xC, ADDRESS, 1, 0x03B5FC81)
        assert m.read(FRAME+0x18, 2) == bytes.fromhex('9c53')
        observed.append((before, packet))
        return packet  # The original Machine prepare/apply path owns completion.

    # An import owns its entry before later observer hooks. Observe both pure
    # preflight calls without adding a stop or changing pending/CPU state.
    with monkeypatch.context() as patch:
        patch.setattr(m.rom_library, 'prepare', observe)
        until(m, 0x03B5FC80, quantum=1000)
    assert len(observed) == 2 and observed[0] == observed[1]
    expected = deepcopy(observed[0][0]); expected['shared'][0] = 0; expected['pc'] = 0x03B5FC80
    assert architectural_state(m) == expected
    assert m.read(FRAME+0xB, 4) == original[:1]+WORD.to_bytes(2, 'little')+original[3:]
    assert len(m.board.transactions) == transaction_count+1
    assert (m.board.transactions[-1]['operation'], m.board.transactions[-1]['address'],
            m.board.transactions[-1]['width']) == ('read', ADDRESS, 2)
    assert 'input_word' not in m.rom_library.history[-1]
    assert m.rom_library.history[-1]['source'] == ADDRESS
    m.rom_library.validate_state()


@pytest.mark.parametrize('operation,source,count', (
    ('copy8', ADDRESS, 2), ('move16', ADDRESS, 2), ('move16', ADDRESS+2, 1),
    ('move16', ADDRESS-2, 1), ('move16', ADDRESS+1, 1),
))
def test_unknown_width_or_mmio_extent_is_an_atomic_rejection(controlled_library, operation, source, count):
    m = configured(controlled_library)
    site = abi(m, operation, source=source, count=count)
    before = capture(m)
    with pytest.raises(Trap): m.rom_library.prepare(site, 2)
    assert capture(m) == before


@pytest.mark.parametrize('changed', ('value', 'disabled', 'endpoint', 'remap', 'lease', 'pending',
                                    'word', 'extra', 'cpu'))
def test_prepared_input_is_bound_and_all_reproof_precedes_bus_or_ram_effects(controlled_library, changed):
    m = configured(controlled_library)
    site = abi(m, 'move16', source=ADDRESS, count=1)
    packet = m.rom_library.prepare(site, 2)
    if changed == 'value': m.profile = replace(m.profile, virtual_property_word=WORD+1)
    elif changed == 'disabled': m.profile = replace(m.profile, virtual_property_word=None)
    elif changed == 'endpoint': m.board.property_word = SimpleNamespace(machine=m)
    elif changed == 'remap': m.remapped = False
    elif changed == 'lease': m.device_transaction = (m.board, ADDRESS, ADDRESS+2)
    elif changed == 'pending': m.pending = ('stop', 'other-assist')
    elif changed == 'word': packet['input_word'] = WORD+1
    elif changed == 'extra': packet['other'] = 0
    else: m.cpu.set_reg(0, DESTINATION+2)
    before = capture(m)
    with pytest.raises(Trap): m.rom_library.apply(packet)
    assert capture(m) == before


@pytest.mark.parametrize('value', (0, 1))
def test_boolean_prepared_word_cannot_alias_bound_integer(controlled_library, value):
    m = configured(controlled_library, value)
    site = abi(m, 'move16', source=ADDRESS, count=1)
    packet = m.rom_library.prepare(site, 2); packet['input_word'] = bool(value)
    before = capture(m)
    with pytest.raises(Trap): m.rom_library.apply(packet)
    assert capture(m) == before


def test_only_completion_reads_the_owned_endpoint_and_never_raw_mmio_backing(controlled_library, monkeypatch):
    m = configured(controlled_library)
    site = abi(m, 'move16', source=ADDRESS, count=1)
    read = m.read
    def backing(address, size):
        assert not (address < ADDRESS+2 and ADDRESS < address+size), 'read raw MMIO backing'
        return read(address, size)
    with monkeypatch.context() as patch:
        patch.setattr(m, 'read', backing)
        before = list(m.board.transactions)
        packet = m.rom_library.prepare(site, 2)
        assert list(m.board.transactions) == before
        m.rom_library.apply(packet)
    assert m.read(DESTINATION, 2) == WORD.to_bytes(2, 'little')
    assert len(m.board.transactions) == len(before)+1


def test_zero_count_with_disabled_input_is_still_a_no_access_abi_return(controlled_library):
    m = configured(controlled_library, None)
    site = abi(m, 'move16', source=ADDRESS, destination=0xFFFFFFFF, count=0)
    transactions = list(m.board.transactions)
    packet = m.rom_library.prepare(site, 2)
    assert 'input_word' not in packet
    m.rom_library.apply(packet)
    assert list(m.board.transactions) == transactions and m.rom_library.bytes_written == 0


@pytest.mark.parametrize('boundary', (0x03B5FC7C, 0x03B5FC80))
def test_native_prefix_archive_replacement_continues_original_copy_without_cpu_repair(
        controlled_library, tmp_path, boundary):
    m = configured(controlled_library)
    native_prefix(m); until(m, boundary, quantum=1000)
    path = tmp_path/'f804-prefix.ppst'
    before, frame = capture(m), m.read(FRAME, 0x30)
    save_state(m, path)
    replacement = load_state(m, path)
    assert replacement is not m and capture(replacement) == before
    if boundary != 0x03B5FC80: until(replacement, 0x03B5FC80, quantum=1000)
    assert replacement.read(FRAME+0xC, 2) == WORD.to_bytes(2, 'little')
    assert capture(m) == before and m.read(FRAME, 0x30) == frame
