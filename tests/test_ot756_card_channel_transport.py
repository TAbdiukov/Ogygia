"""Production-candidate protocol/native fragments, not inserted boot proof.

The original Aux initializer, installer, reset/configuration, TX/RX helpers and
ATR collector/parser execute. Direct fragment entries, parent stacks and IRQ
configuration are declared fixture inputs. No native IRQ8 dispatcher/unwind,
phone insertion retry, GUI result or radio acceptance is claimed.
"""
from copy import deepcopy

import pytest
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756.card_channel_transport import (C300,TX,C30C,C310,STATUS,RX,C31C,COUNT,
    CLOCK8,IRQ_SOURCE,IRQ_OWNER,MAX_BURST)
from ot756.machine import OT756Machine
from phoneemu.errors import Trap
from phoneemu.trace import Trace
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_card_channel_config import enter,stop,RETURN
from test_ot756_card_channel_pulse import architecture
from test_ot756_external_link import advance_epoch as ordinary_epoch

BIT=1<<IRQ_SOURCE


def epoch(m):
    ordinary_epoch(m)


def fragment(m,start,end,mode=0x13,**registers):
    # CPU.I is explicit: these are separate native fragment entries, not a
    # naturally selected IRQ vector or forced native callback return.
    m.uc.reg_write(UC_ARM_REG_CPSR,0xA0|mode)
    for key,value in registers.items():m.cpu.set_reg(int(key[1:]),value)
    m.cpu.branch(start|1)
    def stop_at(uc,pc,width,data):uc.emu_stop()
    hook=m.uc.hook_add(UC_HOOK_CODE,stop_at,begin=end,end=end)
    try:
        m.cpu.run(20000)
        assert m.cpu.reg(15)==end and m.pending is None
    finally:m.uc.hook_del(hook)


def read(m,address,mode=0x13):
    # Original LDRH r0,[r5,#14], with ordinary declared bus operands.
    fragment(m,0x03B46074,0x03B46076,mode=mode,r5=address-0x14)
    return m.cpu.reg(0)


def write(m,address,value,mode=0x13):
    # Original STRH r2,[r1]. No caller, task, SP or operand whitelist.
    fragment(m,0x03BB9A26,0x03BB9A28,mode=mode,r1=address,r2=value)


def protected(m):
    t=m.board.card_channel_transport
    return (architecture(m),deepcopy(t.summary()),t.durable_state(),
            deepcopy(m.board.card_channel_config.configuration),
            deepcopy(m.board.aux_serial_config.summary()),
            deepcopy(m.board.interrupts.snapshot()),m.flash.snapshot(),
            m.board.timers.elapsed_ticks,m.board.timers.epochs,
            m.device_transaction,deepcopy(m.pending))


def installed(m):
    # IRQ controller configuration is declared. Original B460BC installs the
    # actual vector and masks/unmasks8/9. It is never written by this fixture.
    m.board.interrupts.configuration[IRQ_SOURCE]=0x20
    m.board.interrupts.initialization_control=0
    fragment(m,0x03B460BC,0x50000,r13=0x58000,r14=0x50001)
    assert m.u32(0x3C328)==0x03B46071 and not m.board.interrupts.mask&BIT
    return m


def setup(m,inserted=True):
    m.board.card_channel_transport.set_inserted(inserted)
    enter(m)
    stop(m,RETURN)
    t=m.board.card_channel_transport
    assert t.reset_generation==1 and t.reset_phase=='active'
    assert t.card.resets==int(inserted)
    assert (t.event is not None)==inserted
    return m


def reset_pending(m,inserted=True):
    m.board.card_channel_transport.set_inserted(inserted)
    enter(m);stop(m,0x03BB94D8)
    fragment(m,0x03BB94D8,0x03BB94DA)
    assert m.board.card_channel_transport.pending['kind']=='reset'
    return m


@pytest.mark.parametrize('inserted',(False,True))
def test_constructor_presence_has_no_atr_reset_time_or_irq8(firmware,tmp_path,inserted):
    m=OT756Machine(firmware,sim_inserted=inserted,output=tmp_path,fresh=True,read_only=True)
    t=m.board.card_channel_transport
    assert m.sim_card is t.card and t.card.inserted is inserted
    assert not t.card.rx and t.card.resets==0 and t.card.transactions==0
    assert not t.powered and t.pending is None and t.event is None and not t.history
    assert (t.last_ticks,t.last_epoch,t.last_entry)==(0,0,0)
    assert IRQ_SOURCE not in m.board.interrupts.owners and m.board.interrupts.causes==0
    t.validate_state()


@pytest.mark.parametrize('inserted',(False,True))
def test_original_aux_config_and_native_reset_emit_only_present_atr(controlled_library,inserted):
    m=setup(controlled_library,inserted);t=m.board.card_channel_transport
    assert m.board.aux_serial_config.step==29 and m.board.aux_serial_config.owner is None
    assert m.board.card_channel_config.configuration=={
        C300:0xA343,C30C:0xA000,C310:0x3000,C31C:0x031F,CLOCK8:0x8000}
    assert list(t.card.rx)==([0] if inserted else [])
    if inserted:assert t.event['value']==0x3B
    else:assert read(m,STATUS)==0x8000 and read(m,COUNT)==0
    t.validate_state()


def test_power_alone_and_unretired_reset_have_no_backend_effect(controlled_library):
    m=controlled_library;t=m.board.card_channel_transport
    t.set_inserted(True);enter(m)
    stop(m,0x03BB9A26)
    assert t.powered and t.card.resets==0 and t.pending is None and t.event is None
    # The reset release store itself executes, then CPU-only stop at next PC.
    stop(m,0x03BB94D8)
    fragment(m,0x03BB94D8,0x03BB94DA)
    assert t.pending['kind']=='reset' and t.card.resets==0
    before=deepcopy(t.summary())
    t.advance(t.last_ticks,t.last_epoch)
    assert t.summary()==before
    epoch(m)
    assert t.card.resets==1 and t.event['value']==0x3B


def test_masked_latent_byte_and_same_entry_replay_preserve_peer_causes(controlled_library):
    m=setup(controlled_library);installed(m);t=m.board.card_channel_transport
    epoch(m)
    assert m.board.interrupts.owners[IRQ_SOURCE]==IRQ_OWNER
    assert m.board.interrupts.causes&BIT
    # A separately owned, globally masked cause is a declared controller input;
    # it is unrelated to card completion and must survive every source8 change.
    # Source20 has no modeled peripheral owner; 24..27 belong to the UARTs.
    peer_source=20
    assert peer_source not in m.board.interrupts.owners
    m.board.interrupts.register_source(peer_source,'controlled-peer')
    m.board.interrupts.set_source(peer_source,True,owner='controlled-peer')
    peer=m.board.interrupts.causes&~BIT
    write(m,C31C,0x31C)
    assert not m.board.interrupts.causes&BIT and t.event['value']==0x3B
    before=protected(m)
    m.board.write(C31C,2,0x31C)  # Same actual STRH replay is idempotent.
    assert protected(m)==before
    with pytest.raises(Trap):m.board.write(C31C,2,0x31F)
    assert protected(m)==before
    write(m,C31C,0x31F)
    assert m.board.interrupts.causes&BIT and m.board.interrupts.causes&~BIT==peer
    assert read(m,STATUS)==1
    assert read(m,RX)==0x3B and not m.board.interrupts.causes&BIT
    epoch(m)
    assert t.event['consumed'] and list(t.card.rx)==[0]
    assert read(m,STATUS)==0x8000 and t.event is None
    t.advance(t.last_ticks,t.last_epoch)
    assert t.event is None and list(t.card.rx)==[0]
    epoch(m)
    assert t.event['value']==0 and m.board.interrupts.causes&BIT
    assert m.board.interrupts.causes&~BIT==peer


@pytest.mark.parametrize('mode',(0x10,0x12))
def test_generic_stored_bank_and_pin_use_current_values_without_caller_catalog(controlled_library,mode):
    m=setup(controlled_library,False);t=m.board.card_channel_transport
    # Deliberately unrelated current task/SP/LR data is never an MMIO permission.
    m.write(0x2D30,b'\xA5'*8);m.cpu.set_reg(10,0x12345678)
    before=(m.board.timers.elapsed_ticks,m.board.timers.epochs,m.flash.snapshot())
    values={C30C:0x1248,C310:0xFEDC,C31C:0x0300,CLOCK8:0x8000,0x0600081C:0x8008}
    for address,value in values.items():
        write(m,address,value,mode);assert read(m,address,mode)==value
    assert (m.board.timers.elapsed_ticks,m.board.timers.epochs,m.flash.snapshot())==before
    assert not t.card.rx and t.event is None and t.pending is None and t.card.transactions==0


@pytest.mark.parametrize('conflict',('lease','assist'))
def test_foreign_transaction_or_pending_assist_cannot_consume_wire_state(controlled_library,conflict):
    m=setup(controlled_library)
    if conflict=='lease':m.device_transaction=(m.flash,RX,RX+2)
    else:m.pending=('trap','controlled foreign assist')
    before=protected(m)
    with pytest.raises(Trap):m.board.card_channel_transport.read(RX,2)
    assert protected(m)==before


@pytest.mark.parametrize('address,width,value',((TX,1,1),(TX,2,256),(STATUS,2,0),
    (C300,4,0),(C310,2,True),(C31C+1,2,0)))
def test_invalid_bus_writes_preserve_protocol_state(controlled_library,address,width,value):
    m=setup(controlled_library);before=protected(m)
    with pytest.raises(Trap):m.board.card_channel_transport.write(address,width,value)
    assert protected(m)==before


def test_real_aux_failure_never_falls_through_to_generic_storage(controlled_library):
    m=enter(controlled_library)
    # enter() genuinely retires Aux29; a separate fixture starts at its real
    # first store so the negative checks an actual selected lease instead.
    assert m.board.aux_serial_config.step==29
    from test_ot756_aux_serial_config import seed,stop as aux_stop
    # A fresh machine owns the new initializer; do not rewind the live one.
    fresh=m.reset();fresh.remap()
    from ot756.machine import COPY_RANGES
    for dst,src,size in COPY_RANGES:fresh.memory.write_code(dst,fresh.firmware.data[src:src+size])
    seed(fresh);aux_stop(fresh,0x03BB93A0)
    before=protected(fresh)
    with pytest.raises(Trap):fresh.board.write(0x06000800,2,0x100)
    assert protected(fresh)==before and list(fresh.board.card_channel_transport.history)==before[1]['history']


def native_drain(m,counted=False):
    t=m.board.card_channel_transport;out=[]
    while t.event is not None:
        fragment(m,0x03B46070,0x03B46076,r13=0x58000,r14=0x50001)
        assert m.cpu.reg(0)==1
        if counted:fragment(m,0x03BB976C,0x50000,r0=0,r1=0x50000,r2=0,r13=0x57000,r14=0x50001)
        else:fragment(m,0x03BB97E6,0x50000,r0=0,r1=0x50000,r13=0x57000,r14=0x50001)
        assert m.cpu.reg(0)==1
        out.append(m.read(0x50000,1)[0])
        fragment(m,0x03B460B4,0x50000,r5=C300,r13=0x57FF0)
        assert m.cpu.reg(0)==0x80000000 and t.receipt['value']==0x8000 and t.event is None
        epoch(m)
    return bytes(out)


def native_send(m,data):
    t=m.board.card_channel_transport
    assert not t.card.rx and t.event is None
    m.write(0x50100,data)
    fragment(m,0x03BB96F8,0x50000,r0=0,r1=0x50100,r2=len(data),r13=0x58000,r14=0x50001)
    assert t.pending['kind']=='tx'
    epoch(m)
    assert t.event['kind']=='tx'
    fragment(m,0x03B46070,0x03B46076,r13=0x58000,r14=0x50001)
    assert m.cpu.reg(0)==2
    fragment(m,0x03B460B4,0x50000,r5=C300,r13=0x57FF0)
    assert m.cpu.reg(0)==0x80000000 and t.event is None
    epoch(m)


@pytest.mark.parametrize('counted',(False,True))
def test_original_rx_helpers_pop_exact_atr_bytes(controlled_library,counted):
    m=setup(controlled_library);t=m.board.card_channel_transport
    assert native_drain(m,counted)==b'\x3B\0'
    assert t.serviced==2 and not t.irq_asserted


def test_original_tx_t0_select_procedure_and_get_response(controlled_library):
    m=setup(controlled_library);t=m.board.card_channel_transport
    assert native_drain(m)==b'\x3B\0'
    native_send(m,bytes.fromhex('A0A4000002'))
    assert t.card.transactions==0 and native_drain(m)==b'\xA4'
    native_send(m,bytes.fromhex('3F00'))
    assert native_drain(m)==bytes.fromhex('9F16')
    native_send(m,bytes.fromhex('A0C0000016'))
    assert native_drain(m)==b'\xC0'+t.card.file_status(0x3F00)+bytes.fromhex('9000')
    assert t.card.transactions==2 and t.tx_generation==3


def test_original_unknown_apdu_keeps_real_backend_error(controlled_library):
    m=setup(controlled_library);native_drain(m)
    native_send(m,bytes.fromhex('A07F000000'))
    assert native_drain(m)==bytes.fromhex('6D00')


def test_real_trace_receives_only_committed_backend_and_controller_events(controlled_library,tmp_path):
    m=controlled_library;old_trace=m.trace
    trace=Trace(tmp_path/'actual-trace')
    m.trace=trace
    try:
        setup(m);native_drain(m)
        native_send(m,bytes.fromhex('A07F000000'))
        assert native_drain(m)==bytes.fromhex('6D00')
        counts=trace.counts
        assert counts[('sim','atr',None,None,None)]==1
        assert counts[('sim','command',None,None,None)]==1
        assert counts[('sim','response',None,None,None)]==1
        assert counts[('card_channel','reset',None,None,None)]==1
        assert counts[('card_channel','tx',None,None,None)]==1
        assert counts[('card_channel','retired',None,None,None)]==5
        before=trace.seq;t=m.board.card_channel_transport
        t.advance(t.last_ticks,t.last_epoch)
        assert trace.seq==before
    finally:
        m.trace=old_trace
        trace.close()


def test_original_atr_collector_and_parser_accept_received_bytes(controlled_library):
    m=setup(controlled_library);t=m.board.card_channel_transport
    fragment(m,0x03B44CFE,0x50000,r13=0x56000,r14=0x50001)
    assert m.read(0x03164359,1)==b'\x03' and m.read(0x0316435C,2)==b'\0\0'
    for index,expected in enumerate((0x3B,0)):
        fragment(m,0x03B46070,0x03B46076,r13=0x58000,r14=0x50001)
        assert m.cpu.reg(0)==1
        fragment(m,0x03BB97E6,0x50000,r0=0,r1=0x03164154+index,r13=0x57000,r14=0x50001)
        assert m.read(0x03164154+index,1)==bytes([expected])
        fragment(m,0x03B45058,0x50000 if index==0 else 0x03B4519E,r0=1,r13=0x56000,r14=0x50001)
        assert int.from_bytes(m.read(0x0316435C,2),'little')==index+1
        fragment(m,0x03B460B4,0x50000,r5=C300,r13=0x57FF0)
        epoch(m)
    assert t.serviced==2 and m.read(0x0316414C,1)==b'\1'
    fragment(m,0x03B4577A,0x03B4581E,r4=0x03164154,r13=0x55000)
    assert (m.cpu.reg(0),m.cpu.reg(1))==(1,0x11)
    assert m.read(0x031644BA,2)==b'\x3B\0' and m.read(0x0316452D,1)==b'\x11'


def test_staged_tx_overflow_is_pre_effect(controlled_library):
    m=setup(controlled_library);t=m.board.card_channel_transport;native_drain(m)
    for value in range(MAX_BURST):write(m,TX,value)
    before=protected(m)
    with pytest.raises(Trap):t.write(TX,2,0xA0)
    assert protected(m)==before and len(t.tx)==MAX_BURST


@pytest.mark.parametrize('presence',(None,False,True))
def test_reset_preserves_only_durable_card_data_and_completed_nor(controlled_library,presence):
    m=setup(controlled_library);t=m.board.card_channel_transport
    # Durable mutable test-card data is a declared host fixture. No native
    # UPDATE/PIN command execution is claimed by this reset-lifecycle check.
    t.card.files[0x6F05]=b'\x02\0';t.card.invalidated.add(0x6F05)
    t.card.pin_required=True;t.card.pin_verified=False;t.card.retries=1
    before=protected(m);durable=t.durable_state()
    n=m.reset(sim_inserted=presence);u=n.board.card_channel_transport
    assert protected(m)==before and n.sim_card is u.card and u.card is not t.card
    assert u.card.inserted is (True if presence is None else presence)
    assert u.card.files==durable['files'] and u.card.files is not t.card.files
    assert u.card.invalidated=={0x6F05} and u.card.invalidated is not t.card.invalidated
    assert u.card.pin_required and not u.card.pin_verified and u.card.retries==1
    assert not u.powered and u.pending is None and u.event is None and not u.history
    assert u.card.resets==u.card.transactions==u.reset_generation==u.tx_generation==0
    assert not u.card.header and not u.card.data and not u.card.rx and not u.card.response
    assert n.instruction_entries==n.quanta==0 and n.flash.sectors==m.flash.sectors
    assert not n.board.card_channel_config.initialized and IRQ_SOURCE not in n.board.interrupts.owners
