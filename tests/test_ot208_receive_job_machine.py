"""The prepared job policy routes real reads without weakening strict owners."""
import copy
import hashlib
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
from tests.test_ot208_receive_policy_machine import create_machine


def test_strict_job_policy_constructs_no_continuation(create_machine):
    machine = create_machine(selected=True, deferred=True)
    assert machine.profile.receive_job_policy == 'strict'
    assert machine.virtual_receive_job_underflow is None


def test_selected_job_policy_binds_actual_owners_and_delegates_before_prefix(create_machine):
    machine = create_machine(selected=True, deferred=True, job=True)
    policy = machine.virtual_receive_job_underflow
    assert isinstance(policy, VirtualReceiveJobUnderflowInputs)
    assert policy._query == machine.dsp_runtime_request.request_snapshot_for
    assert policy._initial == machine.virtual_receive_underflow.snapshot
    assert policy._deferred == machine.virtual_deferred_receive_underflow.snapshot
    assert policy._marker == machine.virtual_frame_marker.snapshot
    assert policy._timing == machine.tdma_clock.snapshot
    assert policy._clock == machine.device_clock
    assert policy.read_override(0x500000B0, 2, pc=0x081835CE, sp=0x40005C1C) is None
    machine.cpu.branch(0x081835CF)
    with pytest.raises(Trap):
        machine.board.read(0x500000B0, 2)
    assert policy.snapshot()['issued_test_words'] == 0


@pytest.mark.parametrize('capture_variable,result_count,result_consumer,word_delta,request_count', [
    ('OT208_RECEIVE_JOB_CHECKPOINT', 7, 3, 9, 8),
    ('OT208_RECEIVE_JOB_CREDIT_CHECKPOINT', 548, 547, 3, 548)])
def test_real_native_consumer_uses_board_job_route_before_exhausted_finite_owners(
        create_machine, capture_variable, result_count, result_consumer, word_delta, request_count):
    capture = os.environ.get(capture_variable)
    if not capture:
        pytest.skip('external receive-job checkpoint is not configured')
    root = Path(capture)
    diagnostic = json.loads((root / 'diagnostic.json').read_text())
    machine = create_machine(selected=True, deferred=True, job=True)
    machine.memory.unmap(0)
    machine.map_region(0, 0x100000, 'independent receive-job checkpoint RAM')
    if not any(region.base == 0x40000000 for region in machine.memory.descriptors):
        machine.map_region(0x40000000, 0xA000, 'independent receive-job checkpoint SRAM')
    machine.write(0, (root / 'low-ram.bin').read_bytes())
    machine.write(0x40000000, (root / 'sram.bin').read_bytes())
    # These are explicit captured predecessor epochs. All subsequent conversion,
    # filter and queue instructions execute unchanged through the real Board.
    requests = copy.deepcopy(diagnostic['dsp_runtime_request'])
    initial = copy.deepcopy(diagnostic['virtual_receive_underflow'])
    deferred = copy.deepcopy(diagnostic['virtual_deferred_receive_underflow'])
    marker = copy.deepcopy(diagnostic['virtual_frame_marker'])
    timing = copy.deepcopy(diagnostic['tdma_clock'])
    clock = {'now': diagnostic['device_clock_ticks'] - 1}
    first_digest = hashlib.sha256(json.dumps(requests['requests'][:4],
        sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    def query(serial):
        state = {key: copy.deepcopy(value) for key, value in requests.items() if key != 'requests'}
        state.update(record_count=len(requests['requests']), requested_logical_serial=serial,
            first_four_request_digest=first_digest, request=copy.deepcopy(requests['requests'][serial - 1]))
        return state
    def timing_snapshot():
        timing['last_instruction'] = clock['now']
        timing['counter'] = (clock['now'] // 32) % 5000
        timing['timed_events']['total_qbits'] = clock['now'] // 32
        return timing
    policy = VirtualReceiveJobUnderflowInputs(machine.firmware.data,
        memory_read=machine.read, registers=machine.cpu.reg, request_query=query,
        initial_policy_snapshot=lambda: initial, deferred_policy_snapshot=lambda: deferred,
        marker_snapshot=lambda: marker, timing_snapshot=timing_snapshot,
        device_clock=lambda: clock['now'], enabled=True)
    if result_count == 548:
        # The live provider's bounded provenance is captured beside its actual
        # guest state. Restore it exactly; no earlier samples or native work
        # are synthesized to manufacture permission for this deferred input.
        history = json.loads((root / 'receive-job-host-state.json').read_text())
        fields = ('enabled', '_serial', '_stage', '_words', '_prefix_digest',
            '_triplet_request_digest', '_prefix_history_digest', '_early_request_digests',
            '_batch', '_triplet', '_last_job', '_latest', '_last_tick', '_first_tick')
        assert set(history) == set(fields)
        history['_early_request_digests'] = {int(key): value
            for key, value in history['_early_request_digests'].items()}
        for field in ('_batch', '_triplet'):
            for key in ('channels', 'gains', 'epoch'):
                if key in history[field]:
                    history[field][key] = tuple(history[field][key])
        for field in fields:
            setattr(policy, field, history[field])
        assert policy.snapshot() == diagnostic['virtual_receive_job_underflow']
    previous_words = policy.snapshot()['issued_test_words']
    previous_filters = machine.read(0xBAA2C, 0x800)
    machine.virtual_receive_job_underflow = policy
    strict_calls = []
    def strict_read(address, width, **kwargs):
        strict_calls.append((address, width))
        raise Trap('strict finite or pending-result owner')
    machine.virtual_receive_underflow = SimpleNamespace(read_override=strict_read, snapshot=lambda: initial)
    machine.virtual_deferred_receive_underflow = SimpleNamespace(read_override=strict_read, snapshot=lambda: deferred)
    machine.dsp_runtime_request = SimpleNamespace(read_override=strict_read, snapshot=lambda: requests)
    machine.uc.reg_write(UC_ARM_REG_CPSR, diagnostic['registers']['cpsr'])
    for register, value in enumerate(diagnostic['registers']['registers']):
        machine.cpu.set_reg(register, value)
    machine.cpu.branch(diagnostic['registers']['registers'][15] | 1)
    def observe(uc, pc, width, user):
        if pc == 0x400018D0:
            machine.pending = ('stop', 'isolated_native_receive_job_test')
            uc.emu_stop()
        else:
            clock['now'] += 1
    hook = machine.uc.hook_add(UC_HOOK_CODE, observe)
    try:
        assert machine.run(1, quantum=10000) == 'isolated_native_receive_job_test'
    finally:
        machine.uc.hook_del(hook)
    assert not strict_calls
    assert policy.snapshot()['issued_test_words'] == previous_words + word_delta
    assert machine.read(0x458AC, 8) == struct.pack('<2I', result_count, result_consumer)
    assert machine.read(0x458B4, 24) == struct.pack('<3H', 0, 0, 2) * 4
    if result_count == 7:
        assert struct.unpack('<8h', machine.read(0xBAA2C, 16)) == (-887,) * 7 + (-608,)
    else:
        expected_filters = bytearray(previous_filters)
        assert struct.unpack_from('<h', expected_filters, 2 * 671)[0] == -608
        struct.pack_into('<h', expected_filters, 2 * 671, -885)
        assert machine.read(0xBAA2C, 0x800) == expected_filters
    assert requests == diagnostic['dsp_runtime_request'] and requests['pending_request_count'] == request_count
    assert initial == diagnostic['virtual_receive_underflow']
    assert deferred == diagnostic['virtual_deferred_receive_underflow']
    assert machine.read(0x08000000, 0x400000) == machine.firmware.data
    # The next deferred triplet needs an actual later callback and timing epoch.
    machine.cpu.branch(0x0818365F)
    with pytest.raises(Trap):
        machine.board.read(0x50000110, 2)
    assert policy.snapshot()['issued_test_words'] == previous_words + word_delta
