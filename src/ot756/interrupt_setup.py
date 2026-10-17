"""Exact native setup stores and one stored mailbox-control RMW, without IRQ effects."""
from hashlib import sha256

from phoneemu.errors import Trap
from phoneemu.firmware import FirmwareImage
from .firmware import IMAGE_SHA256

POLICY = 'ot756-native-interrupt-setup-mailbox-rmw-v2'
CONTROL, GATE = 0x06006010, 0x06004008
VALUES = ((CONTROL, 0x60), (GATE, 1))
SITES = (0x03B76A74, 0x03B76A7A)
HANDLERS = ((0x3C308, 0x16BD5), (0x3C30C, 0x16E35),
            (0x3C314, 0x16E6D), (0x3C320, 0x16F69), (0x3C324, 0x16F85))
SOURCE_CONFIGURATION = ((0, 11), (1, 19), (3, 14), (6, 17), (7, 18))
UNMASKED = 0xCB
# Upper-ROM body and literal pool, followed by its original platform caller.
CODE_SPANS = ((0x03B76A1C, 0xB76A1C, 0x8C), (0x03B48D98, 0xB48D98, 0xC))
# Individually backed source0/1/3/6/7 wrappers, their helpers and literal pools.
COPIED_START, COPIED_RAW, COPIED_SIZE = 0x16BD4, 0xFD6130, 0x3E0
MAILBOX_READ, MAILBOX_WRITE, MAILBOX_LR = 0x03B726C6, 0x03B726CE, 0x03B726B9
MAILBOX_RETURN, TASK_RETURN = 0x03CD671F, 0x03B80EF3
STACK_BASE, STACK_SIZE, ENTRY = 0x0314E948, 0xC80, 0x03CD66DB
MAILBOX_FRAME_SIZE = 0x68
MAILBOX_FRAME_WORDS = (0, 4, 8, 0xC, 0x10, 0x24, 0x64)
MAILBOX_COMMAND_OFFSET = 0x38
MAILBOX_RESUME_PCS = (0x03B726C8, 0x03B726CA, 0x03B726CC, 0x03B726CE)
RING_BASE, RING_END = 0x03166B30, 0x03166E28
RING_METADATA, RING_METADATA_SIZE = 0x03166E28, 0x12
MAILBOX_CODE_SPANS = (
    (0x03B72620, 0xB72620, 0xE0),  # Complete enqueue body and literal pool.
    (0x03CD66DA, 0xCD66DA, 0x44),  # Original task entry through command BL.
    (0x03CD69FC, 0xCD69FC, 0xC),   # Task context/callback literals.
    (0x03B8499C, 0xB8499C, 0x10), # Original profile1002.
    (0x03B486E8, 0xB486E8, 4),    # Original task-record entry literal.
    (0x03C00960, 0xC00960, 0x10), (0x03C009F8, 0xC009F8, 8),
)


class InterruptSetup:
    def __init__(self, machine):
        self.machine = machine
        self.firmware = None
        # No reset value or readback is supplied: entries appear only on stores.
        self.configuration = {}
        self.step = 0
        self.owner = None
        self.retired_sp = None
        self.mailbox_phase = 'idle'
        self.mailbox_owner = None
        self.mailbox_record = None

    @staticmethod
    def handles(address):
        return address in (CONTROL, GATE)

    def _fail(self, reason):
        raise Trap(f'OT756 interrupt setup: {reason}; {self.machine.context()}')

    def _ram(self, sp):
        from .machine import COPY_RANGES, LOW_RAM_END, MAIN_RAM_END
        return (type(sp) is int and sp & 3 == 0
                and any(start <= sp and sp + 8 <= end
                        for start, end in ((0, LOW_RAM_END), (0x03000000, MAIN_RAM_END)))
                and any(region.base <= sp and sp + 8 <= region.base + region.size
                        and 'r' in region.permissions and 'w' in region.permissions
                        for region in self.machine.memory.descriptors)
                and not any(sp < start + size and start < sp + 8 for start, _, size in COPY_RANGES))

    def _code(self):
        image = getattr(self.machine, 'firmware', None)
        data, raw = getattr(image, 'data', None), getattr(image, 'file_data', None)
        immutable = type(image) is FirmwareImage and type(data) is bytes and type(raw) is bytes and data is raw
        cached = self.firmware
        if cached is not None and (type(cached) is not tuple or len(cached) != 4
                or image is not cached[0] or data is not cached[1] or raw is not cached[2]
                or immutable is not cached[3]):
            self._fail('image/raw backing identity changed')
        if cached is None or not immutable:
            if (type(data) not in (bytes, bytearray) or type(raw) not in (bytes, bytearray)
                    or type(image) is FirmwareImage and type(data) is bytes and type(raw) is bytes and data is not raw
                    or sha256(raw).hexdigest() != IMAGE_SHA256 or data is not raw and data != raw
                    or not immutable and getattr(image, 'sha256', None) != IMAGE_SHA256):
                self._fail('unsupported actual image identity')
            self.firmware = (image, data, raw, immutable)
        if getattr(self.machine, 'remapped', None) is not True:
            self._fail('native copied-handler lifetime is not active')
        for address, offset, size in CODE_SPANS + ((COPIED_START, COPIED_RAW, COPIED_SIZE),):
            original = data[offset:offset + size]
            if len(original) != size or self.machine.read(address, size) != original:
                self._fail(f'original initializer/caller/copied-handler identity at {address:#x}')

    def _frame(self, sp):
        if not self._ram(sp):
            self._fail('ordinary RAM initializer frame extent')
        frame = self.machine.read(sp, 8)
        if int.from_bytes(frame[4:8], 'little') != 0x03B48DA1:
            self._fail('original platform saved return')
        if self.owner is not None and self.owner != {'sp': sp, 'frame': frame}:
            self._fail('live initializer frame ownership changed')
        return frame

    def _installed(self):
        if any(self.machine.u32(slot) != handler for slot, handler in HANDLERS):
            self._fail('original native handler installation changed')

    def _controller(self, *, quiet):
        from .interrupts import InterruptController, SOURCE_MASK
        irq = getattr(self.machine.board, 'interrupts', None)
        if (type(irq) is not InterruptController
                or type(irq.configuration) is not list or len(irq.configuration) != 28
                or any(type(irq.configuration[source]) is not int or irq.configuration[source] != value
                       for source, value in SOURCE_CONFIGURATION)
                or type(irq.owners) is not dict or irq.owners.get(19) != 'deferred-work'
                or type(irq.initialization_control) is not int or irq.initialization_control != 0
                or type(irq.fiq_selection) is not int or irq.fiq_selection != 0
                or type(irq.depth) is not int or not 0 <= irq.depth <= 0xFFFF
                or type(irq.mask) is not int or not 0 <= irq.mask <= SOURCE_MASK
                or type(irq.causes) is not int or not 0 <= irq.causes <= SOURCE_MASK
                or quiet and (irq.depth != 0 or irq.mask & UNMASKED or irq.causes != 0)):
            self._fail('native controller configuration/unmask/gate/cause ownership')

    def _ram_extent(self, address, size):
        from .machine import COPY_RANGES, LOW_RAM_END, MAIN_RAM_END
        return (type(address) is int and type(size) is int and size > 0
                and any(start <= address and address+size <= end for start, end in
                        ((0, LOW_RAM_END), (0x03000000, MAIN_RAM_END)))
                and any(region.base <= address and address+size <= region.base+region.size
                        and 'r' in region.permissions and 'w' in region.permissions
                        for region in self.machine.memory.descriptors)
                and not any(address < start+count and start < address+size
                            for start, _, count in COPY_RANGES))

    def _word(self, address):
        if not self._ram_extent(address, 4):
            self._fail(f'mailbox ownership word outside ordinary RAM at {address:#x}')
        return int.from_bytes(self.machine.read(address, 4), 'little')

    def _mailbox_code(self):
        self._code()
        data = self.machine.firmware.data
        for address, offset, size in MAILBOX_CODE_SPANS:
            original = data[offset:offset+size]
            if len(original) != size or self.machine.read(address, size) != original:
                self._fail(f'original mailbox caller/profile/literal identity at {address:#x}')

    def _mailbox_hardware(self, *, write=False):
        board, lease = self.machine.board, self.machine.device_transaction
        owned = (write and type(lease) is tuple and len(lease) == 3
                 and lease[0] is board and type(lease[1]) is int and lease[1] == GATE
                 and type(lease[2]) is int and lease[2] == GATE+2)
        if (getattr(board, 'interrupt_setup', None) is not self or board.machine is not self.machine
                or not self.machine.remapped or lease is not None and not owned):
            self._fail('mailbox board/remap or foreign bus transaction ownership')
        self._installed()
        self._controller(quiet=False)

    def _mailbox_task(self, tcb, sp):
        if (type(tcb) is not int or type(sp) is not int or sp & 3
                or self._word(0x660) != 0x1A3C or self._word(0x664) != 0x32
                or self._word(0x668) != 0x40
                or not 0x1A3C <= tcb < 0x1A3C+0x32*0x40 or (tcb-0x1A3C) % 0x40
                or not self._ram_extent(tcb, 0x40)
                or self._word(tcb+0x18) != STACK_BASE or self._word(tcb+0x1C) != STACK_SIZE
                or not self._ram_extent(STACK_BASE, STACK_SIZE)
                or self._word(STACK_BASE) != ENTRY
                or sp != STACK_BASE+STACK_SIZE-0x70
                or not self._ram_extent(sp, MAILBOX_FRAME_SIZE)):
            self._fail(f'native1002 mailbox TCB/profile/frame ownership: tcb={tcb!r}, sp={sp!r}')

    def _mailbox_frame(self, sp):
        # The full extent is owned, but unrelated task locals/padding are not
        # inputs. Keep a canonical packet with zero holes, not a RAM dump.
        frame = bytearray(MAILBOX_FRAME_SIZE)
        words = {}
        for offset in MAILBOX_FRAME_WORDS:
            field = self.machine.read(sp+offset, 4)
            frame[offset:offset+4] = field
            words[offset] = int.from_bytes(field, 'little')
        command = self.machine.read(sp+MAILBOX_COMMAND_OFFSET, 2)
        frame[MAILBOX_COMMAND_OFFSET:MAILBOX_COMMAND_OFFSET+2] = command
        expected = {0: 2, 4: RING_BASE+2, 8: RING_END, 0xC: sp+0x38,
                    0x10: 1, 0x24: MAILBOX_RETURN, 0x64: TASK_RETURN}
        if words != expected or command != b'\x2b\x01':
            self._fail(f'original012B mailbox caller/frame changed: {words}')
        return bytes(frame)

    def _mailbox_ring(self):
        if (not self._ram_extent(RING_BASE, 2)
                or not self._ram_extent(RING_METADATA, RING_METADATA_SIZE)):
            self._fail('native mailbox ring/metadata extent')
        metadata = self.machine.read(RING_METADATA, RING_METADATA_SIZE)
        words = tuple(int.from_bytes(metadata[offset:offset+4], 'little')
                      for offset in (0, 4, 8, 12))
        payload = self.machine.read(RING_BASE, 2)
        if (words != (RING_BASE+2, RING_BASE, RING_BASE+2, RING_END)
                or metadata[16:18] != b'\x01\x00' or payload != b'\x2b\x01'):
            self._fail(f'first native012B mailbox ring ownership: words={words}, '
                       f'counts={metadata[16:18].hex()}, payload={payload.hex()}')
        return metadata, payload

    def _mailbox_owner(self, owner):
        if (type(owner) is not dict or set(owner) != {'sp', 'tcb', 'frame', 'metadata', 'payload'}
                or type(owner['sp']) is not int or type(owner['tcb']) is not int
                or type(owner['frame']) is not bytes or len(owner['frame']) != MAILBOX_FRAME_SIZE
                or type(owner['metadata']) is not bytes or len(owner['metadata']) != RING_METADATA_SIZE
                or type(owner['payload']) is not bytes or len(owner['payload']) != 2):
            self._fail('invalid captured mailbox RMW lease')
        self._mailbox_task(owner['tcb'], owner['sp'])
        frame = self._mailbox_frame(owner['sp'])
        metadata, payload = self._mailbox_ring()
        if (owner['frame'] != frame or owner['metadata'] != metadata or owner['payload'] != payload):
            self._fail('captured native mailbox frame/ring changed')

    def _mailbox_context(self, address, width, pc, *, write=False):
        c, cpu = self.machine.context(), self.machine.cpu
        if (address != GATE or type(width) is not int or width != 2
                or c['pc'] != pc or c['lr'] != MAILBOX_LR
                or c['state'] != 'Thumb' or c['mode'] != 0x13
                or cpu.reg(1) != 0x06004000
                or tuple(cpu.reg(r) for r in (4, 5, 6, 7, 10))
                   != (RING_BASE, RING_BASE+0x300, RING_BASE+0x2C0, RING_BASE+2, STACK_BASE)
                or self.machine.board.interrupts.depth != 1):
            self._fail(f'unsupported mailbox halfword RMW context at {address:#x} width={width}')
        self._mailbox_hardware(write=write)
        self._mailbox_code()
        self._mailbox_task(self._word(0x2D30), c['sp'])
        return c

    def _mailbox_structure(self):
        if type(self.mailbox_phase) is not str or self.mailbox_phase not in ('idle', 'read', 'done'):
            raise ValueError('Invalid OT756 mailbox RMW phase')
        if self.mailbox_phase == 'idle':
            if self.mailbox_owner is not None or self.mailbox_record is not None:
                raise ValueError('Unexpected OT756 initial mailbox lease/record')
            return
        if self.step != 2 or self.owner is not None:
            raise ValueError('OT756 mailbox RMW overlaps unfinished initializer')
        if self.mailbox_phase == 'read':
            if self.mailbox_record is not None or self.mailbox_owner is None:
                raise ValueError('Invalid OT756 pending mailbox lease/record')
            return
        record = self.mailbox_record
        if (self.mailbox_owner is not None or type(record) is not dict
                or set(record) != {'sp', 'tcb', 'old', 'new', 'command', 'read_pc', 'write_pc'}
                or any(type(value) is not int for value in record.values())
                or record['sp'] != STACK_BASE+STACK_SIZE-0x70
                or not 0x1A3C <= record['tcb'] < 0x1A3C+0x32*0x40
                or (record['tcb']-0x1A3C) % 0x40
                or (record['old'], record['new'], record['command'], record['read_pc'], record['write_pc'])
                   != (1, 0, 0x12B, MAILBOX_READ, MAILBOX_WRITE)):
            raise ValueError('Invalid OT756 retired mailbox scalar record')

    def _mailbox_validate(self):
        self._mailbox_structure()
        if self.mailbox_phase == 'read':
            pc, cpu = self.machine.context()['pc'], self.machine.cpu
            if (pc not in MAILBOX_RESUME_PCS
                    or cpu.reg(2) != (0 if pc == MAILBOX_WRITE else 1)
                    or pc == 0x03B726CA and cpu.reg(3) != 1
                    or pc in (0x03B726CC, MAILBOX_WRITE) and cpu.reg(3) != 0xFFFFFFFE):
                self._fail('pending mailbox read is outside original native RMW continuation')
            context = self._mailbox_context(GATE, 2, pc)
            self._mailbox_owner(self.mailbox_owner)
            if (context['sp'] != self.mailbox_owner['sp']
                    or self._word(0x2D30) != self.mailbox_owner['tcb']):
                self._fail('pending mailbox CPU/task is not the captured gated owner')

    def read(self, address, width):
        if address != GATE or self.machine.context()['pc'] != MAILBOX_READ:
            self._fail(f'readback/status unimplemented at {address:#x} width={width}')
        try:
            self.validate_state()
        except ValueError as error:
            self._fail(f'invalid mailbox state before read: {error}')
        if self.step != 2 or self.mailbox_phase != 'idle' or self.configuration.get(GATE) != 1:
            self._fail('mailbox read lacks completed native setup or repeats original012B route')
        c = self._mailbox_context(address, width, MAILBOX_READ)
        frame = self._mailbox_frame(c['sp'])
        metadata, payload = self._mailbox_ring()
        self.mailbox_owner = dict(sp=c['sp'], tcb=self._word(0x2D30), frame=frame,
                                  metadata=metadata, payload=payload)
        self.mailbox_phase = 'read'
        return self.configuration[GATE]

    def _mailbox_write(self, address, width, value):
        try:
            self._mailbox_structure()
        except ValueError as error:
            self._fail(f'invalid mailbox state before store: {error}')
        if (type(self.step) is not int or self.step != 2 or self.owner is not None
                or not self._ram(self.retired_sp) or self.mailbox_phase != 'read'
                or type(self.configuration) is not dict or self.configuration != dict(VALUES)
                or any(type(a) is not int or type(v) is not int for a, v in self.configuration.items())
                or type(value) is not int or value != 0
                or self.machine.cpu.reg(2) != value or self.machine.cpu.reg(3) != 0xFFFFFFFE):
            self._fail('mailbox store lacks native read lease or exact old&~1 result')
        c = self._mailbox_context(address, width, MAILBOX_WRITE, write=True)
        owner = self.mailbox_owner
        self._mailbox_owner(owner)
        if owner['sp'] != c['sp'] or owner['tcb'] != self._word(0x2D30):
            self._fail('mailbox writer does not own the captured frame/task')
        self.configuration[GATE] = value
        self.mailbox_record = dict(sp=owner['sp'], tcb=owner['tcb'], old=1, new=0,
                                   command=0x12B, read_pc=MAILBOX_READ, write_pc=MAILBOX_WRITE)
        self.mailbox_owner = None
        self.mailbox_phase = 'done'

    def write(self, address, width, value):
        if address == GATE and self.machine.context()['pc'] == MAILBOX_WRITE:
            return self._mailbox_write(address, width, value)
        c = self.machine.context()
        board = getattr(self.machine, 'board', None)
        if (type(self.step) is not int or not 0 <= self.step < 2
                or address != VALUES[self.step][0] or width != 2
                or type(value) is not int or value != VALUES[self.step][1]
                or c['pc'] != SITES[self.step] or c['lr'] != 0x03B76A71
                or c['state'] != 'Thumb' or c['mode'] != 0x13
                or board is None or getattr(board, 'interrupt_setup', None) is not self
                or board.machine is not self.machine
                or self.machine.cpu.reg(0) != value
                or self.machine.cpu.reg(1) != (0x06006000 if self.step == 0 else 0x06004000)):
            self._fail(f'unsupported ordered store {address:#x} width={width} value={value!r}')
        self._code()
        self._installed()
        self._controller(quiet=True)
        frame = self._frame(c['sp'])
        expected = dict(VALUES[:self.step])
        if (type(self.configuration) is not dict or self.configuration != expected
                or any(type(a) is not int or type(v) is not int for a, v in self.configuration.items())
                or self.retired_sp is not None
                or self.step == 0 and self.owner is not None
                or self.step == 1 and self.owner is None
                or self.mailbox_phase != 'idle' or self.mailbox_owner is not None
                or self.mailbox_record is not None):
            self._fail('stored pair stage/lease changed')
        if self.owner is None:
            self.owner = {'sp': c['sp'], 'frame': frame}
        self.configuration[address] = value
        self.step += 1
        if self.step == 2:
            self.retired_sp = self.owner['sp']
            self.owner = None

    def validate_state(self):
        if (set(vars(self)) != {'machine', 'firmware', 'configuration', 'step', 'owner', 'retired_sp',
                               'mailbox_phase', 'mailbox_owner', 'mailbox_record'}
                or type(self.step) is not int or not 0 <= self.step <= 2
                or type(self.configuration) is not dict
                or any(type(a) is not int or type(v) is not int for a, v in self.configuration.items())):
            raise ValueError('Invalid OT756 interrupt setup saved pair')
        self._mailbox_structure()
        expected = dict(VALUES[:self.step])
        if self.mailbox_phase == 'done':
            expected[GATE] = 0
        if self.configuration != expected:
            raise ValueError('Invalid OT756 shared interrupt/mailbox configuration')
        if self.step == 0:
            if self.owner is not None or self.retired_sp is not None:
                raise ValueError('Unexpected OT756 initial interrupt setup lease')
            return
        if self.step == 2:
            if self.owner is not None or not self._ram(self.retired_sp):
                raise ValueError('Invalid OT756 retired interrupt setup lease')
            try:
                self._mailbox_validate()
            except Trap as error:
                raise ValueError('Invalid OT756 live mailbox RMW ownership') from error
            return
        if (self.retired_sp is not None or type(self.owner) is not dict
                or set(self.owner) != {'sp', 'frame'} or not self._ram(self.owner['sp'])
                or type(self.owner['frame']) is not bytes or len(self.owner['frame']) != 8):
            raise ValueError('Invalid OT756 live interrupt setup frame')
        try:
            self._code()
            self._installed()
            self._controller(quiet=False)
            self._frame(self.owner['sp'])
        except Trap as error:
            raise ValueError('Invalid OT756 live interrupt setup ownership') from error

    def summary(self):
        owner = None if self.owner is None else dict(sp=self.owner['sp'], frame_hex=self.owner['frame'].hex())
        mailbox_owner = None if self.mailbox_owner is None else dict(
            sp=self.mailbox_owner['sp'], tcb=self.mailbox_owner['tcb'],
            frame_encoding='sparse-native-words-and-command',
            frame_hex=self.mailbox_owner['frame'].hex(),
            metadata_hex=self.mailbox_owner['metadata'].hex(), payload_hex=self.mailbox_owner['payload'].hex())
        return dict(policy=POLICY, step=self.step, configuration=dict(self.configuration),
                    owner=owner, retired_sp=self.retired_sp,
                    mailbox_phase=self.mailbox_phase, mailbox_owner=mailbox_owner,
                    mailbox_record=None if self.mailbox_record is None else dict(self.mailbox_record),
                    coverage='original setup stores and one virtual stored012B mailbox RMW; physical purpose, timing and IRQ/status effects UNKNOWN')
