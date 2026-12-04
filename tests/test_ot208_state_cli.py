"""Host state-action routing doubles; complete native archives are tested separately."""
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from ot208 import cli
from ot208.profile import FIRMWARE_SHA256
from phoneemu.errors import MissingSaveStateError
from tests.test_ot208_launch_policy import arguments, stub_machine
from tests.test_ot208_shared_cli import install_window


def test_original_checkpoint_request_fails_before_constructing_a_phone(tmp_path, monkeypatch):
    machines = stub_machine(monkeypatch, FIRMWARE_SHA256)
    assert cli.main(arguments(tmp_path) + ['--stop-at', 'no-sim-ready']) == 1
    assert not machines


def test_explicit_archive_load_failure_never_executes_or_replaces_the_phone(tmp_path, monkeypatch):
    machines = stub_machine(monkeypatch, FIRMWARE_SHA256)
    def refuse(machine, path):
        assert machine is machines[0]
        raise ValueError('labelled incompatible archive')
    monkeypatch.setattr(cli, 'load_state', refuse)
    assert cli.main(arguments(tmp_path) + ['--load-state', str(tmp_path / 'bad.ppst')]) == 1
    assert len(machines) == 1 and machines[0].executed == 0


def test_explicit_save_runs_at_the_completed_boundary_with_protected_inputs(tmp_path, monkeypatch):
    machines = stub_machine(monkeypatch, FIRMWARE_SHA256)
    saved = []
    def capture(machine, path, *, protected_inputs):
        assert machine is machines[0] and machine.executed == 1
        assert Path(tmp_path / 'independent.input') in protected_inputs
        saved.append(path)
    monkeypatch.setattr(cli, 'save_state', capture)
    target = tmp_path / 'state.ppst'
    assert cli.main(arguments(tmp_path) + ['--save-state', str(target)]) == 0
    assert saved == [target]
    assert json.loads((tmp_path / 'diagnostic.json').read_text())['saved_state'] == str(target.resolve())


@pytest.mark.parametrize('failure', [ValueError, cli.Trap])
def test_saving_failure_keeps_the_runtime_result_and_reports_the_archive_failure(tmp_path, monkeypatch, failure):
    stub_machine(monkeypatch, FIRMWARE_SHA256)
    def refuse(*a, **k):
        raise failure('labelled unsafe boundary')
    monkeypatch.setattr(cli, 'save_state', refuse)
    assert cli.main(arguments(tmp_path) + ['--save-state', str(tmp_path / 'state.ppst')]) == 1
    diagnostic = json.loads((tmp_path / 'diagnostic.json').read_text())
    assert diagnostic['result'] == 'first_native_frame' and diagnostic['error'] is None
    assert diagnostic['save_state_error'] == 'labelled unsafe boundary'


def test_shared_slot_selection_remains_available_at_the_locked_support_limit(tmp_path, monkeypatch):
    machines = stub_machine(monkeypatch, FIRMWARE_SHA256)
    windows = install_window(monkeypatch, [None, 'next_state_slot_requested', 'close'])
    assert cli.main(arguments(tmp_path, window=True)) == 0
    window, = windows
    assert window.savestates.slot == 2 and window.savestates.machine is machines[0]
    assert machines[0].executed == 1
    assert ('Selected state slot 2', 7.0) in window.notices


def test_shared_save_releases_host_inputs_before_capturing_the_phone(tmp_path, monkeypatch):
    machines = stub_machine(monkeypatch, FIRMWARE_SHA256)
    windows = install_window(monkeypatch, [None, 'save_state_requested', 'close'])
    from ot208 import shared_window
    from phoneemu.savestates import SlotStore
    sequence = []
    monkeypatch.setattr(shared_window.OT208SharedWindow, 'release_state_inputs',
                        lambda self: sequence.append('released'))
    def save(store):
        assert sequence == ['released'] and store.machine is machines[0]
        sequence.append('saved')
    monkeypatch.setattr(SlotStore, 'save', save)
    assert cli.main(arguments(tmp_path, window=True)) == 0
    assert sequence == ['released', 'saved']
    assert ('Saved state slot 1', 7.0) in windows[0].notices


@pytest.mark.parametrize('failure, timeout', [
    (ValueError('labelled corrupt archive'), None),
    (MissingSaveStateError('missing save-state slot'), 7.0),
])
def test_failed_shared_load_keeps_the_old_phone_and_native_capture(tmp_path, monkeypatch, failure, timeout):
    machines = stub_machine(monkeypatch, FIRMWARE_SHA256)
    windows = install_window(monkeypatch, [None, 'load_state_requested', 'close'])
    # A real SlotStore path needs a model identity; this routing double declares
    # only enough external-image identity to address a slot, never guest state.
    from phoneemu.savestates import SlotStore
    monkeypatch.setattr(SlotStore, 'path', property(lambda self: tmp_path / 'slot1.ppst'))
    def refuse(*args):
        raise failure
    monkeypatch.setattr(cli, 'load_state', refuse)
    assert cli.main(arguments(tmp_path, window=True)) == 0
    window, = windows
    assert not window.rebindings and window.savestates.machine is machines[0]
    assert machines[0].executed == 1 and window.gates == [False]
    assert (f'Save state failed: {failure}', timeout) in window.notices
    assert len(list((tmp_path / 'frames').glob('*/frames.jsonl'))) == 1


def test_loading_a_saved_locked_logo_cannot_resume_its_shelved_boot(tmp_path, monkeypatch, capsys):
    machines = stub_machine(monkeypatch, FIRMWARE_SHA256)
    windows = install_window(monkeypatch, [None, 'load_state_requested', 'close'])
    from phoneemu.savestates import SlotStore
    monkeypatch.setattr(SlotStore, 'path', property(lambda self: tmp_path / 'slot1.ppst'))
    def restore(machine, path):
        other = type(machine)(path, machine.profile, trace=None, stop_at=None)
        other.display = SimpleNamespace(last_frame=SimpleNamespace(metadata={'canvas_sha256': 'saved-frame'}))
        return other
    monkeypatch.setattr(cli, 'load_state', restore)
    assert cli.main(arguments(tmp_path, window=True)) == 0
    window, = windows
    assert len(machines) == 2 and [m.executed for m in machines] == [1, 0]
    assert machines[1].stop_at == 'first_native_frame'
    assert window.rebindings == [machines[1]] and window.gates == [False, False]
    assert window.savestates.machine is machines[1]
    assert json.loads((tmp_path / 'diagnostic.json').read_text())['support_limit'] == cli.LOCKED_SUPPORT_LIMIT
    assert capsys.readouterr().out.count('[OT208] Display: No frame -> Startup logo') == 1


@pytest.mark.parametrize('name', ['trace.jsonl', 'diagnostic.json', 'low-ram.bin', 'reset-window.bin'])
def test_state_input_or_output_cannot_alias_a_capture_before_any_truncation(tmp_path, monkeypatch, name):
    machines = stub_machine(monkeypatch, FIRMWARE_SHA256)
    state = tmp_path / name
    state.write_bytes(b'protected archive fixture; not an emulator state')
    for option in ('--load-state', '--save-state'):
        assert cli.main(arguments(tmp_path) + [option, str(state)]) == 1
        assert state.read_bytes() == b'protected archive fixture; not an emulator state'
    assert not machines


def test_hardlinked_state_input_is_not_truncated_as_trace_output(tmp_path, monkeypatch, capsys):
    machines = stub_machine(monkeypatch, FIRMWARE_SHA256)
    state = tmp_path / 'checkpoint.ppst'
    state.write_bytes(b'protected archive fixture')
    try:
        os.link(state, tmp_path / 'trace.jsonl')
    except PermissionError as error:
        pytest.skip(f'Test filesystem denied hardlink creation: {error}')
    assert cli.main(arguments(tmp_path) + ['--load-state', str(state)]) == 1
    assert 'A firmware, configuration or state path aliases a capture output' in capsys.readouterr().err
    assert state.read_bytes() == b'protected archive fixture' and not machines


def test_automatic_window_save_refuses_held_inputs_without_modifying_the_guest(tmp_path, monkeypatch):
    machines = stub_machine(monkeypatch, FIRMWARE_SHA256)
    windows = install_window(monkeypatch, [None, 'close'])
    from ot208 import shared_window
    original = shared_window.OT208SharedWindow.__init__
    def held(self, *args, **kwargs):
        original(self, *args, **kwargs)
        self.has_held_host_contacts = True
    monkeypatch.setattr(shared_window.OT208SharedWindow, '__init__', held)
    monkeypatch.setattr(cli, 'save_state', lambda *a, **k: pytest.fail('saved a held host contact'))
    assert cli.main(arguments(tmp_path, window=True) + ['--save-state', str(tmp_path / 'state.ppst')]) == 1
    assert machines[0].executed == 1 and windows[0].gates == [False]
    diagnostic = json.loads((tmp_path / 'diagnostic.json').read_text())
    assert diagnostic['result'] == 'first_native_frame' and 'Host keys' in diagnostic['save_state_error']


@pytest.mark.parametrize('action', ['load_state_requested', 'reset_requested'])
def test_host_rebind_failure_keeps_execution_window_and_store_on_one_paused_phone(tmp_path, monkeypatch, action):
    machines = stub_machine(monkeypatch, FIRMWARE_SHA256)
    windows = install_window(monkeypatch, [None, action, 'close'])
    from ot208 import shared_window
    from phoneemu.savestates import SlotStore
    monkeypatch.setattr(SlotStore, 'path', property(lambda self: tmp_path / 'slot1.ppst'))
    def restore(machine, path):
        other = type(machine)(path, machine.profile, trace=None, stop_at=None)
        other.display = SimpleNamespace(last_frame=SimpleNamespace(metadata={'canvas_sha256': 'saved-frame'}))
        return other
    monkeypatch.setattr(cli, 'load_state', restore)
    def fail_after_partial_rebind(self, machine):
        self.machine = machine
        raise OSError('labelled host layout failure')
    monkeypatch.setattr(shared_window.OT208SharedWindow, 'rebind', fail_after_partial_rebind)
    assert cli.main(arguments(tmp_path, window=True)) == 1
    window, = windows
    assert len(machines) == 2 and [m.executed for m in machines] == [1, 0]
    assert window.machine is window.savestates.machine is machines[1]
    assert window.gates == [False, False]
    diagnostic = json.loads((tmp_path / 'diagnostic.json').read_text())
    assert diagnostic['result'] == 'host_presentation_failed'
    assert any('display could not' in text for text, _ in window.notices)
