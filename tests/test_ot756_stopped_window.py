"""Stopped phones/errors retain host controls; fake-host cases do no CPU work."""
import json
from types import SimpleNamespace

import pytest

from ot756 import session
from phoneemu import crash_report
from phoneemu.errors import MissingSaveStateError, Trap
from test_ot756_cli_defaults import window_fixture
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_normal_shutdown import enter, finish, protected


@pytest.mark.parametrize('error', (Trap('native guard'), ValueError('invalid peripheral'),
                                  OSError('host endpoint'), RuntimeError('unexpected runtime')))
def test_execution_errors_keep_window_open_and_never_retry_guest(monkeypatch, tmp_path, capsys, error):
    reports = tmp_path / 'crashreports'
    monkeypatch.setattr(crash_report, 'report_directory', lambda: reports)
    m, _, ui, calls, settings = window_fixture(monkeypatch, tmp_path, [None] * 5)
    polls = []
    def failed(count):
        calls.append(('failed', count))
        raise error
    m.run = failed
    ui.release_state_inputs = lambda: polls.append('released')
    _, result, status, host = session.run_windowed(m, settings, max_quanta=0)
    assert calls == [('failed', 1)] and status == 1 and str(error) in result
    assert ui.closed and len(polls) == 1 and host['requested_opportunities'] == 1
    assert ui.notices[-1].endswith(str(error)) and host['errors'][0]['origin'] == 'execution'
    assert any('Emulation stopped' in value for value in ui.statuses)
    captured = capsys.readouterr()
    report, = reports.iterdir()
    assert str(report) in captured.out and captured.err == '[Ogygia] ' + result + '\n'
    assert json.loads(report.read_text(encoding='utf8'))['error']['message'] == str(error)


@pytest.mark.parametrize('action', ('reset_requested', 'load_state_requested'))
def test_same_trap_after_successful_recovery_is_reported_again(monkeypatch, tmp_path, capsys, action):
    reports = tmp_path / 'crashreports'
    monkeypatch.setattr(crash_report, 'report_directory', lambda: reports)
    m, replacement, ui, calls, settings = window_fixture(
        monkeypatch, tmp_path, [None, action, None])
    def failed(count):
        calls.append(('failed', count))
        raise Trap('same native failure')
    m.run = replacement.run = failed
    _, result, status, host = session.run_windowed(m, settings, max_quanta=0)
    assert status == 1 and result == 'same native failure'
    assert calls == [('failed', 1)] * 2 and host['resets'] + host['loads'] == 1
    assert len(host['errors']) == 1 and ui.notices[-1] == result
    assert len(list(reports.glob('*.json'))) == 2
    assert capsys.readouterr().err == '[Ogygia] same native failure\n' * 2


@pytest.mark.parametrize('action', ('reset_requested', 'load_state_requested'))
def test_reset_and_load_resume_after_a_retained_execution_error(monkeypatch, tmp_path, action):
    m, replacement, ui, calls, settings = window_fixture(
        monkeypatch, tmp_path, [None, None, action, None])
    def failed(count):
        calls.append(('failed', count))
        raise Trap('old native failure')
    m.run = failed
    adopted, result, status, host = session.run_windowed(m, settings, max_quanta=0)
    assert adopted is replacement and result == 'window_closed' and status == 0
    assert calls == [('failed', 1), ('new', 1), ('new', 1)]
    assert host['resets'] + host['loads'] == 1 and len(host['errors']) == 1


@pytest.mark.parametrize('where', ('start', 'before-run', 'after-run'))
def test_interface_errors_pause_guest_and_endpoint_polling_until_host_close(monkeypatch, tmp_path, where):
    m, _, ui, calls, settings = window_fixture(monkeypatch, tmp_path, [None] * 5)
    polls = []
    ui.set_at_interfaces = lambda value: None
    def start(requests):
        if where == 'start': raise OSError('interface start failed')
    def poll():
        polls.append(True)
        if where == 'before-run' or where == 'after-run' and len(polls) == 2:
            raise Trap('interface poll failed')
    interfaces = SimpleNamespace(start_requests=start, poll=poll, snapshot=lambda: {})
    _, result, status, host = session.run_windowed(m, settings, max_quanta=0, interfaces=interfaces)
    assert status == 1 and 'interface' in result and ui.closed and ui.notices
    assert calls == ([('old', 1)] if where == 'after-run' else [])
    assert len(polls) == {'start': 0, 'before-run': 1, 'after-run': 2}[where]


def test_window_poll_error_is_visible_while_later_host_close_still_works(monkeypatch, tmp_path):
    m, _, ui, calls, settings = window_fixture(monkeypatch, tmp_path, [None] * 3)
    pump = ui.pump
    attempts = []
    def once():
        attempts.append(True)
        if len(attempts) == 1: raise ValueError('invalid display projection')
        return pump()
    ui.pump = once
    _, result, status, host = session.run_windowed(m, settings, max_quanta=0)
    assert ui.closed and len(attempts) == 5 and not calls
    assert status == 1 and result == 'invalid display projection'
    assert host['errors'] == [dict(origin='window', reason=result)]


def test_adopted_replacement_error_retains_the_new_machine_and_host_controls(monkeypatch, tmp_path):
    m, replacement, ui, calls, settings = window_fixture(
        monkeypatch, tmp_path, ['reset_requested', None, None])
    def rebind(machine):
        assert machine is replacement
        raise OSError('replacement display failed')
    ui.rebind = rebind
    adopted, result, status, host = session.run_windowed(m, settings, max_quanta=0)
    assert adopted is replacement and status == 1 and result == 'replacement display failed'
    assert not calls and ui.closed and host['resets'] == 1


def test_persistent_old_display_failure_cannot_hide_an_already_collected_reset(monkeypatch, tmp_path):
    m, replacement, ui, calls, settings = window_fixture(
        monkeypatch, tmp_path, [None, 'reset_requested', None])
    original_pump = ui.pump
    rebound = []
    ui.rebind = rebound.append
    def pump():
        active = original_pump()
        if active and not rebound:
            raise ValueError('old LCD projection remains invalid')
        return active
    ui.pump = pump
    adopted, result, status, host = session.run_windowed(m, settings, max_quanta=0)
    assert adopted is replacement and result == 'window_closed' and status == 0
    assert rebound == [replacement] and calls == [('new', 1), ('new', 1)]
    assert host['resets'] == 1 and len(host['errors']) == 1 and ui.closed


def test_diagnostic_trace_failure_cannot_hide_the_original_visible_error(monkeypatch, tmp_path, capsys):
    m, _, ui, calls, settings = window_fixture(monkeypatch, tmp_path, [None] * 3)
    def trace(*args, **kwargs): raise OSError('trace storage failed')
    def failed(count):
        calls.append(count)
        raise Trap('original CPU guard')
    m.trace, m.run = trace, failed
    _, result, status, host = session.run_windowed(m, settings, max_quanta=0)
    assert calls == [1] and status == 1 and result == 'original CPU guard'
    assert ui.notices[-1] == result and host['errors'][0]['reason'] == result
    assert capsys.readouterr().err == '[Ogygia] original CPU guard\n'


def test_actual_original_power_sequence_retains_window_without_more_cpu_or_time(
        controlled_library, monkeypatch, tmp_path):
    m = controlled_library
    enter(m); finish(m)  # Actual original normal-call/prepare/poll/off instructions.
    before = protected(m)
    _, _, ui, _, settings = window_fixture(monkeypatch, tmp_path, [None] * 4)
    calls = []
    run = m.run
    def observed(count):
        calls.append(count)
        return run(count)
    monkeypatch.setattr(m, 'run', observed)
    _, result, status, host = session.run_windowed(m, settings, max_quanta=0)
    assert result == 'POWER_OFF' and status == 0 and ui.closed
    assert calls == [1] and protected(m) == before
    assert any('Phone is off' in text for text in ui.statuses)
    assert host['requested_opportunities'] == 1 and not host['errors']


def test_window_close_retires_host_audio_even_if_presentation_cleanup_fails(monkeypatch, tmp_path):
    from ot756 import sound
    m, _, ui, calls, settings = window_fixture(monkeypatch, tmp_path, [])
    m.board = SimpleNamespace(sound=object())
    closed = []
    monkeypatch.setattr(sound, 'close_host', closed.append)
    def failed(): raise OSError('display cleanup')
    ui.close = failed
    adopted, result, status, host = session.run_windowed(m, settings, max_quanta=0)
    assert adopted is m and status == 1 and 'display cleanup' in result
    assert closed == [m] and not calls


def test_execution_error_stops_existing_host_audio_and_preserves_original_failure(monkeypatch, tmp_path):
    from ot756 import sound
    m, _, ui, calls, settings = window_fixture(monkeypatch, tmp_path, [None] * 3)
    m.board = SimpleNamespace(sound=object())
    stopped = []
    def failed(count):
        calls.append(('failed', count))
        raise Trap('original native error')
    def stop(machine):
        stopped.append(machine)
        raise OSError('secondary output cleanup error')
    m.run = failed
    monkeypatch.setattr(sound, 'stop_host', stop)
    monkeypatch.setattr(sound, 'close_host', lambda machine: None)
    _, result, status, host = session.run_windowed(m, settings, max_quanta=0)
    assert stopped == [m] and calls == [('failed', 1)]
    assert result == 'original native error' and status == 1
    assert ui.notices[-1] == result and host['errors'] == [dict(origin='execution', reason=result)]


@pytest.mark.parametrize('result,stops', [('LCD_STARTUP_FRAME', 1), ('POWER_OFF', 0)])
def test_successful_stop_pauses_host_audio_without_repeating_native_power_off_cleanup(
        monkeypatch, tmp_path, result, stops):
    from ot756 import sound
    m, _, ui, calls, settings = window_fixture(monkeypatch, tmp_path, [None] * 4, results=[result])
    native = dict(payload=b'native stream', phase='playing', clock=17)
    m.board = SimpleNamespace(sound=native)
    stopped = []
    monkeypatch.setattr(sound, 'stop_host', stopped.append)
    monkeypatch.setattr(sound, 'close_host', lambda machine: None)
    observed = []
    ui.after_run = lambda value: observed.append((value, len(stopped))) or value
    _, actual, status, host = session.run_windowed(m, settings, max_quanta=0)
    assert actual == result and status == 0 and calls == [('old', 1)]
    assert stopped == [m] * stops and observed == [(result, stops)]
    assert native == dict(payload=b'native stream', phase='playing', clock=17)
    assert ui.closed and not host['errors']


def test_window_budget_stops_audio_before_notice_drain_and_performs_no_more_guest_work(monkeypatch, tmp_path):
    from ot756 import sound
    m, _, ui, calls, settings = window_fixture(monkeypatch, tmp_path, [None] * 5)
    m.board = SimpleNamespace(sound=object())
    stopped = []
    monkeypatch.setattr(sound, 'stop_host', stopped.append)
    monkeypatch.setattr(sound, 'close_host', lambda machine: None)
    observed = []
    ui.after_run = lambda value: observed.append(len(stopped)) or value
    _, result, status, host = session.run_windowed(m, settings, max_quanta=2)
    assert result == 'budget_exhausted' and status == 2
    assert calls == [('old', 1), ('old', 1)] and stopped == [m] and observed == [0, 1]
    assert host['requested_opportunities'] == 2 and ui.closed


def test_pause_backend_failure_is_persistent_advisory_and_preserves_stop_result(monkeypatch, tmp_path):
    from ot756 import sound
    m, _, ui, calls, settings = window_fixture(monkeypatch, tmp_path, [None] * 3,
        results=['LCD_STARTUP_FRAME'])
    m.board = SimpleNamespace(sound=object())
    def failed(machine): raise OSError('output stop failed')
    monkeypatch.setattr(sound, 'stop_host', failed)
    monkeypatch.setattr(sound, 'close_host', lambda machine: None)
    notices = []
    ui.set_notice = lambda text, **options: notices.append((text, options))
    _, result, status, host = session.run_windowed(m, settings, max_quanta=0)
    assert result == 'LCD_STARTUP_FRAME' and status == 0 and calls == [('old', 1)]
    assert notices[-1] == ('Audio: output stop failed', {'timeout': None})
    assert not host['errors']


def test_successful_load_closes_only_the_old_output_before_replacement_work(monkeypatch, tmp_path):
    from ot756 import sound
    m, replacement, ui, calls, settings = window_fixture(monkeypatch, tmp_path,
        ['load_state_requested', None])
    for owner in (m, replacement): owner.board = SimpleNamespace(sound=object())
    closed = []
    rebind = ui.rebind
    ui.rebind = lambda owner: (setattr(ui, 'machine', owner), rebind(owner))
    monkeypatch.setattr(sound, 'close_host', closed.append)
    monkeypatch.setattr(sound, 'take_host_error', lambda owner: None)
    original = replacement.run
    def run(count):
        assert closed == [m] and ui.machine is replacement
        return original(count)
    replacement.run = run
    adopted, result, status, host = session.run_windowed(m, settings, max_quanta=0)
    assert adopted is ui.machine is replacement and result == 'window_closed' and status == 0
    assert closed == [m, replacement] and calls == [('new', 1), ('new', 1)]
    assert host['loads'] == 1


@pytest.mark.parametrize('error, timeout', [
    (ValueError('rejected archive'), None),
    (FileNotFoundError('required input missing'), None),
    (MissingSaveStateError('save-state archive missing'), 7.0),
])
def test_rejected_load_keeps_source_audio_alive_until_the_host_window_closes(
        monkeypatch, tmp_path, error, timeout):
    from ot756 import sound
    m, _, ui, calls, settings = window_fixture(monkeypatch, tmp_path, ['load_state_requested', None])
    m.board = SimpleNamespace(sound=object())
    closed = []
    ui.set_notice = lambda text, *, timeout=7.0: ui.notices.append((text, timeout))
    monkeypatch.setattr(sound, 'close_host', closed.append)
    def rejected(): raise error
    monkeypatch.setattr(session, 'SlotStore', lambda *a, **k: SimpleNamespace(machine=m, load=rejected, slot=1))
    original = m.run
    def run(count):
        assert not closed
        return original(count)
    m.run = run
    adopted, result, status, host = session.run_windowed(m, settings, max_quanta=0)
    assert adopted is m and result == 'window_closed' and status == 0 and host['loads'] == 0
    assert calls == [('old', 1), ('old', 1)] and closed == [m]
    assert ui.notices == [(str(error), timeout)]


def test_load_rebind_cleanup_failure_keeps_replacement_and_closes_old_audio_once(monkeypatch, tmp_path):
    from ot756 import sound
    m, replacement, ui, calls, settings = window_fixture(monkeypatch, tmp_path,
        ['load_state_requested', None])
    for owner in (m, replacement): owner.board = SimpleNamespace(sound=object())
    closed = []
    monkeypatch.setattr(sound, 'close_host', closed.append)
    monkeypatch.setattr(sound, 'stop_host', lambda owner: None)
    monkeypatch.setattr(sound, 'take_host_error', lambda owner: None)
    def rebind(owner):
        ui.machine = owner
        raise OSError('old adapter cleanup failed')
    ui.rebind = rebind
    adopted, result, status, host = session.run_windowed(m, settings, max_quanta=0)
    assert adopted is ui.machine is replacement and status == 1 and result == 'old adapter cleanup failed'
    assert closed == [m, replacement] and not calls
    assert ui.notices[-1] == result and host['errors'] == [dict(origin='replacement', reason=result)]


def test_failed_nvram_persist_restores_source_audio_settings_without_reopening_output(
        controlled_library, monkeypatch):
    from ot756 import sound, state
    from ot756.flash import NorFlash as Flash, SECTOR_SIZE
    from ot756.machine import OT756Machine
    from dataclasses import asdict
    m = controlled_library
    m.flash.read_only = False  # Declared writable local import destination.
    config = dict(enabled=False, volume=0.13, playback=False)
    sound.configure_host(m, config)
    before = protected(m), m.quanta, m.requested_instructions, m.instruction_entries, m.irq_entries
    data = bytearray(m.flash._baseline)
    data[0x200] ^= 1
    bundle = SimpleNamespace(config=asdict(m.profile), data=bytes(data))
    replacements, disposed = [], []
    reset, dispose = OT756Machine.reset, state.dispose
    def recorded(owner, **options):
        replacement = reset(owner, **options)
        replacements.append(replacement)
        assert sound.host_settings(m) == {}  # Successful reset retired the old output.
        return replacement
    def failed_persist(owner, sectors):
        assert owner is replacements[0].flash and sectors[0] != m.flash._baseline[:SECTOR_SIZE]
        raise OSError('import persistence failed')
    def retired(owner):
        disposed.append(owner)
        return dispose(owner)
    def forbidden(*a, **kw): pytest.fail('failed import reopened host audio or executed guest work')
    monkeypatch.setattr(OT756Machine, 'reset', recorded)
    monkeypatch.setattr(Flash, '_persist', failed_persist)
    monkeypatch.setattr(state, 'dispose', retired)
    monkeypatch.setattr(sound, 'host_output', forbidden)
    monkeypatch.setattr(type(m.cpu), 'run', forbidden)
    with pytest.raises(OSError, match='import persistence failed'):
        session.restart_with_nvram(m, bundle)
    assert disposed == replacements and len(replacements) == 1
    assert sound.host_settings(m) == config and sound._HOST[m]['audio'] is None
    assert replacements[0] not in sound._HOST
    assert (protected(m), m.quanta, m.requested_instructions, m.instruction_entries, m.irq_entries) == before


@pytest.mark.parametrize('load_again',(False,True))
def test_native_off_never_polls_queued_host_serial_before_pause_or_after_load(
        controlled_library,monkeypatch,tmp_path,load_again):
    from collections import deque
    from phoneemu.savestates import save_state,load_state
    m=controlled_library;enter(m);finish(m)
    before=protected(m)
    path=tmp_path/'CONTROLLED-native-off-input-queue.ppst'
    save_state(m,path);replacement=load_state(m,path)
    replacement_before=protected(replacement)
    _,_,ui,_,settings=window_fixture(monkeypatch,tmp_path,
        [None,None,'load_state_requested' if load_again else None,None,None])
    monkeypatch.setattr(session,'SlotStore',lambda *a,**k:SimpleNamespace(
        machine=m,load=lambda:replacement,slot=1))
    ui.set_at_interfaces=lambda manager:None
    queued=deque([b'\x00\xffAT\r']);delivered=[];polls=[]
    def poll():
        polls.append(True)
        delivered.extend(queued.popleft())
        raise AssertionError('Stopped native phone polled queued serial bytes')
    interfaces=SimpleNamespace(start_requests=lambda requests:None,poll=poll,
        rebind=lambda phone:None,snapshot=lambda:{'queued':sum(map(len,queued))})
    adopted,result,status,host=session.run_windowed(m,settings,max_quanta=0,interfaces=interfaces)
    assert result=='POWER_OFF' and status==0 and not host['errors'] and ui.closed
    assert adopted is (replacement if load_again else m)
    assert not polls and not delivered and list(queued)==[b'\x00\xffAT\r']
    assert protected(m)==before and protected(replacement)==replacement_before
    assert host['loads']==int(load_again)
    assert any('Phone is off' in text for text in ui.statuses)


@pytest.mark.parametrize('milestone,phase',[(False,'off'),(True,'idle'),(False,'idle')])
def test_endpoint_polling_remains_enabled_without_both_native_off_signals(
        monkeypatch,tmp_path,milestone,phase):
    m,_,ui,calls,settings=window_fixture(monkeypatch,tmp_path,[None])
    m.milestones={'POWER_OFF':milestone};m.board=SimpleNamespace(power=SimpleNamespace(phase=phase))
    ui.set_at_interfaces=lambda manager:None;polls=[]
    interfaces=SimpleNamespace(start_requests=lambda requests:None,
        poll=lambda:polls.append(True),snapshot=lambda:{})
    _,result,status,host=session.run_windowed(m,settings,max_quanta=0,interfaces=interfaces)
    assert result=='window_closed' and status==0 and not host['errors']
    assert calls==[('old',1)] and polls==[True,True]
