"""OT-311 frame clock, packed T components, and timer IRQ delivery."""
import os
from pathlib import Path

import pytest

from ot311.devices import Devices
from ot311.frame_timer import FRAME_MODULUS, FrameTimer, packed_frame_components
from ot311.interrupts import InterruptController
from ot311.machine import OT311Machine


class _CPU:
    def execution_position(self):
        return 0x03C164BC, 0x33

    def reg(self, index):
        return 0x03C164BC


class _Machine:
    cpu = _CPU()

    def trace(self, *args, **kwargs):
        pass


def _firmware():
    for variable in ('OT311_FIRMWARE', 'OT311_ARCHIVE'):
        value = os.environ.get(variable)
        if value:
            return Path(value)
    pytest.skip('Set OT311_FIRMWARE or OT311_ARCHIVE to the external OT-311 image')


def _reconstruct(t1, t2, t3):
    phase = 13 * ((t2 >> 4) & 1) + (t2 & 0xF)
    delta = (t3 - phase) % 26
    return 1326 * (t1 & 0x7FF) + 51 * delta + (t3 & 0x3F)


def test_packed_components_reconstruct_the_native_frame_count():
    for frames in (0, 1, 13, 25, 26, 50, 51, 1325, 1326, FRAME_MODULUS - 1):
        assert _reconstruct(*packed_frame_components(frames)) == frames


def test_frame_clock_keeps_running_after_native_control_bit_clear():
    irq = InterruptController()
    timer = FrameTimer(irq=irq)
    timer.write(0x06006010, 2, 0x60)
    timer.write(0x06004008, 2, 1)
    timer.advance()
    assert timer.frame_events == 1
    timer.write(0x06004008, 2, 0)
    timer.advance()
    assert timer.frame_events == 2
    assert timer.read(0x06006000, 2) == 2
    devices = Devices(_Machine(), trace_mmio=False)
    devices.frame_timer = timer
    assert devices.read(0x06006030, 2) == packed_frame_components(2)[0]
    assert devices.read(0x06006038, 2) == packed_frame_components(2)[1]
    assert devices.read(0x06006040, 2) == packed_frame_components(2)[2]


def test_firmware_timer_insert_survives_the_first_frame_irqs():
    machine = OT311Machine(_firmware())
    result = machine.run(1600)
    assert result == 'budget_exhausted'
    assert machine.milestones.get('MILESTONE_FIRST_TIMER_IRQ')
    # Quantum 1600 can land inside a native counted inhibit section.
    # The gate must still reopen, and the boot must not enter the fatal halt.
    for _ in range(400):
        if machine.devices.inhibit_depth == 0:
            break
        assert machine.run(1) == 'budget_exhausted'
    assert machine.devices.inhibit_depth == 0
    assert (machine.cpu.reg(15) & ~1) != 0x03C03080
    frames = machine.devices.frame_timer.frame_events
    assert frames > 0
    t1 = machine.devices.read(0x06006030, 2)
    t2 = machine.devices.read(0x06006038, 2)
    t3 = machine.devices.read(0x06006040, 2)
    assert _reconstruct(t1, t2, t3) == frames % FRAME_MODULUS
