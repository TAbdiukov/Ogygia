"""Bounded original ARMv4T code in protected lower NOR, with bus-owned stores."""
from hashlib import sha256
from itertools import repeat
from operator import is_

from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE

from phoneemu.errors import Trap
from phoneemu.firmware import FirmwareImage
from phoneemu.machine import CoreMachine
from phoneemu.memory import AddressSpace, MemoryRegion
from .firmware import IMAGE_SHA256
from .flash import BASE, BANK_SIZE, SECTOR_COUNT, VOLUME_END, NorFlash, WRITABLE_SECTORS, FACTORY_START, FACTORY_END, FACTORY_SECTOR
from .nor_byte_tail import COPY_BASE, COPY_RAW, COPY_SIZE

POLICY = 'ot756-protected-nor-tail-factory-array-retry-v6'
# Binary-verified bodies/bridges retained as an evidence and observer catalog.
# These intervals do not authorize fetch: the bounded canonical protected tail
# follows original ARM/Thumb CPU state, like the separately mapped upper ROM.
CODE_RANGES = (
    (0x02EC06EC, 0x02EC06F4),
    (0x02EC09D0, 0x02EC0AA2),
    (0x02EC0AA2, 0x02EC0AFC),
    (0x02EC0AFC, 0x02EC0B5A),
    (0x02EC0B70, 0x02EC0BA2),
    (0x02ED1A34, 0x02ED1A38),
    (0x02ED1A44, 0x02ED1A48),
    (0x02ED1A54, 0x02ED1A58),
    (0x02ED1A64, 0x02ED1A68),
    (0x02ED1A74, 0x02ED1A78),
    (0x02ED1A84, 0x02ED1A88),
    (0x02ED1A94, 0x02ED1A98),
    (0x02ED1AA4, 0x02ED1AA8),
    (0x02ED1AB4, 0x02ED1AB8),
    (0x02ED1AC4, 0x02ED1AC8),
    (0x02ED1AD4, 0x02ED1AD8),
    (0x02ED1AE4, 0x02ED1AE8),
    (0x02ED1AF4, 0x02ED1AF8),
    (0x02ED1BAC, 0x02ED1BB0),
    (0x02ED1C4C, 0x02ED1C50),
    (0x02ED1CB4, 0x02ED1CB8),
    (0x02ED1D5C, 0x02ED1D60),
    (0x02ED2198, 0x02ED21D4),
    (0x02ED3190, 0x02ED31BC),
    (0x02ED320C, 0x02ED3232),
    (0x02ED4B1C, 0x02ED4B4A),
    (0x02ED6D28, 0x02ED6D56),
    (0x02ED88F8, 0x02ED8920),
    (0x02EDC8D0, 0x02EDC8FE),
    (0x02EDD17E, 0x02EDD1A2),
    (0x02EE4856, 0x02EE48B4),
    (0x02EE49C8, 0x02EE49D4),
    (0x02EE5226, 0x02EE522C),
    (0x02EE5230, 0x02EE5240),
    (0x02EE6234, 0x02EE6266),
    (0x02EE67DE, 0x02EE680E),
    (0x02EE69D4, 0x02EE6A02),
    (0x02EEB744, 0x02EEB748),
    (0x02EEB754, 0x02EEB758),
    (0x02EEB764, 0x02EEB768),
    (0x02EEB894, 0x02EEB898),
    (0x02EEBCA4, 0x02EEBCA8),
    (0x02EEBCB4, 0x02EEBCB8),
    (0x02EEE994, 0x02EEE9B2),
    (0x02EEE9B2, 0x02EEEA28),
    (0x02EEEA28, 0x02EEEA4C),
    (0x02EEEA4C, 0x02EEEA88),
    (0x02EEEA88, 0x02EEEAF2),
    (0x02EEEB34, 0x02EEEB62),
    (0x02EEEB62, 0x02EEEB88),
    (0x02EEEB88, 0x02EEEBE6),
    (0x02EEF306, 0x02EEF310),
    (0x02EEF310, 0x02EEF350),
    (0x02EEF350, 0x02EEF378),
    (0x02EEF39A, 0x02EEF3BC),
    (0x02EEF3C2, 0x02EEF3EE),
    (0x02EEF484, 0x02EEF4A2),
    (0x02EEF4A2, 0x02EEF534),
    (0x02EEF534, 0x02EEF57E),
    (0x02EEF5B4, 0x02EEF5E8),
    (0x02EEF61A, 0x02EEF65A),
    (0x02EEF65A, 0x02EEF698),
    (0x02EEF76A, 0x02EEF79E),
    (0x02EEFAA8, 0x02EEFACC),
    (0x02EEFADC, 0x02EEFAE8),
    (0x02EEFB3C, 0x02EEFB56),
    (0x02EEFB56, 0x02EEFB6C),
    (0x02EEFB6C, 0x02EEFB86),
    (0x02EEFDEC, 0x02EEFE00),
    (0x02EEFE24, 0x02EEFE46),
    (0x02EF111C, 0x02EF1170),
    (0x02EF2F58, 0x02EF2F6A),
    (0x02EF2F70, 0x02EF2F72),
    (0x02EF2F74, 0x02EF2F76),
    (0x02EF2F78, 0x02EF2F86),
    (0x02EF2F8C, 0x02EF2F8E),
    (0x02EF2FFC, 0x02EF3000),
    (0x02EF300C, 0x02EF3010),
    (0x02EF302C, 0x02EF3030),
    (0x02EF303C, 0x02EF3040),
    (0x02EF304C, 0x02EF3050),
    (0x02EF305C, 0x02EF3060),
    (0x02EF306C, 0x02EF3070),
    (0x02EF307C, 0x02EF3080),
    (0x02EF308C, 0x02EF3090),
    (0x02EF309C, 0x02EF30A0),
    (0x02EF33EC, 0x02EF33F0),
    (0x02EF33F0, 0x02EF33F2),
    (0x02EF33F4, 0x02EF33F6),
)
# Each bridge has Thumb BX PC/NOP, these two ARM instructions, then data.
ARM_CODE_RANGES = (
    (0x02ED1A38, 0x02ED1A40),
    (0x02ED1A48, 0x02ED1A50),
    (0x02ED1A58, 0x02ED1A60),
    (0x02ED1A68, 0x02ED1A70),
    (0x02ED1A78, 0x02ED1A80),
    (0x02ED1A88, 0x02ED1A90),
    (0x02ED1A98, 0x02ED1AA0),
    (0x02ED1AA8, 0x02ED1AB0),
    (0x02ED1AB8, 0x02ED1AC0),
    (0x02ED1AC8, 0x02ED1AD0),
    (0x02ED1AD8, 0x02ED1AE0),
    (0x02ED1AE8, 0x02ED1AF0),
    (0x02ED1AF8, 0x02ED1B00),
    (0x02ED1BB0, 0x02ED1BB8),
    (0x02ED1C50, 0x02ED1C58),
    (0x02ED1CB8, 0x02ED1CC0),
    (0x02ED1D60, 0x02ED1D68),
    (0x02EEB748, 0x02EEB750),
    (0x02EEB758, 0x02EEB760),
    (0x02EEB768, 0x02EEB770),
    (0x02EEB898, 0x02EEB8A0),
    (0x02EEBCA8, 0x02EEBCB0),
    (0x02EEBCB8, 0x02EEBCC0),
    (0x02EF3000, 0x02EF3008),
    (0x02EF3010, 0x02EF3018),
    (0x02EF3030, 0x02EF3038),
    (0x02EF3040, 0x02EF3048),
    (0x02EF3050, 0x02EF3058),
    (0x02EF3060, 0x02EF3068),
    (0x02EF3070, 0x02EF3078),
    (0x02EF3080, 0x02EF3088),
    (0x02EF3090, 0x02EF3098),
    (0x02EF30A0, 0x02EF30A8),
)
EXEC_BASE, EXEC_END = VOLUME_END, BASE + BANK_SIZE
EXEC_SIZE = EXEC_END - EXEC_BASE
NAME = 'OT756 protected NOR execute/command view'
PAGE_SIZE = 0x1000
_MACHINE_READ, _MEMORY_READ = CoreMachine.read, AddressSpace.read
_STATUS_SUCCESSORS = {0x3C6D4: 0x3C6D2, 0x3C70A: 0x3C708}
# First bit-7 status read in the copied FT17 writer.
FAST_NOR_POLL = 0x3C708
# A compatibility/evidence catalog, never a hook or per-instruction scan.
PAGES = tuple(range(EXEC_BASE, EXEC_END, PAGE_SIZE))
MODES = frozenset((0x10, 0x11, 0x12, 0x13, 0x17, 0x1B, 0x1F))
SECTOR_INDICES = WRITABLE_SECTORS


class FlashExecute:
    """Host-only fixed mappings/hooks; NorFlash retains all guest bus state."""
    def __init__(self, machine):
        self.machine = machine
        self.firmware = None
        self.hooks = []
        self._fast_nor_hook = None
        self._pending = []
        self._pending_reads_only = False  # Host-only shadow origin; never write/retry authority.
        self._ram_pending = {}
        self._canonical = None
        self._factory_bytes = None  # Validated immutable committed-sector object only.
        self._crossing = []
        self._retry = None
        self._callback_depth = 0
        from .nor_poll_yield import BusyPollWitness
        self._poll_witness = BusyPollWitness(machine.memory._compare_bytes)
        self._cpu_run = machine.cpu.run
        self._memory_read = machine.cpu.memory_read
        self._mapped_flash = machine.flash
        machine.flash_execute = self
        self._image()
        # Independently pinned rollback bytes survive rejected live-owner changes.
        self._canonical = machine.flash._baseline
        self._rollback_array = bytearray(machine.flash.protected_backing_bytes(EXEC_BASE, EXEC_SIZE))
        machine.flash._commit_owner = self
        machine.flash._commit_observer = self._committed
        self._restore_gate = machine.cpu.native_hooks.pending_code_hook(machine.uc,
            lambda *args: machine.flash_execute._before_instruction(*args))
        self.hooks.append(self._restore_gate.hook)
        # Observe overlaps before any ordinary MMIO hook can stop a crossing
        # store whose final bytes may still land in a backed execute page.
        self.hooks.append(machine.uc.hook_add(UC_HOOK_MEM_WRITE,
            lambda *args: machine.flash_execute._write(*args), begin=BASE, end=BASE+BANK_SIZE-1))
        machine.map_device(BASE, EXEC_BASE-BASE, machine.flash, 'OT756 lower status-register NOR')
        # Stores still issue NOR commands and must be repaired before another
        # guest instruction; backend write permission does not make this RAM.
        machine.memory.map(MemoryRegion(EXEC_BASE, EXEC_SIZE, NAME, 'rwx'))
        machine.memory.write_code(EXEC_BASE, self._rollback_array)
        self.hooks.append(machine.uc.hook_add(UC_HOOK_MEM_READ,
            lambda *args: machine.flash_execute._read(*args), begin=EXEC_BASE, end=EXEC_END-1))
        self.hooks.append(machine.uc.hook_add(UC_HOOK_CODE,
            lambda *args: machine.flash_execute._fetch(*args), begin=EXEC_BASE, end=EXEC_END-1))
        # Cover public direct cpu.run as well as the model run loop. Fresh
        # replacement-machine hooks dispatch through the current host view.
        machine.cpu.run = lambda count: machine.flash_execute.run_cpu(count)
        machine.cpu.memory_read = lambda address, width: machine.flash_execute.corrected_read(address, width)

    @property
    def flash(self):
        return self.machine.flash

    def set_fast_nor(self, enabled):
        if enabled and self._fast_nor_hook is None:
            self._fast_nor_hook = self.machine.uc.hook_add(
                UC_HOOK_CODE, self._fast_nor, begin=FAST_NOR_POLL, end=FAST_NOR_POLL)
        elif not enabled and self._fast_nor_hook is not None:
            self.machine.uc.hook_del(self._fast_nor_hook)
            self._fast_nor_hook = None

    def _fast_nor(self, uc, address, width, data):
        self.complete_at_fast_nor_poll(address, width)

    def complete_at_fast_nor_poll(self, address, width):
        """Expose ready at the original poll, using the normal durable commit."""
        machine, flash = self.machine, self.flash
        operation = flash.pending
        if (address != FAST_NOR_POLL or width != 2 or machine.pending is not None
                or machine.device_transaction is not None
                or operation is None or operation['suspended'] or operation['remaining'] <= 0
                or flash.mode != 'status' or flash.status != 0 or flash.phase is not None
                or operation['address'] != flash.status_address
                or machine.cpu.reg(5) != flash.status_address
                or machine.read(COPY_BASE, COPY_SIZE) != machine.firmware.data[COPY_RAW:COPY_RAW + COPY_SIZE]):
            return None
        flash._validate_commit_owner()
        flash._complete_operation(operation)
        return operation['kind']

    @staticmethod
    def handles(address):
        return type(address) is int and EXEC_BASE <= address < EXEC_END

    def _fail(self, reason):
        raise Trap(f'OT756 protected NOR execution: {reason}; {self.machine.context()}')

    def _stop(self, error):
        if self.machine.pending is None:
            self.machine.pending = ('trap', str(error))
        self.machine.uc.emu_stop()

    def _image(self):
        flash = self.flash
        image = self.machine.firmware
        data, raw = getattr(image, 'data', None), getattr(image, 'file_data', None)
        baseline = getattr(flash, '_baseline', None)
        immutable = type(image) is FirmwareImage and type(data) is bytes and type(raw) is bytes and data is raw
        if self._canonical is not None and baseline is not self._canonical:
            self._fail('canonical protected rollback backing identity changed')
        cached = self.firmware
        if cached is not None and (type(cached) is not tuple or len(cached) != 6
                or image is not cached[0] or data is not cached[1] or raw is not cached[2]
                or flash is not cached[3] or baseline is not cached[4] or immutable is not cached[5]):
            self._fail('image/physical NOR backing identity changed')
        if cached is None or not immutable:
            if (type(data) not in (bytes, bytearray) or type(raw) not in (bytes, bytearray)
                    or type(image) is FirmwareImage and type(data) is bytes and type(raw) is bytes and data is not raw
                    or sha256(raw).hexdigest() != IMAGE_SHA256 or data is not raw and data != raw
                    or not immutable and getattr(image, 'sha256', None) != IMAGE_SHA256
                    or type(flash) is not NorFlash or type(baseline) is not bytes
                    or baseline != raw[:BANK_SIZE] or flash.firmware_sha256 != IMAGE_SHA256):
                self._fail('unsupported actual image/protected lower-bank identity')
            self.firmware = (image, data, raw, flash, baseline, immutable)
        if (getattr(self.machine, 'flash_execute', None) is not self or type(flash) is not NorFlash
                or flash is not self._mapped_flash
                or type(flash.sectors) is not dict
                or flash.sectors and (
                    not all(map(is_, map(type, flash.sectors), repeat(int)))
                    or not flash.sectors.keys() <= SECTOR_INDICES)):
            self._fail('foreign execute view or protected sector delta')
        factory=flash.sectors.get(FACTORY_SECTOR)
        if factory is not self._factory_bytes:
            if factory is not None and not flash.valid_sector(FACTORY_SECTOR,factory):
                self._fail('committed factory delta changes protected bytes')
            self._factory_bytes=factory
        callback=flash._commit_observer
        # During construction _image precedes attachment of this host observer.
        if self._canonical is not None and (flash._commit_owner is not self
                or getattr(callback,'__self__',None)is not self
                or getattr(callback,'__func__',None)is not FlashExecute._committed):
            self._fail('committed ARRAY projection owner changed')

    def _committed(self,flash,address,width):
        """Publish only actual completed factory bytes to the backed ARRAY view."""
        if flash is not self._mapped_flash or flash is not self.machine.flash:
            self._fail('foreign NOR commit observer owner')
        self._image()
        start,end=max(address,FACTORY_START),min(address+width,FACTORY_END)
        if start>=end:return
        data=flash.protected_backing_bytes(start,end-start)
        self._rollback_array[start-EXEC_BASE:end-EXEC_BASE]=data
        self.machine.memory.write_code(start,data)

    def refresh_committed(self):
        """Rebind a reset/import's committed factory data, without CPU work."""
        self.assert_clean()
        self._image()
        data=self.flash.protected_backing_bytes(FACTORY_START,FACTORY_END-FACTORY_START)
        self._rollback_array[FACTORY_START-EXEC_BASE:FACTORY_END-EXEC_BASE]=data
        self.machine.memory.write_code(FACTORY_START,data)

    def _page_bytes(self, page):
        return self.flash.protected_backing_bytes(page,PAGE_SIZE)

    def _idle(self):
        self._image()
        if self.machine.device_transaction is not None:
            self._fail('unfinished architectural MMIO transaction')
        if self.flash.mode != 'array' or self.flash.phase is not None or self.flash.pending is not None:
            self._fail('fetch/data load requires idle ARRAY; status/busy/command phase remains bus-owned')

    def _extent(self, address, width):
        if (type(address) is not int or type(width) is not int or width not in (1, 2, 4)
                or address % width or address < EXEC_BASE or address+width > EXEC_END):
            self._fail(f'invalid protected-tail extent address={address!r} width={width!r}')

    def _read_value(self, address, width):
        self._extent(address, width)
        self._image()
        if self.machine.device_transaction is not None:
            self._fail('unfinished architectural MMIO transaction')
        if self.flash.phase is not None:
            self._fail('data load precedes completion of the NOR command phase')
        if self._pending or self._ram_pending:
            self._fail('data load precedes committed-byte restoration')
        # NorFlash owns status width/address and protection errors. Executable
        # backing is an ARRAY projection, not permission to bypass that bus.
        return self.flash.read(address, width)

    def _read(self, uc, access, address, width, value, data):
        if self.machine.cpu.suppress_mmio_read:
            return
        try:
            expected = self._read_value(address, width)
            if self.flash.mode == 'status':
                if not self._pending:
                    self._pending_reads_only = True
                self._pending.append((address, width))
                self._restore_gate.arm()
                self.machine.memory.write_code(address, expected.to_bytes(width, 'little'))
            elif int.from_bytes(uc.mem_read(address, width), 'little') != expected:
                self._fail('protected data backing differs from committed ARRAY')
            self.machine.board._record('nor_read', address, width)
        except Trap as error:
            self._stop(error)

    def corrected_read(self, address, width):
        if not self.handles(address):
            return self._memory_read(address, width)
        return self._read_value(address, width).to_bytes(width, 'little')

    def _snapshot_ram(self, uc, address, end):
        # A rejected tail-to-RAM store can still commit both sides after stop.
        # Capture only ordinary writable backing, never MMIO or a NOR alias.
        for region in self.machine.memory.descriptors:
            start, stop = max(address, EXEC_END, region.base), min(end, region.base+region.size)
            if start >= stop or 'w' not in region.permissions:
                continue
            original = bytes(uc.mem_read(start, stop-start))
            for offset, byte in enumerate(original):
                # Multiple callbacks must not replace the pre-store snapshot
                # with bytes that an uncancellable store has already changed.
                self._ram_pending.setdefault(start+offset, byte)

    def _write(self, uc, access, address, width, value, data):
        end = address + width
        start, stop = max(EXEC_BASE, address), min(EXEC_END, end)
        if start >= stop:
            return
        self._callback_depth += 1
        try:
            # Queue before dispatch: even emu_stop/rejected writes can still
            # enter backend backing. Original bus width is delivered once.
            self._pending_reads_only = False
            self._pending.append((start, stop-start))
            self._restore_gate.arm()
            if address < EXEC_BASE or end > EXEC_END:
                self._snapshot_ram(uc, address, end)
                self._crossing.append((address, end))
                self._fail(f'architectural NOR store crosses protected-tail boundary at {address:#x} width={width}')
            self._image()
            if self.machine.device_transaction is not None:
                self._fail('unfinished architectural MMIO transaction')
            self._extent(address, width)
            self.machine.device_write(self.flash, address, width, value)
        except Trap as error:
            self._stop(error)
        finally:
            self._callback_depth -= 1

    def _fetch(self, uc, address, width, data):
        if self.machine.pending is not None:
            return
        try:
            self._idle()
            # Success admission consumes only CPSR; diagnostic PC/LR/SP
            # remain read lazily by _fail on an actual failure.
            cpsr = self.machine.cpu.cpsr
            if cpsr & 0x20:
                valid_width_alignment = width in (2, 4) and not address & 1
            else:
                valid_width_alignment = width == 4 and not address & 3
            if (cpsr & 0x1F not in MODES or not valid_width_alignment
                    or address < EXEC_BASE or address+width > EXEC_END):
                self._fail(f'invalid original code/state/width at {address:#x} width={width}')
            if self._pending or self._ram_pending or self._retry is not None:
                self._fail('fetch precedes restoration/retry retirement')
            original = self._canonical[address-BASE:address-BASE+width]
            if bytes(uc.mem_read(address, width)) != original:
                self._fail('original protected instruction bytes changed')
        except Trap as error:
            self._stop(error)

    def restore(self):
        """Repair after every CPU call, including rejected stores and errors."""
        self._pending_reads_only = False
        self._restore_gate.disarm()
        try:
            while self._pending:
                address, width = self._pending[0]
                # The rejected store may have changed the live flash owner.
                # Restore the validated ARRAY projection, including immutable
                # factory overlays, without consulting that rejected owner.
                offset = address - EXEC_BASE
                if not EXEC_BASE <= address < address + width <= EXEC_END:
                    self._fail('rollback extent escaped the protected view')
                original = self._rollback_array[offset:offset + width]
                if len(original) != width:
                    self._fail('pinned rollback ARRAY extent changed')
                self.machine.memory.write_code(address, original)
                self._pending.pop(0)
            while self._ram_pending:
                address = min(self._ram_pending)
                end = address+1
                while end in self._ram_pending:
                    end += 1
                original = bytes(self._ram_pending[position] for position in range(address, end))
                self.machine.memory.write_code(address, original)
                for position in range(address, end):
                    del self._ram_pending[position]
        except Exception:
            self._restore_gate.arm()
            raise

    def _continue_status_read(self, address, width):
        """A busy data shadow disjoint from the original copied RAM instruction.

        Every original instruction and MMIO service write still executes. Only
        the redundant backend stop/retry after this one retired load is removed.
        """
        m = self.machine
        if (getattr(self, '_pending_reads_only', False) is not True
                or address not in _STATUS_SUCCESSORS or width != 2
                or m.profile.virtual_epoch_policy != 'instruction-budget'
                or m.pending is not None or m.device_transaction is not None
                or self._ram_pending or self._crossing or self._retry is not None
                or self._callback_depth or m.last_instruction != (_STATUS_SUCCESSORS[address], 2)
                or len(self._pending) != 1):
            return False
        read, memory_read = m.read, m.memory.read
        if (getattr(read, '__self__', None) is not m
                or getattr(read, '__func__', None) is not _MACHINE_READ
                or type(m.memory) is not AddressSpace
                or getattr(memory_read, '__self__', None) is not m.memory
                or getattr(memory_read, '__func__', None) is not _MEMORY_READ):
            return False
        shadow, size = self._pending[0]
        flash, cpu = self.flash, m.cpu
        if type(flash) is not NorFlash:
            return False
        pending = flash.pending
        if (size != 2 or not FACTORY_START <= shadow < shadow+size <= FACTORY_END
                or cpu.reg(15) != address or cpu.cpsr & 0x3F != 0x33
                or cpu.reg(0) != 0 or cpu.reg(5) != shadow
                or flash.mode != 'status' or flash.status != 0 or flash.status_address != shadow
                or flash.phase is not None or flash.phase_address is not None
                or type(pending) is not dict
                or pending.get('kind') not in ('program', 'erase')
                or pending.get('address') != shadow or pending.get('suspended') is not False
                or type(pending.get('remaining')) is not int or pending['remaining'] <= 0
                or shadow // PAGE_SIZE <= address // PAGE_SIZE <= (shadow+size-1) // PAGE_SIZE):
            return False
        # The complete copied body resides in ordinary low RAM, on a page
        # disjoint from every restored factory byte. Prove live bytes each time.
        if (not any(region.base <= COPY_BASE < COPY_BASE+COPY_SIZE <= region.base+region.size
                    and 'x' in region.permissions and 'w' in region.permissions
                    for region in m.memory.descriptors)
                or m.read(COPY_BASE, COPY_SIZE) != m.firmware.data[COPY_RAW:COPY_RAW+COPY_SIZE]):
            return False
        try:
            self._image()
        except Trap:
            return False  # Preserve the existing rollback/retry path for foreign owners.
        return True

    def _before_instruction(self, uc, address, width, data):
        if not self._pending and not self._ram_pending:
            return
        continued = self._continue_status_read(address, width)
        before = self.machine.cpu.snapshot()
        self.restore()
        self._finish_crossing()
        if self.machine.cpu.snapshot() != before:
            self._fail('committed-byte restoration changed CPU state')
        if continued:
            return
        if self.machine.pending is None:
            self._retry = before
            self.machine.pending = ('nor_execute_retry', None)
        uc.emu_stop()

    def resume_retry(self):
        if self._retry is None:
            self._fail('retry has no captured original instruction')
        if self.machine.cpu.snapshot() != self._retry:
            self._fail('retry changed original instruction/register state')
        if self.machine.pending is not None and self.machine.pending[0] != 'nor_execute_retry':
            self._fail('retry cannot replace another pending diagnostic/stop')
        self._retry = None
        if self.machine.pending and self.machine.pending[0] == 'nor_execute_retry':
            self.machine.pending = None

    def run_cpu(self, count):
        self._poll_witness.clear()
        try:
            self.restore()
            self._finish_crossing()
            if self._retry is not None:
                self.resume_retry()
            try:
                return self._cpu_run(count)
            finally:
                try:
                    self.restore()
                finally:
                    self._finish_crossing()
        finally:
            self._poll_witness.clear()

    def _finish_crossing(self):
        self._crossing = []

    def suppress_crossing(self, device, address, width, *, fragment=False):
        """Discard only the rejected store's callbacks, never an older lease."""
        return device is self._mapped_flash and any(
            start <= address and address+width <= end if fragment else address == start and address+width == end
            for start, end in self._crossing)

    def assert_clean(self):
        if self._pending or self._ram_pending or self._crossing or self._retry is not None or self._callback_depth:
            raise ValueError('OT756 protected NOR view has an unfinished repair/retry transaction')

    def validate_state(self):
        self.assert_clean()
        self.firmware = None
        try:
            self._image()
        except Trap as error:
            raise ValueError('Invalid OT756 protected NOR identity/ownership') from error
        regions = [region for region in self.machine.memory.descriptors
                   if region.base < EXEC_END and EXEC_BASE < region.base+region.size]
        expected = MemoryRegion(EXEC_BASE, EXEC_SIZE, NAME, 'rwx')
        if (len(regions) != 1 or regions[0].snapshot() != expected.snapshot()
                or self.machine.read(EXEC_BASE, EXEC_SIZE) != self.flash.protected_backing_bytes(EXEC_BASE,EXEC_SIZE)):
            raise ValueError('OT756 protected NOR execute view bytes/mapping were modified')
        # Only after validating every saved byte may host rollback storage join
        # the restored committed generation. Never repair a malformed archive.
        self.refresh_committed()

    def summary(self):
        return dict(policy=POLICY, exec_base=EXEC_BASE, exec_end=EXEC_END, exec_size=EXEC_SIZE,
                    mapping='one contiguous protected NOR execute/command view',
                    code_ranges=[list(span) for span in CODE_RANGES],
                    arm_code_ranges=[list(span) for span in ARM_CODE_RANGES], pages=list(PAGES),
                    catalog_role='binary evidence/observer catalog, not execution permissions',
                    queued_repairs=len(self._pending), queued_ram_repairs=len(self._ram_pending),
                    retry_pending=self._retry is not None,
                    coverage='original ARM/Thumb bytes in bounded protected tail and idle ARRAY; '
                             'backend command writes are not RAM; adjacent RAM is repaired after rejected crossings')
