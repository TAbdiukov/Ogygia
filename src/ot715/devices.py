"""Strict, width-preserving OT-715 bus with bounded polling diagnostics."""
from collections import deque
from phoneemu.errors import Trap


class Devices:
    ROUTE_CACHE_LIMIT = 256

    def __init__(self, machine):
        self.machine = machine
        self.shadow = {}
        self.recent = deque(maxlen=64)
        self.polls = {}
        self.reads = self.writes = 0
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

    def _record(self, operation, address, size, value, known):
        context = self.machine.context()
        key = (context['pc'], address, size)
        previous, count = self.polls.get(key, (None, 0))
        count = count + 1 if operation == 'read' and previous == value else 1
        if operation == 'read':
            self.polls[key] = (value, count)
        row = dict(operation=operation, address=address, width=size, value=value,
                   repeat=count, known=known, **context)
        self.recent.append(row)
        if count <= 3 or count & (count - 1) == 0:
            self.machine.trace('mmio', 'access', **row)
        if operation == 'read' and count == 4096:
            self.machine.trace('poll', 'repeated_read', **row)
        if operation == 'read' and count >= 65536:
            raise Trap(f'OT715 polling blocker at PC={context["pc"]:#010x}, '
                       f'address={address:#010x}, width={size}, value={value:#x}')

    def read(self, address, size):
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
        self.polls.clear()
        self._record('write', address, size, value, device is not None)

    def snapshot(self):
        return dict(reads=self.reads, writes=self.writes, recent=list(self.recent),
                    shadow={f'{address:08x}': value for address, value in self.shadow.items()})
