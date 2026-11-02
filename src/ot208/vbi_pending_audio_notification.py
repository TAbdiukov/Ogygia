"""Capture one native MCU-to-DSP audio notification; never deliver an IRQ.

The software purpose is supported by the matching VBI_Reset family source.
Physical SHARE2 request/readback/vector behavior remains unimplemented.
"""
import copy
import hashlib
import struct

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256


PORT = 0x80320004
STORE_PC = 0x08184B86
RETURN_PC = 0x080D977E
FRAME_SP = 0x40005C14
IDLE_ROW = 0x082370AA
CODE_WINDOWS = ((0x08184AF8, 0x10C), (0x080DA2DC, 0x24),
                (0x080D9740, 0x54), (0x080D92B4, 0x10), (IDLE_ROW, 6))
PREFIX_OUTPUTS = ((0x580003F8, 2, 0x08184B68), (0x580003FA, 0x40, 0x08184B6A),
    (0x580003FC, 0x20, 0x08184B6E), (0x58000400, 0x360, 0x08184B74),
    (0x58000246, 0x8000, 0x08184B7A), (0x5800020C, None, 0x080DA2E6),
    (0x5800020E, None, 0x080DA2EC), (0x58000210, None, 0x080DA2F0),
    (0x58000218, 0, 0x080DA2F4))


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 pending VBI audio notification: ' + detail)


class VBIPendingAudioNotification:
    def __init__(self, firmware_data, *, memory_read, registers, afe_start_snapshot,
                 sherif_snapshot, sherif_words, enabled=False):
        if type(enabled) is not bool:
            raise ValueError('VBI audio notification capture enable must be boolean')
        if not isinstance(firmware_data, (bytes, bytearray, memoryview)):
            raise ValueError('VBI audio notification capture requires the external unlocked image')
        self._image = bytes(firmware_data)
        if len(self._image) != 0x400000 or hashlib.sha256(self._image).hexdigest() != UNLOCKED_IMAGE_SHA256:
            raise ValueError('VBI audio notification unlocked image identity mismatch')
        if not all(callable(callback) for callback in (memory_read, registers, afe_start_snapshot,
                                                       sherif_snapshot, sherif_words)):
            raise ValueError('VBI audio notification requires native memory/register/AFE/SHERIF callbacks')
        self.enabled, self._read, self._regs = enabled, memory_read, registers
        self._afe, self._sherif, self._words = afe_start_snapshot, sherif_snapshot, sherif_words
        self._request = None

    @property
    def sequence_pending(self):
        return False

    def _ordinary(self, address, size):
        _guard(type(address) is int and type(size) is int and size > 0 and any(
            start <= address < address + size <= end for start, end in (
                (0, 0x100000), (0x08000000, 0x08400000), (0x40000000, 0x4000A000))),
            'guard source is outside bounded ordinary memory')
        data = self._read(address, size)
        _guard(isinstance(data, (bytes, bytearray, memoryview)) and len(data) == size,
               'ordinary-memory provenance is incomplete')
        return bytes(data)

    def _proof(self, sp):
        expected = {0: 0x838, 1: 0x80320000, 2: 10, 3: 10, 4: 0x360, 5: 2, 6: 0x40, 7: 0x40,
                    13: FRAME_SP, 14: 0x08184B83, 15: STORE_PC}
        _guard(type(sp) is int and sp == FRAME_SP and all(
            type(self._regs(register)) is int and self._regs(register) == value
            for register, value in expected.items()),
            'native notification operands, encoded audio parameters or caller changed')
        _guard(self._ordinary(0x45BAC, 24) == struct.pack('<6I', 0, 0, 1, 1, 0x08184AF9, 0x20040)
               and self._ordinary(0x45B78, 1) == b'\0',
               'the first consumed native audio packet/callback is not current')
        _guard(self._ordinary(FRAME_SP + 0x14, 20) == struct.pack('<5I',
                0x45BAC, 1, 0x580002A4, 0, 0x080D977F),
               'the actual dispatcher/callback saved frame changed')
        for address, size in CODE_WINDOWS:
            offset = address - 0x08000000
            _guard(self._ordinary(address, size) == self._image[offset:offset + size],
                   'live audio caller, idle helper/table, WTDMA helper or dispatcher changed')
        afe = self._afe()
        expected_afe = dict(enabled=True, firmware_sha256=UNLOCKED_IMAGE_SHA256,
            mcu_start_requests=1, pending_engine_request=True, mcu_configuration_reads=1,
            mcu_configuration_reasserts=1, shared_operation_bus_word=1)
        _guard(isinstance(afe, dict) and all(type(afe.get(key)) is type(value) and afe[key] == value
                for key, value in expected_afe.items()),
               'the actual AFE start request/configuration tail is not complete and still pending')
        for key, record in (
                ('captured_start', dict(address=0x80400020, width=2, value=1, pc=0x081845A2)),
                ('captured_configuration_read', dict(address=0x80400024, width=2, value=0x900, pc=0x081845A4)),
                ('captured_configuration_reassert', dict(address=0x80400024, width=2, value=0x900, pc=0x081845B0))):
            candidate = afe.get(key)
            _guard(isinstance(candidate, dict) and candidate == record
                   and all(type(candidate.get(field)) is int for field in record),
                   'AFE predecessor request/read/reassert provenance changed')
        state, words = self._sherif(), self._words()
        _guard(isinstance(state, dict) and state.get('enabled') is True and state.get('active') is True
               and state.get('firmware_sha256') == UNLOCKED_IMAGE_SHA256,
               'authoritative MCU SHERIF ownership is not active')
        _guard(isinstance(words, dict) and all(type(address) is int and 0 <= address <= 0xFFFFFFFF
               and type(value) is int and 0 <= value <= 0xFFFF for address, value in words.items()),
               'the fully known MCU-authored SHERIF map is incomplete or ill-typed')
        digest = hashlib.sha256(b''.join(struct.pack('<IH', address, value)
            for address, value in sorted(words.items()))).hexdigest()
        _guard(type(state.get('known_word_count')) is int and state['known_word_count'] == len(words)
               and state.get('full_known_words_sha256') == digest,
               'the SHERIF snapshot and fully known word map do not describe the same state')
        offset = IDLE_ROW - 0x08000000
        row = struct.unpack_from('<3H', self._image, offset)
        expected_prefix, prefix = [], []
        for index, (address, value, pc) in enumerate(PREFIX_OUTPUTS):
            value = row[index - 5] if value is None else value
            _guard(type(words.get(address)) is int and words[address] == value,
                   'the native audio/idle-delay parameter payload is absent, partial or changed')
            expected_prefix.append(dict(operation='write', address=address, width=2, pc=pc))
            prefix.append(dict(address=address, width=2, value=value, pc=pc))
        recent = state.get('recent')
        _guard(isinstance(recent, list) and len(recent) >= len(expected_prefix)
               and recent[-len(expected_prefix):] == expected_prefix
               and all(all(type(record.get(field)) is int for field in ('address', 'width', 'pc'))
                       for record in recent[-len(expected_prefix):]),
               'the nine actual preceding native SHERIF writes are missing, reordered or stale')
        return dict(afe_start_pending=True, sherif_known_word_count=len(words),
            sherif_known_words_sha256=digest, native_parameter_prefix=prefix)

    def write_override(self, address, width, value, *, pc, sp=None):
        if self._request is not None:
            if address == PORT or pc == STORE_PC:
                _guard(False, 'the single notification is already pending; retries/repeats remain unsupported')
            return False
        if not self.enabled:
            return False
        if address != PORT and pc != STORE_PC:
            return False
        _guard(type(address) is int and address == PORT and type(width) is int and width == 2
               and type(value) is int and value == 0x838 and type(pc) is int and pc == STORE_PC,
               'only the exact native halfword0838 notification request is captured')
        proof = self._proof(sp)
        self._request = dict(address=address, width=width, value=value, pc=pc, proof=proof)
        return True

    def read_override(self, address, width, *, pc=None, sp=None, r2=None):
        if address == PORT and (self.enabled or self._request is not None):
            _guard(False, 'notification readback/self-clearing state/acknowledgement remains UNKNOWN')
        return None

    def snapshot(self):
        return dict(enabled=self.enabled, firmware_sha256=UNLOCKED_IMAGE_SHA256,
            classification='CONFIRMED MCU-authored0838 output; STRONG INFERENCE family VBI_Reset notification',
            mcu_notification_requests=int(self._request is not None),
            pending_notification=self._request is not None,
            captured_request=copy.deepcopy(self._request), sequence_pending=False,
            physical_register_readback_self_clear_vector='UNKNOWN; no readback provided',
            dsp_and_mcu_interrupt_delivery='unimplemented; none generated',
            dsp_processing_samples_results_acknowledgements='unimplemented; no response or completion supplied',
            playback_control_5800041c='unowned; no reset0, readiness2 or acknowledgement inferred',
            future_notifications_and_retries='unsupported')

    def trace_snapshot(self):
        return self.snapshot()
