"""Executable NOR view; command stores never become image bytes.

Explicit bounded program/sector-erase operations change an in-memory array copy. The external
input and FirmwareImage.data stay immutable. Completion is immediate policy;
native callers poll the actual resulting array rather than fabricated success.
"""
from unicorn import UC_HOOK_MEM_WRITE
from phoneemu.errors import Trap


class FlashBus:
    def __init__(self, machine, flash):
        self.machine, self.flash = machine, flash
        self.base = machine.profile.image_base
        self.baseline = bytearray(machine.firmware.data)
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
        # Unicorn can commit the mapped prefix of a crossing architectural
        # store even after its hook stops execution. Retain that intersection
        # before rejecting, so the final cleanup restores every touched byte.
        start, end = max(address, self.base), min(address + width, self.base + len(self.baseline))
        if start < end:
            self.pending.append((start, end - start))
            self.gate.arm()
        if not self.base <= address < address + width <= self.base + len(self.baseline):
            raise Trap('NOR access crosses the image boundary')

    def write(self, uc, access, address, width, value, user):
        if (not self.enabled and self.machine.board.remap_state == 2 and
                address + width <= self.base + self.machine.profile.boot_window_size):
            return  # Firmware reset-copy destination, currently SRAM.
        try:
            self.queue(address, width)  # Rejected stores also require restoration.
            if not self.enabled:
                raise Trap('NOR write before the evidenced remap state')
            operation = self.flash.command(address - self.base, width, value)
            if operation is not None:
                kind, offset, data = operation
                if kind == 'program':
                    previous = int.from_bytes(self.baseline[offset:offset + 2], 'little')
                    if data & ~previous:
                        raise Trap(f'Unsupported NOR program zero-to-one transition at {offset:#x}')
                    self.baseline[offset:offset + 2] = (previous & data).to_bytes(2, 'little')
                    self.flash.programmed_halfwords += 1
                    self.machine.trace('flash', 'program', offset=offset, width=2,
                                       value=previous & data, completion='immediate virtual policy')
                elif kind == 'erase':
                    if (self.flash.erase_size(offset) != data
                            or not 0 <= offset < offset + data <= len(self.baseline)):
                        raise Trap('Unsupported NOR erase extent outside the confirmed array')
                    erased = b'\xFF' * data
                    self.baseline[offset:offset + data] = erased
                    self.machine.write(self.base + offset, erased)
                    self.flash.erased_sectors += 1
                    self.machine.trace('flash', 'sector_erase', offset=offset, size=data,
                                       completion='immediate virtual policy; actual erased array readback')
                else:
                    raise Trap(f'Unsupported NOR array mutation {kind}')
            self.machine.trace('flash', 'command', address=address, width=width,
                value=value, state=self.flash.state, pc=self.machine.cpu.reg(15))
            (self.read_gate.arm if self.flash.state == 'ARRAY' else self.read_gate.disarm)()
        except Trap as error:
            self.fail(error)

    def read(self, uc, access, address, width, value, user):
        try:
            marker = getattr(self.machine, 'virtual_otp_marker', None)
            value = (marker.read_override(address - self.base, width,
                        pc=self.machine.cpu.reg(15), sp=self.machine.cpu.reg(13))
                     if marker is not None else None)
            if value is None:
                value = self.flash.read_override(address - self.base, width)
            if value is not None:
                self.queue(address, width)
                self.machine.write(address, value.to_bytes(width, 'little'))
                self.machine.trace('flash', 'secsi_read' if self.flash.state == 'AMD_SECSI' else 'identity_read',
                    address=address, width=width, value=value, pc=self.machine.cpu.reg(15))
        except Trap as error:
            self.fail(error)

    def before_instruction(self, uc, address, width, user):
        self.restore()

    def restore(self):
        pending, self.pending = self.pending, []
        self.gate.disarm()
        for address, width in pending:
            offset = address - self.base
            self.machine.write(address, bytes(self.baseline[offset:offset + width]))
