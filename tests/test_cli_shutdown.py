"""Normal host closure has concise output; failures retain diagnostics and exit codes."""
import json
from types import SimpleNamespace

import pytest

from w5200 import cli
from w5200.trace import Trap


@pytest.fixture
def shutdown_cli(monkeypatch, tmp_path):
    events = []
    state = SimpleNamespace(result='window_closed', run_error=None, close_error=None,
                            traces=[], summary=None, session=None, ui=None)

    class Session:
        def __init__(self, firmware, config, output, categories, stop_at):
            self.at = SimpleNamespace(enabled=config['at']['enabled'],
                                      start_stdin=lambda: events.append('stdin_started'))
            self.machine = SimpleNamespace(at=self.at, display=object(), run=self.run)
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

        def close(self, result):
            events.append(('session_close', result))
            if state.close_error is not None:
                raise state.close_error
            state.summary = {'result': result, 'output_directory': str(tmp_path / 'captures'),
                             'milestone_status': {'first_frame': 'PASS'}}
            return state.summary

    class UI:
        def __init__(self, display, inputs, *, emulation_config, host_settings=None):
            state.ui = self

        def set_savestates(self, store): self.savestates = store

        def close(self):
            events.append('ui_close')

    monkeypatch.setattr(cli, 'RuntimeSession', Session)
    monkeypatch.setattr(cli, 'PygameUI', UI)
    state.events = events
    state.invoke = lambda: cli.main(['external.bif', '--no-at-console',
                                     '--output', str(tmp_path / 'captures')])
    return state


def test_window_close_is_success_with_concise_output_and_cleanup(shutdown_cli, capsys):
    rig = shutdown_cli
    assert rig.invoke() == 0
    output = capsys.readouterr()
    assert output.out == f'[emulator] Emulator closed. Session files: {rig.summary["output_directory"]}\n'
    assert output.err == ''
    assert 'milestone_status' not in output.out
    assert rig.events == ['stdin_started', 'run', ('session_close', 'window_closed'), 'ui_close']
    assert not rig.traces


@pytest.mark.parametrize('message', ['CPU invalid instruction', 'window_closed'])
def test_cpu_trap_retains_json_and_failure_status(shutdown_cli, capsys, message):
    rig = shutdown_cli
    rig.run_error = Trap(message)
    assert rig.invoke() == 1
    output = capsys.readouterr().out
    assert 'Emulator closed.' not in output
    assert json.loads(output) == rig.summary
    assert rig.summary['result'] == message
    assert rig.traces == [('cpu', 'trap', {'reason': message})]
    assert rig.events[-2:] == [('session_close', message), 'ui_close']


def test_cleanup_failure_is_an_error_even_after_window_close(shutdown_cli, capsys):
    rig = shutdown_cli
    rig.close_error = OSError('cannot save phone state')
    assert rig.invoke() == 1
    output = capsys.readouterr().out
    assert '[emulator] Runtime cleanup failed: cannot save phone state' in output
    assert 'Emulator closed.' not in output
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
    assert 'Emulator closed.' not in output
    assert json.loads(output) == rig.summary
    assert rig.summary['result'] == result
    assert rig.events[-2:] == [('session_close', result), 'ui_close']
