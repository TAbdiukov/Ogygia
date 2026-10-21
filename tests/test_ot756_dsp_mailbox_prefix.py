"""Original committed-prefix/0243 fragments with controlled outer entries.

The original gain caller reserves a second packet. A separate declared IRQ
services the committed prefix; natural preemption/reserved-copy resumption is
not claimed. Separate original bool callers execute their packet/return/TX.
No received bytes, callback results or queue counters are supplied.
"""
import pytest

from phoneemu.errors import Trap
from phoneemu.savestates import load_state,save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_channel_config import channel  # noqa:F401
from test_ot756_dsp_mailbox_parameter_tx import (task_entry,irq_entry,old_records,
    assert_old_records,END,RING,META,STATE,READ,WRITE,POST,CONTROL,service,complete)
from test_ot756_dsp_mailbox_shadow_tx import gain_enqueue,gain_service,gain_complete,RESOURCE
from test_ot756_dsp_mailbox_second_transaction import protected,architecture,STACK,SIZE
from test_ot756_flash_execute import until

Q=END-0x1B0
STATUS=0x0600400C


def reserve(m):
    m,prior=gain_enqueue(m)
    # Continuous native F6/parent ->0243 reservation; C2 precedes its copy.
    until(m,0x03B725C2,budget=40,quantum=1000)
    sp=m.cpu.reg(13)
    assert m.read(sp+0x20,4)==bytes.fromhex('430200e1')
    assert m.u32(sp+8)==2 and m.u32(sp+0x1C)==0x03B2BE79
    assert tuple(m.u32(META+o) for o in (0,4,8,12))==(RING+0x1C,RING+0x16,RING+0x20,META)
    assert m.read(META+16,2)==b'\1\0'
    assert m.board.dsp_mailbox.ready_generation==5 and m.board.dsp_mailbox.ready_event is not None
    assert m.board.interrupts.depth==0
    return m,prior


def finish_prefix(m,prior):
    gain_complete(m,prior)
    assert tuple(m.u32(META+o) for o in (0,8,12))==(RING+0x1C,RING+0x20,META)
    assert m.u32(META+4)==RING+0x1C  # Native consumer advances committed bytes only.


def test_native_reservation_tail_is_never_read_or_published(channel,monkeypatch):
    m,prior=gain_enqueue(channel);tail=(RING+0x1C,RING+0x20)
    before=m.read(tail[0],4);original=m.read
    def read(a,n):
        assert not (a<tail[1] and tail[0]<a+n)
        return original(a,n)
    with monkeypatch.context() as patch:
        patch.setattr(m,'read',read)
        until(m,0x03B725C2,budget=40,quantum=1000)
        assert m.board.dsp_mailbox.ready_event is not None
        irq_entry(m);finish_prefix(m,prior)
    assert m.read(tail[0],4)==before
    assert m.board.dsp_mailbox.history[-1]['packet']==(0x035E,0x0300,0xD0)


@pytest.mark.parametrize('stage',('first-pre','first-bank-post','ack-post'))
def test_reserved_prefix_archives_resume_returned_irq_replacement(channel,tmp_path,stage):
    m,prior=reserve(channel);irq_entry(m)
    until(m,{'first-pre':0x16BD8,'first-bank-post':0x03B5D200,'ack-post':0x16BF0}[stage],budget=40,quantum=1000)
    old=m;before=protected(m);path=tmp_path/f'CONTROLLED-prefix-{stage}.ppst'
    save_state(old,path);m=load_state(old,path)
    assert m is not old and protected(m)==protected(old)==before
    finish_prefix(m,prior);assert protected(old)==before


@pytest.mark.parametrize('changed',('prefix','committed-end','writer-odd','writer-limit','commands'))
def test_tx_capacity_does_not_interpret_native_queue_fields(channel,changed):
    m,_=reserve(channel);irq_entry(m);until(m,0x16BD8,quantum=1000)
    if changed=='prefix':m.write(RING+0x16,b'\x5F')
    elif changed=='committed-end':m.w32(META,RING+0x1E)
    elif changed=='writer-odd':m.w32(META+8,RING+0x1D)
    elif changed=='writer-limit':m.w32(META+8,META)
    else:m.write(META+16,b'\2')
    # Source0 owns the actual IRQ handler; software cursor and payload values
    # are not permissions for the understood hardware TX-capacity status.
    before=architecture(m),m.read(STACK,SIZE),m.read(RING,META+0x12-RING)
    box_before=m.board.dsp_mailbox.summary()
    assert m.board.read(STATUS,2)==1
    assert m.board.source0_timer.phase=='ack-pending'
    assert m.board.dsp_mailbox.summary()==box_before
    assert (architecture(m),m.read(STACK,SIZE),m.read(RING,META+0x12-RING))==before


def completed_gain(m):
    m,prior=gain_enqueue(m);gain_service(m);gain_complete(m,prior)
    return m


def bool_enqueue(m,mode,*,boundary=WRITE):
    prior=old_records(m);generation=m.board.dsp_mailbox.ready_generation+1
    m.write(0x2D35,b'\0')  # Separate ordinary fragment, not an IRQ return.
    if mode:
        assert m.read(RESOURCE+7,1)==b'\0'
        task_entry(m,0x03B27BF4,((4,RESOURCE+7),(7,0)),sp=Q+0x38)
    else:
        assert m.read(0x031639CE,1)==b'\1'  # Prior native mode1 return wrote this.
        task_entry(m,0x03B285B8,sp=Q+0x38)  # MOV18/MVN=-25, mode0/BL.
    until(m,boundary,budget=40,quantum=1000)
    packet=(0x0243,0xE100 if mode else 0xE0E7)
    assert m.cpu.reg(13)==Q and m.read(Q+0x20,4)==b''.join(v.to_bytes(2,'little') for v in packet)
    assert m.u32(Q+8)==2 and m.u32(Q+0xC)==mode
    assert m.u32(Q+0x1C)==0x03B2BE79 and m.u32(Q+0x24)==0x03B27B8F
    assert m.u32(Q+0x34)==(0x03B27BFD if mode else 0x03B285C3)
    source=RING+(0x1C if generation==6 else 0x20)
    assert m.read(source,4)==m.read(Q+0x20,4)
    return m,prior,packet


def bool_service(m,mode,boundary=0x16BF0):
    until(m,POST,budget=30,quantum=1000)
    until(m,0x03B27BFC if mode else 0x03B285C2,budget=40,quantum=1000)
    assert m.read(0x031639CE,1)==bytes((mode,)) and m.board.interrupts.depth==0
    irq_entry(m);until(m,boundary,budget=40,quantum=1000)


def bool_complete(m,prior,packet,generation):
    until(m,0x16BF0,budget=40,quantum=1000)
    b=m.board.dsp_mailbox;s=m.board.source0_timer
    assert (b.ready_serviced,b.published,b.sequence,b.rx_serviced)==(generation,generation+1,generation+3,2)
    assert b.history[-1]['packet']==b.ready_history[-1]['packet']==packet
    assert (b.header,b.control)==((2<<8)|(generation+2),0x0101)
    assert m.u32(0x03166AE0)==0  # Original parser default, not a completion/event.
    assert s.phase=='idle' and s.mailbox_acknowledged_generation==generation
    assert_old_records(m,prior);until(m,0x214,budget=30,quantum=1000)
    b.validate_state();s.validate_state()


def test_original_bool_enable_disable_then035e_uses_retained_packet_lengths(channel):
    m=completed_gain(channel)
    for mode,generation in ((1,6),(0,7)):
        m,prior,packet=bool_enqueue(m,mode);bool_service(m,mode);bool_complete(m,prior,packet,generation)
    prior=old_records(m)
    m.write(0x2D35,b'\0');m.write(STATE+0x2B,b'\1');m.write(STATE+0x2E,b'\1');m.w32(STATE+4,3)
    task_entry(m,0x03B27DBE,((0,4),),sp=Q+0x60,lr=0x03B27F39)
    until(m,WRITE,budget=40,quantum=1000)
    assert m.cpu.reg(4)==RING+0x24 and m.read(RING+0x24,6)==bytes.fromhex('5e0304030000')
    service(m,s=Q);complete(m,prior,generation=8,pair=0x0304)


@pytest.mark.parametrize('stage',('gate-pre','first-bank-post'))
def test_original0243_archives_keep_bool_and_zero_parser_result(channel,tmp_path,stage):
    m,prior,packet=bool_enqueue(completed_gain(channel),1)
    if stage!='gate-pre':bool_service(m,1,0x03B5D200)
    old=m;before=protected(m);path=tmp_path/f'CONTROLLED0243-{stage}.ppst'
    save_state(old,path);m=load_state(old,path)
    assert m is not old and protected(m)==protected(old)==before
    if stage=='gate-pre':bool_service(m,1)
    bool_complete(m,prior,packet,6);assert protected(old)==before


@pytest.mark.parametrize('changed',('mode','caller'))
def test_demand_read_ignores_bool_constructor_mode_and_parent(channel,changed):
    m,_,_=bool_enqueue(completed_gain(channel),1,boundary=READ)
    m.w32(Q+(0xC if changed=='mode' else 0x24),2 if changed=='mode' else 0x03B27BFD)
    before=protected(m)
    assert m.board.read(CONTROL,2)==0
    assert protected(m)==before
