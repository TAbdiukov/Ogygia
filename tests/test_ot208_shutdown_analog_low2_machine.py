"""Actual resource99 low2 output through normal routing and complete states."""
from copy import deepcopy
import json,os
from pathlib import Path
import pytest
from unicorn import UC_HOOK_CODE
from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.savestates import load_state,save_state
from phoneemu.errors import Trap
from tests.ot208_state_comparison import compare
from tests.test_ot208_audio_epoch_states import rewrite


@pytest.fixture(scope='module')
def source():
    fw,path=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_SHUTDOWN_LOW2_STATE')
    if not fw or not path:pytest.skip('external image and actual resource99 low2 pre-read state required')
    p=Path(path);profile=OT208Profile(**json.loads(p.with_name('diagnostic.json').read_text())['settings'])
    return fw,p,profile


@pytest.fixture(scope='module')
def finished(source,tmp_path_factory):
    m=load_state(OT208Machine(source[0],source[2]),source[1])
    before=deepcopy(dict(analog=m.analog_audio_power_request.snapshot(),ff=m.analog_shutdown_audio_ff.snapshot(),
        nonzero=m.opaque_shutdown_analog_power.snapshot(),start=m.virtual_shutdown_audio_start.snapshot(),
        stop=m.virtual_shutdown_wt_stop.snapshot(),epochs=m.audio_runtime_epochs.snapshot()))
    low=m.diagnostic_memory_read(0,0x100000);sram=m.diagnostic_memory_read(0x40000000,0xA000)
    def stop(cpu,pc,n,user):
        if m.pending is None:m.pending=('stop','actual_resource99_low2_clobber');cpu.emu_stop()
    hook=m.uc.hook_add(UC_HOOK_CODE,stop,begin=0x081842C4,end=0x081842C4)
    try:assert m.run(10,quantum=100)=='actual_resource99_low2_clobber'
    finally:m.uc.hook_del(hook)
    assert m.diagnostic_memory_read(0,0x100000)==low and m.diagnostic_memory_read(0x40000000,0xA000)==sram
    target=tmp_path_factory.mktemp('resource99-low2')/'native-low2.ppst';save_state(m,target)
    return m,target,before


def test_actual_native_output_preserves_every_old_history_and_all_unknown_upper_lanes(finished):
    m,path,before=finished;owner=m.opaque_shutdown_analog_low2;state=owner.snapshot()
    assert state['completed']and state['board_store_validated']and state['global_store_observed']
    assert(state['representative'],state['known_mask'],state['unknown_mask'])==(28,31,0xFFE0)
    assert m.board.config[0x80500208]==28
    analog=m.analog_audio_power_request.snapshot();record=analog['captured_shutdown_audio_low2']
    expected=deepcopy(before['analog']);expected.update(authored_configuration_word=28,
        mcu_shutdown_audio_low2_clears=1,captured_shutdown_audio_low2=record,
        partial_control_word=dict(representative=28,known_mask=31,unknown_mask=0xFFE0))
    assert analog==expected
    assert m.analog_shutdown_audio_ff.snapshot()==before['ff']
    assert m.opaque_shutdown_analog_power.snapshot()==before['nonzero']
    assert m.virtual_shutdown_audio_start.snapshot()==before['start']
    assert m.virtual_shutdown_wt_stop.snapshot()==before['stop']
    assert m.audio_runtime_epochs.snapshot()==before['epochs']
    assert m.virtual_shutdown_wt_stop.snapshot()['issued_notifications']==7
    assert m.virtual_shutdown_audio_start.snapshot()['issued_test_inputs']==2
    assert len(analog['captured_shutdown_cycle_low2'])==10
    assert len(analog['captured_keytone_cycle_outputs'])==18


def test_completed_partial_full_archive_restores_callback_joins_and_original_zero_ff_proofs(source,finished):
    m,path,_=finished;r=load_state(OT208Machine(source[0],m.profile),path)
    proof=compare(m,r);assert proof['equal'],proof['differences']
    owner=r.opaque_shutdown_analog_low2
    assert r.analog_shutdown_audio_ff._low2_successor.__self__ is owner
    assert r.opaque_shutdown_analog_power._low2_successor.__self__ is owner
    assert owner._publisher.__self__ is r.analog_audio_power_request
    for earlier in(r.analog_shutdown_audio_ff,r.opaque_shutdown_analog_power,r.virtual_shutdown_audio_start,
        r.virtual_commanded_off,r.shutdown_audio_programming,r.analog_shutdown_queued_zero):earlier.validate_state()
    with pytest.raises(Trap):r.analog_audio_power_request.read_override(0x80500208,2,pc=r.cpu.reg(15))


@pytest.mark.parametrize('bad',['root','publication','source','authority'])
def test_current_archive_requires_actual_partial_owner_source_and_authority(source,finished,tmp_path,bad):
    m,path,_=finished
    def change(manifest):
        nodes=manifest['graph']['nodes'];root=nodes[manifest['graph']['root']['ref']]['attrs']
        if bad=='root':root.pop('opaque_shutdown_analog_low2')
        elif bad=='authority':nodes[root['analog_audio_power_request']['ref']]['attrs'].pop('_shutdown_audio_low2')
        else:
            attrs=nodes[root['opaque_shutdown_analog_low2']['ref']]['attrs']
            attrs.pop('_publication'if bad=='publication'else'_source_analog')
    target=tmp_path/(bad+'.ppst');rewrite(path,target,change)
    with pytest.raises(ValueError):load_state(OT208Machine(source[0],m.profile),target)


def test_wrong_width_rejects_before_any_partial_publication(source):
    m=load_state(OT208Machine(source[0],source[2]),source[1]);before=deepcopy(m.analog_audio_power_request.snapshot())
    with pytest.raises(Trap):m.board.read(0x80500208,4)
    assert m.analog_audio_power_request.snapshot()==before
    assert m.opaque_shutdown_analog_low2.snapshot()['captured_partial_output']is None
