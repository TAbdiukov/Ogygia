"""Real, continuously observed stop-token eligibility in isolated fixtures.

These tests restore captured host observation metadata. They do not reconstruct
a missing request, activate a live policy or mutate guest state to create one.
"""
import copy
from hashlib import sha256
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from ot208.variant import load_unlocked
from ot208.virtual_wt_stop_service import VirtualWTStopService, CONTROL
from phoneemu.errors import Trap


def captured_owner(variable, digest):
    firmware, capture = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get(variable)
    if not firmware or not capture:
        pytest.skip('external unlocked firmware and complete observed-stop capture are required')
    root = Path(capture)
    encoded = (root / 'diagnostic.json').read_bytes()
    assert sha256(encoded).hexdigest() == digest
    d = json.loads(encoded)
    image = load_unlocked(firmware)[0].data
    low, sram = (root / 'low-ram.bin').read_bytes(), (root / 'sram.bin').read_bytes()
    assert low[0x12748:0x1274A] == b'\x03\1'
    assert d['registers']['registers'][15] == 0x080E90D0
    words = {int(k, 16): v for k, v in
        json.loads((root / 'sherif-authored-words.json').read_text()).items()}
    assert words[CONTROL] == 1
    def read(address, size):
        for base, data in ((0, low), (0x08000000, image), (0x40000000, sram)):
            if base <= address < address + size <= base + len(data):
                return data[address - base:address - base + size]
        raise AssertionError('guard attempted a device or unbounded read')
    regs = d['registers']['registers']
    clock, pulses = {'now': d['device_clock_ticks']}, []
    owner = VirtualWTStopService(image, memory_read=read, registers=regs.__getitem__,
        initial_ack_snapshot=lambda: copy.deepcopy(d['virtual_initial_playback_ack']),
        afe_start_snapshot=lambda: copy.deepcopy(d['afe_pending_audio_start']),
        vbi_snapshot=lambda: copy.deepcopy(d['vbi_pending_audio_notification']),
        analog_power_snapshot=lambda: copy.deepcopy(d['analog_audio_power_request']),
        sherif_snapshot=lambda: copy.deepcopy(d['known_mcu_sherif']),
        authored_word=lambda address: (words[address], 0xFFFF),
        device_clock=lambda: clock['now'], on_irq=lambda: pulses.append(clock['now']))
    state = json.loads((root / 'wt-observer-state.json').read_text())
    assert state['enabled'] is False and state['_event'] == state['_completed'] == 0
    assert state['_request']['source'] == 'continuously-observed-native-store'
    # Only actual exported host fields are restored. No guest flag, request
    # timestamp or inferred age is manufactured from current memory.
    for key in ('_pre', '_request', '_invalid', '_saw_store', '_deadline', '_last_tick'):
        setattr(owner, key, copy.deepcopy(state[key]))
    return SimpleNamespace(owner=owner, clock=clock, pulses=pulses, low=low, sram=sram,
                           words=words, root=root)


@pytest.fixture
def observed():
    return captured_owner('OT208_WT_STOP_OBSERVED_CHECKPOINT',
        '8420c8935709990cd0094c43138f31379d219f059bb2121a830b23750d479999')


def test_actual_disabled_observer_preserves_real_token_without_supplying_input(observed):
    f = observed
    expected = json.loads((f.root / 'wt-observer-snapshot.json').read_text())
    assert f.owner.snapshot() == expected
    assert expected['request']['store_device_tick'] == 221858119
    assert expected['request']['commit_device_tick'] == 221858120
    assert expected['invalidating_stop_write'] is None
    before = f.owner.snapshot()
    f.clock['now'] += 100000
    assert not f.owner.advance() and not f.pulses
    assert f.owner.snapshot() == before


def test_actual_host_token_qualifies_only_after_explicit_isolated_selection_and_deadline(observed):
    f = observed
    before = f.low, f.sram, copy.deepcopy(f.words)
    f.owner.enabled = True  # Isolated eligibility check, never a live selection.
    assert not f.owner.advance() and not f.pulses
    assert f.owner.next_deadline() == 221858121
    f.clock['now'] += 1
    assert f.owner.advance() and f.pulses == [221858121]
    assert f.owner.snapshot()['issued_notifications'] == 1
    assert f.owner.snapshot()['virtual_inputs'][0]['control'] == 2
    assert (f.low, f.sram, f.words) == before
    assert not f.owner.advance() and f.pulses == [221858121]


def test_earlier_false_invalidated_capture_remains_rejected_without_repair():
    f = captured_owner('OT208_WT_STOP_INVALIDATED_CHECKPOINT',
        '0d343cee8331f6b17e4147b18a2050fdae99882912312b406bcb150706e72bce')
    assert f.owner.snapshot()['invalidating_stop_write'] == dict(
        pc=0x080E90CE, reason='repeated playing stop')
    f.owner.enabled = True
    f.clock['now'] += 1
    before = f.owner.snapshot()
    with pytest.raises(Trap, match='absent or invalidated'):
        f.owner.advance()
    assert f.owner.snapshot() == before and not f.pulses
