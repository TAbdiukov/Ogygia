"""Native partial SELECT input is passive until an actual transport TX completes."""
from copy import deepcopy

import pytest

from ot756 import state
from phoneemu.savestates import StateGraph,load_state,save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_card_channel_transport import setup,native_drain,native_send,fragment,write,epoch
from ot756.card_channel_transport import C300,TX
from test_ot756_frame_clock import seed
from test_ot756_frame_poll_yield import fixed_point as source1_point,guest_state,witness
from test_ot756_source0_tx_poll_yield import fixed_point as source0_tx_point


def partial_select(m, stage='data-wait'):
    setup(m)
    assert native_drain(m)==b'\x3B\0'
    native_send(m,b'\xA0\xA4' if stage=='header' else bytes.fromhex('A0A4000002'))
    if stage!='header':assert native_drain(m)==b'\xA4'
    if stage=='one-data':native_send(m,b'\x3F')
    t=m.board.card_channel_transport
    t.validate_live()
    assert t.pending is t.event is None and not t.tx and not t.tx_started and not t.card.rx
    return m


def point(m, source):
    return source1_point(seed(m)) if source=='source1' else source0_tx_point(m)


def comparable(m):
    full=guest_state(m)
    graph=StateGraph(state);graph.cpu=m.cpu
    omitted=graph.omitted
    graph.omitted=lambda owner,field,value:(field=='machine'
        or owner is m.board and field=='transactions' or omitted(owner,field,value))
    board=dict(root=graph.encode(m.board,[]),nodes=graph.nodes)
    for node in board['nodes']:
        if node.get('cls')=='ot756.card_channel_transport.CardChannelTransport':
            node['attrs']['last_entry']-=m.instruction_entries
    return full[:3],board,graph.blobs,full[4:]


@pytest.mark.parametrize('source', ['source1','source0-tx'])
@pytest.mark.parametrize('stage', ['header','data-wait','one-data'])
@pytest.mark.parametrize('phase', [0,1,2])
def test_actual_partial_select_all_native_poll_phases_are_pure(controlled_library, source, stage, phase):
    m=partial_select(controlled_library,stage);m=point(m,source)
    if phase:m.cpu.run(phase)
    clock=m.board.frame_clock if source=='source1' else m.board.source0_timer
    t=m.board.card_channel_transport
    before=comparable(m),m.instruction_entries,deepcopy(t.summary())
    with witness(m):assert clock.poll_yield_boundary(m.cpu.reg(15),2)
    assert (comparable(m),m.instruction_entries,t.summary())==before


@pytest.mark.parametrize('source', ['source1','source0-tx'])
def test_equal_native_cycles_preserve_partial_input_all_guest_state_and_archives(controlled_library,tmp_path,monkeypatch,source):
    m=point(partial_select(controlled_library),source)
    path=tmp_path/'partial-input.ppst';save_state(m,path)
    a,b=load_state(m,path),load_state(m,path)
    try:
        c=a.board.frame_clock if source=='source1' else a.board.source0_timer
        prior=deepcopy(a.board.card_channel_transport.summary())
        with monkeypatch.context()as patch:
            patch.setattr(type(c),'poll_yield_boundary',lambda *args:False)
            assert a.run(1,quantum=9)=='budget_exhausted'
        assert b.run(1,quantum=9)=='budget_exhausted'
        assert a.instruction_entries-b.instruction_entries==9
        assert comparable(a)==comparable(b)
        for owner in(a,b):
            t=owner.board.card_channel_transport
            assert t.summary()==prior and t.last_entry==owner.instruction_entries
        saved=tmp_path/'after.ppst';save_state(b,saved);clone=load_state(b,saved)
        try:assert comparable(a)==comparable(b)==comparable(clone)
        finally:state.dispose(clone)
    finally:state.dispose(a);state.dispose(b)


@pytest.mark.parametrize('fence', ['pending','event','tx','tx-started','rx','invalid-progress'])
def test_partial_input_does_not_remove_actual_transport_fences(controlled_library,fence):
    m=point(partial_select(controlled_library),'source1');t=m.board.card_channel_transport
    if fence=='pending':t.pending={'kind':'tx'}
    elif fence=='event':t.event={'kind':'rx'}
    elif fence=='tx':t.tx.append(0x3F)
    elif fence=='tx-started':t.tx_started=True
    elif fence=='rx':
        t.card.rx.append(0xA4)
        context,last=m.cpu.save(),m.last_instruction
        m.cpu.set_reg(5,C300);m.cpu.branch(0x03B460B5);m.cpu.run(1)
        assert t.receipt['entry']==m.instruction_entries
        m.cpu.restore(context);m.last_instruction=last
    else:t.card.pending_data=1
    before=deepcopy((t.pending,t.event,t.tx,t.tx_started,t.card.header,t.card.data,t.card.pending_data))
    with witness(m):assert not m.board.frame_clock.poll_yield_boundary(m.cpu.reg(15),2)
    assert (t.pending,t.event,t.tx,t.tx_started,t.card.header,t.card.data,t.card.pending_data)==before


@pytest.mark.parametrize('fence', ['pending','event','tx','tx-started','rx'])
def test_genuine_native_wire_work_still_blocks_poll_yield(controlled_library,fence):
    m=partial_select(controlled_library);t=m.board.card_channel_transport
    if fence=='rx':
        native_send(m,b'\x3F\0')
        assert t.card.rx and t.event['kind']=='rx'
    elif fence=='event':
        m.write(0x50100,b'\x3F')
        fragment(m,0x03BB96F8,0x50000,r0=0,r1=0x50100,r2=1,r13=0x58000,r14=0x50001)
        epoch(m)
        assert t.event['kind']=='tx'
    m=point(m,'source1')
    if fence in('pending','tx','tx-started'):
        context=m.cpu.save()
        if fence=='pending':
            m.write(0x50100,b'\x3F')
            fragment(m,0x03BB96F8,0x50000,r0=0,r1=0x50100,r2=1,r13=0x58000,r14=0x50001)
            assert t.pending['kind']=='tx'
        else:
            write(m,TX,0x3F)
            if fence=='tx-started':write(m,C300,(t.bank.configuration[C300]|0x100)&~0x400)
            assert t.tx==[0x3F] and t.tx_started==(fence=='tx-started')
        m.cpu.restore(context)
        m.cpu.run(3)  # Retire the actual native poll cycle again after the fragment.
    t.validate_live()
    before=deepcopy(t.summary())
    with witness(m):assert not m.board.frame_clock.poll_yield_boundary(m.cpu.reg(15),2)
    assert t.summary()==before
