"""The reusable finite job2 parser starts from its actual own5 consumer."""
from copy import copy,deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
from types import SimpleNamespace
import struct

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.receive_job2_policy_upgrade import fingerprint
from ot208.receive_job_epoch_pipeline import read_pipeline_input,validate_pipeline_inputs,first_deferred,gain_for
from ot208.receive_job_epoch_deferred import _View,validate_retained_first9
from phoneemu import savestates
from phoneemu.errors import Trap
from tests.ot208_state_comparison import compare


@pytest.fixture(scope='module')
def evidence():
    firmware,path=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_JOB2_PIPELINE_STATE')
    if not firmware or not path:pytest.skip('external image and genuine first following own5 archive required')
    path=Path(path)
    assert sha256(path.read_bytes()).hexdigest()=='e5e56ef9d5bdc42e984d30561823ce7fa114c6c42946b67a554d4c05d54f630f'
    manifest=json.loads((path.parent/'execution-source-manifest.json').read_text())
    assert manifest['frozen_source_changes']==manifest['source_changes_during_copy']==[]
    return firmware,path,OT208Profile(**json.loads((path.parent/'selected-profile.json').read_text()))


@pytest.fixture(scope='module')
def actual(evidence):
    m=savestates.load_state(OT208Machine(evidence[0],evidence[2]),evidence[1])
    assert (m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(51965855,101068864,0x081835CE)
    assert m.dsp_runtime_request_epoch._input_words==12
    return m


@pytest.fixture
def source(actual):
    m=actual;f=SimpleNamespace(low=bytearray(m.diagnostic_memory_read(0,0x100000)),
        sram=bytearray(m.diagnostic_memory_read(0x40000000,0xA000)),image=m.firmware.data,
        regs=[m.cpu.reg(n) for n in range(16)],clock=m.device_clock(),cpsr=m.cpu.cpsr,
        timing=deepcopy(m.tdma_clock.snapshot()),marker=deepcopy(m.virtual_frame_marker.snapshot()))
    f.owner=copy(m.dsp_runtime_request_epoch)
    for name,value in vars(f.owner).items():
        if not callable(value) and name not in('_image','_mode_callbacks','_mode_binding_at_request',
                '_cancellation','_input_timing','_input_marker'):
            setattr(f.owner,name,deepcopy(value))
    def read(address,size):
        for base,data in((0,f.low),(0x08000000,f.image),(0x40000000,f.sram)):
            if base<=address<address+size<=base+len(data):return bytes(data[address-base:address-base+size])
        pytest.fail('pipeline guard inspected unknown MMIO or unbounded memory')
    f.owner._read=read;f.owner._regs=lambda n:f.regs[n];f.owner._clock=lambda:f.clock
    return f


def issue(f,**changes):
    return read_pipeline_input(f.owner,**(dict(address=0x500000B0,width=2,pc=0x081835CE,sp=f.regs[13],
        timing_snapshot=lambda:f.timing,marker_snapshot=lambda:f.marker,enabled=True)|changes))


def test_default_off_cannot_observe_or_borrow_any_receipt(source):
    f=source;before=deepcopy(f.owner.snapshot())
    assert issue(f,enabled=False) is None and f.owner.snapshot()==before


@pytest.mark.parametrize('serial',[1,126,175,548])
@pytest.mark.parametrize('row,quotient',[(0,2),(0,8),(0,21),(1,2),(1,8)])
def test_read_only_native_gain_table_evaluation_matches_existing_leaf_for_both_bands(source,serial,row,quotient):
    f=source;code=(0x1005 if row else 5)|(quotient<<7)
    assert gain_for(f.owner,serial,code)==_View(f.owner)._gain_proof(code,logical_serial=serial)
    # A retained old table proof does not depend on the current triplet stage.
    f.owner._input_stage=1;f.owner._input_triplet={'gain_table_digest':'0'*64}
    assert type(gain_for(f.owner,serial,code)[0]) is int


def test_retained_actual_first9_validation_is_independent_of_a_later_band3_triplet(source):
    f=source;o=f.owner;before=deepcopy((o._native_end,o._input_context,o.initial_output_snapshot()))
    # Isolated metadata dependency regression, not a constructed live request.
    o._input_serial=175;o._input_stage=1
    o._input_triplet={'gain_table_digest':sha256(f.low[0x4065C+0x34*3:0x4065C+0x34*3+0x34]).hexdigest()}
    assert validate_retained_first9(o)[0]['global_request_serial']==167
    assert (o._native_end,o._input_context,o.initial_output_snapshot())==before


def test_first_following_word_seals_only_the_actual_complete_deferred_receipt(source):
    f=source;o=f.owner;before=deepcopy((o._requests,o._commits,o._input_context,o._native_end)),bytes(f.low),bytes(f.sram)
    deferred=deepcopy((o._input_last_job,o._input_latest,o._input_triplet,o._input_batch,o._input_last_tick))
    assert issue(f)==0;validate_pipeline_inputs(o)
    receipt=first_deferred(o)
    assert (receipt['job'],receipt['latest'],receipt['triplet'],receipt['batch'],receipt['device_tick'])==deferred
    assert o._input_words==13 and o._input_latest['job_logical_serial']==5 and o._input_latest['channel']==4
    assert ((o._requests,o._commits,o._input_context,o._native_end),bytes(f.low),bytes(f.sram))==before


@pytest.mark.parametrize('kind',['job','job-generation','target','global-producer','global-consumer',
    'result-producer','result-consumer','pending-tail','mcu-consumer','channel','gain','saved-channel',
    'saved-gain','fifo','caller','frame','request','commit','native-end','old-input','marker','timing',
    'timing-pair','clock','address','width','credit'])
def test_unfresh_changed_or_other_native_context_grants_no_following_word(source,kind):
    f=source;o=f.owner;changes={}
    if kind=='caller':f.regs[5]=4
    elif kind=='frame':f.sram[f.regs[13]-0x40000000+0x2C]^=4
    elif kind=='request':o._requests[4]['command']=7
    elif kind=='commit':o._commits.pop()
    elif kind=='native-end':o._native_end['returned']=None
    elif kind=='old-input':o._input_last_job['source_initial_context_sha256']='0'*64
    elif kind=='marker':f.marker['pending_request_eligible']=False
    elif kind=='timing':f.timing['timed_events']['dsp_interrupt_request']['event_counts']['withdrawn']-=1
    elif kind=='timing-pair':
        [row for row in f.timing['timed_events']['recent'] if row.get('kind')=='dtirq_timing_request'][-1]['asserted']=True
    elif kind=='clock':f.clock+=1
    elif kind=='address':changes['address']=0x500000D0
    elif kind=='width':changes['width']=4
    elif kind=='credit':o._input_serial=548;o._input_words=1641
    else:
        address={'job':0x445A8,'job-generation':0x44588,'target':0x445A0,
            'global-producer':0x45864,'global-consumer':0x45868,'result-producer':0x458AC,'result-consumer':0x458B0,
            'pending-tail':0x45888,'mcu-consumer':0xBB624,'channel':0xBB5F4,'gain':0xBB600,
            'saved-channel':0xBB61C,'saved-gain':0xBB61E,'fifo':0xB9E3C}[kind]
        f.low[address]^=4
    with pytest.raises(Trap):issue(f,**changes)
    assert o._input_words in(12,1641)


def test_original_next_nine_reads_conversion_filters_and_publications_execute(source):
    from unicorn import Uc,UC_ARCH_ARM,UC_MODE_THUMB,UC_HOOK_CODE,UC_HOOK_MEM_READ
    from unicorn import arm_const as arm
    f=source;cpu=Uc(UC_ARCH_ARM,UC_MODE_THUMB)
    for base,data in((0,f.low),(0x08000000,f.image),(0x40000000,f.sram),(0x50000000,bytes(0x1000))):
        cpu.mem_map(base,len(data));cpu.mem_write(base,bytes(data))
    ids=[getattr(arm,f'UC_ARM_REG_R{n}') for n in range(13)]+[arm.UC_ARM_REG_SP,arm.UC_ARM_REG_LR,arm.UC_ARM_REG_PC]
    cpu.reg_write(arm.UC_ARM_REG_CPSR,f.cpsr)
    for register,value in zip(ids,f.regs):cpu.reg_write(register,value)
    f.owner._read=cpu.mem_read;f.owner._regs=lambda n:cpu.reg_read(ids[n]);f.clock-=1
    before=deepcopy((f.owner._requests,f.owner._commits,f.owner._native_end,f.owner._input_context,
        f.owner.initial_output_snapshot()));reads=[]
    def timing():
        f.timing['last_instruction']=f.clock;f.timing['counter']=(f.clock//32)%5000
        f.timing['timed_events']['total_qbits']=f.clock//32;return f.timing
    def code(cpu,pc,width,user):
        if pc==0x400018D0:cpu.emu_stop()
        else:f.clock+=1
    def read(cpu,access,address,width,value,user):
        result=read_pipeline_input(f.owner,address,width,pc=cpu.reg_read(ids[15]),sp=cpu.reg_read(ids[13]),
            timing_snapshot=timing,marker_snapshot=lambda:f.marker,enabled=True)
        assert result==0;reads.append((address,cpu.reg_read(ids[15]),width));cpu.mem_write(address,result.to_bytes(width,'little'))
    cpu.hook_add(UC_HOOK_CODE,code);cpu.hook_add(UC_HOOK_MEM_READ,read,begin=0x50000000,end=0x50000FFF)
    cpu.emu_start(0x081835CF,0,count=10000)
    assert cpu.reg_read(ids[15])==0x400018D0 and len(reads)==9
    assert f.owner._input_words==21 and f.owner._input_serial==8 and f.owner._input_stage==0
    validate_pipeline_inputs(f.owner)
    assert struct.unpack('<I',cpu.mem_read(0x458AC,4))[0]==171
    assert (f.owner._requests,f.owner._commits,f.owner._native_end,f.owner._input_context,
        f.owner.initial_output_snapshot())==before


@pytest.mark.parametrize('kind',['missing-deferred','deferred-time','deferred-request','deferred-value',
    'last-word','last-time','request','epoch','budget','marker'])
def test_stored_finite_pipeline_never_reconstructs_or_rebases_past_input(source,kind):
    f=source;o=f.owner;assert issue(f)==0;validate_pipeline_inputs(o)
    if kind=='missing-deferred':o._input_last_job.pop('first_deferred_receipt')
    elif kind=='deferred-time':o._input_last_job['first_deferred_receipt']['device_tick']=f.clock
    elif kind=='deferred-request':o._input_last_job['first_deferred_receipt']['triplet']['request_sha256']='0'*64
    elif kind=='deferred-value':o._input_last_job['first_deferred_receipt']['latest']['value']=1
    elif kind=='last-word':o._input_latest['value']=1
    elif kind=='last-time':o._input_last_tick+=1
    elif kind=='request':o._input_triplet['request_sha256']='0'*64
    elif kind=='epoch':o._input_triplet['epoch']=(632,633,45)
    elif kind=='budget':o._input_words=8221
    else:o._input_last_job['native_marker_observation']={}
    with pytest.raises(Trap):validate_pipeline_inputs(o)


def test_normal_machine_first_word_partial_and_three_immediate_results_plus_following_outputs_roundtrip(evidence,tmp_path):
    from unicorn import UC_HOOK_CODE
    m=savestates.load_state(OT208Machine(evidence[0],evidence[2]),evidence[1]);o=m.dsp_runtime_request_epoch
    old=deepcopy((m.dsp_runtime_request.snapshot()['requests'],m.virtual_receive_job_underflow.snapshot(),
        m.virtual_receive_underflow.snapshot(),m.virtual_deferred_receive_underflow.snapshot(),
        o._native_end,o._input_context,o.initial_output_snapshot()))
    tick=m.device_clock();assert m.run(1,quantum=1)=='budget_exhausted'
    assert o._input_words==13 and o._input_last_tick==tick+1;o.validate_state()
    target=tmp_path/'actual-job2-word13.ppst';savestates.save_state(m,target)
    clone=savestates.load_state(OT208Machine(evidence[0],m.profile),target)
    assert compare(m,clone)['equal']
    first=deepcopy(first_deferred(o))
    def complete(machine):
        def stop(uc,pc,width,user):
            if len(machine.dsp_runtime_request_epoch._commits)==12:
                machine.pending=('stop','actual_job2_12_output_receipts');uc.emu_stop()
        hook=machine.uc.hook_add(UC_HOOK_CODE,stop,begin=0x080EE050,end=0x080EE050)
        try:assert machine.run(1,quantum=10000)=='actual_job2_12_output_receipts'
        finally:machine.uc.hook_del(hook)
    complete(m);complete(clone)
    assert compare(m,clone)['equal'] and o._input_words==21 and len(o._commits)==12
    assert first_deferred(o)==first
    assert (m.dsp_runtime_request.snapshot()['requests'],m.virtual_receive_job_underflow.snapshot(),
        m.virtual_receive_underflow.snapshot(),m.virtual_deferred_receive_underflow.snapshot(),
        o._native_end,o._input_context,o.initial_output_snapshot())==old
    o.validate_state();target=tmp_path/'actual-job2-twelve-outputs.ppst';savestates.save_state(m,target)
    restored=savestates.load_state(OT208Machine(evidence[0],m.profile),target)
    assert compare(m,restored)['equal']
    for _ in range(256):assert m.run(1,quantum=1)==restored.run(1,quantum=1)=='budget_exhausted'
    assert compare(m,restored)['equal'] and restored.dsp_runtime_request_epoch._input_words==21


def test_actual_first548_credit_boundary_full_archive_roundtrip_preserves_every_pending_budget(tmp_path):
    firmware,path=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_JOB2_CREDIT_STATE')
    if not firmware or not path:pytest.skip('external image and actual first548 credit-boundary archive required')
    path=Path(path)
    assert sha256(path.read_bytes()).hexdigest()=='f8a3e6d5e14a35e70b603fe069755834795e3ce1ced7a7a2662de11f69734a3d'
    manifest=json.loads((path.parent/'execution-source-manifest.json').read_text())
    assert manifest['frozen_source_changes']==manifest['source_changes_during_copy']==[]
    profile=OT208Profile(**json.loads((path.parent/'selected-profile.json').read_text()))
    m=savestates.load_state(OT208Machine(firmware,profile),path);o=m.dsp_runtime_request_epoch
    assert (m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(73614442,122828555,0x0818365E)
    assert o._input_words==1641 and o._input_serial==548 and o._input_stage==0
    assert len(o._requests)==len(o._commits)==548 and o._pending_commit is None
    assert len(m.dsp_runtime_request._requests)==164 and m.virtual_receive_job_underflow._words==480
    assert m.virtual_receive_underflow._next==9 and m.virtual_deferred_receive_underflow._next==3
    assert o._native_end['returned']['device_tick']==100913032
    assert first_deferred(o)['latest']['global_request_serial']==168
    assert [r['logical_serial'] for r in o._requests]==list(range(165,713))
    assert all(r['state']=='pending; DSP execution unsupported' for r in o._requests+m.dsp_runtime_request._requests)
    before=fingerprint(m);target=tmp_path/'actual548-full.ppst';savestates.save_state(m,target)
    clone=savestates.load_state(OT208Machine(firmware,profile),target)
    assert fingerprint(clone)==before and compare(m,clone)['equal']
    assert clone.dsp_runtime_request_epoch._input_words==1641
    with pytest.raises(Trap,match='before its first credit boundary'):
        clone.run(1,quantum=1)
    assert clone.dsp_runtime_request_epoch._input_words==1641
