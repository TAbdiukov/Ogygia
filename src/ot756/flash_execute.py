"""Bounded original Thumb code in protected lower NOR, with bus-owned stores."""
from hashlib import sha256

from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE

from phoneemu.errors import Trap
from phoneemu.firmware import FirmwareImage
from phoneemu.memory import MemoryRegion
from .firmware import IMAGE_SHA256
from .flash import BASE, BANK_SIZE, SECTOR_COUNT, VOLUME_END, NorFlash

POLICY = 'ot756-protected-nor-thumb-idle-array-retry-v1'
CODE_RANGES = ((0x02EEEB34, 0x02EEEB62), (0x02EEFAA8, 0x02EEFACC),
               (0x02EF111C, 0x02EF1170), (0x02EF2F58, 0x02EF2F6A),
               (0x02EF2F70, 0x02EF2F72), (0x02EF2F74, 0x02EF2F76),
               (0x02EF2F78, 0x02EF2F86), (0x02EF2F8C, 0x02EF2F8E))
PAGES = (0x02EEE000, 0x02EEF000, 0x02EF1000, 0x02EF2000)
PAGE_SIZE = 0x1000


class FlashExecute:
    """Host-only fixed mappings/hooks; NorFlash retains all guest bus state."""
    def __init__(self, machine):
        self.machine = machine
        self.firmware = None
        self.hooks = []
        self._pending = []
        self._crossing = []
        self._retry = None
        self._callback_depth = 0
        self._cpu_run = machine.cpu.run
        self._memory_read = machine.cpu.memory_read
        self._mapped_flash = machine.flash
        machine.flash_execute = self
        self._image()
        self._restore_gate = machine.cpu.native_hooks.pending_code_hook(machine.uc,
            lambda *args: machine.flash_execute._before_instruction(*args))
        self.hooks.append(self._restore_gate.hook)
        # Observe overlaps before any ordinary MMIO hook can stop a crossing
        # store whose final bytes may still land in a backed execute page.
        self.hooks.append(machine.uc.hook_add(UC_HOOK_MEM_WRITE,
            lambda *args: machine.flash_execute._write(*args), begin=BASE, end=BASE+BANK_SIZE-1))
        position = BASE
        for page in PAGES:
            if position < page:
                machine.map_device(position, page-position, machine.flash, 'OT756 lower status-register NOR')
            # Backend writes are command transactions, repaired before any next
            # instruction; this is not a guest-writable RAM allocation.
            machine.memory.map(MemoryRegion(page, PAGE_SIZE, 'OT756 protected NOR execute/command view', 'rwx'))
            machine.memory.write_code(page, self._page_bytes(page))
            position = page + PAGE_SIZE
        if position < BASE + BANK_SIZE:
            machine.map_device(position, BASE+BANK_SIZE-position, machine.flash, 'OT756 lower status-register NOR')
        for page in PAGES:
            self.hooks.append(machine.uc.hook_add(UC_HOOK_MEM_READ,
                lambda *args: machine.flash_execute._read(*args), begin=page, end=page+PAGE_SIZE-1))
            self.hooks.append(machine.uc.hook_add(UC_HOOK_CODE,
                lambda *args: machine.flash_execute._fetch(*args), begin=page, end=page+PAGE_SIZE-1))
        # Cover public direct cpu.run as well as the model run loop. Fresh
        # replacement-machine hooks dispatch through the current host view.
        machine.cpu.run = lambda count: machine.flash_execute.run_cpu(count)
        machine.cpu.memory_read = lambda address, width: machine.flash_execute.corrected_read(address, width)

    @property
    def flash(self):
        return self.machine.flash

    @staticmethod
    def handles(address):
        return any(page <= address < page+PAGE_SIZE for page in PAGES)

    def _fail(self, reason):
        raise Trap(f'OT756 protected NOR execution: {reason}; {self.machine.context()}')

    def _stop(self, error):
        if self.machine.pending is None:
            self.machine.pending = ('trap', str(error))
        self.machine.uc.emu_stop()

    def _image(self):
        image = self.machine.firmware
        data, raw = getattr(image, 'data', None), getattr(image, 'file_data', None)
        baseline = getattr(self.flash, '_baseline', None)
        immutable = type(image) is FirmwareImage and type(data) is bytes and type(raw) is bytes and data is raw
        current = (image, data, raw, self.flash, baseline, immutable)
        cached = self.firmware
        if cached is not None and (type(cached) is not tuple or len(cached) != 6
                or any(current[i] is not cached[i] for i in range(5)) or immutable is not cached[5]):
            self._fail('image/physical NOR backing identity changed')
        if cached is None or not immutable:
            if (type(data) not in (bytes, bytearray) or type(raw) not in (bytes, bytearray)
                    or type(image) is FirmwareImage and type(data) is bytes and type(raw) is bytes and data is not raw
                    or sha256(raw).hexdigest() != IMAGE_SHA256 or data is not raw and data != raw
                    or not immutable and getattr(image, 'sha256', None) != IMAGE_SHA256
                    or type(self.flash) is not NorFlash or type(baseline) is not bytes
                    or baseline != raw[:BANK_SIZE] or self.flash.firmware_sha256 != IMAGE_SHA256):
                self._fail('unsupported actual image/protected lower-bank identity')
            self.firmware = current
        if (getattr(self.machine, 'flash_execute', None) is not self or type(self.flash) is not NorFlash
                or self.flash is not self._mapped_flash
                or type(self.flash.sectors) is not dict
                or any(type(index) is not int or not 0 <= index < SECTOR_COUNT for index in self.flash.sectors)):
            self._fail('foreign execute view or protected sector delta')

    def _page_bytes(self, page):
        return self.flash._baseline[page-BASE:page-BASE+PAGE_SIZE]

    def _idle(self):
        self._image()
        if self.machine.device_transaction is not None:
            self._fail('unfinished architectural MMIO transaction')
        if self.flash.mode != 'array' or self.flash.phase is not None or self.flash.pending is not None:
            self._fail('fetch/data load requires idle ARRAY; status/busy/command phase remains bus-owned')

    def _extent(self, address, width):
        self.flash._extent(address, width)
        if not any(page <= address and address+width <= page+PAGE_SIZE for page in PAGES):
            self._fail('access crosses its protected execute page')

    def _read_value(self, address, width):
        self._extent(address, width)
        self._idle()
        if self._pending:
            self._fail('data load precedes committed-byte restoration')
        return self.flash.read(address, width)

    def _read(self, uc, access, address, width, value, data):
        if self.machine.cpu.suppress_mmio_read:
            return
        try:
            expected = self._read_value(address, width)
            if int.from_bytes(uc.mem_read(address, width), 'little') != expected:
                self._fail('protected data backing differs from committed ARRAY')
            self.machine.board._record('nor_read', address, width)
        except Trap as error:
            self._stop(error)

    def corrected_read(self, address, width):
        if not self.handles(address):
            return self._memory_read(address, width)
        return self._read_value(address, width).to_bytes(width, 'little')

    def _write(self, uc, access, address, width, value, data):
        overlaps = [(max(page, address), min(page+PAGE_SIZE, address+width)) for page in PAGES
                    if address < page+PAGE_SIZE and page < address+width]
        if not overlaps:
            return
        self._callback_depth += 1
        try:
            # Queue before dispatch: even emu_stop/rejected writes can still
            # enter backend backing. Original bus width is delivered once.
            self._pending.extend((start, end-start) for start, end in overlaps)
            self._restore_gate.arm()
            if not any(page <= address and address+width <= page+PAGE_SIZE for page in PAGES):
                self._crossing.append((address, address+width))
                self._fail(f'architectural NOR store crosses MMIO/execute page at {address:#x} width={width}')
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
            c = self.machine.context()
            if (c['state'] != 'Thumb' or c['mode'] != 0x13 or width not in (2, 4) or address & 1
                    or not any(start <= address and address+width <= end for start, end in CODE_RANGES)):
                self._fail(f'unverified code/state/width at {address:#x} width={width}')
            if self._pending or self._retry is not None:
                self._fail('fetch precedes restoration/retry retirement')
            for start, end in CODE_RANGES:
                if self.machine.read(start, end-start) != self.flash._baseline[start-BASE:end-BASE]:
                    self._fail('original protected instruction bytes changed')
        except Trap as error:
            self._stop(error)

    def restore(self):
        """Repair after every CPU call, including commands ending in an error."""
        self._restore_gate.disarm()
        try:
            while self._pending:
                address, width = self._pending[0]
                self.machine.memory.write_code(address, self.flash._baseline[address-BASE:address-BASE+width])
                self._pending.pop(0)
        except Exception:
            self._restore_gate.arm()
            raise

    def _before_instruction(self, uc, address, width, data):
        if not self._pending:
            return
        before = self.machine.cpu.snapshot()
        self.restore()
        self._finish_crossing()
        if self.machine.cpu.snapshot() != before:
            self._fail('committed-byte restoration changed CPU state')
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

    def _finish_crossing(self):
        self._crossing = []

    def suppress_crossing(self, device, address, width, *, fragment=False):
        """Discard only the rejected store's callbacks, never an older lease."""
        return device is self._mapped_flash and any(
            start <= address and address+width <= end if fragment else address == start and address+width == end
            for start, end in self._crossing)

    def assert_clean(self):
        if self._pending or self._crossing or self._retry is not None or self._callback_depth:
            raise ValueError('OT756 protected NOR view has an unfinished repair/retry transaction')

    def validate_state(self):
        self.assert_clean()
        self.firmware = None
        try:
            self._image()
        except Trap as error:
            raise ValueError('Invalid OT756 protected NOR identity/ownership') from error
        for page in PAGES:
            if (page < VOLUME_END or self.machine.read(page, PAGE_SIZE) != self._page_bytes(page)
                    or not any(r.base == page and r.size == PAGE_SIZE and r.permissions == 'rwx'
                               and r.name == 'OT756 protected NOR execute/command view'
                               for r in self.machine.memory.descriptors)):
                raise ValueError('OT756 protected NOR execute view bytes/mapping were modified')

    def summary(self):
        return dict(policy=POLICY, code_ranges=[list(span) for span in CODE_RANGES], pages=list(PAGES),
                    queued_repairs=len(self._pending), retry_pending=self._retry is not None,
                    coverage='original protected Thumb/SVC instructions in idle ARRAY; backend command writes are not RAM')
