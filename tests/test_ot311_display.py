"""OT-311 serial completion, idle keypad and the first firmware frame."""
import os
from pathlib import Path

import pytest

from ot311.devices import Devices
from ot311.display import HEIGHT, PALETTE, WIDTH, decode_ot311_pages
from ot311.hle_access import HLEAccessPolicy, require_hle_access
from ot311.machine import OT311Machine


class _CPU:
    def execution_position(self):
        return 0x03C1F1DC, 0x33

    def reg(self, index):
        return 0x03C1F1DC


class _Machine:
    cpu = _CPU()
    display = None

    def trace(self, *args, **kwargs):
        pass


def _firmware():
    for variable in ('OT311_FIRMWARE', 'OT311_ARCHIVE'):
        value = os.environ.get(variable)
        if value:
            return Path(value)
    pytest.skip('Set OT311_FIRMWARE or OT311_ARCHIVE to the external OT-311 image')


def test_serial_zero_kick_completes_a_long_lcd_row():
    devices = Devices(_Machine(), trace_mmio=False)
    devices.write(0x06009800, 2, 0)
    for _ in range(96):
        devices.write(0x06009808, 2, 0)
    devices.write(0x06009800, 2, 0)
    status = devices.read(0x06009804, 2)
    assert status & 0x800
    assert devices.lcd_tx == 96
    assert devices.serial_done


def test_adc_status_sets_ready_bit_after_command_phase():
    devices = Devices(_Machine(), trace_mmio=False)
    devices.write(0x06009800, 2, 0)
    devices.write(0x06009808, 2, 0xEA)
    devices.write(0x06009808, 2, 0)
    devices.write(0x06009800, 2, 0)
    assert devices.read(0x06009814, 2) == 0
    assert devices.read(0x06009814, 2) & 1
    devices.write(0x06009800, 2, 0)
    devices.write(0x06009808, 2, 0xCE)
    devices.write(0x06009808, 2, 0x12)
    devices.write(0x06009800, 2, 0)
    devices.write(0x06009800, 2, 0)
    devices.write(0x06009808, 2, 0xA8)
    devices.write(0x06009808, 2, 0)
    devices.write(0x06009808, 2, 0)
    devices.write(0x06009800, 2, 0)
    assert devices.read(0x06009814, 2) == 0
    high = devices.read(0x06009814, 2)
    low = devices.read(0x06009814, 2)
    assert ((high << 8) | low) == devices.adc_sample
    assert devices.adc_ready is False
    devices.write(0x06009800, 2, 0)
    devices.write(0x06009808, 2, 0xEA)
    devices.write(0x06009808, 2, 0)
    devices.write(0x06009800, 2, 0)
    assert devices.read(0x06009814, 2) == 0
    assert devices.read(0x06009814, 2) & 1 == 0


def test_idle_keypad_sense_is_active_low():
    devices = Devices(_Machine(), trace_mmio=False)
    devices.write(0x06000824, 2, 0x1E)
    assert devices.read(0x06000824, 2) == 0x1E
    assert devices.read(0x06000820, 2) == 0x7F


def test_hle_access_allows_an_unfamiliar_caller():
    require_hle_access('delay', 0x03C02AA7, policy=HLEAccessPolicy())


def test_blank_pages_decode_to_the_ot311_light_palette():
    image = decode_ot311_pages(bytes(9 * 96))
    assert image.size == (WIDTH, HEIGHT)
    assert image.getpixel((0, 0)) == PALETTE[1]


def test_firmware_flush_publishes_the_first_ot311_frame():
    machine = OT311Machine(_firmware())
    for _ in range(2000):
        machine.run(1)
        if machine.devices.lcd_tx >= 864 and machine.display.frames.get('main'):
            break
    assert machine.devices.lcd_tx >= 864
    frame = machine.display.frames['main']
    assert frame.image.size == (WIDTH, HEIGHT)
    assert machine.display.source == 'lcd_serial'
    colors = {color for _count, color in frame.image.getcolors()}
    assert colors <= set(PALETTE)


def test_firmware_service_receives_the_startup_flag_without_adc_halt():
    machine = OT311Machine(_firmware())
    assert machine.run(2000) == 'budget_exhausted'
    assert machine.memory.read(0x0300014F, 1) == b'\x00'
    assert machine.memory.read(0x03046AA8, 1) == b'\x01'
    assert machine.hle.blocked.get(16) == ('queue', 4100)
    assert machine.devices.lcd_tx >= 864
    assert (machine.cpu.reg(15) & ~1) != 0x03C03080
