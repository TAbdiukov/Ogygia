"""One-use original state1 cancellation before generated-tone START.

The native setup-arm witness owns the packed row. A later replacement may
already have repacked the shared source when cancellation executes. This
path completes only the real RELEASE transport; no stream, reply or1919
cleanup is invented for a request the DSP never received.
"""
import struct

from phoneemu.errors import Trap


CALLER = 0x03CB515B
FIRST_START_TX_TICKS = 2  # Existing virtual mailbox delay for this observed route.
PUBLICATION_RANGES = ((0x03C03492,0x03C034F4),(0x03C0384C,0x03C03854),
                      (0x03C054DA,0x03C054E6),(0x03CD91B6,0x03CD91D6))
SEND_PREEMPTION_RANGES = ((0x03C3C950,0x03C3C958),(0x03C43150,0x03C4315A),
                         (0x03C430D8,0x03C430E2),(0x03C42412,0x03C4241C),
                         (0xA978,0xA982))
FILE_CANCEL_RANGE = (0x03C0423C,0x03C04244)
PRIOR_FIELDS = ('starts','row_generation','request_id','allocation','start_cursor','read_cursor','start_retained',
                'audio_source_offset','audio_transport_cursor','audio_epoch','audio_owner',
                'excitation_seed','audio_sample_rate','playback_ticks','terminal')


def _prior_shape(stream, prior):
    """Retain a naturally completed C cue, not its freed RAM.

    Infrared -> Tools -> C completes this DATA/1919 lifecycle before the
    second Home C publishes generation2. A later row can use the same strictly
    balanced natural history. No cancelled or partial predecessor
    is promoted to this new publication origin.
    """
    from .key_sound_synthesis import CUE_PACKED_PARAMETERS, decode_generated_key
    packet=(0x093C,*struct.unpack('<7H',CUE_PACKED_PARAMETERS.ljust(14,b'\0')),0x0400)
    if (type(prior) is not dict or set(prior) != set(PRIOR_FIELDS)
            or type(prior['starts']) is not int or prior['starts'] <= 0
            or type(prior['row_generation']) is not int or prior['row_generation'] != prior['starts']
            or type(prior['request_id']) is not int or not 0 <= prior['request_id'] <= 255
            or type(prior['allocation']) is not tuple or len(prior['allocation']) != 3
            or any(type(p) is not int or p & 3 or not 0x03000000 <= p < 0x03200000
                   for p in prior['allocation'])
            or any(type(prior[n]) is not int for n in
                   ('start_cursor','read_cursor','start_retained','audio_source_offset',
                    'audio_transport_cursor','audio_epoch','excitation_seed','audio_sample_rate','playback_ticks'))
            or (prior['start_cursor'],prior['read_cursor'],prior['start_retained'],
                prior['audio_source_offset'],prior['audio_transport_cursor']) != (0,14,0,0,8)
            or not 0 <= prior['audio_epoch'] <= stream.machine.dsp_mailbox.ticks
            or type(prior['audio_owner']) is not tuple or prior['audio_owner'] != (prior['starts'],prior['request_id'])
            or any(type(v) is not int for v in prior['audio_owner'])
            or prior['excitation_seed'] != stream._seed(prior['starts'],prior['request_id'])
            or prior['audio_sample_rate'] != 22050
            or type(prior['terminal']) is not tuple or prior['terminal'] != packet
            or any(type(v) is not int for v in prior['terminal'])
            or prior['playback_ticks'] != (decode_generated_key(CUE_PACKED_PARAMETERS).duration_us*5200+2_999_999)//3_000_000):
        raise Trap('OT715 prestart preceding natural C DATA ownership changed')
    if prior['audio_epoch']+prior['playback_ticks'] > stream.machine.dsp_mailbox.ticks:
        raise Trap('OT715 prestart preceding natural C gate has not completed')


def _prior_counters(stream, baseline, *, started=False):
    cleanup=stream.cleanup
    return (type(baseline) is int and baseline > 0
            and type(stream.starts) is int and stream.starts == baseline+int(started)
            and all(type(n) is int and n == baseline for n in
                (stream.controls,stream.data_frames,stream.replies,
                 stream.acknowledgements,stream.stops,stream.releases,
                 cleanup.requests,cleanup.enqueued,cleanup.reserved,cleanup.completions,cleanup.generation))
            and all(type(n) is int and n == 0 for n in
                    (stream.cancelled,stream.discarded_before_data,stream.superseded,
                     stream.superseded_generation,stream.cancelled_generation,
                     stream.started_update_completions,stream.prestart_update_completions))
            and cleanup.candidate is None and cleanup.queued == [] and cleanup.inflight is None
            and stream.cancel_candidate is None and stream.replacement_setup is None
            and stream.started_update is None and stream.started_configured is None
            and stream.prestart_update is None)


def completed_prior(stream, prior, *, reserved=False):
    """Check the retained predecessor without reading its released ring."""
    from .key_sound_synthesis import CUE_PACKED_PARAMETERS
    _prior_shape(stream,prior)
    row = prior['row_generation']+int(reserved)
    box=stream.machine.dsp_mailbox
    reply=(0x02B7,prior['request_id'])
    candidate=stream.prestart_cancel if stream.prestart_cancel is not None else stream.prestart_released
    if reserved:
        if (type(candidate) is not dict or candidate.get('reserved') is not True
                or type(candidate.get('released')) is not bool
                or type(candidate.get('generation')) is not int or candidate['generation'] != row
                or type(candidate.get('request')) is not int or not 0 <= candidate['request'] <= 255
                or candidate.get('prior') != prior):
            raise Trap('OT715 prestart preceding C has no owned cancellation reservation')
        _prior_shape(stream,candidate['prior'])
        counts=(1,int(candidate['released']))
    else:
        counts=(0,0)
    if (type(stream.prestart_cancellations) is not int or type(stream.prestart_releases) is not int
            or (stream.prestart_cancellations,stream.prestart_releases) != counts):
        raise Trap('OT715 prestart preceding C cancellation phase counters changed')
    current={n:getattr(stream,n) for n in PRIOR_FIELDS}
    current['row_generation']=prior['row_generation']
    _prior_shape(stream,current)  # Typed equality cannot accept bools as integers.
    if (not _prior_counters(stream,prior['starts']) or stream.phase != 'idle' or stream.reply_pending is not False
            or type(stream.row_generation) is not int or stream.row_generation != row
            or stream.source != CUE_PACKED_PARAMETERS or stream.audio_data != CUE_PACKED_PARAMETERS
            or stream.fifo != b'' or stream.audio_cancelled is not False
            or box.sound_request == prior['terminal'] or box.reply_request == prior['terminal']
            or box.sound_reply == reply or box.reply == reply
            or any(getattr(stream,n) != prior[n] for n in PRIOR_FIELDS if n != 'row_generation')
            or stream.inflight not in (None,stream.RELEASE,stream.WAKE_RELEASE)):
        raise Trap('OT715 prestart preceding C lifecycle is not naturally complete')
    return True


def _setup_fields(candidate):
    return {n:candidate[n] for n in ('generation','request','stack','allocation')
            + (('prior',) if 'prior' in candidate else ())}


def _separate_file_cancel_return(stream, token):
    """A native1905 cancellation shares the setup producer's send return.

    This observed2A08 return grants no setup, transport or completion ownership.
    The earlier2A09 proof remains unchanged for its eventual native receiver.
    """
    m,cpu=stream.machine,stream.machine.cpu
    stack=cpu.reg(13)
    if (cpu.reg(15) != 0x03C034F2 or cpu.cpsr & 0x3F != 0x33
            or cpu.reg(0) != 0 or stack == token['stack'] or stack & 3
            or not 0x03000000 <= stack <= 0x031FFFD8
            or m.u32(0x25D4) != 0x19A0
            or tuple(cpu.reg(i) for i in (4,5,6,7)) != (0x0307EB84,0x0307EB84,0x0307EBE8,0x1905)
            or m.u32(stack+4) != 0x03C04243
            or m.u32(stack+32) != 0x1905 or m.u32(stack+36) != 0x9983
            or m.read(0x0307EB9B,1) != b'\x07'):
        return False
    start,end=FILE_CANCEL_RANGE
    if m.read(start,end-start) != m.firmware.data[start-0x03A00000:end-0x03A00000]:
        raise Trap('OT715 prestart original1905 cancellation caller changed')
    return True


def _queued_candidate_receiver(stream, token):
    """The native worker can run before the producer's successful return.

    The menu capture retains the sender inside its original send/context-switch
    chain. A queued body alone does not authorize this preempted candidate.
    """
    m,cpu=stream.machine,stream.machine.cpu
    stack=token['stack']
    if (cpu.reg(15) != 0x03CD85E4 or cpu.cpsr & 0x3F != 0x33
            or m.u32(0x25D4) != 0x1B20 or cpu.reg(5) != 0x03093D6C
            or m.u32(cpu.reg(13)+4) != 0x03CD8687
            or m.u32(cpu.reg(13)+12) != CALLER
            or m.u32(0x03093D6C) != token['node']
            or m.read(token['node']+6,22) != token['body']
            or not m.read(token['node']+5,1)[0] & 0x80
            or m.read(stream.SOURCE,8) != token['source']
            or m.u32(0x19A0+0x14) != stack-0x80
            or tuple(m.u32(stack+offset) for offset in (-0x60,-0x5C,-0x54,-0x44,-0x34,-0x20,-0xC,-4,4))
            != (0x03C3C957,0x03C43159,0x03C430E1,0x03C4241B,0xA981,
                token['node'],0x03CD91BD,0x03C034F3,0x03C054E1)):
        return False
    for start,end in SEND_PREEMPTION_RANGES:
        delta=0x507188 if start < 0x03000000 else -0x03A00000
        if m.read(start,end-start) != m.firmware.data[start+delta:end+delta]:
            raise Trap('OT715 prestart original queued-send preemption code changed')
    return True


def _reserved_first_start(stream, token, *, received=False):
    """Submitted START owns the consumed setup before starts increments.

    The native message may already be freed. Retain only the exact accepted
    source/request and staged or active mailbox transaction, never its heap.
    """
    box=stream.machine.dsp_mailbox
    packet=stream.inflight
    prior=token.get('prior')
    if prior is not None:
        _prior_shape(stream,prior)
    baseline=prior['starts'] if prior is not None else 0
    if (type(packet) is not tuple or any(type(w) is not int for w in packet)
            or not stream.is_start(packet) or packet[6] >> 8 != token['request']
            or type(stream.starts) is not int or stream.starts != baseline+int(received)
            or prior is not None and not _prior_counters(stream,baseline,started=received)
            or prior is not None and (stream.excitation_seed !=
                                      (stream._seed(baseline+1,token['request']) if received else prior['excitation_seed'])
                                      or stream.terminal != prior['terminal']
                                      or type(stream.prestart_cancellations) is not int
                                      or type(stream.prestart_releases) is not int
                                      or stream.prestart_cancellations != 0 or stream.prestart_releases != 0)
            or type(stream.row_generation) is not int or stream.row_generation != token['generation']
            or type(stream.request_id) is not int or stream.request_id != token['request']
            or stream.source != token['source'] or stream.fifo != token['source']
            or stream.start_retained != 0 or stream.audio_source_offset != 0
            or stream.audio_transport_cursor != 0 or stream.audio_data != b''
            or stream.phase != ('started' if received else 'idle')
            or stream.delivered is not received or stream.reply_pending
            or stream.prestart_cancel is not None
            or type(box.sequence) is not int or not 0 <= box.sequence <= 255
            or type(box.ticks) is not int or box.ticks < 0
            or type(box.reply_ticks) is not int or box.reply_ticks != FIRST_START_TX_TICKS
            or type(box.staged) is not dict
            or any(type(i) is not int or type(w) is not int for i,w in box.staged.items())
            or box.staged != dict(enumerate(packet))
            or type(stream.guard.transmitted_words) is not dict
            or any(type(i) is not int or type(pair) is not tuple or len(pair) != 2
                   or any(type(n) is not int for n in pair)
                   for i,pair in stream.guard.transmitted_words.items())
            or stream.guard.transmitted_words != dict(enumerate(zip(stream.START_SOURCES,packet)))):
        return False
    for value in (box.packet,box.active):
        if value == packet and (type(value) is not tuple or any(type(w) is not int for w in value)):
            return False
    if box.packet == packet:
        return (box.active is None and box.due is None
                and box.header == len(packet)<<8 | box.sequence)
    return (box.active == packet and box.packet is None and type(box.due) is int
            and box.ticks <= box.due <= box.ticks+box.reply_ticks
            and box.control == 0x0102
            and box.header == len(packet)<<8 | ((box.sequence-1)&255))


def validate_publication(stream):
    token = stream.prestart_publication
    if token is None:
        return
    from .key_sound_synthesis import CUE_PACKED_PARAMETERS
    fields={'generation','request','node','body','source','stack','phase'}
    if (type(token) is not dict or set(token) not in (fields,fields | {'prior'})
            or type(token['generation']) is not int or token['generation'] <= 0
            or 'prior' not in token and token['generation'] != 1
            or type(token['request']) is not int or not 0 <= token['request'] <= 255
            or type(token['node']) is not int or token['node'] & 3
            or not 0x03000000 <= token['node'] <= 0x031FFFE4
            or type(token['stack']) is not int or token['stack'] & 3
            or not 0x03000000 <= token['stack'] <= 0x031FFFD0
            or type(token['body']) is not bytes or len(token['body']) != 22
            or token['body'][:10] != bytes.fromhex('1c0014002800092a0000')
            or token['body'][10] != 0 or token['body'][14:18] != (5000).to_bytes(4,'little')
            or token['body'][18:] != bytes((0,255,255,token['request']))
            or type(token['source']) is not bytes or token['source'] != CUE_PACKED_PARAMETERS
            or token['phase'] not in ('candidate','published','consumed')
            or stream.machine.factory_fallback.key_sound_resources.packed < token['generation']):
        raise Trap('OT715 prestart native setup publication ownership changed')
    if 'prior' in token:
        _prior_shape(stream,token['prior'])
        if token['generation'] != token['prior']['row_generation']+1:
            raise Trap('OT715 prestart new C row differs from its natural predecessor')
        # Before submitting the new START, all accepted predecessor bytes and
        # natural completion counters still belong to the same retained cue.
        if token['phase'] in ('candidate','published'):
            completed_prior(stream,token['prior'])
        elif stream.starts == token['prior']['starts']:
            if not stream.is_start(stream.inflight or ()):
                completed_prior(stream,token['prior'],reserved=stream.row_generation == token['generation'])
        elif not _reserved_first_start(stream,token,received=True):
            raise Trap('OT715 prestart consumed publication changed its natural START baseline')
    for start,end in PUBLICATION_RANGES:
        if stream.machine.read(start,end-start) != stream.machine.firmware.data[start-0x03A00000:end-0x03A00000]:
            raise Trap('OT715 prestart original setup publication code changed')
    m,cpu=stream.machine,stream.machine.cpu
    if token['phase'] == 'candidate':
        if not _queued_candidate_receiver(stream,token) and (
                cpu.reg(15) not in (0x03C034EE,0x03C034F2) or cpu.reg(13) != token['stack']
                or cpu.reg(0) != (token['node'] if cpu.reg(15) == 0x03C034EE else 0)
                or m.u32(token['stack']+4) != 0x03C054E1
                or m.read(token['node']+6,22) != token['body']):
            raise Trap('OT715 prestart candidate publication lacks its native send boundary')
    elif token['phase'] == 'published':
        if (m.read(token['node']+6,22) != token['body'] or not m.read(token['node']+5,1)[0] & 0x80
                or m.read(stream.SOURCE,8) != token['source'] or stream.row_generation >= token['generation']):
            raise Trap('OT715 prestart published message has no queued native owner')
    else:
        setup=stream.prestart_setup
        if setup is None and stream.inflight == stream.WAKE_RELEASE and stream.delivered:
            released=stream.prestart_cancel if stream.prestart_cancel is not None else stream.prestart_released
            if (type(released) is dict and released.get('released') is True
                    and released.get('reserved') is True and released.get('armed') is True
                    and type(stream.prestart_releases) is int
                    and stream.prestart_cancellations == stream.prestart_releases == 1):
                setup=released
        started=(stream.starts == (token['prior']['starts']+1 if 'prior' in token else 1) and stream.request_id == token['request']
                 and stream.row_generation == token['generation'] and stream.source == token['source'])
        if started and 'prior' in token and (not _prior_counters(stream,token['prior']['starts'],started=True)
                or type(stream.prestart_cancellations) is not int or type(stream.prestart_releases) is not int
                or stream.prestart_cancellations != 0 or stream.prestart_releases != 0):
            raise Trap('OT715 prestart accepted START changed its preceding natural counters')
        if not started and not _reserved_first_start(stream,token) and (
                            type(setup) is not dict or type(setup.get('generation')) is not int
                            or type(setup.get('request')) is not int
                            or setup.get('generation') != token['generation']
                            or setup.get('request') != token['request']):
            raise Trap('OT715 prestart consumed publication has no matching setup or START owner')


def publication(stream, address):
    """Observe a built2A09 and successful original send; never enqueue it."""
    from .key_sound_synthesis import CUE_PACKED_PARAMETERS
    m,cpu,key = stream.machine,stream.machine.cpu,stream.machine.factory_fallback.key_sound_resources
    if address == 0x03C034EE:
        if (key.last_selector != 1 or m.read(0x0307EBE1,1) != b'\3'
                or m.u32(cpu.reg(13)+4) != 0x03C054E1):
            return
        if key.packed != 1 and (stream.phase != 'idle' or key.packed != stream.row_generation+1
                               or not _prior_counters(stream,stream.starts)
                               or stream.source != CUE_PACKED_PARAMETERS
                               or stream.audio_data != CUE_PACKED_PARAMETERS):
            return  # Existing cancelled-prefix/replacement routes own their own setup.
        stream._code()
        node,stack = cpu.reg(0),cpu.reg(13)
        prior=None
        if key.packed > 1:
            stream.validate_audio_state()
            prior={n:getattr(stream,n) for n in PRIOR_FIELDS}
            completed_prior(stream,prior)
        if (stream.prestart_publication is not None
                or prior is None and (stream.starts or stream.row_generation)
                or stream.prestart_setup is not None or stream.prestart_cancel is not None
                or stream.prestart_released is not None
                or stream.prestart_cancellations != 0 or stream.prestart_releases != 0
                or cpu.cpsr & 0x3F != 0x33 or m.u32(0x25D4) != 0x19A0
                or stack & 3 or int.from_bytes(m.read(stack+40,2),'little') != 0x1922
                or int.from_bytes(m.read(stack+44,2),'little') != 0x9983
                or cpu.reg(4) != 0x0307EBA4 or node & 3 or not 0x03000000 <= node <= 0x031FFFE4
                or m.read(node+27,1) != m.read(0x0307EBA7,1)
                or m.read(stream.SOURCE,8) != CUE_PACKED_PARAMETERS
                or key.last_source != CUE_PACKED_PARAMETERS):
            raise Trap('OT715 prestart setup publication lacks its exact native C generation and1922 caller')
        stream.prestart_publication=dict(generation=key.packed,request=m.read(node+27,1)[0],
            node=node,body=m.read(node+6,22),source=CUE_PACKED_PARAMETERS,stack=stack,phase='candidate')
        if prior is not None:
            stream.prestart_publication['prior']=prior
        validate_publication(stream)
    elif stream.prestart_publication is not None:
        validate_publication(stream)
        token=stream.prestart_publication
        if _separate_file_cancel_return(stream,token):
            return
        if (cpu.reg(13) != token['stack'] or cpu.reg(0) != 0
                or m.u32(cpu.reg(13)+4) != 0x03C054E1
                or token['phase'] != 'consumed' and m.read(token['node']+6,22) != token['body']):
            raise Trap('OT715 prestart setup publication lacks its successful unchanged native send')
        if token['phase'] == 'candidate':
            token['phase']='published'
        m.trace('dsp','key_setup_published',generation=token['generation'],request=token['request'],
                source=token['source'].hex(),node=token['node'])


def _published_owner(stream, request):
    token=stream.prestart_publication
    if token is None:
        return False
    validate_publication(stream)
    return ((token['phase'] in ('published','consumed')
             or token['phase'] == 'candidate' and _queued_candidate_receiver(stream,token))
            and token['request'] == request
            and stream.machine.read(stream.SOURCE,8) == token['source'])


def owns_setup_message(stream, address):
    """Identify the current generated setup despite a later file descriptor.

    Descriptor copying can precede consumption of the earlier queued2A09.
    Its published node/body, not the replacement descriptor, owns this arm.
    The ordinary key observer still proves the complete live setup context.
    """
    m, cpu = stream.machine, stream.machine.cpu
    if (address != 0x03CD85E4 or m.read(0x03098714, 2) != b'\1\1'
            or m.factory_fallback.key_sound_resources.packed <= stream.row_generation
            or m.u32(cpu.reg(13) + 4) != 0x03CD8687):
        return False
    token = stream.prestart_publication
    if (type(token) is not dict or token.get('phase') not in ('candidate', 'published')
            or type(token.get('node')) is not int or m.u32(0x03093D6C) != token['node']):
        return False
    return (_published_owner(stream, m.read(0x03098733, 1)[0])
            and m.read(token['node'] + 6, 22) == token['body'])


def _retired_radio(stream, request):
    if not _published_owner(stream,request):
        return False
    m,guard=stream.machine,stream.guard
    box=m.dsp_mailbox
    radio=guard.radio_transport
    return (radio.calibration_start(retained=True) and type(box.radio_reset_completions) is int
            and box.radio_reset_completions == 1 and type(guard.radio_reset_consumed) is int
            and guard.radio_reset_consumed == 1 and guard.radio_reset_inflight is None
            and tuple(int.from_bytes(m.read(0x030986B4+2*i,2),'little') for i in range(3)) == radio.owners
            and all(m.read(0x0308432C+16*h,16) == bytes(16) for h in radio.owners)
            and m.read(0x03094FA4,2) == bytes(2) and m.read(0x0307EB6C,1) == b'\0')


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
    valid = (m.read(stream.SOURCE, 8) == stream.current_source()
             and m.read(0x0307EBAC, 8) == struct.pack('<IHH', stream.SOURCE, 8, 0)
             and (m.read(0x0307EBE1, 1) == b'\3'
                  or m.read(0x0307EBE1,1) == b'\1' and _published_owner(stream,request))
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
    publication_owned = _published_owner(stream,request)
    if publication_owned:
        token=stream.prestart_publication
        if (token['phase'] not in ('candidate','published') or m.u32(0x03093D6C) != token['node']
                or m.read(token['node']+6,22) != token['body']):
            raise Trap('OT715 prestart setup receiver differs from its published native message')
    radio_clock = (m.read(0x03094FA4,2) == b'\0\1' and m.read(0x0307EB6C,1) == b'\1')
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
            or not (radio_clock or _retired_radio(stream,request))
            or m.read(0x03093DA4, 2) != bytes(2)
            or m.read(0x03093DA8, 1) != b'\6'
            or deadline != m.u32(0x03093DAC) or deadline >= 0x297000):
        raise Trap('OT715 prestart setup lacks its original new-row action6 arm')
    allocation = _source(stream, request)
    stream.prestart_setup = dict(generation=key.packed, request=request,
                                 stack=cpu.reg(13), allocation=allocation)
    if publication_owned and 'prior' in stream.prestart_publication:
        stream.prestart_setup['prior']=stream.prestart_publication['prior']
    if publication_owned:
        stream.prestart_publication['phase']='consumed'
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
            or not ((m.read(0x03094FA4,2) == b'\0\1' and m.read(0x0307EB6C,1) == b'\1')
                    or _retired_radio(stream,setup['request']))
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


def validate_release(stream, sources, *, wake=False):
    packet=stream.WAKE_RELEASE if wake else stream.RELEASE
    expected=stream.WAKE_RELEASE_SOURCES if wake else stream.RELEASE_SOURCES
    stream._sources(packet, sources, expected)
    candidate, m = stream.prestart_cancel, stream.machine
    if (candidate is None or not candidate['armed'] or candidate['reserved'] or candidate['released']
            or stream.prestart_setup != _setup_fields(candidate)
            or candidate['generation'] <= stream.row_generation
            or m.factory_fallback.key_sound_resources.packed < candidate['generation']
            or stream.prestart_cancellations != stream.prestart_releases
            or stream.inflight is not None or stream.reply_pending
            or _source(stream, candidate['request']) != candidate['allocation']):
        raise Trap('OT715 prestart release lacks its one-use original cancellation')
    retired=_retired_radio(stream,candidate['request'])
    if wake:
        from .dsp_boot_stream import validate_wake_code
        validate_wake_code(stream.guard)
        if (not retired or not candidate['returned']
                or m.read(0x03094F9A,2) != b'\1\1'
                or m.read(0x03094F9E,1) != b'\0'
                or m.read(0x03093996,1) != b'\0'
                or m.read(0x03098624,1) != b'\1'
                or m.read(0x03097922,2) != b'\x3a\1'):
            raise Trap('OT715 prestart wake release lacks its original retired-RF wake producer')
    stream._action(0, 6, 0, released=True, retired=retired)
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


def received(stream, *, keep_publication=False):
    candidate = stream.prestart_cancel
    if (candidate is None or not candidate['reserved'] or candidate['released']
            or stream.prestart_cancellations != stream.prestart_releases + 1):
        raise Trap('OT715 prestart release completion lacks its retained transaction')
    candidate['released'] = True
    stream.prestart_releases += 1
    stream.prestart_setup = None
    if not keep_publication:
        stream.prestart_publication = None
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
        owns_release = (not candidate['released'] and stream.inflight in (stream.RELEASE,stream.WAKE_RELEASE)
            and not stream.delivered
            and stream.prestart_cancellations == release_count + 1
            and stream.prestart_setup == _setup_fields(candidate))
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
