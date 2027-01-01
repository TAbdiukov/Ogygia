"""Passive native receipt checks and host-only keypad rendering/lifetimes."""
import zipfile

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756.key_feedback import NativeKeyFeedback, ROUTER, PRESS, RELEASE
from ot756.input import KEY_LOGICAL_CODES
from ot756.window import REGISTERED_KEY_FILL, REGISTERED_KEY_BORDER
from phoneemu.savestates import export_context, save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_text_host import ui, post, host_machine  # noqa:F401


def receipt(observer, machine, *, code=0x12, event=PRESS, width=2, cpsr=0x33):
    # Declared callback context; full native contact routing is checked by the
    # separate headless continuation recorded in the device guide.
    machine.uc.reg_write(UC_ARM_REG_CPSR, cpsr)
    machine.cpu.set_reg(0, code)
    machine.cpu.set_reg(1, event)
    machine.cpu.branch(ROUTER | (1 if cpsr & 0x20 else 0))
    before = export_context(machine.cpu.save()), machine.board.keypad.summary(), machine.quanta
    observer._observe(machine.uc, ROUTER, width, None)
    assert (export_context(machine.cpu.save()), machine.board.keypad.summary(), machine.quanta) == before


def test_native_press_acknowledges_only_a_current_hold_and_release_clears_it(controlled_library):
    machine = controlled_library
    observer = NativeKeyFeedback(machine)
    assert observer.hook is not None and observer.unavailable_reason is None
    try:
        receipt(observer, machine)
        assert not observer.registered
        observer.set_held(0x12, True)
        assert not observer.registered
        receipt(observer, machine)
        assert observer.registered == {0x12}
        receipt(observer, machine, event=RELEASE)
        assert not observer.registered
        receipt(observer, machine)
        observer.set_held(0x12, False)
        assert not observer.registered
        receipt(observer, machine)  # A late message cannot relight a released key.
        assert not observer.registered
    finally:
        observer.close()


@pytest.mark.parametrize('changes', [
    dict(width=4), dict(cpsr=0x13), dict(cpsr=0x32),
    dict(code=0x13), dict(code=0xFFFF), dict(event=0x1682), dict(event=0x1683),
])
def test_wrong_context_other_keys_and_scan_repeat_messages_do_not_claim_registration(
        controlled_library, changes):
    observer = NativeKeyFeedback(controlled_library)
    try:
        observer.set_held(0x12, True)
        receipt(observer, controlled_library, **changes)
        assert not observer.registered and observer.unavailable_reason is None
    finally:
        observer.close()


def test_changed_native_code_disables_feedback_without_interrupting_the_guest(controlled_library):
    machine = controlled_library
    observer = NativeKeyFeedback(machine)
    try:
        observer.set_held(0x12, True)
        receipt(observer, machine)
        machine.memory.write_code(ROUTER + 4, bytes(2))
        receipt(observer, machine)
        assert observer.unavailable_reason == 'Native key router identity changed'
        assert not observer.registered
        rejected = NativeKeyFeedback(machine)
        assert rejected.hook is None and rejected.unavailable_reason is not None
        rejected.close()
    finally:
        observer.close()


def test_feedback_is_window_local_and_is_not_saved(controlled_library, tmp_path):
    machine = controlled_library
    fields = set(vars(machine))
    observer = NativeKeyFeedback(machine)
    observer.set_held(0x12, True)
    receipt(observer, machine)
    path = tmp_path / 'feedback.ppst'
    save_state(machine, path)
    with zipfile.ZipFile(path) as archive:
        assert b'key_feedback' not in archive.read('manifest.json')
    assert set(vars(machine)) == fields
    observer.close()
    observer.close()
    assert observer.hook is None and not observer.held and not observer.registered


def button(ui, key):
    return next(rect for rect, name, _label in ui.buttons if name == key)


def fill(ui, key):
    rect = button(ui, key)
    return tuple(ui.screen.get_at((rect.left+4, rect.centery)))[:3]


def test_acknowledgement_repaints_before_an_lcd_frame_and_host_release_clears_it(ui):
    pg = ui.pg
    post(ui, pg.KEYDOWN, key=pg.K_RETURN, scancode=pg.KSCAN_RETURN, unicode='')
    assert ui.pump()
    assert ui.key_feedback.held == {KEY_LOGICAL_CODES['select']}
    assert fill(ui, 'select') == (64, 129, 145)
    before = dict(ui.display.frames)
    # Explicit host presentation fixture: the original router observation is
    # covered above; no CPU or native firmware runs in this SDL test.
    ui.key_feedback.registered.add(KEY_LOGICAL_CODES['select'])
    ui.present()
    assert ui.display.frames == before
    assert fill(ui, 'select') == REGISTERED_KEY_FILL
    rect = button(ui, 'select')
    assert tuple(ui.screen.get_at((rect.left+1, rect.centery)))[:3] == REGISTERED_KEY_BORDER
    post(ui, pg.KEYUP, key=pg.K_RETURN, scancode=pg.KSCAN_RETURN)
    assert ui.pump()
    assert not ui.key_feedback.registered and not ui.key_feedback.held
    assert fill(ui, 'select') == (58, 67, 80)


@pytest.mark.parametrize('boundary', ['mouse-release', 'focus', 'menu', 'state', 'rebind', 'close'])
def test_release_and_replacement_boundaries_drop_acknowledgement(ui, boundary):
    pg = ui.pg
    if boundary == 'menu':
        post(ui, pg.KEYDOWN, key=pg.K_RETURN, scancode=pg.KSCAN_RETURN, unicode='')
    else:
        post(ui, pg.MOUSEBUTTONDOWN, button=1, pos=button(ui, 'select').center)
    assert ui.pump()
    previous = ui.key_feedback
    previous.registered.add(KEY_LOGICAL_CODES['select'])
    ui.present()
    assert fill(ui, 'select') == REGISTERED_KEY_FILL
    if boundary == 'mouse-release':
        post(ui, pg.MOUSEBUTTONUP, button=1, pos=button(ui, 'select').center)
        assert ui.pump()
    elif boundary == 'focus':
        post(ui, pg.WINDOWFOCUSLOST)
        assert ui.pump()
    elif boundary == 'menu':
        post(ui, pg.MOUSEBUTTONDOWN, button=1, pos=next(iter(ui.menu_tabs.values())).center)
        assert ui.pump()
    elif boundary == 'state':
        ui.release_state_inputs()
    elif boundary == 'rebind':
        ui.rebind(host_machine())
        assert previous.closed and ui.key_feedback is not previous
    else:
        ui.close()
        assert previous.closed
    assert not previous.registered and not previous.held
    assert not ui._owners


def test_one_of_two_host_owners_releasing_keeps_the_key_acknowledged(ui):
    code = KEY_LOGICAL_CODES['select']
    ui._apply_keys([(code, 1, 'keyboard'), (code, 1, 'mouse')])
    ui.key_feedback.registered.add(code)
    ui._apply_keys([(code, 0, 'keyboard')])
    assert ui.key_feedback.registered == {code} and ui.key_feedback.held == {code}
    ui._apply_keys([(code, 0, 'mouse')])
    assert not ui.key_feedback.registered and not ui.key_feedback.held


def test_physical_release_removes_the_light_while_minimum_guest_hold_is_still_paced(ui):
    ui.set_keypad_clock(lambda: 0.0, owner=ui)
    pg = ui.pg
    post(ui, pg.KEYDOWN, key=pg.K_RETURN, scancode=pg.KSCAN_RETURN, unicode='')
    assert ui.pump()
    ui.key_feedback.registered.add(KEY_LOGICAL_CODES['select'])
    ui.present()
    assert fill(ui, 'select') == REGISTERED_KEY_FILL
    post(ui, pg.KEYUP, key=pg.K_RETURN, scancode=pg.KSCAN_RETURN)
    assert ui.pump()
    assert ui._owners['select']  # Existing virtual-time minimum hold is retained.
    assert fill(ui, 'select') == (58, 67, 80)


def test_rotated_dpad_highlights_the_screen_key_for_the_native_contact(ui):
    ui.rotate_image(1)
    pg = ui.pg
    post(ui, pg.KEYDOWN, key=pg.K_UP, scancode=pg.KSCAN_UP, unicode='')
    assert ui.pump()
    native = ui._screen_key_code('up')
    assert native != KEY_LOGICAL_CODES['up']
    assert ui.key_feedback.held == {native}
    ui.key_feedback.registered.add(native)
    ui.present()
    assert fill(ui, 'up') == REGISTERED_KEY_FILL
    assert fill(ui, 'left') != REGISTERED_KEY_FILL
