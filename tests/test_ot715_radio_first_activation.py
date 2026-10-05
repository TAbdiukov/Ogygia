"""Original radio activation need not await the independent audio task."""
import pytest

from ot715.state import dispose
from phoneemu.cpu import CPUModel, ResetState
from phoneemu.errors import Trap
from phoneemu.machine import CoreMachine
from phoneemu.memory import MemoryRegion
from phoneemu.savestates import load_state, save_state
from test_ot715_dsp_guard import activation_request, guarded  # noqa: F401
from test_ot715_factory_resources import firmware  # noqa: F401


def radio_first(machine, guard):
    """Captured pre-header state; the native branch has a separate execution test."""
    mailbox = machine.dsp_mailbox
    mailbox.guard = guard
    mailbox.resource_setup = mailbox.RESOURCE_SETUP[1:]
    mailbox.selector = 6
    activation_request(machine, guard)
    for address, value in ((0x0307EB97, b'\x04\x1a'), (0x0307EBF8, bytes(4)),
                           (0x03094FA4, b'\0\1'), (0x03094F9A, b'\1'),
                           (0x03093996, b'\1'), (0x03098714, bytes(2))):
        machine.write(address, value)
    # Reproduce sparse stores with the actual original source provenance;
    # do not grant a generic component guard the new ordering.
    machine.cpu.branch(0x03C39137)
    for index, (source, word) in enumerate(zip(guard.ACTIVATION_SOURCES, guard.ACTIVATION_BATCH)):
        machine.cpu.set_reg(1, source + 2)
        mailbox.write(mailbox.WINDOW + 4*index, 2, word)
    machine.cpu.branch(0x6023)
    return mailbox


def header(machine, mailbox):
    machine.cpu.branch(0x6023)
    mailbox.write(mailbox.HEADER, 2, len(mailbox.ACTIVATION_BATCH) << 8 | mailbox.sequence)


def test_radio_first_activation_preserves_delayed_transport_without_audio_success(guarded):
    machine, guard = guarded
    mailbox = radio_first(machine, guard)
    header(machine, mailbox)
    assert guard.activation_inflight == (mailbox.ACTIVATION_BATCH, 1)
    assert mailbox.audio_setup is None and mailbox.sound_parameter is None
    assert not mailbox.activation_completions and not mailbox.reply
    with pytest.raises(Trap, match='already reserved'):
        guard.staged(mailbox.ACTIVATION_BATCH)
    machine.cpu.branch(0x63C3)
    mailbox.write(mailbox.CONTROL, 2, 0x103)
    mailbox.advance(1)
    assert mailbox.active == mailbox.ACTIVATION_BATCH and not mailbox.activation_completions
    mailbox.advance(1)
    assert mailbox.activation_completions == 1 and mailbox.activation_batch == mailbox.ACTIVATION_BATCH
    assert mailbox.audio_setup is None and mailbox.sound_parameter is None
    assert mailbox.reply is None and not machine.frame_timer.response_pending
    assert guard.activation_consumed == 1 and guard.activation_inflight is None
    activation_request(machine, guard)
    with pytest.raises(Trap, match='unused native factory-block completion'):
        guard.staged(mailbox.ACTIVATION_BATCH)


@pytest.mark.parametrize('mutation', [
    'resource', 'selector', 'partial-audio', 'partial-sound', 'audio-state',
    'audio-mode', 'audio-config', 'audio-clock', 'references', 'awake',
    'radio-mode', 'stream-state', 'stream-history', 'prior-activation',
])
def test_radio_first_order_rejects_incomplete_mutated_or_partially_configured_state(guarded, mutation):
    machine, guard = guarded
    mailbox = radio_first(machine, guard)
    if mutation == 'resource':
        mailbox.resource_setup = None
    elif mutation == 'selector':
        mailbox.selector = None
    elif mutation == 'partial-audio':
        mailbox.audio_setup = (0x8300, 0)
    elif mutation == 'partial-sound':
        mailbox.sound_parameter = 0xE100
    elif mutation == 'stream-history':
        mailbox.boot_stream_completions = 1
    elif mutation == 'prior-activation':
        mailbox.activation_completions = 1
    else:
        address = {'audio-state': 0x0307EB97, 'audio-mode': 0x0307EB98,
                   'audio-config': 0x0307EBF8, 'audio-clock': 0x03094FA4,
                   'references': 0x0307EB6C, 'awake': 0x03094F9A,
                   'radio-mode': 0x03093996, 'stream-state': 0x03098714}[mutation]
        original = machine.read(address, 1)[0]
        machine.write(address, bytes((original ^ 1,)))
    before = mailbox.snapshot()
    with pytest.raises(Trap, match='completed native setup sequence'):
        header(machine, mailbox)
    assert mailbox.snapshot() == before
    assert not guard.activation_consumed and guard.activation_inflight is None


@pytest.mark.parametrize('address', [0xCD34, 0x03C02FB0, 0x03C464D8])
def test_radio_first_addition_requires_original_radio_branch_and_audio_code(guarded, address):
    machine, guard = guarded
    mailbox = radio_first(machine, guard)
    original = machine.read(address, 1)
    machine.write(address, bytes((original[0] ^ 1,)))
    try:
        with pytest.raises(Trap, match='unconfigured activation original'):
            header(machine, mailbox)
        assert not guard.activation_consumed and guard.activation_inflight is None
    finally:
        machine.write(address, original)


def test_reserved_radio_first_activation_survives_audio_progress_and_archive(guarded, tmp_path):
    machine, guard = guarded
    mailbox = radio_first(machine, guard)
    header(machine, mailbox)
    machine.cpu.branch(0x63C3)
    mailbox.write(mailbox.CONTROL, 2, 0x103)
    mailbox.advance(1)
    # Native ARM work may progress in parallel after the request was copied.
    machine.write(0x0307EBF8, b'\0\x83\0\0')
    machine.write(0x0307EB97, b'\x01\x02')
    path = tmp_path / 'radio-before-audio-inflight.ppst'
    save_state(machine, path)
    clone = load_state(machine, path)
    try:
        restored = clone.dsp_mailbox
        assert restored.due-restored.ticks == 1
        assert restored.guard.activation_inflight == (restored.ACTIVATION_BATCH, 1)
        restored.advance(1)
        assert restored.activation_completions == 1 and restored.active is None
        assert restored.audio_setup is None and restored.sound_parameter is None
        assert restored.reply is None and not clone.frame_timer.response_pending
    finally:
        dispose(clone)


@pytest.mark.parametrize('audio_state', [bytes(4), b'\0\x83\0\0'])
def test_original_radio_branch_calls_wake_and_factory_producer_without_audio_gate(firmware, audio_state):
    from unicorn import UC_HOOK_CODE

    raw = firmware.read_bytes()
    machine = CoreMachine(CPUModel('TI925T'), reset_state=ResetState(cpsr=0xD3),
                          native_hooks='python')
    machine.memory.map(MemoryRegion(0xC000, 0x2000, 'original radio dispatcher', 'rx'))
    machine.write(0xC000, raw[0x507188+0xC000:0x507188+0xE000])
    machine.memory.map(MemoryRegion(0x13000, 0x2000, 'isolated producer entries', 'rx'))
    machine.memory.map(MemoryRegion(0x03000000, 0x100000, 'original radio globals', 'rw', 0))
    machine.memory.map(MemoryRegion(0x00100000, 0x1000, 'fixture caller', 'rx'))
    machine.write(0x03093996, b'\1')
    machine.write(0x03094F9E, b'\1')
    machine.write(0x0309861E, b'\1')
    machine.write(0x0307EBF8, audio_state)
    calls = []
    def producer(uc, address, size, data):
        calls.append(address)
        machine.cpu.return_call(0)
    def returned(uc, address, size, data):
        machine.pending = ('stop', 'original radio branch returned')
        uc.emu_stop()
    for entry in (0x14122, 0x1379C):
        machine.uc.hook_add(UC_HOOK_CODE, producer, begin=entry, end=entry)
    machine.uc.hook_add(UC_HOOK_CODE, returned, begin=0x00100000, end=0x00100000)
    machine.cpu.set_reg(13, 0x030FFFF0)
    machine.cpu.set_reg(14, 0x00100001)
    machine.cpu.branch(0xCCBB)
    assert machine.run(1, quantum=100) == 'original radio branch returned'
    assert calls == [0x14122, 0x1379C]
    assert machine.read(0x03094F9E, 1) == machine.read(0x0309861E, 1) == b'\0'
    assert machine.read(0x0307EBF8, 4) == audio_state
    assert machine.read(0xCCBA, 0x82) == raw[0x507188+0xCCBA:0x507188+0xCD3C]
