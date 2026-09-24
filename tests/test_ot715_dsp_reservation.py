"""Original TX capacity check, including the observed242-word failure.

These isolated native routines explain a boot diagnostic; they do not supply
packets, bypass allocation failure or establish a completed boot.
"""
import struct

import pytest
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE

from phoneemu.cpu import CPUModel, ResetState
from phoneemu.machine import CoreMachine
from phoneemu.memory import MemoryRegion
from phoneemu.native_hooks import NativeHooks
from test_ot715_factory_resources import firmware  # noqa: F401


@pytest.mark.parametrize('backend', ['python', 'native'])
@pytest.mark.parametrize('used,words,commands,error', [
    (0, 127, 3, 0),
    (125, 2, 1, 0),
    (125, 3, 1, 0x10003801),
    (0, 242, 2, 0x10003801),
])
def test_original_tx_reservation_enforces_remaining_capacity_without_mmio(
        firmware, backend, used, words, commands, error):
    if backend == 'native' and not NativeHooks('auto').available:
        pytest.skip('optional native hook DLL has not been built on this host')
    raw = firmware.read_bytes()
    machine = CoreMachine(CPUModel('TI925T'), reset_state=ResetState(cpsr=0xD3),
                          native_hooks=backend)
    machine.memory.map(MemoryRegion(0x5000, 0x1000, 'original copied allocator', 'rwx', 0))
    copied = raw[0x507188 + 0x5000:0x507188 + 0x6000]
    machine.write(0x5000, copied)
    machine.memory.map(MemoryRegion(0x03000000, 0x200000, 'native counters', 'rw', 0))
    machine.memory.map(MemoryRegion(0x00100000, 0x1000, 'fixture stack and output', 'rwx', 0))
    # Recover the addresses from the actual PC-relative literal pool.
    word_count, command_count, native_error, window = struct.unpack_from(
        '<4I', raw, 0x507188 + 0x5924)
    assert (word_count, command_count, native_error, window) == (
        0x03080904, 0x0307FC35, 0x10003801, 0x06003804)
    machine.write(word_count, bytes((used,)))
    machine.write(command_count, b'\x04')
    output, stack, returned = 0x00100080, 0x00100F00, 0x00100000
    machine.w32(output, 0xDEADBEEF)
    mmio = []

    def bus_access(uc, access, address, size, value, data):
        mmio.append((access, address, size, value))

    def stop(uc, address, size, data):
        machine.pending = ('stop', 'native allocator returned')
        uc.emu_stop()

    machine.uc.hook_add(UC_HOOK_MEM_READ | UC_HOOK_MEM_WRITE, bus_access,
                        begin=0x06000000, end=0x0600FFFF)
    machine.uc.hook_add(UC_HOOK_CODE, stop, begin=returned, end=returned)
    for register, value in ((0, words), (1, commands), (2, output),
                             (13, stack), (14, returned | 1)):
        machine.cpu.set_reg(register, value)
    machine.cpu.branch(0x5725)
    machine.cpu.run(100)
    assert machine.pending == ('stop', 'native allocator returned')
    assert machine.cpu.reg(0) == error
    assert machine.cpu.reg(13) == stack
    assert machine.read(word_count, 1) == bytes((used if error else used + words,))
    assert machine.read(command_count, 1) == bytes((4 if error else 4 + commands,))
    # The native error path still writes an out-of-window pointer; callers must
    # honor its error. For the observed242 request this is0600343C, not an MMIO read.
    expected_offset = used - words if error else used
    assert machine.u32(output) == (window + expected_offset * 4) & 0xFFFFFFFF
    assert not mmio
    assert machine.read(0x5000, 0x1000) == copied
