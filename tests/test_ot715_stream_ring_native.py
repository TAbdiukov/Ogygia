"""Independent original ring-helper behavior at data-copy and wrap boundaries."""
import struct

import pytest
from unicorn import UC_HOOK_CODE

from phoneemu.cpu import CPUModel, ResetState
from phoneemu.machine import CoreMachine
from phoneemu.memory import MemoryRegion
from test_ot715_factory_resources import firmware  # noqa: F401


@pytest.fixture
def ring_core(firmware):
    core = CoreMachine(CPUModel('TI925T'), reset_state=ResetState(cpsr=0xD3), native_hooks='python')
    core.load_image(firmware, format='raw', base=0x03A00000)
    core.map_image(permissions='rx')
    core.memory.map(MemoryRegion(0, 0x40000, 'original relocated helpers', 'rwx', 0))
    core.write(0, core.firmware.data[0x507188:0x547188])
    core.memory.map(MemoryRegion(0x03000000, 0x100000, 'isolated ring and globals', 'rw', 0))
    core.memory.map(MemoryRegion(0x00100000, 0x1000, 'isolated stack and stop', 'rwx', 0))

    def returned(uc, address, size, data):
        core.pending = ('stop', 'original ring helper returned')
        uc.emu_stop()

    core.uc.hook_add(UC_HOOK_CODE, returned, begin=0x00100000, end=0x00100000)
    yield core
    assert core.read(0x03A00000, len(core.firmware.data)) == core.firmware.data
    assert core.read(0, 0x40000) == core.firmware.data[0x507188:0x547188]


@pytest.mark.parametrize('read_cursor', [0, 490, 498], ids=['linear', 'exact-end', 'split'])
def test_original_copy_and_consume_preserves_payload_and_advances_exactly_fourteen(ring_core, read_cursor):
    core = ring_core
    descriptor, data, output = 0x03002000, 0x03010000, 0x03004002
    capacity, amount = 504, 28
    write_cursor = (read_cursor + amount) % capacity
    payload = bytes(index % 251 for index in range(capacity))
    core.write(data, payload)
    core.write(descriptor, struct.pack('<4HI', capacity, amount, read_cursor, write_cursor, data))
    core.write(output - 2, b'\xCC' * 18)
    core.cpu.set_reg(13, 0x00100FF0)
    core.cpu.set_reg(14, 0x00100001)
    for index, value in enumerate((descriptor, output, 14)):
        core.cpu.set_reg(index, value)
    core.cpu.branch(0x03CD835F)
    assert core.run(1, quantum=1000) == 'original ring helper returned'
    expected = bytes(payload[(read_cursor + index) % capacity] for index in range(14))
    assert core.read(output - 2, 18) == b'\xCC\xCC' + expected + b'\xCC\xCC'
    assert core.read(descriptor, 12) == struct.pack(
        '<4HI', capacity, amount - 14, (read_cursor + 14) % capacity, write_cursor, data)
    assert core.read(data, capacity) == payload
    assert core.cpu.reg(0) == 1 and core.cpu.reg(13) == 0x00100FF0


def test_original_short_ring_does_not_copy_or_advance_despite_wrapper_returning_one(ring_core):
    core = ring_core
    descriptor, data, output = 0x03002000, 0x03010000, 0x03004002
    original = struct.pack('<4HI', 504, 13, 490, 503, data)
    core.write(descriptor, original)
    core.write(data, b'\xAB' * 504)
    core.write(output, b'\xCC' * 14)
    core.cpu.set_reg(13, 0x00100FF0)
    core.cpu.set_reg(14, 0x00100001)
    for index, value in enumerate((descriptor, output, 14)):
        core.cpu.set_reg(index, value)
    core.cpu.branch(0x03CD835F)
    assert core.run(1, quantum=1000) == 'original ring helper returned'
    assert core.cpu.reg(0) == 1  # 835E discards both nested helper return values.
    assert core.read(descriptor, 12) == original
    assert core.read(output, 14) == b'\xCC' * 14
