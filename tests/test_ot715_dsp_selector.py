"""Execute the original selector response parser; observe its callback boundary."""
import struct

import pytest

from phoneemu.cpu import CPUModel, ResetState
from phoneemu.machine import CoreMachine
from phoneemu.memory import MemoryRegion
from phoneemu.native_hooks import NativeHooks
from test_ot715_factory_resources import firmware  # noqa: F401


@pytest.mark.parametrize('backend', ['python', 'native'])
@pytest.mark.parametrize('response,expected', [(0x0006, 0), (0x0005, 1),
                                              (0xFF06, 1), (0x0106, 1)])
def test_original_selector_parser_checks_identity_and_status_before_callback(firmware, backend,
                                                                           response, expected):
    if backend == 'native' and not NativeHooks('auto').available:
        pytest.skip('optional native hook DLL has not been built on this host')
    raw = firmware.read_bytes()
    machine = CoreMachine(CPUModel('TI925T'), reset_state=ResetState(cpsr=0xD3),
                          native_hooks=backend)
    machine.memory.map(MemoryRegion(0x03C00000, 0x400000, 'original aliases', 'rwx', 0))
    machine.write(0x03C00000, raw[0x200000:])
    machine.memory.map(MemoryRegion(0x03000000, 0x200000, 'native request fixture', 'rw', 0))
    machine.memory.map(MemoryRegion(0x00100000, 0x1000, 'fixture stack and response', 'rw', 0))
    # Explicit pending-request fixture. No instruction, branch or return is
    # replaced. Stop at the actual callback entry to observe its native argument.
    machine.write(0x030806D8, struct.pack('<I', 0x03C1E0FB))
    machine.write(0x030806E2, b'\x06\0')
    packet = 0x00100100
    machine.write(packet, struct.pack('<HH', 0x02A8, response))
    # The two native release helpers clear only their own retained bits.
    power_base = struct.unpack_from('<I', raw, 0x20B4F4)[0]
    clock_flag = struct.unpack_from('<I', raw, 0x213B98)[0]
    machine.write(power_base + 0x11, b'\x28')
    machine.write(clock_flag, b'\x03')
    from unicorn import UC_HOOK_CODE

    def callback(uc, address, size, data):
        machine.pending = ('stop', 'original selector callback entered')
        uc.emu_stop()

    hook = machine.uc.hook_add(UC_HOOK_CODE, callback, begin=0x03C1E0FA, end=0x03C1E0FA)
    machine.cpu.set_reg(0, packet)
    machine.cpu.set_reg(13, 0x00100F00)
    machine.cpu.set_reg(14, 0x00100001)
    machine.cpu.branch(0x03C1A0C9)
    machine.cpu.run(500)
    assert machine.pending == ('stop', 'original selector callback entered')
    assert machine.cpu.reg(0) == expected
    assert machine.cpu.reg(1) == 0x03C1E0FB
    assert machine.read(0x030806E0, 4) == struct.pack('<HBB', response >> 8, response & 255, 1)
    assert machine.read(power_base + 0x11, 1) == b'\x20'
    assert machine.read(clock_flag, 1) == b'\x02'
    assert machine.read(0x03C00000, 0x400000) == raw[0x200000:]
    machine.uc.hook_del(hook)
