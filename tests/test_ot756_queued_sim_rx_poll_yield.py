"""A native queued RX byte may wait only for an already eligible next epoch."""
from copy import deepcopy

import pytest

from ot756.card_channel_transport import CardChannelTransport,C300
from phoneemu.sim_card import SimCard
from phoneemu.savestates import save_state,load_state
from ot756 import state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_card_channel_transport import setup,read,STATUS,RX
from test_ot756_frame_clock import seed
from test_ot756_frame_poll_yield import fixed_point as source1_point,witness
from test_ot756_source0_tx_poll_yield import fixed_point as source0_point
from test_ot756_partial_sim_poll_yield import comparable


def queued(m,source='source1',*,equal_age=False):
    setup(m)
    m=source1_point(seed(m)) if source=='source1' else source0_point(m)
    context,last=m.cpu.save(),m.last_instruction
    assert read(m,STATUS)==1 and read(m,RX)==0x3B
    # Retire exactly the original final STATUS LDRH, without admitting another
    # instruction: receipt.entry is the real current instruction-entry count.
    m.cpu.set_reg(5,C300);m.cpu.branch(0x03B460B5);m.cpu.run(1)
    t=m.board.card_channel_transport
    assert t.event is None and list(t.card.rx)==[0]
    assert t.receipt['entry']==m.instruction_entries
    m.cpu.restore(context);m.last_instruction=last
    if not equal_age:m.cpu.run(3)
    t.validate_live()
    return m


@pytest.mark.parametrize('source',['source1','source0-tx'])
@pytest.mark.parametrize('phase',[0,1,2])
def test_already_retired_receipt_all_native_phases_are_pure(controlled_library,source,phase):
    m=queued(controlled_library,source)
    if phase:m.cpu.run(phase)
    clock=m.board.frame_clock if source=='source1' else m.board.source0_timer
    t=m.board.card_channel_transport
    assert m.instruction_entries>t.receipt['entry']
    before=comparable(m),deepcopy(t.summary()),m.instruction_entries
    with witness(m):assert clock.poll_yield_boundary(m.cpu.reg(15),2)
    assert (comparable(m),t.summary(),m.instruction_entries)==before


@pytest.mark.parametrize('source',['source1','source0-tx'])
def test_actual_equal_age_receipt_retains_native_work(controlled_library,source):
    m=queued(controlled_library,source,equal_age=True)
    clock=m.board.frame_clock if source=='source1' else m.board.source0_timer
    before=comparable(m),m.instruction_entries
    with witness(m):assert not clock.poll_yield_boundary(m.cpu.reg(15),2)
    assert (comparable(m),m.instruction_entries)==before


@pytest.mark.parametrize('name',['advance','read','_preflight','_event','_sync_irq','_remember','validate_live'])
def test_replaced_class_method_cannot_change_entry_fence(controlled_library,monkeypatch,name):
    m=queued(controlled_library);called=[]
    def foreign(*args,**kwargs):called.append(True);return None
    monkeypatch.setattr(CardChannelTransport,name,foreign)
    with witness(m):assert not m.board.frame_clock.poll_yield_boundary(m.cpu.reg(15),2)
    assert not called


@pytest.mark.parametrize('owner,field',[(CardChannelTransport,'__getattribute__'),
    (SimCard,'__getattribute__'),(CardChannelTransport,'receipt'),(SimCard,'rx'),
    (CardChannelTransport,'irq_asserted')])
def test_foreign_data_access_or_property_is_rejected_without_invocation(controlled_library,monkeypatch,owner,field):
    m=queued(controlled_library);called=[]
    def foreign(*args):called.append(True);return None
    monkeypatch.setattr(owner,field,foreign if field=='__getattribute__' else property(foreign),raising=False)
    with witness(m):assert not m.board.frame_clock.poll_yield_boundary(m.cpu.reg(15),2)
    assert not called


def test_missing_receipt_keeps_queued_rx_conservative(controlled_library):
    m=queued(controlled_library);m.board.card_channel_transport.receipt=None
    with witness(m):assert not m.board.frame_clock.poll_yield_boundary(m.cpu.reg(15),2)


def test_foreign_rx_value_is_rejected_before_truth_testing(controlled_library):
    m=queued(controlled_library);called=[]
    class Foreign:
        def __bool__(self):called.append(True);return True
    m.board.card_channel_transport.card.rx=Foreign()
    with witness(m):assert not m.board.frame_clock.poll_yield_boundary(m.cpu.reg(15),2)
    assert not called


@pytest.mark.parametrize('source',['source1','source0-tx'])
def test_equal_cycles_publish_same_native_rx_on_same_epoch_and_archive(controlled_library,tmp_path,monkeypatch,source):
    m=queued(controlled_library,source);path=tmp_path/'queued.ppst';save_state(m,path)
    a,b=load_state(m,path),load_state(m,path)
    try:
        c=a.board.frame_clock if source=='source1' else a.board.source0_timer
        old=deepcopy(a.board.card_channel_transport.receipt)
        before_a,before_b=a.instruction_entries,b.instruction_entries
        with monkeypatch.context()as patch:
            patch.setattr(type(c),'poll_yield_boundary',lambda *args:False)
            assert a.run(1,quantum=9)=='budget_exhausted'
        assert b.run(1,quantum=9)=='budget_exhausted'
        assert a.instruction_entries-before_a==9 and b.instruction_entries-before_b==0
        # Only the newly produced event's actual-entry stamp differs. Its
        # generation/value/ticks/epoch and every pre-existing receipt stay raw.
        ae,be=a.board.card_channel_transport.event,b.board.card_channel_transport.event
        assert ae is not None and be is not None
        assert {k:v for k,v in ae.items()if k!='entry'}=={k:v for k,v in be.items()if k!='entry'}
        assert ae['entry']==a.instruction_entries and be['entry']==b.instruction_entries
        assert a.board.card_channel_transport.receipt==b.board.card_channel_transport.receipt==old
        saved=tmp_path/'produced.ppst';save_state(b,saved);clone=load_state(b,saved)
        try:assert comparable(clone)==comparable(b)
        finally:state.dispose(clone)
    finally:state.dispose(a);state.dispose(b)
