"""Original-instruction OT-715 boot on the vendor-neutral ARM core."""
from pathlib import Path
import struct
from unicorn import UC_HOOK_CODE, UC_HOOK_BLOCK, UC_MEM_WRITE_PROT, UcError
from phoneemu.cpu import CPUModel, ResetState
from phoneemu.machine import CoreMachine
from phoneemu.memory import MemoryRegion
from phoneemu.errors import Trap
from .hardware import IMAGE_BASE, VECTOR_OFFSET, CODE_ALIAS, VECTOR_TARGETS, BOOT_ENTRIES
from .devices import Devices
from .interrupts import InterruptController
from .timers import Timers
from .serial import SerialFIFO
from .input import Keypad
from .display import OT715Display
from .system import SystemControl
from .profile import OT715Profile
from .resources import inspect_directory
from .flash import NorFlash
from .flash_bus import FlashBus


class OT715Machine(CoreMachine):
    def __init__(self, firmware, *, trace=None, stop_at=None, native_hooks='auto',
                 output_dir=None, profile=None, nvram=None, fresh_nvram=False,
                 read_only_nvram=False):
        self.profile = profile or OT715Profile()
        super().__init__(CPUModel('TI925T'), reset_state=ResetState(cpsr=0xD3,
                         registers=(None,) * 15 + (0,)), trace=trace,
                         stop_at=stop_at, native_hooks=native_hooks)
        self.time = 0
        self.cpu.enable_exception_vectors()
        self.low_boot_alias = True
        self.remaps = 0
        self.tasks = []
        self._observed_task_entries = set()
        self._last_task = None
        self.load_image(firmware, format='raw', base=IMAGE_BASE)
        if nvram is not None and Path(nvram).resolve() == Path(firmware).resolve():
            raise ValueError('OT715 NVRAM state must not replace the firmware input')
        data = self.firmware.data
        self.resource_directory = inspect_directory(data)
        if len(data) < VECTOR_OFFSET + 0x1000 or len(data) > 0x600000:
            raise ValueError('OT715 image must include vectors at file+0x200000 and fit the initial 6 MiB map')
        if struct.unpack_from('<8I', data, VECTOR_OFFSET) != (0xE59FF018,) * 8:
            raise ValueError('OT715 raw image has no expected ARM vector table at file+0x200000')
        if struct.unpack_from('<8I', data, VECTOR_OFFSET + 32) != VECTOR_TARGETS:
            raise ValueError('OT715 raw image has an unsupported vector literal table')
        self.memory.map_shared(MemoryRegion(IMAGE_BASE, VECTOR_OFFSET, 'OT715 initialized RAM', 'rwx'))
        self.memory.write(IMAGE_BASE, data[:VECTOR_OFFSET])
        # Resource links at file+1fc014 use physical 03bfc014 -> 03bf0014.
        # This is NOR array storage, distinct from the mutable 030xxxxx RAM.
        self.memory.map_shared(MemoryRegion(0x03A00000, VECTOR_OFFSET,
                                           'OT715 physical flash resources', 'rwx'))
        self.memory.write(0x03A00000, data[:VECTOR_OFFSET])
        self.memory.map_shared(MemoryRegion(IMAGE_BASE + VECTOR_OFFSET, len(data)-VECTOR_OFFSET,
                                           'OT715 code and resources', 'rwx'))
        self.memory.write(IMAGE_BASE+VECTOR_OFFSET, data[VECTOR_OFFSET:])
        self.memory.map_alias(MemoryRegion(CODE_ALIAS, len(data)-VECTOR_OFFSET,
                                          'OT715 executable alias', 'rwx'), IMAGE_BASE+VECTOR_OFFSET)
        self.memory.map_alias(MemoryRegion(0, 0x1000, 'OT715 boot vector alias', 'rx'), IMAGE_BASE+VECTOR_OFFSET)
        # Original 03c3d2f0 clears through literal 03c485e8 + 0x40 = 0x60000.
        self.memory.map(MemoryRegion(0x1000, 0x5F000, 'OT715 internal RAM', 'rwx', 0))
        self.flash = NorFlash(0x03A00000, len(data), initial=data,
                              sector_size=self.profile.flash_sector_size,
                              writable_ranges=self.profile.flash_writable_ranges,
                              path=nvram, fresh=fresh_nvram, read_only=read_only_nvram,
                              trace=self.trace, context=self.context)
        self.flash_bus = FlashBus(self, self.flash, mappings=[
            (0x03A00000, len(data), 0x03A00000),
            (IMAGE_BASE+VECTOR_OFFSET, len(data)-VECTOR_OFFSET, CODE_ALIAS)])
        self.devices = Devices(self)
        self.devices.reset_values[0x0600080C] = (self.profile.cold_memory_flags, 4)
        self.system = SystemControl(reset_cause=self.profile.reset_cause, trace=self.trace,
                                    clock_control_reset=self.profile.clock_control_reset)
        self.devices.route(0x06000000, 0x06000002, self.system)
        self.devices.route(0x06000818, 0x0600081C, self.system)
        self.irq = InterruptController(trace=self.trace)
        self.timers = Timers(irq=self.irq, trace=self.trace)
        self.serial = SerialFIFO(trace=self.trace, context=self.context)
        self.keypad = Keypad(trace=self.trace,
                            irq=lambda source, asserted: self.irq.raise_irq(source) if asserted else None,
                            context=self.context)
        self.devices.route(0x06002800, 0x06002900, self.irq)
        self.devices.route(0x0600D000, 0x0600D020, self.timers)
        self.devices.route(0x06009800, 0x06009818, self.serial)
        for base in self.timers.BASES:
            self.devices.route(base, base + 0x18, self.timers)
        self.devices.route(0x06000820, 0x06000822, self.keypad)
        self.devices.route(0x06000824, 0x06000826, self.keypad)
        self.map_device(0x06000000, 0x10000, self.devices, 'OT715 peripheral bus')
        for pc in BOOT_ENTRIES:
            self._code_hook(self._boot_entry, pc)
        self._code_hook(self._task_create, 0x03C4320C)
        self._code_hook(self._resource_read, 0x03C2145A)
        self.display = OT715Display(output_dir or getattr(trace, 'directory', 'artifacts/ot715-latest'), self.trace)
        self.display.attach(self)
        self.factory_fallback = None
        if self.profile.factory_resource_fallback:
            from .factory_resources import FactoryResourceFallback
            self.factory_fallback = FactoryResourceFallback(self)
        self._last_execution_state = None
        if 'execution' in (getattr(trace, 'categories', None) or set()):
            self.uc.hook_add(UC_HOOK_BLOCK, self._execution_trace)
        self.trace('bootstrap', 'image', sha256=self.firmware.sha256,
                   bytes=len(data), entry=0, mapping_confidence='STRONG INFERENCE')

    def _code_hook(self, observer, pc):
        def guarded(uc, address, size, data):
            try:
                observer(uc, address, size, data)
            except Exception as error:
                self.pending = ('trap', f'OT715 observer {observer.__name__} at {address:#010x}: {error}')
                uc.emu_stop()
        return self.uc.hook_add(UC_HOOK_CODE, guarded, begin=pc, end=pc)

    def _resource_read(self, uc, address, size, data):
        record = self.cpu.reg(1)
        if (self.resource_directory['reason'] == 'erased linked record' and
                record == self.resource_directory['stop_address'] and
                self.read(record, 8) == b'\xff' * 8):
            self.trace('resource', 'missing_record', address=record, requested_tag=self.cpu.reg(6),
                       **self.context())
            self.pending = ('trap', f'OT715 resource blocker: original lookup at {address:#010x} '
                            f'requires tag {self.cpu.reg(6):#x}, but linked record {record:#010x} '
                            'is erased in the supplied image. The next native read would follow 0xffffffff.')
            uc.emu_stop()

    def context(self):
        cpsr = self.cpu.cpsr
        return dict(pc=self.cpu.reg(15), state='Thumb' if cpsr & 32 else 'ARM',
                    mode=cpsr & 31, emulated_time=getattr(self, 'time', 0),
                    time_unit='deterministic device ticks')

    def _boot_entry(self, uc, address, size, data):
        name = BOOT_ENTRIES[address]
        if address == 0x03C008A4:
            self.assertion('OT715_BOOT_SVC_STACK', self.cpu.reg(13) == 0x41520 and
                           self.cpu.cpsr & 0x3F == 0x33, **self.context())
            self.assertion('OT715_BOOT_FILL', self.read(0x414E0, 0x544) ==
                           b'\xaa' * 0x544)
        self.mark(name, **self.context())

    def _task_create(self, uc, address, size, data):
        call = dict(return_pc=self.cpu.reg(14) & ~1, sp=self.cpu.reg(13),
                    output=self.cpu.reg(1), descriptor=self.u32(self.cpu.reg(13)))
        call['entry'] = self.u32(call['descriptor'] + 8)
        self.trace('task', 'create_enter', **call, **self.context())
        entry = call['entry'] & ~1
        if entry not in self._observed_task_entries:
            self._observed_task_entries.add(entry)
            self._code_hook(self._task_start, entry)
        def returned(uc, address, size, data):
            if self.cpu.reg(13) != call['sp']:
                return
            uc.hook_del(hook)
            result = self.cpu.reg(0)
            handle = self.u32(call['output']) if result == 0 else None
            self.trace('task', 'create_return', result=result, handle=handle, **call, **self.context())
            if result == 0:
                self.tasks.append(dict(handle=handle, entry=call['entry']))
                self.mark('MILESTONE_FIRST_TASK_CREATED', handle=handle, entry=call['entry'])
        hook = self._code_hook(returned, call['return_pc'])

    def _task_start(self, uc, address, size, data):
        current = self.u32(0x25D4)
        self.trace('task', 'entry', task=current, **self.context())
        if current:
            self.mark('MILESTONE_SCHEDULER_RUNNING', task=current, **self.context())

    def _execution_trace(self, uc, address, size, data):
        state = self.cpu.cpsr & 0x3F
        if state != self._last_execution_state:
            self.trace('execution', 'state_transition', previous=self._last_execution_state,
                       cpsr=self.cpu.cpsr, **self.context())
            self._last_execution_state = state
        self.trace('execution', 'block', size=size, **self.context())

    def invalid(self, uc, access, address, size, value, data):
        if access == UC_MEM_WRITE_PROT and getattr(self, 'low_boot_alias', False) and address < 0x1000:
            # UNKNOWN physical remap mechanism. Stop/retry the first real RAM
            # store; original scatterload supplies all low code, never the host.
            self.pending = ('remap', address)
            uc.emu_stop()
            return False
        return super().invalid(uc, access, address, size, value, data)

    def _remap_low_ram(self):
        self.memory.unmap(0)
        self.memory.map(MemoryRegion(0, 0x1000, 'OT715 low executable RAM', 'rwx', 0))
        self.low_boot_alias = False
        self.remaps += 1
        self.trace('bootstrap', 'low_ram_remap', confidence='TENTATIVE', **self.context())

    def run(self, max_quanta=1000, *, quantum=None, ui=None):
        quantum = self.profile.quantum if quantum is None else quantum
        if type(max_quanta) is not int or max_quanta <= 0 or type(quantum) is not int or quantum <= 0:
            raise ValueError('OT715 run budgets must be positive integers')
        for _ in range(max_quanta):
            if ui and not ui.pump():
                return 'window_closed'
            self.pending = None
            error = None
            try:
                self.cpu.run(quantum)
            except UcError as exc:
                error = exc
            finally:
                self.flash_bus.restore()
            if self.pending and self.pending[0] == 'remap':
                self._remap_low_ram()
                continue
            if self.pending:
                kind, value = self.pending
                if kind == 'stop':
                    return value
                raise Trap(value)
            if error:
                raise Trap(f'OT715 CPU {error}: {self.cpu.snapshot()}') from error
            self.quanta += 1
            self.time += self.profile.ticks_per_quantum
            self.timers.advance(self.profile.ticks_per_quantum)
            self.flash.advance(self.profile.ticks_per_quantum)
            self.serial.advance(self.profile.ticks_per_quantum)
            taken, sources = False, 0
            if self.irq.fiq_asserted:
                taken = self.cpu.take_exception('fiq')
                sources = self.irq.fiq_pending
            # A pending FIQ masked by CPSR.F must not suppress an IRQ that
            # CPSR.I permits. FIQ keeps priority whenever it is actually taken.
            if not taken and self.irq.irq_asserted:
                taken = self.cpu.take_exception('irq')
                sources = self.irq.irq_pending
            if taken:
                self.trace('irq', 'delivered', sources=sources, **self.context())
                if sources & sum(1 << n for n in self.timers.SOURCES):
                    self.mark('MILESTONE_FIRST_TIMER_IRQ', sources=sources)
                if sources & (1 << 2):
                    self.mark('MILESTONE_FIRST_KEYPAD_IRQ', sources=sources)
            self.display.refresh_surface()
            if self.quanta % self.profile.frame_interval == 0:
                self.display.capture_if_dirty(self.read)
                if ui:
                    ui.present()
            if self.pending and self.pending[0] == 'stop':
                return self.pending[1]
        return 'budget_exhausted'

    def snapshot(self):
        return dict(machine='alcatel-ot715', firmware_sha256=self.firmware.sha256,
                    profile=self.profile.snapshot(),
                    resource_directory=self.resource_directory,
                    factory_resources=(self.factory_fallback.snapshot() if self.factory_fallback
                                       else {'active': False}),
                    cpu=self.cpu.snapshot(), quanta=self.quanta, time=self.time,
                    milestones=self.milestones, remaps=self.remaps,
                    tasks=self.tasks, display=self.display.snapshot(),
                    flash=self.flash.snapshot(),
                    recent_blocks=list(self.recent_blocks), devices=self.devices.snapshot(),
                    irq=self.irq.snapshot(), timers=self.timers.snapshot(),
                    system=self.system.snapshot(), serial=self.serial.snapshot())
