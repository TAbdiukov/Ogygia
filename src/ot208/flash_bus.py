"""Executable NOR view; command stores never become committed image bytes."""
from unicorn import UC_HOOK_MEM_WRITE
from phoneemu.errors import Trap


class FlashBus:
    def __init__(self, machine, flash):
        self.machine, self.flash = machine, flash
        self.base = machine.profile.image_base
        self.baseline = machine.firmware.data
        self.pending = []
        self.enabled = False
        self.gate = machine.cpu.native_hooks.pending_code_hook(machine.uc, self.before_instruction)
        self.read_gate = machine.cpu.native_hooks.filtered_read_hook(machine.uc, self.read,
            begin=self.base, end=self.base + len(self.baseline) - 1, widths=(1, 2, 4))
        self.read_gate.arm()  # Clean ARRAY bytes already equal physical bus reads.
        self.write_hook = machine.uc.hook_add(UC_HOOK_MEM_WRITE, self.write,
            begin=self.base, end=self.base + len(self.baseline) - 1)

    def fail(self, error):
        self.machine.pending = ('trap', f'OT208 NOR pc={self.machine.cpu.reg(15):#010x}: {error}')
        self.machine.uc.emu_stop()

    def queue(self, address, width):
        if not self.base <= address < address + width <= self.base + len(self.baseline):
            raise Trap('NOR access crosses the image boundary')
        self.pending.append((address, width))
        self.gate.arm()

    def write(self, uc, access, address, width, value, user):
        if not self.enabled:
            if (self.machine.board.remap_state == 2 and
                    address + width <= self.base + self.machine.profile.boot_window_size):
                return  # Firmware reset-copy destination, currently SRAM.
            self.queue(address, width)
            self.fail('NOR write before the evidenced remap state')
            return
        try:
            self.queue(address, width)  # Rejected stores also require restoration.
            self.flash.command(address - self.base, width, value)
            self.machine.trace('flash', 'command', address=address, width=width,
                value=value, state=self.flash.state, pc=self.machine.cpu.reg(15))
            (self.read_gate.arm if self.flash.state == 'ARRAY' else self.read_gate.disarm)()
        except Trap as error:
            self.fail(error)

    def read(self, uc, access, address, width, value, user):
        try:
            value = self.flash.read_override(address - self.base, width)
            if value is not None:
                self.queue(address, width)
                self.machine.write(address, value.to_bytes(width, 'little'))
                self.machine.trace('flash', 'identity_read', address=address, width=width,
                    value=value, pc=self.machine.cpu.reg(15))
        except Trap as error:
            self.fail(error)

    def before_instruction(self, uc, address, width, user):
        self.restore()

    def restore(self):
        pending, self.pending = self.pending, []
        self.gate.disarm()
        for address, width in pending:
            offset = address - self.base
            self.machine.write(address, self.baseline[offset:offset + width])
