"""Actual original-order cycle3 zero and owned native delta-timer context."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import struct

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.errors import Trap
from phoneemu.savestates import load_state
from tests import test_ot208_keytone_power_output_cycle as old


@pytest.fixture(scope='module')
def actual():
    firmware,value=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_KEYTONE_INITIAL_ZERO_RUN')
    if not firmware or not value:
        pytest.skip('external image and genuine original-order cycle3 pre-zero archive required')
    root=Path(value);archive=root/'before_queued_zero.ppst'
    assert sha256(archive.read_bytes()).hexdigest()=='4ff4e077d6f254bc91d3211aa62d55c1b4be278f3def7b854e695c1fe1aba91f'
    d=json.loads((root/'diagnostic.json').read_text())
    assert json.loads((root/'proof.json').read_text())['source_changes']==[]
    m=load_state(OT208Machine(firmware,OT208Profile(**d['settings'])),archive)
    assert (m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(210804844,388429068,old.STORE_PC)
    return m


@pytest.fixture
def f(actual):
    return old.build_fixture(actual)


def test_one_actual_zero_only_appends_its_own_request_and_preserves_all_old_records(f):
    before=deepcopy((f.keytone,f.programming,f.shutdown,f.stop,f.afe,f.authority.snapshot()))
    assert old.issue_zero(f)
    s=f.owner.zero_snapshot();p=s['captured_request']['proof']
    assert p['keytone_request_write_ordinal']==58763 and p['kernel_clock']==2034
    assert p['device_tick']==388429068 and s['mcu_zero_requests']==1
    assert f.owner.ff_snapshot()['mcu_ff_requests']==0
    a=f.authority.snapshot()
    assert a['captured_keytone_cycle_outputs']==[s['captured_request']]
    assert a['partial_control_word']==dict(representative=0,known_mask=31,unknown_mask=65504)
    for key in ('mcu_keytone_cycle_outputs','captured_keytone_cycle_outputs'):a.pop(key)
    a.update(authored_configuration_word=28,partial_control_word=dict(representative=28,known_mask=31,unknown_mask=65504))
    assert a==before[-1] and (f.keytone,f.programming,f.shutdown,f.stop,f.afe)==before[:5]
    with pytest.raises(Trap):old.issue_zero(f)
    with pytest.raises(Trap):f.owner.read_override(old.PORT,2,pc=0x080D8EE8,sp=old.FRAME_SP)


def test_actual_native_strh_has_no_ram_or_input_history_side_effect(f):
    old.test_original_native_zero_strh_executes_and_keeps_ram_and_input_histories_unchanged(f)


@pytest.mark.parametrize('changes',[dict(width=4),dict(width=True),dict(value=255),dict(pc=old.STORE_PC+2),
    dict(address=old.PORT+2),dict(sp=old.FRAME_SP+4)])
def test_width_value_pc_address_and_frame_stay_exact(f,changes):
    old.test_zero_requires_exact_native_h16_store(f,changes)


@pytest.mark.parametrize('bad',['missing-pre','missing-commit','missing-accepted','missing-poll','sleep-return',
    'already-replied','invalidated','stale-cursor','program-token','program-fir','program-op-mask',
    'descriptor','mixed-history','first-partial','prior-zero','prior-ff','head','head-delta','head-link',
    'node-delta','node-owner','next-link','current-task','active','wait-state','timer-code'])
def test_actual_request_initial_history_and_native_wait_links_are_required(f,bad):
    if bad in ('missing-pre','missing-commit','missing-accepted','missing-poll','sleep-return',
        'already-replied','invalidated','stale-cursor','program-token','program-fir','program-op-mask'):
        old.test_zero_rejects_missing_or_changed_actual_request_wait_source_or_context(f,bad)
        return
    if bad=='descriptor':del f.programming['captured_native_request']['initial_followup_request']
    elif bad=='mixed-history':f.authority._pending_ff_restart=deepcopy(f.authority._request)
    elif bad=='first-partial':f.authority._partial_low2_clear['known_mask']=True
    elif bad=='prior-zero':f.authority._second_queued_zero['value']=1
    elif bad=='prior-ff':f.authority._third_queued_ff['value']=0
    elif bad=='head':struct.pack_into('<I',f.sram,0x5EC8,0x28124)
    elif bad=='head-delta':struct.pack_into('<I',f.low,0x2F54C,1)
    elif bad=='head-link':struct.pack_into('<I',f.low,0x2F548+12,0x280AC)
    elif bad=='node-delta':struct.pack_into('<I',f.low,0x28124+4,1)
    elif bad=='node-owner':struct.pack_into('<I',f.low,0x28124+8,0x29798)
    elif bad=='next-link':struct.pack_into('<I',f.low,0x2F8A4+16,0x280AC)
    elif bad=='current-task':struct.pack_into('<I',f.sram,0x6594,0x280AC)
    elif bad=='active':struct.pack_into('<I',f.low,0x280AC+0x74,0)
    elif bad=='wait-state':f.low[0x280AC+0x18]=0
    elif bad=='timer-code':f.image=f.image[:0x101CEC]+bytes([f.image[0x101CEC]^1])+f.image[0x101CED:]
    before=deepcopy(f.authority.snapshot())
    with pytest.raises(Trap):old.issue_zero(f)
    assert f.authority.snapshot()==before and f.owner.zero_snapshot()['captured_request'] is None


def test_next_ff_is_not_implicitly_authorized_by_initial_zero_publication(f):
    assert old.issue_zero(f)
    request=deepcopy(f.owner.zero_snapshot()['captured_request']);request['value']=255
    before=deepcopy(f.authority.snapshot())
    with pytest.raises(Trap):f.authority.record_keytone_cycle_output(cycle_serial=3,kind='ff',request=request)
    assert f.authority.snapshot()==before
