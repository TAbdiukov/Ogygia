"""Machine selection and host cleanup do not require bundled firmware bytes."""
import hashlib
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from ot715 import cli
from phoneemu.errors import Trap
from w5200 import cli as lg_cli
from w5200.config import load_config


@pytest.mark.parametrize('selection', [[], ['--machine', 'lg-w5200']],
                         ids=['default-lg', 'explicit-lg'])
def test_default_and_explicit_lg_keep_existing_session_and_profile(monkeypatch, tmp_path, selection):
    calls = []
    expected = load_config()
    expected['audio']['playback'] = False
    expected['at']['enabled'] = False

    class Session:
        def __init__(self, firmware, config, output, categories, stop_at):
            calls.append((firmware, config, output))
            self.machine = SimpleNamespace(
                at=SimpleNamespace(enabled=False, start_stdin=lambda: None),
                run=lambda *args, **kwargs: 'budget_exhausted')

        def close(self, result):
            return {'result': result}

    monkeypatch.setattr(lg_cli, 'RuntimeSession', Session)
    monkeypatch.setattr(cli, 'main', lambda argv: pytest.fail('LG request reached OT715 entry point'))
    output = str(tmp_path / 'lg')
    assert lg_cli.main(selection + ['external.bif', '--headless', '--no-at-console',
                                    '--output', output]) == 2
    assert calls == [('external.bif', expected, output)]


@pytest.mark.parametrize('at_end', [False, True], ids=['leading-selector', 'trailing-selector'])
def test_ot715_selector_forwards_only_ot715_arguments(monkeypatch, at_end):
    calls = []
    arguments = ['external.dat', '--headless', '--quantum', '77']
    selector = ['--machine', 'alcatel-ot715']
    monkeypatch.setattr(cli, 'main', lambda argv: calls.append(argv) or 17)
    monkeypatch.setattr(lg_cli, 'RuntimeSession', lambda *args, **kwargs:
                        pytest.fail('OT715 request reached LG RuntimeSession'))
    assert lg_cli.main(arguments + selector if at_end else selector + arguments) == 17
    assert calls == [arguments]


@pytest.fixture
def lifecycle(monkeypatch, tmp_path):
    events = []
    state = SimpleNamespace(result='window_closed', run_error=None, init_error=None,
                            capture_error=None, save_error=None, traces=[], kwargs=None,
                            run_args=None, ui=None, events=events)
    output = tmp_path / 'output'

    class Trace:
        def __init__(self, directory, categories):
            Path(directory).mkdir(parents=True, exist_ok=True)
            self.directory = directory

        def __call__(self, category, event, **fields):
            state.traces.append((category, event, fields))

        def close(self):
            events.append('trace_close')

    class Machine:
        def __init__(self, firmware, **kwargs):
            state.kwargs = kwargs
            if state.init_error is not None:
                raise state.init_error
            self.display = SimpleNamespace(capture_if_dirty=self.capture)
            self.keypad = object()
            self.flash_bus = SimpleNamespace(restore=lambda: events.append('flash_restore'))
            self.flash = SimpleNamespace(save=self.save)

        def run(self, limit, **kwargs):
            state.run_args = (limit, kwargs)
            events.append('run')
            if state.run_error is not None:
                raise state.run_error
            return state.result

        def read(self, address, width):
            pytest.fail('Mock display must not read firmware')

        def save(self):
            events.append('flash_save')
            if state.save_error is not None:
                raise state.save_error

        def capture(self, memory_read):
            events.append('display_capture')
            if state.capture_error is not None:
                raise state.capture_error

        def snapshot(self):
            events.append('snapshot')
            return {'machine': 'alcatel-ot715', 'milestones': {'MILESTONE_RESET_VECTOR': True}}

    class Window:
        def __init__(self, display, keypad, *, scale):
            state.ui = self

        def close(self):
            events.append('window_close')

    monkeypatch.setattr(cli, 'Trace', Trace)
    monkeypatch.setattr(cli, 'OT715Machine', Machine)
    monkeypatch.setattr(cli, 'OT715Window', Window)
    state.output = output
    state.invoke = lambda *extra: cli.main(['external.dat', '--output', str(output), *extra])
    state.summary = lambda: json.loads((output / 'summary.json').read_text(encoding='utf8'))
    return state


def test_factory_resource_fallback_is_an_explicit_profile_override(lifecycle):
    assert lifecycle.invoke('--headless', '--factory-resource-fallback') == 0
    assert lifecycle.kwargs['profile'].factory_resource_fallback is True


@pytest.mark.parametrize('result,error,status', [
    ('window_closed', None, 0),
    ('budget_exhausted', None, 2),
    ('MILESTONE_THUMB_BOOTSTRAP', None, 0),
    (None, Trap('strict unknown register'), 1),
    (None, KeyboardInterrupt(), 130),
])
def test_ot715_run_outcomes_save_state_and_close_all_host_resources(lifecycle, result, error, status):
    lifecycle.result, lifecycle.run_error = result, error
    assert lifecycle.invoke('--max-quanta', '123', '--quantum', '45') == status
    assert lifecycle.run_args == (123, {'quantum': 45, 'ui': lifecycle.ui})
    assert lifecycle.events == ['run', 'flash_restore', 'flash_save', 'display_capture',
                                 'window_close', 'snapshot', 'trace_close']
    expected = 'interrupted' if status == 130 else str(error) if error else result
    assert lifecycle.summary()['result'] == expected
    assert lifecycle.summary()['exit_status'] == status
    assert lifecycle.kwargs['nvram'] == lifecycle.output / 'ot715.nv'


def test_display_capture_failure_still_saves_nor_closes_window_and_trace(lifecycle):
    lifecycle.capture_error = OSError('capture path unavailable')
    assert lifecycle.invoke() == 1
    assert lifecycle.events == ['run', 'flash_restore', 'flash_save', 'display_capture',
                                 'window_close', 'snapshot', 'trace_close']
    assert 'capture display: capture path unavailable' in lifecycle.summary()['result']
    assert lifecycle.summary()['exit_status'] == 1


def test_save_failure_still_captures_and_closes_trace(lifecycle):
    lifecycle.save_error = OSError('NOR state directory unavailable')
    assert lifecycle.invoke('--headless') == 1
    assert lifecycle.events == ['run', 'flash_restore', 'flash_save', 'display_capture',
                                 'snapshot', 'trace_close']
    assert 'save NOR state: NOR state directory unavailable' in lifecycle.summary()['result']


def test_initialization_failure_still_closes_trace_and_records_result(lifecycle):
    lifecycle.init_error = ValueError('unsupported firmware vectors')
    assert lifecycle.invoke('--headless') == 1
    assert lifecycle.events == ['trace_close']
    assert lifecycle.summary() == {'machine': 'alcatel-ot715',
                                   'result': 'unsupported firmware vectors', 'exit_status': 1}


def test_window_initialization_error_still_saves_nor_and_closes_trace(lifecycle, monkeypatch):
    def failed_window(*args, **kwargs):
        raise OSError('OT715 display initialization failed: video device unavailable')

    monkeypatch.setattr(cli, 'OT715Window', failed_window)
    assert lifecycle.invoke() == 1
    assert lifecycle.events == ['flash_restore', 'flash_save', 'display_capture',
                                 'snapshot', 'trace_close']
    assert lifecycle.summary()['result'] == (
        'OT715 display initialization failed: video device unavailable')
    assert lifecycle.summary()['exit_status'] == 1


def test_explicit_persistence_flags_reach_ot715_machine(lifecycle, tmp_path):
    state = str(tmp_path / 'settings.nv')
    assert lifecycle.invoke('--headless', '--nvram', state, '--fresh-nvram',
                            '--read-only-nvram', '--stop-at', 'MILESTONE_RESET_HANDLER') == 0
    assert lifecycle.kwargs['nvram'] == state
    assert lifecycle.kwargs['fresh_nvram'] is True
    assert lifecycle.kwargs['read_only_nvram'] is True
    assert lifecycle.kwargs['stop_at'] == 'MILESTONE_RESET_HANDLER'
    assert lifecycle.run_args[1]['ui'] is None


def test_external_firmware_cannot_be_used_as_nvram_output(tmp_path):
    filename = os.environ.get('OT715_FIRMWARE')
    if not filename:
        pytest.skip('Set OT715_FIRMWARE to an external original OT-715 raw image')
    firmware = Path(filename)
    before = hashlib.sha256(firmware.read_bytes()).hexdigest()
    output = tmp_path / 'diagnostics'
    assert cli.main([str(firmware), '--headless', '--nvram', str(firmware),
                     '--output', str(output)]) == 1
    summary = json.loads((output / 'summary.json').read_text(encoding='utf8'))
    assert 'must not replace the firmware input' in summary['result']
    assert hashlib.sha256(firmware.read_bytes()).hexdigest() == before
    # The real trace was closed even though machine construction failed.
    (output / 'trace.jsonl').rename(output / 'closed-trace.jsonl')
