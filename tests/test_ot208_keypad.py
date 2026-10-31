"""Independent physical contacts, without guessed handset key codes/labels."""
import pytest

from ot208.keypad import BASE, Keypad
from phoneemu.errors import Trap


def test_no_default_held_contact_and_native_configuration_latch():
    keypad = Keypad()
    assert keypad.pressed == set()
    assert keypad.read(BASE, 2) == 0
    assert [keypad.read(BASE + offset, 2) for offset in (4, 8, 0x0C)] == [0xFFFF] * 3
    assert keypad.read(BASE + 0x10, 2) == 0
    keypad.write(BASE + 0x10, 2, 0x200)
    assert keypad.read(BASE + 0x10, 2) == 0x200


@pytest.mark.parametrize('contact,bank,bit', [(0, 0, 0), (6, 0, 6), (15, 0, 15),
                                            (16, 1, 0), (31, 1, 15),
                                            (32, 2, 0), (34, 2, 2)])
def test_press_release_clears_only_exact_contact_bit(contact, bank, bit):
    keypad = Keypad()
    assert keypad.press(contact)
    assert keypad.read(BASE, 2) == 1
    for observed_bank in range(3):
        expected = 0xFFFF & ~(1 << bit) if observed_bank == bank else 0xFFFF
        assert keypad.read(BASE + 4 * (observed_bank + 1), 2) == expected
    assert keypad.release(contact)
    assert keypad.read(BASE, 2) == 0
    assert keypad.matrix(bank) == 0xFFFF


def test_multiple_contacts_are_independent_and_unused_bits_stay_high():
    keypad = Keypad()
    for contact in range(35):
        keypad.press(contact)
    assert [keypad.matrix(bank) for bank in range(3)] == [0, 0, 0xFFF8]
    keypad.release(6)
    assert keypad.matrix(0) == 0x40 and keypad.read(BASE, 2) == 1
    for contact in range(35):
        keypad.release(contact)
    assert keypad.read(BASE, 2) == 0
    assert keypad.matrix(2) == 0xFFFF


def test_callback_observes_only_actual_edges_and_updated_state():
    edges = []
    keypad = Keypad(lambda contact, pressed: edges.append((contact, pressed, keypad.read(BASE + 4, 2))))
    assert keypad.press(6)
    assert not keypad.press(6)
    assert keypad.release(6)
    assert not keypad.release(6)
    assert edges == [(6, True, 0xFFBF), (6, False, 0xFFFF)]
    assert keypad.edge_count == 2


@pytest.mark.parametrize('contact', [-1, 35, True, 1.0, '6'])
def test_out_of_matrix_contacts_rejected_without_edges(contact):
    keypad = Keypad()
    with pytest.raises(ValueError):
        keypad.press(contact)
    with pytest.raises(ValueError):
        keypad.release(contact)
    assert keypad.edge_count == 0 and keypad.pressed == set()


@pytest.mark.parametrize('address,width', [(BASE, 1), (BASE, 4), (BASE + 4, 4),
                                         (BASE + 5, 2), (BASE + 0x14, 2),
                                         (BASE + 0x10, True)])
def test_wrong_widths_and_unknown_reads_remain_diagnostic(address, width):
    with pytest.raises(Trap):
        Keypad().read(address, width)


@pytest.mark.parametrize('address,width,value', [(BASE, 2, 0), (BASE + 4, 2, 0xFFFF),
                                               (BASE + 0x10, 1, 0), (BASE + 0x10, 4, 0),
                                               (BASE + 0x10, 2, -1), (BASE + 0x10, 2, 0x10000),
                                               (BASE + 0x10, 2, True)])
def test_only_halfword_configuration_writes_are_supported(address, width, value):
    keypad = Keypad()
    with pytest.raises(Trap):
        keypad.write(address, width, value)
    assert keypad.config == 0


def test_snapshot_labels_policy_and_does_not_expose_mutable_contact_history():
    keypad = Keypad()
    keypad.press(2)
    snapshot = keypad.snapshot()
    assert snapshot['physical_wiring_and_debounce'] == 'UNKNOWN'
    snapshot['pressed'].append(4)
    snapshot['recent_edges'][0]['contact'] = 9
    assert keypad.pressed == {2}
    assert keypad.recent_edges[0]['contact'] == 2


@pytest.mark.parametrize('options', [{'on_change': 1}, {'base': BASE + 1}, {'base': -1}])
def test_invalid_configuration_rejected(options):
    with pytest.raises(ValueError):
        Keypad(**options)
