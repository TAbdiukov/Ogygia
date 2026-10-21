"""Controlled task5001 NOR-reader fragment; no whole-task or reset claim.

Declared task/outer trampoline, output storage and selector82 are explicit
prerequisites. Original D0610E constructs four saved returns through D060C4,
D36A32 and D47E18; native prefix/copy/return stops before D060D6 formatting.
The eight virtual bytes are test data, not recovered chip identity.
"""
from copy import deepcopy
from dataclasses import replace

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR, UC_ARM_REG_CP_REG

from ot756 import nor_property as prop
from phoneemu.errors import Trap
from phoneemu.savestates import CP15, export_context, load_state, save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_flash_execute import until


STACK, SIZE, ENTRY, TCB = 0x031524A8, 0x2710, 0x03CF05EB, 0x22BC
P, H, OUTPUT = 0x03154A78, 0x03154AAC, 0x50000
SITE, RETURN, STOP = 0x03B4D664, 0x03D47E22, 0x03D060D6
WIRE = '0123456789abcdef'
WORDS = {0x14:0x03D36A3B, 0x1C:0x03D060D7,
         0x4C:0x03D06163, 0x5C:0x03D06BA7}


def architecture(m):
    state = export_context(m.cpu.save())
    state['cp15'] = {name:m.uc.reg_read(UC_ARM_REG_CP_REG, reg)
                     for name, reg in CP15.items()}
    return state


def protected(m):
    return (architecture(m), m.read(STACK, SIZE), m.read(TCB, 0x40),
            m.read(OUTPUT-4, 0x28), deepcopy(m.board.interrupts.snapshot()),
            m.board.timers.elapsed_ticks, m.board.timers.epochs,
            m.flash.snapshot(), m.device_transaction, m.pending,
            m.nor_property.calls, deepcopy(m.nor_property.history),
            deepcopy(m.rom_library.summary()))


def fragment(m, flags=0xF0000033):
    m.profile = replace(m.profile, virtual_nor_property=WIRE)
    m.nor_property = prop.NorPropertyService(m)
    m.write(TCB, bytes(0x40)); m.w32(TCB+0x18, STACK); m.w32(TCB+0x1C, SIZE)
    for address, word in ((0x660,0x1A3C),(0x664,50),(0x668,0x40),(0x2D30,TCB)):
        m.w32(address, word)
    m.write(STACK, b'\xA5'*SIZE); m.w32(STACK, ENTRY)
    m.w32(STACK+SIZE-0xC, 0x03B80EF3)
    m.write(OUTPUT-4, b'\xC9'*0x28)
    m.write(0x2D35, b'\0'); m.board.interrupts.depth = 0
    for register, word in ((0,0x10203040),(1,0x82),(2,OUTPUT),(3,0x55667788),
            (4,0x11223344),(5,0x22334455),(6,0x76543210),(7,0xABCDEF01),
            (10,STACK),(13,P+0x60),(14,0x03D06BA7)):
        m.cpu.set_reg(register, word)
    m.cpu.branch(0x03D0610F); m.uc.reg_write(UC_ARM_REG_CPSR, flags)
    return m


def before_entry(m):
    # The entry HLE precedes later observers. Execute its original caller BL
    # through the public one-instruction opportunity; no PC/register repair.
    until(m, 0x03D47E1E, quantum=1000)
    assert m.run(1, quantum=1) == 'budget_exhausted'
    assert m.cpu.reg(15) == SITE and m.pending is None and m.nor_property.calls == 0
    assert m.cpu.reg(13) == P and m.cpu.reg(4) == H
    assert all(m.u32(P+offset) == word for offset, word in WORDS.items())


def finish(m):
    until(m, STOP, quantum=1000)
    assert m.read(H, 9) == b'\x08' + bytes.fromhex(WIRE)
    assert (m.cpu.reg(0),m.cpu.reg(4),m.cpu.reg(13),m.cpu.reg(15)) == (1,OUTPUT,P+0x20,STOP)
    assert m.cpu.reg(6) == 0x76543210 and m.board.interrupts.depth == 0
    assert m.read(OUTPUT-4, 0x28) == b'\xC9'*0x28  # Formatting has not run.
    assert m.nor_property.calls == m.rom_library.calls == 1
    assert m.nor_property.history[-1]['material'] == H
    record = m.rom_library.history[-1]
    assert (record['operation'],record['destination'],record['source'],record['count'],record['caller']) == (
        'copy8',H+1,P,8,0x03D47E2C)


@pytest.mark.parametrize('flags', (0x33,0xF0000033))
def test_original_task5001_caller_builds_frame_then_native_prefix_copy_and_return(controlled_library, flags):
    m = fragment(controlled_library, flags); before_entry(m)
    scratch_tail = m.read(P+8, 8); flash = m.flash.snapshot()
    until(m, 0x03D47E2A, quantum=1000)
    assert m.read(P, 8) == bytes.fromhex(WIRE) and m.read(P+8, 8) == scratch_tail
    assert (m.cpu.reg(0),m.cpu.reg(2),m.cpu.cpsr) == (H+1,8,0x33)
    finish(m)
    after = m.flash.snapshot(); flash.pop('elapsed_ticks'); after.pop('elapsed_ticks')
    assert after == flash


@pytest.mark.parametrize('boundary', (SITE,RETURN))
def test_native_before_after_entry_archives_resume_returned_replacement(controlled_library,tmp_path,boundary):
    m = fragment(controlled_library); before_entry(m)
    if boundary == RETURN:
        until(m, RETURN, quantum=1000)
    old = m; before = protected(old); path = tmp_path/'CONTROLLED-task5001-nor.ppst'
    save_state(old, path); m = load_state(old, path)
    assert m is not old and protected(m) == protected(old) == before
    finish(m)
    assert protected(old) == before


@pytest.mark.parametrize('changed', ('old-entry','old-material-offset','return-chain','outer-trampoline'))
def test_task5001_ancestry_and_output_offsets_do_not_restrict_general_query(controlled_library,changed):
    m = fragment(controlled_library); before_entry(m)
    if changed == 'old-entry': m.w32(STACK, 0x03CD66DB)
    elif changed == 'old-material-offset': m.cpu.set_reg(4, P+0x40)
    elif changed == 'return-chain': m.w32(P+0x4C, 0x03D06165)
    else: m.w32(STACK+SIZE-0xC, 0x03B80EF1)
    before = protected(m)
    packet=m.nor_property.prepare(SITE,2)
    assert protected(m)==before
    m.nor_property.finish(packet)
    expected=deepcopy(before[0]);expected['shared'][0]=16;expected['pc']=RETURN
    assert architecture(m)==expected and m.read(P,8)==bytes.fromhex(WIRE)
    assert m.read(P+8,0x58)==before[1][P+8-STACK:P+0x60-STACK]
    assert m.board.interrupts.depth==0


def test_5001_entry_does_not_read_opaque_saved_registers_scratch_tail_or_1002_globals(controlled_library,monkeypatch):
    m = fragment(controlled_library); before_entry(m)
    # Saved inner R4/P10 is an actual opaque output pointer, not a zero field.
    assert m.u32(P+0x10) == OUTPUT and m.cpu.reg(6) != 0
    allowed = {P+offset+byte for offset in WORDS for byte in range(4)}
    read = m.read; cpu = architecture(m); tail = m.read(P+8,0x58)
    def checked(address,size):
        if address < P+0x60 and P < address+size:
            assert all(byte in allowed for byte in range(address,address+size)), 'opaque/future stack read'
        assert not (address < 0x32F44 and 0x32E40 < address+size), 'task1002 globals read'
        return read(address,size)
    with monkeypatch.context() as patch:
        patch.setattr(m, 'read', checked)
        m.nor_property.finish(m.nor_property.prepare(SITE, 2))
    expected = deepcopy(cpu); expected['shared'][0] = 16; expected['pc'] = RETURN
    assert architecture(m) == expected and m.read(P+8,0x58) == tail
    finish(m)


def test_retired_task5001_scalar_history_does_not_reopen_stack_or_tcb(controlled_library,monkeypatch):
    m = fragment(controlled_library); finish(m)
    m.write(STACK, b'R'*SIZE); m.write(TCB, b'R'*0x40); m.w32(0x2D30, 0)
    with monkeypatch.context() as patch:
        patch.setattr(m, 'read', lambda *args:pytest.fail('retired task5001 RAM/code reopened'))
        m.nor_property.validate_state()
        assert m.nor_property.summary()['calls'] == 1
