"""Genuine native VAPDN producer, independent of its unvisited queued25 sink."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest
from unicorn import UC_HOOK_CODE

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.savestates import load_state,save_state
from tests.ot208_state_comparison import compare


@pytest.fixture(scope='module')
def native(tmp_path_factory):
    firmware,value=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_VAPDN_ROUTE_UPDATE_RUN')
    if not firmware or not value:pytest.skip('external image and genuine pre-VAPDN state required')
    root=Path(value);seed=root/'pre-cancel-vapdn24.ppst'
    assert sha256(seed.read_bytes()).hexdigest()=='e7f10b71041f6125418150180074074eaa20d4c6f4e233aad4f6af949d374a6f'
    profile=OT208Profile(**json.loads((root/'diagnostic.json').read_text(encoding='utf-8'))['settings'])
    m=load_state(OT208Machine(firmware,profile),seed)
    sources=deepcopy(m.vapdn_route_update_source_snapshot());keys=m.keypad.snapshot();callbacks=m.native_key_event_count
    before=(m.instruction_clock(),m.device_clock());low=bytearray(m.diagnostic_memory_read(0,0x100000));sram=bytearray(m.diagnostic_memory_read(0x40000000,0xA000))
    def gate(uc,pc,width,user):
        if m.pending is None and m.opaque_vapdn_route_update._completed:
            m.pending=('stop','vapdn_producer_gate');uc.emu_stop()
    hook=m.uc.hook_add(UC_HOOK_CODE,gate,begin=0x08183FEC,end=0x08183FEC)
    try:assert m.run(1,quantum=128)=='vapdn_producer_gate'
    finally:m.uc.hook_del(hook)
    target=tmp_path_factory.mktemp('native-vapdn')/'closed.ppst';save_state(m,target)
    return firmware,profile,m,target,sources,keys,callbacks,before,low,sram


def test_actual_native_six_stores_and_full_state_leave_prior_owned_records_exact(native):
    firmware,profile,m,path,sources,keys,callbacks,before,low,sram=native
    owner=m.opaque_vapdn_route_update;snapshot=owner.snapshot()
    assert m.cpu.reg(15)==0x08183FEC and m.cpu.reg(5)==0x80500100
    assert (m.instruction_clock()-before[0],m.device_clock()-before[1])==(67,67)
    assert snapshot['completed'] and not snapshot['sequence_pending'] and len(snapshot['native_stores'])==6
    assert m.vapdn_route_update_source_snapshot()==sources and m.keypad.snapshot()==keys and m.native_key_event_count==callbacks
    assert snapshot['source_known_mask']==0x3F and snapshot['source_unknown_mask']==0xFFC0
    for row in snapshot['native_stores'][1:]:
        a,w,v=row['address'],row['width'],row['value']
        data,offset=(low,a)if a<0x100000 else(sram,a-0x40000000)
        data[offset:offset+w]=v.to_bytes(w,'little')
    assert bytes(low)==m.diagnostic_memory_read(0,0x100000) and bytes(sram)==m.diagnostic_memory_read(0x40000000,0xA000)
    assert m.board.config[0x8050010C]==0x24 and m.board.config[0x80500208]==0
    clone=load_state(OT208Machine(firmware,profile),path)
    assert compare(m,clone)['equal'] and clone.opaque_vapdn_route_update.snapshot()==snapshot


@pytest.mark.parametrize('kind',['store','parent','tick','frame','pending','analog-hash','AM-bool'])
def test_current_creator_refuses_damaged_producer_history(native,tmp_path,kind):
    firmware,profile,_,path,*_=native;m=load_state(OT208Machine(firmware,profile),path);owner=m.opaque_vapdn_route_update
    if kind=='store':owner._stores.pop()
    elif kind=='parent':owner._source['zero_request_sha256']='0'*64
    elif kind=='tick':owner._stores[2]['device_tick']-=1
    elif kind=='frame':owner._frame=bytes(128)
    elif kind=='pending':owner._step=1
    elif kind=='analog-hash':owner._source['analog_history_sha256']='0'*64
    else:
        q=list(owner._source['native_context']['am_queue']);q[1]=False
        owner._source['native_context']['am_queue']=tuple(q)
    with pytest.raises((ValueError,RuntimeError)):save_state(m,tmp_path/'invalid.ppst')


def test_original_first_only_v63_native_archive_retains_exact_receipt_on_new_callbacks(native):
    firmware,profile,*_=native
    original=Path(os.environ['OT208_VAPDN_ROUTE_UPDATE_RUN']).parent/'native-nosim-cancel-vapdn-producer63-20261104-173000'/'actual-vapdn-producer-gate.ppst'
    assert sha256(original.read_bytes()).hexdigest()=='c4f6b5ec59b98d42fc045dc40a14d1836c2fa802743502109cbe3fa2a64fe6dd'
    m=load_state(OT208Machine(firmware,profile),original)
    assert m.opaque_vapdn_route_update._completed and m.opaque_vapdn_route_update._step is None
    assert m.opaque_vapdn_route_update._source['analog_history_sha256']==m.vapdn_route_update_source_snapshot()['zero']['post_analog_sha256']
