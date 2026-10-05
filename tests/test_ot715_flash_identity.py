"""Original NOR identity queries through the OT machine's executable bus."""

import pytest

from ot715.flash import NorFlash
from ot715.flash_identity import (POLICY, QUERY_WORDS, VIRTUAL_IDENTITY,
                                 validate_restored_identity)
from ot715.machine import OT715Machine
from ot715.profile import OT715Profile
from phoneemu.errors import Trap
from phoneemu.memory import MemoryRegion
from phoneemu.native_hooks import NativeHooks
from test_ot715_factory_resources import firmware  # noqa: F401


BASE = 0x03A00000
COPY_OFFSET = 0x507188
COPY_SIZE = 0x60000
RETURN = 0x00100000
OUTPUT = 0x00100200
STACK = 0x00100F00
CLOCKS = ((0x06002018, 0x108), (0x0600201C, 0x109))


@pytest.fixture(params=['python', 'native'])
def identity_machine(request, firmware, tmp_path):
    if request.param == 'native' and not NativeHooks('auto').available:
        pytest.skip('optional native hook DLL has not been built on this host')
    events = []

    def trace(category, event, **fields):
        if category == 'flash':
            events.append((event, fields))

    machine = OT715Machine(firmware, native_hooks=request.param,
                          output_dir=tmp_path, trace=trace)
    machine._remap_low_ram()
    raw = machine.firmware.data
    machine.write(0, raw[COPY_OFFSET:COPY_OFFSET + COPY_SIZE])
    machine.memory.map(MemoryRegion(RETURN, 0x1000, 'isolated identity caller', 'rwx', 0))
    # The isolated caller supplies the retained configuration that precedes
    # this routine in a real boot; original stores must restore both values.
    for address, value in CLOCKS:
        machine.devices.write(address, 2, value)
    machine.identity_test_events = events
    yield machine
    machine.flash_bus.close()


def call_identity(machine, entry):
    machine.write(OUTPUT, b'\xa5' * 32)
    machine.cpu.set_reg(0, OUTPUT)
    machine.cpu.set_reg(13, STACK)
    machine.cpu.set_reg(14, RETURN | 1)
    machine.cpu.branch(entry | 1)
    machine.identity_test_events.clear()

    def returned(uc, address, size, data):
        machine.pending = ('stop', 'original NOR identity returned')
        uc.emu_stop()

    hook = machine._code_hook(returned, RETURN)
    try:
        assert machine.run(2, quantum=1000) == 'original NOR identity returned'
    finally:
        machine.flash_bus.restore()
        machine.uc.hook_del(hook)
    assert machine.cpu.reg(13) == STACK
    assert machine.cpu.cpsr & 0x3F == 0x33


def assert_original_query_transaction(machine):
    writes = [(row['address'], row['width'], row['value'])
              for event, row in machine.identity_test_events if event == 'write']
    assert writes == [(BASE + 0xAAA, 2, 0x98), (BASE, 2, 0xFF),
                      (BASE + 0xAA, 2, 0x98), (BASE + 0x10A, 2, 0xFF)]
    reads = [(row['address'], row['width'], row['value'], row['flash_mode'])
             for event, row in machine.identity_test_events if event == 'identification']
    expected_offsets = (0, 2, *range(0x10A, 0x11A, 2))
    assert reads == [(BASE + offset, 2, QUERY_WORDS[offset], 'QUERY')
                     for offset in expected_offsets]
    assert machine.flash.state == 'ARRAY' and machine.flash.pending is None
    assert machine.flash.completed == machine.flash.failed == 0
    assert not machine.flash.dirty and not machine.flash_bus._pending
    assert machine.irq.gate_depth == 0
    for address, value in CLOCKS:
        assert machine.devices.read(address, 2) == value
    raw = machine.firmware.data
    assert bytes(machine.flash.data) == raw
    assert machine.read(BASE, len(raw)) == raw
    assert machine.read(0x03200000, 0x400000) == raw[0x200000:]
    # The native routine, its literal pool and the copied gate helpers are
    # unchanged. Ordinary low RAM globals may have native writes.
    for start, end in ((0x800C, 0x81F8), (0x2F018, 0x2F040)):
        assert machine.read(start, end - start) == raw[COPY_OFFSET + start:COPY_OFFSET + end]
    assert machine.flash.writable_ranges == ((BASE, 0x03AF0000),)
    assert machine.flash.sector_regions == ((BASE, 0x03AF0000, 0x10000),)


def test_external_original_query_emits_exact_virtual_bytes_and_repeats(identity_machine):
    machine = identity_machine
    assert VIRTUAL_IDENTITY == bytes.fromhex('9a09170500000031') + b'00000001'
    assert QUERY_WORDS == {0: 0x20, 2: 0xA0, 0x10A: 0x9A09, 0x10C: 0x1705,
                           0x10E: 0, 0x110: 0x0031, 0x112: 0x3030,
                           0x114: 0x3030, 0x116: 0x3030, 0x118: 0x3031}
    for _ in range(2):
        call_identity(machine, 0x800C)
        assert machine.read(OUTPUT, 32) == VIRTUAL_IDENTITY + b'\xa5' * 16
        assert_original_query_transaction(machine)


def test_external_original_interworking_consumer_copies_eight_bytes(identity_machine):
    machine = identity_machine
    # CF3F20 calls its unchanged Thumb/ARM veneer to low800C, then its native
    # memcpy. No host hook supplies the output or original success return.
    call_identity(machine, 0x03CF3F20)
    assert machine.read(OUTPUT, 32) == b'\x08' + VIRTUAL_IDENTITY[:8] + b'\xa5' * 23
    assert machine.cpu.reg(0) == 1
    assert_original_query_transaction(machine)


def test_external_virtual_query_keeps_unknown_offsets_and_widths_strict(firmware, tmp_path):
    machine = OT715Machine(firmware, native_hooks='python', output_dir=tmp_path)
    try:
        machine.flash.write(BASE + 0xAAA, 2, 0x98)
        with pytest.raises(Trap, match='not established/configured'):
            machine.flash.read(BASE + 4, 2)
        for address, width in ((BASE, 1), (BASE, 4), (BASE + 1, 2)):
            with pytest.raises(Trap, match='aligned halfword'):
                machine.flash.read(address, width)
        machine.flash.write(BASE, 2, 0xFF)
        assert bytes(machine.flash.data) == machine.firmware.data
        assert machine.flash.completed == machine.flash.failed == 0
    finally:
        machine.flash_bus.close()


@pytest.mark.parametrize('damage', ['words', 'policy', 'metadata'])
def test_external_restored_factory_identity_rejects_inconsistent_board_data(
        identity_machine, damage):
    machine = identity_machine
    validate_restored_identity(machine)
    assert machine.flash_identity['policy'] == POLICY
    if damage == 'words':
        machine.flash.query_words[0x10A] = 0x4F54
    elif damage == 'policy':
        machine.flash_identity['policy'] = 'obsolete-ascii'
    else:
        machine.flash_identity['identity'] = b'OT715EMU00000001'.hex()
    with pytest.raises(ValueError, match='virtual factory identity'):
        validate_restored_identity(machine)


def test_external_strict_machine_and_standalone_nor_keep_unknown_identity(firmware, tmp_path):
    machine = OT715Machine(firmware, native_hooks='python', output_dir=tmp_path,
                          profile=OT715Profile(factory_resource_fallback=False))
    try:
        for flash in (machine.flash, NorFlash(BASE, 0x1000)):
            assert not flash.query_words
            assert flash.manufacturer_id is None and flash.device_id is None
            flash.write(BASE + 0xAAA, 2, 0x98)
            with pytest.raises(Trap, match='QUERY word.*not established/configured'):
                flash.read(BASE, 2)
            flash.write(BASE, 2, 0xFF)
            assert flash.state == 'ARRAY'
            assert flash.completed == flash.failed == 0
    finally:
        machine.flash_bus.close()
