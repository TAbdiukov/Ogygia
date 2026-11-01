"""Exact SecSi command transport with explicit data and guest-store restoration."""
import hashlib
import struct

import pytest

from ot208.flash import NorFlash
from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.errors import Trap


ENTER = ((0xAAA, 0xAA), (0x554, 0x55), (0xAAA, 0x88))
EXIT = ((0xAAA, 0xAA), (0x554, 0x55), (0xAAA, 0x90), (0, 0))
POLICY = 'EMULATOR POLICY: fresh unprovisioned virtual identity slot'


def commands(flash, sequence):
    for offset, value in sequence:
        flash.command(offset, 2, value)


def test_explicit_erased_ten_byte_slot_is_not_an_unknown_data_fallback():
    flash = NorFlash(secsi_regions=((0x100, b'\xFF' * 10),), secsi_policy=POLICY)
    commands(flash, ENTER)
    assert flash.state == 'AMD_SECSI'
    assert [flash.read_override(offset, 1) for offset in range(0x100, 0x10A)] == [0xFF] * 10
    for offset in (0, 0xFF, 0x10A, 0x1FF, 0x200):
        with pytest.raises(Trap, match='Unknown essential OT208 SecSi byte'):
            flash.read_override(offset, 1)
    state = flash.snapshot()['secsi']
    assert state['policy'] == POLICY and state['factory_identity'] == 'UNKNOWN'
    assert state['native_to_physical_layout'] == 'UNKNOWN'
    assert state['entries'] == 1 and state['byte_reads'] == 10
    assert state['regions'] == [dict(offset=0x100, length=10,
                                     sha256=hashlib.sha256(b'\xFF' * 10).hexdigest())]
    commands(flash, EXIT)
    assert flash.state == 'ARRAY' and flash.read_override(0x100, 1) is None


def test_default_unknown_secsi_data_never_falls_through_to_array():
    flash = NorFlash()
    commands(flash, ENTER)
    with pytest.raises(Trap, match='Unknown essential OT208 SecSi byte'):
        flash.read_override(0x100, 1)
    assert flash.secsi_reads == 0
    commands(flash, EXIT)
    assert flash.state == 'ARRAY'


def test_read_override_uses_copied_explicit_bytes_and_snapshot_has_no_payload():
    payload = bytearray(b'independent')
    flash = NorFlash(secsi_regions=((0x100, payload),), secsi_policy='independent synthetic slot')
    payload[0] = 0
    commands(flash, ENTER)
    assert flash.read_override(0x100, 1) == ord('i')
    snapshot = flash.snapshot()
    snapshot['secsi']['regions'][0]['length'] = 0
    assert flash.snapshot()['secsi']['regions'][0]['length'] == len(payload)
    assert 'payload' not in flash.snapshot()['secsi']['regions'][0]


@pytest.mark.parametrize('offset,width', [(0x100, 2), (0x100, 4), (0x100, True), (True, 1), (-1, 1)])
def test_unobserved_secsi_read_widths_and_invalid_addresses_trap(offset, width):
    flash = NorFlash(secsi_regions=((0x100, b'\xFF' * 10),), secsi_policy=POLICY)
    commands(flash, ENTER)
    with pytest.raises(Trap):
        flash.read_override(offset, width)
    assert flash.secsi_reads == 0


@pytest.mark.parametrize('offset,width,value', [(0, 2, 0xF0), (0xAAA, 2, 0xA0),
    (0xAAA, 2, 0x88), (0xAAA, 1, 0xAA), (0xAAA, 4, 0xAA), (0x554, 2, 0x55)])
def test_secsi_writes_remain_read_only_and_require_exact_exit_protocol(offset, width, value):
    flash = NorFlash()
    commands(flash, ENTER)
    with pytest.raises(Trap):
        flash.command(offset, width, value)
    assert flash.state == 'AMD_SECSI'
    commands(flash, EXIT)
    assert flash.state == 'ARRAY'


def test_partial_exit_cannot_leak_ordinary_array_reads_or_become_autoselect():
    flash = NorFlash(secsi_regions=((0x100, b'\xFF' * 10),), secsi_policy=POLICY)
    commands(flash, ENTER)
    commands(flash, EXIT[:3])
    assert flash.state == 'AMD_SECSI_EXIT'
    with pytest.raises(Trap):
        flash.read_override(0, 2)
    with pytest.raises(Trap):
        flash.read_override(0x100, 1)
    flash.command(0, 2, 0)
    assert flash.state == 'ARRAY' and flash.command_base == 0


def test_secsi_entry_requires_global_unlock_and_never_sector_relative_program_unlock():
    flash = NorFlash(writable_regions=((0x3000, 0x4000),))
    commands(flash, ((0x3AAA, 0xAA), (0x3554, 0x55)))
    with pytest.raises(Trap):
        flash.command(0x3AAA, 2, 0x88)
    assert flash.state == 'AMD_UNLOCK_2'


@pytest.mark.parametrize('options', [
    {'secsi_regions': ((0x100, b'\xFF'),)},
    {'secsi_regions': ((0x100, b'\xFF'),), 'secsi_policy': 'unknown'},
    {'secsi_regions': ((0x100, b'\xFF'),), 'secsi_policy': ''},
    {'secsi_regions': ((0x100, b'\xFF'),), 'secsi_policy': 1},
    {'secsi_regions': ((0x1FF, b'\xFF\xFF'),), 'secsi_policy': POLICY},
    {'secsi_regions': ((-1, b'\xFF'),), 'secsi_policy': POLICY},
    {'secsi_regions': ((True, b'\xFF'),), 'secsi_policy': POLICY},
    {'secsi_regions': ((0x100, b''),), 'secsi_policy': POLICY},
    {'secsi_regions': ((0x100, 'untyped data'),), 'secsi_policy': POLICY},
    {'secsi_regions': ((0x100, b'ab'), (0x101, b'cd')), 'secsi_policy': POLICY},
])
def test_explicit_data_regions_are_bounded_nonoverlapping_and_policy_labelled(options):
    with pytest.raises(ValueError):
        NorFlash(**options)


def guest(tmp_path, *, configured=True, source=0x100, read_opcode=0xE5D02000):
    """Independent ARM code executes enter/read/exit and reads original array."""
    image = bytearray(b'\xA5' * 0x4000)
    image[0x100] = 0x39
    code, literals = [], []
    def load(register, value):
        pc = 0x1000 + 4 * len(code)
        literal = 0x1200 + 4 * len(literals)
        code.append(0xE59F0000 | (register << 12) | (literal - pc - 8))
        literals.append(value)
    def store(offset, value):
        load(0, 0x08000000 + offset)
        load(1, value)
        code.append(0xE1C010B0)
    for offset, value in ENTER:
        store(offset, value)
    load(0, 0x08000000 + source)
    code.append(read_opcode)
    read_boundary = len(code)
    for offset, value in EXIT:
        store(offset, value)
    code.append(0xE5903000)  # LDR r3,[r0]: restored reset word after00@base.
    load(0, 0x08000100)
    code.append(0xE5D05000)  # LDRB r5,[r0]: ordinary array after exit.
    code.append(0xEAFFFFFE)
    struct.pack_into('<' + 'I' * len(code), image, 0x1000, *code)
    struct.pack_into('<' + 'I' * len(literals), image, 0x1200, *literals)
    path = tmp_path / 'independent-secsi.img'
    path.write_bytes(image)
    # As in the real image's copied overlay, execute instructions/literals in
    # SRAM while flash is in its separate security-sector address mode.
    machine = OT208Machine(path, OT208Profile(entry=0x40000000, remap=False))
    machine.map_region(0x40000000, 0x1000, 'independent test SRAM')
    machine.write(0x40000000, image[0x1000:0x1000 + 4 * len(code)])
    machine.write(0x40000200, image[0x1200:0x1200 + 4 * len(literals)])
    machine.flash_bus.enabled = True
    if configured:
        machine.flash.configure_secsi(((0x100, b'\xE7' + b'\xFF' * 9),), policy='independent synthetic slot')
    return machine, path, bytes(image), read_boundary


def test_guest_secsi_byte_and_all_command_stores_restore_at_read_and_exit_boundaries(tmp_path):
    machine, path, original, read_boundary = guest(tmp_path)
    assert machine.run(1, quantum=read_boundary) == 'budget_exhausted'
    assert machine.cpu.reg(2) == 0xE7 and machine.flash.state == 'AMD_SECSI'
    assert machine.read(0x08000000, len(original)) == original
    assert machine.flash_bus.pending == []
    assert machine.run(1, quantum=100) == 'budget_exhausted'
    assert machine.flash.state == 'ARRAY'
    assert machine.cpu.reg(3) == 0xA5A5A5A5 and machine.cpu.reg(5) == 0x39
    assert machine.read(0x08000000, len(original)) == original
    assert path.read_bytes() == original == machine.firmware.data
    assert machine.flash.secsi_reads == machine.flash.secsi_entries == 1


@pytest.mark.parametrize('configured,source,opcode', [(False, 0x100, 0xE5D02000),
    (True, 0x10A, 0xE5D02000), (True, 0x100, 0xE1D020B0)])
def test_guest_unknown_secsi_data_or_unobserved_width_stops_without_array_mutation(
        tmp_path, configured, source, opcode):
    machine, path, original, _ = guest(tmp_path, configured=configured, source=source, read_opcode=opcode)
    with pytest.raises(Trap, match='SecSi|Unsupported OT208 NOR'):
        machine.run(1, quantum=100)
    assert machine.read(0x08000000, len(original)) == original
    assert machine.flash_bus.pending == []
    assert machine.flash.secsi_reads == 0
    assert path.read_bytes() == original == machine.firmware.data
