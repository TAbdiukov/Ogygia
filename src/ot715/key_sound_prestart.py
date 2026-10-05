"""One-use original state1 cancellation before generated-tone START.

The native setup-arm witness owns the packed row. A later replacement may
already have repacked the shared source when cancellation executes. This
path completes only the real RELEASE transport; no stream, reply or1919
cleanup is invented for a request the DSP never received.
"""
import struct

from phoneemu.errors import Trap
from .key_sound_resources import PACKED_PARAMETERS


CALLER = 0x03CB515B


def _context(stream, address):
    m, cpu = stream.machine, stream.machine.cpu
    m.factory_fallback._context_guard(address)
    stream._code()
    if cpu.cpsr & 0x3F != 0x33 or m.u32(0x25D4) != 0x1B20:
        raise Trap('OT715 prestart cancellation lacks its native callback task')
    return m, cpu


def _source(stream, request):
    m = stream.machine
    allocation, descriptor = stream._allocation()
    valid = (m.read(stream.SOURCE, 8) == PACKED_PARAMETERS
             and m.read(0x0307EBAC, 8) == struct.pack('<IHH', stream.SOURCE, 8, 0)
             and m.read(0x0307EBE1, 1) == b'\3'
             and m.u32(0x0307EBD0) == 5000
             and m.read(0x0309872C, 8) == struct.pack('<IHH', 5000, 0xFFFF, request << 8)
             and m.read(0x03098738, 1) == b'\0'
             and stream._new_ring_origin(allocation, descriptor))
    if not valid:
        raise Trap('OT715 prestart cancellation lacks its untouched generated source and owned ring origin')
    return allocation


def setup_armed(stream, address):
    """Observe the unchanged initial setup's action6 enqueue return."""
    m, cpu = stream.machine, stream.machine.cpu
    key = m.factory_fallback.key_sound_resources
    if (m.read(0x03098714, 2) != b'\1\1'
            or key.packed <= stream.row_generation
            or m.u32(cpu.reg(13) + 4) != 0x03CD8687):
        return False
    m, cpu = _context(stream, address)
    if (stream.phase == 'started' and stream.inflight == stream.CONTROL
            or stream.phase == 'controlled' and stream.inflight is None):
        return _replacement_setup_armed(stream, cpu)
    candidate = stream.prestart_cancel
    deadline, request = cpu.reg(4), m.read(0x03098733, 1)[0]
    if (stream.phase != 'idle' or stream.inflight is not None or stream.reply_pending
            or stream._terminal_count() != stream.starts or stream.releases != stream._serviced_count()
            or stream.prestart_cancellations != stream.prestart_releases
            or stream.prestart_update is not None
            or stream.prestart_setup is not None
            or candidate is not None and not candidate['released']
            or m.dsp_mailbox.sound_cleanup_completions != 1
            or stream.guard.sound_endpoint.acknowledgements != 1
            or m.u32(cpu.reg(13) + 12) != CALLER
            or cpu.reg(5) != 0x03093D6C
            or m.read(0x0309872B, 1) != b'\0'
            or m.read(0x03094FA4, 2) != b'\0\1'
            or m.read(0x0307EB6C, 1) != b'\1'
            or m.read(0x03093DA4, 2) != bytes(2)
            or m.read(0x03093DA8, 1) != b'\6'
            or deadline != m.u32(0x03093DAC) or deadline >= 0x297000):
        raise Trap('OT715 prestart setup lacks its original new-row action6 arm')
    allocation = _source(stream, request)
    stream.prestart_setup = dict(generation=key.packed, request=request,
                                 stack=cpu.reg(13), allocation=allocation)
    # A new original setup owns a later row. An unused older RELEASE witness
    # cannot authorize a configuration for this new generation.
    stream.prestart_released = None
    return True


def _replacement_setup_armed(stream, cpu):
    """Original state2 cancellation can replace setup before any DATA."""
    m = stream.machine
    allocation, descriptor = stream._allocation()
    request = m.read(0x03098733, 1)[0]
    # CONTROL may complete before or after the same original setup arm. Both
    # orders retain the owned, unconsumed FIFO and precede the first DATA.
    control_owned = (stream.phase == 'started' and stream.inflight == stream.CONTROL
        and not stream.delivered and m.dsp_mailbox.active == stream.CONTROL
        and stream.controls == stream.starts - 1
        or stream.phase == 'controlled' and stream.inflight is None
        and stream.delivered and m.dsp_mailbox.active is None and stream.controls == stream.starts)
    if (stream.replacement_setup is not None or stream.reply_pending
            or not control_owned
            or stream._terminal_count() != stream.starts - 1
            or stream.stops != stream._serviced_count() - 1
            or stream.releases != stream._serviced_count() - 1
            or stream.started_configured != ('started_configuration', stream.starts, stream.request_id)
            or request != (stream.request_id + 1) & 255
            or m.factory_fallback.key_sound_resources.packed != stream.row_generation + 1
            or stream.started_update is not None or stream.prestart_update is not None
            or stream.prestart_setup is not None or stream.prestart_cancel is not None
            or m.u32(cpu.reg(13) + 12) != CALLER or cpu.reg(5) != 0x03093D6C
            or m.read(0x03094FA4, 2) != b'\1\1' or m.read(0x0307EB6C, 1) != b'\2'
            or m.read(0x03093DA4, 2) != bytes(2) or m.read(0x03093DA8, 1) != b'\6'
            or cpu.reg(4) != m.u32(0x03093DAC) or cpu.reg(4) >= 0x297000
            or not stream._unconsumed_source()):
        raise Trap('OT715 replacement setup lacks its original pre-DATA CONTROL transaction')
    stream.replacement_setup = dict(old_generation=stream.starts, old_request=stream.request_id,
        generation=m.factory_fallback.key_sound_resources.packed, request=request,
        stack=cpu.reg(13), allocation=allocation, ring=tuple(descriptor[1:4]),
        fifo=stream._pending_bytes())
    return True


def replacement_start(stream, packet):
    witness, m = stream.replacement_setup, stream.machine
    if witness is None:
        return False
    allocation, descriptor = stream._allocation()
    if (stream.phase != 'controlled' or stream.inflight is not None or stream.reply_pending
            or stream.controls != stream.starts
            or (witness['old_generation'], witness['old_request']) != (stream.starts, stream.request_id)
            or packet[6] >> 8 != witness['request']
            or m.factory_fallback.key_sound_resources.packed != witness['generation']
            or stream._terminal_count() != stream.starts - 1
            or allocation != tuple(witness['allocation'])
            or descriptor[1:4] != tuple(witness['ring'])
            or stream._pending_bytes() != witness['fifo']
            or not stream._unconsumed_source()):
        raise Trap('OT715 replacement START lacks its completed CONTROL and owned untouched prefix')
    return True


def replacement_cancel_started(stream, address):
    """Bind state1 cancellation to the still active preceding DSP request.

    Original setup can overwrite the native driver request before its START;
    the subsequent state1 callback still stops the preceding CONTROL stream.
    Neither request has sent DATA, and the owned FIFO is unchanged.
    """
    witness, m = stream.replacement_setup, stream.machine
    if witness is None or m.read(0x03098714, 2) != b'\1\1':
        return False
    m, cpu = _context(stream, address)
    if (stream.phase != 'controlled' or stream.inflight is not None or stream.reply_pending
            or stream.cancel_candidate is not None or stream.controls != stream.starts
            or stream._terminal_count() != stream.starts - 1
            or stream.stops != stream._serviced_count() - 1
            or stream.releases != stream._serviced_count() - 1
            or (witness['old_generation'], witness['old_request']) != (stream.starts, stream.request_id)
            or m.factory_fallback.key_sound_resources.packed != witness['generation'] + 1
            or cpu.reg(14) != CALLER or cpu.reg(13) != witness['stack']
            or tuple(cpu.reg(i) for i in (0, 1, 4, 5)) != (1, 0x03098714, 0x03098734, 0)
            or m.u32(cpu.reg(13) + 4) != 0x03093D6C
            or m.u32(cpu.reg(13) + 12) != CALLER or m.u32(0x03093D74) != 0x03CD8689
            or m.read(0x03098733, 1)[0] != witness['request']
            or m.read(0x03094FA4, 2) != b'\1\1' or m.read(0x0307EB6C, 1) != b'\2'
            or m.read(0x03093DA4, 2) != b'\1\0'
            or stream._allocation()[0] != tuple(witness['allocation'])
            or stream._allocation()[1][1:4] != tuple(witness['ring'])
            or stream._pending_bytes() != witness['fifo'] or not stream._unconsumed_source()):
        raise Trap('OT715 replacement cancellation lacks its original state1 callback and preceding CONTROL')
    stream.cancel_candidate = dict(generation=stream.starts, request=stream.request_id,
        driver_request=witness['request'], stack=cpu.reg(13), allocation=stream.allocation,
        cursor=stream.read_cursor, armed=False, stopped=False, returned=False)
    stream.replacement_setup = None
    return True


def cancel_started(stream, address):
    m, cpu = stream.machine, stream.machine.cpu
    if stream.phase != 'idle' or m.read(0x03098714, 2) != b'\1\1':
        return False
    if (stream.prestart_setup is None
            and m.factory_fallback.key_sound_resources.packed <= stream.row_generation):
        return False  # The startup score has its separate guarded lifecycle.
    m, cpu = _context(stream, address)
    setup = stream.prestart_setup
    if (setup is None or stream.prestart_cancel is not None
            or stream.inflight is not None or stream.reply_pending
            or stream.cancel_candidate is not None
            or stream._terminal_count() != stream.starts or stream.releases != stream._serviced_count()
            or stream.prestart_cancellations != stream.prestart_releases
            or cpu.reg(14) != CALLER or cpu.reg(13) != setup['stack']
            or tuple(cpu.reg(i) for i in (0, 1, 4, 5)) != (1, 0x03098714, 0x03098734, 0)
            or m.u32(cpu.reg(13) + 4) != 0x03093D6C
            or m.u32(cpu.reg(13) + 12) != CALLER
            or m.u32(0x03093D74) != 0x03CD8689
            or m.factory_fallback.key_sound_resources.packed < setup['generation']
            or m.read(0x03094FA4, 2) != b'\0\1'
            or m.read(0x0307EB6C, 1) != b'\1'
            or m.read(0x03093DA4, 2) != b'\1\0'
            or _source(stream, setup['request']) != setup['allocation']):
        raise Trap('OT715 prestart cancellation lacks its original setup-owned callback')
    stream.prestart_cancel = dict(setup, armed=False, returned=False,
                                  reserved=False, released=False)
    return True


def cancel_armed(stream, address):
    candidate = stream.prestart_cancel
    m, cpu = stream.machine, stream.machine.cpu
    if candidate is None or cpu.reg(13) != candidate['stack'] - 8:
        return False
    m, cpu = _context(stream, address)
    deadline = cpu.reg(4)
    if (candidate['armed'] or candidate['reserved'] or candidate['released']
            or m.u32(cpu.reg(13) + 4) != 0x03CD86DF
            or m.read(0x03098714, 2) != b'\1\10'
            or m.read(0x03098737, 1) != b'\1'
            or m.read(0x03093DA8, 1) != b'\6'
            or deadline != m.u32(0x03093DAC) or deadline >= 0x297000
            or _source(stream, candidate['request']) != candidate['allocation']):
        raise Trap('OT715 prestart cancellation original action6 arm changed')
    candidate.update(armed=True, deadline=deadline)
    return True


def cancel_returned(stream, address):
    candidate = stream.prestart_cancel
    m, cpu = stream.machine, stream.machine.cpu
    if candidate is None or cpu.reg(13) != candidate['stack']:
        return False
    m, cpu = _context(stream, address)
    if (candidate['returned'] or not candidate['armed']
            or m.u32(cpu.reg(13) + 12) != CALLER
            or (not candidate['released'] and
                (m.read(0x03098714, 2) != b'\1\10'
                 or m.read(0x03098737, 1) != b'\1'
                 or _source(stream, candidate['request']) != candidate['allocation']))):
        raise Trap('OT715 prestart cancellation original callback return changed')
    candidate['returned'] = True
    if candidate['released']:
        _retain_released(stream, candidate)
        stream.prestart_cancel = None
    return True


def validate_release(stream, sources):
    stream._sources(stream.RELEASE, sources, stream.RELEASE_SOURCES)
    candidate, m = stream.prestart_cancel, stream.machine
    if (candidate is None or not candidate['armed'] or candidate['reserved'] or candidate['released']
            or stream.prestart_setup != {key: candidate[key] for key in ('generation','request','stack','allocation')}
            or candidate['generation'] <= stream.row_generation
            or m.factory_fallback.key_sound_resources.packed < candidate['generation']
            or stream.prestart_cancellations != stream.prestart_releases
            or stream.inflight is not None or stream.reply_pending
            or _source(stream, candidate['request']) != candidate['allocation']):
        raise Trap('OT715 prestart release lacks its one-use original cancellation')
    stream._action(0, 6, 0, released=True)
    if (m.read(0x03093DA4, 2) != bytes(2)
            or m.u32(0x03093DAC) != candidate['deadline']
            or m.read(0x0309870C, 8) != bytes(8)):
        raise Trap('OT715 prestart release precedes its original action6 cleanup')
    return True


def reserved(stream):
    candidate = stream.prestart_cancel
    candidate['reserved'] = True
    # A replacement can already have packed a later row in the same buffer.
    # Consume only the cancelled request's witnessed setup generation.
    stream.row_generation = candidate['generation']
    stream.prestart_cancellations += 1


def received(stream):
    candidate = stream.prestart_cancel
    if (candidate is None or not candidate['reserved'] or candidate['released']
            or stream.prestart_cancellations != stream.prestart_releases + 1):
        raise Trap('OT715 prestart release completion lacks its retained transaction')
    candidate['released'] = True
    stream.prestart_releases += 1
    stream.prestart_setup = None
    if candidate['returned']:
        _retain_released(stream, candidate)
        stream.prestart_cancel = None


def _retain_released(stream, candidate):
    # Native1918 may be consumed either before or after RELEASE completion.
    # Keep the already validated reservation and committed callback ownership;
    # the original state8 has freed its allocation, so no live-source reread.
    stream.prestart_released = dict(candidate,
                                    release_count=stream.prestart_releases,
                                    starts=stream.starts)


def configuration_generation(stream):
    """Bind native1918 refresh to the cancelled setup, not a historical START.

    Fresh physical navigation reaches this original mode11/column0 caller
    before or after the cancelled setup's delayed RELEASE completes. The
    previously started tone is already terminal; E100 configures the replacement
    without retiring it again. SoundResourceGuard owns caller/copy/return.
    """
    pending = stream.prestart_cancel is not None
    candidate = stream.prestart_cancel if pending else stream.prestart_released
    m = stream.machine
    stream._code()
    if candidate is None:
        raise Trap('OT715 sound update lacks its reserved prestart cancellation')
    release_count = stream.prestart_releases
    if pending:
        owns_release = (not candidate['released'] and stream.inflight == stream.RELEASE
            and not stream.delivered
            and stream.prestart_cancellations == release_count + 1
            and stream.prestart_setup == {key: candidate[key] for key in
                                         ('generation', 'request', 'stack', 'allocation')})
    else:
        owns_release = (candidate['released'] and stream.inflight is None
            and stream.prestart_setup is None
            and stream.prestart_cancellations == release_count == candidate['release_count']
            and stream.starts == candidate['starts'])
        release_count -= 1
    if (candidate is None or stream.prestart_update is not None
            or not candidate['armed'] or not candidate['returned']
            or not candidate['reserved'] or not owns_release
            or stream.phase != 'idle' or stream.reply_pending
            or stream._terminal_count() != stream.starts
            or stream._serviced_count() != stream.stops or stream._serviced_count() != stream.releases
            or stream._serviced_count() != stream.replies + stream.cancelled
            or stream._serviced_count() != stream.acknowledgements + stream.cancelled
            or stream.cleanup.candidate is not None or stream.cleanup.queued
            or stream.cleanup.inflight is not None
            or stream.row_generation != candidate['generation']
            or m.factory_fallback.key_sound_resources.packed != candidate['generation'] + 1
            or m.read(0x0307EBA7, 1)[0] != (candidate['request'] + 1) & 255):
        raise Trap('OT715 sound update lacks its reserved prestart cancellation')
    # The original state8 dispatcher has already freed the control allocation
    # and cleared its state before sending RELEASE. Its successful reservation
    # validated the untouched source/ring; rereading that freed allocation here
    # would reject legitimate native cleanup. Preserve that owned witness.
    token = ('prestart_configuration', candidate['generation'], candidate['request'])
    stream.prestart_update = dict(token=token, release_count=release_count,
                                 starts=stream.starts)
    return token


def configuration_completed(stream, token):
    witness = stream.prestart_update
    released = stream.prestart_released
    if (witness is None or tuple(token) != tuple(witness['token'])
            or released is None or not released['returned'] or not released['released']
            or (released['generation'], released['request']) != tuple(token[1:])
            or released['release_count'] != witness['release_count'] + 1
            or stream.prestart_cancellations != witness['release_count'] + 1
            or stream.prestart_releases != stream.prestart_cancellations
            or stream.starts != witness['starts']
            or stream._terminal_count() != stream.starts):
        raise Trap('OT715 sound update lacks its completed prestart release token')
    stream._code()
    stream.prestart_update = None
    stream.prestart_released = None
    stream.prestart_update_completions += 1
    stream.machine.trace('hle', 'key_sound_prestart_configuration',
                         generation=token[1], request_id=token[2],
                         evidence='original1918 return and delayed copied E100; no START supersession',
                         **stream.machine.context())


def configuration_failed(stream, token):
    witness = stream.prestart_update
    if witness is None or tuple(token) != tuple(witness['token']):
        raise Trap('OT715 failed sound update lacks its prestart configuration token')
    stream.prestart_update = None
