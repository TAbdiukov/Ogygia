"""Provisional physical power-key action for the supported OT virtual board.

Original firmware derives the startup flags and handles the release interrupt.
This adapter supplies board inputs only; it never changes CPU or RTOS state.
"""
from phoneemu.errors import Trap

from .input import KEY_LOGICAL_CODES


class StartupPowerKey:
    SOURCE_LATCH = 0x0600080C
    SOURCE_BIT = 0x10
    CONTACT = (4, 0)
    KNOWN_KEY_CODES = frozenset((0x19, *KEY_LOGICAL_CODES.values()))
    # The UI performs a second native held-key check after low-level input
    # initialization. Releasing at 03C25802 passed the early source check but
    # selected the later, legitimate shutdown path at 03DB4D42.
    RELEASE_PC = 0x03DB4C92
    UI_ENTRY = 0x03DF07DD
    CURRENT_TASK = 0x25D4
    CODE_RANGES = ((0x03C211DC, 0x03C2133C), (0x03C1CBA0, 0x03C1CC54),
                   (0x03C0A570, 0x03C0A600),
                   (0x03DB4C5E, 0x03DB4CCC), (0x03DB4CD8, 0x03DB4CDC),
                   (0x03DB4D08, 0x03DB4D0C))

    def __init__(self, machine):
        self.machine = machine
        self.released = False
        self.release_time = None
        # The factory adapter has already verified the exact external image.
        if machine.factory_fallback is None:
            raise Trap('OT715 automatic power-on requires the guarded virtual board')
        self.code = [(start, machine.firmware.data[start - 0x03A00000:end - 0x03A00000])
                     for start, end in self.CODE_RANGES]
        self._validate()
        value, width = machine.devices.reset_values[self.SOURCE_LATCH]
        machine.devices.reset_values[self.SOURCE_LATCH] = (value | self.SOURCE_BIT, width)
        machine.keypad.set_matrix(*self.CONTACT, True)
        self.hook = machine._code_hook(self._release, self.RELEASE_PC)
        machine.trace('hle', 'startup_power_key_pressed', source_bit=self.SOURCE_BIT,
                      contact=self.CONTACT, confidence='PROVISIONAL virtual startup action',
                      **machine.context())

    def _validate(self):
        for address, expected in self.code:
            if self.machine.read(address, len(expected)) != expected:
                raise Trap(f'OT715 startup-power native code changed at {address:#010x}')

    def _release(self, uc, address, size, data):
        if self.released:
            return
        self._validate()
        cpu = self.machine.cpu
        cached_key = self.machine.read(0x0308001D, 1)[0]
        # The native UI checks the held bit. The keypad IRQ can cache a
        # navigation key while our separate power contact remains held.
        if (cpu.reg(15) != self.RELEASE_PC or cpu.cpsr & 0x3F != 0x33 or
                cpu.reg(0) != 0 or self.machine.read(0x03080010, 2) != b'\1\0' or
                cached_key not in self.KNOWN_KEY_CODES or
                self.CONTACT not in self.machine.keypad.pressed):
            raise Trap('OT715 startup-power release requires native UI held-key acceptance')
        current = self.machine.u32(self.CURRENT_TASK)
        task = next((task for task in self.machine.tasks
                     if task['tcb'] == current and task['entry'] == self.UI_ENTRY
                     and task['handle'] == 7), None)
        sp = cpu.reg(13)
        if (task is None or sp & 3 or
                not task['stack_base'] + 4 <= sp <= task['stack_base'] + task['stack_size'] - 0x28 or
                self.machine.u32(sp + 0x24) != 0x03DC3743):
            raise Trap('OT715 startup-power release requires the native UI task/callback frame')
        self.machine.keypad.set_matrix(*self.CONTACT, False)
        self.released = True
        self.release_time = self.machine.time
        self.machine.trace('hle', 'startup_power_key_released', contact=self.CONTACT, cached_key=cached_key,
                           confidence='PROVISIONAL release after native UI startup acceptance',
                           **self.machine.context())

    def snapshot(self):
        return dict(enabled=True, released=self.released, release_time=self.release_time,
                    contact=self.CONTACT, source_bit=self.SOURCE_BIT,
                    policy='virtual power-key hold through native UI startup acceptance')
