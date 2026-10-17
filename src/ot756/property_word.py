"""Optional virtual data input for one original task1002 register read.

No status/ready value, timing, correction, digest or native result is supplied.
"""
from phoneemu.errors import Trap

POLICY = 'ot756-task1002-owned-f804-input-v1'
ADDRESS, SITE, POST = 0x0600F804, 0x03CDA1D4, 0x03CDA1D6
BASE, CALLER_LR = 0x0600F800, 0x03CD7ED1
STACK_BASE, STACK_SIZE, ENTRY = 0x0314E948, 0xC80, 0x03CD66DB
SP = STACK_BASE+STACK_SIZE-0x100
OBJECT, EXPECTED = 0x32E40, 0x32EB4
# Only original live returns/consumed ownership fields; saved opaque r2/r6/r7
# and material/task padding are deliberately absent.
FRAME_WORDS = {4: 0, 8: EXPECTED, 0xC: OBJECT, 0x14: CALLER_LR,
               0x1C: 0x03CD6FBF, 0x34: EXPECTED, 0x38: OBJECT,
               0x3C: 0x03CD7069}
CODE = ((0x03CDA1C8, 0x70),  # includes both F800 and 5F3 literals
        (0x03CD7EC8, 0xC), (0x03CD6FA4, 0x30),
        (0x03CD7000, 0x96), (0x03CD70C6, 0xCE),
        (0x03CD72CC, 0x1C), (0x03CD66DA, 0x2EC),
        (0x03B8499C, 0x10), (0x03B486E8, 4))


class PropertyWordInput:
    def __init__(self, machine):
        self.machine = machine

    def _fail(self, reason):
        raise Trap(f'OT756 property-word input: {reason}; {self.machine.context()}')

    @staticmethod
    def handles(address):
        return type(address) is int and address == ADDRESS

    @staticmethod
    def valid_word(word):
        return word is None or type(word) is int and 0 <= word <= 0xFFFF

    def _configuration(self):
        from .profile import OT756Profile
        from .rom_library import RomLibrary
        if set(vars(self)) != {'machine'}:
            raise ValueError('Invalid stateless OT756 property-word fields')
        machine = self.machine
        board = getattr(machine, 'board', None)
        profile = getattr(machine, 'profile', None)
        library = getattr(machine, 'rom_library', None)
        if (type(profile) is not OT756Profile
                or not hasattr(profile, 'virtual_property_word')
                or not self.valid_word(profile.virtual_property_word)):
            raise ValueError('Invalid optional OT756 virtual property word')
        if (type(library) is not RomLibrary or library.machine is not machine
                or getattr(board, 'machine', None) is not machine
                or getattr(board, 'property_word', None) is not self):
            raise ValueError('Invalid OT756 property-word/library ownership')
        return profile.virtual_property_word, library

    def validate_state(self):
        # There is no mutable protocol, receipt or retired history. A restored
        # idempotent LDRH may read the same configured constant again.
        self._configuration()

    def read(self, address, width):
        if type(address) is not int or type(width) is not int or (address, width) != (ADDRESS, 2):
            self._fail('only the original aligned halfword input is defined')
        try:
            word, library = self._configuration()
        except ValueError as error:
            self._fail(str(error))
        if word is None:
            self._fail('virtual_property_word is disabled')
        machine, cpu = self.machine, self.machine.cpu
        from .interrupts import InterruptController
        irq = machine.board.interrupts
        if (machine.remapped is not True or machine.device_transaction is not None
                or type(irq) is not InterruptController or type(irq.depth) is not int
                or irq.depth != 0 or cpu.cpsr & 0x3F != 0x33
                or cpu.reg(15) != SITE or cpu.reg(14) != CALLER_LR
                or cpu.reg(13) != SP or cpu.reg(10) != STACK_BASE
                or any(cpu.reg(r) != v for r, v in ((0, BASE), (3, SP), (4, 0), (5, OBJECT)))):
            self._fail('original task1002 LDRH context/gate/transaction')
        library._image()
        library._ram(SP, 0x40, 'property native sparse frame')
        library._ram(STACK_BASE, STACK_SIZE, 'property task1002 stack')
        for address, size in CODE:
            library._original(address, size)
        u32 = machine.u32
        if (u32(0x660) != 0x1A3C or u32(0x664) != 50 or u32(0x668) != 0x40):
            self._fail('initialized native TCB pool')
        tcb = u32(0x2D30)
        if not 0x1A3C <= tcb < 0x26BC or (tcb-0x1A3C) % 0x40:
            self._fail('current TCB slot')
        library._ram(tcb, 0x40, 'property current TCB')
        if (u32(tcb+0x18) != STACK_BASE or u32(tcb+0x1C) != STACK_SIZE
                or u32(STACK_BASE) != ENTRY or machine.read(0x2D35, 1) != b'\0'):
            self._fail('initialized task1002 profile/entry outside native IRQ')
        if any(u32(SP+offset) != value for offset, value in FRAME_WORDS.items()):
            self._fail('original sparse property/material/startup lineage')
        return word

    def write(self, address, width, value):
        self._fail('no property write or command is defined')

    def summary(self):
        word, _ = self._configuration()
        return dict(policy=POLICY, enabled=word is not None,
                    address=ADDRESS, site=SITE, stateless=True,
                    limitation='Virtual data input; physical identity and other property routes remain unknown')
