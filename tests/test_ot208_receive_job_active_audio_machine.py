"""Native audio-active bookkeeping keeps approved receive inputs bounded."""
import copy
import json
import os
from pathlib import Path
import struct
from types import SimpleNamespace

import pytest
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot208.virtual_receive_job_underflow import VirtualReceiveJobUnderflowInputs
from phoneemu.errors import Trap
from phoneemu.machine import CoreMachine
from tests.test_ot208_receive_policy_machine import create_machine
from tests.test_ot208_virtual_receive_job_underflow_empty_boundary import restore_captured_policy


@pytest.fixture
def active_audio_machine(create_machine):
    capture = os.environ.get('OT208_RECEIVE_JOB_AUDIO_STATE_CHECKPOINT')
    if not capture:
        pytest.skip('external complete audio-active receive checkpoint is not configured')
    def create(*, selected=True, predecessors=True, checkpoint=None):
        root = Path(checkpoint or capture)
        assert not (root / 'INVALID-CAPTURE.json').exists()
        diagnostic = json.loads((root / 'diagnostic.json').read_text())
        machine = create_machine(selected=True, deferred=True, job=selected)
        machine.memory.unmap(0)
        machine.map_region(0, 0x100000, 'captured audio-active receive native RAM')
        if not any(region.base == 0x40000000 for region in machine.memory.descriptors):
            machine.map_region(0x40000000, 0xA000, 'captured audio-active receive native SRAM')
        machine.write(0, (root / 'low-ram.bin').read_bytes())
        machine.write(0x40000000, (root / 'sram.bin').read_bytes())
        pending, state = machine.dsp_runtime_request, diagnostic['dsp_runtime_request']
        pending._requests = copy.deepcopy(state['requests'])
        pending._sp = state['frame_sp']
        pending._job_state = copy.deepcopy(state['identified_job']['last_validated_state'])
        pending.blocked_reads = state['blocked_reads']
        pending._mode_baseline = tuple(state['fresh_mode_readback']['baseline'])
        pending._mode_binding_at_request = pending._mode_callbacks
        pending.fresh_mode_reads = state['fresh_mode_readback']['reads']
        initial = copy.deepcopy(diagnostic['virtual_receive_underflow'])
        deferred = copy.deepcopy(diagnostic['virtual_deferred_receive_underflow'])
        marker = copy.deepcopy(diagnostic['virtual_frame_marker'])
        machine.virtual_receive_underflow = SimpleNamespace(
            read_override=lambda *args, **kwargs: None, snapshot=lambda: initial)
        machine.virtual_deferred_receive_underflow = SimpleNamespace(
            read_override=lambda *args, **kwargs: None, snapshot=lambda: deferred)
        afe, captured_afe = machine.afe_pending_audio_start, diagnostic['afe_pending_audio_start']
        afe._start = copy.deepcopy(captured_afe['captured_start'])
        afe._config_read = copy.deepcopy(captured_afe['captured_configuration_read'])
        afe._config_write = copy.deepcopy(captured_afe['captured_configuration_reassert'])
        machine.board.config.update({int(address, 16): value for address, value
            in diagnostic['afe_configuration']['registers'].items()})
        machine.vbi_pending_audio_notification._request = copy.deepcopy(
            diagnostic['vbi_pending_audio_notification']['captured_request'])
        assert afe.snapshot() == captured_afe
        assert machine.vbi_pending_audio_notification.snapshot() == diagnostic['vbi_pending_audio_notification']
        timing = copy.deepcopy(diagnostic['tdma_clock'])
        clock = {'now': diagnostic['device_clock_ticks'] - 1}

        def timing_snapshot():
            timing['last_instruction'] = clock['now']
            timing['counter'] = (clock['now'] // 32) % 5000
            timing['timed_events']['total_qbits'] = clock['now'] // 32
            return timing

        if selected:
            args = dict(memory_read=machine.read, registers=machine.cpu.reg,
                request_query=pending.request_snapshot_for,
                initial_policy_snapshot=machine.virtual_receive_underflow.snapshot,
                deferred_policy_snapshot=machine.virtual_deferred_receive_underflow.snapshot,
                marker_snapshot=lambda: marker, timing_snapshot=timing_snapshot,
                device_clock=lambda: clock['now'], enabled=True)
            if predecessors:
                args.update(afe_start_snapshot=afe.snapshot,
                    vbi_notification_snapshot=machine.vbi_pending_audio_notification.snapshot)
            policy = VirtualReceiveJobUnderflowInputs(machine.firmware.data, **args)
            restore_captured_policy(policy, root)
            assert policy.snapshot() == diagnostic['virtual_receive_job_underflow']
            machine.virtual_receive_job_underflow = policy
        else:
            assert machine.virtual_receive_job_underflow is None
        machine.uc.reg_write(UC_ARM_REG_CPSR, diagnostic['registers']['cpsr'])
        for register, value in enumerate(diagnostic['registers']['registers']):
            machine.cpu.set_reg(register, value)
        machine.cpu.branch(0x0818365F)
        return machine, diagnostic, clock, timing, (initial, deferred, marker)
    return create


@pytest.mark.parametrize('word_count', [3, 12])
def test_native_next_marker_epoch_uses_observed_request_without_inventing_consumption(active_audio_machine, word_count):
    capture = os.environ.get('OT208_RECEIVE_JOB_AUDIO_MARKER_CHECKPOINT')
    if not capture:
        pytest.skip('external complete next audio-marker checkpoint is not configured')
    machine, diagnostic, clock, timing, finite = active_audio_machine(checkpoint=capture)
    policy = machine.virtual_receive_job_underflow
    assert policy.snapshot()['issued_test_words'] == 6645
    assert policy.snapshot()['next_logical_serial'] == 2220
    requests = machine.dsp_runtime_request.snapshot()
    assert requests['pending_request_count'] == 2224
    before = (machine.afe_pending_audio_start.snapshot(),
        machine.vbi_pending_audio_notification.snapshot(), machine.interrupts.snapshot(),
        machine.read(0x45BAC, 24), copy.deepcopy(finite))
    assert finite[2]['issued_test_inputs'] == finite[2]['consumed_observed_requests'] == 555
    assert finite[2]['pending_request']['serial'] == 854
    filters = [machine.read(0xBAA2C + 2 * channel, 2) for channel in range(27, 31)]

    def observe(uc, pc, width, user):
        if pc == 0x400018D0 and policy.snapshot()['issued_test_words'] == 6645 + word_count:
            machine.pending = ('stop', 'native_audio_marker_epoch_callback_return')
            uc.emu_stop()
        else:
            clock['now'] += 1

    hook = machine.uc.hook_add(UC_HOOK_CODE, observe)
    try:
        assert CoreMachine.run(machine, 1, quantum=10000) == 'native_audio_marker_epoch_callback_return'
    finally:
        machine.uc.hook_del(hook)
    reads = [(row['address'], row['pc'], row['width'], row['value'])
        for row in machine.board.accesses if row['direction'] == 'read']
    expected = [(0x50000110, 0x0818365E, 2, 0),
        (0x50000116, 0x08183676, 2, 0), (0x50000118, 0x0818367A, 2, 0)]
    if word_count == 12:
        expected += [(0x500000A0 + 32 * slot + offset, pc, 2, 0)
            for slot in range(3) for offset, pc in zip((0x10, 0x16, 0x18),
                (0x081835CE, 0x081835E6, 0x081835EA))]
    assert reads == expected
    assert not [row for row in machine.board.accesses if row['direction'] == 'write']
    assert machine.read(0x458AC, 8) == struct.pack('<2I', 2219 + word_count // 3, 2219)
    for index in range(word_count // 3):
        assert machine.read(0xBAA2C + 2 * (27 + index), 2) != filters[index]
    assert (machine.afe_pending_audio_start.snapshot(),
        machine.vbi_pending_audio_notification.snapshot(), machine.interrupts.snapshot(),
        machine.read(0x45BAC, 24), finite) == before
    assert machine.dsp_runtime_request.snapshot() == requests
    assert machine.read(0xBB544, 4) == struct.pack('<2H', 0, 0x1002)
    assert machine.read(0x08000000, len(machine.firmware.data)) == machine.firmware.data


def test_native_last_approved_triplet_reaches_exact_job_limit_without_completing_dsp(active_audio_machine):
    capture = os.environ.get('OT208_RECEIVE_JOB_TERMINAL_CHECKPOINT')
    if not capture:
        pytest.skip('external complete terminal audio/receive checkpoint is not configured')
    machine, diagnostic, clock, timing, finite = active_audio_machine(checkpoint=capture)
    policy = machine.virtual_receive_job_underflow
    assert policy.snapshot()['issued_test_words'] == 8205
    assert policy.snapshot()['next_logical_serial'] == 2740
    requests, irq = machine.dsp_runtime_request.snapshot(), machine.interrupts.snapshot()
    assert requests['pending_request_count'] == requests['request_count'] == 2740
    before = (machine.afe_pending_audio_start.snapshot(),
        machine.vbi_pending_audio_notification.snapshot(), machine.read(0x45BAC, 24), copy.deepcopy(finite))
    request_pulse = copy.deepcopy(timing['timed_events']['dsp_interrupt_request'])
    # The unchanged native channel mapper sends saved channel885 to index671.
    filter_address, filter_writes = 0xBAA2C + 2 * 671, []

    def observe(uc, pc, width, user):
        if pc == 0x400018D0:
            machine.pending = ('stop', 'native_terminal_audio_receive_return')
            uc.emu_stop()
        else:
            clock['now'] += 1

    def filter_write(uc, access, address, width, value, user):
        filter_writes.append((address, width, value))

    hooks = [machine.uc.hook_add(UC_HOOK_CODE, observe),
        machine.uc.hook_add(UC_HOOK_MEM_WRITE, filter_write, begin=filter_address, end=filter_address + 1)]
    try:
        assert CoreMachine.run(machine, 1, quantum=10000) == 'native_terminal_audio_receive_return'
    finally:
        for hook in hooks:
            machine.uc.hook_del(hook)
    assert [(row['address'], row['pc'], row['width'], row['value'])
        for row in machine.board.accesses if row['direction'] == 'read'] == [
            (0x50000110, 0x0818365E, 2, 0), (0x50000116, 0x08183676, 2, 0),
            (0x50000118, 0x0818367A, 2, 0)]
    assert not [row for row in machine.board.accesses if row['direction'] == 'write']
    assert len(filter_writes) == 1 and filter_writes[0][:2] == (filter_address, 2)
    assert machine.read(0x458AC, 8) == struct.pack('<2I', 2740, 2739)
    assert machine.read(0x458C6, 6) == struct.pack('<3H', 0, 0, 2)
    assert policy.snapshot()['issued_test_words'] == 8208
    assert policy.snapshot()['next_logical_serial'] == 2741
    assert machine.read(0xBB544, 4) == struct.pack('<2H', 0, 0x1000)
    assert machine.dsp_runtime_request.snapshot() == requests and machine.interrupts.snapshot() == irq
    assert (machine.afe_pending_audio_start.snapshot(),
        machine.vbi_pending_audio_notification.snapshot(), machine.read(0x45BAC, 24), finite) == before
    assert timing['timed_events']['dsp_interrupt_request'] == request_pulse
    assert machine.read(0x08000000, len(machine.firmware.data)) == machine.firmware.data
    # Exhaustion is independent of whether native software has drained the
    # published final result. No later input or second job gets any credit.
    machine.cpu.branch(0x0818365F)  # Explicit negative replay fixture only.
    before = policy.snapshot()
    with pytest.raises(Trap, match='limit is exhausted'):
        machine.board.read(0x50000110, 2)
    assert policy.snapshot() == before and machine.dsp_runtime_request.snapshot() == requests


def test_native_deferred2216_preserves_pending_audio_and_publishes_only_approved_triplet(active_audio_machine):
    machine, diagnostic, clock, timing, finite = active_audio_machine()
    policy = machine.virtual_receive_job_underflow
    assert policy.snapshot()['issued_test_words'] == 6633
    assert policy.snapshot()['next_logical_serial'] == 2216
    requests = machine.dsp_runtime_request.snapshot()
    assert requests['pending_request_count'] == 2220
    pending_audio = (machine.afe_pending_audio_start.snapshot(),
        machine.vbi_pending_audio_notification.snapshot(), machine.read(0x45BAC, 24))
    irq, finite_before = machine.interrupts.snapshot(), copy.deepcopy(finite)
    timing_request = copy.deepcopy(timing['timed_events']['dsp_interrupt_request'])
    old_filter = machine.read(0xBAA2C + 2 * 23, 2)

    def observe(uc, pc, width, user):
        if pc == 0x400018D0:
            machine.pending = ('stop', 'native_audio_active_deferred_return')
            uc.emu_stop()
        else:
            clock['now'] += 1

    hook = machine.uc.hook_add(UC_HOOK_CODE, observe)
    try:
        assert CoreMachine.run(machine, 1, quantum=10000) == 'native_audio_active_deferred_return'
    finally:
        machine.uc.hook_del(hook)
    reads = [(row['address'], row['pc'], row['width'], row['value'])
        for row in machine.board.accesses if row['direction'] == 'read']
    assert reads == [(0x50000110, 0x0818365E, 2, 0),
        (0x50000116, 0x08183676, 2, 0), (0x50000118, 0x0818367A, 2, 0)]
    assert not [row for row in machine.board.accesses if row['direction'] == 'write']
    assert policy.snapshot()['issued_test_words'] == 6636
    assert policy.snapshot()['next_logical_serial'] == 2217
    assert machine.read(0x458AC, 8) == struct.pack('<2I', 2216, 2215)
    assert machine.read(0x458C6, 6) == struct.pack('<3H', 0, 0, 2)
    assert machine.read(0xBAA2C + 2 * 23, 2) != old_filter
    assert machine.read(0xBB544, 4) == struct.pack('<2H', 0, 0x1002)
    assert (machine.afe_pending_audio_start.snapshot(),
        machine.vbi_pending_audio_notification.snapshot(), machine.read(0x45BAC, 24)) == pending_audio
    assert machine.dsp_runtime_request.snapshot() == requests
    assert machine.interrupts.snapshot() == irq and finite == finite_before
    assert timing['timed_events']['dsp_interrupt_request'] == timing_request
    assert machine.read(0x08000000, len(machine.firmware.data)) == machine.firmware.data


@pytest.mark.parametrize('selected,predecessors,width', [(False, True, 2), (True, False, 2), (True, True, 4)])
def test_active_audio_board_requires_selection_real_predecessors_and_exact_width(
        active_audio_machine, selected, predecessors, width):
    machine, diagnostic, clock, timing, finite = active_audio_machine(
        selected=selected, predecessors=predecessors)
    policy = machine.virtual_receive_job_underflow
    before = None if policy is None else policy.snapshot()
    with pytest.raises(Trap):
        machine.board.read(0x50000110, width)
    assert machine.dsp_runtime_request.snapshot()['pending_request_count'] == 2220
    if policy is not None:
        assert policy.snapshot() == before
