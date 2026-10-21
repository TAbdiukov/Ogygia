"""Batched guards verify all live bytes and retire pointers on mapping changes."""
from types import SimpleNamespace

import pytest
from unicorn import UcError

from phoneemu.machine import CoreMachine
from phoneemu.memory import MemoryRegion
from phoneemu.native_hooks import NativeHooks


@pytest.fixture(params=['python','native'])
def machine(request):
    if request.param == 'native' and not hasattr(NativeHooks('auto').library,
                                                'phoneemu_memory_first_mismatch'):
        pytest.skip('optional native byte-proof extension unavailable')
    core = CoreMachine(native_hooks=request.param)
    core.memory.map_shared(MemoryRegion(0x1000,0x2000,'live','rwx'))
    core.memory.map_alias(MemoryRegion(0x4000,0x1000,'alias','rwx'),0x2000)
    return core


def test_every_call_checks_live_guest_host_and_alias_bytes_without_caching_success(machine):
    machine.write(0x1800,b'abcdef')
    machine.write(0x2000,b'01234567')
    proofs = ((0x1800,b'abcdef'),(0x4000,b'01234567'))
    for address,value in ((0x1805,b'!'),(0x2007,b'!'),(0x4000,b'!')):
        assert machine.memory.first_mismatch(proofs) is None
        previous = machine.read(address,1)
        machine.write(address,value)
        assert machine.memory.first_mismatch(proofs) == (0x1800 if address == 0x1805 else 0x4000)
        machine.write(address,previous)
    machine.write(0x1000,bytes.fromhex('0010c0e5'))  # STRB r1,[r0].
    machine.cpu.set_reg(0,0x2004)
    machine.cpu.set_reg(1,ord('!'))
    machine.cpu.branch(0x1000)
    machine.cpu.run(1)
    assert machine.memory.first_mismatch(proofs) == 0x4000


def test_expected_bytes_content_and_first_mismatch_order_are_part_of_each_guard(machine):
    machine.write(0x2000,b'a\0b')
    assert machine.memory.first_mismatch(((0x2000,b'a\0b'),)) is None
    assert machine.memory.first_mismatch(((0x2000,b'a\0c'),)) == 0x2000
    machine.write(0x2002,b'c')
    assert machine.memory.first_mismatch(((0x2000,b'a\0c'),)) is None
    assert machine.memory.first_mismatch(((0x2000,b'a\0b'),)) == 0x2000
    assert machine.memory.first_mismatch(((0x2100,b'x'),(0x2000,b'a\0b'))) == 0x2100
    assert machine.memory.first_mismatch(()) is None


def test_unmap_and_replacement_cannot_reuse_retired_pointer_proofs(machine):
    machine.write(0x2000,b'live')
    proofs = ((0x2000,b'live'),)
    assert machine.memory.first_mismatch(proofs) is None
    machine.memory.unmap(0x1000)
    assert not machine.memory._byte_proofs
    with pytest.raises(UcError):
        machine.memory.first_mismatch(proofs)
    assert machine.memory.first_mismatch(((0x4000,b'live'),)) is None
    machine.memory.map_shared(MemoryRegion(0x1000,0x2000,'replacement','rw'))
    assert not machine.memory._byte_proofs
    machine.write(0x2000,b'new!')
    assert machine.memory.first_mismatch(proofs) == 0x2000
    assert machine.memory.first_mismatch(((0x2000,b'new!'),)) is None
    assert machine.memory.first_mismatch(((0x4000,b'live'),)) is None


def test_mmio_and_cross_mapping_spans_keep_original_read_callbacks(machine):
    calls = []
    device = SimpleNamespace(read=lambda address,width:calls.append((address,width)) or 7,
                             write=lambda *args:None)
    machine.map_device(0x6000,0x1000,device)
    for _ in range(3):
        assert machine.memory.first_mismatch(((0x6000,b'\7\0'),)) is None
    assert calls == [(0x6000,2)]*3
    assert not machine.memory._byte_proofs
    machine.memory.map(MemoryRegion(0x3000,0x1000,'neighbor','rw'))
    machine.write(0x2FFE,b'abcd')
    assert machine.memory.first_mismatch(((0x2FFE,b'abcd'),)) is None
    assert not machine.memory._byte_proofs


def test_custom_reader_is_observed_and_does_not_reuse_native_success(machine,monkeypatch):
    machine.write(0x2000,b'live')
    proofs = ((0x2000,b'live'),)
    assert machine.memory.first_mismatch(proofs) is None
    calls = []
    monkeypatch.setattr(machine.memory,'read',lambda address,width:calls.append((address,width)) or b'bad!')
    assert machine.memory.first_mismatch(proofs) == 0x2000
    assert calls == [(0x2000,4)]


@pytest.mark.parametrize('proofs',[((-1,b'a'),),((1 << 32,b'a'),),((0,b''),),
                                  ((0,bytearray(b'a')),),((0xFFFFFFFF,b'ab'),)])
def test_invalid_byte_proofs_never_reach_native_pointers(machine,proofs):
    with pytest.raises(ValueError):
        machine.memory.first_mismatch(proofs)


def test_mutable_rows_and_bytes_subclasses_cannot_redefine_retained_native_geometry(machine):
    class BytesWithLength(bytes):
        def __len__(self):
            return 1000
    for proofs in (([0x2000,b'a'],),((0x2000,BytesWithLength(b'a')),)):
        with pytest.raises(ValueError):
            machine.memory.first_mismatch(proofs)
    assert not machine.memory._byte_proofs
