"""Exact masked CONT read using only documented reset SIMON/CSTOP bits."""
from copy import deepcopy

from .opaque_sim_status import OpaqueSIMStatusRead, SIM_STACK, SIM_STACK_SIZE, SIM_ENTRY
from .provisioning import UNLOCKED_SHA256
from phoneemu.errors import Trap


ADDRESS, READ_PC, SHIFT_PC, GATE_PC = 0x80140000, 0x0817EE8A, 0x0817EE8C, 0x0817EE8E
KNOWN_MASK, UNKNOWN_MASK = 3, 0xFFFC
CODE_WINDOWS = ((0x0817EE84, 0xB4), (0x0817F1C8, 0x38), (0x0817F398, 8),
                (0x080F6DE8, 0x18C), (0x080F6AF8, 0x30))


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 masked SIM control read: ' + detail)


class OpaqueSIMControlRead(OpaqueSIMStatusRead):
    """One read, with unknown WO/reserved lanes discarded by native LSLS31.

    Shared base helpers provide exact-image validation and bounded ordinary
    memory reads only. No physical control word is learned or returned to a
    generic reader, and no activation/deactivation request is performed.
    """
    def _context(self, sp):
        _guard(type(sp) is int and not sp & 3 and SIM_STACK <= sp < sp + 0x98 <= SIM_STACK + SIM_STACK_SIZE,
               'native SIM control frame is outside its observed task stack')
        frame = self._ordinary(sp, 0x98)
        _guard(all(int.from_bytes(frame[offset:offset + 4], 'little') == target
            for offset, target in ((0x24, 0x0817F1E7), (0x64, 0x080F6EE1), (0x94, 0x080F6B1D))),
            'native controller-check caller chain changed')
        task = self._ordinary(self._word(0x40006594), 0x60)
        word = lambda offset: int.from_bytes(task[offset:offset + 4], 'little')
        _guard(word(0xC) == 0x5441534B and task[0x10:0x14] == b'SIM\0'
            and word(0x24) == SIM_STACK and word(0x30) == SIM_STACK_SIZE and word(0x5C) == SIM_ENTRY,
            'current native TASK is not the observed SIM entry/stack')
        for window in CODE_WINDOWS:
            self._unchanged(*window)
        return frame

    def _proof_now(self):
        state = self._sim()
        _guard(self._matches(state, dict(base=ADDRESS, access_width=2, irq_enable=0, disable_writes=1,
            last_write_pc=0x080F6EB4, accepted_active_commands=1,
            status_pending_atr_clock_completion_and_data='UNKNOWN; unsupported')),
            'the disabled SIM owner and sole unexecuted timeout request are required')
        _guard(self._matches(state.get('control_knowledge'), dict(address=ADDRESS,
            known_mask=KNOWN_MASK, known_value=0, accepted_writes=0)),
            'SIMON/CSTOP must remain documented known reset0 with no controller write')
        _guard(self._matches(state.get('configuration'), dict(enabled=True, address=ADDRESS + 4,
            value=0x80, reads=2, writes=2, last_write_pc=0x0822C0AA)),
            'the actual sole retained timeout request changed')
        _guard(self._matches(state.get('timeout_request'), dict(enabled=True, requests=1,
            last_write_pc=0x0822C0AA, waiting_time=0x09D4, pending_execution_unimplemented=True)),
            'timeout execution/completion cannot be inferred from its request')
        _guard(self._matches(state.get('fifo'), dict(enabled=True, address=ADDRESS + 0x34,
            count=0, flush_writes=1, reads=0, last_write_pc=0x0817F1D2)),
            'the actual first native FIFO flush is required')
        _guard(self._matches(state.get('baud_rate'), dict(enabled=True, value=0x05D1, writes=1))
            and self._matches(state.get('waiting_time'), dict(enabled=True, value=0x09D4, writes=1)),
            'native baud/waiting parameters changed')
        return deepcopy(state)

    def read_override(self, address, width, *, pc, sp, r2=None):
        if not self.enabled or address != ADDRESS or self._issued:
            return None
        _guard(type(address) is int and type(width) is int and width == 2 and type(pc) is int and pc == READ_PC,
               'only the exact first native halfword masked controller read is supported')
        entry = tuple(self._regs(index) for index in range(15))
        expected = {0: 0, 1: ADDRESS + 0x20, 4: 0x67CAC, 5: 0x67CBC,
                    6: ADDRESS, 7: 4, 10: SIM_STACK, 11: SIM_STACK + SIM_STACK_SIZE - 4,
                    13: sp, 14: 0x0817F1E7}
        _guard(all(type(value) is int and 0 <= value <= 0xFFFFFFFF for value in entry)
            and all(entry[index] == value for index, value in expected.items())
            and type(self._regs(15)) is int and self._regs(15) == READ_PC
            and (r2 is None or type(r2) is int and r2 == entry[2]),
            'native SIM controller-check register context changed')
        frame, proof = self._context(sp), self._proof_now()
        self._entry, self._frame, self._proof, self._sp = entry, frame, proof, sp
        self._issued, self._next = True, SHIFT_PC
        return 0  # Unknown bits2..15 are represented only until native LSLS31.

    def observe_instruction(self, pc, *, r0=None, r1=None, r2=None, cpsr=None, sp=None):
        if not self.sequence_pending:
            return
        _guard(type(pc) is int and pc == self._next and sp == self._sp
            and type(self._regs(15)) is int and self._regs(15) == pc,
            'native controller-read scalar diverged before its bit mask')
        self._unchanged(pc, 2)
        _guard(type(r0) is int and r0 == 0 and self._regs(0) == 0
            and type(r1) is int and r1 == self._entry[1] and type(r2) is int and r2 == self._entry[2]
            and all(type(self._regs(index)) is int and self._regs(index) == self._entry[index]
                    for index in range(1, 15)), 'masked scalar or unrelated native registers changed')
        _guard(type(cpsr) is int and 0 <= cpsr <= 0xFFFFFFFF and cpsr & 0xFF == 0x33,
               'native Thumb SIM task mode changed')
        _guard(self._ordinary(self._sp, 0x98) == self._frame and self._sim() == self._proof,
               'store-free control read changed its frame or authoritative SIM state')
        if pc == SHIFT_PC:
            self._flags, self._next = cpsr, GATE_PC
        else:
            _guard(cpsr == ((self._flags & ~0xE0000000) | 0x40000000),
                   'LSLS31 did not discard unknown lanes and establish known NZC while preserving V')
            self._next = None

    def observe_guest_write(self, address, size, value, *, pc):
        _guard(not self.sequence_pending, 'unexpected guest write during the store-free masked control read')

    def write_override(self, address, width, value, *, pc, sp=None):
        _guard(not self.sequence_pending, 'unexpected Board write during the store-free masked control read')
        return False

    def snapshot(self):
        return dict(policy='EMULATOR POLICY: exact masked SIM_CONT reset-field read; no complete physical word',
            enabled=self.enabled, firmware_sha256=UNLOCKED_SHA256, issued=self._issued,
            sequence_pending=self.sequence_pending, completed=self._issued and not self.sequence_pending,
            address=ADDRESS, read_pc=READ_PC, clobber_gate=GATE_PC,
            admitted_reads=int(self._issued), completed_discards=int(self._issued and not self.sequence_pending),
            frame_sp=self._sp, representative=0 if self._issued else None,
            physical_control_known_mask=KNOWN_MASK if self._issued else None,
            physical_control_unknown_mask=UNKNOWN_MASK if self._issued else None,
            knowledge_scope='only documented SIMON/CSTOP R/W reset0; WO/reserved read lanes remain UNKNOWN',
            status_card_presence_and_activation_completion='UNKNOWN; generic control/status accesses remain diagnostic',
            effects='no controller write, deactivation/activation, clock completion, ATR/card data, timeout result or IRQ')
