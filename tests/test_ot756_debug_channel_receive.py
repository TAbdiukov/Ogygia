"""Controlled native receive logger; no native queue-dequeue or boot claim.

The real initializer establishes channel/filter/lock. The declared task,
outer ancestry, received 16/20-byte packet and already-produced receive local
are explicit prerequisites. Original CEEFA8/FC95EE/FC9522 frame and transmit,
then native receive-wrapper LDR/POP returns the same packet to CF0714.
"""
from copy import deepcopy

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR, UC_ARM_REG_CP_REG

from ot756 import debug_channel as debug
from phoneemu.errors import Trap
from phoneemu.savestates import CP15, export_context, load_state, save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_debug_channel import initializer, pre_mcr
from test_ot756_debug_channel_stream import wire
from test_ot756_flash_execute import until


STACK,SIZE,ENTRY,TCB=0x031524A8,0x2710,0x03CF05EB,0x22BC
S,BUFFER,RETURN=STACK+SIZE-0x60,0x03003538,0x03CF0714


def architecture(m):
    result=export_context(m.cpu.save())
    result['cp15']={name:m.uc.reg_read(UC_ARM_REG_CP_REG,reg) for name,reg in CP15.items()}
    return result


def protected(m,total):
    return (architecture(m),m.read(STACK,SIZE),m.read(BUFFER,total),
            m.read(0x5640,0x24),deepcopy(m.board.interrupts.snapshot()),
            m.board.timers.elapsed_ticks,m.board.timers.epochs,m.device_transaction)


def receiver(m,total=20):
    initializer(m)
    assert m.u32(0x03B841CC+0x5A*4)==0x5002
    m.write(0x03149CE8+0x5A*0x14,b'\1')
    until(m,0x03FC9602,quantum=1000)
    assert m.read(0x5642,2)==b'\x5A\0'
    m.w32(0x2D30,TCB);m.w32(TCB+0x18,STACK);m.w32(TCB+0x1C,SIZE)
    m.write(STACK,b'\xA5'*SIZE);m.w32(STACK,ENTRY)
    # The receive result is local+4 in CEEF8A, written by native 1B91A.
    # Do not forge a live dequeue or derive ownership from saved R1 at S28.
    for offset,value in ((0x28,0x033BB801),(0x2C,BUFFER),(0x34,0x03CF0715),
            (0x44,0x03CF05C5),(0x4C,0x03CF068D),(0x54,0x03B80EF3)):
        m.w32(S+offset,value)
    data=bytearray((0x80,0x10,0xFF,0,0x7F,0x11,20,0,
                    0xFF,0xFF,0x5A,0,0xE1,0x17,2,3,0x10,5,6,7))[:total]
    data[6]=total
    m.write(BUFFER,data)
    for register,value in ((0,0xBAD00000),(3,0xA5A5A5A5),(4,0xBAD00004),
            (5,0xBAD00005),(6,0xBAD00006),(7,0xBAD00007),(10,STACK),
            (13,S+0x28),(14,0x03CF0715)):
        m.cpu.set_reg(register,value)
    m.cpu.branch(0x03CEEFA9);m.uc.reg_write(UC_ARM_REG_CPSR,0x33)
    return m


def finish(m):
    # At most20 payload bytes + two extra escapes + two framing writes =24
    # stopped assists. Both observed lengths retain room for native BXLR/POP.
    until(m,RETURN,budget=28,quantum=1000)


@pytest.mark.parametrize('total',(16,20))
def test_original_receive_filter_and_stream_transmit_without_guest_mutation(
        controlled_library,monkeypatch,total):
    m=receiver(controlled_library,total);data=m.read(BUFFER,total);words=[];callers=[]
    apply=debug.apply
    def checked_apply(machine,lease):
        before=architecture(machine),machine.read(S,0x60),machine.read(BUFFER,total)
        apply(machine,lease)
        expected=deepcopy(before[0]);expected['pc']=debug.SITE+4
        assert (architecture(machine),machine.read(S,0x60),machine.read(BUFFER,total))==(expected,*before[1:])
        callers.append(lease['registers'][14])
    def trace(category,event,**fields):
        if category=='debug_channel':words.append(fields['word'])
    with monkeypatch.context() as patch:
        patch.setattr(debug,'apply',checked_apply);patch.setattr(m,'trace',trace)
        finish(m)
    assert words==wire(data) and len(words)==total+2+data.count(0x10)
    assert set(callers)=={0x03FC9543,0x03FC9551,0x03FC9577,0x03FC9585,0x03FC959B}
    assert m.cpu.reg(0)==BUFFER and m.cpu.reg(13)==S+0x38
    assert m.read(BUFFER,total)==data and m.board.interrupts.depth==0
    assert m.read(0x5640,1)==b'\1' and m.u32(0x5660)==1


@pytest.mark.parametrize('total',(16,20))
@pytest.mark.parametrize('call,post',((0x03FC953E,False),(0x03FC953E,True),
                                    (0x03FC9596,False),(0x03FC9596,True)))
def test_receive_actual_pre_post_mcr_archives_continue_returned_replacement(
        controlled_library,tmp_path,call,post,total):
    m=pre_mcr(receiver(controlled_library,total),call)
    if post:
        assert m.run(1,quantum=1)=='budget_exhausted' and m.cpu.reg(15)==debug.SITE+4
    old=m;before=protected(old,total)
    path=tmp_path/f'CONTROLLED-DCC-receive-{call:x}-{post}.ppst'
    save_state(old,path);m=load_state(old,path)
    assert m is not old and protected(m,total)==before
    finish(m)
    assert m.read(BUFFER,total)==before[2] and m.cpu.reg(13)==S+0x38
    assert protected(old,total)==before


@pytest.mark.parametrize('total',(16,20))
@pytest.mark.parametrize('call',(0x03FC9596,0x03FC9572))
def test_receive_hardware_write_reads_no_packet_local_or_current_byte(
        controlled_library,monkeypatch,call,total):
    m=pre_mcr(receiver(controlled_library,total),call);read=m.read;before=protected(m,total)
    def code_only(address,count):
        assert 0x03800000<=address<address+count<=0x04000000
        return read(address,count)
    def no_data_word(address):raise AssertionError('Hardware write must not read receive data')
    with monkeypatch.context() as patch:
        patch.setattr(m,'read',code_only);patch.setattr(m,'u32',no_data_word)
        debug.apply(m,debug.prepare(m,debug.SITE,4))
    expected=deepcopy(before[0]);expected['pc']=debug.SITE+4
    assert protected(m,total)==(expected,*before[1:])


@pytest.mark.parametrize('total',(16,20))
@pytest.mark.parametrize('changed',('remaining','next-byte','parent','filter',
                                    'length','receive-local','value','receive-code'))
def test_hardware_write_is_independent_of_already_executed_receive_context(controlled_library,changed,total):
    m=pre_mcr(receiver(controlled_library,total),0x03FC9596)
    if changed=='remaining':m.cpu.set_reg(4,0)
    elif changed=='next-byte':m.cpu.set_reg(6,m.cpu.reg(6)+1)
    elif changed=='parent':m.w32(S+0x14,0x03FC95E7)
    elif changed=='filter':m.write(BUFFER+0xA,b'\xBC\x0A')
    elif changed=='length':m.write(BUFFER+6,b'\x0C\0')
    elif changed=='receive-local':m.w32(S+0x2C,BUFFER+4)
    elif changed=='value':m.cpu.set_reg(0,0x80)
    else:m.write(0x03CEEF92,b'\0'*4)
    before=protected(m,total)
    # Only the entered hardware MCR is applied, not the now-mutated native
    # filtering/dequeue/count path. Original positives above retain that proof.
    debug.apply(m,debug.prepare(m,debug.SITE,4))
    expected=deepcopy(before[0]);expected['pc']=debug.SITE+4
    assert protected(m,total)==(expected,*before[1:])
