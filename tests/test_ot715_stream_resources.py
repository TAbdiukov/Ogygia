"""Original stream initializer, disabled options and opaque consumer boundaries."""
import struct

import pytest

from ot715.factory_resources import (
    ALLOWED_FIELDS, STREAM_CACHE, STREAM_CACHE_BYTES, STREAM_INIT_PC,
    STREAM_OPAQUE_CALLERS, STREAM_OPAQUE_PCS, STREAM_RESOURCE_FIELDS,
)
from phoneemu.errors import Trap
from test_ot715_factory_resources import assert_virtual_nor_views
from test_ot715_factory_resources import abi, firmware, open_tag  # noqa: F401


def initialize(machine):
    machine.write(STREAM_CACHE, b'\xff' * len(STREAM_CACHE_BYTES))
    machine.call(STREAM_INIT_PC)
    assert machine.read(STREAM_CACHE, len(STREAM_CACHE_BYTES)) == STREAM_CACHE_BYTES
    assert machine.factory_fallback.stream_initializations == 1


def test_native_initializer_opens_copies_checks_and_closes_all_seven_resources(abi):
    assert dict(STREAM_RESOURCE_FIELDS) == {
        0x0E: b'\0', 0x0F: b'\0', 0x10: bytes(2), 0x11: b'\x84\0',
        0x12: bytes(2), 0x13: bytes(2), 0x14: bytes(2),
    }
    initialize(abi)
    assert all(abi.factory_fallback.read_ids[f'0x{0x1300 + index:04x}'] == 1
               for index in STREAM_RESOURCE_FIELDS)
    assert abi.read(0x0308432C + 12, 1) == b'\0'  # Original handle close.
    assert abi.cpu.unaligned_loads == 0
    assert_virtual_nor_views(abi)


def test_original_cached_flag_exports_return_disabled_values(abi):
    initialize(abi)
    for entry in (0x03C2810A, 0x03C28114):
        abi.write(0x00100084, b'\xff')
        assert abi.call(entry, 0x00100084) == 0
        assert abi.read(0x00100084, 1) == b'\0'


def test_zero_optional_ring_flag_uses_native_reset_return(abi):
    initialize(abi)
    # 276BA resets the mandatory descriptor, then skips the optional ring.
    # An invalid optional pointer ensures this is the real zero-flag branch.
    descriptor = 0x03090000
    abi.w32(0x0308512C, descriptor)
    abi.w32(0x03085130, 0xDEAD0000)
    abi.write(descriptor, b'\xff' * 32)
    abi.call(0x03C276BA)
    assert abi.read(descriptor, 8) == bytes(8)
    assert abi.read(descriptor + 15, 1) == b'\0'


def test_zero_second_pass_flag_takes_native_single_pass_branch(abi):
    initialize(abi)
    observed = []
    def reached(uc, address, size, data):
        observed.append(address)
        abi.pending = ('stop', 'native_second_pass_branch')
        uc.emu_stop()
    hooks = [abi._code_hook(reached, pc) for pc in (0x03C272D4, 0x03C27314)]
    try:
        abi.cpu.branch(0x03C272CB)
        assert abi.run(1, quantum=100) == 'native_second_pass_branch'
    finally:
        for hook in hooks:
            abi.uc.hook_del(hook)
    assert observed == [0x03C27314]


@pytest.mark.parametrize('pc', STREAM_OPAQUE_PCS)
def test_opaque_processing_values_stop_before_native_consumption(abi, pc):
    initialize(abi)
    before = abi.read(STREAM_CACHE, len(STREAM_CACHE_BYTES))
    with pytest.raises(Trap, match='opaque stream resource'):
        abi.call(pc, 0xDEAD0000)
    assert abi.read(STREAM_CACHE, len(STREAM_CACHE_BYTES)) == before


@pytest.mark.parametrize('offset', range(len(STREAM_CACHE_BYTES)))
def test_changed_cached_policy_stops_before_original_export(abi, offset):
    initialize(abi)
    abi.write(STREAM_CACHE + offset, bytes((STREAM_CACHE_BYTES[offset] ^ 1,)))
    with pytest.raises(Trap, match='cached policy changed'):
        abi.call(0x03C28114, 0x00100084)


@pytest.mark.parametrize('address', [STREAM_INIT_PC + 0x26, 0x03C278CC,
                                    0x03C2791C, 0x03C27D28, 0x03C28068,
                                    0x03C0AC94, 0x03C09F3A])
def test_changed_code_or_literal_stops_before_native_lookup(abi, address):
    handle = open_tag(abi, 0x13)
    abi.write(address, bytes((abi.read(address, 1)[0] ^ 1,)))
    with pytest.raises(Trap, match='stream resource native-code guard'):
        abi.call(0x03C215BC, handle, 0x130E, 0x00100084)


def test_changed_field_payload_stops_original_initializer(abi):
    handle = open_tag(abi, 0x13)
    assert abi.call(0x03C215BC, handle, 0x1311, 0x00100084) == 0
    abi.write(abi.u32(0x00100084), struct.pack('<H', 133))
    with pytest.raises(Trap, match='stream resource record differs'):
        abi.call(STREAM_INIT_PC)


@pytest.mark.parametrize('index', STREAM_OPAQUE_CALLERS)
def test_opaque_fields_reject_new_callers_but_keep_original_length_metadata(abi, index):
    handle = open_tag(abi, 0x13)
    identifier = 0x1300 + index
    with pytest.raises(Trap, match='exact native initializer copy'):
        abi.call(0x03C215BC, handle, identifier, 0x00100084)
    assert abi.call(0x03C21620, handle, identifier, 0x00100088) == 0
    assert abi.u32(0x00100088) == 2


@pytest.mark.parametrize('change', ['output', 'saved_handle'])
def test_native_opaque_copy_rejects_changed_stack_context(abi, change):
    def change_output(uc, address, size, data):
        if change == 'output':
            abi.cpu.set_reg(2, 0x00100084)
        else:
            abi.write(abi.cpu.reg(13), b'\x31\0')
    hook = abi._code_hook(change_output, 0x03C27844)
    try:
        with pytest.raises(Trap, match='exact native initializer copy and stack output'):
            abi.call(STREAM_INIT_PC)
    finally:
        abi.uc.hook_del(hook)


def test_native_record_accumulator_accepts_132_records_and_rejects_133rd(abi):
    initialize(abi)
    output, parallel, packet, flag = 0x03090000, 0x03091000, 0x03092000, 0x03092100
    capacity = int.from_bytes(ALLOWED_FIELDS[0x13][0x11], 'little')
    abi.write(output, b'\xee' * 0x650)
    abi.write(parallel, b'\xee' * 0x130)
    abi.call(0x03C0AC64, output, parallel, capacity)
    record = bytes(range(12))
    abi.write(packet, b'\x93\0\0\0' + record + b'\x34\x12')
    for _ in range(capacity):
        assert abi.call(0x03C0AC7E, packet, flag) == 0
    assert abi.read(output + 4, 12 * capacity) == record * capacity
    assert abi.read(output + 4 + 12 * capacity, 0x63E - 4 - 12 * capacity) == b'\xee' * 10
    assert abi.read(parallel, 2 * capacity) == b'\x34\x12' * capacity
    assert abi.read(parallel + 2 * capacity, 0x112 - 2 * capacity) == b'\xee' * 10

    observed = []
    def report(uc, address, size, data):
        observed.append((abi.cpu.reg(0), abi.cpu.reg(1)))
        abi.pending = ('stop', 'native_capacity_report')
        uc.emu_stop()
    hook = abi._code_hook(report, 0x03C41400)
    try:
        abi.cpu.set_reg(0, packet)
        abi.cpu.set_reg(1, flag)
        abi.cpu.branch(0x03C0AC7F)
        assert abi.run(1, quantum=1000) == 'native_capacity_report'
    finally:
        abi.uc.hook_del(hook)
    assert observed == [(0x10005000, 0)]
    assert abi.read(output + 4 + 12 * capacity, 10) == b'\xee' * 10
