"""Observed post-C cancellation wake plus the later native Drum.SEQ START.

The nine words remain one original, three-command mailbox transaction. This
origin owns one audio clock reference after native RF retirement; it neither
restarts the startup endpoint nor supplies a callback, RX or guest status.
"""
import struct
from types import SimpleNamespace

from phoneemu.errors import Trap
from .dsp_boot_stream import WAKE_RANGES
from .melody_resources import MelodyResources
from .sound_endpoint import SoundEndpoint
from .sound_cleanup import SoundCleanupGuard
from .sequence import decode_pitch_table
from .radio_resources import unretired_code_ranges


DESCRIPTOR = bytes.fromhex('07a3a39001010001ffff0100')
START = (0x0437,1,0x1CBA,0,0x04F5,0x1458,0x0200,0xFF)
WAKE_START = (0x013A,) + START
SOURCES = (0x03097922,) + tuple(base+2*i for base in (0x03093FA4,0x030979EE) for i in range(4))
TX_TICKS = 2
COUNTERS = ('starts', 'controls', 'data_frames', 'scheduled', 'replies',
            'acknowledgements', 'stops', 'releases', 'cancelled')
CLEANUP_COUNTS = ('requests', 'enqueued', 'reserved', 'completions', 'generation')
RANGES = ((0x03C041E6,0x03C04290),(0x03C03492,0x03C034F4),
          (0x03C054DA,0x03C054E6),(0x03CD8CD8,0x03CD8D66),
          (0x03C04574,0x03C046E2),
          (0x13080,0x13214),(0x62CC,0x6412))


def _fail(reason):
    raise Trap('OT715 post-cancel melody wake ' + reason)


def is_start(packet):
    """Classify the same native three commands; admission owns the ID."""
    return (type(packet) is tuple and len(packet) == 9
            and packet[:-2] == WAKE_START[:-2] and packet[-1] == 0xFF
            and type(packet[-2]) is int and 0 <= packet[-2] <= 0xFF00
            and packet[-2] & 255 == 0)


def start_packet(request):
    if type(request) is not int or not 0 <= request <= 255:
        _fail('requires a byte-sized native request')
    return (*WAKE_START[:-2],request << 8,0xFF)


def request_id(origin):
    # C045A2/A8/AA increments EBA7 after the original1918 cancellation;
    # C04692..9C advances it only for a matching native completion. The
    # captured C5 -> file6 transition uses the same byte-sized consumer as C1.
    return (origin[1][1]+1) & 255


def code(stream, *, retired=()):
    m=stream.machine
    # Fixed current-runtime ranges, independent of serialized expected caches.
    ranges=SoundEndpoint.RANGES + SoundCleanupGuard.RANGES + tuple((s,e,0x507188 if s < 0x03000000 else -0x03A00000)
                                       for s,e in RANGES + WAKE_RANGES)
    for start,end,delta in unretired_code_ranges(ranges, retired):
        if m.read(start,end-start) != m.firmware.data[start+delta:end+delta]:
            _fail(f'original code/resource changed at {start:#010x}')


def retired_history_ranges(stream):
    shutdown=stream.guard.shutdown
    if shutdown.powered_off is False:
        return ()
    retired=shutdown.retired_code_ranges()
    box=stream.machine.dsp_mailbox
    serviced = stream._serviced_count()
    if (stream.phase != 'idle' or stream.inflight is not None or stream.reply_pending is not False
            or stream.allocation is not None
            or serviced < 1 or type(stream.cleanup.completions) is not int
            or stream.cleanup.completions != stream.starts
            or any(type(v) is not int or v != serviced for v in
                   (stream.controls,stream.stops,stream.releases))
            or stream.acknowledgements+stream.cancelled != serviced
            or box.packet is not None or box.active is not None
            or box.sound_due is not None or box.sound_request is not None):
        _fail('terminal retirement has an unfinished file lifecycle')
    return retired


def plan(stream, descriptor):
    if type(descriptor) is not bytes or descriptor != DESCRIPTOR:
        _fail('requires the exact original single-pass A307 descriptor')
    # No saved _plans/_resources or expected-byte list owns the new renderer.
    result=MelodyResources(stream.machine.firmware.data).plan(descriptor,approximate=True)
    if (result.source != 0x90A3A307 or result.repeats != 1
            or result.tick_microseconds != 5208 or len(result.section_data) != 100
            or len(result.transport_data) != 112):
        _fail('original A307 plan changed')
    return result


def pitch_table(stream):
    offset=SoundEndpoint.PITCH_TABLE-0x03A00000
    return decode_pitch_table(stream.machine.firmware.data[offset:offset+24])


def release_proof(stream):
    key,box=stream.guard.key_sound_stream,stream.machine.dsp_mailbox
    token=key.prestart_released
    prior=token.get('prior') if type(token) is dict else None
    if prior is not None:
        from .key_sound_prestart import completed_prior
        completed_prior(key,prior,reserved=True)
    if (type(token) is not dict or any(token.get(n) is not True
            for n in ('armed','returned','reserved','released'))
            or any(type(token.get(n)) is not int for n in
                   ('generation','request','release_count','deadline','stack','starts'))
            or (token['generation'],token['release_count'],token['starts']) !=
               ((prior['row_generation']+1,1,prior['starts']) if prior is not None else (1,1,0))
            or not 0 <= token['request'] <= 255
            or not 0 <= token['deadline'] < 0x297000
            or token['stack'] & 3 or not 0x03000000 <= token['stack'] <= 0x031FFFF0
            or type(token.get('allocation')) is not tuple or len(token['allocation']) != 3
            or any(type(p) is not int or p & 3 or not 0x03000000 <= p < 0x03200000
                   for p in token['allocation'])
            or any(type(n) is not int or n != (prior['starts'] if prior is not None else 0) for n in
                   (key.starts,key.data_frames,key.replies,key.acknowledgements))
            or type(key.prestart_cancellations) is not int or type(key.prestart_releases) is not int
            or key.prestart_cancellations != key.prestart_releases or key.prestart_releases != 1
            or key.prestart_setup is not None or key.prestart_cancel is not None
            or key.prestart_publication is not None
            or type(box.radio_reset_completions) is not int or box.radio_reset_completions != 1
            or type(stream.guard.radio_reset_consumed) is not int or stream.guard.radio_reset_consumed != 1
            or stream.guard.radio_reset_inflight is not None
            or not stream.guard.radio_transport.calibration_start(retained=True)):
        _fail('lacks the completed native canceled-C and RF reset origin')
    vox=stream.guard.vox_stream
    # Games may already have used this native request counter. Their original
    # payload/EOF-or-cancellation/cleanup must be complete; counts never infer
    # a request ID. The existing validator checks the external resource again.
    try:
        vox.validate_state()
    except (ValueError,Trap) as error:
        _fail('preceding VOX ownership is incomplete or changed: ' + str(error))
    if (vox.phase != 'idle' or vox.inflight is not None or vox.pending_descriptor is not None
            or vox.cleanup.candidate is not None or vox.cleanup.queued or vox.cleanup.inflight is not None
            or any(type(n) is not int for n in
                   (vox.starts,vox.controls,vox.stops,vox.releases,vox.cleanup.completions))
            or not vox.starts==vox.controls==vox.stops==vox.releases==vox.cleanup.completions):
        _fail('preceding VOX lifecycle has not retired')
    return tuple(token[n] for n in ('generation','request','release_count','deadline','stack','allocation'))


def _previous_counts(origin):
    if len(origin) == 3:
        return 0, 0, 0, 0, 0
    counts = origin[3]
    if (type(counts) is not tuple or len(counts) != 5
            or any(type(value) is not int or value < 0 for value in counts)):
        _fail('preceding SEQ history has malformed counts')
    starts, frames, scheduled, acknowledged, discarded = counts
    if not discarded < starts or not acknowledged <= scheduled <= min(starts - discarded, frames):
        _fail('preceding SEQ history does not describe retired requests')
    return counts


def _progress(stream, origin):
    starts, frames, scheduled, acknowledged, discarded = _previous_counts(origin)
    if type(stream.discarded_before_control) is not int or stream.discarded_before_control != discarded:
        _fail('current request changed the retired SEQ cancellation count')
    serviced = starts - discarded
    prior = (starts, serviced, frames, scheduled, acknowledged, acknowledged,
             serviced, serviced, serviced - acknowledged)
    progress = {}
    for name, count in zip(COUNTERS, prior):
        value = getattr(stream, name)
        limit = 8 if name == 'data_frames' else 1
        if type(value) is not int or not count <= value <= count + limit:
            _fail('current request counters differ from preceding SEQ history')
        progress[name] = value - count
    cleanup = {}
    for name in CLEANUP_COUNTS:
        value = getattr(stream.cleanup, name)
        if type(value) is not int or not starts <= value <= starts + 1:
            _fail('saved cleanup counters changed')
        cleanup[name] = value - starts
    return SimpleNamespace(**progress), SimpleNamespace(**cleanup)


def capture_origin(stream, descriptor):
    """Prove the shutdown sound's origin and a fully retired prior preview."""
    origin = (stream.guard.radio_transport.copy_generations, release_proof(stream), descriptor)
    if stream.starts:
        origin += ((stream.starts, stream.data_frames, stream.scheduled, stream.acknowledgements,
                    stream.discarded_before_control),)
    origin_shape(stream, origin)
    progress, cleanup = _progress(stream, origin)
    if (stream.wake_origin is not None or stream.phase != 'idle' or stream.inflight is not None
            or stream.allocation is not None or stream.reply_pending or stream.precontrol_cancel is not None
            or stream.cleanup.candidate is not None or stream.cleanup.queued or stream.cleanup.inflight is not None
            or any(vars(progress).values()) or any(vars(cleanup).values())):
        _fail('preceding SEQ lifecycle has not retired')
    if stream.starts:
        request, payload = stream.request_id, stream.payload
        if (type(request) is not int or not 0 <= request <= 255
                or type(stream.descriptor) is not bytes or not stream.admits(stream.descriptor)
                or type(payload) is not bytes or len(payload) % 14 or len(payload) // 14 > stream.data_frames
                or type(stream.origin) is not int or not 0 <= stream.origin < 504
                or type(stream.read_cursor) is not int
                or stream.read_cursor != (stream.origin + len(payload)) % 504):
            _fail('preceding SEQ preview lacks its original source and consumed ring history')
        transport = stream.plan().transport_data
        cancelled = stream.cancelled and stream.cancel_candidate == (stream.starts, request)
        complete = payload == transport and stream.scheduled and stream.acknowledgements
        if not transport.startswith(payload) or not (cancelled or complete):
            _fail('preceding SEQ preview lacks its original completion or cancellation')
    return origin


def origin_shape(stream, origin):
    code(stream,retired=retired_history_ranges(stream))
    if (type(origin) is not tuple or len(origin) not in (3, 4) or type(origin[0]) is not int
            or origin[0] != 1 or origin[0] != stream.guard.radio_transport.copy_generations
            or type(origin[1]) is not tuple or len(origin[1]) != 6
            or origin[1] != release_proof(stream)):
        _fail('retained generation or cancellation ownership changed')
    # Equality alone must not let True/False replace retained native integers.
    if any(type(v) is not int for v in origin[1][:5]) or (
            type(origin[1][5]) is not tuple or any(type(v) is not int for v in origin[1][5])):
        _fail('retained cancellation requires typed native fields')
    _previous_counts(origin)
    return plan(stream,origin[2])


def validate_start(stream, packet):
    if not is_start(tuple(packet)):
        _fail('requires its exact nine-word shutdown file request')
    origin = capture_origin(stream, stream.pending_descriptor)
    result = plan(stream, origin[2])
    m,box=stream.machine,stream.machine.dsp_mailbox
    if (tuple(packet) != start_packet(request_id(origin))
            or m.read(0x0307EBA7,1)[0] != request_id(origin)):
        _fail('file request differs from the completed native C cancellation')
    endpoint=stream.guard.sound_endpoint
    staging,size,consumed,next_staging,next_size,next_consumed=struct.unpack('<IHHIHH',m.read(0x0307EBAC,16))
    if (box.boot_stream_completions != 1 or stream.guard.sound_endpoint.request_id != 0
            or stream.guard.sound_endpoint.acknowledgements != 1
            or endpoint.started is not True or endpoint.reply_pending is not False
            or type(endpoint.payload) is not bytes or endpoint.payload != result.transport_data
            or endpoint.packets != 8 or endpoint.completions != 1
            or box.stream_data_completions != 8 or box.stream_control_completions != 1
            or box.stream_stop_completions != 1 or box.stream_release_completions != 1
            or box.sound_cleanup_completions != 1
            or box.selector != 6 or box.audio_setup != (0x8300,0)
            or m.read(0x03094FA4,2) != b'\1\0' or m.read(0x0307EB6C,1) != b'\1'
            or m.read(0x03093996,1) != b'\0' or m.read(0x03093965,1) != b'\0'
            or m.read(0x03094F9A,1) != b'\1' or m.read(0x03094F9E,1) != b'\0'
            or m.read(0x03097922,2) != b'\x3a\1'
            or m.read(0x03093DA4,1) != b'\1'
            or tuple(int.from_bytes(m.read(0x030986B4+2*i,2),'little') for i in range(3))
                != stream.guard.radio_transport.owners
            or any(m.read(0x0308432C+16*h,16) != bytes(16) for h in stream.guard.radio_transport.owners)
            or staging & 3 or next_staging & 3
            or not 0x03000000 <= staging <= 0x03200000-100
            or not 0x03000000 <= next_staging <= 0x03200000-100
            or abs(staging-next_staging) < 100
            or (size,consumed,next_size,next_consumed) != (100,0,0,0)
            or m.read(staging,100) != result.section_data):
        _fail('native wake, retired RF, or original file staging differs')
    return origin


def validate_state(stream):
    origin=getattr(stream,'wake_origin',None)
    if origin is None:
        compound=lambda p: type(p) is tuple and len(p)==9 and p[0]==0x013A
        box=stream.machine.dsp_mailbox
        token=stream.guard.key_sound_stream.prestart_released
        successor=((token['request']+1)&255 if type(token) is dict
                   and type(token.get('request')) is int else None)
        owned=(stream.request_id == successor and successor is not None and stream.descriptor == DESCRIPTOR
               and (stream.stops != stream._serviced_count() or stream.releases != stream.stops
                    or stream.cleanup.completions != stream.starts))
        if (getattr(stream,'wake_epoch',None) is not None or owned
                or any(compound(p) for p in (stream.inflight,box.packet,box.active))):
            _fail('saved compound has no retained origin')
        return
    result=origin_shape(stream,origin)
    box=stream.machine.dsp_mailbox
    request=request_id(origin)
    progress, cleanup = _progress(stream, origin)
    owner = (_previous_counts(origin)[0] + 1, request)
    if (stream.descriptor != DESCRIPTOR or type(stream.request_id) is not int or stream.request_id != request
            or stream.phase not in ('idle','started','controlled','reply','acknowledged','stopped','released')
            or type(stream.payload) is not bytes or len(stream.payload) != 14*progress.data_frames
            or not result.transport_data.startswith(stream.payload)
            or stream.playback_ticks != (result.score.duration_us*5200+2_999_999)//3_000_000
            or type(stream.playback_ticks) is not int or type(stream.rendered) is not bool
            or type(stream.reply_pending) is not bool or type(stream.delivered) is not bool
            or stream.output_error is not None and type(stream.output_error) is not str):
        _fail('saved parsed resource, phase or output ownership changed')
    epoch=getattr(stream,'wake_epoch',None)
    if (progress.controls > progress.starts or progress.stops > progress.starts
            or progress.releases > progress.stops
            or progress.acknowledgements+progress.cancelled > progress.starts
            or progress.data_frames and progress.controls != 1
            or progress.scheduled != int(progress.data_frames == 8)):
        _fail('saved lifecycle counters do not own the retained DATA')
    if (type(stream.origin) is not int or not 0<=stream.origin<504
            or type(stream.read_cursor) is not int
            or stream.read_cursor!=(stream.origin+14*progress.data_frames)%504):
        _fail('saved consumed ring cursor changed')
    if progress.releases:
        if stream.allocation is not None:
            _fail('saved released allocation remains owned')
    else:
        allocation=stream.allocation
        if (type(allocation) is not tuple or len(allocation)!=3
                or any(type(p) is not int for p in allocation)
                or any(p&3 or not 0x03000000<=p<=0x03200000-n
                       for p,n in zip(allocation,(16,12,504)))):
            _fail('saved stream allocation changed')
        extents=sorted((p,p+n) for p,n in zip(allocation,(16,12,504)))
        if any(a[1]>b[0] for a,b in zip(extents,extents[1:])):
            _fail('saved stream allocations overlap')
    if progress.scheduled:
        terminal=(0x093C,*struct.unpack('<7H',result.transport_data[-14:]),0x0400)
        delivering=(stream.inflight==terminal and stream.delivered)
        limit=box.ticks+(TX_TICKS if delivering else 0)
        if (type(epoch) is not int or epoch < 0 or epoch > limit
                or len(stream.payload) != 112 or progress.starts != 1 or progress.controls != 1
                or type(stream.terminal) is not tuple or stream.terminal != terminal
                or any(type(w) is not int for w in stream.terminal)):
            _fail('saved EOF has no accepted native transport epoch')
        if stream.reply_pending:
            for p in (box.sound_request,box.sound_reply,box.reply_request,box.reply):
                if p is not None and (type(p) is not tuple or any(type(w) is not int for w in p)):
                    _fail('saved native B7 requires typed original words')
            if (box.sound_request == stream.terminal and box.sound_reply == (0x02B7,request)):
                if type(box.sound_due) is not int or box.sound_due != epoch+stream.playback_ticks:
                    _fail('saved native sequence deadline changed')
            elif box.reply_request != stream.terminal or box.reply != (0x02B7,request):
                _fail('saved EOF has no pending or published native B7')
    elif epoch is not None or stream.rendered or stream.reply_pending:
        _fail('saved playback precedes accepted complete DATA')
    _phase(stream, progress, cleanup, owner)
    _retained_transfer(stream, result, progress, cleanup, owner)


def _phase(stream, progress, cleanup, owner):
    """A phase owns the accepted transitions, including transient delivery."""
    if (not cleanup.completions <= cleanup.reserved <= cleanup.enqueued <= cleanup.requests
            or cleanup.generation > progress.starts):
        _fail('saved cleanup counters changed')
    started = (progress.starts == 1 and progress.stops == progress.releases == 0
               and progress.acknowledgements == progress.replies == progress.cancelled == 0)
    completed = (progress.starts == progress.controls == progress.stops == 1
                 and progress.acknowledgements + progress.cancelled == 1 and not stream.reply_pending)
    valid = {
        'idle': (not any(vars(progress).values()) and not stream.reply_pending
                 and stream.inflight == start_packet(owner[1]) and not stream.delivered
                 or completed and progress.releases == cleanup.completions == 1),
        'started': started and progress.controls == progress.data_frames == progress.scheduled == 0
                   and not stream.reply_pending,
        'controlled': started and progress.controls == 1 and progress.data_frames < 8
                      and progress.scheduled == 0 and not stream.reply_pending,
        'reply': started and progress.controls == progress.scheduled == 1 and progress.data_frames == 8
                 and stream.reply_pending,
        'acknowledged': (progress.starts == progress.controls == progress.scheduled == 1
                         and progress.acknowledgements == progress.replies == 1
                         and progress.data_frames == 8 and progress.stops == progress.releases == progress.cancelled == 0
                         and not stream.reply_pending),
        'stopped': completed and progress.releases == 0,
        'released': completed and progress.releases == 1 and cleanup.completions == 0,
    }.get(stream.phase, False)
    if not valid or progress.replies != progress.acknowledgements:
        _fail('saved phase does not own its accepted lifecycle')
    candidate = stream.cancel_candidate
    if candidate is not None and (type(candidate) is not tuple or len(candidate) != 2
                                 or any(type(v) is not int for v in candidate) or candidate != owner):
        _fail('saved cancellation generation changed')
    if progress.cancelled and candidate != owner:
        _fail('saved cancellation has no original callback token')


def _retained_transfer(s, result, progress, cleanup, owner):
    packet=s.inflight
    if packet is None:
        return
    box=s.machine.dsp_mailbox
    if (type(packet) is not tuple or any(type(w) is not int or not 0<=w<=0xFFFF for w in packet)
            or type(box.reply_ticks) is not int or box.reply_ticks!=TX_TICKS
            or type(box.ticks) is not int or box.ticks<0
            or type(box.sequence) is not int or not 0<=box.sequence<=255):
        _fail('saved transfer requires typed original words and delay')
    done=s.delivered
    strobe=0x0101
    if packet==start_packet(owner[1]):
        addresses=SOURCES;strobe=0x0103
        legal=s.phase==('started' if done else 'idle') and progress.starts==int(done)
    elif packet==s.CONTROL:
        addresses=s.CONTROL_SOURCES
        legal=s.phase==('controlled' if done else 'started') and progress.controls==int(done)
    elif len(packet)==9 and packet[0]==0x093C:
        addresses=s.DATA_SOURCES
        offset=len(s.payload)-(14 if done else 0)
        data=result.transport_data[offset:offset+14] if offset>=0 else b''
        expected=(0x093C,*struct.unpack('<7H',data),0x0400) if len(data)==14 else None
        legal=packet==expected and s.phase in (('controlled','reply') if done else ('controlled',))
    elif packet==s.STOP:
        addresses=s.CONTROL_SOURCES
        legal=(s.phase=='stopped' if done else s.phase=='acknowledged'
               or s.phase in ('controlled','reply') and s.cancel_candidate==owner)
    elif packet==s.RELEASE:
        addresses=s.RELEASE_SOURCES
        legal=s.phase in ('released','idle') if done else s.phase=='stopped'
    elif packet==s.CLEANUP:
        pointer=s.cleanup.inflight
        if done:
            # complete() retires the queue token; retained sources still own
            # the publication after the native slot can be reused.
            first=s.guard.transmitted_words.get(0)
            pointer=first[0] if type(first) is tuple and len(first)==2 else None
        if (type(pointer) is not int or pointer&1
                or not s.cleanup.QUEUE_BASE<=pointer<=s.cleanup.QUEUE_END-4):
            _fail('saved cleanup lacks its original queue reservation')
        tail=pointer+4 if pointer+10<s.cleanup.QUEUE_END else s.cleanup.QUEUE_BASE
        addresses=(pointer,pointer+2,tail,tail+2,tail+4);strobe=0x0102
        legal=(s.phase in ('stopped','idle') and cleanup.completions==1 if done
               else s.phase in ('stopped','released') and cleanup.reserved==1
               and cleanup.completions==0 and cleanup.generation==1)
    else:
        _fail('saved transfer is outside the owned lifecycle')
    if not legal:
        _fail('saved transfer does not match accepted bytes and phase')
    staged=box.staged;sources=s.guard.transmitted_words
    if (type(staged) is not dict or staged!=(dict(enumerate(packet)) if not done else {})
            or any(type(i) is not int or type(w) is not int for i,w in staged.items())
            or type(sources) is not dict or sources!=dict(enumerate(zip(addresses,packet)))
            or any(type(i) is not int or type(p) is not tuple or len(p)!=2
                   or any(type(v) is not int for v in p) for i,p in sources.items())
            or type(box.header) is not int or type(box.control) is not int):
        _fail('saved transfer source or staged words changed')
    for p in (box.packet,box.active):
        if p is not None and (type(p) is not tuple or any(type(w) is not int for w in p)):
            _fail('saved mailbox words require original integer types')
    if box.packet==packet:
        valid=(box.active is None and box.due is None and not done
               and box.header==(len(packet)<<8|box.sequence))
    elif box.active==packet:
        valid=(box.packet is None and type(box.due) is int and box.ticks<=box.due<=box.ticks+TX_TICKS
               and not done and box.control==strobe
               and box.header==(len(packet)<<8|((box.sequence-1)&255)))
    else:
        valid=(done and box.packet is None and box.active is None and box.due is None
               and box.control==0 and box.header==(len(packet)<<8|((box.sequence-1)&255)))
    if not valid:
        _fail('saved transfer mailbox phase or delay changed')
