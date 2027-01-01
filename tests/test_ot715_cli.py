"""Machine selection and host cleanup do not require bundled firmware bytes."""
import hashlib
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from ot715 import cli
from phoneemu.errors import MissingSaveStateError, Trap
from w5200 import cli as lg_cli
from w5200.config import load_config
from ot715.profile import OT715Profile


@pytest.mark.parametrize('value', [0, 1, None, 'true', 1.5])
def test_sound_diagnostics_profile_requires_boolean(value):
    with pytest.raises(ValueError, match='sound_diagnostics must be a boolean'):
        OT715Profile(sound_diagnostics=value)


def test_ot715_diagnostic_defaults_and_cli_optout_are_explicit():
    assert OT715Profile().timer0_board_clock is True
    assert OT715Profile().sound_diagnostics is True
    parser = cli.build_parser()
    assert parser.parse_args(['external.dat']).sound_diagnostics is None
    assert parser.parse_args(['external.dat', '--sound-diagnostics']).sound_diagnostics is True
    assert parser.parse_args(['external.dat', '--no-sound-diagnostics']).sound_diagnostics is False


def test_ot715_default_and_custom_scales_support_auto():
    assert OT715Profile().scale == 'auto'
    assert OT715Profile(scale=3).scale == 3
    for value in (True, 0, 13, '3', None):
        with pytest.raises(ValueError, match='scale must be auto'):
            OT715Profile(scale=value)


@pytest.mark.parametrize('selection', [[], ['--machine', 'lg-w5200']],
                         ids=['default-lg', 'explicit-lg'])
def test_default_and_explicit_lg_keep_existing_session_and_profile(monkeypatch, tmp_path, selection):
    calls = []
    expected = load_config()
    expected['audio']['playback'] = False

    class Session:
        def __init__(self, firmware, config, output, categories, stop_at, *, startup_mode):
            calls.append((firmware, config, output))
            self.machine = SimpleNamespace(
                model_id='lg-w5200', at=SimpleNamespace(),
                run=lambda *args, **kwargs: 'budget_exhausted')

        def close(self, result):
            return {'result': result}

    monkeypatch.setattr(lg_cli, 'RuntimeSession', Session)
    monkeypatch.setattr(cli, 'main', lambda argv: pytest.fail('LG request reached OT715 entry point'))
    output = str(tmp_path / 'lg')
    assert lg_cli.main(selection + ['external.bif', '--headless',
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
                            run_args=None, run_results=[], run_calls=[], ui=None, events=events,
                            window_actions=[], machines=[], serial_ports=[], serial_bridge=None,
                            serial_open_error=None, serial_close_error=None, on_run=None,
                            milestones={'MILESTONE_RESET_VECTOR': True})
    output = tmp_path / 'output'
    state.preferences = tmp_path / 'startup-settings.json'
    monkeypatch.setattr(cli.startup_prefs, 'preference_path', lambda device: state.preferences)
    monkeypatch.setattr(cli, 'gateway_preference_path', lambda: tmp_path / 'wap-gateway.json')

    class Trace:
        def __init__(self, directory, categories):
            Path(directory).mkdir(parents=True, exist_ok=True)
            self.directory = directory

        def __call__(self, category, event, **fields):
            state.traces.append((category, event, fields))

        def close(self):
            events.append('trace_close')

    class SerialBridge:
        def __init__(self, port):
            self.address = ('127.0.0.1', port or 49152)
            self.connected = False
            self.staging = bytearray()
            self.close_calls = self.close_client_calls = 0

        def close_client(self):
            self.connected = False
            self.staging.clear()
            self.close_client_calls += 1
            events.append('serial_client_close')

        def close(self):
            self.close_calls += 1
            events.append('serial_close')
            if state.serial_close_error is not None:
                raise state.serial_close_error

    class Machine:
        def __init__(self, firmware, **kwargs):
            state.kwargs = kwargs
            if state.init_error is not None:
                raise state.init_error
            state.machines.append(self)
            self.profile = kwargs['profile']
            self.model_id = 'alcatel-ot715'
            self.at_interfaces = None
            self.display = SimpleNamespace(capture_if_dirty=self.capture, frames={})
            self.keypad = object()
            self.sim_card = SimpleNamespace(inserted=kwargs['profile'].sim_inserted,
                                            operator_name=kwargs['profile'].sim_operator_name)
            self.flash_bus = SimpleNamespace(restore=lambda: events.append('flash_restore'))
            self.flash = SimpleNamespace(save=self.save, data=b'used', _baseline=b'fresh')

        def configure_host(self, settings):
            state.host_settings = dict(settings)

        def run(self, limit, **kwargs):
            state.run_args = (limit, kwargs)
            state.run_calls.append(state.run_args)
            events.append('run')
            if state.on_run is not None:
                state.on_run(self)
            if state.run_error is not None:
                raise state.run_error
            return state.run_results.pop(0) if state.run_results else state.result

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
            return {'machine': 'alcatel-ot715', 'milestones': state.milestones}

    class Window:
        def __init__(self, display, keypad, *, scale, sim=None, host_settings=None):
            state.ui = self
            self.sim = sim

        def set_savestates(self, store): self.savestates = store

        def set_at_interfaces(self, manager): self.at_interfaces = manager

        def set_cyberpoint_enabled(self, enabled): self.cyberpoint_enabled = enabled

        def set_optimization_mode(self, mode): self.optimization_mode = mode

        def configure_internet_gateway(self, host, port, allow_nonloopback, *, apply, probe):
            self.gateway = host, port, allow_nonloopback

        def set_internet_enabled(self, enabled): self.internet_enabled = enabled

        def release_state_inputs(self): return []

        def rebind(self, display, keypad, *, sim=None):
            self.sim = sim
            events.append('window_rebind')

        def set_notice(self, message, *, timeout=7.0):
            self.notice = message
            self.notice_timeout = timeout
            events.append('window_notice')

        def set_status(self, message):
            self.status = message

        def pump(self):
            return bool(state.window_actions)

        def take_action(self):
            return state.window_actions.pop(0)

        def present(self):
            pass

        def close(self):
            events.append('window_close')

    class Interfaces:
        def __init__(self, machine, settings):
            self.machine = machine
            machine.at_interfaces = self
            self.endpoint = None
            self.endpoint_kind = None
            self.closed = False
            state.interfaces = self

        def start_requests(self, requests):
            for channel, endpoint, host, port in requests:
                assert channel == 'wired' and endpoint in ('socket', 'stdio')
                assert self.machine.profile.serial_cable
                if endpoint == 'socket':
                    state.serial_ports.append(port)
                if state.serial_open_error is not None:
                    raise state.serial_open_error
                self.endpoint = state.serial_bridge = SerialBridge(port)
                self.endpoint_kind = endpoint
                events.append('serial_open')

        def state(self, channel):
            return {'endpoint': self.endpoint_kind if self.endpoint else 'off',
                    'address': self.endpoint.address if self.endpoint and self.endpoint_kind == 'socket' else None}

        def close(self):
            if self.closed:
                return
            self.closed = True
            if self.endpoint is not None:
                endpoint, self.endpoint = self.endpoint, None
                endpoint.close_client()
                endpoint.close()

        def rebind(self, replacement):
            self.close()
            self.machine.at_interfaces = None
            self.machine = replacement
            replacement.at_interfaces = self
            self.closed = False
            events.append('interfaces_rebind')

    import phoneemu.at_interfaces
    monkeypatch.setattr(phoneemu.at_interfaces, 'ATInterfaceManager', Interfaces)

    monkeypatch.setattr(cli, 'Trace', Trace)
    monkeypatch.setattr(cli, 'OT715Machine', Machine)
    monkeypatch.setattr(cli, 'OT715Window', Window)
    state.output = output
    state.invoke = lambda *extra: cli.main(['external.dat', '--output', str(output), *extra])
    state.summary = lambda: json.loads((output / 'summary.json').read_text(encoding='utf8'))
    return state


def test_window_gateway_override_requires_enable(lifecycle):
    assert lifecycle.invoke('--wap-udp-adapter', '127.0.0.1:9202') == 0
    assert lifecycle.ui.gateway == ('127.0.0.1', 9202, False)
    assert lifecycle.ui.internet_enabled is False
    assert not list(lifecycle.output.glob('wap-udp-*.jsonl'))


def test_window_can_enable_the_saved_gateway_before_guest_work(lifecycle, monkeypatch):
    from ot715.wap_udp import WapUdp
    from ot715.wap_window import save_gateway

    save_gateway(cli.gateway_preference_path(), '127.0.0.1:9202', False)
    attached = []
    monkeypatch.setattr(WapUdp, 'attach', lambda self, machine: attached.append((self, machine)))

    def check_gateway(machine):
        assert lifecycle.ui.internet_enabled
        assert lifecycle.ui.gateway == ('127.0.0.1', 9202, False)
        (transport, owner), = attached
        assert owner is machine and transport.address[1] == ('127.0.0.1', 9202)
        assert transport.socket is not None

    lifecycle.on_run = check_gateway
    assert lifecycle.invoke('--enable-internet') == 0
    assert attached[0][0].socket is None


@pytest.mark.parametrize('saved, override, expected', [
    (None, None, 'optimized-first'),
    ({}, None, 'optimized-first'),
    ({'mode': 'no-action'}, None, 'no-action'),
    ({'mode': 'no-action'}, 'optimized-first', 'optimized-first'),
], ids=['missing', 'empty', 'explicit', 'override'])
@pytest.mark.parametrize('headless', [False, True], ids=['window', 'headless'])
def test_ot715_startup_optimization_precedence(lifecycle, saved, override, expected, headless):
    if saved is not None:
        lifecycle.preferences.write_text(json.dumps(saved), encoding='utf8')
    options = ['--headless'] if headless else []
    if override is not None:
        options += ['--startup-settings', override]
    assert lifecycle.invoke(*options) == 0
    assert lifecycle.machines[0].startup_optimization_mode == expected
    if not headless and expected == 'no-action':
        assert lifecycle.ui.optimization_mode == expected


def test_ot_host_settings_apply_before_execution(lifecycle):
    assert lifecycle.invoke('--headless', '--host-set', 'timing_mode="deterministic"',
                            '--host-set', 'native_poll_cache=false') == 0
    assert lifecycle.host_settings['timing_mode'] == 'deterministic'
    assert lifecycle.host_settings['native_poll_cache'] is False


def test_at_endpoints_are_opt_in_and_leave_cable_detached(lifecycle):
    args = cli.build_parser().parse_args(['external.dat'])
    assert not args.at_console and not args.at_socket
    assert lifecycle.invoke('--headless') == 0
    assert lifecycle.kwargs['profile'].serial_cable is False
    assert lifecycle.interfaces.state('wired')['endpoint'] == 'off'
    assert lifecycle.serial_ports == []


@pytest.mark.parametrize('port', [0, 8765, 65535])
def test_at_socket_enables_explicit_cable_and_closes_listener(lifecycle, capsys, port):
    assert lifecycle.invoke('--headless', '--at-socket', f'wired=127.0.0.1:{port}') == 0
    assert lifecycle.kwargs['profile'].serial_cable is True
    assert lifecycle.serial_ports == [port]
    assert lifecycle.serial_bridge.close_calls == 1
    address = lifecycle.serial_bridge.address
    assert f'AT socket wired: {address[0]}:{address[1]}' in capsys.readouterr().out
    assert lifecycle.events == ['serial_open', 'run', 'serial_client_close', 'serial_close',
                                'flash_restore', 'flash_save', 'display_capture', 'snapshot',
                                'trace_close']


@pytest.mark.parametrize('spec', ['wired=127.0.0.1:-1', 'wired=127.0.0.1:65536',
                                  'unknown=127.0.0.1:1', 'wired=127.0.0.1:no'])
def test_invalid_at_requests_fail_before_guest_or_outputs(lifecycle, spec):
    with pytest.raises(SystemExit) as error:
        lifecycle.invoke('--at-socket', spec)
    assert error.value.code == 2
    assert lifecycle.events == [] and lifecycle.kwargs is None
    assert not lifecycle.output.exists()


def test_at_socket_does_not_silently_enable_factory_hle_in_strict_mode(lifecycle):
    assert lifecycle.invoke('--headless', '--at-socket', 'wired=127.0.0.1:0',
                            '--no-factory-resource-fallback') == 1
    assert lifecycle.kwargs is None
    assert lifecycle.serial_ports == []
    assert 'virtual serial cable requires factory-resource HLE' in lifecycle.summary()['result']
    assert lifecycle.events == ['trace_close']


def test_at_listener_failure_preserves_storage_and_closes_trace(lifecycle):
    lifecycle.serial_open_error = OSError('endpoint already in use')
    assert lifecycle.invoke('--headless', '--at-socket', 'wired=127.0.0.1:8765') == 1
    assert lifecycle.serial_ports == [8765] and lifecycle.serial_bridge is None
    assert lifecycle.run_calls == [] and lifecycle.ui is None
    assert lifecycle.events == ['flash_restore', 'flash_save', 'display_capture',
                                'snapshot', 'trace_close']
    assert lifecycle.summary()['result'] == 'endpoint already in use'


def test_at_close_failure_does_not_skip_other_shutdown_work(lifecycle):
    lifecycle.serial_close_error = OSError('serial close unavailable')
    assert lifecycle.invoke('--at-socket', 'wired=127.0.0.1:0') == 1
    assert lifecycle.serial_bridge.close_calls == 1
    assert lifecycle.events == ['serial_open', 'run', 'serial_client_close', 'serial_close',
                                'flash_restore', 'flash_save', 'display_capture', 'window_close',
                                'snapshot', 'trace_close']
    assert 'close AT interfaces: serial close unavailable' in lifecycle.summary()['result']


def test_state_load_turns_endpoints_off_and_discards_host_staging(lifecycle, monkeypatch):
    import phoneemu.savestates
    import ot715.state

    class Store:
        def __init__(self, machine, directory, **kwargs):
            self.machine, self.slot = machine, 1

        def load(self):
            replacement = cli.OT715Machine('external.dat', **lifecycle.kwargs)
            assert replacement.at_interfaces is None
            self.machine = replacement
            return replacement

    def dispose(machine):
        assert machine is lifecycle.machines[0] and machine.at_interfaces is None
        assert lifecycle.serial_bridge.close_calls == 1
        lifecycle.events.append('dispose')

    def on_run(machine):
        bridge = lifecycle.serial_bridge
        if len(lifecycle.run_calls) == 1:
            assert lifecycle.interfaces.state('wired')['endpoint'] == 'socket'
            bridge.connected = True
            bridge.staging.extend(b'old host command')
        else:
            assert machine is lifecycle.machines[1]
            assert machine.at_interfaces is lifecycle.interfaces
            assert lifecycle.interfaces.state('wired')['endpoint'] == 'off'
            assert not bridge.connected and bridge.staging == bytearray()
            assert bridge.close_client_calls == bridge.close_calls == 1

    monkeypatch.setattr(phoneemu.savestates, 'SlotStore', Store)
    monkeypatch.setattr(ot715.state, 'dispose', dispose)
    lifecycle.on_run = on_run
    lifecycle.run_results = ['load_state_requested', 'window_closed']
    assert lifecycle.invoke('--at-socket', 'wired=127.0.0.1:0', '--host-set',
                            'timing_mode="deterministic"') == 0
    assert lifecycle.serial_ports == [0]
    assert lifecycle.serial_bridge.close_calls == 1
    assert lifecycle.host_settings['timing_mode'] == 'deterministic'
    assert lifecycle.ui.savestates.machine is lifecycle.machines[1]
    assert lifecycle.events.index('interfaces_rebind') < lifecycle.events.index('window_rebind')
    assert lifecycle.events.index('serial_close') < lifecycle.events.index('dispose')


@pytest.mark.parametrize('error, timeout', [
    (ValueError('invalid UART state'), None),
    (FileNotFoundError('required input missing'), None),
    (MissingSaveStateError('save-state archive missing'), 7.0),
])
def test_failed_state_load_keeps_current_at_connection_and_machine(
        lifecycle, monkeypatch, error, timeout):
    import phoneemu.savestates
    import ot715.state

    class Store:
        def __init__(self, machine, directory, **kwargs):
            self.machine, self.slot = machine, 1

        def load(self):
            raise error

    def on_run(machine):
        bridge = lifecycle.serial_bridge
        assert machine is lifecycle.machines[0]
        assert machine.at_interfaces is lifecycle.interfaces
        if len(lifecycle.run_calls) == 1:
            bridge.connected = True
            bridge.staging.extend(b'pending host input')
        else:
            assert bridge.connected and bridge.staging == b'pending host input'
            assert bridge.close_calls == bridge.close_client_calls == 0

    monkeypatch.setattr(phoneemu.savestates, 'SlotStore', Store)
    monkeypatch.setattr(ot715.state, 'dispose', lambda machine: pytest.fail(
        'Failed state validation must not dispose the running machine'))
    lifecycle.on_run = on_run
    lifecycle.run_results = ['load_state_requested', 'window_closed']
    assert lifecycle.invoke('--at-socket', 'wired=127.0.0.1:0') == 0
    assert lifecycle.ui.notice == f'Save state failed: {error}'
    assert lifecycle.ui.notice_timeout == timeout
    assert len(lifecycle.machines) == 1
    assert lifecycle.serial_bridge.close_calls == 1
    assert lifecycle.serial_bridge.close_client_calls == 1
    assert 'interfaces_rebind' not in lifecycle.events and 'window_rebind' not in lifecycle.events


@pytest.mark.parametrize('selection', [[], ['--machine', 'lg-w5200']])
def test_lg_rejects_an_ot_channel_before_guest_initialization(monkeypatch, selection):
    monkeypatch.setattr(lg_cli, 'RuntimeSession', lambda *args, **kwargs:
                        pytest.fail('Unknown AT channel must not start an LG session'))
    monkeypatch.setattr(cli, 'main', lambda argv:
                        pytest.fail('Channel selection must not change selected device'))
    with pytest.raises(SystemExit) as error:
        lg_cli.main([*selection, 'external.bif', '--headless', '--at-socket',
                     'wired=127.0.0.1:0'])
    assert error.value.code == 2


def test_channel_discovery_does_not_construct_guest_or_open_outputs(lifecycle, capsys):
    assert cli.main(['--at-list-channels', '--output', str(lifecycle.output)]) == 0
    text = capsys.readouterr().out
    assert 'wired:' in text and 'Wired AT' in text and 'console, stdio, socket' in text
    assert 'infrared:' not in text
    assert lifecycle.machines == [] and lifecycle.events == []
    assert not lifecycle.output.exists()


@pytest.mark.parametrize('selection,channel', [
    ([], 'native'), (['--machine', 'lg-w5200'], 'native'),
    (['--machine', 'alcatel-ot715'], 'wired'),
])
def test_launcher_channel_discovery_needs_no_firmware(monkeypatch, capsys, selection, channel):
    monkeypatch.setattr(lg_cli, 'RuntimeSession', lambda *args, **kwargs:
                        pytest.fail('Discovery must not start a guest'))
    monkeypatch.setattr(cli, 'OT715Machine', lambda *args, **kwargs:
                        pytest.fail('Discovery must not start a guest'))
    assert lg_cli.main([*selection, '--at-list-channels']) == 0
    assert channel + ':' in capsys.readouterr().out


def test_headless_console_request_reports_display_requirement_before_outputs(lifecycle, capsys):
    with pytest.raises(SystemExit) as error:
        lifecycle.invoke('--headless', '--at-console', 'wired')
    assert error.value.code == 2
    assert 'graphical display' in capsys.readouterr().err
    assert lifecycle.machines == [] and not lifecycle.output.exists()


@pytest.mark.parametrize('arguments', [
    ['--at-console', 'native', '--at-console', 'native'],
    ['--at-console', 'native', '--at-socket', 'native=0'],
    ['--at-script', 'external.txt', '--at-socket', 'native=0'],
])
def test_lg_conflicting_at_ownership_fails_before_guest(monkeypatch, arguments):
    monkeypatch.setattr(lg_cli, 'RuntimeSession', lambda *args, **kwargs:
                        pytest.fail('Conflicting endpoints must not start a guest'))
    with pytest.raises(SystemExit) as error:
        lg_cli.main(['external.bif', *arguments])
    assert error.value.code == 2


def test_gui_cable_attachment_restarts_then_leaves_endpoints_off(lifecycle, monkeypatch):
    from dataclasses import replace
    from ot715 import session
    actions = []

    def attach(machine):
        actions.append(machine)
        assert machine.profile.serial_cable is False
        kwargs = dict(lifecycle.kwargs, profile=replace(machine.profile, serial_cable=True))
        return cli.OT715Machine('external.dat', **kwargs)

    monkeypatch.setattr(session, 'restart_with_serial_cable', attach)
    lifecycle.run_results = ['attach_at_cable_requested', 'window_closed']
    assert lifecycle.invoke() == 0
    assert actions == [lifecycle.machines[0]]
    assert lifecycle.machines[1].profile.serial_cable is True
    assert lifecycle.interfaces.machine is lifecycle.machines[1]
    assert lifecycle.ui.at_interfaces is lifecycle.interfaces
    assert lifecycle.interfaces.state('wired')['endpoint'] == 'off'
    assert len(lifecycle.run_calls) == 2


def test_strict_cable_attachment_does_not_enable_factory_hle(lifecycle):
    lifecycle.run_results = ['attach_at_cable_requested', 'window_closed']
    assert lifecycle.invoke('--no-factory-resource-fallback') == 0
    assert len(lifecycle.machines) == 1
    assert lifecycle.machines[0].profile.factory_resource_fallback is False
    assert lifecycle.machines[0].profile.serial_cable is False
    assert 'requires factory-resource HLE' in lifecycle.ui.notice
    assert lifecycle.interfaces.state('wired')['endpoint'] == 'off'


@pytest.mark.parametrize('initial_endpoint', [None, 'socket', 'stdio'])
def test_gui_repeated_cable_changes_do_not_reapply_initial_cli_endpoint(
        lifecycle, monkeypatch, initial_endpoint):
    from dataclasses import replace
    from ot715 import session
    observed = []

    def change(machine, attached):
        kwargs = dict(lifecycle.kwargs, profile=replace(machine.profile, serial_cable=attached))
        return cli.OT715Machine('external.dat', **kwargs)

    monkeypatch.setattr(session, 'restart_with_serial_cable', lambda machine: change(machine, True))
    monkeypatch.setattr(session, 'restart_without_serial_cable', lambda machine: change(machine, False))
    lifecycle.on_run = lambda machine: observed.append(
        (machine.profile.serial_cable, lifecycle.interfaces.state('wired')['endpoint']))
    lifecycle.run_results = (['detach_at_cable_requested', 'attach_at_cable_requested',
                              'detach_at_cable_requested', 'window_closed'] if initial_endpoint else
                             ['attach_at_cable_requested', 'detach_at_cable_requested',
                              'attach_at_cable_requested', 'detach_at_cable_requested', 'window_closed'])
    arguments = (['--at-socket', 'wired=127.0.0.1:0'] if initial_endpoint == 'socket' else
                 ['--at-stdio', 'wired'] if initial_endpoint == 'stdio' else [])
    assert lifecycle.invoke(*arguments) == 0
    assert observed == ([(True, initial_endpoint), (False, 'off'), (True, 'off'), (False, 'off')]
                        if initial_endpoint else [(False, 'off'), (True, 'off'), (False, 'off'),
                                                  (True, 'off'), (False, 'off')])
    assert lifecycle.machines[0].profile.serial_cable is bool(initial_endpoint)
    assert not lifecycle.machines[-1].profile.serial_cable
    assert lifecycle.serial_ports == ([0] if initial_endpoint == 'socket' else [])
    assert lifecycle.summary()['phone_restarts'] == (3 if initial_endpoint else 4)
    if initial_endpoint:
        assert lifecycle.serial_bridge.close_calls == 1


def test_cyberpoint_toggle_restarts_and_updates_authoritative_checkmark(lifecycle, monkeypatch):
    from dataclasses import replace
    from ot715 import session
    observed = []

    def change(machine, enabled):
        kwargs = dict(lifecycle.kwargs, profile=replace(machine.profile, enable_cyberpoint=enabled))
        return cli.OT715Machine('external.dat', **kwargs)

    monkeypatch.setattr(session, 'restart_with_cyberpoint', change)
    lifecycle.on_run = lambda machine: observed.append(
        (machine.profile.enable_cyberpoint, lifecycle.ui.cyberpoint_enabled,
         getattr(lifecycle.ui, 'notice', '')))
    lifecycle.run_results = ['enable_cyberpoint_requested', 'disable_cyberpoint_requested', 'window_closed']
    assert lifecycle.invoke() == 0
    assert observed == [(False, False, ''),
                        (True, True, 'Cyberpoint enabled — select Cyberpoint in Games.'),
                        (False, False, 'Cyberpoint disabled.')]
    assert lifecycle.summary()['phone_restarts'] == 2
    assert lifecycle.summary().get('sim_restarts', 0) == 0
    assert lifecycle.interfaces.machine is lifecycle.machines[-1]


@pytest.mark.parametrize('enabled', [False, True])
def test_failed_cyberpoint_toggle_retains_current_phone_and_checkmark(lifecycle, monkeypatch,
                                                                    tmp_path, enabled):
    from ot715 import session

    def refuse(machine, selected):
        assert selected is not enabled
        raise OSError('Cyberpoint reset refused')

    monkeypatch.setattr(session, 'restart_with_cyberpoint', refuse)
    path = tmp_path / 'profile.json'
    path.write_text(json.dumps({'enable_cyberpoint': enabled}), encoding='utf8')
    lifecycle.run_results = [('disable' if enabled else 'enable') + '_cyberpoint_requested',
                             'window_closed']
    assert lifecycle.invoke('--config', str(path)) == 0
    assert len(lifecycle.machines) == 1
    assert lifecycle.machines[0].profile.enable_cyberpoint is enabled
    assert lifecycle.ui.cyberpoint_enabled is enabled
    assert 'Cyberpoint reset refused' in lifecycle.ui.notice
    assert lifecycle.summary().get('phone_restarts', 0) == 0


def test_direct_ot_stdio_entry_redirects_diagnostics_and_preserves_native_stream(monkeypatch, capsys):
    from phoneemu.at_stdio import stdio_streams
    args = ['external.dat', '--at-stdio', 'wired', '--headless']

    def run(arguments):
        assert arguments is args
        print('[Ogygia] diagnostics remain separate')
        stdio_streams()[1].write('AT\r\r\nOK\r\n')
        return 19

    monkeypatch.setattr(cli, '_main', run)
    assert cli.main(args) == 19
    output = capsys.readouterr()
    assert output.out == 'AT\r\r\nOK\r\n'
    assert output.err == '[Ogygia] diagnostics remain separate\n'


def test_gui_failed_cable_detach_retains_attached_profile_and_endpoint(lifecycle, monkeypatch):
    from ot715 import session
    observed = []

    def refuse(machine):
        raise OSError('cannot save phone storage before detaching')

    monkeypatch.setattr(session, 'restart_without_serial_cable', refuse)
    lifecycle.on_run = lambda machine: observed.append(
        (machine.profile.serial_cable, lifecycle.interfaces.state('wired')['endpoint']))
    lifecycle.run_results = ['detach_at_cable_requested', 'window_closed']
    assert lifecycle.invoke('--at-socket', 'wired=127.0.0.1:0') == 0
    assert observed == [(True, 'socket'), (True, 'socket')]
    assert len(lifecycle.machines) == 1 and lifecycle.machines[0].profile.serial_cable
    assert 'cannot save phone storage before detaching' in lifecycle.ui.notice
    assert 'phone_restarts' not in lifecycle.summary()


@pytest.mark.parametrize('save_error', [None, OSError('cannot save phone state')])
def test_ot_open_rom_waits_for_successful_storage_and_runtime_cleanup(lifecycle, monkeypatch, save_error):
    from phoneemu import host_actions
    lifecycle.save_error = save_error
    original_window = cli.OT715Window
    class SelectingWindow(original_window):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.open_firmware_path = 'selected.bif'
    monkeypatch.setattr(cli, 'OT715Window', SelectingWindow)
    monkeypatch.setattr(host_actions, 'launch_firmware', lambda path: lifecycle.events.append(('launch', path)))
    assert lifecycle.invoke() == (1 if save_error else 0)
    if save_error:
        assert not any(isinstance(event, tuple) and event[0] == 'launch' for event in lifecycle.events)
    else:
        assert lifecycle.events[-1] == ('launch', 'selected.bif')
        assert lifecycle.events.index('flash_save') < lifecycle.events.index('window_close') < lifecycle.events.index('trace_close')


def test_ot_slot_actions_resume_and_reapply_current_host_policy(lifecycle, monkeypatch):
    import phoneemu.savestates
    import ot715.state
    actions = []
    class Store:
        def __init__(self, machine, directory, **kwargs):
            self.machine, self.slot = machine, 1
        def cycle_slot(self): self.slot = self.slot % 5 + 1
        def save(self): actions.append(('save', self.slot))
        def load(self):
            actions.append(('load', self.slot))
            self.machine = cli.OT715Machine('external.dat', **lifecycle.kwargs)
            return self.machine
    monkeypatch.setattr(phoneemu.savestates, 'SlotStore', Store)
    monkeypatch.setattr(ot715.state, 'dispose', lambda machine: actions.append(('dispose', None)))
    lifecycle.run_results = ['next_state_slot_requested', 'save_state_requested',
                             'load_state_requested', 'window_closed']
    assert lifecycle.invoke('--host-set', 'timing_mode="deterministic"',
                            '--host-set', 'native_poll_cache=false') == 0
    assert actions == [('save', 2), ('load', 2), ('dispose', None)]
    assert lifecycle.ui.savestates.slot == 2
    assert lifecycle.host_settings['timing_mode'] == 'deterministic'
    assert lifecycle.host_settings['native_poll_cache'] is False
    assert len(lifecycle.run_calls) == 4


@pytest.mark.parametrize('arguments,expected', [
    ([], None), (['--factory-resource-fallback'], True),
    (['--no-factory-resource-fallback'], False),
])
def test_factory_resource_argument_preserves_unspecified_state(arguments, expected):
    args = cli.build_parser().parse_args(['external.dat', *arguments])
    assert args.factory_resource_fallback is expected


@pytest.mark.parametrize('arguments,expected', [([], True), (['--auto-power-on'], True),
                                               (['--no-auto-power-on'], False)])
def test_ot_startup_action_can_be_disabled_independently(lifecycle, arguments, expected):
    assert lifecycle.invoke('--headless', *arguments) == 0
    assert lifecycle.kwargs['profile'].auto_power_on is expected


@pytest.mark.parametrize('configured,arguments,expected', [
    (None, [], False), (None, ['--sim'], True), (True, ['--no-sim'], False),
    (False, ['--sim'], True), (True, [], True),
])
def test_ot_sim_cli_and_profile_choose_reset_presence(lifecycle, tmp_path, configured, arguments, expected):
    config_args = []
    if configured is not None:
        config = tmp_path / 'sim-profile.json'
        config.write_text(json.dumps({'sim_inserted': configured, 'sim_operator_name': 'Local'}))
        config_args = ['--config', str(config)]
    assert lifecycle.invoke('--headless', *config_args, *arguments, '--operator-name', 'Test') == 0
    assert lifecycle.kwargs['profile'].sim_inserted is expected
    assert lifecycle.kwargs['profile'].sim_operator_name == 'Test'


def test_ot_inserted_sim_cannot_silently_enable_hle_in_strict_mode(lifecycle):
    assert lifecycle.invoke('--headless', '--sim', '--no-factory-resource-fallback') == 1
    assert lifecycle.kwargs is None
    assert 'local SIM requires factory-resource HLE' in lifecycle.summary()['result']


def test_ot_window_restart_routes_sim_action_then_continues(lifecycle, monkeypatch):
    from ot715 import session
    calls = []
    def restart(machine, inserted):
        calls.append(inserted)
        machine.profile = cli.replace(lifecycle.kwargs['profile'], sim_inserted=inserted)
        machine.sim_card.inserted = inserted
        return machine
    monkeypatch.setattr(session, 'restart_with_sim', restart)
    lifecycle.run_results = ['insert_sim_requested', 'eject_sim_requested', 'window_closed']
    assert lifecycle.invoke() == 0
    assert calls == [True, False]
    assert lifecycle.summary()['sim_restarts'] == 2
    assert lifecycle.events.count('window_rebind') == 2
    assert lifecycle.events.count('window_close') == 1


def test_ot_reset_button_keeps_current_sim_and_continues_same_window(lifecycle, monkeypatch):
    from ot715 import session
    calls = []

    def restart(machine):
        calls.append(machine.sim_card.inserted)
        machine.profile = lifecycle.kwargs['profile']
        return machine

    monkeypatch.setattr(session, 'restart_phone', restart)
    lifecycle.run_results = ['reset_requested', 'window_closed']
    assert lifecycle.invoke('--sim') == 0
    assert calls == [True]
    assert lifecycle.summary()['phone_restarts'] == 1
    assert 'sim_restarts' not in lifecycle.summary()
    assert lifecycle.events.count('window_rebind') == 1
    assert lifecycle.events.count('window_close') == 1


@pytest.mark.parametrize('action', ['reset_requested', 'insert_sim_requested'])
def test_failed_toolbar_restart_keeps_phone_and_reports_visible_notice(lifecycle, monkeypatch, action):
    from ot715 import session

    def refuse(*args):
        raise OSError('state cannot be saved')

    monkeypatch.setattr(session, 'restart_phone', refuse)
    monkeypatch.setattr(session, 'restart_with_sim', refuse)
    lifecycle.run_results = [action, 'window_closed']
    assert lifecycle.invoke() == 0
    assert lifecycle.ui.notice == 'Reboot failed: state cannot be saved'
    assert lifecycle.ui.notice_timeout is None
    assert 'window_rebind' not in lifecycle.events
    assert lifecycle.events.count('run') == 2
    assert lifecycle.events.count('window_close') == 1
    assert not lifecycle.ui.sim.inserted
    assert 'phone_restarts' not in lifecycle.summary()
    assert 'sim_restarts' not in lifecycle.summary()


def test_trap_keeps_window_visible_and_resumes_only_after_explicit_reset(lifecycle, monkeypatch):
    from ot715 import session
    lifecycle.run_error = Trap('unimplemented phone peripheral')
    lifecycle.window_actions = [None, 'reset_requested']
    sleeps, resets = [], []
    monkeypatch.setattr(cli.time, 'sleep', lambda delay: sleeps.append(delay))

    def restart(machine):
        assert lifecycle.ui.notice == 'unimplemented phone peripheral'
        assert lifecycle.ui.notice_timeout is None
        assert lifecycle.ui.status.startswith('Emulation stopped')
        assert len(lifecycle.run_calls) == 1  # Pumping a stopped UI executes no guest work.
        resets.append(machine)
        lifecycle.run_error = None
        machine.profile = lifecycle.kwargs['profile']
        return machine

    monkeypatch.setattr(session, 'restart_phone', restart)
    assert lifecycle.invoke() == 0
    assert len(resets) == 1 and len(lifecycle.run_calls) == 2
    assert sleeps == [0.016]
    assert lifecycle.events.count('window_rebind') == 1
    assert lifecycle.summary()['phone_restarts'] == 1
    assert lifecycle.summary()['result'] == 'window_closed'


def test_failed_reset_after_trap_does_not_retry_the_stopped_instruction(lifecycle, monkeypatch):
    from ot715 import session
    lifecycle.run_error = Trap('unknown transaction')
    lifecycle.window_actions = ['reset_requested']

    def refuse(machine):
        raise OSError('state cannot be saved')

    monkeypatch.setattr(session, 'restart_phone', refuse)
    assert lifecycle.invoke() == 1
    assert len(lifecycle.run_calls) == 1
    assert lifecycle.ui.notice == 'Reboot failed: state cannot be saved'
    assert 'window_rebind' not in lifecycle.events
    assert lifecycle.summary()['result'] == 'unknown transaction'


def test_headless_trap_exits_without_waiting_for_host_controls(lifecycle):
    lifecycle.run_error = Trap('strict unknown register')
    assert lifecycle.invoke('--headless') == 1
    assert lifecycle.ui is None and len(lifecycle.run_calls) == 1
    assert 'window_notice' not in lifecycle.events
    assert lifecycle.summary()['result'] == 'strict unknown register'


@pytest.mark.parametrize('headless', [False, True])
def test_native_power_off_is_normal_and_does_not_resume_guest(lifecycle, headless):
    lifecycle.result = 'powered_off'
    assert lifecycle.invoke(*(['--headless'] if headless else [])) == 0
    assert len(lifecycle.run_calls) == 1
    assert lifecycle.summary()['result'] == 'powered_off'
    assert not any(category == 'cpu' and event == 'trap'
                   for category, event, _ in lifecycle.traces)
    if not headless:
        assert lifecycle.ui.status == 'Phone is off — choose Reboot phone'


def test_native_power_off_keeps_reset_control_available(lifecycle, monkeypatch):
    from ot715 import session
    lifecycle.run_results = ['powered_off', 'window_closed']
    lifecycle.window_actions = [None, 'reset_requested']
    sleeps = []
    monkeypatch.setattr(cli.time, 'sleep', lambda delay: sleeps.append(delay))

    def restart(machine):
        assert len(lifecycle.run_calls) == 1
        assert lifecycle.ui.status == 'Phone is off — choose Reboot phone'
        return machine

    monkeypatch.setattr(session, 'restart_phone', restart)
    assert lifecycle.invoke() == 0
    assert len(lifecycle.run_calls) == 2
    assert sleeps == [0.016]
    assert lifecycle.events.count('window_rebind') == 1
    assert lifecycle.summary()['phone_restarts'] == 1


@pytest.mark.parametrize('configured,arguments,expected', [
    (None, [], True),
    (None, ['--no-factory-resource-fallback'], False),
    (False, [], False),
    (True, [], True),
    (False, ['--factory-resource-fallback'], True),
    (True, ['--no-factory-resource-fallback'], False),
])
def test_factory_resource_cli_overrides_config_in_both_directions(
        lifecycle, tmp_path, configured, arguments, expected):
    config_args = []
    if configured is not None:
        config = tmp_path / 'ot-profile.json'
        config.write_text(json.dumps({'factory_resource_fallback': configured}), encoding='utf8')
        config_args = ['--config', str(config)]
    assert lifecycle.invoke('--headless', *config_args, *arguments) == 0
    assert lifecycle.kwargs['profile'].factory_resource_fallback is expected


@pytest.mark.parametrize('flag', ['--factory-resource-fallback', '--no-factory-resource-fallback'])
@pytest.mark.parametrize('selection', [[], ['--machine', 'lg-w5200']])
def test_lg_loader_rejects_ot715_factory_resource_flags(monkeypatch, selection, flag):
    monkeypatch.setattr(lg_cli, 'RuntimeSession', lambda *args, **kwargs:
                        pytest.fail('LG session must not start after an OT-only argument'))
    monkeypatch.setattr(cli, 'main', lambda argv:
                        pytest.fail('OT-only HLE flags must not change machine selection'))
    with pytest.raises(SystemExit) as error:
        lg_cli.main([*selection, 'external.bif', '--headless', flag])
    assert error.value.code == 2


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
    assert lifecycle.events == ['run', *(['window_notice'] if isinstance(error, Trap) else []),
                                 'flash_restore', 'flash_save', 'display_capture',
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


def test_default_window_continues_across_budgets_until_user_closes(lifecycle):
    lifecycle.run_results = ['budget_exhausted', 'budget_exhausted', 'window_closed']
    assert lifecycle.invoke() == 0
    assert [limit for limit, _ in lifecycle.run_calls] == [1000] * 3
    assert all(options['ui'] is lifecycle.ui for _, options in lifecycle.run_calls)
    assert lifecycle.events == ['run', 'run', 'run', 'flash_restore', 'flash_save',
                                'display_capture', 'window_close', 'snapshot', 'trace_close']
    assert lifecycle.summary()['result'] == 'window_closed'


def test_headless_default_remains_bounded(lifecycle):
    lifecycle.result = 'budget_exhausted'
    assert lifecycle.invoke('--headless') == 2
    assert lifecycle.run_calls == [(10000, {'quantum': None, 'ui': None})]


def test_ot715_console_summary_omits_first_key_milestones(lifecycle, capsys):
    lifecycle.result = 'budget_exhausted'
    lifecycle.milestones['MILESTONE_FIRST_KEYPAD_IRQ'] = True
    lifecycle.milestones['MILESTONE_FIRST_UI_KEY_EVENT'] = True
    assert lifecycle.invoke('--headless') == 2
    console = json.loads(capsys.readouterr().out)
    assert console['milestones'] == {'MILESTONE_RESET_VECTOR': True}
    assert lifecycle.summary()['milestones'] == lifecycle.milestones


def test_explicit_unlimited_headless_run_stops_at_native_milestone(lifecycle, capsys):
    lifecycle.run_results = ['budget_exhausted', 'MILESTONE_FIRST_UI_KEY_EVENT']
    assert lifecycle.invoke('--headless', '--max-quanta', '0',
                            '--stop-at', 'MILESTONE_FIRST_UI_KEY_EVENT') == 0
    assert [limit for limit, _ in lifecycle.run_calls] == [1000, 1000]
    assert json.loads(capsys.readouterr().out)['result'] == 'milestone_reached'
    assert lifecycle.summary()['result'] == 'MILESTONE_FIRST_UI_KEY_EVENT'


def test_negative_run_budget_fails_before_opening_outputs(lifecycle):
    with pytest.raises(SystemExit) as error:
        lifecycle.invoke('--max-quanta', '-1')
    assert error.value.code == 2
    assert lifecycle.events == []
    assert not lifecycle.output.exists()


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


def test_external_firmware_cannot_be_used_as_nvram_output(tmp_path, capsys):
    filename = os.environ.get('OT715_FIRMWARE')
    if not filename:
        pytest.skip('Set OT715_FIRMWARE to an external original OT-715 raw image')
    firmware = Path(filename)
    before = hashlib.sha256(firmware.read_bytes()).hexdigest()
    output = tmp_path / 'diagnostics'
    assert cli.main([str(firmware), '--headless', '--nvram', str(firmware),
                     '--output', str(output)]) == 1
    assert 'must not replace the firmware input' in capsys.readouterr().out
    assert hashlib.sha256(firmware.read_bytes()).hexdigest() == before
    assert not output.exists()  # Reject before any output file is opened.


@pytest.mark.parametrize('role', ['firmware', 'nvram', 'config'])
@pytest.mark.parametrize('name', ['trace.jsonl', 'summary.json', 'main-latest.png',
                                 'main-latest.raw', 'main-000001.png',
                                 'main-999999.raw', 'main-1000000.json',
                                 'sound-errors.jsonl', 'sound-errors.jsonl.1',
                                 'sound-errors.jsonl.2', 'sound-errors.jsonl.3',
                                 'sound-errors.jsonl.4'])
def test_generated_outputs_cannot_replace_input_or_nvram_files(
        monkeypatch, tmp_path, capsys, role, name):
    output = tmp_path / 'output'
    output.mkdir()
    protected = output / name
    original = b'prior input or persistent state must survive exactly'
    protected.write_bytes(original)
    monkeypatch.setattr(cli, 'Trace', lambda *args, **kwargs:
                        pytest.fail('Collision must be rejected before opening trace'))
    monkeypatch.setattr(cli, 'OT715Machine', lambda *args, **kwargs:
                        pytest.fail('Collision must be rejected before machine construction'))
    arguments = [str(protected) if role == 'firmware' else 'external.dat',
                 '--headless', '--output', str(output)]
    if role != 'firmware':
        arguments.extend(['--' + role, str(protected)])
    if role == 'nvram':
        arguments.append('--fresh-nvram')
    assert cli.main(arguments) == 1
    assert 'conflicts with generated' in capsys.readouterr().out
    assert protected.read_bytes() == original
    assert set(output.iterdir()) == {protected}


@pytest.mark.parametrize('alias_kind', ['hardlink', 'symlink'])
@pytest.mark.parametrize('name', ['trace.jsonl', 'main-000123.raw',
                                 'sound-errors.jsonl', 'sound-errors.jsonl.4'])
def test_existing_generated_alias_to_external_input_is_rejected(
        monkeypatch, tmp_path, capsys, alias_kind, name):
    output = tmp_path / 'output'
    output.mkdir()
    protected = tmp_path / 'original.dat'
    protected.write_bytes(b'external original bytes')
    generated = output / name
    try:
        if alias_kind == 'hardlink':
            os.link(protected, generated)
        else:
            generated.symlink_to(protected)
    except OSError as error:
        pytest.skip(f'Host cannot create {alias_kind}: {error}')
    monkeypatch.setattr(cli, 'Trace', lambda *args, **kwargs:
                        pytest.fail('Output alias must be rejected before opening trace'))
    assert cli.main([str(protected), '--headless', '--output', str(output)]) == 1
    assert 'conflicts with generated' in capsys.readouterr().out
    assert protected.read_bytes() == generated.read_bytes() == b'external original bytes'


@pytest.mark.parametrize('role', ['firmware', 'config'])
def test_nvram_cannot_replace_an_input_through_normalized_path(
        monkeypatch, tmp_path, capsys, role):
    output = tmp_path / 'output'
    output.mkdir()
    (tmp_path / 'other').mkdir()
    protected = tmp_path / 'original.data'
    protected.write_bytes(b'unchanged input')
    alias = tmp_path / 'other' / '..' / protected.name
    monkeypatch.setattr(cli, 'Trace', lambda *args, **kwargs:
                        pytest.fail('Input/NVRAM alias must be rejected before opening trace'))
    arguments = [str(protected) if role == 'firmware' else 'external.dat',
                 '--headless', '--nvram', str(alias), '--fresh-nvram', '--output', str(output)]
    if role == 'config':
        arguments.extend(['--config', str(protected)])
    assert cli.main(arguments) == 1
    assert 'must not replace' in capsys.readouterr().out
    assert protected.read_bytes() == b'unchanged input'
    assert list(output.iterdir()) == []


def test_default_nvram_path_cannot_replace_firmware(monkeypatch, tmp_path, capsys):
    output = tmp_path / 'output'
    output.mkdir()
    firmware = output / 'ot715.nv'
    firmware.write_bytes(b'original image despite unusual name')
    monkeypatch.setattr(cli, 'Trace', lambda *args, **kwargs:
                        pytest.fail('Default NVRAM alias must be rejected before trace'))
    assert cli.main([str(firmware), '--headless', '--output', str(output)]) == 1
    assert 'must not replace the firmware input' in capsys.readouterr().out
    assert firmware.read_bytes() == b'original image despite unusual name'


def test_ordinary_firmware_and_state_can_share_the_output_directory(lifecycle):
    lifecycle.output.mkdir()
    firmware, state = lifecycle.output / 'phone.dat', lifecycle.output / 'settings.nv'
    firmware.write_bytes(b'original image')
    state.write_bytes(b'prior state')
    assert cli.main([str(firmware), '--headless', '--nvram', str(state),
                     '--output', str(lifecycle.output)]) == 0
    assert firmware.read_bytes() == b'original image'
    assert state.read_bytes() == b'prior state'
    assert lifecycle.events[-1] == 'trace_close'


def test_trace_creation_error_is_reported_without_starting_the_machine(monkeypatch, tmp_path, capsys):
    def failed_trace(*args, **kwargs):
        raise OSError('output is not writable')
    monkeypatch.setattr(cli, 'Trace', failed_trace)
    monkeypatch.setattr(cli, 'OT715Machine', lambda *args, **kwargs:
                        pytest.fail('Machine must not start without its trace'))
    assert cli.main(['external.dat', '--headless', '--output', str(tmp_path / 'output')]) == 1
    assert 'output is not writable' in capsys.readouterr().out


def _select_rom_in_stopped_ot_window(lifecycle, monkeypatch, failure=None):
    """Select a new ROM from the host pump after the original guest trapped."""
    from phoneemu import host_actions
    original_window = cli.OT715Window

    def operation(label, action):
        def wrapped():
            action()
            if failure == label:
                raise OSError(f'{label} unavailable')
        return wrapped

    class SelectingWindow(original_window):
        def set_savestates(self, store):
            super().set_savestates(store)
            machine = store.machine
            machine.flash_bus.restore = operation('restore', machine.flash_bus.restore)
            machine.flash.save = operation('save', machine.flash.save)
            capture = machine.display.capture_if_dirty
            def capture_with_failure(read):
                capture(read)
                if failure == 'capture':
                    raise OSError('capture unavailable')
            machine.display.capture_if_dirty = capture_with_failure
            machine.host_audio = SimpleNamespace(close=operation(
                'audio', lambda: lifecycle.events.append('audio_close')))
            snapshot = machine.snapshot
            def snapshot_with_failure():
                value = snapshot()
                if failure == 'snapshot':
                    raise OSError('snapshot unavailable')
                return value
            machine.snapshot = snapshot_with_failure

        def pump(self):
            assert self.notice == 'unsupported guest peripheral'
            assert len(lifecycle.run_calls) == 1
            self.open_firmware_path = 'selected.bif'
            return False

        def close(self):
            super().close()
            if failure == 'window':
                raise OSError('window unavailable')

    if failure == 'summary':
        write_text = Path.write_text
        def refuse_summary(path, data, *args, **kwargs):
            if path == lifecycle.output / 'summary.json':
                raise OSError('summary unavailable')
            return write_text(path, data, *args, **kwargs)
        monkeypatch.setattr(Path, 'write_text', refuse_summary)
    lifecycle.run_error = Trap('unsupported guest peripheral')
    monkeypatch.setattr(cli, 'OT715Window', SelectingWindow)
    monkeypatch.setattr(host_actions, 'launch_firmware',
                        lambda path: lifecycle.events.append(('launch', path)))


def test_stopped_ot_phone_opens_selected_rom_after_successful_shutdown(lifecycle, monkeypatch):
    _select_rom_in_stopped_ot_window(lifecycle, monkeypatch)
    assert lifecycle.invoke() == 1  # Preserve the old guest's diagnostic status.
    assert lifecycle.summary()['result'] == 'unsupported guest peripheral'
    assert lifecycle.summary()['exit_status'] == 1
    assert len(lifecycle.run_calls) == 1
    assert lifecycle.events[-1] == ('launch', 'selected.bif')
    assert lifecycle.events.count(('launch', 'selected.bif')) == 1
    assert (lifecycle.events.index('flash_save') < lifecycle.events.index('audio_close')
            < lifecycle.events.index('window_close') < lifecycle.events.index('trace_close')
            < lifecycle.events.index(('launch', 'selected.bif')))


@pytest.mark.parametrize('failure', ['restore', 'save', 'capture', 'audio', 'window', 'snapshot', 'summary'])
def test_stopped_ot_rom_handoff_refuses_shutdown_failures(lifecycle, monkeypatch, failure):
    _select_rom_in_stopped_ot_window(lifecycle, monkeypatch, failure)
    assert lifecycle.invoke() == 1
    assert len(lifecycle.run_calls) == 1
    assert not any(isinstance(event, tuple) and event[0] == 'launch' for event in lifecycle.events)
    assert 'trace_close' in lifecycle.events
    if failure != 'summary':
        assert lifecycle.summary()['exit_status'] == 1
        assert 'cleanup failed:' in lifecycle.summary()['result']
    else:
        assert not (lifecycle.output / 'summary.json').exists()


@pytest.mark.parametrize('action', ['close', 'reset', 'headless'])
def test_unselected_stopped_ot_phone_never_launches_rom(lifecycle, monkeypatch, action):
    from phoneemu import host_actions
    from ot715 import session
    lifecycle.run_error = Trap('unsupported guest peripheral')
    monkeypatch.setattr(host_actions, 'launch_firmware',
                        lambda path: pytest.fail('No ROM was selected'))
    if action == 'reset':
        lifecycle.window_actions = ['reset_requested']
        def restart(machine):
            lifecycle.run_error = None
            machine.profile = lifecycle.kwargs['profile']
            return machine
        monkeypatch.setattr(session, 'restart_phone', restart)
    expected = 0 if action == 'reset' else 1
    assert lifecycle.invoke(*(['--headless'] if action == 'headless' else [])) == expected
    assert len(lifecycle.run_calls) == (2 if action == 'reset' else 1)

def test_send_file_passes_the_selected_path_and_displays_receipt(lifecycle, monkeypatch, tmp_path):
    from ot715 import file_transfer

    source = tmp_path / 'Ringtone.seq'
    lifecycle.run_results = ['send_file_requested', 'budget_exhausted', 'window_closed']
    transfers = []
    receipt = dict(status='PASS', path='/user_data/MELO/Ringtone.SEQ', verified=256)

    class Transfer:
        def __init__(self, machine):
            assert machine is lifecycle.machines[0]
            self.progress = self.last_result = None
            self.busy = self.closed = False
            transfers.append(self)

        def request(self, path):
            assert path == source
            self.progress = dict(stage='waiting')
            self.busy = True

        def after_run(self, result):
            if self.busy:
                self.progress = dict(stage='done', verified=256)
                self.last_result = receipt
                self.busy = False
            return result

        def close(self):
            self.closed = True

    def attach_chooser(machine):
        lifecycle.ui.take_file_path = lambda: source
        lifecycle.ui.set_file_transfer = lambda value: setattr(lifecycle.ui, 'progress', value)

    lifecycle.on_run = attach_chooser
    monkeypatch.setattr(file_transfer, 'NativeFileTransfer', Transfer)
    assert lifecycle.invoke() == 0
    backend, = transfers
    assert backend.closed
    assert lifecycle.ui.progress == {'stage': 'done', 'verified': 256}
    assert lifecycle.ui.notice == 'Saved Ringtone.SEQ to the phone’s Melodies folder.'
    assert lifecycle.summary()['file_transfers'] == [receipt]
