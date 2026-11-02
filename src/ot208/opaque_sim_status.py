"""One exact discarded SIM status read; no physical status/reset or reply."""
from copy import deepcopy
import hashlib

from phoneemu.errors import Trap
from .provisioning import UNLOCKED_SHA256


ADDRESS, CONFIGURATION, SIM_BASE = 0x80140014, 0x80140004, 0x80140000
READ_PC, RELOAD_PC, GATE_PC = 0x0822C0A4, 0x0822C0A6, 0x0822C0A8
CODE_WINDOWS = ((0x0822C07C, 0x4C), (0x080F6DE8, 0x18C), (0x080F6AF8, 0x30))
SIM_ENTRY, SIM_STACK, SIM_STACK_SIZE = 0x0816C711, 0x24060, 0x800


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 discarded SIM status read: ' + detail)


class OpaqueSIMStatusRead:
    """A default-off, one-use scalar discard in the observed quiet SIM task.

    The read strobe is recorded, including the physical R/C caveat. No status
    lane is learned, no pending latch is fabricated/cleared and no IRQ occurs.
    Future active SIM behavior cannot use this guard as a status/reset model.
    """
    def __init__(self, firmware_data, *, memory_read, sim_snapshot, registers, enabled=False):
        if type(enabled) is not bool:
            raise ValueError('Opaque SIM status enable must be boolean')
        if not isinstance(firmware_data, (bytes, bytearray, memoryview)):
            raise ValueError('Opaque SIM status requires the external unlocked image')
        self._image = bytes(firmware_data)
        if len(self._image) != 0x400000 or hashlib.sha256(self._image).hexdigest() != UNLOCKED_SHA256:
            raise ValueError('Opaque SIM status unlocked image identity mismatch')
        if any(not callable(callback) for callback in (memory_read, sim_snapshot, registers)):
            raise ValueError('Opaque SIM status requires ordinary memory, authoritative SIM state and registers')
        self.enabled, self._read, self._sim, self._regs = enabled, memory_read, sim_snapshot, registers
        self._issued = False
        self._next = self._sp = self._frame = self._entry = self._proof = self._flags = None

    @property
    def sequence_pending(self):
        return self._next is not None

    @staticmethod
    def _matches(state, expected):
        return isinstance(state, dict) and all(type(state.get(key)) is type(value) and state[key] == value
                                               for key, value in expected.items())

    def _ordinary(self, address, size):
        _guard(type(address) is int and type(size) is int and size > 0
            and any(start <= address < address + size <= end for start, end in (
                (0, 0x100000), (0x08000000, 0x08400000), (0x40000000, 0x4000A000))),
            'guard source is outside bounded ordinary memory')
        data = self._read(address, size)
        _guard(isinstance(data, (bytes, bytearray, memoryview)) and len(data) == size,
               'ordinary memory capture is incomplete')
        return bytes(data)

    def _word(self, address):
        return int.from_bytes(self._ordinary(address, 4), 'little')

    def _unchanged(self, address, size):
        _guard(self._ordinary(address, size) == self._image[address - 0x08000000:address - 0x08000000 + size],
               'native helper, caller or literal pool changed')

    def _context(self, sp):
        _guard(type(sp) is int and not sp & 3 and SIM_STACK <= sp < sp + 0x38 <= SIM_STACK + SIM_STACK_SIZE,
               'native SIM frame is outside the observed task stack')
        frame = self._ordinary(sp, 0x38)
        _guard(int.from_bytes(frame[4:8], 'little') == 0x080F6EC9
            and int.from_bytes(frame[0x34:0x38], 'little') == 0x080F6B1D,
            'native timeout-programming caller chain changed')
        pointer = self._word(0x40006594)
        task = self._ordinary(pointer, 0x60)
        word = lambda offset: int.from_bytes(task[offset:offset + 4], 'little')
        _guard(word(0xC) == 0x5441534B and task[0x10:0x14] == b'SIM\0'
            and word(0x24) == SIM_STACK and word(0x30) == SIM_STACK_SIZE and word(0x5C) == SIM_ENTRY,
            'current native TASK is not the observed SIM entry/stack')
        for window in CODE_WINDOWS:
            self._unchanged(*window)
        return frame

    def _proof_now(self):
        state = self._sim()
        _guard(self._matches(state, dict(base=SIM_BASE, access_width=2, irq_enable=0,
            disable_writes=1, last_write_pc=0x080F6EB4, accepted_active_commands=0,
            status_pending_atr_clock_completion_and_data='UNKNOWN; unsupported')),
            'authoritative SIM owner must retain IRQ disable and no accepted active commands')
        _guard(self._matches(state.get('configuration'), dict(enabled=True, address=CONFIGURATION,
            value=0, reads=1, writes=1, last_write_pc=0x0822C08C)),
            'the actual disabled CONF zero write is required before the discarded read')
        _guard(self._matches(state.get('baud_rate'), dict(enabled=True, address=SIM_BASE + 8,
            value=0x05D1, writes=1, last_write_pc=0x0817F6C0)),
            'the actual native BRR05D1 write is required')
        _guard(self._matches(state.get('waiting_time'), dict(enabled=True, address=SIM_BASE + 0x48,
            value=0x09D4, writes=1, last_write_pc=0x0822C09A)),
            'the actual native WTIME09D4 write is required')
        return deepcopy(state)

    def read_override(self, address, width, *, pc, sp, r2=None):
        if not self.enabled or address != ADDRESS or self._issued:
            return None
        _guard(type(address) is int and type(width) is int and width == 2
            and type(pc) is int and pc == READ_PC and type(r2) is int and r2 == 0x80,
            'only the exact first discarded native status halfword is supported')
        entry = tuple(self._regs(index) for index in range(15))
        expected = {0: 0x09D4, 1: CONFIGURATION, 2: 0x80, 3: SIM_BASE,
                    4: 0xFFFF, 5: SIM_BASE, 6: 4, 7: 0x67CFC,
                    10: SIM_STACK, 11: SIM_STACK + SIM_STACK_SIZE - 4,
                    13: sp, 14: 0x080F6EC9}
        _guard(all(type(value) is int and 0 <= value <= 0xFFFFFFFF for value in entry)
            and all(entry[index] == value for index, value in expected.items())
            and type(self._regs(15)) is int and self._regs(15) == READ_PC,
            'native SIM timeout-programming registers changed')
        frame, proof = self._context(sp), self._proof_now()
        self._entry, self._frame, self._proof, self._sp = entry, frame, proof, sp
        self._issued, self._next = True, RELOAD_PC
        return 0  # Opaque representative only; not a physical status/reset claim.

    def observe_instruction(self, pc, *, r0=None, r1=None, r2=None, cpsr=None, sp=None):
        if not self.sequence_pending:
            return
        _guard(type(pc) is int and pc == self._next and sp == self._sp
            and type(self._regs(15)) is int and self._regs(15) == pc,
            'native scalar discard diverged before the unconditional CONF reload')
        self._unchanged(pc, 2)
        _guard(type(r0) is int and r0 == self._entry[0]
            and type(r1) is int and r1 == self._entry[1]
            and type(r2) is int and r2 == self._entry[2]
            and all(type(self._regs(index)) is int and self._regs(index) == self._entry[index]
                    for index in range(15) if index != 3)
            and type(self._regs(3)) is int and self._regs(3) == 0,
            'unknown scalar escaped or another native register changed')
        _guard(type(cpsr) is int and cpsr & 0xF00000FF == 0xA0000033,
               'known native SUBS flags or Thumb task mode changed')
        _guard(self._ordinary(self._sp, 0x38) == self._frame,
               'store-free discard changed its ordinary native caller frame')
        current = self._sim()
        if pc == RELOAD_PC:
            _guard(current == self._proof, 'authoritative SIM state changed before the actual CONF reload')
            self._flags, self._next = cpsr, GATE_PC
        else:
            expected = deepcopy(self._proof)
            expected['configuration']['reads'] += 1
            _guard(current == expected and cpsr == self._flags,
                   'actual known CONF reload or unchanged flags were not corroborated')
            self._next = None

    def observe_guest_write(self, address, size, value, *, pc):
        _guard(not self.sequence_pending, 'unexpected guest write during the store-free status discard')

    def write_override(self, address, width, value, *, pc, sp=None):
        _guard(not self.sequence_pending, 'unexpected Board write during the store-free status discard')
        return False

    def snapshot(self):
        return dict(policy='EMULATOR POLICY: exact first discarded SIM status read in disabled/no-active-command context',
            enabled=self.enabled, firmware_sha256=UNLOCKED_SHA256, issued=self._issued,
            sequence_pending=self.sequence_pending, completed=self._issued and not self.sequence_pending,
            address=ADDRESS, read_pc=READ_PC, clobber_gate=GATE_PC,
            admitted_reads=int(self._issued), completed_discards=int(self._issued and not self.sequence_pending),
            frame_sp=self._sp, representative=0 if self._issued else None, physical_status_known_mask=0,
            read_clear_strobes=int(self._issued),
            read_clear_scope='native strobe recorded; no modeled pending/event latches exist or are created/cleared; physical R/C effects UNKNOWN',
            physical_status_reset_card_presence_and_replies='UNKNOWN; generic status reads remain diagnostic',
            effects='no modeled status knowledge, pending-bit clear, FIFO/card/ATR data, timeout/completion or IRQ',
            persistent_unknown_ram='none; native scalar is overwritten without a store')
