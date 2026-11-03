"""Host routing doubles and SDL dummy events; no physical keyboard acceptance."""
import json
from types import SimpleNamespace

import pytest

from ot208 import cli, native_audio_bridge
from tests.test_ot208_persistence_cli import setup
from tests.test_ot208_shared_window import HostOnlyMachine, native_frame, key


@pytest.mark.parametrize('off', [False, None, True])
def test_off_phone_never_polls_guest_serial_endpoints(off):
    calls = []
    cli._poll_interfaces(SimpleNamespace(poll=lambda: calls.append('poll')),
                         SimpleNamespace(powered_off=off))
    assert calls == ([] if off is True else ['poll'])


def cut_on_run(monkeypatch):
    original = cli.OT208Machine
    class Phone(original):
        powered_off = False
        def run(self, *args, **kwargs):
            assert not self.powered_off
            super().run(*args, **kwargs)
            self.powered_off = True
            return 'POWER_OFF'
    monkeypatch.setattr(cli, 'OT208Machine', Phone)


def test_native_off_result_flushes_storage_and_keeps_window_for_reset(tmp_path, monkeypatch):
    phones, windows, records, args = setup(monkeypatch, tmp_path,
        actions=[None, None, 'reset_requested', None, 'close'])
    cut_on_run(monkeypatch)
    assert cli.main(args) == 0
    assert len(phones) == 2 and [m.executed for m in phones] == [1, 1]
    assert all(m.powered_off for m in phones)
    assert [m for event, m in records if event == 'restore'] == phones
    assert all(any(event == 'flush' and m is phone for event, m in records) for phone in phones)
    assert windows[0].rebindings == [phones[1]] and windows[0].closed
    assert windows[0].statuses.count(cli.POWER_OFF_WINDOW_STATUS) == 2
    diagnostic = json.loads((tmp_path / 'diagnostic.json').read_text())
    assert diagnostic['result'] == 'POWER_OFF' and diagnostic['error'] is None
    assert diagnostic['host_reset_count'] == 1


@pytest.mark.parametrize('window', [False, True])
def test_loaded_off_phone_is_paused_before_any_run_or_serial_poll(tmp_path, monkeypatch, window):
    phones, windows, records, args = setup(monkeypatch, tmp_path,
        actions=['close'] if window else None)
    def loaded(machine, path):
        replacement = cli.OT208Machine(path, machine.profile, trace=lambda *a, **k: None, stop_at=None)
        replacement.powered_off = True
        return replacement
    monkeypatch.setattr(cli, 'load_state', loaded)
    polls = []
    class Endpoints:
        def __init__(self, *args): pass
        def start_requests(self, requests): pass
        def poll(self): polls.append('poll')
        def close(self): pass
    monkeypatch.setattr(cli, 'ATInterfaceManager', Endpoints)
    assert cli.main(args + ['--load-state', str(tmp_path / 'off.ppst')]) == 0
    assert len(phones) == 2 and all(phone.executed == 0 for phone in phones)
    assert polls == [] and not [row for row in records if row[0] == 'restore']
    assert any(event == 'flush' and m is phones[1] for event, m in records)
    assert json.loads((tmp_path / 'diagnostic.json').read_text())['result'] == 'POWER_OFF'
    if window:
        assert windows[0].gates == [False] and windows[0].statuses == [cli.POWER_OFF_WINDOW_STATUS]
        assert windows[0].closed


def test_storage_failure_does_not_report_durable_poweroff_success(tmp_path, monkeypatch):
    _, windows, _, args = setup(monkeypatch, tmp_path, actions=[None, 'close'],
        failure='explicit durable off failure')
    cut_on_run(monkeypatch)
    assert cli.main(args) == 1
    diagnostic = json.loads((tmp_path / 'diagnostic.json').read_text())
    assert diagnostic['result'] == 'POWER_OFF' and diagnostic['error'] is None
    assert diagnostic['storage_error'] == 'explicit durable off failure'
    assert windows[0].statuses[-1] == cli.POWER_OFF_WINDOW_STATUS


def test_dummy_window_loaded_off_blocks_contacts_audio_and_reopens_only_on_rebind(monkeypatch):
    from ot208.shared_window import OT208SharedWindow
    monkeypatch.setenv('SDL_VIDEODRIVER', 'dummy')
    monkeypatch.setenv('SDL_AUDIODRIVER', 'dummy')
    configured, serviced = [], []
    monkeypatch.setattr(native_audio_bridge, 'configure_host', lambda m, config: configured.append(m))
    monkeypatch.setattr(native_audio_bridge, 'service_host', lambda m: serviced.append(m))
    monkeypatch.setattr(native_audio_bridge, 'stop_host', lambda m: None)
    off = HostOnlyMachine(frame=native_frame())
    off.powered_off = True
    ui = OT208SharedWindow(off, scale=2)
    try:
        ui.pg.event.clear()
        key(ui, 'F7', True); key(ui, 'F7', False)
        ui.present()
        assert off.edges == [] and configured == serviced == []
        assert not ui._input_enabled
        ui._activate_host_action('reset')
        assert ui.pump() and ui.take_action() == 'reset_requested'
        running = HostOnlyMachine(frame=native_frame())
        running.powered_off = False
        ui.rebind(running)
        assert configured == [running] and ui._input_enabled
        key(ui, 'F7', True); key(ui, 'F7', False)
        assert running.edges == [(7, True), (7, False)] and off.edges == []
    finally:
        ui.close()
