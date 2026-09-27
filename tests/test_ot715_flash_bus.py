"""Original synthetic loads/stores test executable NOR command bus overlays."""
import json
import sys

import pytest
from unicorn import UC_HOOK_CODE

from phoneemu.errors import Trap
from phoneemu.machine import CoreMachine
from phoneemu.memory import MemoryRegion
from ot715.flash import NorFlash
from ot715.flash_bus import FlashBus
from test_pending_code_hooks import pending_backend  # noqa: F401

BASE, ALIAS, CODE, SIZE = 0x02000000, 0x03000000, 0x00100000, 0x4000
BACKEND = 'python'


@pytest.fixture(autouse=True)
def backend(pending_backend, monkeypatch):
    monkeypatch.setattr(sys.modules[__name__], 'BACKEND', pending_backend)


def words(*values):
    return b''.join(value.to_bytes(4, 'little') for value in values)


def board(*, initial=None, **options):
    core = CoreMachine(native_hooks=BACKEND)
    core.memory.map_shared(MemoryRegion(BASE, SIZE, 'NOR', 'rwx'))
    core.memory.map_alias(MemoryRegion(ALIAS, SIZE, 'NOR alias', 'rwx'), BASE)
    core.memory.map(MemoryRegion(CODE, 0x1000, 'instruction fixture', 'rwx'))
    baseline = initial or bytes([0xFF]) * SIZE
    flash = NorFlash(BASE, SIZE, initial=baseline, sector_size=0x1000,
                     writable_ranges=((BASE, BASE + SIZE),), **options)
    bus = FlashBus(core, flash, [(BASE, SIZE, BASE), (ALIAS, SIZE, BASE)])
    assert bus._restore_gate.backend == BACKEND
    assert core.memory._alias_flush_gate.backend == BACKEND
    return core, flash, bus


def instruction(core, bus, opcode, *, address, value=0, count=1):
    core.memory.write_code(CODE, words(opcode))
    core.cpu.set_reg(0, address)
    core.cpu.set_reg(1, value)
    core.cpu.branch(CODE)
    try:
        return core.run(1, quantum=count)
    finally:
        bus.restore()


def program(core, bus, target, value):
    for address, data in ((BASE + 0xAAA, 0xAA), (ALIAS + 0x554, 0x55),
                          (BASE + 0xAAA, 0xA0), (target, value)):
        instruction(core, bus, 0xE1C010B0, address=address, value=data)  # STRH r1,[r0].


def test_original_halfword_commands_restore_array_and_completion_updates_both_views():
    core, flash, bus = board()
    observed = []
    original_write = flash.write
    def write(address, width, value):
        observed.append((address, width, value))
        return original_write(address, width, value)
    flash.write = write
    program(core, bus, ALIAS + 0x100, 0x1234)
    assert observed == [(BASE + 0xAAA, 2, 0xAA), (BASE + 0x554, 2, 0x55),
                        (BASE + 0xAAA, 2, 0xA0), (BASE + 0x100, 2, 0x1234)]
    assert core.read(BASE, SIZE) == core.read(ALIAS, SIZE) == bytes([0xFF]) * SIZE
    assert flash.pending is not None
    flash.advance(2)
    assert core.read(BASE + 0x100, 2) == core.read(ALIAS + 0x100, 2) == b'\x34\x12'
    assert flash.completed == 1


def test_resource_probe_dispatch_never_intercepts_armed_or_pending_programming():
    core, flash, bus = board()
    consulted = []

    class Probe:
        def ignore_write(self, address, width, value):
            consulted.append((flash.state, flash.pending, address, width, value))
            return False

    core.resource_write_probe = Probe()
    try:
        program(core, bus, ALIAS + 0x100, 0x1234)
        # Only the initial unlock write was in unarmed ARRAY state.
        assert consulted == [('ARRAY', None, BASE + 0xAAA, 2, 0xAA)]
        assert flash.pending is not None and flash.state == 'BUSY'
        with pytest.raises(Trap, match='before completion'):
            instruction(core, bus, 0xE1C010B0, address=BASE + 0x100, value=0)
        assert len(consulted) == 1
        flash.advance(2)
        assert flash.completed == 1
        assert core.read(BASE + 0x100, 2) == core.read(ALIAS + 0x100, 2) == b'\x34\x12'
    finally:
        bus.close()


def test_ignored_array_probe_still_repairs_committed_bytes_in_all_views():
    core, flash, bus = board()

    class Probe:
        def ignore_write(self, address, width, value):
            # This test isolates bus restoration, not resource authorization.
            return (address, width, value) == (BASE + 0x100, 1, 0)

    core.resource_write_probe = Probe()
    try:
        instruction(core, bus, 0xE5C01000, address=ALIAS + 0x100, value=0)
        assert core.read(BASE + 0x100, 1) == core.read(ALIAS + 0x100, 1) == b'\xff'
        assert flash.array_read(BASE + 0x100, 1) == 0xFF
        assert not flash.dirty and flash.completed == 0 and flash.pending is None
        assert not bus._pending
    finally:
        bus.close()


def test_original_status_loads_consume_one_poll_per_transaction_and_do_not_persist_status():
    core, flash, bus = board(busy_reads=2)
    program(core, bus, BASE + 0x100, 0x1234)
    values = []
    for address in (BASE + 0x100, ALIAS + 0x100, BASE + 0x100):
        instruction(core, bus, 0xE1D010B0, address=address)  # LDRH r1,[r0].
        values.append(core.cpu.reg(1))
        assert core.read(BASE + 0x100, 2) == flash.data[0x100:0x102]
        assert core.read(ALIAS + 0x100, 2) == flash.data[0x100:0x102]
    assert values[0] ^ values[1] == 0x40
    assert values[2] == 0x1234 and flash.completed == 1


def test_command_store_repairs_before_branching_to_uncached_rom_instruction():
    baseline = bytearray([0xFF]) * SIZE
    baseline[:4] = words(0xE3A0702A)  # MOV r7,#42.
    core, flash, bus = board(initial=bytes(baseline))
    core.memory.write_code(CODE, words(0xE1C010B0, 0xE12FFF10))  # STRH; BX r0.
    core.cpu.set_reg(0, ALIAS)
    core.cpu.set_reg(1, 0xF0)
    core.cpu.branch(CODE)
    try:
        core.run(1, quantum=3)
    finally:
        bus.restore()
    assert core.cpu.reg(7) == 42
    assert core.read(BASE, 4) == core.read(ALIAS, 4) == words(0xE3A0702A)


def test_busy_status_overlay_is_removed_before_execution_enters_that_word():
    baseline = bytearray([0xFF]) * SIZE
    baseline[:4] = words(0xE3A0702A)
    core, flash, bus = board(initial=bytes(baseline))
    program(core, bus, BASE, 0x700A)
    core.memory.write_code(CODE, words(0xE1D010B0, 0xE12FFF10))  # LDRH; BX r0.
    core.cpu.set_reg(0, ALIAS)
    core.cpu.branch(CODE)
    try:
        core.run(1, quantum=3)
    finally:
        bus.restore()
    assert core.cpu.reg(1) != 0x702A
    assert core.cpu.reg(7) == 42
    assert flash.pending.reads_remaining == 3
    assert core.read(BASE, 4) == words(0xE3A0702A)


@pytest.mark.parametrize('thumb', [False, True])
def test_status_load_to_pc_repairs_array_at_its_actual_nonsequential_successor(thumb):
    baseline = bytearray([0xFF]) * SIZE
    baseline[0x200:0x204] = words((CODE + 0x100) | thumb)
    core, flash, bus = board(initial=bytes(baseline))
    program(core, bus, BASE + 0x200, 0x0100 | thumb)
    # Thumb POP{PC} / ARM LDR PC,[R0] both transfer directly from the overlay.
    core.memory.write_code(CODE, bytes.fromhex('00bd') if thumb else words(0xE590F000))
    # The first busy poll changes the target's low byte from 00 to C0.
    target = CODE + 0x1C0
    core.memory.write_code(target, bytes.fromhex('2a27') if thumb else words(0xE3A0702A))
    observed = []
    def successor(uc, address, size, data):
        observed.append((address, core.read(BASE + 0x200, 4),
                         core.read(ALIAS + 0x200, 4), bool(bus._pending)))
    hook = core.uc.hook_add(UC_HOOK_CODE, successor, begin=target, end=target)
    core.cpu.set_reg(0, ALIAS + 0x200)
    core.cpu.set_reg(13, ALIAS + 0x200)
    core.cpu.branch(CODE | thumb)
    try:
        core.run(1, quantum=2)
    finally:
        bus.restore()
        core.uc.hook_del(hook)
    assert observed == [(target, words((CODE + 0x100) | thumb), words((CODE + 0x100) | thumb), False)]
    assert core.cpu.reg(7) == 42 and core.cpu.reg(15) == target + (2 if thumb else 4)
    assert flash.pending.reads_remaining == 3


@pytest.mark.parametrize('opcode,width,value', [(0xE1C010B0, 2, 0x1234),
                                               (0xE5801000, 4, 0x12345678)])
def test_rejected_store_stops_with_diagnostic_and_finally_repairs_rom(opcode, width, value):
    core, flash, bus = board()
    with pytest.raises(Trap, match='OT715 NOR bus'):
        instruction(core, bus, opcode, address=BASE + 0x100, value=value)
    assert core.read(BASE, SIZE) == core.read(ALIAS, SIZE) == bytes([0xFF]) * SIZE
    assert not bus._pending


def test_restore_repairs_a_store_stopped_exactly_at_quantum_boundary():
    core, flash, bus = board()
    core.memory.write_code(CODE, words(0xE1C010B0))
    core.cpu.set_reg(0, BASE + 0xAAA)
    core.cpu.set_reg(1, 0xAA)
    core.cpu.branch(CODE)
    core.run(1, quantum=1)
    assert flash.state == 'UNLOCK1'
    assert core.read(BASE + 0xAAA, 2) == b'\xaa\x00'
    bus.restore()
    assert core.read(BASE + 0xAAA, 2) == core.read(ALIAS + 0xAAA, 2) == b'\xff\xff'


def test_arm7_corrected_unaligned_load_discards_native_reads_and_observes_one_flash_poll():
    core, flash, bus = board()
    program(core, bus, BASE + 0x100, 0x1234)
    instruction(core, bus, 0xE5901000, address=BASE + 0x101)  # Unaligned LDR r1,[r0].
    assert core.cpu.unaligned_loads == 1
    assert flash.pending.reads_remaining == 3
    expected_word = 0xFFFF_FFDF  # DQ7 set/DQ6 set/DQ5 clear, upper erased bytes.
    assert core.cpu.reg(1) == ((expected_word >> 8) | ((expected_word & 255) << 24))
    assert core.read(BASE + 0x100, 4) == b'\xff' * 4


def test_only_committed_program_data_is_persisted_and_loaded_into_mappings(tmp_path):
    path = tmp_path / 'phone.nor.json'
    core, flash, bus = board(path=path)
    program(core, bus, BASE + 0x100, 0x1234)
    flash.advance(2)
    assert flash.save()
    assert json.loads(path.read_text())['changes'] == [{'offset': 0x100, 'data': '3412'}]
    restored, resumed_flash, resumed_bus = board(path=path)
    assert restored.read(BASE + 0x100, 2) == restored.read(ALIAS + 0x100, 2) == b'\x34\x12'
    assert resumed_flash.read(BASE + 0x100, 2) == 0x1234


def test_device_exception_never_escapes_through_ctypes_callback():
    core, flash, bus = board()
    def failed_read(address, width):
        raise ValueError('deliberate device failure')
    flash.read = failed_read
    with pytest.raises(Trap, match='ValueError: deliberate device failure'):
        instruction(core, bus, 0xE1D010B0, address=BASE)
    assert core.read(BASE, SIZE) == bytes([0xFF]) * SIZE
