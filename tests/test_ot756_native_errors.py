"""Original error-wrapper execution; no full fatal-handling/phone-boot claim."""
from copy import deepcopy
from types import SimpleNamespace

import pytest
from unicorn import UC_HOOK_CODE

from ot756.native_errors import ENTRY, NativeErrorObserver
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library, architectural_state  # noqa:F401
from test_ot756_text_host import ui  # noqa:F401


def execute_wrapper(m, flagged):
    m.cpu.set_reg(0, 0x12003441)
    m.cpu.set_reg(1, 128 if flagged else 0)
    m.cpu.set_reg(13, 0x55000)
    m.cpu.set_reg(14, 0x03B5E5E9)
    m.cpu.branch(0x03B7EB15)
    before = []
    def at_entry(uc, address, width, data):
        before.append(architectural_state(m))
    first = m.uc.hook_add(UC_HOOK_CODE, at_entry, begin=ENTRY, end=ENTRY)
    observer = NativeErrorObserver(m)
    def stop(uc, address, width, data):
        assert architectural_state(m) == before[-1]
        uc.emu_stop()
    last = m.uc.hook_add(UC_HOOK_CODE, stop, begin=ENTRY, end=ENTRY)
    try:
        m.cpu.run(30)
        assert m.cpu.reg(15) == ENTRY
        return observer
    finally:
        m.uc.hook_del(first);m.uc.hook_del(last)


@pytest.mark.parametrize('flagged', (False, True))
def test_original_wrapper_classifies_flagged_errors_without_changing_cpu_or_native_flow(
        controlled_library, flagged):
    m = controlled_library
    observer = execute_wrapper(m, flagged)
    try:
        before = architectural_state(m), deepcopy(m.board.interrupts.snapshot()), m.instruction_entries
        row = observer.take()
        assert (row is not None) == flagged
        if flagged:
            assert (row['event'], row['error'], row['code']) == (0x12, 0xB441, 0x3441)
            assert row['context']['pc'] == ENTRY
        assert observer.take() is None and observer.count == int(flagged)
        assert (architectural_state(m), m.board.interrupts.snapshot(), m.instruction_entries) == before
    finally:
        observer.close()


def test_changed_original_logger_is_not_advertised_as_a_native_error(controlled_library):
    m = controlled_library
    m.memory.write_code(ENTRY + 0x12, bytes(2))
    observer = NativeErrorObserver(m)
    assert not observer.snapshot()['available'] and observer.hook is None
    assert observer.take() is None
    observer.close()


def test_observer_lifecycle_and_host_records_add_no_machine_fields(controlled_library):
    m = controlled_library
    fields = set(vars(m))
    observer = execute_wrapper(m, True)
    assert set(vars(m)) == fields and observer.snapshot()['observed'] == 1
    observer.close();observer.close()
    assert observer.hook is None and set(vars(m)) == fields


def test_native_error_notice_is_persistent_without_a_guest_stop_or_contact(ui, capsys):
    rows = [dict(event=0x12, code=0x3441)]
    ui.native_errors = SimpleNamespace(take=lambda: rows.pop() if rows else None, close=lambda: None)
    assert ui.after_run('budget_exhausted') == 'budget_exhausted'
    captured = capsys.readouterr()
    assert captured.out == '' and captured.err == '[emulator] Firmware error 0x12:0x3441\n'
    assert ui.notice == 'Firmware error 0x12:0x3441' and ui._notice_deadline is None
    assert ui.status == 'Native firmware reported an error' and not ui.machine.contact_calls
    assert ui.after_run('budget_exhausted') == 'budget_exhausted'


def test_window_cleanup_removes_observer_even_if_typing_cleanup_fails(ui):
    closed = []
    ui.native_errors = SimpleNamespace(close=lambda: closed.append(True))
    def failed(**options):
        raise ValueError('controlled typing cleanup failure')
    ui.text_input.close = failed
    with pytest.raises(ValueError, match='typing cleanup failure'):
        ui.close()
    assert closed == [True] and ui._resources_closed and not ui.pg.display.get_init()


@pytest.mark.parametrize('native_error', (False, True))
def test_audio_backend_error_is_advisory_and_native_error_notice_has_priority(ui, monkeypatch, native_error):
    from ot756 import sound
    ui.machine.board.sound = object()  # Declared host-only output capability.
    errors = ['output device unavailable']
    monkeypatch.setattr(sound, 'take_host_error', lambda machine: errors.pop() if errors else None)
    ui.native_errors = SimpleNamespace(take=lambda: dict(event=0x12, code=1) if native_error else None,
                                      close=lambda: None)
    assert ui.after_run('budget_exhausted') == 'budget_exhausted'
    assert not errors and ui._notice_deadline is None and not ui.machine.contact_calls
    assert ui.notice == ('Firmware error 0x12:0x0001' if native_error else 'Audio: output device unavailable')


def test_live_window_audio_controls_are_host_only(ui, monkeypatch):
    from ot756 import sound
    calls = []
    monkeypatch.setattr(sound, 'set_volume', lambda machine, value: calls.append(('volume', machine, value)))
    monkeypatch.setattr(sound, 'set_muted', lambda machine, value: calls.append(('muted', machine, value)))
    ui.set_volume(0.4)
    ui.set_muted(True)
    assert calls == [('volume', ui.machine, 0.4), ('muted', ui.machine, True)]
    assert not ui.machine.contact_calls and not ui.host_commands


def test_rebind_old_adapter_cleanup_failure_still_attaches_the_validated_replacement(ui):
    from test_ot756_text_host import host_machine
    from ot756.input import KEY_LOGICAL_CODES
    old = ui.machine
    previous = ui.text_input
    replacement = host_machine()
    closed = []
    ui.native_errors = SimpleNamespace(close=lambda: closed.append(True))
    def failed(**options): raise OSError('old typing cleanup failed')
    previous.close = failed
    with pytest.raises(OSError, match='old typing cleanup failed'):
        ui.rebind(replacement)
    assert ui.machine is replacement and ui.text_input is not previous
    assert ui.text_input.machine is replacement and ui.native_errors.machine is replacement
    assert ui._view.source is replacement.board.lcd and ui.display is ui._view and closed == [True]
    ui._apply_keys([(KEY_LOGICAL_CODES['up'], 1, 'new owner')])
    assert replacement.contact_calls == [('up', True)] and not old.contact_calls
