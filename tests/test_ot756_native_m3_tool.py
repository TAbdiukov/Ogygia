"""host-only launcher/artifact and timer-observer lifetime fixtures.

All launchers, machines and snapshots below are plain host fakes. No firmware
or CPU executes, and synthetic PASS records are not native milestone evidence.
"""
from copy import deepcopy
from collections import Counter
import importlib.util
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from ot756 import cli
from ot756.validation.m3_report import write_native_m3_reports
from ot756.validation.m3_timer import Source19TimerJoinObservation
from ot756.validation.native_m3 import NativeM3Collector
from test_ot756_native_m3_report import host_observation, identity, WORKER, NODE, HANDLE


@pytest.fixture
def tool(tmp_path, monkeypatch):
    path = Path(__file__).resolve().parents[1]/'scripts'/'validate_ot756_milestones.py'
    spec = importlib.util.spec_from_file_location('ot756_native_m3_tool_host_test', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    firmware = tmp_path/'external.bin'
    firmware.write_bytes(b'host fixture only; never executable')
    monkeypatch.setattr(module, 'load_ot756', lambda path: SimpleNamespace(path=firmware))
    return module, firmware


def fake_native_launch(module, output, monkeypatch, *, mode='valid', status=0):
    """The factory receives a HOST object; collector construction is replaced."""
    import ot756.validation.native_m3 as collector_module
    run_ids = []
    monkeypatch.setattr(collector_module, 'NativeM3Collector',
                        lambda machine, *, run_id: SimpleNamespace(run_id=run_id))
    def launch(arguments, *, observer_factory, diagnostic_profile):
        assert diagnostic_profile is True
        assert '--fresh-nvram' in arguments and '--stop-at' not in arguments
        owner = observer_factory(object())
        run_ids.append(owner.run_id)
        assert len(owner.run_id) == 32 and set(owner.run_id) <= set('0123456789abcdef')
        output.mkdir(exist_ok=True)
        summary = output/'summary.json'
        summary.write_text(json.dumps(dict(result='RUNTIME_RELOCATION' if mode == 'old-boundary'
            else 'native_m3_observed', milestones={})), encoding='utf8')
        stamp = 1_800_000_000_000_000_000 + len(run_ids)*1_000_000
        os.utime(summary, ns=(stamp, stamp))
        if mode == 'missing':
            return status
        journal = host_observation()
        journal['run_id'] = 'f'*32 if mode == 'old-run-id' else owner.run_id
        execution = dict(original_reset=True, run_result='native_m3_observed', run_exit_status=0,
            validation_host_stop=True, guest_result=None, guest_exit_status=None,
            code_fingerprint_before='a'*64, code_fingerprint_after='a'*64)
        write_native_m3_reports(output, journal, execution)
        native_path = output/'native-m3-report.json'
        native = json.loads(native_path.read_text(encoding='utf8'))
        if mode == 'fingerprint':
            native['execution']['code_fingerprint_after'] = 'b'*64
        elif mode == 'detailed-hash':
            native['detailed_sha256'] = '0'*64
        elif mode == 'execution-shape':
            native['execution'] = []
        if mode == 'malformed':
            native_path.write_bytes(b'[')
        else:
            native_path.write_text(json.dumps(native), encoding='utf8')
        return status
    monkeypatch.setattr(module, 'launch', launch)
    return run_ids


@pytest.mark.parametrize('mode,status,exit_code', [
    ('old-run-id', 0, 1), ('fingerprint', 0, 1), ('detailed-hash', 0, 1),
    ('malformed', 0, 1), ('execution-shape', 0, 1), ('missing', 0, 1), ('old-boundary', 0, 1),
    ('valid', False, 1), ('valid', 2, 2), ('valid', 130, 130),
])
def test_native_tool_rejects_stale_or_unbound_artifacts_and_preserves_exit(
        tool, tmp_path, monkeypatch, mode, status, exit_code):
    module, firmware = tool
    output = tmp_path/'run'
    fake_native_launch(module, output, monkeypatch, mode=mode, status=status)
    assert module.main([str(firmware), '--scenario', 'native-m3', '--output', str(output)]) == exit_code
    report = json.loads((output/'milestone-report.json').read_text(encoding='utf8'))
    assert report['status'] == {1:'FAIL', 2:'BUDGET_EXHAUSTED', 130:'STOPPED'}[exit_code]
    assert report['complete_m3'] is False
    assert report['run_exit_status'] == status
    assert report['scope'].endswith('focused IRQ contracts/G1 separate')
    if mode in ('fingerprint', 'malformed'):
        assert report['validation_host_stop'] is True
        assert report['guest_result'] is None and report['guest_exit_status'] is None


def test_each_host_launch_gets_fresh_uuid_and_explicit_validation_stop(tool, tmp_path, monkeypatch):
    module, firmware = tool
    output = tmp_path/'run'
    run_ids = fake_native_launch(module, output, monkeypatch)
    for _ in range(2):
        assert module.main([str(firmware), '--scenario', 'native-m3', '--output', str(output)]) == 0
        report = json.loads((output/'milestone-report.json').read_text(encoding='utf8'))
        assert report['status'] == 'PASS' and report['complete_m3'] is False
        assert report['validation_host_stop'] is True
        assert report['guest_result'] is None and report['guest_exit_status'] is None
        assert report['run_id'] == run_ids[-1]
    assert len(set(run_ids)) == 2


@pytest.mark.parametrize('target_name', ['native-m3-events.json', 'native-m3-report.json'])
def test_native_tool_rejects_input_alias_before_launch_or_parsing(tool, tmp_path, monkeypatch, target_name):
    module, firmware = tool
    output = tmp_path/'run'; output.mkdir()
    protected = firmware.read_bytes()
    os.link(firmware, output/target_name)
    monkeypatch.setattr(module, 'launch', lambda *a, **k: pytest.fail('unsafe launch'))
    with pytest.raises(SystemExit) as raised:
        module.main([str(firmware), '--scenario', 'native-m3', '--output', str(output)])
    assert raised.value.code == 1 and firmware.read_bytes() == protected


@pytest.mark.parametrize('payload', [None, b'[', b'[]', b'\xff', b' '*65])
def test_bounded_native_artifact_reader_returns_error_instead_of_partial_pass(tool, tmp_path, payload):
    module, _ = tool
    path = tmp_path/'evidence.json'
    if payload is not None:
        path.write_bytes(payload)
    value, raw, error = module.native_artifact(path, limit=64)
    assert value == {} and type(raw) is bytes and type(error) is str


@pytest.mark.parametrize('target_name,owner', [
    ('native-m3-events.json', 'firmware'), ('native-m3-report.json', 'firmware'),
    ('native-m3-events.json', 'config'), ('native-m3-report.json', 'config'),
])
def test_cli_path_validation_protects_native_outputs_without_constructing_machine(tmp_path, target_name, owner):
    firmware, config, nvram = [tmp_path/name for name in ('external.bin', 'policy.json', 'phone.nv')]
    for path in (firmware, config, nvram):
        path.write_bytes(b'protected host input')
    output = tmp_path/'run'; output.mkdir()
    original = firmware if owner == 'firmware' else config
    os.link(original, output/target_name)
    with pytest.raises(ValueError, match='aliases'):
        cli.validate_paths(firmware, output, nvram, config, validation=True)
    assert original.read_bytes() == b'protected host input'


def test_output_artifacts_cannot_alias_each_other(tmp_path):
    firmware = tmp_path/'external.bin'; firmware.write_bytes(b'protected host input')
    output = tmp_path/'run'; output.mkdir()
    trace = output/'trace.jsonl'; trace.write_bytes(b'prior host trace')
    os.link(trace, output/'native-m3-report.json')
    with pytest.raises(ValueError, match='artifacts must be separate'):
        cli.validate_paths(firmware, output, output/'phone.nv', validation=True)
    assert trace.read_bytes() == b'prior host trace'
    assert (output/'native-m3-report.json').read_bytes() == b'prior host trace'


def test_all_supported_keeps_native_m3_not_run_and_selects_diagnostic_profile(tool, tmp_path, monkeypatch):
    module, firmware = tool
    output = tmp_path/'run'
    calls = []
    def launch(arguments, *, diagnostic_profile):
        assert diagnostic_profile is True
        calls.append(arguments)
        output.mkdir()
        (output/'summary.json').write_text(json.dumps(dict(result='RUNTIME_RELOCATION',
            milestones={'RUNTIME_RELOCATION': True})), encoding='utf8')
        return 0
    monkeypatch.setattr(module, 'launch', launch)
    assert module.main([str(firmware), '--scenario', 'all-supported', '--output', str(output)]) == 0
    report = json.loads((output/'milestone-report.json').read_text(encoding='utf8'))
    assert report['status'] == 'PASS' and 'native-m3' in report['not_run']
    assert calls[0][-2:] == ['--stop-at', 'RUNTIME_RELOCATION']
    assert not (output/'native-m3-events.json').exists()


@pytest.mark.parametrize('observer_mode,exit_code', [
    ('none', 0), ('cleanup-error', 2), ('report-error', 2), ('run-error', 1),
])
def test_cli_optional_local_observer_does_not_change_guest_result_or_default_route(
        tmp_path, monkeypatch, observer_mode, exit_code):
    """Only a plain FakeMachine is constructed; the real CPU is never reached."""
    import ot756.firmware as firmware_module
    import phoneemu.at_interfaces as at_module
    import phoneemu.device_definition as host_module
    output = tmp_path/'run'
    firmware = tmp_path/'external.bin'; firmware.write_bytes(b'not executable')
    calls = []
    owner_summaries = {
        'dsp_mailbox': {'fixture_owner': 'dsp_mailbox'},
        'card_channel_config': {'fixture_owner': 'card_channel_config'},
        'error_log_timestamp': {'fixture_owner': 'error_log_timestamp'},
    }
    class HostTrace:
        def __init__(self, path, categories):
            path.mkdir(exist_ok=True)
        def __call__(self, *args, **kwargs):
            pass
        def close(self):
            pass
    class FakeMachine:
        model_id = 'alcatel-ot756'
        milestones = {'RUNTIME_RELOCATION': True}
        def __init__(self, *args, **kwargs):
            self.flash = SimpleNamespace(sectors={}, read_only=False)
            self.uc = SimpleNamespace(hook_add=lambda *args, **kwargs: 1,
                                      hook_del=lambda handle: None)
            calls.append(('construct', kwargs))
        def run(self, quanta):
            calls.append(('ordinary_run', quanta)); return 'RUNTIME_RELOCATION'
        def summary(self):
            keys = ('policy','rom_library','nor_byte_tail','nor_property','serial_fifo','free_counter_alarm',
                'frame_clock','frame_snapshot','log_timestamp','property_word','deadline_timer','queued_timer','source0_timer',
                'frame_power','board_policy','power','keypad','pwm','lcd','storage','board_time','card_channel_transport')
            return dict({key:{} for key in keys}, **owner_summaries, startup_contact_phase='idle',
                requested_instructions=0, instruction_entries=0, completed_instructions=0)
    monkeypatch.setattr(at_module, 'at_requests', lambda *a, **k: [])
    monkeypatch.setattr(host_module, 'load_host_settings', lambda *a, **k:
        {'allow_any_input': False, 'timing_mode': 'deterministic'})
    monkeypatch.setattr(cli.startup_settings, 'preference_path', lambda: tmp_path/'startup.json')
    monkeypatch.setattr(firmware_module, 'load_ot756', lambda path:
        SimpleNamespace(path=firmware, sha256='a'*64, data=b'not executable'))
    monkeypatch.setattr(cli, 'load_runtime_profile', lambda *a, **k:
        SimpleNamespace(quantum=1000, hold_startup_contact=False, snapshot=lambda:{}))
    monkeypatch.setattr(cli, 'tree_identity', lambda:
        {'code_fingerprint':'b'*64, 'revision':'host-only', 'dirty':''})
    monkeypatch.setattr(cli, 'Trace', HostTrace)
    monkeypatch.setattr(cli, 'OT756Machine', FakeMachine)
    class HostObserver:
        def run(self, quanta):
            calls.append(('host_observer_run', quanta))
            if observer_mode == 'run-error':
                raise RuntimeError('host observer fixture error')
            return 'budget_exhausted'
        def error(self, *args, **fields):
            calls.append(('host_observer_error', args))
        def close(self):
            calls.append(('host_observer_close',))
            if observer_mode == 'cleanup-error':
                raise RuntimeError('host cleanup fixture error')
        def report(self):
            if observer_mode == 'report-error':
                raise ValueError('host report fixture error')
            return {}
    options = {} if observer_mode == 'none' else {'observer_factory': lambda machine: HostObserver()}
    assert cli.main([str(firmware), '--headless', '--output', str(output), '--max-quanta', '3'],
                    **options) == exit_code
    summary = json.loads((output/'summary.json').read_text(encoding='utf8'))
    manifest = json.loads((output/'run-manifest.json').read_text(encoding='utf8'))
    # Registered raw UARTs exist, but this observer-only launch opens none.
    assert set(summary['serial_interfaces']) == {'wired', 'uart0', 'uart1'}
    assert all(row['endpoint'] == 'off' for row in summary['serial_interfaces'].values())
    for key, value in owner_summaries.items():
        assert summary[key] == value
        assert manifest[key] == value
    if observer_mode == 'none':
        assert calls[-1] == ('ordinary_run', 3)
        assert not (output/'native-m3-events.json').exists()
        assert not (output/'native-m3-report.json').exists()
        assert 'native_m3' not in summary
    else:
        assert ('host_observer_run', 3) in calls
        assert calls.count(('host_observer_close',)) == 1
        assert not any(kind == 'ordinary_run' for kind, *_ in calls)
        assert summary['exit_status'] == exit_code
        assert summary['native_m3']['status'] == 'FAIL'
        assert summary['native_m3']['execution']['guest_exit_status'] == exit_code


@pytest.mark.parametrize('poll_first', [False, True])
def test_source19_observer_releases_slot_reads_after_actual_free_in_either_poll_order(poll_first):
    """Known host bytes only: exercise lifetime, not native admission or callback."""
    task = dict(address=WORKER, stack_base=0x0314B64C, stack_bytes=0x5DC)
    poll_tcb = 0x1FFC
    state = {'current': poll_tcb if poll_first else WORKER, 'freed': False}
    reads, emitted = [], []
    slot = bytearray(32); slot[0x14:0x16] = HANDLE.to_bytes(2, 'little'); slot[0x18] = 1
    class HostObserver:
        sequence = 1
        created = {WORKER: {'entry_pointer': 0x03B7E249}, poll_tcb: {'entry_pointer': 0x03CD66DB}}
        def ordinary(self, address, width, writable=False):
            return 0 <= address and address+width <= 0x04000000
        def identity(self, address, width):
            return identity(address, width)
        def tcb(self, address):
            if address == WORKER:
                return dict(task)
            if address == poll_tcb:
                return dict(address=poll_tcb, stack_base=0x0314E948, stack_bytes=0xC80)
            return None
        def emit(self, label, **fields):
            emitted.append((label, fields))
        def read(self, address, width):
            reads.append((address, width))
            if address < NODE+32 and NODE < address+width:
                assert not state['freed'], 'expired native slot read'
                return bytes(slot[address-NODE:address-NODE+width])
            value = state['current'] if address == 0x2D30 else 1 if address == 0x03162BE0 else 0
            return value.to_bytes(width, 'little')
    observer = HostObserver()
    registers = [0]*16; registers[0] = NODE; registers[6] = 0x03162BD4
    observer.machine = SimpleNamespace(read=observer.read,
        cpu=SimpleNamespace(cpsr=0x33, reg=lambda n: registers[n]))
    helper = Source19TimerJoinObservation()
    helper.route = dict(id=1, generation=4, worker=WORKER, node=NODE, handle=HANDLE,
        freed=False, completed=False, owned_callback_store_seen=True)
    if poll_first:
        helper.observe(observer, 0x03CD673C, 2, (0x03CD673A, 2))
        assert helper.route['completed'] is True
        state['current'] = WORKER
    helper.observe(observer, 0x03B7E0C4, 2, (0x03B7E0C2, 2))
    assert helper.route['freed'] is True
    state['freed'] = True
    state['current'] = poll_tcb
    helper.observe(observer, 0x03CD673C, 2, (0x03CD673A, 2))
    helper.observe(observer, 0x03B7E0C4, 2, (0x03B7E0C2, 2))
    assert helper.route['completed'] is True
    assert sum(address == NODE for address, _ in reads) == 1
    assert any(name.endswith('one_shot_free_store_retired') for name, _ in emitted)


def host_collector():
    """Bypass the real constructor/hook entirely: event-envelope unit only."""
    collector = NativeM3Collector.__new__(NativeM3Collector)
    collector.machine = SimpleNamespace(context=lambda: dict(pc=0x03B7E26C, cpsr=0x33),
        instruction_entries=1, board=SimpleNamespace(timers=SimpleNamespace(elapsed_ticks=32, epochs=1)))
    collector.sequence, collector.record_id = 1, 0
    collector.counts, collector.omitted, collector._limits = Counter(), Counter(), Counter()
    collector.events, collector.errors = [], []
    collector.previous = (0x03B7E26C, 4)
    collector.source19_timer_join = Source19TimerJoinObservation()
    collector.source19_timer_join.route = {'worker': WORKER}
    collector.word = lambda address: WORKER if address == 0x2D30 else 0
    collector.identity = identity
    return collector


def test_collector_reserved_emit_field_is_diagnostic_instead_of_host_crash():
    collector = host_collector()
    collector.emit('host_probe', current_tcb=WORKER)
    assert collector.counts['observer_errors'] == 1
    assert collector.events[0]['current_tcb'] == WORKER
    assert collector.events[0]['invalid_payload'] == {'current_tcb': WORKER}
    assert collector.errors[0]['collisions'] == ['current_tcb']
    json.dumps(collector.events)


def test_collector_critical_cap_retains_counts_and_explicit_omission():
    collector = host_collector()
    for _ in range(129):
        collector.emit('source19_timer_join_host_probe')
    assert len(collector.events) == 128
    assert collector.counts['source19_timer_join_host_probe'] == 129
    assert collector.omitted == {'critical': 1}
    collector.events = [{}]*4096
    collector.emit('source19_timer_join_other_probe')
    assert len(collector.events) == 4096 and collector.omitted['critical'] == 2


def host_stop_collector(journal):
    """Plain host state only; maybe_stop must not invoke a real backend."""
    collector = host_collector()
    final = journal['events'][-1]
    registers = deepcopy(journal['stop']['cpu_before'])
    stop_calls = []
    collector.machine = SimpleNamespace(pending=None,
        cpu=SimpleNamespace(reg=lambda n: registers['registers'][n], snapshot=lambda: deepcopy(registers)),
        uc=SimpleNamespace(emu_stop=lambda: stop_calls.append('stop')),
        context=lambda: deepcopy(final['context']), instruction_entries=final['instruction_entries'],
        board=SimpleNamespace(timers=SimpleNamespace(elapsed_ticks=final['board_ticks'], epochs=final['board_epoch'])),
        quanta=73, requested_instructions=1000, ram=bytearray(b'host RAM sentinel'))
    collector.record_id = final['record_id']
    collector.previous = (final['context']['pc'], final['original_instruction']['size'])
    collector.source19_timer_join.route = deepcopy(journal['source19_timer_join']['route'])
    collector.stop, collector._classified_key = None, None
    collector.report = lambda: deepcopy(journal)
    def protected():
        machine = collector.machine
        return deepcopy(dict(cpu=machine.cpu.snapshot(), ram=bytes(machine.ram),
            ticks=machine.board.timers.elapsed_ticks, epoch=machine.board.timers.epochs,
            quanta=machine.quanta, requested=machine.requested_instructions,
            instruction_entries=machine.instruction_entries))
    return collector, stop_calls, protected


def test_complete_host_join_diagnostic_stop_changes_only_pending_and_backend_stop_call():
    collector, calls, protected = host_stop_collector(host_observation())
    before = protected()
    pc, width = collector.previous
    assert collector.maybe_stop(pc, width) is True
    assert collector.machine.pending == ('stop', 'native_m3_observed') and calls == ['stop']
    assert protected() == before
    assert collector.stop['context'] == collector.machine.context()
    assert collector.stop['cpu_before'] == collector.stop['cpu_after'] == before['cpu']
    assert collector.stop['pre_instruction'] is True and collector.stop['guest_mutation'] is False


def test_incomplete_host_join_cannot_trigger_diagnostic_stop():
    journal = host_observation()
    journal['events'] = [e for e in journal['events'] if not e['event'].endswith('one_shot_free_store_retired')]
    collector, calls, protected = host_stop_collector(journal)
    before = protected()
    assert collector.maybe_stop(*collector.previous) is False
    assert collector.machine.pending is None and collector.stop is None and calls == []
    assert protected() == before


def test_existing_trap_pending_is_never_replaced_by_diagnostic_success():
    collector, calls, protected = host_stop_collector(host_observation())
    collector.machine.pending = ('trap', 'existing strict guest boundary')
    collector.report = lambda: pytest.fail('must preserve pending before classifying')
    before = protected()
    assert collector.maybe_stop(*collector.previous) is False
    assert collector.machine.pending == ('trap', 'existing strict guest boundary')
    assert collector.stop is None and calls == [] and protected() == before


@pytest.mark.parametrize('previous,retained', [
    ((0x1BD30, 2), False), ((0x1BD18, 2), True),
])
def test_shared_updater_return_observes_programmer_pop_but_skips_later_getter(previous, retained):
    """Plain host hook dialect only; no endpoint, CPU or instruction executes."""
    journal = host_observation()
    active = deepcopy(next(e['program'] for e in journal['events']
        if e['event'] == 'm3_source0_timer_program_committed'))
    collector = NativeM3Collector.__new__(NativeM3Collector)
    collector.programs = {active['generation']: deepcopy(active)}
    original_programs = deepcopy(collector.programs)
    collector.machine = SimpleNamespace(
        cpu=SimpleNamespace(cpsr=0x33, reg=lambda register: 0),
        board=SimpleNamespace(queued_timer=SimpleNamespace(active=active),
            source0_timer=SimpleNamespace(phase='idle', event=None, receipt=None)))
    identities, emitted = [], []
    def original(address, width):
        identities.append((address, width))
        return identity(address, width)
    collector.identity = original
    collector.error = lambda *a, **k: pytest.fail('valid host stage reported an observer error')
    collector.word = lambda address: 0
    collector.irq = lambda: dict(depth=0)
    collector.emit = lambda name, **fields: emitted.append((name, fields))
    collector.observe_source0(0x16EE6, 4, previous)
    assert collector.programs == original_programs
    if retained:
        assert identities == [(0x16EE6, 4)] and len(emitted) == 1
        name, fields = emitted[0]
        assert name == 'm3_source0_timer_program_updater_returned'
        assert fields['program'] == active and fields['generation'] == active['generation']
        assert fields['previous_instruction'] == fields['expected_previous'] == (0x1BD18, 2)
        assert fields['previous_matches'] is True
    else:
        assert identities == [] and emitted == []


@pytest.mark.parametrize('changed', ('valid', 'r0', 'r4', 'freed'))
def test_native_head_zero_observes_relative_delta_not_period_and_keeps_live_owner(changed):
    """Original DDDA is STR r4,[r0,+4]; fake period10 must remain untouched."""
    active = deepcopy(next(e['program'] for e in host_observation()['events']
        if e['event'] == 'm3_source0_timer_program_committed'))
    collector = NativeM3Collector.__new__(NativeM3Collector)
    collector.programs = {active['generation']: active}
    collector.source0_generation = active['generation']
    registers = {0:NODE,4:0,7:0x03169D40}
    if changed == 'r0': registers[0] = NODE+0x20
    if changed == 'r4': registers[4] = NODE
    route = dict(node=NODE,worker=WORKER,freed=changed=='freed')
    slot_calls, reads, emitted = [], [], []
    def slot(observer, candidate, allocated):
        assert candidate is route and allocated == 0
        assert not route['freed'], 'expired timer slot reopened'
        slot_calls.append((route['node'],allocated))
        return b'controlled allocated slot'
    collector.source19_timer_join = SimpleNamespace(route=route,slot=slot)
    collector.machine = SimpleNamespace(
        cpu=SimpleNamespace(cpsr=0x33,reg=lambda n:registers.get(n,0)),
        board=SimpleNamespace(source0_timer=SimpleNamespace(phase='idle',event=None,receipt=None)))
    words = {NODE:10, NODE+4:0, 0x2D30:WORKER, 0x03169D44:NODE}
    def word(address):
        reads.append(address)
        return words.get(address,0)
    collector.word = word
    collector.identity = identity
    collector.irq = lambda: dict(depth=1)
    collector.error = lambda *a,**k:pytest.fail('valid host opcode reported an error')
    collector.emit = lambda name,**fields:emitted.append((name,fields))
    collector.observe_source0(0x03B7DDDC,2,(0x03B7DDDA,2))
    assert words[NODE]==10 and words[NODE+4]==0 and NODE not in reads
    if changed=='valid':
        assert slot_calls == [(NODE,0)] and NODE+4 in reads and len(emitted)==1
        name,fields=emitted[0]
        assert name=='m3_source0_head_delta_zero_retired'
        assert fields['head_delta']==0 and fields['timer_head']==NODE
        assert fields['previous_matches'] is True
    else:
        assert slot_calls==[] and NODE+4 not in reads and emitted==[]
