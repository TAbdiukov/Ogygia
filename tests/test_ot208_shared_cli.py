"""Shared-window launcher lifecycle using labelled policy-routing doubles.

These tests do not claim physical input acceptance or firmware execution.
The existing external-image launcher regression covers the authentic logo.
"""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from ot208 import cli
from ot208.profile import FIRMWARE_SHA256
from ot208.variant import UNLOCKED_IMAGE_SHA256
from tests.test_ot208_launch_policy import arguments, stub_machine


def install_window(monkeypatch, actions, *, nvram_paths=()):
    """A host-only lifecycle double, never a guest or display implementation."""
    from ot208 import shared_window
    instances = []

    class Window:
        def __init__(self, machine, *, scale, host_settings, on_key_event, output_dir):
            self.machine, self.scale, self.settings = machine, scale, host_settings
            self.output_dir = output_dir
            self.actions = iter(actions)
            self.nvram_paths = iter(nvram_paths)
            self.action = None
            self.statuses, self.notices, self.gates, self.rebindings = [], [], [], []
            self.closed = False
            self.has_held_host_contacts = False
            self.optimization_mode = (cli.startup_prefs.DEFAULT_MODE
                                      if cli.startup_settings.available(machine) else None)
            instances.append(self)

        def pump(self):
            self.action = next(self.actions, 'close')
            return self.action != 'close'

        def take_action(self):
            return self.action

        def take_nvram_path(self):
            return next(self.nvram_paths)

        def rebind(self, machine):
            self.rebindings.append(machine)
            self.machine = machine

        def set_input_enabled(self, value):
            self.gates.append(value)

        def set_savestates(self, store):
            self.savestates = store

        def set_at_interfaces(self, manager):
            self.at_interfaces = manager

        def set_keypad_clock(self, clock, *, owner):
            assert owner is self
            self.keypad_clock = clock

        def release_state_inputs(self):
            return []

        def set_optimization_mode(self, mode):
            self.optimization_mode = mode

        def set_status(self, text):
            self.statuses.append(text)

        def set_notice(self, text, *, timeout=7.0):
            self.notices.append((text, timeout))

        def present(self):
            pass

        def close(self):
            self.closed = True

    monkeypatch.setattr(shared_window, 'OT208SharedWindow', Window)
    return instances


def test_shared_reset_reapplies_locked_cap_and_preserves_separate_captures(tmp_path, monkeypatch):
    machines = stub_machine(monkeypatch, FIRMWARE_SHA256)
    windows = install_window(monkeypatch, [None, 'reset_requested', 'close'])
    assert cli.main(arguments(tmp_path, window=True)) == 0
    assert len(machines) == 2
    assert [machine.executed for machine in machines] == [1, 1]
    assert all(machine.stop_at == 'first_native_frame' for machine in machines)
    window, = windows
    assert window.output_dir == tmp_path
    assert window.rebindings == [machines[1]] and window.gates == [False, False]
    machines[0].device_clock = lambda: 0
    machines[1].device_clock = lambda: machines[1].profile.tdma_divisor * 13_000_000
    assert window.keypad_clock() == 12  # The rebound phone owns the input clock.
    assert window.closed
    assert window.statuses == [cli.STARTING_WINDOW_STATUS, cli.LOCKED_WINDOW_STATUS] * 2
    diagnostic = json.loads((tmp_path / 'diagnostic.json').read_text())
    assert diagnostic['host_reset_count'] == 1
    assert diagnostic['automatic_logo_cap'] is True
    archives = list((tmp_path / 'sessions').glob('*/diagnostic.json'))
    assert len(archives) == 1
    previous = json.loads(archives[0].read_text())
    assert previous['result'] == 'first_native_frame'
    assert previous['frames_directory'] != diagnostic['frames_directory']
    assert len(list((tmp_path / 'frames').glob('*/frames.jsonl'))) == 2


@pytest.mark.parametrize('launch_with_sim', [False, True])
def test_sim_actions_restart_and_keep_the_selection_on_normal_reset(tmp_path, monkeypatch, launch_with_sim):
    machines = stub_machine(monkeypatch, '1' * 64)
    windows = install_window(monkeypatch, [None, 'sim_toggle_requested', 'reset_requested',
                                          'sim_toggle_requested', 'close'])
    config = Path(__file__).resolve().parents[1] / 'profiles/ot208-unlocked.toml'
    args = arguments(tmp_path, window=True, stop_at='first-frame')
    args += ['--config', str(config), '--no-storage', '--sim' if launch_with_sim else '--no-sim',
             '--operator-name', 'Lab']
    assert cli.main(args) == 0

    assert [machine.profile.sim.inserted for machine in machines] == [
        launch_with_sim, not launch_with_sim, not launch_with_sim, launch_with_sim]
    assert all(machine.profile.sim.operator_name == 'Lab' for machine in machines)
    assert machines[0].profile == machines[-1].profile
    assert machines[1].profile == machines[2].profile
    assert all(machine.executed == 1 for machine in machines)
    window, = windows
    assert window.rebindings == machines[1:]
    assert window.savestates.machine is machines[-1]
    assert [notice for notice, _ in window.notices if 'Local test SIM' in notice] == [
        'Local test SIM ejected. Rebooting phone.' if launch_with_sim
        else 'Local test SIM inserted. Rebooting phone.',
        'Local test SIM inserted. Rebooting phone.' if launch_with_sim
        else 'Local test SIM ejected. Rebooting phone.',
    ]


@pytest.mark.parametrize(('saved_mode', 'override', 'expected'), [
    (None, None, 'optimized-first'),
    ('no-action', None, 'no-action'),
    ('no-action', 'optimized-always', 'optimized-always'),
    (None, 'original-always', 'original-always'),
])
def test_unlocked_slider_uses_shared_default_and_preserves_overrides(
        tmp_path, monkeypatch, saved_mode, override, expected):
    machines = stub_machine(monkeypatch, UNLOCKED_IMAGE_SHA256)
    windows = install_window(monkeypatch, [None, 'close'])
    preference_path = tmp_path / 'startup-settings.json'
    if saved_mode is not None:
        cli.startup_prefs.save_preferences(preference_path, saved_mode)
    monkeypatch.setattr(cli.startup_prefs, 'preference_path', lambda device: preference_path)
    armed = []
    monkeypatch.setattr(cli.startup_settings, 'arm',
                        lambda machine, mode, **_: armed.append((machine, mode)))
    batches = []
    run_batch = cli._run_window_batch

    def record_batch(machine, interfaces, quantum):
        batches.append((machine, quantum))
        return run_batch(machine, interfaces, quantum)

    monkeypatch.setattr(cli, '_run_window_batch', record_batch)
    config = Path(__file__).resolve().parents[1] / 'profiles/ot208-unlocked.toml'
    args = arguments(tmp_path, window=True, stop_at='first-frame') + ['--config', str(config), '--no-storage']
    if override is not None:
        args += ['--startup-settings', override]

    assert cli.main(args) == 0
    machine, = machines
    window, = windows
    assert window.optimization_mode == expected
    assert armed == [(machine, expected)]
    assert batches == [(machine, cli.INTERACTIVE_QUANTUM)]
    assert preference_path.exists() is (saved_mode is not None)
    if saved_mode is not None:
        assert cli.startup_prefs.load_preferences(preference_path) == saved_mode


@pytest.mark.parametrize(('window', 'limit', 'held', 'expected', 'batched'), [
    (True, None, False, cli.INTERACTIVE_QUANTUM, True),
    (True, '0', False, cli.INTERACTIVE_QUANTUM, True),
    (True, None, True, cli.INTERACTIVE_QUANTUM, False),
    (True, '1', False, 100000, False),
    (False, None, False, 100000, False),
])
def test_unlimited_window_uses_short_cooperative_steps(tmp_path, monkeypatch, window, limit, held, expected, batched):
    stub_machine(monkeypatch, FIRMWARE_SHA256)
    def actions():
        windows[0].has_held_host_contacts = held
        yield None
        yield 'close'

    windows = install_window(monkeypatch, actions())
    run = cli.OT208Machine.run
    run_batch = cli._run_window_batch
    observed = []
    batches = []

    def record(machine, quanta, *, quantum):
        observed.append((quanta, quantum))
        return run(machine, quanta, quantum=quantum)

    def record_batch(machine, interfaces, quantum):
        batches.append(quantum)
        return run_batch(machine, interfaces, quantum)

    monkeypatch.setattr(cli.OT208Machine, 'run', record)
    monkeypatch.setattr(cli, '_run_window_batch', record_batch)
    launch = arguments(tmp_path, window=window)
    if limit is not None:
        launch += ['--max-quanta', limit]
    assert cli.main(launch) == 0
    assert observed == [(1, expected)]
    assert batches == ([expected] if batched else [])


def test_ctrl_c_after_trap_preserves_capture_and_closes_session(tmp_path, monkeypatch, capsys):
    from ot208 import checkpoints

    machines = stub_machine(monkeypatch, 'a5' * 32)
    windows = install_window(monkeypatch, [None, None])
    closed_checkpoints = []
    closed_interfaces = []
    close_interfaces = cli.ATInterfaceManager.close

    class Checkpoint:
        def __init__(self, machine):
            self.machine = machine

        def snapshot(self):
            return {'ready': False}

        def close(self):
            closed_checkpoints.append(self.machine)

    def close_manager(manager):
        closed_interfaces.append(manager)
        close_interfaces(manager)

    captured = {}

    def interrupt(delay):
        for name in ('diagnostic.json', 'reset-window.bin'):
            captured[name] = (tmp_path / name).read_bytes()
        raise KeyboardInterrupt

    monkeypatch.setattr(checkpoints, 'NoSIMReadyCheckpoint', Checkpoint)
    monkeypatch.setattr(cli.ATInterfaceManager, 'close', close_manager)
    monkeypatch.setattr(cli, 'time', SimpleNamespace(monotonic=cli.time.monotonic, sleep=interrupt))

    launch = arguments(tmp_path, window=True, variant='alnl1-unlocked', stop_at='no-sim-ready')
    assert cli.main(launch) == 130
    window, = windows
    machine, = machines
    assert machine.executed == 1
    assert window.closed
    assert closed_checkpoints == [machine]
    assert closed_interfaces == [window.at_interfaces]
    assert captured.keys() == {'diagnostic.json', 'reset-window.bin'}
    for name, data in captured.items():
        assert (tmp_path / name).read_bytes() == data
    diagnostic = json.loads(captured['diagnostic.json'])
    assert diagnostic['result'] == 'diagnostic_stop'
    assert diagnostic['error'] == 'Independent second-stage test blocker'
    out, err = capsys.readouterr()
    assert '[trap]' in out and f'Diagnostics: {tmp_path}' in out
    assert err.strip() == 'OT-208 interrupted.'


def test_ctrl_c_during_headless_execution_returns_interrupt_status(tmp_path, monkeypatch, capsys):
    stub_machine(monkeypatch, 'a5' * 32)

    def interrupt(machine, *args, **kwargs):
        raise KeyboardInterrupt

    monkeypatch.setattr(cli.OT208Machine, 'run', interrupt)
    assert cli.main(arguments(tmp_path)) == 130
    assert capsys.readouterr().err.strip() == 'OT-208 interrupted.'


def test_cli_host_preferences_are_separate_from_hardware_profile(tmp_path, monkeypatch):
    machines = stub_machine(monkeypatch, FIRMWARE_SHA256)
    windows = install_window(monkeypatch, [None, 'close'])
    host = tmp_path / 'host.json'
    host.write_text(json.dumps({'rotation': 90, 'numpad_arrangement': 'original'}))
    assert cli.main(arguments(tmp_path, window=True) + [
        '--host-config', str(host), '--host-set', 'rotation=180', '--scale', '2']) == 0
    window, = windows
    assert window.settings['rotation'] == 180
    assert window.settings['numpad_arrangement'] == 'original'
    assert window.scale == 2
    assert machines[0].profile.quantum == 100000
    assert host.read_text() == json.dumps({'rotation': 90, 'numpad_arrangement': 'original'})


def test_invalid_host_hardware_override_is_rejected_before_machine(tmp_path, monkeypatch):
    machines = stub_machine(monkeypatch, FIRMWARE_SHA256)
    assert cli.main(arguments(tmp_path) + ['--host-set', 'dsp_policy=boot-peer']) == 1
    assert machines == []


@pytest.mark.parametrize('value', ['0', '13', 'invalid'])
def test_cli_rejects_invalid_display_scales(value):
    with pytest.raises(SystemExit):
        cli.build_parser().parse_args(['firmware.bin', '--scale', value])


def test_cli_default_scale_uses_shared_auto_policy():
    assert cli.build_parser().parse_args(['firmware.bin']).scale == 'auto'
