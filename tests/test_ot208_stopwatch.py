"""OT-208 Stopwatch playback interleaves native SIM, receive and audio work."""

from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest

from ot208.keytone_power_output_epoch import FRAME_ISR_STORES, KeytonePowerOutputEpoch
from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.programming_epoch_request import EXPECTED, _words
from ot208.retired_sim_dma_quiescence import STATUS_TAG, retired_engine_source, valid_source
from ot208.shared_window import UNLOCKED_CONTACTS
from ot208.sherif import audio_map_digest
from ot208.virtual_keytone_start import ADDRESS, REQUEST_PC
from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state


def test_current_audio_map_excludes_only_the_native_frame_tables():
    words = {0x50000210: 12, 0x580000B2: 12, 0x5800041C: 3}
    before = audio_map_digest(words)
    words.update({0x50000210: 16, 0x580000B2: 16})
    assert audio_map_digest(words) == before
    words[0x5800041C] = 1
    assert audio_map_digest(words) != before


def test_split_timing_wood_packet_preserves_the_observed_nonzero_flag():
    words = list(EXPECTED)
    assert _words(words)
    words[8] = 0xFFC40401
    assert _words(words)
    words[8] ^= 1
    assert not _words(words)
    words[8] = 0xFF000401
    assert not _words(words)


def test_power_zero_allows_only_the_actual_frame_isr_store_suffix():
    power = object.__new__(KeytonePowerOutputEpoch)
    state = dict(counts=dict(writes=104), recent=[
        dict(operation='write', address=ADDRESS, width=2, pc=REQUEST_PC),
        dict(operation='read', address=0x58000040, width=2),
        *(dict(operation='write', address=a, width=2, pc=pc) for a, pc in FRAME_ISR_STORES),
    ])
    power._native_sherif = lambda: state
    assert power._frame_isr_during_wait(100, 100)
    assert power._frame_isr_during_wait(100, 104)
    assert not power._frame_isr_during_wait(99, 104)
    state['recent'][-1]['width'] = 4
    assert not power._frame_isr_during_wait(100, 104)


@pytest.fixture
def run_directory():
    root = os.environ.get('OT208_STOPWATCH_RUN')
    if not root:
        pytest.skip('external OT208 Stopwatch firmware captures required')
    return Path(root)


def test_reported_status_141_requires_native_command_payload_and_cleanup(run_directory):
    state = json.loads((run_directory/'reported-dma'/'diagnostic.json').read_bytes())
    sim, card = state['sim_dma'], state['virtual_sim_card']

    def source():
        return retired_engine_source(dma=state['dma_idle'], sim_dma=sim, card=card,
                                     device_tick=state['device_clock_ticks'])

    row = source()
    assert valid_source(row)
    assert row['tag'] == STATUS_TAG
    assert row['completed_payload_transfers'] == row['native_cleaned_transfers'] == 141
    assert state['dma_idle']['global_status'] is None
    descriptor = sim['completed_transfers'][-1]
    stop = descriptor.pop('stop_pc')
    with pytest.raises(Trap, match='real START/completion/STOP/ACK'):
        source()
    descriptor['stop_pc'] = stop
    token = card['dma_request']['later_requests'][-1]
    token['transferred_payload'] = '00' * 22
    with pytest.raises(Trap, match='lost their actual native token'):
        source()


def load_checkpoint(path):
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not firmware:
        pytest.skip('external OT208 ALNL1 firmware required')
    profile = OT208Profile(**json.loads(path.with_suffix('.json').read_bytes()))
    return load_state(OT208Machine(firmware, profile), path)


def run_for(machine, ticks, quantum=8192):
    deadline = machine.device_clock() + ticks
    while machine.device_clock() < deadline:
        assert machine.run(1, quantum=quantum) == 'budget_exhausted'


def press_select(machine):
    contact = UNLOCKED_CONTACTS['select']
    machine.set_contact(contact, True)
    run_for(machine, 500000)
    machine.set_contact(contact, False)
    run_for(machine, 6000000)
    producer, consumer = machine.read(0x42E38, 2)
    assert producer == consumer


def frame_hash(machine):
    assert machine.read(0x712C6, 2) == bytes.fromhex('eac3')
    return sha256(machine.display.last_frame.raw).hexdigest()


def test_stopwatch_starts_on_test_sim_after_periodic_receive(run_directory):
    machine = load_checkpoint(run_directory/'matched'/'pre-02-select.ppst')
    assert machine.profile.sim_policy == 'virtual-card'
    assert machine.audio_runtime_epochs.active.serial == 18
    idle = frame_hash(machine)
    press_select(machine)
    assert frame_hash(machine) != idle
    assert machine.audio_runtime_epochs.active.serial == 19
    run_for(machine, 12000000)
    assert frame_hash(machine) != idle


def test_stopwatch_stops_and_roundtrips_native_frame(run_directory, tmp_path):
    machine = load_checkpoint(run_directory/'start'/'pre-04-select.ppst')
    running = frame_hash(machine)
    press_select(machine)
    stopped = frame_hash(machine)
    assert stopped != running
    run_for(machine, 12000000)
    assert frame_hash(machine) == stopped
    archive = tmp_path/'stopped.ppst'
    save_state(machine, archive)
    clone = load_state(OT208Machine(os.environ['OT208_UNLOCKED_FIRMWARE'], machine.profile), archive)
    assert frame_hash(clone) == stopped


def test_original_pending_menu_stop_matches_native_queue(run_directory):
    # The retained owner from the headless replay supplies its real pre-stop
    # queue. The user capture supplies the independently observed pending stop.
    from ot208 import receive_menu_audio

    machine = load_checkpoint(run_directory/'final-match'/'pre-03-select.ppst')
    directory = run_directory/'reported-audio'
    capture = json.loads((directory/'diagnostic.json').read_bytes())
    source = receive_menu_audio.sources(machine)
    source['stop'] = capture['virtual_wt_stop_cycle']
    source['authored'], source['control'] = 3, 0xFFFF
    low_ram = (directory/'low-ram.bin').read_bytes()

    class CapturedReceive:
        def _clock(self):
            return capture['device_clock_ticks']

        def _ordinary(self, address, size):
            return low_ram[address:address + size]

        def _code(self, address, size):
            assert machine.read(address, size) == machine.firmware.data[
                address - 0x08000000:address - 0x08000000 + size]

    owner = CapturedReceive()
    proof = receive_menu_audio.stop(owner, source)
    assert len(proof) == 64
    assert source['stop']['am_cursor_before'] == 37
    corrupt = deepcopy(source)
    corrupt['stop']['native_shutdown_enqueue']['stores'][1]['width'] = 2
    with pytest.raises(Trap, match='three ordered stores'):
        receive_menu_audio.stop(owner, corrupt)
