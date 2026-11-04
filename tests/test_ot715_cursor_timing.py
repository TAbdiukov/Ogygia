"""The external firmware's deferred display timer owns the native caret phase.

This isolated ABI fixture supplies only an uninitialized timer-start boundary
and the final compositor boundary. The producer, factory lookup, byte load,
phase toggle and caret-compositor argument construction execute original instructions.
"""
import struct
from types import SimpleNamespace

import pytest

from ot715.display_timer_resources import (
    DISPLAY_FLAG, DISPLAY_TIMER_DELAY, DISPLAY_TIMER_POLICY, DISPLAY_TIMER_UNIT, TIMER_HANDLE,
)
from ot715 import state
from ot715.machine import OT715Machine
from ot715.profile import OT715Profile
from phoneemu.savestates import load_state, save_state
from test_ot715_display_timer_resources import display_timer  # noqa: F401
from test_ot715_factory_resources import abi, firmware  # noqa: F401


@pytest.mark.parametrize('initial_phase', [0, 1])
def test_native_deferred_display_timer_alternates_caret_compositor_phase(display_timer, initial_phase):
    machine = display_timer
    descriptor, selected = 0x03093078, 0x030931DC
    rectangle = bytes((1, 18, 13, 46))  # width/height/x/y including two hidden rows.
    phase_table = bytes((0, 3, 3, 0))
    machine.write(selected, b'\0')
    machine.write(descriptor, bytes(84))
    machine.write(descriptor + 0x0A, bytes((100, 150)))
    machine.write(descriptor + 0x46, phase_table)
    # Caller-owned source rectangle consumed by original35DE0. The source
    # pixels need not exist because this fixture observes before composition.
    machine.write(0x03092B38, struct.pack('<I4B', 0x03090200, 1, 18, 13, 46))
    machine.write(0x03092B20, b'\1')  # Suppress the unrelated final display notification.
    machine.write(DISPLAY_FLAG, bytes((initial_phase,)))
    events = []

    def timer_start(uc, address, size, data):
        args = tuple(machine.cpu.reg(i) for i in range(4))
        assert args == (TIMER_HANDLE, machine.packet, DISPLAY_TIMER_DELAY, DISPLAY_TIMER_UNIT)
        assert machine.u32(machine.packet + 12) == 0x1302
        events.append(('timer', args[2:]))
        machine.cpu.return_call(0)

    def compositor(uc, address, size, data):
        options = machine.u32(machine.cpu.reg(13))
        mode = machine.read(options, 1)[0]
        table = machine.u32(options + 4)
        events.append(('caret', mode, machine.read(table, 4) if table else None))
        assert machine.read(machine.cpu.reg(0), 4) == rectangle
        assert machine.cpu.reg(2) == descriptor
        machine.cpu.return_call(0)

    hooks = [machine._code_hook(timer_start, 0x03C38DE4),
             machine._code_hook(compositor, 0x03C3550E)]
    try:
        machine.call(0x03C31E78)
        assert machine.read(DISPLAY_FLAG, 1)[0] == 1 - initial_phase
        machine.call(0x03C31E78)
    finally:
        for hook in hooks:
            machine.uc.hook_del(hook)

    visible, hidden = ('caret', 2, phase_table), ('caret', 0, None)
    assert events == [('timer', (DISPLAY_TIMER_DELAY, DISPLAY_TIMER_UNIT)),
                      visible if initial_phase == 0 else hidden,
                      ('timer', (DISPLAY_TIMER_DELAY, DISPLAY_TIMER_UNIT)),
                      hidden if initial_phase == 0 else visible]
    assert machine.read(DISPLAY_FLAG, 1)[0] == initial_phase
    guard = machine.factory_fallback.display_timer_resources
    assert guard.loads == guard.timer_requests == 2 and not guard.snapshot()['active']


@pytest.mark.parametrize('fallback', [False, True])
def test_caret_timing_archive_identity_only_changes_the_virtual_factory_profile(fallback):
    machine = SimpleNamespace(profile=OT715Profile(factory_resource_fallback=fallback),
                              elapsed_work_pacing=True, native_irq_gate=False,
                              native_poll_cache_enabled=False)
    configuration = state.configuration(machine)
    if fallback:
        assert configuration['display_cursor_timing'] == DISPLAY_TIMER_POLICY
    else:
        assert 'display_cursor_timing' not in configuration


@pytest.mark.parametrize('old_policy', [None, 'provisional-minimum-delay'])
def test_preceding_caret_cadence_archive_rejected_before_guest_restore(
        firmware, tmp_path, monkeypatch, old_policy):
    machine = OT715Machine(firmware, native_hooks='python', output_dir=tmp_path,
        profile=OT715Profile(auto_power_on=False), audio_config={'playback': False})
    try:
        configuration = state.configuration
        legacy = configuration(machine)
        if old_policy is None:
            legacy.pop('display_cursor_timing')
        else:
            legacy['display_cursor_timing'] = old_policy
        # Capture a complete archive with its preceding cadence identity. No
        # saved CPU/memory is eligible for reconstruction under the new rate.
        monkeypatch.setattr(state, 'configuration', lambda phone: legacy)
        path = tmp_path / 'old-caret-cadence.ppst'
        save_state(machine, path)
        monkeypatch.setattr(state, 'configuration', configuration)
        before = machine.cpu.snapshot(), machine.time, machine.irq.snapshot()

        def forbidden_construct(phone):
            pytest.fail('Old caret cadence must be rejected before machine construction')
        monkeypatch.setattr(state, 'construct', forbidden_construct)
        with pytest.raises(ValueError, match='configuration'):
            load_state(machine, path)
        assert (machine.cpu.snapshot(), machine.time, machine.irq.snapshot()) == before
    finally:
        state.dispose(machine)
