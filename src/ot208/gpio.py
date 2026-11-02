"""Observed 16-bit GPIO latches, set/clear aliases and explicit board straps."""
from phoneemu.errors import Trap


class GPIO:
    BASE = 0x80120000
    def __init__(self, input0=0, input1=0):
        if any(type(value) is not int or not 0 <= value <= 0xFFFF for value in (input0, input1)):
            raise ValueError('GPIO inputs must be unsigned halfwords')
        self.registers = {self.BASE + n * 0x10: 0 for n in range(16)}
        self.registers.update({self.BASE + n: 0 for n in range(0x150, 0x1B1, 0x10)})
        self.registers.update({self.BASE + n: 0 for n in range(0x200, 0x251, 0x10)})
        self.inputs = {self.BASE + 0x100: input0, self.BASE + 0x110: input1}
        self.accepted_writes = 0
        self.write_counter_origin = 'from-construction'

    def read(self, address, width):
        if width == 2:
            if address in self.inputs:
                return self.inputs[address]
            if address in self.registers:
                return self.registers[address]
        raise Trap(f'Unknown GPIO read {address:#010x}, width={width}')

    def write(self, address, width, value):
        if type(value) is int and 0 <= value <= 0xFFFF and width == 2:
            if address in self.registers:
                self.registers[address] = value
                self.accepted_writes = getattr(self, 'accepted_writes', 0) + 1
                if not hasattr(self, 'write_counter_origin'):
                    self.write_counter_origin = 'observer-installation-baseline'
                return
            parent, alias = address & ~0xF, address & 0xF
            if self.BASE <= parent < self.BASE + 0x100 and alias in (4, 8):
                self.registers[parent] = ((self.registers[parent] | value) if alias == 4
                    else self.registers[parent] & ~value) & 0xFFFF
                self.accepted_writes = getattr(self, 'accepted_writes', 0) + 1
                if not hasattr(self, 'write_counter_origin'):
                    self.write_counter_origin = 'observer-installation-baseline'
                return
        raise Trap(f'Unknown GPIO write {address:#010x}, width={width}, value={value:#x}')

    def snapshot(self):
        return dict(registers=dict(self.registers), inputs=dict(self.inputs),
                    accepted_writes=getattr(self, 'accepted_writes', 0),
                    write_counter_origin=getattr(self, 'write_counter_origin', 'observer-installation-baseline'),
                    policy='explicit-zero-reset-latches-and-configured-input-straps',
                    physical_strap_levels='UNKNOWN')
