"""Guarded virtual contracts for three unavailable fixed-address memory imports.

The imported instructions are absent. Contracts come from original callers;
this is HLE, not a recovered ROM mapping. See rom-library.md for ABI limits.
"""
from collections import deque
from hashlib import sha256

from phoneemu.errors import Trap
from phoneemu.firmware import FirmwareImage
from .firmware import IMAGE_SHA256
from . import copied_data, directory_prefix, hash_tail, task1002_hash_tail, fixed_global_fill, fixed_module_copy

POLICY = 'ot756-memory-imports-owned-task1002-hash-tail-v9'
# Virtual source-read policy only: the missing imported instructions do not
# establish physical NOR access widths. Byte reads preserve arbitrary extents
# and every byte remains owned by NorFlash's ARRAY/transaction semantics.
NOR_SOURCE_READ_WIDTH = 1
ZERO_COPY_CALLER = 0x03B729F6
ZERO_COPY_ROUTINE_START, ZERO_COPY_ROUTINE_SIZE = 0x03B72978, 0x1A0
INSERT_COPY_CALLER, DELETE_COPY_CALLER = 0x03B72A38, 0x03B72A8A
PAIR_ZERO_CALLER, PAIR_OWNER = 0x03B74CD8, 0x0315FB50
PAIR_CALLER_RETURNS = (0x03B2FC5F, 0x03B2FE59)
# Original copied BX, imported Thumb pointer, operation, high bridge.
IMPORTS = {
    0x10E8E: (0x0400E769, 'copy8', 0x03AEEF40),
    0x10E9A: (0x0400EC11, 'fill8', 0x03AEEF50),
    0x10EA6: (0x0400ECE1, 'move16', 0x03B1B1C8),
}
VENEER_START, VENEER_RAW, VENEER_SIZE = 0x10E8C, 0xFD03E8, 0x3C
# Original upper-ROM Thumb/ARM interworking entries for the same three imports.
# The selected complete 16-byte bridge must equal its operation's canonical
# bridge. Existing bounded arguments and the virtual zero-status return remain.
IMPORT_BRIDGES = {
    'copy8': (0x03AEEF40, 0x03EA572C),
    'fill8': (0x03AEEF50, 0x03EA5748),
    'move16': (0x03B1B1C8, 0x03EA5B08),
}


class RomLibrary:
    def __init__(self, machine):
        self.machine = machine
        self.nor = machine.flash
        # Host-only proof/cache. StateGraph omits fields named firmware;
        # restored objects acquire fresh ownership lazily on their next call.
        self.firmware = None
        self.calls = 0
        self.bytes_written = 0
        self.history = deque(maxlen=32)

    def _fail(self, reason):
        machine = self.machine
        raise Trap(f'OT756 ROM HLE guard: {reason}; {machine.context()}; '
                   f'r0-r3={[machine.cpu.reg(n) for n in range(4)]}')

    def _image(self):
        """Pin backing identity; only canonical immutable raw bytes skip SHA."""
        image = getattr(self.machine, 'firmware', None)
        data, raw = getattr(image, 'data', None), getattr(image, 'file_data', None)
        immutable = (type(image) is FirmwareImage and type(data) is bytes
                     and type(raw) is bytes and data is raw)
        cached = getattr(self, 'firmware', None)
        if cached is not None:
            if (type(cached) is not tuple or len(cached) != 6
                    or image is not cached[0] or data is not cached[1]
                    or raw is not cached[2] or immutable is not cached[5]):
                self._fail('external image owner/raw backing changed')
            if immutable:
                return cached
        # Alternate mutable/test image objects never inherit the immutable
        # proof. Rehash their actual file bytes on every prepare/completion.
        if (type(data) not in (bytes, bytearray) or type(raw) not in (bytes, bytearray)
                or type(image) is FirmwareImage and type(data) is bytes
                    and type(raw) is bytes and data is not raw
                or sha256(raw).hexdigest() != IMAGE_SHA256
                or data is not raw and data != raw
                or not immutable and getattr(image, 'sha256', None) != IMAGE_SHA256):
            self._fail('unsupported external image/raw backing identity')
        if cached is None:
            cached = (image, data, raw, None, None, immutable)
            self.firmware = cached
        return cached

    def _original(self, address, size):
        """Translate only verified original code or individually copied ranges."""
        from .machine import COPY_RANGES, ROM_BASE, ROM_OFFSET, ROM_SIZE
        if ROM_BASE <= address and address + size <= ROM_BASE + ROM_SIZE:
            offset = address - ROM_BASE + ROM_OFFSET
        elif 0x02EC0000 <= address < address+size <= 0x03000000:
            # Protected lower code has a real idle-ARRAY owner and canonical
            # execute view. This is code identity, never a generic caller ABI.
            from .flash_execute import FlashExecute
            view = getattr(self.machine, 'flash_execute', None)
            if (type(view) is not FlashExecute or view.machine is not self.machine
                    or view._mapped_flash is not self.nor or view.flash is not self.nor
                    or view._canonical is not self.nor._baseline
                    or view._pending or view._ram_pending or view._crossing or view._retry is not None):
                self._fail('protected original-code execute/backing ownership')
            self._image()
            view._idle()
            self._nor(address, size)
            offset = address - 0x02800000
            expected = self.machine.firmware.data[offset:offset+size]
            if self.nor.read_array_bytes(address, size) != expected:
                self._fail('protected original-code committed ARRAY bytes changed')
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
                or type(nor._baseline) is not bytes):
            self._fail('NOR source image/backing ownership')
        if not BASE <= address < address + size <= BASE + BANK_SIZE:
            self._fail(f'outside bounded NOR source: {address:#x}+{size:#x}')
        if (nor.mode != 'array' or nor.phase is not None or nor.phase_address is not None
                or nor.pending is not None or machine.device_transaction is not None):
            self._fail('NOR source requires idle ARRAY mode without command/pending ownership')
        cached = self.firmware  # prepare has verified the current image first.
        if cached[3] is not None and (nor is not cached[3] or nor._baseline is not cached[4]):
            self._fail('NOR source immutable backing ownership changed')
        if (cached[3] is None or not cached[5]) and nor._baseline != machine.firmware.data[:BANK_SIZE]:
            self._fail('NOR source image/backing ownership')
        if cached[3] is None:
            self.firmware = (*cached[:3], nor, nor._baseline, cached[5])

    def _table_allocation(self, pointer, required, record, sp):
        """Validate a live native pool slot without allocating or reading payload."""
        # Original query/initializer and copied allocate/free bodies establish
        # the descriptor schema, exact slots and header bit0 allocation lifetime.
        for address, size in ((0x03B7CE88, 0x58), (0x03B7CFE8, 0xE8),
                              (0x1B4E8, 0xA4), (0x1B5A0, 0x98),
                              (0x03B83E90, 0xBC)):
            self._original(address, size)
        image = self.machine.firmware.data
        profile = image[0xB83F1C:0xB83F3C]
        classes = profile[2]
        pool = int.from_bytes(profile[0x14:0x18], 'little')
        end = pool + int.from_bytes(profile[0x18:0x1C], 'little')
        capacities = int.from_bytes(profile[8:12], 'little')-0x03000000
        quantities = int.from_bytes(profile[12:16], 'little')-0x03000000
        cursor, selected = pool + classes*0x14, None
        for index in range(classes):
            capacity = int.from_bytes(image[capacities+index*4:capacities+index*4+4], 'little')
            quantity = image[quantities+index]
            first = cursor + 4
            if (first <= pointer < cursor+quantity*(capacity+4)
                    and (pointer-first) % (capacity+4) == 0):
                selected = index, capacity, quantity, (pointer-first)//(capacity+4)
            cursor += quantity*(capacity+4)
        if selected is None or cursor+4 != end:
            self._fail('table-copy native allocation slot')
        index, capacity, quantity, slot = selected
        if required > capacity:
            self._fail('table-copy native allocation capacity')
        self._ram(pointer-4, capacity+8, 'table-copy native allocation')
        self._ram(0x03169D98, 8, 'table-copy pool bounds')
        self._ram(0x03169DA0+index*4, 4, 'table-copy class owner')
        descriptor = pool+index*0x14
        self._ram(descriptor, 0x14, 'table-copy native descriptor')
        actual = self.machine.read(descriptor, 0x14)
        header = self.machine.read(pointer-4, 4)
        trailer = self.machine.read(pointer+capacity, 4)
        next_index = index if slot+1 < quantity else index+1
        tag = (index ^ 0x3BAA) & 0xFFFE
        if (self.machine.read(0x03169D98, 8) != pool.to_bytes(4, 'little')+end.to_bytes(4, 'little')
                or int.from_bytes(self.machine.read(0x03169DA0+index*4, 4), 'little') != descriptor
                or actual[0] != quantity or not 1 <= actual[1] <= actual[2] <= quantity
                or int.from_bytes(actual[8:12], 'little') != capacity
                or int.from_bytes(actual[16:20], 'little') != 0x03B83F1C
                or int.from_bytes(header[:2], 'little') != (tag | 1)
                or int.from_bytes(header[2:], 'little') != index
                or int.from_bytes(trailer[:2], 'little') & 0xFFFE != (next_index ^ 0x3BAA) & 0xFFFE
                or int.from_bytes(trailer[2:], 'little') != next_index):
            self._fail('table-copy native allocation ownership')
        # A table cannot own its caller's frame, owner record or executable
        # scatter backing. Check the whole allocation, including unused capacity.
        from .machine import COPY_RANGES
        exclusions = [(record, record+6), (sp, sp+0x28)]
        exclusions += [(start, start+size) for start, _, size in COPY_RANGES]
        if any(pointer < last and first < pointer+capacity for first, last in exclusions):
            self._fail('table-copy allocation overlaps live record/frame/code')
        return capacity

    def _table_copy(self, operation, caller, destination, source, count, sp):
        # Only this original native table routine establishes the zero routes
        # and the two directional byte-overlap requirements. Sorting, allocation,
        # replacement publication, entry writes and retirement remain native.
        if operation == 'copy8' and caller == PAIR_ZERO_CALLER:
            return self._pair_initial_copy(destination, source, count, sp)
        if caller == hash_tail.CALLER:
            # Separate fixed-object ownership; an invalid owner never falls back.
            if destination == task1002_hash_tail.BLOCK:
                return task1002_hash_tail.validate(
                    self, operation, destination, source, count, sp)
            return hash_tail.validate(self, operation, destination, source, count, sp)
        if caller == directory_prefix.CALLER:
            return directory_prefix.validate(self, operation, destination, source, count, sp)
        if operation != 'copy8' or caller not in (ZERO_COPY_CALLER, INSERT_COPY_CALLER, DELETE_COPY_CALLER):
            self._fail('zero-count or overlapping import contract is unproved for this caller/source')
        self._original(ZERO_COPY_ROUTINE_START, ZERO_COPY_ROUTINE_SIZE)
        self._ram(sp, 0x28, 'table-copy frame')
        record = self.machine.cpu.reg(4)
        if record & 3:
            self._fail('table-copy native record alignment')
        self._ram(record, 6, 'table-copy native record')
        owner = self.machine.read(record, 6)
        table, entries = int.from_bytes(owner[:4], 'little'), int.from_bytes(owner[4:], 'little')
        cell = int.from_bytes(self.machine.read(sp+4, 4), 'little')
        scratch = int.from_bytes(self.machine.read(sp+8, 4), 'little')
        mode = int.from_bytes(self.machine.read(sp+0x24, 4), 'little')
        if caller == ZERO_COPY_CALLER:
            if (count != 0 or source != 0xFFFFFFFF or table != source or entries != 0
                    or cell != destination or scratch != 0 or mode != 0):
                self._fail('zero-copy native record/frame ownership')
            self._table_allocation(destination, 4, record, sp)
            return
        if table & 3 or table in (0xFFFFFFFF, 0xFFFFFFF0):
            self._fail('table-copy native table pointer')
        if caller == INSERT_COPY_CALLER:
            required = 4*(entries+1)
            capacity = self._table_allocation(table, required, record, sp)
            old_capacities = [0] + [int.from_bytes(self.machine.firmware.data[offset:offset+4], 'little')
                                    for offset in range(0xB83E90, 0xB83F00, 4)]
            if (mode != 0 or self.machine.cpu.reg(7) != source
                    or destination != source+4 or not table <= source <= table+4*entries
                    or (source-table) & 3 or count != table+4*entries-source
                    or scratch not in old_capacities
                    or (scratch < required and cell != table)
                    or (scratch >= required and (scratch != capacity or cell != self.machine.cpu.reg(5)))):
                self._fail('table-copy native insertion ownership')
        else:
            self._table_allocation(table, 4*entries, record, sp)
            if (mode != 1 or entries == 0 or scratch != 0
                    or source != destination+4 or not table <= destination < table+4*entries
                    or (destination-table) & 3 or count != table+4*entries-source
                    or cell != self.machine.cpu.reg(5)
                    or self.machine.cpu.reg(5) != self.machine.cpu.reg(6)
                    or self.machine.cpu.reg(5) > 0xFF or self.machine.cpu.reg(7) > 0xFFFF):
                self._fail('table-copy native deletion ownership')

    def _pair_initial_copy(self, destination, source, count, sp):
        """One original empty eight-byte pair-table allocation, not generic zero."""
        # The routine, its literal pool, complete common native caller and its
        # relevant trailing pool retain identity. Native heap publication,
        # allocator wrapper, and low allocate/free are independent evidence.
        for address, size in ((0x03B74C98, 0x74), (0x03B2F8A4, 0x722),
                              (0x03B30084, 0x50), (0x03B7CEF4, 0x40),
                              (0x03B6B07C, 0x10), (0x1B58C, 0x14)):
            self._original(address, size)
        # Callee PUSH is0x18 bytes; its original caller has a0x68-byte frame.
        # Do not let the allocation own either frame, including unused slots.
        self._ram(sp, 0x80, 'pair-table callee/caller frames')
        self._ram(PAIR_OWNER, 0x6C, 'pair-table owner')
        frame = self.machine.read(sp, 0x18)
        owner = self.machine.read(PAIR_OWNER, 0x6C)
        saved_return = int.from_bytes(frame[0x14:0x18], 'little')
        if (self.machine.cpu.reg(4) != PAIR_OWNER or source != 0 or count != 0
                or owner[:4] != bytes(4) or owner[0x68:0x6C] != bytes(4)
                or int.from_bytes(owner[8:12], 'little') != 0x03B83F1C
                or int.from_bytes(frame[:4], 'little') != destination
                or frame[4:8] != bytes(4) or saved_return not in PAIR_CALLER_RETURNS):
            self._fail('pair-table initial zero owner/frame/arguments')
        call = saved_return-5
        original = self._original(call, 4)
        first, second = int.from_bytes(original[:2], 'little'), int.from_bytes(original[2:], 'little')
        displacement = ((first & 0x7FF) << 12) | ((second & 0x7FF) << 1)
        if first & 0x400:
            displacement -= 1 << 23
        if (first & 0xF800 != 0xF000 or second & 0xF800 != 0xF800
                or call+4+displacement != 0x03B74C98):
            self._fail('pair-table original enclosing caller')
        capacity = self._table_allocation(destination, 0x50, PAIR_OWNER, sp)
        if capacity != 84:
            # Only this first observed fitting class is established. Possible
            # larger-class fallback remains diagnostic rather than guessed.
            self._fail('pair-table initial allocation class is unproved')
        if saved_return == PAIR_CALLER_RETURNS[0]:
            offset = self.machine.cpu.reg(7)
            if int.from_bytes(frame[8:12], 'little') != PAIR_OWNER or offset % 0x5C or offset > 0xFFFF*0x5C:
                self._fail('pair-table first caller saved record/index')
            arguments = int.from_bytes(owner[0xC:0x10], 'little')+offset+8
        else:
            offset = int.from_bytes(frame[8:12], 'little')
            if offset % 0x4C or offset > 0xFFFF*0x4C:
                self._fail('pair-table second caller saved record/index')
            arguments = int.from_bytes(self.machine.read(sp+0x58, 4), 'little')+offset+8
        from .machine import COPY_RANGES
        exclusions = [(PAIR_OWNER, PAIR_OWNER+0x6C), (sp, sp+0x80)]
        exclusions += [(start, start+size) for start, _, size in COPY_RANGES]
        if any(destination < end and start < destination+capacity for start, end in exclusions):
            self._fail('pair-table allocation overlaps full owner/caller frames/code')
        self._ram(arguments, 8, 'pair-table original argument record')
        if (arguments < destination+capacity and destination < arguments+8
                or any(arguments < end and start < arguments+8 for start, end in exclusions)):
            self._fail('pair-table original argument record overlaps allocation/owner/frames/code')
        # This is original caller-argument ownership metadata, not a read of the
        # zero-length null source or the newly allocated destination payload.
        expected = (self.machine.cpu.reg(5).to_bytes(4, 'little')
                    + self.machine.cpu.reg(6).to_bytes(4, 'little'))
        if self.machine.read(arguments, 8) != expected:
            self._fail('pair-table original caller argument tuple')

    def prepare(self, address, width):
        machine, cpu = self.machine, self.machine.cpu
        if address not in IMPORTS or not machine.profile.rom_library_hle:
            return None
        self._image()
        target, operation, bridge = IMPORTS[address]
        if (not machine.remapped
                or width != 2 or cpu.cpsr & 0x3F != 0x33 or cpu.reg(15) != address
                or cpu.reg(3) != target):
            self._fail('image, copied-code lifetime, Thumb SVC or target register')
        expected = machine.firmware.data[VENEER_RAW:VENEER_RAW+VENEER_SIZE]
        if machine.read(VENEER_START, VENEER_SIZE) != expected:
            self._fail('copied veneer/literal pool identity')
        original_bridge = self._original(bridge, 16)
        lr, sp = cpu.reg(14), cpu.reg(13)
        if not lr & 1:
            self._fail('only evidenced Thumb BL callers are supported')
        caller = (lr & ~1) - 4
        fixed_fill = operation == 'fill8' and caller in fixed_global_fill.CALLERS
        fixed_copy = operation == 'copy8' and caller == fixed_module_copy.CALLER
        owned_lower = fixed_fill or fixed_copy
        if 0x02EC0000 <= caller < 0x03000000 and not owned_lower:
            self._fail('protected lower import caller lacks a bounded native contract')
        call_bridge = (fixed_global_fill.BRIDGE if fixed_fill else fixed_module_copy.BRIDGE if fixed_copy
                       else bridge)
        if owned_lower:
            self._original(call_bridge, 16)
        call = self._original(caller, 4)
        first, second = int.from_bytes(call[:2], 'little'), int.from_bytes(call[2:], 'little')
        displacement = ((first & 0x7FF) << 12) | ((second & 0x7FF) << 1)
        if first & 0x400:
            displacement -= 1 << 23
        call_target = caller + 4 + displacement
        allowed = (call_bridge,) if owned_lower else (bridge, address - 2)
        from .machine import ROM_BASE, ROM_SIZE
        upper_bridge = (not owned_lower
                        and ROM_BASE <= caller < caller + 4 <= ROM_BASE + ROM_SIZE
                        and call_target in IMPORT_BRIDGES[operation])
        if (first & 0xF800 != 0xF000 or second & 0xF800 != 0xF800
                or call_target not in allowed and not upper_bridge):
            self._fail(f'original caller/return does not call this import at {caller:#x}')
        if (upper_bridge and call_target != bridge
                and self._original(call_target, 16) != original_bridge):
            self._fail('alternate bridge differs from the canonical import ABI')
        if sp & 3:
            self._fail('unaligned native stack')
        self._ram(sp, 4, 'stack')
        destination, source, count = (cpu.reg(n) for n in range(3))
        if fixed_fill:
            fixed_global_fill.validate(self, operation, caller, destination, source, count, sp)
        if fixed_copy:
            fixed_module_copy.validate(self, operation, destination, source, count, sp)
        if not count:
            self._table_copy(operation, caller, destination, source, count, sp)
        size = count * (2 if operation == 'move16' else 1)
        # Even a no-op retains the conservative destination backing/lifetime
        # guard. It never reads or writes that destination byte.
        guarded_size = size or 1
        self._ram(destination, guarded_size, 'destination')
        # Scatter ranges include initialized data as well as instructions.
        # Only two resource-backed data cells have an owned write contract;
        # all other copied backing and the current return frame stay protected.
        from .machine import COPY_RANGES, ROM_BASE, ROM_SIZE
        for span in COPY_RANGES:
            start, _, length = span
            if destination < start+length and start < destination+guarded_size:
                if span != copied_data.COPY_RANGE:
                    self._fail('destination overlaps live copied code/current stack')
                copied_data.validate(self, operation, caller, destination, source, count, sp)
        if destination < sp+4 and sp < destination+guarded_size:
            self._fail('destination overlaps live copied code/current stack')
        if not size:
            pass  # No zero-length source argument is a data transaction.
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
                self._table_copy(operation, caller, destination, source, count, sp)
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
                # _nor was revalidated by prepare immediately above. The
                # paused import can assemble those exact committed bytes in
                # sector spans; it does not widen the virtual bus transaction.
                data = self.nor.read_array_bytes(source, size)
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
                    or record['size'] == 0 and not (record['operation'] == 'copy8' and (
                        record['caller'] == ZERO_COPY_CALLER and record['source'] == 0xFFFFFFFF
                        or record['caller'] == PAIR_ZERO_CALLER and record['source'] == 0
                        or hash_tail.valid_history(record)
                        or task1002_hash_tail.valid_history(record)
                        or directory_prefix.valid_history(record)
                        or record['caller'] == INSERT_COPY_CALLER and record['destination'] == record['source']+4
                        or record['caller'] == DELETE_COPY_CALLER and record['source'] == record['destination']+4))
                    or record['operation'] == 'copy8' and record['size'] > 0
                        and record['destination'] < record['source']+record['size']
                        and record['source'] < record['destination']+record['size']
                        and not (record['size'] % 4 == 0 and (
                            record['caller'] == INSERT_COPY_CALLER and record['destination'] == record['source']+4
                            or record['caller'] == DELETE_COPY_CALLER and record['source'] == record['destination']+4))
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
