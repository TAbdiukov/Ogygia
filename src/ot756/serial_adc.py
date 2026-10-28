"""Protocol-owned board-control SPI and calibrated virtual battery input.

Samples and latency are virtual policy. Native commands, byte stores, ADC
filtering, factory validation, gauge calculations and reports remain firmware.
An explicit raw voltage sample also enables this service without requiring a
factory overlay. A disabled profile retains the historical finite endpoints.
"""
from collections import deque

from phoneemu.errors import Trap


POLICY = 'ot756-board-control-spi-calibrated-battery-v1'
BASE, CAPACITY, TRANSFER_TICKS, CONVERSION_TICKS = 0x06009800, 7, 1, 2
SAMPLES = {0: 771, 2: 128}
WRITE_WIDTHS = {0xC0: 1, 0x82: 2, 0xC4: 1, 0xC6: 1,
                0xCC: 1, 0xCE: 1, 0xDE: 1}
FIELDS = frozenset(('machine', 'transport', 'phase', 'tx_bytes', 'rx_bytes',
    'pending', 'registers', 'conversion', 'conversion_count', 'completed_count',
    'calls', 'history', 'last_ticks', 'last_epoch', 'interrupt_pending'))
PENDING_FIELDS = frozenset(('tx', 'started_ticks', 'started_epoch', 'due_ticks',
                           'completed_ticks', 'completed_epoch', 'reply', 'error'))
CONVERSION_FIELDS = frozenset(('channel', 'sample', 'started_ticks', 'started_epoch',
    'due_ticks', 'ready_ticks', 'ready_epoch', 'read_ticks', 'read_epoch'))
HISTORY_FIELDS = (PENDING_FIELDS - {'due_ticks'}) | {'sequence', 'cleanup_ticks', 'cleanup_epoch'}


def integer(value, lower=0, upper=(1 << 63) - 1):
    return type(value) is int and lower <= value <= upper


def enabled(profile):
    return (getattr(profile, 'virtual_full_battery', False) is True
            or getattr(profile, 'virtual_voltage_adc', None) is not None)


def samples(profile):
    """Immutable profile inputs; no native calibration or report is replaced."""
    voltage = getattr(profile, 'virtual_voltage_adc', None)
    if voltage is not None and not integer(voltage, upper=1023):
        raise ValueError('Invalid configured 10-bit voltage ADC input')
    return {0: SAMPLES[0] if voltage is None else voltage, 2: SAMPLES[2]}


class SerialAdc:
    def __init__(self, machine, transport):
        self.machine, self.transport = machine, transport
        self.phase, self.tx_bytes, self.rx_bytes, self.pending = 'idle', [], [], None
        # Explicit virtual power-on mask. A native CC store supersedes it.
        # No IRQ owner or CPU cause is created by this component.
        self.registers = {0x0C: 0xFF}
        self.conversion = None
        self.conversion_count = self.completed_count = self.calls = 0
        self.history = deque(maxlen=32)
        self.last_ticks, self.last_epoch = transport.elapsed_ticks, transport.epochs
        self.interrupt_pending = False

    def _fail(self, reason):
        raise Trap(f'OT756 board-control SPI: {reason}; {self.machine.context()}')

    def _configuration(self):
        from .serial_fifo import SerialFIFO
        from .profile import OT756Profile
        from .rom_library import RomLibrary
        m, t = self.machine, self.transport
        p, b = getattr(m, 'profile', None), getattr(m, 'board', None)
        if (type(self) is not SerialAdc or type(t) is not SerialFIFO or t.machine is not m
                or getattr(b, 'serial', None) is not t or getattr(t, 'adc', None) is not self
                or type(p) is not OT756Profile
                or not enabled(p)
                or type(getattr(m, 'rom_library', None)) is not RomLibrary
                or m.rom_library.machine is not m
                or p.virtual_task_query_status is not None
                   and not integer(p.virtual_task_query_status, upper=0xC0)
                or p.virtual_task_query_status is not None and p.virtual_task_query_status & ~0xC0
                or p.virtual_property_pair is not None
                   and not integer(p.virtual_property_pair, upper=0xFFFFFFFF)):
            raise ValueError('Invalid battery SPI configuration/ownership')
        samples(p)
        return p

    def _guard(self, address, width, *, value=None, write=False):
        if (type(address) is not int or type(width) is not int
                or address not in (BASE, BASE + 4, BASE + 8, BASE + 0x14)
                or width != (1 if address == BASE + 0x14 else 2)
                or write and address not in (BASE, BASE + 8)
                or not write and address not in (BASE + 4, BASE + 0x14)
                or write and not integer(value, upper=0xFFFF)):
            self._fail('unsupported register direction/width/value')
        try:
            self.validate_state()
        except ValueError as error:
            self._fail(str(error))
        lease = self.machine.device_transaction
        if lease is not None and not (write and type(lease) is tuple and len(lease) == 3
                and lease[0] is self.machine.board and type(lease[1]) is int
                and type(lease[2]) is int and lease[1:] == (address, address + width)):
            self._fail('foreign architectural device transaction')
        t, b = self.transport, self.machine.board
        if (type(b.requested_clock_mask) is not int or not b.requested_clock_mask & 0x10
                or self.last_ticks != t.elapsed_ticks or self.last_epoch != t.epochs
                or t.phase not in ('uninitialized', 'idle') or t.owner is not None
                or t.pending is not None or t.tx_queue or t.rx_tokens
                or any(x.active for x in (t.receive_error, t.material_reply, t.query_reply))):
            self._fail('clock or shared serial transaction belongs to another owner')
        self.machine.rom_library._image()

    def _request(self, tx, *, ready=False):
        """Validate one complete native wire exchange before mutating anything."""
        p = self._configuration()
        if (type(tx) is not tuple or not 1 <= len(tx) <= CAPACITY
                or any(not integer(v, upper=255) for v in tx)):
            raise ValueError('Invalid SPI byte transaction')
        command = tx[0]
        width = WRITE_WIDTHS.get(command)
        if width is not None:
            if len(tx) != width + 1:
                raise ValueError('Board-control write has the wrong byte count')
            value = int.from_bytes(bytes(tx[1:]), 'big')
            if command == 0xCE and value & 0x10:
                if value & 0xF not in samples(p):
                    raise ValueError('ADC channel has no defined virtual input')
                if self.conversion is not None and self.conversion['ready_ticks'] is None:
                    raise ValueError('ADC conversion is still pending')
            return (None,) * len(tx), False
        if command in (0x20, 0xD7) and len(tx) == 1:
            # Previously observed slot-two write-only transport. No peripheral
            # response, read status or register semantics are inferred.
            return (None,), False
        if command in (0xEA, 0xE0, 0xF0):
            if tx != (command, 0):
                raise ValueError('Byte query requires exactly one dummy clock')
            if command == 0xF0:
                return (None,), True  # Existing explicit unavailable revision query.
            if command == 0xE0:
                if p.virtual_task_query_status is None:
                    raise ValueError('Board status input is not configured')
                return (None, p.virtual_task_query_status), False
            return (None, int(ready)), False
        if command in (0xA8, 0xB4, 0xB2):
            if tx != (command, 0, 0):
                raise ValueError('Halfword query requires exactly two dummy clocks')
            if command == 0xA8:
                if self.conversion is None or self.conversion['ready_ticks'] is None:
                    raise ValueError('ADC result has no completed conversion')
                value = self.conversion['sample']
            else:
                if p.virtual_property_pair is None:
                    raise ValueError('Material input is not configured')
                value = (p.virtual_property_pair >> 16 if command == 0xB4
                         else p.virtual_property_pair) & 0xFFFF
            return (None, value >> 8, value & 255), False
        raise ValueError(f'Unknown board-control command {command:#x}')

    def _wire_record(self, tx, reply, error):
        """Scalar-only grammar for retained exchanges; no expired guest reads."""
        inputs = samples(self.machine.profile)
        if (type(tx) is not tuple or not 1 <= len(tx) <= CAPACITY
                or any(not integer(v, upper=255) for v in tx)
                or type(reply) is not tuple or not 1 <= len(reply) <= CAPACITY
                or any(v is not None and not integer(v, upper=255) for v in reply)
                or type(error) is not bool):
            return False
        command = tx[0]
        if command in WRITE_WIDTHS:
            return (len(tx) == WRITE_WIDTHS[command] + 1 and not error
                and reply == (None,) * len(tx)
                and (command != 0xCE or not tx[1] & 0x10 or tx[1] & 0xF in inputs))
        if command in (0x20, 0xD7):
            return tx == (command,) and reply == (None,) and not error
        if command in (0xE0, 0xF0, 0xEA):
            if tx != (command, 0):
                return False
            if command == 0xF0:
                return error and reply == (None,)
            if command == 0xE0:
                return (not error and self.machine.profile.virtual_task_query_status is not None
                    and reply == (None, self.machine.profile.virtual_task_query_status))
            return not error and reply in ((None, 0), (None, 1))
        if command in (0xA8, 0xB4, 0xB2):
            if tx != (command, 0, 0) or error or len(reply) != 3 or reply[0] is not None:
                return False
            if command == 0xA8:
                return reply[1] is not None and reply[2] is not None and (reply[1] << 8 | reply[2]) in inputs.values()
            pair = self.machine.profile.virtual_property_pair
            return pair is not None and reply == (None, (pair >> (24 if command == 0xB4 else 8)) & 255,
                                                  (pair >> (16 if command == 0xB4 else 0)) & 255)
        return False

    def read(self, address, width):
        self._guard(address, width)
        if address == BASE + 4:
            return len(self.rx_bytes) | (0x8000 if len(self.tx_bytes) == CAPACITY else 0) | (
                0x800 if self.phase == 'error' else 0)
        if not self.rx_bytes:
            if self.phase == 'queue' and not self.tx_bytes:
                return 0  # Native pre-transfer FIFO drain reads an empty token.
            self._fail('RX data read without a completed byte')
        value = self.rx_bytes.pop(0)
        return 0 if value is None else value

    def write(self, address, width, value):
        self._guard(address, width, value=value, write=True)
        if address == BASE + 8:
            if self.phase != 'queue' or value > 255 or len(self.tx_bytes) >= CAPACITY:
                self._fail('TX byte outside an owned non-full queue')
            self.tx_bytes.append(value)
            return
        if value == 0:
            if self.phase != 'idle':
                self._fail('queue reset overlaps an unfinished exchange')
            self.phase = 'queue'
            return
        if value == 1:
            if self.phase != 'queue' or not self.tx_bytes or self.rx_bytes:
                self._fail('start requires a nonempty owned byte queue')
            tx = tuple(self.tx_bytes)
            try:
                reply, error = self._request(tx, ready=self.conversion is not None
                    and self.conversion['ready_ticks'] is not None)
            except ValueError as error:
                self._fail(str(error))
            self.pending = dict(tx=tx, started_ticks=self.last_ticks,
                started_epoch=self.last_epoch, due_ticks=self.last_ticks + TRANSFER_TICKS,
                completed_ticks=None, completed_epoch=None, reply=reply, error=error)
            self.phase = 'busy'
            return
        if value != 0x200:
            self._fail('unknown controller command')
        if self.phase in ('complete', 'error'):
            record = dict(self.pending)
            record.pop('due_ticks')
            self.calls += 1
            record.update(sequence=self.calls, cleanup_ticks=self.last_ticks, cleanup_epoch=self.last_epoch)
            self.history.append(record)
        # Controller reset flushes its FIFO. It does not reset the independently
        # converting board ADC, fabricate a result or acknowledge another IRQ.
        self.phase, self.tx_bytes, self.rx_bytes, self.pending = 'idle', [], [], None

    def observe_epoch(self):
        """Complete only work caused by actual preceding native SPI bytes."""
        ticks, epoch = self.transport.elapsed_ticks, self.transport.epochs
        if (ticks, epoch) == (self.last_ticks, self.last_epoch):
            return
        if (not integer(ticks) or not integer(epoch) or ticks <= self.last_ticks
                or epoch != self.last_epoch + 1):
            self._fail('transport must advance by one ordinary positive epoch')
        c = self.conversion
        if c is not None and c['ready_ticks'] is None and ticks >= c['due_ticks']:
            c['ready_ticks'], c['ready_epoch'] = ticks, epoch
            self.completed_count += 1
            self.interrupt_pending = True
        if self.phase == 'busy' and ticks >= self.pending['due_ticks']:
            pending = self.pending
            tx, command = pending['tx'], pending['tx'][0]
            try:
                reply, error = self._request(tx, ready=c is not None and c['ready_ticks'] is not None)
            except ValueError as error:
                self._fail(str(error))
            if command in WRITE_WIDTHS:
                value = int.from_bytes(bytes(tx[1:]), 'big')
                self.registers[command & 0x1F] = value
                if command == 0xCE and value & 0x10:
                    channel = value & 0xF
                    self.conversion = dict(channel=channel, sample=samples(self.machine.profile)[channel],
                        started_ticks=ticks, started_epoch=epoch, due_ticks=ticks + CONVERSION_TICKS,
                        ready_ticks=None, ready_epoch=None, read_ticks=None, read_epoch=None)
                    self.conversion_count += 1
                    self.interrupt_pending = False
            elif command == 0xA8:
                c['read_ticks'], c['read_epoch'] = ticks, epoch
                self.interrupt_pending = False
            pending.update(completed_ticks=ticks, completed_epoch=epoch, reply=reply, error=error)
            self.tx_bytes, self.rx_bytes = [], list(reply)
            self.phase = 'error' if error else 'complete'
        self.last_ticks, self.last_epoch = ticks, epoch

    def validate_state(self):
        self._configuration()
        inputs = samples(self.machine.profile)
        t = self.transport
        if (set(vars(self)) != FIELDS or self.phase not in ('idle', 'queue', 'busy', 'complete', 'error')
                or not integer(self.last_ticks) or not integer(self.last_epoch, upper=self.last_ticks)
                or self.last_ticks != t.elapsed_ticks or self.last_epoch != t.epochs
                or type(self.tx_bytes) is not list or type(self.rx_bytes) is not list
                or len(self.tx_bytes) > CAPACITY or len(self.rx_bytes) > CAPACITY
                or any(not integer(v, upper=255) for v in self.tx_bytes)
                or any(v is not None and not integer(v, upper=255) for v in self.rx_bytes)
                or type(self.registers) is not dict
                or any(type(k) is not int or k not in {c & 0x1F for c in WRITE_WIDTHS}
                    or not integer(v, upper=0xFFFF if k == 2 else 255) for k, v in self.registers.items())
                or 0xC not in self.registers
                or any(not integer(v) for v in (self.conversion_count, self.completed_count, self.calls))
                or not 0 <= self.conversion_count - self.completed_count <= 1
                or type(self.interrupt_pending) is not bool
                or (self.pending is not None) != (self.phase in ('busy', 'complete', 'error'))
                or self.phase == 'idle' and (self.tx_bytes or self.rx_bytes)
                or self.phase == 'queue' and self.rx_bytes
                or self.phase == 'busy' and self.rx_bytes
                or self.phase in ('complete', 'error') and self.tx_bytes):
            raise ValueError('Invalid board-control SPI scalar/FIFO state')
        containers = [self.tx_bytes, self.rx_bytes, self.registers, self.history]
        containers += [v for v in (self.pending, self.conversion) if v is not None]
        legacy = (t.tx_queue, t.rx_tokens, t.history, t.receive_error.tx_bytes,
                  t.receive_error.rx_tokens, t.material_reply.tx_bytes, t.material_reply.rx_bytes,
                  t.query_reply.tx_bytes, t.query_reply.rx_bytes)
        if len({id(v) for v in containers + list(legacy)}) != len(containers) + len(legacy):
            raise ValueError('Aliased SPI or legacy mutable container')
        c = self.conversion
        if c is None:
            if self.conversion_count or self.completed_count or self.interrupt_pending:
                raise ValueError('ADC counters/cause without a conversion')
        else:
            if (type(c) is not dict or set(c) != CONVERSION_FIELDS
                    or not integer(c['channel'], upper=15) or c['channel'] not in inputs
                    or type(c['sample']) is not int or c['sample'] != inputs[c['channel']]
                    or not integer(c['started_ticks'], upper=self.last_ticks)
                    or not integer(c['started_epoch'], upper=self.last_epoch)
                    or c['started_epoch'] > c['started_ticks']
                    or not integer(c['due_ticks']) or c['due_ticks'] != c['started_ticks'] + CONVERSION_TICKS
                    or (c['ready_ticks'] is None) != (c['ready_epoch'] is None)
                    or (c['read_ticks'] is None) != (c['read_epoch'] is None)
                    or c['ready_ticks'] is None and (self.conversion_count != self.completed_count + 1
                        or c['due_ticks'] <= self.last_ticks or c['read_ticks'] is not None or self.interrupt_pending)
                    or c['ready_ticks'] is not None and (self.conversion_count != self.completed_count
                        or not integer(c['ready_ticks'], c['due_ticks'], self.last_ticks)
                        or not integer(c['ready_epoch'], c['started_epoch'] + 1, self.last_epoch)
                        or c['ready_epoch'] > c['ready_ticks'])
                    or c['read_ticks'] is not None and (c['ready_ticks'] is None
                        or not integer(c['read_ticks'], c['ready_ticks'], self.last_ticks)
                        or not integer(c['read_epoch'], c['ready_epoch'], self.last_epoch)
                        or c['read_epoch'] > c['read_ticks'] or self.interrupt_pending)
                    or c['ready_ticks'] is not None and c['read_ticks'] is None and not self.interrupt_pending):
                raise ValueError('Invalid causal ADC conversion/result state')
        if self.pending is not None:
            p = self.pending
            if (type(p) is not dict or set(p) != PENDING_FIELDS
                    or type(p['tx']) is not tuple or not 1 <= len(p['tx']) <= CAPACITY
                    or any(not integer(v, upper=255) for v in p['tx'])
                    or not integer(p['started_ticks'], upper=self.last_ticks)
                    or not integer(p['started_epoch'], upper=self.last_epoch)
                    or p['started_epoch'] > p['started_ticks']
                    or not integer(p['due_ticks']) or p['due_ticks'] != p['started_ticks'] + TRANSFER_TICKS
                    or type(p['reply']) is not tuple or not 1 <= len(p['reply']) <= CAPACITY
                    or any(v is not None and not integer(v, upper=255) for v in p['reply'])
                    or not self._wire_record(p['tx'], p['reply'], p['error'])
                    or self.phase == 'busy' and (p['completed_ticks'] is not None
                        or p['completed_epoch'] is not None or tuple(self.tx_bytes) != p['tx']
                        or p['due_ticks'] <= self.last_ticks)
                    or self.phase != 'busy' and (not integer(p['completed_ticks'], p['due_ticks'], self.last_ticks)
                        or not integer(p['completed_epoch'], p['started_epoch'] + 1, self.last_epoch)
                        or p['completed_epoch'] > p['completed_ticks']
                        or tuple(self.rx_bytes) != p['reply'][len(p['reply']) - len(self.rx_bytes):]
                        or (self.phase == 'error') != p['error'])):
                raise ValueError('Invalid pending/completed SPI exchange')
            if p['tx'][0] == 0xA8 and (c is None or c['ready_ticks'] is None
                    or p['reply'] != (None, c['sample'] >> 8, c['sample'] & 255)
                    or self.phase != 'busy' and (c['read_ticks'], c['read_epoch']) !=
                        (p['completed_ticks'], p['completed_epoch'])):
                raise ValueError('ADC wire result lost its completed conversion')
            if (self.phase != 'busy' and p['tx'][0] == 0xCE and p['tx'][1] & 0x10
                    and (c is None or c['channel'] != p['tx'][1] & 0xF
                        or (c['started_ticks'], c['started_epoch']) !=
                            (p['completed_ticks'], p['completed_epoch']))):
                raise ValueError('Completed CE start lost its ADC conversion')
        if type(self.history) is not deque or self.history.maxlen != 32 or len(self.history) != min(self.calls, 32):
            raise ValueError('Invalid SPI transaction journal')
        previous_epoch = -1
        for index, h in enumerate(self.history, self.calls - len(self.history) + 1):
            if (type(h) is not dict or set(h) != HISTORY_FIELDS
                    or not integer(h['sequence'], 1) or h['sequence'] != index
                    or type(h['tx']) is not tuple or not 1 <= len(h['tx']) <= CAPACITY
                    or any(not integer(v, upper=255) for v in h['tx'])
                    or type(h['reply']) is not tuple or not 1 <= len(h['reply']) <= CAPACITY
                    or any(v is not None and not integer(v, upper=255) for v in h['reply'])
                    or not self._wire_record(h['tx'], h['reply'], h['error'])
                    or not integer(h['started_ticks']) or not integer(h['started_epoch'])
                    or not integer(h['completed_ticks'], h['started_ticks'] + TRANSFER_TICKS, self.last_ticks)
                    or not integer(h['completed_epoch'], max(previous_epoch, h['started_epoch']) + 1, self.last_epoch)
                    or not integer(h['cleanup_ticks'], h['completed_ticks'], self.last_ticks)
                    or not integer(h['cleanup_epoch'], h['completed_epoch'], self.last_epoch)
                    or any(h[k + '_epoch'] > h[k + '_ticks'] for k in ('started', 'completed', 'cleanup'))):
                raise ValueError('Invalid retired SPI transaction record')
            previous_epoch = h['completed_epoch']

    def summary(self):
        return dict(policy=POLICY, phase=self.phase, calls=self.calls,
            registers=dict(self.registers), conversion=None if self.conversion is None else dict(self.conversion),
            conversions=self.conversion_count, completed=self.completed_count,
            interrupt_pending=self.interrupt_pending, tx=list(self.tx_bytes), rx=list(self.rx_bytes),
            history=list(self.history))
