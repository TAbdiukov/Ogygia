"""OT fragment transport is runtime-only and rebuilds around restored devices."""
import zipfile

import pytest

from ot715 import state
from ot715.machine import OT715Machine
from ot715.profile import OT715Profile
from phoneemu.native_hooks import NativeHooks
from phoneemu.savestates import load_state, save_state
from test_ot715_factory_resources import firmware  # noqa: F401


def write_original(instance, value):
    # Original timebase setter's STRH, with caller registers isolated. This
    # retains its normal Python device operation and timer diagnostic event.
    pc = 0x03C28194
    assert instance.read(pc, 2) == bytes.fromhex('8883')
    instance.cpu.set_reg(0, value)
    instance.cpu.set_reg(1, 0x0600D000)
    instance.cpu.branch(pc|1)
    instance._run_cpu(1)
    assert instance.pending is None and instance.device_transaction is None
    assert instance.timers.time_registers[0x1c] == value


@pytest.mark.parametrize('backend', ['native', 'python'])
def test_save_load_reconstructs_only_runtime_fragment_binding(firmware, tmp_path, backend):
    if backend == 'native' and not NativeHooks('auto').fragment_transport_available:
        pytest.skip('optional native MMIO fragment extension is unavailable')
    machine = OT715Machine(firmware, native_hooks=backend, output_dir=tmp_path,
        profile=OT715Profile(auto_power_on=False), fresh_nvram=True, read_only_nvram=True,
        audio_config={'playback': False, 'wav_dump': False})
    clone = None
    try:
        write_original(machine, 0xA814)
        saved = tmp_path/'fragments.ppst'
        save_state(machine, saved)
        with zipfile.ZipFile(saved) as archive:
            manifest = archive.read('manifest.json')
        assert b'_native_transaction_state' not in manifest
        assert b'_native_transaction_devices' not in manifest
        assert machine.__dict__['device_transaction'] is None
        clone = load_state(machine, saved)
        assert clone.cpu.snapshot() == machine.cpu.snapshot()
        assert clone.device_transaction is None
        if backend == 'native':
            assert clone._native_transaction_state is not machine._native_transaction_state
            assert clone._native_transaction_devices[id(clone.devices)] is clone.devices
            cache = clone.irq_gate_reads.cache
            before = cache._fragment_transport[0].consumed
        else:
            assert not hasattr(clone, '_native_transaction_state')
        write_original(clone, 0xA815)
        assert machine.timers.time_registers[0x1c] == 0xA814
        if backend == 'native':
            assert cache._fragment_transport[0].consumed == before+1
    finally:
        if clone is not None:
            state.dispose(clone)
        state.dispose(machine)


def test_save_rejects_live_shared_transaction(firmware, tmp_path):
    if not NativeHooks('auto').fragment_transport_available:
        pytest.skip('optional native MMIO fragment extension is unavailable')
    machine = OT715Machine(firmware, native_hooks='native', output_dir=tmp_path,
        profile=OT715Profile(auto_power_on=False), fresh_nvram=True,
        audio_config={'playback': False, 'wav_dump': False})
    try:
        machine.device_transaction = (machine.devices, 0x06000000, 0x06000004)
        with pytest.raises(ValueError, match='completed instruction/device boundary'):
            save_state(machine, tmp_path/'unfinished.ppst')
    finally:
        machine.device_transaction = None
        state.dispose(machine)
