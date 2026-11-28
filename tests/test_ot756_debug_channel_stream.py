"""Controlled native sender/CP14 stream; no task5001 boot/allocation claim.

The existing original initializer sets the channel/filter/lock from one active
synthetic native configuration record. The task/outer caller, live allocation
result and 16-byte packet are explicit inputs. Original FC95A2 and FC9522
select, frame, sign-extend, escape and transmit; the model only drains MCR.
"""
from copy import deepcopy

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756 import debug_channel as debug
from phoneemu.errors import Trap
from phoneemu.savestates import export_context, load_state, save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_debug_channel import initializer, pre_mcr
from test_ot756_flash_execute import until


STACK,SIZE,ENTRY,TCB=0x031524A8,0x2710,0x03CF05EB,0x22BC
S,BUFFER=STACK+SIZE-0xF8,0x03002BD4


def architecture(m): return export_context(m.cpu.save())


def protected(m):
    return (architecture(m),m.read(STACK,SIZE),m.read(BUFFER,16),
            m.read(0x5640,0x24),deepcopy(m.board.interrupts.snapshot()),
            m.board.timers.elapsed_ticks,m.board.timers.epochs,m.device_transaction)


def sender(m):
    initializer(m)
    # Immutable selector5002 is native configuration index5A. Activate its
    # real input record before the original initializer computes filter5A.
    assert m.u32(0x03B841CC+0x5A*4)==0x5002
    m.write(0x03149CE8+0x5A*0x14,b'\1')
    until(m,0x03FC9602,quantum=1000)
    assert m.read(0x5642,2)==b'\x5A\0'
    m.w32(0x2D30,TCB);m.w32(TCB+0x18,STACK);m.w32(TCB+0x1C,SIZE)
    m.write(STACK,b'\xA5'*SIZE);m.w32(STACK,ENTRY)
    # CEF000's already-produced allocation result and caller ancestry are
    # synthetic prerequisites; no allocator return is substituted in flight.
    for offset,value in ((0x28,BUFFER),(0x4C,0x03CEAC63),(0xEC,0x03B80EF3)):
        m.w32(S+offset,value)
    data=bytearray((0x80,0x10,0xFF,0,0x7F,0x11,0x10,0,0x5A,0,0xE1,0x17,2,3,4,5))
    m.write(BUFFER,data)
    for register,value in ((0,BUFFER),(3,0xA5A5A5A5),(4,0xBAD00004),
            (5,0xBAD00005),(6,0xBAD00006),(7,0xBAD00007),(10,STACK),
            (13,S+0x28),(14,0x03CEF073)):
        m.cpu.set_reg(register,value)
    m.cpu.branch(0x03FC95A3);m.uc.reg_write(UC_ARM_REG_CPSR,0x33)
    return m


def wire(data):
    result=[0x10,0x11]
    for byte in data:
        result.extend((0x10,0x10) if byte==0x10 else (byte if byte<0x80 else byte|0xFFFFFF00,))
    return result


def test_original_sender_emits_framing_signed_data_and_escaped10_without_guest_mutation(
        controlled_library,monkeypatch):
    m=sender(controlled_library);packet=m.read(BUFFER,16);words=[];applications=[]
    apply=debug.apply
    def checked_apply(machine,lease):
        before=architecture(machine),machine.read(S,0xF8),machine.read(BUFFER,16)
        apply(machine,lease)
        expected=deepcopy(before[0]);expected['pc']=debug.SITE+4
        assert (architecture(machine),machine.read(S,0xF8),machine.read(BUFFER,16))==(expected,*before[1:])
        applications.append(lease['registers'][14])
    def trace(category,event,**fields):
        if category=='debug_channel':words.append(fields['word'])
    with monkeypatch.context() as patch:
        patch.setattr(debug,'apply',checked_apply);patch.setattr(m,'trace',trace)
        # Twenty MCR assists each finish an opportunity. Leave bounded work
        # for the final original BXLR/POP after the twentieth write.
        until(m,0x03CEF072,budget=24,quantum=1000)
    assert words==wire(packet)
    assert {0x03FC9543,0x03FC9551,0x03FC9577,0x03FC9585,0x03FC959B}<=set(applications)
    assert m.read(BUFFER,16)==packet and m.cpu.reg(13)==S+0x28
    assert m.board.interrupts.depth==0 and m.read(0x5640,1)==b'\1'
    assert m.u32(0x5660)==1


def test_console_forwards_original_marker_and_unescapes_one_log_record(
        controlled_library, monkeypatch, tmp_path, capsys):
    from ot756.debug_log import DebugLogTrace

    trace = DebugLogTrace(tmp_path, 'mmio')
    monkeypatch.setattr(controlled_library, 'trace', trace)
    try:
        machine = sender(controlled_library)
        packet = machine.read(BUFFER, 16)
        until(machine, 0x03CEF072, budget=24, quantum=1000)
        live = capsys.readouterr()
        lines = [line for line in live.err.splitlines() if line.startswith('[ot756-dcc]')]
        assert len(lines) == 2 and lines[0] == '[ot756-dcc] MAYO'
        assert lines[1].startswith('[ot756-dcc] type=0x11 ' + packet.hex(' ').upper())
        assert '[ot756-dcc]' not in live.out
    finally:
        trace.close()
    assert 'debug_channel' not in (tmp_path / 'trace.jsonl').read_text(encoding='utf-8')


@pytest.mark.parametrize('call,post',((0x03FC953E,False),(0x03FC953E,True),
                                    (0x03FC9596,False),(0x03FC9596,True)))
def test_stream_actual_pre_post_mcr_archives_continue_the_returned_machine(
        controlled_library,tmp_path,call,post):
    m=pre_mcr(sender(controlled_library),call)
    if post:
        assert m.run(1,quantum=1)=='budget_exhausted' and m.cpu.reg(15)==debug.SITE+4
    old=m;before=protected(old)
    path=tmp_path/f'CONTROLLED-DCC-stream-{call:x}-{post}.ppst'
    save_state(old,path);m=load_state(old,path)
    assert m is not old and protected(m)==before
    until(m,0x03CEF072,budget=24,quantum=1000)
    assert m.read(BUFFER,16)==before[2] and m.cpu.reg(13)==S+0x28
    assert protected(old)==before


@pytest.mark.parametrize('call',(0x03FC9596,0x03FC9572))
def test_sender_hardware_write_reads_no_packet_frame_or_current_byte(controlled_library,monkeypatch,call):
    m=pre_mcr(sender(controlled_library),call);read=m.read;before=protected(m)
    def code_only(address,count):
        assert 0x03800000<=address<address+count<=0x04000000
        return read(address,count)
    def no_data_word(address):raise AssertionError('Hardware write must not read sender data')
    with monkeypatch.context() as patch:
        patch.setattr(m,'read',code_only);patch.setattr(m,'u32',no_data_word)
        debug.apply(m,debug.prepare(m,debug.SITE,4))
    expected=deepcopy(before[0]);expected['pc']=debug.SITE+4
    assert protected(m)==(expected,*before[1:])


@pytest.mark.parametrize('changed',('remaining','next-byte','parent','filter','length','allocation-local','value','code'))
def test_hardware_write_is_independent_of_already_executed_sender_context(controlled_library,changed):
    m=pre_mcr(sender(controlled_library),0x03FC9596)
    if changed=='remaining':m.cpu.set_reg(4,0)
    elif changed=='next-byte':m.cpu.set_reg(6,m.cpu.reg(6)+1)
    elif changed=='parent':m.w32(S+0x14,0x03FC9633)
    elif changed=='filter':m.write(BUFFER+8,b'\xBC\x0A')
    elif changed=='length':m.write(BUFFER+6,b'\x14\0')
    elif changed=='allocation-local':m.w32(S+0x28,BUFFER+4)
    elif changed=='value':m.cpu.set_reg(0,0x80)  # The hardware consumes an opaque32-bit word.
    else:m.write(0x03CEF06E,b'\0'*4)
    before=protected(m)
    # This unit applies only the MCR. It does not resume a mutated native caller
    # or claim that its filter, count, allocator or signed-byte logic succeeded.
    debug.apply(m,debug.prepare(m,debug.SITE,4))
    expected=deepcopy(before[0]);expected['pc']=debug.SITE+4
    assert protected(m)==(expected,*before[1:])
