"""Original-instruction OT-311 boot on the shared UnicornCPU backend."""
from pathlib import Path

from unicorn import (UC_HOOK_CODE, UC_HOOK_INSN_INVALID, UC_HOOK_MEM_READ,
                     UC_HOOK_MEM_WRITE, UC_MEM_FETCH_PROT, UC_MEM_FETCH_UNMAPPED,
                     UC_MEM_WRITE_PROT, UcError)

from phoneemu.cpu import CPUModel, ResetState
from phoneemu.errors import Trap
from phoneemu.firmware import FirmwareImage, parse_raw
from phoneemu.machine import CoreMachine
from phoneemu.memory import MemoryRegion

from .bootstrap import assert_bootstrap
from .devices import Devices
from .display import OT311Display
from .factory import (CONFIG_MAP_BASE, CONFIG_MAP_SIZE, FACTORY_MAP_BASE,
                      FACTORY_MAP_SIZE, PANEL_MAP_BASE, PANEL_MAP_SIZE,
                      build_directory, build_panel_image)
from .flash import DescriptorNor
from .flash_bus import DescriptorNorBus
from .firmware import load_image_bytes
from .hardware import (BOOT_ENTRIES, HIGH_IMAGE_START, IMAGE_BASE, IMAGE_WINDOW,
                       LOW_RAM_SIZE, MAIN_RAM_BASE, MAIN_RAM_SIZE, MMIO_BASE,
                       MMIO_SIZE, PROBE_RAM_BASE, PROBE_RAM_SIZE, RESET_HANDLER)
from .hle import HighWindowHLE
from .profile import OT311Profile


class OT311Machine(CoreMachine):
    model_id = 'alcatel-ot311'

    def __init__(self, firmware, *, trace=None, stop_at=None, profile=None,
                 native_hooks='auto'):
        self.profile = profile or OT311Profile()
        self.trace_enabled = trace is not None
        super().__init__(CPUModel(self.profile.backend),
                         reset_state=ResetState(cpsr=self.profile.reset_cpsr,
                                                registers=(None,) * 15 + (0,)),
                         trace=trace, stop_at=stop_at, native_hooks=native_hooks)
        self.cpu.enable_exception_vectors()
        # ARM CP14 debug-channel opcodes used by native 0x03C2B66C/0x03C2B678.
        # Unicorn reports them as undefined. The virtual channel drains writes
        # immediately and reports the write-ready control bit clear.
        self.cp14_writes = []
        # Unicorn delivers the invalid-instruction callback to the first hook.
        # Replace the backend undefined hook so the known CP14 opcodes can be
        # completed before the native undefined vector is entered.
        invalid_hook = self.cpu._exception_hooks[1]
        self.cpu.uc.hook_del(invalid_hook)
        self.cpu._exception_hooks[1] = self.cpu.uc.hook_add(
            UC_HOOK_INSN_INVALID, self._undefined_instruction)
        self.low_boot_alias = True
        self.remaps = 0
        self.warm_restarts = 0
        self.power_halt = 0x03C1CEA8
        data, identity = load_image_bytes(firmware)
        self.image_identity = identity
        self.firmware = FirmwareImage(data, data, self.profile.image_base, 0, 'raw', firmware)
        parse_raw(data, self.profile.image_base)
        self.memory.map_shared(MemoryRegion(IMAGE_BASE, len(data), 'OT311 code window', 'rx'))
        self.memory.write(IMAGE_BASE, data)
        self.memory.map_alias(MemoryRegion(0, 0x1000, 'OT311 boot vector alias', 'rx'), IMAGE_BASE)
        self.memory.map_shared(MemoryRegion(0x1000, LOW_RAM_SIZE - 0x1000, 'OT311 low RAM', 'rwx', 0))
        self.memory.map_shared(MemoryRegion(MAIN_RAM_BASE, MAIN_RAM_SIZE, 'OT311 main RAM', 'rwx', 0))
        self.devices = Devices(self, reset_cause=self.profile.reset_cause,
                               cold_memory_flags=self.profile.cold_memory_flags,
                               board_status=self.profile.board_status,
                               trace_mmio=trace is not None)
        self.map_device(MMIO_BASE, MMIO_SIZE, self.devices, name='OT311 MMIO')
        output_dir = getattr(trace, 'directory', None) or Path('out') / 'ot311-display'
        self.display = OT311Display(output_dir, self.trace, dump_frames=trace is not None)
        self.display.attach(self)
        # Native descriptor 0x03C262EC walks 0x03FA0000 stride 0x10000 count 2.
        # The relocated program routine issues AMD NOR cycles against that
        # window, so it is a command device rather than plain RAM.
        self.nor = DescriptorNor(self, PROBE_RAM_BASE, PROBE_RAM_SIZE)
        # Shared save-state protection looks for flash.path. The descriptor
        # window has no host file; the alias keeps that check on this machine.
        self.flash = self.nor
        self.nor.trace_enabled = trace is not None
        # Array reads stay on the mapped window. Command stores are repaired
        # from the committed NOR bytes before the following instruction.
        self.memory.map_shared(MemoryRegion(
            PROBE_RAM_BASE, PROBE_RAM_SIZE, 'OT311 descriptor NOR', 'rw', 0xFF))
        self.nor_bus = DescriptorNorBus(self, self.nor)
        self.hle = HighWindowHLE(self, enabled=self.profile.high_window_hle)
        self.factory = None
        self._hle_trampolines = ()
        self._hle_stub_resume = None
        self._hle_stub_pending = None
        self._hle_switch_context = None
        self._guest_running = False
        self._updating_hle_stub = False
        if self.hle.enabled and len(data) < IMAGE_WINDOW:
            self.factory = build_directory(data)
            self.memory.map_shared(MemoryRegion(
                FACTORY_MAP_BASE, FACTORY_MAP_SIZE, 'OT311 virtual factory directory', 'rw', 0))
            self.memory.write(FACTORY_MAP_BASE, self.factory['image'])
            self.memory.map_shared(MemoryRegion(
                PANEL_MAP_BASE, PANEL_MAP_SIZE, 'OT311 virtual panel descriptors', 'r', 0))
            self.memory.write(PANEL_MAP_BASE, build_panel_image())
            # Native 0x03C18550 reads a compiled header at 0x03DF800C and
            # takes a documented failure path when the 0xAA55 magic is absent.
            self.memory.map_shared(MemoryRegion(
                CONFIG_MAP_BASE, CONFIG_MAP_SIZE, 'OT311 virtual compiled config', 'r', 0))
            self.trace('hle', 'virtual_factory_directory', root=self.factory['root'],
                       records=len(self.factory['records']), confidence='TENTATIVE')
            self._map_hle_trampolines()
        self.trace('boot', 'image_loaded', sha256=identity['image_sha256'],
                   size=identity['size'], container=identity['container'],
                   high_image_present=len(data) >= IMAGE_WINDOW,
                   high_window_hle=self.hle.enabled)

    def _undefined_instruction(self, uc, user):
        if self._cp14_invalid(uc, user):
            uc.emu_stop()
            return True
        self.cpu._pending_exception = ('undefined', self.cpu.reg(15), 0)
        uc.emu_stop()
        return True

    def _cp14_invalid(self, uc, user):
        if self.cpu.cpsr & 0x20:
            return False
        pc = self.cpu.reg(15) & ~3
        try:
            word = int.from_bytes(self.memory.read(pc, 4), 'little')
        except Exception:
            return False
        if word == 0xEE010E10:
            value = self.cpu.reg(0)
            self.cp14_writes.append(value)
            self.trace('cp14', 'virtual_write', word=value, pc=pc,
                       confidence='STRONG INFERENCE')
            self.cpu.set_reg(15, (pc + 4) & 0xFFFFFFFF)
            self.cpu._pending_exception = None
            return True
        if word == 0xEE100E10:
            # Native 0x03C2B678 waits while control bit 1 is set. A drained
            # virtual channel reports that bit clear.
            self.cpu.set_reg(0, 0)
            self.cpu.set_reg(15, (pc + 4) & 0xFFFFFFFF)
            self.cpu._pending_exception = None
            self.trace('cp14', 'virtual_status', value=0, pc=pc,
                       confidence='STRONG INFERENCE')
            return True
        return False

    def invalid(self, uc, access, address, size, value, data):
        if access == UC_MEM_WRITE_PROT and self.low_boot_alias and address < 0x1000:
            self.pending = ('remap', address)
            uc.emu_stop()
            return False
        image_end = IMAGE_BASE + len(self.firmware.data)
        if image_end <= address < IMAGE_BASE + IMAGE_WINDOW:
            if access in (UC_MEM_FETCH_UNMAPPED, UC_MEM_FETCH_PROT) and self.hle.enabled:
                self.pending = ('hle', address)
                uc.emu_stop()
                return False
            self.pending = ('trap',
                            f'OT311 fetch/access into missing high image {address:#010x} '
                            f'width={size}; supplied image ends at {image_end:#010x}')
            self.trace('cpu', 'missing_high_image', address=address, width=size, access=access,
                       **self.context())
            uc.emu_stop()
            return False
        return super().invalid(uc, access, address, size, value, data)

    def _map_hle_trampolines(self):
        # Unmapped high-window fetches currently stop Unicorn once per HLE
        # call. Mapped BX LR stubs let a proved service finish inside the
        # same slice. Factory, panel and config pages stay data-only.
        occupied = (
            (CONFIG_MAP_BASE, CONFIG_MAP_BASE + CONFIG_MAP_SIZE),
            (FACTORY_MAP_BASE, FACTORY_MAP_BASE + FACTORY_MAP_SIZE),
            (PANEL_MAP_BASE, PANEL_MAP_BASE + PANEL_MAP_SIZE),
        )
        start = IMAGE_BASE + len(self.firmware.data)
        end = IMAGE_BASE + IMAGE_WINDOW
        ranges = []
        cursor = start
        for lo, hi in occupied:
            if cursor < lo:
                ranges.append((cursor, lo - cursor))
            cursor = max(cursor, hi)
        if cursor < end:
            ranges.append((cursor, end - cursor))
        self._hle_trampolines = tuple(ranges)
        thumb_return = b'\x70\x47'
        for base, size in ranges:
            self.memory.map_shared(MemoryRegion(
                base, size, 'OT311 high-window HLE trampoline', 'rx'))
            self.memory.write(base, thumb_return * (size // 2))
            self.uc.hook_add(UC_HOOK_CODE, self._hle_trampoline_fetch, begin=base, end=base + size - 1)
            self.uc.hook_add(UC_HOOK_MEM_READ, self._hle_trampoline_data,
                             begin=base, end=base + size - 1)
            self.uc.hook_add(UC_HOOK_MEM_WRITE, self._hle_trampoline_data,
                             begin=base, end=base + size - 1)

    def _in_hle_trampoline(self, address):
        trampolines = self._hle_trampolines
        if not trampolines:
            return False
        start = trampolines[0][0]
        end = trampolines[-1][0] + trampolines[-1][1]
        if not start <= address < end:
            return False
        return any(base <= address < base + size for base, size in trampolines)

    def _hle_trampoline_data(self, uc, access, address, size, value, data):
        if self._updating_hle_stub or not self._guest_running:
            return
        if not self._in_hle_trampoline(address):
            return
        image_end = IMAGE_BASE + len(self.firmware.data)
        self.pending = ('trap',
                        f'OT311 fetch/access into missing high image {address:#010x} '
                        f'width={size}; supplied image ends at {image_end:#010x}')
        uc.emu_stop()
        raise Trap(self.pending[1])

    def _hle_trampoline_fetch(self, uc, address, size, data):
        if not self.hle.enabled or not self._in_hle_trampoline(address):
            return
        # A completed Thumb service still has to execute the prefilled BX LR.
        # Unicorn does not re-enter this hook for that stub in the same slice.
        # The skip applies only when a later one-instruction run finishes a
        # slice that ended on the service fetch.
        if self._hle_stub_resume == (address & ~1):
            self._hle_stub_resume = None
            return
        # A code hook cannot replace the instruction Unicorn already decoded.
        # Thumb stubs are prefilled, so a Thumb service can publish r0 and
        # return through BX LR. ARM calls keep the stop-and-return path.
        if not self.cpu.cpsr & 0x20:
            self.pending = ('hle', address)
            uc.emu_stop()
            return
        try:
            self.hle.dispatch(address, complete=False)
        except Trap as error:
            self.pending = ('trap', str(error))
            uc.emu_stop()
            raise
        if self.hle.switched:
            self._hle_stub_pending = None
            # Unicorn writes the trampoline PC back after this hook returns.
            # Keep the restored task context and reapply it once the slice stops.
            self._hle_switch_context = self.cpu.save()
            uc.emu_stop()
            return
        # Remember the service until the slice ends. If PC is still here, the
        # stub has not run and a later resume would dispatch again with r0
        # already holding the return value.
        self._hle_stub_pending = address & ~1

    def _remap_low_ram(self):
        self.memory.unmap(0)
        self.memory.map_shared(MemoryRegion(0, 0x1000, 'OT311 low executable RAM', 'rwx', 0))
        self.low_boot_alias = False
        self.remaps += 1
        self.trace('bootstrap', 'low_ram_remap', confidence='STRONG INFERENCE', **self.context())
        self.mark('low_ram_remap')
        self.mark('MILESTONE_RESET_HANDLER', pc=RESET_HANDLER)

    def _power_request_halt(self):
        pc = self.cpu.reg(15) & ~1
        if pc != self.power_halt:
            return False
        flag = self.memory.read(0x0300015A, 1)[0]
        return flag == 1 and (self.devices.power_config & 1) == 1

    def _warm_restart(self):
        # Native cold boot sets 0x0300015A, requests power-config bit 0, and
        # spins at 0x03C1CEA8. Continuation requires that flag to survive a
        # later reset. The retained-cause inputs below are TENTATIVE.
        if self.warm_restarts:
            raise Trap('OT311 firmware re-entered the power-request halt after warm restart')
        retained = self.memory.read(MAIN_RAM_BASE, MAIN_RAM_SIZE)
        if not self.low_boot_alias:
            self.memory.unmap(0)
            self.memory.map_alias(MemoryRegion(0, 0x1000, 'OT311 boot vector alias', 'rx'),
                                  IMAGE_BASE)
            self.low_boot_alias = True
        self.memory.write(MAIN_RAM_BASE, retained)
        # 0x03C1CD7A copies 0x0600080C into 0x03000154 only when 0x0300015A
        # is clear. Continuation keeps that flag set, so the retained sample
        # must already carry the continuation reason. Bit 1 is the native
        # continue condition tested with reset-cause bit 0 clear.
        self.memory.write(0x03000154, (2).to_bytes(2, 'little'))
        self.cpu.reset(ResetState(cpsr=self.profile.reset_cpsr,
                                  registers=(None,) * 15 + (0,)))
        self.devices.reset_cause = 0
        self.devices.cold_memory_flags = 2
        self.devices.inhibit_depth = 0
        self.devices.reset_irq_state()
        self.hle = HighWindowHLE(self, enabled=self.profile.high_window_hle)
        self._hle_stub_resume = None
        self._hle_stub_pending = None
        self._hle_switch_context = None
        self.warm_restarts += 1
        self.trace('boot', 'warm_restart', confidence='TENTATIVE',
                   reset_cause=0, cold_memory_flags=2, retained_boot_reason=2,
                   policy='retain 0x0300015A after native power-request halt')

    def _observe_pc(self):
        pc = self.cpu.reg(15) & ~1
        name = BOOT_ENTRIES.get(pc)
        if name:
            self.mark(name, pc=pc)
        image_end = IMAGE_BASE + len(self.firmware.data)
        if image_end <= pc < IMAGE_BASE + IMAGE_WINDOW:
            if self._in_hle_trampoline(pc):
                return
            if self.hle.enabled:
                self.hle.dispatch(pc)
                self.hle.switched = False
                return
            raise Trap(f'OT311 PC entered missing high image {pc:#010x}; '
                       f'supplied image ends at {image_end:#010x}')

    def run(self, max_quanta=1, *, quantum=None):
        quantum = self.profile.quantum if quantum is None else quantum
        if type(max_quanta) is not int or max_quanta <= 0 or type(quantum) is not int or quantum <= 0:
            raise ValueError('OT311 execution requires positive quantum and run budgets')
        # A high-window call stops Unicorn. Resume in the same quantum, but
        # bound the resumptions so one slice cannot run without a scheduler
        # or device-clock boundary.
        hle_limit = 256
        for _ in range(max_quanta):
            self.pending = None
            error = None
            hle_calls = 0
            while True:
                self._observe_pc()
                error = None
                self._guest_running = True
                try:
                    self.cpu.run(quantum)
                except UcError as caught:
                    error = caught
                except Trap:
                    raise
                finally:
                    self._guest_running = False
                    self.nor_bus.restore()
                self._complete_hle_stub()
                self._restore_hle_switch()
                if self.pending and self.pending[0] == 'hle':
                    self.hle.dispatch(self.pending[1])
                    switched = self.hle.switched
                    self.pending = None
                    self.hle.switched = False
                    error = None
                    hle_calls += 1
                    if not switched and hle_calls < hle_limit:
                        continue
                break
            self.quanta += 1
            self.devices.advance_free_counter()
            self.devices.advance_frame()
            irq_taken = self._deliver_interrupts()
            if self.pending and self.pending[0] == 'remap':
                self._remap_low_ram()
                continue
            if self._power_request_halt():
                self._warm_restart()
                continue
            if self.devices.reads >= 3 and not self.milestones.get('bootstrap'):
                self.mark('MILESTONE_THUMB_C_ENTRY', pc=0x03C0140C)
                assert_bootstrap(self)
            self._observe_pc()
            if self.devices.lcd_tx:
                self.display.capture_if_dirty(self.read)
            if self.pending:
                kind, value = self.pending
                if kind == 'stop':
                    return value
                raise Trap(value)
            if error is not None:
                raise Trap(f'OT311 CPU {error}: {self.pending}; {self.cpu.snapshot()}') from error
            # An IRQ entry must keep the interrupted PC. HLE preemption would
            # restore a task context over the native exception frame.
            if (self.hle.scheduler_running and not self.hle.switched
                    and not irq_taken):
                self.hle.preempt()
            self.hle.switched = False
        return 'budget_exhausted'

    def _deliver_interrupts(self):
        # Copied IRQ stub 0x3C returns immediately while inhibit peek is
        # nonzero. Delivery stays at the quantum boundary.
        if not self.devices.irq.irq_asserted(self.devices.inhibit_depth):
            return False
        # Unicorn PC is the next instruction. Keep the address aligned if a
        # Thumb resume left the architectural bit in the register value.
        pc = self.cpu.reg(15)
        if pc & 1:
            self.cpu.set_reg(15, pc & ~1)
        taken = self.cpu.take_exception('irq')
        if taken:
            self.trace('irq', 'delivered',
                       sources=self.devices.irq.irq_pending,
                       **self.context())
            self.mark('MILESTONE_FIRST_TIMER_IRQ',
                      sources=self.devices.irq.irq_pending)
        return taken

    def _complete_hle_stub(self):
        address = self._hle_stub_pending
        self._hle_stub_pending = None
        if address is None:
            return
        pc = self.cpu.reg(15) & ~1
        if pc != address:
            return
        self._hle_stub_resume = address
        self._guest_running = True
        try:
            self.cpu.run(1)
        finally:
            self._guest_running = False
            self.nor_bus.restore()
            self._hle_stub_resume = None

    def _restore_hle_switch(self):
        context = self._hle_switch_context
        if context is None:
            return
        self._hle_switch_context = None
        self.cpu.restore(context)

    def snapshot(self):
        return dict(machine=self.model_id, firmware_sha256=self.image_identity['image_sha256'],
                    source_sha256=self.image_identity['source_sha256'],
                    container=self.image_identity['container'],
                    profile=self.profile.snapshot(), cpu=self.cpu.snapshot(),
                    quanta=self.quanta, milestones=self.milestones, remaps=self.remaps,
                    warm_restarts=self.warm_restarts,
                    devices=self.devices.snapshot(), hle=self.hle.snapshot(),
                    display=dict(source=self.display.source,
                                 writes=self.display.lcd_writes,
                                 frames=self.display.counts.get('main', 0),
                                 changed=self.display.changed.get('main', 0)),
                    nor=self.nor.snapshot(),
                    nor_bus=self.nor_bus.snapshot(),
                    factory=None if self.factory is None else dict(
                        root=self.factory['root'], records=self.factory['records'],
                        end=self.factory['end']),
                    recent_blocks=list(self.recent_blocks),
                    high_image_present=len(self.firmware.data) >= IMAGE_WINDOW,
                    image_end=IMAGE_BASE + len(self.firmware.data),
                    reset_handler=RESET_HANDLER, missing_high_start=HIGH_IMAGE_START)
