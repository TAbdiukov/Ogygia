"""Prepared receive inputs route only after explicit selection and native proof."""
import copy
from dataclasses import replace
import json
import os
from pathlib import Path
import struct
from types import SimpleNamespace

import pytest
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot208.machine import OT208Machine
from ot208.profile import load_profile
from ot208.virtual_receive_underflow import VirtualReceiveUnderflowInputs, READS
from phoneemu.errors import Trap


@pytest.fixture
def create_machine():
    image = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not image:
        pytest.skip('external unlocked firmware is not configured')
    def create(*, selected=False, deferred=False, job=False):
        profile = load_profile(Path(__file__).resolve().parents[1] / 'profiles' / 'ot208-unlocked.toml')
        profile = replace(profile, entry=0x08000000, reset_cpsr=0x13, remap=False,
            boot_power=False, boot_inputs=False, assert_bootstrap=False, capture_frames=False,
            receive_policy='virtual-underflow' if selected else 'strict',
            deferred_receive_policy='virtual-underflow' if deferred else 'strict',
            receive_job_policy='virtual-underflow' if job else 'strict')
        return OT208Machine(image, profile)
    return create


def test_explicit_strict_profile_constructs_no_receive_input(create_machine):
    machine = create_machine()
    assert machine.profile.receive_policy == 'strict'
    assert machine.virtual_receive_underflow is None
    machine.cpu.branch(0x081835CF)
    with pytest.raises(Trap):
        machine.board.read(0x500000B0, 2)


def test_explicit_selection_binds_real_owners_but_cannot_supply_unproved_input(create_machine):
    machine = create_machine(selected=True)
    policy = machine.virtual_receive_underflow
    assert isinstance(policy, VirtualReceiveUnderflowInputs)
    assert policy._request == machine.dsp_runtime_request.snapshot
    assert policy._timing == machine.tdma_clock.snapshot
    assert policy._clock == machine.device_clock
    machine.cpu.branch(0x081835CF)
    with pytest.raises(Trap):
        machine.board.read(0x500000B0, 2)
    assert policy.snapshot()['issued_test_words'] == 0


def test_native_board_routing_executes_nine_test_reads_and_defers_slot3(create_machine):
    capture = os.environ.get('OT208_RECEIVE_CHECKPOINT')
    if not capture:
        pytest.skip('external receive checkpoint is not configured')
    root = Path(capture)
    diagnostic = json.loads((root / 'diagnostic.json').read_text())
    machine = create_machine(selected=True)
    machine.memory.unmap(0)
    machine.map_region(0, 0x100000, 'independent receive consumer checkpoint RAM')
    if not any(region.base == 0x40000000 for region in machine.memory.descriptors):
        machine.map_region(0x40000000, 0xA000, 'independent receive consumer checkpoint SRAM')
    machine.write(0, (root / 'low-ram.bin').read_bytes())
    machine.write(0x40000000, (root / 'sram.bin').read_bytes())
    # Prior request/timing epochs are explicit captured fixtures. The native
    # consumer, conversions and queue writes below all execute through Machine.
    requests = copy.deepcopy(diagnostic['dsp_runtime_request'])
    timing = copy.deepcopy(diagnostic['tdma_clock'])
    clock = {'now': diagnostic['device_clock_ticks'] - 1}
    retired_calls = []
    def retired_read(address, width, **kwargs):
        retired_calls.append((address, width))
        raise Trap('strict pending receive result')
    machine.dsp_runtime_request = SimpleNamespace(read_override=retired_read, snapshot=lambda: requests)
    def timing_snapshot():
        timing['last_instruction'] = clock['now']
        timing['counter'] = (clock['now'] // 32) % 5000
        timing['timed_events']['total_qbits'] = clock['now'] // 32
        return timing
    policy = VirtualReceiveUnderflowInputs(machine.firmware.data,
        memory_read=machine.read, registers=machine.cpu.reg, request_snapshot=lambda: requests,
        timing_snapshot=timing_snapshot, device_clock=lambda: clock['now'], enabled=True)
    machine.virtual_receive_underflow = policy
    machine.uc.reg_write(UC_ARM_REG_CPSR, diagnostic['registers']['cpsr'])
    for register, value in enumerate(diagnostic['registers']['registers']):
        machine.cpu.set_reg(register, value)
    machine.cpu.branch(0x081835CF)
    def observe(uc, pc, width, user):
        if pc == 0x400018D0:
            machine.pending = ('stop', 'isolated_native_receive_test')
            uc.emu_stop()
        else:
            clock['now'] += 1
    hook = machine.uc.hook_add(UC_HOOK_CODE, observe)
    try:
        assert machine.run(1, quantum=10000) == 'isolated_native_receive_test'
    finally:
        machine.uc.hook_del(hook)
    assert not retired_calls
    assert policy.snapshot()['issued_test_words'] == 9
    assert machine.read(0x458B4, 18) == struct.pack('<3H', 0, 0, 2) * 3
    assert machine.read(0x458AC, 8) == struct.pack('<2I', 3, 0)
    assert struct.unpack('<4h', machine.read(0xBAA2C, 8)) == (-887, -887, -887, -608)
    assert requests == diagnostic['dsp_runtime_request'] and requests['pending_request_count'] == 4
    assert [row['value'] for row in machine.board.accesses if row['address'] in {item[0] for item in READS}] == [0] * 9
    machine.cpu.branch(0x0818365F)
    with pytest.raises(Trap, match='strict pending'):
        machine.board.read(0x50000110, 2)
    assert retired_calls == [(0x50000110, 2)]
    assert machine.read(0x08000000, 0x400000) == machine.firmware.data
