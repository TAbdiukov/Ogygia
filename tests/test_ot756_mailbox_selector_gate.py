"""Controlled selector enqueue tail: synthetic task/queue, original native RMW.

The first012B RMW executes before the current task is declared. The selector
payload/allocated queue and outer returns are initialized controlled inputs.
Original B725DC gate/count fold, read/mask/store, flag, release and POP execute.
No complete selector function, DSP completion or startup screen is claimed.
"""
from copy import deepcopy

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756 import mailbox_selector_gate as gate
from phoneemu.errors import Trap
from phoneemu.savestates import export_context, load_state, save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_mailbox_control import seed as seed012b
from test_ot756_flash_execute import until

ADDRESS, READ, WRITE, POST, RETURN = 0x06004008, 0x03B725EE, 0x03B725F6, 0x03B725F8, 0x03B4D258
STACK, SIZE, ENTRY, S, TCB = 0x0314FA78, 0x3E8, 0x03CC6E75, 0x0314FDB8, 0x1AFC
K, META, END, FLAG = 0x03166B30, 0x03166E28, 0x03166E28, 0x03166B22
PAYLOAD = b'\x7C\x02\x06\xFF'


def architecture(m): return export_context(m.cpu.save(), m.cpu)


def original_record(m):
    return deepcopy({k:v for k,v in vars(m.board.interrupt_setup).items()
                     if k not in ('machine','firmware')})


def protected(m):
    return (architecture(m), original_record(m), m.read(S,0x68), m.read(K,6),
            m.read(META,0x12), m.read(FLAG,1), m.board.interrupts.snapshot(), m.device_transaction)


def enter(m):
    seed012b(m)
    until(m,0x03B726D0,quantum=1000)  # Actual original012B LDRH through STRH.
    assert m.board.interrupt_setup.mailbox_phase=='idle'
    assert m.board.dsp_mailbox.demand_word==0
    m.w32(0x2D30,TCB);m.write(0x2D35,b'\0')
    m.write(TCB,bytes(0x40));m.w32(TCB+0x18,STACK);m.w32(TCB+0x1C,SIZE)
    m.write(STACK,b'\xA5'*SIZE);m.w32(STACK,ENTRY)
    for offset,value in {4:S+0x20,8:2,0x1C:0x03B4D259,0x34:0x03B4D0B5,
                         0x4C:0x03B4D13F,0x5C:0x03CB1C03,0x64:0x1C5B3}.items():
        m.w32(S+offset,value)
    m.write(S+0x20,PAYLOAD)
    m.write(K+2,PAYLOAD)  # Explicit already-copied selector allocation; not a copied-code claim.
    for offset,value in ((0,K+6),(4,K),(8,K+6),(12,END)):m.w32(META+offset,value)
    m.write(META+16,b'\1\1')  # Original E0..EA must merge these into2,0.
    for register,value in ((0,0xA5A5A5A5),(1,0xB5B5B5B5),(2,0xC5C5C5C5),(3,0xD5D5D5D5),
                            (4,K+2),(5,META+8),(6,K+0x2C0),(7,K),(10,STACK),
                            (13,S),(14,0x50001)):
        m.cpu.set_reg(register,value)
    m.board.interrupts.depth=0
    m.cpu.branch(0x03B725DD);m.uc.reg_write(UC_ARM_REG_CPSR,0x33)
    return m


def completed(m,before):
    assert m.cpu.reg(13)==S+0x20 and m.cpu.reg(0)==0  # Native MOV0 then POP.
    assert m.board.interrupts.depth==0 and m.read(FLAG,1)==b'\x24'
    assert m.read(META+16,2)==b'\2\0'
    assert original_record(m)==before
    assert not any(k.startswith('mailbox_selector') for k in vars(m.board))


def test_original_gate_count_fold_stored_zero_rmw_flag_release_and_return(controlled_library):
    m=enter(controlled_library);before=original_record(m)
    until(m,READ,quantum=1000)
    assert m.board.interrupts.depth==1 and m.read(META+16,2)==b'\2\0'
    saved=protected(m);assert gate.read(m,ADDRESS,2)==0 and protected(m)==saved
    until(m,WRITE,quantum=1000)
    assert (m.cpu.reg(2),m.cpu.reg(3))==(0,0xFFFFFFFE)
    until(m,RETURN,quantum=1000)
    completed(m,before)


@pytest.mark.parametrize('boundary',(READ,READ+2,POST))
def test_actual_pre_read_post_read_post_store_archive_uses_existing_graph(
        controlled_library,tmp_path,boundary):
    m=enter(controlled_library);record=original_record(m)
    until(m,boundary,quantum=1000)
    if boundary==READ+2:assert m.cpu.reg(2)==0
    before=protected(m)
    path=tmp_path/'CONTROLLED-selector-existing4008-backing.ppst'
    save_state(m,path);restored=load_state(m,path)
    assert restored is not m and protected(restored)==before
    until(restored,RETURN,quantum=1000)
    completed(restored,record)
    assert protected(m)==before


@pytest.mark.parametrize('changed',('width','caller','payload','lease','active','mask'))
def test_selector_storage_ignores_callers_and_preserves_real_ownership(controlled_library,changed):
    m=enter(controlled_library)
    write=changed in ('lease','mask')
    until(m,WRITE if write else READ,quantum=1000)
    width=2
    if changed=='width':width=4
    elif changed=='caller':m.w32(S+0x1C,0x03B4D25B)
    elif changed=='payload':m.write(S+0x22,b'\7\xFF')
    elif changed=='lease':m.device_transaction=(object(),ADDRESS,ADDRESS+2)
    elif changed=='active':m.board.interrupt_setup.mailbox_owner={'foreign':True}
    else:m.cpu.set_reg(3,0)
    before=protected(m)
    if changed in ('width','lease','active'):
        with pytest.raises(Trap):
            if write:gate.write(m,ADDRESS,width,0)
            else:gate.read(m,ADDRESS,width)
    elif write:gate.write(m,ADDRESS,width,0)
    else:assert gate.read(m,ADDRESS,width)==0
    assert protected(m)==before


def test_selector_read_does_not_reopen_retired012b_frame_or_opaque_current_scratch(
        controlled_library,monkeypatch):
    m=enter(controlled_library);until(m,READ,quantum=1000)
    read=m.read
    forbidden=((S,S+4),(0x0314F558,0x0314F5C0),(0x1FFC,0x203C))
    def bounded(address,size):
        assert not any(address<end and start<address+size for start,end in forbidden)
        return read(address,size)
    with monkeypatch.context() as patch:
        patch.setattr(m,'read',bounded)
        assert gate.read(m,ADDRESS,2)==0
