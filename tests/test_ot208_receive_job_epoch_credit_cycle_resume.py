"""Second returned credit joins its actual fresh native consumer and histories."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import struct

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.receive_job_epoch_pipeline import read_pipeline_input,validate_pipeline_inputs,gain_for
from ot208.receive_job_epoch_resume import credit,normal_limit,limit_for_serial
from phoneemu import savestates
from phoneemu.errors import Trap
from tests.ot208_state_comparison import compare
from tests.test_ot208_receive_job_epoch_resume import source as make_source


@pytest.fixture(scope='module')
def evidence():
    firmware=os.environ.get('OT208_UNLOCKED_FIRMWARE');path=os.environ.get('OT208_JOB2_CREDIT_CYCLE_INPUT_STATE')
    if not firmware or not path:pytest.skip('external image and actual fresh second-credit first consumer required')
    path=Path(path)
    assert sha256(path.read_bytes()).hexdigest()=='8ac19f14e566d2ec901e26a4e239a38ac22a36d50d865b9ca571989a42b48b0d'
    manifest=json.loads((path.parent/'execution-source-manifest.json').read_text())
    assert manifest['frozen_source_changes']==manifest['source_changes_during_copy']==[]
    return firmware,path,OT208Profile(**json.loads((path.parent/'selected-profile.json').read_text()))


@pytest.fixture(scope='module')
def actual(evidence):
    m=savestates.load_state(OT208Machine(evidence[0],evidence[2]),evidence[1])
    assert (m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(84708099,146028640,0x081835CE)
    return m


@pytest.fixture
def source(actual):return make_source.__wrapped__(actual)


def issue(f,**changes):
    return read_pipeline_input(f.owner,**(dict(address=0x500000B0,width=2,pc=0x081835CE,sp=f.regs[13],
        timing_snapshot=lambda:f.timing,marker_snapshot=lambda:f.marker,enabled=True)|changes))


def roots(owner):
    return owner._input_last_job['native_credit_release'],owner._input_last_job['native_credit_releases']


def test_actual_new_consumer_spends_only_its_word_and_keeps_both_original_receipt_roots(source):
    f=source;o=f.owner;before=deepcopy((o._requests,o._commits,o._native_end,o._input_context,
        roots(o),o.initial_output_snapshot(),f.marker,f.timing)),bytes(f.low),bytes(f.sram)
    assert normal_limit(o)==1644 and issue(f)==0;validate_pipeline_inputs(o)
    assert o._input_words==3289 and o._input_latest['job_logical_serial']==1097
    assert o._input_last_job['dtirq_requests']==317
    assert o._input_last_job['native_marker_observation']['marker_count']==315
    assert o._input_last_job['native_credit_release']['returned']['value']==1096
    assert o._input_last_job['native_credit_releases'][0]['returned']['value']==1644
    assert ((o._requests,o._commits,o._native_end,o._input_context,roots(o),o.initial_output_snapshot(),
        f.marker,f.timing),bytes(f.low),bytes(f.sram))==before


def test_old_band_gain_and_each_serial_keep_their_own_immutable_credit(source):
    f=source;o=f.owner
    assert credit(o,600) is o._input_last_job['native_credit_release']
    assert credit(o,1097) is o._input_last_job['native_credit_releases'][0]
    assert (limit_for_serial(o,547),limit_for_serial(o,600),limit_for_serial(o,1097))==(548,1096,1644)
    old=o._requests[547];code=old['bsi_data_words'].get(0x80220098,old['bsi_data_words'].get(str(0x80220098)))
    gain,_=gain_for(o,548,code)
    assert gain==o._input_last_job['native_credit_release']['pre']['empty_input_progress']['latest']['gain']==164
    assert issue(f)==0;validate_pipeline_inputs(o)
    assert gain_for(o,548,code)[0]==164 and credit(o,600)['returned']['value']==1096


@pytest.mark.parametrize('kind',['missing-tail','missing-store','missing-return','first-receipt','old-request-prefix',
    'request-credit','request','commit','marker-count','superseded','marker-ordinal','marker-barrier','marker-token',
    'request-pair','request-count','old-epoch','clock','limit','consumed','queue','gain','saved','frame','width','address',
    'wrong-pc','audio-source'])
def test_later_ram_limit_or_stale_context_cannot_create_new_input_credit(source,kind):
    f=source;o=f.owner;changes={};state=o._input_last_job['native_credit_releases'][0]
    if kind=='missing-tail':o._input_last_job.pop('native_credit_releases')
    elif kind=='missing-store':state['store']=None
    elif kind=='missing-return':state['returned']=None
    elif kind=='first-receipt':o._input_last_job['native_credit_release']['store']['value']+=1
    elif kind=='old-request-prefix':o._requests[1000]['command']=7
    elif kind=='request-credit':o._requests[1096]['native_job']['native_credit_release_sha256']='0'*64
    elif kind=='request':o._requests[1096]['command']=7
    elif kind=='commit':o._commits.pop()
    elif kind=='marker-count':f.marker['issued_test_inputs']+=1
    elif kind=='superseded':f.marker['superseded_unconsumed_requests']-=1
    elif kind=='marker-ordinal':f.marker['pending_request']['owner_write_count']=22350
    elif kind=='marker-barrier':f.marker['accepted_write_barrier']+=1
    elif kind=='marker-token':f.marker['pending_request_eligible']=False
    elif kind=='request-pair':
        [r for r in f.timing['timed_events']['recent'] if r.get('kind')=='dtirq_timing_request'][-1]['asserted']=True
    elif kind=='request-count':f.timing['timed_events']['dsp_interrupt_request']['event_counts']['withdrawn']-=1
    elif kind=='old-epoch':f.timing['timed_events']['total_qbits']-=5000
    elif kind=='clock':f.clock+=1
    elif kind=='frame':f.sram[f.regs[13]-0x40000000+0x2C]^=2
    elif kind=='width':changes['width']=4
    elif kind=='address':changes['address']=0x500000B6
    elif kind=='wrong-pc':changes['pc']=0x081835E6
    elif kind=='audio-source':o._original_receive=lambda:{}
    else:
        address={'limit':0x445AC,'consumed':0x445A8,'queue':0x45868,'gain':0xBB600,'saved':0xBB61C}[kind]
        f.low[address]^=4
    with pytest.raises(Trap):issue(f,**changes)
    assert o._input_words==3288


def test_original_first_new_nine_reads_convert_and_publish_with_both_receipts_unchanged(source):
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
        f.owner.initial_output_snapshot(),roots(f.owner)));reads=[]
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
    assert (f.owner._input_words,f.owner._input_serial,f.owner._input_stage)==(3297,1100,0)
    validate_pipeline_inputs(f.owner)
    assert struct.unpack('<I',cpu.mem_read(0x458AC,4))[0]==1263
    assert (f.owner._requests,f.owner._commits,f.owner._native_end,f.owner._input_context,
        f.owner.initial_output_snapshot(),roots(f.owner))==before


def test_normal_machine_new_partial_word_following_four_outputs_and_full_state_roundtrip(evidence,tmp_path):
    from unicorn import UC_HOOK_CODE
    m=savestates.load_state(OT208Machine(evidence[0],evidence[2]),evidence[1]);o=m.dsp_runtime_request_epoch
    old=deepcopy((o._requests,o._commits,o._native_end,o._input_context,o.initial_output_snapshot(),roots(o),
        m.dsp_runtime_request.snapshot()['requests'],m.virtual_receive_job_underflow.snapshot()))
    assert m.run(1,quantum=1)=='budget_exhausted' and o._input_words==3289
    target=tmp_path/'actual-own1097-firstword.ppst';savestates.save_state(m,target)
    clone=savestates.load_state(OT208Machine(evidence[0],m.profile),target);assert compare(m,clone)['equal']
    def complete(machine):
        def stop(uc,pc,width,user):
            if len(machine.dsp_runtime_request_epoch._commits)==1104:
                machine.pending=('stop','actual_resumed1104_outputs');uc.emu_stop()
        hook=machine.uc.hook_add(UC_HOOK_CODE,stop,begin=0x080EE050,end=0x080EE050)
        try:assert machine.run(1,quantum=10000)=='actual_resumed1104_outputs'
        finally:machine.uc.hook_del(hook)
    complete(m);complete(clone)
    assert compare(m,clone)['equal'] and o._input_words==3297 and len(o._commits)==1104
    assert (o._requests[:1100],o._commits[:1100],o._native_end,o._input_context,o.initial_output_snapshot(),roots(o),
        m.dsp_runtime_request.snapshot()['requests'],m.virtual_receive_job_underflow.snapshot())==old
    assert all('native_credit_releases' not in r['native_job']['input_progress']['native_job']
        for r in o._requests[-4:])
    target=tmp_path/'actual1104-outputs.ppst';savestates.save_state(m,target)
    restored=savestates.load_state(OT208Machine(evidence[0],m.profile),target);assert compare(m,restored)['equal']
    for _ in range(256):assert m.run(1,quantum=1)==restored.run(1,quantum=1)=='budget_exhausted'
    assert compare(m,restored)['equal'] and restored.dsp_runtime_request_epoch._input_words==3297
