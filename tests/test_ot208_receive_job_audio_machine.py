"""The actual pending-audio overlap keeps Board result retirement strict."""
import copy
import json
import os
from pathlib import Path
import struct
from types import SimpleNamespace

import pytest
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot208.virtual_receive_job_underflow import VirtualReceiveJobUnderflowInputs
from phoneemu.errors import Trap
from phoneemu.machine import CoreMachine
from tests.test_ot208_receive_policy_machine import create_machine
from tests.test_ot208_virtual_receive_job_underflow_empty_boundary import restore_captured_policy


@pytest.fixture
def audio_machine(create_machine):
    capture = os.environ.get('OT208_RECEIVE_JOB_AUDIO_FLAG_CHECKPOINT')
    if not capture:
        pytest.skip('external complete pending-audio receive checkpoint is not configured')
    root = Path(capture)
    assert not (root / 'INVALID-CAPTURE.json').exists()
    diagnostic = json.loads((root / 'diagnostic.json').read_text())

    def create(*, selected=True):
        machine = create_machine(selected=True, deferred=True, job=selected)
        machine.memory.unmap(0)
        machine.map_region(0, 0x100000, 'captured pending-audio receive native RAM')
        if not any(region.base == 0x40000000 for region in machine.memory.descriptors):
            machine.map_region(0x40000000, 0xA000, 'captured pending-audio receive native SRAM')
        machine.write(0, (root / 'low-ram.bin').read_bytes())
        machine.write(0x40000000, (root / 'sram.bin').read_bytes())
        # Restore actual pending MCU history, never reconstruct it from the
        # overwritten native ring. The real request owner retains strict reads.
        request_state = diagnostic['dsp_runtime_request']
        pending = machine.dsp_runtime_request
        pending._requests = copy.deepcopy(request_state['requests'])
        pending._sp = request_state['frame_sp']
        pending._job_state = copy.deepcopy(request_state['identified_job']['last_validated_state'])
        pending.blocked_reads = request_state['blocked_reads']
        pending._mode_baseline = tuple(request_state['fresh_mode_readback']['baseline'])
        pending._mode_binding_at_request = pending._mode_callbacks
        pending.fresh_mode_reads = request_state['fresh_mode_readback']['reads']
        # These are explicit captured predecessor fixtures. The exhausted
        # finite-provider test doubles only delegate; they publish no data.
        initial = copy.deepcopy(diagnostic['virtual_receive_underflow'])
        deferred = copy.deepcopy(diagnostic['virtual_deferred_receive_underflow'])
        marker = copy.deepcopy(diagnostic['virtual_frame_marker'])
        machine.virtual_receive_underflow = SimpleNamespace(
            read_override=lambda *args, **kwargs: None, snapshot=lambda: initial)
        machine.virtual_deferred_receive_underflow = SimpleNamespace(
            read_override=lambda *args, **kwargs: None, snapshot=lambda: deferred)
        timing = copy.deepcopy(diagnostic['tdma_clock'])
        clock = {'now': diagnostic['device_clock_ticks'] - 1}

        def timing_snapshot():
            timing['last_instruction'] = clock['now']
            timing['counter'] = (clock['now'] // 32) % 5000
            timing['timed_events']['total_qbits'] = clock['now'] // 32
            return timing

        if selected:
            policy = VirtualReceiveJobUnderflowInputs(machine.firmware.data,
                memory_read=machine.read, registers=machine.cpu.reg,
                request_query=pending.request_snapshot_for,
                initial_policy_snapshot=machine.virtual_receive_underflow.snapshot,
                deferred_policy_snapshot=machine.virtual_deferred_receive_underflow.snapshot,
                marker_snapshot=lambda: marker, timing_snapshot=timing_snapshot,
                device_clock=lambda: clock['now'], enabled=True)
            restore_captured_policy(policy, root)
            assert policy.snapshot() == diagnostic['virtual_receive_job_underflow']
            machine.virtual_receive_job_underflow = policy
        else:
            assert machine.virtual_receive_job_underflow is None
        # Exact earlier FIR/AFE metadata is restored only for invariance checks.
        machine.dsp_upsample_fir_copy._writes = copy.deepcopy(
            diagnostic['dsp_upsample_fir_copy']['captured_writes'])
        afe, state = machine.board.afe, diagnostic['afe_configuration']
        for address, value in state['registers'].items():
            afe.backing[int(address, 16)] = value
        iir = state['iir_request']
        afe.iir_request_count, afe.iir_request_clears = iir['requests'], iir['native_zero_overwrites']
        afe.vlb_masked_clears, afe.vlb_masked_sets = iir['opaque_masked_clears'], iir['opaque_masked_sets']
        afe._vlb_unknown_mask, afe._vlb_partial_recorded = iir['unknown_mask'], False
        assert afe.snapshot() == state
        assert machine.dsp_upsample_fir_copy.snapshot() == diagnostic['dsp_upsample_fir_copy']
        machine.uc.reg_write(UC_ARM_REG_CPSR, diagnostic['registers']['cpsr'])
        for register, value in enumerate(diagnostic['registers']['registers']):
            machine.cpu.set_reg(register, value)
        machine.cpu.branch(0x0818365F)
        return machine, diagnostic, clock, timing, (initial, deferred, marker)
    return create


def test_actual_deferred2212_runs_three_board_reads_and_keeps_pending_audio_uncompleted(audio_machine):
    machine, diagnostic, clock, timing, predecessors = audio_machine()
    policy = machine.virtual_receive_job_underflow
    assert policy.snapshot()['issued_test_words'] == 6621
    assert policy.snapshot()['next_logical_serial'] == 2212
    before_requests = machine.dsp_runtime_request.snapshot()
    assert before_requests['pending_request_count'] == 2216
    before_audio = (machine.dsp_upsample_fir_copy.snapshot(), machine.board.afe.snapshot(),
                    machine.read(0x45BAC, 24), machine.interrupts.snapshot())
    before_predecessors = copy.deepcopy(predecessors)
    request_events = copy.deepcopy(timing['timed_events']['dsp_interrupt_request'])
    old_filter = machine.read(0xBAA2C + 2 * 19, 2)

    def observe(uc, pc, width, user):
        if pc == 0x400018D0:
            machine.pending = ('stop', 'native_pending_audio_deferred_return')
            uc.emu_stop()
        else:
            clock['now'] += 1

    hook = machine.uc.hook_add(UC_HOOK_CODE, observe)
    try:
        assert CoreMachine.run(machine, 1, quantum=10000) == 'native_pending_audio_deferred_return'
    finally:
        machine.uc.hook_del(hook)
    assert machine.cpu.reg(15) == 0x400018D0
    reads = [(row['address'], row['pc'], row['width'], row['value'])
             for row in machine.board.accesses if row['direction'] == 'read']
    assert reads == [(0x50000110, 0x0818365E, 2, 0),
                     (0x50000116, 0x08183676, 2, 0),
                     (0x50000118, 0x0818367A, 2, 0)]
    assert not [row for row in machine.board.accesses if row['direction'] == 'write']
    state = policy.snapshot()
    assert state['issued_test_words'] == 6624 and state['next_logical_serial'] == 2213
    assert state['latest_input']['coexisting_pending_mcu_audio_request'] is True
    assert machine.read(0x458AC, 8) == struct.pack('<2I', 2212, 2211)
    assert machine.read(0x458C6, 6) == struct.pack('<3H', 0, 0, 2)
    assert machine.read(0xBAA2C + 2 * 19, 2) != old_filter
    assert machine.read(0xBB544, 4) == struct.pack('<2H', 2, 2)
    assert machine.dsp_runtime_request.snapshot() == before_requests
    assert (machine.dsp_upsample_fir_copy.snapshot(), machine.board.afe.snapshot(),
            machine.read(0x45BAC, 24), machine.interrupts.snapshot()) == before_audio
    assert predecessors == before_predecessors
    assert timing['timed_events']['dsp_interrupt_request'] == request_events
    assert machine.read(0x08000000, len(machine.firmware.data)) == machine.firmware.data


@pytest.mark.parametrize('selected,width', [(False, 2), (True, 4)])
def test_board_keeps_strict_selection_and_non_halfword_reads_diagnostic(audio_machine, selected, width):
    machine, diagnostic, clock, timing, predecessors = audio_machine(selected=selected)
    policy = machine.virtual_receive_job_underflow
    before = None if policy is None else policy.snapshot()
    with pytest.raises(Trap):
        machine.board.read(0x50000110, width)
    assert machine.dsp_runtime_request.snapshot()['pending_request_count'] == 2216
    if policy is not None:
        assert policy.snapshot() == before
