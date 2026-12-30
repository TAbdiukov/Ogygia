"""SDL/window ownership integration only; no CPU, guest editor or firmware run.

The focused target is declared so these checks isolate host event ordering.
Native routing/editor consumption is a separate external-firmware check.
"""
from types import SimpleNamespace
from collections import Counter, deque

import pytest

from ot756 import text_input as native, session, window as window_module
from ot756.profile import load_runtime_profile
from ot756.window import OT756Window


def host_machine():
    calls, held = [], {}
    def contact(name, pressed):
        calls.append((name, pressed))
        if pressed:
            held[name] = True
        else:
            held.pop(name, None)
    keys = SimpleNamespace(set_host_key=contact,
        release_host_contacts=lambda: held.clear(), _host_contacts=held, contacts=set())
    return SimpleNamespace(profile=load_runtime_profile(), heap_requires_restart=lambda name: False,
        sim_card=SimpleNamespace(inserted=False, operator_name='OT756 Lab'),
        board=SimpleNamespace(keypad=keys, timers=SimpleNamespace(epochs=0, elapsed_ticks=0),
            lcd=SimpleNamespace(projection=lambda: {'available': False})),
        trace=lambda *args, **kwargs: None, contact_calls=calls)


@pytest.fixture
def ui(monkeypatch):
    monkeypatch.setenv('SDL_VIDEODRIVER', 'dummy')
    monkeypatch.setenv('SDL_AUDIODRIVER', 'dummy')
    class HostBridge(native.NativeTextInput):
        # Host-only setup: real admission/queue methods, no guest CPU/hook.
        def __init__(self, machine):
            self.machine = machine
            self.enabled, self.supported, self.closed = False, True, False
            self.pending, self.recent = deque(), deque(maxlen=32)
            self.counts = Counter()
            self.active = self.saved = self.return_hook = self._handoff = None
        def after_run(self, result):
            return result
        def close(self, *, disposing=False):
            self.cancel_pending()
            self.closed = True
    monkeypatch.setattr(window_module, 'NativeTextInput', HostBridge)
    window = OT756Window(host_machine(), scale=1,
                         host_settings={'allow_any_input': True})
    # Controlled host-only admission. Original image/code/field proofs are
    # not claimed by this fake display machine and no after_run is invoked.
    window.text_input.supported = True
    target = dict(mode=9, encoding_is_numeric=True, native_numeric_characters='0123456789*#',
                  identity=('declared host target', 1))
    monkeypatch.setattr(native, 'focused_text_target', lambda machine: target)
    window.declared_target = target
    window.pg.event.clear()
    yield window
    window.close()


def post(ui, kind, **fields):
    ui.pg.event.post(ui.pg.event.Event(kind, **fields))


def queued(ui):
    return ''.join(chr(item['codepoint']) for item in ui.text_input.pending)


@pytest.mark.parametrize('boundary', ('focus', 'focus-before-text', 'menu', 'physical'))
def test_text_earlier_in_one_sdl_batch_cannot_reappear_after_cancel(ui, boundary):
    if boundary == 'focus-before-text':
        post(ui, ui.pg.WINDOWFOCUSLOST)
    post(ui, ui.pg.TEXTINPUT, text='12')
    if boundary == 'focus':
        post(ui, ui.pg.WINDOWFOCUSLOST)
    elif boundary == 'menu':
        post(ui, ui.pg.MOUSEBUTTONDOWN, button=1,
             pos=next(iter(ui.menu_tabs.values())).center)
    elif boundary == 'physical':
        post(ui, ui.pg.KEYDOWN, key=ui.pg.K_UP, scancode=ui.pg.KSCAN_UP, unicode='')
    assert ui.pump()
    assert queued(ui) == '' and ui.text_input.active is None
    assert not any(isinstance(command, tuple) and command[0] == 'text_input'
                   for command in ui.host_commands)
    if boundary == 'physical':
        assert ui.machine.contact_calls == [('up', True)]
    else:
        assert ui.machine.contact_calls == []


def test_cancel_filters_text_commands_without_dropping_unrelated_host_actions(ui):
    ui.text_input.queue_text('12')
    ui.host_commands.extend([('text_input', '3'), ('scale', 2), 'sim_toggle'])
    ui._release_all()
    assert queued(ui) == ''
    assert list(ui.host_commands) == [('scale', 2), 'sim_toggle']


def test_main_row_digit_uses_one_text_command_and_no_physical_duplicate(ui):
    post(ui, ui.pg.KEYDOWN, key=ui.pg.K_1, scancode=ui.pg.KSCAN_1, unicode='1')
    post(ui, ui.pg.TEXTINPUT, text='1')
    post(ui, ui.pg.KEYUP, key=ui.pg.K_1, scancode=ui.pg.KSCAN_1)
    assert ui.pump()
    assert queued(ui) == '1' and ui.machine.contact_calls == []
    assert ui.keymap.pressed == {}


@pytest.mark.parametrize('with_scan,unicode', ((True, '1'), (True, ''), (False, '1')))
@pytest.mark.parametrize('arrangement,expected', (('phone', '7'), ('original', '1')))
def test_numpad_stays_physical_and_suppresses_matching_sdl_text(ui, with_scan, unicode, arrangement, expected):
    ui.set_option('input.numpad_arrangement', arrangement)
    key = ui.pg.K_END if with_scan and not unicode else ui.pg.K_KP1
    fields = dict(key=key, unicode=unicode)
    if with_scan:
        fields['scancode'] = ui.pg.KSCAN_KP1
    post(ui, ui.pg.KEYDOWN, **fields)
    post(ui, ui.pg.TEXTINPUT, text='1')
    post(ui, ui.pg.KEYUP, key=key,
         **({'scancode': ui.pg.KSCAN_KP1} if with_scan else {}))
    assert ui.pump()
    assert queued(ui) == ''
    assert ui.machine.contact_calls == [(expected, True), (expected, False)]


def test_unicode_is_not_transliterated_or_reinterpreted_as_a_key(ui):
    post(ui, ui.pg.TEXTINPUT, text='1\uff12\U0001f600\u00e9\x00*#')
    assert ui.pump()
    assert queued(ui) == '1*#'
    assert ui.text_input.counts['rejected'] == 4
    assert ui.machine.contact_calls == []


def test_direct_typing_does_not_turn_printable_c_into_the_back_key(ui):
    post(ui, ui.pg.KEYDOWN, key=ui.pg.K_c, scancode=ui.pg.KSCAN_C, unicode='c')
    post(ui, ui.pg.TEXTINPUT, text='c')
    post(ui, ui.pg.KEYUP, key=ui.pg.K_c, scancode=ui.pg.KSCAN_C)
    assert ui.pump()
    assert queued(ui) == '' and ui.machine.contact_calls == []
    post(ui, ui.pg.KEYDOWN, key=ui.pg.K_BACKSPACE, scancode=ui.pg.KSCAN_BACKSPACE, unicode='\b')
    assert ui.pump()
    assert ui.machine.contact_calls == [('back', True)]


def test_cancelling_host_text_keeps_an_independent_manual_key_owner(ui):
    ui.text_input.queue_text('12')
    ui._apply_keys([(1, True, 'manual')])
    ui.text_input.cancel_pending()
    assert ui.machine.contact_calls == [('1', True)]
    assert ui._owners['1'] == {'manual'}
    ui._apply_keys([(1, False, 'manual')])
    assert ui.machine.contact_calls == [('1', True), ('1', False)]

def test_disable_releases_host_keys_cancels_text_and_restores_main_row_physical_binding(ui):
    post(ui, ui.pg.KEYDOWN, key=ui.pg.K_UP, scancode=ui.pg.KSCAN_UP, unicode='')
    assert ui.pump() and ui._owners == {'up': {'ArrowUp'}}
    ui.text_input.queue_text('12')
    active = ui.text_input.active = dict(phase=0)
    ui.set_option('input.allow_any', False)
    assert queued(ui) == '' and not ui.text_input.enabled
    assert ui.text_input.active is active  # A real native call must finish normally.
    post(ui, ui.pg.KEYDOWN, key=ui.pg.K_2, scancode=ui.pg.KSCAN_2, unicode='2')
    assert ui.pump()
    assert ui.machine.contact_calls == [('up', True), ('up', False), ('2', True)]
    assert ui._owners == {'2': {'Digit2'}}
    assert ui.machine.board.keypad._host_contacts == {'2': True}


def test_state_input_release_and_validated_rebind_discard_old_host_only_work(ui):
    ui.text_input.queue_text('12')
    ui._apply_keys([(1, True, 'manual')])
    old_machine, old_adapter = ui.machine, ui.text_input
    replacement = host_machine()
    ui.rebind(replacement)
    assert ui.machine is replacement and ui.text_input is not old_adapter
    assert old_adapter.pending == type(old_adapter.pending)() and old_adapter.closed is True
    assert ui._owners == {} and not old_machine.board.keypad._host_contacts
    assert not replacement.board.keypad._host_contacts
    assert ui.text_input.enabled and ui.text_input.active is None


@pytest.mark.parametrize('action', ('reset_requested', 'load_state_requested'))
def test_failed_replacement_preserves_queue_until_the_existing_native_stop(ui, monkeypatch, tmp_path, action):
    ui.text_input.queue_text('12')
    live = ui.machine
    checked = []
    def rejected(*args, **kwargs):
        raise ValueError('controlled invalid replacement')
    def ordinary_run(count):
        assert count == 1 and queued(ui) == '12' and ui.machine is live
        checked.append(True)
        return 'CONTROLLED_NATIVE_STOP'
    live.reset = rejected
    live.run = ordinary_run
    states = SimpleNamespace(machine=live, slot=1, load=rejected, occupied_slots=lambda: frozenset())
    monkeypatch.setattr(session, 'SlotStore', lambda *args, **kwargs: states)
    monkeypatch.setattr(session, 'OT756Window', lambda *args, **kwargs: ui)
    actions = iter([action])
    def pump():
        try:
            ui._action = next(actions)
        except StopIteration:
            return False
        return True
    monkeypatch.setattr(ui, 'pump', pump)
    adopted, result, status, report = session.run_windowed(live,
        {'save_state_directory': str(tmp_path)}, max_quanta=1)
    assert checked == [True] and adopted is live and status == 0
    assert result == 'CONTROLLED_NATIVE_STOP'
    assert report['loads'] == report['resets'] == 0
    assert report['direct_typing']['active'] is False
    assert report['direct_typing']['pending'] == 0


def test_ordinary_printable_text_uses_the_native_bridge_queue_without_contacts(ui):
    ui.declared_target['encoding_is_numeric'] = False
    ui.declared_target['native_numeric_characters'] = ''
    post(ui, ui.pg.TEXTINPUT, text='Hello @[]{}é')
    assert ui.pump()
    assert queued(ui) == 'Hello @[]{}é'
    assert ui.machine.contact_calls == [] and ui.text_input.counts['rejected'] == 0
