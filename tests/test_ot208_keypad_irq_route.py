"""Native source8 and its installed inverse map select the keypad LISR."""
import json
import os
from pathlib import Path
import struct
from types import SimpleNamespace

import pytest

from ot208.machine import OT208Machine
from ot208.interrupts import InterruptController


def fake_machine(*, pending=True, interrupts=True, installed=True):
    # Synthetic permutation proves the publisher uses the native inverse map,
    # rather than embedding the captured hardware line7 as a constant.
    table = bytearray(range(32))
    table[3], table[8] = table[8], table[3]
    inverse = bytearray(32)
    for line, source in enumerate(table): inverse[source] = line
    image = bytearray(0x22DA94)
    image[0x22DA74:0x22DA94] = table
    events = []
    def read(address, size):
        assert (address, size) == (0xE5D8, 32)
        return bytes(inverse if installed else b'\xFF' * 32)
    m = SimpleNamespace(profile=SimpleNamespace(interrupts=interrupts, variant='alnl1-unlocked'),
        firmware=SimpleNamespace(data=image), milestones=dict(native_scatterload_complete=True),
        read=read, interrupts=InterruptController(), _pending_contact_irq=pending,
        trace=lambda category, event, **fields: events.append((category, event, fields)))
    m.native_irq_line = lambda logical: OT208Machine.native_irq_line(m, logical)
    return m, events


def test_publisher_uses_native_keypad_source_and_installed_inverse_map_without_unmasking():
    m, events = fake_machine()
    before = m.interrupts.mask, m.interrupts.mode
    OT208Machine.publish_keypad_irq(m)
    assert m.interrupts.pending == 1 << 3 and not m._pending_contact_irq
    assert (m.interrupts.mask, m.interrupts.mode) == before
    assert not m.interrupts.can_deliver  # The native mask remains authoritative.
    assert events == [('input', 'keypad_irq_requested', dict(logical_source=8, hardware_line=3))]


@pytest.mark.parametrize('options', [dict(pending=False), dict(interrupts=False), dict(installed=False)])
def test_no_extra_pulse_is_published_without_contact_irq_or_native_map(options):
    m, events = fake_machine(**options)
    OT208Machine.publish_keypad_irq(m)
    assert not m.interrupts.pending and events == []
    assert m._pending_contact_irq is options.get('pending', True)


def test_same_pending_contact_notification_cannot_publish_duplicate_pulses():
    m, events = fake_machine()
    OT208Machine.publish_keypad_irq(m)
    before = m.interrupts.snapshot()
    OT208Machine.publish_keypad_irq(m)
    assert m.interrupts.snapshot() == before and len(events) == 1


def test_external_keypad_route_and_native_dispatch_select_the_actual_kbd_handler():
    path, capture = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_KEYPAD_ROUTE_CHECKPOINT')
    if not path or not capture:
        pytest.skip('external unlocked image and complete native keypad-route checkpoint are not configured')
    from ot208.variant import load_unlocked
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, arm_const as arm
    image, root = load_unlocked(path)[0].data, Path(capture)
    low, sram = (root / 'low-ram.bin').read_bytes(), (root / 'sram.bin').read_bytes()
    diagnostic = json.loads((root / 'diagnostic.json').read_text())
    inverse = low[0xE5D8:0xE5F8]
    table = image[0x22DA74:0x22DA94]
    assert table[7] == 8 and inverse[8] == 7
    row_address = 0x40005FA4 + 12 * inverse[8]
    row = struct.unpack_from('<3I', sram, row_address - 0x40000000)
    assert row == (7, 0x080E92C5, 0x082330A4)
    label_offset = row[2] - 0x08000000
    assert image[label_offset:label_offset + 12] == b'KBD handler\0'
    eint = struct.unpack_from('<3I', sram, 0x5FA4 + 12 * inverse[11])
    assert eint[1] == 0x080DD0C9 and eint[1] != row[1]
    assert diagnostic['keypad']['matrix'][0] == 0xFF7F and diagnostic['keypad']['status'] == 1
    # The actual worker has already updated its cache and queued event0/key10.
    assert low[0x42DF0:0x42DF4] == struct.pack('<I', 0xFFFFFF7F)
    assert low[0x42DF8:0x42DFA] == b'\0\x0A'
    assert low[0x42E38:0x42E3A] == b'\0\x01'
    controller = InterruptController(reset_mask=diagnostic['interrupts']['mask'],
                                     reset_mode=diagnostic['interrupts']['mode'])
    controller.request(inverse[8])
    assert controller.can_deliver and controller.read(0x80020040, 4) == 7
    # Explicit isolated dispatcher fragment: feed that actual physical cause
    # to its unchanged native indexing instructions; this is not a full IRQ
    # delivery or GUI acceptance test and does not stub or execute prework.
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    cpu.mem_map(0x08000000, 0x400000)
    cpu.mem_map(0x40000000, 0xA000)
    cpu.mem_map(0, 0x100000)
    cpu.mem_write(0x08000000, image)
    cpu.mem_write(0x40000000, sram)
    cpu.mem_write(0, low)
    cpu.reg_write(arm.UC_ARM_REG_R4, 7)
    cpu.emu_start(0x0812704B, 0x08127060, count=20)
    assert cpu.reg_read(arm.UC_ARM_REG_R6) == row_address
    assert struct.unpack('<I', cpu.mem_read(row_address + 4, 4)) == (row[1],)
    assert cpu.reg_read(arm.UC_ARM_REG_PC) == 0x08127060

