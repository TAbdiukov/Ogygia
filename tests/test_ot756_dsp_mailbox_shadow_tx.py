"""Controlled native gain-shadow producer, preserving transport histories.

The mode4 caller and its completed TX precede a separate original BC8 gain
fragment. The canonical factory byte is read by original instructions; no DSP
payload/reply, deferred result, factory bytes or mode history is supplied.
The outer entry and task are controlled; this is not boot or NoSIM proof.
"""
import pytest

from phoneemu.errors import Trap
from phoneemu.savestates import load_state,save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_channel_config import channel  # noqa:F401
from test_ot756_dsp_mailbox_parameter_tx import (prefix,enqueue,service,complete,task_entry,
    irq_entry,old_records,assert_old_records,STACK,SIZE,TCB,END,RING,META,CONTROL,READ,WRITE,POST)
from test_ot756_dsp_mailbox_second_transaction import protected
from test_ot756_flash_execute import until

S,SHADOW,RESOURCE=END-0x180,0x03163B34,0x02FFD5EB
RETURN=0x03B27BEA
WORDS=(0x035E,0x0300,0x00D0)
WIRE=bytes.fromhex('5e030003d000')


def gain_enqueue(m,boundary=WRITE):
    m=prefix(m);m,prior=enqueue(m);service(m);complete(m,prior)
    prior=old_records(m)
    assert m.read(SHADOW,4)==bytes.fromhex('00030000')
    assert m.read(RESOURCE,1)==b'\x1A'  # Immutable fixture input, never supplied as a response.
    m.write(0x2D35,b'\0')  # Separate controlled ordinary-task entry.
    task_entry(m,0x03B27BC8,((4,RESOURCE),(5,0x0207),(6,0x05FF),(7,0)),sp=S+0x30)
    until(m,boundary,budget=40,quantum=1000)
    assert (m.cpu.reg(13),m.cpu.reg(10))==(S,STACK)
    assert m.read(S+0x20,6)==m.read(RING+0x16,6)==WIRE
    assert m.read(SHADOW,4)==WIRE[2:]
    for offset,value in {4:S+0x20,8:3,0x1C:0x03B2BF0F,0x2C:0x03B27BEB}.items():
        assert m.u32(S+offset)==value
    assert tuple(m.u32(META+o) for o in (0,4,8,12))==(RING+0x1C,RING+0x16,RING+0x1C,META)
    assert_old_records(m,prior)
    return m,prior


def gain_service(m,boundary=0x16BF0):
    until(m,POST,budget=30,quantum=1000)
    until(m,RETURN,budget=40,quantum=1000)
    assert m.cpu.reg(13)==S+0x30 and m.board.interrupts.depth==0
    irq_entry(m);until(m,boundary,budget=40,quantum=1000)


def gain_complete(m,prior):
    until(m,0x16BF0,budget=40,quantum=1000)
    b,source=m.board.dsp_mailbox,m.board.source0_timer
    assert (b.published,b.sequence,b.ready_serviced,b.rx_serviced)==(6,8,5,2)
    assert b.history[-1]['packet']==b.ready_history[-1]['packet']==WORDS
    assert b.history[-1]['packet'] is not b.ready_history[-1]['packet']
    assert (b.header,b.control)==(0x0307,0x0101)
    assert source.phase=='idle' and source.mailbox_acknowledged_generation==5
    assert m.u32(0x03166AE0)==2 and m.read(0x03166B22,1)[0]&8
    assert_old_records(m,prior)
    until(m,0x214,budget=30,quantum=1000)
    b.validate_state();source.validate_state()


def test_original_factory_gain_changes_native_shadow_and_transmits_without_new_rx(channel):
    m,prior=gain_enqueue(channel);gain_service(m);gain_complete(m,prior)
    assert m.board.dsp_mailbox.rx_generation==m.board.dsp_mailbox.rx_serviced==2


@pytest.mark.parametrize('stage',('gate-pre','gate-post','bank-post','ack-post'))
def test_gain_boundaries_preserve_returned_replacement_and_prior_rows(channel,tmp_path,stage):
    m,prior=gain_enqueue(channel)
    if stage=='gate-post':until(m,POST,quantum=1000)
    elif stage not in ('gate-pre','gate-post'):
        gain_service(m,{'bank-post':0x03B5D200,'ack-post':0x16BF0}[stage])
    old=m;before=protected(m);path=tmp_path/f'CONTROLLED-native-gain-{stage}.ppst'
    save_state(old,path);m=load_state(old,path)
    assert m is not old and protected(m)==protected(old)==before
    if stage.startswith('gate-'):gain_service(m)
    gain_complete(m,prior);assert protected(old)==before


@pytest.mark.parametrize('changed',('caller','shadow','count','packet'))
def test_direct_shadow_caller_and_owned_copy_fail_before_effects(channel,changed):
    m,_=gain_enqueue(channel,boundary=READ)
    if changed=='caller':m.w32(S+0x2C,0x03B27E25)  # Original BL targets D1E, not the producer.
    elif changed=='shadow':m.write(SHADOW+2,b'\xD8')
    elif changed=='count':m.w32(S+8,2)
    else:m.write(S+0x20,b'\x5F')
    before=protected(m)
    with pytest.raises(Trap):m.board.read(CONTROL,2)
    assert protected(m)==before


def test_direct_producer_does_not_borrow_unrelated_outer_row_selector_words(channel,monkeypatch):
    m,_=gain_enqueue(channel,boundary=READ);original=m.read
    def read(a,n):
        assert not (a<END-12 and S+0x30<a+n)
        return original(a,n)
    with monkeypatch.context() as patch:
        patch.setattr(m,'read',read)
        assert m.board.read(CONTROL,2)==0


@pytest.mark.parametrize('value',(0x10000,-1,True))
def test_retired_packet_tail_remains_exact_uint16_without_expired_ram_reads(channel,monkeypatch,value):
    m,prior=gain_enqueue(channel);gain_service(m);gain_complete(m,prior)
    b=m.board.dsp_mailbox
    b.ready_history[-1]['packet']=(0x035E,0x0300,value)
    before=protected(m);original=m.read
    def read(a,n):
        assert not (a<END and STACK<a+n) and not (a<META+0x12 and RING<a+n)
        return original(a,n)
    with monkeypatch.context() as patch:
        patch.setattr(m,'read',read)
        with pytest.raises(Trap):b._structure()
    assert protected(m)==before
