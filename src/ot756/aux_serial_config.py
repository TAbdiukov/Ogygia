"""Exact native1007 configuration, with explicitly virtual cold input values.

The physical C300 block is unidentified. Stored configuration, the consumed
BASE snapshot0 and the one discarded C314 read do not implement a transfer,
FIFO, ready flag, power transition, interrupt or physical reset value.
"""
from hashlib import sha256

from phoneemu.errors import Trap
from phoneemu.firmware import FirmwareImage
from .firmware import IMAGE_SHA256

POLICY = 'ot756-native-1007-aux-config-virtual-zero-snapshot-v1'
BASE = 0x06000800
C300, C30C, C310, C31C = 0x0600C300, 0x0600C30C, 0x0600C310, 0x0600C31C
CLOCK8, PIN81C, DISCARD = 0x06000008, 0x0600081C, 0x0600C314
CONFIG_REGISTERS = (C300, C30C, C310, C31C, CLOCK8, PIN81C)
STACK_BASE, STACK_SIZE, ENTRY = 0x0314BC28, 0x640, 0x03B3D6A1
STACK_END = STACK_BASE + STACK_SIZE
PRIMARY_SP, OUTER_SP = STACK_END - 0x88, STACK_END - 0x70
CALLBACK_BASE = 0x0316453C
CALLBACKS = (0x03B45059, 0x03B451B9, 0x03B44D6B, 0x03B44DA5)
CODE_SPANS = (
    (0x03BB938C, 0xBB938C, 0x100),
    (0x03BB972C, 0xBB972C, 0x34),
    (0x03B45FDA, 0xB45FDA, 0x64),
    (0x03B4604C, 0xB4604C, 0x24),
    (0x03B461DA, 0xB461DA, 0x1A),
    (0x03B464A0, 0xB464A0, 4),
    (0x03B3D6A0, 0xB3D6A0, 0xCA),
    (0x03B486E0, 0xB486E0, 4),
    (0x03B8490C, 0xB8490C, 0x10),
    (0x03BB9BB8, 0xBB9BB8, 0x4A),
    (0x03BB9C2C, 0xBB9C2C, 4),
)
# kind, address, original PC, address-base register/value, source register,
# expected write value. All widths are halfwords. The six cold zeros below
# are TENTATIVE virtual policy; the native field operations are binary facts.
OPERATIONS = (
    ('write', BASE, 0x03BB93A0, 1, BASE, 0, 0x200),
    ('read', C300, 0x03BB93B0, 4, C300, None, None),
    ('read', C31C, 0x03BB93B2, 4, C300, None, None),
    ('read', C30C, 0x03BB93B4, 4, C300, None, None),
    ('read', C310, 0x03BB93B6, 4, C300, None, None),
    ('read', CLOCK8, 0x03BB93BC, 5, 0x06000000, None, None),
    ('write', C310, 0x03BB93D8, 4, C300, 6, 0x100),
    ('write', CLOCK8, 0x03BB93DE, 5, 0x06000000, 0, 0x8000),
    ('write', C30C, 0x03BB93E8, 4, C300, 2, 0xA000),
    ('write', C300, 0x03BB93F0, 4, C300, 1, 0xA000),
    ('write', C300, 0x03BB93F6, 4, C300, 1, 0xA000),
    ('write', C300, 0x03BB93FC, 4, C300, 1, 0xA000),
    ('write', C300, 0x03BB9406, 4, C300, 1, 0xA010),
    ('write', C300, 0x03BB940E, 4, C300, 1, 0xA010),
    ('write', C300, 0x03BB941C, 4, C300, 1, 0xA050),
    ('write', C300, 0x03BB9422, 4, C300, 0, 0xA150),
    ('read', PIN81C, 0x03BB9426, 0, BASE, None, None),
    ('write', PIN81C, 0x03BB9432, 1, BASE, 0, 8),
    ('write', C31C, 0x03BB943A, 4, C300, 0, 0x300),
    ('write', BASE, 0x03BB944A, 0, BASE, 6, 0x100),
    ('read', C300, 0x03BB9458, 4, C300, None, None),
    ('read', C31C, 0x03BB945E, 4, C300, None, None),
    ('read', C30C, 0x03BB9464, 4, C300, None, None),
    ('read', C310, 0x03BB946A, 4, C300, None, None),
    ('read', CLOCK8, 0x03BB9470, 5, 0x06000000, None, None),
    ('read', BASE, 0x03BB9484, 0, BASE, None, None),
    ('write', BASE, 0x03B4601A, 5, BASE, 0, 0x200),
    ('read', DISCARD, 0x03B46028, 0, C300, None, None),
    ('write', BASE, 0x03B46030, 5, BASE, 0, 0x100),
)
BASE_SITES = frozenset(row[2] for row in OPERATIONS if row[1] == BASE)


class AuxSerialConfig:
    def __init__(self, machine):
        self.machine = machine
        self.firmware = None  # Excluded host-only identity proof, rebound lazily.
        self.configuration = {address: 0 for address in CONFIG_REGISTERS}
        self.step = 0
        self.owner = None
        self.retired_primary_sp = self.retired_outer_sp = None

    @staticmethod
    def handles(address):
        return address in (BASE, DISCARD, *CONFIG_REGISTERS)

    def owns_site(self, address):
        # BASE is shared with distinct cold shutdown and startup-sample routes.
        # Unknown BASE callers retain their existing strict diagnostic behavior.
        return (self.handles(address) and
                (address != BASE or self.machine.context()['pc'] in BASE_SITES))

    def _fail(self, reason):
        raise Trap(f'OT756 auxiliary configuration: {reason}; {self.machine.context()}')

    @staticmethod
    def expected_configuration(step):
        result = {address: 0 for address in CONFIG_REGISTERS}
        for kind, address, _, _, _, _, value in OPERATIONS[:step]:
            if kind == 'write' and address in result:
                result[address] = value
        return result

    def _ram(self, address, size):
        from .machine import COPY_RANGES, LOW_RAM_END, MAIN_RAM_END
        return (type(address) is int and type(size) is int and size >= 0
                and 0 <= address <= address + size <= 0x100000000
                and any(start <= address and address+size <= end for start, end in
                        ((0, LOW_RAM_END), (0x03000000, MAIN_RAM_END)))
                and any(region.base <= address and address+size <= region.base+region.size
                        and 'w' in region.permissions for region in self.machine.memory.descriptors)
                and not any(address < start+count and start < address+size
                            for start, _, count in COPY_RANGES))

    def _word(self, address):
        if not self._ram(address, 4):
            self._fail('native ownership word outside ordinary RAM')
        return int.from_bytes(self.machine.read(address, 4), 'little')

    def _image_code(self):
        image = getattr(self.machine, 'firmware', None)
        data, raw = getattr(image, 'data', None), getattr(image, 'file_data', None)
        immutable = (type(image) is FirmwareImage and type(data) is bytes
                     and type(raw) is bytes and data is raw)
        cached = self.firmware
        if cached is not None and (type(cached) is not tuple or len(cached) != 4
                or any(current is not old for current, old in
                       zip((image, data, raw, immutable), cached))):
            self._fail('image object/raw backing identity changed')
        if cached is None or not immutable:
            if (type(data) not in (bytes, bytearray) or type(raw) not in (bytes, bytearray)
                    or type(image) is FirmwareImage and type(data) is bytes
                        and type(raw) is bytes and data is not raw
                    or sha256(raw).hexdigest() != IMAGE_SHA256
                    or data is not raw and data != raw
                    or not immutable and getattr(image, 'sha256', None) != IMAGE_SHA256):
                self._fail('unsupported actual image/raw identity')
            self.firmware = (image, data, raw, immutable)
        for address, offset, size in CODE_SPANS:
            original = data[offset:offset+size]
            if len(original) != size or self.machine.read(address, size) != original:
                self._fail(f'original caller/configuration/literal identity at {address:#x}')

    def _native_tcb(self, tcb):
        if (self._word(0x660) != 0x1A3C or self._word(0x664) != 0x32
                or self._word(0x668) != 0x40 or type(tcb) is not int
                or not 0x1A3C <= tcb < 0x1A3C + 0x32*0x40
                or (tcb-0x1A3C) % 0x40 or not self._ram(tcb, 0x40)
                or not self._ram(STACK_BASE, STACK_SIZE)
                or self._word(tcb+0x18) != STACK_BASE
                or self._word(tcb+0x1C) != STACK_SIZE
                or self._word(STACK_BASE) != ENTRY):
            self._fail('native1007 TCB/pool/stack/profile ownership')

    def _hardware(self, *, kind=None, address=None, width=None):
        board = self.machine.board
        power = board.power
        transaction = self.machine.device_transaction
        # CoreMachine owns the original store's MMIO-fragment lease. Accept
        # only this exact live STRH; reads and restoration permit no lease.
        owns_write = (kind == 'write' and type(address) is int
                      and type(width) is int and width == 2
                      and type(transaction) is tuple and len(transaction) == 3
                      and transaction[0] is board
                      and type(transaction[1]) is int and transaction[1] == address
                      and type(transaction[2]) is int and transaction[2] == address+2)
        if (getattr(board, 'aux_serial_config', None) is not self or board.machine is not self.machine
                or not self.machine.remapped or transaction is not None and not owns_write
                or board.configuration.get(BASE) != 0x14
                or power.phase != 'idle' or power.owner is not None or power.pending is not None):
            self._fail('board/remap/foreign transaction or cold-power ownership')
        if (not self._ram(0x03169D90, 1) or not self._ram(0x0315F59F, 1)
                or self.machine.read(0x03169D90, 1) != b'\x01'
                or self.machine.read(0x0315F59F, 1) != b'\x01'):
            self._fail('native conditional initialization flags')

    def _callbacks(self):
        if any(self._word(CALLBACK_BASE+0x1C+4*index) != pointer
               for index, pointer in enumerate(CALLBACKS)):
            self._fail('original four callback registrations have not completed')

    def _capture(self):
        current = self._word(0x2D30)
        self._native_tcb(current)
        if not self._ram(PRIMARY_SP, 0x80):
            self._fail('native1007 full live frame is not ordinary writable RAM')
        primary = self.machine.read(PRIMARY_SP, 0x18)
        outer = self.machine.read(OUTER_SP, 0x68)
        if (int.from_bytes(primary[0x14:0x18], 'little') != 0x03B45FE9
                or int.from_bytes(outer[0x0C:0x10], 'little') != 0x03B3D769
                or int.from_bytes(outer[0x64:0x68], 'little') != 0x03B80EF3):
            self._fail('native1007 initializer/worker return frame')
        return dict(tcb=current, primary_sp=PRIMARY_SP, outer_sp=OUTER_SP,
                    primary_frame=primary, outer_frame=outer)

    def _lease(self, owner):
        if (type(owner) is not dict or set(owner) !=
                {'tcb', 'primary_sp', 'outer_sp', 'primary_frame', 'outer_frame'}
                or type(owner['primary_sp']) is not int or owner['primary_sp'] != PRIMARY_SP
                or type(owner['outer_sp']) is not int or owner['outer_sp'] != OUTER_SP
                or type(owner['outer_frame']) is not bytes or len(owner['outer_frame']) != 0x68
                or not self._ram(OUTER_SP, 0x68)
                or self.machine.read(OUTER_SP, 0x68) != owner['outer_frame']
                or int.from_bytes(owner['outer_frame'][0x0C:0x10], 'little') != 0x03B3D769
                or int.from_bytes(owner['outer_frame'][0x64:0x68], 'little') != 0x03B80EF3):
            self._fail('native outer initializer/worker lease changed')
        self._native_tcb(owner['tcb'])
        if self.step < 26:
            frame = owner['primary_frame']
            if (type(frame) is not bytes or len(frame) != 0x18
                    or not self._ram(PRIMARY_SP, 0x18)
                    or self.machine.read(PRIMARY_SP, 0x18) != frame
                    or int.from_bytes(frame[0x14:0x18], 'little') != 0x03B45FE9):
                self._fail('native primary configuration frame changed')
        elif owner['primary_frame'] is not None:
            self._fail('retired primary frame remains an active proof')
        if self.step >= 27:
            self._callbacks()

    def _structure(self):
        if (set(vars(self)) != {'machine', 'firmware', 'configuration', 'step', 'owner',
                               'retired_primary_sp', 'retired_outer_sp'}
                or type(self.step) is not int or not 0 <= self.step <= len(OPERATIONS)
                or type(self.configuration) is not dict
                or any(type(address) is not int for address in self.configuration)
                or set(self.configuration) != set(CONFIG_REGISTERS)
                or any(type(value) is not int or not 0 <= value <= 0xFFFF
                       for value in self.configuration.values())
                or self.configuration != self.expected_configuration(self.step)):
            self._fail('invalid phase-specific stored configuration')
        if self.step == 0:
            if self.owner is not None or self.retired_primary_sp is not None or self.retired_outer_sp is not None:
                self._fail('invalid reset ownership')
        elif self.step < 26:
            if self.owner is None or self.retired_primary_sp is not None or self.retired_outer_sp is not None:
                self._fail('invalid active primary ownership')
        elif self.step < len(OPERATIONS):
            if (self.owner is None or type(self.retired_primary_sp) is not int
                    or self.retired_primary_sp != PRIMARY_SP or self.retired_outer_sp is not None):
                self._fail('invalid primary retirement/outer lease')
        elif (self.owner is not None or type(self.retired_primary_sp) is not int
              or self.retired_primary_sp != PRIMARY_SP or type(self.retired_outer_sp) is not int
              or self.retired_outer_sp != OUTER_SP):
            self._fail('invalid completed ownership')

    def _context(self, kind, address, width, value=None):
        self._structure()
        context = self.machine.context()
        if (type(address) is not int or type(width) is not int or width != 2
                or context['state'] != 'Thumb' or context['mode'] != 0x13
                or self.machine.cpu.cpsr & 0x3F != 0x33
                or type(self.step) is not int or self.step >= len(OPERATIONS)):
            self._fail(f'unsupported context {kind} address={address!r} width={width} value={value!r}')
        expected = OPERATIONS[self.step]
        op, register, pc, base_reg, base_value, source_reg, write_value = expected
        if (kind != op or address != register or context['pc'] != pc
                or context['lr'] != (0x03B45FE9 if self.step == 0 else
                    0x03B46011 if self.step == 26 else 0x03BB9C01)
                or self.machine.cpu.reg(base_reg) != base_value
                or self.machine.cpu.reg(10) != STACK_BASE
                or context['sp'] != (PRIMARY_SP if self.step < 26 else OUTER_SP)
                or self.machine.board.interrupts.depth != (1 if self.step in (0, 19, 26, 28) else 0)
                or kind == 'write' and (type(value) is not int or value != write_value
                    or self.machine.cpu.reg(source_reg) != value)):
            self._fail('native ordered halfword/source/frame/gate context')
        self._image_code()
        self._hardware(kind=kind, address=address, width=width)
        owner = self._capture() if self.step == 0 else self.owner
        self._lease(owner)
        if self._word(0x2D30) != owner['tcb']:
            self._fail('configuration belongs to a different current native context')
        if self.step == 26:
            self._callbacks()
        return owner

    def _commit(self, owner, kind, address, value):
        self.owner = owner
        self.step += 1
        if self.step == 26:
            self.retired_primary_sp = owner['primary_sp']
            self.owner = dict(owner, primary_frame=None)
        elif self.step == len(OPERATIONS):
            self.retired_outer_sp = owner['outer_sp']
            self.owner = None
        self.machine.trace('aux_serial_config', 'configuration_transaction',
                           policy=POLICY, operation=kind, step=self.step,
                           operation_index=self.step-1, address=address, width=2,
                           value=value, **self.machine.context())

    def read(self, address, width):
        owner = self._context('read', address, width)
        # These two separate virtual inputs are never storage/ready semantics.
        value = 0 if address in (BASE, DISCARD) else self.configuration[address]
        self._commit(owner, 'read', address, value)
        return value

    def write(self, address, width, value):
        owner = self._context('write', address, width, value)
        if address in self.configuration:
            self.configuration[address] = value
        self._commit(owner, 'write', address, value)

    def cold_access(self):
        """Prevent a shared BASE cold-power transaction during this lease."""
        if type(self.step) is not int or self.step not in (0, len(OPERATIONS)):
            self._fail('cold power cannot overlap the native auxiliary configuration lease')

    def validate_state(self):
        try:
            self._structure()
            if (getattr(self.machine.board, 'aux_serial_config', None) is not self
                    or self.machine.board.machine is not self.machine):
                self._fail('saved configuration has foreign board ownership')
            if self.step:
                self._image_code()
            if 0 < self.step < len(OPERATIONS):
                # Current CPU PC/SP/mode/gate may belong to a legitimate delay
                # or preempting handler. Validate the captured live lease only.
                self._hardware()
                self._lease(self.owner)
        except Trap as error:
            raise ValueError('Invalid OT756 auxiliary configuration state') from error

    def summary(self):
        owner = None if self.owner is None else dict(
            tcb=self.owner['tcb'], primary_sp=self.owner['primary_sp'], outer_sp=self.owner['outer_sp'],
            primary_frame_hex=None if self.owner['primary_frame'] is None else self.owner['primary_frame'].hex(),
            outer_frame_hex=self.owner['outer_frame'].hex())
        return dict(policy=POLICY, step=self.step,
                    phase=('reset' if self.step == 0 else 'primary' if self.step < 26 else
                           'outer' if self.step < len(OPERATIONS) else 'done'),
                    configuration={f'0x{address:08X}': value for address, value in self.configuration.items()},
                    owner=owner, retired_primary_sp=self.retired_primary_sp,
                    retired_outer_sp=self.retired_outer_sp,
                    virtual_inputs=dict(cold_configuration=0, base_snapshot=0, discarded_c314=0),
                    coverage='native1007 sparse stored configuration and explicit virtual inputs; '
                             'no FIFO/transfer/status-ready/IRQ/power-transition or physical-purpose claim')
