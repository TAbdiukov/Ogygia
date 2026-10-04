"""Execute the original 1118 byte load and no-schedule branch unchanged."""
import json

import pytest

from ot715.analog_delay import (
    CALL_RETURN, DELAY_LOAD, DELAY17_LOAD, EVENT_ID, REQUEST_HELPER, TIMER_HANDLES, TIMER_SLOT,
)
from phoneemu.errors import Trap
from phoneemu.trace import Trace
from test_ot715_factory_resources import abi, firmware, open_tag  # noqa: F401


@pytest.fixture
def delay(abi):
    handle = open_tag(abi, 0x11)
    abi.write(0x0308464E, handle.to_bytes(2, 'little'))
    abi.analog_handle = handle
    abi.write(TIMER_HANDLES, b'\xff' * 20)
    return abi


def getter(machine, identifier=0x1118):
    assert machine.call(0x03C215BC, machine.analog_handle, identifier, 0x00100084) == 0
    return machine.u32(0x00100084)


def native_slice(machine, start=0x03C07142, stop=0x03C0715A, registers=None, stack=0x00100FF0):
    def reached(uc, address, size, data):
        machine.pending = ('stop', 'original analog delay returned')
        uc.emu_stop()
    hook = machine._code_hook(reached, stop)
    try:
        if stack is not None:
            machine.cpu.set_reg(13, stack)
        if registers is None:
            registers = {4: TIMER_HANDLES, 5: 0xFFFF}
        for register, value in registers.items():
            machine.cpu.set_reg(register, value)
        machine.cpu.branch(start | 1)
        assert machine.run(1, quantum=10000) == 'original analog delay returned'
    finally:
        machine.uc.hook_del(hook)


def test_external_original_metadata_getter_and_length_are_single_byte(delay):
    pointer = getter(delay)
    assert delay.read(pointer, 1) == b'\0'
    assert delay.call(0x03C21620, delay.analog_handle, 0x1118, 0x00100088) == 0
    assert delay.u32(0x00100088) == 1
    assert delay.read(0x03F0C020, 6) == bytes.fromhex('4e004f005000')
    assert delay.factory_fallback.analog_delay.active


def test_external_original_zero_branch_never_allocates_schedules_or_touches_handles(delay):
    before = delay.read(TIMER_HANDLES, 20)

    def forbidden(uc, address, size, data):
        raise AssertionError('1118 zero must take the native return before allocation or scheduling')

    hooks = [delay._code_hook(forbidden, pc) for pc in (0x03C38BAE, 0x03C38DE4)]
    try:
        native_slice(delay)
    finally:
        for hook in hooks:
            delay.uc.hook_del(hook)
    assert delay.read(TIMER_HANDLES, 20) == before
    assert delay.cpu.reg(0) == TIMER_SLOT  # The native void helper does not synthesize success.
    assert delay.cpu.reg(1) == 0 and delay.cpu.reg(2) == EVENT_ID
    guard = delay.factory_fallback.analog_delay
    assert guard.loads == guard.disabled_requests == 1
    assert guard._load_sp is guard._request_sp is None
    assert delay.read(0x03A00000, len(delay.firmware.data)) == delay.firmware.data


@pytest.mark.parametrize('categories', ['hle', 'keypad'])
def test_native_zero_return_works_with_real_trace_including_filtered_output(delay, tmp_path, categories):
    previous = delay.trace
    trace = Trace(tmp_path, categories)
    delay.trace = trace
    try:
        native_slice(delay)
        events = [row for row in trace.recent if row['event'] == 'analog_delay_disabled']
        assert len(events) == 1
        row = events[0]
        assert row['category'] == 'hle' and row['event_id'] == EVENT_ID
        assert row['resource'] == 0x1118 and row['timer_slot'] == TIMER_SLOT
        assert delay.factory_fallback.analog_delay.disabled_requests == 1
        assert delay.pending == ('stop', 'original analog delay returned')
    finally:
        delay.trace = previous
        trace.close()
    recorded = [json.loads(line) for line in (tmp_path / 'trace.jsonl').read_text().splitlines()]
    assert [row for row in recorded if row['event'] == 'analog_delay_disabled'] == (
        events if categories == 'hle' else [])


@pytest.mark.parametrize('magnitude', [1, 5, 255])
def test_nonzero_delay_is_explicitly_unsupported_not_silently_zeroed(delay, magnitude):
    pointer = getter(delay)
    delay.write(pointer, bytes((magnitude,)))
    with pytest.raises(Trap, match='analog delay.*zero magnitude'):
        getter(delay)
    assert delay.read(pointer, 1) == bytes((magnitude,))


@pytest.mark.parametrize('mutation', ['load', 'branch', 'literal', 'unit', 'metadata'])
def test_changed_original_contract_is_rejected(delay, mutation):
    address = {'load': DELAY_LOAD, 'branch': 0x03C070E8, 'literal': 0x03C07460,
               'unit': 0x03C46B95, 'metadata': 0x03F0C022}[mutation]
    delay.write(address, bytes((delay.read(address, 1)[0] ^ 1,)))
    with pytest.raises(Trap, match='analog delay|runtime metadata'):
        getter(delay)


@pytest.mark.parametrize('mutation', ['pointer', 'handles', 'sentinel', 'active-timer'])
def test_wrong_native_load_context_stops_before_resource_consumption(delay, mutation):
    pointer = getter(delay)
    registers = {0: pointer, 4: TIMER_HANDLES, 5: 0xFFFF}
    if mutation == 'pointer':
        registers[0] += 1
    elif mutation == 'handles':
        registers[4] += 2
    elif mutation == 'sentinel':
        registers[5] = 0
    else:
        delay.write(TIMER_HANDLES + 2 * TIMER_SLOT, b'\x01\0')
    with pytest.raises(Trap, match='analog delay native pointer'):
        native_slice(delay, start=DELAY_LOAD, registers=registers)


def test_nonzero_native_request_cannot_bypass_data_guard(delay):
    native_slice(delay, stop=REQUEST_HELPER)
    delay.cpu.set_reg(1, 1)
    with pytest.raises(Trap, match='analog delay lost'):
        delay.factory_fallback.analog_delay.request(None, REQUEST_HELPER, 2, None)
    assert delay.cpu.reg(1) == 1


def test_other_callers_of_shared_native_helper_are_not_blocked(delay):
    getter(delay)
    # Stop at the real allocator rather than fabricating an RTOS message.
    native_slice(delay, start=REQUEST_HELPER, stop=0x03C38BAE,
                 registers={0: 7, 1: 7, 2: 0x160C, 14: CALL_RETURN + 0x30})
    assert delay.factory_fallback.analog_delay.disabled_requests == 0


def test_original_already_active_slot_skips_lookup_without_cancellation(delay):
    delay.write(TIMER_HANDLES + 2 * TIMER_SLOT, b'\x07\0')
    native_slice(delay)
    guard = delay.factory_fallback.analog_delay
    assert not guard.active and guard.loads == guard.disabled_requests == 0
    assert delay.read(TIMER_HANDLES + 2 * TIMER_SLOT, 2) == b'\x07\0'


def test_unrelated_helper_on_another_stack_preserves_the_pending_observation(delay):
    native_slice(delay, stop=REQUEST_HELPER + 2)  # Original PUSH has saved its frame.
    guard = delay.factory_fallback.analog_delay
    pending_sp = guard._request_sp
    context = delay.cpu.save()
    frame = delay.read(pending_sp - 24, 24)
    native_slice(delay, start=REQUEST_HELPER, stop=0x03C07118, stack=0x00100CF0,
                 registers={0: 7, 1: 0, 2: 0x160C, 14: CALL_RETURN + 0x30})
    assert guard._request_sp == pending_sp and guard.disabled_requests == 0
    assert delay.read(pending_sp - 24, 24) == frame
    delay.cpu.restore(context)
    native_slice(delay, start=REQUEST_HELPER + 2, stack=None, registers={})
    assert guard._request_sp is None and guard.disabled_requests == 1


@pytest.mark.parametrize('entry', [0x03C215BC, 0x03C21620])
def test_neighboring_unknown_delay_still_stops(delay, entry):
    with pytest.raises(Trap, match='no typed value.*1119'):
        delay.call(entry, delay.analog_handle, 0x1119, 0x00100084)


def test_close_removes_only_owned_observers_and_is_idempotent(delay):
    guard = delay.factory_fallback.analog_delay
    assert len(guard.hooks) == 4
    guard.close()
    guard.close()
    assert not guard.hooks


def test_external_original_1117_has_single_byte_metadata_but_requires_exact_native_caller(delay):
    assert delay.call(0x03C21620, delay.analog_handle, 0x1117, 0x00100088) == 0
    assert delay.u32(0x00100088) == 1
    with pytest.raises(Trap, match='1117 requires its exact native'):
        getter(delay, 0x1117)


def test_external_original_1117_zero_retains_native_no_allocation_branch(delay):
    before = delay.read(TIMER_HANDLES, 20)
    def forbidden(uc, address, size, data):
        raise AssertionError('1117 zero must return before allocation or scheduling')
    hooks = [delay._code_hook(forbidden, pc) for pc in (0x03C38BAE, 0x03C38DE4)]
    try:
        # Execute the original slot8 condition, wrapper, LDRB, call and zero branch.
        native_slice(delay, start=0x03C07166, stop=0x03C07184,
                     registers={6: 0xFFFF})
    finally:
        for hook in hooks:
            delay.uc.hook_del(hook)
    guard = delay.factory_fallback.analog_delay
    assert guard.loads == guard.disabled_requests == 1
    assert delay.cpu.reg(0) == 8 and delay.cpu.reg(1) == 0 and delay.cpu.reg(2) == 0x160E
    assert guard._load_sp is guard._request_sp is None
    assert delay.read(TIMER_HANDLES, 20) == before
    assert delay.read(0x03A00000, len(delay.firmware.data)) == delay.firmware.data


@pytest.mark.parametrize('mutation', ['load', 'caller', 'slot', 'magnitude', 'metadata'])
def test_1117_altered_native_contract_or_value_is_rejected(delay, mutation):
    if mutation == 'magnitude':
        pointer, _ = delay.factory_fallback.analog_delay.fields[0x17]
        delay.write(pointer, b'\1')
    else:
        address = {'load': DELAY17_LOAD, 'caller': 0x03C07174,
                   'slot': 0x03C0717E, 'metadata': 0x03F0C020}[mutation]
        delay.write(address, bytes((delay.read(address, 1)[0] ^ 1,)))
    with pytest.raises(Trap, match='analog delay|runtime metadata'):
        if mutation == 'caller':
            # Diagnose the changed BL contract before deliberately executing
            # its now unrelated destination in this diagnostic fixture.
            delay.factory_fallback.analog_delay.validate()
        native_slice(delay, start=0x03C07166, stop=0x03C07184, registers={6: 0xFFFF})


def test_1117_already_active_slot_skips_its_resource_lookup(delay):
    delay.write(TIMER_HANDLES + 16, b'\7\0')
    native_slice(delay, start=0x03C07166, stop=0x03C07184, registers={6: 0xFFFF})
    assert not delay.factory_fallback.analog_delay.active
    assert delay.read(TIMER_HANDLES + 16, 2) == b'\7\0'
