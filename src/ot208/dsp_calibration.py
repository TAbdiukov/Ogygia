"""Capture one native DSP calibration request without supplying any result.

The boot patch buffer aliases later measurement mailboxes. After this request,
historical MCU patch words must never become fabricated DSP measurements.
"""
import hashlib

from phoneemu.errors import Trap
from .provisioning import UNLOCKED_SHA256


COMMAND, REQUEST_PC = 0x5000008A, 0x080EBC20
TABLE = 0x08236D54
HELPER, HELPER_SIZE = 0x080EBA8C, 0x1D0
CALLER, CALLER_SIZE = 0x080EB304, 0x788
RESULT_WORDS = (0x500000B0, 0x500000B6, 0x500000B8)
INVALIDATED_START, INVALIDATED_END = COMMAND, 0x500000FE  # Half-open; includes final H16 atFC.
MODE_WORD, MODE_READ_PC = 0x500000A2, 0x080ED3DA
MODE_GETTER, MODE_GETTER_SIZE = 0x080ED304, 0x340
MODE_CALLER, MODE_CALLER_SOURCE, MODE_CALLER_SIZE = 0x400017F0, 0x0827DD80, 0x40
MODE_VENEER, MODE_VENEER_SOURCE = 0x40004864, 0x08280DF4


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 DSP calibration request: ' + detail)


class DSPCalibrationRequestCapture:
    def __init__(self, firmware_data, *, memory_read, registers, setup_snapshot, enabled=False,
                 configuration_snapshot=None, configuration_words=None):
        if type(enabled) is not bool:
            raise ValueError('DSP calibration capture enable must be boolean')
        if not isinstance(firmware_data, (bytes, bytearray, memoryview)):
            raise ValueError('DSP calibration capture requires the external unlocked image')
        self._image = bytes(firmware_data)
        if len(self._image) != 0x400000 or hashlib.sha256(self._image).hexdigest() != UNLOCKED_SHA256:
            raise ValueError('DSP calibration capture unlocked image identity mismatch')
        if any(not callable(fn) for fn in (memory_read, registers, setup_snapshot)):
            raise ValueError('DSP calibration capture requires ordinary memory, registers and setup metadata')
        if ((configuration_snapshot is None) != (configuration_words is None)
                or configuration_snapshot is not None and (
                    not callable(configuration_snapshot) or not callable(configuration_words))):
            raise ValueError('Fresh mode readback requires paired configuration snapshot/word callbacks')
        self.enabled, self._read, self._regs, self._setup = enabled, memory_read, registers, setup_snapshot
        self._configuration_snapshot, self._configuration_words = configuration_snapshot, configuration_words
        self._mode_baseline = None
        self.fresh_mode_reads = 0
        self._request = None
        self.blocked_measurement_reads = 0
        self.blocked_staging_reads = 0

    @property
    def sequence_pending(self):
        return False  # This captures MCU output; it never introduces an opaque CPU register.

    def _ordinary(self, address, size):
        _guard(any(start <= address < address + size <= end for start, end in (
            (0, 0x100000), (0x08000000, 0x08400000), (0x40000000, 0x4000A000))),
            'provenance is outside bounded ordinary memory')
        data = self._read(address, size)
        _guard(isinstance(data, (bytes, bytearray, memoryview)) and len(data) == size,
               'ordinary-memory capture is incomplete')
        return bytes(data)

    def _code(self, address, size):
        offset = address - 0x08000000
        _guard(self._ordinary(address, size) == self._image[offset:offset + size],
               'native helper, caller or request table changed')

    @staticmethod
    def _matches(state, expected):
        return isinstance(state, dict) and all(type(state.get(k)) is type(v) and state[k] == v
                                               for k, v in expected.items())

    def _context(self, sp):
        _guard(type(sp) is int and not sp & 3 and 0x40000000 <= sp and sp + 0xAC <= 0x4000A000,
               'native request frame is outside bounded SRAM')
        expected = {0: 0, 1: TABLE, 2: 7, 3: 0x50000080, 13: sp}
        _guard(all(type(self._regs(n)) is int and self._regs(n) == value for n, value in expected.items()),
               'native command registers differ from the initial table request')
        state = self._setup()
        _guard(self._matches(state, dict(enabled=True, issued=True, phase='complete', sequence_pending=False,
            completed_register_windows=3, unknown_byte_mask=2, unknown_bit_mask=0xE000,
            known_overwrite_bytes=0, read_only_echo_board_validated=True))
            and state.get('unknown_range') == [sp + 8, sp + 10],
            'all three scoped native stack windows must be completed with uncertainty preserved')
        self._code(HELPER, HELPER_SIZE)
        self._code(CALLER, CALLER_SIZE)
        self._code(TABLE, 4)
        _guard(self._ordinary(TABLE, 4) == (7).to_bytes(2, 'little') + bytes(2),
               'external state0 request/argument entry is unsupported')
        for offset, expected_return in ((0x38, 0x080EB3FF), (0x80, 0x400018D1), (0xA8, 0x400017B3)):
            _guard(int.from_bytes(self._ordinary(sp + offset, 4), 'little') == expected_return,
                   'native calibration callback/caller frame changed')
        _guard(self._ordinary(0x459EC, 2) == bytes(2), 'only native calibration state0 is supported')

    def _configuration_proof(self):
        state = self._configuration_snapshot()
        _guard(self._matches(state, dict(firmware_sha256=UNLOCKED_SHA256, writes=12, expected_writes=12,
            complete=True, parent_writes=18, parent_expected_writes=18, parent_configuration_complete=True,
            runtime_zero_mode_configured=True, runtime_zero_mode_pending_index=0)),
            'complete native configuration and zero-mode provenance are required')
        calls, writes = state.get('runtime_zero_mode_calls'), state.get('runtime_zero_mode_validated_requests')
        _guard(type(calls) is int and calls >= 0 and type(writes) is int and writes == 4 * calls,
               'zero-mode producer counts do not establish complete four-store calls')
        return calls, writes

    def _fresh_mode_value(self, width, sp):
        _guard(type(width) is int and width == 2 and self._mode_baseline is not None,
               'fresh mode readback requires an exact halfword and a pre-command baseline')
        calls, writes = self._configuration_proof()
        baseline_calls, baseline_writes = self._mode_baseline
        _guard(calls > baseline_calls and writes - baseline_writes == 4 * (calls - baseline_calls),
               'no complete post-request native zero-mode producer establishes A2')
        words = self._configuration_words()
        _guard(isinstance(words, dict) and type(words.get(MODE_WORD)) is int and words[MODE_WORD] == 0,
               'A2 lacks the current known native zero-mode word')
        _guard(type(sp) is int and not sp & 3 and 0x40000000 <= sp and sp + 0x20 <= 0x4000A000,
               'native mode getter frame is outside bounded SRAM')
        _guard(all(type(self._regs(n)) is int and self._regs(n) == value
                   for n, value in {4: 0x5FAA, 6: 0xB9F68, 7: 0x500000A0, 12: 0x080ED305, 13: sp}.items()),
               'native mode getter registers changed')
        self._code(MODE_GETTER, MODE_GETTER_SIZE)
        for destination, source, size in ((MODE_CALLER, MODE_CALLER_SOURCE, MODE_CALLER_SIZE),
                                          (MODE_VENEER, MODE_VENEER_SOURCE, 12)):
            offset = source - 0x08000000
            _guard(self._ordinary(destination, size) == self._image[offset:offset + size],
                   'copied mode getter caller/veneer changed')
        _guard(int.from_bytes(self._ordinary(sp + 0x1C, 4), 'little') == 0x4000182B,
               'mode getter belongs to an unsupported native callback frame')
        self.fresh_mode_reads += 1
        return words[MODE_WORD]  # Actual later MCU store, never a DSP acknowledgement.

    def write_override(self, address, width, value, *, pc, sp=None):
        if not self.enabled or address != COMMAND or pc != REQUEST_PC:
            return False  # Existing strict boot protocol still owns its own command PCs.
        _guard(self._request is None, 'the single initial native request was already captured')
        _guard(type(address) is int and type(width) is int and width == 2
               and type(value) is int and value == 7 and type(pc) is int,
               'only exact halfword command7 at the initial native store is supported')
        self._context(sp)
        if self._configuration_snapshot is not None:
            self._mode_baseline = self._configuration_proof()
        self._request = dict(command=7, address=COMMAND, width=2, pc=REQUEST_PC, frame_sp=sp,
                             state=0, external_table=TABLE)
        return True

    def read_override(self, address, width, *, pc=None, sp=None, r2=None):
        if self._request is None:
            return None
        # Retain this invalidation even if the optional capture switch is later
        # disabled. Turning a policy off cannot make stale patch data a result.
        if type(address) is not int:
            return None
        if (address == MODE_WORD and pc == MODE_READ_PC and self._configuration_snapshot is not None):
            return self._fresh_mode_value(width, sp)
        if type(width) is not int or width <= 0:
            _guard(not INVALIDATED_START <= address < INVALIDATED_END,
                   'invalid command/staging access width')
            return None
        if any(address < word + 2 and word < address + width for word in RESULT_WORDS):
            self.blocked_measurement_reads += 1
            raise Trap('OT208 DSP calibration measurement is unavailable after native command7: '
                       f'address={address:#010x}, width={width}; historical boot patch data is not a DSP result')
        if address < INVALIDATED_END and INVALIDATED_START < address + width:
            self.blocked_staging_reads += 1
            raise Trap('OT208 DSP command/staging read is unavailable after native command7: '
                       f'address={address:#010x}, width={width}; historical boot words are not acknowledgements or results')
        return None

    def snapshot(self):
        return dict(policy='EMULATOR POLICY: exact native calibration request capture only', enabled=self.enabled,
                    firmware_sha256=UNLOCKED_SHA256, requests=1 if self._request is not None else 0,
                    request=None if self._request is None else dict(self._request),
                    sequence_pending=False, blocked_result_words=list(RESULT_WORDS) if self._request is not None else [],
                    blocked_measurement_reads=self.blocked_measurement_reads,
                    invalidated_command_buffer_range=([INVALIDATED_START, INVALIDATED_END]
                        if self._request is not None else None),
                    invalidated_extent='half-open; includes final halfword at500000FC',
                    blocked_staging_reads=self.blocked_staging_reads,
                    fresh_writer_or_result_provenance='not established generically; only separately guarded A2 mode readback',
                    fresh_mode_readback=dict(configured=self._configuration_snapshot is not None,
                        baseline=None if self._mode_baseline is None else list(self._mode_baseline),
                        reads=self.fresh_mode_reads, address=MODE_WORD, pc=MODE_READ_PC,
                        scope='only complete post-request MCU zero-mode data; no DSP acknowledgement'),
                    following_native_argument=dict(address=0x58000038, pc=0x080EBC28, expected_value=0,
                        observed=False, owner='ordinary MCU-authored SHERIF data'),
                    response_acknowledgement_and_measurements='not supplied',
                    historical_boot_patch_values='diagnostic history only after request',
                    missing_dsp_timeout='not established; next native callback directly consumes measurements')
