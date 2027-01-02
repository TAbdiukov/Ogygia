"""The real timer, SIM task and FM extractor run without guard detachment."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest
from unicorn import UC_HOOK_CODE

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.fm_irq_spill import IRQ_WORD, TASK_WORD
from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from tests.ot208_state_comparison import compare
from tests.test_ot208_audio_epoch_states import rewrite


@pytest.fixture(scope='module')
def source():
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    state = os.environ.get('OT208_FM_IRQ_PRE_READ_STATE')
    if not firmware or not state:
        pytest.skip('external firmware and genuine pre770 archive required')
    state = Path(state)
    assert sha256(state.read_bytes()).hexdigest() == '2b9bda454722d61ec22416a1106a9d05615639fb0eec3ff6c357d90f29545e9a'
    settings = json.loads(state.with_name('diagnostic.json').read_text())['settings']
    return firmware, state, OT208Profile(**settings)


def phone(source):
    return load_state(OT208Machine(source[0], source[2]), source[1])


def run_to(machine, pc, reason, ready=lambda: True):
    def stop(cpu, address, size, user):
        if machine.pending is None and ready():
            machine.pending = ('stop', reason)
            cpu.emu_stop()
    hook = machine.uc.hook_add(UC_HOOK_CODE, stop, begin=pc, end=pc)
    start = machine.instruction_clock()
    try:
        while machine.instruction_clock() < start + 50000:
            result = machine.run(1, quantum=10000)
            if result != 'budget_exhausted':
                assert result == reason
                return
    finally:
        machine.uc.hook_del(hook)
    pytest.fail('native bounded IRQ path did not reach its observed boundary')


@pytest.fixture(scope='module')
def finished(source, tmp_path_factory):
    m = phone(source)
    before = deepcopy(m.virtual_fm_no_ack.snapshot()), m.gpio.snapshot(), m.firmware.data
    run_to(m, 0x080E3610, 'native_irq_fm770_complete', lambda: m.virtual_fm_no_ack._completed == 770)
    assert (m.instruction_clock(), m.device_clock()) == (100336454, 111861536)
    path = tmp_path_factory.mktemp('native-fm-irq') / 'complete.ppst'
    save_state(m, path)
    return m, path, before


def test_old_archive_adds_only_unissued_observer_with_fresh_runtime_bindings(source):
    m = phone(source)
    assert (m.instruction_clock(), m.cpu.reg(15)) == (100327182, 0x080E35FC)
    assert m.fm_irq_spill.snapshot()['phase'] == 'unissued'
    assert m.fm_irq_spill._fm() is m.virtual_fm_no_ack
    assert m.fm_irq_spill._sim() is m.opaque_sim_t0_diagnostics
    assert m.fm_irq_spill._read.__self__ is m
    assert m.virtual_fm_no_ack._reads == m.virtual_fm_no_ack._completed == 769


def test_actual_timer_and_nested_sim_run_before_unchanged_foreground_extraction(finished):
    m, path, before = finished
    state = m.fm_irq_spill.snapshot()
    assert state['completed'] and not state['sequence_pending']
    assert m.virtual_fm_no_ack._records[:769] == before[0]['records']
    assert (m.virtual_fm_no_ack._reads, m.virtual_fm_no_ack._completed) == (770, 770)
    assert m.gpio.snapshot() == before[1] and m.firmware.data == before[2]
    assert m.fm_irq_spill._nested_history[0]['source']['command_serial'] == 61
    assert m.fm_irq_spill._nested_history[0]['stores'] == 26
    assert m.opaque_sim_t0_diagnostics._epoch_id == 60
    assert m._active_opaque_control is None and not m.opaque_debug_gate.active
    assert not m.fm_irq_spill._overwrites
    assert m.fm_irq_spill._unknown == {IRQ_WORD: 255, IRQ_WORD+1: 191, TASK_WORD: 255, TASK_WORD+1: 191}


def test_spilled_words_remain_diagnostic_to_functional_dma_and_fetch_consumers(finished):
    m, _, _ = finished
    for address in (IRQ_WORD, TASK_WORD):
        assert m.diagnostic_memory_read(address, 4) == b'\0\x40\0\0'
        for size in (1, 2, 4):
            with pytest.raises(Trap, match='functional/DMA'):
                m.read(address, size)
        with pytest.raises(Trap, match='instruction fetch'):
            m.fm_irq_spill.check_code_fetch(address, 2)
        assert m.read(address+2, 2) == b'\0\0'


def test_complete_archive_preserves_cpu_memory_both_taint_owners_and_callbacks(source, finished):
    m, path, _ = finished
    clone = load_state(OT208Machine(source[0], source[2]), path)
    proof = compare(m, clone)
    assert proof['equal'], proof['differences']
    assert clone.fm_irq_spill._fm() is clone.virtual_fm_no_ack
    assert clone.fm_irq_spill._sim() is clone.opaque_sim_t0_diagnostics
    assert clone.fm_irq_spill.snapshot() == m.fm_irq_spill.snapshot()


def test_persisted_sim_irq_preserves_partly_extracted_gpio_and_carry(tmp_path):
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    checkpoint = os.environ.get('OT208_FM_IRQ_LATE_PRE_READ_STATE')
    if not firmware or not checkpoint:
        pytest.skip('external firmware and persisted SIM pre-sample-2233 checkpoint required')
    path = Path(checkpoint)
    diagnostic = json.loads((path.parent/'cold-verified'/'diagnostic.json').read_bytes())
    profile = OT208Profile(**diagnostic['settings'])
    machine = load_state(OT208Machine(firmware, profile), path)
    assert (machine.cpu.reg(15), machine.virtual_fm_no_ack._completed) == (0x080E35FC, 2232)
    run_to(machine, 0x080E3610, 'native_irq_fm2233_complete', lambda: machine.virtual_fm_no_ack._completed == 2233)

    spill = machine.fm_irq_spill.snapshot()
    assert spill['completed'] and spill['captured_source']['extraction_step'] == 3
    assert spill['nested_diagnostics'][0]['source']['command_serial'] == 85
    assert machine.cpu.reg(0) == 1 and machine.cpu.cpsr == 0x33
    assert machine.fm_irq_spill._unknown == {IRQ_WORD: 2, 0x29324: 2, 0x29323: 0x20, 0x40005C9F: 0x20}
    for address in machine.fm_irq_spill._unknown:
        with pytest.raises(Trap, match='functional/DMA'):
            machine.read(address, 1)
    assert any(event.get('saved_cpsr_known_mask') == 0xDFFFFFFF and event.get('saved_cpsr') == 0x33
        for event in machine.task_evidence.recent)
    saved = tmp_path/'native-sim-fm-2233-complete.ppst'
    save_state(machine, saved)
    clone = load_state(OT208Machine(firmware, profile), saved)
    assert compare(machine, clone)['equal']


def test_irq_active_state_is_rejected_without_an_archive(source, tmp_path):
    m = phone(source)
    run_to(m, 0x40000D98, 'native_irq_spill_only')
    assert m.fm_irq_spill.irq_active and m.fm_irq_spill._spill_written
    target = tmp_path / 'unsupported-partial.ppst'
    with pytest.raises(ValueError, match='exclusive opaque sequence'):
        save_state(m, target)
    assert not target.exists()


@pytest.mark.parametrize('bad', ['root', 'source-field', 'completion', 'unknown-map', 'nested-record'])
def test_current_archive_cannot_drop_irq_or_nested_provenance(source, finished, tmp_path, bad):
    _, path, _ = finished
    def change(manifest):
        nodes = manifest['graph']['nodes']
        root = nodes[manifest['graph']['root']['ref']]['attrs']
        attrs = nodes[root['fm_irq_spill']['ref']]['attrs']
        if bad == 'root':
            del root['fm_irq_spill']
        elif bad == 'source-field':
            del attrs['_source']
        elif bad == 'completion':
            attrs['_completed'] = False
        elif bad == 'unknown-map':
            nodes[attrs['_unknown']['ref']]['items'] = []
        else:
            nodes[attrs['_nested_history']['ref']]['items'] = []
    target = tmp_path / (bad+'.ppst')
    rewrite(path, target, change)
    with pytest.raises(ValueError):
        load_state(OT208Machine(source[0], source[2]), target)


@pytest.fixture(scope='module')
def v39_source():
    firmware, path = (os.environ.get(k) for k in ('OT208_UNLOCKED_FIRMWARE', 'OT208_V39_SHUTDOWN_STATE'))
    if not firmware or not path:
        pytest.skip('external image and genuine V39 completed low2 archive required')
    path = Path(path)
    profile = OT208Profile(**json.loads(path.with_name('diagnostic.json').read_text())['settings'])
    return firmware, path, profile


def test_exact_v39_migration_preserves_completed_low2_authority(v39_source):
    m = phone(v39_source)
    assert m.opaque_shutdown_analog_low2._completed
    assert m.analog_audio_power_request._shutdown_audio_low2 is not None
    assert m.board.config[0x80500208] == 28
    assert m.fm_irq_spill._phase == 'unissued'


@pytest.mark.parametrize('bad', ['authority', 'owner'])
def test_exact_v39_migration_cannot_reconstruct_missing_low2_history(v39_source, tmp_path, bad):
    def change(manifest):
        nodes = manifest['graph']['nodes']
        root = nodes[manifest['graph']['root']['ref']]['attrs']
        if bad == 'owner':
            del root['opaque_shutdown_analog_low2']
        else:
            del nodes[root['analog_audio_power_request']['ref']]['attrs']['_shutdown_audio_low2']
    target = tmp_path / ('v39-'+bad+'.ppst')
    rewrite(v39_source[1], target, change)
    with pytest.raises(ValueError):
        load_state(OT208Machine(v39_source[0], v39_source[2]), target)
