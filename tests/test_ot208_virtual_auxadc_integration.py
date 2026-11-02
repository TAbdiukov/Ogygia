"""Selected virtual battery inputs reach native polls only after real TDMA.

These are independent native-driver fixtures, not full boot or physical ADC
acceptance. They supply no inputs outside the explicit selected ADC policy.
"""
from dataclasses import replace
import os
import struct

import pytest
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_WRITE

from ot208.auxadc import AuxiliaryADC, BASE, CON0, SAMPLE_ADDRESSES
from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.virtual_auxadc import VirtualAuxiliaryADC
from phoneemu.errors import Trap
from test_ot208_auxadc_integration import profile, configure_events


@pytest.fixture
def native_adc():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external scatter directory is not configured')
    def create(policy='virtual-battery'):
        selected = replace(profile(), adc_policy=policy,
            adc_voltage_raw=684 if policy == 'virtual-battery' else None,
            adc_temperature_raw=294 if policy == 'virtual-battery' else None)
        events = []
        machine = OT208Machine(path, selected, trace=lambda category, event, **fields:
                               events.append((category, event, fields)))
        if policy == 'virtual-battery':
            assert isinstance(machine.board.auxadc, VirtualAuxiliaryADC) and machine.board.auxadc.enabled
        else:
            assert type(machine.board.auxadc) is AuxiliaryADC
        machine.memory.unmap(0)
        machine.map_region(0, 0x100000, 'independent virtual ADC driver RAM')
        machine.write(0x1000, struct.pack('<I', 0xEAFFFFFE))
        configure_events(machine.board)
        advance_to(machine, 7000)
        descriptors(machine)
        return machine, events
    return create


def advance_to(machine, target):
    machine.cpu.branch(0x1000)
    for _ in range(12):
        left = target - machine.instruction_clock()
        if left == 0: return
        assert left > 0
        assert machine.run(1, quantum=left) == 'budget_exhausted'
    pytest.fail('bounded device deadlines did not reach the requested driver-fixture clock')


def run_to(machine, start, end, reason, *, max_quanta=1, quantum=30):
    def stop(uc, pc, width, user):
        machine.pending = ('stop', reason)
        uc.emu_stop()
    hook = machine.uc.hook_add(UC_HOOK_CODE, stop, begin=end, end=end)
    machine.cpu.branch(start | 1)
    try:
        assert machine.run(max_quanta, quantum=quantum) == reason
    finally:
        machine.uc.hook_del(hook)


def descriptors(machine):
    for channel in (6, 0):
        machine.write(0x1049C + 8, bytes([channel]))
        machine.cpu.set_reg(4, 0x1049C)
        machine.cpu.set_reg(5, 1)
        run_to(machine, 0x08108B64, 0x08108B72, 'native_virtual_adc_request')
    assert machine.board.read(CON0, 2) == 0x41


def poll(machine, channel):
    machine.cpu.set_reg(0, channel)
    run_to(machine, 0x08108C20, 0x08108C46, 'native_virtual_adc_sample', max_quanta=20, quantum=1000)
    return machine.cpu.reg(7)


def test_adc_profile_defaults_remain_strict_without_raw_input_defaults():
    selected = OT208Profile()
    assert selected.adc_policy == 'strict'
    assert selected.adc_voltage_raw is None and selected.adc_temperature_raw is None


@pytest.mark.parametrize('channel,raw', [(6, 684), (0, 294)])
def test_selected_constructor_and_real_native_poll_wait_for_actual_event_before_sample(native_adc, channel, raw):
    machine, events = native_adc()
    adc = machine.board.auxadc
    assert not adc.snapshot()['virtual_adc']['complete']
    with pytest.raises(Trap, match='analog sample'):
        machine.board.read(BASE + 0x10 + 4 * channel, 2)
    writes = []
    hook = machine.uc.hook_add(UC_HOOK_MEM_WRITE,
        lambda uc, access, address, width, value, user: writes.append((address, width, value)),
        begin=0, end=0xFFFFF)
    try:
        assert poll(machine, channel) == raw
    finally:
        machine.uc.hook_del(hook)
    state = adc.snapshot()['virtual_adc']
    assert state['complete'] and state['provenance_verified']
    assert state['configured_raw_samples'] == {6: 684, 0: 294}
    assert state['completion_event']['total_qbits'] == 9675
    assert state['completion_event']['channel_mask'] == 0x41
    assert state['counts']['completed_epochs'] == state['counts']['verified_epochs'] == 1
    assert not writes and machine.board.read(CON0, 2) == 0
    assert machine.interrupts.pending == machine.interrupts.asserted == 0
    assert not [event for _, event, _ in events if event == 'native_irq_entry']
    native_reads = [fields for category, event, fields in events if category == 'mmio' and event == 'access'
        and fields['direction'] == 'read' and fields['pc'] in (0x08108C3A, 0x08108C44)]
    assert any(item['pc'] == 0x08108C3A and item['value'] == 0x41 for item in native_reads)
    assert native_reads[-1]['pc'] == 0x08108C44 and native_reads[-1]['width'] == 2
    assert native_reads[-1]['value'] == raw
    assert machine.device_transaction is None


def test_new_native_request_cannot_reuse_old_sample_and_requires_a_second_real_event(native_adc):
    machine, _ = native_adc()
    assert poll(machine, 6) == 684
    first = machine.board.auxadc.snapshot()['virtual_adc']['completion_event']
    descriptors(machine)
    state = machine.board.auxadc.snapshot()['virtual_adc']
    assert state['request_epoch'] == 2 and not state['complete'] and state['available_channels'] == []
    with pytest.raises(Trap, match='analog sample'): machine.board.read(BASE + 0x28, 2)
    advance_to(machine, 14674)
    assert machine.board.read(CON0, 2) == 0x41
    assert poll(machine, 0) == 294
    state = machine.board.auxadc.snapshot()['virtual_adc']
    assert state['completion_event']['epoch_id'] == 2
    assert state['completion_event']['total_qbits'] == 14675 > first['total_qbits']
    assert state['counts']['completed_epochs'] == 2 and state['counts']['published_samples'] == 4


def test_strict_adc_selection_still_traps_post_trigger_native_poll_without_any_sample(native_adc):
    machine, events = native_adc(policy='strict')
    machine.cpu.set_reg(0, 6)
    machine.cpu.branch(0x08108C21)
    with pytest.raises(Trap, match='matching timer trigger'):
        machine.run(20, quantum=1000)
    assert 'virtual_adc' not in machine.board.auxadc.snapshot()
    assert machine.board.config[CON0] == 0x41
    assert not [fields for category, event, fields in events if category == 'mmio' and event == 'access'
                and fields['address'] in SAMPLE_ADDRESSES]
    assert machine.interrupts.pending == machine.interrupts.asserted == 0


@pytest.mark.parametrize('channel', [1, 7])
def test_unconfigured_channels_do_not_gain_virtual_input_even_after_real_completion(native_adc, channel):
    machine, _ = native_adc()
    assert poll(machine, 6) == 684
    with pytest.raises(Trap, match='no selected explicit virtual input'):
        machine.board.read(BASE + 0x10 + 4 * channel, 2)
    assert machine.board.auxadc.snapshot()['virtual_adc']['available_channels'] == [0, 6]
