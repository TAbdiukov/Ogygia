"""Original reset, clock-selection writes and subsequent calibration arithmetic."""
import os
from pathlib import Path

import pytest

from ot715.machine import OT715Machine


@pytest.fixture(scope='module')
def firmware():
    path = os.environ.get('OT715_FIRMWARE')
    if not path:
        pytest.skip('OT715_FIRMWARE is not set')
    return Path(path)


def test_external_reset_applies_virtual_clock_row_through_original_mmio(firmware, tmp_path):
    raw = firmware.read_bytes()
    writes, observed = [], {}

    def trace(category, event, **fields):
        if category == 'mmio' and event == 'access' and fields.get('operation') == 'write':
            writes.append(fields)

    machine = OT715Machine(firmware, native_hooks='python', output_dir=tmp_path, trace=trace)

    def observe(uc, address, size, data):
        if address == 0x03C0260C:
            observed['comparison'] = (machine.cpu.reg(0), machine.cpu.reg(1))
        elif address == 0x03C02610:
            observed['changed_selection_path'] = True
        elif address == 0x03C02704:
            observed['clock_store_operand'] = machine.cpu.reg(0)
        elif address == 0x03C0276A:
            observed['native_change_result'] = machine.cpu.reg(6)
        elif address == 0x03C02480:
            machine.pending = ('stop', 'native_clock_initialized')
            uc.emu_stop()

    for pc in (0x03C0260C, 0x03C02610, 0x03C02704, 0x03C0276A, 0x03C02480):
        machine._code_hook(observe, pc)
    assert machine.run(2000, quantum=1000) == 'native_clock_initialized'
    assert observed == {
        'comparison': (0x101, 0), 'changed_selection_path': True,
        'clock_store_operand': 0x10, 'native_change_result': 1,
    }
    assert machine.cpu.reg(0) == 0  # Original initializer's MOVS at 02478.
    assert machine.system.clock_control == 0x10
    assert machine.u32(0x0307EB78) == 1
    assert machine.u32(0x0307EB7C) == 0x101
    timing_writes = [row for row in writes if 0x03C026BE <= row['pc'] <= 0x03C026DA]
    assert [(row['address'], row['width'], row['value']) for row in timing_writes] == [
        (0x06002000 + index * 4, 2, value)
        for index, value in enumerate((0, 0x9F0E, 0x52, 0, 0, 0, 0, 0))
    ]
    assert [(row['pc'], row['width'], row['value']) for row in writes
            if row['address'] == 0x06000000 and row['pc'] == 0x03C02704] == [
        (0x03C02704, 2, 0x10),
    ]
    assert machine.factory_fallback.clock_applications == 1
    assert machine.milestones['MILESTONE_RESET_VECTOR']
    assert machine.milestones['MILESTONE_OS_BOOTSTRAP']
    # No clock routine, comparison or result is patched. The original reset
    # image, executable alias and NOR storage all remain byte-for-byte intact.
    assert machine.read(0x03A00000, len(raw)) == bytes(machine.flash.data) == raw
    assert machine.read(0x03200000, 0x400000) == raw[0x200000:]
    assert firmware.read_bytes() == raw


def test_external_fast_clock_passes_original_sixfold_calibration_comparison(firmware, tmp_path):
    machine = OT715Machine(firmware, native_hooks='python', output_dir=tmp_path)
    measurements = []
    observed = {}

    def observe(uc, address, size, data):
        if address == 0x03C1C1CA:
            measurements.append((machine.cpu.reg(7), machine.cpu.reg(0)))
        elif address == 0x03C1C1FE and machine.cpu.reg(7) == 0:
            observed.update(delta=machine.cpu.reg(4), result=machine.cpu.reg(0),
                            baseline=int.from_bytes(machine.read(0x030808E4, 2), 'little'))
            machine.pending = ('stop', 'native_clock_calibration_compared')
            uc.emu_stop()

    machine._code_hook(observe, 0x03C1C1CA)
    machine._code_hook(observe, 0x03C1C1FE)
    assert machine.run(12000, quantum=1000) == 'native_clock_calibration_compared'
    assert measurements[0] == (1, observed['baseline'])
    assert measurements[-1] == (0, observed['delta'])
    assert observed['baseline'] > 0
    assert observed['baseline'] - 8 <= 6 * observed['delta'] <= observed['baseline'] + 8
    assert observed['result'] == 0
    assert machine.system.clock_control & 0x70 == 0x10
    raw = firmware.read_bytes()
    # The native measurement and MUL/CMP branches are still original bytes;
    # the assertion uses the measured delta, not an HLE success return.
    assert machine.read(0x60C8, 0x2C) == raw[0x50D250:0x50D27C]
    assert machine.read(0x03C1C174, 0x8C) == raw[0x21C174:0x21C200]
