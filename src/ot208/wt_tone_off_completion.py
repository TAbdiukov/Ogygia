"""Actual MIDI end-store completion while the independent AM tone bit remains."""
import struct

from phoneemu.errors import Trap
from .audio_off_pending_tone import completed
from .opaque_audio_off_control import ADDRESS, PATH
from .opaque_second_audio_off_control import _digest, _matches
from . import wt_call_stop_context,audio_off_call_stop


def native_completion(owner):
    """Check the current native commit; supply no status or guest write."""
    state = owner.snapshot()
    call_source=wt_call_stop_context.proof(owner)is not None
    if state.get('pending_native_tone_on') is None and not call_source:
        return False
    if call_source:
        owner.validate_state()
    elif not completed(state, owner._image):
        return False
    cursor = owner._am_cursor + 1
    player = owner._object_address()
    authority = owner._sherif()
    publication = dict(operation='cycle_partial_audio_ctrl2_clear', cycle_serial=owner.cycle_serial,
        request_sha256=_digest(owner._request), address=ADDRESS, width=2, pc=0x080D985C,
        known_mask=3, unknown_mask=0xFFFC)
    partial = authority.get('partial_words', {}).get(ADDRESS)
    if not (owner._event == owner._completed == 7 and owner._stage == 7
            and len(owner._inputs) == 7 and owner._tick_done and owner._hisr_done
            and owner._shutdown_dequeue is not None and owner._vbi_stop is None
            and owner._ordinary(player, 2) == b'\x02\0'
            and owner._ordinary(0x45BAC, 16) == struct.pack('<4I', 2, 0, cursor, cursor)
            and owner._ordinary(0x45B77, 2) == b'\0\1'
            and owner._ordinary(owner._am_slot, 8) == struct.pack('<2I', 0x080D97F5, 0)
            and owner._regs(4) == player and owner._regs(6) == 2 and owner._regs(14) == 0x081CA423
            and _matches(partial, dict(representative=0, known_mask=3, unknown_mask=0xFFFC))
            and type(authority.get('counts', {}).get('audio_ctrl2_cycle_clears')) is int
            and authority['counts']['audio_ctrl2_cycle_clears'] == owner.cycle_serial - 3
            and sum(type(row) is dict and set(row) == set(publication) and _matches(row, publication)
                for row in authority.get('recent', ())) == 1):
        raise Trap('Unsupported OT208 pending-tone MIDI completion: actual native end store/own partial clear is missing')
    owner._code()
    owner._known_control(3)
    return True


def validate_pending_tone_completion(stop, off):
    """Join retained actors without rereading expired frames or bounded recents."""
    state = stop.snapshot()
    call_source=wt_call_stop_context.proof(stop)is not None
    if state.get('pending_native_tone_on') is None and not call_source or not stop._native_state2:
        return
    try:
        valid_tone = (audio_off_call_stop.qualifies(off,state)if call_source else completed(state, stop._image))
    except Trap as exc:
        raise ValueError('Invalid OT208 pending-tone completion history') from exc
    if not (valid_tone and stop._end_store is True and stop._vbi_stop is None
            and off.cycle_serial == stop.cycle_serial and getattr(off._stop, '__self__', None) is stop
            and all(value is True for value in (off._issued, off._completed, off._board_store, off._global_store))
            and off._step is None and off._last_pc == PATH[-1]
            and off._request_hash == _digest(stop._request)
            and all(type(value) is str and len(value) == 64
                and all(c in '0123456789abcdef' for c in value)
                for value in (off._parents_hash, off._known_hash))
            and type(off._entry) is tuple and len(off._entry) == 15
            and all(type(value) is int and 0 <= value <= 0xFFFFFFFF for value in off._entry)
            and off._entry[0:3] == (ADDRESS, 0x400, stop._am_cursor + 1)
            and off._entry[4:6] == (0x45BAC, 1) and off._entry[13] == off._sp
            and off._entry[14] == 0x080D983B and type(off._frame) is bytes and len(off._frame) == 40
            and off._frame[:8] == struct.pack('<2I', 0x45BAC, 0x080D977F)
            and off._frame[36:] == struct.pack('<I', 0x40003255)):
        raise ValueError('Invalid OT208 pending-tone completion: native state2 lost its own completed opaque clear')
