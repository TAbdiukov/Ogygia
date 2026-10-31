"""Original OT-208 instructions on a strict, bounded machine model."""
from collections import deque
import hashlib

from phoneemu.cpu import CPUModel, ResetState
from phoneemu.errors import Trap
from phoneemu.machine import CoreMachine
from .profile import OT208Profile


class OT208Board:
    def __init__(self, machine):
        self.machine = machine
        self.accesses = deque(maxlen=64)

    def access(self, address, width, direction, value=None):
        event = dict(address=address, width=width, direction=direction,
                     value=value, pc=self.machine.cpu.reg(15), task='bootstrap')
        self.accesses.append(event)
        self.machine.trace('mmio', 'access', **event)
        return event

    def read(self, address, width):
        self.access(address, width, 'read')
        raise Trap(f'Unknown essential MMIO read: {address:#010x}, width={width}, '
                   f'pc={self.machine.cpu.reg(15):#010x}')

    def write(self, address, width, value):
        self.access(address, width, 'write', value)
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

    def diagnostic(self, result, error=None):
        return dict(machine='alcatel-ot208', result=result, error=error,
                    firmware_sha256=self.firmware_sha256,
                    settings=self.profile.snapshot(), registers=self.cpu.snapshot(),
                    recent_blocks=list(self.recent_blocks),
                    recent_mmio=list(self.board.accesses), milestones=self.milestones,
                    hardware=self.hardware_snapshot(), task='bootstrap')
