"""Original radio resource ownership; isolated ABI, not a full RF boot claim."""
import struct

import pytest

from ot715.factory_resources import (COMPILED_ROOT, ERASED_RECORD, RADIO_METADATA_JOIN_PC,
                                    RADIO_ORIGINAL_RECORD, SYNTHETIC_BASE, TAIL_LINK)
from phoneemu.errors import Trap
from phoneemu.memory import MemoryRegion
from test_ot715_factory_resources import abi, firmware, open_tag  # noqa: F401


def test_original_radio22_joins_rom_metadata_and_keeps_payload_and_native_release(abi):
    before = abi.read(0x03A00000, len(abi.firmware.data))
    handle = open_tag(abi, 0x22)
    assert abi.read(0x0308432C + handle * 16, 16) == bytes.fromhex(
        '220000006c31af037ec1f00301000000')
    for identifier, pointer, expected in (
            (0x2200, 0x03AF3170, b'\7'),
            (0x2201, 0x03AF3171, b'\xff' * 16),
            (0x2202, 0x03AF3181, b'\xff' * 16 + b'\0')):
        assert abi.call(0x03C215BC, handle, identifier, 0x00100084) == 0
        assert abi.u32(0x00100084) == pointer
        assert abi.call(0x03C21620, handle, identifier, 0x00100088) == 0
        assert abi.u32(0x00100088) == len(expected)
        assert abi.read(pointer, len(expected)) == expected
    for entry in (0x03C215BC, 0x03C21620):
        abi.w32(0x00100084, 0xDEADBEEF)
        assert abi.call(entry, handle, 0x2203, 0x00100084) == 0x10003420
        assert abi.u32(0x00100084) == 0xDEADBEEF
    assert abi.call(0x03C2155A, handle) == 0
    assert abi.read(0x0308432C + handle * 16, 16)[:14] == bytes(14)
    assert abi.call(0x03C2155A, handle) == 0x10003420
    assert abi.read(0x03A00000, len(abi.firmware.data)) == before


def pending_metadata_join(abi):
    abi.cpu.branch(RADIO_METADATA_JOIN_PC | 1)
    abi.cpu.set_reg(13, 0x00100FC0)
    abi.w32(0x00100FC4, RADIO_ORIGINAL_RECORD + 4)
    for register, value in ((0, TAIL_LINK + 4), (2, ERASED_RECORD), (6, 0x22), (7, 0)):
        abi.cpu.set_reg(register, value)


def test_radio22_metadata_join_changes_only_native_next_pointer(abi):
    pending_metadata_join(abi)
    before = abi.cpu.snapshot()
    memory = abi.read(0x03000000, 0x100000), abi.read(0x00100000, 0x1000)
    abi.factory_fallback._radio_metadata_join(abi.uc, RADIO_METADATA_JOIN_PC, 2, None)
    before['registers'][2] = COMPILED_ROOT
    assert abi.cpu.snapshot() == before
    assert memory == (abi.read(0x03000000, 0x100000), abi.read(0x00100000, 0x1000))


@pytest.mark.parametrize('mutation', ['owner', 'predecessor', 'indices', 'pc', 'code', 'payload', 'metadata'])
def test_radio22_metadata_join_rejects_wrong_original_owner_or_provenance(abi, mutation):
    pending_metadata_join(abi)
    if mutation == 'owner':
        abi.w32(0x00100FC4, RADIO_ORIGINAL_RECORD + 8)
    elif mutation == 'predecessor':
        abi.cpu.set_reg(0, TAIL_LINK)
    elif mutation == 'indices':
        abi.cpu.set_reg(7, 0x03F0C17E)
    elif mutation == 'pc':
        abi.cpu.branch(RADIO_METADATA_JOIN_PC + 3)
    else:
        address = {'code': RADIO_METADATA_JOIN_PC, 'payload': RADIO_ORIGINAL_RECORD + 8,
                   'metadata': 0x03F0C17C}[mutation]
        abi.write(address, bytes((abi.read(address, 1)[0] ^ 1,)))
    before = abi.cpu.snapshot(), abi.read(0x03000000, 0x100000)
    with pytest.raises(Trap, match='native|runtime guard|original radio22'):
        abi.factory_fallback._radio_metadata_join(abi.uc, RADIO_METADATA_JOIN_PC, 2, None)
    assert before == (abi.cpu.snapshot(), abi.read(0x03000000, 0x100000))


@pytest.mark.parametrize('address', [RADIO_METADATA_JOIN_PC, RADIO_ORIGINAL_RECORD + 8,
                                   0x03F0C17C])
def test_radio22_join_rejects_jointly_changed_saved_data_and_expected_proofs(abi, address):
    pending_metadata_join(abi)
    abi.write(address, bytes((abi.read(address, 1)[0] ^ 1,)))
    fallback = abi.factory_fallback
    # Model an archive changing its guest bytes and derived expected bytes
    # together. The immutable external firmware remains unchanged.
    fallback._runtime_guards = [(start, abi.read(start, len(expected)))
                                for start, expected in fallback._runtime_guards]
    before = abi.cpu.snapshot(), abi.read(0x03000000, 0x100000)
    with pytest.raises(Trap, match='original radio22'):
        fallback.validate_radio_original()
    with pytest.raises(Trap, match='original radio22'):
        fallback._radio_metadata_join(abi.uc, RADIO_METADATA_JOIN_PC, 2, None)
    assert before == (abi.cpu.snapshot(), abi.read(0x03000000, 0x100000))


@pytest.mark.parametrize('register,value', [(2, 0x03AF3168), (6, 0x21), (6, 0x31)])
def test_radio22_metadata_join_ignores_other_original_directory_walks(abi, register, value):
    pending_metadata_join(abi)
    abi.cpu.set_reg(register, value)
    before = abi.cpu.snapshot()
    abi.factory_fallback._radio_metadata_join(abi.uc, RADIO_METADATA_JOIN_PC, 2, None)
    assert abi.cpu.snapshot() == before


def test_original_three_radio_opens_and_releases_are_balanced_across_reinitialization(abi):
    abi.memory.map(MemoryRegion(0, 0x60000, 'original copied-code fixture', 'rwx', 0))
    abi.write(0, abi.firmware.data[0x507188:0x567188])
    for _ in range(3):
        assert abi.call(0x16F2E) == 0
        handles = struct.unpack('<3H', abi.read(0x030986B4, 6))
        assert len(set(handles)) == 3 and all(0 <= handle < 50 for handle in handles)
        assert tuple(int.from_bytes(abi.read(0x0308432C + handle * 16, 2), 'little')
                     for handle in handles) == (0x20, 0x21, 0x22)
        assert abi.u32(0x0309866C) == 0
        # Original resource opens, not a host write, establish the live owners.
        assert abi.u32(0x0308432C + handles[0] * 16 + 4) >= SYNTHETIC_BASE
        assert abi.u32(0x0308432C + handles[1] * 16 + 4) >= SYNTHETIC_BASE
        assert abi.u32(0x0308432C + handles[2] * 16 + 4) == RADIO_ORIGINAL_RECORD + 4
        assert abi.call(0x16F66) == 0
        assert abi.u32(0x0309866C) == 0
        for handle in handles:
            assert abi.read(0x0308432C + handle * 16, 14) == bytes(14)
