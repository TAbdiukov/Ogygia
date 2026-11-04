"""Normal Machine publication of the genuine A-order native queued zero."""
import json

import pytest

from ot208.analog_audio_power_request import PORT, STORE_PC
from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from tests.ot208_state_comparison import compare
from tests.test_ot208_audio_epoch_states import rewrite
from tests.test_ot208_second_keytone_initial_zero import evidence


@pytest.fixture(scope='module')
def current(evidence, tmp_path_factory):
    root, firmware, image, diagnostic, low, sram = evidence
    machine = load_state(OT208Machine(firmware, OT208Profile(**diagnostic['settings'])), root / 'pre_queued_zero.ppst')
    before = machine.virtual_second_keytone_start.snapshot()
    assert machine.run(1, quantum=1) == 'budget_exhausted'
    assert (machine.instruction_clock(), machine.device_clock(), machine.cpu.reg(15)) == (
        208250701, 347469069, STORE_PC + 2)
    assert machine.diagnostic_memory_read(0, len(low)) == low
    assert machine.diagnostic_memory_read(0x40000000, len(sram)) == sram
    assert machine.virtual_second_keytone_start.snapshot() == before
    path = tmp_path_factory.mktemp('second-tone-a-zero') / 'actual-zero.ppst'
    save_state(machine, path)
    return machine, path


def test_one_native_strh_changes_only_current_authority_and_own_output_record(current):
    machine, _ = current
    state = machine.analog_second_keytone_queued_zero.snapshot()
    assert state['mcu_zero_requests'] == 1
    assert (state['representative'], state['known_mask'], state['unknown_mask']) == (0, 31, 0xFFE0)
    assert state['captured_request']['proof']['keytone_request_write_ordinal'] == 53059
    analog = machine.analog_audio_power_request.snapshot()
    assert analog['authored_configuration_word'] == 0
    assert analog['captured_second_queued_zero']['value'] == 0
    assert analog['captured_third_queued_ff']['value'] == 255
    assert analog['captured_second_shutdown_low2_clear']['value'] == 28
    assert analog['partial_control_word'] == dict(representative=0, known_mask=31, unknown_mask=0xFFE0)
    tone = machine.virtual_second_keytone_start.snapshot()
    assert tone['issued_test_inputs'] == 1 and tone['issued_start_replies'] == 0
    assert tone['native_sleep_return'] is None
    assert machine.virtual_sim_card.snapshot()['t0_commands'] == machine.sim_dma.snapshot()['accepted_starts'] == 139
    assert machine.keypad.pressed == set() and machine.keypad.snapshot()['edge_count'] == 6
    with pytest.raises(Trap):
        machine.read(PORT, 2)


def test_published_zero_restores_entire_cpu_ram_devices_graph_and_bindings(evidence, current):
    root, firmware, image, diagnostic, low, sram = evidence
    restored = load_state(OT208Machine(firmware, OT208Profile(**diagnostic['settings'])), current[1])
    result = compare(current[0], restored)
    assert result['equal'], result['differences']
    assert restored.analog_second_keytone_queued_zero._keytone.__self__ is restored.virtual_second_keytone_start
    assert restored.analog_second_keytone_queued_zero._analog.__self__ is restored.analog_audio_power_request
    assert restored.analog_second_keytone_queued_zero._record.__self__ is restored.analog_audio_power_request


def test_published_zero_cannot_reconstruct_a_missing_request_pre_stage(evidence, current, tmp_path):
    def change(manifest):
        nodes = manifest['graph']['nodes']
        root = nodes[manifest['graph']['root']['ref']]['attrs']
        nodes[root['virtual_second_keytone_start']['ref']]['attrs']['_pre'] = None
    path = tmp_path / 'missing-request-pre.ppst'
    rewrite(current[1], path, change)
    root, firmware, image, diagnostic, low, sram = evidence
    with pytest.raises(ValueError):
        load_state(OT208Machine(firmware, OT208Profile(**diagnostic['settings'])), path)
