"""AFC configuration and immediate digital code; no analog output synthesis."""
from phoneemu.errors import Trap


BASE = 0x80240000


class AFCRegisters:
    def __init__(self, *, base=BASE):
        if type(base) is not int or base < 0 or base & 3 or base > 0xFFFFFFFF - 0x14:
            raise ValueError('AFC base must be word aligned within the 32-bit address space')
        self.base = base
        self.control = 0
        self.power_up_period = 0xFF
        self.data0_write_buffer = None  # Data buffers have no documented initial contents.
        self.immediate_code = None  # Established only by an accepted native immediate-mode request.
        self.immediate_requests = 0

    def _access(self, address, width, direction):
        if type(address) is not int or address - self.base not in (0, 4, 0x14):
            raise Trap(f'Unknown essential AFC {direction}: address={address!r}, width={width!r}')
        if type(width) is not int or width != 2:
            raise Trap(f'Unsupported AFC access width: address={address:#010x}, width={width!r}')
        return address - self.base

    def read(self, address, width):
        offset = self._access(address, width, 'read')
        if offset == 4:
            if self.control not in (0, 5):
                raise Trap('Unsupported AFC data access outside modeled write-buffer modes')
            if self.data0_write_buffer is None:
                raise Trap('AFC DAT0 write buffer has no prior native programmed value')
            return self.data0_write_buffer
        return self.control if offset == 0 else self.power_up_period

    def write(self, address, width, value):
        offset = self._access(address, width, 'write')
        if offset == 0:
            if type(value) is not int or value not in (0, 5):
                raise Trap('Unsupported AFC control: active, force, hold or reserved fields')
            if value == 5:
                if self.data0_write_buffer is None:
                    raise Trap('AFC immediate mode requires a prior native DAT0 value')
                self.immediate_code = self.data0_write_buffer
                self.immediate_requests += 1
            self.control = value
        elif offset == 4:
            if self.control not in (0, 5):
                raise Trap('Unsupported AFC data access outside modeled write-buffer modes')
            if type(value) is not int or not 0 <= value <= 0x1FFF:
                raise Trap('Unsupported AFC DAT0 value: expected a 13-bit configuration')
            self.data0_write_buffer = value
            if self.control == 5:
                self.immediate_code = value
        else:
            if type(value) is not int or not 0 <= value <= 0x1FFF:
                raise Trap('Unsupported AFC power-up period: expected a 13-bit configuration')
            self.power_up_period = value

    def snapshot(self):
        return {
            'base': self.base,
            'control': self.control,
            'power_up_period': self.power_up_period,
            'data0_write_buffer': self.data0_write_buffer,
            'immediate_requested': self.control == 5,
            'force_power_requested': self.control == 5,
            'last_immediate_code': self.immediate_code,
            'immediate_requests': self.immediate_requests,
            'scope': 'configuration, DAT0 write buffer and immediate digital code; active buffers and events unsupported',
            'analog_output': 'unsupported: no voltage, settling, oscillator correction or calibration result',
            'analog_power_state': 'unmodeled: request bits do not establish analog readiness or timed power state',
        }
