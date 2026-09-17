import os
from pathlib import Path

import pytest

from ot715.system import SystemControl
from phoneemu.errors import Trap


def test_reset_cause_is_a_local_read_only_latch_with_explicit_policy():
    system = SystemControl()
    assert system.read(0x06000818, 2) == 1
    assert system.read(0x06000818, 2) == 1
    assert SystemControl(reset_cause=0).read(0x06000818, 2) == 0
    assert SystemControl(reset_cause=0x1201).read(0x06000819, 1) == 0x12
    with pytest.raises(Trap, match="unknown read"):
        system.read(0x06000814, 2)
    with pytest.raises(Trap, match="not established"):
        system.write(0x06000818, 2, 0)
    with pytest.raises(ValueError):
        SystemControl(reset_cause=-1)


def test_clock_control_preserves_halfword_rmw_without_inventing_status():
    system = SystemControl(clock_control_reset=0xFFFF)
    assert system.read(0x06000000, 2) == 0xFFFF
    system.write(0x06000000, 2, system.read(0x06000000, 2) & 0x7FFF)
    system.write(0x06000000, 2, system.read(0x06000000, 2) & 0xFF8F)
    assert system.read(0x06000000, 2) == 0x7F8F
    assert system.snapshot()['clock_frequency'] == 'unknown'
    assert SystemControl().read(0x06000000, 2) == 0
    for address, width in ((0x06000000, 1), (0x06000000, 4), (0x06000004, 2)):
        with pytest.raises(Trap, match='unknown read'):
            system.read(address, width)
    with pytest.raises(Trap, match='unsupported write'):
        system.write(0x06000000, 4, 0)
    for value in (-1, 0x10000, True, '0'):
        with pytest.raises(ValueError, match='clock_control_reset'):
            SystemControl(clock_control_reset=value)


def test_external_boot_measures_timer1_in_original_low_ram_calibration(tmp_path):
    from unicorn import UC_HOOK_CODE
    from ot715.machine import OT715Machine
    from ot715.profile import OT715Profile

    path = os.environ.get('OT715_FIRMWARE')
    if not path:
        pytest.skip('OT715_FIRMWARE is not set')
    machine = OT715Machine(path, profile=OT715Profile(factory_resource_fallback=True),
                           native_hooks='python', output_dir=tmp_path)
    readings = {}

    def observe(uc, address, size, _):
        if address == 0x60D4 and 'start' not in readings:
            readings['start'] = machine.cpu.reg(5)
        elif address == 0x60E4:
            readings['end'] = machine.cpu.reg(4)
        elif address == 0x03C023D4:
            machine.pending = ('stop', 'native calibration returned')
            uc.emu_stop()

    for address in (0x60D4, 0x60E4, 0x03C023D4):
        machine.uc.hook_add(UC_HOOK_CODE, observe, begin=address, end=address)
    assert machine.run(1000, quantum=1000) == 'native calibration returned'
    delta = (readings['start'] - readings['end']) & 0xFFFF
    assert delta > 0
    assert int.from_bytes(machine.read(0x030808E4, 2), 'little') == delta
    assert machine.cpu.reg(0) == 0  # Original mode-one routine's own return.
    assert machine.timers.channels[1].control & 0x80 == 0
    assert machine.system.read(0x06000000, 2) & 0x8070 == 0


@pytest.mark.parametrize("cause,retained,flag", [(1, 0, 1), (0, 0x56781234, 0)])
def test_external_reset_cause_read_drives_original_retained_state_branch(cause, retained, flag):
    from unicorn import UC_HOOK_CODE
    from phoneemu.cpu import ResetState
    from phoneemu.machine import CoreMachine
    from phoneemu.memory import MemoryRegion
    path = os.environ.get("OT715_FIRMWARE")
    if not path:
        pytest.skip("OT715_FIRMWARE is not set")
    data = Path(path).read_bytes()
    core = CoreMachine(reset_state=ResetState(cpsr=0xD3), native_hooks="python")
    core.memory.map(MemoryRegion(0x03C1C000, 0x1000, "external reset-cause reader", "rx"))
    core.write(0x03C1C000, data[0x21C000:0x21D000])
    core.memory.map(MemoryRegion(0x00020000, 0x1000, "test retained state", "rw", fill=0))
    core.map_device(0x06000000, 0x1000, SystemControl(reset_cause=cause), "test reset latch")

    def stop(uc, address, size, _):
        core.pending = ("stop", "observed")
        uc.emu_stop()

    for address in (0x03C1C6E8, 0x03C1C72A):
        core.uc.hook_add(UC_HOOK_CODE, stop, begin=address, end=address)
    core.cpu.set_reg(13, 0x00020800)
    # Execute the original literal load and LDRH (stop before its memcpy call).
    core.cpu.branch(0x03C1C6E3)
    assert core.run(1, quantum=8) == "observed"
    assert core.cpu.reg(5) == cause
    # Test the original condition with independent retained-state test data.
    core.w32(0x00020000, 0x56781234)
    core.cpu.set_reg(1, 0x00020000)
    core.cpu.set_reg(6, 0)
    core.cpu.branch(0x03C1C721)
    assert core.run(1, quantum=8) == "observed"
    assert core.u32(0x00020000) == retained
    assert core.cpu.reg(6) == flag
