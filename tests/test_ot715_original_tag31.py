"""Reconnect an original resource record; no synthetic tag31 data or code."""
import pytest

from ot715.factory_resources import (
    ALLOWED_FIELDS, COMPILED_ROOT, ERASED_RECORD, FactoryResourceFallback,
    HANDLE_TABLE, REDIRECT_PC, TAIL_LINK,
)
from ot715.task_resources import TASK_COPY_PC, TASK_RAW_DELTA
from phoneemu.errors import Trap
from phoneemu.memory import MemoryRegion
from test_ot715_factory_resources import abi, firmware, open_tag, assert_virtual_nor_views  # noqa: F401


def test_external_original_tag31_is_reached_by_native_linked_traversal(abi):
    assert 0x31 not in ALLOWED_FIELDS
    assert all(row['tag'] != 0x31 for row in abi.factory_fallback.records)
    last = abi.factory_fallback.records[-1]
    assert abi.u32(last['node']) == COMPILED_ROOT
    handle = open_tag(abi, 0x31)
    assert abi.u32(HANDLE_TABLE+16*handle+4) == COMPILED_ROOT+4
    assert abi.factory_fallback.redirects == 0
    assert_virtual_nor_views(abi)


def test_external_native_original_tag31_open_getter_length_and_copy(abi):
    handle = open_tag(abi, 0x31)
    assert abi.u32(HANDLE_TABLE + 16 * handle + 4) == COMPILED_ROOT + 4
    assert abi.u32(HANDLE_TABLE + 16 * handle + 8) == COMPILED_ROOT + 10
    assert abi.call(0x03C215BC, handle, 0x3100, 0x00100084) == 0
    pointer = abi.u32(0x00100084)
    assert pointer == COMPILED_ROOT + 14
    assert abi.call(0x03C21620, handle, 0x3100, 0x00100088) == 0
    assert abi.u32(0x00100088) == 6
    assert abi.read(pointer, 6) == b'   103'

    # Real copied wrapper: resource3100, source offset3, length2, original
    # destination030B430C. Native lookup and memcpy execute unchanged.
    for base, size in ((0x22000, 0x1000), (0x2D000, 0x3000)):
        abi.memory.map(MemoryRegion(base, size, 'fixture original copied code', 'rx'))
        abi.write(base, abi.firmware.data[base + TASK_RAW_DELTA:base + TASK_RAW_DELTA + size])
    abi.w32(0x00100FF0, 0x030B430C)
    abi.write(0x030B430B, b'\xa5\xff\xff\x5a')
    abi.call(TASK_COPY_PC, 0x3100, handle, 2, 3)
    assert abi.read(0x030B430B, 4) == b'\xa510\x5a'
    assert abi.factory_fallback.task_resources.copies == 0
    assert abi.factory_fallback.reads == abi.factory_fallback.length_reads == 0
    assert_virtual_nor_views(abi)


def test_external_original_cached_tag31_consumer_packs_original_digit_nibbles(abi):
    # Execute the exact LDRB/shift/store sequence identified in 03C8C35A.
    # Its caller's earlier serialization is outside this narrow test boundary.
    destination = 0x030B4400
    abi.write(0x030B430C, b'10')
    abi.write(destination, b'\xa5' * 10)
    abi.cpu.set_reg(2, 0x030B430C)
    abi.cpu.set_reg(4, destination)
    abi.cpu.set_reg(5, 0xF0)

    def packed(uc, address, size, data):
        abi.pending = ('stop', 'original_tag31_packed')
        uc.emu_stop()

    hook = abi._code_hook(packed, 0x03C8C3A8)
    try:
        abi.cpu.branch(0x03C8C38B)
        assert abi.run(1, quantum=1000) == 'original_tag31_packed'
    finally:
        abi.uc.hook_del(hook)
    assert abi.read(destination, 10) == b'\xa5' * 8 + b'\x15\xf0'
    assert abi.read(0x030B430C, 2) == b'10'
    assert_virtual_nor_views(abi)


@pytest.mark.parametrize('offset', [0,4,6,8,10,12,14,19])
def test_external_original_tag31_changed_live_record_rejects_before_use(abi,offset):
    location = COMPILED_ROOT+offset
    abi.write(location,bytes((abi.read(location,1)[0]^1,)))
    with pytest.raises(Trap,match='runtime guard'):
        abi.factory_fallback._validate_runtime()
    assert abi.factory_fallback.redirects == 0


def test_external_linked_directory_retains_original_tag32(abi):
    tag = 0x32
    assert tag not in ALLOWED_FIELDS
    handle = open_tag(abi,tag)
    original_base = abi.u32(HANDLE_TABLE+16*handle+4)
    assert 0x03A00000 <= original_base < 0x03FFE000
    assert abi.factory_fallback.redirects == 0
    assert_virtual_nor_views(abi)


def test_unmodeled_tag34_keeps_native_error_and_invalid_handle_sentinel(abi):
    assert 0x34 not in ALLOWED_FIELDS
    assert abi.call(0x03C213DC,0x34,0x00100080) == 0x10003420
    assert abi.read(0x00100080,2) == b'\x32\0'
    assert abi.factory_fallback.redirects == 0
    assert_virtual_nor_views(abi)


def test_external_original_directory_rejects_unknown_tag_without_output_or_redirect(abi):
    before = abi.read(0x00100080,2)
    assert abi.call(0x03C213DC,0xFFFF,0x00100080) != 0
    assert abi.read(0x00100080,2) == before
    assert abi.factory_fallback.redirects == 0
