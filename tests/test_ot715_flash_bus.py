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


def board(*, initial=None, writable_ranges=None, **options):
    core = CoreMachine(native_hooks=BACKEND)
    core.memory.map_shared(MemoryRegion(BASE, SIZE, 'NOR', 'rwx'))
    core.memory.map_alias(MemoryRegion(ALIAS, SIZE, 'NOR alias', 'rwx'), BASE)
    core.memory.map(MemoryRegion(CODE, 0x1000, 'instruction fixture', 'rwx'))
    baseline = initial or bytes([0xFF]) * SIZE
    flash = NorFlash(BASE, SIZE, initial=baseline, sector_size=0x1000,
                     writable_ranges=writable_ranges or ((BASE, BASE + SIZE),), **options)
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


def test_protected_virtual_array_loads_aliases_sync_and_status_do_not_change_nor():
    core,flash,bus = board(writable_ranges=((BASE,BASE+0x3000),),query_words={0x3000:0xBEEF})
    payload = b'\x34\x12'*128
    try:
        bus.install_array_overlay(BASE+0x3000,payload)
        for address in (BASE+0x3000,ALIAS+0x3000):
            instruction(core,bus,0xE1D010B0,address=address)
            assert core.cpu.reg(1) == 0x1234
            assert core.cpu.memory_read(address,2) == payload[:2]
        bus._sync(BASE,bytes(flash.data))
        assert core.read(BASE+0x3000,len(payload)) == core.read(ALIAS+0x3000,len(payload)) == payload
        assert bytes(flash.data) == b'\xff'*SIZE and not flash.dirty
        # Query/identification responses are physical, then ARRAY is restored.
        instruction(core,bus,0xE1C010B0,address=BASE+0xAAA,value=0x98)
        for address in (BASE+0x3000,ALIAS+0x3000):
            instruction(core,bus,0xE1D010B0,address=address)
            assert core.cpu.reg(1) == flash.read(BASE+0x3000,2) != 0x1234
        instruction(core,bus,0xE1C010B0,address=BASE,value=0xF0)
        program(core,bus,BASE+0x100,0xA1B2)
        instruction(core,bus,0xE1D010B0,address=ALIAS+0x3000)
        assert core.cpu.reg(1) == 0x1234 and flash.pending is not None
        flash.advance(2)
        assert core.read(BASE+0x3000,len(payload)) == payload
        assert flash.data[0x3000:0x3100] == b'\xff'*256
        assert flash.completed == 1
    finally: bus.close()


@pytest.mark.parametrize('alias',[False,True])
def test_native_store_to_protected_overlay_traps_and_restores_both_views(alias):
    core,flash,bus = board(writable_ranges=((BASE,BASE+0x3000),))
    try:
        payload = b'\x55\xaa'*16
        bus.install_array_overlay(BASE+0x3000,payload)
        with pytest.raises(Trap,match='virtual factory ARRAY'):
            instruction(core,bus,0xE1C010B0,address=(ALIAS if alias else BASE)+0x3000,value=0)
        assert core.read(BASE+0x3000,32) == core.read(ALIAS+0x3000,32) == payload
        assert bytes(flash.data) == b'\xff'*SIZE and not flash.dirty
    finally: bus.close()


@pytest.mark.parametrize('mutation',['type','address','bytes'])
def test_saved_array_overlay_must_match_typed_fresh_board_data(mutation):
    core,flash,bus = board(writable_ranges=((BASE,BASE+0x3000),))
    try:
        expected = ((BASE+0x3000,b'\x12\x34'),)
        bus.install_array_overlay(*expected[0])
        bus._array_overlays = {'type':list(expected),'address':((True,b'\x12\x34'),),
                              'bytes':((BASE+0x3000,b'\x12\x35'),)}[mutation]
        with pytest.raises(Trap,match='saved virtual ARRAY'): bus.validate_array_overlays(expected)
    finally: bus.close()


def test_identification_and_query_override_virtual_array_only_during_bus_mode():
    core,flash,bus = board(writable_ranges=((BASE+0x1000,BASE+0x3000),),
        manufacturer_id=0xC2,device_id=0xA5,query_words={0:0xBEEF})
    try:
        bus.install_array_overlay(BASE,b'\x34\x12\x78\x56')
        for command in ((BASE+0xAAA,0xAA),(BASE+0x554,0x55),(BASE+0xAAA,0x90)):
            instruction(core,bus,0xE1C010B0,address=command[0],value=command[1])
        for view in (BASE,ALIAS):
            instruction(core,bus,0xE1D010B0,address=view)
            assert core.cpu.reg(1) == 0xC2
        instruction(core,bus,0xE1C010B0,address=BASE+0xAAA,value=0xF0)
        instruction(core,bus,0xE1C010B0,address=BASE+0xAAA,value=0x98)
        instruction(core,bus,0xE1D010B0,address=ALIAS)
        assert core.cpu.reg(1) == 0xBEEF
        instruction(core,bus,0xE1C010B0,address=BASE+0xAAA,value=0xF0)
        instruction(core,bus,0xE1D010B0,address=ALIAS)
        assert core.cpu.reg(1) == 0x1234
        assert bytes(flash.data) == b'\xff'*SIZE and not flash.dirty
    finally: bus.close()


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


def test_device_time_only_status_loads_keep_aliases_uncommitted_until_deadline():
    core, flash, bus = board(busy_reads=None)
    program(core, bus, BASE + 0x100, 0x1234)
    values = []
    try:
        for n in range(12):
            address = (ALIAS if n & 1 else BASE) + 0x100
            instruction(core, bus, 0xE1D010B0, address=address)
            values.append(core.cpu.reg(1))
            assert flash.completed == 0 and flash.pending.reads_remaining is None
            assert core.read(BASE + 0x100, 2) == core.read(ALIAS + 0x100, 2) == b'\xff\xff'
        assert all((a ^ b) & 0x40 for a, b in zip(values, values[1:]))
        flash.advance(1)
        instruction(core, bus, 0xE1D010B0, address=ALIAS + 0x100)
        assert flash.pending is not None and flash.completed == 0
        flash.advance(1)
        # Autonomous completion updates both executable bus views before the
        # first result consumption, without retaining any status overlay.
        assert flash.pending is None and flash.completed == 1
        assert core.read(BASE + 0x100, 2) == core.read(ALIAS + 0x100, 2) == b'\x34\x12'
        instruction(core, bus, 0xE1D010B0, address=ALIAS + 0x100)
        assert core.cpu.reg(1) == 0x1234 and not bus._pending
    finally:
        bus.close()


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
    flash.state = 'QUERY'  # A device response, rather than an ordinary array load.
    def failed_read(address, width):
        raise ValueError('deliberate device failure')
    flash.read = failed_read
    with pytest.raises(Trap, match='ValueError: deliberate device failure'):
        instruction(core, bus, 0xE1D010B0, address=BASE)
    assert core.read(BASE, SIZE) == bytes([0xFF]) * SIZE


@pytest.mark.parametrize('view', [BASE, ALIAS])
@pytest.mark.parametrize('opcode,width', [(0xE5D01000, 1), (0xE1D010B0, 2), (0xE5901000, 4)])
def test_quiescent_array_loads_use_statically_validated_mapped_bytes(monkeypatch, view, opcode, width):
    baseline = bytearray([0xFF]) * SIZE
    baseline[0x100:0x104] = b'\x12\x34\x56\x78'
    core, flash, bus = board(initial=bytes(baseline))
    validated = []
    original_extent = flash._extent
    def extent(address, size):
        validated.append((address, size))
        return original_extent(address, size)
    def unexpected_read(*args):
        pytest.fail('Quiescent native array load should use synchronized mapped bytes')
    monkeypatch.setattr(flash, '_extent', extent)
    monkeypatch.setattr(flash, 'read', unexpected_read)
    monkeypatch.setattr(flash, 'array_read', unexpected_read)
    try:
        instruction(core, bus, opcode, address=view + 0x100)
        assert core.cpu.reg(1) == int.from_bytes(baseline[0x100:0x100 + width], 'little')
        # Native whole-span/width validation avoids the Python observer while
        # old helpers retain the complete per-read validation path.
        expected = [] if bus._read_gates[0].backend == 'native' else [(BASE + 0x100, width)]
        assert validated == expected
        assert flash.state == 'ARRAY' and flash.pending is None
        assert not bus._pending and not bus._restore_gate.active
        assert bus._callback_depth == 0 and core.pending is None
    finally:
        bus.close()


def test_read_gates_follow_direct_mode_and_pending_state_changes(monkeypatch):
    core, flash, bus = board(query_words={0: 0x0051}, busy_reads=2)
    calls = []
    original_read = flash.read

    def observed_read(address, width):
        calls.append((address, width))
        return original_read(address, width)

    monkeypatch.setattr(flash, 'read', observed_read)
    try:
        assert all(gate.active for gate in bus._read_gates)
        instruction(core, bus, 0xE1D010B0, address=ALIAS)
        assert core.cpu.reg(1) == 0xFFFF and not calls
        # State mutation by the device invalidates already translated loads;
        # QUERY still reaches the original identification response.
        flash.state = 'QUERY'
        assert not any(gate.active for gate in bus._read_gates)
        instruction(core, bus, 0xE1D010B0, address=ALIAS)
        assert core.cpu.reg(1) == 0x0051 and calls == [(BASE, 2)]
        flash.state = 'ARRAY'
        assert all(gate.active for gate in bus._read_gates)
        program(core, bus, BASE + 0x100, 0x1234)
        assert flash.pending is not None and not any(gate.active for gate in bus._read_gates)
        # A mode flag alone cannot authorize bypass while a transaction exists.
        flash.state = 'ARRAY'
        assert not any(gate.active for gate in bus._read_gates)
        instruction(core, bus, 0xE1D010B0, address=ALIAS + 0x100)
        assert flash.pending.reads_remaining == 1
        assert core.cpu.reg(1) != 0x1234 and calls[-1] == (BASE + 0x100, 2)
        flash.advance(2)
        assert flash.state == 'ARRAY' and flash.pending is None
        assert all(gate.active for gate in bus._read_gates)
        previous = len(calls)
        instruction(core, bus, 0xE1D010B0, address=ALIAS + 0x100)
        assert core.cpu.reg(1) == 0x1234 and len(calls) == previous
    finally:
        bus.close()


def test_array_reset_store_disarms_read_gates_until_overlay_restoration():
    core, flash, bus = board()
    try:
        core.memory.write_code(CODE, words(0xE1C010B0))  # STRH r1,[r0].
        core.cpu.set_reg(0, BASE)
        core.cpu.set_reg(1, 0xF0)
        core.cpu.branch(CODE)
        core.run(1, quantum=1)
        # The command keeps ARRAY mode but Unicorn still wrote the command to
        # mapped RAM. Queued overlay state prevents any clean-array bypass.
        assert flash.state == 'ARRAY' and flash.pending is None
        assert bus._pending and not any(gate.active for gate in bus._read_gates)
        assert core.read(BASE, 2) == b'\xf0\x00'
        bus.restore()
        assert not bus._pending and all(gate.active for gate in bus._read_gates)
        assert core.read(BASE, 2) == core.read(ALIAS, 2) == b'\xff\xff'
        instruction(core, bus, 0xE1D010B0, address=ALIAS)
        assert core.cpu.reg(1) == 0xFFFF
    finally:
        bus.close()


@pytest.mark.parametrize('offset,width,reason', [
    (0x100, 3, 'unsupported OT715 NOR access'),
    (0x100, 8, 'unsupported OT715 NOR access'),
    (0x100, True, 'unsupported OT715 NOR access'),
    (SIZE - 1, 2, 'crosses mapped view'),
    (-1, 1, 'crosses mapped view'),
])
def test_quiescent_fast_path_retains_extent_and_width_failures(offset, width, reason):
    core, flash, bus = board()
    try:
        # Direct callback isolates range/width diagnostics from Unicorn's own
        # instruction restrictions and unmapped-page handling.
        bus._read(core.uc, 0, ALIAS + offset, width, 0, bus.mappings[1])
        assert core.pending[0] == 'trap' and reason in core.pending[1]
        assert core.read(BASE, SIZE) == core.read(ALIAS, SIZE) == bytes([0xFF]) * SIZE
        assert flash.state == 'ARRAY' and flash.pending is None
        assert not bus._pending and bus._callback_depth == 0
    finally:
        bus.close()


@pytest.mark.parametrize('phase', ['UNLOCK1', 'PROGRAM', 'AUTOSELECT', 'QUERY', 'BUSY', 'overlay'])
def test_nonquiescent_reads_keep_device_response_path(monkeypatch, phase):
    core, flash, bus = board(manufacturer_id=0x1234, device_id=0x5678,
                              query_words={0: 0x0051}, busy_reads=2)
    if phase == 'BUSY':
        program(core, bus, BASE + 0x100, 0x1234)
    elif phase == 'overlay':
        bus._queue_restore(bus.mappings[0], BASE + 0x100, 2)
    else:
        flash.state = phase
    calls = []
    original_read = flash.read
    def observed_read(address, width):
        calls.append((address, width))
        return original_read(address, width)
    monkeypatch.setattr(flash, 'read', observed_read)
    try:
        address = BASE if phase in ('AUTOSELECT', 'QUERY') else BASE + 0x100
        # No intervening code hook may drain the deliberately queued overlay.
        bus._read(core.uc, 0, address, 2, 0, bus.mappings[0])
        assert calls == [(address, 2)] and core.pending is None
        assert bus._callback_depth == 0
        if phase == 'BUSY':
            assert flash.pending.reads_remaining == 1
    finally:
        bus.close()


def test_program_completion_returns_to_validated_array_path(monkeypatch):
    core, flash, bus = board(busy_reads=1)
    program(core, bus, ALIAS + 0x100, 0x1234)
    calls = []
    original_read = flash.read
    def observed_read(address, width):
        calls.append((address, width))
        return original_read(address, width)
    monkeypatch.setattr(flash, 'read', observed_read)
    try:
        instruction(core, bus, 0xE1D010B0, address=ALIAS + 0x100)
        assert flash.pending is not None and flash.pending.reads_remaining == 0
        instruction(core, bus, 0xE1D010B0, address=BASE + 0x100)
        assert core.cpu.reg(1) == 0x1234 and flash.completed == 1
        assert flash.state == 'ARRAY' and flash.pending is None
        assert len(calls) == 2
        instruction(core, bus, 0xE1D010B0, address=ALIAS + 0x100)
        assert core.cpu.reg(1) == 0x1234 and len(calls) == 2
        assert core.read(BASE + 0x100, 2) == core.read(ALIAS + 0x100, 2) == b'\x34\x12'
        assert not bus._pending
    finally:
        bus.close()


def test_quiescent_arm7_unaligned_load_keeps_corrected_device_reader(monkeypatch):
    baseline = bytearray([0xFF]) * SIZE
    baseline[0x100:0x104] = b'\x12\x34\x56\x78'
    core, flash, bus = board(initial=bytes(baseline))
    calls = []
    original_read = flash.read
    def observed_read(address, width):
        calls.append((address, width))
        return original_read(address, width)
    monkeypatch.setattr(flash, 'read', observed_read)
    try:
        instruction(core, bus, 0xE5901000, address=ALIAS + 0x101)
        assert core.cpu.unaligned_loads == 1 and core.cpu.reg(1) == 0x12785634
        assert calls == [(BASE + 0x100, 4)]
        assert core.read(BASE + 0x100, 4) == core.read(ALIAS + 0x100, 4) == b'\x12\x34\x56\x78'
        assert flash.state == 'ARRAY' and flash.pending is None and not bus._pending
    finally:
        bus.close()
