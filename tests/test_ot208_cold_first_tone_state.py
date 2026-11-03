"""Normal archive joins for the first cold MED receipt, without reconstruction."""
from hashlib import sha256
from copy import deepcopy
import json
import os
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208 import state
from ot208.native_receive_job_cancellation import digest
from phoneemu import savestates
from phoneemu.errors import Trap


@pytest.fixture(scope='module')
def prefix():
    image,root=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_COLD_FIRST_TONE_MED_RUN')
    if not image or not root:pytest.skip('external image and coherent cold first MED archive required')
    root=Path(root);proof=json.loads((root/'proof.json').read_text());path=root/'after-med.ppst'
    assert proof['source_changes']==[] and proof['error'] is None
    assert sha256(path.read_bytes()).hexdigest()=='1353dea9d2cc80399ba87ff18fd972b17edfcc1050f3b9447a13950f3b86c32c'
    profile=OT208Profile(**proof['profile'])
    m=savestates.load_state(OT208Machine(image,profile),path)
    assert (m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(85656593,147164632,0x080D8FF2)
    return image,profile,path,m


def rewrite(source,target,change):
    with ZipFile(source)as incoming,ZipFile(target,'w',compression=ZIP_DEFLATED)as outgoing:
        for info in incoming.infolist():
            data=incoming.read(info.filename)
            if info.filename=='manifest.json':
                manifest=json.loads(data);change(manifest);data=json.dumps(manifest,separators=(',',':')).encode()
            outgoing.writestr(info.filename,data)


def fir_node(manifest):
    return next(n for n in manifest['graph']['nodes']if n.get('cls')=='ot208.dsp_second_upsample_fir_copy.DSPSecondUpsampleFIRCopy')


def test_actual_descriptor_is_required_and_shared_after_normal_archive_restore(prefix):
    m=prefix[3];proof=m.dsp_second_upsample_fir_copy.snapshot()['cold_first_tone_request']
    assert proof==m.afe_med_configuration_cycle.snapshot()['cold_first_tone_request']
    assert proof['handle_address']==0x12700 and proof['med_request_address']==0x12820
    assert proof['source_stop_request_sha256']==digest(m.virtual_wt_stop_service.snapshot()['request'])
    assert m.virtual_keytone_start.snapshot()['issued_test_inputs']==0
    assert m.dsp_runtime_request_epoch._input_words==3381 and len(m.dsp_runtime_request_epoch._requests)==1132


def test_detached_program_source_is_host_only_and_rebound_by_complete_archive(prefix,tmp_path):
    from tests.ot208_state_comparison import compare
    image,profile,_,m=prefix
    before=m.instruction_clock(),m.device_clock(),m.virtual_wt_stop_service.snapshot()
    source=m.receive_audio_program_snapshot()
    assert source['tag']=='actual-first-tone-program-source-v1'
    assert source['fir']['cold_first_tone_request']==source['med']['cold_first_tone_request']
    assert source['operation']['issued'] is False and source['vbi']['mcu_notification_requests']==0
    source['fir']['cold_first_tone_request']['request_words'][0]=0
    assert m.dsp_second_upsample_fir_copy.snapshot()['cold_first_tone_request']['request_words'][0]==0x240001
    assert (m.instruction_clock(),m.device_clock(),m.virtual_wt_stop_service.snapshot())==before
    path=tmp_path/'cold-med-current48.ppst';manifest=savestates.save_state(m,path)
    epoch=next(n for n in manifest['graph']['nodes']if n.get('cls')=='ot208.dsp_runtime_request_epoch.DSPRuntimeRequestEpoch')
    assert '_audio_program'not in epoch['attrs']
    clone=savestates.load_state(OT208Machine(image,profile),path)
    assert compare(m,clone)['equal']
    assert clone.dsp_runtime_request_epoch._audio_program.__self__ is clone
    assert clone.receive_audio_program_snapshot()==m.receive_audio_program_snapshot()
    clone.dsp_runtime_request_epoch._audio_program=None
    with pytest.raises(ValueError,match='actual Machine binding'):
        savestates.save_state(clone,tmp_path/'detached-program.ppst')


@pytest.mark.parametrize('owner_name',['dsp_second_upsample_fir_copy','afe_med_configuration_cycle'])
def test_pending_factory_recomputes_private_parent_history_before_any_input(prefix,monkeypatch,owner_name):
    m=prefix[3];owner=getattr(m,owner_name)
    before=m.instruction_clock(),m.device_clock(),m.keypad.snapshot()
    with monkeypatch.context()as edit:
        edit.setattr(owner,'_parents','0'*64)  # Explicitly corrupt metadata fixture, never executed.
        with pytest.raises(Trap):m.receive_audio_program_snapshot()
    assert (m.instruction_clock(),m.device_clock(),m.keypad.snapshot())==before


def test_stored_vbi_descriptor_cannot_alias_integer_zero_with_false(prefix,monkeypatch):
    m=prefix[3];proof=deepcopy(m.dsp_second_upsample_fir_copy.snapshot()['cold_first_tone_request'])
    proof['request_words'][1]=False
    # This is a deliberately corrupt metadata fixture, never a native output.
    with monkeypatch.context()as edit:
        edit.setattr(m.vbi_second_audio_notification,'_request',dict(address=0x80320004,width=2,
            value=0x838,pc=0x08184B86,proof={'cold_first_tone_request':proof}))
        with pytest.raises(Trap):state._validate_cold_first_tone(m)


def test_active_med_cannot_erase_all_fir_and_descriptor_history_together(prefix,monkeypatch,tmp_path):
    m=prefix[3];copy=m.dsp_second_upsample_fir_copy
    with monkeypatch.context()as edit:
        edit.setattr(copy._copy,'_writes',[])
        edit.setattr(copy,'_parents',None)
        edit.setattr(copy,'_cold_followup_request',None)
        with pytest.raises(ValueError,match='complete native first-tone FIR history'):
            savestates.save_state(m,tmp_path/'erased-prefix.ppst')


@pytest.mark.parametrize('kind',['missing','null','pointer','stop-source','old-schema-with-field','old-schema-missing-cold'])
def test_incomplete_or_retrospective_receipts_reject_atomically(prefix,tmp_path,kind):
    image,profile,path,m=prefix
    before=m.dsp_second_upsample_fir_copy.snapshot(),m.cpu.snapshot(),m.device_clock()
    def corrupt(manifest):
        node=fir_node(manifest)
        if kind in('old-schema-with-field','old-schema-missing-cold'):
            old=dict(state.configuration(m),state_policy=state.PROSPECTIVE_SIM_T0_PUBLICATION_POLICY)
            manifest['identity']['configuration_sha256']=savestates.sha256(savestates._json(old)).hexdigest()
        if kind in('missing','old-schema-missing-cold'):node['attrs'].pop('_cold_followup_request')
        elif kind=='null':node['attrs']['_cold_followup_request']=None
        elif kind in('pointer','stop-source'):
            receipt=manifest['graph']['nodes'][node['attrs']['_cold_followup_request']['ref']]
            key='med_request_address'if kind=='pointer'else'source_stop_request_sha256'
            for item in receipt['items']:
                if item[0]==key:item[1]=0x127D8 if kind=='pointer'else'0'*64;break
            else:raise AssertionError(key)
    target=tmp_path/(kind+'.ppst');rewrite(path,target,corrupt)
    with pytest.raises(ValueError):savestates.load_state(OT208Machine(image,profile),target)
    assert (m.dsp_second_upsample_fir_copy.snapshot(),m.cpu.snapshot(),m.device_clock())==before


def test_legacy_completed12748_copy_retains_original_shape_and_whole_off_state():
    image,root=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_LEGACY_POWERED_OFF_RUN')
    if not image or not root:pytest.skip('external genuine legacy native virtual-off state required')
    root=Path(root);diagnostic=json.loads((root/'diagnostic.json').read_text())
    m=savestates.load_state(OT208Machine(image,OT208Profile(**diagnostic['settings'])),root/'powered-off.ppst')
    assert m.powered_off is True
    copy=m.dsp_second_upsample_fir_copy
    assert copy._cold_followup_request is None and 'cold_first_tone_request'not in copy.snapshot()
    assert copy.snapshot()['captured_halfwords']==16
    assert m.virtual_wt_stop_service.snapshot()['request']['address']==0x12749
