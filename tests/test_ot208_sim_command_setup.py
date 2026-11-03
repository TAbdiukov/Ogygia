"""Fresh command3 native setup/programming only; no added card response."""
from copy import copy, deepcopy
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from unicorn import UC_HOOK_CODE

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.sim_dma import CHANNEL_BASE, START, ACK, STORES, FRAME_SP
from ot208.opaque_sim_t0_diagnostics import STATUS_PC, GATE_PC, UNKNOWN_OFFSETS
from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from tests.ot208_state_comparison import compare


@pytest.fixture(scope='module')
def actual():
    firmware, filename = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_SIM_NEXT_COMMAND_STATE')
    if not firmware or not filename:
        pytest.skip('external image and actual native command3 setup archive required')
    path=Path(filename)
    profile=OT208Profile(**json.loads((path.parent/'diagnostic.json').read_text())['settings'])
    m=load_state(OT208Machine(firmware,profile),path)
    assert m.cpu.reg(15)==0x08187C48 and m.instruction_clock()==87949433
    assert m.virtual_sim_card.snapshot()['tx']==[0xA0,0xA4,0,0,2]
    return SimpleNamespace(machine=m,firmware=firmware,path=path,profile=profile)


def native_stop(m, pc):
    def stop(u,address,size,user):
        if m.pending is None or m.pending[0]=='stop':
            m.pending=('stop','native_SIM_command_setup_boundary');u.emu_stop()
    hook=m.uc.hook_add(UC_HOOK_CODE,stop,begin=pc,end=pc)
    try: assert m.run(20000,quantum=1000)=='native_SIM_command_setup_boundary'
    finally:m.uc.hook_del(hook)
    assert m.cpu.reg(15)==pc


@pytest.fixture(scope='module')
def native_configure(actual):
    m=load_state(OT208Machine(actual.firmware,actual.profile),actual.path)
    native_stop(m,STORES[0][1])
    return m


@pytest.fixture(scope='module')
def native_debug(actual):
    m=load_state(OT208Machine(actual.firmware,actual.profile),actual.path)
    native_stop(m,STATUS_PC)
    return m


def isolated(m):
    """Actual metadata with isolated ordinary-memory/register callback doubles."""
    f=SimpleNamespace(image=m.firmware.data, low=bytearray(m.diagnostic_memory_read(0,0x100000)),
        sram=bytearray(m.diagnostic_memory_read(0x40000000,0xA000)),
        regs=[m.cpu.reg(n) for n in range(16)],card=deepcopy(m.virtual_sim_card.snapshot()),
        idle=deepcopy(m.board.dma.snapshot()))
    owner=copy(m.sim_dma)
    for field,value in vars(owner).copy().items():
        if not callable(value):setattr(owner,field,deepcopy(value))
    def read(address,size):
        for base,data in ((0,f.low),(0x40000000,f.sram),(0x08000000,f.image)):
            if base <= address < address+size <= base+len(data):return bytes(data[address-base:address-base+size])
        pytest.fail('setup guard attempted MMIO or out-of-range read')
    owner._read,owner._regs,owner._card,owner._idle=read,lambda n:f.regs[n],lambda:f.card,lambda:f.idle
    owner._clock=owner._transmit=owner._on_start=owner._delay=owner._receive=owner._write=None
    f.owner=owner
    return f


@pytest.fixture
def f(actual):return isolated(actual.machine)


@pytest.fixture
def configured(native_configure):return isolated(native_configure)


def quiet(f, *, ack=False, **changes):
    f.regs[1],f.regs[15]=(0x8000,0x08187C4E) if ack else (0,0x08187C48)
    return f.owner.write_override(**(dict(address=ACK if ack else START,width=4,value=f.regs[1],
        pc=f.regs[15],sp=f.regs[13])|changes))


def configure(f,index=0,**changes):
    pc=STORES[index][1]
    f.regs[15]=pc
    value=(0x2476D,0x14,2)[index]
    f.regs[(1,5,0)[index]]=value
    return f.owner.write_override(**(dict(address=STORES[index][0],width=4,value=value,pc=pc,sp=FRAME_SP)|changes))


def test_command_setup_is_fresh_output_only_and_preserves_previous_tokens(f):
    before=deepcopy(f.owner._completed)
    card=deepcopy(f.card)
    assert quiet(f) and quiet(f,ack=True)
    token=f.owner._completed[-1]['next_command_setup']
    assert token['command_serial']==3 and token['header']=='a0a4000002' and token['data_length']==2
    assert token['receive_length']==0 and token['header_address']==0x24768
    assert f.owner.snapshot()['accepted_starts']==2 and len(f.owner._records)==6
    assert f.owner.next_deadline() is None and f.card==card
    old=deepcopy(f.owner._completed);old[-1].pop('next_command_setup')
    assert old==before
    f.owner.validate_state()


@pytest.mark.parametrize('changes',[dict(width=2),dict(width=True),dict(value=1),dict(pc=0x08187C4A),
    dict(sp=0x2459C),dict(address=CHANNEL_BASE+0x1C)])
def test_bad_native_quiet_access_does_not_change_histories(f,changes):
    before=f.owner.snapshot()
    if changes.get('value') == 1 or 'address' in changes:
        # Unclaimed addresses/commands retain the existing Board fallback,
        # which remains diagnostic; this owner creates no success/read value.
        assert quiet(f,**changes) is False
    else:
        with pytest.raises(Trap):quiet(f,**changes)
    assert f.owner.snapshot()==before


@pytest.mark.parametrize('bad',['header','P3','atr','commands','writes','IRQ','pending','powered','previous-stop',
    'task','code','source','receive-argument','replay','ack-first','history-between'])
def test_setup_requires_actual_current_header_native_task_and_old_completion(f,bad):
    if bad=='header':f.card['tx'][4]=3
    elif bad=='P3':f.card['registers']['0x80140064']=3
    elif bad=='atr':f.card['atr_events']=1
    elif bad=='commands':f.card['t0_commands']=1
    elif bad=='writes':f.card['data_writes']=10
    elif bad=='IRQ':f.card['irq_asserted']=True
    elif bad=='pending':f.card['pending_kind']='t0'
    elif bad=='powered':f.card['powered']=False
    elif bad=='previous-stop':f.owner._completed[-1].pop('stop_pc')
    elif bad=='task':f.sram[0x6594]^=4
    elif bad=='code':f.image=f.image[:0xDC1D8]+bytes([f.image[0xDC1D8]^1])+f.image[0xDC1D9:]
    elif bad=='source':f.low[0x24768]^=1
    elif bad=='receive-argument':f.regs[6]=1
    elif bad in ('replay','history-between'):assert quiet(f)
    if bad=='history-between':f.card['data_reads']+=1
    before=f.owner.snapshot()
    with pytest.raises(Trap):quiet(f,ack=bad in ('ack-first','history-between'))
    assert f.owner.snapshot()==before


def test_original_native_setup_and_three_stores_stop_before_any_next_unknown_read(actual,tmp_path):
    m=load_state(OT208Machine(actual.firmware,actual.profile),actual.path)
    card=m.virtual_sim_card.snapshot();old=deepcopy(m.sim_dma._records)
    previous=deepcopy(m.sim_dma._completed)
    native_stop(m,0x081A9482)
    assert m.instruction_clock()==87950431 and len(m.sim_dma._records)==9
    assert m.sim_dma._records[:6]==old and m.sim_dma.snapshot()['accepted_starts']==2
    assert m.virtual_sim_card.snapshot()['t0_commands']==2
    assert m.virtual_sim_card.snapshot()['data_reads']==card['data_reads']==26
    assert m.virtual_sim_card.snapshot()['data_writes']==card['data_writes']==15
    assert m.virtual_sim_card.card.snapshot()==actual.machine.virtual_sim_card.card.snapshot()
    assert m.sim_dma._active is m.sim_dma._pending is None
    previous_now=deepcopy(m.sim_dma._completed);previous_now[-1].pop('next_command_setup')
    assert previous_now==previous
    assert m.opaque_sim_t0_diagnostics.snapshot()['admitted_opaque_reads']==4
    target=tmp_path/'third-native-programmed.ppst';save_state(m,target)
    restored=load_state(OT208Machine(actual.firmware,actual.profile),target)
    result=compare(m,restored)
    assert result['equal'],result['differences']


def test_exact_staging_suffix_and_three_output_stores_do_not_start_dma(configured):
    f=configured
    old=deepcopy(f.owner._records)
    memory=bytes(f.low),bytes(f.sram)
    for index in range(3):assert configure(f,index)
    assert f.owner._records[:6]==old
    assert f.owner._records[6]['command_serial']==3
    assert f.owner._records[6]['header']=='a0a4000002'
    assert f.owner.snapshot()['configured'] and f.owner.snapshot()['accepted_starts']==2
    assert f.owner.next_deadline() is None and memory==(bytes(f.low),bytes(f.sram))
    f.owner.validate_state()


@pytest.mark.parametrize('bad',['width','PC','pointer','count','descriptor','setup','card','suffix','register','replay'])
def test_later_descriptor_and_provenance_cannot_be_replaced(configured,bad):
    f=configured;args={}
    if bad=='width':args['width']=2
    elif bad=='PC':args['pc']=0x080DC24C
    elif bad=='pointer':args['value']=0x247A8
    elif bad=='count':f.low[0x42FE8]=3
    elif bad=='descriptor':f.low[0x42FEC]^=4
    elif bad=='setup':f.owner._completed[-1]['next_command_setup'].pop('configure_ack_pc')
    elif bad=='card':f.card['data_reads']+=1
    elif bad=='suffix':f.card['recent'][-1]['pc']+=2
    elif bad=='register':f.regs[4]=0
    elif bad=='replay':assert configure(f)
    before=f.owner.snapshot()
    with pytest.raises(Trap):configure(f,**args)
    assert f.owner.snapshot()==before


@pytest.mark.parametrize('bad',['serial','previous-sha','reorder','missing-scalar','bool-scalar'])
def test_state_validation_rejects_reinterpreted_quiet_history(f,bad):
    assert quiet(f) and quiet(f,ack=True)
    token=f.owner._completed[-1]['next_command_setup']
    if bad=='serial':token['command_serial']=4
    elif bad=='previous-sha':token['previous_transfer_sha256']='0'*64
    elif bad=='reorder':token['configure_ack_pc']=0x08187C4E
    elif bad=='missing-scalar':token.pop('initial_tide')
    else:token['initial_status_reads']=True
    with pytest.raises(ValueError):f.owner.validate_state()


def test_third_original_logger_keeps_both_prior_epochs_and_ten_unknown_bytes(actual,tmp_path):
    m=load_state(OT208Machine(actual.firmware,actual.profile),actual.path)
    native_stop(m,STATUS_PC)
    owner=m.opaque_sim_t0_diagnostics
    before=deepcopy(owner.snapshot())
    previous=deepcopy(owner._epoch_records)
    card,dma=deepcopy(m.virtual_sim_card.snapshot()),deepcopy(m.sim_dma.snapshot())
    native_stop(m,0x081A94A6)
    state=owner.snapshot()
    assert owner._epoch_id==2 and len(owner._epoch_records)==2
    assert owner._epoch_records[:1]==previous
    assert state['admitted_opaque_reads']==6 and state['stack_writes_observed']==78
    assert state['known_overwrite_bytes']==20 and state['unknown_bytes']==sorted(
        0x245D4+n+b for n in UNKNOWN_OFFSETS for b in (0,1))
    assert before['admitted_opaque_reads']==4 and before['unknown_bytes']==[]
    assert m.virtual_sim_card.snapshot()==card and m.sim_dma.snapshot()==dma
    for offset in UNKNOWN_OFFSETS:
        with pytest.raises(Trap):m.read(0x245D4+offset,2)
    assert owner.read_override(0x80140074,2,pc=0x081A94B0,sp=0x245D4) is None
    target=tmp_path/'third-logger-before-INS.ppst';save_state(m,target)
    restored=load_state(OT208Machine(actual.firmware,actual.profile),target)
    result=compare(m,restored)
    assert result['equal'],result['differences']


@pytest.mark.parametrize('bad',['skip-serial','old-unknown','overwrite-count','header','atr','data-writes',
    'stale-DMA','missing-setup','frame','receive-length'])
def test_later_logger_cannot_mint_an_epoch_or_discard_previous_unknowns(native_debug,bad):
    m=native_debug
    f=isolated(m)
    model=copy(m.opaque_sim_t0_diagnostics)
    for field,value in vars(model).copy().items():
        if not callable(value):setattr(model,field,deepcopy(value))
    model._read,model._regs=f.owner._read,lambda n:f.regs[n]
    model._sim,model._virtual=lambda:f.card,lambda:f.owner.snapshot()
    if bad=='skip-serial':f.card['t0_commands']=3
    elif bad=='old-unknown':model._unknown.add(0x245D4)
    elif bad=='overwrite-count':model._known_overwrite_bytes=10
    elif bad=='header':f.card['tx'][4]=3
    elif bad=='atr':f.card['atr_events']=1
    elif bad=='data-writes':f.card['data_writes']=10
    elif bad=='stale-DMA':f.owner._records=f.owner._records[:6]
    elif bad=='missing-setup':f.owner._completed[-1]['next_command_setup'].pop('configure_ack_pc')
    elif bad=='frame':f.low[0x245D4+0x54]^=1
    else:f.regs[6]=1
    before=model.snapshot()
    with pytest.raises(Trap):model.read_override(0x80140074,2,pc=STATUS_PC,sp=0x245D4)
    assert model.snapshot()==before
