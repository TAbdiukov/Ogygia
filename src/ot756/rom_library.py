"""General virtual ABI for three understood, unavailable memory imports.

The imported instructions are absent. Contracts come from original callers;
this is HLE, not a recovered ROM mapping. See rom-library.md for ABI limits.
"""
from collections import deque
from hashlib import sha256

from phoneemu.errors import Trap
from phoneemu.firmware import FirmwareImage
from .firmware import IMAGE_SHA256
from . import copied_data

POLICY = 'ot756-memory-imports-general-abi-v10'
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

    def _mapped(self,address,size,permission,purpose):
        if not any(region.base<=address and address+size<=region.base+region.size
                   and permission in region.permissions for region in self.machine.memory.descriptors):
            self._fail(f'{purpose} mapped permissions')

    def _ram_source(self,address,size):
        from .machine import LOW_RAM_END,MAIN_RAM_END
        if (not any(a<=address<z and address+size<=z for a,z in
                    ((0,LOW_RAM_END),(0x03000000,MAIN_RAM_END)))
                or address+size>1<<32):self._fail('source outside bounded ordinary RAM')
        self._mapped(address,size,'r','source')

    def _return(self,lr):
        pc=lr&~1;size=2 if lr&1 else 4
        if pc<4 or pc%size:self._fail('invalid architectural return alignment')
        self._mapped(pc,size,'x','return')
        from .machine import ROM_BASE,ROM_SIZE
        if ROM_BASE<=pc<ROM_BASE+ROM_SIZE or 0x02EC0000<=pc<0x03000000:
            self._original(pc,size)
        return pc-4

    def prepare(self, address, width):
        machine,cpu=self.machine,self.machine.cpu
        if type(address) is not int or address not in IMPORTS or not machine.profile.rom_library_hle:
            return None
        if (type(self) is not RomLibrary or getattr(machine,'rom_library',None) is not self
                or machine.pending is not None or machine.device_transaction is not None):
            self._fail('foreign owner or unfinished pending/device transaction')
        self._image()
        target,operation,bridge=IMPORTS[address]
        if (machine.remapped is not True or type(width) is not int or width!=2
                or not cpu.cpsr&0x20 or cpu.cpsr&0x1F not in (0x10,0x11,0x12,0x13,0x17,0x1B,0x1F)
                or cpu.reg(15)!=address or cpu.reg(3)!=target):
            self._fail('image, copied-code lifetime, architectural Thumb mode or target register')
        expected=machine.firmware.data[VENEER_RAW:VENEER_RAW+VENEER_SIZE]
        if machine.read(VENEER_START,VENEER_SIZE)!=expected:self._fail('copied veneer/literal pool identity')
        self._original(bridge,16)
        caller=self._return(cpu.reg(14));sp=cpu.reg(13)
        if sp&3 or sp<4:self._fail('unaligned ordinary stack top')
        self._ram(sp-4,4,'stack top')
        from .machine import COPY_RANGES,ROM_BASE,ROM_SIZE
        instructions=tuple(span for span in COPY_RANGES if span!=copied_data.COPY_RANGE)
        if any(sp-4<a+n and a<sp for a,_,n in instructions):self._fail('stack overlaps copied instructions')
        destination,source,count=(cpu.reg(n) for n in range(3))
        size=count*(2 if operation=='move16' else 1)
        if size>=1<<32:self._fail('memory-operation extent overflow')
        if size:
            self._ram(destination,size,'destination')
            if any(destination<a+n and a<destination+size for a,_,n in instructions):
                self._fail('destination overlaps copied instructions')
            # SP may name a caller's ordinary buffer. This virtual leaf uses
            # LR directly and never treats that buffer as a hidden return slot.
            if operation!='fill8':
                from .flash import BASE as NOR_BASE,BANK_SIZE
                if NOR_BASE<=source<NOR_BASE+BANK_SIZE:self._nor(source,size)
                elif ROM_BASE<=source and source+size<=ROM_BASE+ROM_SIZE:
                    self._mapped(source,size,'r','ROM source')
                else:self._ram_source(source,size)
                if operation=='move16' and (destination|source)&1:self._fail('halfword copy alignment')
        # Zero length is a pure ABI return: no source or destination access.
        return dict(cpu=cpu.snapshot(),address=address,operation=operation,destination=destination,
                    source=source,count=count,size=size,caller=caller)

    def apply(self, prepared):
        machine = self.machine
        # Nothing mutates guest state until every context and extent guard passes.
        if (type(prepared) is not dict or set(prepared)!={'cpu','address','operation','destination','source','count','size','caller'}
                or machine.cpu.snapshot() != prepared.get('cpu')):
            self._fail('CPU changed before import completion')
        if self.prepare(prepared['address'], 2) != prepared:
            self._fail('import context changed before completion')
        source, size = prepared['source'], prepared['size']
        from .flash import BASE as NOR_BASE, BANK_SIZE
        if size:
            if prepared['operation'] == 'fill8':
                data = bytes([source & 0xFF]) * size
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
        # Virtual zero status and preserved registers/flags/banked mode are the
        # established import ABI; physical implementation/clobbers are unknown.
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
                    or any(record[name] >= 1 << 32 for name in
                           ('destination', 'source', 'caller', 'return_address', 'count'))
                    or record['return_address']&1 or record['return_address']<4
                    or record['destination']+record['size']>1<<32
                    or record['operation']!='fill8' and record['size'] and record['source']+record['size']>1<<32
                    or record['operation']=='move16' and record['size'] and (record['destination']|record['source'])&1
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
                    coverage='general memory ABI with image/code, mapped-range, transaction and NOR safety guards; imported instructions absent')
