"""The shared phone shell drives the same manager as CLI endpoint requests."""
from dataclasses import replace
from types import SimpleNamespace
import socket

import pytest

from phoneemu.at_interfaces import ATChannel, ATInterfaceManager, channels_for
from phoneemu.at_terminal import ATTerminal
from phoneemu.window import SharedPhoneWindow, PhoneWindowSpec
from test_phone_window import FixtureKeys, fixture_display, validate_scale


class BytePort:
    def __init__(self, reason=None, preparation=None):
        self.reason, self.preparation = reason, preparation
        self.received = bytearray()
        self.tx = bytearray()
        self.accept_limit = 4096

    def unavailable_reason(self):
        return self.reason

    def preparation_action(self):
        return self.preparation

    def preparation_label(self):
        return ('Detach cable and reboot' if self.preparation == 'detach_at_cable_requested'
                else 'Attach cable and reboot')

    def receive(self, data):
        accepted = min(len(data), self.accept_limit)
        self.received.extend(data[:accepted])
        return accepted

    def drain_tx(self, limit):
        data = bytes(self.tx[:limit])
        del self.tx[:limit]
        return data

    def reset_host_buffers(self):
        self.tx.clear()


def channel(name='first', **kwargs):
    return ATChannel(name, f'Fixture {name} AT', ('console', 'socket'), 'unused:Adapter', **kwargs)


@pytest.fixture
def ui(monkeypatch):
    monkeypatch.setenv('SDL_VIDEODRIVER', 'dummy')
    monkeypatch.setenv('SDL_AUDIODRIVER', 'dummy')
    spec = PhoneWindowSpec('Fixture phone', FixtureKeys, (('accept', 'cancel'),),
                          {'accept': 'OK', 'cancel': 'C'}, validate_scale,
                          menu_names=('scale',), toolbar_actions=('reset',), keypad_width=180)
    window = SharedPhoneWindow(fixture_display(), spec=spec)
    window.pg.event.clear()
    yield window
    window.close()


def attach(ui, channels, ports=None):
    ports = ports or {entry.id: BytePort() for entry in channels}
    manager = ATInterfaceManager(SimpleNamespace(model_id='fixture'), channels=channels, adapters=ports)
    ui.set_at_interfaces(manager)
    ui.pg.event.clear()
    return manager, ports


def click(ui, rect):
    pg = ui.pg
    pg.event.post(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=rect.center))
    pg.event.post(pg.event.Event(pg.MOUSEBUTTONUP, button=1, pos=rect.center))
    return ui.poll()


def open_interfaces(ui):
    assert click(ui, ui.menu_tabs['interfaces']) == []
    ui.present()


def console_event(ui, terminal, kind, **fields):
    ui.pg.event.post(ui.pg.event.Event(kind, window=terminal.window, **fields))
    return ui.poll()


def test_no_channels_omits_interfaces_and_console_only_omits_socket_settings(ui):
    attach(ui, ())
    assert 'interfaces' not in ui.menu_tabs and not ui.interface_items
    one = replace(channel(), endpoints=('console',))
    attach(ui, (one,))
    assert set(ui.interface_items) == {('first', 'off'), ('first', 'console')}
    assert 'interfaces' in ui.menu_tabs


def test_interfacing_menu_label_and_order_on_color_devices(ui, monkeypatch):
    attach(ui, (channel(),))
    rendered = []
    render = ui.menu_font.render

    def record(text, *args):
        rendered.append(text)
        return render(text, *args)

    monkeypatch.setattr(ui.menu_font, 'render', record)
    ui._draw_menu()
    assert rendered[:6] == ['File', 'Emulation', 'NVRAM', 'Phone', 'Interfacing', 'Help']


def test_capability_rows_allow_independent_channels_and_fit_minimum_window(ui):
    manager, _ = attach(ui, (channel(), channel('second')))
    open_interfaces(ui)
    assert all(ui.screen.get_rect().contains(rect) for rect in ui.menu_tabs.values())
    assert ui.screen.get_rect().contains(ui.interface_menu_rect)
    assert all(ui.screen.get_rect().contains(rect) for rect in ui.interface_items.values())
    assert click(ui, ui.interface_items['first', 'socket']) == []
    assert click(ui, ui.interface_items['second', 'socket']) == []
    assert all(manager.state(name)['endpoint'] == 'socket' for name in ('first', 'second'))
    assert not ui.host_commands and not ui.keymap.pressed
    manager.disable('first')
    ui.present()
    assert manager.state('second')['endpoint'] == 'socket'


def test_interface_panel_grows_for_long_status_and_returns_to_compact_width(ui):
    _, ports = attach(ui, (channel(),))
    open_interfaces(ui)
    assert ui.interface_menu_rect.width == 320

    reason = 'Wired AT is unavailable while UART 0 owns the shared hardware.'
    ports['first'].reason = reason
    ui.present()
    assert 320 < ui.interface_menu_rect.width <= 420
    assert ui.small.size(reason)[0] + 32 <= ui.interface_menu_rect.width
    assert ui.screen.get_rect().contains(ui.interface_menu_rect)

    ports['first'].reason = None
    ui.present()
    assert ui.interface_menu_rect.width == 320


def test_unavailable_channel_is_disabled_and_generic_preparation_is_host_only(ui):
    one = channel(activation_label='Prepare fixture and reset…')
    port = BytePort('Fixture hardware is detached', 'attach_at_cable_requested')
    manager, _ = attach(ui, (one,), {'first': port})
    open_interfaces(ui)
    assert tuple(ui.interface_items)[0] == ('first', 'prepare')
    assert ui.interface_items['first', 'prepare'].bottom < ui.interface_items['first', 'off'].top
    click(ui, ui.interface_items['first', 'console'])
    assert manager.state('first')['endpoint'] == 'off'
    assert ui.interface_error == 'Fixture hardware is detached'
    assert not ui.host_commands
    click(ui, ui.interface_items['first', 'prepare'])
    assert list(ui.host_commands) == ['attach_at_cable_requested']
    assert not ui.menu_open and not ui.keymap.pressed


def test_attached_cable_action_changes_to_detach_above_endpoints_even_when_unavailable(ui):
    one = replace(channel(activation_label='Attach cable and reboot'),
                  endpoints=('console', 'stdio', 'socket'))
    port = BytePort('Factory guard unavailable', 'detach_at_cable_requested')
    manager, _ = attach(ui, (one,), {'first': port})
    open_interfaces(ui)
    assert manager.preparation_label('first') == 'Detach cable and reboot'
    assert tuple(action for name, action in ui.interface_items) == (
        'prepare', 'off', 'console', 'stdio', 'socket', 'settings')
    assert ui.screen.get_rect().contains(ui.interface_menu_rect)
    click(ui, ui.interface_items['first', 'prepare'])
    assert list(ui.host_commands) == ['detach_at_cable_requested']
    assert not port.received and manager.state('first')['endpoint'] == 'off'


def test_command_line_menu_dispatch_is_separate_from_graphical_console(ui, monkeypatch):
    one = replace(channel(), endpoints=('console', 'stdio', 'socket'))
    manager, ports = attach(ui, (one,))
    calls = []
    monkeypatch.setattr(manager, 'enable_stdio', lambda name: calls.append(name))
    monkeypatch.setattr(manager, 'enable_console', lambda name: pytest.fail('Opened graphical Console'))
    open_interfaces(ui)
    click(ui, ui.interface_items['first', 'stdio'])
    assert calls == ['first'] and not ui.menu_open
    assert not ports['first'].received and not ui.host_commands and not ui.keymap.pressed


def test_command_line_unavailable_terminal_error_stays_in_host_menu(ui, monkeypatch):
    manager, _ = attach(ui, (replace(channel(), endpoints=('stdio',)),))
    def unavailable(name):
        raise ValueError('No terminal. Launch from cmd or PowerShell.')
    monkeypatch.setattr(manager, 'enable_stdio', unavailable)
    open_interfaces(ui)
    click(ui, ui.interface_items['first', 'stdio'])
    assert ui.menu_open and 'Launch from cmd' in ui.interface_error
    assert manager.state('first')['endpoint'] == 'off' and not ui.host_commands


def test_cli_started_socket_runtime_state_conflict_error_and_external_close_reflect(ui):
    manager, _ = attach(ui, (channel(),))
    manager.start_requests([('first', 'socket', '127.0.0.1', 0)])
    open_interfaces(ui)
    original = manager.state('first')['address']
    assert original[0] == '127.0.0.1' and original[1] > 0
    click(ui, ui.interface_items['first', 'console'])
    assert 'select Off' in ui.interface_error
    assert manager.state('first')['address'] == original
    signature = ui._at_signature
    manager.disable('first')
    ui.present()
    assert ui._at_signature != signature and manager.state('first')['endpoint'] == 'off'
    assert not ui.host_commands


def test_socket_port_conflict_reports_error_and_retains_off_state(ui):
    manager, _ = attach(ui, (channel(),))
    occupied = socket.socket()
    occupied.bind(('127.0.0.1', 0))
    occupied.listen(1)
    try:
        manager.set_socket_settings('first', '127.0.0.1', occupied.getsockname()[1])
        open_interfaces(ui)
        click(ui, ui.interface_items['first', 'socket'])
        assert manager.state('first')['endpoint'] == 'off'
        assert ui.interface_error and manager.state('first')['last_error']
        ui.present()
    finally:
        occupied.close()


def test_socket_settings_editor_keeps_host_preferences_separate_from_live_state(ui):
    manager, _ = attach(ui, (channel(),))
    open_interfaces(ui)
    click(ui, ui.interface_items['first', 'settings'])
    assert ui.socket_editing == 'first'
    pg = ui.pg
    pg.event.post(pg.event.Event(pg.TEXTINPUT, text='0.0.0.0'))
    assert ui.poll() == []
    pg.event.post(pg.event.Event(pg.KEYDOWN, key=pg.K_TAB))
    pg.event.post(pg.event.Event(pg.TEXTINPUT, text='7150'))
    assert ui.poll() == []
    # Host save-state shortcuts cannot escape this host-only editor.
    pg.event.post(pg.event.Event(pg.KEYDOWN, key=pg.K_F2, scancode=pg.KSCAN_F2))
    assert ui.poll() == [] and not ui.host_commands
    click(ui, ui.socket_save_rect)
    assert manager.socket_settings('first') == ('0.0.0.0', 7150)
    assert manager.host_settings == {'at_socket_host': '0.0.0.0', 'at_socket_port': 7150}
    assert manager.state('first')['endpoint'] == 'off' and ui.socket_editing is None
    assert not ui.keymap.pressed


def test_invalid_socket_settings_stay_in_editor_until_corrected_or_cancelled(ui):
    manager, _ = attach(ui, (channel(),))
    open_interfaces(ui)
    click(ui, ui.interface_items['first', 'settings'])
    ui.socket_host = 'localhost'
    click(ui, ui.socket_save_rect)
    assert ui.socket_editing == 'first' and 'numeric' in ui.socket_error
    assert manager.socket_settings('first') == ('127.0.0.1', 0)
    ui.present()
    click(ui, ui.socket_cancel_rect)
    assert ui.socket_editing is None


def test_keyboard_menu_navigation_uses_capability_rows_and_releases_guest_key(ui):
    manager, _ = attach(ui, (channel(),))
    pg = ui.pg
    pg.event.post(pg.event.Event(pg.KEYDOWN, key=pg.K_a, unicode='a'))
    assert ui.poll() == [('first', 1, 'A')]
    assert click(ui, ui.menu_tabs['interfaces']) == [('first', 0, 'A')]
    pg.event.post(pg.event.Event(pg.KEYDOWN, key=pg.K_DOWN))
    pg.event.post(pg.event.Event(pg.KEYDOWN, key=pg.K_DOWN))
    pg.event.post(pg.event.Event(pg.KEYDOWN, key=pg.K_RETURN))
    assert ui.poll() == []
    assert manager.state('first')['endpoint'] == 'socket'
    assert not ui.keymap.pressed and not ui.host_commands


def test_console_is_single_window_focusable_interactive_and_closes_only_its_channel(ui):
    manager, ports = attach(ui, (channel(), channel('second')))
    manager.enable_socket('second')
    manager.enable_console('first')
    terminal = manager._endpoints['first'][1]
    identifier = terminal.window_id
    manager.enable_console('first')
    assert manager._endpoints['first'][1] is terminal and terminal.window_id == identifier
    ui.pg.event.clear()
    console_event(ui, terminal, ui.pg.TEXTINPUT, text='AT+TEST')
    console_event(ui, terminal, ui.pg.KEYDOWN, key=ui.pg.K_RETURN)
    ports['first'].accept_limit = 2
    for _ in range(4):
        manager.poll()
    assert ports['first'].received == b'AT+TEST\r'
    assert not ui.host_commands and not ui.keymap.pressed
    ports['first'].tx.extend(b'\r\nOK\r\n\r\n+UNSOLICITED: 1\r\n\x01')
    manager.poll()
    assert terminal.output == b'\r\nOK\r\n\r\n+UNSOLICITED: 1\r\n\x01'
    assert terminal._lines() == '\nOK\n\n+UNSOLICITED: 1\n\\x01'
    console_event(ui, terminal, ui.pg.WINDOWCLOSE)
    assert not terminal.connected and not ui.closed
    assert manager.state('first')['endpoint'] == 'off'
    assert manager.state('second')['endpoint'] == 'socket'
    manager.enable_console('first')
    assert manager._endpoints['first'][1].window_id != identifier


@pytest.mark.parametrize('protocol', ('at', 'raw'))
def test_console_displays_native_nul_padding_by_protocol(ui, protocol):
    manager, ports = attach(ui, (channel(protocol=protocol),))
    manager.enable_console('first')
    terminal = manager._endpoints['first'][1]

    padded = 'Plaats SIM'.encode('utf-16le')
    prefix = b'+EIND: 128\r\n\r\n1,(87,82),10,'
    suffix = b'\r\nAT\r\r\nOK\r\n'
    for fragment in (prefix + padded[:1], padded[1:] + suffix):
        ports['first'].tx.extend(fragment)
        manager.poll()

    assert terminal.output == prefix + padded + suffix
    label = 'P l a a t s   S I M ' if protocol == 'at' else padded.decode('ascii').replace('\0', r'\x00')
    assert terminal._lines() == f'+EIND: 128\n\n1,(87,82),10,{label}\nAT\n\nOK\n'


def test_ot756_console_distinguishes_guest_connection_from_input_queue(ui, monkeypatch):
    from ot756 import native_at
    from ot756.uart_interface import WiredATInterface

    guest = SimpleNamespace(requested=False, active=None, connection=None, last_error=None,
                            ready=lambda: None, close=lambda: None)
    guest.request = lambda: setattr(guest, 'requested', True) if guest.connection is None else None
    monkeypatch.setattr(native_at, 'NativeATService', lambda machine: guest)
    port = WiredATInterface(None)
    wire = BytePort()
    monkeypatch.setattr(port, 'unavailable_reason', lambda: None)
    monkeypatch.setattr(port, '_port', lambda: SimpleNamespace(
        receive=lambda index, data: wire.receive(data),
        drain_tx=lambda index, limit: wire.drain_tx(limit)))
    manager, _ = attach(ui, (channel('wired'),), {'wired': port})
    manager.enable_console('wired')
    terminal = manager._endpoints['wired'][1]
    manager.poll()
    assert 'first command opens' in terminal.status and not guest.requested

    terminal.pending.extend(b'AT\r')
    manager.poll()
    assert terminal.status == 'Waiting to open the guest AT connection…'
    guest.active = {}
    manager.poll()
    assert terminal.status == 'Opening the guest AT connection…'
    guest.active, guest.requested, guest.connection = None, False, 1
    manager.poll()
    assert terminal.status == 'Guest AT opened. Waiting for UART…'
    assert terminal.pending == b'AT\r' and not wire.received

    guest.ready = lambda: {'connection': 1}
    wire.accept_limit = 0
    manager.poll()
    assert terminal.status == 'Sending queued input…'
    wire.accept_limit = 4096
    manager.poll()
    assert wire.received == b'AT\r' and not terminal.pending
    assert terminal.status == 'Connected to original firmware'
    manager.disable('wired')
    manager.enable_console('wired')
    manager.poll()
    assert manager._endpoints['wired'][1].status == 'Connected to original firmware'
    assert not guest.requested


def test_console_keyboard_and_resize_events_do_not_resize_or_press_phone(ui):
    manager, _ = attach(ui, (channel(),))
    manager.enable_console('first')
    terminal = manager._endpoints['first'][1]
    ui.pg.event.clear()
    size = ui.screen.get_size()
    pg = ui.pg
    console_event(ui, terminal, pg.KEYDOWN, key=pg.K_F2, scancode=pg.KSCAN_F2)
    console_event(ui, terminal, pg.KEYDOWN, key=pg.K_a, unicode='a')
    console_event(ui, terminal, pg.WINDOWRESIZED, x=900, y=700)
    assert not ui.host_commands and not ui.keymap.pressed and ui.screen.get_size() == size


def test_closing_host_menu_keeps_sdl_text_input_active_for_focused_console(ui, monkeypatch):
    manager, _ = attach(ui, (channel(),))
    manager.enable_console('first')
    terminal = manager._endpoints['first'][1]
    monkeypatch.setattr(ATTerminal, 'focused', property(lambda self: self.connected))
    calls = []
    monkeypatch.setattr(ui.pg.key, 'start_text_input', lambda: calls.append('start'))
    monkeypatch.setattr(ui.pg.key, 'stop_text_input', lambda: calls.append('stop'))
    ui.menu_open = True
    ui._close_menu()
    assert manager.console_focused and calls == ['start']
    calls.clear()
    manager.enable_console('first')
    ui._close_menu()
    assert calls == ['start', 'start']
    manager.disable('first')
    ui._sync_text_input()
    assert calls[-1] == 'stop' and not manager.console_focused


def test_late_events_from_closed_console_do_not_reach_an_independent_console_or_phone(ui):
    manager, _ = attach(ui, (channel(), channel('second')))
    manager.enable_console('first')
    manager.enable_console('second')
    terminal = manager._endpoints['first'][1]
    other = manager._endpoints['second'][1]
    pg = ui.pg
    pg.event.clear()
    pg.event.post(pg.event.Event(pg.WINDOWCLOSE, window=terminal.window))
    pg.event.post(pg.event.Event(pg.TEXTINPUT, window=terminal.window, text='STALE'))
    pg.event.post(pg.event.Event(pg.KEYDOWN, window=terminal.window, key=pg.K_F2, scancode=pg.KSCAN_F2))
    assert ui.poll() == []
    assert manager.state('first')['endpoint'] == 'off' and other.line == ''
    assert manager.state('second')['endpoint'] == 'console' and not ui.closed
    assert not ui.host_commands and not ui.keymap.pressed


def test_retired_sdl_window_reports_error_releases_owner_and_can_reopen(ui):
    manager, _ = attach(ui, (channel(),))
    manager.enable_console('first')
    terminal = manager._endpoints['first'][1]
    terminal.window.destroy()
    terminal.dirty = True
    assert not terminal.focused
    manager.poll()
    assert manager.state('first')['endpoint'] == 'off'
    assert 'display failed' in manager.state('first')['last_error']
    assert not terminal.connected
    manager.enable_console('first')
    assert manager.state('first')['endpoint'] == 'console' and manager.state('first')['last_error'] is None


def test_console_editor_history_byte_limits_and_shutdown_discard_pending_input(ui):
    manager, ports = attach(ui, (channel(),))
    manager.enable_console('first')
    terminal = manager._endpoints['first'][1]
    pg = ui.pg
    ui.pg.event.clear()
    console_event(ui, terminal, pg.TEXTINPUT, text='Aé')
    console_event(ui, terminal, pg.KEYDOWN, key=pg.K_LEFT)
    console_event(ui, terminal, pg.TEXTINPUT, text='T')
    console_event(ui, terminal, pg.KEYDOWN, key=pg.K_RETURN)
    assert terminal.pending == b'AT\xe9\r'
    console_event(ui, terminal, pg.KEYDOWN, key=pg.K_UP)
    assert terminal.line == 'ATé'
    console_event(ui, terminal, pg.TEXTINPUT, text='😀')
    assert terminal.last_error and terminal.line == 'ATé'
    terminal.pending = bytearray(b'x' * terminal.INPUT_LIMIT)
    console_event(ui, terminal, pg.KEYDOWN, key=pg.K_RETURN)
    assert len(terminal.pending) == terminal.INPUT_LIMIT and 'queue is full' in terminal.last_error
    ui.close()
    assert manager.state('first')['endpoint'] == 'off' and not terminal.pending
    assert not ports['first'].received


def test_console_reports_missing_display_instead_of_starting_python_console():
    import pygame
    pygame.display.quit()
    with pytest.raises(ValueError, match='graphical phone window'):
        ATTerminal(channel(), lambda: None)


def test_interface_submenus_keep_endpoint_ownership_and_settings_independent(ui):
    ui.spec = replace(ui.spec, interface_submenus=True)
    manager, ports = attach(ui, (channel(), channel('second')))
    open_interfaces(ui)
    assert tuple(ui.interface_items) == (('first', 'open'), ('second', 'open'))
    click(ui, ui.interface_items['first', 'open'])
    assert ui.interface_channel == 'first'
    assert ('second', 'socket') not in ui.interface_items
    click(ui, ui.interface_items['first', 'settings'])
    assert ui.socket_editing == 'first'
    click(ui, ui.socket_cancel_rect)
    assert ui.interface_channel == 'first'
    click(ui, ui.interface_items['first', 'socket'])
    assert manager.state('first')['endpoint'] == 'socket'
    click(ui, ui.interface_items['', 'back'])
    click(ui, ui.interface_items['second', 'open'])
    click(ui, ui.interface_items['second', 'socket'])
    assert manager.state('second')['endpoint'] == 'socket'
    click(ui, ui.interface_items['second', 'off'])
    assert manager.state('first')['endpoint'] == 'socket'
    assert not ui.host_commands and all(not port.received for port in ports.values())
    ui.present()


def test_interface_submenu_keyboard_back_and_reopening_release_guest_input(ui):
    ui.spec = replace(ui.spec, interface_submenus=True)
    manager, _ = attach(ui, (channel(), channel('second')))
    pg = ui.pg
    pg.event.post(pg.event.Event(pg.KEYDOWN, key=pg.K_a, unicode='a'))
    assert ui.poll() == [('first', 1, 'A')]
    assert click(ui, ui.menu_tabs['interfaces']) == [('first', 0, 'A')]
    for key in (pg.K_RIGHT, pg.K_DOWN, pg.K_DOWN, pg.K_DOWN, pg.K_RETURN):
        pg.event.post(pg.event.Event(pg.KEYDOWN, key=key))
    assert ui.poll() == [] and manager.state('first')['endpoint'] == 'socket'
    pg.event.post(pg.event.Event(pg.KEYDOWN, key=pg.K_ESCAPE))
    assert ui.poll() == [] and ui.menu_open and ui.interface_channel is None
    click(ui, ui.interface_items['second', 'open'])
    pg.event.post(pg.event.Event(pg.KEYDOWN, key=pg.K_LEFT))
    assert ui.poll() == [] and ui.menu_open and ui.interface_channel is None and ui.menu_focus == 1
    click(ui, ui.interface_items['first', 'open'])
    click(ui, ui.menu_tabs['interfaces'])
    assert not ui.menu_open and ui.interface_channel is None
    open_interfaces(ui)
    assert ('first', 'open') in ui.interface_items and not ui.keymap.pressed


def test_ot756_three_interface_submenus_do_not_inflate_its_window(ui):
    from ot756.window import OT756_WINDOW
    window = SharedPhoneWindow(fixture_display((128, 160)), spec=OT756_WINDOW)
    try:
        before = window.screen.get_height()
        attach(window, channels_for('alcatel-ot756'))
        assert window.screen.get_height() == before < 656
        open_interfaces(window)
        assert tuple(window.interface_items) == (('wired', 'open'), ('uart0', 'open'), ('uart1', 'open'), ('', 'send_file'))
        for name in ('wired', 'uart0', 'uart1'):
            click(window, window.interface_items[name, 'open'])
            assert window.screen.get_rect().contains(window.interface_menu_rect)
            assert all(window.screen.get_rect().contains(rect) for rect in window.interface_items.values())
            window.present()
            click(window, window.interface_items['', 'back'])
    finally:
        window.close()


def test_ot715_wired_submenu_shows_the_cable_status_once_and_explains_the_next_step(ui, monkeypatch):
    from ot715.input import Keypad
    from ot715.window import OT715Window
    from phoneemu.menu_bar import MENU_FOCUS, MENU_TEXT
    from test_at_device_adapters import wired_machine

    machine = wired_machine(cable=False)
    machine.model_id = 'alcatel-ot715'
    manager = ATInterfaceManager(machine)
    window = OT715Window(fixture_display((100, 150)), Keypad(), scale=1)
    try:
        window.set_at_interfaces(manager)
        rendered = []
        render = window.small.render

        def record(text, antialias, color):
            rendered.append((text, color))
            return render(text, antialias, color)

        monkeypatch.setattr(window.small, 'render', record)
        open_interfaces(window)
        assert tuple(window.interface_items) == (('wired', 'open'), ('', 'send_file'))
        status = ('Virtual cable disconnected.', (255, 183, 143))
        hint = ('After rebooting, reopen Wired AT to connect.', (177, 187, 201))
        assert status in rendered and hint not in rendered
        assert window.interface_menu_rect.size == (320, 106)
        row = window.interface_items['wired', 'open']
        nvram_row = window.nvram_items['import_nvram']
        assert (row.top, row.height) == (nvram_row.top, nvram_row.height)
        label = window.menu_font.render('Wired AT', True, MENU_TEXT)
        label_rect = label.get_rect(midleft=(row.left + 8, row.centery))
        actual = window.screen.subsurface(label_rect)
        expected = actual.copy()
        expected.fill(MENU_FOCUS)
        expected.blit(label, (0, 0))
        assert window.pg.image.tobytes(actual, 'RGB') == window.pg.image.tobytes(expected, 'RGB')

        click(window, window.interface_items['wired', 'open'])
        assert window.interface_channel == 'wired'
        assert window.interface_menu_rect.width == 320
        assert window.screen.get_rect().contains(window.interface_menu_rect)
        assert tuple(action for _, action in window.interface_items) == (
            'back', 'prepare', 'off', 'console', 'stdio', 'socket', 'settings')
        assert click(window, window.interface_items['wired', 'console']) == []
        assert manager.state('wired')['endpoint'] == 'off' and not window.host_commands
        rendered.clear()
        window.present()
        assert rendered.count(status) == 1 and rendered.count(hint) == 1
        assert ('Attach cable and reboot', (238, 242, 249)) in rendered
        button = window.interface_items['wired', 'prepare']
        assert tuple(window.screen.get_at((button.left + 5, button.centery)))[:3] == (47, 90, 110)

        click(window, window.interface_items['', 'back'])
        click(window, window.interface_items['wired', 'open'])
        assert click(window, window.interface_items['wired', 'prepare']) == []
        assert list(window.host_commands) == ['attach_at_cable_requested']
        assert not window.menu_open

        machine.profile.serial_cable = True
        window.set_at_interfaces(manager)
        rendered.clear()
        open_interfaces(window)
        click(window, window.interface_items['wired', 'open'])
        window.present()
        assert status not in rendered and hint not in rendered
        assert ('Select Off before switching connections.', (177, 187, 201)) in rendered
        assert manager.preparation_label('wired') == 'Detach cable and reboot'
    finally:
        window.close()


def test_ot208_ports_automatically_fold_in_the_shared_window(ui):
    assert not ui.spec.interface_submenus
    channels = channels_for('alcatel-ot208')
    attach(ui, channels)
    open_interfaces(ui)
    ports = ('wired', 'uart0', 'uart1')
    assert tuple(ui.interface_items) == tuple((name, 'open') for name in ports)
    for channel in channels:
        name = channel.id
        click(ui, ui.interface_items[name, 'open'])
        assert ui.interface_channel == name
        actions = ('off', 'console', 'stdio', 'socket', 'settings')
        if channel.activation_label:
            actions += ('prepare',)
        assert set(ui.interface_items) == {('', 'back')} | {(name, action) for action in actions}
        assert ui.screen.get_rect().contains(ui.interface_menu_rect)
        ui.pg.event.post(ui.pg.event.Event(ui.pg.KEYDOWN, key=ui.pg.K_LEFT))
        assert ui.poll() == [] and ui.interface_channel is None
    assert not ui.host_commands

def test_ot715_send_file_uses_media_filter_and_shared_menu(ui, monkeypatch, tmp_path):
    from ot715.file_transfer import FILE_TYPES
    from ot715.input import Keypad
    from ot715.window import OT715Window
    from phoneemu import host_actions

    selected = tmp_path / 'Ringtone.seq'
    selected_filters = []

    def choose(filetypes):
        selected_filters.append(filetypes)
        return selected

    monkeypatch.setattr(host_actions, 'choose_phone_file', choose)
    window = OT715Window(fixture_display((100, 150)), Keypad(), scale=1)
    try:
        open_interfaces(window)
        click(window, window.interface_items['', 'send_file'])
        assert window.pump()
        assert window.take_action() == 'send_file_requested'
        assert window.take_file_path() == selected
        assert selected_filters == [FILE_TYPES]
        assert not window.menu_open
    finally:
        window.close()
