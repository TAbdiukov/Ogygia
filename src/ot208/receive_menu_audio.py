"""Join periodic receive reads to the live menu owner's native AM callback."""
import struct

from phoneemu.errors import Trap
from .native_receive_job_cancellation import digest

QUEUE = 0x45BAC
PLAY, OFF = (0x08184AF9, 0x20040), (0x080D97F5, 0)
STOP_KEY = 'runtime_shutdown_sha256'
SECOND_QUEUED_OFF = (0x10, 0, 4, 3)
SECOND_CONSUMED_OFF = (0, 0, 4, 4)
SECOND_CALLBACKS = (*PLAY, *OFF, *PLAY, *OFF)
THIRD_PENDING_PLAY = (0, 0, 5, 4)


def require(ok, detail):
    if not ok:
        raise Trap('Unsupported OT208 receive with menu audio: ' + detail)


def matches(row, fields):
    return isinstance(row, dict) and all(type(row.get(k)) is type(v) and row[k] == v for k, v in fields.items())


def sources(machine):
    manager = machine.audio_runtime_epochs
    if manager is None:
        return None
    row = manager.active
    if row.stop._request is None:
        return None
    return dict(stop=row.stop.snapshot(), program=row.program.snapshot(),
        am_before=row.stop._am_before.hex(), control=machine.board.sherif.word_known_mask(0x5800041C),
        authored=machine.board.sherif.known_words.get(0x5800041C))


def queue(owner):
    return struct.unpack('<20I', owner._ordinary(QUEUE, 80))


def expected_queue(baseline, cursor, *, state, callback, consumed):
    words = list(baseline)
    after = (cursor + 1) & 0xFFFFFFFF
    words[:4] = [state, 0, after, after if consumed else cursor]
    slot = 4 + 2*(cursor & 7)
    words[slot:slot+2] = callback
    return tuple(words)


def stop(owner, source, *, consumed=False):
    """Verify the settled WT service and its actual queued or consumed OFF."""
    state = source['stop']
    request, enqueue, dequeue = (state[k] for k in ('request', 'native_shutdown_enqueue', 'native_shutdown_dequeue'))
    serial, cursor = state['cycle_serial'], state['am_cursor_before']
    address = request['address']
    control = dict(address=0x5800041C,width=2,value=3,pc=0x080DCCA8)
    request_hash = digest(request)
    require(matches(state, dict(enabled=True, invalidating_stop_write=None, recorded_native_stop_requests=1,
        issued_notifications=7, completed_native_tick_events=7, event_stage=7, native_state2_observed=consumed))
        and matches(request, dict(source='continuously-observed-native-stop-cycle', cycle_serial=serial,
            width=1, value=1, pc=0x080E90CE, am_cursor_before=cursor))
        and matches(state['captured_native_control3'], control)
        and matches(state['captured_native_stop_clear'], dict(address=address,width=1,value=0,pc=0x0813D390))
        and source['authored'] == 3 and source['control'] == 0xFFFF
        and owner._ordinary(0x6B624, 4) == (address-1).to_bytes(4, 'little')
        and owner._ordinary(address-1, 2) == (b'\x02\0' if consumed else b'\x05\0'),
        'the actual current WT stop and authored control3 changed')
    slot = QUEUE + 16 + 8*(cursor & 7)
    require(matches(enqueue, dict(cycle_serial=serial,cursor_before=cursor,cursor_after=cursor+1,
        slot=slot,request_sha256=request_hash)) and enqueue['device_tick'] < owner._clock()
        and enqueue['stores'] == state['native_shutdown_stores'] and len(enqueue['stores']) == 3
        and all(matches(row, dict(address=a,width=4,value=v,pc=pc,request_sha256=request_hash))
            for row,(a,v,pc) in zip(enqueue['stores'], ((slot,OFF[0],0x080D9F86),
                (slot+4,0,0x080D9F88),(QUEUE+8,cursor+1,0x080D9F8E)))),
        'the native OFF producer and its three ordered stores changed')
    if consumed:
        require(matches(dequeue, dict(cycle_serial=serial,cursor=cursor+1,enqueue_sha256=digest(enqueue)))
            and matches(state['captured_pending_vbi839'], dict(address=0x80320004,width=2,value=0x839,pc=0x080D9844)),
            'the actual OFF dequeue or native VBI write is missing')
    else:
        require(dequeue is None and state['captured_pending_vbi839'] is None,
            'the queued callback already retired before the receive')
    expected = expected_queue(struct.unpack('<20I', bytes.fromhex(source['am_before'])), cursor,
        state=0 if consumed else 0x10, callback=OFF, consumed=consumed)
    require(queue(owner) == expected
        and owner._ordinary(0x45B74, 8) == (bytes.fromhex('0001000101000000') if consumed else bytes.fromhex('0001000000000000')),
        'the actual wrapped AM queue or OFF flags changed')
    for pc,size in ((0x080D9F48,0x54),(0x080D9740,0x40),(0x080D97F4,0x84)):
        owner._code(pc,size)
    return digest((request_hash,digest(enqueue)))


def second_stop(owner, source, *, consumed=False):
    """Join the periodic reader to the separate, fixed second WT stop."""
    from .receive_pending_audio_off import _source, _prefix

    address, last_event = _source(source, live=True, second=True, consumed=consumed)
    header = SECOND_CONSUMED_OFF if consumed else SECOND_QUEUED_OFF
    flags = bytes.fromhex('0001000101000000' if consumed else '0001000000000000')
    state = b'\x02\0\x01\x64' if consumed else b'\x05\0\x01\x64'
    require(last_event < owner._clock()
        and queue(owner) == (*header, *SECOND_CALLBACKS, *([0] * 8))
        and owner._ordinary(0x45B74, 8) == flags
        and owner._ordinary(0xBB4C0, 1) == bytes([consumed])
        and owner._ordinary(0x6B624, 4) == address.to_bytes(4, 'little')
        and owner._ordinary(address, 4) == state
        and owner._ordinary(address + 8, 0x20) == struct.pack('<8I', 0, 0, 0x7FFFFFFF,
            0x1C54C, 0x081B58D9, 0x1C9EC, 0x0813D2F9, 0x0813D36D)
        and owner._ordinary(0x1C9EC, 12) == struct.pack('<3I', 0x082929AC, 0x84, 1),
        'the actual second OFF callback, live registered player or phase flags changed')
    for pc, size in ((0x080D9F48, 0x54), (0x080D9740, 0x40), (0x080D97F4, 0x84)):
        owner._code(pc, size)
    return digest(_prefix(source))


def pending_third_play(view, prior):
    """Bind the pending fifth AM entry to the sealed third FIR/MED request."""
    from . import third_tone_native_request
    from .afe_med_configuration_cycle import CONFIGURATION, STEPS
    from .receive_pending_audio_off import _prefix, _source

    owner = view.owner
    source = owner._audio_program(third=True)
    stop_data, fir, med, vbi = (source[k] for k in ('stop', 'fir', 'med', 'vbi'))
    handle, last_event = _source(stop_data, live=True, second=True, consumed=True, reopened=True)
    request, descriptor = third_tone_native_request.from_fir(view, stop_data['service'], fir)
    require(descriptor is not None
        and matches(fir, dict(enabled=True, captured_halfwords=16, mcu_copy_stores_complete=True))
        and len(fir['captured_writes']) == 16
        and matches(med, dict(enabled=True, completed=True, mcu_configuration_reads=2,
            mcu_configuration_writes=2, shared_configuration_word=0x900, shared_pending_operation_word=1,
            initial_followup_request=descriptor))
        and med['captured_accesses'] == [dict(direction=d, address=CONFIGURATION, width=2, value=v, pc=p)
            for d, p, v in STEPS]
        and matches(vbi, dict(mcu_notification_requests=0, pending_notification=False))
        and last_event < owner._clock(),
        'the native third FIR/MED must retain its sealed request after the actual second stop')
    prefix = digest(_prefix(stop_data))
    pending = digest((prefix, descriptor['evidence_sha256']))
    require(isinstance(prior, dict) and (prior.get('refresh_pending_audio') == pending
        or not view._stage and prior.get(STOP_KEY) == prefix and prior.get('audio_marker_omitted') is True),
        'the queued third playback lost its preceding second-stop receive')
    register_queue = (4, 3, 0x80500208, 0xFF, 0x80500208, 0,
        0x80500208, 0xFF, 0x80500208, 0)
    require(queue(owner) == (*THIRD_PENDING_PLAY, *SECOND_CALLBACKS, *PLAY, *([0] * 6))
        and owner._ordinary(0x45B74, 8) == bytes.fromhex('0001000001000000')
        and owner._ordinary(0x45B7C, 40) == struct.pack('<10I', *register_queue)
        and owner._ordinary(0xBB4C0, 1) == b'\0'
        and owner._ordinary(0x6B624, 4) == struct.pack('<I', handle)
        and owner._ordinary(handle, 4) == b'\x03\0\x01\x64'
        and owner._ordinary(handle + 0x14, 12) == struct.pack('<3I', 0x1C54C, 0x081B58D9, 0x1C9EC)
        and owner._ordinary(0x1C9EC, 12) == struct.pack('<3I', 0x082929AC, 0x84, 1)
        and third_tone_native_request.request_matches(view, request, descriptor)
        and owner._ordinary(descriptor['ilm_address'], 16) == struct.pack('<4I', *descriptor['ilm_words']),
        'the actual pending third playback lost its queue, registered player, MED packet or ILM')
    owner._code(0x080D9740, 0x52)
    owner._code(0x080D9F48, 0x54)
    return pending


def pending_play(owner, source):
    """Verify the next native programming enqueue after the actual menu OFF."""
    stop_data, program = source['stop'], source['program']
    request, enqueue, baseline = (program.get(k) for k in
        ('captured_native_request','captured_am_enqueue','native_queue_baseline'))
    serial = stop_data['cycle_serial']
    cursor = stop_data['am_cursor_before'] + 1
    slot = QUEUE + 16 + 8*(cursor & 7)
    require(matches(stop_data, dict(native_state2_observed=True))
        and matches(stop_data['native_shutdown_dequeue'], dict(cycle_serial=serial,cursor=cursor))
        and matches(request, dict(cycle_serial=serial+1,pc=0x080D97C4,width=2))
        and matches(baseline, dict(am_cursor=cursor,queue_function=slot))
        and matches(enqueue, dict(cycle_serial=serial+1,producer_before=cursor,producer_after=cursor+1,
            consumer_before=cursor,callback=PLAY[0],argument=PLAY[1],request_sha256=digest(request)))
        and enqueue['device_tick'] < owner._clock() and program.get('captured_am_dequeue') is None,
        'the next native playback lacks its actual MED enqueue and preceding stop')
    require(queue(owner) == expected_queue(baseline['am_words'],cursor,state=0,callback=PLAY,consumed=False),
        'the current AM queue does not contain the owned pending playback')
    owner._code(0x080D9F48,0x54)
    return digest((digest(stop_data['request']),digest(enqueue)))
