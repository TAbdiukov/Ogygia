"""Original 0225 producer and its one-use transport authorization; no RX HLE."""
import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot715.dsp_mailbox import DspMailbox
from phoneemu.errors import Trap
from test_ot715_dsp_guard import guarded, stream_control_request  # noqa: F401
from test_ot715_dsp_stream_guard import execute_original
from test_ot715_factory_resources import firmware  # noqa: F401


def test_original_initializer_and_producer_create_captured_control_packet(guarded):
    machine, _ = guarded
    machine.write(0x03093E00, b'\1')
    machine.write(0x0309813C, bytes(0x68))
    machine.write(0x0309872B, b'\0')
    machine.write(0x03098738, b'\1')
    execute_original(machine, 0x1466A, 0x14676)
    assert machine.read(0x0309797E, 2) == b'\x25\2'
    execute_original(machine, 0x03CD89BC, 0x14676)
    assert machine.read(0x0309797E, 4) == b'\x25\2\3\0'
    assert machine.read(0x0309813C, 2) == b'\1\2'
    assert machine.u32(0x03098140) == 0x0309797E
    assert machine.read(0x03098144, 1) == b'\2'
    assert machine.read(0x030981A0, 1) == b'\1'
    assert machine.read(0x03098624, 1) == b'\1'


def test_control_authorization_does_not_change_guest_or_devices(guarded):
    machine, guard = guarded
    stream_control_request(machine, guard)
    assert guard.STREAM_CONTROL == DspMailbox.STREAM_CONTROL
    before = machine.cpu.snapshot(), machine.read(0x03000000, 0x200000), machine.devices.snapshot()
    assert guard(guard.STREAM_CONTROL)
    assert (machine.cpu.snapshot(), machine.read(0x03000000, 0x200000), machine.devices.snapshot()) == before


@pytest.mark.parametrize('mutation', ['source', 'word', 'missing', 'extra', 'pc', 'arm', 'irq'])
def test_control_rejects_changed_actual_sources_or_publication_context(guarded, mutation):
    machine, guard = guarded
    stream_control_request(machine, guard)
    if mutation == 'source':
        guard.transmitted_words[1] = (0x03097982, 3)
    elif mutation == 'word':
        guard.transmitted_words[1] = (0x03097980, 2)
    elif mutation == 'missing':
        del guard.transmitted_words[0]
    elif mutation == 'extra':
        guard.transmitted_words[2] = (0x03097982, 0)
    elif mutation == 'pc':
        machine.cpu.branch(0x6021)
    elif mutation == 'arm':
        machine.cpu.branch(0x6022)
    else:
        machine.uc.reg_write(UC_ARM_REG_CPSR, (machine.cpu.cpsr & ~31) | 0x12)
    with pytest.raises(Trap, match='exact native sources'):
        guard.staged(guard.STREAM_CONTROL)
    assert guard.stream_control_consumed == 0


@pytest.mark.parametrize('mutation', ['no-stream', 'repeat-stream', 'other-stream', 'completed'])
def test_control_requires_single_prior_native_stream_transport(guarded, mutation):
    machine, guard = guarded
    stream_control_request(machine, guard)
    if mutation == 'no-stream':
        machine.dsp_mailbox.boot_stream_completions = 0
    elif mutation == 'repeat-stream':
        machine.dsp_mailbox.boot_stream_completions = 2
    elif mutation == 'other-stream':
        machine.dsp_mailbox.boot_stream_batch = None
    else:
        machine.dsp_mailbox.stream_control_completions = 1
    with pytest.raises(Trap, match='first native stream continuation'):
        guard.staged(guard.STREAM_CONTROL)
    assert guard.stream_control_consumed == 0


@pytest.mark.parametrize('address', [0x03094FA4, 0x0307EB6C, 0x03098714, 0x03098715,
                                   0x0309872B, 0x03098738, 0x03093DA4, 0x03093DA5,
                                   0x03093DA8, 0x03093DAC, 0x03093E50, 0x0309797E])
def test_control_rejects_changed_native_clock_configuration_or_action(guarded, address):
    machine, guard = guarded
    stream_control_request(machine, guard)
    value = machine.read(address, 1)[0]
    machine.write(address, bytes((value ^ 1,)))
    with pytest.raises(Trap, match='configuration, clock or action context differs'):
        guard(guard.STREAM_CONTROL)


@pytest.mark.parametrize('address', [0x64B4, 0x131BC, 0x142EA, 0x14670, 0x03CD89CA,
                                   0x03CD8C70, 0x03CD8D76, 0x03CD855C, 0x03CD8614,
                                   0x03CD8EBC, 0x03CDD80F, 0x03CDB0CC])
def test_control_retains_raw_producer_literal_and_action_contract(guarded, address):
    machine, guard = guarded
    stream_control_request(machine, guard)
    original = machine.read(address, 1)
    machine.write(address, bytes((original[0] ^ 1,)))
    try:
        with pytest.raises(Trap, match='original code changed'):
            guard(guard.STREAM_CONTROL)
    finally:
        machine.write(address, original)


def test_control_reservation_survives_guest_progress_and_is_one_use(guarded):
    machine, guard = guarded
    stream_control_request(machine, guard)
    guard.staged(guard.STREAM_CONTROL)
    machine.cpu.branch(0x03CD9001)
    machine.write(0x03098715, b'\6')
    machine.write(0x0309797E, bytes(4))
    machine.w32(0x03093DAC, 0)
    guard.transmitted_words.clear()
    assert guard(guard.STREAM_CONTROL)
    with pytest.raises(Trap, match='already reserved'):
        guard.staged(guard.STREAM_CONTROL)
    guard.completed(guard.STREAM_CONTROL)
    stream_control_request(machine, guard)
    with pytest.raises(Trap, match='first native stream continuation'):
        guard(guard.STREAM_CONTROL)
    with pytest.raises(Trap, match='no reserved authorization'):
        guard.completed(guard.STREAM_CONTROL)


def test_control_reservation_still_checks_original_code(guarded):
    machine, guard = guarded
    stream_control_request(machine, guard)
    guard.staged(guard.STREAM_CONTROL)
    original = machine.read(0x03CD89BC, 1)
    machine.write(0x03CD89BC, bytes((original[0] ^ 1,)))
    try:
        with pytest.raises(Trap, match='original code changed'):
            guard(guard.STREAM_CONTROL)
    finally:
        machine.write(0x03CD89BC, original)


@pytest.mark.parametrize('value', [0, 1, 4, 0xFFFF])
def test_control_exception_does_not_authorize_other_values(guarded, value):
    machine, guard = guarded
    stream_control_request(machine, guard)
    with pytest.raises(Trap, match='not modeled'):
        guard((0x0225, value))


def test_start_control_does_not_authorize_early_stop(guarded):
    machine, guard = guarded
    stream_control_request(machine, guard)
    with pytest.raises(Trap, match='exact native sources'):
        guard(guard.STREAM_STOP)
