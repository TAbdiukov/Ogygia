"""Deferred input requires its own selection, older request and native frame."""
import copy
import json
import os
from pathlib import Path
import struct
from types import SimpleNamespace

import pytest
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot208.virtual_deferred_receive_underflow import VirtualDeferredReceiveUnderflowInputs, READS
from phoneemu.errors import Trap
from test_ot208_receive_policy_machine import create_machine


def test_immediate_selection_does_not_select_deferred_input(create_machine):
    machine = create_machine(selected=True)
    assert machine.profile.deferred_receive_policy == 'strict'
    assert machine.virtual_deferred_receive_underflow is None


def test_explicit_deferred_constructor_binds_actual_owners_without_supplying_input(create_machine):
    machine = create_machine(selected=True, deferred=True)
    policy = machine.virtual_deferred_receive_underflow
    assert policy._request == machine.dsp_runtime_request.snapshot
    assert policy._initial == machine.virtual_receive_underflow.snapshot
    assert policy._timing == machine.tdma_clock.snapshot
    assert policy._marker == machine.virtual_frame_marker.snapshot
    machine.cpu.branch(0x0818365F)
    with pytest.raises(Trap):
        machine.board.read(0x50000110, 2)
    assert policy.snapshot()['issued_test_words'] == 0


def test_native_deferred_triplet_routes_before_retirement_and_preserves_pending_history(create_machine):
    capture = os.environ.get('OT208_DEFERRED_RECEIVE_CHECKPOINT')
    if not capture:
        pytest.skip('external deferred receive checkpoint is not configured')
    root = Path(capture)
    diagnostic = json.loads((root / 'diagnostic.json').read_text())
    machine = create_machine(selected=True, deferred=True)
    machine.memory.unmap(0)
    machine.map_region(0, 0x100000, 'independent deferred consumer checkpoint RAM')
    if not any(region.base == 0x40000000 for region in machine.memory.descriptors):
        machine.map_region(0x40000000, 0xA000, 'independent deferred consumer checkpoint SRAM')
    machine.write(0, (root / 'low-ram.bin').read_bytes())
    machine.write(0x40000000, (root / 'sram.bin').read_bytes())
    # Captured predecessor epochs are explicit metadata fixtures. All three
    # reads, the stack allocation, conversion/filter and queue code run natively.
    requests = copy.deepcopy(diagnostic['dsp_runtime_request'])
    initial = copy.deepcopy(diagnostic['virtual_receive_underflow'])
    marker = copy.deepcopy(diagnostic['virtual_frame_marker'])
    timing = copy.deepcopy(diagnostic['tdma_clock'])
    clock = {'now': diagnostic['device_clock_ticks'] - 1}
    delegated = []
    def strict_read(address, width, **kwargs):
        delegated.append((address, width))
        raise Trap('strict unsupported deferred result')
    machine.dsp_runtime_request = SimpleNamespace(read_override=strict_read, snapshot=lambda: requests)
    def timing_snapshot():
        timing['last_instruction'] = clock['now']
        timing['counter'] = (clock['now'] // 32) % 5000
        timing['timed_events']['total_qbits'] = clock['now'] // 32
        return timing
    policy = VirtualDeferredReceiveUnderflowInputs(machine.firmware.data,
        memory_read=machine.read, registers=machine.cpu.reg,
        request_snapshot=lambda: requests, initial_policy_snapshot=lambda: initial,
        timing_snapshot=timing_snapshot, marker_snapshot=lambda: marker,
        device_clock=lambda: clock['now'], enabled=True)
    machine.virtual_deferred_receive_underflow = policy
    machine.uc.reg_write(UC_ARM_REG_CPSR, diagnostic['registers']['cpsr'])
    for register, value in enumerate(diagnostic['registers']['registers']):
        machine.cpu.set_reg(register, value)
    machine.cpu.branch(0x0818365F)
    def observe(uc, pc, width, user):
        if pc == 0x400018D0:
            machine.pending = ('stop', 'isolated_native_deferred_test')
            uc.emu_stop()
        else:
            clock['now'] += 1
    hook = machine.uc.hook_add(UC_HOOK_CODE, observe)
    try:
        assert machine.run(1, quantum=10000) == 'isolated_native_deferred_test'
    finally:
        machine.uc.hook_del(hook)
    assert not delegated and policy.snapshot()['issued_test_words'] == 3
    assert machine.read(0x458C6, 6) == struct.pack('<3H', 0, 0, 2)
    assert machine.read(0x458AC, 8) == struct.pack('<2I', 4, 3)
    assert struct.unpack('<4h', machine.read(0xBAA2C, 8)) == (-887,) * 4
    assert requests == diagnostic['dsp_runtime_request'] and requests['pending_request_count'] == 8
    assert initial == diagnostic['virtual_receive_underflow'] and marker == diagnostic['virtual_frame_marker']
    assert [row['value'] for row in machine.board.accesses if row['address'] in {item[0] for item in READS}] == [0] * 3
    machine.cpu.branch(0x08183661)
    with pytest.raises(Trap, match='strict unsupported'):
        machine.board.read(0x50000110, 2)
    assert delegated == [(0x50000110, 2)]
    assert machine.read(0x08000000, 0x400000) == machine.firmware.data
