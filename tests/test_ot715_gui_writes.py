"""Passive GUI RAM counts preserve original stores, ownership and observers."""
import os
from pathlib import Path
import struct

import pytest
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_WRITE

from ot715 import state
from ot715.display import (GUI_DESCRIPTOR, GUI_HANDLE, GUI_OWNER, GUI_NATIVE_BYTES,
                           LCD_COMMAND_PORT, LCD_DATA_PORT, LCD_PANEL_DESCRIPTOR)
from ot715.machine import OT715Machine
from ot715.profile import OT715Profile
from phoneemu.savestates import save_state, load_state


class Trace:
    deferred_events = True
    categories = frozenset()

    def __init__(self):
        self.events = []

    def __call__(self, category, event, **fields):
        self.events.append((category, event, fields))


@pytest.fixture
def phones(tmp_path):
    path = os.environ.get('OT715_FIRMWARE')
    if not path:
        pytest.skip('Set OT715_FIRMWARE to the external original raw image')
    instances = []

    def create(enabled=True):
        phone = OT715Machine(Path(path), native_hooks='native', trace=Trace(),
            profile=OT715Profile(auto_power_on=False), fresh_nvram=True,
            output_dir=tmp_path/str(len(instances)), audio_config={'enabled': False})
        instances.append(phone)
        phone.lcd_writes.gui.enabled = enabled
        surface = 0x030200D8
        descriptor = bytearray(0x54)
        struct.pack_into('<I', descriptor, 0, surface)
        descriptor[8:14] = bytes((100, 150, 0, 1, 0, 0))
        descriptor[0x40:0x45] = bytes((0x56, 0, 0xFF, 1, 1))
        phone.write(GUI_DESCRIPTOR, descriptor)
        phone.write(GUI_HANDLE, b'\x00\x01')
        phone.write(GUI_OWNER, b'\x56\x00')
        phone.w32(0x030005B0, LCD_PANEL_DESCRIPTOR)
        phone.display.refresh_surface()
        if phone.display._gui_write_counter is None:
            pytest.skip('optional native RAM-write counter is unavailable')
        for number, value in ((5, 4), (0x10, 0), (0x11, 99*32+17)):
            phone.lcd_bus.write(LCD_COMMAND_PORT, 2, number)
            phone.lcd_bus.write(LCD_DATA_PORT, 2, value)
        phone.lcd_bus.write(LCD_COMMAND_PORT, 2, 0x12)
        phone.lcd_bus.write(LCD_DATA_PORT, 2, 0)
        assert phone.display.source == 'lcd_gram'
        phone.memory.write(0x51000, bytes.fromhex('01800230013afbd1'))
        return phone

    yield create
    for phone in reversed(instances):
        state.dispose(phone)


def stores(phone, count=100):
    phone.cpu.set_reg(0, phone.display.gui_surface.framebuffer)
    phone.cpu.set_reg(1, 0xABCD)
    phone.cpu.set_reg(2, count)
    phone.cpu.branch(0x51001)
    phone._run_cpu(count*4)


def identity(phone):
    return (phone.cpu.snapshot(), phone.read(0x030200D8, GUI_NATIVE_BYTES),
        phone.display.snapshot(), phone.display.gui_writes,
        phone.display.__dict__['gui_writes'], set(phone.display.dirty_rows),
        phone.lcd_bus.snapshot(), dict(phone.lcd_bus.gram), phone.trace.events,
        phone.time, phone.pending, phone.milestones)


def test_same_original_ram_stores_keep_cpu_pixels_counts_and_diagnostics(phones):
    slow, fast = phones(False), phones(True)
    for phone in (slow, fast):
        for _ in range(3):
            stores(phone)
        assert phone.display.gui_writes == 300
    assert identity(fast) == identity(slow)
    assert fast.display._gui_write_counter.accepted >= 290
    assert slow.display._gui_write_counter.accepted == 0


@pytest.mark.parametrize('change', ['owner', 'handle', 'format', 'code', 'reader', 'mark'])
def test_unproved_ownership_or_callbacks_keep_original_path(phones, change):
    slow, fast = phones(False), phones(True)
    for phone in (slow, fast):
        stores(phone, 4)
        before = phone.display._gui_write_counter.accepted
        if change == 'owner':
            phone.write(GUI_OWNER, b'\x57\x00')
        elif change == 'handle':
            phone.write(GUI_HANDLE, b'\x01\x01')
        elif change == 'format':
            phone.write(GUI_DESCRIPTOR+8, b'\x63')
        elif change == 'code':
            original = phone.read(0x03C3121E, 1)
            phone.memory.write_code(0x03C3121E, bytes((original[0] ^ 1,)))
        elif change == 'reader':
            original = phone.read
            phone.read = lambda *args, _read=original, **kwargs: _read(*args, **kwargs)
        else:
            original = phone.mark
            phone.mark = lambda *args, _mark=original, **kwargs: _mark(*args, **kwargs)
        stores(phone, 8)
        assert phone.display._gui_write_counter.accepted == before
    assert identity(fast) == identity(slow)


def test_later_observer_sees_each_count_at_architectural_store(phones):
    phone = phones()
    seen = []
    counter = phone.display._gui_write_counter

    def observe(uc, access, address, width, value, unused):
        seen.append((address, phone.display.gui_writes,
                     phone.display.__dict__['gui_writes']))

    hook = phone.uc.hook_add(UC_HOOK_MEM_WRITE, observe,
        begin=0x030200D8, end=0x030200D8+GUI_NATIVE_BYTES-1)
    stores(phone, 20)
    phone.uc.hook_del(hook)
    assert [count for _, count, _ in seen] == list(range(1, 21))
    assert all(count == mirror for _, count, mirror in seen)


def test_guest_descriptor_change_revokes_before_next_count(phones):
    slow, fast = phones(False), phones(True)
    for phone in (slow, fast):
        calls = 0

        def invalidate(uc, pc, size, unused):
            nonlocal calls
            calls += 1
            if calls == 3:
                phone.write(GUI_OWNER, b'\x57\x00')

        hook = phone.uc.hook_add(UC_HOOK_CODE, invalidate, begin=0x51000, end=0x51000)
        stores(phone, 10)
        phone.uc.hook_del(hook)
        assert phone.display.gui_writes == 2
    assert identity(fast) == identity(slow)


def test_shared_count_not_pointer_survives_save_load(phones, tmp_path):
    phone = phones()
    stores(phone, 20)
    previous = phone.display._gui_write_counter
    path = tmp_path/'gui.ppst'
    save_state(phone, path)
    restored = load_state(phone, path)
    try:
        assert restored.display.gui_writes == 20
        assert restored.display._gui_write_counter is not previous
        restored.display.refresh_surface()
        assert restored.display._gui_write_counter is not previous
        stores(restored, 20)
        assert restored.display.gui_writes == 40
    finally:
        state.dispose(restored)
