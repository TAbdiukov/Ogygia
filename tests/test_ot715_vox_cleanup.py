"""Execute native signed1919 queue copies for stream1; no synthesized RX."""
import pytest

from phoneemu.errors import Trap
from test_ot715_vox_stream import vox, terminal, native_action, transaction, sources  # noqa: F401
from test_ot715_dsp_guard import guarded  # noqa: F401
from test_ot715_factory_resources import firmware  # noqa: F401
from test_ot715_sound_cleanup import MESSAGE, SLOT, prepare_cleanup
from test_ot715_key_sound_cleanup import native_enqueue
from test_ot715_key_sound_stream import publish


@pytest.fixture
def vox_cleanup(vox):
    machine, stream = vox
    terminal(machine, stream)
    native_action(machine, 8, 6, 3)
    machine.write(0x03098738, b'\0')
    transaction(stream, stream.STOP, stream.CONTROL_SOURCES)
    machine._remap_low_ram()
    machine.write(0, machine.firmware.data[0x507188:0x567188])
    prepare_cleanup(machine, stream.guard)
    machine.write(0x0307EB98, b'\x0c')
    return machine, stream


@pytest.mark.parametrize('full,wrap', [(False, False), (False, True), (True, False)])
def test_original_vox_id_increment_and_queue_copy_owns_cleanup(vox_cleanup, full, wrap):
    machine, stream = vox_cleanup
    native_enqueue(machine, stream.request_id, full=full, wrap=wrap)
    assert machine.read(0x0307EBA7, 1)[0] == 18
    assert stream.cleanup.requests == stream.cleanup.generation == 1
    assert stream.cleanup.enqueued == (0 if full else 1)
    assert stream.cleanup.queued == ([] if full else [stream.cleanup.QUEUE_BASE if wrap else SLOT])
    assert stream.cleanup.candidate is None
    assert machine.dsp_mailbox.replies == 0


@pytest.mark.parametrize('cleanup_first', [True, False])
def test_vox_cleanup_and_release_preserve_either_original_order(vox_cleanup, cleanup_first):
    machine, stream = vox_cleanup
    native_enqueue(machine, stream.request_id)
    machine.write(0x0307EBF8, bytes.fromhex('00830000'))
    packets = [stream.CLEANUP, stream.RELEASE] if cleanup_first else [stream.RELEASE, stream.CLEANUP]
    for index, packet in enumerate(packets):
        if packet == stream.RELEASE:
            native_action(machine, 0, 6, 0, released=True)
            machine.write(0x0309870C, bytes(8))
            addresses = stream.RELEASE_SOURCES
        else:
            addresses = tuple(SLOT+2*i for i in range(5))
        publish(machine, stream.guard, packet, addresses)
        machine.dsp_mailbox.advance(2)
        assert (stream.phase == 'idle') == (index == 1)
    assert stream.releases == stream.cleanup.completions == 1
    assert machine.dsp_mailbox.replies == machine.dsp_mailbox.acknowledgements == 0
    assert machine.dsp_mailbox.sound_parameter == 0xE0E7


@pytest.mark.parametrize('mutation', ['unstopped', 'not-eof', 'id', 'event', 'mode', 'duplicate'])
def test_other_native_completion_cannot_create_vox_cleanup_token(vox_cleanup, mutation):
    machine, stream = vox_cleanup
    machine.write(MESSAGE+16, bytes((stream.request_id,)))
    machine.write(0x0307EBA7, b'\x12')
    if mutation == 'unstopped':
        stream.stops = 0
    elif mutation == 'not-eof':
        stream.eof = False
    elif mutation == 'id':
        machine.write(MESSAGE+16, b'\0')
    elif mutation == 'event':
        machine.write(MESSAGE+12, b'\x18\x19')
    elif mutation == 'mode':
        machine.write(0x0307EB98, b'\x0b')
    else:
        stream.cleanup.generation = 1
    startup = machine.factory_fallback.sound_cleanup
    with pytest.raises(Trap, match='cleanup'):
        startup.parameter(None, startup.ENTRY, 2, None)
    assert stream.cleanup.requests == stream.cleanup.enqueued == 0


def test_failed_native_enqueue_cannot_authorize_transport_cleanup(vox_cleanup):
    machine, stream = vox_cleanup
    native_enqueue(machine, stream.request_id, full=True)
    with pytest.raises(Trap, match='matching queue token'):
        stream.validate(stream.CLEANUP, sources(stream.CLEANUP, tuple(SLOT+2*i for i in range(5))))
    assert stream.cleanup.reserved == stream.cleanup.completions == 0
    assert machine.dsp_mailbox.replies == 0
