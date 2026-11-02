"""Default-off masked SIMON probe after the one native virtual failure.

Written SIMON/CSTOP latch retention is STRONG INFERENCE, not card state.
Unknown WO/reserved lanes are admitted only until the native LSLS discards them.
"""
from copy import deepcopy

from phoneemu.errors import Trap
from .opaque_sim_status import OpaqueSIMStatusRead, SIM_STACK, SIM_STACK_SIZE, SIM_ENTRY
from .provisioning import UNLOCKED_SHA256


ADDRESS, READ_PC, SHIFT_PC, GATE_PC = 0x80140000, 0x0817EE8A, 0x0817EE8C, 0x0817EE8E
KNOWN_MASK, KNOWN_VALUE, UNKNOWN_MASK = 3, 1, 0xFFFC
CODE_WINDOWS = ((0x0817EE84, 0xC0), (0x0817F1C8, 0x1F4),
                (0x080F6DE8, 0x18C), (0x080F6AF8, 0x30))


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 post-failure masked SIM control probe: ' + detail)


def _same(left, right):
    if type(left) is not type(right):
        return False
    if isinstance(left, dict):
        return left.keys() == right.keys() and all(_same(left[k], right[k]) for k in left)
    if isinstance(left, (tuple, list)):
        return len(left) == len(right) and all(_same(a, b) for a, b in zip(left, right))
    return left == right


class OpaqueSIMDeactivationProbe(OpaqueSIMStatusRead):
    """One store-free read/shift window; full RMW commands stay unsupported.

    memory_read is a named diagnostic ordinary-memory reader: the caller frame
    contains separately guarded opaque diagnostic slots. Capturing those bytes
    does not release their functional/fetch guards or establish their values.
    """
    def __init__(self, firmware_data, *, memory_read, sim_snapshot, registers,
                 failure_snapshot, diagnostic_snapshot=None, enabled=False):
        if not callable(failure_snapshot) or (diagnostic_snapshot is not None and not callable(diagnostic_snapshot)):
            raise ValueError('SIM deactivation probe requires native failure and diagnostic proof callbacks')
        if enabled and not callable(diagnostic_snapshot):
            raise ValueError('Enabled SIM deactivation probe requires completed diagnostic proof')
        super().__init__(firmware_data, memory_read=memory_read, sim_snapshot=sim_snapshot,
                         registers=registers, enabled=enabled)
        self._failure, self._diagnostic = failure_snapshot, diagnostic_snapshot
        self._failure_proof = self._diagnostic_proof = None

    @staticmethod
    def _matches(state, expected):
        return isinstance(state, dict) and all(key in state and type(state[key]) is type(value)
            and state[key] == value for key, value in expected.items())

    def _context(self, sp):
        _guard(type(sp) is int and not sp & 3 and SIM_STACK <= sp < sp + 0x98 <= SIM_STACK + SIM_STACK_SIZE,
               'native post-failure frame is outside the SIM stack')
        frame = self._ordinary(sp, 0x98)
        _guard(all(int.from_bytes(frame[o:o + 4], 'little') == value for o, value in
            ((0x24, 0x0817F343), (0x64, 0x080F6EE1), (0x94, 0x080F6B1D))),
            'the failure-branch saved caller chain changed')
        task = self._ordinary(self._word(0x40006594), 0x60)
        word = lambda offset: int.from_bytes(task[offset:offset + 4], 'little')
        _guard(word(0xC) == 0x5441534B and task[0x10:0x14] == b'SIM\0'
            and word(0x24) == SIM_STACK and word(0x30) == SIM_STACK_SIZE and word(0x5C) == SIM_ENTRY,
            'current native task is not the verified SIM task')
        _guard(self._ordinary(0x67CC8, 1) == b'\xFD' and self._word(0x67D24) == 0x20
            and self._ordinary(0x67CC1, 1) == b'\0' and self._ordinary(0x67CB1, 1) == b'\0',
            'the actual native failure result and cold failure branch are required')
        for window in CODE_WINDOWS:
            self._unchanged(*window)
        return frame

    def _proof_now(self, sp):
        state, failure, diagnostic = self._sim(), self._failure(), self._diagnostic()
        _guard(self._matches(state, dict(base=ADDRESS, access_width=2, irq_enable=0x122,
            disable_writes=1, last_write_pc=0x080F6EB4, accepted_active_commands=3,
            status_pending_atr_clock_completion_and_data='UNKNOWN; unsupported')),
            'the unchanged native SIM output prefix is required')
        requirements = (
            ('control_knowledge', dict(address=ADDRESS, known_mask=0, known_value=None, accepted_writes=1)),
            ('status_eligibility', dict(known_mask=0, known_value=None, unknown_mask=0xFFFF,
                clear_strobe_epoch=2, last_strobe_pc=0x0817EE4C, accepted_rx_producer_inputs=0)),
            ('interrupt_mask', dict(enabled=True, requests=1, value=0x122, last_write_pc=0x0817EE4A)),
            ('configuration', dict(enabled=True, value=3, reads=2, writes=3, last_write_pc=0x0817EE3C)),
            ('fifo', dict(enabled=True, count=None, flush_writes=2, reads=0, last_write_pc=0x0817EE3E)),
            ('timeout_request', dict(enabled=True, requests=1, disable_requests=1,
                last_requested_enable=False, pending_execution_unimplemented=True)),
        )
        _guard(all(self._matches(state.get(name), expected) for name, expected in requirements),
               'the actual sole controller write or unknown producer state changed')
        _guard(self._matches(failure, dict(enabled=True, firmware_sha256=UNLOCKED_SHA256,
            sequence_pending=False, native_control_read_issued=True, board_store_validated=True,
            global_store_observed=True, activation_epoch_started=True, frame_sp=sp + 0x18,
            native_request_pc=0x0817EE66, virtual_status_pc=0x0822B8E6, virtual_status_value=0x20,
            virtual_events=1, virtual_status_inputs=1, irq_asserted=False, physical_status_known_mask=0)),
            'one actual native cold1 store and consumed virtual failure20 are required')
        _guard(self._matches(diagnostic, dict(enabled=True, firmware_sha256=UNLOCKED_SHA256,
            issued=True, completed=True, sequence_pending=False, frame_sp=sp + 0x28,
            admitted_opaque_reads=2, known_configuration_reads=1, stack_writes_observed=32)),
            'the completed separate native diagnostic path is required')
        return deepcopy(state), deepcopy(failure), deepcopy(diagnostic)

    def read_override(self, address, width, *, pc, sp, r2=None):
        if not self.enabled:
            return None
        _guard(not self.sequence_pending, 'unexpected device read before the native scalar mask')
        if address != ADDRESS or pc != READ_PC or self._issued:
            return None
        _guard(type(address) is int and type(width) is int and width == 2 and type(pc) is int,
               'only the exact native controller halfword probe is supported')
        entry = tuple(self._regs(n) for n in range(15))
        expected = {0: 0, 3: 0, 4: 0x67CAC, 5: 0x67CBC, 6: ADDRESS, 7: 0x67D2C,
                    10: SIM_STACK, 11: SIM_STACK + SIM_STACK_SIZE - 4, 13: sp, 14: 0x0817F343}
        _guard(all(type(v) is int and 0 <= v <= 0xFFFFFFFF for v in entry)
            and all(entry[n] == value for n, value in expected.items())
            and type(self._regs(15)) is int and self._regs(15) == READ_PC
            and (r2 is None or type(r2) is int and r2 == entry[2]),
            'the native post-failure register context changed')
        frame = self._context(sp)
        proof, failure, diagnostic = self._proof_now(sp)
        self._entry, self._frame, self._sp, self._proof = entry, frame, sp, proof
        self._failure_proof, self._diagnostic_proof = failure, diagnostic
        self._issued, self._next = True, SHIFT_PC
        return KNOWN_VALUE  # Only written R/W bits retained; unknown2..15 die at LSLS31.

    def observe_instruction(self, pc, *, r0=None, r1=None, r2=None, cpsr=None, sp=None):
        if not self.sequence_pending:
            return
        target = 1 if pc == SHIFT_PC else 0x80000000
        _guard(type(pc) is int and pc == self._next and sp == self._sp
            and type(self._regs(15)) is int and self._regs(15) == pc,
            'the native probe diverged before its scalar mask')
        self._unchanged(pc, 2)
        _guard(type(r0) is int and r0 == target and type(self._regs(0)) is int and self._regs(0) == target
            and type(r1) is int and r1 == self._entry[1] and type(r2) is int and r2 == self._entry[2]
            and all(type(self._regs(n)) is int and self._regs(n) == self._entry[n] for n in range(1, 15)),
            'the masked scalar or an unrelated native register changed')
        _guard(type(cpsr) is int and 0 <= cpsr <= 0xFFFFFFFF and cpsr & 0xFF == 0x33,
               'native Thumb SIM task mode changed')
        _guard(self._ordinary(self._sp, 0x98) == self._frame and _same(self._sim(), self._proof)
            and _same(self._failure(), self._failure_proof) and _same(self._diagnostic(), self._diagnostic_proof),
            'store-free probe changed caller bytes or authoritative proof metadata')
        if pc == SHIFT_PC:
            self._flags, self._next = cpsr, GATE_PC
        else:
            _guard(cpsr == ((self._flags & ~0xE0000000) | 0x80000000),
                   'LSLS31 failed to establish N1/Z0/C0 while preserving V')
            self._next = None

    def observe_guest_write(self, address, size, value, *, pc):
        _guard(not self.sequence_pending, 'unexpected guest write during the store-free probe')

    def write_override(self, address, width, value, *, pc, sp=None):
        _guard(not self.sequence_pending, 'unexpected Board write during the store-free probe')
        return False

    def snapshot(self):
        return dict(enabled=self.enabled, firmware_sha256=UNLOCKED_SHA256,
            policy='bounded opaque native probe; no full CONT reply or deactivation output',
            issued=self._issued, completed=self._issued and not self.sequence_pending,
            sequence_pending=self.sequence_pending, address=ADDRESS, read_pc=READ_PC, clobber_gate=GATE_PC,
            admitted_reads=int(self._issued), completed_discards=int(self._issued and not self.sequence_pending),
            frame_sp=self._sp, representative=1 if self._issued else None,
            modeled_rw_known_mask=KNOWN_MASK if self._issued else None,
            modeled_rw_value=KNOWN_VALUE if self._issued else None,
            unknown_control_mask=UNKNOWN_MASK if self._issued else None,
            retention_classification='STRONG INFERENCE: documented R/W fields retain actual native cold1 until another accepted write/reset',
            physical_full_control_known_mask=0, physical_status_known_mask=0,
            persistent_unknown_ram='prior diagnostic taint remains owned separately; no byte learned or released',
            effects='no guest/peripheral write, controller command, SIMOFF/completion, card data, timer or IRQ')
