"""Original ring-to-packet production and checked opaque stream consumption."""
import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot715.dsp_guard import DspMailboxGuard
from ot715.machine import OT715Machine
from ot715.profile import OT715Profile
from phoneemu.errors import Trap
from test_ot715_dsp_guard import guarded, stream_control_request  # noqa: F401
from test_ot715_dsp_stream_guard import execute_original
from test_ot715_dsp_stream_data import FIRST, SECOND
from test_ot715_factory_resources import firmware  # noqa: F401
from test_ot715_sound_endpoint import prepare_eof


def data_request(machine, guard, packet=FIRST, *, previous=None, amount=86):
    # The first publication also proves the original source parser exhausted
    # the exact100-byte .SEQ; ring consumption is isolated below.
    prepare_eof(machine, guard.sound_endpoint)
    stream_control_request(machine, guard)
    machine.dsp_mailbox.stream_control = 3
    machine.dsp_mailbox.stream_control_completions = 1
    machine.dsp_mailbox.stream_data_completions = guard.stream_data_consumed
    if previous is None:
        previous = guard.stream_data_read_cursor
    capacity = guard.STREAM_CAPACITY
    cursor = (previous + 14) % capacity
    machine.w32(0x03098718, guard.STREAM_CONTROL_OBJECT)
    machine.w32(guard.STREAM_CONTROL_OBJECT + 12, guard.STREAM_RING)
    machine.write(guard.STREAM_RING, b''.join(value.to_bytes(2, 'little') for value in
                  (capacity, amount, cursor, (cursor + amount) % capacity))
                  + guard.STREAM_BUFFER.to_bytes(4, 'little'))
    payload = b''.join(word.to_bytes(2, 'little') for word in packet[1:-1])
    for index, value in enumerate(payload):
        machine.write(guard.STREAM_BUFFER + (previous + index) % capacity, bytes((value,)))
    machine.write(guard.STREAM_DATA_SOURCES[0], b''.join(word.to_bytes(2, 'little') for word in packet))
    for index, (source, value) in enumerate(zip(guard.STREAM_DATA_SOURCES, packet)):
        machine.cpu.set_reg(1, source + 2)
        guard.word_staged(0x06003804 + 4 * index, value)
    machine.cpu.branch(0x6023)


@pytest.mark.parametrize('backend', ['python', 'native'])
def test_original_producer_consumes_actual_sequence_and_pads_last_short_tail(firmware, tmp_path, backend):
    machine = OT715Machine(firmware, native_hooks=backend, output_dir=tmp_path,
                          profile=OT715Profile(auto_power_on=False))
    guard = DspMailboxGuard
    try:
        for start, end, delta in guard.STREAM_DATA_RANGES:
            if start < 0x03000000:
                machine.write(start, machine.firmware.data[start + delta:end + delta])
        payload = machine.firmware.data[0xFB8A0:0xFB904]  # Original 100-byte .SEQ resource.
        assert len(payload) == 100 and payload[-2:] == b'\xfe\1'
        machine.write(0x03093E00, b'\1')
        machine.write(0x0309872B, b'\0')
        machine.write(0x0309871D, bytes(14))  # Isolated native padding-source state.
        machine.w32(0x03098718, guard.STREAM_CONTROL_OBJECT)
        machine.w32(guard.STREAM_CONTROL_OBJECT + 12, guard.STREAM_RING)
        machine.write(guard.STREAM_RING, bytes.fromhex('f801640000006400')
                      + guard.STREAM_BUFFER.to_bytes(4, 'little'))
        machine.write(guard.STREAM_BUFFER, payload)
        execute_original(machine, 0x14676, 0x14682)
        assert machine.read(0x03097982, 2) == b'\x3c\x12'
        for index in range(8):
            machine.write(0x0309813C, bytes(0x68))  # Isolated empty native queue for this invocation.
            execute_original(machine, 0x03CD89E4, 0x14682)
            data = payload[index * 14:(index + 1) * 14].ljust(14, b'\0')
            assert machine.read(0x03097982, 18) == b'\x3c\x09' + data + b'\0\4'
            assert machine.read(0x030979A4, 2) == b'\0\4'  # Original extra store, not transmitted.
            assert machine.read(0x0309813C, 2) == b'\1\11'
            assert machine.u32(0x03098140) == 0x03097982
            assert machine.read(0x03098144, 1) == b'\11'
            assert int.from_bytes(machine.read(guard.STREAM_RING + 2, 2), 'little') == max(0, 100 - (index + 1) * 14)
            assert int.from_bytes(machine.read(guard.STREAM_RING + 4, 2), 'little') == (index + 1) * 14
        assert machine.read(guard.STREAM_RING + 6, 2) == (112).to_bytes(2, 'little')
        assert machine.read(guard.STREAM_BUFFER + 100, 12) == bytes(12)
    finally:
        machine.factory_fallback.close()
        machine.power_idle.close()


def test_valid_first_and_different_second_chunk_leave_guest_state_unchanged(guarded):
    machine, guard = guarded
    for count, packet in enumerate((FIRST, SECOND), 1):
        data_request(machine, guard, packet)
        before = machine.cpu.snapshot(), machine.read(0x03000000, 0x200000), machine.devices.snapshot()
        assert guard(packet)
        assert (machine.cpu.snapshot(), machine.read(0x03000000, 0x200000), machine.devices.snapshot()) == before
        guard.staged(packet)
        assert guard.stream_data_consumed == count and guard.stream_data_read_cursor == 14 * count
        guard.completed(packet)
        machine.dsp_mailbox.stream_data_completions = count


@pytest.mark.parametrize('previous', [490, 498])
def test_native_read_cursor_wrap_and_split_payload_are_bounded(guarded, previous):
    machine, guard = guarded
    # Isolated prior-consumption checkpoint; the ordinary startup starts at0.
    guard.stream_data_read_cursor = previous
    data_request(machine, guard)
    guard.staged(FIRST)
    assert guard.stream_data_read_cursor == (previous + 14) % 504
    guard.completed(FIRST)


@pytest.mark.parametrize('mutation', ['source', 'word', 'missing', 'extra', 'pc', 'arm', 'irq'])
def test_stream_data_requires_actual_sources_and_native_publication(guarded, mutation):
    machine, guard = guarded
    data_request(machine, guard)
    if mutation == 'source':
        guard.transmitted_words[1] = (0x03097986, FIRST[1])
    elif mutation == 'word':
        guard.transmitted_words[1] = (0x03097984, FIRST[1] ^ 1)
    elif mutation == 'missing':
        del guard.transmitted_words[8]
    elif mutation == 'extra':
        guard.transmitted_words[9] = (0x03097994, 0)
    elif mutation == 'pc':
        machine.cpu.branch(0x6021)
    elif mutation == 'arm':
        machine.cpu.branch(0x6022)
    else:
        machine.uc.reg_write(UC_ARM_REG_CPSR, (machine.cpu.cpsr & ~31) | 0x12)
    with pytest.raises(Trap, match='exact native sources'):
        guard.staged(FIRST)
    assert guard.stream_data_consumed == 0


@pytest.mark.parametrize('mutation', ['control', 'control-count', 'data-count', 'object', 'ring',
                                    'capacity', 'data-pointer', 'amount', 'read', 'write', 'payload'])
def test_stream_data_rejects_broken_lifecycle_allocation_or_ring_consumption(guarded, mutation):
    machine, guard = guarded
    data_request(machine, guard)
    if mutation == 'control':
        machine.dsp_mailbox.stream_control = 2
    elif mutation == 'control-count':
        machine.dsp_mailbox.stream_control_completions = 0
    elif mutation == 'data-count':
        machine.dsp_mailbox.stream_data_completions = 1
    else:
        address = {'object': 0x03098718, 'ring': guard.STREAM_CONTROL_OBJECT + 12,
                   'capacity': guard.STREAM_RING, 'data-pointer': guard.STREAM_RING + 8,
                   'amount': guard.STREAM_RING + 2, 'read': guard.STREAM_RING + 4,
                   'write': guard.STREAM_RING + 6, 'payload': guard.STREAM_BUFFER}[mutation]
        machine.write(address, bytes((machine.read(address, 1)[0] ^ 1,)))
    with pytest.raises(Trap, match='DSP stream data'):
        guard.staged(FIRST)
    assert guard.stream_data_consumed == guard.stream_data_read_cursor == 0


@pytest.mark.parametrize('address', [0x03098714, 0x03098715, 0x0309872B, 0x03098738,
                                   0x03094FA4, 0x0307EB6C, 0x03093DA4, 0x03093DA8, 0x03093DAC])
def test_stream_data_keeps_current_native_action_and_format_guards(guarded, address):
    machine, guard = guarded
    data_request(machine, guard)
    machine.write(address, bytes((machine.read(address, 1)[0] ^ 1,)))
    with pytest.raises(Trap, match='configuration, clock or action context differs'):
        guard(FIRST)


@pytest.mark.parametrize('address', [0x131BC, 0x14676, 0x16D46, 0x2DBFC,
                                   0x03CD82E8, 0x03CD830A, 0x03CD837E, 0x03CD8B2C,
                                   0x03CD8C7C, 0x03CD8F94, 0x03CD907C])
def test_stream_data_checks_raw_producer_consumption_and_padding_code(guarded, address):
    machine, guard = guarded
    data_request(machine, guard)
    original = machine.read(address, 1)
    machine.write(address, bytes((original[0] ^ 1,)))
    try:
        with pytest.raises(Trap, match='original code changed'):
            guard(FIRST)
    finally:
        machine.write(address, original)


def test_reserved_data_survives_refill_and_state_changes_but_cannot_replay_or_skip(guarded):
    machine, guard = guarded
    data_request(machine, guard)
    guard.staged(FIRST)
    machine.cpu.branch(0x03CD9001)
    machine.write(guard.STREAM_RING, bytes(12))
    machine.write(guard.STREAM_BUFFER, bytes(14))
    machine.write(0x03098715, b'\6')
    guard.transmitted_words.clear()
    assert guard(FIRST)
    with pytest.raises(Trap, match='different transfer'):
        guard(SECOND)
    with pytest.raises(Trap, match='already reserved'):
        guard.staged(FIRST)
    guard.completed(FIRST)
    machine.dsp_mailbox.stream_data_completions = 1
    for stale_or_skipped in (0, 28):
        data_request(machine, guard, previous=stale_or_skipped)
        with pytest.raises(Trap, match='one bounded native ring consumption'):
            guard(FIRST)
    data_request(machine, guard, SECOND)
    assert guard(SECOND)
    with pytest.raises(Trap, match='no reserved authorization'):
        guard.completed(SECOND)
