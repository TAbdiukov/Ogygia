"""Native1919 key-tone cleanup remains separate from startup queue tokens."""
import pytest

from phoneemu.errors import Trap
from test_ot715_dsp_guard import guarded  # noqa: F401
from test_ot715_factory_resources import firmware  # noqa: F401
from test_ot715_sound_cleanup import STACK, MESSAGE, SLOT, prepare_cleanup
from test_ot715_key_sound_stream import action, publish, source_words


@pytest.fixture
def key_cleanup(guarded):
    machine, guard = guarded
    machine._remap_low_ram()
    machine.write(0, machine.firmware.data[0x507188:0x567188])
    prepare_cleanup(machine, guard)
    startup = machine.factory_fallback.sound_cleanup
    startup.requests = startup.enqueued = startup.reserved = startup.completions = 1
    model = guard.key_sound_stream
    model.starts = model.controls = model.data_frames = model.replies = 1
    model.acknowledgements = model.stops = 1
    model.phase, model.request_id = 'stopped', 1
    machine.write(0x03098733, b'\1')
    machine.write(MESSAGE + 16, b'\1')
    machine.write(0x0307EBA7, b'\2')
    return machine, guard, startup, model.cleanup


def native_enqueue(machine, request_id, *, full=False, wrap=False):
    machine.write(MESSAGE + 16, bytes((request_id,)))
    machine.write(0x0307EBA7, bytes((request_id,)))
    machine.write(0x0307EF90, bytes(16))
    machine.w32(0x0307EF98, 0x0307EF8C if wrap else SLOT)
    machine.w32(0x0307EF94, SLOT + (4 if full else 8))
    machine.cpu.branch(0x03C0468F)
    def returned(uc, address, size, data):
        machine.pending = ('stop', 'original key cleanup enqueue returned')
        uc.emu_stop()
    hook = machine._code_hook(returned, 0x03C046A8)
    try:
        assert machine.run(1, quantum=3000) == 'original key cleanup enqueue returned'
    finally:
        machine.uc.hook_del(hook)


@pytest.mark.parametrize('request_id', [0, 1, 2, 255])
@pytest.mark.parametrize('full,wrap', [(False, False), (True, False), (False, True)])
def test_original_matching_id_increment_and_successful_queue_copy(key_cleanup, request_id, full, wrap):
    machine, guard, startup, cleanup = key_cleanup
    guard.key_sound_stream.request_id = request_id
    native_enqueue(machine, request_id, full=full, wrap=wrap)
    assert machine.read(0x0307EBA7, 1)[0] == (request_id + 1) & 255
    assert cleanup.requests == 1 and cleanup.candidate is None
    assert cleanup.enqueued == (0 if full else 1)
    assert cleanup.queued == ([] if full else [cleanup.QUEUE_BASE if wrap else SLOT])
    assert startup.requests == startup.enqueued == startup.reserved == startup.completions == 1
    assert startup.candidate is None and startup.queued == []


@pytest.mark.parametrize('cleanup_first', [False, True])
def test_cleanup_and_release_can_complete_in_either_native_order(key_cleanup, cleanup_first):
    machine, guard, startup, cleanup = key_cleanup
    model, mailbox = guard.key_sound_stream, machine.dsp_mailbox
    native_enqueue(machine, 1)
    machine.write(0x0307EBF8, bytes.fromhex('00830000'))
    packets = [model.CLEANUP, model.RELEASE] if cleanup_first else [model.RELEASE, model.CLEANUP]
    for index, packet in enumerate(packets):
        if packet == model.RELEASE:
            action(machine, 0, 6, 0, released=True)
            machine.write(0x0309870C, bytes(8))
            sources = model.RELEASE_SOURCES
        else:
            sources = tuple(SLOT + 2 * i for i in range(5))
        publish(machine, guard, packet, sources)
        mailbox.advance(2)
        assert (model.phase == 'idle') == (index == 1)
    assert model.releases == cleanup.completions == 1
    assert startup.completions == 1 and mailbox.sound_cleanup_completions == 0
    assert mailbox.sound_parameter == 0xE0E7 and mailbox.audio_setup == (0x8300, 0)
    assert model.inflight is None and cleanup.inflight is None


@pytest.mark.parametrize('mutation', ['unacked', 'unstopped', 'repeated', 'id', 'increment', 'event', 'mode'])
def test_unverified_key_completion_does_not_create_a_queue_token(key_cleanup, mutation):
    machine, guard, startup, cleanup = key_cleanup
    model = guard.key_sound_stream
    if mutation == 'unacked': model.acknowledgements = 0
    elif mutation == 'unstopped': model.stops = 0
    elif mutation == 'repeated': cleanup.generation = 1
    elif mutation == 'id': machine.write(MESSAGE + 16, b'\0')
    elif mutation == 'increment': machine.write(0x0307EBA7, b'\1')
    elif mutation == 'event': machine.write(MESSAGE + 12, b'\x18\x19')
    else: machine.write(0x0307EB98, b'\x0a')
    with pytest.raises(Trap, match='sound cleanup'):
        startup.parameter(None, startup.ENTRY, 2, None)
    assert cleanup.requests == cleanup.enqueued == 0
    assert startup.requests == 1


def test_failed_enqueue_cannot_authorize_later_cleanup_packet(key_cleanup):
    machine, guard, _, cleanup = key_cleanup
    native_enqueue(machine, 1, full=True)
    packet = guard.key_sound_stream.CLEANUP
    source_words(machine, guard, packet, tuple(SLOT + 2 * i for i in range(5)))
    with pytest.raises(Trap, match='successful native producer'):
        guard.staged(packet)
    assert cleanup.reserved == 0
