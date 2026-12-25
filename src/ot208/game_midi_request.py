"""Evidence for the F1 Race MIDI request after the native game-start cleanup."""
import struct

from phoneemu.errors import Trap
from .virtual_wt_stop_service import _digest

KEY = 'native_f1_midi_request'
ASSET, SIZE = 0x08268B04, 0x9AF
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


def playback_serial(analog):
    if analog.get('captured_game_midi_power') is not None:
        return analog['captured_shutdown_zero']['proof']['cycle_serial']
    return None


def keytone_serials(analog, end):
    game = playback_serial(analog)
    return [serial for serial in range(3, end) if serial != game]


def zero_view(analog):
    power = analog.get('captured_game_midi_power')
    if power is None:
        return analog
    source = dict(analog, authored_configuration_word=0,
        partial_control_word=dict(representative=0, known_mask=31, unknown_mask=0xFFE0))
    del source['captured_game_midi_power']
    source.pop('captured_game_exit_zero', None)
    serial = playback_serial(analog)
    for count, history in (('mcu_shutdown_cycle_low2_clears', 'captured_shutdown_cycle_low2'),
                           ('mcu_keytone_cycle_outputs', 'captured_keytone_cycle_outputs')):
        source[history] = [row for row in source[history] if row.get('proof', row)['cycle_serial'] <= serial]
        source[count] = len(source[history])
    require(power.get('source_analog_sha256') == _digest(source),
        'the F1 power output lost its earlier native zero')
    return source


def live_start(owner, game, frame_sp):
    packet = bytes.fromhex(game['packet_hex'])
    parameter = int.from_bytes(packet[8:12], 'little')
    registered(owner, game['player'])
    return (owner._ordinary(frame_sp+0x6C, 36) == FRAME
        and owner._u32(frame_sp+0x14) == game['player']
        and owner._u32(frame_sp+0x94) == parameter
        and owner._u32(frame_sp+0x9C) == ILM
        and owner._u32(frame_sp+0xA4) == 0x081B67BB
        and owner._ordinary(ILM, 16) == packet
        and owner._ordinary(parameter, 36).hex() == game['parameter_hex'])


def source(program):
    stop, analog = program._wt(), program._analog()
    zero = analog.get('captured_shutdown_zero')
    proof = zero.get('proof') if isinstance(zero, dict) else None
    if not isinstance(proof, dict) or proof.get('purpose') != 'native-game-start':
        return None
    if proof.get('cycle_serial') != program.cycle_serial - 1:
        return None
    machine = program._read.__self__
    idle = machine.virtual_voice_audio_off_zero._request
    clear = machine.opaque_voice_afe_off_clear._receipt
    require(type(idle) is dict and idle.get('tag') == 'virtual-game-start-audio-idle-v1'
        and idle.get('zero_request_sha256') == _digest(zero)
        and type(clear) is dict and clear['proof'].get('input_sha256') == _digest(idle)
        and clear['proof'].get('queued_output_sha256') == _digest(zero)
        and machine.opaque_voice_afe_off_clear._completed
        and stop['native_state2_observed'] and stop['completed_native_tick_events'] == 7
        and _digest(stop['request']) == proof['stop_request_sha256']
        and _digest(program._shutdown()) == proof['shutdown_history_sha256'],
        'the native game stop, delayed zero, idle and AFE clear do not form one chain')
    return dict(stop_sha256=_digest(stop), zero_sha256=_digest(zero), idle_sha256=_digest(idle),
        clear_sha256=_digest(clear), am_cursor=proof['native_am_cursor_after'],
        register_queue=proof['native_register_queue_after'])


def live(program):
    prior = source(program)
    require(prior is not None and program._ordinary(0x712C6, 4) == b'\xc3\xb0\xc3\xb0',
        'the new request does not follow a live native F1 game start')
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
    require(words[:7] == (0x240001, 0, ASSET, SIZE, 0x7FFFFF11, 0, 0)
        and words[7] & 0xFFFF == 0xC901 and words[8] == 0x08040405
        and program._ordinary(ASSET, 14) == b'MThd\0\0\0\x06\0\0\0\x01\x03\xc0'
        and program._ordinary(MED_SP+0x8C, 20) == FRAME[16:]
        and program._ordinary(MED_SP+0x14, 8) == struct.pack('<2I', 0x1C54C, 1)
        and program._u32(MED_SP+0x24) == player
        and program._u32(0x40006594) == 0x280AC,
        'the F1 MIDI resource, one-track parser, MED frame or sound flags changed')
    registered(program, player)
    result = dict(prior=prior, player=player, packet_hex=packet.hex(), parameter_hex=params.hex())
    if record(program) is not None:
        require(result == record(program), 'the live F1 allocation changed during programming')
    return result


def code(owner, start, length):
    image = getattr(owner, '_image', None)
    offset = start - 0x08000000
    require(type(image) is bytes and owner._ordinary(start, length) == image[offset:offset+length],
        'the native F1 audio path code changed')


def registered(owner, player, *, stop_header=b'\x03\0'):
    header = owner._ordinary(player, 4)
    require(owner._u32(0x6B624) == player
        and header == stop_header + b'\0\x64'
        and owner._ordinary(player+0x14, 20) == struct.pack('<5I', 0x1C54C, 0x081B58D9, 0x1C9EC, 0x0813D2F9, 0x0813D36D)
        and owner._ordinary(0x1C9EC, 12) == struct.pack('<3I', ASSET, SIZE, 0)
        and owner._u32(0x1C54C+8) == ASSET + 0xC4
        and owner._ordinary(0x1C54C+0x234, 64) == bytes(64),
        'the registered F1 player, parser or inactive channels changed')


def stop_source(owner):
    from .audio_programming_cycle import live_programming_snapshot

    program = live_programming_snapshot(owner._programming)
    game = start_descriptor(program)
    if game is None:
        return None
    require(program['cycle_serial'] == owner.cycle_serial and program['completed']
        and program['phase'] == 'complete' and program['invalidating_native_observation'] is None,
        'stop must follow the completed F1 MIDI programming request')
    return program, game


def is_exit_stop(stop):
    from .wt_cycle_object import STRING_STOP

    receipt = stop.get(STRING_STOP)
    request = stop.get('request')
    return (type(receipt) is dict and receipt.get('f1_exit') is True and type(request) is dict
        and request.get('owned_stop_by_string_sha256') == _digest(receipt))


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
    if clear._receipt != published or (published is not None and machine.voice_afe_off_authored_word() != (0, 1)):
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
    power = owner._analog().get('captured_game_midi_power')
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
    try:
        require(prior == source(program), 'saved programming lost the preceding native cleanup')
        require(0 < descriptor['player'] <= 0x100000 - 0x34 and not descriptor['player'] & 3
            and type(descriptor['packet_hex']) is str and len(bytes.fromhex(descriptor['packet_hex'])) == 16
            and type(descriptor['parameter_hex']) is str and len(bytes.fromhex(descriptor['parameter_hex'])) == 36,
            'saved native MED allocation changed')
        if gain is not None:
            require(type(gain) is dict and (gain['address'], gain['width'], gain['value'], gain['pc'])
                == (0x80500200, 2, 0x99, 0x081AD114)
                and tone._sleep_call['device_tick'] < gain['device_tick'] <= machine.device_clock()
                and gain['start_request_sha256'] == _digest(tone._request)
                and machine.board.config.get(0x80500200) == 0x99,
                'saved gain is not the authored H16 output of this native F1 request')
        if output is not None:
            analog = machine.analog_audio_power_request.snapshot()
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
