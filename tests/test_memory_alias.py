"""Shared mappings exercise bytes, permissions and translated instructions."""
import pytest
import sys
from phoneemu.errors import Trap
from phoneemu.machine import CoreMachine
from phoneemu.memory import MemoryRegion
from test_pending_code_hooks import pending_backend  # noqa: F401

ROM, ALIAS, CODE = 0x10000, 0x20000, 0x30000
BACKEND = 'python'


@pytest.fixture(autouse=True)
def backend(pending_backend, monkeypatch):
    monkeypatch.setattr(sys.modules[__name__], 'BACKEND', pending_backend)


def words(*values):
    return b''.join(value.to_bytes(4, 'little') for value in values)


def machine():
    core = CoreMachine(native_hooks=BACKEND)
    core.memory.map_shared(MemoryRegion(ROM, 0x2000, 'shared ROM', 'rx'))
    core.memory.map_alias(MemoryRegion(ALIAS, 0x1000, 'writable alias', 'rwx'), ROM + 0x1000)
    assert core.memory._alias_flush_gate.backend == BACKEND
    return core


def test_aliases_share_host_and_guest_writes_with_source_offset():
    core = machine()
    core.write(ROM + 0x1000, b'first')
    assert core.read(ALIAS, 5) == b'first'
    core.write(ALIAS + 1, b'LAST')
    assert core.read(ROM + 0x1000, 5) == b'fLAST'
    core.memory.map(MemoryRegion(CODE, 0x1000, 'code', 'rx'))
    core.write(CODE, words(0xE5801000))  # STR r1,[r0].
    core.cpu.set_reg(0, ALIAS + 0x100)
    core.cpu.set_reg(1, 0x12345678)
    core.cpu.branch(CODE)
    core.run(1, quantum=1)
    assert core.read(ROM + 0x1100, 4) == words(0x12345678)
    assert core.read(ROM, 4) == bytes(4)


def test_alias_permissions_do_not_make_canonical_rom_guest_writable():
    core = machine()
    core.write(ALIAS, words(0xE5801000))
    core.cpu.set_reg(0, ROM)
    core.cpu.set_reg(1, 42)
    core.cpu.branch(ALIAS)
    with pytest.raises(Trap, match='WRITE_PROT'):
        core.run(1, quantum=1)


def test_host_code_install_invalidates_all_executable_aliases():
    core = machine()
    core.write(ALIAS, words(0xE3A02001))
    for address in (ALIAS, ROM + 0x1000):
        core.cpu.branch(address)
        core.run(1, quantum=1)
        assert core.cpu.reg(2) == 1
    core.memory.write_code(ALIAS, words(0xE3A02002))
    for address in (ROM + 0x1000, ALIAS):
        core.cpu.branch(address)
        core.run(1, quantum=1)
        assert core.cpu.reg(2) == 2


@pytest.mark.parametrize('thumb', [False, True])
def test_guest_alias_store_invalidates_code_translated_through_rom(thumb):
    core = machine()
    core.write(ALIAS, bytes.fromhex('0122fee7') if thumb else words(0xE3A02001))
    core.cpu.branch((ROM + 0x1000) | thumb)
    core.run(1, quantum=1)
    assert core.cpu.reg(2) == 1
    core.memory.map(MemoryRegion(CODE, 0x1000, 'writer', 'rx'))
    core.write(CODE, bytes.fromhex('01601847') if thumb else words(0xE5801000, 0xE12FFF13))
    core.cpu.set_reg(0, ALIAS)
    core.cpu.set_reg(1, 0xE7FE2202 if thumb else 0xE3A02002)
    core.cpu.set_reg(3, (ROM + 0x1000) | thumb)
    core.cpu.branch(CODE | thumb)
    core.run(1, quantum=3)
    assert core.cpu.reg(2) == 2


def test_remapping_alias_as_ram_leaves_rom_and_other_aliases_unchanged():
    core = machine()
    core.write(ALIAS, b'original')
    core.memory.map_alias(MemoryRegion(0, 0x1000, 'boot alias', 'rx'), ALIAS)
    assert core.read(0, 8) == b'original'
    core.memory.unmap(0)
    core.memory.map(MemoryRegion(0, 0x1000, 'runtime RAM', 'rwx', 0))
    core.write(0, b'runtime!')
    assert core.read(ALIAS, 8) == b'original'
    assert core.read(ROM + 0x1000, 8) == b'original'
    assert core.read(0, 8) == b'runtime!'
    assert next(r for r in core.memory.snapshot()['regions'] if r['base'] == ALIAS)['alias_source'] == ROM + 0x1000


@pytest.mark.parametrize('source,size,fill', [(ROM + 1, 0x1000, None),
    (ROM + 0x1000, 0x2000, None), (CODE, 0x1000, None), (ROM, 0x1000, 0)])
def test_invalid_aliases_do_not_change_existing_storage(source, size, fill):
    core = machine()
    with pytest.raises(ValueError):
        core.memory.map_alias(MemoryRegion(0, size, 'invalid', 'rw', fill), source)
    assert core.read(ROM, 4) == bytes(4)


def test_alias_bounds_keep_partial_page_guards():
    core = machine()
    core.memory.map_alias(MemoryRegion(CODE, 6, 'short alias', 'rwx'), ROM)
    core.write(ROM + 4, words(0xE3A02001))
    core.cpu.branch(CODE + 4)
    with pytest.raises(Trap, match='page padding'):
        core.run(1, quantum=1)


def test_alias_remains_valid_after_source_is_unmapped():
    core = machine()
    core.write(ALIAS, b'kept')
    core.memory.unmap(ROM)
    assert core.read(ALIAS, 4) == b'kept'
    core.write(ALIAS, words(0xE3A02007))
    core.cpu.branch(ALIAS)
    core.run(1, quantum=1)
    assert core.cpu.reg(2) == 7


def test_repeated_stores_through_both_writable_executable_aliases_keep_native_memory_valid():
    core = CoreMachine(native_hooks=BACKEND)
    core.memory.map_shared(MemoryRegion(ROM, 0x1000, 'shared code RAM', 'rwx'))
    core.memory.map_alias(MemoryRegion(ALIAS, 0x1000, 'shared code alias', 'rwx'), ROM)
    core.memory.map(MemoryRegion(CODE, 0x1000, 'writer', 'rx'))
    core.write(CODE, words(0xE1C010B0, 0xE1A00000))  # STRH; NOP boundary.
    for index in range(16):
        address = (ROM if index % 2 else ALIAS) + 0x100
        core.cpu.set_reg(0, address)
        core.cpu.set_reg(1, index)
        core.cpu.branch(CODE)
        core.run(1, quantum=2)
        expected = index.to_bytes(2, 'little')
        assert core.read(ROM + 0x100, 2) == core.read(ALIAS + 0x100, 2) == expected
