"""Execute native signed1919 queue copies for stream1; no synthesized RX."""
import pytest

from phoneemu.errors import Trap
from test_ot715_vox_stream import (vox, terminal, active, cancellation, native_action,
                                  transaction, sources)  # noqa: F401
from test_ot715_dsp_guard import guarded  # noqa: F401
from test_ot715_factory_resources import firmware  # noqa: F401
from test_ot715_sound_cleanup import MESSAGE, SLOT, STACK, prepare_cleanup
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


def retired_cancel_context(machine, stream):
    """Observed post-driver1918 caller data; no native routine is replaced."""
    machine.write(0x0307EB98, b'\x1a')
    machine.write(0x0307EB9B, b'\7')
    machine.write(0x0307EBA1, b'\0')
    machine.write(0x0307EBA7, bytes((stream.request_id,)))
    machine.write(0x03098714, b'\0\0')
    machine.write(0x03098736, b'\0')
    machine.write(0x03098738, b'\0')
    machine.w32(0x25D4, 0x19A0)
    machine.write(MESSAGE+12, b'\x18\x19')
    machine.w32(STACK+16, MESSAGE)
    machine.cpu.set_reg(13, STACK)
    machine.cpu.set_reg(5, 0x0307EB84)
    machine.cpu.set_reg(6, 0)


def native_cancel_enqueue(machine, *, full=False, wrap=False):
    # Execute the unchanged original7->8 transition, request-ID increment,
    # post-driver format branch and signed queue producer. The fixture's
    # retired data isolates this boundary rather than claiming a fresh game.
    machine.write(0x0307EF90, bytes(16))
    machine.w32(0x0307EF98, 0x0307EF8C if wrap else SLOT)
    machine.w32(0x0307EF94, SLOT+(4 if full else 8))
    def returned(uc, address, size, data):
        machine.pending = ('stop', 'original1918 enqueue returned')
        uc.emu_stop()
    hook = machine._code_hook(returned, 0x03C0461E)
    try:
        machine.cpu.branch(0x03C04595)
        assert machine.run(1, quantum=3000) == 'original1918 enqueue returned'
    finally:
        machine.uc.hook_del(hook)


@pytest.mark.parametrize('full,wrap', [(False, False), (False, True), (True, False)])
def test_original1918_can_clean_up_accepted_eof_without_fabricating_cancel(vox_cleanup, full, wrap):
    machine, stream = vox_cleanup
    before = machine.read(0x03A00000, len(machine.firmware.data))
    assert stream.eof and stream.cancel_candidate is None and stream.cancelled == 0
    retired_cancel_context(machine, stream)
    native_cancel_enqueue(machine, full=full, wrap=wrap)
    assert machine.read(0x0307EB9B, 1) == b'\10'
    assert machine.read(0x0307EBA7, 1)[0] == (stream.request_id+1) & 255
    assert stream.cleanup.requests == stream.cleanup.generation == 1
    assert stream.cleanup.enqueued == int(not full)
    assert stream.cleanup.queued == ([] if full else [stream.cleanup.QUEUE_BASE if wrap else SLOT])
    assert stream.cleanup.candidate is None
    assert stream.eof and stream.cancel_candidate is None and stream.cancelled == 0
    assert stream.starts == stream.stops == 1 and stream.releases == 0
    assert machine.dsp_mailbox.replies == machine.dsp_mailbox.acknowledgements == 0
    assert machine.read(0x03A00000, len(machine.firmware.data)) == before


@pytest.mark.parametrize('cleanup_first', [True, False])
def test_retired_eof1918_still_owns_exactly_one_cleanup_and_release(vox_cleanup, cleanup_first):
    machine, stream = vox_cleanup
    retired_cancel_context(machine, stream)
    native_cancel_enqueue(machine)
    machine.write(0x0307EBF8, bytes.fromhex('00830000'))
    packets = [stream.CLEANUP, stream.RELEASE] if cleanup_first else [stream.RELEASE, stream.CLEANUP]
    for packet in packets:
        if packet == stream.RELEASE:
            native_action(machine, 0, 6, 0, released=True)
            machine.write(0x0309870C, bytes(8))
            addresses = stream.RELEASE_SOURCES
        else:
            addresses = tuple(SLOT+2*i for i in range(5))
        publish(machine, stream.guard, packet, addresses)
        machine.dsp_mailbox.advance(2)
    assert stream.phase == 'idle'
    assert stream.starts == stream.stops == stream.releases == stream.cleanup.completions == 1
    assert stream.eof and stream.cancelled == 0 and stream.cancel_candidate is None
    assert machine.dsp_mailbox.replies == machine.dsp_mailbox.acknowledgements == 0


def test_existing_owned_non_eof1918_cancel_keeps_its_separate_queue_token(vox):
    machine, stream = vox
    active(machine, stream)
    cancellation(machine, stream)
    native_action(machine, 8, 6, 3)
    machine.write(0x03098738, b'\0')
    machine.cpu.branch(0x6023)
    transaction(stream, stream.STOP, stream.CONTROL_SOURCES)
    machine._remap_low_ram()
    machine.write(0, machine.firmware.data[0x507188:0x567188])
    prepare_cleanup(machine, stream.guard)
    retired_cancel_context(machine, stream)
    native_cancel_enqueue(machine)
    assert not stream.eof and stream.cancelled == 1
    assert stream.cancel_candidate == (1, stream.request_id)
    assert stream.cleanup.requests == stream.cleanup.enqueued == 1


@pytest.mark.parametrize('change', ['not-eof', 'payload', 'stale-cancel', 'controls',
                                   'descriptor', 'repeat', 'length', 'offset', 'mode',
                                   'state', 'selector', 'request', 'eof-flag', 'feeder',
                                   'resource', 'code', 'task', 'event', 'flag', 'increment'])
def test_retired_eof1918_cannot_borrow_another_request_or_native_context(vox_cleanup, change):
    machine, stream = vox_cleanup
    retired_cancel_context(machine, stream)
    # Set the original post-increment parameter entry directly to exercise
    # rejected inputs without asking the native branch to repair them first.
    machine.write(0x0307EB9B, b'\10')
    machine.write(0x0307EBA7, bytes(((stream.request_id+1) & 255,)))
    machine.cpu.branch(stream.cleanup.ENTRY | 1)
    machine.cpu.set_reg(14, stream.cleanup.CANCEL_RETURN | 1)
    for register, value in ((0, 0), (1, 0xFFFFFFE7), (4, 0x0307EB94), (7, 1)):
        machine.cpu.set_reg(register, value)
    protected = None
    if change == 'not-eof':
        stream.eof = False
    elif change == 'payload':
        stream.payload = stream.payload[:-18]
    elif change == 'stale-cancel':
        stream.cancel_candidate = (0, stream.request_id)
    elif change == 'controls':
        stream.controls = 0
    else:
        address = {'descriptor': 0x0307EBDC, 'repeat': 0x0307EBE3,
                   'length': 0x0307EBC8, 'offset': 0x0307EBCC, 'mode': 0x0307EB98,
                   'state': 0x03098714, 'selector': 0x0309872B, 'request': 0x03098733,
                   'eof-flag': 0x03098736, 'feeder': 0x03098738,
                   'resource': stream.plan().resource_address,
                   'code': 0x03C0459A, 'task': 0x25D4, 'event': MESSAGE+12,
                   'flag': 0x0307EB9B, 'increment': 0x0307EBA7}[change]
        original = machine.read(address, 1)
        if address >= 0x03A00000:
            protected = address, original
        machine.write(address, bytes((original[0] ^ 1,)))
    try:
        with pytest.raises(Trap, match='cleanup|VOX|original'):
            stream.cleanup.parameter(None, stream.cleanup.ENTRY, 2, None)
    finally:
        if protected is not None:
            machine.write(*protected)
    assert stream.cleanup.requests == stream.cleanup.enqueued == 0
    assert stream.cleanup.candidate is None
