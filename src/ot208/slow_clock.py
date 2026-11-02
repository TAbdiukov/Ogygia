"""A native slow-clock frequency request invalidates the older boot seed.

MT6223 section7.2 names these measurement ports. No new completion, frequency
result, interrupt, pause behavior or physical oscillator value is supplied.
"""
import hashlib

from phoneemu.errors import Trap
from .provisioning import UNLOCKED_SHA256


CONTROL, STATUS, DURATION = 0x80200218, 0x8020021C, 0x80200220
RESULT_HIGH, RESULT_LOW = 0x80200224, 0x80200228
DURATION_PC, CONTROL_READ_PC, START_PC = 0x0819C6CA, 0x0819C6D0, 0x0819C6D4
HELPER, HELPER_SIZE = 0x0819C6B0, 0x54
CALLER, CALLER_SIZE, DURATION_SOURCE = 0x0819C704, 0x38, 0x0826DBEA
OUTPUTS = frozenset((STATUS, RESULT_HIGH, RESULT_LOW))
OWNED = OUTPUTS | {CONTROL, DURATION}


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 slow-clock frequency measurement: ' + detail)


class SlowClockFrequencyRequest:
    def __init__(self, firmware_data, *, memory_read, known_control_request=None):
        if not isinstance(firmware_data, (bytes, bytearray, memoryview)):
            raise ValueError('Slow-clock request requires the external unlocked image')
        self._image = bytes(firmware_data)
        if len(self._image) != 0x400000 or hashlib.sha256(self._image).hexdigest() != UNLOCKED_SHA256:
            raise ValueError('Slow-clock request unlocked image identity mismatch')
        if not callable(memory_read) or known_control_request is not None and not callable(known_control_request):
            raise ValueError('Slow-clock request requires ordinary memory and optional known-request callbacks')
        self._read, self._request = memory_read, known_control_request
        self.duration = self._sp = None
        self.phase = 'inactive'
        self.control_read_seen = False
        self.control_request = None
        self.start_requests = 0

    @property
    def outputs_invalidated(self):
        return self.phase != 'inactive'

    def _ordinary(self, address, size):
        _guard(any(start <= address < address + size <= end for start, end in (
            (0, 0x100000), (0x08000000, 0x08400000), (0x40000000, 0x4000A000))),
               'guard source is outside bounded ordinary RAM/ROM')
        data = self._read(address, size)
        _guard(isinstance(data, (bytes, bytearray, memoryview)) and len(data) == size,
               'ordinary-memory capture is incomplete')
        return bytes(data)

    def _unchanged(self, address, size):
        offset = address - 0x08000000
        _guard(self._ordinary(address, size) == self._image[offset:offset + size],
               'native frequency request helper/caller/source changed')

    @staticmethod
    def _width(width):
        _guard(type(width) is int and width == 2, 'access is not an exact native halfword')

    def _context(self, sp):
        _guard(type(sp) is int and not sp & 3 and 0x40000000 <= sp and sp + 0x48 <= 0x4000A000,
               'native frequency-request frame is outside bounded SRAM')
        _guard(self._sp is None or sp == self._sp, 'native frequency-request frame changed')
        self._unchanged(HELPER, HELPER_SIZE)
        self._unchanged(CALLER, CALLER_SIZE)
        self._unchanged(DURATION_SOURCE, 2)
        _guard(int.from_bytes(self._ordinary(sp + 4, 4), 'little') == 0x0819C739
               and int.from_bytes(self._ordinary(sp + 0x44, 4), 'little') == 0x080EF05B,
               'frequency request belongs to an unsupported native caller')
        _guard(self._ordinary(0xFAD0, 1) == b'\1', 'native frequency-request pending flag is not set')

    def read_override(self, address, width, *, pc=None, sp=None):
        if not self.outputs_invalidated or address not in OWNED:
            return None  # Earlier bootstrap owns its original seed policy.
        _guard(type(address) is int, 'access address is not an exact integer')
        self._width(width)
        if address in OUTPUTS:
            raise Trap('Unsupported OT208 slow-clock frequency measurement: fresh status/result is UNKNOWN; '
                       'the previous bootstrap seed is invalid after the new duration request')
        if address == DURATION:
            return self.duration  # Documented R/W field, actually authored by the native MCU.
        _guard(type(pc) is int and pc == CONTROL_READ_PC and self.phase == 'configured'
               and not self.control_read_seen, 'SM_CON is write-only; unscoped/repeated readback is UNKNOWN')
        self._context(sp)
        _guard(callable(self._request), 'native write-only RMW requires an explicit known MCU request-shadow policy')
        prior = self._request()
        _guard(type(prior) is int and prior == 1,
               'previous MCU control request is not the known frequency-only request1')
        self.control_request, self.control_read_seen = prior, True
        return prior  # Explicit request-shadow echo, not a physical status or measurement.

    def write_override(self, address, width, value, *, pc=None, sp=None):
        if address == DURATION and pc == DURATION_PC:
            self._width(width)
            _guard(type(address) is int and type(pc) is int and self.phase == 'inactive'
                   and type(value) is int and value == 0x1FFF,
                   'initial runtime measurement duration is invalid or repeated')
            self._context(sp)
            _guard(int.from_bytes(self._ordinary(DURATION_SOURCE, 2), 'little') == value,
                   'measurement duration does not match the supplied native ROM source')
            self.duration, self._sp, self.phase = value, sp, 'configured'
            return True  # Invalidate old outputs before any subsequent status/read fallback.
        if not self.outputs_invalidated or address not in OWNED:
            return False
        self._width(width)
        _guard(type(address) is int and address == CONTROL and type(pc) is int and pc == START_PC and self.phase == 'configured'
               and self.control_read_seen and type(value) is int and value == 1,
               'only the ordered native frequency-only start request is supported')
        self._context(sp)
        _guard(callable(self._request), 'explicit known MCU request-shadow policy is unavailable')
        prior = self._request()
        _guard(type(prior) is int and prior == self.control_request == 1,
               'known prior MCU request changed during the native RMW')
        self.phase, self.start_requests = 'requested', 1
        return True

    def snapshot(self):
        return dict(policy='EMULATOR POLICY: exact native slow-clock frequency request; outputs unsupported',
                    firmware_sha256=UNLOCKED_SHA256, phase=self.phase, duration=self.duration,
                    old_bootstrap_seed_outputs_invalidated=self.outputs_invalidated,
                    control_request_shadow_policy=callable(self._request),
                    control_request_shadow=self.control_request, scoped_control_read=self.control_read_seen,
                    start_requests=self.start_requests, physical_control_readback='UNKNOWN; manufacturer specifies WO',
                    frequency_measurement_status_and_result='UNKNOWN; never supplied from the old seed',
                    reference_and_slow_clock='manufacturer13MHz/32kHz measurement; physical phase/frequency UNKNOWN',
                    completion_interrupts_and_pause='not supplied')
