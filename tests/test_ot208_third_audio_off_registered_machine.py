"""Normal third mask3 confinement and complete archived receipts."""
import pytest
from unicorn import UC_HOOK_CODE

from ot208.machine import OT208Machine
from phoneemu.savestates import load_state, save_state
from tests.ot208_state_comparison import compare
from tests.test_ot208_audio_epoch_states import rewrite
from tests.test_ot208_third_audio_off_registered import actual


@pytest.fixture(scope='module')
def completed(actual, tmp_path_factory):
    machine = actual
    low = machine.diagnostic_memory_read(0, 0x100000)
    sram = machine.diagnostic_memory_read(0x40000000, 0xA000)
    def clobber(uc, pc, size, unused):
        if machine.pending is None:
            machine.pending = ('stop', 'third-control-fully-clobbered')
            uc.emu_stop()
    hook = machine.uc.hook_add(UC_HOOK_CODE, clobber, begin=0x080D978A, end=0x080D978A)
    try:
        assert machine.run(1, quantum=100) == 'third-control-fully-clobbered'
    finally:
        machine.uc.hook_del(hook)
    assert machine.diagnostic_memory_read(0, len(low)) == low
    assert machine.diagnostic_memory_read(0x40000000, len(sram)) == sram
    path = tmp_path_factory.mktemp('third-registered-clear')/'completed.ppst'
    save_state(machine, path)
    return machine, path


def test_actual_native_clobber_retains_two_known_bits_and_old_receipts(completed):
    machine, _ = completed
    assert (machine.instruction_clock(), machine.device_clock(), machine.cpu.reg(15)) == (
        210780787, 387949188, 0x080D978A)
    owner = machine.opaque_third_audio_off_control
    owner.validate_state()
    state = owner.snapshot()
    assert state['completed'] and state['board_store_validated'] and state['global_store_observed']
    assert (state['representative'], state['known_mask'], state['unknown_mask']) == (0, 3, 0xFFFC)
    assert machine.board.sherif.counts['third_audio_ctrl2_clears'] == 1
    assert machine.board.sherif.counts['second_audio_ctrl2_clears'] == 1
    assert machine.board.sherif.word_known_mask(0x5800037E) == 3
    assert machine.virtual_third_wt_stop_service.snapshot()['issued_notifications'] == 7
    assert not machine.virtual_third_wt_stop_service.snapshot()['native_state2_observed']
    assert machine.keypad.pressed == {11} and machine.keypad.snapshot()['edge_count'] == 7


def test_completed_normal_archive_restores_full_graph_and_fresh_sources(completed):
    machine, path = completed
    restored = load_state(OT208Machine(machine.firmware.path, machine.profile), path)
    result = compare(machine, restored)
    assert result['equal'], result['differences']
    assert restored.opaque_third_audio_off_control._third.__self__ is restored.virtual_third_wt_stop_service
    assert restored.opaque_third_audio_off_control._record.__self__ is restored.board.sherif


@pytest.mark.parametrize('bad', ['parents-none', 'known-none', 'missing-field'])
def test_current_completed_archive_cannot_drop_owned_proof(completed, tmp_path, bad):
    def change(manifest):
        nodes = manifest['graph']['nodes']
        root = nodes[manifest['graph']['root']['ref']]['attrs']
        attrs = nodes[root['opaque_third_audio_off_control']['ref']]['attrs']
        if bad == 'missing-field':del attrs['_parents_hash']
        else:attrs['_parents_hash' if bad == 'parents-none' else '_known_hash'] = None
    path = tmp_path/(bad+'.ppst')
    rewrite(completed[1], path, change)
    machine = completed[0]
    with pytest.raises(ValueError):
        load_state(OT208Machine(machine.firmware.path, machine.profile), path)
