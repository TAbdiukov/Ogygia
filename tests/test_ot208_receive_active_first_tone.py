"""Actual first Wood wait and receive transition; detached negatives are unit evidence."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from unicorn import UC_HOOK_CODE

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.receive_job_epoch_deferred import _View
from ot208.cold_first_tone_request import source_snapshot
from ot208.receive_active_first_tone import capture_active_first_tone,validate_active_first_tone
from phoneemu import savestates
from phoneemu.errors import Trap


@pytest.fixture(scope='module')
def actual():
    firmware,root=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_ACTIVE_FIRST_TONE_RUN')
    if not firmware or not root:pytest.skip('external image and genuine active first-tone pre-read required')
    root=Path(root);path=root/'pre-next-boundary.ppst'
    assert sha256(path.read_bytes()).hexdigest()=='f3913ed55af8225a2e244bee132a64bee18f628d25f7d8a7ee64c667c096c606'
    proof=json.loads((root/'proof.json').read_text())
    assert proof['source_changes']==[] and proof['error']is None and proof['result']=='active-tone-receive'
    profile=OT208Profile(**proof['profile'])
    m=savestates.load_state(OT208Machine(firmware,profile),path)
    assert (m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(85666802,147468594,0x0818365E)
    return firmware,profile,path,m


@pytest.fixture
def f(actual):
    m=actual[3];e=m.dsp_runtime_request_epoch
    f=SimpleNamespace(image=m.firmware.data,low=bytearray(m.diagnostic_memory_read(0,0x100000)),
        sram=bytearray(m.diagnostic_memory_read(0x40000000,0xA000)),regs=[m.cpu.reg(n)for n in range(16)],
        tick=m.device_clock(),source=deepcopy(source_snapshot(m)))
    f.current=deepcopy(f.source)
    def read(address,size):
        for begin,data in((0,f.low),(0x40000000,f.sram),(0x08000000,f.image)):
            if begin<=address<address+size<=begin+len(data):return bytes(data[address-begin:address-begin+size])
        pytest.fail('read-only proof touched an unowned MMIO source')
    f.owner=SimpleNamespace(job_serial=2,_image=f.image,_read=read,_regs=lambda n:f.regs[n],_clock=lambda:f.tick,
        _input_words=e._input_words,_input_serial=e._input_serial,_input_stage=e._input_stage,
        _input_triplet=deepcopy(e._input_triplet),_input_latest=deepcopy(e._input_latest),
        _requests=e._requests,_commits=e._commits,_original_receive=e._original_receive,
        _audio_program=lambda:f.current,_audio_stop=lambda:f.current['stop'])
    f.view=_View(f.owner);f.owner._ordinary=f.view._ordinary
    return f


def test_actual_active_transition_is_pure_and_retains_the_historical_unissued_pending_source(f):
    before=bytes(f.low),bytes(f.sram),deepcopy(f.source),f.owner._input_words,f.tick
    proof=capture_active_first_tone(f.view,f.source);validate_active_first_tone(f.view,proof)
    assert proof['first_serial']==proof['logical_serial']==1132
    assert proof['pending_latest']['job_logical_serial']==1131
    pending=proof['pending_triplet']['pending_audio_proof']
    assert pending['source']['operation']['issued']is False and pending['source']['vbi']['mcu_notification_requests']==0
    assert proof['source']['operation']['completed']is True and proof['source']['vbi']['mcu_notification_requests']==1
    assert proof['source']['keytone_start']['request']['write_ordinal']==22896
    assert proof['source']['keytone_start']['native_sleep_return']is None
    assert before==(bytes(f.low),bytes(f.sram),f.source,f.owner._input_words,f.tick)


@pytest.mark.parametrize('kind',['flags','queue','marker-byte','off-flag','registry','player','primitive','sp',
    'code','serial','words','requests','pending','pending-latest','descriptor','operation','operation-partial',
    'med-latch','vbi','vbi-descriptor','authored-word','idle','request','poll','call','return','reply','wait-frame','wait-order'])
def test_changed_native_packet_programming_or_wait_cannot_mint_receive_credit(f,kind):
    addresses={'flags':0xBB544,'queue':0x45BB8,'marker-byte':0xBB4C0,'off-flag':0x45B78,
        'registry':0x6B624,'player':0x12700,'primitive':0x12820}
    tone=f.source['keytone_start']
    if kind in addresses:f.low[addresses[kind]]^=1
    elif kind=='sp':f.regs[13]-=4
    elif kind=='code':f.sram[0x321A]^=1
    elif kind=='serial':f.owner._input_serial+=4
    elif kind=='words':f.owner._input_words-=1
    elif kind=='requests':f.owner._requests=f.owner._requests[:-1]
    elif kind=='pending':f.owner._input_triplet.pop('pending_audio_proof')
    elif kind=='pending-latest':f.owner._input_latest['job_logical_serial']-=1
    elif kind=='descriptor':f.source['operation']['cold_first_tone_request']['med_request_address']=0x127D8
    elif kind=='operation':f.source['operation']['operation_global_store_observed']=False
    elif kind=='operation-partial':f.source['operation']['operation_partial_word']['unknown_mask']=0
    elif kind=='med-latch':f.source['med']['shared_pending_operation_word']=0
    elif kind=='vbi':f.source['vbi']['mcu_notification_requests']=0
    elif kind=='vbi-descriptor':f.source['vbi']['captured_request']['proof'].pop('cold_first_tone_request')
    elif kind=='authored-word':f.source['stop']['authored_control']=[3,0xFFFF]
    elif kind=='idle':tone['issued_idle_inputs']=False
    elif kind=='request':tone['request']['write_ordinal']+=1
    elif kind=='poll':tone['initial_authored_poll']['value']=2
    elif kind=='call':
        tone['native_sleep_call']['registers']=list(tone['native_sleep_call']['registers'])
        tone['native_sleep_call']['registers'][0]=1
    elif kind=='return':tone['native_sleep_return']={}
    elif kind=='reply':tone['start_reply']={}
    elif kind=='wait-frame':tone['native_sleep_call']['frame_sha256']='0'*64
    elif kind=='wait-order':tone['native_sleep_call']['device_tick']=tone['request']['device_tick']
    else:raise AssertionError(kind)
    before=bytes(f.low),bytes(f.sram),deepcopy(f.source),f.owner._input_words,f.tick
    with pytest.raises(Trap):capture_active_first_tone(f.view,f.source)
    assert before==(bytes(f.low),bytes(f.sram),f.source,f.owner._input_words,f.tick)


def test_retained_wait_receipt_allows_later_metadata_append_but_not_a_new_input_admission(f):
    proof=capture_active_first_tone(f.view,f.source)
    # Synthetic metadata evolution tests retained-proof semantics only. It
    # does not execute a return or claim an actual accepted audio response.
    f.current['keytone_start']['native_sleep_return']={'synthetic_unit_append':True}
    f.current['keytone_start']['start_reply']={'synthetic_unit_append':True}
    f.current['keytone_start']['issued_start_replies']=1
    f.current['keytone_start']['issued_test_inputs']=2
    validate_active_first_tone(f.view,proof)
    with pytest.raises(Trap):capture_active_first_tone(f.view,f.current)
    assert f.owner._input_words==3393


def test_installed_native_three_reads_keep_actual_wait_pending_and_roundtrip_every_owner(actual,tmp_path):
    from tests.ot208_state_comparison import compare
    firmware,profile,path,_=actual;m=savestates.load_state(OT208Machine(firmware,profile),path);e=m.dsp_runtime_request_epoch
    before=deepcopy((e._requests,e._pre_stores,e._commits,m.virtual_wt_stop_service.snapshot(),
        m.virtual_receive_job_underflow.snapshot(),m.dsp_runtime_request.snapshot(),m.keypad.snapshot(),
        m.virtual_keytone_start.snapshot(),m.dsp_second_upsample_fir_copy.snapshot(),m.afe_med_configuration_cycle.snapshot(),
        m.opaque_afe_audio_operation_reassert.snapshot(),m.vbi_second_audio_notification.snapshot()))
    def stop(uc,pc,width,user):
        if m.pending is None:m.pending=('stop','active_first_tone_deferred_return');uc.emu_stop()
    hook=m.uc.hook_add(UC_HOOK_CODE,stop,begin=0x400018D0,end=0x400018D0)
    try:assert m.run(1,quantum=20000)=='active_first_tone_deferred_return'
    finally:m.uc.hook_del(hook)
    assert (e._input_words,e._input_serial,e._input_stage)==(3396,1133,0)
    assert (e._requests,e._pre_stores,e._commits,m.virtual_wt_stop_service.snapshot(),
        m.virtual_receive_job_underflow.snapshot(),m.dsp_runtime_request.snapshot(),m.keypad.snapshot(),
        m.virtual_keytone_start.snapshot(),m.dsp_second_upsample_fir_copy.snapshot(),m.afe_med_configuration_cycle.snapshot(),
        m.opaque_afe_audio_operation_reassert.snapshot(),m.vbi_second_audio_notification.snapshot())==before
    proof=e._input_triplet['active_audio_proof']['first_tone_proof']
    assert proof==e._input_last_job['active_audio_proof']['first_tone_proof']
    assert proof['first_serial']==1132 and proof['pending_latest']['job_logical_serial']==1131
    assert e._input_triplet['audio_marker_omitted']is True
    assert e._input_triplet['audio_transition']['first_active_serial']==1132
    assert m.virtual_keytone_start.snapshot()['issued_start_replies']==0
    from ot208.receive_job_epoch_pipeline import validate_pipeline_inputs
    saved_triplet,saved_job=deepcopy(e._input_triplet),deepcopy(e._input_last_job)
    try:
        for kind in('drop','wait','source'):
            e._input_triplet=deepcopy(saved_triplet);e._input_last_job=deepcopy(saved_job)
            receipt=e._input_triplet['active_audio_proof']
            if kind=='drop':receipt.pop('first_tone_proof')
            elif kind=='wait':receipt['first_tone_proof']['source']['keytone_start']['native_sleep_call']['device_tick']+=1
            else:receipt['first_tone_proof']['pending_latest']['job_logical_serial']-=1
            e._input_last_job['active_audio_proof']=deepcopy(receipt)
            with pytest.raises(Trap):validate_pipeline_inputs(e)
    finally:e._input_triplet,e._input_last_job=saved_triplet,saved_job
    archive=tmp_path/'actual-active-first-tone-three.ppst';savestates.save_state(m,archive)
    clone=savestates.load_state(OT208Machine(firmware,profile),archive)
    assert compare(m,clone)['equal']
