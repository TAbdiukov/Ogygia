"""Guarded factory data HLE and original external resource ABI execution."""
from dataclasses import replace
import hashlib
import os
from pathlib import Path
from types import MappingProxyType

import pytest
from unicorn import UC_HOOK_CODE

from ot715.factory_resources import (
    ALLOWED_FIELDS, CLOCK_APPLY_PC, CLOCK_CLIENT_PCS, CLOCK_CHOOSER_PC,
    FactoryResourceFallback, SYNTHETIC_BASE, SYNTHETIC_SIZE,
    STREAM_OPAQUE_CALLERS, ERASED_TAIL_BASE,
)
from ot715.machine import OT715Machine
from ot715.profile import OT715Profile
from phoneemu.cpu import CPUModel, ResetState
from phoneemu.errors import Trap
from phoneemu.machine import CoreMachine
from phoneemu.memory import MemoryRegion


@pytest.fixture(scope='module')
def firmware():
    filename = os.environ.get('OT715_FIRMWARE')
    if not filename:
        pytest.skip('Set OT715_FIRMWARE to an external original OT-715 raw image')
    return Path(filename)


def test_factory_resource_compatibility_defaults_enabled_with_boolean_strict_override():
    assert OT715Profile().factory_resource_fallback is True
    assert OT715Profile(factory_resource_fallback=True).factory_resource_fallback is True
    assert OT715Profile(factory_resource_fallback=False).factory_resource_fallback is False
    for value in (1, 'true', None):
        with pytest.raises(ValueError, match='boolean'):
            OT715Profile(factory_resource_fallback=value)


@pytest.mark.parametrize('mutation', ['hash', 'payload-hash', 'size', 'tail', 'link',
                                     'metadata-kind', 'metadata-count'])
def test_external_factory_guard_rejects_changed_image_or_runtime_layout(firmware, tmp_path, mutation):
    machine = OT715Machine(firmware, native_hooks='python', output_dir=tmp_path,
                          profile=OT715Profile(factory_resource_fallback=False))
    if mutation in ('hash', 'payload-hash', 'size'):
        data = machine.firmware.data
        changed = data[:-1] if mutation == 'size' else bytes([data[0] ^ 1]) + data[1:]
        # A correct reported file hash must not authorize a different payload.
        machine.firmware = replace(machine.firmware, data=changed,
                                   file_data=data if mutation == 'payload-hash' else changed)
    else:
        address, changed = {
            'tail': (0x03FFE014, b'\x00'),
            'link': (0x03BEFF30, b'\x00\x00\x00\x00'),
            'metadata-kind': (0x03F0BFBE, b'\x00\x10'),
            'metadata-count': (0x03F0BFC0, b'\x00\x00'),
        }[mutation]
        # Host diagnostic mutation exercises live-map guards independently of
        # the original file hash. No external input file is rewritten.
        machine.write(address, changed)
    with pytest.raises((Trap, ValueError)):
        FactoryResourceFallback(machine)
    assert not any(region.base == SYNTHETIC_BASE for region in machine.memory.descriptors)


class ResourceAbiMachine(CoreMachine):
    """Test fixture supplies only RAM, return observation and mutex stand-ins."""

    def _code_hook(self, observer, pc):
        def guarded(uc, address, size, data):
            try:
                observer(uc, address, size, data)
            except Exception as error:
                self.pending = ('trap', str(error))
                uc.emu_stop()
        return self.uc.hook_add(UC_HOOK_CODE, guarded, begin=pc, end=pc)


@pytest.fixture
def abi(firmware):
    machine = ResourceAbiMachine(CPUModel('TI925T'),
        reset_state=ResetState(cpsr=0xD3), native_hooks='python')
    machine.load_image(firmware, format='raw', base=0x03A00000)
    machine.map_image(permissions='rx')
    machine.memory.map(MemoryRegion(0x03000000, 0x100000, 'fixture RAM', 'rw', 0))
    machine.memory.map(MemoryRegion(0x00100000, 0x1000, 'fixture stack/return', 'rwx', 0))
    machine.write(0x0308431C, b'\x01')
    machine.factory_fallback = FactoryResourceFallback(machine)

    def fixture_mutex(uc, address, size, data):
        # The isolated test has no initialized RTOS semaphore. Only its two
        # mutex boundaries are stubbed; open/getter/length instructions remain
        # the unmodified external firmware. Real-reset tests use the real RTOS.
        machine.cpu.return_call(0)

    for entry in (0x03C41620, 0x03C41630):
        machine._code_hook(fixture_mutex, entry)

    def returned(uc, address, size, data):
        machine.pending = ('stop', 'returned')
        uc.emu_stop()

    machine._code_hook(returned, 0x00100000)

    def call(entry, *arguments, quantum=10000):
        machine.cpu.set_reg(13, 0x00100FF0)
        machine.cpu.set_reg(14, 0x00100001)
        for register, value in enumerate(arguments):
            machine.cpu.set_reg(register, value)
        machine.cpu.branch(entry | 1)
        assert machine.run(1, quantum=quantum) == 'returned'
        assert machine.cpu.reg(13) == 0x00100FF0
        return machine.cpu.reg(0)

    machine.call = call
    yield machine
    machine.factory_fallback.close()


def open_tag(machine, tag):
    assert machine.call(0x03C213DC, tag, 0x00100080) == 0
    handle = int.from_bytes(machine.read(0x00100080, 2), 'little')
    assert 0 <= handle < 50
    assert int.from_bytes(machine.read(0x0308432C + handle * 16, 2), 'little') == tag
    return handle


def assert_virtual_nor_views(machine):
    """The native ARRAY includes virtual data; the external/NOR bytes do not."""
    raw = machine.firmware.data
    base, overlay = machine.factory_fallback.expected_factory_overlay()
    physical = bytes(machine.flash.data) if hasattr(machine,'flash') else raw
    expected = physical[:base-0x03A00000] + overlay
    assert machine.read(0x03A00000, len(raw)) == expected
    if hasattr(machine, 'flash'):
        cursor = 0
        for start,end in sorted(machine.flash.writable_ranges):
            first,last = start-machine.flash.base,end-machine.flash.base
            assert physical[cursor:first] == raw[cursor:first]
            cursor = last
        assert physical[cursor:] == raw[cursor:]
        assert physical[base-0x03A00000:] == raw[base-0x03A00000:]
        assert machine.read(0x03200000, 0x400000) == expected[0x200000:]
    assert machine.firmware.path.read_bytes() == raw


@pytest.fixture
def clock_abi(monkeypatch, request):
    """Use the board's baseline choice for isolated resource-ABI tests.

    This fixture has no clock-change peripherals. Change only the initial
    synthetic selection before constructing it, retaining both supplied rows
    and the original initializer's unchanged-selection instructions.
    """
    import ot715.factory_resources as resources

    fields = dict(resources.ALLOWED_FIELDS)
    fields[0x19] = MappingProxyType({**fields[0x19], 3: bytes(4)})
    monkeypatch.setattr(resources, 'ALLOWED_FIELDS', MappingProxyType(fields))
    return request.getfixturevalue('abi')


def test_external_native_tail_directory_needs_no_register_redirect(abi):
    assert abi.u32(0x03BEFF30) == SYNTHETIC_BASE
    handle = open_tag(abi, 0x10)
    row = next(row for row in abi.factory_fallback.records if row['tag'] == 0x10)
    assert abi.u32(0x0308432C+handle*16+4) == row['node']+4
    assert abi.factory_fallback.redirects == 0
    assert_virtual_nor_views(abi)


def test_external_native_open_getter_and_lengths_use_real_handles_and_typed_fields(abi):
    assert set(ALLOWED_FIELDS) == {0x10, 0x11, 0x12, 0x13, 0x14, 0x17, 0x19, 0x1A, 0x20, 0x21, 0x30}
    handles = []
    for tag, fields in ALLOWED_FIELDS.items():
        handle = open_tag(abi, tag)
        handles.append(handle)
        for index, expected in fields.items():
            identifier = (tag << 8) | index
            if tag in (0x20, 0x21):
                # The metadata proves extents. Calibration consumption still
                # requires the original RF initializer and native pointer cache.
                with pytest.raises(Trap, match='virtual RF'):
                    abi.call(0x03C215BC, handle, identifier, 0x00100084)
                assert abi.call(0x03C21620, handle, identifier, 0x00100088) == 0
                assert abi.u32(0x00100088) == len(expected)
                continue
            if identifier == 0x1707:
                with pytest.raises(Trap, match='admitted original IAL request'):
                    abi.call(0x03C215BC, handle, identifier, 0x00100084)
                assert abi.call(0x03C21620, handle, identifier, 0x00100088) == 0
                assert abi.u32(0x00100088) == len(expected)
                continue
            if identifier in (0x100E, 0x1117, 0x111E, 0x1161, 0x1163, 0x1169, 0x1309, 0x130A, 0x130C, 0x131E, 0x1401, 0x1700, 0x1702, 0x1703, 0x1704, 0x1705, 0x1706, 0x1708, 0x1709, 0x170C):
                with pytest.raises(Trap, match='exact native|bounded original ADC filter'):
                    abi.call(0x03C215BC, handle, identifier, 0x00100084)
                assert abi.call(0x03C21620, handle, identifier, 0x00100088) == 0
                assert abi.u32(0x00100088) == len(expected)
                continue
            if identifier == 0x3030:
                # This unknown byte is only exposed to the exact native copy.
                with pytest.raises(Trap, match='exact native constructor copy'):
                    abi.call(0x03C215BC, handle, identifier, 0x00100084)
                continue
            if tag == 0x13 and index in STREAM_OPAQUE_CALLERS:
                # These unknown values are only copied by the exact native
                # initializer. Their length metadata remains available.
                with pytest.raises(Trap, match='exact native initializer copy'):
                    abi.call(0x03C215BC, handle, identifier, 0x00100084)
                assert abi.call(0x03C21620, handle, identifier, 0x00100088) == 0
                assert abi.u32(0x00100088) == len(expected)
                continue
            assert abi.call(0x03C215BC, handle, identifier, 0x00100084) == 0
            pointer = abi.u32(0x00100084)
            assert abi.call(0x03C21620, handle, identifier, 0x00100088) == 0
            length = abi.u32(0x00100088)
            assert length == len(expected)
            assert SYNTHETIC_BASE <= pointer < pointer + length <= SYNTHETIC_BASE + SYNTHETIC_SIZE
            assert abi.read(pointer, length) == expected
            if identifier in (0x1300, 0x1901, 0x1A00):
                assert pointer % 4 == 0
    assert len(set(handles)) == len(handles)
    assert abi.factory_fallback.redirects == 0
    assert abi.factory_fallback.reads == (sum(map(len, ALLOWED_FIELDS.values())) - 22
        - len(STREAM_OPAQUE_CALLERS) - len(ALLOWED_FIELDS[0x20]) - len(ALLOWED_FIELDS[0x21]))
    assert abi.factory_fallback.length_reads == sum(map(len, ALLOWED_FIELDS.values())) - 1
    assert_virtual_nor_views(abi)


def initialize_clock(machine):
    """Run the original resource open/getters and unchanged-clock fast path."""
    unaligned_before = machine.cpu.unaligned_loads
    machine.call(0x03C023D4)
    assert machine.cpu.unaligned_loads == unaligned_before
    for index, global_address in ((0, 0x0307EB58), (2, 0x0307EB54), (3, 0x0307EB5C)):
        assert machine.u32(global_address) == machine.factory_fallback.clock_fields[index][0]
    assert machine.u32(0x0307EB60) == 0
    assert machine.u32(0x0307EB78) == machine.u32(0x0307EB7C) == 0


def test_external_original_clock_initialization_uses_aligned_bounded_resources(clock_abi):
    abi = clock_abi
    initialize_clock(abi)
    fallback = abi.factory_fallback
    handle = int.from_bytes(abi.read(0x0308465A, 2), 'little')
    assert int.from_bytes(abi.read(0x0308432C + handle * 16, 2), 'little') == 0x19
    assert fallback.clock_applications == 1
    assert {index: size for index, (_, size) in fallback.clock_fields.items()} == {
        0: 44, 1: 4, 2: 9, 3: 4,
    }
    assert fallback.clock_fields[0][0] % 2 == 0
    assert fallback.clock_fields[1][0] % 4 == 0
    for index, (pointer, length) in fallback.clock_fields.items():
        assert abi.call(0x03C215BC, handle, 0x1900 + index, 0x00100084) == 0
        assert abi.u32(0x00100084) == pointer
        assert abi.call(0x03C21620, handle, 0x1900 + index, 0x00100088) == 0
        assert abi.u32(0x00100088) == length
    assert_virtual_nor_views(abi)


@pytest.mark.parametrize('selector,current,current_class', [
    (2, 0, 0), (0x200, 0, 0), (0x20000, 0, 0), (0, 2, 0), (0, 0, 2),
])
def test_external_cached_clock_table_rejects_unprovided_transitions_before_mmio(
        clock_abi, selector, current, current_class):
    abi = clock_abi
    initialize_clock(abi)
    abi.write(0x0307EB7C, current.to_bytes(4, 'little'))
    abi.write(0x0307EB78, current_class.to_bytes(4, 'little'))
    before = abi.read(0x0307EB54, 0x2C)
    with pytest.raises(Trap, match='synthetic clock selector/transition unsupported'):
        abi.call(CLOCK_APPLY_PC, selector)
    assert abi.read(0x0307EB54, 0x2C) == before
    assert abi.factory_fallback.clock_applications == 1


@pytest.mark.parametrize('entry', CLOCK_CLIENT_PCS)
@pytest.mark.parametrize('client', [1, 7, 9, 15])
def test_external_cached_clock_client_mapping_rejects_out_of_bounds_indices(clock_abi, entry, client):
    abi = clock_abi
    initialize_clock(abi)
    before = abi.read(0x0307EB54, 0x2C)
    with pytest.raises(Trap, match=rf'synthetic clock client index {client} is unsupported'):
        abi.call(entry, client)
    assert abi.read(0x0307EB54, 0x2C) == before
    assert abi.factory_fallback.clock_client_lookups == 0


@pytest.mark.parametrize('address', [0x0307EB66, 0x0307EB6D])
def test_external_cached_clock_chooser_rejects_unprovided_active_class(clock_abi, address):
    abi = clock_abi
    initialize_clock(abi)
    abi.write(address, b'\x01')
    with pytest.raises(Trap, match='clock chooser references an unsupported'):
        abi.call(CLOCK_CHOOSER_PC)
    assert abi.factory_fallback.clock_choices == 0


def test_external_cached_clock_guard_rechecks_original_consumer_code(clock_abi):
    abi = clock_abi
    initialize_clock(abi)
    original = abi.read(CLOCK_APPLY_PC, 2)
    abi.write(CLOCK_APPLY_PC, bytes([original[0] ^ 1, original[1]]))
    with pytest.raises(Trap, match='synthetic clock runtime native-code guard failed'):
        abi.call(CLOCK_APPLY_PC, 0)
    assert abi.factory_fallback.clock_applications == 1


def test_external_existing_resource_uses_original_data_without_hle_interception(abi):
    handle = open_tag(abi, 0x70)
    assert abi.call(0x03C215BC, handle, 0x7000, 0x00100084) == 0
    pointer = abi.u32(0x00100084)
    assert abi.call(0x03C21620, handle, 0x7000, 0x00100088) == 0
    length = abi.u32(0x00100088)
    assert length == 2 and pointer == 0x03BFC036
    offset = pointer - 0x03A00000
    assert abi.read(pointer, length) == abi.firmware.data[offset:offset + length]
    assert abi.factory_fallback.redirects == 0
    assert abi.factory_fallback.reads == abi.factory_fallback.length_reads == 0


@pytest.mark.parametrize('tag,identifier', [(0x10, 0x1000), (0x11, 0x1102),
                                           (0x17, 0x1701), (0x1A, 0x1A01)])
@pytest.mark.parametrize('entry', [0x03C215BC, 0x03C21620], ids=['get-pointer', 'get-length'])
def test_external_unsupported_synthetic_id_stops_before_native_output_write(abi, tag, identifier, entry):
    handle = open_tag(abi, tag)
    abi.write(0x00100084, b'KEEP')
    with pytest.raises(Trap, match=rf'no typed value for resource {identifier:#06x}'):
        abi.call(entry, handle, identifier, 0x00100084)
    assert abi.read(0x00100084, 4) == b'KEEP'


@pytest.mark.parametrize('entry', [0x03C215BC, 0x03C21620], ids=['get-pointer', 'get-length'])
def test_external_changed_metadata_after_open_stops_before_native_output_write(abi, entry):
    handle = open_tag(abi, 0x10)
    # A writable NOR experiment could invalidate metadata after open. The
    # original descriptor still points at that table; it must be rechecked.
    abi.write(0x03F0BFE0, b'\x00\x00')
    abi.write(0x00100084, b'KEEP')
    with pytest.raises(Trap, match='runtime metadata changed for tag 0x10'):
        abi.call(entry, handle, 0x100F, 0x00100084)
    assert abi.read(0x00100084, 4) == b'KEEP'


def test_external_factory_region_rejects_guest_writes_and_execution(abi):
    region = next(region for region in abi.memory.descriptors
                  if region.base <= SYNTHETIC_BASE < region.base+region.size)
    assert region.permissions == 'rx'
    before = abi.read(SYNTHETIC_BASE, SYNTHETIC_SIZE)
    # Synthetic ARM fixture instruction STRB r1,[r0]; never firmware bytes.
    abi.write(0x00100100, (0xE5C01000).to_bytes(4, 'little'))
    abi.cpu.set_reg(0, SYNTHETIC_BASE)
    abi.cpu.set_reg(1, 0x5A)
    abi.cpu.branch(0x00100100)
    with pytest.raises(Trap):
        abi.run(1, quantum=1)
    assert abi.read(SYNTHETIC_BASE, SYNTHETIC_SIZE) == before
    abi.cpu.branch(SYNTHETIC_BASE | 1)
    with pytest.raises(Trap):
        abi.run(1, quantum=1)


def test_external_compatible_native_boot_passes_resource_gate_without_changing_nor(firmware, tmp_path):
    raw = firmware.read_bytes()
    original_hash = hashlib.sha256(raw).hexdigest()
    machine = OT715Machine(firmware, native_hooks='python', output_dir=tmp_path,
                          profile=OT715Profile(factory_resource_fallback=True))
    clock_entry = []

    def clock_initializing(uc, address, size, data):
        clock_entry.append(machine.cpu.unaligned_loads)

    def checkpoint(uc, address, size, data):
        # Native board and clock initialization consumed the typed fields.
        # Observe the original clock initializer's return; do not encode an
        # incidental unknown-device blocker as the required final boot outcome.
        machine.pending = ('stop', 'factory_bootstrap_checkpoint')
        uc.emu_stop()

    machine._code_hook(clock_initializing, 0x03C023D4)
    machine._code_hook(checkpoint, 0x03C02480)
    assert machine.run(2000, quantum=1000) == 'factory_bootstrap_checkpoint'
    assert machine.cpu.reg(15) == 0x03C02480
    assert machine.milestones['MILESTONE_OS_BOOTSTRAP']
    assert machine.factory_fallback.active
    assert machine.factory_fallback.redirects == 0
    assert machine.factory_fallback.reads > 0
    assert machine.factory_fallback.clock_applications == 1
    assert clock_entry == [machine.cpu.unaligned_loads]
    assert all(machine.factory_fallback.read_ids.get(f'0x{identifier:04x}', 0) > 0
               for identifier in range(0x1900, 0x1904))
    assert_virtual_nor_views(machine)
    assert bytes(machine.flash.data) == raw
    assert machine.read(ERASED_TAIL_BASE, 0x2000) == machine.factory_fallback.expected_factory_overlay()[1]
    assert hashlib.sha256(firmware.read_bytes()).hexdigest() == original_hash


def test_external_native_boot_unlocks_then_consumes_panel_resource_without_changing_nor(firmware, tmp_path):
    raw = firmware.read_bytes()
    unlocks = []

    def trace(category, event, **fields):
        if category == 'flash' and event == 'block_unlock':
            unlocks.append(fields)

    machine = OT715Machine(firmware, native_hooks='python', output_dir=tmp_path,
                          trace=trace, profile=OT715Profile(factory_resource_fallback=True))

    def checkpoint(uc, address, size, data):
        # Observe the real caller after 03C1A374 returned. No call, MMIO,
        # resource getter, flash sequence, or return value is stubbed.
        machine.pending = ('stop', 'native_panel_initialized')
        uc.emu_stop()

    machine._code_hook(checkpoint, 0x03C1C944)
    assert machine.run(2000, quantum=1000) == 'native_panel_initialized'
    assert machine.cpu.reg(0) == 0
    fallback = machine.factory_fallback
    panel, length = fallback.panel_field
    assert panel % 4 == 0 and length == 24
    assert fallback.read_ids['0x1a00'] == 1
    assert fallback.panel_initializations == fallback.panel_configurations == 1
    assert fallback.panel_curve_initializations == 1
    assert machine.u32(0x030005B4) == panel + 8
    assert machine.u32(0x0307DF5C) == panel + 10
    assert machine.read(0x0308074B, 1) == b'\x01'
    assert machine.milestones['MILESTONE_OS_BOOTSTRAP']
    assert [event['address'] for event in unlocks] == list(range(0x03A00000, 0x03AF0000, 0x10000))
    assert all(event['empty_lock_state_unchanged'] and event['geometry_known'] for event in unlocks)
    assert machine.flash.sector_sizes is None
    assert machine.flash.sector_regions == ((0x03A00000, 0x03AF0000, 0x10000),)
    assert not machine.flash.locked_sectors
    assert machine.flash.writable_ranges == ((0x03A00000, 0x03AF0000),)
    assert machine.flash.pending is None
    assert machine.flash.completed == machine.flash.failed == 0
    assert_virtual_nor_views(machine)
    assert firmware.read_bytes() == raw
