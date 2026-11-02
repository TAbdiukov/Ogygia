"""Digital output state follows exact MCU writes, without external RF data."""
import os

import pytest

from ot208.bpi import BASE, BPIRegisters
from phoneemu.errors import Trap


def test_control_sets_documented_bank_and_pin_drives_without_data_or_replies():
    registers = BPIRegisters()
    assert registers.snapshot()['petev'] == 0
    assert registers.snapshot()['configured_pin_drive_milliamps'] == [2, 2, 2]
    registers.write(BASE, 2, 0xF)
    snapshot = registers.snapshot()
    assert snapshot['petev'] == 1 and snapshot['configured_pin_drive_milliamps'] == [8, 8, 8]
    assert snapshot['immediate_output'] is None
    assert snapshot['active_slots'] == snapshot['write_slots'] == {}
    assert 'no replies' in snapshot['rf_inputs_and_results']
    with pytest.raises(Trap, match='write-only'):
        registers.read(BASE, 2)


def test_write_and_active_banks_are_distinct_and_mode_changes_do_not_copy_them():
    registers = BPIRegisters()
    registers.write(BASE + 4, 2, 0x155)
    assert registers.read(BASE + 4, 2) == 0x155
    registers.write(BASE, 2, 0xF)
    with pytest.raises(Trap, match='unprogrammed selected buffer'):
        registers.read(BASE + 4, 2)
    registers.write(BASE + 4, 2, 0x2AA)
    assert registers.read(BASE + 4, 2) == 0x2AA
    registers.write(BASE, 2, 0xE)
    assert registers.read(BASE + 4, 2) == 0x155
    assert registers.snapshot()['immediate_output'] is None


def test_all42_documented_slots_are_halfword_word_spaced_and_bounded():
    registers = BPIRegisters()
    for slot in range(42):
        address = BASE + 4 + slot * 4
        registers.write(address, 2, slot * 19 & 0x3FF)
        assert registers.read(address, 2) == slot * 19 & 0x3FF
    assert len(registers.snapshot()['write_slots']) == 42
    assert registers.snapshot()['active_slots'] == {}
    with pytest.raises(Trap):
        registers.write(BASE + 0xAA, 2, 0)


def test_immediate_output_is_unknown_until_mcu_authors_it():
    registers = BPIRegisters()
    with pytest.raises(Trap, match='reset UNKNOWN'):
        registers.read(BASE + 0xAC, 2)
    registers.write(BASE + 0xAC, 2, 0x321)
    assert registers.read(BASE + 0xAC, 2) == 0x321
    registers.write(BASE, 2, 1)
    assert registers.snapshot()['immediate_output'] == 0x321
    assert registers.snapshot()['active_slots'] == {}
    registers.write(BASE + 0xAC, 2, 0)
    assert registers.snapshot()['immediate_output'] == 0


@pytest.mark.parametrize('width', [1, 4, True])
@pytest.mark.parametrize('offset', [0, 4, 0xA8, 0xAC])
def test_exact_access_widths_are_not_widened_or_fragmented(width, offset):
    registers = BPIRegisters()
    with pytest.raises(Trap, match='halfword'):
        registers.write(BASE + offset, width, 0)
    with pytest.raises(Trap, match='halfword'):
        registers.read(BASE + offset, width)
    assert registers.control_writes == registers.data_writes == 0


@pytest.mark.parametrize('offset,value', [(0, 0x10), (4, 0x400), (0xAC, 0xFFFF),
                                         (0, -1), (4, True), (4, 0x10000)])
def test_reserved_fields_and_invalid_values_do_not_mutate_state(offset, value):
    registers = BPIRegisters()
    before = registers.snapshot()
    with pytest.raises(Trap, match='field bits'):
        registers.write(BASE + offset, 2, value)
    assert registers.snapshot() == before


@pytest.mark.parametrize('offset', [2, 6, 0xAE, 0xB0, 0xB4, 0xB8, 0x100])
def test_unknown_registers_and_ambiguous_enable_resets_remain_strict(offset):
    registers = BPIRegisters()
    with pytest.raises(Trap, match='unsupported register'):
        registers.read(BASE + offset, 2)
    with pytest.raises(Trap, match='unsupported register'):
        registers.write(BASE + offset, 2, 0)


def test_actual_external_boot_control_fragment_uses_halfword_f():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external input is not configured')
    from ot208.variant import load_unlocked
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_MEM_WRITE
    image = load_unlocked(path)[0].data
    uc = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    uc.mem_map(0x08000000, 0x400000)
    uc.mem_write(0x08000000, image)
    uc.mem_map(BASE, 0x1000)
    registers = BPIRegisters()
    actual = []

    def write(cpu, kind, address, width, value, user):
        actual.append((address, width, value))
        registers.write(address, width, value)

    uc.hook_add(UC_HOOK_MEM_WRITE, write, begin=BASE, end=BASE + 0xFFF)
    uc.emu_start(0x08192787, 0x0819278C, count=10)
    assert actual == [(BASE, 2, 0xF)]
    assert registers.snapshot()['petev'] == 1
    assert registers.snapshot()['immediate_output'] is None


def test_optional_enable_fields_have_no_guessed_reset_or_tdma_output():
    registers = BPIRegisters(enable_registers=True)
    for offset in (0xB0, 0xB4):
        with pytest.raises(Trap, match='reset is not selected'):
            registers.read(BASE + offset, 2)
        registers.write(BASE + offset, 2, 0xFFFF)
        assert registers.read(BASE + offset, 2) == 0xFFFF
    registers.write(BASE + 0xB0, 2, 0xFF8F)
    assert registers.read(BASE + 0xB0, 2) == 0xFF8F
    registers.write(BASE + 0xB8, 2, 0x3FF)
    with pytest.raises(Trap, match='upper readback UNKNOWN'):
        registers.read(BASE + 0xB8, 2)
    snapshot = registers.snapshot()
    assert snapshot['event_enable_fields'] == [0xFF8F, 0xFFFF, 0x3FF]
    assert snapshot['immediate_output'] is None
    assert snapshot['active_slots'] == snapshot['write_slots'] == {}
    assert 'no automatic' in snapshot['tdma_events_and_validation']


def test_unknown_enable_upper_writes_cannot_become_extra_events():
    registers = BPIRegisters(enable_registers=True)
    before = registers.snapshot()
    for value in (0x400, 0x3FFF, 0xFFFF):
        with pytest.raises(Trap, match='reserved enable bits'):
            registers.write(BASE + 0xB8, 2, value)
        assert registers.snapshot() == before


def enable_echo_fixture(monkeypatch, pc=0x080E5818):
    import hashlib
    from types import SimpleNamespace
    from ot208 import bpi
    from ot208.profile import OT208Profile
    from phoneemu.memory import MemoryRegion
    image = bytes(range(256)) * (0x400000 // 256)
    live = bytearray(image)
    reads = []
    execution_pc = [pc]
    monkeypatch.setattr(bpi, 'UNLOCKED_IMAGE_SHA256', hashlib.sha256(image).hexdigest())
    guards = {}
    for key, (address, offset, size, _) in bpi.ENABLE_ECHO_GUARDS.items():
        guards[key] = address, offset, size, hashlib.sha256(image[offset:offset + size]).hexdigest()
    monkeypatch.setattr(bpi, 'ENABLE_ECHO_GUARDS', guards)

    def read(address, size):
        reads.append((address, size))
        match = next(value for value in guards.values() if value[0] == address and value[2] == size)
        return bytes(live[match[1]:match[1] + size])

    machine = SimpleNamespace(profile=OT208Profile(variant='alnl1-unlocked', ram_size=0xA000,
                                                  mode='ui-first'),
                              firmware=SimpleNamespace(data=image),
                              cpu=SimpleNamespace(reg=lambda index: execution_pc[0]), read=read,
                              memory=SimpleNamespace(descriptors=[
                                  MemoryRegion(0x08000000, len(image), permissions='rx'),
                                  MemoryRegion(0x40000000, 0xA000, permissions='rwx')]))
    return BPIRegisters(enable_registers=True, machine=machine), machine, live, execution_pc, reads


@pytest.mark.parametrize('pc', [0x080E5818, 0x40002A74, 0x40003436])
def test_exact_native_enable_capture_retains_bus_payload_without_upper_semantics(monkeypatch, pc):
    registers, _, _, _, reads = enable_echo_fixture(monkeypatch, pc)
    registers.write(BASE + 0xB8, 2, 0x3FFF)
    snapshot = registers.snapshot()
    assert snapshot['event_enable_fields'][2] == 0x3FF
    assert snapshot['event_enable_bus_writes'][2] == 0x3FFF
    assert snapshot['opaque_enable_writes'] == 1 and len(reads) == 1
    assert snapshot['defined_slot_count'] == 42
    assert 'no extra slots/events' in snapshot['ena2_upper_bits']
    assert snapshot['immediate_output'] is None
    with pytest.raises(Trap, match='upper readback UNKNOWN'):
        registers.read(BASE + 0xB8, 2)


def test_native_enable_capture_requires_pc_image_and_immutable_live_code(monkeypatch):
    from ot208 import bpi
    registers, machine, live, pc, reads = enable_echo_fixture(monkeypatch)
    pc[0] += 2
    with pytest.raises(Trap, match='unproved native PC'):
        registers.write(BASE + 0xB8, 2, 0x3FFF)
    assert reads == []
    pc[0] -= 2
    offset = bpi.ENABLE_ECHO_GUARDS[pc[0]][1]
    live[offset] ^= 1
    with pytest.raises(Trap, match='live enable-store code fingerprint'):
        registers.write(BASE + 0xB8, 2, 0x3FFF)
    assert registers.opaque_enable_writes == 0
    address, offset, size, _ = bpi.ENABLE_ECHO_GUARDS[pc[0]]
    monkeypatch.setitem(bpi.ENABLE_ECHO_GUARDS, pc[0], (address, offset, size, '0' * 64))
    with pytest.raises(Trap, match='immutable enable-store code fingerprint'):
        registers.write(BASE + 0xB8, 2, 0x3FFF)
    machine.firmware.data += b'!'
    with pytest.raises(Trap, match='outside exact native capture'):
        registers.write(BASE + 0xB8, 2, 0x3FFF)


@pytest.mark.parametrize('offset', [0xB0, 0xB4, 0xB8])
def test_enable_capture_keeps_halfword_width(offset):
    registers = BPIRegisters(enable_registers=True)
    with pytest.raises(Trap, match='halfword'):
        registers.write(BASE + offset, 4, 0)
    with pytest.raises(Trap, match='halfword'):
        registers.read(BASE + offset, 1)
    assert registers.event_enable_writes == 0


def test_external_native_enable_sequence_is_only_configuration_capture():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external input is not configured')
    from types import SimpleNamespace
    from ot208.variant import load_unlocked
    from ot208.profile import OT208Profile
    from phoneemu.memory import MemoryRegion
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_MEM_WRITE
    from unicorn.arm_const import UC_ARM_REG_PC, UC_ARM_REG_LR
    image = load_unlocked(path)[0].data
    uc = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    uc.mem_map(0x08000000, len(image))
    uc.mem_write(0x08000000, image)
    # Other native stores in this leaf helper author BSI configuration only;
    # this isolated instruction fixture supplies no device reads or responses.
    uc.mem_map(0x80220000, 0x1000)
    uc.mem_map(BASE, 0x1000)
    machine = SimpleNamespace(profile=OT208Profile(variant='alnl1-unlocked', ram_size=0xA000,
                                                  mode='ui-first'),
                              firmware=SimpleNamespace(data=image),
                              cpu=SimpleNamespace(reg=lambda index: uc.reg_read(UC_ARM_REG_PC)),
                              read=lambda address, size: bytes(uc.mem_read(address, size)),
                              memory=SimpleNamespace(descriptors=[
                                  MemoryRegion(0x08000000, len(image), permissions='rx')]))
    registers, actual = BPIRegisters(enable_registers=True, machine=machine), []

    def write(cpu, kind, address, width, value, user):
        actual.append((address, width, value))
        registers.write(address, width, value)

    uc.hook_add(UC_HOOK_MEM_WRITE, write, begin=BASE, end=BASE + 0xFFF)
    uc.reg_write(UC_ARM_REG_LR, 0x08000001)
    uc.emu_start(0x080E57F9, 0x08000000, count=30)
    assert actual == [(BASE, 2, 0xE), (BASE + 0xB0, 2, 0xFFFF),
                      (BASE + 0xB4, 2, 0xFFFF), (BASE + 0xB8, 2, 0x3FFF)]
    assert registers.event_enable_fields == [0xFFFF, 0xFFFF, 0x3FF]
    assert registers.snapshot()['immediate_output'] is None
