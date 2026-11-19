"""Retained comfort-tone branch for an owned native stop-by-string request."""
import struct

from phoneemu.errors import Trap
from . import wt_call_stop_context
from .opaque_audio_off_control import ADDRESS,PATH
from .virtual_wt_stop_service import _digest


def guard(ok,detail):
    if not ok:raise Trap('Unsupported OT208 call-origin MIDI-off cleanup: '+detail)


def qualifies(owner,stop=None):
    source=getattr(owner._stop,'__self__',None)
    if source is None or wt_call_stop_context.proof(source)is None:return False
    from .virtual_wt_stop_cycle import VirtualWTStopCycle
    guard(type(source)is VirtualWTStopCycle and source.cycle_serial==owner.cycle_serial,
        'the callback is not this actual independently recorded stop owner')
    source.validate_state()
    stop=source.snapshot()if stop is None else stop
    guard(source._vbi_stop is None and source._event==source._completed==source._stage==7
        and source._tick_done is True and source._hisr_done is True
        and stop.get('native_call_stop')==wt_call_stop_context.proof(source)
        and type(stop.get('request'))is dict and stop['request'].get('native_call_stop_sha256')
        ==_digest(stop['native_call_stop']), 'the actual stop callback lost its sealed producer receipt')
    return True


def validate(owner):
    if not owner._issued or not qualifies(owner):return False
    source=owner._stop.__self__
    cursor=source._am_cursor
    guard(owner.enabled is True and owner._issued is True
        and type(cursor)is int and source._event==source._completed==source._stage==7
        and source._tick_done is True and source._hisr_done is True
        and source._shutdown_dequeue is not None and source._vbi_stop is None
        and owner._completed is True and owner._board_store is True and owner._global_store is True
        and owner._step is None and owner._last_pc==PATH[-1]
        and owner._request_hash==_digest(source._request)
        and all(type(v)is str and len(v)==64 and all(c in '0123456789abcdef'for c in v)
            for v in(owner._parents_hash,owner._known_hash))
        and type(owner._entry)is tuple and len(owner._entry)==15
        and all(type(v)is int and 0<=v<=0xFFFFFFFF for v in owner._entry)
        and owner._entry[:3]==(ADDRESS,0x400,cursor+1)
        and owner._entry[4:6]==(0x45BAC,1)and owner._entry[13]==owner._sp
        and type(owner._sp)is int and not owner._sp&3
        and 0x400054B0<=owner._sp<owner._sp+40<=0x40005CB0
        and owner._entry[14]==0x080D983B
        and type(owner._frame)is bytes and len(owner._frame)==40
        and owner._frame[:8]==struct.pack('<2I',0x45BAC,0x080D977F)
        and owner._frame[36:]==struct.pack('<I',0x40003255),
        'the retained cleanup lost its own closed read/store/clobber/request proof')
    return True
