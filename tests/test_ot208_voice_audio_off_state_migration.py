"""Old snapshots gain no virtual-input history or implicit policy selection."""
from dataclasses import replace
from hashlib import sha256
import json
import os
from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.savestates import load_state,save_state,export_context
from tests.ot208_state_comparison import compare


@pytest.fixture(scope='module')
def migrated(tmp_path_factory):
    firmware,value=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_VOICE_AUDIO_OFF_RUN')
    if not firmware or not value:pytest.skip('external image and genuine V63 pre-read archive required')
    root=Path(value);old=root/'pre-native-analog-low2.ppst'
    assert sha256(old.read_bytes()).hexdigest()=='2752d2776178504e55b6368b94c5a1b3d14c7454e1c0be70bb452f332256a1cc'
    profile=OT208Profile(**json.loads((root/'diagnostic.json').read_text(encoding='utf-8'))['settings'])
    machine=load_state(OT208Machine(firmware,profile),old)
    assert profile.voice_audio_off_policy=='strict'
    assert not machine.virtual_voice_audio_off_zero.enabled
    assert machine.virtual_voice_audio_off_zero._request is None
    current=tmp_path_factory.mktemp('voice-audio-off-state')/'current.ppst';save_state(machine,current)
    return firmware,profile,old,current,machine


def test_v63_migrates_with_no_input_or_implicit_enablement(migrated):
    firmware,profile,old,current,machine=migrated
    clone=load_state(OT208Machine(firmware,profile),current)
    assert compare(machine,clone)['equal']
    assert clone.virtual_voice_audio_off_zero._request is None
    assert not clone.virtual_voice_audio_off_zero.enabled


def test_old_snapshot_cannot_be_loaded_under_an_unrecorded_virtual_policy(migrated):
    firmware,profile,old,current,_=migrated
    selected=replace(profile,voice_audio_off_policy='virtual-post-voice-zero')
    with pytest.raises(ValueError):load_state(OT208Machine(firmware,selected),old)


def test_prospective_policy_selection_changes_no_guest_state_and_roundtrips(migrated,tmp_path):
    firmware,profile,old,current,_=migrated
    machine=load_state(OT208Machine(firmware,profile),current)
    before=(export_context(machine.cpu.save(),machine.cpu),machine.instruction_clock(),machine.device_clock(),
        machine.diagnostic_memory_read(0,0x100000),machine.diagnostic_memory_read(0x40000000,0xA000),
        machine.analog_audio_power_request.snapshot(),machine.opaque_vapdn_route_update.snapshot(),machine.keypad.snapshot())
    machine.profile=replace(profile,voice_audio_off_policy='virtual-post-voice-zero')
    machine.virtual_voice_audio_off_zero.enabled=True
    assert machine.virtual_voice_audio_off_zero._request is None
    after=(export_context(machine.cpu.save(),machine.cpu),machine.instruction_clock(),machine.device_clock(),
        machine.diagnostic_memory_read(0,0x100000),machine.diagnostic_memory_read(0x40000000,0xA000),
        machine.analog_audio_power_request.snapshot(),machine.opaque_vapdn_route_update.snapshot(),machine.keypad.snapshot())
    assert after==before
    target=tmp_path/'selected.ppst';save_state(machine,target)
    clone=load_state(OT208Machine(firmware,machine.profile),target)
    assert compare(machine,clone)['equal']


@pytest.mark.parametrize('legacy',[True,False])
def test_older_future_owner_and_missing_current_owner_reject(migrated,tmp_path,legacy):
    firmware,profile,old,current,_=migrated;target=tmp_path/'invalid.ppst'
    with ZipFile(old if legacy else current)as source,ZipFile(target,'w',compression=ZIP_DEFLATED)as out:
        for info in source.infolist():
            data=source.read(info.filename)
            if info.filename=='manifest.json':
                manifest=json.loads(data);nodes=[n for n in manifest['graph']['nodes']if n.get('cls')=='ot208.machine.OT208Machine'];assert len(nodes)==1
                attrs=nodes[0]['attrs'];field='virtual_voice_audio_off_zero'
                if legacy:assert field not in attrs;attrs[field]=None
                else:assert field in attrs;attrs.pop(field)
                data=json.dumps(manifest,separators=(',',':')).encode()
            out.writestr(info.filename,data)
    with pytest.raises(ValueError):load_state(OT208Machine(firmware,profile),target)


@pytest.mark.parametrize('field',['_read','_regs','_cpsr','_source','_word','_clock'])
def test_input_source_cannot_be_detached(migrated,monkeypatch,field):
    from ot208.state import _validate_voice_audio_off_zero
    machine=migrated[-1]
    with monkeypatch.context()as patch:
        patch.setattr(machine.virtual_voice_audio_off_zero,field,lambda *args,**kwargs:None)
        with pytest.raises(ValueError,match='binding'):_validate_voice_audio_off_zero(machine)


@pytest.mark.parametrize('value',[None,True,'zero'])
def test_profile_rejects_unlabelled_policy_values(value):
    with pytest.raises(ValueError):OT208Profile(voice_audio_off_policy=value)


def test_unlocked_profile_explicitly_selects_only_the_labelled_policy():
    from ot208.profile import load_profile
    profile=load_profile('profiles/ot208-unlocked.toml')
    assert profile.voice_audio_off_policy=='virtual-post-voice-zero'
    assert OT208Profile().voice_audio_off_policy=='strict'
