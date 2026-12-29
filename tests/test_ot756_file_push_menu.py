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
@pytest.mark.parametrize('filename', ('colours.jpg', 'game.jar', 'index.xhtml'))
def test_menu_selection_releases_keys_and_reports_one_device_action(ui, monkeypatch, tmp_path, method, filename):
    source = tmp_path / filename
    source.write_bytes(b'external image fixture; not a native decoder test')
    def choose(filetypes):
        filters = dict(filetypes)
        documents = {'*.xhtml', '*.wml', '*.wmlc', '*.wmlsc'}
        assert set(filters['HTML documents (beta)'].split()) == documents
        assert documents <= set(filters['Phone files'].split())
        return str(source)

    monkeypatch.setattr(host_actions, 'choose_phone_file', choose)
    ui.text_input.queue_text('12')
    post(ui, ui.pg.KEYDOWN, key=ui.pg.K_UP, scancode=ui.pg.KSCAN_UP, unicode='')
    assert ui.pump()
    assert ui._owners
    assert 'send_file' not in ui.file_items
    click(ui, ui.menu_tabs['interfaces'])
    assert tuple(ui.interface_items) == (('', 'send_file'),)
    assert not ui._owners and not ui.text_input.pending
    if method == 'mouse':
        click(ui, ui.interface_items['', 'send_file'])
    else:
        ui.menu_focus = 0
        post(ui, ui.pg.KEYDOWN, key=ui.pg.K_RETURN)
        assert ui.pump()
    assert not ui.closed and not ui.menu_open
    assert ui.take_action() == 'send_file_requested'
    assert ui.take_file_path() == str(source)
    assert ui.take_action() is None and ui.take_file_path() is None


def test_cancelled_or_failed_file_dialog_does_not_stop_phone_or_queue_action(ui, monkeypatch):
    monkeypatch.setattr(host_actions, 'choose_phone_file', lambda _filetypes: None)
    click(ui, ui.menu_tabs['interfaces'])
    click(ui, ui.interface_items['', 'send_file'])
    assert ui.take_action() is None and ui.take_file_path() is None
    assert not ui.closed
    def failed(_filetypes):
        raise OSError('native dialog unavailable')
    monkeypatch.setattr(host_actions, 'choose_phone_file', failed)
    click(ui, ui.menu_tabs['interfaces'])
    click(ui, ui.interface_items['', 'send_file'])
    assert ui.take_action() is None and ui.take_file_path() is None
    assert not ui.closed and 'native dialog unavailable' in ui.notice


def test_rebind_discards_unconsumed_host_path(ui, monkeypatch):
    from test_ot756_text_host import host_machine
    monkeypatch.setattr(host_actions, 'choose_phone_file', lambda _filetypes: 'external.jpg')
    click(ui, ui.menu_tabs['interfaces'])
    click(ui, ui.interface_items['', 'send_file'])
    ui.rebind(host_machine())
    assert ui.take_action() is None and ui.take_file_path() is None


def test_other_device_specs_keep_file_transfer_opt_in(ui):
    ui.spec = replace(OT756_WINDOW, file_transfer_supported=False)
    ui._layout()
    assert 'send_file' not in ui.file_items
    assert 'interfaces' not in ui.menu_tabs and not ui.interface_items
    with pytest.raises(ValueError, match='File transfer support'):
        replace(OT756_WINDOW, file_transfer_supported=1)


@pytest.mark.parametrize('outcome', ('selected', 'cancelled', 'failed'))
def test_platform_chooser_always_releases_its_hidden_root(monkeypatch, outcome):
    calls = []
    root = SimpleNamespace(withdraw=lambda: calls.append('hidden'),
        attributes=lambda *args: None, destroy=lambda: calls.append('destroyed'))
    def choose(**options):
        assert options['parent'] is root and options['title'] == 'Send file to phone'
        filters = dict(options['filetypes'])
        assert tuple(filters) == ('Phone files', 'Images', 'Java apps', 'Sounds', 'All files')
        assert '*.jar' in filters['Phone files'].split() and filters['Java apps'] == '*.jar'
        assert not any('*.jad' in pattern for pattern in filters.values())
        assert '*.mid' in filters['Sounds'] and '*.jpg' in filters['Images']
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


def test_file_action_remains_available_with_an_empty_serial_manager(ui):
    from test_at_interface_ui import attach
    manager, _ = attach(ui, ())
    assert manager.channels == ()
    assert 'interfaces' in ui.menu_tabs
    click(ui, ui.menu_tabs['interfaces'])
    assert tuple(ui.interface_items) == (('', 'send_file'),)
    assert ui.screen.get_rect().contains(ui.interface_menu_rect)
    ui.present()


def test_file_action_coexists_with_serial_submenus_and_restores_root_focus(ui):
    from test_at_interface_ui import attach, channel
    manager, ports = attach(ui, (channel(), channel('second')))
    click(ui, ui.menu_tabs['interfaces'])
    assert tuple(ui.interface_items) == (('first', 'open'), ('second', 'open'), ('', 'send_file'))
    assert ui.screen.get_rect().contains(ui.interface_menu_rect)
    click(ui, ui.interface_items['second', 'open'])
    assert ('', 'send_file') not in ui.interface_items and ('second', 'socket') in ui.interface_items
    assert ui.interface_channel == 'second'
    click(ui, ui.interface_items['', 'back'])
    assert ui.menu_focus == 1 and ('', 'send_file') in ui.interface_items
    assert manager.state('first')['endpoint'] == manager.state('second')['endpoint'] == 'off'
    assert all(not port.received for port in ports.values())
    ui.present()


def test_right_arrow_on_file_leaf_never_opens_the_chooser(ui, monkeypatch):
    monkeypatch.setattr(host_actions, 'choose_phone_file', lambda: pytest.fail('Right arrow selected a leaf action'))
    click(ui, ui.menu_tabs['interfaces'])
    assert tuple(ui.interface_items) == (('', 'send_file'),)
    post(ui, ui.pg.KEYDOWN, key=ui.pg.K_RIGHT)
    assert ui.pump()
    assert ui.menu_group == 'internet' and ui.take_action() is None
