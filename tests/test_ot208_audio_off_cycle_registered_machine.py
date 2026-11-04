"""Installed registered-player clear, normal graph restore and corruption."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest
from unicorn import UC_HOOK_CODE

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.opaque_audio_off_control import ADDRESS, PATH
from phoneemu.savestates import load_state, save_state
from phoneemu.errors import Trap
from tests.ot208_state_comparison import compare


@pytest.fixture(scope='module')
def source():
    fw, value = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_AUDIO_OFF_REGISTERED_STATE')
    if not fw or not value:
        pytest.skip('external image and genuine registered fourth-stop pre-clear required')
    path = Path(value)
    assert sha256(path.read_bytes()).hexdigest() == 'ab03d70c48251264a3191813b72400deb8212b36503d60e6995701f12b630ae7'
    profile = OT208Profile(**json.loads((path.parent / 'diagnostic.json').read_text())['settings'])
    return fw, profile, path


@pytest.fixture(scope='module')
def completed(source, tmp_path_factory):
    m = load_state(OT208Machine(source[0], source[1]), source[2])
    before = deepcopy((m.virtual_wt_stop_cycle.snapshot(), m.sim_dma.snapshot(),
        m.virtual_sim_card.snapshot(), m.keypad.snapshot()))
    low = m.diagnostic_memory_read(0, 0x100000)
    sram = m.diagnostic_memory_read(0x40000000, 0xA000)
    def stop(cpu, pc, size, user):
        if m.pending is None:
            m.pending = ('stop', 'actual_registered_clear_clobber')
            cpu.emu_stop()
    hook = m.uc.hook_add(UC_HOOK_CODE, stop, begin=PATH[-1], end=PATH[-1])
    try:
        assert m.run(1, quantum=32) == 'actual_registered_clear_clobber'
    finally:
        m.uc.hook_del(hook)
    assert m.diagnostic_memory_read(0, len(low)) == low
    assert m.diagnostic_memory_read(0x40000000, len(sram)) == sram
    assert (m.virtual_wt_stop_cycle.snapshot(), m.sim_dma.snapshot(),
        m.virtual_sim_card.snapshot(), m.keypad.snapshot()) == before
    p = tmp_path_factory.mktemp('actual-registered-clear') / 'clobbered.ppst'
    save_state(m, p)
    return m, p


def test_native_clear_keeps_only_two_known_bits_and_held_second1(completed):
    m, _ = completed
    o = m.opaque_audio_off_cycle
    assert o._issued and o._completed and o._board_store and o._global_store
    assert m.cpu.reg(15) == PATH[-1] and not o.sequence_pending
    assert m.board.sherif.word_known_mask(ADDRESS) == 3
    assert m.board.sherif._words[ADDRESS] == 0
    assert m.board.sherif.counts['audio_ctrl2_cycle_clears'] == 1
    assert m.keypad.pressed == {11} and m.keypad.snapshot()['edge_count'] == 9
    assert not m.virtual_wt_stop_cycle._native_state2


def test_complete_normal_archive_retains_all_aliases_and_publisher_binding(source, completed):
    m, p = completed
    restored = load_state(OT208Machine(source[0], source[1]), p)
    result = compare(m, restored)
    assert result['equal'], result['differences']
    assert restored.opaque_audio_off_cycle._stop.__self__ is restored.virtual_wt_stop_cycle
    assert restored.opaque_audio_off_cycle is restored.audio_runtime_epochs.active.off
    assert restored.virtual_wt_stop_cycle._request['address'] == 0x127D9
    assert restored._wt_stop_cycle_stop_hook[0] == 0x127D9
    # A rejected functional probe records its real diagnostic read. Keep it
    # after graph equality and on this private restored clone, not the saved
    # shared fixture used by the other tests.
    with pytest.raises(Trap, match='unknown bits'):
        restored.board.sherif.read_override(ADDRESS, 2)


@pytest.mark.parametrize('bad', ['request-hash', 'global-publication'])
def test_complete_state_cannot_lose_actual_request_or_dual_publication(source, completed, tmp_path, bad):
    m = load_state(OT208Machine(source[0], source[1]), completed[1])
    if bad == 'request-hash':
        m.opaque_audio_off_cycle._request_hash = '0' * 64
    else:
        m.opaque_audio_off_cycle._global_store = False
    p = tmp_path / (bad + '.ppst')
    try:
        save_state(m, p)
    except ValueError:
        return
    with pytest.raises(ValueError):
        load_state(OT208Machine(source[0], source[1]), p)
