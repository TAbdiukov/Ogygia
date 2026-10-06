"""Games evidence hooks observe original code without changing guest results.

These are diagnostic-boundary tests with an external image, not game playback
or native sound-request claims. The fresh paired Games runs prove execution
invariance separately.
"""
from copy import deepcopy
import hashlib
import importlib.util
from pathlib import Path

import pytest

from ot715.machine import OT715Machine
from ot715.state import dispose
from phoneemu.savestates import export_context
from test_ot715_factory_resources import firmware  # noqa: F401


ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope='module')
def tool():
    # The scripts share helper modules beside their entry points.
    import sys
    sys.path.insert(0, str(ROOT / 'scripts'))
    try:
        spec = importlib.util.spec_from_file_location(
            'ot715_game_audio_probe_tool', ROOT / 'scripts/trace_ot715_game_audio.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        yield module
    finally:
        sys.path.remove(str(ROOT / 'scripts'))


@pytest.fixture
def observed_machine(firmware, tmp_path, monkeypatch):
    machine = OT715Machine(firmware, output_dir=tmp_path, fresh_nvram=True,
                          audio_config={'playback': False})
    callbacks = {}
    register = machine._code_hook

    def capture(callback, pc):
        callbacks[pc] = callback
        return register(callback, pc)

    monkeypatch.setattr(machine, '_code_hook', capture)
    try:
        yield machine, callbacks
    finally:
        dispose(machine)


def fingerprint(tool, machine):
    # Read plain memory directly: the native-run helper's guest_identity first
    # restores flash-bus presentation aliases, which is unnecessary here.
    guest = dict(cpu=export_context(machine.cpu.save()),
                 low=hashlib.sha256(machine.read(0, 0x60000)).hexdigest(),
                 ram=hashlib.sha256(machine.read(0x03000000, 0x200000)).hexdigest(),
                 nor=hashlib.sha256(bytes(machine.flash.data)).hexdigest(),
                 time=machine.time, quanta=machine.quanta,
                 irq=machine.irq.snapshot(), timers=machine.timers.snapshot(),
                 frame_timer=machine.frame_timer.snapshot(), keypad=machine.keypad.snapshot())
    return (guest, deepcopy(machine.dsp_mailbox.snapshot()),
            machine.host_audio.frames_written, machine.host_audio.closed, machine.pending)


def test_disabled_game_probe_adds_no_hooks_or_observations(tool, observed_machine):
    machine, callbacks = observed_machine
    before = fingerprint(tool, machine)
    probe = tool.GameAudioProbe(machine, enabled=False)
    assert not callbacks and not probe.hooks and not probe.read_return_hooks
    assert not probe.events and not probe.counts
    probe.close()
    assert fingerprint(tool, machine) == before


def test_original_stream_probe_captures_phase_descriptor_and_independent_dsp_state(
        tool, observed_machine):
    machine, callbacks = observed_machine
    probe = tool.GameAudioProbe(machine)
    try:
        pc = 0x03C0592E
        descriptor = 0x03010000
        data = bytes.fromhex('07a3a3900100000007000000')
        machine.write(descriptor, data)
        machine.cpu.branch(pc | 1)
        machine.cpu.set_reg(0, descriptor)
        machine.cpu.set_reg(13, 0x03010100)
        probe.phase = 'candidate-fire'
        before = fingerprint(tool, machine)
        callbacks[pc](machine.uc, pc, 2, None)
        assert fingerprint(tool, machine) == before
        event, = probe.events
        assert event['name'] == 'stream_api' and event['phase'] == 'candidate-fire'
        assert event['observer_address'] == pc and event['pc'] == pc
        assert event['descriptor_hex'] == data.hex()
        assert event['registers'][0] == descriptor and len(event['registers']) == 16
        assert event['game']['slots'] == [machine.u32(0x030DA2A0 + 4*i) for i in range(18)]
        assert event['host_audio']['frames_written'] == 0
        # Editing a report must not mutate retained native transport state.
        event['dsp']['staged'][0] = 0x0437
        assert not machine.dsp_mailbox.staged
    finally:
        probe.close()


@pytest.mark.parametrize('damage', ['instruction', 'arm-state'])
def test_changed_native_code_or_state_cannot_be_reported_as_a_game_observation(
        tool, observed_machine, damage):
    machine, callbacks = observed_machine
    pc = 0x03EE875C
    probe = tool.GameAudioProbe(machine)
    original = machine.read(pc, 8)
    try:
        machine.cpu.branch(pc | (0 if damage == 'arm-state' else 1))
        if damage == 'instruction':
            machine.write(pc, bytes((original[0] ^ 1,)) + original[1:])
        before = fingerprint(tool, machine)
        with pytest.raises(RuntimeError, match='original Thumb instructions'):
            callbacks[pc](machine.uc, pc, 2, None)
        assert fingerprint(tool, machine) == before
        assert not probe.events and not probe.counts
    finally:
        machine.write(pc, original)
        probe.close()


@pytest.mark.parametrize('destination', [0x03011000, 0x06004000], ids=['ram', 'mmio'])
def test_file_return_captures_only_bounded_ram_and_does_not_consume_device_state(
        tool, observed_machine, destination):
    machine, callbacks = observed_machine
    probe = tool.GameAudioProbe(machine)
    try:
        entry, caller, stack, count = 0x03C1510A, 0x03C03FA9, 0x03010100, 0x03011100
        machine.cpu.branch(entry | 1)
        for register, value in enumerate((7, destination, 4, count)):
            machine.cpu.set_reg(register, value)
        machine.cpu.set_reg(13, stack)
        machine.cpu.set_reg(14, caller)
        machine.w32(count, 4)
        if destination == 0x03011000:
            machine.write(destination, b'VOX!')
        before = fingerprint(tool, machine)
        probe.file_read(machine.uc, entry, 2, None)
        assert fingerprint(tool, machine) == before
        machine.cpu.branch(caller)
        machine.cpu.set_reg(0, 0)
        before = fingerprint(tool, machine)
        probe.file_return(machine.uc, caller & ~1, 2, None)
        assert fingerprint(tool, machine) == before
        request, result = probe.events
        assert request['requested_bytes'] == result['actual_bytes'] == 4
        assert result['request'] is request and not probe.pending_reads
        assert result['bytes_hex'] == ('564f5821' if destination == 0x03011000 else None)
        assert result['status'] == 0
    finally:
        probe.close()
