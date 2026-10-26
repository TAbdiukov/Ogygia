"""Measurement stays observational; archived device work is unchanged."""
import importlib.util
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
