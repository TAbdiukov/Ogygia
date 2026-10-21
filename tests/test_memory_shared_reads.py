"""Host inspection reads the exact shared storage used by original instructions."""
from types import SimpleNamespace

import pytest
from unicorn import UcError

from phoneemu.machine import CoreMachine
from phoneemu.memory import MemoryRegion


def shared():
    machine = CoreMachine(native_hooks='python')
    machine.memory.map_shared(MemoryRegion(0x10000, 0x3000, 'shared', 'rwx'))
    machine.memory.map_alias(MemoryRegion(0x20000, 0x1000, 'alias', 'rwx'), 0x11000)
    return machine


def backend_reads(machine, monkeypatch):
    original, calls = machine.uc.mem_read, []
    def read(address, size):
        calls.append((address, size))
        return original(address, size)
    monkeypatch.setattr(machine.uc, 'mem_read', read)
    return original, calls


def test_shared_inspection_observes_live_host_alias_and_guest_stores(monkeypatch):
    machine = shared()
    original, calls = backend_reads(machine, monkeypatch)
    machine.write(0x11000, bytes.fromhex('01020304'))
    retained = machine.read(0x20000, 4)
    assert retained == bytes(original(0x11000, 4))
    machine.write(0x20000, bytes.fromhex('11223344'))
    assert machine.read(0x11000, 4) == bytes(original(0x20000, 4))
    machine.write(0x10000, bytes.fromhex('001080e5'))  # STR r1,[r0].
    machine.cpu.set_reg(0, 0x20000)
    machine.cpu.set_reg(1, 0x89abcdef)
    machine.cpu.branch(0x10000)
    machine.run(1, quantum=1)
    assert machine.read(0x11000, 4) == machine.read(0x20000, 4) == bytes.fromhex('efcdab89')
    assert retained == bytes.fromhex('01020304')  # A prior read remains immutable.
    assert calls == []


@pytest.mark.parametrize('offset,size', [(0, 0), (0, 0x3000), (0xfff, 8), (0x2fff, 1)])
def test_complete_shared_spans_match_backend_across_pages(monkeypatch, offset, size):
    machine = shared()
    machine.write(0x10000, bytes(range(256)) * 48)
    original, calls = backend_reads(machine, monkeypatch)
    assert machine.read(0x10000 + offset, size) == bytes(original(0x10000 + offset, size))
    assert calls == []


def test_remap_revokes_only_retired_span_and_preserves_live_alias(monkeypatch):
    machine = shared()
    machine.write(0x11000, b'kept')
    original, calls = backend_reads(machine, monkeypatch)
    machine.memory.unmap(0x10000)
    with pytest.raises(UcError):
        machine.read(0x11000, 4)
    assert calls == [(0x11000, 4)]
    assert machine.read(0x20000, 4) == b'kept'
    machine.memory.map(MemoryRegion(0x10000, 0x3000, 'ordinary', 'rwx'))
    machine.write(0x11000, b'new!')
    assert machine.read(0x11000, 4) == b'new!' and calls[-1] == (0x11000, 4)
    assert machine.read(0x20000, 4) == b'kept'
    machine.memory.unmap(0x10000)
    machine.memory.map_shared(MemoryRegion(0x10000, 0x3000, 'replacement', 'rwx'))
    machine.write(0x11000, b'live')
    calls.clear()
    assert machine.read(0x11000, 4) == b'live'
    assert calls == []


def test_cross_mapping_and_padding_reads_keep_backend_boundaries(monkeypatch):
    machine = shared()
    machine.memory.map(MemoryRegion(0x13000, 0x1000, 'neighbor', 'rw'))
    machine.write(0x12ffe, b'abcd')
    original, calls = backend_reads(machine, monkeypatch)
    assert machine.read(0x12ffe, 4) == b'abcd'
    assert calls == [(0x12ffe, 4)]
    machine.memory.map_alias(MemoryRegion(0x30000, 6, 'partial', 'rw'), 0x11000)
    calls.clear()
    assert machine.read(0x30004, 4) == bytes(original(0x30004, 4))
    assert calls == [(0x30004, 4)]
    with pytest.raises(UcError):
        machine.read(0x13fff, 2)


def test_mmio_host_reads_retain_every_original_callback(monkeypatch):
    machine = shared()
    accesses = []
    device = SimpleNamespace(read=lambda address, size:
        accesses.append((address, size)) or len(accesses), write=lambda *args: None)
    machine.map_device(0x40000, 0x1000, device)
    original, calls = backend_reads(machine, monkeypatch)
    assert machine.read(0x40000, 2) == b'\1\0'
    assert machine.read(0x40000, 2) == b'\2\0'
    assert calls == accesses == [(0x40000, 2), (0x40000, 2)]
