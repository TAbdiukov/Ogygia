"""Guarded virtual contracts for three unavailable fixed-address memory imports.

The imported instructions are absent. Contracts come from original callers;
this is HLE, not a recovered ROM mapping. See rom-library.md for ABI limits.
"""
from collections import deque

from phoneemu.errors import Trap
from .firmware import IMAGE_SHA256

POLICY = 'ot756-memory-imports-thumb-status-nor-array-zero-v3'
# Virtual source-read policy only: the missing imported instructions do not
# establish physical NOR access widths. Byte reads preserve arbitrary extents
# and every byte remains owned by NorFlash's ARRAY/transaction semantics.
NOR_SOURCE_READ_WIDTH = 1
ZERO_COPY_CALLER = 0x03B729F6
ZERO_COPY_ROUTINE_START, ZERO_COPY_ROUTINE_SIZE = 0x03B72978, 0x1A0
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
        self.nor = machine.flash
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

    def _nor(self, address, size):
        from .flash import BASE, BANK_SIZE, NorFlash
        machine, nor = self.machine, self.nor
        if (type(nor) is not NorFlash or nor is not machine.flash
                or nor.firmware_sha256 != IMAGE_SHA256
                or type(nor._baseline) is not bytes
                or nor._baseline != machine.firmware.data[:BANK_SIZE]):
            self._fail('NOR source image/backing ownership')
        if not BASE <= address < address + size <= BASE + BANK_SIZE:
            self._fail(f'outside bounded NOR source: {address:#x}+{size:#x}')
        if (nor.mode != 'array' or nor.phase is not None or nor.phase_address is not None
                or nor.pending is not None or machine.device_transaction is not None):
            self._fail('NOR source requires idle ARRAY mode without command/pending ownership')

    def _zero_copy(self, operation, caller, destination, source, sp):
        # Native table growth copies its existing 4-byte records even when the
        # first allocation has count0 and the old pointer is the -1 sentinel.
        # Allocation, replacement publication and cleanup remain native code.
        if operation != 'copy8' or caller != ZERO_COPY_CALLER or source != 0xFFFFFFFF:
            self._fail('zero-count import contract is unproved for this caller/source')
        self._original(ZERO_COPY_ROUTINE_START, ZERO_COPY_ROUTINE_SIZE)
        self._ram(sp, 8, 'zero-copy frame')
        record = self.machine.cpu.reg(4)
        if record & 3:
            self._fail('zero-copy native record alignment')
        self._ram(record, 6, 'zero-copy native record')
        if (self.machine.read(record, 6) != b'\xFF\xFF\xFF\xFF\x00\x00'
                or int.from_bytes(self.machine.read(sp+4, 4), 'little') != destination):
            self._fail('zero-copy native record/frame ownership')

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
            self._zero_copy(operation, caller, destination, source, sp)
        size = count * (2 if operation == 'move16' else 1)
        # Even a no-op retains the conservative destination backing/lifetime
        # guard. It never reads or writes that destination byte.
        guarded_size = size or 1
        self._ram(destination, guarded_size, 'destination')
        # Imported memory operations cannot overwrite their executing native
        # code, copied literal pools, or current return frame under this policy.
        from .machine import COPY_RANGES, ROM_BASE, ROM_SIZE
        for start, end in [(start, start+length) for start, _, length in COPY_RANGES] + [(sp, sp+4)]:
            if destination < end and start < destination + guarded_size:
                self._fail('destination overlaps live copied code/current stack')
        if not size:
            pass  # The one guarded -1 sentinel is deliberately not a source.
        elif operation == 'fill8':
            if source > 255:
                self._fail('fill byte truncation is unproved')
        else:
            from .flash import BASE as NOR_BASE, BANK_SIZE
            if NOR_BASE <= source < NOR_BASE + BANK_SIZE:
                self._nor(source, size)
            elif not (ROM_BASE <= source < ROM_BASE + ROM_SIZE and source + size <= ROM_BASE + ROM_SIZE):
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
        from .flash import BASE as NOR_BASE, BANK_SIZE
        if size:
            if prepared['operation'] == 'fill8':
                data = bytes([source]) * size
            elif NOR_BASE <= source < NOR_BASE + BANK_SIZE:
                # Never use the CPU's host-side raw MMIO backing for array data.
                # The source is a read-only service transaction; it cannot change
                # commands, advance busy work, acknowledge status or persist data.
                data = bytes(self.nor.read(source + offset, NOR_SOURCE_READ_WIDTH)
                             for offset in range(size))
            else:
                data = machine.read(source, size)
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
        from .flash import NorFlash
        if type(self.nor) is not NorFlash or self.nor is not self.machine.flash:
            raise ValueError('Invalid OT756 ROM HLE NOR ownership')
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
                    or not 0 <= record['size'] < 1 << 32
                    or record['size'] == 0 and not (record['operation'] == 'copy8'
                        and record['caller'] == ZERO_COPY_CALLER and record['source'] == 0xFFFFFFFF)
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
                    nor_source=dict(mode='idle ARRAY only', virtual_read_width=NOR_SOURCE_READ_WIDTH,
                                    native_read_width='UNKNOWN'),
                    coverage='virtual memory contracts; missing imported instructions do not execute')
