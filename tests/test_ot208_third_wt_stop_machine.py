"""Third-owner routing and complete genuine archive histories; no DSP input."""
from copy import deepcopy
from dataclasses import replace
import json
import os
from pathlib import Path
from types import SimpleNamespace
import zipfile

import pytest

from ot208.machine import OT208Machine, OT208Board
from ot208.profile import load_profile
from ot208.virtual_wt_stop_service import STOP_PC, STOP_BYTE, CONTROL
from phoneemu import savestates
from tests.ot208_state_comparison import compare


@pytest.mark.parametrize('width', [1, 2, 4])
def test_third_read_routes_before_spent_second_tone_with_exact_width(width):
    """Host-only routing values, never native or external hardware evidence."""
    calls = []
    class Third:
        def read_override(self, address, size, **context):
            calls.append((address, size, context))
            return 0 if size == 2 else None
        def snapshot(self): return {'fixture': 'host-only third routing'}
    class Spent:
        def read_override(self, *args, **kwargs):
            raise ValueError('spent second tone remains diagnostic')
    host = SimpleNamespace(profile=SimpleNamespace(), virtual_third_wt_stop_service=Third(),
        virtual_second_keytone_start=Spent(), cpu=SimpleNamespace(reg=lambda n: 0x12340000+n),
        trace=lambda *args, **kwargs: None)
    board = OT208Board.__new__(OT208Board)
    board.machine = host
    if width == 2:
        assert board.read_value(CONTROL, width) == 0
    else:
        with pytest.raises(ValueError, match='spent second tone'): board.read_value(CONTROL, width)
    assert calls == [(CONTROL, width, dict(pc=0x1234000F, sp=0x1234000D))]


@pytest.mark.parametrize('width', [1, 2, 4])
def test_only_claimed_third_control3_bypasses_retired_owners_and_still_authors_exact_value(width):
    """Host-only routing doubles keep authoritative writes and retire old ACKs."""
    calls = []
    class Third:
        def preflight_native_control_output(self, address, size, value, **context):
            calls.append(('preflight', address, size, value, context))
            return size == 2
        def write_override(self, address, size, value, **context):
            calls.append(('third-output', address, size, value))
            return False
    class RetiredStop:
        def preflight_native_control_output(self, *args, **kwargs):
            raise ValueError('unclaimed retired stop output remains diagnostic')
        def write_override(self, *args, **kwargs): pytest.fail('retired stop was bypassed incorrectly')
    class RetiredTone:
        def preflight_native_request(self, *args, **kwargs): return False
        def observe_native_request(self, address, size, value, **context):
            calls.append(('old-tone-observed', address, size, value))
            return False
    class Authority:
        def write_override(self, address, size, value, **context):
            calls.append(('authority', address, size, value))
            return True
    host = SimpleNamespace(virtual_third_wt_stop_service=Third(),
        virtual_second_wt_stop_service=RetiredStop(), virtual_wt_stop_service=RetiredStop(),
        virtual_keytone_start=RetiredTone(), virtual_second_keytone_start=RetiredTone(),
        cpu=SimpleNamespace(reg=lambda n: 0x080DCCA8 if n == 15 else 0x40005C34),
        trace=lambda *args, **kwargs: None)
    board = OT208Board.__new__(OT208Board)
    board.machine, board.access, board.dsp_configuration, board.dma, board.sherif = (
        host, lambda *args: None, None, None, Authority())
    board.slow_clock = None
    if width == 2:
        board.write(CONTROL, width, 3)
        assert calls[-3:] == [('authority', CONTROL, 2, 3),
            ('old-tone-observed', CONTROL, 2, 3), ('old-tone-observed', CONTROL, 2, 3)]
    else:
        with pytest.raises(ValueError, match='unclaimed retired stop'): board.write(CONTROL, width, 3)
        assert not any(row[0] == 'authority' for row in calls)
    assert calls[:2] == [('preflight', CONTROL, width, 3, dict(pc=0x080DCCA8, sp=0x40005C34)),
                         ('third-output', CONTROL, width, 3)]


@pytest.fixture(scope='module')
def inputs():
    firmware, archive = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_THIRD_WT_STOP_STATE')
    if not firmware or not archive:
        pytest.skip('external unlocked image and genuine End pre-store complete archive are required')
    return Path(firmware), Path(archive)


def loaded(inputs):
    historical = replace(load_profile('profiles/ot208-unlocked.toml'), third_wt_stop_policy='strict',
                         keytone_cycle_policy='strict')
    return savestates.load_state(OT208Machine(inputs[0], historical), inputs[1])


def budgets(machine):
    return (machine.virtual_initial_playback_ack.snapshot()['issued_test_inputs'],
        machine.virtual_wt_stop_service.snapshot()['issued_notifications'],
        machine.virtual_keytone_start.snapshot()['issued_test_inputs'],
        machine.virtual_second_wt_stop_service.snapshot()['issued_notifications'],
        machine.virtual_second_keytone_start.snapshot()['issued_test_inputs'])


def test_regular_legacy_load_adds_only_fresh_strict_third_observer(inputs, monkeypatch):
    monkeypatch.setattr(OT208Machine, 'run', lambda *args, **kwargs: pytest.fail('load executed firmware'))
    m = loaded(inputs)
    state = m.virtual_third_wt_stop_service.snapshot()
    assert state['enabled'] is False and state['request'] is None and state['virtual_inputs'] == []
    assert state['issued_notifications'] == state['recorded_native_stop_requests'] == 0
    assert m.virtual_third_wt_stop_service._pre is None and m.virtual_third_wt_stop_service._invalid is None
    assert m.cpu.reg(15) == STOP_PC and m.diagnostic_memory_read(0x12748, 2) == b'\3\0'
    assert m.instruction_clock() == 199031752 and m.device_clock() == 365621888
    assert budgets(m) == (1, 7, 2, 7, 2)


def test_prospective_selection_roundtrip_preserves_complete_state_without_history_or_execution(inputs, tmp_path, monkeypatch):
    m = loaded(inputs)
    before_budgets = budgets(m)
    old = deepcopy((m.virtual_wt_stop_service.snapshot(), m.virtual_second_wt_stop_service.snapshot(),
        m.virtual_keytone_start.snapshot(), m.virtual_second_keytone_start.snapshot(),
        m.virtual_initial_playback_ack.snapshot()))
    before_regs = savestates.export_context(m.cpu.save(), m.cpu)
    before_low, before_sram = m.diagnostic_memory_read(0, 0x100000), m.diagnostic_memory_read(0x40000000, 0xA000)
    monkeypatch.setattr(OT208Machine, 'run', lambda *args, **kwargs: pytest.fail('selection executed firmware'))
    m.profile = replace(m.profile, third_wt_stop_policy='virtual-third-stop')
    m.virtual_third_wt_stop_service.enabled = True
    target = tmp_path/'prospective-third.ppst'
    savestates.save_state(m, target)
    restored = savestates.load_state(OT208Machine(inputs[0], m.profile), target)
    assert compare(m, restored)['equal']
    assert budgets(restored) == before_budgets == (1, 7, 2, 7, 2)
    assert (restored.virtual_wt_stop_service.snapshot(), restored.virtual_second_wt_stop_service.snapshot(),
        restored.virtual_keytone_start.snapshot(), restored.virtual_second_keytone_start.snapshot(),
        restored.virtual_initial_playback_ack.snapshot()) == old
    assert savestates.export_context(restored.cpu.save(), restored.cpu) == before_regs
    assert restored.diagnostic_memory_read(0, 0x100000) == before_low
    assert restored.diagnostic_memory_read(0x40000000, 0xA000) == before_sram
    assert restored.virtual_third_wt_stop_service._request is None
    assert restored.virtual_third_wt_stop_service._pre is None
    assert restored.virtual_third_wt_stop_service.next_deadline() is None


def passive_request(inputs):
    m = loaded(inputs)
    assert m.run(1, quantum=2) == 'budget_exhausted'
    state = m.virtual_third_wt_stop_service.snapshot()
    assert state['enabled'] is False and state['issued_notifications'] == 0
    assert state['request']['source'] == 'continuously-observed-third-native-store'
    assert state['request']['store_device_tick'] == 365621888
    assert state['request']['commit_device_tick'] == 365621889
    assert m.diagnostic_memory_read(STOP_BYTE, 1) == b'\1'
    return m


def test_actual_passive_request_roundtrip_restores_hooks_and_all_request_histories(inputs, tmp_path):
    m = passive_request(inputs)
    target = tmp_path/'passive-third.ppst'
    savestates.save_state(m, target)
    restored = savestates.load_state(OT208Machine(inputs[0], m.profile), target)
    assert compare(m, restored)['equal']
    assert m.virtual_third_wt_stop_service.snapshot() == restored.virtual_third_wt_stop_service.snapshot()
    assert budgets(m) == budgets(restored) == (1, 7, 2, 7, 2)
    for _ in range(2):
        assert m.run(1, quantum=256) == restored.run(1, quantum=256) == 'budget_exhausted'
        assert compare(m, restored)['equal']
    assert m.virtual_third_wt_stop_service.snapshot()['issued_notifications'] == 0


def rewrite(source, target, change):
    with zipfile.ZipFile(source) as archive:
        files = {name: archive.read(name) for name in archive.namelist()}
    manifest = json.loads(files['manifest.json'])
    change(manifest)
    files['manifest.json'] = json.dumps(manifest).encode()
    with zipfile.ZipFile(target, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
        for name, data in files.items(): archive.writestr(name, data)


def node(manifest, suffix):
    return next(value for value in manifest['graph']['nodes'] if value.get('cls') == 'ot208.'+suffix)


@pytest.mark.parametrize('cls,field', [
    ('machine.OT208Machine', 'virtual_third_wt_stop_service'),
    ('virtual_third_wt_stop_service.VirtualThirdWTStopService', '_pre'),
    ('virtual_third_wt_stop_service.VirtualThirdWTStopService', '_request'),
    ('virtual_third_wt_stop_service.VirtualThirdWTStopService', '_inputs'),
])
def test_current_v13_cannot_drop_third_owner_or_native_history_fields(inputs, tmp_path, cls, field):
    m = passive_request(inputs)
    good, bad = tmp_path/'good.ppst', tmp_path/'bad.ppst'
    savestates.save_state(m, good)
    rewrite(good, bad, lambda manifest: node(manifest, cls)['attrs'].pop(field))
    with pytest.raises(ValueError, match='Incomplete OT208 state fields'): savestates.load_state(m, bad)


@pytest.mark.parametrize('cls,field', [
    ('virtual_second_keytone_start.VirtualSecondKeytoneStart', '_request_commit'),
    ('virtual_second_wt_stop_service.VirtualSecondWTStopService', '_inputs'),
])
def test_adding_fresh_third_owner_cannot_replace_missing_older_histories(inputs, tmp_path, cls, field):
    m = loaded(inputs)
    bad = tmp_path/'missing-existing-history.ppst'
    rewrite(inputs[1], bad, lambda manifest: node(manifest, cls)['attrs'].pop(field))
    with pytest.raises(ValueError, match='Incomplete OT208 state fields'): savestates.load_state(m, bad)
