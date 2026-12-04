"""Native MED Sleep2 app-timer insertion during an owned keytone wait."""
from hashlib import sha256
import json
import os
from pathlib import Path
import struct

import pytest
from unicorn import UC_HOOK_CODE

from ot208.analog_audio_power_request import (
    KERNEL_CLOCK,
    MED_TCB,
    MMI_BASE_TIMER,
    keytone_wait_timer_pair_matches,
    med_sleep_successor_inserted,
)
from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.shared_window import UNLOCKED_CONTACTS
from phoneemu.savestates import load_state, save_state


MED_TIMER = MED_TCB + 0x78
INSERTED_TIMER = 0x2F8A4
LAST_TIMER = 0x2E2E4


@pytest.fixture
def timer_list():
    words = {}
    for node, fields in (
        (MED_TIMER, (0, 1, MED_TCB, INSERTED_TIMER, LAST_TIMER)),
        (INSERTED_TIMER, (1, 0, INSERTED_TIMER - 0x30, MMI_BASE_TIMER, MED_TIMER)),
        (MMI_BASE_TIMER, (1, 0x30, MMI_BASE_TIMER - 0x30, 0x2F5DC, INSERTED_TIMER)),
    ):
        words.update({node + 4 * i: value for i, value in enumerate(fields)})
    words.update({
        0x40005EC8: MED_TIMER,
        KERNEL_CLOCK + 4: 1,
        LAST_TIMER + 0x0C: MED_TIMER,
        0x2F5DC + 0x10: MMI_BASE_TIMER,
        INSERTED_TIMER - 0x24: int.from_bytes(b'EMIT', 'little'),
        INSERTED_TIMER - 0x10: 1,
        MMI_BASE_TIMER - 0x24: int.from_bytes(b'EMIT', 'little'),
        MMI_BASE_TIMER - 0x10: 1,
    })
    return words


def native_insertion_matches(words):
    return med_sleep_successor_inserted(
        lambda address, size: struct.pack('<I', words.get(address, 0))[:size],
        lambda address: words.get(address, 0),
        INSERTED_TIMER,
        MMI_BASE_TIMER,
    )


def test_first_wait_retains_mmi_base_behind_the_inserted_timer(timer_list):
    assert native_insertion_matches(timer_list)


@pytest.mark.parametrize(('address', 'value'), [
    (0x40005EC8, INSERTED_TIMER),
    (KERNEL_CLOCK + 4, 2),
    (MED_TIMER + 4, 2),
    (MED_TIMER + 0x0C, MMI_BASE_TIMER),
    (LAST_TIMER + 0x0C, INSERTED_TIMER),
    (INSERTED_TIMER + 4, 1),
    (INSERTED_TIMER + 0x0C, 0x2F5DC),
    (INSERTED_TIMER + 0x10, LAST_TIMER),
    (INSERTED_TIMER - 0x24, 0),
    (MMI_BASE_TIMER + 8, MED_TCB),
    (MMI_BASE_TIMER + 0x0C, 0),
    (MMI_BASE_TIMER + 0x10, MED_TIMER),
    (0x2F5DC + 0x10, INSERTED_TIMER),
    (MMI_BASE_TIMER - 0x10, 0),
])
def test_changed_head_wait_links_or_timer_owner_reject(timer_list, address, value):
    timer_list[address] = value
    assert not native_insertion_matches(timer_list)


def test_unchanged_timer_pair_keeps_legacy_receipt():
    proof = dict(native_timer_entry=MMI_BASE_TIMER, kernel_clock=2482)
    assert keytone_wait_timer_pair_matches(proof, dict(proof, kernel_clock=2483))
    assert not keytone_wait_timer_pair_matches(proof, dict(proof, native_timer_inserted_before=MMI_BASE_TIMER))


@pytest.mark.parametrize('zero_clock', [2482, 0xFFFFFFFF])
def test_changed_timer_pair_requires_the_captured_old_link_and_next_tick(zero_clock):
    zero = dict(native_timer_entry=MMI_BASE_TIMER, kernel_clock=zero_clock)
    ff = dict(native_timer_entry=INSERTED_TIMER, kernel_clock=(zero_clock + 1) & 0xFFFFFFFF)
    assert not keytone_wait_timer_pair_matches(zero, ff)
    ff['native_timer_inserted_before'] = MMI_BASE_TIMER
    assert keytone_wait_timer_pair_matches(zero, ff)
    assert not keytone_wait_timer_pair_matches(zero, dict(ff, native_timer_inserted_before=0x2F5DC))
    assert not keytone_wait_timer_pair_matches(zero, dict(ff, kernel_clock=zero_clock))
    assert not keytone_wait_timer_pair_matches(zero, dict(ff, native_timer_entry=MED_TIMER))


def test_native_settings_key_keeps_the_same_wait_after_timer_insertion(tmp_path):
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    archive = os.environ.get('OT208_KEYTONE_TIMER_INSERTION_STATE')
    if not firmware or not archive:
        pytest.skip('external unlocked firmware and the native pre-OK Settings archive are required')
    path = Path(archive)
    assert sha256(path.read_bytes()).hexdigest() == 'dd21900feb6e7d12c6d492e6735511bc4f940ba3297d69c38fe3624cda9de605'
    profile = OT208Profile(**json.loads(path.with_suffix('.json').read_text()))
    machine = load_state(OT208Machine(firmware, profile), path)
    old_outputs = machine.analog_audio_power_request.snapshot()['captured_keytone_cycle_outputs']
    assert machine.device_clock() == 459608224 and machine.audio_runtime_epochs.active.serial == 14

    def advance(ticks):
        end = machine.device_clock() + ticks
        while machine.device_clock() < end:
            assert machine.run(1, quantum=8192) == 'budget_exhausted'

    insertions = []

    def observe_insert(uc, address, size, data):
        if machine.cpu.reg(0) == INSERTED_TIMER:
            kernel = int.from_bytes(machine.diagnostic_memory_read(KERNEL_CLOCK, 4), 'little')
            insertions.append((kernel, machine.cpu.reg(1)))

    insert_pc = 0x08101CEC
    hook = machine.uc.hook_add(UC_HOOK_CODE, observe_insert, begin=insert_pc, end=insert_pc)
    try:
        machine.set_contact(UNLOCKED_CONTACTS['select'], True)
        advance(1000000)
        machine.set_contact(UNLOCKED_CONTACTS['select'], False)
        advance(2000000)
    finally:
        machine.uc.hook_del(hook)

    active = machine.audio_runtime_epochs.active
    zero, ff = active.power._zero, active.power._ff
    outputs = machine.analog_audio_power_request.snapshot()['captured_keytone_cycle_outputs']
    assert active.serial == 15 and outputs == [*old_outputs, zero, ff]
    assert (2483, 1) in insertions
    assert zero['proof']['native_timer_entry'] == MMI_BASE_TIMER
    assert ff['proof']['native_timer_entry'] == INSERTED_TIMER
    assert ff['proof']['native_timer_inserted_before'] == MMI_BASE_TIMER
    assert active.tone.snapshot()['issued_test_inputs'] == 2
    assert not machine.keypad.pressed
    assert sha256(machine.display.last_frame.raw).hexdigest() == (
        'bcc6765cf9ead1ee36f3750d43f6118d19556362db5be7e8ffa54ee221cddf75'
    )

    saved = tmp_path / 'settings-after-native-timer-insertion.ppst'
    save_state(machine, saved)
    restored = load_state(OT208Machine(firmware, profile), saved)
    restored_active = restored.audio_runtime_epochs.active
    assert restored_active.power._zero == zero and restored_active.power._ff == ff
    assert restored_active.tone.snapshot() == active.tone.snapshot()
    assert restored.display.last_frame.raw == machine.display.last_frame.raw
    assert restored.device_clock() == machine.device_clock()
