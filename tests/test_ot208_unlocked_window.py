"""Dummy SDL routing and external native-table evidence; no real host input."""
import os
from pathlib import Path
import struct

import pytest

from ot208.variant import load_unlocked
from ot208.window import OT208Window, UNLOCKED_BUTTON_ROWS
from tests.test_ot208_window import post, button


@pytest.fixture
def unlocked_window(monkeypatch):
    monkeypatch.setenv('SDL_VIDEODRIVER', 'dummy')
    monkeypatch.setenv('SDL_AUDIODRIVER', 'dummy')
    edges = []
    ui = OT208Window(scale=2, variant='alnl1-unlocked',
                     on_contact=lambda contact, pressed: edges.append((contact, pressed)))
    ui.edges = edges
    ui.pg.event.clear()
    yield ui
    ui.close()


@pytest.mark.parametrize('scan_name,contact', [
    ('KSCAN_RETURN', 15), ('KSCAN_KP_ENTER', 15),
    ('KSCAN_F1', 18), ('KSCAN_F2', 24), ('KSCAN_F3', 7), ('KSCAN_F4', 21),
    ('KSCAN_UP', 16), ('KSCAN_DOWN', 3), ('KSCAN_LEFT', 14), ('KSCAN_RIGHT', 17),
    ('KSCAN_ESCAPE', 6),
    ('KSCAN_1', 11), ('KSCAN_2', 4), ('KSCAN_3', 25), ('KSCAN_4', 10),
    ('KSCAN_5', 1), ('KSCAN_6', 22), ('KSCAN_7', 9), ('KSCAN_8', 2),
    ('KSCAN_9', 23), ('KSCAN_0', 0),
])
def test_unlocked_physical_scancodes_route_contacts_not_printed_characters(unlocked_window, scan_name, contact):
    ui, pg = unlocked_window, unlocked_window.pg
    scan = getattr(pg, scan_name)
    post(ui, pg.KEYDOWN, scancode=scan, key=pg.K_a, unicode='wrong')
    post(ui, pg.KEYDOWN, scancode=scan, repeat=True)
    post(ui, pg.KEYUP, scancode=scan, key=pg.K_z)
    assert ui.edges == [(contact, True), (contact, False)]


def test_unlocked_buttons_cover_native_labels_and_all_fit_the_window(unlocked_window):
    ui = unlocked_window
    assert ui.button_rows == UNLOCKED_BUTTON_ROWS
    assert {label for _, _, label in ui.buttons} == {
        'LSK', 'RSK', 'OK', 'Up', 'Down', 'Left', 'Right', 'Send', 'End', '*', '#', *'0123456789'}
    assert len(ui.buttons) == 21
    for rect, contact, label in ui.buttons:
        assert ui.screen.get_rect().contains(rect)
        assert not rect.colliderect(ui.panel_rect)
    assert ui.screen.get_rect().contains(ui.status_rect)


def test_unlocked_softkey_keyboard_mouse_owners_merge_and_focus_loss_releases(unlocked_window):
    ui, pg = unlocked_window, unlocked_window.pg
    post(ui, pg.KEYDOWN, scancode=pg.KSCAN_F1)
    post(ui, pg.MOUSEBUTTONDOWN, button=1, pos=button(ui, 18).center)
    post(ui, pg.KEYUP, scancode=pg.KSCAN_F1)
    assert ui.edges == [(18, True)]
    post(ui, pg.WINDOWFOCUSLOST)
    assert ui.edges == [(18, True), (18, False)]
    post(ui, pg.MOUSEBUTTONUP, button=1, pos=(-1, -1))
    assert ui.edges == [(18, True), (18, False)]


def test_unlocked_return_and_keypad_enter_remain_independent_owners(unlocked_window):
    ui, pg = unlocked_window, unlocked_window.pg
    for scan in (pg.KSCAN_RETURN, pg.KSCAN_KP_ENTER):
        post(ui, pg.KEYDOWN, scancode=scan)
    post(ui, pg.KEYUP, scancode=pg.KSCAN_RETURN)
    assert ui.edges == [(15, True)]
    assert not post(ui, pg.WINDOWCLOSE)
    assert ui.edges == [(15, True), (15, False)]


@pytest.mark.parametrize('variant', ['', 'unlocked', None, True, 1])
def test_invalid_variant_is_rejected_before_display_initialization(variant):
    with pytest.raises(ValueError, match='variant'):
        OT208Window(on_contact=lambda *args: None, variant=variant)


def test_external_unlocked_matrix_keyinfo_and_factory_labels_prove_every_button():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('external unlocked package is not configured')
    image = load_unlocked(Path(path))[0].data
    base = 0x08000000
    matrix = image[0x0823C1E8 - base:0x0823C1E8 - base + 35]
    codes = struct.unpack_from('<21H', image, 0x082561BC - base)
    pointers = struct.unpack_from('<21I', image, 0x0827650C - base)
    aliases = {'LF': 'Left', 'RT': 'Right', 'Snd': 'Send', 'Dn': 'Down'}
    labels = {}
    for code, pointer in zip(codes, pointers):
        start = pointer - base
        text = image[start:image.index(0, start)].decode('ascii').strip()
        labels[code] = aliases.get(text, text)
    assert len(labels) == 21
    assert set(labels) == set(range(21))
    for row in UNLOCKED_BUTTON_ROWS:
        for label, contact in row:
            driver = matrix[contact]
            native_driver, ui_code = struct.unpack_from('<2H', image, 0x082535CC - base + 8 * driver)
            assert native_driver == driver
            assert labels[ui_code] == label
    # End/power has several native matrix aliases; the host selects the
    # already exercised boot contact6 without inventing an alternate event.
    end_contacts = [contact for contact, driver in enumerate(matrix) if driver == 23]
    assert end_contacts == [6, 13, 20, 27, 34]
