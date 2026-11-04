"""Second-shutdown route A: actual initial 1C/zero/FF retained, no new inputs."""
from copy import deepcopy
from hashlib import sha256
import json,os
from pathlib import Path
import pytest
from phoneemu.errors import Trap
from ot208.variant import load_unlocked
from ot208.opaque_second_analog_audio_power_read import INITIAL_SCOPE,_digest
from tests import test_ot208_second_analog_audio_power_read as old


@pytest.fixture(scope='module')
def evidence():
    fw=os.environ.get('OT208_UNLOCKED_FIRMWARE');value=os.environ.get('OT208_SECOND_ANALOG_INITIAL_RUN')
    if not fw or not value:pytest.skip('external image and genuine released-Clear pre-analog archive required')
    root=Path(value);p=root/'pre_analog_nonzero.ppst'
    assert sha256(p.read_bytes()).hexdigest()=='c0a3004f0082b22094be3a338240fc8f8283279955721ccbdc4d6021e11640a2'
    proof=json.loads((root/'proof.json').read_text());assert proof['source_changes']==[] and proof['error']is None
    d=json.loads((root/'diagnostic.json').read_text())
    assert(d['instruction_admissions'],d['device_clock_ticks'])==(208233510,347149187)
    return load_unlocked(fw)[0].data,d,(root/'low-ram.bin').read_bytes(),(root/'sram.bin').read_bytes()


@pytest.fixture
def f(evidence):return old.f.__wrapped__(evidence)


def test_actual_initial_order_has_known_low5_and_detached_sealed_object(f):
    before=deepcopy((f.analog,f.first,f.low2,f.wt,f.off,f.restart)),bytes(f.low),bytes(f.sram)
    assert old.issue(f)==31 and f.owner.snapshot()['request_scope']==INITIAL_SCOPE
    assert f.owner.snapshot()['known_mask']==31 and f.owner.snapshot()['unknown_mask']==0xFFE0
    assert f.owner._parents==_digest((f.analog,f.afe,f.wt,f.first,f.low2,f.off,f.restart))
    assert f.wt['request']['address']==0x127D9 and f.analog['captured_third_queued_ff']['value']==255
    assert(deepcopy((f.analog,f.first,f.low2,f.wt,f.off,f.restart)),bytes(f.low),bytes(f.sram))==before


def test_original_native_eight_pc_path_and_all_history_unchanged(f):
    old.test_original_native_second_read_branch_and_clobbers_leave_memory_and_all_parents_unchanged(f)


def test_all2048_upper_assignments_are_native_math_only(f):
    old.test_all_2048_reserved_assignments_follow_the_same_actual_native_path_and_converge(f)


@pytest.mark.parametrize('bad',['first-unissued','old-clear-unissued','old-clear-mask','partial-value',
    'zero-value','third-pc','third-count-bool','mixed-restart','source-binding','stop-bool','stop-align',
    'stop-clear','object','queue','lost-zero','future-partial','control','notification'])
def test_actual_earlier_order_and_retained_stop_are_required_atomically(f,bad):
    if bad=='first-unissued':f.first['issued']=False
    elif bad=='old-clear-unissued':f.low2['completed']=False
    elif bad=='old-clear-mask':f.low2['unknown_mask']=0
    elif bad=='partial-value':f.analog['captured_partial_low2_clear']['value']=31
    elif bad=='zero-value':f.analog['captured_second_queued_zero']['value']=255
    elif bad=='third-pc':f.analog['captured_third_queued_ff']['pc']+=2
    elif bad=='third-count-bool':f.analog['mcu_third_queued_ff_requests']=True
    elif bad=='mixed-restart':f.analog['mcu_pending_ff_restart_requests']=1
    elif bad=='source-binding':f.wt['request']['parents']['analog']='0'*64
    elif bad=='stop-bool':f.wt['request']['address']=True
    elif bad=='stop-align':f.wt['request']['address']+=1
    elif bad=='stop-clear':f.wt['captured_native_stop_clear']['address']-=4
    elif bad=='object':f.low[0x127D8]=3
    elif bad=='queue':f.low[0x45B7C]=2
    elif bad=='lost-zero':f.analog.pop('captured_second_queued_zero')
    elif bad=='future-partial':f.analog['captured_second_shutdown_low2_clear']={}
    elif bad=='control':f.wt['captured_native_control3']['value']=2
    else:f.wt['virtual_inputs'][-1]['notification']=18
    f.owner.enabled=True
    before=f.owner.snapshot(),deepcopy((f.analog,f.first,f.low2,f.wt,f.off,f.restart)),bytes(f.low),bytes(f.sram)
    with pytest.raises(Trap):old.issue(f)
    assert(f.owner.snapshot(),(f.analog,f.first,f.low2,f.wt,f.off,f.restart),bytes(f.low),bytes(f.sram))==before


def test_old_default_stays_unissued_and_does_not_touch_guest(f):
    old.test_intrinsic_default_and_early_boot_do_not_inspect_guest_or_supply_a_word(f)
