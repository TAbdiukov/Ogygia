"""Host-only launcher/session scheduling; no synthetic image executes as firmware."""
from dataclasses import replace
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from ot756 import cli, session, startup_settings
from ot756.profile import OT756Profile, load_runtime_profile


@pytest.fixture
def launch(monkeypatch, tmp_path):
    import ot756.firmware as firmware_module

    record = SimpleNamespace(machines=[], calls=[], window_budgets=[], traces=[], startup=[],
                             results=['budget_exhausted'], window_result='window_closed', document_import=[],
                             wap_gateways=[], internet_startup=[])
    firmware = tmp_path / 'routing-only.bin'
    firmware.write_bytes(b'host fixture; image validation mocked, never executed')
    output = tmp_path / 'output'

    class Trace:
        def __init__(self, directory, categories):
            Path(directory).mkdir(parents=True, exist_ok=True)
        def __call__(self, *args, **kwargs): pass
        def close(self): record.traces.append('closed')

    class Machine:
        model_id = 'alcatel-ot756'
        milestones = {}
        def __init__(self, image, profile, **options):
            self.profile, self.options = profile, options
            record.machines.append(self)
        def run(self, count):
            record.calls.append(count)
            result = record.results.pop(0)
            if isinstance(result, BaseException): raise result
            return result
        def summary(self):
            fields = ('policy', 'rom_library', 'nor_byte_tail', 'nor_property', 'serial_fifo',
                'dsp_mailbox', 'card_channel_config', 'card_channel_transport', 'free_counter_alarm',
                'frame_clock', 'frame_snapshot', 'log_timestamp', 'error_log_timestamp',
                'property_word', 'deadline_timer', 'queued_timer', 'source0_timer', 'frame_power',
                'board_policy', 'power', 'keypad', 'pwm', 'lcd', 'storage', 'board_time')
            return dict({field: {} for field in fields}, startup_contact_phase='held',
                        requested_instructions=0, instruction_entries=0, completed_instructions=0)

    def window(machine, settings, *, max_quanta, protected_inputs, interfaces=None,
               interface_requests=(), startup_preferences=None, startup_mode=startup_settings.DEFAULT_MODE,
               document_import=False, wap_gateway=None, allow_nonloopback_wap=False,
               wap_gateway_preferences=None, enable_internet=False, report_boot_progress=True,
               report_crash=None):
        assert wap_gateway_preferences == record.gateway_preferences
        assert wap_gateway_preferences in protected_inputs
        record.window_budgets.append(max_quanta)
        record.document_import.append(document_import)
        record.wap_gateways.append((wap_gateway, allow_nonloopback_wap))
        record.internet_startup.append(enable_internet)
        return machine, record.window_result, 0, {'open_firmware_path': None}

    monkeypatch.setattr(firmware_module, 'load_ot756', lambda path:
        SimpleNamespace(path=Path(path), sha256='a' * 64, data=b'never executed'))
    monkeypatch.setattr(cli, 'tree_identity', lambda: {'code_fingerprint': 'b' * 64})
    monkeypatch.setattr(cli, 'Trace', Trace)
    monkeypatch.setattr(cli, 'OT756Machine', Machine)
    monkeypatch.setattr(session, 'run_windowed', window)
    record.preferences = tmp_path / 'startup.json'
    record.gateway_preferences = tmp_path / 'wap-gateway.json'
    monkeypatch.setattr(startup_settings, 'preference_path', lambda: record.preferences)
    monkeypatch.setattr(cli.wap_udp, 'gateway_preference_path', lambda: record.gateway_preferences)
    monkeypatch.setattr(startup_settings, 'arm', lambda machine, options: record.startup.append(options))
    record.arguments = [str(firmware), '--output', str(output)]
    record.output = output
    return record


@pytest.mark.parametrize('headless', [False, True], ids=['window', 'headless'])
@pytest.mark.parametrize('sim_flag', [None, '--no-sim', '--sim'], ids=['default', 'absent', 'sim-flag'])
def test_default_runtime_profile_and_sim_are_separate_constructor_inputs(launch, headless, sim_flag):
    options = (['--headless'] if headless else []) + ([sim_flag] if sim_flag else [])
    assert cli.main(launch.arguments + options) == (2 if headless else 0)
    machine, = launch.machines
    assert machine.profile == load_runtime_profile()
    assert machine.profile.fast_nor is True
    assert machine.options['sim_inserted'] is (sim_flag != '--no-sim')
    assert launch.startup == ['optimized-first']
    manifest = json.loads((launch.output / 'run-manifest.json').read_text())
    assert manifest['profile'] == machine.profile.snapshot()
    assert 'sim_inserted' not in manifest['profile']
    assert manifest['work_budget']['quanta'] == (10000 if headless else 0)
    assert launch.calls == ([10000] if headless else [])
    assert launch.window_budgets == ([] if headless else [0])


def test_cli_partial_config_false_null_and_explicit_quantum_win(launch, tmp_path):
    config = tmp_path / 'overrides.json'
    config.write_text(json.dumps({'virtual_dsp_mailbox': False, 'virtual_property_word': None,
                                  'virtual_full_battery': False, 'fast_nor': False, 'quantum': 77}))
    assert cli.main(launch.arguments + ['--headless', '--config', str(config), '--quantum', '99']) == 2
    profile = launch.machines[0].profile
    assert profile.virtual_dsp_mailbox is False and profile.virtual_full_battery is False
    assert profile.fast_nor is False
    assert profile.virtual_property_word is None and profile.quantum == 99
    assert profile.virtual_periodic_clock is True and profile.counter_ticks_per_opportunity == 4
    assert launch.machines[0].options['sim_inserted'] is True


def test_explicit_fast_nor_and_startup_override_profile_and_saved_preference(launch, tmp_path):
    config = tmp_path / 'launch.json'
    config.write_text(json.dumps({'fast_nor': True}), encoding='utf8')
    startup_settings.save_preferences(launch.preferences, 'optimized-always')
    options = ['--headless', '--config', str(config), '--no-fast-nor', '--startup-settings', 'no-action']
    assert cli.main(launch.arguments + options) == 2
    assert launch.machines[0].profile.fast_nor is False
    assert launch.startup == ['no-action']
    assert startup_settings.load_preferences(launch.preferences) == 'optimized-always'


@pytest.mark.parametrize('budget', [1, 73])
def test_positive_headless_budget_retains_single_native_run_and_exit2(launch, budget):
    assert cli.main(launch.arguments + ['--headless', '--max-quanta', str(budget)]) == 2
    assert launch.calls == [budget]
    assert json.loads((launch.output / 'run-manifest.json').read_text())['status'] == 'BUDGET_EXHAUSTED'


@pytest.mark.parametrize(("args", "enabled"), [
    ([], True), (["--experimental-document-import"], True), (["--no-experimental-document-import"], False),
])
def test_document_import_flag_sets_the_window_preference(launch, args, enabled):
    assert cli.main(launch.arguments + args) == 0
    assert launch.document_import == [enabled]
    assert launch.machines[0].profile == load_runtime_profile()


def test_window_gateway_option_configures_the_toggle_without_starting_a_socket(launch, monkeypatch):
    def unexpected_socket(*_args):
        pytest.fail('Selecting a gateway activated the window transport')

    monkeypatch.setattr(cli.wap_udp, 'WapUdp', unexpected_socket)
    options = ['--wap-udp-adapter', '192.0.2.5:9201']
    assert cli.main(launch.arguments + options) == 1
    assert not launch.machines
    assert cli.main(launch.arguments + options + ['--allow-nonloopback']) == 0
    assert launch.wap_gateways == [('192.0.2.5:9201', True)]
    assert launch.internet_startup == [False]


def test_enable_internet_option_reaches_the_phone_session(launch):
    assert cli.main(launch.arguments + ['--enable-internet']) == 0
    assert launch.internet_startup == [True]


def test_headless_launch_ignores_window_gateway_preferences(launch, monkeypatch):
    def unexpected_gateway_access(*_args):
        pytest.fail('Headless launch accessed the desktop WAP gateway preference')

    monkeypatch.setattr(cli.wap_udp, 'gateway_preference_path', unexpected_gateway_access)
    monkeypatch.setattr(cli.wap_udp, 'WapUdp', unexpected_gateway_access)
    assert cli.main(launch.arguments + ['--headless']) == 2


@pytest.mark.parametrize('headless', [False, True], ids=['window', 'headless'])
def test_empty_startup_preferences_use_first_startup_default(launch, headless):
    launch.preferences.write_text('{}', encoding='utf8')
    options = ['--headless'] if headless else []
    assert cli.main(launch.arguments + options) == (2 if headless else 0)
    assert launch.startup == ['optimized-first']


@pytest.mark.parametrize('mode', ('no-action', 'original-always', 'optimized-always'))
def test_headless_loads_selected_optimization_mode(launch, mode):
    startup_settings.save_preferences(launch.preferences, mode)
    assert cli.main(launch.arguments + ['--headless']) == 2
    assert launch.startup == [mode]


@pytest.mark.parametrize('headless', [False, True])
def test_dcc_log_opt_in_uses_console_trace_for_either_launch(launch, headless):
    from ot756.debug_log import DebugLogTrace

    mode = ['--headless'] if headless else []
    assert cli.main(launch.arguments + ['--dcc-log'] + mode) == (2 if headless else 0)
    machine, = launch.machines
    trace = machine.options['trace']
    assert isinstance(trace, DebugLogTrace)
    assert trace.file.closed


@pytest.mark.parametrize('result,status', [('POWER_OFF', 0), (KeyboardInterrupt(), 130)],
                         ids=['native-stop', 'host-interrupt'])
def test_unlimited_headless_uses_ordinary_opportunities_until_actual_stop(launch, result, status):
    launch.results = ['budget_exhausted', result]
    assert cli.main(launch.arguments + ['--headless', '--max-quanta', '0']) == status
    assert launch.calls == [1, 1]
    manifest = json.loads((launch.output / 'run-manifest.json').read_text())
    assert manifest['work_budget']['quanta'] == 0 and manifest['exit_status'] == status
    assert manifest['status'] == 'STOPPED'


@pytest.mark.parametrize('budget', [0, 73], ids=['unlimited', 'positive'])
def test_explicit_window_budget_is_passed_unchanged(launch, budget):
    assert cli.main(launch.arguments + ['--max-quanta', str(budget)]) == 0
    assert launch.window_budgets == [budget]


@pytest.mark.parametrize('headless', [False, True])
def test_negative_budget_rejects_before_machine_trace_or_output(launch, headless):
    options = ['--headless'] if headless else []
    assert cli.main(launch.arguments + options + ['--max-quanta', '-1']) == 1
    assert not launch.machines and not launch.traces and not launch.output.exists()


def test_unbounded_diagnostic_observer_rejects_before_construction(launch):
    def observer(machine): pytest.fail('Unbounded diagnostic observer must not be constructed')
    assert cli.main(launch.arguments + ['--headless', '--max-quanta', '0'], observer_factory=observer) == 1
    assert not launch.machines and not launch.output.exists()


def test_current_state_construct_keeps_the_exact_live_profile(monkeypatch, tmp_path):
    from ot756 import machine as machine_module, state
    profile = OT756Profile(quantum=71, virtual_full_battery=False)
    class HostOwner:
        def __init__(self, **values): self.__dict__.update(values)
    source = HostOwner(firmware=SimpleNamespace(path=tmp_path / 'external.bin'),
        profile=profile, trace=object(), output=tmp_path / 'output',
        flash=SimpleNamespace(path=tmp_path / 'state.nv', read_only=True), stop_at='KERNEL_ENTRY',
        cpu=SimpleNamespace(native_hooks=SimpleNamespace(sparse_code=None)))
    calls = []
    monkeypatch.setattr(machine_module, 'OT756Machine', lambda *args, **kwargs: calls.append((args, kwargs)))
    state.construct(source)
    args, options = calls[0]
    assert args == (source.firmware.path, profile) and args[1] is profile
    assert options['fresh'] is True and options['read_only'] is True
    assert options['stop_at'] == 'KERNEL_ENTRY' and 'sim_inserted' not in options
    assert options['sparse_code_hooks'] is False


def window_fixture(monkeypatch, tmp_path, actions, results=None):
    calls = []
    current = SimpleNamespace(trace=lambda *args, **kwargs: None)
    replacement = SimpleNamespace(trace=current.trace)
    for label, machine in [('old', current), ('new', replacement)]:
        machine.run = lambda count, label=label: calls.append((label, count)) or (
            results.pop(0) if results else 'budget_exhausted')
    current.reset = lambda **kwargs: replacement
    ui = SimpleNamespace(open_firmware_path=None, statuses=[], notices=[], transfers=[], closed=False)
    queue = iter(actions)
    def pump():
        try: ui.action = next(queue)
        except StopIteration: return False
        return True
    ui.pump = pump
    ui.take_action = lambda: ui.action
    ui.after_run = lambda result: result
    ui.text_input = SimpleNamespace(snapshot=lambda: {'active': False, 'pending': 0})
    ui.set_savestates = lambda states: None
    def configure_gateway(*settings, **callbacks):
        vars(ui).update(gateway=settings, **callbacks)

    ui.configure_internet_gateway = configure_gateway
    ui.set_status = ui.statuses.append
    ui.set_notice = lambda text, **kwargs: ui.notices.append(text)
    ui.set_file_transfer = ui.transfers.append
    ui.rebind = lambda machine: None
    ui.release_state_inputs = lambda: None
    ui.close = lambda: setattr(ui, 'closed', True)
    states = SimpleNamespace(machine=current, load=lambda: replacement, slot=1)
    monkeypatch.setattr(session, 'SlotStore', lambda *args, **kwargs: states)
    monkeypatch.setattr(session, 'OT756Window', lambda *args, **kwargs: ui)
    monkeypatch.setattr(session.time, 'sleep', lambda seconds: None)
    return current, replacement, ui, calls, {'save_state_directory': str(tmp_path / 'states')}


def test_fast_nor_menu_changes_live_policy_before_resuming_guest_work(monkeypatch, tmp_path):
    machine, _, ui, calls, settings = window_fixture(
        monkeypatch, tmp_path, ['enable_fast_nor_requested', 'disable_fast_nor_requested'])
    machine.set_fast_nor = lambda enabled: calls.append(('fast_nor', enabled))
    ui.set_hack_enabled = lambda name, enabled: calls.append((name, 'checked', enabled))
    adopted, result, status, host = session.run_windowed(machine, settings, max_quanta=0)
    assert calls == [('fast_nor', True), ('fast_nor', 'checked', True), ('old', 1),
                     ('fast_nor', False), ('fast_nor', 'checked', False), ('old', 1)]
    assert adopted is machine and host['resets'] == 0 and status == 0
    assert result == 'window_closed'


@pytest.mark.parametrize('flag,enabled', [(None, False), ('--extra-openwave-heap', True),
                                          ('--no-extra-openwave-heap', False)])
def test_openwave_heap_cli_can_combine_with_both_other_hacks(launch, flag, enabled):
    args = ['--fast-nor', '--large-java-heap'] + ([flag] if flag is not None else [])
    assert cli.main(launch.arguments + args) == 0
    profile = launch.machines[0].profile
    assert profile.fast_nor and profile.large_java_heap and profile.large_openwave_heap is enabled


@pytest.mark.parametrize('heap,other_heap', [('java', 'openwave'), ('openwave', 'java')])
@pytest.mark.parametrize('enabled', (False, True))
@pytest.mark.parametrize('used', (False, True))
def test_heap_menu_only_reboots_after_use(monkeypatch, tmp_path, heap, other_heap, enabled, used):
    action = f'{"enable" if enabled else "disable"}_{heap}_heap_requested'
    name, other_name = f'large_{heap}_heap', f'large_{other_heap}_heap'
    machine, replacement, ui, calls, settings = window_fixture(monkeypatch, tmp_path, [action])
    machine.profile = load_runtime_profile(fast_nor=True, **{name: not enabled, other_name: True})
    machine.heap_requires_restart = lambda option: option == name and used

    def set_heap(value):
        machine.profile = replace(machine.profile, **{name: value})

    setattr(machine, f'set_{name}', set_heap)
    ui.set_hack_enabled = lambda option, value: calls.append(('check', option, value))

    def reset(*, profile):
        replacement.profile = profile
        return replacement

    machine.reset = reset
    adopted, result, status, report = session.run_windowed(machine, settings, max_quanta=0)
    assert (result, status) == ('window_closed', 0)
    assert report['resets'] == int(used)
    assert adopted is (replacement if used else machine)
    assert getattr(adopted.profile, name) is enabled
    assert adopted.profile.fast_nor and getattr(adopted.profile, other_name)
    assert (('check', name, enabled) in calls) is not used


@pytest.mark.parametrize('enable_at_startup', [False, True])
def test_internet_toggle_and_rebind_own_the_live_transport(monkeypatch, tmp_path, enable_at_startup):
    toggle = 'internet_toggle_requested'
    actions = [toggle, 'reset_requested', toggle, 'load_state_requested', toggle]
    machine, replacement, ui, _, settings = window_fixture(
        monkeypatch, tmp_path, actions[1:] if enable_at_startup else actions)
    owners, enabled, transports = [], [], []
    ui.set_internet_enabled = enabled.append

    class Transport:
        socket = object()
        closed = False

        def set_live_enabled(self, value):
            self.socket = object() if value else None

        def close(self):
            self.socket = None
            self.closed = True

    def open_transport(owner, gateway, allow_nonloopback):
        assert (gateway, allow_nonloopback) == ('127.0.0.1:9218', False)
        owners.append(owner)
        transports.append(Transport())
        return transports[-1]

    monkeypatch.setattr(session.WapUdp, 'open_window_transport', open_transport)
    preferences = tmp_path / 'wap-gateway.json'
    session.save_gateway_preferences(preferences, '127.0.0.1:9218', False)
    adopted, result, status, _ = session.run_windowed(
        machine, settings, max_quanta=0, wap_gateway_preferences=preferences,
        enable_internet=enable_at_startup)
    assert adopted is replacement and result == 'window_closed' and status == 0
    assert owners == [machine, replacement, replacement]
    assert enabled == [True, False, True, False, False, True]
    assert all(transport.closed for transport in transports)


def test_window_gateway_edits_preserve_enable_state_and_survive_reset(monkeypatch, tmp_path):
    toggle = 'internet_toggle_requested'
    opened, enabled, switched, probes = [], [], [], []

    def actions():
        assert ui.apply('127.0.0.1', 9218, False) == ('127.0.0.1', 9218, False)
        assert not opened
        yield toggle
        with pytest.raises(ValueError, match='Allow remote gateways'):
            ui.probe('192.0.2.1', 9219, False)
        with pytest.raises(ValueError, match='Allow remote gateways'):
            ui.apply('192.0.2.1', 9219, False)
        assert not switched and not probes
        ui.probe('127.0.0.1', 9219, False)
        assert not switched
        ui.apply('127.0.0.1', 9220, False)
        with pytest.raises(OSError, match='Controlled socket error'):
            ui.apply('127.0.0.1', 9221, False)
        yield 'reset_requested'

    machine, replacement, ui, _, settings = window_fixture(monkeypatch, tmp_path, actions())
    ui.set_internet_enabled = enabled.append

    class Transport:
        socket = object()

        def __init__(self, address):
            self.address = address

        def set_gateway(self, address, *, persist):
            if address[1][1] == 9221:
                raise OSError('Controlled socket error')
            persist()
            self.address = address
            switched.append(address[1])

        def close(self):
            self.socket = None

    def open_transport(owner, gateway, allow_nonloopback):
        opened.append((owner, gateway, allow_nonloopback))
        return Transport(session.endpoint(gateway, allow_nonloopback))

    monkeypatch.setattr(session.WapUdp, 'open_window_transport', open_transport)
    monkeypatch.setattr(session, 'GatewayProbe', lambda address: probes.append(address[1]))
    preferences = tmp_path / 'wap-gateway.json'
    adopted, result, status, _ = session.run_windowed(machine, settings, max_quanta=0,
                                                     wap_gateway_preferences=preferences)
    assert adopted is replacement and result == 'window_closed' and status == 0
    assert opened == [(machine, '127.0.0.1:9218', False), (replacement, '127.0.0.1:9220', False)]
    assert enabled == [True, False, True]
    assert probes == [('127.0.0.1', 9219)] and switched == [('127.0.0.1', 9220)]
    assert session.load_gateway_preferences(preferences) == ('127.0.0.1:9220', False)


def test_saved_gateway_survives_new_windows_and_command_line_override(monkeypatch, tmp_path):
    preferences = tmp_path / 'wap-gateway.json'
    opened = []

    def open_transport(_machine, gateway, allow_nonloopback):
        opened.append((gateway, allow_nonloopback))
        return SimpleNamespace(socket=object(), close=lambda: None)

    def save_from_editor():
        assert ui.gateway == ('127.0.0.1', 9201, False)
        assert ui.apply('2001:db8::1', 9218, True) == ('2001:db8::1', 9218, True)
        assert not opened
        yield 'internet_toggle_requested'

    monkeypatch.setattr(session.WapUdp, 'open_window_transport', open_transport)
    machine, _, ui, _, settings = window_fixture(monkeypatch, tmp_path, save_from_editor())
    first_enabled = []
    ui.set_internet_enabled = first_enabled.append
    session.run_windowed(machine, settings, max_quanta=0, wap_gateway_preferences=preferences)
    assert opened == [('[2001:db8::1]:9218', True)] and first_enabled == [True]
    opened.clear()
    assert json.loads(preferences.read_text(encoding='utf8')) == {
        'gateway': '[2001:db8::1]:9218', 'allow_nonloopback': True,
    }

    machine, _, ui, _, settings = window_fixture(monkeypatch, tmp_path, [])
    session.run_windowed(machine, settings, max_quanta=0, wap_gateway_preferences=preferences,
                         wap_gateway='127.0.0.1:9220')
    assert ui.gateway == ('127.0.0.1', 9220, False) and not opened

    def enable_from_new_window():
        assert ui.gateway == ('2001:db8::1', 9218, True) and not opened
        yield 'internet_toggle_requested'

    machine, _, ui, _, settings = window_fixture(monkeypatch, tmp_path, enable_from_new_window())
    enabled = []
    ui.set_internet_enabled = enabled.append
    session.run_windowed(machine, settings, max_quanta=0, wap_gateway_preferences=preferences)
    assert opened == [('[2001:db8::1]:9218', True)] and enabled == [True]


def test_invalid_saved_gateway_falls_back_to_loopback(monkeypatch, tmp_path):
    preferences = tmp_path / 'wap-gateway.json'
    preferences.write_text('{"gateway":"192.0.2.5:9201","allow_nonloopback":false}', encoding='utf8')
    machine, _, ui, _, settings = window_fixture(monkeypatch, tmp_path, [])
    _, _, status, _ = session.run_windowed(machine, settings, max_quanta=0,
                                          wap_gateway_preferences=preferences)
    assert status == 0 and ui.gateway == ('127.0.0.1', 9201, False)
    assert any('Could not load saved WAP gateway' in notice for notice in ui.notices)


@pytest.mark.parametrize('enabled', (True, False))
def test_document_import_launch_choice_survives_reset(monkeypatch, tmp_path, enabled):
    actions = ['send_file_requested', 'reset_requested', 'send_file_requested']
    machine, replacement, ui, _, settings = window_fixture(monkeypatch, tmp_path, actions)
    requests, backends = [], []
    ui.take_file_path = lambda: 'Document.xhtml'

    class Transfer:
        busy = False
        progress = None
        last_result = None

        def __init__(self, owner, *, document_import):
            self.owner, self.document_import = owner, document_import
            backends.append(self)

        def request(self, path):
            requests.append((self, path, self.document_import))

        def after_run(self, result):
            return result

        def close(self):
            pass

    monkeypatch.setattr(session, 'NativeFileTransfer', Transfer)
    adopted, _, status, host = session.run_windowed(machine, settings, max_quanta=0,
                                                   document_import=enabled)
    original, reset = backends
    assert original.owner is machine and reset.owner is replacement and adopted is replacement
    assert requests == [(original, 'Document.xhtml', enabled), (reset, 'Document.xhtml', enabled)]
    assert status == 0 and host['resets'] == 1


def test_zero_window_limit_keeps_running_ordinary_work_until_window_close(monkeypatch, tmp_path):
    machine, _, ui, calls, settings = window_fixture(monkeypatch, tmp_path, [None] * 6)
    adopted, result, status, report = session.run_windowed(machine, settings, max_quanta=0)
    assert adopted is machine and result == 'window_closed' and status == 0
    assert calls == [('old', 1)] * 6 and report['requested_opportunities'] == 6
    assert ui.closed and not any('Work budget reached' in text for text in ui.statuses)


def test_positive_window_limit_pauses_without_further_guest_work(monkeypatch, tmp_path):
    machine, _, ui, calls, settings = window_fixture(monkeypatch, tmp_path, [None] * 6)
    _, result, status, report = session.run_windowed(machine, settings, max_quanta=2)
    assert result == 'budget_exhausted' and status == 2
    assert calls == [('old', 1)] * 2 and report['requested_opportunities'] == 2
    assert any('Work budget reached' in text for text in ui.statuses)


@pytest.mark.parametrize('action,field', [('reset_requested', 'resets'), ('load_state_requested', 'loads')])
def test_reset_and_load_restart_the_same_positive_window_limit(monkeypatch, tmp_path, action, field):
    machine, replacement, _, calls, settings = window_fixture(
        monkeypatch, tmp_path, [None, None, None, action, None, None, None])
    adopted, result, status, report = session.run_windowed(machine, settings, max_quanta=2)
    assert adopted is replacement and result == 'budget_exhausted' and status == 2
    assert calls == [('old', 1), ('old', 1), ('new', 1), ('new', 1)]
    assert report['requested_opportunities'] == 4 and report[field] == 1
    assert report['opportunities_since_restart'] == 2


def test_unlimited_window_still_stops_guest_work_after_native_stop(monkeypatch, tmp_path):
    machine, _, _, calls, settings = window_fixture(
        monkeypatch, tmp_path, [None] * 6, results=['budget_exhausted', 'POWER_OFF'])
    _, result, status, report = session.run_windowed(machine, settings, max_quanta=0)
    assert result == 'POWER_OFF' and status == 0
    assert calls == [('old', 1)] * 2 and report['requested_opportunities'] == 2


@pytest.mark.parametrize('values', [{'virtual_full_battery': 0}, {'machine': 'alcatel-ot715'}])
def test_invalid_profile_rejects_before_machine_trace_or_output(launch, tmp_path, values):
    config = tmp_path / 'bad-profile.json'
    config.write_text(json.dumps(values), encoding='utf8')
    assert cli.main(launch.arguments + ['--headless', '--config', str(config)]) == 1
    assert not launch.machines and not launch.traces and not launch.output.exists()


@pytest.mark.parametrize('explicit_config', [False, True], ids=['minimal-default', 'explicit-json'])
def test_programmatic_diagnostic_profile_preserves_named_recipe_inputs(launch, tmp_path, explicit_config):
    options = ['--headless']
    expected = OT756Profile()
    if explicit_config:
        config = tmp_path / 'diagnostic.json'
        config.write_text(json.dumps({'quantum': 77, 'virtual_full_battery': False,
                                      'virtual_revision_id': None}), encoding='utf8')
        options += ['--config', str(config)]
        expected = OT756Profile(quantum=77, virtual_full_battery=False, virtual_revision_id=None)
    assert cli.main(launch.arguments + options, diagnostic_profile=True) == 2
    assert launch.machines[0].profile == expected
    assert launch.machines[0].profile.fast_nor is False
    assert launch.machines[0].options['sim_inserted'] is False


@pytest.mark.parametrize('value', [None, 1])
def test_diagnostic_profile_selection_requires_exact_bool(launch, value):
    assert cli.main(launch.arguments + ['--headless'], diagnostic_profile=value) == 1
    assert not launch.machines and not launch.output.exists()


@pytest.mark.parametrize('options,expected', [
    ([], {'enabled': True, 'playback': False}),
    (['--mute'], {'enabled': False, 'playback': False}),
    (['--volume', '0.6'], {'enabled': True, 'playback': False, 'volume': 0.6}),
])
def test_audio_cli_options_reach_the_model_before_native_execution(launch, options, expected):
    assert cli.main(launch.arguments + ['--headless'] + options) == 2
    assert launch.machines[0].options['audio_config'] == expected
    assert launch.calls == [10000]


@pytest.mark.parametrize('value', ('nan', 'inf', '-0.1', '1.1'))
def test_invalid_audio_volume_rejects_before_output_or_machine(launch, value):
    assert cli.main(launch.arguments + ['--headless', '--volume', value]) == 1
    assert not launch.machines and not launch.output.exists()
