"""Actual FF, native first return and one selected cycle3 start reply."""
from copy import deepcopy
import json
import os
from pathlib import Path

import pytest
from unicorn import UC_HOOK_CODE

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.virtual_keytone_start import ADDRESS,POLL_PC,SLEEP_RETURN
from phoneemu.savestates import load_state,save_state
from tests.ot208_state_comparison import compare


@pytest.fixture(scope='module')
def source():
    firmware,value=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_KEYTONE_INITIAL_FF_RUN')
    if not firmware or not value:
        pytest.skip('external image and real original-order cycle3 pre-FF archive required')
    root=Path(value);profile=OT208Profile(**json.loads((root/'diagnostic.json').read_text())['settings'])
    return firmware,profile,root/'before_queued_ff.ppst'


def fresh(source):
    m=load_state(OT208Machine(source[0],source[1]),source[2])
    assert (m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(210809085,388589061,0x080D8EAA)
    assert m.virtual_keytone_cycle._sleep_return is None and m.virtual_keytone_cycle._reply is None
    assert m.keytone_power_output_cycle.zero_snapshot()['mcu_zero_requests']==1
    return m


def old(m):
    return deepcopy((m.keytone_power_output_cycle.zero_snapshot(),m.virtual_sim_card.snapshot(),
        m.sim_dma.snapshot(),m.keypad.snapshot(),m.virtual_initial_playback_ack.snapshot()['issued_test_inputs'],
        *(getattr(m,n).snapshot()['issued_notifications']for n in
            ('virtual_wt_stop_service','virtual_second_wt_stop_service','virtual_third_wt_stop_service')),
        *(getattr(m,n).snapshot()['issued_test_inputs']for n in('virtual_keytone_start','virtual_second_keytone_start'))))


def stop_at(m,pc):
    def stop(uc,where,width,user):
        if m.pending is None:m.pending=('stop','actual_first_return_or_reply');uc.emu_stop()
    hook=m.uc.hook_add(UC_HOOK_CODE,stop,begin=pc,end=pc)
    try:
        for _ in range(100):
            result=m.run(1,quantum=10000)
            if result!='budget_exhausted':return result
        pytest.fail('bounded native return/reply was not reached')
    finally:m.uc.hook_del(hook)


def test_real_one_ff_store_preserves_ram_zero_wait_and_complete_graph(source,tmp_path):
    m=fresh(source);before=old(m);keytone=deepcopy(m.virtual_keytone_cycle.snapshot())
    low=m.diagnostic_memory_read(0,0x100000);sram=m.diagnostic_memory_read(0x40000000,0xA000)
    assert m.run(1,quantum=1)=='budget_exhausted'
    assert (m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(210809086,388589062,0x080D8EAC)
    ff=m.keytone_power_output_cycle.ff_snapshot()['captured_request']
    assert ff['proof']['keytone_request_write_ordinal']==58763 and ff['proof']['kernel_clock']==2035
    assert m.analog_audio_power_request.snapshot()['captured_keytone_cycle_outputs'][1]==ff
    assert old(m)==before and m.virtual_keytone_cycle.snapshot()==keytone
    assert m.diagnostic_memory_read(0,0x100000)==low and m.diagnostic_memory_read(0x40000000,0xA000)==sram
    p=tmp_path/'actual-ff.ppst';save_state(m,p)
    restored=load_state(OT208Machine(source[0],source[1]),p)
    assert compare(m,restored)['equal']


def test_native_first_return_precedes_single_reply_without_rebasing_source_or_budgets(source,tmp_path):
    m=fresh(source);before=old(m);owner=m.virtual_keytone_cycle
    request,call=deepcopy(owner._request),deepcopy(owner._sleep_call)
    assert stop_at(m,SLEEP_RETURN)=='actual_first_return_or_reply'
    assert owner._sleep_return is not None and owner._sleep_return['kernel_clock']==2036
    assert owner._reply is None and owner.snapshot()['issued_test_inputs']==1
    assert m.keytone_power_output_cycle.ff_snapshot()['mcu_ff_requests']==1
    assert stop_at(m,POLL_PC)=='actual_first_return_or_reply'
    assert owner._reply is None and m.board.sherif._words[ADDRESS]==1
    assert stop_at(m,POLL_PC+2)=='actual_first_return_or_reply'
    s=owner.snapshot()
    assert (m.instruction_clock(),m.device_clock())==(210811263,388591239)
    assert s['issued_test_inputs']==2 and s['issued_start_replies']==1
    assert owner._request==request and owner._sleep_call==call
    assert s['start_reply']['value']==2 and s['start_reply']['request_write_ordinal']==58763
    assert m.board.sherif._words[ADDRESS]==1 and old(m)==before
    assert m.native_key_event_count==4 and m.diagnostic_memory_read(0x42E38,2)==b'\x05\x06'
    p=tmp_path/'actual-first-reply.ppst';save_state(m,p)
    restored=load_state(OT208Machine(source[0],source[1]),p)
    assert compare(m,restored)['equal']


@pytest.mark.parametrize('bad',['ff-record','authority-ff','request-hash'])
def test_current_ff_state_cannot_resume_missing_or_reassigned_output_history(source,tmp_path,bad):
    m=fresh(source);assert m.run(1,quantum=1)=='budget_exhausted'
    if bad=='ff-record':m.keytone_power_output_cycle._ff=None
    elif bad=='authority-ff':m.analog_audio_power_request._keytone_cycle_outputs=m.analog_audio_power_request._keytone_cycle_outputs[:1]
    else:m.keytone_power_output_cycle._request_hash='0'*64
    p=tmp_path/'invalid.ppst'
    try:save_state(m,p)
    except ValueError:return
    with pytest.raises(ValueError):load_state(OT208Machine(source[0],source[1]),p)
