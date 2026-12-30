"""Enlarged JBlend allocation and release through the original native wrappers."""

import pytest

from ot756 import java_heap
from ot756.machine import ROM_BASE
from ot756.state import dispose
from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from test_ot756_machine import firmware  # noqa: F401
from test_ot756_rom_library import DESTINATION, SOURCE, controlled_library, enter  # noqa: F401
from unicorn import UC_HOOK_CODE


STACK = 0x53000
NATIVE_LAUNCH = 0x03B077E0
NATIVE_PARSER = 0x03B07754


def execute_to(machine, entry, target):
    def reached(uc, pc, width, data):
        machine.pending = ('stop', 'native Java boundary')
        uc.emu_stop()

    hook = machine.uc.hook_add(UC_HOOK_CODE, reached, begin=target, end=target)
    machine.cpu.set_reg(13, STACK)
    machine.cpu.branch(entry | 1)
    try:
        assert machine.run(1, quantum=100) == 'native Java boundary'
    finally:
        machine.uc.hook_del(hook)


@pytest.mark.parametrize('enabled', (False, True))
def test_launch_and_descriptor_parser_have_separate_native_requests(controlled_library, enabled):
    machine = controlled_library
    machine.set_large_java_heap(enabled)
    execute_to(machine, NATIVE_PARSER, java_heap.ALLOCATE)
    assert machine.cpu.reg(0) == 50000
    assert java_heap.cached(machine) == (0, 0)
    assert not machine.heap_requires_restart('large_java_heap')
    execute_to(machine, NATIVE_LAUNCH, 0x03B077E8 if enabled else java_heap.ALLOCATE)
    assert machine.heap_requires_restart('large_java_heap')
    assert not machine.heap_requires_restart('large_openwave_heap')
    if enabled:
        assert java_heap.cached(machine) == (java_heap.BASE, java_heap.SIZE)
        assert (machine.u32(STACK + 0xCC), machine.u32(STACK + 0xD0)) == (
            java_heap.SIZE, java_heap.BASE)
        assert java_heap.REGION in machine.memory.descriptors
        assert java_heap.END == ROM_BASE
    else:
        assert machine.cpu.reg(0) == java_heap.STOCK_SIZE
        assert java_heap.REGION not in machine.memory.descriptors


def test_native_release_and_save_state_keep_arena_ownership(controlled_library, tmp_path):
    machine = controlled_library
    machine.set_large_java_heap(True)
    execute_to(machine, NATIVE_LAUNCH, 0x03B077E8)
    machine.write(java_heap.END - 4, b'\xDE\xAD\xBE\xEF')
    with pytest.raises(ValueError, match='Close the Java application'):
        machine.set_large_java_heap(False)
    rom = machine.read(ROM_BASE, 4)
    archive = tmp_path / 'large.ppst'
    save_state(machine, archive)
    restored = load_state(machine, archive)
    try:
        assert restored.read(java_heap.END - 4, 8) == b'\xDE\xAD\xBE\xEF' + rom
        restored.cpu.set_reg(14, 0x03B07785)
        execute_to(restored, 0x03B19554, 0x03B07784)
        assert java_heap.cached(restored) == (0, 0)
        assert restored.heap_requires_restart('large_java_heap')
        restored.set_large_java_heap(False)
        assert java_heap.REGION not in restored.memory.descriptors
        assert restored.read(ROM_BASE, 4) == rom
        with pytest.raises(ValueError, match='configuration'):
            load_state(restored, archive)
        restored.set_large_java_heap(True)
        execute_to(restored, NATIVE_LAUNCH, 0x03B077E8)
        assert java_heap.cached(restored) == (java_heap.BASE, java_heap.SIZE)
    finally:
        dispose(restored)


def test_memory_import_requires_a_live_arena_and_stops_at_rom(controlled_library):
    machine = controlled_library
    machine.set_large_java_heap(True)
    end = java_heap.END
    site = enter(machine, 'copy8', destination=end - 8, source=SOURCE, count=8)
    with pytest.raises(Trap, match='ordinary RAM'):
        machine.rom_library.prepare(site, 2)

    execute_to(machine, NATIVE_LAUNCH, 0x03B077E8)
    site = enter(machine, 'copy8', destination=end - 8, source=SOURCE, count=8)
    machine.rom_library.apply(machine.rom_library.prepare(site, 2))
    site = enter(machine, 'copy8', destination=DESTINATION, source=end - 8, count=8)
    machine.rom_library.apply(machine.rom_library.prepare(site, 2))
    assert machine.read(DESTINATION, 8) == bytes(range(8))

    for destination, source in ((end - 7, SOURCE), (DESTINATION, end - 7)):
        site = enter(machine, 'copy8', destination=destination, source=source, count=8)
        with pytest.raises(Trap, match='ordinary RAM'):
            machine.rom_library.prepare(site, 2)
