"""Host SIM controls only; no native SIM, phone UI or boot acceptance."""
from types import SimpleNamespace
import json

import pytest

from ot756.window import OT756Window
from ot756 import session, window as window_module
from ot756.cli import main
from ot756.profile import load_runtime_profile
from test_ot756_machine import firmware  # noqa:F401


def host_machine(inserted=False, *, fast_nor=None, large_openwave_heap=None):
    keys = SimpleNamespace(set_host_key=lambda *args: None,
                           release_host_contacts=lambda: None)
    return SimpleNamespace(profile=load_runtime_profile(fast_nor=fast_nor, large_openwave_heap=large_openwave_heap),
        sim_card=SimpleNamespace(inserted=inserted, operator_name='OT756 Lab'),
        board=SimpleNamespace(keypad=keys, lcd=SimpleNamespace(projection=lambda: {'available': False})),
        trace=lambda *args, **kwargs: None)


@pytest.fixture
def window(monkeypatch):
    monkeypatch.setenv('SDL_VIDEODRIVER', 'dummy')
    monkeypatch.setenv('SDL_AUDIODRIVER', 'dummy')
    # Presentation-only fixture: no firmware/CPU/borrowed editor exists.
    def inactive_bridge(machine):
        return SimpleNamespace(set_enabled=lambda enabled: None,
            cancel_pending=lambda: 0, close=lambda **kwargs: None,
            after_run=lambda result: result)
    monkeypatch.setattr(window_module, 'NativeTextInput', inactive_bridge)
    ui = OT756Window(host_machine(), scale=1)
    ui.pg.event.clear()
    yield ui
    ui.close()


def post(ui, kind, **fields):
    ui.pg.event.post(ui.pg.event.Event(kind, **fields))
    assert ui.pump()


def test_fast_nor_hack_uses_the_shared_menu_and_reflects_the_active_profile(window):
    ui, pg = window, window.pg
    assert ui.hack_enabled['fast_nor']
    post(ui, pg.MOUSEBUTTONDOWN, button=1, pos=ui.menu_button.center)
    post(ui, pg.MOUSEBUTTONUP, button=1, pos=ui.menu_button.center)
    item = ui.hack_items['fast_nor']
    assert ui.hack_heading_rect.bottom <= item.top
    assert item.bottom <= ui.hack_items['large_java_heap'].top
    assert ui.hack_items['large_java_heap'].bottom <= ui.menu_items['save_state'].top
    post(ui, pg.MOUSEBUTTONDOWN, button=1, pos=item.center)
    post(ui, pg.MOUSEBUTTONUP, button=1, pos=item.center)
    assert ui.restart_requested is None
    assert ui.take_action() == 'disable_fast_nor_requested'
    assert ui.hack_enabled['fast_nor']

    ui.rebind(host_machine(fast_nor=False))
    assert not ui.hack_enabled['fast_nor']
    post(ui, pg.MOUSEBUTTONDOWN, button=1, pos=ui.menu_button.center)
    post(ui, pg.MOUSEBUTTONUP, button=1, pos=ui.menu_button.center)
    ui.menu_focus = ui.MENU_NAMES.index('hack:fast_nor')
    post(ui, pg.KEYDOWN, key=pg.K_RETURN)
    assert ui.take_action() == 'enable_fast_nor_requested'


def test_larger_heap_hack_starts_unchecked_and_requests_a_live_change(window):
    ui, pg = window, window.pg
    assert ui.hack_enabled['large_java_heap'] is False
    post(ui, pg.MOUSEBUTTONDOWN, button=1, pos=ui.menu_button.center)
    post(ui, pg.MOUSEBUTTONUP, button=1, pos=ui.menu_button.center)
    item = ui.hack_items['large_java_heap']
    post(ui, pg.MOUSEBUTTONDOWN, button=1, pos=item.center)
    post(ui, pg.MOUSEBUTTONUP, button=1, pos=item.center)
    assert ui.restart_requested is None
    assert ui.take_action() == 'enable_java_heap_requested'


def test_document_import_is_available_through_the_chooser_without_a_hack(window):
    ui, pg = window, window.pg
    post(ui, pg.MOUSEBUTTONDOWN, button=1, pos=ui.menu_button.center)
    post(ui, pg.MOUSEBUTTONUP, button=1, pos=ui.menu_button.center)
    assert set(ui.hack_items) == {'fast_nor', 'large_java_heap', 'large_openwave_heap'}
    assert 'screen' not in ui.menu_tabs
    assert '*.xhtml' in dict(ui.spec.file_transfer_types)['HTML documents (beta)']
    ui.rebind(host_machine())
    assert '*.xhtml' in dict(ui.spec.file_transfer_types)['HTML documents (beta)']


@pytest.mark.parametrize('enabled,action', [
    (False, 'enable_openwave_heap_requested'), (True, 'disable_openwave_heap_requested')])
def test_openwave_heap_hack_requests_reboot_and_reflects_current_profile(window, enabled, action):
    ui, pg = window, window.pg
    ui.rebind(host_machine(large_openwave_heap=enabled))
    assert ui.hack_enabled['large_openwave_heap'] is enabled
    post(ui, pg.MOUSEBUTTONDOWN, button=1, pos=ui.menu_button.center)
    post(ui, pg.MOUSEBUTTONUP, button=1, pos=ui.menu_button.center)
    item = ui.hack_items['large_openwave_heap']
    post(ui, pg.MOUSEBUTTONDOWN, button=1, pos=item.center)
    post(ui, pg.MOUSEBUTTONUP, button=1, pos=item.center)
    assert ui.restart_requested == action and ui.take_action() == action
    assert ui.hack_enabled['large_openwave_heap'] is enabled


@pytest.mark.parametrize('operation', ['import_nvram', 'export_nvram', 'delete_nvram'])
def test_nvram_commands_reach_session_with_selected_path(window, operation):
    path = None if operation == 'delete_nvram' else 'chosen.ppnv'
    window.host_commands.append((operation, path))
    assert window.pump()
    assert window.take_action() == operation + '_requested'
    assert window.take_nvram_path() == path and window.take_nvram_path() is None
    assert set(window.nvram_items) == {'import_nvram', 'export_nvram', 'delete_nvram'}


def test_larger_lcd_grows_the_keypad_and_rotation_keeps_both_in_view(window):
    window.set_option('display.rotation_controls', True, notify=False)
    window.resize((1050, 850))
    original_height = window.buttons[0][0].height
    window.set_option('display.scale', 4, notify=False)
    assert window.lcd_rect.size == (512, 640) and window.buttons[0][0].height > original_height

    window.rotate_image(1)
    assert window.scale_mode == 4 and window.scale == 3
    assert window.lcd_rect.size == (480, 384)
    assert window.screen.get_width() <= 1050
    assert all(window.screen.get_rect().contains(rect) for rect, _, _ in window.buttons)

    window.rotate_image(-1)
    assert window.scale == 4 and window.lcd_rect.size == (512, 640)


def test_F9_requests_one_insertion_without_changing_presence_or_card(window):
    ui = window
    card = ui.machine.sim_card
    post(ui, ui.pg.KEYDOWN, key=ui.pg.K_F9, scancode=ui.pg.KSCAN_F9)
    assert ui.take_action() == 'insert_sim_requested'
    assert ui.machine.sim_card is card and card.inserted is False
    assert ui.sim_inserted is False and ui.sim_available is True
    post(ui, ui.pg.KEYDOWN, key=ui.pg.K_F9, scancode=ui.pg.KSCAN_F9, repeat=True)
    assert ui.take_action() is None and card.inserted is False
    post(ui, ui.pg.KEYUP, key=ui.pg.K_F9, scancode=ui.pg.KSCAN_F9)


def test_rebind_adopts_replacement_presence_and_next_F9_requests_ejection(window):
    ui = window
    old = ui.machine
    replacement = host_machine(True)
    ui.rebind(replacement)
    assert ui.machine is replacement and ui.sim_inserted is True
    assert old.sim_card.inserted is False
    post(ui, ui.pg.KEYDOWN, key=ui.pg.K_F9, scancode=ui.pg.KSCAN_F9)
    assert ui.take_action() == 'eject_sim_requested'
    assert replacement.sim_card.inserted is True
    assert ui.sim_inserted is True


@pytest.mark.parametrize('action, options', (
    ('insert_sim_requested', {'sim_inserted': True}),
    ('eject_sim_requested', {'sim_inserted': False}),
    ('reset_requested', {}),
))
def test_session_adopts_only_public_reset_replacement(monkeypatch, tmp_path, action, options):
    before = host_machine(action == 'eject_sim_requested')
    after = host_machine(action == 'insert_sim_requested')
    calls, work = [], []
    def reset(**kwargs):
        calls.append(kwargs)
        return after
    before.reset = reset
    before.run = lambda n: pytest.fail('Retired machine received CPU work')
    after.run = lambda n: work.append(n) or 'budget_exhausted'
    ui = fake_session_ui(monkeypatch, action)
    adopted, result, status, report = session.run_windowed(before,
        {'save_state_directory': str(tmp_path)}, max_quanta=3)
    assert calls == [options] and adopted is after and work == [1]
    assert ui.rebounds == [after] and ui.closed
    assert 'Rebooting phone' in ui.statuses
    assert report['resets'] == 1 and status == 0 and result == 'window_closed'


def test_failed_insertion_reset_keeps_live_machine_and_presence(monkeypatch, tmp_path):
    before = host_machine()
    calls, work = [], []
    def reset(**kwargs):
        calls.append(kwargs)
        raise ValueError('controlled replacement rejection')
    before.reset = reset
    before.run = lambda n: work.append(n) or 'budget_exhausted'
    ui = fake_session_ui(monkeypatch, 'insert_sim_requested')
    adopted, result, status, report = session.run_windowed(before,
        {'save_state_directory': str(tmp_path)}, max_quanta=3)
    assert calls == [{'sim_inserted': True}]
    assert adopted is before and before.sim_card.inserted is False
    assert not ui.rebounds and work == [1] and report['resets'] == 0
    assert 'controlled replacement rejection' in ui.notices
    assert ui.closed and status == 0 and result == 'window_closed'


def fake_session_ui(monkeypatch, action):
    class UI:
        def __init__(self, *args, **kwargs):
            self.open_firmware_path = None
            self.after_run = lambda result: result
            self.text_input = SimpleNamespace(snapshot=lambda: {'active': False, 'pending': 0})
            self.rebounds, self.notices, self.statuses = [], [], []
            self.closed, self.count = False, 0
        def pump(self):
            self.count += 1
            return self.count == 1
        def take_action(self): return action
        def set_savestates(self, states): self.states = states
        def configure_internet_gateway(self, *args, **kwargs): pass
        def set_status(self, status): self.statuses.append(status)
        def set_notice(self, message, **kwargs): self.notices.append(message)
        def set_file_transfer(self, progress): pass
        def rebind(self, machine): self.rebounds.append(machine)
        def close(self): self.closed = True
    ui = UI()
    monkeypatch.setattr(session, 'OT756Window', lambda *args, **kwargs: ui)
    monkeypatch.setattr(session, 'SlotStore',
        lambda machine, *args, **kwargs: SimpleNamespace(machine=machine))
    return ui


@pytest.mark.parametrize('inserted', (False, True))
def test_cli_selects_card_presence_without_atr_or_irq_before_native_initialization(
        firmware, tmp_path, inserted):
    args = [str(firmware), '--headless', '--stop-at', 'RESET_VECTOR',
            '--max-quanta', '1', '--output', str(tmp_path)]
    if not inserted:
        args.append('--no-sim')
    assert main(args) == 0
    summary = json.loads((tmp_path/'summary.json').read_text())
    card = summary['card_channel_transport']
    assert card['inserted'] is inserted and card['powered'] is False
    assert card['pending'] is None and card['event'] is None
    assert card['irq_owned'] is False and card['irq_asserted'] is False
    assert card['card']['resets'] == 0 and card['card']['rx'] == []
    assert card['card']['transactions'] == 0
    assert not summary['interrupts']['causes'] & (1 << 8)


def test_custom_sim_operator_is_clearly_unavailable_before_output(tmp_path, capsys):
    output = tmp_path/'output'
    assert main(['missing.firmware', '--headless', '--operator-name', 'Example',
                 '--output', str(output)]) == 1
    assert 'custom SIM operator names are unavailable' in capsys.readouterr().out
    assert not output.exists()
