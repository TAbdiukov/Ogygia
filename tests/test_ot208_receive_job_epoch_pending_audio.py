"""The actual first native pending-audio packet supplies no audio response."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.receive_job_epoch_pipeline import read_pipeline_input,validate_pipeline_inputs
from phoneemu import savestates
from phoneemu.errors import Trap
from tests.test_ot208_receive_job_epoch_resume import source as make_source
from tests.ot208_state_comparison import compare


@pytest.fixture(scope='module')
def evidence():
    firmware,path=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_JOB2_PENDING_AUDIO_STATE')
    if not firmware or not path:pytest.skip('external image and actual pre-own600 pending audio callback required')
    path=Path(path)
    assert sha256(path.read_bytes()).hexdigest()=='a6db87064ff2cfb33bd3182128a20965431a8e8da675c2ac3ea894b10c5e26b0'
    manifest=json.loads((path.parent/'execution-source-manifest.json').read_text())
    assert manifest['frozen_source_changes']==manifest['source_changes_during_copy']==[]
    return firmware,path,OT208Profile(**json.loads((path.parent/'selected-profile.json').read_text()))


@pytest.fixture(scope='module')
def actual(evidence):
    m=savestates.load_state(OT208Machine(evidence[0],evidence[2]),evidence[1])
    assert (m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(76334473,125548586,0x0818365E)
    assert m.dsp_runtime_request_epoch._input_words==1797
    return m


@pytest.fixture
def source(actual):return make_source.__wrapped__(actual)


def issue(f,**changes):
    return read_pipeline_input(f.owner,**(dict(address=0x50000110,width=2,pc=0x0818365E,sp=f.regs[13],
        timing_snapshot=lambda:f.timing,marker_snapshot=lambda:f.marker,enabled=True)|changes))


def test_actual_first_pending_audio_cpu_packet_and_receive_source_join_without_audio_input(source):
    f=source;o=f.owner;before=deepcopy((o._requests,o._commits,o._native_end,o._input_context,
        o._input_last_job['native_credit_release'],o.initial_output_snapshot())),bytes(f.low),bytes(f.sram)
    assert issue(f)==0;validate_pipeline_inputs(o)
    assert o._input_words==1798 and o._input_latest['job_logical_serial']==600
    assert o._input_latest['coexisting_pending_mcu_audio_request'] is True
    assert o._input_triplet['pending_audio_proof']['queue_words']==[0,0,1,0,0x08184AF9,0x20040]
    assert ((o._requests,o._commits,o._native_end,o._input_context,o._input_last_job['native_credit_release'],
        o.initial_output_snapshot()),bytes(f.low),bytes(f.sram))==before


@pytest.mark.parametrize('kind',['packet-count','packet-handler','packet-value','active-byte','code','active-audio'])
def test_changed_or_unproven_audio_context_cannot_supply_receive_or_audio_word(source,kind):
    f=source
    if kind=='code':f.image=f.image[:0xEAA64]+bytes(2)+f.image[0xEAA66:]
    else:
        address={'packet-count':0x45BB4,'packet-handler':0x45BBC,'packet-value':0x45BC0,
            'active-byte':0xBB4C0,'active-audio':0xBB545}[kind];f.low[address]^=4
    with pytest.raises(Trap):issue(f)
    assert f.owner._input_words==1797


@pytest.mark.parametrize('kind',['proof','classification','packet','code'])
def test_stored_pending_classification_retains_its_actual_queue_proof(source,kind):
    f=source;o=f.owner;assert issue(f)==0;validate_pipeline_inputs(o)
    if kind=='proof':o._input_triplet.pop('pending_audio_proof')
    elif kind=='classification':o._input_latest['coexisting_pending_mcu_audio_request']=False
    elif kind=='packet':o._input_triplet['pending_audio_proof']['queue_words'][-1]^=1
    else:o._input_triplet['pending_audio_proof']['native_code_sha256'][0]='0'*64
    with pytest.raises(Trap):validate_pipeline_inputs(o)


def test_normal_machine_pending_audio_three_plus_nine_native_words_and_outputs_roundtrip(evidence,tmp_path):
    from unicorn import UC_HOOK_CODE
    m=savestates.load_state(OT208Machine(evidence[0],evidence[2]),evidence[1]);o=m.dsp_runtime_request_epoch
    old=deepcopy((o._requests,o._commits,o._native_end,o._input_context,o._input_last_job['native_credit_release'],
        o.initial_output_snapshot(),m.afe_pending_audio_start.snapshot(),m.vbi_pending_audio_notification.snapshot(),
        m.virtual_initial_playback_ack.snapshot()))
    assert m.run(1,quantum=1)=='budget_exhausted' and o._input_words==1798
    target=tmp_path/'actual-pending-audio-firstword.ppst';savestates.save_state(m,target)
    clone=savestates.load_state(OT208Machine(evidence[0],m.profile),target)
    assert compare(m,clone)['equal']
    def complete(machine):
        def stop(uc,pc,width,user):
            if len(machine.dsp_runtime_request_epoch._commits)==608:
                machine.pending=('stop','actual_pending_audio608_outputs');uc.emu_stop()
        hook=machine.uc.hook_add(UC_HOOK_CODE,stop,begin=0x080EE050,end=0x080EE050)
        try:assert machine.run(1,quantum=10000)=='actual_pending_audio608_outputs'
        finally:machine.uc.hook_del(hook)
    complete(m);complete(clone)
    assert compare(m,clone)['equal'] and o._input_words==1809 and len(o._commits)==608
    assert (o._requests[:604],o._commits[:604],o._native_end,o._input_context,o._input_last_job['native_credit_release'],
        o.initial_output_snapshot(),m.afe_pending_audio_start.snapshot(),m.vbi_pending_audio_notification.snapshot(),
        m.virtual_initial_playback_ack.snapshot())==old
    target=tmp_path/'actual-pending-audio608.ppst';savestates.save_state(m,target)
    restored=savestates.load_state(OT208Machine(evidence[0],m.profile),target)
    assert compare(m,restored)['equal']
