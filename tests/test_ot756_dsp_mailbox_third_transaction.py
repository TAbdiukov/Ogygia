"""Controlled third035E TX fragments; no DSP RX3, reset, task or UI claim.

The retained first/second native transport fixtures retire both replies. The
second A8 parser clears5038 before its client; that larger callback is excluded.
A separately controlled B2AFD2 caller fragment enters original B27D1E, whose
ROM-table load/shadow stores and B2BEF6 packet builder enqueue all six bytes.
Its native returns, TX copy/header/strobe and Source0 ACK execute. Subsequent
message allocation is excluded; no clocks or publication histories are reset.
"""
from copy import deepcopy

import pytest

from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_dsp_mailbox_second_transaction import (second_enqueue,service_rx,
    finish as finish_second,old_records,assert_old_records,task_entry,raw_receive,
    irq_entry,protected as prior_protected,STACK,SIZE,TCB,END,RING,META)
from test_ot756_dsp_mailbox_rx import FLAG,SELECTOR,APP,APP_BUFFER,POINTERS,WIRE,advance
from test_ot756_flash_execute import until


S,READ,WRITE,RETURN=0x0314C168,0x03B725EE,0x03B725F6,0x03B27D58
GATE=0x06004008
WORDS=(0x035E,0x0300,0)
TX_WIRE=b'\x5E\x03\0\x03\0\0'
SEQUENCE,COUNTDOWN,FLAG_TX=0x03167ACC,0x03166AE0,0x03166B22


def protected(m):return prior_protected(m),m.read(RING,16),m.read(0x03163B34,4)


def third_enqueue(m,boundary=WRITE):
    m,records=second_enqueue(m);service_rx(m);finish_second(m,records)
    until(m,0x214,budget=30,quantum=1000)
    prior=old_records(m)
    m.write(0x2D35,b'\0')  # Separate ordinary fragment; no IRQ epilogue claim.
    output=m.u32(0x03166E7C)+14
    assert raw_receive(m)==output and m.read(output,4)==WIRE
    before=m.u32(APP+12)
    assert before==m.u32(APP+8)==APP_BUFFER+4
    task_entry(m,0x03B4D35C,((0,POINTERS),(1,1)))
    until(m,0x03B4D3E6,quantum=1000)  # Before unrelated notification allocation.
    assert m.read(before,4)==WIRE and m.u32(APP+12)==before+4
    task_entry(m,0x03B4D4AA,sp=END-0x60)
    until(m,0x03B4D296,quantum=1000)  # Native clear and availability precede client.
    assert not m.read(FLAG,1)[0]&1 and m.read(SELECTOR,2)==b'\6\1'
    # Broader AF9A timer/message validation and the saved A8 client are not
    # executed. The index1 input is controlled; AFD2 loads/subtracts its own
    # mode192A, and original AFE2 BL creates saved returnB2AFE7 itself.
    task_entry(m,0x03B2AFD2,((0,1),(3,0xA5A5A5A5),(4,0xDEADBEEF),
               (5,0x5A5A5A5A),(6,0),(7,0x031639C8)),sp=S+0x48)
    until(m,boundary,budget=40,quantum=1000)
    assert (m.cpu.reg(13),m.cpu.reg(10))==(S,STACK)
    assert m.u32(S+4)==S+0x20 and m.u32(S+8)==3
    for offset,value in ((0x1C,0x03B2BF0F),(0x2C,0x03B27D59),(0x44,0x03B2AFE7)):
        assert m.u32(S+offset)==value
    assert m.read(S+0x20,6)==m.read(RING+10,6)==TX_WIRE
    assert m.read(0x03163B34,4)==b'\0\3\0\0'  # Original table/shadow stores.
    assert tuple(m.u32(META+o) for o in (0,4,8,12))==(RING+16,RING+10,RING+16,META)
    assert m.read(META+16,2)==b'\1\0' and m.read(SEQUENCE,1)==b'\5'
    assert (m.board.dsp_mailbox.published,m.board.dsp_mailbox.ready_serviced,
            m.board.dsp_mailbox.rx_serviced)==(3,2,2)
    assert_old_records(m,prior)
    return m,prior


def service(m,boundary=0x16BF0):
    until(m,0x03B725F8,budget=30,quantum=1000)
    assert m.board.dsp_mailbox.ready_generation==3 and m.board.dsp_mailbox.ready_event is not None
    until(m,RETURN,budget=40,quantum=1000)
    assert m.cpu.reg(13)==S+0x30 and m.board.interrupts.depth==0
    irq_entry(m);until(m,boundary,budget=40,quantum=1000)
    return m


def finish(m,prior):
    until(m,0x16BF0,budget=40,quantum=1000)
    b,s=m.board.dsp_mailbox,m.board.source0_timer
    assert (b.published,b.sequence,b.ready_generation,b.ready_serviced)==(4,6,3,3)
    assert tuple(b.staged[i] for i in range(3))==WORDS
    assert (b.header,b.control)==(0x0305,0x0101)
    assert b.history[-1]['packet']==WORDS and b.history[-1]['generation']==3
    assert [r['sequence'] for r in b.history]==[1,2,4,6]
    assert (s.phase,s.mailbox_serviced,s.mailbox_acknowledged_generation)==('idle',3,3)
    assert s.history[-1]['kind']=='mailbox-tx'
    assert (s.history[-1]['status_first'],s.history[-1]['status_final'])==(1,0x8000)
    assert m.read(SEQUENCE,1)==b'\6' and m.u32(COUNTDOWN)==2 and m.read(FLAG_TX,1)[0]&8
    assert not m.read(FLAG,1)[0]&1 and m.read(SELECTOR,2)==b'\6\1'
    assert (b.rx_generation,b.rx_serviced,b.rx_phase)==(2,2,'retired')
    assert b.rx_trigger is b.rx_event is b.rx_owner is None
    assert not m.board.interrupts.causes&1
    assert_old_records(m,prior)


def test_original_third_builder_publishes_and_retires_tx_without_third_response(controlled_library):
    m,prior=third_enqueue(controlled_library);service(m);finish(m,prior)
    b=m.board.dsp_mailbox
    receive=deepcopy({k:v for k,v in vars(b).items() if k.startswith('rx_')})
    advance(m,1)
    assert {k:v for k,v in vars(b).items() if k.startswith('rx_')}==receive
    assert b.rx_event is None and b.ready_event is None


@pytest.mark.parametrize('stage',('gate-pre','gate-post','tx-word-post','readback-count-pre',
                                  'tx-header-post','tx-strobe-post','poll-pre','poll-post'))
def test_third_native_boundaries_restore_returned_replacement(controlled_library,tmp_path,stage):
    m,prior=third_enqueue(controlled_library)
    if stage=='gate-post':until(m,0x03B725F8,quantum=1000)
    elif stage!='gate-pre':
        service(m,{'tx-word-post':0x03B5D200,'readback-count-pre':0x03B720C8,
                   'tx-header-post':0x03B720D6,'tx-strobe-post':0x16DC4,
                   'poll-pre':0x16BEE,'poll-post':0x16BF0}[stage])
    old=m;before=protected(old);path=tmp_path/f'CONTROLLED-third035E-{stage}.ppst'
    save_state(old,path);m=load_state(old,path)
    assert m is not old and protected(m)==protected(old)==before
    if stage in ('gate-pre','gate-post'):service(m)
    finish(m,prior)
    assert protected(old)==before


@pytest.mark.parametrize('changed',('width','packet','ancestor','task'))
def test_third_demand_accepts_ordinary_contexts_but_rejects_wrong_width(controlled_library,changed):
    m,_=third_enqueue(controlled_library,boundary=READ)
    if changed=='packet':m.write(S+0x20,b'\x5F')
    elif changed=='ancestor':m.w32(S+0x2C,0x03B4D259)
    elif changed=='task':m.w32(0x2D30,0x1EFC)
    before=protected(m)
    if changed=='width':
        with pytest.raises(Trap):m.board.read(GATE,4)
    else:assert m.board.read(GATE,2)==0
    assert protected(m)==before


def test_third_gate_reads_only_current_initialized_frame_and_packet(controlled_library,monkeypatch):
    m,_=third_enqueue(controlled_library,boundary=READ);before=protected(m);read=m.read
    def guarded(address,size):
        assert not any(address<end and begin<address+size for begin,end in (
            (S,S+4),(S+12,S+0x1C),(S+0x26,S+0x2C),(S+0x30,S+0x44),
            (RING,RING+10)))
        return read(address,size)
    with monkeypatch.context() as patch:
        patch.setattr(m,'read',guarded)
        assert m.board.read(GATE,2)==0
    assert protected(m)==before
