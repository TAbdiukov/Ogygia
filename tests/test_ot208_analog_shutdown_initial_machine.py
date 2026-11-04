"""Actual A-order cycle3 low2 publication and complete graph state."""
from hashlib import sha256
import json
import os
from pathlib import Path
import pytest
from unicorn import UC_HOOK_CODE

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.savestates import load_state, save_state
from tests.ot208_state_comparison import compare
from tests.test_ot208_audio_epoch_states import rewrite


@pytest.fixture(scope='module')
def current(tmp_path_factory):
    firmware, value = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_ANALOG_INITIAL_LOW2_RUN')
    if not firmware or not value:
        pytest.skip('external unlocked image and genuine A cycle3 prelow2 required')
    root = Path(value)
    path = root/'before_cycle_low2.ppst'
    assert sha256(path.read_bytes()).hexdigest() == '58f722ccc38616128fede5d296e81ea04fa70950e03f36b783bcbc62e1243faf'
    profile = OT208Profile(**json.loads((root/'diagnostic.json').read_text())['settings'])
    machine = load_state(OT208Machine(firmware, profile), path)
    before = machine.diagnostic_memory_read(0, 0x100000), machine.diagnostic_memory_read(0x40000000, 0xA000)
    def clobber(uc, pc, size, unused):
        if machine.pending is None:
            machine.pending = ('stop', 'cycle3-initial-low2-clobbered')
            uc.emu_stop()
    hook = machine.uc.hook_add(UC_HOOK_CODE, clobber, begin=0x081842C4, end=0x081842C4)
    try:
        assert machine.run(1, quantum=100) == 'cycle3-initial-low2-clobbered'
    finally:
        machine.uc.hook_del(hook)
    assert (machine.diagnostic_memory_read(0, 0x100000), machine.diagnostic_memory_read(0x40000000, 0xA000)) == before
    saved = tmp_path_factory.mktemp('cycle3-initial-low2')/'completed.ppst'
    save_state(machine, saved)
    return machine, saved


def test_original_native_low2_publishes_only_one_1c_and_keeps_upper11_unknown(current):
    machine, _ = current
    state = machine.analog_shutdown_output_cycle.snapshot()
    assert state['nonzero_read']['completed'] and state['low2_clear']['completed']
    assert state['low2_clear']['board_store_validated'] and state['low2_clear']['global_store_observed']
    assert (state['representative'], state['known_mask'], state['unknown_mask']) == (28,31,0xFFE0)
    analog = machine.analog_audio_power_request.snapshot()
    assert analog['mcu_shutdown_cycle_low2_clears'] == 1
    assert analog['captured_partial_low2_clear']['value'] == analog['captured_second_shutdown_low2_clear']['value'] == 28
    assert analog['captured_second_queued_zero']['value'] == analog['captured_second_keytone_zero']['value'] == 0
    assert analog['captured_third_queued_ff']['value'] == analog['captured_second_keytone_ff']['value'] == 255
    assert analog['authored_configuration_word'] == 28
    assert machine.virtual_sim_card.snapshot()['t0_commands'] == machine.sim_dma.snapshot()['accepted_starts'] == 139
    assert machine.keypad.pressed == set() and machine.keypad.snapshot()['edge_count'] == 8
    assert machine.diagnostic_memory_read(0x42E38,2) == bytes.fromhex('0506')


def test_actual_published_cycle_roundtrips_full_cpu_graph_and_rebinds_authority(current):
    machine, path = current
    restored = load_state(OT208Machine(machine.firmware.path, machine.profile), path)
    result = compare(machine, restored)
    assert result['equal'], result['differences']
    assert restored.analog_shutdown_output_cycle._analog.__self__ is restored.analog_audio_power_request
    assert restored.analog_shutdown_output_cycle._wt.__self__ is restored.virtual_third_wt_stop_service


@pytest.mark.parametrize('bad',['source-none','publication-none'])
def test_actual_cycle_cannot_drop_source_or_authority_history(current,tmp_path,bad):
    def change(manifest):
        nodes=manifest['graph']['nodes'];root=nodes[manifest['graph']['root']['ref']]['attrs']
        if bad=='source-none':nodes[root['analog_shutdown_output_cycle']['ref']]['attrs']['_source_analog']=None
        else:nodes[root['analog_audio_power_request']['ref']]['attrs']['_shutdown_cycle_low2']=None
    path=tmp_path/(bad+'.ppst');rewrite(current[1],path,change)
    machine=current[0]
    with pytest.raises(ValueError):load_state(OT208Machine(machine.firmware.path,machine.profile),path)
