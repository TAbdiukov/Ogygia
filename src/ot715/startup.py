"""Provisional physical power-key action for the supported OT virtual board.

Original firmware derives the startup flags and handles the release interrupt.
This adapter supplies board inputs only; it never changes CPU or RTOS state.
"""
from phoneemu.errors import Trap


class StartupPowerKey:
    SOURCE_LATCH = 0x0600080C
    SOURCE_BIT = 0x10
    CONTACT = (4, 0)
    RELEASE_PC = 0x03C25802
    CODE_RANGES = ((0x03C211DC, 0x03C2133C), (0x03C1CBA0, 0x03C1CC54),
                   (0x03C257F4, 0x03C25808), (0x03C0A570, 0x03C0A5A0))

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
        if (cpu.reg(15) != self.RELEASE_PC or cpu.cpsr & 0x3F != 0x33 or
                self.machine.read(0x03080010, 1) != b'\1' or
                self.machine.read(0x0308001D, 1) != b'\x19'):
            raise Trap('OT715 startup-power release requires the native held-key initialization')
        self.machine.keypad.set_matrix(*self.CONTACT, False)
        self.released = True
        self.release_time = self.machine.time
        self.machine.trace('hle', 'startup_power_key_released', contact=self.CONTACT,
                           confidence='PROVISIONAL release after native key initialization',
                           **self.machine.context())

    def snapshot(self):
        return dict(enabled=True, released=self.released, release_time=self.release_time,
                    contact=self.CONTACT, source_bit=self.SOURCE_BIT,
                    policy='virtual power-key hold through native input initialization')
