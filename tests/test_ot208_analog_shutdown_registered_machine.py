"""Normal native fourth analog phases and complete state preservation."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest
from unicorn import UC_HOOK_CODE

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.savestates import load_state, save_state
from phoneemu.errors import Trap
from tests.ot208_state_comparison import compare


@pytest.fixture(scope='module')
def evidence():
    fw, value = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_ANALOG_SHUTDOWN_REGISTERED_RUN')
    if not fw or not value:
        pytest.skip('external image and actual registered fourth analog capture required')
    root = Path(value)
    profile = OT208Profile(**json.loads((root / 'diagnostic.json').read_text())['settings'])
    return fw, profile, root


def until(m, pc):
    def stop(cpu, where, width, user):
        if m.pending is None:
            m.pending = ('stop', 'actual_registered_analog_clobber')
            cpu.emu_stop()
    hook = m.uc.hook_add(UC_HOOK_CODE, stop, begin=pc, end=pc)
    try:
        assert m.run(1, quantum=32) == 'actual_registered_analog_clobber'
    finally:
        m.uc.hook_del(hook)


def test_actual_eight_native_instructions_are_readonly_and_full_graph_roundtrips(evidence, tmp_path):
    path = Path(os.environ['OT208_ANALOG_SHUTDOWN_REGISTERED_STATE'])
    m = load_state(OT208Machine(evidence[0], evidence[1]), path)
    before = deepcopy((m.analog_audio_power_request.snapshot(), m.virtual_wt_stop_cycle.snapshot(),
        m.opaque_audio_off_cycle.snapshot(), m.keypad.snapshot(), m.sim_dma.snapshot(), m.virtual_sim_card.snapshot()))
    low, sram = m.diagnostic_memory_read(0, 0x100000), m.diagnostic_memory_read(0x40000000, 0xA000)
    until(m, 0x080D978A)
    owner = m.analog_shutdown_epoch
    assert owner._nonzero_done and not owner._low2_issued and not owner.sequence_pending
    assert m.diagnostic_memory_read(0, len(low)) == low and m.diagnostic_memory_read(0x40000000, len(sram)) == sram
    assert (m.analog_audio_power_request.snapshot(), m.virtual_wt_stop_cycle.snapshot(),
        m.opaque_audio_off_cycle.snapshot(), m.keypad.snapshot(), m.sim_dma.snapshot(), m.virtual_sim_card.snapshot()) == before
    p = tmp_path / 'native-nonzero.ppst'
    save_state(m, p)
    restored = load_state(OT208Machine(evidence[0], evidence[1]), p)
    result = compare(m, restored)
    assert result['equal'], result['differences']


@pytest.fixture(scope='module')
def low2(evidence, tmp_path_factory):
    p = evidence[2] / 'before-low2.ppst'
    assert sha256(p.read_bytes()).hexdigest() == 'b46a543a312bdebd7ba09fcfec3b9e8afb49e7c1bd422cde4e3a02435903af68'
    m = load_state(OT208Machine(evidence[0], evidence[1]), p)
    before = deepcopy(m.analog_audio_power_request.snapshot())
    low, sram = m.diagnostic_memory_read(0, 0x100000), m.diagnostic_memory_read(0x40000000, 0xA000)
    until(m, 0x081842C4)
    owner = m.analog_shutdown_epoch
    assert owner._low2_done and owner._board_store and owner._global_store
    assert m.diagnostic_memory_read(0, len(low)) == low and m.diagnostic_memory_read(0x40000000, len(sram)) == sram
    expected = deepcopy(before)
    expected.update(authored_configuration_word=0x1C, mcu_shutdown_cycle_low2_clears=2,
        captured_shutdown_cycle_low2=[*before['captured_shutdown_cycle_low2'], owner._publication()],
        partial_control_word=dict(representative=0x1C, known_mask=0x1F, unknown_mask=0xFFE0))
    assert m.analog_audio_power_request.snapshot() == expected
    target = tmp_path_factory.mktemp('registered-fourth-low2') / 'native-low2.ppst'
    save_state(m, target)
    return m, target


def test_actual_low2_only_appends_its_cpu_store_and_restores_complete_state(evidence, low2):
    m, p = low2
    assert m.analog_shutdown_epoch.snapshot()['unknown_mask'] == 0xFFE0
    assert m.analog_audio_power_request.snapshot()['mcu_keytone_cycle_outputs'] == 2
    assert m.keypad.snapshot()['edge_count'] == 10 and not m.keypad.pressed
    assert m.diagnostic_memory_read(0x42E38, 2) == b'\x07\x08'
    assert m.sim_dma.snapshot()['accepted_starts'] == m.virtual_sim_card.snapshot()['t0_commands'] == 139
    restored = load_state(OT208Machine(evidence[0], evidence[1]), p)
    result = compare(m, restored)
    assert result['equal'], result['differences']
    assert restored.analog_shutdown_epoch._wt.__self__ is restored.virtual_wt_stop_cycle
    assert restored.analog_shutdown_epoch._off.__self__ is restored.opaque_audio_off_cycle


@pytest.mark.parametrize('bad', ['nonzero-history', 'published-ledger', 'stop-hash', 'queue-hash'])
def test_current_archive_cannot_drop_prior_proof_or_its_own_published_store(evidence, low2, tmp_path, bad):
    m = load_state(OT208Machine(evidence[0], evidence[1]), low2[1])
    if bad == 'nonzero-history':
        m.analog_shutdown_epoch._nonzero_history = None
    elif bad == 'published-ledger':
        m.analog_audio_power_request._shutdown_cycle_low2 = m.analog_audio_power_request._shutdown_cycle_low2[:-1]
    elif bad == 'stop-hash':
        m.analog_shutdown_epoch._stop_request_hash = None
    else:
        m.analog_shutdown_epoch._source_queue_hash = None
    p = tmp_path / (bad + '.ppst')
    try:
        save_state(m, p)
    except (ValueError, Trap):
        return
    with pytest.raises(ValueError):
        load_state(OT208Machine(evidence[0], evidence[1]), p)
