"""Join periodic receive reads to the live menu owner's native AM callback."""
import struct

from phoneemu.errors import Trap
from .native_receive_job_cancellation import digest

QUEUE = 0x45BAC
PLAY, OFF = (0x08184AF9, 0x20040), (0x080D97F5, 0)
STOP_KEY = 'runtime_shutdown_sha256'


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
