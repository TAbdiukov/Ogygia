"""Native state8 stop packet and bounded post-ack transport; no cleanup HLE."""
import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot715.dsp_mailbox import DspMailbox
from phoneemu.errors import Trap
from test_ot715_dsp_guard import guarded, stream_stop_request  # noqa: F401
from test_ot715_dsp_stream_guard import execute_original
from test_ot715_sound_endpoint_mailbox import (  # noqa: F401
    terminal_transfer, publish_native, read_word, acknowledge, finish_startup_playback)
from test_ot715_factory_resources import firmware  # noqa: F401


def run_native_state8(machine, frame):
    """Only action-registry operations are fixture boundaries, not producers."""
    machine.write(0x03093E00, b'\1')
    machine.write(0x0309813C, bytes(0x68))
    machine.write(0x03098714, b'\1\10')
    machine.write(0x0309872B, b'\0')
    machine.write(0x03098738, b'\1')
    machine.write(0x03093DA4, b'\0\1')
    machine.w32(0x03093E50, frame)
    execute_original(machine, 0x1466A, 0x14676)
    calls = []

    def query(uc, address, size, data):
        assert machine.cpu.reg(0) == 6
        machine.write(machine.cpu.reg(1), b'\0')
        calls.append('query6')
        machine.cpu.return_call(0)

    def timing(uc, address, size, data):
        assert machine.cpu.reg(0) == (frame + 3) % 0x297000
        assert machine.cpu.reg(1) == 6 and machine.cpu.reg(2) == 0
        calls.append('timing6')
        machine.cpu.return_call(0)

    def register(uc, address, size, data):
        assert machine.cpu.reg(0) == 6
        assert machine.cpu.reg(1) == (frame + 3) % 0x297000
        calls.append('register6')
        machine.cpu.return_call(0)

    hooks = [machine._code_hook(query, 0x03CDB2FC),
             machine._code_hook(timing, 0x03CC0F1C),
             machine._code_hook(register, 0x03CDB0DC)]
    try:
        execute_original(machine, 0x03CD8CD8, 0x14676)
    finally:
        for hook in hooks:
            machine.uc.hook_del(hook)
    assert calls == ['query6', 'timing6', 'register6']


def run_native_action7(machine):
    """Execute the original dispatcher/table/feeder, with caller-owned state."""
    machine.w32(0x03098710, 0x03CDD7D4)
    machine.write(0x03093D96, b'\0')
    machine.write(0x03093998, b'\0')
    calls = []

    def feeder(uc, address, size, data):
        calls.append(address)

    hooks = [machine._code_hook(feeder, address)
             for address in (0x03CD8FAE, 0x03CD8FFE)]
    try:
        execute_original(machine, 0x03CD84FA)
    finally:
        for hook in hooks:
            machine.uc.hook_del(hook)
    assert calls == [0x03CD8FAE, 0x03CD8FFE]


def test_native_feeder_finishes_in_state8_without_rearming_action7(guarded):
    machine, guard = guarded
    stream_stop_request(machine, guard)
    action6 = machine.read(0x03093DA8, 8)
    run_native_action7(machine)
    assert machine.read(0x03093DA4, 2) == b'\1\0'
    assert machine.read(0x03098714, 2) == b'\1\10'
    assert machine.read(0x03093DA8, 8) == action6
    machine.cpu.branch(0x6023)
    before = machine.cpu.snapshot(), machine.read(0x03000000, 0x200000)
    assert guard(guard.STREAM_STOP)
    assert before == (machine.cpu.snapshot(), machine.read(0x03000000, 0x200000))


@pytest.mark.parametrize('frame', [0x3D1, 0x296FFE])
def test_original_state8_branch_produces_stop_and_rearms_native_action6(guarded, frame):
    machine, _ = guarded
    run_native_state8(machine, frame)
    assert machine.read(0x03098714, 2) == b'\1\10'
    assert machine.read(0x03098738, 1) == b'\0'
    assert machine.read(0x0309797E, 4) == b'\x25\2\2\0'
    assert machine.read(0x0309813C, 2) == b'\1\2'
    assert machine.u32(0x03098140) == 0x0309797E
    assert machine.read(0x03098144, 1) == b'\2'
    assert machine.read(0x030981A0, 1) == b'\1'
    assert machine.read(0x03098624, 1) == b'\1'
    assert machine.read(0x03093DA4, 2) == b'\1\1'
    assert machine.read(0x03093DA8, 1) == b'\6'
    assert machine.u32(0x03093DAC) == (frame + 3) % 0x297000
    assert machine.cpu.reg(13) == 0x03001000


@pytest.mark.parametrize('feeder_finished', [False, True])
def test_stop_transport_after_real_endpoint_ack_does_not_modify_guest_or_generate_rx(
        terminal_transfer, feeder_finished):
    machine, guard, _ = terminal_transfer
    mailbox = machine.dsp_mailbox
    finish_startup_playback(mailbox)
    read_word(machine, 0)
    read_word(machine, 1)
    acknowledge(machine)
    assert guard.sound_endpoint.acknowledgements == 1
    machine.frame_timer.read(machine.frame_timer.TIMER_STATUS, 2)
    run_native_state8(machine, 0x3D1)
    if feeder_finished:
        run_native_action7(machine)
        assert machine.read(0x03093DA4, 2) == b'\1\0'
    before_counts = mailbox.completed, mailbox.replies, mailbox.acknowledgements
    publish_native(machine, guard, guard.STREAM_STOP, guard.STREAM_CONTROL_SOURCES)
    before_guest = machine.cpu.snapshot(), machine.read(0x03000000, 0x200000)
    assert guard.stream_stop_consumed == 1
    mailbox.advance(1)
    assert mailbox.active == guard.STREAM_STOP and mailbox.stream_stop is None
    mailbox.advance(1)
    assert mailbox.stream_stop == 2 and mailbox.stream_stop_completions == 1
    assert mailbox.stream_control == 3 and mailbox.stream_control_completions == 1
    assert mailbox.stream_data_completions == 8
    assert mailbox.completed == before_counts[0] + 1
    assert (mailbox.replies, mailbox.acknowledgements) == before_counts[1:]
    assert mailbox.reply is None and mailbox.control == 0 and mailbox.active is None
    assert not machine.frame_timer.response_pending and machine.irq.pending == 0
    assert guard.stream_stop_inflight is None
    assert before_guest == (machine.cpu.snapshot(), machine.read(0x03000000, 0x200000))


def test_stop_retains_one_authorization_across_native_cleanup(guarded):
    machine, guard = guarded
    stream_stop_request(machine, guard)
    machine.dsp_mailbox.guard = guard
    publish_native(machine, guard, guard.STREAM_STOP, guard.STREAM_CONTROL_SOURCES)
    machine.write(0x03098714, bytes(0x30))
    machine.write(0x03094FA4, bytes(2))
    machine.write(0x0307EB6C, b'\0')
    machine.write(0x0309797E, bytes(4))
    machine.write(0x03093DA4, bytes(0x10))
    guard.transmitted_words.clear()
    machine.cpu.branch(0x03CD8E79)
    assert guard(guard.STREAM_STOP)
    with pytest.raises(Trap, match='already reserved'):
        guard.staged(guard.STREAM_STOP)
    machine.dsp_mailbox.advance(2)
    assert machine.dsp_mailbox.stream_stop_completions == 1
    stream_stop_request(machine, guard)
    with pytest.raises(Trap, match='first acknowledged startup completion'):
        guard(guard.STREAM_STOP)
    with pytest.raises(Trap, match='no reserved authorization'):
        guard.completed(guard.STREAM_STOP)


@pytest.mark.parametrize('mutation', ['source', 'word', 'missing', 'extra', 'pc', 'arm', 'irq'])
def test_stop_rejects_other_native_sources_or_publication_context(guarded, mutation):
    machine, guard = guarded
    stream_stop_request(machine, guard)
    if mutation == 'source': guard.transmitted_words[1] = (0x03097982, 2)
    elif mutation == 'word': guard.transmitted_words[1] = (0x03097980, 3)
    elif mutation == 'missing': del guard.transmitted_words[1]
    elif mutation == 'extra': guard.transmitted_words[2] = (0x03097982, 0)
    elif mutation == 'pc': machine.cpu.branch(0x6021)
    elif mutation == 'arm': machine.cpu.branch(0x6022)
    else: machine.uc.reg_write(UC_ARM_REG_CPSR, (machine.cpu.cpsr & ~31) | 0x12)
    with pytest.raises(Trap, match='exact native sources'):
        guard.staged(guard.STREAM_STOP)
    assert guard.stream_stop_consumed == 0


@pytest.mark.parametrize('field,value', [
    ('packets', 7), ('packets', 9), ('completions', 0), ('completions', 2),
    ('acknowledgements', 0), ('acknowledgements', 2), ('reply_pending', True),
])
def test_stop_requires_one_fully_acknowledged_endpoint_completion(guarded, field, value):
    machine, guard = guarded
    stream_stop_request(machine, guard)
    setattr(guard.sound_endpoint, field, value)
    with pytest.raises(Trap, match='first acknowledged startup completion'):
        guard.staged(guard.STREAM_STOP)
    assert guard.stream_stop_consumed == 0


@pytest.mark.parametrize('field,value', [
    ('stream_control', 2), ('stream_control_completions', 0),
    ('stream_data_completions', 7), ('stream_data_completions', 9),
    ('stream_stop_completions', 1),
])
def test_stop_requires_exact_prior_transport_history(guarded, field, value):
    machine, guard = guarded
    stream_stop_request(machine, guard)
    setattr(machine.dsp_mailbox, field, value)
    with pytest.raises(Trap, match='first acknowledged startup completion'):
        guard.staged(guard.STREAM_STOP)
    assert guard.stream_stop_consumed == 0


@pytest.mark.parametrize('address', [0x03094FA4, 0x03094FA5, 0x0307EB6C,
    0x03098714, 0x03098715, 0x0309872B, 0x03098733, 0x03098738,
    0x03093DA4, 0x03093DA5, 0x03093DA8, 0x03093DAC, 0x03093E50, 0x0309797E])
def test_stop_rejects_changed_live_native_state_clock_and_action(guarded, address):
    machine, guard = guarded
    stream_stop_request(machine, guard)
    # Action7 can legitimately be either pending or finished. A value outside
    # the native boolean domain remains rejected; all other checks are exact.
    value = 2 if address == 0x03093DA5 else machine.read(address, 1)[0] ^ 1
    machine.write(address, bytes((value,)))
    with pytest.raises(Trap, match='configuration, clock or action context differs'):
        guard(guard.STREAM_STOP)


@pytest.mark.parametrize('address', [0x64B4, 0x14670, 0x03CD89DC, 0x03CD8D08,
    0x03CD8DFE, 0x03CD8E08, 0x03CD8E20, 0x03CD8EB4, 0x03CD8538,
    0x03CDB2FC, 0x03CD8C38, 0x03CD84FA, 0x03CD8500, 0x03CD8FAE,
    0x03CD8FCC, 0x03CD8FFE, 0x03CDD7D4])
def test_stop_checks_native_code_before_staging_and_during_delay(guarded, address):
    machine, guard = guarded
    stream_stop_request(machine, guard)
    original = machine.read(address, 1)
    try:
        for reserved in (False, True):
            if reserved: guard.staged(guard.STREAM_STOP)
            machine.write(address, bytes((original[0] ^ 1,)))
            with pytest.raises(Trap, match='original code'):
                guard(guard.STREAM_STOP)
            machine.write(address, original)
    finally:
        machine.write(address, original)


@pytest.mark.parametrize('value', [0, 1, 4, 0xFFFF])
def test_stop_does_not_authorize_neighboring_control_values(guarded, value):
    machine, guard = guarded
    stream_stop_request(machine, guard)
    with pytest.raises(Trap, match='not modeled'):
        guard((0x0225, value))


def test_stop_matches_mailbox_constant_and_rejects_early_device_publish(guarded):
    machine, guard = guarded
    assert guard.STREAM_STOP == DspMailbox.STREAM_STOP
    machine.dsp_mailbox.guard = guard
    with pytest.raises(Trap, match='completed startup data sequence'):
        publish_native(machine, guard, guard.STREAM_STOP, guard.STREAM_CONTROL_SOURCES)
    assert machine.dsp_mailbox.stream_stop_completions == guard.stream_stop_consumed == 0
