"""Installed canonical CPU command25 and full-state authority joins."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.savestates import load_state,save_state
from tests.ot208_state_comparison import compare


@pytest.fixture(scope='module')
def native(tmp_path_factory):
    firmware,value=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_VAPDN_QUEUED25_RUN')
    if not firmware or not value:pytest.skip('external image and genuine queued25 pre-store archive required')
    root=Path(value);seed=root/'pre-queued-vapdn25.ppst'
    assert sha256(seed.read_bytes()).hexdigest()=='755eb1906796199ac039daedf6354680ef8f88284d72982f3154adc13ea6dd4f'
    profile=OT208Profile(**json.loads((root/'diagnostic.json').read_text(encoding='utf-8'))['settings'])
    m=load_state(OT208Machine(firmware,profile),seed)
    old=deepcopy(m.opaque_vapdn_route_update.snapshot());sources=m.vapdn_route_update_source_snapshot()
    keys=m.keypad.snapshot();callbacks=m.native_key_event_count;clocks=(m.instruction_clock(),m.device_clock())
    ram=sha256(m.diagnostic_memory_read(0,0x100000)+m.diagnostic_memory_read(0x40000000,0xA000)).hexdigest()
    assert m.run(1,quantum=1)=='budget_exhausted' and m.cpu.reg(15)==0x080D8EAC
    target=tmp_path_factory.mktemp('native-vapdn25')/'after.ppst';save_state(m,target)
    return firmware,profile,m,target,old,sources,keys,callbacks,clocks,ram


def test_real_one_instruction_store_precedes_spent_owners_and_preserves_all_prior_data(native):
    firmware,profile,m,path,old,sources,keys,callbacks,clocks,ram=native
    owner=m.opaque_vapdn_route_update
    assert m.board.config[0x8050010C]==0x25 and (m.instruction_clock(),m.device_clock())==(clocks[0]+1,clocks[1]+1)
    receipt=owner.validate_queued_output(current_word=m.vapdn_authored_word())
    assert receipt['proof']['device_tick']==clocks[1]+1
    assert receipt['proof']['register_queue'][:2]==(27,27) and receipt['proof']['am_queue'][:4]==(2,0,27,27)
    now=owner.snapshot()
    for key,value in old.items():
        if key=='captured_source':assert {k:now[key][k]for k in value}==value
        else:assert now[key]==value
    assert sources==m.vapdn_route_update_source_snapshot() and keys==m.keypad.snapshot() and callbacks==m.native_key_event_count
    assert ram==sha256(m.diagnostic_memory_read(0,0x100000)+m.diagnostic_memory_read(0x40000000,0xA000)).hexdigest()
    assert compare(m,load_state(OT208Machine(firmware,profile),path))['equal']


@pytest.mark.parametrize('kind',['missing-output','missing-producer','producer-hash','clock','current-word','foreign-owner'])
def test_current_creator_rejects_missing_or_detached_current25_evidence(native,tmp_path,kind):
    firmware,profile,_,path,*_=native;m=load_state(OT208Machine(firmware,profile),path);owner=m.opaque_vapdn_route_update
    if kind=='missing-output':owner._source.pop('queued_output')
    elif kind=='missing-producer':owner._stores.pop()
    elif kind=='producer-hash':owner._source['queued_output']['proof']['producer_sha256']='0'*64
    elif kind=='clock':owner._source['queued_output']['proof']['device_tick']=owner._read_tick
    elif kind=='current-word':m.board.config[0x8050010C]=float(0x25)
    else:m.opaque_vapdn_route_update=None
    with pytest.raises((ValueError,RuntimeError)):save_state(m,tmp_path/'invalid.ppst')


def test_bias25_cannot_borrow_another_phones_real_receipt(native):
    firmware,profile,m,path,*_=native
    clone=load_state(OT208Machine(firmware,profile),path)
    m.voice_analog_bias_request.validate_state(shared_control_owner=m.opaque_vapdn_route_update)
    with pytest.raises(ValueError):
        m.voice_analog_bias_request.validate_state(shared_control_owner=clone.opaque_vapdn_route_update)
    with pytest.raises(ValueError):m.voice_analog_bias_request.validate_state(shared_control_owner=object())
