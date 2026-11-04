"""A closed analog zero does not imply the subsequent native queue producer."""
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
    firmware,value=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_VAPDN_ROUTE_UPDATE_RUN')
    if not firmware or not value:pytest.skip('external image and genuine V62 pre-VAPDN archive required')
    root=Path(value);old=root/'pre-cancel-vapdn24.ppst'
    assert sha256(old.read_bytes()).hexdigest()=='e7f10b71041f6125418150180074074eaa20d4c6f4e233aad4f6af949d374a6f'
    profile=OT208Profile(**json.loads((root/'diagnostic.json').read_text(encoding='utf-8'))['settings'])
    machine=load_state(OT208Machine(firmware,profile),old)
    assert machine.opaque_voice_dac_shutdown._published
    assert not machine.opaque_vapdn_route_update._issued and machine.opaque_vapdn_route_update._stores==[]
    current=tmp_path_factory.mktemp('vapdn-update-state')/'current.ppst';save_state(machine,current)
    return firmware,profile,old,current,machine


def test_v62_zero_stays_closed_while_new_producer_is_pristine(migrated):
    firmware,profile,old,current,machine=migrated
    clone=load_state(OT208Machine(firmware,profile),current)
    assert compare(machine,clone)['equal']
    parent=clone.vapdn_route_update_source_snapshot()['zero']
    assert parent['published'] and parent['completed'] and 'captured_source' not in parent
    assert parent['request_sha256'] is not None and parent['source_sha256'] is not None


def rewrite(source,target,add):
    with ZipFile(source)as old,ZipFile(target,'w',compression=ZIP_DEFLATED)as new:
        for info in old.infolist():
            data=old.read(info.filename)
            if info.filename=='manifest.json':
                manifest=json.loads(data)
                nodes=[n for n in manifest['graph']['nodes']if n.get('cls')=='ot208.machine.OT208Machine']
                assert len(nodes)==1;attrs=nodes[0]['attrs'];field='opaque_vapdn_route_update'
                if add:assert field not in attrs;attrs[field]=None
                else:assert field in attrs;attrs.pop(field)
                data=json.dumps(manifest,separators=(',',':')).encode()
            new.writestr(info.filename,data)


@pytest.mark.parametrize('legacy',[True,False])
def test_older_future_owner_and_missing_current_owner_reject(migrated,tmp_path,legacy):
    firmware,profile,old,current,_=migrated;target=tmp_path/'invalid.ppst'
    rewrite(old if legacy else current,target,legacy)
    with pytest.raises(ValueError):load_state(OT208Machine(firmware,profile),target)


@pytest.mark.parametrize('field',['_read','_regs','_cpsr','_sources','_authored','_clock'])
def test_native_source_cannot_be_detached(migrated,monkeypatch,field):
    from ot208.state import _validate_vapdn_route_update
    machine=migrated[-1]
    with monkeypatch.context()as patch:
        patch.setattr(machine.opaque_vapdn_route_update,field,lambda *args,**kwargs:None)
        with pytest.raises(ValueError,match='binding'):_validate_vapdn_route_update(machine)
