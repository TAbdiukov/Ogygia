"""Third real native SELECT over the explicitly synthetic local TEST SIM."""
from copy import copy,deepcopy
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from unicorn import UC_HOOK_CODE

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.virtual_sim_card import INS,DATA,COUNT,CONFIG,CONTROL,T0END
from ot208.sim_dma import START,ACK
from ot208.dma_idle import DMAIdleStatus
from phoneemu.errors import Trap
from phoneemu.savestates import load_state,save_state
from tests.ot208_state_comparison import compare


@pytest.fixture(scope='module')
def actual():
    fw,path=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_SIM_LATER_SELECT_STATE')
    run=os.environ.get('OT208_SIM_LATER_SELECT_RUN')
    if not fw or not path or not run:pytest.skip('external image, third SELECT pre-INS and genuine current transport capture required')
    path=Path(path);profile=OT208Profile(**json.loads((path.parent/'diagnostic.json').read_text())['settings'])
    m=load_state(OT208Machine(fw,profile),path)
    assert m.cpu.reg(15)==0x081A94A6 and m.instruction_clock()==87950542
    assert m.virtual_sim_card._commands==2 and m.virtual_sim_card._atr_events==2
    return SimpleNamespace(machine=m,fw=fw,path=path,profile=profile,base=path.parent.parent,run=Path(run))


def load(a,leaf=None,name=None):
    p=a.path if leaf is None else a.run/({
        'third-command-start':'pre-start.ppst','third-command-result':'pre-cleanup.ppst',
        'fourth-command-ins':'fourth-pre-ins.ppst'}[leaf])
    return load_state(OT208Machine(a.fw,a.profile),p)


def isolated(m):
    """Actual retained metadata with explicit memory/register/clock/IRQ doubles."""
    f=SimpleNamespace(image=m.firmware.data,low=bytearray(m.diagnostic_memory_read(0,0x100000)),
        sram=bytearray(m.diagnostic_memory_read(0x40000000,0xA000)),regs=[m.cpu.reg(n)for n in range(16)],
        tick=m.device_clock(),irq=[])
    def read(a,n):
        for base,data in ((0,f.low),(0x40000000,f.sram),(0x08000000,f.image)):
            if base<=a<a+n<=base+len(data):return bytes(data[a-base:a-base+n])
        pytest.fail('protocol proof attempted MMIO')
    def clone(model):
        result=copy(model)
        for k,v in vars(result).copy().items():
            if not callable(v):setattr(result,k,deepcopy(v))
        result._read,result._regs=read,lambda n:f.regs[n]
        return result
    f.card,f.dma=clone(m.virtual_sim_card),clone(m.sim_dma)
    f.idle=copy(m.board.dma)
    for k,v in vars(f.idle).copy().items():setattr(f.idle,k,deepcopy(v))
    f.card._dma=f.dma.snapshot;f.card._clock=lambda:f.tick;f.card._on_irq=f.irq.append
    f.dma._card=f.card.snapshot;f.dma._idle=f.idle.snapshot;f.dma._clock=lambda:f.tick
    f.dma._transmit=f.card.accept_dma_transmit;f.dma._on_start=f.idle.record_external_transfer_start
    f.dma._delay=lambda:f.card._byte_delay
    return f


@pytest.fixture
def f(actual):return isolated(actual.machine)


@pytest.fixture
def start_fixture(actual):return isolated(load(actual,'third-command-start','pre-start.ppst'))


def issue(f,**changes):
    return f.card.write_override(**(dict(address=INS,width=2,value=0x1A4,pc=0x081A94A6,sp=0x245D4)|changes))


def start(f,**changes):
    return f.dma.write_override(**(dict(address=START,width=4,value=0x8000,pc=0x080DC5E2,sp=0x245CC)|changes))


def test_fresh_ins_appends_token_without_overwriting_old_requests_or_card_results(f):
    first=deepcopy(f.card._dma_request)
    card=deepcopy(f.card.card.snapshot());dma=f.dma.snapshot()
    assert issue(f)
    token=f.card.current_send_request()
    assert token['command_serial']==3 and token['phase']=='awaiting-payload'
    assert token['source_payload']=='7f20' and token['source_address']==0x2476D
    assert token['device_tick']==f.tick  # Isolated callback time; native store advances the real clock.
    assert {k:v for k,v in f.card._dma_request.items() if k!='later_requests'}==first
    assert f.card.card.snapshot()==card and f.dma.snapshot()==dma
    assert f.card._commands==2 and f.card.next_deadline() is None and f.irq==[]
    token['device_tick']=0
    assert f.card.current_send_request()['device_tick']!=0
    f.card.validate_state();f.dma.validate_state()


@pytest.mark.parametrize('bad',['width','pc','sp','serial','atr','deactivate','legacy','header','P3','config',
    'native-code','source-header','prior-stop','program-count','program-direction'])
def test_unproved_ins_is_atomic_without_t0_result(f,bad):
    args={}
    if bad=='width':args['width']=4
    elif bad=='pc':args['pc']=0x081A94A8
    elif bad=='sp':args['sp']=0x245D8
    elif bad=='serial':f.card._commands=3
    elif bad=='atr':f.card._atr_events=1
    elif bad=='deactivate':f.card._deactivations=0
    elif bad=='legacy':f.card._dma_request.pop('legacy_activation')
    elif bad=='header':f.card._tx[3]=1
    elif bad=='P3':f.card._registers[0x80140064]=3
    elif bad=='config':f.card._registers[CONFIG]=0x283
    elif bad=='native-code':f.image=f.image[:0x1A9496]+bytes([f.image[0x1A9496]^1])+f.image[0x1A9497:]
    elif bad=='source-header':f.low[0x24768]^=1
    elif bad=='prior-stop':f.dma._completed[-1]['next_command_setup'].pop('configure_ack_pc')
    elif bad=='program-count':f.dma._records.pop()
    else:f.dma._records[-3]['transfer_kind']='receive'
    before=f.card.snapshot(),f.dma.snapshot(),f.card.card.snapshot()
    with pytest.raises(Trap):issue(f,**args)
    assert (f.card.snapshot(),f.dma.snapshot(),f.card.card.snapshot())==before and f.irq==[]


@pytest.mark.parametrize('address,value',[(DATA,0),(COUNT,1),(CONTROL,0),(CONFIG,0x283)])
def test_pending_later_send_cannot_be_stolen_flushed_or_reconfigured(f,address,value):
    assert issue(f)
    before=f.card.snapshot();f.regs[15]=0x081A94A8
    with pytest.raises(Trap):f.card.write_override(address,2,value,pc=f.regs[15],sp=0x245D4)
    assert f.card.snapshot()==before


def test_later_start_moves_bytes_only_after_positive_time_and_old_receive_does_not_suppress_t0end(start_fixture):
    f=start_fixture
    old=deepcopy(f.dma._completed)
    assert start(f)
    assert f.idle.accepted_dma_starts==3 and f.card._commands==2
    assert f.dma._completed==old and f.irq==[]
    f.dma.validate_state();f.card.validate_state()
    f.tick=f.dma.next_deadline()-1
    assert not f.dma.advance() and f.card._commands==2
    f.tick+=1
    assert f.dma.advance() and len(f.dma._completed)==3
    assert f.card._commands==2 and f.card._scheduled['kind']=='t0'
    assert f.card._dma_request['receive_request']['phase']=='data-transferred'
    assert not f.card._latched&T0END
    f.tick=f.card.next_deadline();f.card.advance()
    assert f.card._commands==3 and f.card.card.selected==0x7F20
    assert f.card._registers[0x80140068]==0x9F and f.card._registers[0x8014006C]==22
    assert f.card._latched&T0END and f.irq==[True]
    assert f.dma._registers[START]==0x8000
    f.card.validate_state();f.dma.validate_state()


@pytest.mark.parametrize('bad',['width','pc','sp','run-stop','run-ack','request','source','count','idle'])
def test_later_start_needs_real_current_token_and_native_run_history(start_fixture,bad):
    f=start_fixture;args={}
    if bad=='width':args['width']=2
    elif bad=='pc':args['pc']=0x080DC5E4
    elif bad=='sp':args['sp']=0x245D4
    elif bad in ('run-stop','run-ack'):f.dma._completed[-1]['next_command_setup'].pop(bad.replace('-','_')+'_pc')
    elif bad=='request':f.card._dma_request['later_requests'][-1]['device_tick']+=1
    elif bad=='source':f.low[0x2476D]^=1
    elif bad=='count':f.dma._registers[0x80030510]=3
    else:f.idle.accepted_dma_starts=1
    before=f.dma.snapshot(),f.card.snapshot(),f.idle.accepted_dma_starts
    with pytest.raises(Trap):start(f,**args)
    assert (f.dma.snapshot(),f.card.snapshot(),f.idle.accepted_dma_starts)==before


@pytest.mark.parametrize('bad',['phase','hash','historical-config','idle-receipt','clock','source-mutation'])
def test_pending_state_and_transfer_never_reconstruct_stale_provenance(start_fixture,bad):
    f=start_fixture;assert start(f)
    token=f.card._dma_request['later_requests'][-1]
    if bad=='phase':token['phase']='payload-transferred';token['transferred_payload']='7f20'
    elif bad=='hash':f.dma._active['card_request_sha256']='0'*64
    elif bad=='historical-config':token['dma_configuration_sha256']='0'*64
    elif bad=='idle-receipt':f.idle.recent[-1]['native_request_sha256']='0'*64
    elif bad=='clock':f.dma._pending['deadline']=f.dma._active['start_tick']
    else:
        f.low[0x2476D]^=1;f.tick=f.dma.next_deadline()
        with pytest.raises(Trap):f.dma.advance()
        assert len(f.dma._completed)==2
        return
    with pytest.raises(ValueError):f.dma.validate_state()


def stop_at(m,pc,condition=lambda:True):
    def stop(u,address,size,user):
        if condition() and (m.pending is None or m.pending[0]=='stop'):
            m.pending=('stop','native_later_SIM_boundary');u.emu_stop()
    h=m.uc.hook_add(UC_HOOK_CODE,stop,begin=pc,end=pc)
    try:assert m.run(40000,quantum=500)=='native_later_SIM_boundary'
    finally:m.uc.hook_del(h)


def test_real_native_start_pending_roundtrip_and_functional_dma_unknown_guard(actual,tmp_path):
    m=load(actual,'third-command-start','pre-start.ppst')
    assert m.sim_dma._read.__self__ is m and m.sim_dma._read.__func__ is OT208Machine.read
    with pytest.raises(Trap):m.sim_dma._read(0x245D4,2)
    memory=m.diagnostic_memory_read(0,0x100000),m.diagnostic_memory_read(0x40000000,0xA000)
    assert m.run(1,quantum=2)=='budget_exhausted'
    assert m.cpu.reg(15)==0x081A94D8 and m.sim_dma.next_deadline()>m.device_clock()
    assert m.virtual_sim_card._commands==2 and m.board.dma.accepted_dma_starts==3
    assert memory==(m.diagnostic_memory_read(0,0x100000),m.diagnostic_memory_read(0x40000000,0xA000))
    target=tmp_path/'third-native-start.ppst';save_state(m,target)
    clone=load_state(OT208Machine(actual.fw,actual.profile),target)
    result=compare(m,clone);assert result['equal'],result['differences']
    assert clone.sim_dma._read.__self__ is clone
    assert clone.sim_dma._on_start.__self__ is clone.board.dma


def test_original_sim_irq_driver_result_cleanup_and_fourth_request_preserve_all_histories(actual,tmp_path):
    m=load(actual)
    old=deepcopy(m.virtual_sim_card._dma_request)
    initial=deepcopy(m.sim_dma._completed)
    stop_at(m,0x08187C48,lambda:len(m.sim_dma._completed)==3)
    assert m.instruction_clock()==88095269 and m.device_clock()==99620351
    assert m.virtual_sim_card._commands==3 and m.virtual_sim_card._status_reads==18
    assert m.virtual_sim_card._registers[0x80140068]==0x9F and m.virtual_sim_card._registers[0x8014006C]==22
    assert not m.virtual_sim_card.irq_asserted
    target=tmp_path/'third-result-before-cleanup.ppst';save_state(m,target)
    clone=load_state(OT208Machine(actual.fw,actual.profile),target)
    result=compare(m,clone);assert result['equal'],result['differences']
    stop_at(clone,0x081A94A6)
    assert clone.instruction_clock()==88096982 and len(clone.sim_dma._records)==12
    assert clone.virtual_sim_card._tx==[0xA0,0xC0,0,0,22]
    assert clone.sim_dma._completed[-1]['stop_pc']==0x08187C48
    assert clone.sim_dma._completed[-1]['ack_pc']==0x08187C4E
    assert {k:v for k,v in clone.virtual_sim_card._dma_request.items() if k!='later_requests'}==old
    assert clone.sim_dma._completed[0]==initial[0]
    second=deepcopy(clone.sim_dma._completed[1]);second.pop('next_command_setup')
    baseline=deepcopy(initial[1]);baseline.pop('next_command_setup')
    assert second==baseline
    assert clone.opaque_sim_t0_diagnostics.snapshot()['admitted_opaque_reads']==8
    assert clone.opaque_sim_t0_diagnostics.snapshot()['known_overwrite_bytes']==30
    target2=tmp_path/'fourth-INS-unissued.ppst';save_state(clone,target2)
    restored=load_state(OT208Machine(actual.fw,actual.profile),target2)
    result=compare(clone,restored);assert result['equal'],result['differences']


@pytest.mark.parametrize('bad',['replay','future','reset','bool','missing-proof','bad-proof','bad-count'])
def test_retired_idle_owner_requires_exact_cursor_and_fresh_native_proof(bad):
    idle=DMAIdleStatus();idle.record_external_transfer_start();idle.record_external_transfer_start(1)
    args=dict(expected_previous=2,native_request_sha256='a'*64,native_configuration_writes=9)
    if bad=='replay':args['expected_previous']=1
    elif bad=='future':args['expected_previous']=3
    elif bad=='reset':args['expected_previous']=0
    elif bad=='bool':args['expected_previous']=True
    elif bad=='missing-proof':args.pop('native_request_sha256')
    elif bad=='bad-proof':args['native_request_sha256']='g'*64
    else:args['native_configuration_writes']=6
    before=idle.accepted_dma_starts,idle.known_quiet
    with pytest.raises(Trap):idle.record_external_transfer_start(**args)
    assert (idle.accepted_dma_starts,idle.known_quiet)==before
