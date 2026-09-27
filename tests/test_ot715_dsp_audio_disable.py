"""Native bit15 clear and bounded, delayed silent DSP configuration."""
import pytest

from ot715.dsp_mailbox import DspMailbox
from phoneemu.errors import Trap
from test_ot715_dsp_guard import guarded  # noqa: F401
from test_ot715_dsp_mailbox import device, publish
from test_ot715_dsp_stream_guard import execute_original
from test_ot715_factory_resources import firmware  # noqa: F401


SLOT = 0x0307ECEE


@pytest.fixture
def native_disable(guarded):
    machine, guard = guarded
    machine.dsp_mailbox.guard = guard
    machine._remap_low_ram()
    machine.write(0, machine.firmware.data[0x507188:0x567188])
    machine.dsp_mailbox.selector = 6
    machine.dsp_mailbox.audio_setup = (0x8000, 0)
    machine.write(0x0307EB97, b'\x04\x1a')
    machine.write(0x0307EBF8, b'\0\x80\0\0')
    # Isolate an empty native ring at the observed write position. The original
    # clear, producer, interworking and queue copy create all six packet bytes.
    machine.write(0x0307EF90, bytes(16))
    machine.w32(0x0307EF98, SLOT)
    machine.w32(0x0307EF94, SLOT + 16)
    machine.cpu.set_reg(7, 0x0307EB84)
    machine.cpu.set_reg(6, 0x0307EB9C)
    execute_original(machine, 0x03C05580, 0x03C05596)
    assert machine.cpu.reg(0) == 0
    assert machine.read(0x0307EBF8, 4) == bytes(4)
    assert machine.read(SLOT, 6) == b'\x5e\x03\0\0\0\0'
    return machine, guard


def stage(machine, guard, source=SLOT):
    mailbox = machine.dsp_mailbox
    for index, value in enumerate(guard.AUDIO_DISABLE):
        machine.cpu.branch(0x03C39137)
        machine.cpu.set_reg(1, source + index * 2 + 2)
        mailbox.write(mailbox.WINDOW + index * 4, 2, value)
    machine.cpu.branch(0x6023)
    mailbox.write(mailbox.HEADER, 2, 0x300 | mailbox.sequence)


def strobe(machine):
    machine.cpu.branch(0x63C3)
    machine.dsp_mailbox.write(DspMailbox.CONTROL, 2, 0x101)


def test_original_disable_producer_and_original_independent_timer_arguments(native_disable):
    machine, _ = native_disable
    # Continue the unchanged caller only to the timer wrapper's entry.
    execute_original(machine, 0x03C05596, 0x03C02CE0)
    assert tuple(machine.cpu.reg(i) for i in range(4)) == (0x0307EB9C, 0x1922, 3, 1)
    assert machine.u32(machine.cpu.reg(13)) == 0
    assert machine.dsp_mailbox.published == 0


def test_exact_native_zero_configuration_is_delayed_and_has_no_reply_or_guest_mutation(native_disable):
    machine, guard = native_disable
    mailbox = machine.dsp_mailbox
    assert guard.AUDIO_DISABLE == mailbox.AUDIO_DISABLE
    stage(machine, guard)
    assert guard.audio_disable_inflight == guard.AUDIO_DISABLE
    mailbox.advance(10)
    assert mailbox.audio_setup == (0x8000, 0)
    strobe(machine)
    before = machine.cpu.snapshot(), machine.read(0x03000000, 0x200000)
    mailbox.advance(1)
    assert mailbox.audio_setup == (0x8000, 0)
    mailbox.advance(1)
    assert mailbox.audio_setup == (0, 0) and mailbox.completed == 1
    assert mailbox.reply is None and mailbox.replies == mailbox.acknowledgements == 0
    assert mailbox.control == 0 and not machine.frame_timer.response_pending
    assert machine.irq.pending == 0 and guard.audio_disable_inflight is None
    assert before == (machine.cpu.snapshot(), machine.read(0x03000000, 0x200000))
    with pytest.raises(Trap, match='completed native 8000'):
        stage(machine, guard)


def test_reserved_disable_survives_native_state_and_queue_reuse(native_disable):
    machine, guard = native_disable
    stage(machine, guard)
    machine.write(0x0307EB97, b'\0\0')
    machine.write(0x0307EBF8, b'\0\x83\0\0')
    machine.write(SLOT, bytes(6))
    guard.transmitted_words.clear()
    with pytest.raises(Trap, match='already reserved'):
        guard.staged(guard.AUDIO_DISABLE)
    strobe(machine)
    machine.dsp_mailbox.advance(2)
    assert machine.dsp_mailbox.audio_setup == (0, 0)


@pytest.mark.parametrize('address', [0x03C05580, 0x03C0558A, 0x03C05592,
    0x03C055A4, 0x03C056F4, 0x03C464D8, 0x03C46938, 0x03C413D0, 0x57C2])
def test_disable_rejects_changed_original_branch_producer_queue_timer_or_literals(native_disable, address):
    machine, guard = native_disable
    original = machine.read(address, 1)
    machine.write(address, bytes((original[0] ^ 1,)))
    try:
        with pytest.raises(Trap, match='original code changed'):
            stage(machine, guard)
        assert guard.audio_disable_inflight is None
        assert machine.dsp_mailbox.active is None
    finally:
        machine.write(address, original)


@pytest.mark.parametrize('address,value', [(0x0307EB97, 3), (0x0307EB98, 11),
    (0x0307EBF8, 1), (0x0307EBFA, 1), (SLOT, 0)])
def test_disable_rejects_changed_native_state_config_or_source(native_disable, address, value):
    machine, guard = native_disable
    machine.write(address, bytes((value,)))
    with pytest.raises(Trap, match='audio disable'):
        stage(machine, guard)
    assert guard.audio_disable_inflight is None


@pytest.mark.parametrize('source', [SLOT + 1, 0x0307EC96, 0x0307EF8C, 0x03090000])
def test_disable_rejects_unaligned_or_out_of_ring_sources(native_disable, source):
    machine, guard = native_disable
    with pytest.raises(Trap, match='original native queue sources'):
        stage(machine, guard, source)


@pytest.mark.parametrize('selector,setting', [(None, None), (6, None),
    (None, (0x8000, 0)), (6, (0x8300, 0)), (6, (0, 0))])
def test_device_disable_requires_completed_selector_and_previous_exact_configuration(selector, setting):
    mailbox = device()
    mailbox.selector, mailbox.audio_setup = selector, setting
    with pytest.raises(Trap, match='completed native 8000'):
        publish(mailbox, mailbox.AUDIO_DISABLE)
    assert mailbox.published == mailbox.completed == 0
