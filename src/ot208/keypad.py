"""Physical contact bitmap transport; guest firmware owns all key mappings.

CONFIRMED native paths read halfword matrix banks +4/+8/+0xC active low and
test halfword status bit0. Initialization writes halfword +0x10. The virtual
board marks a contact valid immediately while any contact is pressed; physical
wiring, debounce duration and electrical status details remain UNKNOWN.
"""
from collections import deque

from phoneemu.errors import Trap


BASE = 0x80110000


class Keypad:
    def __init__(self, on_change=None, *, base=BASE):
        if on_change is not None and not callable(on_change):
            raise ValueError('on_change must be callable or None')
        if type(base) is not int or base < 0 or base & 3 or base > 0xFFFFFFFF - 0x10:
            raise ValueError('keypad base must be word aligned within the 32-bit address space')
        self.on_change = on_change
        self.base = base
        self.pressed = set()
        self.config = 0
        self.edge_count = 0
        self.recent_edges = deque(maxlen=64)

    @staticmethod
    def _contact(contact):
        if type(contact) is not int or not 0 <= contact < 35:
            raise ValueError('matrix contact must be an integer in 0..34')
        return contact

    def _change(self, contact, pressed):
        contact = self._contact(contact)
        if (contact in self.pressed) == pressed:
            return False
        if pressed:
            self.pressed.add(contact)
        else:
            self.pressed.remove(contact)
        self.edge_count += 1
        self.recent_edges.append(dict(contact=contact, pressed=pressed, sequence=self.edge_count))
        if self.on_change is not None:
            self.on_change(contact, pressed)
        return True

    def press(self, contact):
        return self._change(contact, True)

    def release(self, contact):
        return self._change(contact, False)

    def matrix(self, bank):
        if type(bank) is not int or not 0 <= bank < 3:
            raise ValueError('keypad bank must be an integer in 0..2')
        value = 0xFFFF
        for contact in self.pressed:
            if contact // 16 == bank:
                value &= ~(1 << (contact % 16))
        return value

    def _reject(self, address, width, operation, value=None):
        raise Trap(f'Unsupported OT208 keypad {operation}: address={address!r}, '
                   f'width={width!r}, value={value!r}')

    def read(self, address, width):
        if type(address) is not int or type(width) is not int or width != 2:
            self._reject(address, width, 'read')
        offset = address - self.base
        if offset == 0:
            return int(bool(self.pressed))
        if offset in (4, 8, 0x0C):
            return self.matrix(offset // 4 - 1)
        if offset == 0x10:
            return self.config
        self._reject(address, width, 'read')

    def write(self, address, width, value):
        if (type(address) is not int or address != self.base + 0x10 or
                type(width) is not int or width != 2 or type(value) is not int or
                not 0 <= value <= 0xFFFF):
            self._reject(address, width, 'write', value)
        self.config = value

    def snapshot(self):
        return dict(pressed=sorted(self.pressed), matrix=[self.matrix(bank) for bank in range(3)],
                    status=int(bool(self.pressed)), config=self.config, edge_count=self.edge_count,
                    recent_edges=[dict(edge) for edge in self.recent_edges],
                    policy='active-low35-contacts; immediate-valid-while-any-pressed',
                    physical_wiring_and_debounce='UNKNOWN')
