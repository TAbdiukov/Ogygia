"""An older native control read never implies its future shutdown output."""
from hashlib import sha256
import json
import os
from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.savestates import load_state,save_state
from tests.ot208_state_comparison import compare


@pytest.fixture(scope='module')
def migrated(tmp_path_factory):
    firmware,value=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_VOICE_DAC_SHUTDOWN_RUN')
    if not firmware or not value:pytest.skip('external image and genuine V61 pre-shutdown archive required')
    root=Path(value);old=root/'pre-cancel-analog13.ppst'
    assert sha256(old.read_bytes()).hexdigest()=='9b498fa6659c105a140e79600c37fd7475ec565dec88c26372a79cbea635964a'
    profile=OT208Profile(**json.loads((root/'diagnostic.json').read_text(encoding='utf-8'))['settings'])
    machine=load_state(OT208Machine(firmware,profile),old)
    assert not machine.opaque_voice_dac_shutdown._issued
    assert machine.analog_audio_power_request._voice_dac_shutdown is None
    current=tmp_path_factory.mktemp('voice-dac-shutdown-state')/'current.ppst';save_state(machine,current)
    return firmware,profile,old,current,machine


def test_exact_v61_migration_is_pristine_and_current_graph_restores(migrated):
    firmware,profile,old,current,machine=migrated
    clone=load_state(OT208Machine(firmware,profile),current)
    assert compare(machine,clone)['equal']
    owner=clone.opaque_voice_dac_shutdown
    assert owner._regs.__self__ is clone.cpu
    assert owner._record.__self__ is clone.analog_audio_power_request
    assert not any((owner._issued,owner._completed,owner._board_store,owner._global_store,owner._published))


def rewrite(source,target,cls,field,add):
    with ZipFile(source)as old,ZipFile(target,'w',compression=ZIP_DEFLATED)as new:
        for info in old.infolist():
            data=old.read(info.filename)
            if info.filename=='manifest.json':
                manifest=json.loads(data)
                nodes=[n for n in manifest['graph']['nodes']if n.get('cls')==cls]
                assert len(nodes)==1;attrs=nodes[0]['attrs']
                if add:assert field not in attrs;attrs[field]=None
                else:assert field in attrs;attrs.pop(field)
                data=json.dumps(manifest,separators=(',',':')).encode()
            new.writestr(info.filename,data)


@pytest.mark.parametrize('legacy',[True,False])
@pytest.mark.parametrize('cls,field',[
    ('ot208.machine.OT208Machine','opaque_voice_dac_shutdown'),
    ('ot208.analog_audio_power_request.AnalogAudioPowerRequest','_voice_dac_shutdown')])
def test_older_future_fields_and_missing_current_authority_reject(migrated,tmp_path,legacy,cls,field):
    firmware,profile,old,current,_=migrated;target=tmp_path/'invalid.ppst'
    rewrite(old if legacy else current,target,cls,field,legacy)
    with pytest.raises(ValueError):load_state(OT208Machine(firmware,profile),target)


@pytest.mark.parametrize('field',['_read','_regs','_cpsr','_sources','_authored','_record','_clock'])
def test_source_or_publisher_cannot_be_detached(migrated,monkeypatch,field):
    from ot208.state import _validate_voice_dac_shutdown
    machine=migrated[-1]
    with monkeypatch.context()as patch:
        patch.setattr(machine.opaque_voice_dac_shutdown,field,lambda *args,**kwargs:None)
        with pytest.raises(ValueError,match='binding'):_validate_voice_dac_shutdown(machine)
