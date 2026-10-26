"""Measurement stays observational; archived device work is unchanged."""
import importlib.util
from dataclasses import replace
import json
from pathlib import Path
import struct
import zipfile

import pytest
from unicorn import UC_HOOK_CODE

from ot756.machine import OT756Machine
from ot756.profile import load_runtime_profile
from ot756.state import dispose
from phoneemu.savestates import load_state, save_state
from phoneemu.work_meter import WorkMeter
from test_ot756_machine import firmware  # noqa: F401
from test_ot756_rom_library import controlled_library, architectural_state  # noqa: F401
from test_ot756_run_clock import clocks


@pytest.fixture
def tool():
    path = Path(__file__).resolve().parents[1]/'scripts/measure_ot756_menu.py'
    spec = importlib.util.spec_from_file_location('ot756_menu_measurement_test', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_counter_time_is_exact_and_separate_from_host_time(tool):
    assert tool.guest_time(49152) == dict(numerator=3, denominator=2, seconds=1.5,
        domain='virtual counter seconds; physical rate unknown')
    large = tool.guest_time((1 << 48)+1)
    assert (large['numerator'], large['denominator']) == ((1 << 48)+1, 32768)
    assert tool.completed_work(None) is None


@pytest.mark.parametrize('legacy', (False, True))
def test_explicit_captured_profile_survives_new_launch_defaults(tool, tmp_path, legacy):
    profile=load_runtime_profile()
    if legacy:
        profile=replace(profile,quantum=1000,virtual_frame_timebase='legacy1024',
                        virtual_epoch_policy='legacy-yields')
    path=tmp_path/'captured-profile.json'
    path.write_text(json.dumps(profile.snapshot()))
    assert tool.archive_profile(path)==profile
    assert tool.archive_profile(None)==load_runtime_profile()


@pytest.mark.parametrize('press_seen', (False, True))
def test_fixed_contact_schedule_never_releases_early_for_native_or_work_progress(tool, press_seen):
    for elapsed in (0, 128, 160, 352, 416, 2016, 2047):
        assert tool.release_due(True, press_seen, elapsed, 2048) is False
    assert tool.release_due(True, press_seen, 2048, 2048) is True
    assert tool.release_due(True, press_seen, 2080, 2048) is True
    assert tool.release_due(False, press_seen, 2080, 2048) is False


def test_historical_contact_release_still_uses_native_press_receipt(tool):
    assert tool.release_due(True, False, 2048, None) is False
    assert tool.release_due(True, True, 0, None) is True
    assert tool.release_due(False, True, 2048, None) is False


@pytest.mark.parametrize('grid', ('legacy1024', 'counter32768'))
def test_explicit_future_epoch_override_preserves_cpu_clocks_grid_and_live_devices(tool, controlled_library, grid):
    m = controlled_library
    m.profile = replace(m.profile, virtual_frame_timebase=grid)
    before = (architectural_state(m), clocks(m), m.summary(), m.read(0x1000, 0x100))
    receipt = tool.select_epoch_policy(m, 'instruction-budget')
    assert receipt['before'] == before[2]['profile']
    assert m.profile.virtual_frame_timebase == grid
    after = m.summary()
    after['profile'] = before[2]['profile']
    assert (architectural_state(m), clocks(m), after, m.read(0x1000, 0x100)) == before
    assert receipt['after'] == dict(receipt['before'], virtual_epoch_policy='instruction-budget')


def test_epoch_override_is_explicit_and_requires_complete_boundary(tool, controlled_library):
    m = controlled_library
    original = m.profile
    assert tool.select_epoch_policy(m, None) is None and m.profile is original
    m._frame_poll_run = (17, 0)
    try:
        with pytest.raises(ValueError, match='complete safe boundary'):
            tool.select_epoch_policy(m, 'instruction-budget')
        assert m.profile is original
    finally:
        m._frame_poll_run = None


@pytest.mark.parametrize('quantum',(4000,8000))
def test_future_quantum_override_preserves_existing_cpu_clocks_grid_and_devices(tool, controlled_library,quantum):
    m=controlled_library
    m.profile=replace(m.profile,virtual_frame_timebase='counter32768',virtual_epoch_policy='instruction-budget')
    before=(architectural_state(m),clocks(m),m.summary(),m.read(0x5020,2))
    receipt=tool.select_quantum(m,quantum)
    after=m.summary();after['profile']=before[2]['profile']
    assert (architectural_state(m),clocks(m),after,m.read(0x5020,2))==before
    assert receipt['before']==before[2]['profile']
    assert receipt['after']==dict(receipt['before'],quantum=quantum)
    assert m.profile.virtual_frame_timebase=='counter32768'


def test_future_quantum_override_is_explicit_and_rejects_partial_epoch(tool,controlled_library):
    m=controlled_library;original=m.profile
    assert tool.select_quantum(m,None) is None and m.profile is original
    m._frame_poll_run=(17,0)
    try:
        with pytest.raises(ValueError,match='complete safe boundary'):
            tool.select_quantum(m,8000)
        assert m.profile is original
    finally:m._frame_poll_run=None


def archived(path):
    with zipfile.ZipFile(path) as archive:
        manifest = json.loads(archive.read('manifest.json'))
        manifest.pop('created_utc')
        return manifest, {name: archive.read(name) for name in manifest['blobs']}


def test_native_reset_meter_and_replacement_save_preserve_complete_device_state(firmware, tmp_path):
    profile = load_runtime_profile()
    plain = OT756Machine(firmware, profile, output=tmp_path/'plain', fresh=True, read_only=True)
    measured = OT756Machine(firmware, profile, output=tmp_path/'measured', fresh=True,
                           read_only=True, sparse_code_hooks=True)
    meter = restored = None
    try:
        if measured.cpu.native_hooks.sparse_code is None:
            pytest.skip('Current optional native sparse dispatcher is unavailable')
        meter = WorkMeter(measured.cpu)
        measured.cpu.work_meter = meter
        assert plain.run(20) == measured.run(20) == 'budget_exhausted'
        assert meter.committed > 0
        assert measured.cpu.snapshot() == plain.cpu.snapshot()
        plain_path, measured_path = tmp_path/'plain.ppst', tmp_path/'measured.ppst'
        save_state(plain, plain_path)
        save_state(measured, measured_path)
        assert archived(plain_path) == archived(measured_path)
        restored = load_state(measured, measured_path)
        assert restored.cpu.native_hooks.sparse_code is not None
        assert getattr(restored.cpu, 'work_meter', None) is None
        assert restored.run(1) == plain.run(1) == 'budget_exhausted'
        assert restored.cpu.snapshot() == plain.cpu.snapshot()
    finally:
        if meter is not None:
            meter.close()
        for machine in (restored, measured, plain):
            if machine is not None:
                dispose(machine)


def test_later_general_observer_stop_reconciles_original_self_branch(firmware, tmp_path):
    machine = OT756Machine(firmware, output=tmp_path, fresh=True, read_only=True,
                           sparse_code_hooks=True)
    meter = None
    try:
        if machine.cpu.native_hooks.sparse_code is None:
            pytest.skip('Current optional native sparse dispatcher is unavailable')
        meter = WorkMeter(machine.cpu)
        machine.cpu.work_meter = meter
        machine.write(0x50000, struct.pack('<I', 0xEAFFFFFE))
        machine.cpu.branch(0x50000)
        calls = []

        def stop(uc, address, size, data):
            calls.append(address)
            if len(calls) == 5:
                uc.emu_stop()

        # A general callback retains its registration order after the model,
        # as do the benchmark's ordinary exact-PC observations.
        hook = machine.uc.hook_add(UC_HOOK_CODE, stop)
        assert machine.run(1, quantum=100) == 'budget_exhausted'
        machine.uc.hook_del(hook)
        assert meter.committed == 4 and meter.admitted == 5 and meter.aborted == 1
        assert machine.cpu.reg(15) == 0x50000
        assert machine.run(1, quantum=3) == 'budget_exhausted'
        assert meter.committed == 7
    finally:
        if meter is not None:
            meter.close()
        dispose(machine)
