"""Native state2 cancellation after START but before CONTROL.

The original 1918 handler queues its signed cleanup without CONTROL, DATA,
STOP or RELEASE. Count that actual abandoned START separately; never invent
transport requests, audio, replies or a clock release to balance history.
"""
from __future__ import annotations

from phoneemu.errors import Trap

ENTRY = 0x03CD86E0
CALLER = 0x03CB515B
FIELDS = frozenset(('generation', 'request', 'descriptor', 'native_descriptor',
    'format', 'allocation', 'cursor', 'stack', 'baseline', 'completed', 'completed_pointer'))
COUNTERS = ('starts', 'controls', 'data_frames', 'stops', 'releases', 'cancelled')
EXTRA_COUNTERS = ('replies', 'acknowledgements', 'scheduled')


def initialize(stream):
    stream.precontrol_cancel = None
    stream.discarded_before_control = 0


def _fail(reason):
    raise Trap('OT715 file precontrol ' + reason)


def _integer(value, minimum=0, maximum=None):
    return type(value) is int and minimum <= value and (maximum is None or value <= maximum)


def serviced_count(stream):
    starts = stream.starts
    discarded = stream.discarded_before_control
    if not _integer(starts) or not _integer(discarded, 0, starts):
        _fail('actual START or discarded history is malformed')
    return starts - discarded


def matches_clock(stream, *, active, radio=1, pending_release=False):
    """Match actual native file/radio flags, including proved retired leases.

    A native state2 cleanup can leave its original file clock leased. A later
    request of the other format then increments the real count to three. This
    function verifies those bits and their retired owners; it changes no flag,
    count, command, clock or synthesis parameter. ``active=None`` is the idle
    setup case and requires a retired owner for every lit file bit. The strict
    client-release caller may use ``pending_release=True`` after its own flag
    clear but before the original native count decrement.
    """
    if (active is not None and not (type(active) is bool or type(active) is int and active in (0, 1))
            or not _integer(radio, 0, 1) or type(pending_release) is not bool
            or pending_release and (active is None or int(active) != 0)):
        return False
    m, guard = stream.machine, stream.guard
    owners = (guard.vox_stream, guard.melody_stream)
    if (owners[0] is owners[1] or all(stream is not owner for owner in owners)
            or getattr(guard, 'machine', None) is not m
            or any(getattr(owner, 'machine', None) is not m
                   or getattr(owner, 'guard', None) is not guard for owner in owners)):
        return False
    own = 0 if stream is owners[0] else 1
    flags = m.read(0x03094FA3, 3)
    if (any(flag not in (0, 1) for flag in flags) or flags[2] != radio
            or active is not None and flags[own] != int(active)
            or m.read(0x0307EB6C, 1) != bytes((sum(flags) + int(pending_release),))):
        return False
    for index, owner in enumerate(owners):
        if flags[index] == 0 or active is not None and index == own:
            continue
        token = owner.precontrol_cancel
        if type(token) is not dict or token.get('completed') is not True:
            return False
        try:
            if not validate_state(owner):
                return False
        except (Trap, AttributeError, KeyError, TypeError, ValueError):
            return False
    return True


def _history(stream):
    names = COUNTERS + tuple(name for name in EXTRA_COUNTERS if hasattr(stream, name))
    history = {name: getattr(stream, name) for name in names}
    history['discarded_before_control'] = stream.discarded_before_control
    if any(not _integer(value) for value in history.values()):
        _fail('retained command history is malformed')
    return history


def _kind(stream, descriptor):
    if (type(descriptor) is not bytes or len(descriptor) != 12 or descriptor[4] != 1
            or descriptor[5] not in (1, 2) or not stream.admits(descriptor)):
        _fail('descriptor is not an admitted original encoded file')
    return descriptor[5] - 1


def _empty_request(stream, *, retired=False):
    pending = stream.pending_descriptor
    if retired and pending is not None and (
            type(pending) is not bytes or len(pending) != 12 or not stream.admits(pending)):
        _fail('retired cancellation has an unadmitted replacement descriptor')
    if (type(stream.payload) is not bytes or stream.payload != b''
            or not retired and pending is not None
            or stream.rendered is not False or getattr(stream, 'reply_pending', False)
            or getattr(stream, 'eof', False) or getattr(stream, 'audio_epoch', None) is not None
            or getattr(stream, 'decoded_frames', 0) != 0):
        _fail('request already has payload, audio or completion')


def _shape(stream, token):
    if type(token) is not dict or set(token) != FIELDS:
        _fail('retained cancellation fields changed')
    history = _history(stream)
    baseline = token['baseline']
    if (type(baseline) is not dict or set(baseline) != set(history)
            or any(not _integer(value) for value in baseline.values())
            or not _integer(token['generation'], 1) or token['generation'] != stream.starts
            or not _integer(token['request'], 0, 255) or token['request'] != stream.request_id
            or token['descriptor'] != stream.descriptor
            or not _integer(token['format'], 0, 1)
            or _kind(stream, token['descriptor']) != token['format']
            or type(token['native_descriptor']) is not bytes or len(token['native_descriptor']) != 12
            or token['native_descriptor'][:7] != token['descriptor'][:7]
            or token['native_descriptor'][8:] != token['descriptor'][8:]
            # The native producer decrements this byte independently of DSP
            # transport (short SEQ files can exhaust it before setup).
            or not 0 <= token['native_descriptor'][7] <= token['descriptor'][7]
            or type(token['allocation']) is not tuple or len(token['allocation']) != 3
            or token['allocation'] != stream.allocation
            or any(not _integer(pointer, 0x03000000, 0x031FFFF0) or pointer & 3
                   for pointer in token['allocation'])
            or not _integer(token['cursor'], 0, 503) or token['cursor'] != stream.read_cursor
            or not _integer(token['stack'], 0x03000010, 0x031FFFC0) or token['stack'] & 3
            or type(token['completed']) is not bool):
        _fail('retained generation, descriptor or allocation changed')
    control, ring, buffer = token['allocation']
    extents = sorted(((control, control + 16), (ring, ring + 12), (buffer, buffer + 504)))
    if buffer > 0x03200000 - 504 or any(a[1] > b[0] for a, b in zip(extents, extents[1:])):
        _fail('retained allocations overlap or exceed RAM')
    wanted = dict(baseline)
    served = baseline['starts'] - baseline['discarded_before_control']
    if (baseline['starts'] != token['generation'] or served <= 0
            or any(baseline[name] != served - 1 for name in ('controls', 'stops', 'releases'))
            or baseline['cancelled'] > baseline['stops']
            or 'acknowledgements' in baseline and
               baseline['acknowledgements'] + baseline['cancelled'] != served - 1):
        _fail('retained baseline is not an actual unserviced START')
    if token['completed']:
        wanted['discarded_before_control'] += 1
        pointer = token['completed_pointer']
        if (not _integer(pointer, stream.cleanup.QUEUE_BASE, stream.cleanup.QUEUE_END - 4)
                or pointer & 1):
            _fail('completed cleanup lost its authentic queue pointer')
    elif token['completed_pointer'] is not None:
        _fail('uncompleted cancellation has a completion pointer')
    if history != wanted:
        _fail('actual command history changed during cancellation')
    _empty_request(stream, retired=token['completed'])


def observe(stream, address):
    """Observe only the original state2 branch on its callback task."""
    if address != ENTRY or stream.phase != 'started':
        return False
    m, cpu = stream.machine, stream.machine.cpu
    m.factory_fallback._context_guard(address)
    stream._code()
    if stream.precontrol_cancel is not None:
        _fail('cancellation is missing its fresh generation')
    _empty_request(stream)
    history = _history(stream)
    served = serviced_count(stream)
    cleanup = stream.cleanup
    sp = cpu.reg(13)
    kind = _kind(stream, stream.descriptor)
    native = m.read(0x0307EBDC, 12)
    if (served <= 0 or any(history[name] != served - 1 for name in ('controls', 'stops', 'releases'))
            or stream.inflight is not None or stream.cancel_candidate is not None
            or any(getattr(cleanup, name) != stream.starts - 1
                   for name in ('requests', 'enqueued', 'reserved', 'completions', 'generation'))
            or cleanup.candidate is not None or cleanup.queued or cleanup.inflight is not None
            or cpu.cpsr & 0x3F != 0x33 or m.u32(0x25D4) != 0x1B20
            or cpu.reg(15) != address or cpu.reg(14) != CALLER
            or tuple(cpu.reg(i) for i in (0, 1, 4, 5)) != (2, 0x03098714, 0x03098734, 0)
            or not _integer(sp, 0x03000010, 0x031FFFC0) or sp & 3
            or m.u32(sp + 4) != 0x03093D6C or m.u32(sp + 12) != CALLER
            or m.u32(0x03093D74) != 0x03CD8689
            or m.read(0x03098714, 2) != b'\1\2'
            or m.read(0x0309872B, 1) != bytes((kind,))
            or m.read(0x03098733, 1)[0] != stream.request_id
            or m.read(0x03098738, 2) != b'\0\1'
            or not matches_clock(stream, active=True)
            or not m.factory_fallback._clock_cache(2)):
        _fail('cancellation lacks its original state2 callback owner')
    allocation, ring = stream._ring()
    if (allocation != stream.allocation or ring[1] != 0 or ring[2] != ring[3]
            or ring[2] != stream.read_cursor):
        _fail('cancellation lacks its unconsumed owned ring')
    token = dict(generation=stream.starts, request=stream.request_id,
        descriptor=stream.descriptor, native_descriptor=native, format=kind,
        allocation=allocation, cursor=ring[2], stack=sp, baseline=history,
        completed=False, completed_pointer=None)
    _shape(stream, token)
    stream.precontrol_cancel = token
    return True


def cleanup_pending(stream):
    token = stream.precontrol_cancel
    if token is None:
        return False
    _shape(stream, token)
    return not token['completed']


def _packet(value, expected):
    return (type(value) is tuple and value == expected
            and all(_integer(word, 0, 65535) for word in value))


def _sources(stream, pointer):
    cleanup = stream.cleanup
    if not _integer(pointer, cleanup.QUEUE_BASE, cleanup.QUEUE_END - 4) or pointer & 1:
        _fail('cleanup queue pointer is malformed')
    tail = pointer + 4 if pointer + 10 < cleanup.QUEUE_END else cleanup.QUEUE_BASE
    addresses = (pointer, pointer + 2, tail, tail + 2, tail + 4)
    actual = stream.guard.transmitted_words
    if (type(actual) is not dict or actual != dict(enumerate(zip(addresses, stream.CLEANUP)))
            or any(type(i) is not int or type(pair) is not tuple or len(pair) != 2
                   or any(type(value) is not int for value in pair) for i, pair in actual.items())):
        _fail('cleanup lost its actual original publication sources')


def cleanup_completed(stream):
    """Retire only a genuinely copied, published and completed signed cleanup."""
    if not cleanup_pending(stream):
        _fail('cleanup completion is missing or repeated')
    token, cleanup = stream.precontrol_cancel, stream.cleanup
    box = stream.machine.dsp_mailbox
    if (stream.phase != 'started' or not _packet(stream.inflight, stream.CLEANUP)
            or stream.delivered is not True or not _packet(box.active, stream.CLEANUP)
            or any(getattr(cleanup, name) != stream.starts
                   for name in ('requests', 'enqueued', 'reserved', 'completions', 'generation'))
            or cleanup.candidate is not None or cleanup.queued or cleanup.inflight is not None):
        _fail('cleanup was not completed by its genuine mailbox transaction')
    pair = stream.guard.transmitted_words.get(0)
    pointer = pair[0] if type(pair) is tuple and len(pair) == 2 else None
    _sources(stream, pointer)
    token['completed_pointer'] = pointer
    token['completed'] = True
    stream.discarded_before_control += 1
    stream.phase = 'idle'


def start_submitted(stream):
    token = stream.precontrol_cancel
    if token is None:
        return
    _shape(stream, token)
    if not token['completed'] or stream.phase != 'idle':
        _fail('START overtakes its pending cancellation')
    stream.precontrol_cancel = None


def validate_state(stream):
    """Validate plain saved ownership; True only authorizes this retired request."""
    try:
        serviced_count(stream)
        token = stream.precontrol_cancel
        if token is None:
            if (stream.discarded_before_control and stream.phase == 'idle'
                    and stream.payload == b'' and stream.cancel_candidate is None
                    and not (stream.inflight is not None and stream.is_start(stream.inflight)
                             and stream.delivered is False)):
                _fail('saved retired uncontrolled START lost its generation token')
            return False
        _shape(stream, token)
        stream._code()
        stream.cleanup.validate()
        # The ordinary cleanup guard also binds these original 1918 bytes at
        # parameter time. Recheck them when admitting a retained saved token.
        for start, end in ((0x03C04574, 0x03C04672), (0x03C468B0, 0x03C468B4)):
            expected = stream.machine.firmware.data[start - 0x03A00000:end - 0x03A00000]
            if stream.machine.read(start, end - start) != expected:
                _fail('saved original cancellation parameter code changed')
        cleanup, box = stream.cleanup, stream.machine.dsp_mailbox
        count = stream.starts
        values = [getattr(cleanup, name) for name in ('requests', 'enqueued', 'reserved', 'completions')]
        if (any(not _integer(v, count - 1, count) for v in values)
                or not values[3] <= values[2] <= values[1] <= values[0]
                or not _integer(cleanup.generation, count - 1, count)):
            _fail('saved signed-cleanup history changed')
        if (getattr(cleanup, 'stream', None) is not stream
                or getattr(cleanup, 'machine', None) is not stream.machine
                or type(cleanup.queued) is not list or len(cleanup.queued) > 1
                or any(not _integer(p, cleanup.QUEUE_BASE, cleanup.QUEUE_END - 4)
                       or p & 1 for p in cleanup.queued)
                or values[1] - values[2] != len(cleanup.queued)
                or values[2] - values[3] != int(cleanup.inflight is not None)):
            _fail('saved signed-cleanup queue or graph changed')
        if cleanup.candidate is not None:
            candidate = cleanup.candidate
            if (type(candidate) is not tuple or len(candidate) != 2
                    or not _integer(candidate[0], 0x03000028, 0x031FFFE0) or candidate[0] & 3
                    or type(candidate[1]) is not bool or values[0] != count
                    or cleanup.generation != count or candidate[1] != bool(cleanup.queued)
                    or cleanup.inflight is not None):
                _fail('saved signed-cleanup candidate changed')
        if cleanup.inflight is not None and (
                not _integer(cleanup.inflight, cleanup.QUEUE_BASE, cleanup.QUEUE_END - 4)
                or cleanup.inflight & 1 or stream.inflight != stream.CLEANUP
                or cleanup.generation != count):
            _fail('saved signed-cleanup reservation changed')
        if token['completed']:
            if (stream.phase != 'idle' or values != [count] * 4 or cleanup.generation != count
                    or cleanup.candidate is not None):
                _fail('saved retired request lost its completed cleanup')
        elif stream.phase != 'started' or cleanup.completions != count - 1:
            _fail('saved cancellation is no longer before its atomic cleanup completion')
        if stream.inflight is not None:
            if (not _packet(stream.inflight, stream.CLEANUP)
                    or type(box.staged) is not dict or box.staged != dict(enumerate(stream.CLEANUP))
                    or any(type(i) is not int or not _integer(word, 0, 65535)
                           for i, word in box.staged.items())
                    or not _integer(box.sequence, 0, 255) or not _integer(box.ticks)
                    or not _integer(box.header, 0, 65535)):
                _fail('saved cancellation owns a different transfer')
            pointer = token['completed_pointer'] if token['completed'] else cleanup.inflight
            _sources(stream, pointer)
            if (box.reply is not None or box.reply_request is not None or box.sound_due is not None
                    or box.sound_request is not None or box.sound_reply is not None
                    or box.reply_reads or type(stream.delivered) is not bool
                    or stream.delivered != token['completed']):
                _fail('saved cancellation acquired unrelated playback or RX')
            if _packet(box.packet, stream.CLEANUP):
                if (box.active is not None or box.due is not None or stream.delivered
                        or box.header != len(stream.CLEANUP) << 8 | box.sequence):
                    _fail('saved staged cleanup reservation changed')
            elif _packet(box.active, stream.CLEANUP):
                if (box.packet is not None or type(box.reply_ticks) is not int or box.reply_ticks <= 0
                        or not _integer(box.due, box.ticks, box.ticks + box.reply_ticks)
                        or box.header != len(stream.CLEANUP) << 8 | ((box.sequence - 1) & 255)
                        or box.control != 0x0102):
                    _fail('saved active cleanup reservation changed')
            else:
                _fail('saved cleanup lost its mailbox ownership')
        elif cleanup.inflight is not None or token['completed'] and stream.delivered is not True:
            _fail('saved cleanup delivery lost its original transaction')
        return token['completed']
    except (Trap, AttributeError, KeyError, TypeError, ValueError) as error:
        raise ValueError('Saved OT715 file precontrol ownership is malformed') from error
