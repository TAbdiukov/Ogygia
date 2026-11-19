"""Selected virtual idle inputs after an actual MED stop and cleanup store."""
import struct

from phoneemu.errors import Trap
from .analog_shutdown_queued_zero import GAME_START
from .voice_dac_route_requests import _digest, _matches, _sha, _uint


TAG = 'virtual-sim-call-audio-idle-v1'
POLICY = 'virtual-sim-call-idle'
GAME_TAG = 'virtual-game-start-audio-idle-v1'
GAME_POLICY = 'virtual-game-start-idle'
IDLE_TAGS = (TAG, GAME_TAG)
IDLE_POLICIES = (POLICY, GAME_POLICY)
PORT, READ_PC, FRAME_SP = 0x80500208, 0x080D8EE8, 0x40005C14
FLAG_BYTES = '0000000001000000'
TASK = dict(tcb=0x29490, header_hex='4b5341544d4d49004d4d4920', entry=0x08031D99, self_link=0x29490)
FRAME_TAIL = (0x45BAC, 1, 0x580002A4, 0x080D9785)
KEYS = {'tag', 'address', 'width', 'value', 'pc', 'registers', 'cpsr', 'native_frame',
        'device_tick', 'zero_request_sha256', 'am_queue', 'code_sha256'}


def guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 virtual SIM call audio idle: ' + detail)


def queued_zero(zero, tag=TAG):
    """Return the actual consumed output's typed queue and time."""
    proof = zero.get('proof') if type(zero) is dict else None
    guard(tag in IDLE_TAGS and _matches(zero, dict(address=PORT, width=2, value=0, pc=0x080D8EAA))
          and type(proof) is dict and _sha(proof.get('stop_request_sha256'))
          and _uint(proof.get('device_tick'), 0xFFFFFFFFFFFFFFFF), 'missing native cleanup zero receipt')
    words = proof.get('native_register_queue_after')
    guard(type(words) is list and len(words) == 10 and all(_uint(v) for v in words),
          'actual consumed zero queue is malformed')
    if tag == TAG:
        guard(_matches(proof, dict(cycle_serial=7)) and words[:2] == [14, 14] and words[8:] == [PORT, 0],
              'actual consumed SIM-call zero queue changed')
    else:
        before = proof.get('native_register_queue_before')
        guard(proof.get('purpose') == GAME_START and _uint(proof.get('native_am_cursor_after'))
              and type(before) is list and len(before) == 10 and all(_uint(v) for v in before)
              and before[0] == before[1] and 0 < before[0] < 0xFFFFFFFF,
              'the game-start zero has no actual prior native queue')
        expected = [before[0] + 1, before[0] + 1, *before[2:]]
        slot = 2 + 2 * (before[0] & 3)
        expected[slot:slot + 2] = [PORT, 0]
        guard(words == expected, 'the game-start zero lost its fresh queue slot')
    return tuple(words), proof['device_tick']


def retained(row, zero, *, tag=TAG):
    """Validate the independent input against the actual CPU publication."""
    queue, tick = queued_zero(zero, tag)
    am_cursor = 14 if tag == TAG else zero['proof']['native_am_cursor_after']
    guard(type(row) is dict and set(row) == KEYS
          and _matches(row, dict(tag=tag, address=PORT, width=2, value=0, pc=READ_PC, cpsr=0x20000033))
          and row['zero_request_sha256'] == _digest(zero)
          and _uint(row['device_tick'], 0xFFFFFFFFFFFFFFFF) and row['device_tick'] > tick,
          'the single supplied input lost its actual source')
    regs, frame, am = (row[k] for k in ('registers', 'native_frame', 'am_queue'))
    guard(type(regs) is tuple and regs == (0x80000300, 0x80500200, 0, FRAME_SP, 0x45B74, 0x45B64, 0, 0,
          0x59CBC, 0xFFFF, 0x400054B0, 0x2948C, 0x080D9651, FRAME_SP, 0x080D9785, READ_PC)
          and all(_uint(v) for v in regs)
          and type(frame) is tuple and len(frame) == 18 and all(_uint(v) for v in frame)
          and frame[4:10] == (PORT, 0, *FRAME_TAIL) and frame[17] == 0x40003255
          and type(am) is tuple and len(am) == 20 and all(_uint(v) for v in am)
          and am[:4] == (0, 0, am_cursor, am_cursor)
          and am[4:] == (0x08184AF9, 0x20040, 0x080D97F5, 0)*4,
          'the native frame, queue or registers do not match the cleanup')
    return queue


def capture(owner, address, width, pc, sp, r2, source):
    zero, analog = source['call_idle'], source['analog']
    word = owner._word()
    guard(_matches(analog, dict(authored_configuration_word=0)) and
          _matches(analog.get('partial_control_word'), dict(representative=0, known_mask=31, unknown_mask=0xFFE0))
          and analog.get('captured_shutdown_zero') == zero and type(word) is tuple
          and word == (0, 31) and all(type(value) is int for value in word),
          'current analog authority differs from the actual low-five-bit zero store')
    guard(type(width) is int and width == 2 and type(sp) is int and sp == FRAME_SP
          and type(r2) is int and r2 == 0, 'the native halfword operands changed')
    frame = struct.unpack('<18I', owner._ordinary(FRAME_SP, 72))
    tag = source.get('idle_tag', TAG)
    row = dict(tag=tag, address=address, width=width, value=0, pc=pc, cpsr=owner._cpsr(),
               registers=tuple(owner._regs(n) for n in range(16)), native_frame=frame,
               device_tick=owner._clock(), zero_request_sha256=_digest(zero),
               am_queue=struct.unpack('<20I', owner._ordinary(0x45BAC, 80)), code_sha256=owner._code(True))
    queue = retained(row, zero, tag=tag)
    tcb = TASK['tcb']
    guard(owner._ordinary(0x45B7C, 40) == struct.pack('<10I', *queue)
          and owner._ordinary(0x45B74, 8).hex() == FLAG_BYTES
          and owner._ordinary(0x40006594, 4) == tcb.to_bytes(4, 'little')
          and owner._ordinary(tcb+12, 12).hex() == TASK['header_hex']
          and int.from_bytes(owner._ordinary(tcb+0x5C, 4), 'little') == TASK['entry']
          and int.from_bytes(owner._ordinary(tcb+0x80, 4), 'little') == tcb,
          'the consumed queue or registered native task changed')
    if tag == GAME_TAG:
        guard(owner._ordinary(0x712C6, 4) == b'\xc3\xb0\xc3\xb0'
              and owner._ordinary(0x96A38, 8) == bytes(8),
              'the native game activation context changed')
    return row
