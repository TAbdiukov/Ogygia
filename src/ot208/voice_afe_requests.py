"""Retain the first actual MCU VAFEON request; no voice engine or replies."""
from copy import deepcopy
from hashlib import sha256

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256


ADDRESS, STORE_PC = 0x80400000, 0x080D91A2
CODE_START, CODE_SIZE = 0x080D918C, 0x22
CLASSIFICATION = 'CONFIRMED MCU VAFEON request only; physical voice operation and8kHz IRQs UNKNOWN'


def _guard(ok, detail):
    if not ok:
        raise Trap('Unsupported OT208 voice AFE request: ' + detail)


def _uint(value, maximum=0xFFFFFFFF):
    return type(value) is int and 0 <= value <= maximum


class VoiceAFERequests:
    def __init__(self, image, backing_dict, *, memory_read, registers, device_clock, enabled=False):
        if type(image) is not bytes or len(image) != 0x400000 or sha256(image).hexdigest() != UNLOCKED_IMAGE_SHA256:
            raise ValueError('Voice AFE capture requires the verified external unlocked image')
        if type(enabled) is not bool or type(backing_dict) is not dict:
            raise ValueError('Voice AFE capture requires boolean capability and shared backing')
        if any(not callable(value) for value in (memory_read, registers, device_clock)):
            raise ValueError('Voice AFE capture requires native memory/register/clock callbacks')
        self._image, self._read, self._regs, self._clock = image, memory_read, registers, device_clock
        self.enabled, self.backing = enabled, backing_dict
        self._voice_requests = []

    def write_override(self, address, width, value, *, pc, sp=None):
        if not self.enabled or address != ADDRESS:
            return False
        if not self._voice_requests and type(value) is int and value == 0:
            return False  # The original passive startup owner keeps native zeros.
        _guard(not self._voice_requests, 'a later stop/reassertion has not been observed')
        _guard(all(type(v) is int for v in (address, width, value, pc))
               and width == 2 and value == 1 and pc == STORE_PC,
               'only the actual first native H16 VAFEON1 store is supported')
        registers = tuple(self._regs(n) for n in range(16))
        _guard(all(_uint(v) for v in registers) and registers[15] == pc
               and registers[0] == registers[1] == 1 and registers[2] == ADDRESS,
               'native OR1 result, destination or current store operands changed')
        stack = registers[13]
        _guard(not stack & 3 and (0 < stack < 0x100000 or 0x40000000 <= stack < 0x4000A000)
               and (sp is None or type(sp) is int and sp == stack), 'native stack identity is invalid')
        prior = self.backing.get(ADDRESS)
        _guard(type(prior) is int and prior == 0, 'the actual previously authored voice control is not zero')
        code = self._image[CODE_START - 0x08000000:CODE_START - 0x08000000 + CODE_SIZE]
        _guard(self._read(CODE_START, CODE_SIZE) == code, 'native VAFEON read/OR/store code changed')
        tick = self._clock()
        _guard(_uint(tick, 0xFFFFFFFFFFFFFFFF), 'actual device clock is unavailable')
        record = dict(address=address, width=width, value=value, pc=pc, sp=stack,
                      device_tick=tick, registers=registers, prior_authored_word=prior,
                      native_code_sha256=sha256(code).hexdigest())
        # This is the native bus request, not a fabricated engine readback.
        self.backing[ADDRESS] = value
        self._voice_requests.append(record)
        return True

    def read_override(self, address, width, *, pc=None, sp=None, r2=None):
        if self.enabled and address == ADDRESS and self._voice_requests:
            _guard(False, 'voice operation readback remains unknown after the request')
        return None

    def snapshot(self):
        return dict(enabled=self.enabled, firmware_sha256=UNLOCKED_IMAGE_SHA256,
                    classification=CLASSIFICATION, mcu_voice_requests=len(self._voice_requests),
                    pending_voice_operation_request=bool(self._voice_requests),
                    captured_requests=deepcopy(self._voice_requests),
                    authored_operation_word=1 if self._voice_requests else None,
                    engine='not implemented; no8kHz IRQ, reset completion, samples or speech supplied')

    def validate_state(self):
        if (type(self._image) is not bytes or len(self._image) != 0x400000
                or sha256(self._image).hexdigest() != UNLOCKED_IMAGE_SHA256
                or type(self.enabled) is not bool or type(self.backing) is not dict
                or type(self._voice_requests) is not list or len(self._voice_requests) > 1
                or not self.enabled and self._voice_requests):
            raise ValueError('Invalid voice AFE capability/history')
        if not self._voice_requests:
            if ADDRESS in self.backing and (type(self.backing[ADDRESS]) is not int or self.backing[ADDRESS] != 0):
                raise ValueError('Unissued voice AFE owner cannot import an active control word')
            return
        record = self._voice_requests[0]
        keys = {'address', 'width', 'value', 'pc', 'sp', 'device_tick', 'registers',
                'prior_authored_word', 'native_code_sha256'}
        code = self._image[CODE_START - 0x08000000:CODE_START - 0x08000000 + CODE_SIZE]
        if (type(record) is not dict or set(record) != keys
                or any(type(record.get(k)) is not int or record[k] != v for k, v in
                       dict(address=ADDRESS, width=2, value=1, pc=STORE_PC, prior_authored_word=0).items())
                or not _uint(record.get('device_tick'), 0xFFFFFFFFFFFFFFFF)
                or type(record.get('registers')) is not tuple or len(record['registers']) != 16
                or not all(_uint(v) for v in record['registers'])
                or record['registers'][0] != 1 or record['registers'][1] != 1
                or record['registers'][2] != ADDRESS or record['registers'][15] != STORE_PC
                or type(record.get('sp')) is not int or record['sp'] != record['registers'][13]
                or record['sp'] & 3 or not (0 < record['sp'] < 0x100000 or 0x40000000 <= record['sp'] < 0x4000A000)
                or record.get('native_code_sha256') != sha256(code).hexdigest()
                or type(self.backing.get(ADDRESS)) is not int or self.backing[ADDRESS] != 1):
            raise ValueError('Voice AFE request lost its exact native bus/source history')
