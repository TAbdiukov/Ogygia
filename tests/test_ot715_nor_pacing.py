"""Independent NOR waits preserve board events and never credit CPU work."""
import pytest

from ot715.machine import OT715Machine
from ot715.profile import OT715Profile
from ot715.pacing import bounded_board_ticks
from ot715.state import dispose
from phoneemu.memory import MemoryRegion
from test_ot715_factory_resources import firmware  # noqa: F401


TARGET = 0x03A101FE


def start(machine):
    for offset, value in ((0xAAA, 0xAA), (0x554, 0x55), (0xAAA, 0xA0)):
        machine.flash.write((TARGET & ~0xFFF) + offset, 2, value)
    machine.flash.write(TARGET, 2, 0xFF7F)
    machine.pending = ('device_wait', dict(source='nor', due=machine.flash.pending.ready_at))


@pytest.mark.parametrize('divisor', [1, 2, 3])
def test_deterministic_wait_progresses_only_independent_board_time(firmware, tmp_path, divisor):
    machine = OT715Machine(firmware, output_dir=tmp_path, native_hooks='python',
                           profile=OT715Profile(cpu_slice_divisor=divisor, nor_deadline_clock=True))
    try:
        start(machine)
        machine.virtual_clock.phase_remainder = divisor - 1
        machine.virtual_clock.work_remainder = divisor - 1
        work = machine.virtual_clock.snapshot()
        machine.timers.channels[1].control = 0x80
        machine.timers.channels[1].counter = 1234
        before_cpu = machine.cpu.snapshot()
        machine._advance_devices(None)
        assert machine.time == machine.flash.time == 1
        assert machine.flash.completed == 0 and machine.flash.pending is not None
        assert machine.timers.channels[1].counter == 1234
        assert machine.timers.compare_ticks == 0
        assert machine.virtual_clock.snapshot() == work and machine.cpu.snapshot() == before_cpu
        machine._advance_devices(None)
        assert machine.time == machine.flash.time == 2 and machine.flash.completed == 1
        assert machine.flash.pending is None and machine.read(TARGET, 2) == b'\x7f\xff'
        assert machine.virtual_clock.snapshot() == work
    finally:
        dispose(machine)


def test_pending_frame_cannot_stop_proved_nor_deadline_or_release_irq_mask(firmware, tmp_path):
    machine = OT715Machine(firmware, output_dir=tmp_path, native_hooks='python',
                          profile=OT715Profile(nor_deadline_clock=True))
    try:
        timer = machine.frame_timer
        timer.write(timer.CONTROL, 2, 1)
        timer.write(timer.FRAME_CONFIG, 2, 0x60)
        # A masked, unacknowledged earlier frame would otherwise stop at15.
        machine.time = machine.flash.time = 15
        timer.advance(15)
        machine.irq.gate_depth = 2
        start(machine)
        assert bounded_board_ticks(machine, 100) == 1
        machine._advance_devices(None)
        assert machine.time == 16 and timer.frame_pending and timer.frame_events == 2
        assert machine.irq.gate_depth == 2 and machine.flash.completed == 0
        machine._advance_devices(None)
        assert machine.time == 17 and machine.flash.completed == 1
        assert machine.irq.gate_depth == 2 and timer.frame_pending
        assert timer.read(timer.FRAME_STATUS, 2) == 1
        assert timer.read(timer.FRAME_STATUS, 2) == 0x8000
    finally:
        dispose(machine)


@pytest.mark.parametrize('invalid', ['source', 'due', 'completed'])
def test_unrelated_wait_cannot_release_masked_frame_for_nor(firmware, tmp_path, invalid):
    machine = OT715Machine(firmware, output_dir=tmp_path, native_hooks='python',
                          profile=OT715Profile(nor_deadline_clock=True))
    try:
        timer = machine.frame_timer
        timer.write(timer.CONTROL, 2, 1)
        timer.write(timer.FRAME_CONFIG, 2, 0x60)
        machine.flash.time = 15
        timer.advance(15)
        start(machine)
        if invalid == 'source':
            machine.pending[1]['source'] = 'unknown'
        elif invalid == 'due':
            machine.pending[1]['due'] += 1
        else:
            machine.flash.pending.finished = True
        assert bounded_board_ticks(machine, 100) == 0
    finally:
        dispose(machine)


def test_whole_machine_original_nor_programmer_yields_and_returns_natively(firmware, tmp_path):
    machine = OT715Machine(firmware, output_dir=tmp_path, native_hooks='python',
                          profile=OT715Profile(nor_deadline_clock=True))
    try:
        machine.memory.map(MemoryRegion(0x00100000, 0x1000, 'isolated native caller', 'rwx', 0))
        machine.write(0x00100200, b'\x7f\xff')
        machine.w32(0x03000018, TARGET)
        machine.w32(0x0300001C, 0x00100200)
        machine.devices.write(0x06002018, 2, 0x108)
        machine.devices.write(0x0600201C, 2, 0x108)
        machine.cpu.set_reg(0, 1)
        machine.cpu.set_reg(13, 0x00100F00)
        machine.cpu.set_reg(14, 0x00100001)
        def returned(uc, pc, size, data):
            machine.pending = ('stop', 'native_nor_returned')
            uc.emu_stop()
        machine._code_hook(returned, 0x00100000)
        machine.cpu.branch(0x035FD0AF)
        assert machine.run(10, quantum=1000) == 'native_nor_returned'
        assert machine.cpu.reg(0) == 0x80 and machine.flash.completed == 1
        assert machine.nor_poll_wait.cooperative_yields == 2
        assert machine.timers.compare_ticks == 0
        assert machine.read(TARGET, 2) == b'\x7f\xff'
        assert firmware.read_bytes() == machine.firmware.data
    finally:
        dispose(machine)


def test_default_policy_cannot_claim_experimental_nor_wait_exception(firmware, tmp_path):
    machine = OT715Machine(firmware, output_dir=tmp_path, native_hooks='python')
    try:
        timer = machine.frame_timer
        timer.write(timer.CONTROL, 2, 1)
        timer.write(timer.FRAME_CONFIG, 2, 0x60)
        machine.time = machine.flash.time = 15
        timer.advance(15)
        machine.irq.gate_depth = 2
        start(machine)
        assert machine.profile.nor_deadline_clock is False and machine.flash.busy_reads == 4
        assert bounded_board_ticks(machine, 100) == 0
        before = machine.virtual_clock.snapshot()
        machine._advance_devices(None)
        assert machine.time == machine.flash.time == 15 and machine.flash.completed == 0
        assert machine.virtual_clock.snapshot() == before
        assert timer.frame_pending and machine.irq.gate_depth == 2
    finally:
        dispose(machine)
