"""Default-off policy for one explicit virtual SecSi provisioning-marker input.

This is a deliberate FF test input, not recovered OTP, erased physical storage,
or a chip identity. No SecSi region or ordinary image byte is modified here.
"""
import hashlib

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256 as UNLOCKED_SHA256, unlocked_virtual_identity


OFFSET, READ_PC, VIRTUAL_VALUE = 0x10A, 0x00002A88, 0xFF
CONSUMER, CONSUMER_SIZE = 0x080D2D0C, 0x64
NATIVE_WINDOWS = ((CONSUMER, CONSUMER_SIZE), (0x0818DCA8, 0x5C), (0x081A5C9C, 0x4C))
COPIED_WINDOWS = ((0x000029F0, 0x08270080, 0xCC),
                  (0x00002D80, 0x08270410, 0x50))
CONFIG_SHA256 = 'a3eace5ee036cdf54706d79693d786eaf5cc171d2c5731e4cc6b23b7d8927266'


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 virtual OTP marker: ' + detail)


class VirtualOTPMarkerInput:
    """One exact native byte-read override; disabled construction is the default.

    The caller remains responsible for immutable bus-view restoration and for
    selecting this policy explicitly. This model has no memory-write callback.
    """
    def __init__(self, firmware_data, *, memory_read, registers, flash_snapshot, enabled=False):
        if type(enabled) is not bool:
            raise ValueError('Virtual OTP-marker enable must be boolean')
        if not isinstance(firmware_data, (bytes, bytearray, memoryview)):
            raise ValueError('Virtual OTP marker requires the external unlocked image')
        self._image = bytes(firmware_data)
        if len(self._image) != 0x400000 or hashlib.sha256(self._image).hexdigest() != UNLOCKED_SHA256:
            raise ValueError('Virtual OTP-marker unlocked image identity mismatch')
        if any(not callable(fn) for fn in (memory_read, registers, flash_snapshot)):
            raise ValueError('Virtual OTP marker requires explicit ordinary-memory/native/NOR callbacks')
        self._enabled = enabled
        self._read, self._regs, self._flash = memory_read, registers, flash_snapshot
        self._identity_sha256 = hashlib.sha256(unlocked_virtual_identity(self._image)).hexdigest()
        self._issued = False
        self._frame_sp = None
        self._config = None

    @property
    def enabled(self):
        return self._enabled

    @property
    def sequence_pending(self):
        return False  # Explicit known virtual input, not an opaque-word exception.

    def _ordinary(self, address, size):
        _guard(type(address) is int and type(size) is int and size > 0 and any(
            start <= address < address + size <= end for start, end in
            ((0, 0x100000), (0x08000000, 0x08400000))),
            'guard source is outside bounded ordinary memory')
        data = self._read(address, size)
        _guard(isinstance(data, (bytes, bytearray, memoryview)) and len(data) == size,
               'ordinary-memory capture is incomplete')
        return bytes(data)

    def _word(self, address):
        return int.from_bytes(self._ordinary(address, 4), 'little')

    def _code(self):
        for address, size in NATIVE_WINDOWS:
            offset = address - 0x08000000
            _guard(self._ordinary(address, size) == self._image[offset:offset + size],
                   'native OTP consumer/wrapper code or literal changed')
        for address, source, size in COPIED_WINDOWS:
            offset = source - 0x08000000
            expected = self._image[offset:offset + size]
            _guard(self._ordinary(source, size) == expected and self._ordinary(address, size) == expected,
                   'copied SecSi reader/dispatcher code or literal changed')

    def _flash_state(self):
        state = self._flash()
        _guard(isinstance(state, dict) and state.get('state') == 'AMD_SECSI',
               'exact SecSi data state is required')
        secsi = state.get('secsi')
        _guard(isinstance(secsi, dict) and type(secsi.get('entries')) is int and secsi['entries'] > 0,
               'actual SecSi entry is required')
        _guard(secsi.get('regions') == [dict(offset=0x100, length=10, sha256=self._identity_sha256)],
               'the separate existing ten-byte virtual identity window must remain exact')
        commands = state.get('recent_commands')
        expected = ((0xAAA, 0xAA, 'ARRAY'), (0x554, 0x55, 'AMD_UNLOCK_1'),
                    (0xAAA, 0x88, 'AMD_UNLOCK_2'))
        _guard(isinstance(commands, list) and len(commands) >= 3 and all(
            isinstance(row, dict) and type(row.get('offset')) is int
            and type(row.get('width')) is int and type(row.get('value')) is int
            and (row['offset'], row['width'], row['value'], row.get('state')) == (off, 2, val, before)
            for row, (off, val, before) in zip(commands[-3:], expected)),
            'the actual ordered global AA/55/88 entry is required')

    def read_override(self, offset, width, *, pc, sp):
        if not self.enabled or pc != READ_PC or offset != OFFSET:
            return None
        _guard(type(offset) is int and type(width) is int and width == 1
               and type(pc) is int, 'only the exact one-byte native read is admitted')
        _guard(not self._issued, 'only one exact first-use marker input is prepared')
        _guard(type(sp) is int and sp % 4 == 0 and 0x1000 <= sp <= 0xFFF00
               and type(self._regs(13)) is int and self._regs(13) == sp,
               'native low-RAM stack frame is invalid')
        destination = sp + 0x90
        expected_regs = {1: 0, 2: 0x0800010A, 3: 0x08000AA0, 4: 0x08000000,
                         6: 1, 7: destination, 12: 0x08000540, 14: 0x00002A6B, 15: READ_PC}
        _guard(all(type(self._regs(n)) is int and self._regs(n) == value
                   for n, value in expected_regs.items()),
               'SecSi byte-loop address/count/destination/native return changed')
        self._flash_state()
        self._code()
        # Native prologues connect the byte loop to mode1, device1, offsetA,
        # length1 and the unchanged D2D0C consumer. No arbitrary OTP caller fits.
        expected_stack = {0x10: 0x0800010A, 0x14: 1, 0x18: 0x2D81, 0x1C: 1,
            0x20: destination, 0x24: 0x2D93, 0x28: 0x35A4, 0x2C: 1, 0x30: 0xA,
            0x34: destination, 0x38: 0x35A4, 0x3C: 0x081A5CDF, 0x40: 1,
            0x48: 1, 0x4C: 0xA, 0x50: destination, 0x54: 0x081A5C9D,
            0x5C: destination, 0x60: 1, 0x64: 0x0818DCED, 0x68: 1, 0x6C: 1,
            0x70: 0xA, 0x74: destination, 0x78: 1, 0x8C: 0x080D2D23}
        _guard(all(self._word(sp + off) == value for off, value in expected_stack.items()),
               'device1/offsetA/length1 caller-frame chain changed')
        _guard(self._ordinary(destination, 1) == b'\0',
               'the native consumer local must still be its initialized zero')
        config = self._word(sp + 0x7C)
        _guard(config % 4 == 0 and 0x1000 <= config < 0xFFFF8,
               'the native validation record is outside bounded low RAM')
        _guard(hashlib.sha256(self._ordinary(config, 8)).hexdigest() == CONFIG_SHA256,
               'the current native validation-record fields changed')
        self._issued, self._frame_sp, self._config = True, sp, config
        return VIRTUAL_VALUE

    def snapshot(self):
        return dict(enabled=self.enabled, selection=('explicit virtual-unprovisioned marker'
            if self.enabled else 'default strict; no marker input'), firmware_sha256=UNLOCKED_SHA256,
            policy='EMULATOR POLICY: one explicit virtual FF provisioning-marker test input',
            physical_otp='UNKNOWN', physical_flag_meaning='UNKNOWN', recovered_factory_data=False,
            region_mutation=False, read_pc=READ_PC, offset=OFFSET, width=1, virtual_value=VIRTUAL_VALUE,
            issued_test_inputs=int(self._issued), frame_sp=self._frame_sp,
            native_consumer=CONSUMER, validation_record=self._config,
            validation_record_sha256=CONFIG_SHA256, sequence_pending=False)
