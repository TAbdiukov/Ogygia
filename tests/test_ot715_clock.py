"""Local virtual CPU ratio and strict retained clock-mode register behavior."""
import struct

import pytest
from unicorn import UC_HOOK_CODE

from ot715.clock import VirtualClock
from ot715.system import SystemControl
from ot715.timers import Timers
from phoneemu.errors import Trap
from phoneemu.machine import CoreMachine
from phoneemu.memory import MemoryRegion
from test_ot715_interrupts_timers import _firmware, _firmware_core


@pytest.mark.parametrize('quantum', [1, 1000, 100000])
@pytest.mark.parametrize('selector,multiplier', [(0, 1), (0x10, 6)])
@pytest.mark.parametrize('retained', [0, 0x0007, 0x0700, 0x7F8F])
def test_only_cpu_selector_scales_instruction_budget(quantum, selector, multiplier, retained):
    assert retained & 0x8070 == 0
    clock = VirtualClock()
    assert clock.instruction_budget(quantum, selector | retained) == quantum * multiplier


@pytest.mark.parametrize('value', [0, -1, True, False, 1.5, '1000', None])
def test_invalid_instruction_budgets_are_rejected(value):
    with pytest.raises(ValueError, match='positive integer'):
        VirtualClock().instruction_budget(value, 0)


@pytest.mark.parametrize('value', [-1, 0x10000, True, False, 1.5, '0', None])
def test_invalid_clock_control_values_are_rejected(value):
    with pytest.raises(Trap, match='halfword'):
        VirtualClock().instruction_budget(1000, value)


@pytest.mark.parametrize('selector', range(0x20, 0x80, 0x10))
def test_unknown_selector_does_not_receive_an_invented_rate(selector):
    with pytest.raises(Trap, match='selector.*unsupported'):
        VirtualClock().instruction_budget(1000, selector)


@pytest.mark.parametrize('control', [0x8000, 0x8010, 0xFFFF])
def test_unmodelled_source_mode_remains_an_explicit_boundary(control):
    with pytest.raises(Trap, match='source/mode bit8000'):
        VirtualClock().instruction_budget(1000, control)


def test_clock_mode_reset_is_unknown_until_explicit_policy_or_guest_write():
    system = SystemControl()
    assert system.snapshot()['clock_mode'] is None
    with pytest.raises(Trap, match='unknown read.*clock_mode reset'):
        system.read(system.CLOCK_MODE, 2)
    system.write(system.CLOCK_MODE, 2, 0x1234)
    assert system.read(system.CLOCK_MODE, 2) == 0x1234
    assert system.read(system.CLOCK_MODE, 2) == 0x1234
    assert SystemControl(clock_mode_reset=0).read(system.CLOCK_MODE, 2) == 0
    assert system.snapshot()['clock_frequency'] == 'unknown'


@pytest.mark.parametrize('value', [-1, 0x10000, True, False, 1.5, '0'])
def test_clock_mode_only_accepts_halfword_values(value):
    with pytest.raises(ValueError, match='clock_mode_reset'):
        SystemControl(clock_mode_reset=value)
    system = SystemControl(clock_mode_reset=0)
    with pytest.raises(Trap, match='halfword'):
        system.write(system.CLOCK_MODE, 2, value)
    assert system.read(system.CLOCK_MODE, 2) == 0


@pytest.mark.parametrize('offset,width', [(0, 1), (0, 4), (1, 1), (1, 2)])
def test_clock_mode_rejects_unknown_access_widths(offset, width):
    system = SystemControl(clock_mode_reset=0x100)
    with pytest.raises(Trap, match='unknown read'):
        system.read(system.CLOCK_MODE + offset, width)
    with pytest.raises(Trap, match='unsupported write'):
        system.write(system.CLOCK_MODE + offset, width, 0)
    assert system.read(system.CLOCK_MODE, 2) == 0x100
    assert system.contains(system.CLOCK_MODE) and system.contains(system.CLOCK_MODE + 1)
    assert not system.contains(system.CLOCK_MODE + 2)


@pytest.mark.parametrize('component,control,iterations', [(False, 0x10, 10), (True, 0, 10),
                                                       (True, 0x10, 60)])
def test_clock_component_scales_cpu_work_without_scaling_peripheral_time(component, control, iterations):
    core = CoreMachine(native_hooks='python')
    core.memory.map(MemoryRegion(0x00100000, 0x1000, 'synthetic CPU-work fixture', 'rx'))
    # Synthetic fixture only: ADD r0,r0,#1; B back to ADD. No firmware patches.
    core.write(0x00100000, struct.pack('<II', 0xE2800001, 0xEAFFFFFD))
    core.cpu.branch(0x00100000)
    system = SystemControl(clock_control_reset=control)
    timers = Timers()
    budget = 20
    if component:
        budget = VirtualClock().instruction_budget(budget, system.clock_control)
    assert core.run(1, quantum=budget) == 'budget_exhausted'
    timers.advance(1)
    assert core.cpu.reg(0) == iterations
    assert core.quanta == 1 and timers.ticks == 1


@pytest.mark.parametrize('initial,row', [(0, 0), (0x100, 0), (0, 0xFFFF),
                                        (0x100, 0xFFFF), (0xFFFF, 0), (0xFFFF, 0xA45A)])
def test_external_native_clock_application_preserves_only_mode_bit0100(initial, row):
    core = _firmware_core(0x03202000, _firmware())
    system = SystemControl(clock_mode_reset=initial)
    core.map_device(0x06000000, 0x1000, system, 'native clock-control stores')
    core.write(0x00041014, row.to_bytes(2, 'little'))
    core.w32(core.cpu.reg(13) + 4, 0x10)
    core.cpu.set_reg(0, 0x00041000)
    core.cpu.set_reg(3, 3)

    def mode_written(uc, address, size, data):
        core.pending = ('stop', 'native_clock_mode_written')
        uc.emu_stop()

    core.uc.hook_add(UC_HOOK_CODE, mode_written, begin=0x03C02706, end=0x03C02706)
    core.cpu.branch(0x03C026E5)
    assert core.run(1, quantum=32) == 'native_clock_mode_written'
    assert system.read(system.CLOCK_MODE, 2) == (row & 0xFEFF) | (initial & 0x100)
    assert system.clock_control == 0x10
    assert VirtualClock().instruction_budget(1000, system.clock_control) == 6000


@pytest.mark.parametrize('baseline,measured,accepted', [(60, 10, True), (60, 9, True),
                                                     (60, 11, True), (60, 8, False),
                                                     (60, 12, False),
                                                     (0, 0, True), (0, 1, True),
                                                     (0, 2, False), (3, 0, True),
                                                     (3, 1, True), (3, 2, False),
                                                     (0xFFFF, 10923, True),
                                                     (0xFFFF, 10924, False)])
def test_external_native_calibration_compares_actual_measurement_times_six(baseline, measured, accepted):
    # Raw C1C1F2 uses an unsigned upper bound, C1C1F8 a signed lower
    # bound. Tiny/zero quantized measurements can pass without establishing
    # a physical timer/CPU rate; even the halfword baseline's upper bound
    # is calculated as a word and must not wrap at FFFF.
    core = _firmware_core(0x0321C000, _firmware())
    core.memory.map(MemoryRegion(0x03080000, 0x1000, 'fixture baseline measurement', 'rw', 0))
    core.write(0x030808E4, baseline.to_bytes(2, 'little'))
    core.cpu.set_reg(4, measured)
    core.cpu.set_reg(6, 0)
    core.cpu.set_reg(7, 0)

    def comparison_finished(uc, address, size, data):
        core.pending = ('stop', 'native_comparison_finished')
        uc.emu_stop()

    core.uc.hook_add(UC_HOOK_CODE, comparison_finished, begin=0x03C1C1FC, end=0x03C1C1FC)
    core.cpu.branch(0x03C1C1DD)
    assert core.run(1, quantum=32) == 'native_comparison_finished'
    assert (core.cpu.reg(6) == 0) is accepted
    assert core.read(0x030808E4, 2) == baseline.to_bytes(2, 'little')


def test_external_native_calibration_loop_runs_500_complete_iterations():
    raw = _firmware()
    original = raw[0x50D25C:0x50D26C]  # Copied60D4 through60E2's first load.
    core = CoreMachine(native_hooks='python')
    core.memory.map(MemoryRegion(0x6000, 0x1000, 'external calibration loop', 'rx'))
    core.write(0x60D4, original)
    core.cpu.set_reg(4, 0)  # Isolated loop entry, not a boot/calibration fixture.
    observed = dict(instructions=0, iterations=0)

    def count_original_loop(uc, address, size, data):
        if address == 0x60E2:
            core.pending = ('stop', 'native_calibration_loop_finished')
            uc.emu_stop()
            return
        assert size == 2 and 0x60D4 <= address <= 0x60E0
        observed['instructions'] += 1
        observed['iterations'] += address == 0x60D4

    core.uc.hook_add(UC_HOOK_CODE, count_original_loop, begin=0x60D4, end=0x60E2)
    core.cpu.branch(0x60D5)
    assert core.run(1, quantum=4000) == 'native_calibration_loop_finished'
    assert observed == dict(instructions=3500, iterations=500)
    assert core.cpu.reg(4) == 500 and core.cpu.reg(2) == 0
    assert core.read(0x60D4, len(original)) == original
