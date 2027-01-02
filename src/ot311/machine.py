"""Original-instruction OT-311 boot on the shared UnicornCPU backend."""
from unicorn import UC_MEM_WRITE_PROT, UcError

from phoneemu.cpu import CPUModel, ResetState
from phoneemu.errors import Trap
from phoneemu.firmware import FirmwareImage, parse_raw
from phoneemu.machine import CoreMachine
from phoneemu.memory import MemoryRegion

from .bootstrap import assert_bootstrap
from .devices import Devices
from .firmware import load_image_bytes
from .hardware import (BOOT_ENTRIES, HIGH_IMAGE_START, IMAGE_BASE, IMAGE_WINDOW,
                       LOW_RAM_SIZE, MAIN_RAM_BASE, MAIN_RAM_SIZE, MMIO_BASE,
                       MMIO_SIZE, RESET_HANDLER)
from .profile import OT311Profile


class OT311Machine(CoreMachine):
    model_id = 'alcatel-ot311'

    def __init__(self, firmware, *, trace=None, stop_at=None, profile=None,
                 native_hooks='auto'):
        self.profile = profile or OT311Profile()
        super().__init__(CPUModel(self.profile.backend),
                         reset_state=ResetState(cpsr=self.profile.reset_cpsr,
                                                registers=(None,) * 15 + (0,)),
                         trace=trace, stop_at=stop_at, native_hooks=native_hooks)
        self.cpu.enable_exception_vectors()
        self.low_boot_alias = True
        self.remaps = 0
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
        self.trace('boot', 'image_loaded', sha256=identity['image_sha256'],
                   size=identity['size'], container=identity['container'],
                   high_image_present=len(data) >= IMAGE_WINDOW)

    def invalid(self, uc, access, address, size, value, data):
        if access == UC_MEM_WRITE_PROT and self.low_boot_alias and address < 0x1000:
            self.pending = ('remap', address)
            uc.emu_stop()
            return False
        image_end = IMAGE_BASE + len(self.firmware.data)
        if image_end <= address < IMAGE_BASE + IMAGE_WINDOW:
            self.pending = ('trap',
                            f'OT311 fetch/access into missing high image {address:#010x} '
                            f'width={size}; supplied image ends at {image_end:#010x}')
            self.trace('cpu', 'missing_high_image', address=address, width=size, access=access,
                       **self.context())
            uc.emu_stop()
            return False
        return super().invalid(uc, access, address, size, value, data)

    def _remap_low_ram(self):
        self.memory.unmap(0)
        self.memory.map_shared(MemoryRegion(0, 0x1000, 'OT311 low executable RAM', 'rwx', 0))
        self.low_boot_alias = False
        self.remaps += 1
        self.trace('bootstrap', 'low_ram_remap', confidence='STRONG INFERENCE', **self.context())
        self.mark('low_ram_remap')
        self.mark('MILESTONE_RESET_HANDLER', pc=RESET_HANDLER)

    def _observe_pc(self):
        pc = self.cpu.reg(15) & ~1
        name = BOOT_ENTRIES.get(pc)
        if name:
            self.mark(name, pc=pc)
        image_end = IMAGE_BASE + len(self.firmware.data)
        if image_end <= pc < IMAGE_BASE + IMAGE_WINDOW:
            raise Trap(f'OT311 PC entered missing high image {pc:#010x}; '
                       f'supplied image ends at {image_end:#010x}')

    def run(self, max_quanta=1, *, quantum=None):
        quantum = self.profile.quantum if quantum is None else quantum
        if type(max_quanta) is not int or max_quanta <= 0 or type(quantum) is not int or quantum <= 0:
            raise ValueError('OT311 execution requires positive quantum and run budgets')
        for _ in range(max_quanta):
            self.pending = None
            self._observe_pc()
            error = None
            try:
                self.cpu.run(quantum)
            except UcError as caught:
                error = caught
            self.quanta += 1
            if self.pending and self.pending[0] == 'remap':
                self._remap_low_ram()
                continue
            if self.devices.reads >= 3:
                self.mark('MILESTONE_THUMB_C_ENTRY', pc=0x03C0140C)
                assert_bootstrap(self)
            self._observe_pc()
            if self.pending:
                kind, value = self.pending
                if kind == 'stop':
                    return value
                raise Trap(value)
            if error is not None:
                raise Trap(f'OT311 CPU {error}: {self.pending}; {self.cpu.snapshot()}') from error
        return 'budget_exhausted'

    def snapshot(self):
        return dict(machine=self.model_id, firmware_sha256=self.image_identity['image_sha256'],
                    source_sha256=self.image_identity['source_sha256'],
                    container=self.image_identity['container'],
                    profile=self.profile.snapshot(), cpu=self.cpu.snapshot(),
                    quanta=self.quanta, milestones=self.milestones, remaps=self.remaps,
                    devices=self.devices.snapshot(), recent_blocks=list(self.recent_blocks),
                    high_image_present=len(self.firmware.data) >= IMAGE_WINDOW,
                    image_end=IMAGE_BASE + len(self.firmware.data),
                    reset_handler=RESET_HANDLER, missing_high_start=HIGH_IMAGE_START)
