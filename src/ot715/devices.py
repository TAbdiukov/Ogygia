"""Strict, width-preserving OT-715 bus with bounded polling diagnostics."""
from collections import deque
from phoneemu.errors import Trap


class Devices:
    ROUTE_CACHE_LIMIT = 256

    def __init__(self, machine, *, trace_mmio=True):
        if type(trace_mmio) is not bool:
            raise ValueError('OT715 MMIO trace selection must be boolean')
        self.machine = machine
        self.shadow = {}
        self._recent = deque(maxlen=64)
        # Optional native read batching is runtime-only. The adapter drains
        # before slow transactions and public diagnostic history is inspected.
        self._gate_reads = None
        self.trace_mmio = trace_mmio
        self._position_supported = callable(getattr(getattr(machine, 'cpu', None),
                                                    'execution_position', None))
        self._polls = {}
        self._reads = self.writes = 0
        # TENTATIVE cold-reset cause: neither retained-RAM bit (1/2) is set.
        # Original 03c40d20 then performs its real data copy.
        self.reset_values = {0x0600080C: (0, 4)}
        self.routes = []
        self._route_cache = {}

    def route(self, start, end, device):
        self.routes.append((start, end, device))
        self._route_cache.clear()

    def _device(self, address, size):
        key = (address, size)
        cached = self._route_cache.get(key)
        if cached is not None:
            return cached
        for start, end, device in self.routes:
            if start <= address and address + size <= end:
                # Cache only exact, successfully routed transactions. Retain
                # ordered overlap/crossing checks on every new address/width;
                # never cache unknown/shadow traffic or a failed lookup.
                if device is not None and len(self._route_cache) < self.ROUTE_CACHE_LIMIT:
                    self._route_cache[key] = device
                return device
            if address < end and start < address + size:
                raise Trap(f'OT715 MMIO access crosses device boundary: {address:#010x}/{size}')
        return None

    @staticmethod
    def _row(record):
        if isinstance(record, dict):
            return record.copy()
        operation, address, size, value, count, known, pc, cpsr, ticks, elapsed = record
        return dict(operation=operation, address=address, width=size, value=value,
                    repeat=count, known=known, pc=pc, state='Thumb' if cpsr & 32 else 'ARM',
                    mode=cpsr & 31, emulated_time=ticks,
                    time_unit='board phase ticks' if elapsed else 'deterministic device ticks')

    @property
    def recent(self):
        """Materialize the bounded history only for an observer or snapshot.

        Normal transactions retain their original PC, CPSR, time, width and
        value as compact immutable records. Unknown traffic, enabled trace
        samples and polling warnings still receive the complete context.
        """
        self.flush_reads()
        return deque((self._row(record) for record in self._recent), maxlen=64)

    @property
    def last_access(self):
        self.flush_reads()
        return self._row(self._recent[-1])

    def flush_reads(self):
        if self._gate_reads is not None:
            self._gate_reads.flush()

    @property
    def reads(self):
        return self._reads + (0 if self._gate_reads is None else self._gate_reads.pending_reads)

    @reads.setter
    def reads(self, value):
        self.flush_reads()
        self._reads = value

    @property
    def polls(self):
        self.flush_reads()
        return self._polls

    @polls.setter
    def polls(self, value):
        self.flush_reads()
        self._polls = value

    def record_cached(self, row):
        """Append an already observed poll-cache transaction without a bus read."""
        self._recent.append(row.copy())

    def _record(self, operation, address, size, value, known):
        machine = self.machine
        context = None
        if self._position_supported:
            pc, cpsr = machine.cpu.execution_position()
        else:
            context = machine.context()
            pc = context['pc']
        key = (pc, address, size)
        previous, count = self._polls.get(key, (None, 0))
        count = count + 1 if operation == 'read' and previous == value else 1
        if operation == 'read':
            self._polls[key] = (value, count)
        if context is None:
            record = (operation, address, size, value, count, known, pc, cpsr,
                      getattr(machine, 'time', 0), getattr(machine, 'host_clock', None) is not None)
        else:
            record = dict(operation=operation, address=address, width=size, value=value,
                          repeat=count, known=known, **context)
        self._recent.append(record)
        sampled = count <= 3 or count & (count - 1) == 0
        row = None
        if (self.trace_mmio or not known) and sampled:
            row = self._row(record)
            self.machine.trace('mmio', 'access', **row)
        if operation == 'read' and count == 4096:
            row = row or self._row(record)
            self.machine.trace('poll', 'repeated_read', **row)
        if operation == 'read' and count >= 65536:
            raise Trap(f'OT715 polling blocker at PC={pc:#010x}, '
                       f'address={address:#010x}, width={size}, value={value:#x}')

    def read(self, address, size):
        self.flush_reads()
        self.reads += 1
        try:
            device = self._device(address, size)
        except Trap as error:
            self._record('read', address, size, None, False)
            raise Trap(f'{error}; PC={self.machine.cpu.reg(15):#010x}') from error
        if device is not None:
            try:
                value = device.read(address, size)
            except Trap as error:
                self._record('read', address, size, None, False)
                raise Trap(f'{error}; PC={self.machine.cpu.reg(15):#010x}') from error
            self._record('read', address, size, value, True)
            return value
        value = 0
        for i in range(size):
            byte_address = address + i
            byte = self.shadow.get(byte_address)
            if byte is None:
                for base, (reset, width) in self.reset_values.items():
                    if base <= byte_address < base + width:
                        byte = (reset >> ((byte_address-base)*8)) & 255
                        break
            if byte is None:
                self._record('read', address, size, None, False)
                raise Trap(f'Unknown OT715 MMIO read at PC={self.machine.cpu.reg(15):#010x}, '
                           f'address={address:#010x}, width={size}; inspect preceding writes')
            value |= byte << (8 * i)
        self._record('read', address, size, value, False)
        return value

    def write(self, address, size, value):
        if self._gate_reads is not None:
            self._gate_reads.before_write()
        self.writes += 1
        try:
            device = self._device(address, size)
            if device is not None:
                device.write(address, size, value)
            else:
                for i in range(size):
                    self.shadow[address + i] = (value >> (8 * i)) & 255
        except Trap as error:
            self._record('write', address, size, value, False)
            raise Trap(f'{error}; PC={self.machine.cpu.reg(15):#010x}') from error
        self._polls.clear()
        self._record('write', address, size, value, device is not None)

    def snapshot(self):
        return dict(reads=self.reads, writes=self.writes, recent=list(self.recent),
                    shadow={f'{address:08x}': value for address, value in self.shadow.items()})
