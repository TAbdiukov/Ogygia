"""Native playback receipts after F1 Race entry and exit cleanup."""
import struct

from phoneemu.errors import Trap
from .virtual_wt_stop_service import _digest

KEY = 'native_f1_midi_request'
MENU_KEY = 'native_post_f1_keytone_request'
ASSET, SIZE = 0x08268B04, 0x9AF
WOOD, WOOD_SIZE = 0x082929AC, 0x84
ILM, MED_SP = 0x28078, 0x27F94
PORT, OPERATION = 0x80500208, 0x80400020
AM, QUEUE = 0x45BAC, 0x45B7C
FRAME = struct.pack('<9I', ASSET, SIZE, 1, 0, ASSET, 1, SIZE, 0x11, 0x081B62D3)


def require(ok, detail):
    if not ok:
        raise Trap('Unsupported OT208 native F1 MIDI: ' + detail)


def record(program):
    return (program._request or {}).get(KEY)


def start_descriptor(program):
    return (program.get('captured_native_request') or {}).get(KEY)


def menu_descriptor(program):
    return (program.get('captured_native_request') or {}).get(MENU_KEY)


def idle_descriptor(program):
    return start_descriptor(program) or menu_descriptor(program)


def playback_serial(analog):
    if analog.get('captured_game_midi_power') is not None:
        return analog['captured_shutdown_zero']['proof']['cycle_serial']
    return None


def keytone_serials(analog, end):
    game = playback_serial(analog)
    menu = analog.get('captured_post_f1_keytone_ff')
    return [serial for serial in range(3, end) if serial not in (game, menu.get('cycle_serial') if menu else None)]


def _zero_at_serial(analog, serial):
    source = dict(analog, authored_configuration_word=0,
        partial_control_word=dict(representative=0, known_mask=31, unknown_mask=0xFFE0))
    for count, history in (('mcu_shutdown_cycle_low2_clears', 'captured_shutdown_cycle_low2'),
                           ('mcu_keytone_cycle_outputs', 'captured_keytone_cycle_outputs')):
        source[history] = [row for row in source[history] if row.get('proof', row)['cycle_serial'] <= serial]
        source[count] = len(source[history])
    return source


def zero_view(analog):
    power = analog.get('captured_game_midi_power')
    if power is None:
        return analog
    source = _zero_at_serial(analog, playback_serial(analog))
    del source['captured_game_midi_power']
    source.pop('captured_game_exit_zero', None)
    source.pop('captured_post_f1_keytone_ff', None)
    require(power.get('source_analog_sha256') == _digest(source),
        'the F1 power output lost its earlier native zero')
    return source


def exit_zero_view(analog):
    serial = analog['captured_game_exit_zero']['proof']['cycle_serial']
    source = _zero_at_serial(analog, serial)
    power = source.pop('captured_post_f1_keytone_ff', None)
    if power is not None:
        require(power['cycle_serial'] == serial and power['source_analog_sha256'] == _digest(source),
            'the post-race keytone power output lost its earlier native zero')
    return source


def current_analog_word(analog):
    """Resolve the most recent authored store by epoch and native output order."""
    clear = analog['captured_shutdown_cycle_low2'][-1]
    latest = (clear['cycle_serial'], 0, clear['value'])
    game = analog['captured_game_midi_power']
    latest = max(latest, (playback_serial(analog), 2, game['value']))
    exit_zero = analog.get('captured_game_exit_zero')
    if exit_zero is not None:
        latest = max(latest, (exit_zero['proof']['cycle_serial'], 1, exit_zero['value']))
    menu = analog.get('captured_post_f1_keytone_ff')
    if menu is not None:
        latest = max(latest, (menu['cycle_serial'], 2, menu['value']))
    output = analog['captured_keytone_cycle_outputs'][-1]
    return max(latest, (output['proof']['cycle_serial'], 2, output['value']))[2]


def live_start(owner, game, frame_sp):
    packet = bytes.fromhex(game['packet_hex'])
    parameter = int.from_bytes(packet[8:12], 'little')
    menu = game.get('menu') is True
    registered(owner, game['player'], menu=menu)
    frame = struct.pack('<9I', WOOD, WOOD_SIZE, 2, 0, WOOD, 2, WOOD_SIZE, 0x11, 0x081B62D3) if menu else FRAME
    return (owner._ordinary(frame_sp+0x6C, 36) == frame
        and owner._u32(frame_sp+0x14) == game['player']
        and owner._u32(frame_sp+0x94) == parameter
        and owner._u32(frame_sp+0x9C) == ILM
        and owner._u32(frame_sp+0xA4) == 0x081B67BB
        and owner._ordinary(ILM, 16) == packet
        and owner._ordinary(parameter, 36).hex() == game['parameter_hex'])


def source(program, *, menu=False):
    from .sim_call_audio_idle import GAME_EXIT, GAME_EXIT_TAG, GAME_START, GAME_TAG

    stop, analog = program._wt(), program._analog()
    zero = analog.get('captured_game_exit_zero' if menu else 'captured_shutdown_zero')
    proof = zero.get('proof') if isinstance(zero, dict) else None
    if not isinstance(proof, dict) or proof.get('purpose') != (GAME_EXIT if menu else GAME_START):
        return None
    if proof.get('cycle_serial') != program.cycle_serial - 1:
        return None
    machine = program._read.__self__
    idle_owner = machine.f1_exit_idle if menu else machine.virtual_voice_audio_off_zero
    clear_owner = machine.f1_exit_clear if menu else machine.opaque_voice_afe_off_clear
    zero_owner = machine.f1_exit_zero if menu else machine.analog_shutdown_queued_zero
    idle, clear = idle_owner._request, clear_owner._receipt
    stopped = zero_owner._sources['stop']
    require(type(idle) is dict and idle.get('tag') == (GAME_EXIT_TAG if menu else GAME_TAG)
        and idle.get('zero_request_sha256') == _digest(zero)
        and type(clear) is dict and clear['proof'].get('input_sha256') == _digest(idle)
        and clear['proof'].get('queued_output_sha256') == _digest(zero)
        and clear_owner._completed
        and stop['native_state2_observed'] and stop['completed_native_tick_events'] == 7
        and stopped['request'] == stop['request'] and (not menu or is_exit_stop(stop))
        and _digest(stop['request']) == proof['stop_request_sha256']
        and _digest(program._shutdown()) == proof['shutdown_history_sha256'],
        'the native game stop, delayed zero, idle and AFE clear do not form one chain')
    return dict(stop_sha256=_digest(stopped), zero_sha256=_digest(zero), idle_sha256=_digest(idle),
        clear_sha256=_digest(clear), am_cursor=proof['native_am_cursor_after'],
        register_queue=proof['native_register_queue_after'])


def live(program, *, menu=False):
    prior = source(program, menu=menu)
    screen = b'\xc2\xb0\xc2\xb0' if menu else b'\xc3\xb0\xc3\xb0'
    require(prior is not None and program._ordinary(0x712C6, 4) == screen,
        'the new request lacks the native F1 screen and cleanup history')
    packet = program._ordinary(ILM, 16)
    parameter = int.from_bytes(packet[8:12], 'little')
    player = program._u32(0x6B624)
    require(0 < parameter <= 0x100000 - 36 and not parameter & 3
        and 0 < player <= 0x100000 - 0x34 and not player & 3 and player != parameter
        and packet[:6] == bytes.fromhex('252441007a15') and packet[12:] == bytes(4)
        and program._u32(MED_SP+0xA4) == parameter and program._u32(MED_SP+0xAC) == ILM
        and program._u32(MED_SP+0xB4) == 0x081B67BB,
        'MED does not own the actual new packet and player')
    params = program._ordinary(parameter, 36)
    words = struct.unpack('<9I', params)
    address, size, tracks = (WOOD, WOOD_SIZE, 2) if menu else (ASSET, SIZE, 1)
    require((menu_parameters(params) if menu else
             words[:7] == (0x240001, 0, ASSET, SIZE, 0x7FFFFF11, 0, 0)
             and words[7] & 0xFFFF == 0xC901 and words[8] == 0x08040405)
        and program._ordinary(MED_SP+0x8C, 20) == struct.pack('<5I', address, tracks, size, 0x11, 0x081B62D3)
        and program._ordinary(MED_SP+0x14, 8) == struct.pack('<2I', 0x1C54C, 3 if menu else 1)
        and program._u32(MED_SP+0x24) == player
        and program._u32(0x40006594) == 0x280AC,
        'the F1 MIDI resource, one-track parser, MED frame or sound flags changed')
    if menu:
        from .programming_epoch_request import _live_identifier
        _live_identifier(program, parameter)
    else:
        require(program._ordinary(ASSET, 14) == b'MThd\0\0\0\x06\0\0\0\x01\x03\xc0',
            'the F1 resource header changed')
    registered(program, player, menu=menu)
    result = dict(prior=prior, player=player, packet_hex=packet.hex(), parameter_hex=params.hex())
    if menu:
        result['menu'] = True
    captured = (program._request or {}).get(MENU_KEY if menu else KEY)
    if captured is not None:
        require(result == captured, 'the live allocation changed during programming')
    return result


def menu_parameters(payload):
    if len(payload) != 36:
        return False
    words = struct.unpack('<9I', payload)
    return (words[:7] == (0x240001, 0, WOOD, WOOD_SIZE, 0x7FFFFF11, 0, 0)
        and words[7] & 0xFFFF == 0xC902 and words[8] == 0x082C0401)


def code(owner, start, length):
    image = getattr(owner, '_image', None)
    offset = start - 0x08000000
    require(type(image) is bytes and owner._ordinary(start, length) == image[offset:offset+length],
        'the native F1 audio path code changed')


def registered(owner, player, *, stop_header=b'\x03\0', menu=False):
    header = owner._ordinary(player, 4)
    address, size, parser, offset = (WOOD, WOOD_SIZE, 1, 0x42) if menu else (ASSET, SIZE, 0, 0xC4)
    require(owner._u32(0x6B624) == player
        and header == stop_header + bytes((parser, 0x64))
        and owner._ordinary(player+0x14, 20) == struct.pack('<5I', 0x1C54C, 0x081B58D9, 0x1C9EC, 0x0813D2F9, 0x0813D36D)
        and owner._ordinary(0x1C9EC, 12) == struct.pack('<3I', address, size, parser)
        and owner._u32(0x1C54C+8) == address + offset
        and owner._ordinary(0x1C54C+0x234, 64) == bytes(64),
        'the registered F1 player, parser or inactive channels changed')


def stop_source(owner):
    from .audio_programming_cycle import live_programming_snapshot

    program = live_programming_snapshot(owner._programming)
    game = idle_descriptor(program)
    if game is None:
        return None
    require(program['cycle_serial'] == owner.cycle_serial and program['completed']
        and program['phase'] == 'complete' and program['invalidating_native_observation'] is None,
        'stop must follow the completed F1 MIDI programming request')
    return program, game


def is_exit_stop(stop):
    from .wt_cycle_object import STRING_STOP

    if not isinstance(stop, dict):
        return False
    receipt = stop.get(STRING_STOP)
    request = stop.get('request')
    return (type(receipt) is dict and receipt.get('f1_exit') is True and type(request) is dict
        and request.get('owned_stop_by_string_sha256') == _digest(receipt))


def resumed_menu_row(machine):
    manager = machine.audio_runtime_epochs
    return (next((row for row in manager.epochs if (row.program._request or {}).get(MENU_KEY) is not None), None)
            if manager is not None else None)


def exit_afe_reenabled(machine):
    row = resumed_menu_row(machine)
    return row is not None and row.program._operation._board_op and row.program._operation._global_op


def validate_exit_cleanup(machine):
    from .analog_shutdown_queued_zero import AnalogShutdownQueuedZero
    from .opaque_voice_afe_off_clear import OpaqueVoiceAFEOffClear
    from .sim_call_audio_idle import GAME_EXIT_TAG, GAME_POLICY
    from .virtual_voice_audio_off_zero import VirtualVoiceAudioOffZero

    zero, idle, clear = machine.f1_exit_zero, machine.f1_exit_idle, machine.f1_exit_clear
    afe = machine.board.afe
    published = afe._game_exit_clear if afe is not None else None
    if machine.analog_shutdown_queued_zero is None:
        if any(owner is not None for owner in (zero, idle, clear, published)):
            raise ValueError('F1 exit cleanup lacks its native audio board')
        return
    if (type(zero) is not AnalogShutdownQueuedZero or zero._game_exit is not True or zero.enabled is not True
            or type(idle) is not VirtualVoiceAudioOffZero or type(clear) is not OpaqueVoiceAFEOffClear
            or clear.enabled is not True
            or idle.enabled is not (machine.profile.voice_audio_off_policy in (GAME_POLICY, 'virtual-post-voice-zero'))):
        raise ValueError('F1 exit cleanup owners differ from the selected profile')
    zero.validate_state()
    idle.validate_state()
    clear.validate_state()
    if clear._receipt != published or (published is not None
            and machine.voice_afe_off_authored_word() != (int(exit_afe_reenabled(machine)), 1)):
        raise ValueError('F1 exit lost its independently published native AFE clear')
    if zero._request is not None:
        proof = zero._request['proof']
        owners = [row for row in machine.audio_runtime_epochs.epochs if row.serial == proof['cycle_serial']]
        if (len(owners) != 1 or not is_exit_stop(owners[0].stop.snapshot())
                or _digest(owners[0].stop._request) != proof['stop_request_sha256']
                or _digest(owners[0].shutdown.snapshot()) != proof['shutdown_history_sha256']):
            raise ValueError('F1 exit cleanup is detached from its native stop and shutdown clear')
    if idle._request is not None and idle._request['tag'] != GAME_EXIT_TAG:
        raise ValueError('F1 exit idle cannot consume another request’s input')


def stop_queues(owner, program, game, am, queue):
    """Check the consumed F1 callback and the single authored playback FF."""
    start = owner._previous_starts[-1]()
    power = owner._analog().get('captured_post_f1_keytone_ff' if game.get('menu') else 'captured_game_midi_power')
    baseline = program['native_queue_baseline']
    cursor = baseline['am_cursor']
    dequeue = program['captured_am_dequeue']
    require(0 <= cursor < 0xFFFFFFFF and cursor == game['prior']['am_cursor']
        and (dequeue['producer'], dequeue['consumer_before'], dequeue['consumer_after'],
             dequeue['callback'], dequeue['argument'], dequeue['commit_pc'])
            == (cursor+1, cursor, cursor+1, 0x08184AF9, 0x20040, 0x080D977C)
        and start['issued_start_replies'] == 1 and power is not None
        and power['start_request_sha256'] == _digest(start['request'])
        and power['sleep_sha256'] == _digest(start['native_sleep_call'])
        and dequeue['device_tick'] < power['device_tick'] <= start['native_sleep_return']['device_tick'],
        'stop lost the consumed F1 programming callback or its native power-on')
    expected_am = list(baseline['am_words'])
    expected_am[:4] = [0x10, 0, cursor+1, cursor+1]
    slot = 4 + 2*(cursor & 7)
    expected_am[slot:slot+2] = [dequeue['callback'], dequeue['argument']]
    expected_queue = list(baseline['register_queue_words'])
    producer, consumer = expected_queue[:2]
    require(expected_queue == game['prior']['register_queue'] and producer == consumer < 0xFFFFFFFF,
        'stop lost the drained F1 register queue baseline')
    expected_queue[:2] = [producer+1, producer+1]
    slot = 2 + 2*(producer & 3)
    expected_queue[slot:slot+2] = [PORT, 0xFF]
    require(am == struct.pack('<20I', *expected_am) and queue == struct.pack('<10I', *expected_queue),
        'stop queues differ from the consumed F1 callback and native FF')


def validate_saved(machine, row, descriptor, gain, output):
    """Rebind the independent game cleanup, programming and power receipts."""
    program, tone = row.program, row.tone
    prior = descriptor['prior']
    menu = descriptor.get('menu') is True
    try:
        require(prior == source(program, menu=menu), 'saved programming lost the preceding native cleanup')
        require(0 < descriptor['player'] <= 0x100000 - 0x34 and not descriptor['player'] & 3
            and type(descriptor['packet_hex']) is str and len(bytes.fromhex(descriptor['packet_hex'])) == 16
            and type(descriptor['parameter_hex']) is str and len(bytes.fromhex(descriptor['parameter_hex'])) == 36,
            'saved native MED allocation changed')
        if menu:
            packet, params = (bytes.fromhex(descriptor[key]) for key in ('packet_hex', 'parameter_hex'))
            parameter = int.from_bytes(packet[8:12], 'little')
            require(menu_parameters(params) and packet[:6] == bytes.fromhex('252441007a15')
                and packet[12:] == bytes(4) and 0 < parameter <= 0x100000 - 36 and not parameter & 3
                and parameter != descriptor['player'], 'saved post-race MED playback packet changed')
        if gain is not None:
            menu_row = resumed_menu_row(machine)
            current_gain = 0x44 if menu_row is not None and menu_row.power._game_gain is not None else 0x99
            require(type(gain) is dict and (gain['address'], gain['width'], gain['value'], gain['pc'])
                == (0x80500200, 2, 0x44 if menu else 0x99, 0x081AD114)
                and tone._sleep_call['device_tick'] < gain['device_tick'] <= machine.device_clock()
                and gain['start_request_sha256'] == _digest(tone._request)
                and machine.board.config.get(0x80500200) == current_gain,
                'saved gain is not the authored H16 output of this native F1 request')
        if output is not None:
            analog = machine.analog_audio_power_request.snapshot()
            if menu:
                exit_zero_view(analog)
                require(output.get('cycle_serial') == row.serial, 'saved post-race power serial changed')
            else:
                zero_view(analog)
            require(gain is not None and (output['address'], output['width'], output['value'], output['pc'])
                == (PORT, 2, 0xFF, 0x080D8EAA)
                and output['gain_sha256'] == _digest(gain)
                and output['start_request_sha256'] == _digest(tone._request)
                and output['sleep_sha256'] == _digest(tone._sleep_call)
                and gain['device_tick'] < output['device_tick'] <= machine.device_clock()
                and (tone._sleep_return is None or output['device_tick'] <= tone._sleep_return['device_tick']),
                'saved power-on is not the authored H16 output of this native first wait')
        require(tone._reply is None or output is not None, 'saved F1 start reply lacks the actual power-on store')
    except Trap as error:
        raise ValueError(str(error)) from error
