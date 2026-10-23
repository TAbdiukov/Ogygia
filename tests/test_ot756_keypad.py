"""Physical polling contacts; original startup checks are separate native evidence."""
from copy import deepcopy
from hashlib import sha256
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

import ot756.keypad as keypad_module
from ot756.firmware import IMAGE_SHA256, load_ot756
from ot756.keypad import DRIVE, SENSE, STATUS, Keypad
from phoneemu.errors import Trap
from phoneemu.firmware import FirmwareImage


@pytest.fixture
def keypad(monkeypatch):
    # Synthetic, deliberately distinct logical IDs. No firmware execution.
    data = bytes((0x1E, 0x1D, 0x1B, 0x17, 0x0F)) + bytes((31,)*5) + bytes(range(25))
    monkeypatch.setattr(keypad_module, 'TABLE_RAW', 0)
    machine = SimpleNamespace(firmware=SimpleNamespace(sha256=IMAGE_SHA256, data=data))
    return Keypad(machine)


def test_board_only_construction_is_lazy():
    matrix = Keypad(SimpleNamespace())
    matrix.validate_state()
    assert matrix.summary()['active_contacts'] == []
    with pytest.raises(Trap, match='unavailable external image'):
        matrix.read(SENSE, 2)


def test_released_sense_and_halfword_drive_readback(keypad):
    assert keypad.read(SENSE, 2) == 0x7F
    keypad.write(DRIVE, 2, 0xA51B)
    assert keypad.read(DRIVE, 2) == 0xA51B
    assert keypad.read(SENSE, 2) == 0x7F


@pytest.mark.parametrize('sense,drive', [(sense, drive) for sense in range(5) for drive in range(5)])
def test_each_table_position_follows_active_low_selected_drive(keypad, sense, drive):
    keypad.set_contact(sense, drive, True)
    for selected in range(5):
        keypad.write(DRIVE, 2, 0x1F ^ (1 << selected))
        assert keypad.read(SENSE, 2) == (0x7F & ~(1 << sense) if selected == drive else 0x7F)
    keypad.set_contact(sense, drive, False)
    assert keypad.read(SENSE, 2) == 0x7F


def test_all_low_drive_bits_clear_selects_union_without_synthetic_irq(keypad):
    keypad.set_contact(4, 2, True)
    keypad.set_contact(1, 4, True)
    keypad.set_contact(4, 2, True)
    assert keypad.contacts == [9, 22]
    keypad.write(DRIVE, 2, 0)
    assert keypad.read(SENSE, 2) == 0x6D
    assert keypad.read(SENSE, 2) == 0x6D  # Reads do not debounce, release or advance time.
    assert set(vars(keypad)) == {'machine', 'firmware', 'drive_latch', 'contacts',
                                'irq_armed', 'irq_latch'}
    assert keypad.irq_armed is False and keypad.irq_latch == 0
    assert keypad.read(STATUS, 2) == 0x8000  # No installed controller: no replayed edge.


@pytest.mark.parametrize('sense,drive,pressed', [(5, 0, True), (6, 4, True), (-1, 0, True),
                                               (0, 5, True), (True, 0, True), (0, 0, 1)])
def test_contacts_outside_named_table_or_wrong_types_fail(keypad, sense, drive, pressed):
    with pytest.raises(ValueError, match='sense/drive'):
        keypad.set_contact(sense, drive, pressed)
    assert keypad.contacts == []


@pytest.mark.parametrize('address,width', [(SENSE, 1), (SENSE, 4), (DRIVE, 1),
                                           (DRIVE, 4), (SENSE+2, 2)])
def test_unknown_read_width_or_register_stops(keypad, address, width):
    with pytest.raises(Trap, match='unsupported read'):
        keypad.read(address, width)


@pytest.mark.parametrize('address,width,value', [(SENSE, 2, 0), (STATUS, 2, 0), (DRIVE, 1, 0),
                                                 (DRIVE, 4, 0), (DRIVE, 2, -1),
                                                 (DRIVE, 2, 0x10000), (DRIVE, 2, True)])
def test_unknown_write_form_stops_without_latch_change(keypad, address, width, value):
    with pytest.raises(Trap, match='unsupported drive write'):
        keypad.write(address, width, value)
    assert keypad.drive_latch == 0


def test_image_replacement_and_unbacked_tables_are_not_accepted(keypad):
    keypad.read(SENSE, 2)
    keypad.machine.firmware = SimpleNamespace(sha256=IMAGE_SHA256, data=b'')
    with pytest.raises(Trap, match='ownership changed'):
        keypad.read(SENSE, 2)
    with pytest.raises(Trap, match='table extent'):
        Keypad(keypad.machine).read(SENSE, 2)


def test_raw_file_identity_does_not_authorize_different_payload_backing(keypad, monkeypatch):
    data = keypad.machine.firmware.data
    monkeypatch.setattr(keypad_module, 'IMAGE_SHA256', sha256(data).hexdigest())
    image = FirmwareImage(data, bytes(reversed(data)), 0x30000000, 0, 'ot756-raw')
    matrix = Keypad(SimpleNamespace(firmware=image))
    with pytest.raises(Trap, match='raw external image backing changed'):
        matrix.read(SENSE, 2)


def test_missing_saved_fields_fail_validation():
    matrix = Keypad.__new__(Keypad)
    with pytest.raises(ValueError, match='keypad drive/contact state'):
        matrix.validate_state()


@pytest.mark.parametrize('field,value', [('drive_latch', -1), ('drive_latch', 0x10000),
                                      ('drive_latch', True), ('contacts', [25]),
                                      ('contacts', [True]), ('contacts', [1, 1]),
                                      ('contacts', [4, 1]), ('contacts', (1,))])
def test_invalid_saved_contact_state_is_rejected(keypad, field, value):
    before = deepcopy(vars(keypad))
    setattr(keypad, field, value)
    with pytest.raises(ValueError, match='keypad drive/contact state'):
        keypad.validate_state()
    assert getattr(keypad, field) == value
    assert before['drive_latch'] == 0 and before['contacts'] == []


def test_valid_latch_contacts_and_summary_survive_plain_state_reconstruction(keypad):
    keypad.set_contact(4, 2, True)
    keypad.write(DRIVE, 2, 0x1B)
    restored = Keypad.__new__(Keypad)
    restored.machine = keypad.machine
    restored.firmware = None
    restored.irq_armed = False
    restored.irq_latch = 0
    restored.drive_latch = keypad.drive_latch
    restored.contacts = list(keypad.contacts)
    restored.validate_state()
    assert restored.read(SENSE, 2) == 0x6F
    contact = restored.summary()['active_contacts'][0]
    assert contact == dict(sense=4, drive=2, logical_key=22,
                           logical_key_hex='0x16', physical_label='UNKNOWN')


@pytest.fixture(scope='module')
def supported_firmware():
    value = os.environ.get('OT756_FIRMWARE')
    if value is None:
        pytest.skip('OT756_FIRMWARE is unset; external keypad table check not run')
    path = Path(value)
    assert path.is_file(), 'OT756_FIRMWARE points to a missing/non-file input'
    return load_ot756(path)


def test_supported_image_startup_key_is_hex17_decimal23(supported_firmware):
    matrix = Keypad(SimpleNamespace(firmware=supported_firmware))
    assert supported_firmware.data[0x7FDCB9] == 0x17 == 23
    matrix.set_contact(4, 2, True)
    matrix.write(DRIVE, 2, 0x1B)
    assert matrix.read(SENSE, 2) == 0x6F
    contact = matrix.summary()['active_contacts'][0]
    assert contact['logical_key'] == 23 and contact['logical_key_hex'] == '0x17'
    assert contact['physical_label'] == 'UNKNOWN'
