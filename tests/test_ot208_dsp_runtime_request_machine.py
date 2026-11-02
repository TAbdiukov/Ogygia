"""Machine routing retires old responses before capturing native command3.

Earlier boot and parameter completion are explicit independent fixtures; the
new command store executes unchanged external ARM/Thumb firmware through MMIO.
"""
from dataclasses import replace
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from unicorn import UC_HOOK_CODE

from ot208.dsp_runtime_request import DSPRuntimeRequestCapture, REQUEST_PC, MODE_READ_PC
from ot208.machine import OT208Machine
from ot208.profile import OT208Profile, load_profile
from phoneemu.errors import Trap
from test_ot208_dsp_runtime_request import build_context, configure_fresh_mode


@pytest.fixture
def machines():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE') or os.environ.get('OT208_UNLOCKED_DIR')
    if not path:
        pytest.skip('external unlocked firmware input is not configured')
    def create(*, prepared=True, strict=False):
        if strict:
            profile = OT208Profile(variant='alnl1-unlocked', ram_size=0xA000, entry=0x08000000,
                reset_cpsr=0x13, remap=False, boot_power=False, boot_inputs=False,
                assert_bootstrap=False, capture_frames=False)
        else:
            profile = load_profile(Path(__file__).resolve().parents[1] / 'profiles' / 'ot208-unlocked.toml')
            profile = replace(profile, entry=0x08000000, reset_cpsr=0x13, remap=False,
                boot_power=False, boot_inputs=False, assert_bootstrap=False, capture_frames=False)
        machine = OT208Machine(path, profile)
        context = build_context(machine.firmware.data)
        machine.memory.unmap(0)
        machine.map_region(0, 0x100000, 'independent runtime request low RAM context')
        if not any(region.base == 0x40000000 for region in machine.memory.descriptors):
            machine.map_region(0x40000000, 0xA000, 'independent runtime request SRAM context')
        machine.write(0, bytes(context['low']))
        machine.write(0x40000000, bytes(context['sram']))
        if prepared and not strict:
            # The new store's owner reads actual Machine memory/registers. Its
            # separately tested predecessor metadata is an independent fixture.
            args = dict(context['args'], memory_read=machine.read, registers=machine.cpu.reg)
            machine.dsp_runtime_request = DSPRuntimeRequestCapture(machine.firmware.data, enabled=True, **args)
        for register, value in context['regs'].items():
            machine.cpu.set_reg(register, value)
        machine.cpu.branch(0x080EE047)
        return machine, context
    return create


def native_request(machine):
    def stop(uc, pc, width, user):
        machine.pending = ('stop', 'native_runtime_request_stored')
        uc.emu_stop()
    hook = machine.uc.hook_add(UC_HOOK_CODE, stop, begin=0x080EE050, end=0x080EE050)
    try:
        assert machine.run(1, quantum=20) == 'native_runtime_request_stored'
    finally:
        machine.uc.hook_del(hook)


def test_native_command_store_is_captured_before_boot_peer_and_stays_pending(machines):
    machine, context = machines()
    calls = []
    def boot_write(*args, **kwargs):
        calls.append((args, kwargs))
        raise AssertionError('runtime request reached boot patch owner')
    machine.board.dsp_peer = SimpleNamespace(write_override=boot_write)
    original_ram = machine.read(0, 0x100000), machine.read(0x40000000, 0xA000)
    native_request(machine)
    state = machine.dsp_runtime_request.snapshot()
    assert state['request_count'] == state['pending_request_count'] == 1 and state['pending']
    assert state['requests'][0]['address'] == 0x5000008A
    assert state['requests'][0]['pc'] == REQUEST_PC and state['requests'][0]['command'] == 3
    assert not calls and not state['sequence_pending'] and machine._active_opaque_control is None
    assert machine.device_transaction is None
    assert (machine.read(0, 0x100000), machine.read(0x40000000, 0xA000)) == original_ram
    assert machine.read(0x08000000, len(machine.firmware.data)) == machine.firmware.data


@pytest.mark.parametrize('address,width', [
    (0x500000B0, 2), (0x500000B6, 2), (0x500000B8, 2),
    (0x500000A2, 2), (0x5000008A, 2), (0x5000008C, 2), (0x500000FC, 2),
    (0x50000000, 2), (0x50000002, 2), (0x58000002, 2), (0x58000000, 4),
    (0x50000110, 2), (0x50000116, 2), (0x50000118, 2), (0x5000010E, 4)])
def test_pending_invalidator_precedes_virtual_failure_fresh_mode_and_boot_aliases(machines, address, width):
    machine, context = machines()
    native_request(machine)
    calls = []
    def obsolete(owner, value):
        def read(*args, **kwargs):
            calls.append(owner)
            return value
        return SimpleNamespace(read_override=read, sequence_pending=False)
    machine.virtual_calibration_failure = obsolete('old calibration test input', 0x7FFF)
    machine.dsp_calibration = obsolete('old fresh A2 mode exception', 0)
    machine.board.dsp_peer = obsolete('old virtual boot acknowledgement', 0x5555)
    machine.board.sherif = obsolete('historical MCU alias', 0xBEEF)
    with pytest.raises(Trap, match='prior boot/calibration words are not fresh'):
        machine.board.read(address, width)
    assert calls == []
    assert machine.dsp_runtime_request.snapshot()['blocked_reads'] == 1


def test_disabling_optional_capture_cannot_restore_old_boot_or_calibration_replies(machines):
    machine, context = machines()
    native_request(machine)
    machine.dsp_runtime_request.enabled = False
    for address in (0x50000000, 0x500000A2, 0x500000B0):
        with pytest.raises(Trap, match='runtime request is pending'):
            machine.board.read(address, 2)
    assert machine.dsp_runtime_request.snapshot()['request_count'] == 1


def test_nonowned_tdma_port_still_delegates_to_existing_width_checked_owner(machines):
    machine, context = machines()
    native_request(machine)
    before = machine.dsp_runtime_request.snapshot()
    machine.cpu.branch(0x08000001)
    machine.board.write(0x80200154, 2, 0)
    assert machine.board.read(0x80200154, 2) == 0
    with pytest.raises(Trap, match='access width'):
        machine.board.read(0x80200154, 4)
    assert machine.dsp_runtime_request.snapshot() == before


def test_selected_constructor_installs_runtime_owner_but_unfinished_boot_cannot_issue(machines):
    machine, context = machines(prepared=False)
    assert isinstance(machine.dsp_runtime_request, DSPRuntimeRequestCapture)
    assert machine.dsp_runtime_request.snapshot()['enabled']
    assert machine.dsp_runtime_request.snapshot()['second_batch_enabled']
    assert machine.dsp_runtime_request.snapshot()['job_batches_enabled']
    assert machine.dsp_runtime_request.snapshot()['native_request_limit'] == 2740
    callbacks = machine.dsp_runtime_request._mode_callbacks
    assert callbacks[0] == machine.board.dsp_configuration.snapshot
    assert callbacks[1] == machine.dsp_calibration.read_override
    machine.cpu.branch(REQUEST_PC | 1)
    with pytest.raises(Trap, match='DSP runtime request'):
        machine.board.write(0x5000008A, 2, 3)
    assert machine.dsp_runtime_request.snapshot()['request_count'] == 0


def test_intrinsic_strict_profile_has_no_runtime_capture_or_success_fallback(machines):
    machine, context = machines(strict=True)
    assert machine.profile.frame_control_policy == 'strict' and machine.dsp_runtime_request is None
    machine.cpu.branch(REQUEST_PC | 1)
    with pytest.raises(Trap):
        machine.board.write(0x5000008A, 2, 3)


def test_wrong_width_runtime_command_is_rejected_before_boot_owner(machines):
    machine, context = machines()
    machine.cpu.branch(REQUEST_PC | 1)
    calls = []
    machine.board.dsp_peer = SimpleNamespace(write_override=lambda *args, **kwargs: calls.append(1) or True)
    with pytest.raises(Trap, match='exact native halfword'):
        machine.board.write(0x5000008A, 4, 3)
    assert calls == [] and machine.dsp_runtime_request.snapshot()['request_count'] == 0


def test_board_requires_new_runtime_baseline_before_direct_fresh_mcu_getter(machines):
    machine, context = machines()
    configure_fresh_mode(context)
    args = dict(context['args'], memory_read=machine.read, registers=machine.cpu.reg)
    machine.dsp_runtime_request = DSPRuntimeRequestCapture(machine.firmware.data,
        enabled=True, **args, **context['mode_callbacks'])
    native_request(machine)
    machine.cpu.branch(MODE_READ_PC | 1)
    with pytest.raises(Trap, match='post-first-request'):
        machine.board.read(0x500000A2, 2)
    assert context['delegated'] == []
    context['config'].update(runtime_zero_mode_calls=2, runtime_zero_mode_validated_requests=8)
    assert machine.board.read(0x500000A2, 2) == 0
    assert len(context['delegated']) == 1
    state = machine.dsp_runtime_request.snapshot()
    assert state['fresh_mode_readback']['baseline'] == [1, 4]
    assert state['fresh_mode_readback']['reads'] == 1 and state['pending_request_count'] == 1
    assert machine._active_opaque_control is None
    for address in (0x500000B0, 0x5000008C, 0x50000000):
        with pytest.raises(Trap, match='runtime request is pending'):
            machine.board.read(address, 2)
