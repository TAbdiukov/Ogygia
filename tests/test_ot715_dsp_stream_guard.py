"""Exact first post-activation batch authorization; no claim of DSP/RF behavior."""
from fractions import Fraction

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot715.dsp_guard import DspMailboxGuard
from ot715.dsp_mailbox import DspMailbox
from phoneemu.errors import Trap
from test_ot715_dsp_guard import guarded, boot_stream_request  # noqa: F401
from test_ot715_factory_resources import firmware  # noqa: F401


def execute_original(machine, entry, stop=0x142BC):
    """Stop before an unchanged instruction address; no synthetic return stub."""
    machine.cpu.set_reg(13, 0x03001000)
    machine.cpu.set_reg(14, stop | 1)
    machine.cpu.branch(entry | 1)

    def reached(uc, address, size, data):
        machine.pending = ('stop', 'original stream producer finished')
        uc.emu_stop()

    hook = machine._code_hook(reached, stop)
    try:
        # Isolated copied-code calls retain their original work allowance in
        # one device phase, regardless of the full-phone compatibility rate.
        # Preserve the real selector multiplier and unchanged native endpoint.
        quantum = Fraction(512) / Fraction(machine.profile.cpu_work_scale)
        assert quantum.denominator == 1 and machine.profile.cpu_slice_divisor == 1
        assert machine.run(1, quantum=quantum.numerator) == 'original stream producer finished'
    finally:
        machine.uc.hook_del(hook)


def test_original_template_initializers_and_both_producers_build_observed_batch(guarded):
    machine, _ = guarded
    machine.write(0x03093E00, b'\1')  # Isolated native queue selection.
    machine.write(0x0309813C, b'\0' * 0x68)  # Isolated empty queue/producer index.
    machine.write(0x0309872C, bytes.fromhex('58140000ffff0000'))
    # Execute original initializer interval, including its three native calls.
    execute_original(machine, 0x146E2, 0x1471A)
    assert machine.read(0x03093FA4, 6) == bytes.fromhex('37040100ba1c')
    assert machine.read(0x030979EE, 2) == bytes.fromhex('f504')
    machine.cpu.set_reg(0, 0)
    execute_original(machine, 0x14298)
    execute_original(machine, 0x03CD8B3E)
    assert machine.read(0x03093FA4, 8) == bytes.fromhex('37040100ba1c0000')
    assert machine.read(0x030979EE, 8) == bytes.fromhex('f50458140000ff00')
    assert machine.read(0x0309813C, 2) == b'\2\10'  # Two commands, eight words.
    assert machine.u32(0x03098140) == 0x03093FA4
    assert machine.read(0x03098144, 1) == b'\4'
    assert machine.u32(0x03098148) == 0x030979EE
    assert machine.read(0x0309814C, 1) == b'\4'
    assert machine.read(0x030981A0, 1) == b'\2'
    assert machine.read(0x03098624, 1) == b'\1'


def test_batch_matches_device_and_each_original_source(guarded):
    machine, guard = guarded
    boot_stream_request(machine, guard)
    assert guard.BOOT_STREAM_BATCH == DspMailbox.BOOT_STREAM_BATCH
    assert guard.transmitted_words == {
        i: (source, word) for i, (source, word) in
        enumerate(zip(guard.BOOT_STREAM_SOURCES, guard.BOOT_STREAM_BATCH))}
    before = machine.cpu.snapshot(), machine.read(0x03000000, 0x200000), machine.devices.snapshot()
    assert guard(guard.BOOT_STREAM_BATCH)
    assert (machine.cpu.snapshot(), machine.read(0x03000000, 0x200000), machine.devices.snapshot()) == before


@pytest.mark.parametrize('index', range(8))
@pytest.mark.parametrize('mutation', ['source', 'word', 'missing'])
def test_rejects_changed_observed_source_or_word(guarded, index, mutation):
    machine, guard = guarded
    boot_stream_request(machine, guard)
    source, value = guard.transmitted_words[index]
    if mutation == 'missing':
        del guard.transmitted_words[index]
    else:
        guard.transmitted_words[index] = (source + (2 if mutation == 'source' else 0),
                                           value ^ (1 if mutation == 'word' else 0))
    with pytest.raises(Trap, match='exact native batch sources'):
        guard(guard.BOOT_STREAM_BATCH)


@pytest.mark.parametrize('mutation', ['extra', 'arm', 'irq', 'pc'])
def test_rejects_other_publication_context(guarded, mutation):
    machine, guard = guarded
    boot_stream_request(machine, guard)
    if mutation == 'extra':
        guard.transmitted_words[8] = (0x030979F6, 0)
    elif mutation == 'arm':
        machine.cpu.branch(0x6022)
    elif mutation == 'irq':
        machine.uc.reg_write(UC_ARM_REG_CPSR, (machine.cpu.cpsr & ~31) | 0x12)
    else:
        machine.cpu.branch(0x6021)
    with pytest.raises(Trap, match='exact native batch sources'):
        guard(guard.BOOT_STREAM_BATCH)


@pytest.mark.parametrize('address', [0x64B4, 0x131BC, 0x1343C, 0x1421A, 0x14298,
                                   0x142EA, 0x145F0, 0x145F8, 0x146EA, 0x1470C, 0x149F4,
                                   0x03CD8B4C, 0x03CD8C80, 0x03CD8D0C,
                                   0x03CD8538, 0x03CD8614, 0x03CDB10C])
def test_rejects_changed_producer_literal_or_native_action_code(guarded, address):
    machine, guard = guarded
    boot_stream_request(machine, guard)
    original = machine.read(address, 1)
    machine.write(address, bytes((original[0] ^ 1,)))
    try:
        with pytest.raises(Trap, match='original code changed'):
            guard(guard.BOOT_STREAM_BATCH)
    finally:
        machine.write(address, original)


@pytest.mark.parametrize('address', [0x03094FA4, 0x03094FA5, 0x0307EB6C,
                                   0x03098714, 0x03098715, 0x0309872B,
                                   0x0309872C, 0x03098730, 0x03098731,
                                   0x03098732, 0x03098733, 0x03098734,
                                   0x03093DA4, 0x03093DA8, 0x03093DAC,
                                   0x03093E50, 0x03093FA4, 0x030979EE])
def test_rejects_changed_native_configuration_or_scheduled_action(guarded, address):
    machine, guard = guarded
    boot_stream_request(machine, guard)
    original = machine.read(address, 1)
    machine.write(address, bytes((original[0] ^ 1,)))
    with pytest.raises(Trap, match='configuration, clock or action context differs'):
        guard(guard.BOOT_STREAM_BATCH)


@pytest.mark.parametrize('mutation', ['no-activation', 'extra-activation', 'changed-activation',
                                     'stream-completed', 'no-config-omission', 'no-template-omission'])
def test_rejects_missing_or_repeated_prerequisite(guarded, mutation):
    machine, guard = guarded
    boot_stream_request(machine, guard)
    if mutation == 'no-activation':
        machine.dsp_mailbox.activation_completions = 0
    elif mutation == 'extra-activation':
        machine.dsp_mailbox.activation_completions = 2
    elif mutation == 'changed-activation':
        machine.dsp_mailbox.activation_batch = None
    elif mutation == 'stream-completed':
        machine.dsp_mailbox.boot_stream_completions = 1
    elif mutation == 'no-config-omission':
        machine.offline_dsp_sleep.config_omissions = 0
    else:
        machine.offline_dsp_sleep.template_omissions = 0
    with pytest.raises(Trap, match='first post-activation offline continuation'):
        guard(guard.BOOT_STREAM_BATCH)


def test_one_authorization_survives_native_progress_but_cannot_replay(guarded):
    machine, guard = guarded
    boot_stream_request(machine, guard)
    packet = guard.BOOT_STREAM_BATCH
    guard.staged(packet)
    assert guard.boot_stream_consumed == 1
    machine.cpu.branch(0x03CD8D61)
    machine.write(0x03093FA4, b'\0' * 8)
    machine.write(0x030979EE, b'\0' * 8)
    machine.write(0x03098715, b'\3')
    machine.w32(0x03093DAC, 0)
    machine.write(0x03094FA4, b'\0\0')
    guard.transmitted_words.clear()
    assert guard(packet)
    with pytest.raises(Trap, match='already reserved'):
        guard.staged(packet)
    guard.completed(packet)
    assert guard.boot_stream_inflight is None
    boot_stream_request(machine, guard)
    with pytest.raises(Trap, match='first post-activation offline continuation'):
        guard(packet)
    with pytest.raises(Trap, match='no reserved authorization'):
        guard.completed(packet)


def test_pending_authorization_still_checks_original_code(guarded):
    machine, guard = guarded
    boot_stream_request(machine, guard)
    guard.staged(guard.BOOT_STREAM_BATCH)
    original = machine.read(0x14298, 1)
    machine.write(0x14298, bytes((original[0] ^ 1,)))
    try:
        with pytest.raises(Trap, match='original code changed'):
            guard(guard.BOOT_STREAM_BATCH)
    finally:
        machine.write(0x14298, original)
    assert guard(guard.BOOT_STREAM_BATCH)
    guard.completed(guard.BOOT_STREAM_BATCH)


@pytest.mark.parametrize('packet', [DspMailboxGuard.BOOT_STREAM_BATCH[:4],
                                  DspMailboxGuard.BOOT_STREAM_BATCH[4:],
                                  DspMailboxGuard.BOOT_STREAM_BATCH[:-1] + (0xFE,)])
def test_batch_does_not_authorize_other_stream_commands(guarded, packet):
    machine, guard = guarded
    boot_stream_request(machine, guard)
    with pytest.raises(Trap, match='not modeled'):
        guard(packet)
