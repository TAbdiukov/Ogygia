"""Actual first GET RESPONSE via native DMA; local card, never network data."""
from copy import deepcopy
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from unicorn import UC_HOOK_CODE

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.sim_dma import SIMDMAChannel,START,REMAINING
from phoneemu.errors import Trap
from phoneemu.savestates import load_state,save_state
from tests.ot208_state_comparison import compare


@pytest.fixture(scope='module')
def actual():
    image,path=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_SIM_RECEIVE_START_STATE')
    if not image or not path:pytest.skip('external image and genuine first receive DMA_START archive required')
    path=Path(path)
    profile=OT208Profile(**json.loads((path.parent/'diagnostic.json').read_text())['settings'])
    machine=load_state(OT208Machine(image,profile),path)
    assert machine.cpu.reg(15)==0x080DC5E2 and machine.instruction_clock()==86176905
    assert machine.virtual_sim_card.snapshot()['dma_request']['receive_request']['phase']=='awaiting-start'
    return SimpleNamespace(machine=machine,firmware=image,profile=profile,archive=path)


@pytest.fixture
def f(actual):
    """Actual captured context, explicit clock/receive-port/storage test doubles."""
    m=actual.machine
    f=SimpleNamespace(image=m.firmware.data,low=bytearray(m.diagnostic_memory_read(0,0x100000)),
        sram=bytearray(m.diagnostic_memory_read(0x40000000,0xA000)),regs=[m.cpu.reg(n) for n in range(16)],
        card=deepcopy(m.virtual_sim_card.snapshot()),idle=deepcopy(m.board.dma.snapshot()),
        ticks=m.device_clock(),delivered=[],begun=False,response=m.virtual_sim_card.card.file_status(0x7F20))
    f.release=f.ticks+100
    def read(address,size):
        for base,data in ((0,f.low),(0x40000000,f.sram),(0x08000000,f.image)):
            if base <= address < address+size <= base+len(data):return bytes(data[address-base:address-base+size])
        pytest.fail('DMA attempted a device source read')
    def write(address,data):
        f.delivered.append((address,bytes(data)))
        f.low[address:address+len(data)]=data
    def on_start(previous):
        assert previous==1
        f.idle['accepted_dma_starts']=2
    def port(operation,*,request_sha256):
        token=f.card['dma_request']['receive_request']
        if operation=='preflight':return None
        if operation=='begin':f.begun=True;token.update(phase='receiving',native_dma_start_tick=f.ticks);return None
        if operation=='state':return dict(available=22-token['transferred_bytes'] if f.ticks>=f.release else 0,
            next_deadline=f.release,transferred_bytes=token['transferred_bytes'])
        assert operation=='read' and f.begun and f.ticks>=f.release
        value=f.response[token['transferred_bytes']]
        token['transferred_bytes']+=1
        token['transferred_payload']+=bytes([value]).hex()
        f.card['t0_commands']=2
        if token['transferred_bytes']==22:token['phase']='data-transferred'
        return value
    f.owner=SIMDMAChannel(f.image,memory_read=read,registers=lambda n:f.regs[n],card_snapshot=lambda:f.card,
        idle_snapshot=lambda:f.idle,clock=lambda:f.ticks,card_transmit=lambda *a,**k:pytest.fail('RX called TX'),
        on_start=on_start,byte_delay=lambda:47616,receive_port=port,memory_write=write,enabled=True)
    for field in ('_registers','_records','_completed','_card_proof','_idle_proof'):
        setattr(f.owner,field,deepcopy(getattr(m.sim_dma,field)))
    return f


def start(f,**changes):
    return f.owner.write_override(**(dict(address=START,width=4,value=0x8000,pc=0x080DC5E2,sp=0x245CC)|changes))


def test_actual_receive_start_waits_for_peer_then_moves_only_exact_incrementing_bytes(f):
    previous=deepcopy(f.owner._completed)
    assert start(f) and f.begun and f.delivered==[]
    f.ticks=f.owner.next_deadline()
    assert not f.owner.advance() and f.owner.next_deadline()==f.release and f.delivered==[]
    for index in range(22):
        f.ticks=f.owner.next_deadline()
        assert f.owner.advance()
        assert f.delivered[-1]==(0x247A8+index,f.response[index:index+1])
    assert f.owner._completed[:1]==previous and len(f.owner._completed)==2
    assert f.owner.read_override(START,4,pc=0)==0x8000
    assert f.owner.read_override(REMAINING,4,pc=0)==0
    assert bytes(f.low[0x247A8:0x247BE])==f.response
    f.owner.validate_state()


@pytest.mark.parametrize('changes',[dict(width=2),dict(width=True),dict(value=True),
    dict(pc=0x080DC5E4),dict(sp=0x245D4)])
def test_receive_start_exact_native_word_context_required(f,changes):
    before=f.owner.snapshot()
    with pytest.raises(Trap):start(f,**changes)
    assert f.owner.snapshot()==before and not f.begun and f.delivered==[]


@pytest.mark.parametrize('field,value',[('phase','data-transferred'),('dma_configuration_sha256','0'*64)])
def test_fresh_ins_token_cannot_be_replayed_or_detached_from_configuration(f,field,value):
    f.card['dma_request']['receive_request'][field]=value
    with pytest.raises(Trap):start(f)
    assert not f.begun and f.delivered==[]


@pytest.mark.parametrize('field',[ 'next_run_stop_pc','next_run_ack_pc'])
def test_real_preceding_quiet_pair_is_not_reconstructed(f,field):
    del f.owner._completed[0][field]
    with pytest.raises(Trap):start(f)
    assert not f.begun


def test_actual_native_receive_start_and_pending_full_archive_roundtrip(actual,tmp_path):
    a=actual
    m=load_state(OT208Machine(a.firmware,a.profile),a.archive)
    memory=m.diagnostic_memory_read(0,0x100000),m.diagnostic_memory_read(0x40000000,0xA000)
    previous=deepcopy(m.sim_dma._completed)
    m.run(1,quantum=2)
    assert m.cpu.reg(15)==0x081A94D8
    assert m.sim_dma.snapshot()['accepted_starts']==2 and m.sim_dma._completed==previous
    assert m.virtual_sim_card.snapshot()['dma_request']['receive_request']['phase']=='receiving'
    assert m.virtual_sim_card.card.transactions==1 and not m.virtual_sim_card.irq_asserted
    assert memory==(m.diagnostic_memory_read(0,0x100000),m.diagnostic_memory_read(0x40000000,0xA000))
    path=tmp_path/'receive-pending.ppst'
    save_state(m,path)
    clone=load_state(OT208Machine(a.firmware,a.profile),path)
    assert compare(m,clone)['equal']
    assert clone.sim_dma._receive.__self__ is clone.virtual_sim_card and clone.sim_dma._write.__self__ is clone


def test_unchanged_native_receive_fills22_bytes_then_native_sim_driver_handles_result(actual,tmp_path):
    a=actual
    m=load_state(OT208Machine(a.firmware,a.profile),a.archive)
    first=deepcopy(m.sim_dma._completed)
    expected=m.virtual_sim_card.card.file_status(0x7F20)
    def stop(uc,pc,size,user):
        if len(m.sim_dma._completed)==2:
            m.pending=('stop','native_receive_done_before_stop');uc.emu_stop()
    hook=m.uc.hook_add(UC_HOOK_CODE,stop,begin=0x08187C48,end=0x08187C48)
    result=None
    for _ in range(200):
        result=m.run(1,quantum=10000)
        if result!='budget_exhausted':break
    m.uc.hook_del(hook)
    assert result=='native_receive_done_before_stop'
    assert m.virtual_sim_card.card.transactions==2 and m.sim_dma._completed[:1]==first
    assert m.diagnostic_memory_read(0x247A8,22)==expected
    token=m.virtual_sim_card.snapshot()['dma_request']['receive_request']
    assert token['transferred_bytes']==22 and token['transferred_payload']==expected.hex()
    assert token['phase']=='data-transferred' and m.virtual_sim_card.snapshot()['registers']['0x80140064']==0
    assert not m.virtual_sim_card.irq_asserted # Original native handler consumed T0END and masked its IRQ.
    assert m.sim_dma.read_override(START,4,pc=m.cpu.reg(15))==0x8000
    path=tmp_path/'receive-complete.ppst'
    save_state(m,path)
    clone=load_state(OT208Machine(a.firmware,a.profile),path)
    assert compare(m,clone)['equal']
    assert clone.diagnostic_memory_read(0x247A8,22)==expected
    before=deepcopy((m.virtual_sim_card.snapshot(),m.board.dma.snapshot(),m.sim_dma._completed[0]))
    m.run(1,quantum=5) # Original STOP0, ACK8000 and BX LR; no extra card data/reply.
    assert m.cpu.reg(15)==0x081A952A
    assert m.sim_dma._completed[1]['stop_pc']==0x08187C48
    assert m.sim_dma._completed[1]['ack_pc']==0x08187C4E
    assert m.sim_dma.read_override(START,4,pc=m.cpu.reg(15))==0
    assert before==(m.virtual_sim_card.snapshot(),m.board.dma.snapshot(),m.sim_dma._completed[0])
    after=tmp_path/'receive-native-cleanup.ppst'
    save_state(m,after)
    assert compare(m,load_state(OT208Machine(a.firmware,a.profile),after))['equal']


def test_actual_refill_gap_keeps_partial_bytes_and_history_in_complete_state(actual,tmp_path):
    a=actual
    m=load_state(OT208Machine(a.firmware,a.profile),a.archive)
    for _ in range(200):
        m.run(1,quantum=10000)
        pending=m.sim_dma._pending
        if pending is not None and type(pending['payload']) is bytearray and len(pending['payload'])==16:
            break
    else:pytest.fail('native receive did not reach its actual sixteen-byte refill gap')
    m.run(1,quantum=1) # Ordinary native deadline gate settles while the peer refill is still pending.
    assert len(m.sim_dma._pending['payload'])==16 and not m.deadline_gate.active
    assert not m.virtual_sim_card.irq_asserted
    assert m.virtual_sim_card.snapshot()['registers']['0x80140064']==6
    expected=m.virtual_sim_card.card.file_status(0x7F20)
    assert m.diagnostic_memory_read(0x247A8,16)==expected[:16]
    path=tmp_path/'receive-sixteen-bytes.ppst'
    save_state(m,path)
    clone=load_state(OT208Machine(a.firmware,a.profile),path)
    assert compare(m,clone)['equal']
    assert clone.sim_dma._pending['payload']==bytearray(expected[:16])
    assert clone.virtual_sim_card.snapshot()['wire_remaining']==6
