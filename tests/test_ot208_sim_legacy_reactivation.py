"""One fresh legacy local-card activation after two native APDUs and off."""
from copy import copy,deepcopy
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from unicorn import UC_HOOK_CODE

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.virtual_sim_card import VirtualSIMCard,CONTROL
from ot208.virtual_sim_card import DATA
from ot208.virtual_sim_no_atr import READ_PC,POST_PC
from phoneemu.errors import Trap
from phoneemu.savestates import load_state,save_state
from tests.ot208_state_comparison import compare


@pytest.fixture(scope='module')
def actual():
    image,path=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_SIM_REACTIVATION_STATE')
    if not image or not path:pytest.skip('external image and genuine post-APDU legacy reactivation archive required')
    path=Path(path)
    profile=OT208Profile(**json.loads((path.parent/'diagnostic.json').read_text())['settings'])
    machine=load_state(OT208Machine(image,profile),path)
    assert machine.cpu.reg(15)==READ_PC and machine.instruction_clock()==86286434
    assert machine.virtual_sim_card.snapshot()['deactivations']==1
    return SimpleNamespace(machine=machine,firmware=image,profile=profile,archive=path)


@pytest.fixture
def f(actual):
    """Actual context with explicitly isolated memory/register/clock/IRQ doubles."""
    m=actual.machine
    f=SimpleNamespace(image=m.firmware.data,low=bytearray(m.diagnostic_memory_read(0,0x100000)),
        sram=bytearray(m.diagnostic_memory_read(0x40000000,0xA000)),regs=[m.cpu.reg(n) for n in range(16)],
        ticks=m.device_clock(),irq=[],dma=deepcopy(m.sim_dma.snapshot()))
    model=copy(m.virtual_sim_card)
    for field,value in vars(model).copy().items():
        if not callable(value):setattr(model,field,deepcopy(value))
    def read(address,size):
        for base,data in ((0,f.low),(0x40000000,f.sram),(0x08000000,f.image)):
            if base <= address < address+size <= base+len(data):return bytes(data[address-base:address-base+size])
        pytest.fail('legacy guard attempted an MMIO read')
    model._read,model._regs,model._clock=read,lambda n:f.regs[n],lambda:f.ticks
    model._on_irq=f.irq.append
    model._dma=lambda:f.dma
    f.owner=model
    return f


def issue(f,**changes):
    return f.owner.read_override(**(dict(address=CONTROL,width=2,pc=READ_PC,sp=0x246D4)|changes))


def test_new_read_token_does_not_replace_first_request_or_issue_an_atr(f):
    first=deepcopy((f.owner._entry,f.owner._frame,f.owner._proof,f.owner._active_proof,
        f.owner._second_proof,f.owner._start,f.owner._sp))
    before=deepcopy(f.owner._dma_request)
    assert issue(f)==0 and f.owner.sequence_pending
    token=f.owner._legacy_token()
    assert token['phase']=='read' and not token['board_store'] and not token['global_store']
    assert f.owner.next_deadline() is None and f.owner._atr_events==1 and f.irq==[]
    assert first==(f.owner._entry,f.owner._frame,f.owner._proof,f.owner._active_proof,
        f.owner._second_proof,f.owner._start,f.owner._sp)
    assert {k:v for k,v in f.owner._dma_request.items() if k!='legacy_activation'}==before


@pytest.mark.parametrize('changes',[dict(width=4),dict(width=True),dict(sp=0x246D8)])
def test_wrong_read_width_or_frame_cannot_mint_new_token(f,changes):
    before=f.owner.snapshot()
    with pytest.raises(Trap):issue(f,**changes)
    assert f.owner.snapshot()==before


@pytest.mark.parametrize('field,value',[('_deactivations',0),('_commands',1),('_data_reads',2),
    ('_data_writes',5),('_atr_events',2)])
def test_real_prior_commands_and_deactivation_cannot_be_skipped(f,field,value):
    setattr(f.owner,field,value)
    with pytest.raises(Trap):issue(f)
    assert f.owner._legacy_token() is None and f.irq==[]


def test_original_native_producer_commits_both_stores_and_roundtrips_pending_second_atr(actual,tmp_path):
    a=actual
    m=load_state(OT208Machine(a.firmware,a.profile),a.archive)
    first=deepcopy((m.virtual_sim_card._entry,m.virtual_sim_card._frame,m.virtual_sim_card._proof,
                   m.virtual_sim_card._start,m.sim_dma.snapshot()))
    def stop(uc,pc,size,user):
        if m.pending is None or m.pending[0]=='stop':
            m.pending=('stop','native_legacy_activation_committed');uc.emu_stop()
    hook=m.uc.hook_add(UC_HOOK_CODE,stop,begin=0x0817F238,end=0x0817F238)
    result=m.run(1,quantum=20)
    m.uc.hook_del(hook)
    assert result=='native_legacy_activation_committed'
    token=m.virtual_sim_card._legacy_token()
    assert token['phase']=='issued' and token['board_store'] and token['global_store']
    assert m.virtual_sim_card.snapshot()['atr_events']==1 and m.virtual_sim_card.card.resets==1
    assert m.virtual_sim_card.next_deadline()>m.device_clock() and not m.virtual_sim_card.irq_asserted
    assert first==(m.virtual_sim_card._entry,m.virtual_sim_card._frame,m.virtual_sim_card._proof,
                   m.virtual_sim_card._start,m.sim_dma.snapshot())
    json.dumps(m.diagnostic('legacy_activation_committed'))
    path=tmp_path/'second-atr-pending.ppst'
    save_state(m,path)
    clone=load_state(OT208Machine(a.firmware,a.profile),path)
    assert compare(m,clone)['equal']


def test_no_second_atr_without_both_native_store_observers(f):
    issue(f)
    f.regs[15]=READ_PC+2
    f.owner.observe_instruction(READ_PC+2,sp=0x246D4,cpsr=0x80000033)
    f.regs[0]=1;f.regs[15]=READ_PC+4
    f.owner.observe_instruction(READ_PC+4,sp=0x246D4,cpsr=0x33)
    assert f.owner.write_override(CONTROL,2,1,pc=READ_PC+4,sp=0x246D4)
    f.regs[15]=POST_PC
    with pytest.raises(Trap):f.owner.observe_instruction(POST_PC,sp=0x246D4,cpsr=0x33)
    assert f.owner.next_deadline() is None and f.owner._atr_events==1 and f.irq==[]


@pytest.mark.parametrize('global_first',[False,True])
def test_second_atr_requires_both_real_store_observations_and_positive_time(f,global_first):
    earlier=deepcopy((f.owner._entry,f.owner._frame,f.owner._proof,f.owner._start,f.dma))
    issue(f)
    f.regs[15]=READ_PC+2
    f.owner.observe_instruction(READ_PC+2,sp=0x246D4,cpsr=0x80000033)
    f.regs[0]=1;f.regs[15]=READ_PC+4
    f.owner.observe_instruction(READ_PC+4,sp=0x246D4,cpsr=0x33)
    if global_first:f.owner.observe_guest_write(CONTROL,2,1,pc=READ_PC+4)
    f.owner.write_override(CONTROL,2,1,pc=READ_PC+4,sp=0x246D4)
    if not global_first:f.owner.observe_guest_write(CONTROL,2,1,pc=READ_PC+4)
    f.regs[15]=POST_PC
    f.owner.observe_instruction(POST_PC,sp=0x246D4,cpsr=0x33)
    deadline=f.owner.next_deadline()
    f.ticks=deadline-1
    f.owner.advance()
    assert f.owner.card.resets==f.owner._atr_events==1 and f.irq==[]
    f.ticks=deadline
    f.owner.advance()
    assert f.owner.card.resets==f.owner._atr_events==2 and f.owner._commands==2
    assert f.owner.snapshot()['rx']==[0x3B,0] and f.irq==[True]
    assert f.owner._legacy_token()['phase']=='atr-published'
    assert earlier==(f.owner._entry,f.owner._frame,f.owner._proof,f.owner._start,f.dma)
    f.owner.validate_state()
    f.owner.advance()
    assert f.owner.card.resets==2
    f.regs[15]=0x0822C0A4
    assert [f.owner.read_override(DATA,2,pc=f.regs[15],sp=f.regs[13]) for _ in range(2)]==[0x3B,0]
    assert f.irq==[True,False]
    before=f.owner.snapshot()
    with pytest.raises(Trap):f.owner.write_override(CONTROL,2,0,pc=f.regs[15],sp=f.regs[13])
    assert f.owner.snapshot()==before # No unproved second deactivation/third activation credit.


def test_genuine_second_atr_is_consumed_by_original_native_driver_and_stages_next_command(actual,tmp_path):
    a=actual
    value=os.environ.get('OT208_SIM_SECOND_ATR_STATE')
    if not value:pytest.skip('genuine second-ATR native interrupt-consumer archive required')
    path=Path(value)
    profile=OT208Profile(**json.loads((path.parent/'diagnostic.json').read_text())['settings'])
    m=load_state(OT208Machine(a.firmware,profile),path)
    assert m.cpu.reg(15)==0x0822B8E6 and m.virtual_sim_card.snapshot()['atr_events']==2
    assert m.virtual_sim_card.snapshot()['rx']==[0x3B,0] and m.virtual_sim_card.irq_asserted
    first=deepcopy((m.virtual_sim_card._entry,m.virtual_sim_card._frame,m.virtual_sim_card._proof,
                   m.virtual_sim_card._start,m.sim_dma._completed))
    def stop(uc,pc,size,user):
        if m.virtual_sim_card._data_reads==26 and m.virtual_sim_card._data_writes==15:
            m.pending=('stop','native_second_atr_consumed_next_command');uc.emu_stop()
    hook=m.uc.hook_add(UC_HOOK_CODE,stop,begin=0x08187C48,end=0x08187C48)
    for _ in range(100):
        result=m.run(1,quantum=10000)
        if result!='budget_exhausted':break
    m.uc.hook_del(hook)
    assert result=='native_second_atr_consumed_next_command'
    assert m.virtual_sim_card.snapshot()['rx']==[] and not m.virtual_sim_card.irq_asserted
    assert m.virtual_sim_card.snapshot()['tx']==[0xA0,0xA4,0,0,2]
    assert m.virtual_sim_card.card.transactions==2 and m.virtual_sim_card.card.resets==2
    assert first==(m.virtual_sim_card._entry,m.virtual_sim_card._frame,m.virtual_sim_card._proof,
                   m.virtual_sim_card._start,m.sim_dma._completed)
    target=tmp_path/'native_second_atr_consumed.ppst'
    save_state(m,target)
    clone=load_state(OT208Machine(a.firmware,profile),target)
    assert compare(m,clone)['equal']
