"""One retry-initialization STS scalar, discarded by actual native ADDS.

The retired first virtual shutdown is provenance, never another status reply.
Read-strobe metadata commits only after the actual replacement instruction.
"""
from copy import deepcopy

from phoneemu.errors import Trap
from .opaque_sim_status import OpaqueSIMStatusRead, SIM_STACK, SIM_STACK_SIZE, SIM_ENTRY
from .provisioning import UNLOCKED_SHA256


ADDRESS, READ_PC, REPLACE_PC, GATE_PC = 0x80140014, 0x0817EE4C, 0x0817EE4E, 0x0817EE50
CODE_WINDOWS = ((0x0817EDE0, 0xA4), (0x0817F1C8, 0x1F4),
                (0x080F6DE8, 0x18C), (0x080F6AF8, 0x30))


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 retry discarded SIM status read: ' + detail)


def _same(left, right):
    if type(left) is not type(right):
        return False
    if isinstance(left, dict):
        return left.keys() == right.keys() and all(_same(left[k], right[k]) for k in left)
    if isinstance(left, (tuple, list)):
        return len(left) == len(right) and all(_same(a, b) for a, b in zip(left, right))
    return left == right


class OpaqueSIMRetryStatusRead(OpaqueSIMStatusRead):
    def __init__(self, firmware_data, *, memory_read, sim_snapshot, registers,
                 retry_snapshot, shutdown_snapshot, record_strobe, enabled=False):
        if any(not callable(fn) for fn in (retry_snapshot, shutdown_snapshot, record_strobe)):
            raise ValueError('SIM retry status discard requires passive retry/shutdown provenance and a strobe observer')
        super().__init__(firmware_data, memory_read=memory_read, sim_snapshot=sim_snapshot,
                         registers=registers, enabled=enabled)
        self._retry, self._shutdown, self._record = retry_snapshot, shutdown_snapshot, record_strobe
        self._retry_proof = self._shutdown_proof = None
        self._strobe_recorded = False
        self._repeated_reads = False
        self._admitted_reads = 0
        self._completed_records = []
        self._epoch_id = None

    def _record_for_current(self):
        return dict(epoch_id=self._epoch_id, issued=True, completed=True, sequence_pending=False,
            read_pc=READ_PC, clobber_gate=GATE_PC, frame_sp=self._sp,
            owner_clear_strobe_epoch=2 + self._epoch_id, admitted_reads=1, completed_discards=1,
            physical_status_known_mask=0)

    def _initialize_repeat_state(self):
        """Migrate only already-proved metadata of the previous one-use class."""
        if hasattr(self, '_completed_records'):
            return
        _guard(not self.sequence_pending, 'cannot upgrade repetition inside an active discard')
        completed = getattr(self, '_strobe_recorded', False)
        _guard(type(completed) is bool and type(self._issued) is bool,
               'legacy one-use evidence has invalid counters')
        if completed:
            _guard(self._issued and isinstance(self._proof, dict) and self._matches(self._retry_proof,
                dict(phase='status-strobe-recorded', status_read_strobes=1))
                and self._matches(self._proof.get('status_eligibility'), dict(clear_strobe_epoch=3)),
                'legacy completed first-read evidence is incomplete')
        self._repeated_reads = False
        self._admitted_reads = int(self._issued)
        self._epoch_id = 1 if self._issued else None
        self._completed_records = [self._record_for_current()] if completed else []

    def configure_repeated_reads(self, *, enabled=False):
        if type(enabled) is not bool:
            raise ValueError('SIM retry status repetition selection must be boolean')
        self._initialize_repeat_state()
        _guard(not self.sequence_pending, 'cannot change repetition inside an active discard')
        self._repeated_reads = enabled

    @staticmethod
    def _matches(state, expected):
        return isinstance(state, dict) and all(key in state and type(state[key]) is type(value)
            and state[key] == value for key, value in expected.items())

    def _context(self, sp, epoch_id):
        _guard(type(sp) is int and not sp & 3 and SIM_STACK <= sp < sp + 0x80 <= SIM_STACK + SIM_STACK_SIZE,
               'native retry-init frame is outside the SIM stack')
        frame = self._ordinary(sp, 0x80)
        _guard(all(int.from_bytes(frame[o:o + 4], 'little') == value for o, value in
            ((0xC, 0x0817F239), (0x4C, 0x080F6EE1), (0x7C, 0x080F6B1D))),
            'the native retry-init saved caller chain changed')
        _guard(self._ordinary(0x67CFB, 1) == (b'\1' if epoch_id == 1 else b'\0'),
               'the native first-worker ACK mode changed')
        task = self._ordinary(self._word(0x40006594), 0x60)
        word = lambda offset: int.from_bytes(task[offset:offset + 4], 'little')
        _guard(word(0xC) == 0x5441534B and task[0x10:0x14] == b'SIM\0'
            and word(0x24) == SIM_STACK and word(0x30) == SIM_STACK_SIZE and word(0x5C) == SIM_ENTRY,
            'the current native task is not the verified SIM task')
        for window in CODE_WINDOWS:
            self._unchanged(*window)
        return frame

    def _proof_now(self, sp, epoch_id):
        state, retry, shutdown = self._sim(), self._retry(), self._shutdown()
        count = 2 + 2 * epoch_id
        config, flushes = ((0x43, 4), (0x40, 7), (0, 9))[epoch_id - 1]
        limits, limit_writer = (0x101, 0x0817EE26) if epoch_id == 1 else (0, 0x0817EE36)
        _guard(self._matches(state, dict(base=0x80140000, access_width=2, irq_enable=0x122,
            disable_writes=1, last_write_pc=0x080F6EB4, accepted_active_commands=3,
            status_pending_atr_clock_completion_and_data='UNKNOWN; unsupported')),
            'the actual retry IRQ122 and unsupported physical status are required')
        requirements = (
            ('control_knowledge', dict(address=0x80140000, known_mask=0, known_value=None, accepted_writes=3 * epoch_id)),
            ('status_eligibility', dict(known_mask=0, known_value=None, unknown_mask=0xFFFF,
                clear_strobe_epoch=1 + epoch_id, last_strobe_pc=READ_PC, accepted_rx_producer_inputs=0)),
            ('retry_limits', dict(enabled=True, value=limits, reads=count, writes=count, last_write_pc=limit_writer)),
            ('configuration', dict(enabled=True, value=config, reads=2, writes=3 + epoch_id, last_write_pc=0x0817EE3C)),
            ('fifo', dict(enabled=True, count=None, flush_writes=flushes, reads=0, last_write_pc=0x0817EE3E)),
            ('tide_configuration', dict(enabled=True, value=1, reads=1 + epoch_id, writes=1 + epoch_id, last_write_pc=0x081A9B94)),
            ('interrupt_mask', dict(enabled=True, requests=1, value=0x122, last_write_pc=0x0817EE4A)),
            ('handshake_configuration', dict(enabled=True, requests=1)),
            ('timeout_request', dict(enabled=True, requests=1, disable_requests=1,
                last_requested_enable=False, pending_execution_unimplemented=True)),
        )
        _guard(all(self._matches(state.get(name), expected) for name, expected in requirements),
               'the new passive reconfiguration or cumulative producer history changed')
        _guard(self._matches(retry, dict(enabled=True, firmware_sha256=UNLOCKED_SHA256,
            phase='irq-mask-retained', frame_sp=sp, retry_writes=2 * epoch_id, configuration_writes=epoch_id,
            fifo_flush_writes=(1, 3, 4)[epoch_id - 1], tide_writes=epoch_id,
            irq_mask_writes=epoch_id, status_read_strobes=epoch_id - 1)),
            'one genuine passive retry ledger at its IRQ boundary is required')
        _guard(('epoch_id' not in retry and epoch_id == 1 and not self._repeated_reads)
            or self._matches(retry, dict(epoch_id=epoch_id)),
            'the passive ledger ID must match this strictly ordered native epoch')
        _guard(self._matches(shutdown, dict(enabled=True, firmware_sha256=UNLOCKED_SHA256,
            phase='retired', sequence_pending=False, frame_sp=sp - 0x18, activation_frame_sp=sp,
            control_read_inputs=2, virtual_events=1, virtual_status_inputs=1, irq_asserted=False,
            cleanup_flush_writes=1, cleanup_gate=0x0817EF12,
            cleanup_ram_stores_observed=2, cleanup_origin_global_observed=True,
            native_result3_verified=True, retired_after_cleanup=True)),
            'the immutable completed first shutdown/cleanup is required, not a replayed status40')
        return deepcopy(state), deepcopy(retry), deepcopy(shutdown)

    def read_override(self, address, width, *, pc, sp, r2=None):
        if not self.enabled:
            return None
        _guard(not self.sequence_pending, 'unexpected device read before the native scalar replacement')
        if address != ADDRESS or pc != READ_PC:
            return None
        self._initialize_repeat_state()
        if self._issued and not self._repeated_reads:
            return None
        _guard(type(address) is int and type(width) is int and width == 2 and type(pc) is int,
               'only the exact native retry status halfword is prepared')
        epoch_id = len(self._completed_records) + 1
        _guard(epoch_id <= 3 and self._admitted_reads == len(self._completed_records),
               'repeated, unfinished or excess retry status read')
        entry = tuple(self._regs(n) for n in range(15))
        expected = {0: 0x122, 1: 0, 2: 0x80140020, 3: 1 if epoch_id == 1 else 0, 4: 0x80140000,
                    5: 0x67B7C, 6: 1, 7: 0x67D2C, 10: SIM_STACK,
                    11: SIM_STACK + SIM_STACK_SIZE - 4, 13: sp, 14: 0x0817EE47}
        _guard(all(type(v) is int and 0 <= v <= 0xFFFFFFFF for v in entry)
            and all(entry[n] == value for n, value in expected.items())
            and type(self._regs(15)) is int and self._regs(15) == READ_PC
            and (r2 is None or type(r2) is int and r2 == entry[2]),
            'native retry-init registers changed')
        frame = self._context(sp, epoch_id)
        proof, retry, shutdown = self._proof_now(sp, epoch_id)
        self._entry, self._frame, self._sp = entry, frame, sp
        self._proof, self._retry_proof, self._shutdown_proof = proof, retry, shutdown
        self._issued, self._strobe_recorded, self._next = True, False, REPLACE_PC
        self._epoch_id = epoch_id
        self._admitted_reads += 1
        return 0  # Opaque scalar only, never learned physical status or another virtual event.

    def observe_instruction(self, pc, *, r0=None, r1=None, r2=None, cpsr=None, sp=None):
        if not self.sequence_pending:
            return
        _guard(type(pc) is int and pc == self._next and sp == self._sp
            and type(self._regs(15)) is int and self._regs(15) == pc,
            'native retry-status discard diverged before its known replacement')
        self._unchanged(pc, 2)
        target = 0 if pc == REPLACE_PC else self._entry[5]
        _guard(type(r0) is int and r0 == target and type(self._regs(0)) is int and self._regs(0) == target
            and type(r1) is int and r1 == self._entry[1] and type(r2) is int and r2 == self._entry[2]
            and all(type(self._regs(n)) is int and self._regs(n) == self._entry[n] for n in range(1, 15)),
            'the unknown status scalar or an unrelated register escaped')
        _guard(type(cpsr) is int and 0 <= cpsr <= 0xFFFFFFFF and cpsr & 0xF00000FF == 0x33,
               'the native ADDS replacement failed to establish known flags/task mode')
        _guard(self._ordinary(self._sp, 0x80) == self._frame and _same(self._sim(), self._proof)
            and _same(self._retry(), self._retry_proof) and _same(self._shutdown(), self._shutdown_proof),
            'the store-free frame, owner or immutable prior history changed')
        if pc == REPLACE_PC:
            self._flags, self._next = cpsr, GATE_PC
            return
        _guard(cpsr == self._flags, 'the known ADDS flags changed')
        self._record(pc=READ_PC)  # Commit metadata only after the actual native clobber gate.
        expected_retry = deepcopy(self._retry_proof)
        expected_retry.update(phase='status-strobe-recorded', status_read_strobes=self._epoch_id)
        expected_state = deepcopy(self._proof)
        expected_state['status_eligibility'].update(clear_strobe_epoch=2 + self._epoch_id, last_strobe_pc=READ_PC)
        _guard(_same(self._retry(), expected_retry) and _same(self._sim(), expected_state)
            and _same(self._shutdown(), self._shutdown_proof),
            'the strobe observer changed more than the new ledger/epoch counters')
        self._proof, self._retry_proof = expected_state, expected_retry
        self._strobe_recorded, self._next = True, None
        self._completed_records.append(self._record_for_current())

    def observe_guest_write(self, address, size, value, *, pc):
        _guard(not self.sequence_pending, 'unexpected guest write during the store-free retry discard')

    def write_override(self, address, width, value, *, pc, sp=None):
        _guard(not self.sequence_pending, 'unexpected Board write during the store-free retry discard')
        return False

    def snapshot(self):
        self._initialize_repeat_state()
        current = (dict(epoch_id=self._epoch_id, issued=True, completed=self._strobe_recorded,
            sequence_pending=self.sequence_pending, read_pc=READ_PC, clobber_gate=GATE_PC,
            frame_sp=self._sp, owner_clear_strobe_epoch=2 + self._epoch_id if self._strobe_recorded else None,
            admitted_reads=1, completed_discards=int(self._strobe_recorded), physical_status_known_mask=0)
            if self._issued else None)
        return dict(enabled=self.enabled, firmware_sha256=UNLOCKED_SHA256,
            policy='bounded retry STS scalar discard and counted native R/C strobe only',
            issued=self._issued, completed=self._issued and self._strobe_recorded and not self.sequence_pending,
            sequence_pending=self.sequence_pending, address=ADDRESS, read_pc=READ_PC, clobber_gate=GATE_PC,
            admitted_reads=self._admitted_reads, completed_discards=len(self._completed_records),
            frame_sp=self._sp, owner_clear_strobe_epoch=2 + self._epoch_id if self._strobe_recorded else None,
            retry_status_read_strobes=len(self._completed_records), physical_status_known_mask=0,
            repeated_reads_enabled=self._repeated_reads, current_epoch=current,
            completed_records=deepcopy(self._completed_records),
            retry_configuration_phase='status-strobe-recorded' if self._strobe_recorded else None,
            modeled_status_known_mask=0, modeled_status_unknown_mask=0xFFFF,
            read_clear_scope='actual read/clobber recorded; no full status knowledge, new latch value or physical clear result',
            effects='no guest/peripheral write, repeated virtual20/40, card data, timeout/completion or IRQ')
