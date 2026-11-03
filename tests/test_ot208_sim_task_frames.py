"""Actual later APDUs with per-command native frames, not a fixed stack depth.

The SIM is explicitly synthetic.  Isolated register/memory mutations below are
negative test doubles; only the external native run establishes execution.
"""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.sim_dma import START,native_sim_frame,captured_sim_frame
from phoneemu.errors import Trap
from phoneemu.savestates import load_state,save_state
from tests.ot208_state_comparison import compare
from tests.test_ot208_sim_later_select import isolated,stop_at


@pytest.fixture(scope='module')
def actual():
    fw,run=(os.environ.get(k)for k in ('OT208_UNLOCKED_FIRMWARE','OT208_SIM_TASK_FRAME_RUN'))
    if not fw or not run:pytest.skip('external firmware and genuine later-frame run required')
    run=Path(run);proof=json.loads((run/'proof.json').read_text())
    profile=OT208Profile(**json.loads((run/'fifth-pre-setup-diagnostic.json').read_text())['settings'])
    assert proof['error'] is None and proof['source_changes']==[]
    assert len(proof['records'])==16
    for row in proof['records']:
        assert sha256((run/(row['name']+'.ppst')).read_bytes()).hexdigest()==row['archive_sha256']
    return SimpleNamespace(fw=fw,run=run,profile=profile,proof=proof)


def load(a,name):return load_state(OT208Machine(a.fw,a.profile),a.run/(name+'.ppst'))


@pytest.fixture(scope='module')
def files_actual(actual):
    files,coherent=(os.environ.get(k)for k in ('OT208_SIM_NATIVE_FILES_RUN','OT208_SIM_INIT_COHERENT_RUN'))
    if not files or not coherent:pytest.skip('actual file-read and coherent automatic GET RESPONSE runs required')
    files,coherent=Path(files),Path(coherent)
    for directory in (files,coherent):
        proof=json.loads((directory/'proof.json').read_text())
        assert proof['source_changes']==[] and proof['error'] is None
    return SimpleNamespace(fw=actual.fw,profile=actual.profile,run=files,coherent=coherent)


@pytest.fixture(scope='module')
def source(actual):return load(actual,'fifth-pre-setup')


@pytest.fixture
def f(source):return isolated(source)


def quiet(f,**changes):
    return f.dma.write_override(**(dict(address=START,width=4,value=0,
        pc=0x08187C48,sp=0x245F4)|changes))


def test_actual_setup_captures_only_current_frame_and_preserves_first_four_histories(f):
    old=deepcopy(f.dma._completed);before=f.card.snapshot()
    assert f.regs[13]==0x245F4 and int.from_bytes(f.low[0x24668:0x2466C],'little')==0x9F16
    assert quiet(f)
    token=f.dma._completed[-1]['next_command_setup']
    assert token['command_serial']==5 and token['header']=='a0a4000002'
    assert token['native_frame']==dict(frame_sp=0x245F4,task_address=0x24860,
        stack_base=0x24060,stack_size=0x800,task_entry=0x0816C711,
        inner_return=0x081A2715,outer_return=0x080F67C3)
    detached=deepcopy(f.dma._completed);detached[-1].pop('next_command_setup')
    assert detached==old and f.card.snapshot()==before and f.irq==[]
    assert all('native_frame'not in row.get('next_command_setup',{})for row in detached)
    f.dma.validate_state();f.card.validate_state()


@pytest.mark.parametrize('bad',['width','pc','sp','inner-return','outer-return','task-tag','task-name',
    'stack-base','stack-size','task-entry','caller-code','header','receive-argument'])
def test_first_native_setup_rejects_unproved_frame_atomically(f,bad):
    args={}
    if bad=='width':args['width']=2
    elif bad=='pc':args['pc']=0x08187C4A
    elif bad=='sp':args['sp']=0x245D4
    elif bad in ('inner-return','outer-return'):
        offset=0x54 if bad=='inner-return'else 0x9C
        f.low[0x245F4+offset]^=2
    elif bad.startswith('task-')or bad.startswith('stack-'):
        offset={'task-tag':0xC,'task-name':0x10,'stack-base':0x24,'stack-size':0x30,'task-entry':0x5C}[bad]
        f.low[0x24860+offset]^=1
    elif bad=='caller-code':f.low[0x245F4+0x9C:0x245F4+0xA0]=(0x080F6835).to_bytes(4,'little')
    elif bad=='header':f.low[0x24784]^=1
    else:f.regs[6]=2
    before=f.dma.snapshot(),f.card.snapshot()
    with pytest.raises(Trap):quiet(f,**args)
    assert (f.dma.snapshot(),f.card.snapshot())==before and f.irq==[]


@pytest.mark.parametrize('address',[0x081A26D0,0x080F67BE,0x080F6830])
def test_native_frame_proof_checks_both_original_apdu_call_sites(f,address):
    def changed(a,n):
        value=bytearray(f.dma._ordinary(a,n))
        if a<=address<a+n:value[address-a]^=1
        return bytes(value)
    with pytest.raises(Trap):native_sim_frame(changed,f.image,0x245F4,False,0xA4)


@pytest.mark.parametrize('sp',[True,0x245F5,0x24060,0x24800])
def test_frame_must_be_typed_aligned_and_wholly_inside_registered_stack(f,sp):
    with pytest.raises(Trap):native_sim_frame(f.dma._ordinary,f.image,sp,False,0xA4)


def test_captured_setup_frame_cannot_be_replayed_or_changed(f):
    assert quiet(f)
    before=f.dma.snapshot()
    with pytest.raises(Trap):quiet(f)
    assert f.dma.snapshot()==before
    f.regs[15]=0x08187C4E;f.regs[1]=0x8000;f.low[0x24690]^=2
    before=f.dma.snapshot()
    with pytest.raises(Trap):quiet(f,address=0x80030520,value=0x8000,pc=0x08187C4E)
    assert f.dma.snapshot()==before


@pytest.mark.parametrize('bad',['missing','bool-sp','stack','return','extra'])
def test_new_frame_receipt_is_required_and_typed_in_full_state(f,bad):
    assert quiet(f);token=f.dma._completed[-1]['next_command_setup'];frame=token['native_frame']
    if bad=='missing':token.pop('native_frame')
    elif bad=='bool-sp':frame['frame_sp']=True
    elif bad=='stack':frame['stack_size']=0x1000
    elif bad=='return':frame['outer_return']=0x080F6835
    else:frame['future']=0
    with pytest.raises(ValueError):f.dma.validate_state()


def test_old_first_four_receipts_cannot_be_retroactively_given_a_frame(f):
    setup=f.dma._completed[1]['next_command_setup']
    assert setup['command_serial']==3 and 'native_frame'not in setup
    assert captured_sim_frame(setup)==0x245D4
    setup['native_frame']={'frame_sp':0x245F4}
    with pytest.raises(Trap):captured_sim_frame(setup)
    with pytest.raises(ValueError):f.dma.validate_state()


@pytest.mark.parametrize('name,serial,header,outer',[
    ('fifth-pre-ins',5,'a0a4000002',0x080F67C3),
    ('sixth-pre-ins',6,'a0a4000002',0x080F67C3),
    ('seventh-status-pre-ins',7,'a0f2000016',0x080F67C3),
])
def test_real_variable_frame_logger_epochs_survive_normal_roundtrip(actual,tmp_path,name,serial,header,outer):
    m=load(actual,name);token=m.sim_dma._completed[-1]['next_command_setup']
    assert m.cpu.reg(13)==0x245F4 and token['command_serial']==serial and token['header']==header
    assert token['native_frame']['outer_return']==outer
    diagnostics=m.opaque_sim_t0_diagnostics.snapshot()
    assert diagnostics['admitted_opaque_reads']==2*serial
    assert diagnostics['stack_writes_observed']==26*serial
    assert diagnostics['known_overwrite_bytes']==10*(serial-1)
    assert diagnostics['frame_sp']==0x245F4 and len(diagnostics['unknown_bytes'])==10
    with pytest.raises(Trap):m.sim_dma._read(0x245F4,2)
    path=tmp_path/(name+'.ppst');save_state(m,path)
    clone=load_state(OT208Machine(actual.fw,actual.profile),path)
    equal=compare(m,clone);assert equal['equal'],equal['differences']
    assert clone.sim_dma._read.__self__ is clone and clone.sim_dma._on_start.__self__ is clone.board.dma


def test_unchanged_native_setup_and_logger_use_actual_new_frame(actual,source,tmp_path):
    m=load(actual,'fifth-pre-setup');old=deepcopy(m.sim_dma._completed)
    first_card=deepcopy(m.virtual_sim_card._dma_request)
    stop_at(m,0x081A94A6)
    assert m.instruction_clock()==88199155 and m.device_clock()==99724237
    assert m.cpu.reg(13)==0x245F4 and len(m.sim_dma._records)==15
    assert m.sim_dma._completed[:-1]==old[:-1]
    view=deepcopy(m.sim_dma._completed[-1]);view.pop('next_command_setup');assert view==old[-1]
    assert m.virtual_sim_card._dma_request==first_card  # INS has not executed.
    path=tmp_path/'actual-fifth-native-ins.ppst';save_state(m,path)
    clone=load_state(OT208Machine(actual.fw,actual.profile),path)
    equal=compare(m,clone);assert equal['equal'],equal['differences']


def test_actual_status_receive_uses_primary_apdu_caller_not_automatic_get_response(actual,tmp_path):
    m=load(actual,'seventh-status-pre-start');before=deepcopy(m.sim_dma._completed)
    request=m.virtual_sim_card._dma_request['later_requests'][-1]
    assert request['header']=='a0f2000016' and request['data_length']==22
    assert m.sim_dma._completed[-1]['next_command_setup']['native_frame']['outer_return']==0x080F67C3
    stop_at(m,0x08187C48,lambda:len(m.sim_dma._completed)==7)
    assert m.instruction_clock()==88590898 and m.virtual_sim_card._commands==7
    assert m.virtual_sim_card._registers[0x80140068]==0x90 and m.virtual_sim_card._registers[0x8014006C]==0
    assert m.sim_dma._completed[:6]==before and m.sim_dma._completed[-1]['byte_count']==22
    row=m.virtual_sim_card._dma_request['later_requests'][-1]
    assert row['phase']=='data-transferred' and row['transferred_bytes']==22
    assert row['transferred_payload']==row['planned_response']
    assert bytes.fromhex(row['planned_response'])==m.diagnostic_memory_read(m.sim_dma._completed[-1]['destination_address'],22)
    path=tmp_path/'status-native-result.ppst';save_state(m,path)
    clone=load_state(OT208Machine(actual.fw,actual.profile),path)
    equal=compare(m,clone);assert equal['equal'],equal['differences']


def test_next_depth_is_captured_prospectively_not_inferred_from_prior_frame(actual):
    m=load(actual,'seventh-status-next-setup')
    assert m.cpu.reg(13)==0x24594 and len(m.sim_dma._completed)==7
    assert 'next_command_setup'not in m.sim_dma._completed[-1]
    before=deepcopy(m.sim_dma._completed)
    assert m.run(1,quantum=1)=='budget_exhausted'
    token=m.sim_dma._completed[-1]['next_command_setup']
    assert token['command_serial']==8 and token['native_frame']['frame_sp']==0x24594
    restored=deepcopy(m.sim_dma._completed);restored[-1].pop('next_command_setup')
    assert restored==before
    m.sim_dma.validate_state();m.virtual_sim_card.validate_state()


@pytest.mark.parametrize('name,sp,serial',[
    ('command8-pre-ins',0x24594,8),('command10-pre-ins',0x245BC,10),
    ('command11-pre-ins',0x2457C,11),
])
def test_more_actual_depths_keep_complete_prior_epochs_and_unknown_bytes_guarded(files_actual,name,sp,serial):
    m=load(files_actual,name)
    assert m.cpu.reg(13)==sp
    setup=m.sim_dma._completed[-1]['next_command_setup']
    assert setup['command_serial']==serial and setup['native_frame']['frame_sp']==sp
    diagnostics=m.opaque_sim_t0_diagnostics.snapshot()
    assert diagnostics['frame_sp']==sp and diagnostics['admitted_opaque_reads']==serial*2
    assert diagnostics['stack_writes_observed']==serial*26
    assert diagnostics['known_overwrite_bytes']==(serial-1)*10
    with pytest.raises(Trap):m.sim_dma._read(sp,2)
    m.sim_dma.validate_state();m.virtual_sim_card.validate_state()


def test_actual_iccid_read_is_exact_native_p3_destination_and_retained_history(files_actual,tmp_path):
    m=load(files_actual,'command10-pre-cleanup')
    row=m.virtual_sim_card._dma_request['later_requests'][-1];transfer=m.sim_dma._completed[-1]
    assert row['command_serial']==10 and row['header']=='a0b000000a' and row['phase']=='data-transferred'
    assert row['transferred_payload']==row['planned_response']=='98100000002080000010'
    assert transfer['byte_count']==10 and len(m.sim_dma._completed)==10
    assert m.diagnostic_memory_read(transfer['destination_address'],10)==bytes.fromhex(row['planned_response'])
    assert m.virtual_sim_card.card.selected==0x2FE2 and m.virtual_sim_card.card.read_files[0x2FE2]==1
    path=tmp_path/'native-iccid.ppst';save_state(m,path)
    clone=load_state(OT208Machine(files_actual.fw,files_actual.profile),path)
    equal=compare(m,clone);assert equal['equal'],equal['differences']


def test_actual_later_automatic_get_response_has_its_distinct_verified_caller(files_actual):
    m=load_state(OT208Machine(files_actual.fw,files_actual.profile),
        files_actual.coherent/'command16-pre-ins.ppst')
    assert m.virtual_sim_card._tx==[0xA0,0xC0,0,0,15] and m.cpu.reg(13)==0x24564
    setup=m.sim_dma._completed[-1]['next_command_setup']
    assert setup['command_serial']==16 and setup['native_frame']['outer_return']==0x080F6835
    f=isolated(m)
    assert native_sim_frame(f.dma._ordinary,f.image,0x24564,True,0xC0)==setup['native_frame']
    # Explicit command substitution in the isolated proof double cannot turn
    # this automatic GET RESPONSE call into STATUS or a send operation.
    with pytest.raises(Trap):native_sim_frame(f.dma._ordinary,f.image,0x24564,True,0xF2)
    with pytest.raises(Trap):native_sim_frame(f.dma._ordinary,f.image,0x24564,False,0xA4)
    m.sim_dma.validate_state();m.virtual_sim_card.validate_state()
