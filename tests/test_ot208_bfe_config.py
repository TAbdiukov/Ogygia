"""Passive register fields and an explicitly guarded nonessential RO echo."""
import hashlib
import os
from types import SimpleNamespace

import pytest

from ot208 import bfe_config as bfe
from ot208.profile import OT208Profile
from phoneemu.errors import Trap
from phoneemu.memory import MemoryRegion


def test_documented_resets_do_not_invent_unknown_outputs():
    registers = bfe.BFEConfiguration({})
    for address, value in bfe.RESET_VALUES.items():
        if address != bfe.CALRCOUT:
            assert registers.read_override(address, 2) == value
    assert registers.read_override(0x80410018, 2) == 0x8D0B
    assert registers.read_override(0x8041001C, 2) == 0x23
    with pytest.raises(Trap, match='CALRCOUT is UNKNOWN'):
        registers.read_override(bfe.CALRCOUT, 2)
    assert registers.read_override(0x80500004, 2) is None
    assert registers.read_override(0x804100B0, 2) is None
    assert registers.snapshot()['opaque_calrcout_reads'] == 0


@pytest.mark.parametrize('address', sorted(set(bfe.FIELD_MASKS) - {bfe.COMMON_CONTROL, bfe.CALRCOUT}))
def test_passive_field_masks_and_readback_preserve_exact_halfwords(address):
    backing = {}
    registers = bfe.BFEConfiguration(backing)
    value = bfe.FIELD_MASKS[address]
    assert registers.write_override(address, 2, value)
    assert registers.read_override(address, 2) == value
    assert backing[address] == value


def test_calibration_and_cipher_starts_are_essential_unknown_behavior():
    registers = bfe.BFEConfiguration({})
    before = dict(registers.backing)
    with pytest.raises(Trap, match='STARTCALRC'):
        registers.write_override(bfe.CALIBRATION, 2, 0x4000)
    with pytest.raises(Trap, match='cipher enable'):
        registers.write_override(bfe.COMMON_CONTROL, 2, 1)
    assert registers.backing == before
    # A write cannot assert the read-only calibration-complete bit.
    assert registers.write_override(bfe.CALIBRATION, 2, 0x8505)
    assert registers.read_override(bfe.CALIBRATION, 2) == 0x0505
    assert registers.snapshot()['readonly_write_echoes_discarded'] == 1


def test_calrcout_write_echo_cannot_define_the_unknown_read_only_value():
    registers = bfe.BFEConfiguration({})
    for output in range(8):
        assert registers.write_override(bfe.CALRCOUT, 2, (output << 13) | 0x123)
        assert registers.backing[bfe.CALRCOUT] == 0x123
        with pytest.raises(Trap, match='CALRCOUT is UNKNOWN'):
            registers.read_override(bfe.CALRCOUT, 2)
    assert registers.snapshot()['readonly_write_echoes_discarded'] == 7
    assert 'physical value UNKNOWN' in registers.snapshot()['calrcout']


@pytest.mark.parametrize('control', [0, 7, 0x123, 0x1FFF])
def test_calrcout_control_metadata_never_reads_or_establishes_physical_high_bits(control):
    registers = bfe.BFEConfiguration({})
    for output in range(8):
        registers.write_override(bfe.CALRCOUT, 2, (output << 13) | control)
        reads, opaque = registers.reads, registers.opaque_reads
        assert registers.calrcout_control_value() == control
        state = registers.snapshot()
        assert state['calrcout_writable_value'] == control
        assert state['calrcout_writable_mask'] == 0x1FFF and state['calrcout_unknown_mask'] == 0xE000
        assert registers.reads == reads and registers.opaque_reads == opaque
        with pytest.raises(Trap, match='CALRCOUT is UNKNOWN'):
            registers.read_override(bfe.CALRCOUT, 2)


@pytest.mark.parametrize('value', [0x2000, 0xE123, True, 0.0, -1, 0x10000])
def test_calrcout_control_metadata_rejects_corrupt_or_illtyped_backing_without_masking_it(value):
    registers = bfe.BFEConfiguration({})
    registers.backing[bfe.CALRCOUT] = value
    with pytest.raises(Trap):
        registers.calrcout_control_value()
    assert registers.backing[bfe.CALRCOUT] == value
    assert registers.reads == registers.opaque_reads == 0


def test_backup_tail_misc_configuration_source_remains_an_explicit_known_model_read():
    registers = bfe.BFEConfiguration({})
    registers.write_override(0x80500408, 2, 0x1FEF)
    assert registers.read_override(0x80500408, 2) == 0x1FEF
    assert registers.calrcout_control_value() == 0
    assert registers.opaque_reads == 0
    with pytest.raises(Trap, match='width'):
        registers.read_override(0x80500408, 4)


@pytest.mark.parametrize('address,value', [(0x80410010, 8), (0x80410014, 0x1000),
                                         (0x8041001C, 0x100), (0x80410060, 2),
                                         (0x80410064, 2), (0x80410068, 0x40),
                                         (0x80500300, 0x80), (0x80500408, 0x10)])
def test_reserved_or_unknown_fields_stay_diagnostic(address, value):
    registers = bfe.BFEConfiguration({})
    before = dict(registers.backing)
    with pytest.raises(Trap, match='reserved'):
        registers.write_override(address, 2, value)
    assert registers.backing == before


@pytest.mark.parametrize('width', [1, 4, True])
def test_known_fields_preserve_access_width(width):
    registers = bfe.BFEConfiguration({})
    with pytest.raises(Trap, match='width'):
        registers.read_override(0x80410010, width)
    with pytest.raises(Trap, match='width'):
        registers.write_override(0x80410010, width, 0)


def opaque_fixture(monkeypatch):
    image = bytes(range(256)) * (0x400000 // 256)
    live = bytearray(image)
    pc = [bfe.OPAQUE_READ_PC]
    reads = []
    monkeypatch.setattr(bfe, 'UNLOCKED_IMAGE_SHA256', hashlib.sha256(image).hexdigest())
    offset = bfe.OPAQUE_FUNCTION - 0x08000000
    monkeypatch.setattr(bfe, 'OPAQUE_FUNCTION_SHA256', hashlib.sha256(
        image[offset:offset + bfe.OPAQUE_FUNCTION_SIZE]).hexdigest())

    def read(address, size):
        reads.append((address, size))
        assert address == bfe.OPAQUE_FUNCTION and size == bfe.OPAQUE_FUNCTION_SIZE
        return bytes(live[address - 0x08000000:address - 0x08000000 + size])

    machine = SimpleNamespace(profile=OT208Profile(variant='alnl1-unlocked', ram_size=0xA000,
                                                  mode='ui-first'),
                              firmware=SimpleNamespace(data=image),
                              cpu=SimpleNamespace(reg=lambda index: pc[0] if index == 15 else 0),
                              memory=SimpleNamespace(descriptors=[
                                  MemoryRegion(0x08000000, len(image), permissions='rx')]), read=read)
    registers = bfe.BFEConfiguration({}, machine=machine, opaque_calrcout=True)
    return registers, machine, live, pc, reads


def test_explicit_opaque_policy_returns_known_writable_bits_only_at_proved_call(monkeypatch):
    registers, _, _, pc, reads = opaque_fixture(monkeypatch)
    registers.write_override(bfe.CALRCOUT, 2, 0xE147)
    assert registers.read_override(bfe.CALRCOUT, 2) == 0x147
    assert len(reads) == 1 and registers.snapshot()['opaque_calrcout_reads'] == 1
    assert 'nonessential RO representative0' in registers.snapshot()['opaque_calrcout_policy']
    assert 'physical value UNKNOWN' in registers.snapshot()['calrcout']
    pc[0] += 2
    with pytest.raises(Trap, match='outside its guarded'):
        registers.read_override(bfe.CALRCOUT, 2)
    assert len(reads) == 1  # No device read or unrelated code access.


def test_opaque_policy_requires_exact_profile_image_and_live_code(monkeypatch):
    registers, machine, live, _, reads = opaque_fixture(monkeypatch)
    live[bfe.OPAQUE_FUNCTION - 0x08000000] ^= 1
    with pytest.raises(Trap, match='live native-function fingerprint'):
        registers.read_override(bfe.CALRCOUT, 2)
    assert registers.snapshot()['opaque_calrcout_reads'] == 0
    monkeypatch.setattr(bfe, 'OPAQUE_FUNCTION_SHA256', '0' * 64)
    with pytest.raises(Trap, match='immutable native-function fingerprint'):
        registers.read_override(bfe.CALRCOUT, 2)
    assert len(reads) == 1
    machine.profile = OT208Profile()
    with pytest.raises(ValueError, match='exact unlocked ui-first'):
        bfe.BFEConfiguration({}, machine=machine, opaque_calrcout=True)
    with pytest.raises(ValueError, match='exact unlocked ui-first'):
        bfe.BFEConfiguration({}, opaque_calrcout=True)


def test_unknown_addresses_and_invalid_state_do_not_gain_defaults():
    registers = bfe.BFEConfiguration({})
    for address in (0x80500004, 0x80500500, 0x80410004, 0x80410022, 0x804100B0):
        assert registers.read_override(address, 2) is None
        assert registers.write_override(address, 2, 0) is False
    with pytest.raises(Trap, match='read-only output bits'):
        bfe.BFEConfiguration({bfe.CALRCOUT: 0x8000})
    with pytest.raises(Trap, match='Invalid'):
        registers.write_override(0x80410010, 2, -1)


def test_external_raw_native_rmw_reaches_unknown_mixed_id_without_calibration():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external input is not configured')
    from ot208.variant import load_unlocked
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, UC_MEM_READ
    from unicorn.arm_const import UC_ARM_REG_PC, UC_ARM_REG_SP, UC_ARM_REG_LR
    image = load_unlocked(path)[0].data
    uc = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    uc.mem_map(0x08000000, 0x400000)
    uc.mem_write(0x08000000, image)
    uc.mem_map(0x40000000, 0x10000)
    for base in (0x80410000, 0x80500000):
        uc.mem_map(base, 0x1000)
    machine = SimpleNamespace(profile=OT208Profile(variant='alnl1-unlocked', ram_size=0xA000,
                                                  mode='ui-first'),
                              firmware=SimpleNamespace(data=image),
                              cpu=SimpleNamespace(reg=lambda index: uc.reg_read(UC_ARM_REG_PC)),
                              memory=SimpleNamespace(descriptors=[
                                  MemoryRegion(0x08000000, len(image), permissions='rx')]),
                              read=lambda address, size: bytes(uc.mem_read(address, size)))
    registers = bfe.BFEConfiguration({}, machine=machine, opaque_calrcout=True)
    accesses = []

    def access(cpu, kind, address, width, value, user):
        accesses.append((address, width, kind))
        if kind == UC_MEM_READ:  # No host output for unowned registers.
            retained = registers.read_override(address, width)
            if retained is None:
                raise Trap(f'UNKNOWN native BFE/MIXED read: {address:#x}')
            cpu.mem_write(address, retained.to_bytes(width, 'little'))
        elif not registers.write_override(address, width, value):
            raise Trap(f'UNKNOWN native BFE/MIXED write: {address:#x}')

    for base in (0x80410000, 0x80500000):
        uc.hook_add(UC_HOOK_MEM_READ | UC_HOOK_MEM_WRITE, access, begin=base, end=base + 0xFFF)
    uc.reg_write(UC_ARM_REG_SP, 0x40009000)
    uc.reg_write(UC_ARM_REG_LR, 0x08000001)
    with pytest.raises(Trap, match='UNKNOWN native BFE/MIXED read: 0x80500004'):
        uc.emu_start(bfe.OPAQUE_FUNCTION | 1, 0x08000000, count=1000)
    assert uc.reg_read(UC_ARM_REG_PC) == 0x080EC38E
    assert registers.opaque_reads == 1
    assert registers.read_override(bfe.CALIBRATION, 2) & 0xC000 == 0
    assert all(width == 2 for _, width, _ in accesses)


@pytest.mark.parametrize('value,field', [(0xFFFF, 0x3FF), (0xFFF1, 0x3F1),
                                       (0xFE00, 0x200), (0x012A, 0x12A),
                                       (0, 0), (0x03FF, 0x3FF)])
def test_coefficient_payload_and_ten_bit_field_are_distinct(value, field):
    registers = bfe.BFEConfiguration({})
    assert registers.write_override(0x80410020, 2, value)
    assert registers.read_override(0x80410020, 2) == field
    snapshot = registers.snapshot()
    assert snapshot['coefficient_bus_writes']['80410020'] == value
    assert snapshot['coefficient_field_mask'] == 0x3FF
    assert 'prose range contradicts' in snapshot['coefficient_mask_confidence']


@pytest.mark.parametrize('value', [0x0400, 0x1234, 0xFDFF, 0xFC00])
def test_coefficient_unknown_reserved_encodings_do_not_get_masked_to_success(value):
    registers = bfe.BFEConfiguration({})
    with pytest.raises(Trap, match='coefficient encoding'):
        registers.write_override(0x80410070, 2, value)
    assert registers.coefficient_writes == 0
    assert registers.read_override(0x80410070, 2) == 0


def test_external_native_coefficient_loops_use_bounded_halfword_tables():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external input is not configured')
    from ot208.variant import load_unlocked
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_MEM_WRITE
    from unicorn.arm_const import UC_ARM_REG_LR
    image = load_unlocked(path)[0].data
    expected = []
    for source, destination in [(0x26DDB8, 0x80410020), (0x26DDD0, 0x80410070)]:
        count = int.from_bytes(image[source:source + 2], 'little', signed=True)
        assert count == 11 and count <= 16
        for index in range(count):
            offset = source + 2 + index * 2
            expected.append((destination + index * 4, 2,
                             int.from_bytes(image[offset:offset + 2], 'little')))
    uc = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    uc.mem_map(0x08000000, 0x400000)
    uc.mem_write(0x08000000, image)
    uc.mem_map(0x80410000, 0x1000)
    registers, actual = bfe.BFEConfiguration({}), []

    def write(cpu, kind, address, width, value, user):
        actual.append((address, width, value))
        assert registers.write_override(address, width, value)

    uc.hook_add(UC_HOOK_MEM_WRITE, write, begin=0x80410000, end=0x80410FFF)
    uc.reg_write(UC_ARM_REG_LR, 0x08000001)
    uc.emu_start(0x080EC401, 0x08000000, count=1000)
    assert actual == expected
    assert registers.coefficient_writes == 22
    for address, width, value in expected:
        assert address in bfe.COEFFICIENTS and width == 2
        assert registers.backing[address] == value & 0x3FF
        assert registers.coefficient_bus_writes[address] == value
