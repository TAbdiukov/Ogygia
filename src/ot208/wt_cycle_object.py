"""Retained native player identity for the original-order WT stops.

The MED request allocation has already expired.  Its complete owned descriptor
and the real previous stop/start records identify the player; today's registry
is used only before the new stop pre-instruction is observed.
"""
import struct

from phoneemu.errors import Trap
from . import game_midi_request, programming_cycle_request, programming_epoch_request
from .cold_first_tone_request import WINDOWS
from .program_pending_tone import wired_replacement
from .wt_stop_object import LEGACY_OBJECT, object_address as captured_object
from .virtual_wt_stop_service import FRAME_SP, _digest
from .wt_call_stop_context import ILM, SP as STRING_SP, FIELD as CALL_STOP, _code as string_code


STRING_STOP = 'owned_stop_by_string'
REPLACEMENT_PLAY = 'owned_replacement_play'
REPLACEMENT_QUEUE = (7, 7, 0x80500208, 0xFF, 0x80500208, 0, 0x80500208, 0xFF, 0x80500208, 0)
CATALOG_PLAY = bytes.fromhex('252441007215')
CATALOG_BASE = 0x08292A38
CATALOG_STOP_RETURN = 0x081B66CB
PREVIEW_STOP = 'owned_preview_stop'
PREVIEW_STOP_SP = 0x27FF4
PREVIEW_STOP_RETURN = 0x0810BDBB
F1_MENU_SCREENS = (b'\xc2\xb0\xc2\xb0', b'\xc5\xb0\xc5\xb0', b'\xc6\xb0\xc6\xb0')


def _guard(ok, detail):
    if not ok:
        raise Trap('Unsupported OT208 WT cycle registered player: ' + detail)


def _matches(row, expected):
    return type(row) is dict and all(type(row.get(k)) is type(v) and row[k] == v
        for k, v in expected.items())


def _sha(value):
    return type(value) is str and len(value) == 64 and all(c in '0123456789abcdef' for c in value)


def stop_byte(snapshot):
    """Return the byte from an actual historical native request, never RAM."""
    request = snapshot.get('request') if type(snapshot) is dict else None
    address = request.get('address') if type(request) is dict else None
    call = snapshot.get(CALL_STOP) if type(snapshot) is dict else None
    string_stop = (_matches(request, dict(frame_sp=STRING_SP))
        and (_sha(request.get('owned_stop_by_string_sha256'))
            or _matches(call, dict(frame_sp=STRING_SP))
                and request.get('native_call_stop_sha256') == _digest(call)))
    frame_sp = STRING_SP if string_stop else PREVIEW_STOP_SP if has_preview_stop(snapshot) else FRAME_SP
    _guard(type(address) is int and 0 < address - 1 < address + 0x33 <= 0x100000
        and not (address - 1) & 3 and _matches(request,
            dict(width=1, value=1, pc=0x080E90CE, frame_sp=frame_sp)),
        'a previous stop lost its actual bounded native request address')
    return address


def descriptor(owner, *, detached=True):
    """Validate the owned program, borrowing only for an immediate read."""
    from .audio_programming_cycle import live_programming_snapshot
    from .virtual_wt_stop_cycle import VirtualWTStopCycle, live_stop_snapshot
    if type(owner) is not VirtualWTStopCycle:
        return None
    program = owner._programming() if detached else live_programming_snapshot(owner._programming)
    if game_midi_request.menu_descriptor(program) is not None:
        return None
    request = program.get('captured_native_request') if type(program) is dict else None
    proof = request.get('initial_followup_request') if type(request) is dict else None
    followup = request.get(programming_epoch_request.KEY) if type(request) is dict else None
    if followup is not None:
        _guard(proof is None and type(owner.cycle_serial) is int
            and owner.cycle_serial >= 5
            and _matches(followup, dict(cycle_serial=owner.cycle_serial)),
            'a different epoch cannot adopt this owned programming request')
        proof, validator = followup, programming_epoch_request.validate_descriptor
    else:
        validator = programming_cycle_request.validate_descriptor
    if proof is None:
        # A cold/unissued owner has no descriptor yet.  A completed nonlegacy
        # third stop cannot silently become the legacy fixed-player branch.
        previous = live_stop_snapshot(owner._previous_stops[-1])
        prior_request = previous.get('request') if type(previous) is dict else None
        _guard(request is None or not _matches(previous, dict(issued_notifications=7, native_state2_observed=True))
            or type(prior_request) is dict and type(prior_request.get('address')) is int
                and prior_request['address'] == LEGACY_OBJECT + 1,
            'the completed original-order playback lost its owned programming descriptor')
        return None
    serial = followup['cycle_serial'] if followup is not None else 4
    _guard(type(owner.cycle_serial) is int and owner.cycle_serial == serial
        and _matches(program, dict(cycle_serial=serial, phase='complete', completed=True))
        and type(owner._previous_stops) is tuple and len(owner._previous_stops) == serial-1
        and type(owner._previous_starts) is tuple and len(owner._previous_starts) == serial-1,
        'a different epoch cannot adopt this original-order programming identity')
    previous = live_stop_snapshot(owner._previous_stops[-1])
    validator(owner._image, previous, proof)
    _guard(proof['source_history_sha256'] == request.get('predecessor_history_sha256')
        and proof['source_history_sha256'] == program.get('predecessor_history_sha256'),
        'the owned player descriptor is detached from its actual programming source')
    start = owner._previous_starts[-1]()
    _guard(_matches(start, dict(cycle_serial=serial-1, issued_idle_inputs=1, issued_start_replies=1,
        issued_test_inputs=2, recorded_native_requests=1, initial_authored_polls=1))
        and type(start.get('request')) is dict and start.get('accepted_native_store') == start['request']
        and _matches(start['request'], dict(source='continuously-observed-keytone-cycle-store',
            cycle_serial=serial-1, address=0x5800041C, width=2, value=1, pc=0x08188108))
        and all(type(start.get(k)) is dict for k in ('native_request_pre', 'native_request_commit',
            'native_sleep_call', 'native_sleep_return', 'start_reply'))
        and all(row.get('frame_sha256') == start['request'].get('frame_sha256') for row in
            (start['native_request_pre'], start['native_request_commit'],
             start['native_sleep_call'], start['native_sleep_return']))
        and start['start_reply'].get('request_write_ordinal') == start['request'].get('write_ordinal'),
        'the registered player lacks its actual preceding completed start/first wait')
    return proof


def legacy_wood_program(owner):
    """Completed fixed-player programming retained independently of MED scratch RAM."""
    program = owner._programming()
    if type(program) is not dict:
        return None
    serial = owner.cycle_serial
    request, dequeue, baseline = (program.get(k) for k in ('captured_native_request',
        'captured_am_dequeue', 'native_queue_baseline'))
    previous = owner._previous_stops[-1]()
    if not (_matches(program, dict(cycle_serial=serial, phase='complete', completed=True,
            invalidating_native_observation=None))
            and _matches(previous, dict(issued_notifications=7, native_state2_observed=True))
            and _matches(previous.get('request'), dict(address=LEGACY_OBJECT+1))
            and type(request) is dict and type(baseline) is dict
            and _matches(dequeue, dict(cycle_serial=serial, callback=0x08184AF9, argument=0x20040,
                commit_pc=0x080D977C))):
        return None
    cursor = baseline.get('am_cursor')
    if not (type(cursor) is int and 0 <= cursor < 0xFFFFFFFF
            and _matches(dequeue, dict(producer=cursor+1, consumer_before=cursor, consumer_after=cursor+1))):
        return None
    return _digest(request)


def object_address(owner):
    """Current registration before pre; sealed pre.R4 and request thereafter."""
    game = game_midi_request.stop_source(owner)
    if game is not None:
        return _verified_object(owner, game[1]['player'])
    proof = descriptor(owner, detached=False)
    if proof is None:
        return LEGACY_OBJECT
    return _verified_object(owner, proof['handle_address'])


def _verified_object(owner, player):
    address = captured_object(owner)
    _guard(address == player,
        'the current or captured player differs from its owned programming source')
    return address


def registered(owner):
    """Return False for the unchanged legacy registration/packet validator."""
    proof = descriptor(owner, detached=False)
    if proof is None:
        return False
    object_ = _verified_object(owner, proof['handle_address'])
    _guard(owner._ordinary(0xE5D8 + 31, 1) == b'\x1f'
        and owner._ordinary(0x40005FA4 + 31 * 12, 12)
            == struct.pack('<3I', 31, 0x080E9BAD, 0x08230CFC)
        and owner._u16(0xFC90) == 19 and owner._u32(0xFC80) == 0x080DCBB1
        and owner._u32(0xFC98) == 0 and owner._u32(0xFC00) == 0x080DCD15
        and owner._u32(0x6B624) == object_
        and owner._ordinary(object_ + 8, 0x20) == struct.pack('<8I',
            0, 0, 0x7FFFFFFF, 0x1C54C, 0x081B58D9, 0x1C9EC, 0x0813D2F9, 0x0813D36D)
        and owner._u16(object_ + 0x28) == 1
        and owner._ordinary(0x1C9EC, 12) == struct.pack('<3I', 0x082929AC, 0x84, 1)
        and owner._u32(0x1C54C + 8) == 0x082929EE
        and owner._ordinary(0x1C54C + 0x234, 64) == bytes(64),
        'actual CIRQ/HISR/WT callbacks, Wood asset, parser or null channels changed')
    return True


def _string_packet_shape(packet, parameter, frame):
    local = int.from_bytes(packet[8:12], 'little')
    # The shared ILM producer writes a U16 ID at +4 and leaves +6..7 alone.
    return (0 < local and local + 6 <= 0x100000 and not local & 3
        and len(packet) == 16 and packet[:6] == bytes.fromhex('252441007c15')
        and packet[12:] == bytes(4) and len(parameter) == 6 and parameter[:5] == b'\x01\0\x06\0\0'
        and len(frame) == 0x90 and frame[0x8C:] == packet[:4]
        and all(struct.unpack_from('<I', frame, offset)[0] == word for offset, word in
            ((8, ILM), (0x24, 0x081B5EA9), (0x4C, 0x0810BEC9), (0x64, 0x0810BE55),
             (0x7C, 0x081ED1B7), (0x84, 0x081ED385))))


def admit_stop_by_string(owner):
    """Check the actual MED stop packet while the producer still owns it."""
    if owner._regs(13) != STRING_SP:
        return None
    packet = owner._ordinary(ILM, 16)
    if packet[:6] != bytes.fromhex('252441007c15'):
        return None
    source_hash = _string_program_hash(owner)
    _guard(source_hash is not None, 'stop-by-string requires the owned preceding MED playback')
    local = int.from_bytes(packet[8:12], 'little')
    _guard(0 < local and local + 6 <= 0x100000 and not local & 3,
        'stop-by-string parameter must be aligned ordinary RAM')
    parameter = owner._ordinary(local, 6)
    frame = owner._ordinary(STRING_SP, 0x90)
    _guard(_string_packet_shape(packet, parameter, frame),
        'the actual MED stop-by-string packet or its native frame changed')
    # The producer stores its one U8 parameter at +4, leaving +5 untouched.
    start, size = 0x0810B8A0, 0x22
    offset = start - 0x08000000
    _guard(owner._ordinary(start, size) == owner._image[offset:offset+size],
        'native stop-by-string parameter producer changed')
    receipt = dict(packet_hex=packet.hex(), parameter_hex=parameter.hex(), frame_hex=frame.hex(),
        program_sha256=source_hash, code_sha256=string_code(owner, True))
    game = game_midi_request.stop_source(owner)
    if game is not None and not game[1].get('menu'):
        receipt['f1_exit'] = True
    return receipt


def _string_program_hash(owner):
    game = game_midi_request.stop_source(owner)
    if game is not None:
        return _digest(game[0]['captured_native_request'])
    proof = descriptor(owner)
    return proof['evidence_sha256'] if proof is not None else legacy_wood_program(owner)


def _replacement_shape(packet, parameter, frame, *, post_f1=False):
    local = int.from_bytes(packet[8:12], 'little')
    return (len(packet) == 16 and len(parameter) == 36 and len(frame) == 0x98
        and packet[:6] == bytes.fromhex('252441007a15') and packet[12:] == bytes(4)
        and 0 < local <= 0x100000 - 36 and not local & 3
        and (game_midi_request.menu_parameters(parameter) if post_f1
             else programming_epoch_request._words(list(struct.unpack('<9I', parameter))))
        and frame[0x94:] == packet[:4]
        and all(struct.unpack_from('<I', frame, offset)[0] == value for offset, value in
            ((0x24, 0x081B5EA9), (0x4C, 0x0810BEC9), (0x54, local), (0x5C, ILM),
             (0x64, 0x081B6761), (0x7C, 0x081B54A7), (0x84, 0x081ED1B7),
             (0x8C, 0x081ED385), (0x90, 0x10))))


def _catalog_shape(image, packet, parameter, frame):
    if (len(packet) != 16 or packet[:6] != CATALOG_PLAY or packet[12:] != bytes(4)
            or len(parameter) != 10 or parameter[:4] != bytes.fromhex('01010a00')
            or parameter[5] != 2 or len(frame) != 0x98 or frame[0x94:] != packet[:4]):
        return False
    local = int.from_bytes(packet[8:12], 'little')
    resource = parameter[4]
    if (not 0 < local <= 0x100000 - 10 or local & 3 or not 0x97 <= resource <= 0xA6
            or any(struct.unpack_from('<I', frame, offset)[0] != word
                for offset, word in ((0x24, 0x081B5EA9), (0x4C, 0x0810BEC9),
                    (0x54, local), (0x58, resource), (0x5C, ILM), (0x64, CATALOG_STOP_RETURN),
                    (0x84, 0x081ED1B7), (0x8C, 0x081ED385), (0x90, 0x10)))):
        return False
    row = CATALOG_BASE - 0x08000000 + 56 * (resource - 0x97)
    address, size, fmt = struct.unpack_from('<3I', image, row)
    return (struct.unpack_from('<I', image, row + 52)[0] == resource and fmt == 0x11
            and 0x08000000 <= address < address + size <= 0x08400000
            and image[address-0x08000000:address-0x08000000+4] == b'MThd')


def _preview_stop_shape(packet, parameter, frame):
    local = int.from_bytes(packet[8:12], 'little')
    return (len(packet) == 16 and packet[:6] == bytes.fromhex('252441007415')
        and packet[12:] == bytes(4) and 0 < local <= 0x100000-6 and not local & 3
        and len(parameter) == 6 and parameter[:4] == bytes.fromhex('01000600')
        and 0x97 <= parameter[4] <= 0xA6 and len(frame) == 0x88
        and frame[0x84:] == packet[:4]
        and all(struct.unpack_from('<I', frame, offset)[0] == value for offset, value in
            ((0, ILM), (0x24, 0x081B5EA9), (0x4C, 0x0810BEC9), (0x64, PREVIEW_STOP_RETURN),
             (0x6C, 0x081B548F), (0x74, 0x081ED1B7), (0x7C, 0x081ED385), (0x80, 0x10))))


def admit_preview_stop(owner):
    if owner._regs(13) != PREVIEW_STOP_SP:
        return None
    packet = owner._ordinary(ILM, 16)
    if packet[:6] != bytes.fromhex('252441007415'):
        return None
    local = int.from_bytes(packet[8:12], 'little')
    parameter = owner._ordinary(local, 6)
    frame = owner._ordinary(PREVIEW_STOP_SP, 0x88)
    _guard(_preview_stop_shape(packet, parameter, frame), 'preview stop packet or dispatcher frame changed')
    for address, size in ((0x0810BD80, 0x4C), (0x081B548A, 6)):
        offset = address - 0x08000000
        _guard(owner._ordinary(address, size) == owner._image[offset:offset+size],
            'native preview stop dispatcher changed')
    return dict(packet=packet.hex(), parameter=parameter.hex(), frame=frame.hex())


def _preview_receipt(receipt):
    fields = dict(packet=32, parameter=12, frame=0x110)
    return (type(receipt) is dict and set(receipt) == set(fields)
        and all(type(receipt[k]) is str and len(receipt[k]) == length
            and all(c in '0123456789abcdef' for c in receipt[k]) for k, length in fields.items())
        and _preview_stop_shape(*(bytes.fromhex(receipt[key]) for key in fields)))


def has_preview_stop(stop):
    receipt = stop.get(PREVIEW_STOP)
    return _preview_receipt(receipt) and _matches(stop.get('request'),
        dict(frame_sp=PREVIEW_STOP_SP, owned_preview_stop_sha256=_digest(receipt)))


def is_catalog_replacement(receipt):
    return type(receipt) is dict and type(receipt.get('packet')) is str and receipt['packet'].startswith(CATALOG_PLAY.hex())


def catalog_asset(image, stop):
    """Use the captured MED 1572 parameter after its allocation has expired."""
    receipt = stop.get(REPLACEMENT_PLAY)
    if not is_catalog_replacement(receipt):
        return None
    packet, parameter, frame = (bytes.fromhex(receipt[key]) for key in ('packet', 'parameter', 'frame'))
    _guard(_catalog_shape(image, packet, parameter, frame)
        and _matches(stop.get('request'), dict(owned_replacement_play_sha256=_digest(receipt))),
        'catalog selection lost its actual MED stop receipt')
    resource = parameter[4]
    row = CATALOG_BASE - 0x08000000 + 56 * (resource - 0x97)
    return struct.unpack_from('<2I', image, row)


def owned_play_packet(receipt):
    # This play packet and the registered player have different owners.
    if type(receipt) is not dict:
        return None
    try:
        packet, parameter, frame = (bytes.fromhex(receipt[key]) for key in ('packet', 'parameter', 'frame'))
    except (KeyError, TypeError, ValueError):
        return None
    local = int.from_bytes(packet[8:12], 'little')
    post_f1 = receipt.get('post_f1') is True
    if (local != 0x127D8 or post_f1) and _replacement_shape(packet, parameter, frame, post_f1=post_f1):
        return local, packet, parameter
    return None


def _replacement_source(owner):
    game = game_midi_request.stop_source(owner)
    if game is not None and game[1].get('menu'):
        return _digest(game[0]['captured_native_request'])
    source = descriptor(owner)
    if source is not None:
        return source['evidence_sha256']
    return legacy_wood_program(owner)


def admit_replacement_play(owner):
    """An owned MED play can stop its old player without an editor callback."""
    if owner._regs(13) != FRAME_SP or owner._u32(0x46510) != 0x080E9195:
        return None
    packet = owner._ordinary(ILM, 16)
    catalog = packet[:6] == CATALOG_PLAY and owner._u32(FRAME_SP + 0x64) == CATALOG_STOP_RETURN
    local = int.from_bytes(packet[8:12], 'little')
    editor = owner._u32(0x293E8)
    # The title editor can allocate the next play packet elsewhere while
    # the original player and parser still own the previous MIDI.
    post_f1 = (not catalog and owner._ordinary(0x712C6, 4) in F1_MENU_SCREENS
        and _post_f1_source(owner))
    if not catalog and (packet[:6] != bytes.fromhex('252441007a15')
            or not post_f1 and editor != 0 and (editor != 0x08030E65 or local == 0x127D8)):
        return None
    source = _replacement_source(owner)
    _guard(source is not None, 'replacement play needs the preceding owned MED player')
    size = 10 if catalog else 36
    _guard(0 < local <= 0x100000 - size and not local & 3,
        'replacement play parameter must be aligned ordinary RAM')
    parameter = owner._ordinary(local, size)
    frame = owner._ordinary(owner._regs(13), 0x98)
    _guard((_catalog_shape(owner._image, packet, parameter, frame)
        if catalog else _replacement_shape(packet, parameter, frame, post_f1=post_f1)),
        'replacement play lost its actual MED packet or native dispatch frame')
    if catalog:
        _guard(owner._u32(0xFE10) == CATALOG_BASE, 'native ringtone catalog changed')
    windows = (*WINDOWS, (0x081B6158, 0xEC), (0x081B6640, 0xD8)) if catalog else WINDOWS
    for address, size in windows:
        offset = address - 0x08000000
        _guard(owner._ordinary(address, size) == owner._image[offset:offset+size],
            'replacement play MED source code changed')
    receipt = dict(packet=packet.hex(), parameter=parameter.hex(), frame=frame.hex(),
        program_sha256=source)
    if post_f1:
        receipt['post_f1'] = True
    return receipt


def _post_f1_source(owner):
    from .virtual_wt_stop_cycle import live_stop_snapshot

    game = game_midi_request.stop_source(owner)
    if game is not None:
        return game[1].get('menu') is True
    earlier = live_stop_snapshot(owner._previous_stops[-1]).get(REPLACEMENT_PLAY)
    return type(earlier) is dict and earlier.get('post_f1') is True


def validate_retained(owner):
    """Join owned records at saves without rereading an expired MED frame."""
    game = game_midi_request.stop_source(owner)
    f1_exit = game is not None and not game[1].get('menu')
    proof = descriptor(owner) if game is None else None
    replacement = owner._pre.get(REPLACEMENT_PLAY) if type(owner._pre) is dict else None
    preview = owner._pre.get(PREVIEW_STOP) if type(owner._pre) is dict else None
    catalog = is_catalog_replacement(replacement)
    string = owner._pre.get(STRING_STOP) if type(owner._pre) is dict else None
    if proof is None and replacement is None and preview is None and string is None:
        return
    player = game[1]['player'] if game is not None else LEGACY_OBJECT if proof is None else proof['handle_address']
    if owner._pre is None:
        _guard(owner._request is None and owner._saw_store is False
            and all(value is None for value in (owner._am_before, owner._register_queue_before,
                owner._am_cursor, owner._am_slot)),
            'an unclaimed stop imported native store or queue history')
        return
    pre = owner._pre
    registers = pre.get('registers') if type(pre) is dict else None
    call = pre.get(CALL_STOP) if type(pre) is dict else None
    play_stop = type(call) is dict and 'native_play_packet' in call
    wired_string = string is not None and wired_replacement(owner._previous_stops[-1]())
    frame_sp = STRING_SP if string is not None else PREVIEW_STOP_SP if preview is not None else FRAME_SP
    if preview is not None:
        _guard(call is None and string is None and replacement is None and _preview_receipt(preview),
            'retained preview stop lost the native packet or dispatcher frame')
    if replacement is not None:
        fields = {'packet': 32, 'parameter': 20 if catalog else 72, 'frame': 0x130}
        post_f1 = type(replacement) is dict and replacement.get('post_f1') is True
        shape = ((lambda *rows: _catalog_shape(owner._image, *rows)) if catalog else
                 (lambda *rows: _replacement_shape(*rows, post_f1=post_f1)))
        keys = set(fields) | {'program_sha256'}
        if post_f1:
            keys.add('post_f1')
        _guard(string is None and call is None
            and type(replacement) is dict and set(replacement) == keys
            and (not post_f1 or not catalog and _post_f1_source(owner))
            and all(type(replacement[k]) is str and len(replacement[k]) == length
                    and all(c in '0123456789abcdef' for c in replacement[k]) for k, length in fields.items())
            and shape(*(bytes.fromhex(replacement[k]) for k in fields))
            and _sha(replacement['program_sha256'])
            and replacement['program_sha256'] == _replacement_source(owner),
            'retained replacement play lost the owned packet or program source')
    if string is not None:
        fields = {'packet_hex': 32, 'parameter_hex': 12, 'frame_hex': 0x120}
        keys = set(fields) | {'program_sha256', 'code_sha256'}
        if f1_exit:
            keys.add('f1_exit')
        _guard(type(string) is dict and set(string) == keys
            and (not f1_exit or string['f1_exit'] is True)
            and all(type(string[k]) is str and len(string[k]) == length
                    and all(c in '0123456789abcdef' for c in string[k]) for k, length in fields.items())
            and _string_packet_shape(*(bytes.fromhex(string[k]) for k in fields))
            and string['program_sha256'] == _string_program_hash(owner)
            and string['code_sha256'] == string_code(owner, False),
            'retained stop-by-string lost the owned native packet or program source')
    _guard(type(registers) is tuple and len(registers) == 16
        and all(type(v) is int and 0 <= v <= 0xFFFFFFFF for v in registers)
        and registers[4] == player and registers[13] == frame_sp
        and registers[15] == 0x080E90CE
        and type(pre.get('device_tick')) is int and pre['device_tick'] >= 0
        and type(pre.get('kernel_tick')) is int and 0 <= pre['kernel_tick'] <= 0xFFFFFFFF
        and type(pre.get('parents')) is dict
        and set(pre['parents']) == {'completed_stops', 'completed_starts', 'initial_reply',
            'afe', 'vbi', 'analog', 'programming'}
        and all(_sha(value) for value in pre['parents'].values()),
        'the retained stop lost its actual typed pre-instruction source')
    from . import wt_pending_tone
    tone = wt_pending_tone.proof(owner)
    if tone is not None:
        wt_pending_tone.validate(owner)
    _guard(type(owner._am_cursor) is int and 0 <= owner._am_cursor <= 0xFFFFFFFF
        and type(owner._am_slot) is int and owner._am_slot == 0x45BAC + 16 + 8 * (owner._am_cursor & 7)
        and type(owner._am_before) is bytes and len(owner._am_before) == 80
        and type(owner._register_queue_before) is bytes and len(owner._register_queue_before) == 40
        and owner._am_before[:16] == struct.pack('<4I', 0x12 if play_stop or wired_string else 0x10,
            0, owner._am_cursor, (owner._am_cursor-int(tone is not None))&0xFFFFFFFF),
        'the retained actual AM baseline, cursor or shutdown slot changed')
    queue = struct.unpack('<10I', owner._register_queue_before)
    if game is not None:
        _guard(string is not None if f1_exit else replacement is not None,
            'retained F1 audio stop lacks its native MED packet')
        game_midi_request.stop_queues(owner, *game, owner._am_before, owner._register_queue_before)
    _guard(play_stop or wired_string or queue[0] == queue[1]
        and all(queue[2 + 2 * n] == 0x80500208 and queue[3 + 2 * n] in (0, 0xFF) for n in range(4))
        and (queue[3 + 2 * ((queue[1] - 1) & 3)] == 0xFF
             or replacement is not None and queue == REPLACEMENT_QUEUE),
        'the retained analog baseline lost its actual drained queue')
    if owner._request is not None:
        request = owner._request
        _guard(owner._saw_store is True and _matches(request, dict(
            source='continuously-observed-native-stop-cycle', cycle_serial=owner.cycle_serial,
            address=player + 1, width=1, value=1, pc=0x080E90CE,
            frame_sp=frame_sp, store_device_tick=pre['device_tick']))
            and (string is None and 'owned_stop_by_string_sha256' not in request
                 or string is not None and request.get('owned_stop_by_string_sha256') == _digest(string))
            and (replacement is None and 'owned_replacement_play_sha256' not in request
                 or replacement is not None and request.get('owned_replacement_play_sha256') == _digest(replacement))
            and (preview is None and 'owned_preview_stop_sha256' not in request
                 or preview is not None and request.get('owned_preview_stop_sha256') == _digest(preview))
            and type(request.get('commit_device_tick')) is int
            and request['commit_device_tick'] >= pre['device_tick']
            and request.get('parents') == pre['parents']
            and type(request.get('am_cursor_before')) is int
            and request['am_cursor_before'] == owner._am_cursor
            and type(request.get('shutdown_slot')) is int and request['shutdown_slot'] == owner._am_slot,
            'the retained native request is detached from its actual pre/store/commit')
