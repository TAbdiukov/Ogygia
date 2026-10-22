"""Stored address-window fields; physical engine/transfer behavior is unknown.

The original programmer uses four channels of split address fields, a packed
control halfword and an enable RMW. Storage never moves data or creates an IRQ.
"""
from phoneemu.errors import Trap

POLICY = 'ot756-general-address-field-storage-v2'
CONTROL, ENABLE = 0x06004800, 0x06004844
DESCRIPTOR, INPUT = 0x0316979C, 0x03169790
PROVIDER, PROVIDER_POINTER = 0x031697D0, 0x0316980C
ADDRESS_A, ADDRESS_B = 0x03BEB000, 0x03BFD380
RANGE_STORES = ((0x06004824, 0xB000, 0x03BB90F6),
                (0x06004834, 0x03BE, 0x03BB9100),
                (0x06004804, 0xD380, 0x03BB910A),
                (0x06004814, 0x03BF, 0x03BB9114))
TABLE_START, TABLE_RAW, TABLE_SIZE = 0x03BBBBC0, 0xBBBBC0, 0x40
CODE_SPANS = ((0x03BB90BC, 0xC8), (TABLE_START, TABLE_SIZE),
              (0x03B4CFDE, 0x48), (0x03B4D1C8, 0x10), (0x03B4D1E0, 0x38),
              (0x03B4D260, 0xC8), (0x03B4D350, 0xC), (0x03B4D41C, 0x2C),
              (0x03B4D460, 0x3E), (0x03B4D500, 8), (0x03B48DAC, 0x10))
# Original four tables enumerate sixteen fields; these constants preserve the
# finite register contract independently of any task/caller/index catalog.
ADDRESS_FIELDS = tuple(range(0x06004804, 0x06004844, 4))
REGISTERS = (CONTROL, *ADDRESS_FIELDS, ENABLE)


class WindowConfig:
    def __init__(self, machine):
        self.machine = machine
        self.firmware = None  # Excluded image proof cache, never archive authority.
        self.configuration = {ENABLE: 0}  # Existing explicit virtual reset word.

    @staticmethod
    def handles(address):
        return type(address) is int and address in REGISTERS

    def _fail(self, reason):
        raise Trap(f'OT756 address-field configuration: {reason}; {self.machine.context()}')

    def _ordinary(self, address, size, *, frame=False):
        from .machine import COPY_RANGES, LOW_RAM_END, MAIN_RAM_END
        if (type(address) is not int or address & 3 or type(size) is not int or size <= 0
                or not any(start <= address and address + size <= end
                           for start, end in ((0, LOW_RAM_END), (0x03000000, MAIN_RAM_END)))
                or not any(r.base <= address and address + size <= r.base + r.size
                           and 'r' in r.permissions and 'w' in r.permissions
                           for r in self.machine.memory.descriptors)
                or any(address < start + length and start < address + size for start, _, length in COPY_RANGES)):
            return False
        return not frame or not any(address < start + length and start < address + size
            for start, length in ((DESCRIPTOR, 0x34), (INPUT, 0xC), (PROVIDER, 0x28), (PROVIDER_POINTER, 4)))

    def _legacy_shape(self):
        if (set(vars(self)) != {'machine', 'firmware', 'configuration', 'phase', 'step', 'pending', 'owner',
                'control_token', 'retired_control_sp', 'retired_range_sp'}
                or type(self.phase) is not str or self.phase not in ('control', 'range', 'done')
                or type(self.step) is not int or not 0 <= self.step <= 5
                or type(self.configuration) is not dict
                or any(type(a) is not int or type(v) is not int for a, v in self.configuration.items())):
            raise ValueError('Invalid OT756 address-field saved shape')
        expected = {ENABLE: 1 if self.phase == 'done' else 0}
        if self.phase != 'control':
            expected[CONTROL] = 0x11
            expected.update((a, value) for a, value, _ in RANGE_STORES[:min(self.step, 4)])
        if self.configuration != expected:
            raise ValueError('Invalid OT756 stage-specific address-field backing')
        if self.phase == 'control':
            if self.step != 0 or any(v is not None for v in (self.pending, self.owner, self.control_token,
                    self.retired_control_sp, self.retired_range_sp)):
                raise ValueError('Unexpected OT756 initial address-field lease')
            return
        if (type(self.control_token) is not int or not 0 <= self.control_token < 5
                or not self._ordinary(self.retired_control_sp, 0x70, frame=True)):
            raise ValueError('Invalid OT756 retired control metadata')
        if self.phase == 'done':
            if (self.step != 5 or self.owner is not None or self.pending is not None
                    or self.retired_range_sp != self.retired_control_sp + 0x10
                    or not self._ordinary(self.retired_range_sp, 0x60, frame=True)):
                raise ValueError('Invalid OT756 retired range metadata')
            return
        if self.step > 4 or self.retired_range_sp is not None:
            raise ValueError('Invalid OT756 active address-field phase')
        if self.pending is not None and (self.step != 4 or type(self.pending) is not dict
                or set(self.pending) != {'old'} or type(self.pending['old']) is not int
                or self.pending['old'] != 0):
            raise ValueError('Invalid OT756 pending native enable RMW')
        if self.step == 0:
            if self.owner is not None or self.pending is not None:
                raise ValueError('Unexpected OT756 unstarted range lease')
        elif (type(self.owner) is not dict or set(self.owner) != {'sp', 'frame', 'outer', 'token'}
                or self.owner['sp'] != self.retired_control_sp + 0x10
                or not self._ordinary(self.owner['sp'], 0x60, frame=True)
                or type(self.owner['frame']) is not bytes or len(self.owner['frame']) != 0x50
                or type(self.owner['outer']) is not bytes or len(self.owner['outer']) != 0x10
                or type(self.owner['token']) is not int or self.owner['token'] != self.control_token):
            raise ValueError('Invalid OT756 captured range frame')


    def validate_state(self):
        from .board import Board
        from .rom_library import RomLibrary
        m = self.machine
        board, library = getattr(m, 'board', None), getattr(m, 'rom_library', None)
        if (type(self) is not WindowConfig or set(vars(self)) != {'machine', 'firmware', 'configuration'}
                or type(board) is not Board or board.machine is not m or board.window_config is not self
                or type(library) is not RomLibrary or library.machine is not m
                or type(self.configuration) is not dict or ENABLE not in self.configuration
                or any(type(address) is not int or address not in REGISTERS
                       or type(value) is not int or not 0 <= value <= 0xFFFF
                       for address, value in self.configuration.items())):
            raise ValueError('Invalid OT756 address-field storage ownership/backing')

    def _guard(self, address, width, *, write=False):
        if type(address) is not int or address not in REGISTERS or type(width) is not int or width != 2:
            self._fail('only the eighteen known aligned halfword fields are defined')
        try:
            self.validate_state()
        except ValueError as error:
            self._fail(str(error))
        m, board = self.machine, self.machine.board
        lease = m.device_transaction
        if (m.pending is not None or lease is not None and not (write
                and type(lease) is tuple and len(lease) == 3 and lease[0] is board
                and type(lease[1]) is int and type(lease[2]) is int
                and lease[1:] == (address, address+width))):
            self._fail('unfinished assist or foreign/fragmented bus transaction')
        m.rom_library._image()
        self.firmware = m.rom_library.firmware

    def read(self, address, width):
        self._guard(address, width)
        if address not in self.configuration:
            self._fail(f'field has no established reset or stored value at {address:#x}')
        return self.configuration[address]

    def write(self, address, width, value):
        if type(value) is not int or not 0 <= value <= 0xFFFF:
            self._fail('stored field requires an exact uint16')
        self._guard(address, width, write=True)
        self.configuration[address] = value

    def summary(self):
        return dict(policy=POLICY, configuration=dict(self.configuration),
                    coverage='general stored address/control/enable fields; physical engine, transfer, status and IRQ behavior UNKNOWN')
