"""Three bounded native CALRCOUT echo windows with persistent stack taint.

The native calibration request and every DSP measurement remain unowned.
Only ignored read-only lanes are projected; known writable fields come from
the passive BFE model and unknown stack lanes remain protected afterwards.
"""
import hashlib

from phoneemu.errors import Trap
from .provisioning import UNLOCKED_SHA256


ADDRESS, READ_PC = 0x80500404, 0x080EBB2E
RMW_READ, RMW_STORE, ECHO_READ, ECHO_STORE = 0x080EBB9A, 0x080EBBA4, 0x080EBBE4, 0x080EBBE6
WINDOWS = {
    'initial': (0x080EBB30, 0x080EBB32, 0x080EBB34, 0x080EBB36),
    'rmw': (0x080EBB9C, 0x080EBB9E, 0x080EBBA0, 0x080EBBA2,
            RMW_STORE, 0x080EBBA6, 0x080EBBA8, 0x080EBBAA),
    'echo': (ECHO_STORE, 0x080EBBE8, 0x080EBBEA),
}


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 opaque BFE setup: ' + detail)


class OpaqueBFECalibrationSetup:
    def __init__(self, firmware_data, *, memory_read, registers, known_calrc_control,
                 known_bfe_value, enabled=False):
        if type(enabled) is not bool:
            raise ValueError('Opaque BFE setup enable must be boolean')
        if not isinstance(firmware_data, (bytes, bytearray, memoryview)):
            raise ValueError('Opaque BFE setup requires the external unlocked image')
        self._image = bytes(firmware_data)
        if len(self._image) != 0x400000 or hashlib.sha256(self._image).hexdigest() != UNLOCKED_SHA256:
            raise ValueError('Opaque BFE setup unlocked image identity mismatch')
        if any(not callable(fn) for fn in (memory_read, registers, known_calrc_control, known_bfe_value)):
            raise ValueError('Opaque BFE setup requires diagnostic memory, register and known-BFE callbacks')
        self.enabled, self._read, self._regs = enabled, memory_read, registers
        self._control_value, self._bfe_value = known_calrc_control, known_bfe_value
        self._issued, self._phase = False, None
        self._next_step = self._last_pc = self._sp = None
        self._unknown = 0
        self._control = self._misc = self._masked = self._known_r1 = None
        self._flags = None
        self._stores = set()
        self._board_seen = False
        self.completed_windows = 0
        self.known_overwrite_bytes = 0

    @property
    def sequence_pending(self):
        return self._next_step is not None

    @property
    def unknown_range(self):
        return None if self._sp is None else (self._sp + 8, self._sp + 10)

    @property
    def unknown_byte_mask(self):
        return 2 if self._unknown else 0

    def _ordinary(self, address, size):
        _guard(any(start <= address < address + size <= end for start, end in (
            (0, 0x100000), (0x08000000, 0x08400000), (0x40000000, 0x4000A000))),
               'guard source is outside bounded ordinary memory')
        data = self._read(address, size)
        _guard(isinstance(data, (bytes, bytearray, memoryview)) and len(data) == size,
               'ordinary-memory capture is incomplete')
        return bytes(data)

    def _code(self, address, size):
        offset = address - 0x08000000
        _guard(self._ordinary(address, size) == self._image[offset:offset + size], 'native helper/caller code changed')

    @staticmethod
    def _known(value, mask=0xFFFF):
        _guard(type(value) is int and 0 <= value <= mask, 'known passive BFE value is unavailable/invalid')
        return value

    def _bfe(self, address):
        return self._known(self._bfe_value(address))

    def _word(self, address):
        return int.from_bytes(self._ordinary(address, 4), 'little')

    def _context(self):
        _guard(self._regs(13) == self._sp, 'native setup frame changed')
        self._code(0x080EBA8C, 0x1D0)
        self._code(0x080EB304, 0x788)
        _guard(self._ordinary(0x40001868, 0xB4) == self._image[0x27DDF8:0x27DEAC],
               'copied native callback dispatcher changed')
        _guard(self._word(self._sp + 0x38) == 0x080EB3FF
               and self._word(self._sp + 0x80) == 0x400018D1
               and self._word(self._sp + 0xA8) == 0x400017B3,
               'setup callback/caller frame changed')

    def read_override(self, address, width, *, pc, sp, r2=None):
        if not self.enabled or address != ADDRESS or pc != READ_PC:
            return None
        _guard(not self._issued and type(width) is int and width == 2,
               'only the single exact initial setup read is nonessential')
        _guard(type(sp) is int and not sp & 3 and 0x40000000 <= sp and sp + 0xAC <= 0x4000A000,
               'native setup frame is outside bounded SRAM')
        _guard(self._regs(0) == 0 and self._regs(1) == 0 and self._regs(3) == sp
               and self._regs(4) == 0x80410060 and self._regs(5) == 0x80500400,
               'native initial calibration-setup registers changed')
        self._sp = sp
        self._context()
        _guard(self._ordinary(0x459EC, 2) == b'\0\0', 'noninitial setup state is unsupported')
        adc_arg = (self._word(0x45A04) >> 27) & 7
        _guard(self._word(sp + 0x18) == adc_arg and self._regs(12) == adc_arg
               and all(self._word(sp + offset) == 0 for offset in (0x1C, 0x20, 0x24, 0x3C)),
               'setup arguments do not match the native initial caller')
        _guard(self._word(sp) == self._bfe(0x80410060) | (self._bfe(0x80410064) << 16)
               and self._word(sp + 4) == self._bfe(0x80410068) | (self._bfe(0x80500400) << 16),
               'copied ADC fields have no matching known BFE provenance')
        self._control = self._known(self._control_value(), 0x1FFF)
        self._misc = self._bfe(0x80500408)
        self._issued, self._unknown = True, 0xE000
        self._arm('initial')
        return self._control

    def _arm(self, phase):
        _guard(not self.sequence_pending, 'another opaque setup window is already pending')
        self._phase, self._next_step, self._last_pc = phase, 0, None
        self._flags = None

    def observe_instruction(self, pc, *, r0=None, r1=None, r2=None, cpsr=None, sp=None):
        if not self.sequence_pending:
            return
        phase = self._phase
        _guard(pc == WINDOWS[phase][self._next_step] and sp == self._sp,
               'native setup diverged/was interrupted before the opaque register was discarded')
        self._code(pc, 2)
        _guard(type(cpsr) is int, 'native flags are unavailable')
        if self._flags is None:
            self._flags = cpsr & 0xF0000000
        self._last_pc = pc
        if phase == 'initial' and pc in (0x080EBB34, 0x080EBB36):
            _guard(type(r2) is int and r2 == self._misc and cpsr & 0xF0000000 == self._flags,
                   'known misc load did not discard opaque R2 without changing flags')
        if phase == 'initial' and pc == 0x080EBB32:
            _guard(0x080EBB30 in self._stores, 'opaque halfword save was not observed')
        if phase == 'initial' and pc == 0x080EBB36:
            _guard(0x080EBB34 in self._stores, 'known misc halfword save was not observed')
        if phase == 'rmw' and pc == 0x080EBBA6:
            _guard(RMW_STORE in self._stores, 'masked opaque DWORD save was not observed')
        if phase == 'rmw' and pc == 0x080EBBAA:
            _guard(type(r1) is int and r1 == self._known_r1 and type(r2) is int and r2 == 1
                   and cpsr & 0xF0000000 == 0, 'known load/MOV did not discard opaque R1 and flags')
        if phase == 'echo' and pc == 0x080EBBE8:
            _guard(ECHO_STORE in self._stores and self._board_seen,
                   'RO echo requires both Board validation and global store observation')
        if phase == 'echo' and pc == 0x080EBBEA:
            _guard(type(r1) is int and r1 == self._misc and cpsr & 0xF0000000 == self._flags,
                   'known misc load did not discard opaque echo R1')
        if self._next_step + 1 == len(WINDOWS[phase]):
            self._next_step = None
            self._phase = {'initial': 'saved', 'rmw': 'masked', 'echo': 'complete'}[phase]
            self.completed_windows += 1
        else:
            self._next_step += 1

    @staticmethod
    def _extent(address, size):
        _guard(type(address) is int and type(size) is int and address >= 0 and size >= 0
               and address + size <= 0x100000000, 'invalid memory access extent')

    def _overlap(self, address, size):
        self._extent(address, size)
        return address <= self._sp + 9 < address + size

    def check_guest_read(self, address, size):
        if not self._unknown or not self._overlap(address, size):
            return
        pc = self._regs(15)
        if self.sequence_pending:
            # A duplicate callback for the very same admitted CPU read is safe.
            expected_pc = RMW_READ if self._phase == 'rmw' else ECHO_READ
            expected_size = 4 if self._phase == 'rmw' else 2
            _guard(self._phase in ('rmw', 'echo') and self._next_step == 0
                   and pc == expected_pc and address == self._sp + 8
                   and size == expected_size, 'unscoped read would consume unknown setup stack lanes')
            return
        self._context()
        _guard(address == self._sp + 8, 'overlapping read is not an exact native setup source')
        if self._phase == 'saved' and pc == RMW_READ and size == 4:
            word = self._word(address)
            _guard(word == self._control | (self._misc << 16), 'initial opaque stack save changed')
            self._masked = word & ~0x7F
            self._known_r1 = self._word(self._sp + 4)
            self._arm('rmw')
            return
        if self._phase == 'masked' and pc == ECHO_READ and size == 2:
            _guard(self._regs(3) == self._sp and self._regs(5) == ADDRESS - 4
                   and self._word(address) == self._masked, 'masked opaque echo source changed')
            self._arm('echo')
            return
        raise Trap('Unsupported OT208 opaque BFE setup: later stack consumption has no scoped native proof')

    def _check_consumption(self, address, size, kind):
        if self._unknown and self._overlap(address, size):
            raise Trap('Unsupported OT208 opaque BFE setup: ' + kind + ' would consume unknown stack lanes')

    def check_functional_read(self, address, size):
        self._check_consumption(address, size, 'functional model read')

    def check_code_fetch(self, address, size):
        self._check_consumption(address, size, 'instruction fetch')

    def _store_matches(self, address, size, value, pc):
        expected = {0x080EBB30: (self._sp + 8, 2, self._control),
                    0x080EBB34: (self._sp + 10, 2, self._misc),
                    RMW_STORE: (self._sp + 8, 4, self._masked),
                    ECHO_STORE: (ADDRESS, 2, self._masked & 0xFFFF if self._masked is not None else None)}
        allowed = {'initial': (0x080EBB30, 0x080EBB34), 'rmw': (RMW_STORE,), 'echo': (ECHO_STORE,)}
        return (self.sequence_pending and pc in allowed[self._phase] and self._last_pc == pc
                and type(address) is int and type(size) is int and type(value) is int
                and (address, size, value) == expected[pc])

    def observe_guest_write(self, address, size, value, *, pc):
        if not self.sequence_pending:
            return
        _guard(self._store_matches(address, size, value, pc), 'unexpected write during opaque setup window')
        self._stores.add(pc)

    def write_override(self, address, width, value, *, pc, sp=None):
        if address == ADDRESS and self.sequence_pending and self._phase == 'echo':
            _guard(sp == self._sp and not self._board_seen and self._store_matches(address, width, value, pc),
                   'Board write is not the exact scoped read-only echo')
            self._board_seen = True
        return False  # Existing BFE owner must retain low13 and discard RO high3.

    def observe_persistent_write(self, address, size, value, *, pc):
        if not self._unknown or not self._overlap(address, size):
            return
        if self.sequence_pending:
            _guard(self._store_matches(address, size, value, pc), 'unexpected pending stack overwrite')
            return  # Both initial/RMW writes preserve their own unknown lane in either hook order.
        _guard(type(value) is int and value >= 0 and value.bit_length() <= size * 8,
               'invalid known stack overwrite')
        self._unknown = 0
        self.known_overwrite_bytes += 1

    def snapshot(self):
        return dict(policy='EMULATOR POLICY: three bounded CALRCOUT stack-echo windows', enabled=self.enabled,
                    issued=self._issued, phase=self._phase, sequence_pending=self.sequence_pending,
                    completed_register_windows=self.completed_windows,
                    unknown_range=None if self.unknown_range is None else list(self.unknown_range),
                    unknown_byte_mask=self.unknown_byte_mask, unknown_bit_mask=self._unknown,
                    known_overwrite_bytes=self.known_overwrite_bytes, calrcout_physical_high3='UNKNOWN',
                    calibration_command_and_measurements='unsupported', read_only_echo_board_validated=self._board_seen)
