"""Original queued output and complete states; no final hardware reply."""
from copy import deepcopy
import json
import os
from pathlib import Path

import pytest
from unicorn import UC_HOOK_CODE

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from tests.ot208_state_comparison import compare
from tests.test_ot208_audio_epoch_states import rewrite


@pytest.fixture(scope='module')
def source():
    firmware, path = (os.environ.get(k) for k in ('OT208_UNLOCKED_FIRMWARE', 'OT208_FINAL_ZERO_PRE_STORE_STATE'))
    if not firmware or not path:
        pytest.skip('external firmware and actual resource99 final pre-store archive required')
    path = Path(path)
    profile = OT208Profile(**json.loads(path.with_name('diagnostic.json').read_text())['settings'])
    return firmware, path, profile


def phone(source):
    return load_state(OT208Machine(source[0], source[2]), source[1])


def retained(m):
    return deepcopy(dict(start=m.virtual_shutdown_audio_start.snapshot(), stop=m.virtual_shutdown_wt_stop.snapshot(),
        low2=m.opaque_shutdown_analog_low2.snapshot(), nonzero=m.opaque_shutdown_analog_power.snapshot(),
        ff=m.analog_shutdown_audio_ff.snapshot(), first_input=m.virtual_commanded_off.snapshot(),
        epochs=m.audio_runtime_epochs.snapshot(), programming=m.shutdown_audio_programming.snapshot(),
        irq=m.fm_irq_spill.snapshot()))


@pytest.fixture(scope='module')
def finished(source, tmp_path_factory):
    m = phone(source)
    before, analog = retained(m), deepcopy(m.analog_audio_power_request.snapshot())
    def stop(cpu, pc, size, user):
        if m.pending is None:
            m.pending = ('stop', 'native_final_zero_before_unknown_read')
            cpu.emu_stop()
    hook = m.uc.hook_add(UC_HOOK_CODE, stop, begin=0x080D8EE8, end=0x080D8EE8)
    try:
        assert m.run(10, quantum=100) == 'native_final_zero_before_unknown_read'
    finally:
        m.uc.hook_del(hook)
    assert (m.instruction_clock(), m.device_clock(), m.cpu.reg(15)) == (217028203, 541389035, 0x080D8EE8)
    target = tmp_path_factory.mktemp('native-final-zero') / 'before-read.ppst'
    save_state(m, target)
    return m, target, before, analog


def test_intrinsic_final_input_requires_an_explicit_qualified_profile():
    assert OT208Profile().shutdown_final_policy == 'strict'
    for value in (True, 'zero', 'virtual-resource99-final-off'):
        with pytest.raises(ValueError):
            OT208Profile(shutdown_final_policy=value)


def test_earlier_archive_adds_only_unissued_roots_and_no_input_credit(source):
    m = phone(source)
    assert m.analog_shutdown_final_zero._request is None
    assert m.virtual_shutdown_final_off._input is None and not m.virtual_shutdown_final_off.enabled
    assert not m.opaque_afe_final_shutdown_clear._issued
    assert m.analog_audio_power_request._shutdown_audio_final_zero is None
    assert m.board.config[0x80500208] == 28
    assert m.virtual_commanded_off.snapshot()['issued_test_inputs'] == 1
    assert m.fm_irq_spill._phase == 'unissued'


def test_original_cpu_store_preserves_every_previous_history_and_unknown_upper_lanes(finished):
    m, _, before, analog = finished
    assert retained(m) == before
    owner = m.analog_shutdown_final_zero
    request = owner.snapshot()['captured_request']
    assert {k: request[k] for k in ('address', 'width', 'value', 'pc')} == dict(
        address=0x80500208, width=2, value=0, pc=0x080D8EAA)
    assert request['proof']['native_queue_after'][:2] == [25, 25]
    expected = deepcopy(analog)
    expected.update(authored_configuration_word=0, mcu_shutdown_audio_final_zero_requests=1,
        captured_shutdown_audio_final_zero=request,
        partial_control_word=dict(representative=0, known_mask=31, unknown_mask=0xFFE0))
    assert m.analog_audio_power_request.snapshot() == expected
    assert m.board.config[0x80500208] == 0
    assert m.virtual_shutdown_final_off._input is None
    assert not m.opaque_afe_final_shutdown_clear._issued
    assert m.native_shutdown_lifecycle.snapshot()['calls'] == []


def test_normal_full_archive_preserves_qualified_historical_views_and_callbacks(source, finished):
    m, path, _, analog = finished
    clone = load_state(OT208Machine(source[0], m.profile), path)
    proof = compare(m, clone)
    assert proof['equal'], proof['differences']
    zero = clone.analog_shutdown_final_zero
    assert zero._record.__self__ is clone.analog_audio_power_request
    assert clone.opaque_shutdown_analog_low2._zero_successor.__self__ is zero
    assert clone.virtual_shutdown_final_off._zero.__self__ is zero
    past = zero.historical_low2_authority()
    assert past['source_analog'] == analog and past['source_analog']['authored_configuration_word'] == 28
    assert clone.board.config[0x80500208] == 0
    for earlier in (clone.opaque_shutdown_analog_low2, clone.opaque_shutdown_analog_power,
                    clone.analog_shutdown_audio_ff, clone.virtual_commanded_off):
        earlier.validate_state()


def test_cpu_authored_zero_does_not_supply_a_whole_physical_register_or_spend_input(source, finished):
    _, path, _, _ = finished
    m = load_state(OT208Machine(source[0], source[2]), path)
    with pytest.raises(Trap):
        m.board.read(0x80500208, 2)
    assert m.virtual_shutdown_final_off._input is None
    assert not m.opaque_afe_final_shutdown_clear._issued


@pytest.mark.parametrize('bad', ['root', 'input-root', 'clear-root', 'frame', 'sources', 'authority'])
def test_current_archive_cannot_drop_any_final_output_history(source, finished, tmp_path, bad):
    m, path, _, _ = finished
    def change(manifest):
        nodes = manifest['graph']['nodes']
        root = nodes[manifest['graph']['root']['ref']]['attrs']
        if bad.endswith('root'):
            field = {'root': 'analog_shutdown_final_zero', 'input-root': 'virtual_shutdown_final_off',
                     'clear-root': 'opaque_afe_final_shutdown_clear'}[bad]
            del root[field]
        elif bad == 'authority':
            del nodes[root['analog_audio_power_request']['ref']]['attrs']['_shutdown_audio_final_zero']
        else:
            del nodes[root['analog_shutdown_final_zero']['ref']]['attrs']['_'+bad]
    target = tmp_path / (bad+'.ppst')
    rewrite(path, target, change)
    with pytest.raises(ValueError):
        load_state(OT208Machine(source[0], m.profile), target)
