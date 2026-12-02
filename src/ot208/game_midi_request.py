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


def zero_view(analog):
    power = analog.get('captured_game_midi_power')
    if power is None:
        return analog
    source = dict(analog, authored_configuration_word=0,
        partial_control_word=dict(representative=0, known_mask=31, unknown_mask=0xFFE0))
    del source['captured_game_midi_power']
    require(analog.get('authored_configuration_word') == 0xFF
        and analog.get('partial_control_word') == dict(representative=31, known_mask=31, unknown_mask=0xFFE0)
        and power.get('source_analog_sha256') == _digest(source),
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


def registered(owner, player):
    require(owner._u32(0x6B624) == player and owner._ordinary(player, 4) == bytes.fromhex('03000064')
        and owner._ordinary(player+0x14, 20) == struct.pack('<5I', 0x1C54C, 0x081B58D9, 0x1C9EC, 0x0813D2F9, 0x0813D36D)
        and owner._ordinary(0x1C9EC, 12) == struct.pack('<3I', ASSET, SIZE, 0)
        and owner._u32(0x1C54C+8) == ASSET + 0xC4
        and owner._ordinary(0x1C54C+0x234, 64) == bytes(64),
        'the registered F1 player, parser or inactive channels changed')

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
