"""The exact second discarded STS scalar and its counted partial R/C strobe."""
from copy import deepcopy

from .opaque_sim_status import OpaqueSIMStatusRead, SIM_STACK, SIM_STACK_SIZE, SIM_ENTRY
from .provisioning import UNLOCKED_SHA256
from phoneemu.errors import Trap


ADDRESS, READ_PC, REPLACE_PC, GATE_PC = 0x80140014, 0x0817EE4C, 0x0817EE4E, 0x0817EE50
CODE_WINDOWS = ((0x0817EDE0, 0xA4), (0x0817F1C8, 0x1E0),
                (0x080F6DE8, 0x18C), (0x080F6AF8, 0x30))
KNOWN_MASK, UNKNOWN_MASK = 0x0122, 0xFEDD


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 second discarded SIM status read: ' + detail)


def _same(left, right):
    if type(left) is not type(right):
        return False
    if isinstance(left, dict):
        return left.keys() == right.keys() and all(_same(left[key], right[key]) for key in left)
    if isinstance(left, (list, tuple)):
        return len(left) == len(right) and all(_same(a, b) for a, b in zip(left, right))
    return left == right


class OpaqueSIMSecondStatusRead(OpaqueSIMStatusRead):
    def __init__(self, firmware_data, *, memory_read, sim_snapshot, registers,
                 first_status_snapshot, record_strobe, enabled=False):
        if not callable(first_status_snapshot) or not callable(record_strobe):
            raise ValueError('Second SIM status discard requires first-read provenance and an owner strobe callback')
        super().__init__(firmware_data, memory_read=memory_read, sim_snapshot=sim_snapshot,
                         registers=registers, enabled=enabled)
        self._first, self._record = first_status_snapshot, record_strobe
        self._first_proof = None

    def _context(self, sp):
        _guard(type(sp) is int and not sp & 3 and SIM_STACK <= sp < sp + 0x80 <= SIM_STACK + SIM_STACK_SIZE,
               'native second-status frame is outside the SIM task stack')
        frame = self._ordinary(sp, 0x80)
        _guard(all(int.from_bytes(frame[offset:offset + 4], 'little') == target
            for offset, target in ((0x0C, 0x0817F239), (0x4C, 0x080F6EE1), (0x7C, 0x080F6B1D))),
            'native second-status caller chain changed')
        task = self._ordinary(self._word(0x40006594), 0x60)
        word = lambda offset: int.from_bytes(task[offset:offset + 4], 'little')
        _guard(word(0xC) == 0x5441534B and task[0x10:0x14] == b'SIM\0'
            and word(0x24) == SIM_STACK and word(0x30) == SIM_STACK_SIZE and word(0x5C) == SIM_ENTRY,
            'current native TASK is not the observed SIM entry/stack')
        for window in CODE_WINDOWS:
            self._unchanged(*window)
        return frame

    def _proof_now(self):
        first = self._first()
        _guard(self._matches(first, dict(enabled=True, firmware_sha256=UNLOCKED_SHA256,
            issued=True, sequence_pending=False, completed=True, admitted_reads=1,
            completed_discards=1, read_clear_strobes=1, address=ADDRESS, read_pc=0x0822C0A4,
            clobber_gate=0x0822C0A8, frame_sp=0x2471C, physical_status_known_mask=0)),
            'the genuine completed first status read is required, never inferred from a status value')
        state = self._sim()
        _guard(self._matches(state, dict(base=0x80140000, access_width=2, irq_enable=0x122,
            disable_writes=1, last_write_pc=0x080F6EB4, accepted_active_commands=3,
            status_pending_atr_clock_completion_and_data='UNKNOWN; unsupported')),
            'the actual enabled subset and unchanged unsupported status engine are required')
        requirements = (
            ('control_knowledge', dict(address=0x80140000, known_mask=3, known_value=0, accepted_writes=0)),
            ('interrupt_mask', dict(enabled=True, requests=1, value=0x122, last_write_pc=0x0817EE4A)),
            ('status_eligibility', dict(known_mask=KNOWN_MASK, known_value=0, unknown_mask=UNKNOWN_MASK,
                                        clear_strobe_epoch=1, last_strobe_pc=0x0822C0A4)),
            ('configuration', dict(enabled=True, value=3, reads=2, writes=3, last_write_pc=0x0817EE3C)),
            ('handshake_configuration', dict(enabled=True, requests=1, last_write_pc=0x0817EE3C, value=3)),
            ('timeout_request', dict(enabled=True, requests=1, disable_requests=1,
                last_write_pc=0x0822C0AA, last_disable_write_pc=0x0817EE3C,
                last_requested_enable=False, pending_execution_unimplemented=True)),
            ('fifo', dict(enabled=True, count=0, flush_writes=2, reads=0, last_write_pc=0x0817EE3E)),
            ('tide_configuration', dict(enabled=True, value=1, reads=1, writes=1, last_write_pc=0x081A9B94)),
            ('retry_limits', dict(enabled=True, value=0x0101, reads=2, writes=2, last_write_pc=0x0817EE26)),
            ('baud_rate', dict(enabled=True, value=0x05D1, writes=1)),
            ('waiting_time', dict(enabled=True, value=0x09D4, writes=1)),
        )
        _guard(all(self._matches(state.get(name), expected) for name, expected in requirements),
               'native prefix, partial status eligibility or old strobe history changed')
        return deepcopy(first), deepcopy(state)

    def read_override(self, address, width, *, pc, sp, r2=None):
        if not self.enabled or address != ADDRESS or self._issued:
            return None
        _guard(type(address) is int and type(width) is int and width == 2
            and type(pc) is int and pc == READ_PC,
            'only the exact second native status halfword read is supported')
        entry = tuple(self._regs(index) for index in range(15))
        expected = {0: 0x122, 1: 0, 2: 0x80140020, 3: 1, 4: 0x80140000,
                    5: 0x67B7C, 6: 1, 7: 0x67D2C, 10: SIM_STACK,
                    11: SIM_STACK + SIM_STACK_SIZE - 4, 13: sp, 14: 0x0817EE47}
        _guard(all(type(value) is int and 0 <= value <= 0xFFFFFFFF for value in entry)
            and all(entry[index] == value for index, value in expected.items())
            and type(self._regs(15)) is int and self._regs(15) == READ_PC
            and (r2 is None or type(r2) is int and r2 == entry[2]),
            'native second-status register context changed')
        frame = self._context(sp)
        first, before = self._proof_now()
        self._record(pc=READ_PC)  # Exactly one owner metadata update for this actual native read strobe.
        expected_state = deepcopy(before)
        expected_state['status_eligibility'].update(clear_strobe_epoch=2, last_strobe_pc=READ_PC)
        _guard(_same(self._sim(), expected_state),
               'owner did not count only the second actual strobe while retaining partial unknown status')
        self._entry, self._frame, self._proof, self._first_proof, self._sp = entry, frame, expected_state, first, sp
        self._issued, self._next = True, REPLACE_PC
        return 0  # A bounded representative; unknown bits are never learned from this value.

    def observe_instruction(self, pc, *, r0=None, r1=None, r2=None, cpsr=None, sp=None):
        if not self.sequence_pending:
            return
        _guard(type(pc) is int and pc == self._next and sp == self._sp
            and type(self._regs(15)) is int and self._regs(15) == pc,
            'native second-status discard diverged before its known replacement')
        self._unchanged(pc, 2)
        target = 0 if pc == REPLACE_PC else self._entry[5]
        _guard(type(r0) is int and r0 == target and self._regs(0) == target
            and type(r1) is int and r1 == self._entry[1] and type(r2) is int and r2 == self._entry[2]
            and all(type(self._regs(index)) is int and self._regs(index) == self._entry[index]
                    for index in range(1, 15)),
            'opaque scalar or unrelated registers escaped before the known replacement')
        _guard(type(cpsr) is int and cpsr & 0xF00000FF == 0x33,
               'native ADDS replacement did not establish the known flags/task mode')
        _guard(self._ordinary(self._sp, 0x80) == self._frame and _same(self._sim(), self._proof)
            and _same(self._first(), self._first_proof),
            'native frame, authoritative partial status or old first-read history changed')
        if pc == REPLACE_PC:
            self._flags, self._next = cpsr, GATE_PC
        else:
            _guard(cpsr == self._flags, 'known ADDS flags or task control changed')
            self._next = None

    def observe_guest_write(self, address, size, value, *, pc):
        _guard(not self.sequence_pending, 'unexpected guest write during the store-free second-status discard')

    def write_override(self, address, width, value, *, pc, sp=None):
        _guard(not self.sequence_pending, 'unexpected Board write during the store-free second-status discard')
        return False

    def snapshot(self):
        return dict(policy='EMULATOR POLICY: exact second discarded SIM status scalar and counted partial R/C strobe',
            enabled=self.enabled, firmware_sha256=UNLOCKED_SHA256, issued=self._issued,
            sequence_pending=self.sequence_pending, completed=self._issued and not self.sequence_pending,
            address=ADDRESS, read_pc=READ_PC, clobber_gate=GATE_PC,
            admitted_reads=int(self._issued), completed_discards=int(self._issued and not self.sequence_pending),
            frame_sp=self._sp, representative=0 if self._issued else None,
            owner_clear_strobe_epoch=2 if self._issued else None,
            modeled_status_known_mask=KNOWN_MASK if self._issued else None,
            modeled_status_unknown_mask=UNKNOWN_MASK if self._issued else None,
            physical_status_known_mask=0,
            eligibility_classification='STRONG INFERENCE: bounded inactive virtual model; no measured/recovered physical status',
            read_clear_scope='only actual second strobe epoch/PC recorded; prior partial mask/value and all other unknowns preserved',
            effects='no full status/reset word, new card/ATR/RX input, timeout/completion or IRQ')
