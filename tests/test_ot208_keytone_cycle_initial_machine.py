"""Native cycle3 request and first wait from the real SIM-present E6."""
from copy import deepcopy
import json
import os
from pathlib import Path

import pytest
from unicorn import UC_HOOK_CODE

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.virtual_keytone_start import IDLE_PC,FRAME_SP,SLEEP_CALL
from phoneemu.savestates import load_state,save_state
from tests.ot208_state_comparison import compare,fingerprint


@pytest.fixture(scope='module')
def source():
    firmware,value=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_KEYTONE_INITIAL_CYCLE_RUN')
    if not firmware or not value:
        pytest.skip('external image and real original-order cycle3 E6 archive required')
    root=Path(value)
    profile=OT208Profile(**json.loads((root/'diagnostic.json').read_text())['settings'])
    return firmware,profile,root/'before_third_tone.ppst'


def fresh(source):
    m=load_state(OT208Machine(source[0],source[1]),source[2])
    assert m.cpu.reg(15)==IDLE_PC and m.instruction_clock()==210803294
    assert m.profile.keytone_cycle_policy=='virtual-cycle3-start' and m.virtual_keytone_cycle.enabled is True
    return m


def old(m):
    return deepcopy((m.keypad.snapshot(),m.virtual_sim_card.snapshot(),m.sim_dma.snapshot(),
        tuple(getattr(m,n).snapshot()['issued_test_inputs']for n in
            ('virtual_initial_playback_ack','virtual_keytone_start','virtual_second_keytone_start')),
        tuple(getattr(m,n).snapshot()['issued_notifications']for n in
            ('virtual_wt_stop_service','virtual_second_wt_stop_service','virtual_third_wt_stop_service'))))


def stop_at(m,pc):
    def stop(uc,where,width,user):
        if m.pending is None:m.pending=('stop','actual_first_wait_boundary');uc.emu_stop()
    hook=m.uc.hook_add(UC_HOOK_CODE,stop,begin=pc,end=pc)
    try:
        for _ in range(100):
            result=m.run(1,quantum=1000)
            if result!='budget_exhausted':return result
        pytest.fail('native first wait did not reach its bounded actual boundary')
    finally:m.uc.hook_del(hook)


def test_actual_context_preflight_is_readonly_and_creates_no_input(source):
    m=fresh(source);before=fingerprint(m);owner=m.virtual_keytone_cycle
    assert owner._context(IDLE_PC,FRAME_SP,phase='idle') and owner._predecessors()
    assert owner._history(3)[0]==58762
    assert owner.snapshot()['issued_test_inputs']==0
    assert compare(before,m)['equal']


def test_native_idle_request_commit_poll_and_first_call_preserve_prior_budgets(source,tmp_path):
    m=fresh(source);before=old(m)
    assert stop_at(m,SLEEP_CALL)=='actual_first_wait_boundary'
    s=m.virtual_keytone_cycle.snapshot()
    assert (m.instruction_clock(),m.device_clock())==(210803309,388271114)
    assert s['issued_idle_inputs']==s['recorded_native_requests']==s['initial_authored_polls']==1
    assert s['issued_start_replies']==0 and s['native_sleep_return'] is s['start_reply'] is None
    assert s['request']==s['accepted_native_store'] and s['request']['write_ordinal']==58763
    assert s['native_request_pre'] is not None and s['native_request_commit'] is not None
    assert s['native_sleep_call'] is not None and m.board.sherif._words[0x5800041C]==1
    assert old(m)==before and m.diagnostic_memory_read(0x42E38,2)==b'\x05\x06'
    path=tmp_path/'first-call.ppst';save_state(m,path)
    restored=load_state(OT208Machine(source[0],source[1]),path)
    assert compare(m,restored)['equal']


def test_actual_first_wait_reaches_unissued_cpu_zero_without_early_reply(source,tmp_path):
    m=fresh(source);before=old(m)
    assert stop_at(m,0x080D8EAA)=='actual_first_wait_boundary'
    s=m.virtual_keytone_cycle.snapshot()
    assert (m.instruction_clock(),m.device_clock())==(210804844,388429068)
    assert s['issued_test_inputs']==1 and s['issued_start_replies']==0
    assert s['native_sleep_call'] is not None and s['native_sleep_return'] is None
    assert m.keytone_power_output_cycle.zero_snapshot()['mcu_zero_requests']==0
    assert m.cpu.reg(1)==0x80500208 and m.cpu.reg(2)==0
    assert old(m)==before and m.native_key_event_count==4
    path=tmp_path/'before-zero.ppst';save_state(m,path)
    restored=load_state(OT208Machine(source[0],source[1]),path)
    assert compare(m,restored)['equal']
