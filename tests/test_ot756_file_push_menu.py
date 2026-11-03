"""Host menu ownership only; native transfer/storage have separate checks."""
from dataclasses import replace
from types import SimpleNamespace
import sys

import pytest

from phoneemu import host_actions
from ot756.window import OT756_WINDOW
from test_ot756_text_host import ui, post  # noqa: F401


def click(ui, rect):
    post(ui, ui.pg.MOUSEBUTTONDOWN, button=1, pos=rect.center)
    post(ui, ui.pg.MOUSEBUTTONUP, button=1, pos=rect.center)
    assert ui.pump()


@pytest.mark.parametrize('method', ('mouse', 'keyboard'))
def test_menu_selection_releases_keys_and_reports_one_device_action(ui, monkeypatch, tmp_path, method):
    source = tmp_path / 'colours.jpg'
    source.write_bytes(b'external image fixture; not a native decoder test')
    monkeypatch.setattr(host_actions, 'choose_phone_file', lambda: str(source))
    ui.text_input.queue_text('12')
    post(ui, ui.pg.KEYDOWN, key=ui.pg.K_UP, scancode=ui.pg.KSCAN_UP, unicode='')
    assert ui.pump()
    assert ui._owners
    click(ui, ui.menu_tabs['file'])
    assert tuple(ui.file_items) == ('open_firmware', 'send_file', 'close')
    assert not ui._owners and not ui.text_input.pending
    if method == 'mouse':
        click(ui, ui.file_items['send_file'])
    else:
        ui.menu_focus = 1
        post(ui, ui.pg.KEYDOWN, key=ui.pg.K_RETURN)
        assert ui.pump()
    assert not ui.closed and not ui.menu_open
    assert ui.take_action() == 'send_file_requested'
    assert ui.take_file_path() == str(source)
    assert ui.take_action() is None and ui.take_file_path() is None


def test_cancelled_or_failed_file_dialog_does_not_stop_phone_or_queue_action(ui, monkeypatch):
    monkeypatch.setattr(host_actions, 'choose_phone_file', lambda: None)
    click(ui, ui.menu_tabs['file'])
    click(ui, ui.file_items['send_file'])
    assert ui.take_action() is None and ui.take_file_path() is None
    assert not ui.closed
    def failed():
        raise OSError('native dialog unavailable')
    monkeypatch.setattr(host_actions, 'choose_phone_file', failed)
    click(ui, ui.menu_tabs['file'])
    click(ui, ui.file_items['send_file'])
    assert ui.take_action() is None and ui.take_file_path() is None
    assert not ui.closed and 'native dialog unavailable' in ui.notice


def test_rebind_discards_unconsumed_host_path(ui, monkeypatch):
    from test_ot756_text_host import host_machine
    monkeypatch.setattr(host_actions, 'choose_phone_file', lambda: 'external.jpg')
    click(ui, ui.menu_tabs['file'])
    click(ui, ui.file_items['send_file'])
    ui.rebind(host_machine())
    assert ui.take_action() is None and ui.take_file_path() is None


def test_other_device_specs_keep_file_transfer_opt_in(ui):
    ui.spec = replace(OT756_WINDOW, file_transfer_supported=False)
    ui._layout()
    assert tuple(ui.file_items) == ('open_firmware', 'close')
    with pytest.raises(ValueError, match='File transfer support'):
        replace(OT756_WINDOW, file_transfer_supported=1)


@pytest.mark.parametrize('outcome', ('selected', 'cancelled', 'failed'))
def test_platform_chooser_always_releases_its_hidden_root(monkeypatch, outcome):
    calls = []
    root = SimpleNamespace(withdraw=lambda: calls.append('hidden'),
        attributes=lambda *args: None, destroy=lambda: calls.append('destroyed'))
    def choose(**options):
        assert options['parent'] is root and options['title'] == 'Send file to phone'
        if outcome == 'failed':
            raise OSError('dialog failed')
        return 'C:/external/colours.jpg' if outcome == 'selected' else ''
    dialog = SimpleNamespace(askopenfilename=choose)
    monkeypatch.setitem(sys.modules, 'tkinter', SimpleNamespace(Tk=lambda: root, filedialog=dialog))
    if outcome == 'failed':
        with pytest.raises(OSError, match='dialog failed'):
            host_actions.choose_phone_file()
    else:
        assert host_actions.choose_phone_file() == ('C:/external/colours.jpg' if outcome == 'selected' else None)
    assert calls == ['hidden', 'destroyed']
