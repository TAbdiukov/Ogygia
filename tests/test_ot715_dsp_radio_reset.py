"""Original template23/reset producer and one delayed, silent offline transfer."""
import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot715.dsp_mailbox import DspMailbox
from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from ot715.state import dispose
from test_ot715_dsp_guard import guarded  # noqa: F401
from test_ot715_dsp_mailbox import device, publish
from test_ot715_dsp_stream_guard import execute_original
from test_ot715_factory_resources import firmware  # noqa: F401


@pytest.fixture
def native_reset(guarded):
    machine, guard = guarded
    machine.dsp_mailbox.guard = guard
    machine._remap_low_ram()
    machine.write(0, machine.firmware.data[0x507188:0x567188])
    machine.write(0x03093E00, b'\1')  # Native queue selection, isolated empty ring.
    machine.write(0x0309813C, bytes(0x88))
    machine.write(0x03093996, b'\1')
    machine.write(0x03093998, b'\1')
    # Original initializer creates the0134 word; CB9646 clears the two flags,
    # calls low13A06 via the original ROM/ARM/Thumb thunk, unregisters channels,
    # and installs its native callback. Stop before the following frame work.
    execute_original(machine, 0x1433E, 0x14348)
    assert machine.read(guard.RADIO_RESET_SOURCE, 2) == b'\x34\1'
    execute_original(machine, 0x03CB9646, 0x03CB965C)
    assert machine.read(0x03093996, 1) == machine.read(0x03093998, 1) == b'\0'
    assert machine.u32(0x03093968) == 0x03CB9481
    assert machine.read(0x03098624, 1) == b'\1'
    assert machine.read(0x0309813C, 2) == b'\1\1'
    assert machine.u32(0x03098140) == guard.RADIO_RESET_SOURCE
    assert machine.read(0x03098144, 1) == b'\1'
    mailbox = machine.dsp_mailbox
    mailbox.resource_setup = mailbox.RESOURCE_SETUP[1:]
    mailbox.selector = 6
    mailbox.sound_cleanup_completions = 1
    return machine, guard


def stage(machine, guard, source=None):
    source = guard.RADIO_RESET_SOURCE if source is None else source
    mailbox = machine.dsp_mailbox
    machine.cpu.branch(0x03C39137)
    machine.cpu.set_reg(1, source + 2)
    mailbox.write(mailbox.WINDOW, 2, 0x0134)
    machine.cpu.branch(0x6023)
    mailbox.write(mailbox.HEADER, 2, 0x100 | mailbox.sequence)


def strobe(machine):
    machine.cpu.branch(0x63C3)
    machine.dsp_mailbox.write(DspMailbox.CONTROL, 2, 0x101)


def test_native_reset_queues_exact_template_and_only_completes_silent_transport(native_reset):
    machine, guard = native_reset
    mailbox = machine.dsp_mailbox
    assert guard.RADIO_RESET == mailbox.RADIO_RESET
    stage(machine, guard)
    assert guard.radio_reset_inflight == guard.RADIO_RESET
    mailbox.advance(10)
    assert mailbox.radio_reset_completions == 0
    strobe(machine)
    before = machine.cpu.snapshot(), machine.read(0x03000000, 0x200000)
    mailbox.advance(1)
    assert mailbox.radio_reset_completions == 0
    mailbox.advance(1)
    assert mailbox.radio_reset_completions == mailbox.completed == 1
    assert mailbox.reply is None and mailbox.replies == mailbox.acknowledgements == 0
    assert mailbox.control == 0 and not machine.frame_timer.response_pending
    assert machine.irq.pending == 0 and guard.radio_reset_inflight is None
    assert guard.radio_reset_consumed == 1
    assert before == (machine.cpu.snapshot(), machine.read(0x03000000, 0x200000))
    with pytest.raises(Trap, match='first native post-startup'):
        stage(machine, guard)


def test_reserved_reset_survives_native_flags_template_and_callback_reuse(native_reset):
    machine, guard = native_reset
    stage(machine, guard)
    machine.write(0x03093996, b'\1')
    machine.w32(0x03093968, 0)
    machine.write(guard.RADIO_RESET_SOURCE, bytes(2))
    guard.transmitted_words.clear()
    with pytest.raises(Trap, match='already reserved'):
        guard.staged(guard.RADIO_RESET)
    strobe(machine)
    machine.dsp_mailbox.advance(2)
    assert machine.dsp_mailbox.radio_reset_completions == 1


@pytest.mark.parametrize('address', [0x131BC, 0x1343C, 0x13A0E, 0x13CF8,
    0x142EA, 0x14342, 0x145F8, 0x2F854, 0x03CB9652, 0x03CB965A,
    0x03CB99B0, 0x03CDB428, 0x03CC1978, 0x03CC1A7C, 0x03C39136])
def test_reset_rejects_changed_native_producer_template_channel_release_or_sender(native_reset, address):
    machine, guard = native_reset
    original = machine.read(address, 1)
    machine.write(address, bytes((original[0] ^ 1,)))
    try:
        with pytest.raises(Trap, match='original code changed'):
            stage(machine, guard)
        assert guard.radio_reset_inflight is None
    finally:
        machine.write(address, original)


@pytest.mark.parametrize('address,value', [(0x03093996, b'\1'),
    (0x03093998, b'\1'), (0x03093968, bytes(4)), (0x03098624, b'\0'),
    (0x03097760, bytes(2))])
def test_reset_rejects_changed_original_native_state(native_reset, address, value):
    machine, guard = native_reset
    machine.write(address, value)
    with pytest.raises(Trap, match='radio reset lacks'):
        stage(machine, guard)
    assert guard.radio_reset_inflight is None


@pytest.mark.parametrize('mutation', ['source', 'extra', 'arm', 'irq', 'pc'])
def test_reset_rejects_other_template_or_native_publication_context(native_reset, mutation):
    machine, guard = native_reset
    machine.cpu.branch(0x6023)
    guard.transmitted_words = {0: (guard.RADIO_RESET_SOURCE, 0x0134)}
    if mutation == 'source':
        guard.transmitted_words[0] = (guard.RADIO_RESET_SOURCE + 2, 0x0134)
    elif mutation == 'extra':
        guard.transmitted_words[1] = (guard.RADIO_RESET_SOURCE + 2, 0)
    elif mutation == 'arm':
        machine.cpu.branch(0x6022)
    elif mutation == 'irq':
        machine.uc.reg_write(UC_ARM_REG_CPSR, (machine.cpu.cpsr & ~31) | 0x12)
    else:
        machine.cpu.branch(0x6021)
    with pytest.raises(Trap, match='exact original template source'):
        guard(guard.RADIO_RESET)


@pytest.mark.parametrize('setup,selector,cleanup', [(None, 6, 1),
    (DspMailbox.RESOURCE_SETUP[1:], None, 1),
    (DspMailbox.RESOURCE_SETUP[1:], 6, 0)])
def test_device_reset_requires_completed_native_startup(setup, selector, cleanup):
    mailbox = device()
    mailbox.resource_setup, mailbox.selector = setup, selector
    mailbox.sound_cleanup_completions = cleanup
    with pytest.raises(Trap, match='first native post-startup'):
        publish(mailbox, mailbox.RADIO_RESET)
    assert mailbox.radio_reset_completions == mailbox.published == 0


def test_native_reset_inflight_state_keeps_deadline_and_one_authorization(native_reset, tmp_path):
    machine, guard = native_reset
    stage(machine, guard)
    strobe(machine)
    machine.dsp_mailbox.advance(1)
    path = tmp_path / 'radio-reset.ppst'
    save_state(machine, path)
    restored = load_state(machine, path)
    try:
        restored_guard = restored.dsp_mailbox.guard
        assert restored_guard.radio_reset_inflight == guard.RADIO_RESET
        assert restored_guard.radio_reset_consumed == 1
        assert restored.dsp_mailbox.due - restored.dsp_mailbox.ticks == 1
        restored.dsp_mailbox.advance(1)
        assert restored.dsp_mailbox.radio_reset_completions == 1
        assert restored.dsp_mailbox.reply is None and restored_guard.radio_reset_inflight is None
    finally:
        dispose(restored)
