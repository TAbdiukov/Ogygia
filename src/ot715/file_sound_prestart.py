"""One-use native file cancellation before the first stream START.

The shared ARM state1 cancellation schedules state8 directly. When its feeder
is still clear, state8 queues RELEASE without START, CONTROL, DATA or STOP.
This is transport ownership, not playback or a synthesized DSP response.
"""
from __future__ import annotations

import struct

from phoneemu.errors import Trap
from .key_sound_cleanup import KeySoundCleanupGuard


POLICY = 'ot715-native-file-cancellation-v2'
CALLER = 0x03CB515B
PERIOD = 0x297000
SETUP_FIELDS = frozenset(('generation', 'descriptor', 'native_descriptor', 'format',
    'request', 'stack', 'allocation', 'cursor', 'scalar', 'parameters', 'reader',
    'body', 'baseline', 'deadline'))
CANCEL_FIELDS = SETUP_FIELDS | {'armed', 'returned', 'reserved', 'released', 'cancel_deadline'}
COUNTERS = ('starts', 'controls', 'data_frames', 'stops', 'releases', 'cancelled')
EXTRA_COUNTERS = ('replies', 'acknowledgements', 'scheduled', 'discarded_before_control')
CLEANUP_COUNTERS = ('requests', 'enqueued', 'reserved', 'completions', 'generation')


def initialize(stream):
    stream.prestart_setup = stream.prestart_cancel = None
    stream.prestart_setups = stream.prestart_cancellations = stream.prestart_releases = 0
    stream.prestart_cleanup = FilePrestartCleanupGuard(stream)


def _fail(reason):
    raise Trap('OT715 file prestart ' + reason)


def _integer(value, minimum=0, maximum=None):
    return type(value) is int and minimum <= value and (maximum is None or value <= maximum)


def _history(stream):
    names = COUNTERS + tuple(n for n in EXTRA_COUNTERS if hasattr(stream, n))
    result = {n: getattr(stream, n) for n in names}
    result['cleanup'] = {n: getattr(stream.cleanup, n) for n in CLEANUP_COUNTERS}
    if any(not _integer(v) for n, v in result.items() if n != 'cleanup') or any(
            not _integer(v) for v in result['cleanup'].values()):
        _fail('normal lifecycle counters are malformed')
    return result


def _balanced(stream, *, inflight=None):
    history = _history(stream)
    count = history['starts']
    serviced = count - history.get('discarded_before_control', 0)
    return (stream.phase == 'idle' and stream.inflight == inflight
        and not getattr(stream, 'reply_pending', False)
        and serviced >= 0 and all(history[n] == serviced for n in ('controls', 'stops', 'releases'))
        and all(v == count for v in history['cleanup'].values())
        and stream.cleanup.candidate is None and stream.cleanup.queued == []
        and stream.cleanup.inflight is None
        and ('acknowledgements' not in history or history['acknowledgements'] + history['cancelled'] == serviced))


def _kind(stream, descriptor):
    if type(descriptor) is not bytes or len(descriptor) != 12 or descriptor[4] != 1:
        _fail('requires its original encoded-file descriptor')
    if descriptor[5] not in (1, 2) or not stream.admits(descriptor):
        _fail('descriptor is not an admitted original SEQ or VOX resource')
    return descriptor[5] - 1


def _shape(stream, token, *, cancel=False):
    fields = CANCEL_FIELDS if cancel else SETUP_FIELDS
    if type(token) is not dict or set(token) != fields:
        _fail('retained token fields changed')
    if (any(not _integer(getattr(stream, n)) for n in
            ('prestart_setups', 'prestart_cancellations', 'prestart_releases'))
            or not stream.prestart_releases <= stream.prestart_cancellations <= stream.prestart_setups
            or stream.prestart_cancellations - stream.prestart_releases > 1):
        _fail('retained cancellation counts changed')
    baseline = token.get('baseline')
    history = _history(stream)
    if (type(baseline) is not dict or set(baseline) != set(history)
            or any(not _integer(v) for n, v in baseline.items() if n != 'cleanup')
            or type(baseline['cleanup']) is not dict or set(baseline['cleanup']) != set(CLEANUP_COUNTERS)
            or any(not _integer(v) for v in baseline['cleanup'].values())):
        _fail('retained baseline counters are malformed')
    if (not _integer(token['generation'], 1) or token['generation'] != stream.prestart_setups
            or not _integer(token['request'], 0, 255)
            or not _integer(token['format'], 0, 1)
            or _kind(stream, token['descriptor']) != token['format']
            or type(token['native_descriptor']) is not bytes or len(token['native_descriptor']) != 12
            or token['native_descriptor'][:7] != token['descriptor'][:7]
            or token['native_descriptor'][8:] != token['descriptor'][8:]
            # Native source reads can consume zero, one or all requested
            # passes before the driver arm (Bird/Cow/Bass: 2/1/0). Bind the
            # observed count, while retaining every other descriptor byte.
            or not 0 <= token['native_descriptor'][7] <= token['descriptor'][7]
            or not _integer(token['stack'], 0x03000010, 0x031FFFD0) or token['stack'] & 3
            or type(token['allocation']) is not tuple or len(token['allocation']) != 3
            or any(not _integer(p, 0x03000000, 0x031FFFF0) or p & 3 for p in token['allocation'])
            or not _integer(token['cursor'], 0, 503)
            or not _integer(token['scalar'], 1, 0xFFFFFF)
            or type(token['parameters']) is not bytes or token['parameters'] != struct.pack(
                '<IHBB', token['scalar'], 0xFFFF, 0, token['request'])
            or type(token['reader']) is not bytes or len(token['reader']) != 8
            or type(token['body']) is not bytes or len(token['body']) != 22
            or token['body'][:10] != bytes.fromhex('1c0014002800092a0000')
            # CD8624 copies format, scalar and the trailing cache fields.
            # The three intervening bytes are retained unchanged; that
            # callback does not read them (native SEQ supplies both 3f007f
            # and 000000). Do not replace or interpret them as zero data.
            or token['body'][10] != token['format']
            or token['body'][14:18] != token['scalar'].to_bytes(4, 'little')
            or token['body'][18:] != bytes((0, 255, 255, token['request']))
            or not _integer(token['deadline'], 0, PERIOD - 1)
            or token['baseline'] != history):
        _fail('retained descriptor, request, allocation or normal history changed')
    control, ring, buffer = token['allocation']
    extents = sorted(((control, control + 16), (ring, ring + 12), (buffer, buffer + 504)))
    if buffer > 0x03200000 - 504 or any(a[1] > b[0] for a, b in zip(extents, extents[1:])):
        _fail('retained allocation bounds or overlap changed')
    pointer, amount, flags = struct.unpack('<IHH', token['reader'])
    source = stream.plan(token['descriptor'])
    body = source.source_body
    if (not 0x03000000 <= pointer <= 0x03200000 - amount or not 0 < amount <= min(1024, len(body))
            or flags != 0):
        _fail('retained file reader extent changed')
    if cancel and any(type(token[n]) is not bool for n in ('armed', 'returned', 'reserved', 'released')):
        _fail('retained cancellation flags changed')
    if cancel and (not _integer(token['cancel_deadline'], 0, PERIOD - 1) if token['armed']
                   else token['cancel_deadline'] is not None):
        _fail('retained cancellation deadline changed')


def _context(stream, address):
    m, cpu = stream.machine, stream.machine.cpu
    m.factory_fallback._context_guard(address)
    stream._code()
    if cpu.cpsr & 0x3F != 0x33 or m.u32(0x25D4) != 0x1B20:
        _fail('lacks its original callback task')
    return m, cpu


def _setup_clock(stream, *, radio=1):
    from . import file_sound_precontrol
    return file_sound_precontrol.matches_clock(stream, active=None, radio=radio)


def _source(stream, token, *, radio=1):
    m = stream.machine
    if not _balanced(stream):
        _fail('file source no longer owns a balanced fresh setup')
    allocation, ring = stream._ring(fresh=True)
    pointer, amount, _ = struct.unpack('<IHH', token['reader'])
    plan = stream.plan(token['descriptor'])
    body = plan.source_body
    if (allocation != token['allocation'] or ring[1] != 0 or ring[2] != ring[3]
            or ring[2] != token['cursor']
            or m.read(0x0307EBDC, 12) != token['native_descriptor']
            or m.read(0x0307EBAC, 8) != token['reader']
            or m.read(pointer, amount) != body[:amount]
            or m.u32(0x0307EBD0) != token['scalar']
            or m.read(0x0309872C, 8) != token['parameters']
            or m.read(0x0309872B, 1) != bytes((token['format'],))
            or m.read(0x0307EBE1, 1) != bytes((token['format'] + 1,))
            or m.read(0x03098738, 1) != b'\0' or not _setup_clock(stream, radio=radio)):
        _fail('lost its untouched file source, empty ring or clock ownership')


def _pending_wake_setup(stream, token):
    """Leave the proved post-C/RF Drum request to its native wake START.

    This is not a generic file cancellation lease. Check the existing wake
    origin and all live source/empty-ring witnesses before declining it.
    """
    from . import melody_wake
    m = stream.machine
    if (stream is not stream.guard.melody_stream or token['descriptor'] != melody_wake.DESCRIPTOR
            or stream.starts or stream.controls or stream.data_frames
            or m.read(0x03094FA3, 3) != bytes(3) or m.read(0x0307EB6C, 1) != b'\0'):
        return False
    origin = (stream.guard.radio_transport.copy_generations,
              melody_wake.release_proof(stream), token['descriptor'])
    melody_wake.origin_shape(stream, origin)
    _source(stream, token, radio=0)
    return True


def observe(stream, address):
    """Observe original setup/cancel enqueue returns; never schedule them."""
    m, cpu = stream.machine, stream.machine.cpu
    token = stream.prestart_cancel
    if address == 0x03CD85E4 and m.u32(cpu.reg(13) + 4) == 0x03CD8687:
        descriptor = stream.pending_descriptor
        if descriptor is None:
            return False
        m, cpu = _context(stream, address)
        if (not _balanced(stream) or stream.prestart_setup is not None
                or token is not None and not (token['released'] and token['returned'] and _cleanup_done(stream))
                or stream.prestart_cancellations != stream.prestart_releases
                or m.read(0x03098714, 2) != b'\1\1' or cpu.reg(5) != 0x03093D6C
                or m.u32(cpu.reg(13) + 12) != CALLER
                or m.read(0x03093DA8, 1) != b'\6'
                or m.read(0x03093DA4, 2) != bytes(2)
                or cpu.reg(4) != m.u32(0x03093DAC) or not _integer(cpu.reg(4), 0, PERIOD - 1)):
            _fail('setup lacks its original initial action6 arm')
        packet = m.u32(0x03093D6C)
        if packet & 3 or not 0x03000000 <= packet <= 0x031FFFE4:
            _fail('setup message outside RAM')
        allocation, ring = stream._ring(fresh=True)
        scalar = m.u32(0x0307EBD0)
        candidate = dict(generation=stream.prestart_setups + 1, descriptor=descriptor,
            native_descriptor=m.read(0x0307EBDC, 12), format=_kind(stream, descriptor),
            request=m.read(0x03098733, 1)[0], stack=cpu.reg(13), allocation=allocation,
            cursor=ring[2], scalar=scalar, parameters=m.read(0x0309872C, 8),
            reader=m.read(0x0307EBAC, 8), body=m.read(packet + 6, 22),
            baseline=_history(stream), deadline=cpu.reg(4))
        prior = stream.prestart_setups
        stream.prestart_setups += 1
        try:
            _shape(stream, candidate)
            if _pending_wake_setup(stream, candidate):
                stream.prestart_setups = prior
                return False
            _source(stream, candidate)
        except Exception:
            stream.prestart_setups = prior
            raise
        stream.prestart_setup, stream.prestart_cancel = candidate, None
        return True
    if address == 0x03CD86AA and stream.prestart_setup is not None:
        setup = stream.prestart_setup
        m, cpu = _context(stream, address)
        _shape(stream, setup)
        if (token is not None or not _balanced(stream) or cpu.reg(13) != setup['stack']
                or cpu.reg(14) != CALLER or tuple(cpu.reg(i) for i in (0, 1, 4, 5))
                   != (1, 0x03098714, 0x03098734, 0)
                or m.u32(cpu.reg(13) + 4) != 0x03093D6C
                or m.u32(cpu.reg(13) + 12) != CALLER or m.u32(0x03093D74) != 0x03CD8689
                or m.read(0x03098714, 2) != b'\1\1' or m.read(0x03093DA4, 2) != b'\1\0'):
            _fail('cancellation lacks its original state1 setup owner')
        _source(stream, setup)
        stream.prestart_cancel = dict(setup, armed=False, returned=False,
                                     reserved=False, released=False, cancel_deadline=None)
        return True
    # RELEASE retires native callback ownership. The signed cleanup token
    # can outlive that callback and another format can reuse its stack.
    if token is None or token['released']:
        return False
    if address == 0x03CD85E4 and cpu.reg(13) == token['stack'] - 8:
        m, cpu = _context(stream, address)
        _shape(stream, token, cancel=True)
        if (token['armed'] or token['reserved'] or token['released']
                or m.u32(cpu.reg(13) + 4) != 0x03CD86DF
                or m.read(0x03098714, 2) != b'\1\10'
                or m.read(0x03098737, 1) != b'\1' or m.read(0x03093DA8, 1) != b'\6'
                or cpu.reg(4) != m.u32(0x03093DAC) or not _integer(cpu.reg(4), 0, PERIOD - 1)):
            _fail('cancellation action6 arm changed')
        _source(stream, token)
        token.update(armed=True, cancel_deadline=cpu.reg(4))
        return True
    if address == 0x03CD86DE and cpu.reg(13) == token['stack']:
        m, cpu = _context(stream, address)
        _shape(stream, token, cancel=True)
        if token['returned'] or not token['armed'] or m.u32(cpu.reg(13) + 12) != CALLER:
            _fail('cancellation callback return changed')
        if not token['reserved']:
            _source(stream, token)
        token['returned'] = True
        return True
    return False


def handles_release(stream, packet):
    token = stream.prestart_cancel
    return (tuple(packet) == stream.RELEASE and token is not None
            and (not token['released'] or stream.inflight == stream.RELEASE))


def owns_retained_clock_release(stream):
    """Admit the real client5 decrement after a held VOX clock cancellation.

    The first START was abandoned by signed cleanup alone. A later, unstarted
    VOX cancellation reaches original CC193C before its RELEASE publication.
    Its native flag is already clear; the original counter has not decreased.
    """
    token, prior = getattr(stream, 'prestart_cancel', None), getattr(stream, 'precontrol_cancel', None)
    if token is None or prior is None or prior.get('completed') is not True:
        return False
    from . import file_sound_precontrol
    _shape(stream, token, cancel=True)
    if token['format'] != 1 or prior.get('format') != 1 or not file_sound_precontrol.validate_state(stream):
        return False
    m, cpu = stream.machine, stream.machine.cpu
    m.factory_fallback._context_guard(0x03C024AA)
    stream._code()
    sp = cpu.reg(13)
    if (not token['armed'] or not token['returned'] or token['reserved'] or token['released']
            or not _balanced(stream) or stream.pending_descriptor != token['descriptor']
            or stream.prestart_setup != {n: token[n] for n in SETUP_FIELDS}
            or not file_sound_precontrol.matches_clock(stream, active=False, pending_release=True)
            or m.read(0x03098714, 2) != b'\1\0' or m.read(0x0309870C, 8) != bytes(8)
            or m.read(0x0309872B, 1) != b'\1' or m.read(0x03098738, 1) != b'\0'
            or m.read(0x03098733, 1)[0] != token['request']
            or m.u32(0x0307EBD0) != token['scalar'] or m.read(0x0309872C, 8) != token['parameters']
            or m.read(0x03093DA4, 1) != b'\0' or m.read(0x03093DA8, 1) != b'\6'
            or m.u32(0x03093DAC) != token['cancel_deadline'] or m.u32(0x03093E50) >= PERIOD
            or cpu.cpsr & 0x3F != 0x33 or cpu.reg(0) != 5 or cpu.reg(1) != 0x030E33A2
            or cpu.reg(14) != 0x16CEF or sp & 3 or not 0x100 <= sp <= 0x031FFF90
            or m.u32(sp + 4) != 0x03CC1955 or m.u32(sp + 12) != 0x03CD8E7D
            or not m.factory_fallback._clock_cache(2)
            or not m.factory_fallback._vox_action_callback(False)):
        return False
    return True


def validate_release(stream, sources):
    from . import file_sound_precontrol
    token = stream.prestart_cancel
    if token is None:
        _fail('RELEASE has no cancellation owner')
    _shape(stream, token, cancel=True)
    stream._code()
    if token['reserved']:
        _reservation(stream, token)
        return True
    stream._sources(stream.RELEASE, sources, stream.RELEASE_SOURCES)
    m = stream.machine
    if (not token['armed'] or not token['returned'] or token['released']
            or stream.prestart_setup != {n: token[n] for n in SETUP_FIELDS}
            or not _balanced(stream) or stream.pending_descriptor != token['descriptor']
            or stream.prestart_cancellations != stream.prestart_releases
            or m.read(0x03098714, 2) != b'\1\0' or m.read(0x0309870C, 8) != bytes(8)
            or m.read(0x0309872B, 1) != bytes((token['format'],))
            or m.read(0x03098733, 1)[0] != token['request'] or m.read(0x03098738, 1) != b'\0'
            or m.read(0x03093DA4, 2) != bytes(2) or m.read(0x03093DA8, 1) != b'\6'
            or m.u32(0x03093DAC) != token['cancel_deadline'] or m.u32(0x03093E50) >= PERIOD
            or not m.factory_fallback._clock_cache(2)
            or not file_sound_precontrol.matches_clock(stream, active=False)):
        _fail('RELEASE precedes its one-use native state0 cleanup')
    return True


def reserve_release(stream):
    token = stream.prestart_cancel
    if token is None:
        _fail('RELEASE reservation is missing or repeated')
    _shape(stream, token, cancel=True)
    if token['reserved'] or token['released'] or not token['armed'] or not token['returned']:
        _fail('RELEASE reservation is missing or repeated')
    token['reserved'] = True
    stream.prestart_cancellations += 1


def receive_release(stream):
    token = stream.prestart_cancel
    if (token is None or not token['reserved'] or token['released']
            or stream.prestart_cancellations != stream.prestart_releases + 1
            or stream.inflight != stream.RELEASE or stream.delivered is not True):
        _fail('RELEASE delivery has no retained reservation')
    _shape(stream, token, cancel=True)
    # Native replacement can reuse other scratch fields. Retire only this
    # copied descriptor; no existing or successor DSP voice is stopped here.
    if stream.pending_descriptor != token['descriptor']:
        _fail('RELEASE descriptor owner changed before delivery')
    token['released'] = True
    stream.prestart_releases += 1
    stream.prestart_setup = None
    stream.pending_descriptor = None


def _reservation(stream, token, *, cleanup=False):
    box = stream.machine.dsp_mailbox
    packet = stream.CLEANUP if cleanup else stream.RELEASE
    if cleanup:
        pointer = (stream.prestart_cleanup.inflight if stream.prestart_cleanup.inflight is not None
                   else stream.prestart_cleanup.completed_pointer)
        if not _integer(pointer, stream.prestart_cleanup.QUEUE_BASE, stream.prestart_cleanup.QUEUE_END - 4):
            _fail('saved cleanup lost its original queue pointer')
        tail = pointer + 4 if pointer + 10 < stream.prestart_cleanup.QUEUE_END else stream.prestart_cleanup.QUEUE_BASE
        addresses = (pointer, pointer + 2, tail, tail + 2, tail + 4)
    else:
        addresses = stream.RELEASE_SOURCES
    if any(p is not None and (type(p) is not tuple or len(p) != len(packet)
            or any(not _integer(w, 0, 0xFFFF) for w in p)) for p in (box.packet, box.active)):
        _fail('saved packet words or extent changed')
    if (stream.inflight != packet or type(stream.delivered) is not bool
            or (stream.prestart_cleanup.completions == stream.prestart_cleanup.reserved
                if cleanup else token['released']) != stream.delivered
            or type(box.staged) is not dict or box.staged != dict(enumerate(packet))
            or any(type(i) is not int or type(w) is not int for i, w in box.staged.items())
            or type(stream.guard.transmitted_words) is not dict
            or stream.guard.transmitted_words != dict(enumerate(zip(addresses, packet)))
            or any(type(i) is not int or type(pair) is not tuple or len(pair) != 2
                   or any(type(n) is not int for n in pair)
                   for i, pair in stream.guard.transmitted_words.items())
            or not _integer(box.ticks) or not _integer(box.sequence, 0, 255)
            or box.reply is not None or box.reply_request is not None
            or type(box.reply_reads) is not set or box.reply_reads
            or box.sound_request is not None or box.sound_due is not None
            or box.sound_reply is not None
            or type(box.reply_ticks) is not int or box.reply_ticks != 2):
        _fail('saved RELEASE mailbox or source ownership changed')
    if box.packet == packet:
        if (box.active is not None or box.due is not None or stream.delivered
                or box.header != len(packet) << 8 | box.sequence):
            _fail('saved staged RELEASE extent changed')
    elif box.active == packet:
        if (box.packet is not None or not _integer(box.due, box.ticks, box.ticks + box.reply_ticks)
                or box.control != (0x0102 if cleanup else 0x0101)
                or box.header != len(packet) << 8 | ((box.sequence - 1) & 255)):
            _fail('saved active RELEASE extent changed')
    else:
        _fail('saved RELEASE lost its mailbox reservation')


def start_submitted(stream):
    """The caller first validates the real START; discard its unused witness."""
    token = stream.prestart_cancel
    if token is not None and not (token['released'] and token['returned'] and _cleanup_done(stream)):
        _fail('START overtakes its pending native cancellation')
    if stream.prestart_cancellations != stream.prestart_releases:
        _fail('START overtakes its undelivered RELEASE')
    stream.prestart_setup = stream.prestart_cancel = None


class FilePrestartCleanupGuard(KeySoundCleanupGuard):
    """The original1918 parameter/queue copy after an unstarted file release."""
    CANCEL_RETURN = 0x03C0461E

    def __init__(self, stream):
        super().__init__(stream)
        self.completed_pointer = None

    def reserve(self, pointer):
        super().reserve(pointer)
        self.completed_pointer = None

    def complete(self):
        pointer = self.inflight
        super().complete()
        self.completed_pointer = pointer

    def validate(self):
        super().validate()
        for start, end in ((0x03C04574, 0x03C04672), (0x03C468B0, 0x03C468B4)):
            expected = self.machine.firmware.data[start - 0x03A00000:end - 0x03A00000]
            if self.machine.read(start, end - start) != expected:
                _fail('original1918 parameter code changed')
        return True

    def parameter(self, uc, address, size, data):
        m, cpu, stream = self.machine, self.machine.cpu, self.stream
        if cpu.reg(14) != self.CANCEL_RETURN | 1:
            return
        self._context(address)
        token = stream.prestart_cancel
        if token is None:
            _fail('cleanup has no unstarted cancellation owner')
        _shape(stream, token, cancel=True)
        stack = cpu.reg(13)
        if (not _cleanup_producer_ready(stream, token)
                or self.candidate is not None or self.queued or self.inflight is not None
                or self.generation >= token['generation']
                or self.completions != stream.prestart_cancellations - 1
                or m.u32(0x25D4) != 0x19A0
                or tuple(cpu.reg(i) for i in (0, 1, 4, 5, 6, 7))
                   != (0, 0xFFFFFFE7, 0x0307EB94, 0x0307EB84, 0, 1)
                or m.read(0x0307EBE1, 1) != bytes((token['format'] + 1,))
                or m.read(0x0307EB9B, 1) != b'\10' or m.read(0x0307EBA1, 1) != b'\0'
                or m.read(0x0307EBA7, 1)[0] != (token['request'] + 1) & 255
                or m.read(0x03098714, 2) != bytes(2)
                or m.read(0x0309872B, 1) != bytes((token['format'],))
                or m.read(0x03098733, 1)[0] != token['request']
                or stack & 3 or not 0x03000028 <= stack <= 0x031FFFE0):
            _fail('cleanup lacks its original1918 released-file request')
        packet = m.u32(stack + 0x10)
        if (packet & 3 or not 0x03000000 <= packet <= 0x031FFFEC
                or m.read(packet + 12, 2) != b'\x18\x19'
                # CD8E3A reads the armed byte03098739 for the CD8E3C
                # notification, before CD8E42 clears it. Its argument1 is
                # independent of the file ID (the second native request is2).
                or m.read(packet + 16, 1) != b'\1'):
            _fail('cleanup lost its exact1918 cancellation argument')
        self.requests += 1
        self.generation = token['generation']
        self.candidate = (stack, False)

    def snapshot(self):
        return super().snapshot() | dict(limitation=
            'original1918 signed parameter copy for separately released unstarted file; no START/STOP/RX')


def _cleanup_done(stream):
    cleanup = stream.prestart_cleanup
    return (all(_integer(getattr(cleanup, n)) and getattr(cleanup, n) == stream.prestart_releases
                for n in ('requests', 'enqueued', 'reserved', 'completions'))
        and cleanup.candidate is None and cleanup.queued == [] and cleanup.inflight is None)


def _cleanup_producer_ready(stream, token):
    """The original signed producer can run during accepted RELEASE latency.

    The separate CLEANUP packet still waits for completed RELEASE. Retaining
    this producer neither delivers RELEASE early nor invents a DSP operation.
    """
    if not token['reserved'] or not token['armed'] or not token['returned']:
        return False
    if token['released']:
        return (stream.prestart_cancellations == stream.prestart_releases
                and _balanced(stream))
    box = stream.machine.dsp_mailbox
    if (stream.prestart_cancellations != stream.prestart_releases + 1
            or not _balanced(stream, inflight=stream.RELEASE)
            or stream.pending_descriptor != token['descriptor']
            or box.active != stream.RELEASE or box.packet is not None):
        return False
    _reservation(stream, token)
    return True


def owns_cleanup(stream):
    cleanup, token = stream.prestart_cleanup, stream.prestart_cancel
    return (cleanup.candidate is not None or bool(cleanup.queued) or cleanup.inflight is not None
            or token is not None and token['reserved'] and cleanup.generation < token['generation'])


def handles_cleanup(stream, packet):
    return tuple(packet) == stream.CLEANUP and stream.prestart_cancel is not None and (stream.inflight == stream.CLEANUP
        and (stream.prestart_cleanup.inflight is not None or stream.prestart_cleanup.completed_pointer is not None)
        or bool(stream.prestart_cleanup.queued))


def validate_cleanup(stream, sources):
    cleanup, token = stream.prestart_cleanup, stream.prestart_cancel
    cleanup.validate()
    if token is None:
        _fail('cleanup packet has no retained released-file owner')
    _shape(stream, token, cancel=True)
    if stream.inflight == stream.CLEANUP:
        _reservation(stream, token, cleanup=True)
        return True
    first = sources.get(0)
    pointer = first[0] if first else None
    if (not token['released'] or not token['returned'] or not token['reserved']
            or not _balanced(stream) or cleanup.candidate is not None
            or pointer is None or cleanup.queued != [pointer]
            or cleanup.generation != token['generation']
            or cleanup.enqueued != cleanup.reserved + 1
            or cleanup.completions != stream.prestart_releases - 1):
        _fail('cleanup lacks its one-use original signed queue token')
    tail = pointer + 4 if pointer + 10 < cleanup.QUEUE_END else cleanup.QUEUE_BASE
    stream._sources(stream.CLEANUP, sources, (pointer, pointer + 2, tail, tail + 2, tail + 4))
    stream.guard(stream.CLEANUP[2:])
    return True


def reserve_cleanup(stream, pointer):
    stream.prestart_cleanup.reserve(pointer)


def receive_cleanup(stream):
    if stream.inflight != stream.CLEANUP or stream.delivered is not True:
        _fail('cleanup delivery lacks its retained original transfer')
    stream.prestart_cleanup.complete()


def validate_state(stream):
    """Validate plain retained graph fields before replacing a saved phone."""
    try:
        if (any(not _integer(getattr(stream, n)) for n in
                ('prestart_setups', 'prestart_cancellations', 'prestart_releases'))
                or not stream.prestart_releases <= stream.prestart_cancellations <= stream.prestart_setups
                or stream.prestart_cancellations - stream.prestart_releases > 1):
            _fail('saved cancellation counts changed')
        setup, token = stream.prestart_setup, stream.prestart_cancel
        if setup is not None:
            _shape(stream, setup)
        if token is not None:
            _shape(stream, token, cancel=True)
            if (token['released'] and not token['reserved'] or token['reserved'] and not token['armed']
                    or token['returned'] and not token['armed']
                    or (setup is None) != token['released']
                    or setup is not None and setup != {n: token[n] for n in SETUP_FIELDS}
                    or stream.prestart_cancellations - stream.prestart_releases
                       != int(token['reserved'] and not token['released'])):
                _fail('saved cancellation phases changed')
            if token['reserved'] and (not token['released'] or stream.inflight == stream.RELEASE):
                _reservation(stream, token)
            elif not token['released']:
                if not _balanced(stream) or stream.pending_descriptor != token['descriptor']:
                    _fail('saved cancellation lost its unstarted descriptor')
                _source(stream, token)
        elif stream.prestart_cancellations != stream.prestart_releases or not _cleanup_done(stream):
            _fail('saved pending cancellation token is missing')
        if setup is not None and token is None:
            if not _balanced(stream) or stream.pending_descriptor != setup['descriptor']:
                _fail('saved setup lost its unstarted descriptor')
            _source(stream, setup)
        if setup is not None or token is not None:
            stream._code()
        cleanup = stream.prestart_cleanup
        if (not isinstance(cleanup, FilePrestartCleanupGuard) or cleanup.stream is not stream
                or cleanup.machine is not stream.machine
                or any(not _integer(getattr(cleanup, n)) for n in CLEANUP_COUNTERS)
                or not cleanup.completions <= cleanup.reserved <= cleanup.enqueued <= cleanup.requests <= stream.prestart_cancellations
                or cleanup.generation > stream.prestart_setups
                or cleanup.enqueued - cleanup.reserved > 1 or cleanup.reserved - cleanup.completions > 1
                or type(cleanup.queued) is not list or len(cleanup.queued) > 1
                or any(not _integer(p, cleanup.QUEUE_BASE, cleanup.QUEUE_END - 4) or p & 1 for p in cleanup.queued)):
            _fail('saved signed cleanup counters or graph changed')
        if cleanup.candidate is not None:
            candidate = cleanup.candidate
            if (type(candidate) is not tuple or len(candidate) != 2
                    or not _integer(candidate[0], 0x03000028, 0x031FFFE0) or candidate[0] & 3
                    or type(candidate[1]) is not bool or token is None
                    or not _cleanup_producer_ready(stream, token)
                    or cleanup.generation != token['generation']
                    or bool(cleanup.queued) != candidate[1]):
                _fail('saved signed cleanup producer changed')
        if cleanup.inflight is not None:
            if (not _integer(cleanup.inflight, cleanup.QUEUE_BASE, cleanup.QUEUE_END - 4)
                    or cleanup.inflight & 1 or cleanup.queued or stream.inflight != stream.CLEANUP
                    or token is None or not token['released'] or cleanup.generation != token['generation']):
                _fail('saved signed cleanup reservation changed')
            _reservation(stream, token, cleanup=True)
        elif stream.inflight == stream.CLEANUP and cleanup.completed_pointer is not None:
            if (stream.delivered is not True or cleanup.completions != cleanup.reserved
                    or token is None or not token['released'] or cleanup.generation != token['generation']):
                _fail('saved signed cleanup transfer has no owner')
            _reservation(stream, token, cleanup=True)
        if cleanup.queued and (token is None or not _cleanup_producer_ready(stream, token)
                              or cleanup.generation != token['generation']):
            _fail('saved signed cleanup queue lost its cancellation owner')
        if cleanup.completed_pointer is not None and (
                not _integer(cleanup.completed_pointer, cleanup.QUEUE_BASE, cleanup.QUEUE_END - 4)
                or cleanup.completed_pointer & 1 or token is None or not token['released']
                or stream.inflight != stream.CLEANUP or stream.delivered is not True):
            _fail('saved delivered cleanup pointer lost its transfer')
        if (setup is not None or token is not None or cleanup.candidate is not None
                or cleanup.queued or cleanup.inflight is not None or cleanup.completed_pointer is not None):
            cleanup.validate()
        return (token is not None and token['reserved'] and stream.inflight == stream.RELEASE
                or handles_cleanup(stream, stream.inflight or ()))
    except (Trap, AttributeError, KeyError, TypeError, ValueError) as error:
        raise ValueError('Saved OT715 file prestart ownership is malformed') from error
