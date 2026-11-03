"""Fresh fourth GET RESPONSE; exact local bytes, original native driver."""
from copy import deepcopy
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.virtual_sim_card import INS,DATA,COUNT,CONFIG,T0END
from ot208.sim_dma import START
from phoneemu.errors import Trap
from phoneemu.savestates import load_state,save_state
from tests.ot208_state_comparison import compare
from tests.test_ot208_sim_later_select import isolated,stop_at


@pytest.fixture(scope='module')
def actual():
    fw,path,run=(os.environ.get(k)for k in ('OT208_UNLOCKED_FIRMWARE','OT208_SIM_LATER_RECEIVE_STATE',
                                          'OT208_SIM_LATER_RECEIVE_RUN'))
    if not fw or not path or not run:pytest.skip('external image and genuine fourth receive archives required')
    path=Path(path);d=json.loads(path.with_name('fourth-pre-ins-diagnostic.json').read_text())
    profile=OT208Profile(**d['settings']);m=load_state(OT208Machine(fw,profile),path)
    assert m.cpu.reg(15)==0x081A94A6 and m.instruction_clock()==88096982
    assert m.virtual_sim_card._commands==3 and m.virtual_sim_card._tx==[0xA0,0xC0,0,0,22]
    return SimpleNamespace(fw=fw,path=path,profile=profile,run=Path(run),machine=m)


def load(a,name=None):return load_state(OT208Machine(a.fw,a.profile),a.path if name is None else a.run/(name+'.ppst'))


def fixture(m):
    f=isolated(m);f.moved=[]
    f.dma._receive=f.card.dma_receive_port
    def write(a,b):
        f.moved.append((a,bytes(b)));f.low[a:a+len(b)]=b
    f.dma._write=write
    return f


@pytest.fixture
def f(actual):return fixture(actual.machine)


@pytest.fixture
def ready(actual):return fixture(load(actual,'pre-start'))


def issue(f,**changes):return f.card.write_override(**(dict(address=INS,width=2,value=0xC0,
    pc=0x081A94A6,sp=0x245D4)|changes))


def start(f,**changes):return f.dma.write_override(**(dict(address=START,width=4,value=0x8000,
    pc=0x080DC5E2,sp=0x245CC)|changes))


def test_request_plans_only_exact_known_local_data_and_preserves_every_old_token(f):
    before=deepcopy(f.card._dma_request)
    assert issue(f)
    row=f.card._dma_request['later_requests'][-1]
    assert row['command_serial']==4 and row['phase']=='awaiting-start' and row['data_length']==22
    assert len(bytes.fromhex(row['planned_response']))==22 and row['transferred_bytes']==0
    assert f.card._commands==3 and f.moved==[] and f.irq==[]
    after=deepcopy(f.card._dma_request);after['later_requests'].pop()
    assert after==before
    f.card.validate_state();f.dma.validate_state()


@pytest.mark.parametrize('bad',['short','long','status-error'])
def test_expected_p3_never_fabricates_missing_or_error_response_bytes(f,bad):
    # Explicit isolated private-plan mutation, not a runtime card input.
    event=f.card._plan_t0(0xC0)
    if bad=='short':event['payload']=event['payload'][:-1]
    elif bad=='long':event['payload']+=b'\0'
    else:event['status']=(0x94,0x04)
    before=f.card.snapshot(),f.dma.snapshot()
    with pytest.raises(Trap):f.card._plan_later_receive(0xC0,pc=0x081A94A6,sp=0x245D4,event=event)
    assert (f.card.snapshot(),f.dma.snapshot())==before and f.irq==[]


@pytest.mark.parametrize('bad',['width','pc','sp','P3','counter','previous-phase','descriptor','setup','header',
    'receive-argument','code'])
def test_receive_ins_requires_fresh_native_configuration_and_exact_response_context(f,bad):
    args={}
    if bad=='width':args['width']=4
    elif bad=='pc':args['pc']=0x081A94A8
    elif bad=='sp':args['sp']=0x245F4
    elif bad=='P3':f.card._registers[0x80140064]=21
    elif bad=='counter':f.card._commands=4
    elif bad=='previous-phase':f.card._dma_request['later_requests'][-1]['phase']='awaiting-payload'
    elif bad=='descriptor':f.dma._registers[0x80030510]=21
    elif bad=='setup':f.dma._completed[-1]['next_command_setup'].pop('configure_ack_pc')
    elif bad=='header':f.card._tx[3]=1
    elif bad=='receive-argument':f.regs[6]=21
    else:f.image=f.image[:0x1A9496]+bytes([f.image[0x1A9496]^1])+f.image[0x1A9497:]
    before=f.card.snapshot(),f.dma.snapshot()
    with pytest.raises(Trap):issue(f,**args)
    assert (f.card.snapshot(),f.dma.snapshot())==before


def receive_all(f):
    expected=bytes.fromhex(f.card._dma_request['later_requests'][-1]['planned_response'])
    assert start(f);f.card.validate_state();f.dma.validate_state()
    f.tick=f.dma.next_deadline();assert not f.dma.advance()
    assert f.moved==[] and f.card._commands==3
    f.tick=f.card.next_deadline();f.card.advance()
    for _ in range(16):
        f.dma.advance();f.tick+=1
    assert len(f.moved)==16 and not f.card._latched&T0END and f.irq==[]
    f.card.validate_state();f.dma.validate_state()
    assert not f.dma.advance()
    f.tick=f.card.next_deadline();f.card.advance()
    for _ in range(6):f.dma.advance();f.tick+=1
    assert b''.join(b for _,b in f.moved)==expected
    assert [a for a,_ in f.moved]==list(range(0x247A8,0x247A8+22))
    assert f.card._latched&T0END and f.irq==[True]
    assert f.card._registers[0x80140064]==0 and f.card._data_reads==48
    assert f.dma._registers[START]==0x8000 and len(f.dma._completed)==4
    f.card.validate_state();f.dma.validate_state()
    return expected


def test_actual_16_plus6_progression_waits_for_refill_and_preserves_previous_transfers(ready):
    f=ready;old=deepcopy(f.dma._completed)
    receive_all(f)
    assert f.dma._completed[:3]==old


@pytest.mark.parametrize('bad',['width','sp','run-request','run-stop','phase','length','pointer','idle'])
def test_receive_start_cannot_borrow_an_older_request_or_direction(ready,bad):
    f=ready;args={}
    if bad=='width':args['width']=2
    elif bad=='sp':args['sp']=0x245EC
    elif bad=='run-request':f.card._dma_request['later_requests'][-1]['device_tick']+=1
    elif bad=='run-stop':f.dma._completed[-1]['next_command_setup'].pop('run_stop_pc')
    elif bad=='phase':f.card._dma_request['later_requests'][-1]['phase']='data-transferred'
    elif bad=='length':f.dma._registers[0x80030510]=21
    elif bad=='pointer':f.dma._registers[0x80030514]=0x14
    else:f.idle.accepted_dma_starts=2
    before=f.card.snapshot(),f.dma.snapshot(),f.idle.accepted_dma_starts
    with pytest.raises(Trap):start(f,**args)
    assert (f.card.snapshot(),f.dma.snapshot(),f.idle.accepted_dma_starts)==before and f.moved==[]


@pytest.mark.parametrize('address,value',[(DATA,0),(COUNT,1),(CONFIG,0x283)])
def test_pending_receive_bytes_cannot_be_stolen_or_flushed(ready,address,value):
    f=ready;assert start(f)
    f.regs[15]=0x081A94E0
    before=f.card.snapshot()
    with pytest.raises(Trap):
        if address==DATA:f.card.read_override(DATA,2,pc=f.regs[15],sp=f.regs[13])
        else:f.card.write_override(address,2,value,pc=f.regs[15],sp=f.regs[13])
    assert f.card.snapshot()==before and f.moved==[]


@pytest.mark.parametrize('bad',['planned-hash','phase','start-time','remaining','queued-byte'])
def test_receive_state_keeps_private_plan_and_visible_fifo_correlated(ready,bad):
    f=ready;assert start(f)
    row=f.card._dma_request['later_requests'][-1]
    if bad=='planned-hash':row['planned_response_sha256']='0'*64
    elif bad=='phase':row['phase']='data-transferred'
    elif bad=='start-time':row['native_dma_start_tick']=row['device_tick']-1
    else:
        f.tick=f.card.next_deadline();f.card.advance()
        if bad=='remaining':f.card._registers[0x80140064]=21
        else:f.card._rx[0]^=1
    with pytest.raises(ValueError):f.card.validate_state()


def test_normal_native_pending_and_completed_roundtrips_preserve_all_input_budgets(actual,tmp_path):
    m=load(actual,'pre-start');old=deepcopy(m.virtual_sim_card._dma_request)
    original_fourth=old['later_requests'].pop()
    assert m.run(1,quantum=2)=='budget_exhausted' and m.cpu.reg(15)==0x081A94D8
    target=tmp_path/'native-fourth-pending.ppst';save_state(m,target)
    clone=load_state(OT208Machine(actual.fw,actual.profile),target)
    result=compare(m,clone);assert result['equal'],result['differences']
    stop_at(clone,0x08187C48,lambda:len(clone.sim_dma._completed)==4)
    assert clone.instruction_clock()==88194089 and clone.device_clock()==99719171
    assert clone.virtual_sim_card._commands==4 and clone.virtual_sim_card._data_reads==48
    assert clone.virtual_sim_card._registers[0x80140068]==0x90 and clone.virtual_sim_card._registers[0x8014006C]==0
    assert not clone.virtual_sim_card.irq_asserted
    expected=bytes.fromhex(clone.virtual_sim_card._dma_request['later_requests'][-1]['planned_response'])
    assert clone.read(0x247A8,22)==expected
    now=deepcopy(clone.virtual_sim_card._dma_request);completed_fourth=now['later_requests'].pop()
    completed_fourth.update(phase='awaiting-start',transferred_bytes=0,transferred_payload='',native_dma_start_tick=None)
    assert completed_fourth==original_fourth
    assert now==old
    target2=tmp_path/'native-fourth-result.ppst';save_state(clone,target2)
    restored=load_state(OT208Machine(actual.fw,actual.profile),target2)
    result=compare(clone,restored);assert result['equal'],result['differences']
