"""Reconnect an original resource record; no synthetic tag31 data or code."""
import pytest

from ot715.factory_resources import (
    ALLOWED_FIELDS, COMPILED_ROOT, ERASED_RECORD, FactoryResourceFallback,
    HANDLE_TABLE, REDIRECT_PC, TAIL_LINK,
)
from ot715.task_resources import TASK_COPY_PC, TASK_RAW_DELTA
from phoneemu.errors import Trap
from phoneemu.memory import MemoryRegion
from test_ot715_factory_resources import abi, firmware, open_tag  # noqa: F401


def prepare_redirect(machine, tag=0x31):
    machine.cpu.branch(REDIRECT_PC | 1)
    for register, value in ((0, TAIL_LINK + 4), (1, TAIL_LINK),
                            (2, ERASED_RECORD), (6, tag)):
        machine.cpu.set_reg(register, value)


def test_external_original_tag31_redirect_changes_only_next_pointer(abi):
    assert 0x31 not in ALLOWED_FIELDS
    assert all(record['tag'] != 0x31 for record in abi.factory_fallback.records)
    prepare_redirect(abi)
    expected = abi.cpu.snapshot()
    expected['registers'][2] = COMPILED_ROOT
    abi.factory_fallback._redirect(abi.uc, REDIRECT_PC, 2, None)
    assert abi.cpu.snapshot() == expected
    assert abi.factory_fallback.redirects == 1
    assert abi.factory_fallback.reads == abi.factory_fallback.length_reads == 0
    assert abi.read(0x03A00000, len(abi.firmware.data)) == abi.firmware.data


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
    assert abi.read(0x03A00000, len(abi.firmware.data)) == abi.firmware.data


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
    assert abi.read(0x03A00000, len(abi.firmware.data)) == abi.firmware.data


@pytest.mark.parametrize('offset', [0, 4, 6, 8, 10, 12, 14, 19],
                         ids=['next', 'tag', 'kind', 'count', 'first-index',
                              'end-index', 'first-payload', 'last-payload'])
@pytest.mark.parametrize('when', ['constructor', 'redirect'])
def test_external_original_tag31_rejects_changed_live_record(abi, offset, when):
    location = COMPILED_ROOT + offset
    abi.write(location, bytes((abi.read(location, 1)[0] ^ 1,)))
    if when == 'constructor':
        with pytest.raises(Trap, match='runtime guard'):
            FactoryResourceFallback(abi)
    else:
        prepare_redirect(abi)
        with pytest.raises(Trap, match='runtime guard'):
            abi.factory_fallback._redirect(abi.uc, REDIRECT_PC, 2, None)
        assert abi.cpu.reg(2) == ERASED_RECORD
        assert abi.factory_fallback.redirects == 0


@pytest.mark.parametrize('tag', [0x32, 0x34, 0xFFFF])
def test_external_original_tag31_does_not_expose_other_missing_tags(abi, tag):
    prepare_redirect(abi, tag)
    expected = abi.cpu.snapshot()
    abi.factory_fallback._redirect(abi.uc, REDIRECT_PC, 2, None)
    assert abi.cpu.snapshot() == expected
    assert abi.factory_fallback.redirects == 0
