"""Second-stop passive provenance from genuine archives, with no new inputs."""
from copy import deepcopy
from dataclasses import replace
import json
import os
from pathlib import Path
import zipfile
from types import SimpleNamespace

import pytest

from ot208.machine import OT208Machine
from ot208.machine import OT208Board
from ot208.profile import OT208Profile, load_profile
from phoneemu import savestates
from tests.ot208_state_comparison import compare, fingerprint, _digest


@pytest.mark.parametrize('width', [1, 2, 4])
def test_host_routing_preserves_width_and_only_a_claimed_read_precedes_retired_owners(width):
    """Host-only routing fixture: never an external DSP or native result."""
    calls = []
    class Candidate:
        def read_override(self, address, actual_width, **context):
            calls.append((address, actual_width, context))
            return 0 if actual_width == 2 else None
        def snapshot(self):
            return {'fixture': 'host-routing-only'}
    class Retired:
        def read_override(self, *args, **kwargs):
            raise ValueError('ordinary retired owner remains diagnostic')
    host = SimpleNamespace(profile=SimpleNamespace(), virtual_second_wt_stop_service=Candidate(),
        virtual_keytone_start=Retired(), cpu=SimpleNamespace(reg=lambda n: 0x12340000 + n),
        trace=lambda *args, **kwargs: None)
    board = OT208Board.__new__(OT208Board)
    board.machine = host
    if width == 2:
        assert board.read_value(0x5800041C, width) == 0
    else:
        with pytest.raises(ValueError, match='retired owner remains diagnostic'):
            board.read_value(0x5800041C, width)
    assert calls == [(0x5800041C, width, {'pc': 0x1234000F, 'sp': 0x1234000D})]


@pytest.fixture(scope='module')
def inputs():
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    directory = os.environ.get('OT208_SECOND_STOP_SOURCE')
    if not firmware or not directory:
        pytest.skip('external OT208_UNLOCKED_FIRMWARE and OT208_SECOND_STOP_SOURCE are required')
    return Path(firmware), Path(directory)


def fresh(inputs):
    return OT208Machine(inputs[0], replace(load_profile('profiles/ot208-unlocked.toml'),
        second_wt_stop_policy='strict', second_keytone_start_policy='strict', third_wt_stop_policy='strict',
        keytone_cycle_policy='strict'))


def loaded(inputs, archive='pre-store.ppst'):
    return savestates.load_state(fresh(inputs), inputs[1] / archive)


def graph_node(manifest, suffix):
    return next(n for n in manifest['graph']['nodes'] if n.get('cls') == 'ot208.' + suffix)


def rewrite(source, target, change):
    with zipfile.ZipFile(source) as archive:
        data = {name: archive.read(name) for name in archive.namelist()}
    manifest = json.loads(data['manifest.json'])
    change(manifest)
    data['manifest.json'] = json.dumps(manifest).encode()
    with zipfile.ZipFile(target, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
        for name, value in data.items():
            archive.writestr(name, value)


def test_legacy_pre_store_load_has_empty_disabled_observer_without_reconstructed_credit(inputs):
    m = loaded(inputs)
    state = m.virtual_second_wt_stop_service.snapshot()
    assert not state['enabled'] and state['recorded_native_stop_requests'] == 0
    assert state['issued_notifications'] == 0 and state['request'] is None
    assert m.instruction_clock() == 198617031 and m.cpu.reg(15) == 0x080E90CE
    assert m.diagnostic_memory_read(0x12748, 2) == b'\x03\0'
    assert m.virtual_wt_stop_service.snapshot()['issued_notifications'] == 7
    assert m.virtual_keytone_start.snapshot()['issued_test_inputs'] == 2


def observed(inputs):
    m = loaded(inputs)
    original = deepcopy(m.virtual_wt_stop_service.snapshot()['virtual_inputs'])
    assert m.run(1, quantum=2) == 'budget_exhausted'
    state = m.virtual_second_wt_stop_service.snapshot()
    assert state['recorded_native_stop_requests'] == 1
    assert state['request']['store_device_tick'] == 361375964
    assert state['request']['commit_device_tick'] == 361375965
    assert state['issued_notifications'] == 0 and state['next_deadline'] is None
    assert m.diagnostic_memory_read(0x12748, 2) == b'\x03\x01'
    assert m.virtual_wt_stop_service.snapshot()['virtual_inputs'] == original
    return m


def test_only_actual_new_pre_store_and_commit_create_a_separate_passive_request(inputs):
    m = observed(inputs)
    assert not m.virtual_second_wt_stop_service.enabled
    assert m.virtual_second_wt_stop_service.advance() is False
    assert m.virtual_wt_stop_service.snapshot()['issued_notifications'] == 7


def test_legacy_committed_flag_and_wait_cannot_bootstrap_a_missing_request(inputs):
    m = loaded(inputs, 'committed.ppst')
    assert m.diagnostic_memory_read(0x12748, 2) == b'\x03\x01'
    assert m.run(1, quantum=1000) == 'budget_exhausted'
    state = m.virtual_second_wt_stop_service.snapshot()
    assert state['request'] is None and state['issued_notifications'] == 0
    assert state['next_deadline'] is None


def test_new_archive_retains_passive_request_and_independent_old_budgets(inputs, tmp_path):
    m = observed(inputs)
    path = tmp_path / 'second-passive.ppst'
    savestates.save_state(m, path)
    resumed = savestates.load_state(m, path)
    assert resumed.virtual_second_wt_stop_service is not m.virtual_second_wt_stop_service
    assert resumed.virtual_second_wt_stop_service.snapshot() == m.virtual_second_wt_stop_service.snapshot()
    assert compare(m, resumed)['equal']
    for _ in range(2):
        assert m.run(1, quantum=10000) == resumed.run(1, quantum=10000) == 'budget_exhausted'
        assert compare(m, resumed)['equal']


@pytest.mark.parametrize('field', ['virtual_second_wt_stop_service'])
def test_current_schema_cannot_omit_new_owner_and_become_fresh(inputs, tmp_path, field):
    m = observed(inputs)
    good, bad = tmp_path / 'good.ppst', tmp_path / 'bad.ppst'
    savestates.save_state(m, good)
    rewrite(good, bad, lambda manifest: graph_node(manifest, 'machine.OT208Machine')['attrs'].pop(field))
    with pytest.raises(ValueError, match='Incomplete OT208 state fields'):
        savestates.load_state(m, bad)


@pytest.mark.parametrize('field', ['_request', '_pre', '_inputs'])
def test_current_schema_cannot_drop_second_request_or_budget_fields(inputs, tmp_path, field):
    m = observed(inputs)
    good, bad = tmp_path / 'good.ppst', tmp_path / 'bad.ppst'
    savestates.save_state(m, good)
    rewrite(good, bad, lambda manifest: graph_node(manifest,
        'virtual_second_wt_stop_service.VirtualSecondWTStopService')['attrs'].pop(field))
    with pytest.raises(ValueError, match='Incomplete OT208 state fields'):
        savestates.load_state(m, bad)


def _historical_star_projection(current, golden, source_archives):
    """Account only for three passive cursors absent from both old schemas.

    No request, token, timestamp, input budget, guest data or alias is masked.
    Current-state roundtrip tests continue to compare these scalars strictly.
    The projection operates solely on detached fingerprint dictionaries; it
    neither reconstructs old observations nor mutates either phone.
    """
    owners = (
        ('virtual_second_keytone_start', 'ot208.virtual_second_keytone_start.VirtualSecondKeytoneStart', '_observed_total'),
        ('virtual_keytone_cycle', 'ot208.virtual_keytone_cycle.VirtualKeytoneCycle', '_observed_total'),
        ('native_audio_programming_cycle', 'ot208.audio_programming_cycle.NativeAudioProgrammingCycle', '_observed_writes'),
    )
    for source in source_archives:
        with zipfile.ZipFile(source) as archive:
            manifest = json.loads(archive.read('manifest.json'))
        nodes = manifest['graph']['nodes']
        root = nodes[manifest['graph']['root']['ref']]['attrs']
        for name, cls, _ in owners:
            assert name not in root
            assert not any(node.get('cls') == cls for node in nodes)

    total = current.board.sherif.counts['writes']
    assert type(total) is int and total > 0
    input_stages = ('_idle', '_pre', '_accepted_request', '_request_commit', '_request',
                    '_initial_poll', '_sleep_call', '_sleep_return', '_reply', '_invalidated',
                    '_parents', '_frame_hash')
    for name, _, cursor in owners:
        actual, historical = getattr(current, name), getattr(golden, name)
        assert type(getattr(actual, cursor)) is int and getattr(actual, cursor) == total
        assert getattr(historical, cursor) is None
        left, right = deepcopy(actual.snapshot()), deepcopy(historical.snapshot())
        assert left.pop('observed_absolute_writes') == total
        assert right.pop('observed_absolute_writes') is None
        assert left == right  # No other public state may differ.
        for owner in (actual, historical):
            if name != 'native_audio_programming_cycle':
                assert owner.enabled is False
                assert all(getattr(owner, field) is None for field in input_stages)
                assert getattr(owner, '_pending_analog_ff', None) is None
                state = owner.snapshot()
                assert all(type(state[field]) is int and state[field] == 0 for field in
                    ('issued_idle_inputs', 'issued_start_replies', 'issued_test_inputs',
                     'recorded_native_requests', 'initial_authored_polls'))
            else:
                state = owner.snapshot()
                assert state['phase'] == 'unissued' and state['completed'] is False
                assert all(getattr(owner, field) is None for field in
                    ('_request', '_parents_hash', '_source_analog_hash', '_third_stop_hash',
                     '_enqueue', '_dequeue_store', '_dequeue', '_notification', '_invalid'))
                assert owner._queue_stores == owner._med_records == owner._prefix_records == []
                assert state['fir']['captured_halfwords'] == 0 and state['fir']['captured_writes'] == []
                assert state['med']['captured_accesses'] == [] and state['operation']['issued'] is False

    actual_fp, historical_fp = deepcopy(fingerprint(current)), deepcopy(fingerprint(golden))
    for _, cls, cursor in owners:
        actual_nodes = [node for node in actual_fp['graph']['nodes'] if node.get('cls') == cls]
        historical_nodes = [node for node in historical_fp['graph']['nodes'] if node.get('cls') == cls]
        assert len(actual_nodes) == len(historical_nodes) == 1
        fields = [pair for pair in actual_nodes[0]['attrs'] if pair[0] == cursor]
        old_fields = [pair for pair in historical_nodes[0]['attrs'] if pair[0] == cursor]
        assert len(fields) == len(old_fields) == 1 and fields[0][1] == total and old_fields[0][1] is None
        fields[0][1] = None
    # Only this derived digest changes; every other fingerprint field and all
    # canonical graph references/aliases retain the strict comparison contract.
    actual_fp['graph_sha256'] = _digest(actual_fp['graph'])
    return actual_fp, historical_fp


def test_legacy_standby_still_executes_native_star_with_second_inputs_disabled(inputs, tmp_path):
    directory = os.environ.get('OT208_WARM_STATE_RUN')
    if not directory:
        pytest.skip('external OT208_WARM_STATE_RUN is required for the native GUI continuation')
    from scripts.probe_ot208_key_transition import InternalStarProbe
    m = savestates.load_state(fresh(inputs), Path(directory) / 'standby.ppst')
    frames = tmp_path / 'native-star'
    (frames / 'frames').mkdir(parents=True)
    probe = InternalStarProbe(m, frames)
    for _ in range(1000):
        result = m.run(1, quantum=100000)
        probe.save_frames()
        if result == 'headless_native_star_visible':
            break
        assert result in ('budget_exhausted', 'headless_probe_contact_pressed')
    else:
        pytest.fail('legacy standby did not execute the native Star transition')
    golden = savestates.load_state(fresh(inputs), Path(directory) / 'uninterrupted-star/star.ppst')
    projection = _historical_star_projection(m, golden,
        (Path(directory) / 'standby.ppst', Path(directory) / 'uninterrupted-star/star.ppst'))
    result = compare(*projection)
    assert result['equal'], result['differences']
    assert m.instruction_clock() == 196608230 and m.display.frame_count == 19
    assert m.diagnostic_memory_read(0x735C, 4) == b'*\0\0\0'
    second = m.virtual_second_wt_stop_service.snapshot()
    assert not second['enabled'] and second['issued_notifications'] == 0 and second['request'] is None


@pytest.mark.parametrize('field', ['_second_shutdown_low2', 'virtual_second_wt_stop_service'])
def test_additive_migration_cannot_drop_history_already_present_in_its_source_schema(inputs, tmp_path, field):
    value = os.environ.get('OT208_THIRD_FIR_BOUNDARY')
    if not value:
        pytest.skip('external OT208_THIRD_FIR_BOUNDARY is required')
    source = Path(value) / 'next-boundary.ppst'
    settings = json.loads((source.parent / 'boundary-diagnostic.json').read_text())['settings']
    active = OT208Machine(inputs[0], OT208Profile(**settings))
    bad = tmp_path / 'missing-existing-history.ppst'
    name = 'analog_audio_power_request.AnalogAudioPowerRequest' if field.startswith('_') else 'machine.OT208Machine'
    rewrite(source, bad, lambda manifest: graph_node(manifest, name)['attrs'].pop(field))
    with pytest.raises(ValueError, match='Incomplete OT208 state fields'):
        savestates.load_state(active, bad)
