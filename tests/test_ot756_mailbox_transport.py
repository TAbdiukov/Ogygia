"""General bus contracts; controlled mapped firmware is not boot evidence."""
from copy import deepcopy
from dataclasses import replace

import pytest

from ot756.dsp_mailbox import HEADER, WINDOW, CONTROL, MAX_WORDS
from phoneemu.errors import Trap
from phoneemu.savestates import export_context, load_state, save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401


@pytest.fixture
def transport(controlled_library):
    m=controlled_library
    m.profile=replace(m.profile,virtual_dsp_mailbox=True)
    return m,m.board.dsp_mailbox


def publish(b,packet,*,wire=0,commands=1):
    for index,value in enumerate(packet):b.write(WINDOW+4*index,2,value)
    b.write(HEADER,2,len(packet)<<8|wire)
    b.write(CONTROL,2,0x100|commands)


@pytest.mark.parametrize('mode',(0x10,0x11,0x12,0x13,0x17,0x1B,0x1F))
def test_ordinary_bus_is_independent_of_task_stack_and_instruction_site(transport,mode):
    from unicorn.arm_const import UC_ARM_REG_CPSR
    m,b=transport
    m.uc.reg_write(UC_ARM_REG_CPSR,mode)
    m.cpu.set_reg(13,0x77777777);m.cpu.set_reg(14,0x55555555)
    m.cpu.branch(0x30000100)
    before=export_context(m.cpu.save(),m.cpu),m.read(0x2D30,8),m.read(0x03166B20,32)
    # New080's013A and split chunks do not need a known job or original caller.
    publish(b,(0x013A,0x035E,0x1234,0xABCD,0x0000),wire=0xFE,commands=2)
    assert b.history[-1]['packet']==(0x013A,0x035E,0x1234,0xABCD,0)
    assert b.sequence==0xFF and not b.rx_requests
    assert before==(export_context(m.cpu.save(),m.cpu),m.read(0x2D30,8),m.read(0x03166B20,32))


def test_sparse_bank_persists_between_transfers_and_reads_are_idempotent(transport):
    m,b=transport
    b.write(WINDOW+4*126,2,0xFACE)
    b.write(HEADER,2,0x7FFF);b.write(CONTROL,2,0x101)
    assert b.history[-1]['packet']==(0,)*126+(0xFACE,)
    assert b.sequence==0
    b.write(WINDOW,2,0x013A)
    assert [b.read(WINDOW+4*126,2) for _ in range(3)]==[0xFACE]*3
    b.write(HEADER,2,0x7F00);b.write(CONTROL,2,0x101)
    assert b.history[-1]['packet']==(0x013A,)+(0,)*125+(0xFACE,)
    assert b.read(CONTROL,2)==0
    b.validate_state()


def test_publications_outlive_journal_and_wire_wrap_and_round_trip(transport,tmp_path):
    m,b=transport
    for index in range(72):publish(b,(0x013A,index),wire=(250+index)&255)
    assert b.published==72 and len(b.history)==32
    assert [r['publication'] for r in b.history]==list(range(41,73))
    assert b.sequence==66 and not b.rx_requests
    path=tmp_path/'opaque-mailbox.ppst';save_state(m,path)
    restored=load_state(m,path)
    assert restored.board.dsp_mailbox.summary()==b.summary()
    publish(restored.board.dsp_mailbox,(0x013A,73),wire=0xFF)
    assert restored.board.dsp_mailbox.published==73 and restored.board.dsp_mailbox.sequence==0


@pytest.mark.parametrize('address,width,value',(
    (WINDOW,1,1),(WINDOW,4,1),(WINDOW,True,1),(WINDOW+2,2,1),
    (WINDOW+4*MAX_WORDS,2,1),(HEADER,2,0),(HEADER,2,0x8000),
    (CONTROL,2,0x101),(WINDOW,2,-1),(WINDOW,2,0x10000),(WINDOW,2,True)))
def test_bad_operations_are_atomic(transport,address,width,value):
    m,b=transport;before=deepcopy(b.summary())
    with pytest.raises(Trap):b.write(address,width,value)
    assert b.summary()==before


def test_foreign_lease_and_unfinished_assist_reject_without_mutation(transport):
    m,b=transport;before=deepcopy(b.summary())
    for lease,pending in (((object(),WINDOW,WINDOW+2),None),(None,('unfinished',))):
        m.device_transaction=lease;m.pending=pending
        with pytest.raises(Trap):b.write(WINDOW,2,0x013A)
        assert b.summary()==before
    m.device_transaction=m.pending=None
    m.device_transaction=(m.board,WINDOW,WINDOW+2)
    b.write(WINDOW,2,0x013A)
    m.device_transaction=None
    assert b.bank[0]==0x013A


@pytest.mark.parametrize('field,value',(
    ('control',0x100000101),('header',True),('legacy_published',33),
    ('legacy_ready',32),('sequence',True),('bank',(0,)*126)))
def test_impossible_archive_scalars_reject(transport,field,value):
    m,b=transport;setattr(b,field,value)
    with pytest.raises(ValueError):b.validate_state()


@pytest.mark.parametrize('other',('ready_history','rx_history','source0'))
def test_mutable_journals_cannot_borrow_another_owner(transport,other):
    m,b=transport
    if other=='source0':b.history=m.board.source0_timer.history
    else:b.history=getattr(b,other)
    with pytest.raises(ValueError,match='independent ownership'):b.validate_state()


def test_published_bank_and_staged_diagnostics_cannot_diverge(transport):
    m,b=transport;publish(b,(0x013A,0x1234))
    bank=list(b.bank);bank[1]^=1;b.bank=tuple(bank)
    with pytest.raises(ValueError):b.validate_state()


def test_empty_incoming_header_and_unknown_control_are_diagnostic(transport):
    m,b=transport
    with pytest.raises(Trap,match='no selected incoming header'):b.read(HEADER,2)
    b.write(HEADER,2,0x100)
    before=deepcopy(b.summary())
    for value in (0,1,0x201,0x102,0xFFFF):
        with pytest.raises(Trap):b.write(CONTROL,2,value)
        assert b.summary()==before
