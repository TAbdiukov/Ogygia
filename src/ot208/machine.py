"""Original OT-208 instructions on a strict, bounded machine model."""
from collections import deque
import hashlib

from phoneemu.cpu import CPUModel, ResetState
from phoneemu.errors import Trap
from phoneemu.machine import CoreMachine
from unicorn import UC_PROT_ALL, UC_PROT_READ, UC_PROT_EXEC
from .profile import OT208Profile


class OT208Board:
    def __init__(self, machine):
        self.machine = machine
        self.accesses = deque(maxlen=64)
        self.remap_state = 0
        self.config = {}

    def access(self, address, width, direction, value=None):
        event = dict(address=address, width=width, direction=direction,
                     value=value, pc=self.machine.cpu.reg(15), task='bootstrap')
        self.accesses.append(event)
        self.machine.trace('mmio', 'access', **event)
        return event

    def read(self, address, width):
        self.access(address, width, 'read')
        if self.machine.profile.remap and address == 0x80010040 and width == 4:
            return self.remap_state
        raise Trap(f'Unknown essential MMIO read: {address:#010x}, width={width}, '
                   f'pc={self.machine.cpu.reg(15):#010x}')

    def write(self, address, width, value):
        self.access(address, width, 'write', value)
        if self.machine.profile.remap:
            if address in (0x80010000, 0x80010008) and width == 4 and value == 0x44004404:
                self.config[address] = value
                return
            if address == 0x80010040 and width == 2:
                if value == 2 and self.remap_state == 0 and len(self.config) == 2:
                    self.machine.queue_remap('begin')
                    self.remap_state = 2
                    return
                if value == 3 and self.remap_state == 2:
                    self.machine.queue_remap('finish')
                    self.remap_state = 3
                    return
        raise Trap(f'Unknown essential MMIO write: {address:#010x}, width={width}, '
                   f'value={value:#x}, pc={self.machine.cpu.reg(15):#010x}')


class OT208Machine(CoreMachine):
    def __init__(self, firmware, profile=None, *, trace=None):
        self.profile = profile or OT208Profile()
        p = self.profile
        registers = (None,) * 15 + (p.entry,)
        super().__init__(CPUModel(p.backend),
                         reset_state=ResetState(p.reset_cpsr, registers),
                         trace=trace, native_hooks='auto', arm7_unaligned=False)
        self.remap_pending = None
        self.remap_gate = self.cpu.native_hooks.pending_code_hook(self.uc, self.apply_remap)
        self.load_image(firmware, base=p.image_base, format='raw')
        self.firmware_sha256 = hashlib.sha256(self.firmware.data).hexdigest()
        self.map_image()
        # Reset-visible bytes are a mapping hypothesis, not preinstalled vectors.
        self.map_region(0, p.boot_window_size, 'reset-visible image window', perms=5)
        self.write(0, self.firmware.data[:p.boot_window_size])
        self.board = OT208Board(self)
        self.map_device(0x80010000, 0x1000, self.board, 'bootstrap remap controller')
        self.trace('boot', 'profile', firmware_sha256=self.firmware_sha256,
                   settings=p.snapshot(), cpu_revision='UNKNOWN',
                   backend_policy='ARMv5+ compatible execution hypothesis')

    def queue_remap(self, operation):
        self.remap_pending = operation
        self.remap_gate.arm()

    def apply_remap(self, uc, address, size, user):
        self.remap_gate.disarm()
        operation, self.remap_pending = self.remap_pending, None
        if operation == 'begin':
            self.begin_remap()
        elif operation == 'finish':
            self.finish_remap()

    def begin_remap(self):
        p = self.profile
        self.uc.mem_protect(p.image_base, p.boot_window_size, UC_PROT_ALL)
        self.write(p.image_base, bytes([0xA5]) * p.boot_window_size)
        self.trace('memory', 'remap_staging', base=p.image_base, size=p.boot_window_size,
                   policy='virtual writable high window, low reset image retained')

    def finish_remap(self):
        p = self.profile
        copied = self.read(p.image_base, 0x174)
        self.assertion('native_reset_window_copy', copied == self.firmware.data[:0x174],
                       source=0, destination=p.image_base, size=0x174)
        self.memory.unmap(0)
        self.map_region(0, p.low_ram_size, 'firmware initialized low executable RAM', poison=0xA5)
        self.write(0, copied)
        self.write(p.image_base, self.firmware.data[:p.boot_window_size])
        self.uc.mem_protect(p.image_base, p.boot_window_size, UC_PROT_READ | UC_PROT_EXEC)
        self.map_region(p.ram_base, p.ram_size, 'bootstrap executable SRAM', poison=0xA5)
        self.trace('memory', 'remap_complete', control=3, copied_size=len(copied),
                   policy='low RAM and high read-only image; physical wiring unconfirmed')

    def diagnostic(self, result, error=None):
        return dict(machine='alcatel-ot208', result=result, error=error,
                    firmware_sha256=self.firmware_sha256,
                    settings=self.profile.snapshot(), registers=self.cpu.snapshot(),
                    recent_blocks=list(self.recent_blocks),
                    recent_mmio=list(self.board.accesses), milestones=self.milestones,
                    hardware=self.hardware_snapshot(), task='bootstrap', remap=self.board.remap_state)
