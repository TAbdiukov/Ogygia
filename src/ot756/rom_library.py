"""Guarded virtual contracts for three unavailable fixed-address memory imports.

The imported instructions are absent. Contracts come from original callers;
this is HLE, not a recovered ROM mapping. See rom-library.md for ABI limits.
"""
from collections import deque

from phoneemu.errors import Trap
from .firmware import IMAGE_SHA256

POLICY = 'ot756-memory-imports-thumb-status-v1'
# Original copied BX, imported Thumb pointer, operation, high bridge.
IMPORTS = {
    0x10E8E: (0x0400E769, 'copy8', 0x03AEEF40),
    0x10E9A: (0x0400EC11, 'fill8', 0x03AEEF50),
    0x10EA6: (0x0400ECE1, 'move16', 0x03B1B1C8),
}
VENEER_START, VENEER_RAW, VENEER_SIZE = 0x10E8C, 0xFD03E8, 0x3C


class RomLibrary:
    def __init__(self, machine):
        self.machine = machine
        self.calls = 0
        self.bytes_written = 0
        self.history = deque(maxlen=32)

    def _fail(self, reason):
        machine = self.machine
        raise Trap(f'OT756 ROM HLE guard: {reason}; {machine.context()}; '
                   f'r0-r3={[machine.cpu.reg(n) for n in range(4)]}')

    def _original(self, address, size):
        """Translate only verified original code or individually copied ranges."""
        from .machine import COPY_RANGES, ROM_BASE, ROM_OFFSET, ROM_SIZE
        if ROM_BASE <= address and address + size <= ROM_BASE + ROM_SIZE:
            offset = address - ROM_BASE + ROM_OFFSET
        else:
            match = next(((destination, source) for destination, source, length in COPY_RANGES
                          if destination <= address and address + size <= destination + length), None)
            if match is None:
                self._fail('caller is outside verified original/copy code')
            destination, source = match
            offset = source + address - destination
        expected = self.machine.firmware.data[offset:offset+size]
        if len(expected) != size or self.machine.read(address, size) != expected:
            self._fail(f'original code identity at {address:#x}')
        return expected

    def _ram(self, address, size, purpose):
        from .machine import LOW_RAM_END, MAIN_RAM_END
        if (size < 0 or address + size > 1 << 32
                or not any(start <= address < end and address + size <= end
                           for start, end in ((0, LOW_RAM_END), (0x03000000, MAIN_RAM_END)))):
            self._fail(f'{purpose} outside bounded ordinary RAM: {address:#x}+{size:#x}')
        if not any(region.base <= address < region.base + region.size
                   and address + size <= region.base + region.size and 'w' in region.permissions
                   for region in self.machine.memory.descriptors):
            self._fail(f'{purpose} RAM backing/permissions')

    def prepare(self, address, width):
        machine, cpu = self.machine, self.machine.cpu
        if address not in IMPORTS or not machine.profile.rom_library_hle:
            return None
        target, operation, bridge = IMPORTS[address]
        if (machine.firmware.sha256 != IMAGE_SHA256 or not machine.remapped
                or width != 2 or cpu.cpsr & 0x3F != 0x33 or cpu.reg(15) != address
                or cpu.reg(3) != target):
            self._fail('image, copied-code lifetime, Thumb SVC or target register')
        expected = machine.firmware.data[VENEER_RAW:VENEER_RAW+VENEER_SIZE]
        if machine.read(VENEER_START, VENEER_SIZE) != expected:
            self._fail('copied veneer/literal pool identity')
        self._original(bridge, 16)
        lr, sp = cpu.reg(14), cpu.reg(13)
        if not lr & 1:
            self._fail('only evidenced Thumb BL callers are supported')
        caller = (lr & ~1) - 4
        call = self._original(caller, 4)
        first, second = int.from_bytes(call[:2], 'little'), int.from_bytes(call[2:], 'little')
        displacement = ((first & 0x7FF) << 12) | ((second & 0x7FF) << 1)
        if first & 0x400:
            displacement -= 1 << 23
        if (first & 0xF800 != 0xF000 or second & 0xF800 != 0xF800
                or caller + 4 + displacement not in (bridge, address - 2)):
            self._fail(f'original caller/return does not call this import at {caller:#x}')
        if sp & 3:
            self._fail('unaligned native stack')
        self._ram(sp, 4, 'stack')
        destination, source, count = (cpu.reg(n) for n in range(3))
        if not count:
            self._fail('zero-count import contract is unproved')
        size = count * (2 if operation == 'move16' else 1)
        self._ram(destination, size, 'destination')
        # Imported memory operations cannot overwrite their executing native
        # code, copied literal pools, or current return frame under this policy.
        from .machine import COPY_RANGES, ROM_BASE, ROM_SIZE
        for start, end in [(start, start+length) for start, _, length in COPY_RANGES] + [(sp, sp+4)]:
            if destination < end and start < destination + size:
                self._fail('destination overlaps live copied code/current stack')
        if operation == 'fill8':
            if source > 255:
                self._fail('fill byte truncation is unproved')
        else:
            if not (ROM_BASE <= source < ROM_BASE + ROM_SIZE and source + size <= ROM_BASE + ROM_SIZE):
                self._ram(source, size, 'source')
            if operation == 'move16' and (destination | source) & 1:
                self._fail('halfword copy alignment')
            if (operation == 'copy8'
                    and destination < source + size and source < destination + size):
                self._fail('byte copy overlap contract is unproved')
        return dict(cpu=cpu.snapshot(), address=address, operation=operation,
                    destination=destination, source=source, count=count, size=size, caller=caller)

    def apply(self, prepared):
        machine = self.machine
        # Nothing mutates guest state until every context and extent guard passes.
        if machine.cpu.snapshot() != prepared.get('cpu'):
            self._fail('CPU changed before import completion')
        if self.prepare(prepared['address'], 2) != prepared:
            self._fail('import context changed before completion')
        source, size = prepared['source'], prepared['size']
        data = (bytes([source]) * size if prepared['operation'] == 'fill8'
                else machine.read(source, size))
        machine.memory.write_code(prepared['destination'], data)
        # Original callers explicitly compare status with zero. Preserve other
        # registers and flags as virtual policy; their physical clobbers are unknown.
        machine.cpu.return_call(0)
        self.calls += 1
        self.bytes_written += size
        record = {key: value for key, value in prepared.items() if key not in ('cpu', 'address')}
        record.update(return_address=machine.cpu.reg(15), status=0)
        self.history.append(record)
        machine.trace('rom_hle', 'memory_import', policy=POLICY, **record)

    def validate_state(self):
        if (type(self.calls) is not int or self.calls < 0 or type(self.bytes_written) is not int
                or self.bytes_written < 0 or not isinstance(self.history, deque)
                or self.history.maxlen != 32 or len(self.history) != min(self.calls, 32)):
            raise ValueError('Invalid OT756 ROM HLE counters/history')
        fields = {'operation', 'destination', 'source', 'count', 'size', 'caller', 'return_address', 'status'}
        for record in self.history:
            if (type(record) is not dict or set(record) != fields or record['operation'] not in
                    ('copy8', 'fill8', 'move16') or any(type(record[name]) is not int or record[name] < 0
                    for name in fields - {'operation'}) or record['status'] != 0
                    or record['size'] != record['count'] * (2 if record['operation'] == 'move16' else 1)
                    or not 0 < record['size'] < 1 << 32
                    or any(record[name] >= 1 << 32 for name in
                           ('destination', 'source', 'caller', 'return_address'))
                    or record['return_address'] != record['caller'] + 4):
                raise ValueError('Invalid OT756 ROM HLE history record')
        recorded = sum(record['size'] for record in self.history)
        if recorded > self.bytes_written or self.calls <= 32 and recorded != self.bytes_written:
            raise ValueError('Invalid OT756 ROM HLE byte accounting')

    def summary(self):
        return dict(policy=POLICY, enabled=self.machine.profile.rom_library_hle,
                    calls=self.calls, bytes_written=self.bytes_written, history=list(self.history),
                    coverage='virtual memory contracts; missing imported instructions do not execute')
