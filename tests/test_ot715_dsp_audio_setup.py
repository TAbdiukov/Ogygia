"""Original two-word audio configuration is copied into a native DSP packet."""
import struct

import pytest
from unicorn import UC_HOOK_CODE

from phoneemu.cpu import CPUModel, ResetState
from phoneemu.machine import CoreMachine
from phoneemu.memory import MemoryRegion
from phoneemu.native_hooks import NativeHooks
from test_ot715_factory_resources import firmware  # noqa: F401


@pytest.mark.parametrize('backend', ['python', 'native'])
@pytest.mark.parametrize('setting', [0x8000, 0x8300, 0x8304])
def test_original_audio_setup_producer_copies_the_configuration_and_length(firmware, backend, setting):
    if backend == 'native' and not NativeHooks('auto').available:
        pytest.skip('optional native hook DLL has not been built on this host')
    raw = firmware.read_bytes()
    machine = CoreMachine(CPUModel('TI925T'), reset_state=ResetState(cpsr=0xD3),
                          native_hooks=backend)
    machine.memory.map(MemoryRegion(0x03C00000, 0x400000, 'original code', 'rwx', 0))
    machine.write(0x03C00000, raw[0x200000:])
    machine.memory.map(MemoryRegion(0x03000000, 0x100000, 'native configuration fixture', 'rw', 0))
    machine.memory.map(MemoryRegion(0x00100000, 0x1000, 'fixture stack', 'rw', 0))
    machine.write(0x0307EBF8, struct.pack('<HH', setting, 0))

    def published(uc, address, size, data):
        machine.pending = ('stop', 'native DSP packet publisher entered')
        uc.emu_stop()

    hook = machine.uc.hook_add(UC_HOOK_CODE, published, begin=0x03C413D0, end=0x03C413D0)
    machine.cpu.set_reg(0, 0x0307EBF8)
    machine.cpu.set_reg(13, 0x00100F00)
    machine.cpu.set_reg(14, 0x00100001)
    machine.cpu.branch(0x03C02A95)
    machine.cpu.run(100)
    assert machine.pending == ('stop', 'native DSP packet publisher entered')
    assert machine.cpu.reg(1) == 3
    assert machine.read(machine.cpu.reg(0), 6) == struct.pack('<HHH', 0x035E, setting, 0)
    assert machine.read(0x0307EBF8, 4) == struct.pack('<HH', setting, 0)
    assert machine.read(0x03C00000, 0x400000) == raw[0x200000:]
    machine.uc.hook_del(hook)


@pytest.mark.parametrize('backend', ['python', 'native'])
def test_original_signed_parameter_producer_keeps_native_packet_size_and_words(firmware, backend):
    if backend == 'native' and not NativeHooks('auto').available:
        pytest.skip('optional native hook DLL has not been built on this host')
    raw = firmware.read_bytes()
    machine = CoreMachine(CPUModel('TI925T'), reset_state=ResetState(cpsr=0xD3),
                          native_hooks=backend)
    machine.memory.map(MemoryRegion(0x03C00000, 0x400000, 'original code', 'rwx', 0))
    machine.write(0x03C00000, raw[0x200000:])
    machine.memory.map(MemoryRegion(0x03000000, 0x100000, 'parameter fixture', 'rw', 0))
    machine.memory.map(MemoryRegion(0x00100000, 0x1000, 'fixture stack', 'rw', 0))
    machine.write(0x0307EBA2, b'\x07')
    machine.cpu.set_reg(6, 0x03090000)  # Isolated zero row; calibration is provisional.
    machine.cpu.set_reg(7, 0x0307EB94)
    machine.cpu.set_reg(13, 0x00100F00)

    def published(uc, address, size, data):
        machine.pending = ('stop', 'signed parameter queued')
        uc.emu_stop()

    hook = machine.uc.hook_add(UC_HOOK_CODE, published, begin=0x03C413D0, end=0x03C413D0)
    machine.cpu.branch(0x03C052C3)
    machine.cpu.run(100)
    assert machine.pending == ('stop', 'signed parameter queued')
    assert machine.cpu.reg(1) == 2
    assert machine.read(machine.cpu.reg(0), 4) == struct.pack('<HH', 0x0243, 0xE100)
    assert machine.read(0x03C00000, 0x400000) == raw[0x200000:]
    machine.uc.hook_del(hook)
