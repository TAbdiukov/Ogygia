"""One documented RX cause through the unlocked ISR's unknown-bit discard.

This owner supplies neither bytes nor an interrupt. Its opt-in read requires an
already accepted six-byte virtual wire input and actual native IRQ dispatch.
It does not establish physical baud, timeout behavior or a native AT service.
"""
from copy import deepcopy
from hashlib import sha256

from phoneemu.errors import Trap
from .provisioning import UNLOCKED_SHA256


ADDRESS, READ_PC, GATE_PC = 0x80130008, 0x08101F5A, 0x08101F64
PATH = (0x08101F5C, 0x08101F5E, 0x08101F60, 0x08101F62, GATE_PC)
DESCRIPTORS = (
    dict(base=0x80130000, read_pc=READ_PC, path=PATH, logical_source=7, code_start=0x08101F54, code_size=0x12),
    dict(base=0x80180000, read_pc=0x08101FCA,
         path=(0x08101FCC,0x08101FCE,0x08101FD0,0x08101FD2,0x08101FD4,0x08101FD6,0x08101FD8,0x08101FDA),
         logical_source=9, code_start=0x08101FC4, code_size=0x74),
)


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 UART RX cause: ' + detail)


class OpaqueUARTRXCause:
    def __init__(self, image, *, memory_read, registers, channel_snapshot,
                 interrupt_snapshot, native_irq_line, device_clock, channel_index=0, enabled=False):
        if type(enabled) is not bool:
            raise ValueError('UART RX cause enable must be boolean')
        if type(channel_index) is not int or channel_index not in (0,1):
            raise ValueError('UART RX cause channel must be 0 or 1')
        if (not isinstance(image, (bytes, bytearray, memoryview))
                or sha256(image).hexdigest() != UNLOCKED_SHA256):
            raise ValueError('UART RX cause requires the external unlocked image')
        if any(not callable(fn) for fn in (memory_read, registers, channel_snapshot,
                interrupt_snapshot, native_irq_line, device_clock)):
            raise ValueError('UART RX cause requires native state callbacks')
        self.enabled, self._image = enabled, bytes(image)
        self.channel_index = channel_index
        self._read, self._regs, self._channel = memory_read, registers, channel_snapshot
        self._interrupts, self._line, self._clock = interrupt_snapshot, native_irq_line, device_clock
        self._issued = self._completed = False
        self._step = self._entry = self._source = self._sp = self._flags = None

    @property
    def sequence_pending(self):
        return self._step is not None

    def _code(self):
        descriptor = DESCRIPTORS[self.channel_index]
        start, size = descriptor['code_start'], descriptor['code_size']
        _guard(self._read(start, size) == self._image[start-0x08000000:start-0x08000000+size],
               'the original ISR read/discard instructions changed')

    def read_override(self, address, width, *, pc, sp, r2=None):
        descriptor = DESCRIPTORS[self.channel_index]
        if not self.enabled or address != descriptor['base']+8 or pc != descriptor['read_pc']:
            return None
        _guard(type(width) is int and width == 2 and not self._issued,
               'only one exact native halfword cause is supported')
        row, irq, line = self._channel(), self._interrupts(), self._line(descriptor['logical_source'])
        _guard(isinstance(row, dict) and isinstance(irq, dict)
               and type(line) is int and 0 <= line < 32, 'the native UART interrupt mapping is missing')
        # The actual dispatcher masks and acknowledges this source BEFORE its
        # handler. Requiring an active controller claim here is disproved by
        # native execution; retain the real request and exact dispatch suffix.
        recent = irq.get('recent')
        suffix = [dict(operation='read', address=0x80020040, width=4, value=None),
                  dict(operation='write', address=0x80020024, width=4, value=1 << line),
                  dict(operation='write', address=0x80020044, width=4, value=line)]
        _guard(isinstance(recent, list) and recent[-3:] == suffix
               and dict(operation='request', line=line) in recent[:-3]
               and irq.get('active') is None and type(irq.get('mask')) is int
               and irq['mask'] & (1 << line),
               'the actual native request/mask/early-EOI dispatch is missing')
        _guard(all(type(row.get(k)) is int and row[k] == v for k,v in (
            ('base', descriptor['base']), ('lcr', 3), ('ier', 15), ('fcr', 0x47), ('modem_status', 0)))
            and row.get('tx_ready') is True and row.get('tx') == [],
            'the verified UART configuration and virtual clean line changed')
        data = row.get('queued_rx')
        _guard(isinstance(data, list) and len(data) == 6
               and all(type(value) is int and 0 <= value <= 255 for value in data),
               'the first native RX threshold requires six explicit bytes')
        entry = [self._regs(n) for n in range(16)]
        _guard(all(type(value) is int and 0 <= value <= 0xFFFFFFFF for value in entry)
               and entry[0] == descriptor['base'] and entry[15] == descriptor['read_pc']
               and type(sp) is int and entry[13] == sp and not sp & 3
               and 0x40000000 <= sp < 0x4000A000,
               'the native ISR source or stack changed')
        self._code()
        tick = self._clock()
        _guard(type(tick) is int and tick >= 0, 'the native device clock is invalid')
        self._source = dict(channel=deepcopy(row), hardware_line=line, device_clock=tick)
        self._entry, self._sp = entry, sp
        self._issued, self._step = True, 0
        return 4  # Documented RX data cause; the upper eleven bits stay unknown.

    def observe_instruction(self, pc, *, r0=None, r1=None, r2=None, cpsr=None, sp=None):
        if not self.sequence_pending:
            return
        path = DESCRIPTORS[self.channel_index]['path']
        _guard(pc == path[self._step] and sp == self._sp,
               'the native ISR left the bounded discard path')
        self._code()
        preserved_from = 2 if self.channel_index == 0 or self._step < 3 else 3
        _guard([self._regs(n) for n in range(preserved_from,15)] == self._entry[preserved_from:15],
               'an untouched native register changed while unknown bits were live')
        _guard(self._channel() == self._source['channel'],
               'UART data changed before the cause converged')
        _guard(type(cpsr) is int and cpsr & 0x20, 'the ISR must remain in Thumb mode')
        if self._step == 0:
            _guard(r0 == 4 and r1 == self._entry[1], 'the representative read changed')
            self._flags = cpsr
        else:
            stage = self._step
            if self.channel_index == 0:
                expected_r0 = 0x20000000 if stage == 3 else 4
                expected_r1 = 0
                flags = (0x40000000 if stage in (1,2) else 0) | (self._flags & 0x10000000)
            else:
                expected_r0 = 0x20000000 if 4 <= stage <= 6 else 4
                expected_r1 = 0 if stage < 5 else 0xF760 if stage == 5 else 0xF7C0
                flags = (0x40000000 if stage <= 3 else 0) | (self._flags & 0x10000000 if stage <= 4 else 0)
                _guard(self._regs(2) == (self._entry[2] if stage < 3 else 0xF760),
                       'the second ISR native context load changed')
            _guard(r1 == expected_r1 and r0 == expected_r0,
                   'the original shifts failed to discard the unknown bits')
            _guard(cpsr & 0xF0000000 == flags and cpsr & 0x0FFFFFFF == self._flags & 0x0FFFFFFF,
                   'the native known flags or processor mode diverged')
        if pc == path[-1]:
            self._completed, self._step = True, None
        else:
            self._step += 1

    def observe_guest_write(self, address, size, value, *, pc):
        _guard(not self.sequence_pending, 'unknown IIR bits reached a guest write')

    def snapshot(self):
        return dict(enabled=self.enabled, channel_index=self.channel_index, issued=self._issued, completed=self._completed,
                    sequence_pending=self.sequence_pending, source=deepcopy(self._source),
                    representative=4 if self._issued else None, known_mask=0x1F, unknown_mask=0xFFE0,
                    policy='opt-in first documented RX cause; explicit bytes and claimed native IRQ required',
                    physical_timing_and_uart_timeouts='UNKNOWN', native_AT_service='UNESTABLISHED')
