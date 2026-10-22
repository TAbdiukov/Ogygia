"""Optional, caller-independent virtual halfword data input.

No status/ready value, timing, correction, digest or native result is supplied.
"""
from phoneemu.errors import Trap

POLICY = 'ot756-general-f804-halfword-input-v2'
# Historical binary/fixture anchors below are not read permissions.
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
        from .board import Board
        from .rom_library import RomLibrary
        if type(self) is not PropertyWordInput or set(vars(self)) != {'machine'}:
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
                or type(board) is not Board or board.machine is not machine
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
        machine = self.machine
        if (machine.remapped is not True or machine.pending is not None
                or machine.device_transaction is not None):
            self._fail('remapped image required without unfinished assist or active bus transaction')
        library._image()
        return word

    def write(self, address, width, value):
        self._fail('no property write or command is defined')

    def summary(self):
        word, _ = self._configuration()
        return dict(policy=POLICY, enabled=word is not None,
                    address=ADDRESS, width=2, stateless=True,
                    limitation='Configured virtual data, not RNG/status/ready; physical identity and other registers remain unknown')
