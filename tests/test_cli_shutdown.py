"""Normal host closure has concise output; failures retain diagnostics and exit codes."""
import json
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

from w5200 import cli
from w5200.trace import Trap


@pytest.fixture
def shutdown_cli(monkeypatch, tmp_path):
    events = []
    state = SimpleNamespace(result='window_closed', run_error=None, close_error=None,
                            traces=[], summary=None, summary_fields={}, session=None, ui=None,
                            recovery_actions=[], restart_results=[])

    class Session:
        def __init__(self, firmware, config, output, categories, stop_at, *, startup_mode):
            self.at = SimpleNamespace()
            self.machine = SimpleNamespace(model_id='lg-w5200', at=self.at, display=object(),
                                           firmware=SimpleNamespace(sha256='fixture'),
                                           run=self.run, pending=None)
            self.trap_reason = None
            self.output = output
            state.session = self

        def run(self, limit, *, ui, input_script, realtime):
            events.append('run')
            assert ui is state.ui
            if state.run_error is not None:
                raise state.run_error
            return state.result

        def trace(self, category, event, **fields):
            state.traces.append((category, event, fields))

        def capture_trap(self, reason):
            events.append(('capture_trap', reason))
            self.trap_reason = reason

        def restart(self, action, ui, *, protected_inputs, startup_mode=None, startup_preferences=None):
            events.append(action)
            if not state.restart_results.pop(0):
                return False
            self.trap_reason = None
            state.run_error = None
            return True

        def close(self, result):
            if self.trap_reason is not None:
                result = self.trap_reason
            events.append(('session_close', result))
            if state.close_error is not None:
                raise state.close_error
            state.summary = {'result': result, 'output_directory': str(tmp_path / 'captures'),
                             'milestone_status': {'first_frame': 'PASS'}}
            state.summary.update(state.summary_fields)
            return state.summary

    class UI:
        def __init__(self, display, inputs, *, emulation_config, host_settings=None,
                     internet_supported=False, startup_optimizations=False):
            assert not internet_supported and not startup_optimizations
            self.spec = SimpleNamespace(startup_optimizations=False)
            state.ui = self

        def set_savestates(self, store): self.savestates = store

        def set_at_interfaces(self, manager): self.at_interfaces = manager

        def show_trap(self, message):
            events.append(('show_trap', message))

        def wait_for_recovery(self):
            events.append('wait_for_recovery')
            return state.recovery_actions.pop(0)

        def close(self):
            events.append('ui_close')

    monkeypatch.setattr(cli, 'RuntimeSession', Session)
    monkeypatch.setattr(cli, 'PygameUI', UI)
    state.events = events
    state.invoke = lambda extra=(): cli.main(['external.bif',
                                     '--output', str(tmp_path / 'captures'), *extra])
    return state


def crash_and_summary(output):
    announcement, summary = output.split('\n', 1)
    prefix = '[Ogygia] Crash report: '
    assert announcement.startswith(prefix)
    crash = json.loads(Path(announcement[len(prefix):]).read_text(encoding='utf-8'))
    return crash, json.loads(summary)


def test_window_close_is_success_with_concise_output_and_cleanup(shutdown_cli, capsys):
    rig = shutdown_cli
    assert rig.invoke() == 0
    output = capsys.readouterr()
    assert output.out == f'[Ogygia] Ogygia closed. Session files: {rig.summary["output_directory"]}\n'
    assert output.err == ''
    assert 'milestone_status' not in output.out
    assert rig.events == ['run', ('session_close', 'window_closed'), 'ui_close']
    assert not rig.traces


@pytest.mark.parametrize('result, args, status, console_result', [
    ('budget_exhausted', (), 2, 'budget_exhausted'),
    ('frame_after_key', ('--stop-at', 'frame_after_key'), 0, 'milestone_reached'),
])
def test_lg_console_summary_omits_first_key_proofs(shutdown_cli, capsys, result, args, status, console_result):
    rig = shutdown_cli
    rig.result = result
    milestones = dict(first_frame=True, key_event=True, key_received=True, frame_after_key=True)
    milestone_status = dict.fromkeys(milestones, 'PASS')
    rig.summary_fields = {
        'milestones': milestones.copy(),
        'milestone_status': milestone_status.copy(),
    }
    assert rig.invoke(('--headless', *args)) == status
    console = json.loads(capsys.readouterr().out)
    assert console['result'] == console_result
    assert console['milestones'] == {'first_frame': True}
    assert console['milestone_status'] == {'first_frame': 'PASS'}
    assert rig.summary['result'] == result
    assert rig.summary['milestones'] == milestones
    assert rig.summary['milestone_status'] == milestone_status


@pytest.mark.parametrize('message', ['CPU invalid instruction', 'window_closed'])
def test_cpu_trap_retains_json_and_failure_status(shutdown_cli, capsys, message):
    rig = shutdown_cli
    rig.run_error = Trap(message)
    assert rig.invoke(('--headless',)) == 1
    output = capsys.readouterr().out
    assert 'Ogygia closed.' not in output
    crash, summary = crash_and_summary(output)
    assert crash['machine'] == 'lg-w5200'
    assert crash['phase'] == 'execution'
    assert summary == rig.summary
    assert rig.summary['result'] == message
    assert rig.traces == [('cpu', 'trap', {'reason': message})]
    assert rig.events == ['run', ('session_close', message)]


def test_window_trap_keeps_diagnostic_when_user_closes(shutdown_cli, capsys):
    rig = shutdown_cli
    message = 'CPU invalid instruction'
    rig.run_error = Trap(message)
    rig.recovery_actions = ['window_closed']
    assert rig.invoke() == 1
    crash, summary = crash_and_summary(capsys.readouterr().out)
    assert crash['machine'] == 'lg-w5200'
    assert summary['result'] == message
    assert rig.events == ['run', ('show_trap', 'Trap: ' + message), ('capture_trap', message),
                          'wait_for_recovery', ('session_close', message), 'ui_close']


def test_trapped_window_can_reboot_after_a_refused_attempt(shutdown_cli):
    rig = shutdown_cli
    message = 'CPU invalid instruction'
    rig.run_error = Trap(message)
    rig.recovery_actions = ['reset_requested', 'reset_requested']
    rig.restart_results = [False, True]
    assert rig.invoke() == 0
    assert rig.events == ['run', ('show_trap', 'Trap: ' + message), ('capture_trap', message),
                          'wait_for_recovery', 'reset_requested', 'wait_for_recovery',
                          'reset_requested', 'run', ('session_close', 'window_closed'), 'ui_close']


def test_cleanup_failure_is_an_error_even_after_window_close(shutdown_cli, capsys):
    rig = shutdown_cli
    rig.close_error = OSError('cannot save phone state')
    assert rig.invoke() == 1
    output = capsys.readouterr().out
    assert '[Ogygia] Runtime cleanup failed: cannot save phone state' in output
    assert 'Ogygia closed.' not in output
    assert 'milestone_status' not in output
    assert rig.events[-2:] == [('session_close', 'window_closed'), 'ui_close']


@pytest.mark.parametrize('cleanup_error', [None, OSError('cannot save phone state')])
def test_open_rom_launches_only_after_successful_old_phone_cleanup(shutdown_cli, monkeypatch, cleanup_error):
    from phoneemu import host_actions
    rig = shutdown_cli
    rig.close_error = cleanup_error
    original_ui = cli.PygameUI
    class SelectingUI(original_ui):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.open_firmware_path = 'selected.dat'
    monkeypatch.setattr(cli, 'PygameUI', SelectingUI)
    monkeypatch.setattr(host_actions, 'launch_firmware', lambda path: rig.events.append(('launch', path)))
    assert rig.invoke() == (1 if cleanup_error else 0)
    if cleanup_error:
        assert not any(isinstance(event, tuple) and event[0] == 'launch' for event in rig.events)
    else:
        assert rig.events[-3:] == [('session_close', 'window_closed'), 'ui_close', ('launch', 'selected.dat')]


@pytest.mark.parametrize('result,exception,status', [
    ('budget_exhausted', None, 2),
    ('interrupted', KeyboardInterrupt(), 130),
    ('first_frame', None, 0),
])
def test_other_completion_statuses_keep_json(shutdown_cli, capsys, result, exception, status):
    rig = shutdown_cli
    rig.result, rig.run_error = result, exception
    assert rig.invoke() == status
    output = capsys.readouterr().out
    assert 'Ogygia closed.' not in output
    assert json.loads(output) == rig.summary
    assert rig.summary['result'] == result
    assert rig.events[-2:] == [('session_close', result), 'ui_close']


@pytest.fixture
def stdio_shutdown_cli(shutdown_cli, monkeypatch, capsys):
    """Exercise real manager routing with a bounded I/O and guest-byte fixture."""
    from phoneemu import at_stdio
    rig = shutdown_cli
    rig.received = bytearray()
    rig.transmit = bytearray()
    rig.io_closed = False

    class IO:
        line_editor = False
        pending = b'AT\n'

        def __init__(self):
            self.output = at_stdio.stdio_streams()[1]
            assert self.output is not sys.stdout

        def read(self, limit):
            if self.pending:
                data, self.pending = self.pending[:limit], self.pending[limit:]
                return data
            return None

        def write(self, data):
            # Emulate the retained real stdout descriptor, independent of the
            # current diagnostic redirect. These bytes are a guest fixture.
            self.output.write(data.decode('latin1'))
            self.output.flush()
            return len(data)

        def close(self):
            rig.io_closed = True

    monkeypatch.setattr(at_stdio, 'open_stdio', lambda *args, **kwargs: IO())
    original_session = cli.RuntimeSession

    class Session(original_session):
        def __init__(self, *args, **kwargs):
            print('[bootstrap] initializing guest')
            super().__init__(*args, **kwargs)
            self.machine.kernel = None
            self.at.script_busy = False
            self.at.reset_host_buffers = lambda: None
            self.at.receive = self.receive
            self.at.drain_tx = self.drain_tx

        def receive(self, data):
            rig.received.extend(data)
            if bytes(rig.received) == b'AT\r':
                rig.transmit.extend(b'\r\nOK\r\n')
            return len(data)

        def drain_tx(self, limit):
            data = bytes(rig.transmit[:limit])
            del rig.transmit[:limit]
            return data

        def run(self, *args, **kwargs):
            print('[assertion] guest running')
            self.at_interfaces.poll()
            return super().run(*args, **kwargs)

        def close(self, result):
            try:
                print('[host] closing guest')
                return super().close(result)
            finally:
                self.at_interfaces.close()

    monkeypatch.setattr(cli, 'RuntimeSession', Session)
    return rig


@pytest.mark.parametrize('result,run_error,close_error,status', [
    ('window_closed', None, None, 0),
    ('budget_exhausted', None, None, 2),
    ('window_closed', Trap('fixture CPU trap'), None, 1),
    ('window_closed', KeyboardInterrupt(), None, 130),
    ('window_closed', None, OSError('cannot save fixture state'), 1),
])
def test_stdio_keeps_native_bytes_on_stdout_and_all_diagnostics_on_stderr(
        stdio_shutdown_cli, capsys, result, run_error, close_error, status):
    rig = stdio_shutdown_cli
    rig.result, rig.run_error, rig.close_error = result, run_error, close_error
    rig.recovery_actions = ['window_closed']
    original_output = sys.stdout
    assert rig.invoke(['--at-stdio', 'native']) == status
    assert sys.stdout is original_output
    output = capsys.readouterr()
    assert output.out == '\r\nOK\r\n'
    assert rig.received == b'AT\r' and not rig.transmit
    assert '[bootstrap] initializing guest' in output.err
    assert '[assertion] guest running' in output.err
    assert '[host] closing guest' in output.err
    if close_error:
        assert '[Ogygia] Runtime cleanup failed: cannot save fixture state' in output.err
    elif result == 'window_closed' and not run_error:
        assert '[Ogygia] Ogygia closed. Session files:' in output.err
    else:
        assert '"milestone_status"' in output.err
    assert rig.io_closed
