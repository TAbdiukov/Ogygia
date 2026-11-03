"""Normal full-Machine execution and archives for two exact CPU-only paths.

Both seeds are genuine external pre-read states. No fixture changes CPU, RAM,
clock, native request history or input budgets; only the original code executes.
"""
from copy import deepcopy
import json
import os
from pathlib import Path

import pytest
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_WRITE

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.opaque_dsp_bit0_clear import ADDRESS as DSP_ADDRESS, GATE_PC
from ot208.opaque_analog_audio_power_read import ADDRESS as ANALOG_ADDRESS, PATH
from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from tests.ot208_state_comparison import compare
from tests.test_ot208_audio_epoch_states import rewrite


@pytest.fixture(scope='module', params=['dsp', 'analog'])
def source(request):
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    key = 'OT208_DSP_BIT0_CLEAR_STATE' if request.param == 'dsp' else 'OT208_SHUTDOWN_ANALOG_STATE'
    archive = os.environ.get(key)
    if not firmware or not archive:
        pytest.skip('external image and genuine pre-read archive required: ' + key)
    path = Path(archive)
    diagnostic = path.with_name('diagnostic.json' if request.param == 'dsp' else 'pre-boundary-diagnostic.json')
    settings = json.loads(diagnostic.read_text())['settings']
    return dict(kind=request.param, firmware=firmware, path=path, profile=OT208Profile(**settings),
        owner='opaque_dsp_bit0_clear' if request.param == 'dsp' else 'opaque_shutdown_analog_power')


def phone(source):
    return load_state(OT208Machine(source['firmware'], source['profile']), source['path'])


def memory(machine):
    return tuple(machine.diagnostic_memory_read(address, size) for address, size in (
        (0, 0x100000), (0x40000000, 0xA000), (0x08000000, 0x400000)))


def retained(machine, kind):
    if kind == 'dsp':
        return deepcopy((machine.opaque_dsp_bit0_control.snapshot(), machine.board.sherif.known_words,
            machine.board.dsp_configuration.snapshot(), machine.virtual_sim_card.snapshot()))
    return deepcopy((machine.analog_audio_power_request.snapshot(), machine.afe_pending_audio_start.snapshot(),
        machine.virtual_shutdown_wt_stop.snapshot(), machine.opaque_shutdown_audio_off_cycle.snapshot(),
        machine.analog_shutdown_audio_ff.snapshot(), machine.shutdown_audio_histories()))


def test_exact_historical_archive_adds_only_pristine_confinement_roots(source):
    m = phone(source)
    clear = m.opaque_dsp_bit0_clear
    assert clear.enabled and not clear.snapshot()['issued']
    assert clear._record.__self__ is m.board.sherif and clear._mask.__self__ is m.board.sherif
    if source['kind'] == 'dsp':
        assert (m.instruction_clock(), m.cpu.reg(15)) == (92745838, 0x080ED036)
        assert m.opaque_shutdown_analog_power is None
        assert m.board.sherif.word_known_mask(DSP_ADDRESS) == 0
    else:
        assert (m.instruction_clock(), m.cpu.reg(15)) == (216868429, 0x080D8EE8)
        analog = m.opaque_shutdown_analog_power
        assert analog.enabled and not analog.snapshot()['issued']
        assert analog._wt.__self__ is m.virtual_shutdown_wt_stop
        assert analog._off.__self__ is m.opaque_shutdown_audio_off_cycle
        assert analog._power.__self__ is m.analog_shutdown_audio_ff
        assert analog._retirement.__self__ is m.virtual_shutdown_wt_stop


@pytest.fixture(scope='module')
def completed(source, tmp_path_factory):
    m = phone(source)
    before_memory, before_history = memory(m), retained(m, source['kind'])
    stores = []
    hook = m.uc.hook_add(UC_HOOK_MEM_WRITE,
        lambda cpu, access, a, n, v, user: stores.append((a, n, v, m.cpu.reg(15))))
    gate = GATE_PC if source['kind'] == 'dsp' else PATH[-1]
    def stop(cpu, pc, size, user):
        # The installed Machine observer runs first and validates the exact
        # final register/flag state. Stop before executing the caller branch.
        assert getattr(m, source['owner']).snapshot()['completed']
        if m.pending is None:
            m.pending = ('stop', 'test_cpu_clobber_gate')
            cpu.emu_stop()
    stop_hook = m.uc.hook_add(UC_HOOK_CODE, stop, begin=gate, end=gate)
    try:
        assert m.run(1, quantum=32) == 'test_cpu_clobber_gate'
    finally:
        m.uc.hook_del(hook)
        m.uc.hook_del(stop_hook)
    owner = getattr(m, source['owner'])
    assert owner.snapshot()['completed'] and not owner.sequence_pending
    assert m.cpu.reg(15) == gate
    assert memory(m) == before_memory
    assert retained(m, source['kind']) == before_history
    if source['kind'] == 'dsp':
        assert stores == [(DSP_ADDRESS, 2, 0, 0x080ED03C)]
    else:
        assert stores == []
    path = tmp_path_factory.mktemp(source['kind'] + '-cpu-confinement') / 'completed.ppst'
    save_state(m, path)
    return m, path


def test_installed_native_path_and_authority_preserve_unknown_lanes(source, completed):
    m, path = completed
    state = getattr(m, source['owner']).snapshot()
    if source['kind'] == 'dsp':
        assert state['board_store_validated'] and state['global_store_observed']
        assert (state['representative'], state['known_mask'], state['unknown_mask']) == (0, 1, 0xFFFE)
        assert m.board.sherif.word_known_mask(DSP_ADDRESS) == 1
        assert DSP_ADDRESS not in m.board.sherif.known_words
        assert m.board.sherif.snapshot()['partial_words'][DSP_ADDRESS] == dict(
            representative=0, known_mask=1, unknown_mask=0xFFFE)
        # Diagnostic read counters belong to complete saved state too. Exercise
        # the later strict read on its own normal clone, keeping the roundtrip
        # comparison's source object identical to the archived boundary.
        strict = load_state(OT208Machine(source['firmware'], source['profile']), path)
        with pytest.raises(Trap): strict.board.sherif.read_override(DSP_ADDRESS, 2)
    else:
        assert (state['representative'], state['known_mask'], state['unknown_mask']) == (31, 31, 0xFFE0)
        assert m.board.config[ANALOG_ADDRESS] == 255
        assert m.analog_audio_power_request.snapshot()['partial_control_word'] == dict(
            representative=31, known_mask=31, unknown_mask=0xFFE0)
        assert m.virtual_shutdown_wt_stop.snapshot()['issued_notifications'] == 7
        assert m.virtual_shutdown_audio_start.snapshot()['issued_test_inputs'] == 2
    # A completed confinement cannot become generic later read authority.
    assert getattr(m, source['owner']).read_override(
        DSP_ADDRESS if source['kind'] == 'dsp' else ANALOG_ADDRESS, 2, pc=0, sp=0) is None


def test_current_full_archive_roundtrips_all_state_and_rebuilds_owner_bindings(source, completed):
    m, path = completed
    restored = load_state(OT208Machine(source['firmware'], source['profile']), path)
    proof = compare(m, restored)
    assert proof['equal'], proof['differences']
    assert restored.opaque_dsp_bit0_clear._record.__self__ is restored.board.sherif
    assert restored.opaque_dsp_bit0_clear._mask.__self__ is restored.board.sherif
    if source['kind'] == 'analog':
        owner = restored.opaque_shutdown_analog_power
        assert owner._wt.__self__ is restored.virtual_shutdown_wt_stop
        assert owner._off.__self__ is restored.opaque_shutdown_audio_off_cycle
        assert owner._power.__self__ is restored.analog_shutdown_audio_ff
        assert owner._retirement.__self__ is restored.virtual_shutdown_wt_stop


@pytest.mark.parametrize('bad', ['missing-root', 'missing-history'])
def test_current_archive_cannot_discard_new_cpu_history(source, completed, tmp_path, bad):
    _, path = completed
    def change(manifest):
        nodes = manifest['graph']['nodes']
        root = nodes[manifest['graph']['root']['ref']]['attrs']
        if bad == 'missing-root': root.pop(source['owner'])
        else: nodes[root[source['owner']]['ref']]['attrs'].pop('_frame')
    target = tmp_path / (source['kind'] + '-' + bad + '.ppst')
    rewrite(path, target, change)
    with pytest.raises(ValueError):
        load_state(OT208Machine(source['firmware'], source['profile']), target)
