"""Registered first-SMF handle identity; no address allowlist or guest writes."""
import struct

from phoneemu.errors import Trap


LEGACY_OBJECT = 0x12748
REGISTRY = 0x6B624
ALLOCATION_CODE = (0x08187EA8, 0x54)


def _guard(ok, detail):
    if not ok:
        raise Trap('Unsupported OT208 first WT allocated handle: ' + detail)


def object_address(owner):
    """Select the registered producer, then retain its actual pre-store R4."""
    pre = owner._pre
    if pre is None:
        _guard(owner._request is None, 'request lost its continuously observed pre-store source')
        address = owner._u32(REGISTRY)
    else:
        registers = pre.get('registers') if type(pre) is dict else None
        _guard(type(registers) in (tuple, list) and len(registers) == 16
            and all(type(v) is int and 0 <= v <= 0xFFFFFFFF for v in registers),
            'pre-store native register source is incomplete')
        address = registers[4]
    _guard(type(address) is int and address > 0 and not address & 3
        and address + 0x34 <= 0x100000,
        'registered handle is outside bounded aligned ordinary RAM')
    if owner._request is not None:
        _guard(type(owner._request) is dict and type(owner._request.get('address')) is int
            and owner._request['address'] == address + 1,
            'the stop receipt no longer addresses its actual captured handle')
    return address


def validate_startup_allocation(owner, address):
    """Additional evidence for the observed cold first handle allocation.

    Later stop classes retain their own original object/source guards.  The
    legacy first handle keeps its previous snapshot and validation contract.
    """
    if address == LEGACY_OBJECT:
        return
    from .virtual_wt_stop_service import VirtualWTStopService
    _guard(type(owner) is VirtualWTStopService,
        'a different stop owner cannot borrow the first startup allocation proof')
    _guard(owner._ordinary(LEGACY_OBJECT, 0x34) == bytes(0x34)
        and owner._u32(address + 0x30) == 0 and owner._u16(0x6B628) == 1
        and owner._ordinary(0x1C9EC, 12) == struct.pack('<3I', 0x0828AFE4, 0x3A6, 1)
        and owner._ordinary(0x1C54C + 0x234, 64) == bytes(64),
        'single registered startup SMF, parameter identity or native channel state changed')
    code, size = ALLOCATION_CODE
    offset = code - 0x08000000
    _guard(owner._ordinary(code, size) == owner._image[offset:offset + size],
        'native get_ctrl_buffer allocation and registered-handle insertion code changed')


def followup_object(snapshot, *, live=True):
    """Derive later programming identity from the sealed first-stop request.

    The caller still proves the fresh Wood request, native frame and live
    handle contents. Today's registry never replaces the captured source.
    """
    from .variant import UNLOCKED_IMAGE_SHA256
    _guard(type(snapshot) is dict and all(type(snapshot.get(k)) is type(v) and snapshot[k] == v
        for k,v in dict(enabled=True,firmware_sha256=UNLOCKED_IMAGE_SHA256,
            recorded_native_stop_requests=1,issued_notifications=7,completed_native_tick_events=7,
            event_stage=7,native_state2_observed=True,sequence_pending=False).items()),
        'follow-up programming requires the actual completed independent first stop')
    request=snapshot.get('request')
    _guard(type(request) is dict and all(type(request.get(k)) is type(v) and request[k] == v for k,v in
        dict(source='continuously-observed-native-store',width=1,value=1,pc=0x080E90CE,frame_sp=0x27FE4).items())
        and type(request.get('address')) is int,
        'follow-up handle lost its continuously observed first-stop request')
    address=request['address']-1
    def exact(row,expected):
        return type(row)is dict and set(row)==set(expected) and all(
            type(row[k])is type(v) and row[k]==v for k,v in expected.items())
    _guard(0<address<address+0x34<=0x100000 and not address&3
        and exact(snapshot.get('captured_native_stop_clear'),dict(address=address+1,width=1,value=0,pc=0x0813D390))
        and (not live or exact(snapshot.get('invalidating_stop_write'),
            dict(address=address+1,width=1,value=0,pc=0x080E8F50))),
        'the same sealed stop handle must have its actual clear and fresh native-open stores')
    return address
