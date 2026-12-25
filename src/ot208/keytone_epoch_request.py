"""Original-order tone starts bound to their already owned MED requests.

The request allocation is inspected only while its native MED call is live.
Retained validation uses the sealed bytes and producer identity instead.
"""
import struct

from phoneemu.errors import Trap
from . import programming_epoch_request as native_request
from .virtual_wt_stop_service import _digest


def _guard(ok, detail):
    if not ok:
        raise Trap('Unsupported OT208 original-order keytone: ' + detail)


def _pristine(owner, program):
    """An unissued future consumer may wait, without adopting a producer."""
    stages = ('_idle', '_pre', '_accepted_request', '_request_commit', '_request', '_initial_poll',
        '_sleep_call', '_sleep_return', '_reply', '_invalidated', '_parents', '_frame_hash')
    if not all(hasattr(owner, k) and getattr(owner, k) is None for k in stages):
        return False
    cursor = owner._observed_total
    if cursor is not None and not (type(cursor) is int and cursor >= 0):
        return False
    if getattr(owner, '_pending_analog_ff', None) is not None or type(program) is not dict:
        return False
    def fields(row, values):
        return type(row) is dict and all(type(row.get(k)) is type(v) and row[k] == v for k, v in values.items())
    return (fields(program, dict(cycle_serial=owner.cycle_serial+1, phase='unissued', completed=False,
        sequence_pending=False, captured_native_request=None, captured_am_enqueue=None,
        captured_am_dequeue=None, captured_am_dequeue_store=None, captured_notification=None,
        predecessor_history_sha256=None, source_analog_history_sha256=None, third_stop_history_sha256=None,
        native_queue_baseline=None, invalidating_native_observation=None))
        and fields(program.get('fir'), dict(captured_halfwords=0, mcu_copy_stores_complete=False,
            captured_writes=[]))
        and fields(program.get('med'), dict(completed=False, mcu_configuration_reads=0,
            mcu_configuration_writes=0, captured_accesses=[]))
        and fields(program.get('operation'), dict(issued=False, completed=False, sequence_pending=False))
        and type(program.get('native_am_store_history')) is list and program['native_am_store_history'] == []
        and type(program.get('prefix_stores')) is list and program['prefix_stores'] == [])


def descriptor(owner, program=None, stop=None):
    from .virtual_keytone_epoch import VirtualKeytoneEpoch
    if type(owner) is not VirtualKeytoneEpoch:
        return None
    serial = owner.cycle_serial+1
    program = owner._program() if program is None else program
    stop = owner._wt() if stop is None else stop
    request = program.get('captured_native_request') if type(program) is dict else None
    proof = request.get(native_request.KEY) if type(request) is dict else None
    stopped = stop.get('request') if type(stop) is dict else None
    address = stopped.get('address') if type(stopped) is dict else None
    if proof is None:
        from .game_midi_request import is_exit_stop, menu_descriptor
        _guard(address is None or type(address) is int and address == 0x12749
            or is_exit_stop(stop) and menu_descriptor(program) is not None
            or request is None and _pristine(owner, program),
            'the nonlegacy player lost its owned programming request')
        return None
    native_request.validate_descriptor(owner._image, stop, proof)
    _guard(type(request) is dict and request.get('cycle_serial') == serial
        and proof['cycle_serial'] == serial
        and type(request.get('cycle_serial')) is int
        and proof['source_history_sha256'] == request.get('predecessor_history_sha256')
        == program.get('predecessor_history_sha256')
        and program.get('cycle_serial') == serial and type(program.get('cycle_serial')) is int,
        'the owned MED request is detached from this actual programming owner')
    return proof


def retirement(owner, stop, proof):
    """Derive a native reopen target from a retained request, never live RAM."""
    if proof is None:
        return dict(address=0x12749, width=1, value=0, pc=0x080E8F50)
    request = stop.get('request') if type(stop) is dict else None
    address = request.get('address') if type(request) is dict else None
    _guard(type(request) is dict and type(address) is int
        and 0 < address - 1 < address + 0x33 <= 0x100000 and not (address - 1) & 3
        and all(type(request.get(k)) is int and request[k] == v
            for k, v in dict(width=1, value=1, pc=0x080E90CE, frame_sp=0x27FE4).items()),
        'an earlier stop lost its bounded actual native producer')
    return dict(address=address, width=1, value=0, pc=0x080E8F50)


def live_context(owner, proof):
    if proof is None:
        from . import wt_cycle_object
        stop = owner._wt()
        receipt = stop.get(wt_cycle_object.REPLACEMENT_PLAY)
        owned = wt_cycle_object.owned_play_packet(receipt)
        if owned is not None:
            local, packet, payload = owned
            return (stop['request'].get('owned_replacement_play_sha256') == _digest(receipt)
                and owner._u32(0x6B624) == 0x12748
                and owner._ordinary(0x12748, 4) == b'\x03\0\x01\x64'
                and owner._u32(0x27FA4 + 0x94) == local
                and owner._u32(0x27FA4 + 0x9C) == wt_cycle_object.ILM
                and owner._u32(0x27FA4 + 0xA4) == 0x081B67BB
                and owner._ordinary(wt_cycle_object.ILM, 16) == packet
                and owner._ordinary(local, 36) == payload)
        return (owner._ordinary(0x127D8, 24) == struct.pack('<6I', 0x240001, 0,
            0x082929AC, 0x84, 0x11, 0)
            and owner._ordinary(0x12748, 4) == b'\x03\0\x01\x64')
    handle, packet = proof['handle_address'], proof['med_request_address']
    _guard(owner._u32(0x6B624) == handle
        and owner._ordinary(handle, 4) == b'\x03\0\x01\x64'
        and owner._ordinary(handle + 0x14, 20) == struct.pack('<5I',
            0x1C54C, 0x081B58D9, 0x1C9EC, 0x0813D2F9, 0x0813D36D)
        and owner._u32(0x27FA4 + 0x14) == handle
        and owner._u32(0x27FA4 + 0x94) == packet
        and owner._u32(0x27FA4 + 0x9C) == proof['ilm_address']
        and owner._u32(0x27FA4 + 0xA4) == 0x081B67BB
        and owner._ordinary(packet, 36) == struct.pack('<9I', *proof['request_words']),
        'the live native MED call lost its owned packet/player/frame identity')
    return True


def validate_retained(owner):
    proof = descriptor(owner)
    if proof is None or owner._idle is None:
        return
    # No allocation/frame/current-registry read belongs in archive validation.
    # The ordinary predecessor seal already includes the whole owned program.
    _guard(type(owner._parents) is str and len(owner._parents) == 64
        and all(c in '0123456789abcdef' for c in owner._parents)
        and type(owner._frame_hash) is str and len(owner._frame_hash) == 64
        and all(c in '0123456789abcdef' for c in owner._frame_hash),
        'the actual idle admission lost its predecessor/frame seals')
    if owner._request is not None:
        _guard(owner._request.get('predecessor_history_sha256') == owner._parents
            and owner._request.get('frame_sha256') == owner._frame_hash
            and owner._accepted_request == owner._request
            and _digest(owner._accepted_request) == _digest(owner._request),
            'the actual fresh request is detached from its idle/frame admission')
