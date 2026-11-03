"""First native SIM DMA send; isolated controller doubles are labelled below."""
from copy import deepcopy
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.sim_dma import SIMDMAChannel, START, REMAINING, CHANNEL_BASE, ACK
from ot208.dma_idle import DMAIdleStatus
from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from tests.ot208_state_comparison import compare


@pytest.fixture(scope='module')
def actual():
    image, archive = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_SIM_DMA_START_STATE')
    if not image or not archive:
        pytest.skip('external unlocked firmware and genuine first DMA start archive required')
    archive = Path(archive)
    diagnostic = json.loads((archive.parent/'diagnostic.json').read_text())
    profile = OT208Profile(**diagnostic['settings'])
    machine = load_state(OT208Machine(image,profile),archive)
    assert machine.cpu.reg(15) == 0x080DC5E2 and machine.instruction_clock() == 86030465
    assert machine.device_clock() == 97555547
    return SimpleNamespace(machine=machine,firmware=image,profile=profile,archive=archive)


@pytest.fixture
def f(actual):
    """Actual metadata with explicit clock/controller/invalidation test doubles."""
    m = actual.machine
    f = SimpleNamespace(image=bytearray(m.firmware.data),
        low=bytearray(m.diagnostic_memory_read(0,0x100000)),
        sram=bytearray(m.diagnostic_memory_read(0x40000000,0xA000)),
        regs=[m.cpu.reg(n) for n in range(16)],card=deepcopy(m.virtual_sim_card.snapshot()),
        idle=deepcopy(m.board.dma.snapshot()),ticks=m.device_clock(),moved=[],started=[])
    def read(address,size):
        for base,data in ((0,f.low),(0x40000000,f.sram),(0x08000000,f.image)):
            if base <= address < address+size <= base+len(data):
                return bytes(data[address-base:address-base+size])
        pytest.fail('DMA source attempted a device read')
    def start(expected_previous):
        assert expected_previous == 0
        f.started.append(True)
        f.idle.update(known_quiet=False,accepted_dma_starts=1)
    def transmit(payload,*,request_sha256):
        f.moved.append((payload,request_sha256))
        f.card['dma_request'].update(phase='payload-transferred',transferred_payload=payload.hex())
    f.kwargs = dict(memory_read=read,registers=lambda n:f.regs[n],card_snapshot=lambda:f.card,
        idle_snapshot=lambda:f.idle,clock=lambda:f.ticks,card_transmit=transmit,on_start=start,
        byte_delay=lambda:m.virtual_sim_card._byte_delay)
    f.owner = SIMDMAChannel(m.firmware.data,enabled=True,**f.kwargs)
    for field in ('_registers','_records','_card_proof','_idle_proof'):
        setattr(f.owner,field,deepcopy(getattr(m.sim_dma,field)))
    return f


def start(f,**changes):
    return f.owner.write_override(**(dict(address=START,width=4,value=0x8000,
        pc=0x080DC5E2,sp=0x245CC)|changes))


def test_real_ins_captured_waiting_token_does_not_move_bytes_or_publish_apdu_reply(actual):
    m=actual.machine
    token=m.virtual_sim_card.snapshot()['dma_request']
    assert token['phase']=='awaiting-payload' and token['value']==0x1A4 and token['pc']==0x081A94A6
    assert token['transferred_payload'] is None and m.virtual_sim_card.next_deadline() is None
    assert m.virtual_sim_card.card.transactions==0 and m.sim_dma.snapshot()['accepted_starts']==0
    assert not m.virtual_sim_card.irq_asserted


def test_start_is_original_word_only_and_positive_time_precedes_device_to_device_payload(f):
    before=bytes(f.low),bytes(f.sram)
    assert start(f)
    assert f.started==[True] and f.moved==[]
    deadline=f.owner.next_deadline()
    assert deadline>f.ticks
    assert f.owner.read_override(0x80030000,4,pc=0)==0x100
    assert f.owner.read_override(REMAINING,4,pc=0)==2
    f.ticks=deadline-1
    assert not f.owner.advance() and f.moved==[]
    f.ticks=deadline
    assert f.owner.advance() and f.moved[0][0]==b'\x7f\x20'
    assert not f.owner.advance() and len(f.moved)==1
    assert f.owner.read_override(START,4,pc=0)==0x8000 # Primary: STR never self-clears.
    assert f.owner.read_override(0x80030000,4,pc=0)==0
    assert f.owner.read_override(REMAINING,4,pc=0)==0
    assert before==(bytes(f.low),bytes(f.sram))
    f.owner.validate_state()
    with pytest.raises(Trap): start(f)


@pytest.mark.parametrize('changes',[dict(width=2),dict(width=True),dict(value=True),
    dict(pc=0x080DC5E4),dict(sp=0x245D4)])
def test_wrong_access_or_native_frame_cannot_start(f,changes):
    before=f.owner.snapshot()
    with pytest.raises(Trap):start(f,**changes)
    assert f.owner.snapshot()==before and f.started==f.moved==[]


@pytest.mark.parametrize('reg,value',[(0,0),(1,CHANNEL_BASE+4),(2,0),(4,4),(14,0)])
def test_actual_channel_address_calculation_and_call_return_required(f,reg,value):
    f.regs[reg]=value
    with pytest.raises(Trap):start(f)
    assert f.started==f.moved==[]


@pytest.mark.parametrize('address',[0x245D0,0x2476D,0x080DC5E2,0x081A94A6])
def test_native_saved_caller_original_code_and_payload_required(f,address):
    target,offset=(f.image,address-0x08000000) if address>=0x08000000 else (f.low,address)
    target[offset]^=1
    with pytest.raises(Trap):start(f)
    assert f.started==f.moved==[]


@pytest.mark.parametrize('field,value',[('phase','payload-transferred'),('header','a0a4000003'),
    ('data_length',True),('dma_configuration_sha256','0'*64)])
def test_waiting_request_provenance_cannot_be_replayed_or_replaced(f,field,value):
    f.card['dma_request'][field]=value
    with pytest.raises(Trap):start(f)
    assert f.started==f.moved==[]


@pytest.mark.parametrize('field,value',[('known_quiet',False),('accepted_dma_starts',1),('quiet_stop_pending',True)])
def test_old_reset_idle_authority_must_be_genuinely_retired_once(f,field,value):
    f.idle[field]=value
    with pytest.raises(Trap):start(f)
    assert f.started==f.moved==[]


def test_retired_old_idle_cannot_return_reset_zero_or_accept_quiet_controls():
    idle=DMAIdleStatus()
    idle.record_external_transfer_start()
    assert idle.snapshot()['accepted_dma_starts']==1 and not idle.snapshot()['known_quiet']
    with pytest.raises(Trap):idle.read_override(0x80030000,4)
    with pytest.raises(Trap):idle.write_override(START,4,0)
    with pytest.raises(Trap):idle.record_external_transfer_start()


@pytest.mark.parametrize('width',[1,2,True])
def test_active_dma_never_widens_status_accesses(f,width):
    start(f)
    with pytest.raises(Trap):f.owner.read_override(START,width,pc=0)


def test_clock_regression_cannot_deliver_payload(f):
    start(f)
    f.ticks-=1
    with pytest.raises(Trap):f.owner.advance()
    assert f.moved==[]


def test_changed_source_before_transfer_deadline_stays_diagnostic_without_stale_payload(f):
    start(f)
    f.low[0x2476D]^=1
    f.ticks=f.owner.next_deadline()
    before=f.owner.snapshot()
    with pytest.raises(Trap):f.owner.advance()
    assert f.owner.snapshot()==before and f.moved==[]


@pytest.mark.parametrize('completed',[False,True])
def test_archive_phase_must_match_actual_device_to_device_delivery(f,completed):
    start(f)
    if completed:
        f.ticks=f.owner.next_deadline()
        f.owner.advance()
        f.card['dma_request'].update(phase='awaiting-payload',transferred_payload=None)
    else:
        f.card['dma_request'].update(phase='payload-transferred',transferred_payload='7f20')
    with pytest.raises(ValueError):f.owner.validate_state()


def test_normal_archive_runs_actual_one_word_start_and_roundtrips_entire_pending_transfer(actual,tmp_path):
    m=load_state(OT208Machine(actual.firmware,actual.profile),actual.archive)
    before=(m.diagnostic_memory_read(0,0x100000),m.diagnostic_memory_read(0x40000000,0xA000))
    # One actual store, its normal deadline gate, then the native leaf POP.
    m.run(1,quantum=2)
    assert m.cpu.reg(15)==0x081A94D8
    assert m.sim_dma.snapshot()['accepted_starts']==1 and m.sim_dma.next_deadline()>m.device_clock()
    assert m.virtual_sim_card.card.transactions==0 and not m.virtual_sim_card.irq_asserted
    assert m.virtual_sim_card.snapshot()['dma_request']['phase']=='awaiting-payload'
    assert m.board.dma.snapshot()['accepted_dma_starts']==1
    assert before==(m.diagnostic_memory_read(0,0x100000),m.diagnostic_memory_read(0x40000000,0xA000))
    state=tmp_path/'sim-dma-active.ppst'
    save_state(m,state)
    clone=load_state(OT208Machine(actual.firmware,actual.profile),state)
    assert compare(m,clone)['equal']
    assert clone.sim_dma._transmit.__self__ is clone.virtual_sim_card
    assert clone.sim_dma._on_start.__self__ is clone.board.dma


def test_pending_archive_cannot_drop_a_new_required_waiting_token(actual,tmp_path):
    from zipfile import ZipFile,ZIP_DEFLATED
    import hashlib
    source=actual.archive
    target=tmp_path/'missing-token.ppst'
    with ZipFile(source) as z:
        entries={name:z.read(name) for name in z.namelist()}
    name=next(name for name in entries if name.endswith('manifest.json'))
    manifest=json.loads(entries[name])
    card=next(node for node in manifest['graph']['nodes'] if node.get('cls')=='ot208.virtual_sim_card.VirtualSIMCard')
    del card['attrs']['_dma_request']
    entries[name]=json.dumps(manifest).encode()
    with ZipFile(target,'w',ZIP_DEFLATED) as z:
        for n,data in entries.items():z.writestr(n,data)
    with pytest.raises(ValueError,match='Incomplete'):
        load_state(OT208Machine(actual.firmware,actual.profile),target)


@pytest.fixture(scope='module')
def actual_stop(actual):
    path=os.environ.get('OT208_SIM_DMA_STOP_STATE')
    if not path:pytest.skip('genuine native post-response stop checkpoint required')
    archive=Path(path)
    diagnostic=json.loads((archive.parent/'diagnostic.json').read_text())
    profile=OT208Profile(**diagnostic['settings'])
    m=load_state(OT208Machine(actual.firmware,profile),archive)
    assert m.cpu.reg(15)==0x08187C48 and m.instruction_clock()==86175168
    assert m.virtual_sim_card.card.selected==0x7F20 and m.virtual_sim_card.card.transactions==1
    return SimpleNamespace(machine=m,firmware=actual.firmware,profile=profile,archive=archive)


def test_genuine_native_stop_ack_preserves_card_result_old_reset_history_and_complete_archive(actual_stop,tmp_path):
    a=actual_stop
    m=load_state(OT208Machine(a.firmware,a.profile),a.archive)
    before=deepcopy((m.virtual_sim_card.snapshot(),m.board.dma.snapshot()))
    memory=m.diagnostic_memory_read(0,0x100000),m.diagnostic_memory_read(0x40000000,0xA000)
    assert m.sim_dma.read_override(START,4,pc=m.cpu.reg(15))==0x8000
    m.run(1,quantum=4)
    assert m.cpu.reg(15)==0x08187C50
    record=m.sim_dma.snapshot()['completed_transfers'][0]
    assert record['stop_pc']==0x08187C48 and record['ack_pc']==0x08187C4E
    assert m.sim_dma.read_override(START,4,pc=m.cpu.reg(15))==0
    assert before==(m.virtual_sim_card.snapshot(),m.board.dma.snapshot())
    assert memory==(m.diagnostic_memory_read(0,0x100000),m.diagnostic_memory_read(0x40000000,0xA000))
    # Settle the post-write deadline gate by executing the original BX LR.
    m.run(1,quantum=1)
    target=tmp_path/'first-select-stopped.ppst'
    save_state(m,target)
    clone=load_state(OT208Machine(a.firmware,a.profile),target)
    assert compare(m,clone)['equal']


@pytest.mark.parametrize('changes',[dict(width=2),dict(value=True),dict(value=0x8000),
    dict(pc=0x08187C4A),dict(sp=0x245CC)])
def test_actual_postresponse_stop_remains_width_value_pc_and_frame_guarded(actual_stop,changes):
    m=actual_stop.machine
    owner=m.sim_dma
    before=owner.snapshot()
    with pytest.raises(Trap):owner.write_override(**(dict(address=START,width=4,value=0,
        pc=0x08187C48,sp=0x245D4)|changes))
    assert owner.snapshot()==before


def test_no_ack_without_actual_stop(actual_stop):
    owner=actual_stop.machine.sim_dma
    before=owner.snapshot()
    with pytest.raises(Trap):owner.write_override(ACK,4,0x8000,pc=0x08187C4E,sp=0x245D4)
    assert owner.snapshot()==before


def test_genuine_next_get_response_setup_is_only_two_cpu_control_writes(actual,tmp_path):
    value=os.environ.get('OT208_SIM_GET_RESPONSE_SETUP_STATE')
    if not value:pytest.skip('genuine first GET RESPONSE setup archive required')
    archive=Path(value)
    profile=OT208Profile(**json.loads((archive.parent/'diagnostic.json').read_text())['settings'])
    m=load_state(OT208Machine(actual.firmware,profile),archive)
    before=deepcopy((m.virtual_sim_card.snapshot(),m.board.dma.snapshot()))
    memory=m.diagnostic_memory_read(0,0x100000),m.diagnostic_memory_read(0x40000000,0xA000)
    assert m.cpu.reg(15)==0x08187C48 and m.cpu.reg(14)==0x081A933D
    m.run(1,quantum=4)
    assert m.cpu.reg(15)==0x08187C50
    record=m.sim_dma.snapshot()['completed_transfers'][0]
    assert record['next_setup_stop_pc']==0x08187C48 and record['next_setup_ack_pc']==0x08187C4E
    assert m.sim_dma.snapshot()['accepted_starts']==1
    assert before==(m.virtual_sim_card.snapshot(),m.board.dma.snapshot())
    assert memory==(m.diagnostic_memory_read(0,0x100000),m.diagnostic_memory_read(0x40000000,0xA000))
    m.run(1,quantum=1)
    target=tmp_path/'get-response-setup.ppst'
    save_state(m,target)
    clone=load_state(OT208Machine(actual.firmware,profile),target)
    assert compare(m,clone)['equal']
