"""Recognize early no-SIM SOS audio requests and keep their finite native receipts."""
import struct

from phoneemu.errors import Trap

from .analog_audio_power_request import PORT
from .virtual_wt_stop_service import FRAME_SP, _digest
from .voice_dac_standalone import KEY as STANDALONE_VOICE


SOS_VOICE_SERVICE_INTERVAL = 160_000  # Measured virtual AM service interval.
PENDING_SOS_AM = struct.pack('<20I', 0x10, 0, 4, 3, 0x08184AF9, 0x20040, 0x080D97F5, 0,
    0x08184AF9, 0x20040, 0x08184E05, 0, *([0]*8))
PENDING_SOS_QUEUE = struct.pack('<10I', 3, 3, PORT, 0xFF, PORT, 0, PORT, 0xFF, 0, 0)


def voice_source(owner, cursor):
    from .voice_dac_route_requests import checked_analog_record

    analog = owner._analog()
    record = analog.get('captured_voice_dac_route_request')
    if not isinstance(record, dict):
        return None
    source = checked_analog_record(record)['proof']
    if (STANDALONE_VOICE not in source or source['am_queue'][:4] != (0x12, 0, cursor, cursor)
            or source['register_queue'][:2] != (cursor, cursor)
            or analog.get('authored_configuration_word') != 0x13
            or analog.get('partial_control_word') != dict(representative=0x13, known_mask=0x1F, unknown_mask=0xFFE0)
            or analog.get('mcu_voice_dac_route_requests') != 1):
        return None
    return source


def live_voice_stop(owner, cursor):
    source = voice_source(owner, cursor)
    if source is None or owner._ordinary(0x712C6, 4) != b'\xee\x36\xee\x36':
        return False
    parameter = 0x127D8
    ilm = bytes.fromhex('252441007a150100d827010000000000')
    am, queue = source['am_queue'], source['register_queue']
    return (owner._ordinary(0x735C, 8) == '112\0'.encode('utf-16le')
            and owner._ordinary(0x28078, 16) == ilm
            and owner._u32(FRAME_SP + 0x54) == parameter
            and owner._u32(FRAME_SP + 0x5C) == 0x28078
            and owner._ordinary(parameter, 36) == struct.pack('<9I',
                0x240001, 0, 0x082929AC, 0x84, 0x11, 0, 0, ((cursor // 2) + 1) << 16 | 2, 0x2C0401)
            and owner._ordinary(0x45BAC, 80) == struct.pack('<20I', *am)
            and owner._ordinary(0x45B7C, 40) == struct.pack('<10I', *queue)
            and owner._ordinary(0x45B74, 8) == bytes(8)
            and am[4+2*(cursor-2):4+2*cursor] == (0x08184AF9, 0x20040, 0x08184E05, 0)
            and queue[2+2*((cursor-1)&3):4+2*((cursor-1)&3)] == (PORT, 0x13))


def pending_second_voice_stop(owner):
    """Capture the queued VoiceOn that the CPU has not yet executed."""
    am = owner._ordinary(0x45BAC, 80)
    queue = owner._ordinary(0x45B7C, 40)
    if (am != PENDING_SOS_AM or queue != PENDING_SOS_QUEUE
            or owner._ordinary(0x45B74, 8) != bytes.fromhex('0001000000000000')
            or owner._ordinary(0x712C6, 4) != b'\xee\x36\xee\x36'
            or owner._ordinary(0x735C, 8) != '112\0'.encode('utf-16le')):
        return None
    packet = owner._ordinary(0x28078, 16)
    address = int.from_bytes(packet[8:12], 'little')
    from .wt_cycle_object import _replacement_shape
    if (address != 0x127D8 or not _replacement_shape(packet, owner._ordinary(address, 36),
            owner._ordinary(FRAME_SP, 0x98))):
        return None
    start, size = 0x080D9740, 0x50
    offset = start - 0x08000000
    if owner._ordinary(start, size) != owner._image[offset:offset + size]:
        return None
    return dict(am_queue_hex=am.hex(), register_queue_hex=queue.hex())


def published_second_voice_stop(owner, pending):
    """Join the older pre-store request to the actual subsequently consumed item."""
    source = voice_source(owner, 4)
    if source is None:
        return None
    am = list(struct.unpack('<20I', bytes.fromhex(pending['am_queue_hex'])))
    queue = list(struct.unpack('<10I', bytes.fromhex(pending['register_queue_hex'])))
    am[0], am[3] = 0x12, 4
    queue[0], queue[1], queue[8], queue[9] = 4, 4, PORT, 0x13
    if (tuple(am) != source['am_queue'] or tuple(queue) != source['register_queue']
            or owner._ordinary(0x45BAC, 80) != struct.pack('<20I', *am)
            or owner._ordinary(0x45B7C, 40) != struct.pack('<10I', *queue)
            or source['device_tick'] <= owner._request['commit_device_tick']
            or before_voice_analog(owner._analog(), source) is None):
        return None
    return dict(cursor=4, source_sha256=_digest(source))


def before_voice_analog(analog, source):
    before = dict(analog)
    before.pop('captured_voice_dac_route_request')
    before.pop('mcu_voice_dac_route_requests')
    before.update(authored_configuration_word=0xFF,
                  partial_control_word=dict(representative=0x1F, known_mask=0x1F, unknown_mask=0xFFE0))
    return before if _digest(before) == source.get('source_analog_history_sha256') else None


def voice_stop_receipt(owner, cursor):
    if not live_voice_stop(owner, cursor):
        return None
    return dict(cursor=cursor, source_sha256=_digest(voice_source(owner, cursor)))


def retained_voice(state, cursor):
    request = state.get('request')
    record = request.get('sos_voice_stop') if isinstance(request, dict) else None
    return (isinstance(record, dict) and set(record) == {'cursor', 'source_sha256'}
            and type(record['cursor']) is int and record['cursor'] == cursor
            and type(record['source_sha256']) is str and len(record['source_sha256']) == 64
            and all(c in '0123456789abcdef' for c in record['source_sha256'])
            and state.get('captured_pending_vbi839') is None)


def consumed_voice_off(owner, cursor):
    return (owner._ordinary(0x45BAC, 16) == struct.pack('<4I', 2, 0, cursor + 1, cursor + 1)
            and owner._ordinary(0x45BAC + 16 + 8 * cursor, 8) == struct.pack('<2I', 0x080D97F5, 0)
            and owner._ordinary(0x45B77, 2) == b'\0\1')


def native_voice_end(owner, cursor, ordinal):
    if 'sos_voice_stop' not in (owner._request or {}):
        return False
    authority = owner._sherif()
    publication = dict(operation=ordinal + '_partial_audio_ctrl2_clear',
                       address=0x5800037E, width=2, pc=0x080D985C, known_mask=3, unknown_mask=0xFFFC)
    if (not retained_voice(owner.snapshot(), cursor)
            or owner._event != 7 or owner._completed != 7 or owner._stage != 7
            or len(owner._inputs) != 7 or not (owner._tick_done and owner._hisr_done)
            or owner._ordinary(owner._object_address(), 2) != b'\x02\0'
            or not consumed_voice_off(owner, cursor)
            or authority.get('partial_words', {}).get(0x5800037E) !=
                dict(representative=0, known_mask=3, unknown_mask=0xFFFC)
            or authority.get('counts', {}).get(ordinal + '_audio_ctrl2_clears') != 1
            or authority.get('recent', ()).count(publication) != 1
            or owner._regs(4) != owner._object_address() or owner._regs(6) != 2
            or owner._regs(14) != 0x081CA423):
        raise Trap('Unsupported OT208 SOS MIDI stop: native end-store or masked clear evidence changed')
    owner._code()
    owner._known_control(3)
    return True


def early_keytone(machine, stage, *, address=None, width=None, value=None, pc=None):
    """Use one approved virtual keypad-tone exchange after the actual SOS replacement."""
    from .virtual_keytone_start import (ADDRESS, IDLE_PC, REQUEST_PC, POLL_PC, SLEEP_CALL,
        SLEEP_RETURN, FRAME_SP as SP, MED_TCB, KERNEL_CLOCK, CODE_WINDOWS, SAVED_RETURNS, SETUP_WRITES)

    owner = machine.opaque_voice_analog_nonzero_read
    receipt = owner._receipt if owner is not None else None
    if (machine.profile.audio_cycle_policy != 'virtual-request-cycles' or not isinstance(receipt, dict)
            or 'early_notification' not in receipt):
        return None
    events = receipt.get('early_keytone', [])
    if events and events[-1]['stage'] == 'reply':
        return None
    if stage == 'store' and events and len(events) >= 3:
        count = machine.board.sherif.counts['writes']
        if address == ADDRESS or count != receipt.get('early_keytone_write_cursor', 0) + 1:
            raise Trap('Unsupported OT208 early SOS keytone: control was rewritten or its accepted write history has a gap')
        receipt['early_keytone_write_cursor'] = count
        return None
    if stage in ('read', 'pre', 'store') and address != ADDRESS:
        return None
    if stage == 'read' and pc not in (IDLE_PC, POLL_PC):
        return None
    if stage in ('pre', 'store') and (not events or pc != REQUEST_PC):
        return None
    if stage == 'instruction':
        if not events or pc not in (SLEEP_CALL, SLEEP_RETURN):
            return None
        stage = 'sleep' if pc == SLEEP_CALL else 'wake'

    def require(condition, detail):
        if not condition:
            raise Trap('Unsupported OT208 early SOS keytone: ' + detail)

    sherif = machine.board.sherif
    regs = machine.cpu.reg
    read = machine.read
    serial = receipt['cycle_serial']
    count = sherif.counts['writes']
    tick = machine.device_clock()
    kernel = struct.unpack('<I', read(KERNEL_CLOCK, 4))[0]
    if stage == 'read':
        stage = 'idle' if pc == IDLE_PC else 'poll' if len(events) == 3 else 'reply'
    order = ('idle', 'pre', 'store', 'poll', 'sleep', 'wake', 'reply')
    require(len(events) < len(order) and stage == order[len(events)],
            'fresh request, store, poll or native wait history changed')
    require(regs(15) == pc and regs(13) == SP and (width is None or width == 2)
        and read(0x40006594, 4) == struct.pack('<I', MED_TCB)
        and read(MED_TCB + 0xC, 8) == struct.pack('<I', 0x5441534B) + b'MED\0'
        and read(0x45BAC, 16) == struct.pack('<4I', 0x12, 0, serial*2 + 2, serial*2 + 2)
        and read(0x12748, 4) == b'\x03\0\x01\x64'
        and all(read(SP + offset, 4) == struct.pack('<I', word) for offset, word in SAVED_RETURNS)
        and read(SP + 0x6C, 0x24) == struct.pack('<9I',
            0x082929AC, 0x84, 2, 0, 0x082929AC, 2, 0x84, 0x11, 0x081B62D3)
        and read(SP + 0x94, 4) == struct.pack('<I', 0x127D8),
        'the fresh MED frame, active Wood asset or native queue changed')
    for base, size in CODE_WINDOWS:
        offset = base - 0x08000000
        require(read(base, size) == owner._image[offset:offset + size], 'native keytone or sleep code changed')

    word = 3 if stage in ('idle', 'pre') else 1
    require(sherif.known_words.get(ADDRESS) == word and sherif.word_known_mask(ADDRESS) == 0xFFFF,
            'the authoritative MCU control word changed')
    frame = _digest(read(SP, 0x60).hex())
    if events:
        require(events[0]['frame'] == frame and tick >= events[-1]['device_tick']
            and count == receipt['early_keytone_write_cursor'] + int(stage == 'store'),
            'the request frame, clock or accepted SHERIF write cursor changed')
    if stage == 'idle':
        suffix = [dict(operation='write', address=port, width=2, pc=writer) for port, writer in SETUP_WRITES]
        require(tuple(regs(n) for n in range(6)) == (0x58000440, 1, 1, 1, 0x58000400, 0)
            and list(sherif.recent)[-len(suffix):] == suffix, 'the new native parameter setup is absent')
    elif stage in ('pre', 'store'):
        require((value, width, regs(0), regs(4), regs(5)) == (1, 2, 1, 0x58000400, 0),
                'the fresh native control1 store changed')
        if stage == 'store':
            require(sherif.recent[-1] == dict(operation='write', address=ADDRESS, width=2, pc=pc),
                    'the native control1 store was not accepted')
    elif stage == 'sleep':
        require((regs(0), regs(4), regs(5)) == (2, 0x2BD, 0), 'the native Sleep2 call changed')
    elif stage == 'wake':
        require((regs(4), regs(5)) == (0x2BD, 0) and tick > events[-1]['device_tick']
            and 2 <= ((kernel - events[-1]['kernel_clock']) & 0xFFFFFFFF) < 0x80000000,
            'the actual native Sleep2 timer has not elapsed')
    else:
        require((regs(0), regs(4), regs(5)) == (0x58000400, 0x2BD, int(stage == 'reply')),
                'the native authored poll or first wake iteration changed')
        if stage == 'reply':
            require(read(MED_TCB + 0x18, 1) == b'\0' and read(MED_TCB + 0x74, 4) == bytes(4)
                and read(MED_TCB + 0x7C, 8) == struct.pack('<2I', 0, MED_TCB), 'MED is not runnable')
    events.append(dict(stage=stage, pc=pc, device_tick=tick, kernel_clock=kernel, write_count=count, frame=frame))
    receipt['early_keytone'] = events
    receipt['early_keytone_write_cursor'] = count
    return {'idle': 0, 'pre': True, 'poll': 1, 'reply': 2}.get(stage)


def early_followup(owner, serial, *, live):
    """Join the native stop-by-string to the prior early replacement and voice queue."""
    from .wt_cycle_object import _string_packet_shape
    from .voice_dac_route_requests import checked_analog_record

    machine = getattr(owner._read, '__self__', None)
    reader = getattr(machine, 'opaque_voice_analog_nonzero_read', None)
    receipt = reader._receipt if reader is not None else None
    if (not isinstance(receipt, dict) or receipt.get('cycle_serial') != serial - 1
            or len(receipt.get('early_keytone', ())) != 7):
        return None
    retained = (owner._pre or {}).get('native_call_stop')
    if live and (owner._regs(13) != 0x27FEC or owner._ordinary(0x28078, 6) != bytes.fromhex('252441007c15')):
        return None
    if not live and not isinstance(retained, dict):
        return None
    if live:
        packet = owner._ordinary(0x28078, 16)
        local = int.from_bytes(packet[8:12], 'little')
        if not 0 < local <= 0x100000 - 6 or local & 3:
            return None
        parameter, frame = owner._ordinary(local, 6), owner._ordinary(0x27FEC, 0x90)
    else:
        try:
            native = retained['native_packet']
            packet, parameter, frame = (bytes.fromhex(native[k]) for k in ('ilm', 'parameter', 'frame'))
        except (KeyError, ValueError, TypeError) as error:
            raise Trap('Malformed OT208 early SOS stop-by-string receipt') from error
    # Only +4 is written by the producer; +5 is retained padding.
    if not _string_packet_shape(packet, parameter, frame):
        return None
    if live:
        code, size = 0x0810B8A0, 0x22
        offset = code - 0x08000000
        if owner._ordinary(code, size) != owner._image[offset:offset + size]:
            return None
    previous = machine.virtual_second_wt_stop_service if serial == 3 else machine.virtual_third_wt_stop_service
    voice = checked_analog_record(owner._analog()['captured_voice_dac_route_request'])
    source = voice['proof']
    if (not retained_voice(previous.snapshot(), (serial - 1) * 2)
            or receipt['stop_request_sha256'] != _digest(previous._request)
            or receipt['voice_analog_request_sha256'] != _digest(voice)
            or _digest(source) != previous._request['sos_voice_stop']['source_sha256']):
        return None
    cursor = source['am_queue'][2]
    am, queue = list(source['am_queue']), list(source['register_queue'])
    am[2] = am[3] = cursor + 2
    index = 4 + 2 * cursor
    am[index:index+4] = [0x080D97F5, 0, 0x08184AF9, 0x20040]
    for slot in (queue[0], queue[0] + 1, queue[0] + 2):
        q = 2 + 2 * (slot & 3)
        queue[q:q+2] = [PORT, 0x13]
    queue[0] += 3
    queue[1] += 2
    evidence = dict(tag='native-med-stop-with-standalone-voice-v1', frame_sp=0x27FEC,
        voice_analog_request_sha256=_digest(voice), early_sos_start_sha256=_digest(receipt['early_keytone']),
        native_packet=dict(ilm=packet.hex(), parameter=parameter.hex(), frame=frame.hex()),
        am_before_hex=struct.pack('<20I', *am).hex(),
        register_queue_before_hex=struct.pack('<10I', *queue).hex())
    evidence['evidence_sha256'] = _digest(evidence)
    if live and (owner._ordinary(0x45BAC, 80).hex() != evidence['am_before_hex']
            or owner._ordinary(0x45B7C, 40).hex() != evidence['register_queue_before_hex']
            or owner._ordinary(0x45B74, 8) != bytes(8)
            or owner._ordinary(0x712C6, 4) != b'\xee\x36\xee\x36'
            or owner._ordinary(0x735C, 8) != '112\0'.encode('utf-16le')):
        return None
    return evidence
