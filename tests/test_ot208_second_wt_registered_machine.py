"""Installed dynamic second-stop watch on the genuine held Clear request."""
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
from tests.test_ot208_audio_epoch_states import rewrite


@pytest.fixture(scope='module')
def evidence():
    fw=os.environ.get('OT208_UNLOCKED_FIRMWARE');value=os.environ.get('OT208_SECOND_WT_REGISTERED_RUN')
    if not fw or not value:pytest.skip('external image and coherent registered-stop pre-branch state required')
    root=Path(value);path=root/'pre-stop.ppst'
    assert sha256(path.read_bytes()).hexdigest()=='13d3af73e2aba19df32705cd6847acd4d1fad246a74a33670164a0b1b284d614'
    d=json.loads((root/'diagnostic.json').read_text())
    return fw,OT208Profile(**d['settings']),path


def phone(evidence,path=None):return load_state(OT208Machine(evidence[0],evidence[1]),path or evidence[2])


@pytest.fixture(scope='module')
def committed(evidence):
    m=phone(evidence);o=m.virtual_second_wt_stop_service
    assert m._second_wt_stop_write_hook is None
    low=m.diagnostic_memory_read(0,0x100000);sram=m.diagnostic_memory_read(0x40000000,0xA000)
    first=deepcopy(m.virtual_wt_stop_service.snapshot());old=deepcopy((m.virtual_keytone_start.snapshot(),
        m.virtual_initial_playback_ack.snapshot(),m.sim_dma.snapshot(),m.virtual_sim_card.snapshot(),m.keypad.snapshot()))
    def stop(u,pc,n,user):
        if m.pending is None and o._request is not None:m.pending=('stop','registered_second_stop_commit');u.emu_stop()
    h=m.uc.hook_add(UC_HOOK_CODE,stop,begin=0x080E90D0,end=0x080E90D0)
    try:assert m.run(1,quantum=16)=='registered_second_stop_commit'
    finally:m.uc.hook_del(h)
    expected=bytearray(low);expected[0x127D9]=1
    assert m.diagnostic_memory_read(0,len(low))==expected and m.diagnostic_memory_read(0x40000000,len(sram))==sram
    assert o._pre['registers'][4]==0x127D8 and o._request['address']==0x127D9 and o._saw_store is True
    assert o._event==o._completed==0 and o._inputs==[]
    assert m._second_wt_stop_write_hook[0]==0x127D9
    assert m.virtual_wt_stop_service.snapshot()['request']==first['request']
    assert m.virtual_wt_stop_service.snapshot()['virtual_inputs']==first['virtual_inputs']
    assert (m.virtual_keytone_start.snapshot(),m.virtual_initial_playback_ack.snapshot(),m.sim_dma.snapshot(),
        m.virtual_sim_card.snapshot(),m.keypad.snapshot())==old
    assert m.keypad.pressed=={24} and m.native_key_event_count==2
    return m


def test_actual_store_is_observed_at_registered_byte_without_clock_or_budget_reconstruction(committed):
    m=committed;o=m.virtual_second_wt_stop_service
    assert o._request['store_device_tick']==346837654 and o._request['commit_device_tick']==346837655
    assert(m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(208216514,346837655,0x080E90D0)
    assert o.snapshot()['issued_notifications']==0 and o.snapshot()['recorded_native_stop_requests']==1


def test_active_commit_keeps_existing_armed_deadline_archive_ban(committed,tmp_path):
    assert committed.deadline_gate.active
    with pytest.raises(ValueError,match='armed transition: deadline_gate'):
        save_state(committed,tmp_path/'unsupported-transition.ppst')


@pytest.fixture(scope='module')
def settled(evidence,tmp_path_factory):
    m=phone(evidence);o=m.virtual_second_wt_stop_service
    def stop(u,pc,n,user):
        if m.pending is None and o._completed==7:
            m.pending=('stop','registered_second_pre_vbi');u.emu_stop()
    h=m.uc.hook_add(UC_HOOK_CODE,stop,begin=0x080D9844,end=0x080D9844)
    try:
        for _ in range(20):
            result=m.run(1,quantum=10000)
            if result!='budget_exhausted':break
        assert result=='registered_second_pre_vbi'
    finally:m.uc.hook_del(h)
    assert o._event==o._completed==7 and len(o._inputs)==7 and not m.deadline_gate.active
    assert o._request['address']==0x127D9 and m._second_wt_stop_write_hook[0]==0x127D9
    assert m.virtual_wt_stop_service.snapshot()['issued_notifications']==7
    assert m.virtual_keytone_start.snapshot()['issued_test_inputs']==2
    assert m.sim_dma.snapshot()['accepted_starts']==m.virtual_sim_card.snapshot()['t0_commands']==139
    assert m.keypad.pressed=={24} and m.native_key_event_count==2
    path=tmp_path_factory.mktemp('registered-second-stop')/'pre-vbi.ppst';save_state(m,path)
    return m,path


def test_normal_roundtrip_rebinds_dynamic_watch_and_retains_all_aliases(evidence,settled):
    m,path=settled;r=phone(evidence,path)
    result=compare(m,r);assert result['equal'],result['differences']
    assert r._second_wt_stop_write_hook[0]==0x127D9
    assert r.virtual_second_wt_stop_service._first.__self__ is r.virtual_wt_stop_service
    getter=r.virtual_second_wt_stop_service._regs
    assert getter.__closure__ and any(cell.cell_contents is r for cell in getter.__closure__)
    assert getter(4)==r.cpu.reg(4)
    previous=r._second_wt_stop_write_hook
    r.rebind_second_wt_stop_write_hook();r.rebind_second_wt_stop_write_hook()
    assert r._second_wt_stop_write_hook==previous


@pytest.mark.parametrize('bad',['pre-r4','request-address'])
def test_current_archive_cannot_rebase_the_captured_stop_byte(evidence,settled,tmp_path,bad):
    _,path=settled
    def change(manifest):
        nodes=manifest['graph']['nodes'];root=nodes[manifest['graph']['root']['ref']]['attrs']
        owner=nodes[root['virtual_second_wt_stop_service']['ref']]['attrs']
        def item(ref,key):return next(v for k,v in nodes[ref['ref']]['items']if k==key)
        if bad=='pre-r4':nodes[item(owner['_pre'],'registers')['ref']]['items'][4]=0x12748
        else:
            fields=nodes[owner['_request']['ref']]['items']
            next(row for row in fields if row[0]=='address')[1]=0x12749
    target=tmp_path/(bad+'.ppst');rewrite(path,target,change)
    with pytest.raises(ValueError):phone(evidence,target)
