"""Normal native third-stop service for the captured SIM first1 request."""
import pytest
from unicorn import UC_HOOK_CODE

from ot208.machine import OT208Machine
from phoneemu.savestates import load_state, save_state
from tests.ot208_state_comparison import compare
from tests.test_ot208_audio_epoch_states import rewrite
from tests.test_ot208_third_wt_registered import actual


@pytest.fixture(scope='module')
def stopped(actual, tmp_path_factory):
    machine = actual
    def boundary(uc, pc, size, unused):
        if machine.pending is None:
            machine.pending = ('stop', 'before-third-native-839')
            uc.emu_stop()
    hook = machine.uc.hook_add(UC_HOOK_CODE, boundary, begin=0x080D9844, end=0x080D9844)
    try:
        for _ in range(200):
            result = machine.run(1, quantum=10000)
            if result != 'budget_exhausted':
                break
    finally:
        machine.uc.hook_del(hook)
    assert result == 'before-third-native-839'
    path = tmp_path_factory.mktemp('third-registered-stop')/'actual-seven.ppst'
    save_state(machine, path)
    return machine, path


def test_actual_seven_42_service_preserves_old_budgets_and_held_first_digit(stopped):
    machine, _ = stopped
    assert (machine.instruction_clock(), machine.device_clock(), machine.cpu.reg(15)) == (
        210780766, 387949167, 0x080D9844)
    state = machine.virtual_third_wt_stop_service.snapshot()
    assert state['request']['address'] == 0x127D9
    assert state['issued_notifications'] == state['completed_native_tick_events'] == state['event_stage'] == 7
    assert [row['control'] for row in state['virtual_inputs']] == [2]*6+[0]
    assert state['captured_native_control3']['value'] == 3
    assert state['captured_pending_vbi839'] is None and state['native_state2_observed'] is False
    assert machine.virtual_wt_stop_service.snapshot()['issued_notifications'] == 7
    assert machine.virtual_second_wt_stop_service.snapshot()['issued_notifications'] == 7
    assert machine.virtual_keytone_start.snapshot()['issued_test_inputs'] == 2
    assert machine.virtual_second_keytone_start.snapshot()['issued_test_inputs'] == 2
    assert machine.virtual_sim_card.snapshot()['t0_commands'] == machine.sim_dma.snapshot()['accepted_starts'] == 139
    assert machine.keypad.pressed == {11} and machine.keypad.snapshot()['edge_count'] == 7
    assert machine.diagnostic_memory_read(0x42E38, 2) == bytes.fromhex('0505')
    assert machine._third_wt_stop_write_hook[0] == 0x127D9


def test_full_graph_roundtrip_rebinds_same_captured_player_and_owner_hooks(stopped):
    machine, path = stopped
    restored = load_state(OT208Machine(machine.firmware.path, machine.profile), path)
    result = compare(machine, restored)
    assert result['equal'], result['differences']
    assert restored.virtual_third_wt_stop_service._object_address() == 0x127D8
    assert restored._third_wt_stop_write_hook[0] == 0x127D9
    assert restored.virtual_third_wt_stop_service._second_wt.__self__ is restored.virtual_second_wt_stop_service
    assert restored.virtual_third_wt_stop_service._second_keytone.__self__ is restored.virtual_second_keytone_start


def test_existing_third_request_cannot_lose_its_continuously_observed_pre(stopped, tmp_path):
    def change(manifest):
        nodes = manifest['graph']['nodes']
        root = nodes[manifest['graph']['root']['ref']]['attrs']
        nodes[root['virtual_third_wt_stop_service']['ref']]['attrs']['_pre'] = None
    path = tmp_path/'lost-third-pre.ppst'
    rewrite(stopped[1], path, change)
    machine = stopped[0]
    with pytest.raises(ValueError):
        load_state(OT208Machine(machine.firmware.path, machine.profile), path)
