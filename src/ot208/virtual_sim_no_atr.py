"""Disabled virtual silent-card experiment, never recovered handset behavior.

WO/reserved CONT read0 and one delayed ATR-failure20 are explicit test policy.
The delay is a chosen convention, not a measured or documented chip formula.
"""
from copy import deepcopy
import hashlib

from phoneemu.errors import Trap
from .provisioning import UNLOCKED_SHA256
from .opaque_sim_status import SIM_STACK, SIM_STACK_SIZE, SIM_ENTRY


BASE, STATUS = 0x80140000, 0x80140014
READ_PC, OR_PC, WRITE_PC, POST_PC = 0x0817EE62, 0x0817EE64, 0x0817EE66, 0x0817EE68
STATUS_PC, FAILURE_ENTRY, FAILURE_CALLER = 0x0822B8E6, 0x0822B8E0, 0x080D740B
ATIME, DTIME, SILENCE_CYCLES = 0xAFC7, 0x3E7, 40000
VIRTUAL_CYCLES = 3 * (ATIME + 1) + SILENCE_CYCLES
CODE_WINDOWS = ((0x0817EDE0, 0xA4), (0x0817F1C8, 0x1E0),
                (0x080F6DE8, 0x18C), (0x080F6AF8, 0x30))
FAILURE_WINDOWS = ((FAILURE_ENTRY, 0xB4), (0x080D7378, 0xB4), (0x080F6D66, 0x62))


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 virtual no-ATR experiment: ' + detail)


def _same(left, right):
    if type(left) is not type(right):
        return False
    if isinstance(left, dict):
        return left.keys() == right.keys() and all(_same(left[k], right[k]) for k in left)
    if isinstance(left, (list, tuple)):
        return len(left) == len(right) and all(_same(a, b) for a, b in zip(left, right))
    return left == right


def _matches(state, expected):
    return isinstance(state, dict) and all(k in state and _same(state[k], v) for k, v in expected.items())


class VirtualSIMNoATR:
    def __init__(self, firmware_data, *, memory_read, registers, sim_snapshot,
                 second_status_snapshot, clock, on_irq, on_activation=None,
                 instructions_per_qbit=32, enabled=False):
        if type(enabled) is not bool or type(instructions_per_qbit) is not int or instructions_per_qbit <= 0:
            raise ValueError('Virtual SIM input requires a boolean and a positive nominal clock ratio')
        if not isinstance(firmware_data, (bytes, bytearray, memoryview)):
            raise ValueError('Virtual SIM input requires the external unlocked image')
        self._image = bytes(firmware_data)
        if len(self._image) != 0x400000 or hashlib.sha256(self._image).hexdigest() != UNLOCKED_SHA256:
            raise ValueError('Virtual SIM input unlocked image identity mismatch')
        if any(not callable(fn) for fn in (memory_read, registers, sim_snapshot, second_status_snapshot, clock, on_irq)):
            raise ValueError('Virtual SIM input requires explicit native, memory, clock and IRQ callbacks')
        if (on_activation is not None and not callable(on_activation)) or enabled and not callable(on_activation):
            raise ValueError('Enabled virtual SIM input requires an authoritative owner-invalidation callback')
        self._enabled = enabled
        self._read, self._regs, self._sim, self._second = memory_read, registers, sim_snapshot, second_status_snapshot
        self._clock, self._on_irq, self._activation = clock, on_irq, on_activation
        self.instructions_per_qbit = instructions_per_qbit
        self._delay = (VIRTUAL_CYCLES * instructions_per_qbit + 2) // 3
        self._issued = self._armed = self._pending = self._consumed = False
        self._next = self._frame = self._sp = self._entry = self._proof = self._second_proof = None
        self._active_proof = None
        self._board_store = self._global_store = False
        self._start = self._deadline = self._last_tick = None
        self._irq = False
        self._virtual_events = 0
        self._retired = False
        self._handoff = None

    @property
    def enabled(self):
        return self._enabled

    @property
    def sequence_pending(self):
        return self._next is not None

    @property
    def irq_asserted(self):
        return self._irq

    def next_deadline(self):
        return self._deadline if self.enabled and self._armed and not self._pending and not self._consumed else None

    def _ordinary(self, address, size):
        _guard(type(address) is int and type(size) is int and size > 0 and any(
            start <= address < address + size <= end for start, end in
            ((0, 0x100000), (0x08000000, 0x08400000), (0x40000000, 0x4000A000))),
            'guard source is outside bounded ordinary memory')
        data = self._read(address, size)
        _guard(isinstance(data, (bytes, bytearray, memoryview)) and len(data) == size,
               'ordinary-memory capture is incomplete')
        return bytes(data)

    def _word(self, address):
        return int.from_bytes(self._ordinary(address, 4), 'little')

    def _code(self, windows):
        for address, size in windows:
            offset = address - 0x08000000
            _guard(self._ordinary(address, size) == self._image[offset:offset + size],
                   'native helper, caller, dispatcher or literal changed')

    def _native_frame(self, sp):
        _guard(type(sp) is int and sp % 4 == 0 and SIM_STACK <= sp < sp + 0x80 <= SIM_STACK + SIM_STACK_SIZE,
               'cold-request frame is outside the native SIM stack')
        frame = self._ordinary(sp, 0x80)
        _guard(all(int.from_bytes(frame[o:o + 4], 'little') == v for o, v in
            ((0x0C, 0x0817F239), (0x4C, 0x080F6EE1), (0x7C, 0x080F6B1D))),
            'cold-request saved native caller chain changed')
        task = self._ordinary(self._word(0x40006594), 0x60)
        word = lambda o: int.from_bytes(task[o:o + 4], 'little')
        _guard(word(0xC) == 0x5441534B and task[0x10:0x14] == b'SIM\0'
            and word(0x24) == SIM_STACK and word(0x30) == SIM_STACK_SIZE and word(0x5C) == SIM_ENTRY,
            'the current native task is not the verified SIM task')
        self._code(CODE_WINDOWS)
        return frame

    def _quiet_prefix(self, sp):
        second = self._second()
        _guard(_matches(second, dict(enabled=True, firmware_sha256=UNLOCKED_SHA256, issued=True,
            completed=True, sequence_pending=False, admitted_reads=1, completed_discards=1,
            read_pc=0x0817EE4C, clobber_gate=0x0817EE50, frame_sp=sp, owner_clear_strobe_epoch=2,
            modeled_status_known_mask=0x122, modeled_status_unknown_mask=0xFEDD, physical_status_known_mask=0)),
            'the genuine completed second read strobe in this exact frame is required')
        state = self._sim()
        _guard(_matches(state, dict(base=BASE, access_width=2, irq_enable=0x122,
            disable_writes=1, last_write_pc=0x080F6EB4, accepted_active_commands=3,
            status_pending_atr_clock_completion_and_data='UNKNOWN; unsupported')),
            'the current native IRQ122 request and unsupported physical status are required')
        requirements = (
            ('interrupt_mask', dict(enabled=True, requests=1, value=0x122, last_write_pc=0x0817EE4A)),
            ('control_knowledge', dict(address=BASE, known_mask=3, known_value=0, accepted_writes=0)),
            ('status_eligibility', dict(known_mask=0x122, known_value=0, unknown_mask=0xFEDD,
                clear_strobe_epoch=2, last_strobe_pc=0x0817EE4C, accepted_rx_producer_inputs=0)),
            ('configuration', dict(enabled=True, value=3, reads=2, writes=3, last_write_pc=0x0817EE3C)),
            ('timeout_request', dict(enabled=True, requests=1, disable_requests=1, last_requested_enable=False)),
            ('handshake_configuration', dict(enabled=True, requests=1, value=3)),
            ('fifo', dict(enabled=True, count=0, flush_writes=2, reads=0, last_write_pc=0x0817EE3E)),
            ('tide_configuration', dict(enabled=True, value=1, reads=1, writes=1, last_write_pc=0x081A9B94)),
            ('retry_limits', dict(enabled=True, value=0x101, writes=2)),
            ('baud_rate', dict(enabled=True, value=0x05D1, writes=1)),
            ('waiting_time', dict(enabled=True, value=0x09D4, writes=1)),
        )
        _guard(all(_matches(state.get(name), fields) for name, fields in requirements),
               'the exact quiet native configuration/producer prefix changed')
        return deepcopy(state), deepcopy(second)

    def _tick(self):
        tick = self._clock()
        _guard(type(tick) is int and tick >= 0 and (self._last_tick is None or tick >= self._last_tick),
               'virtual device clock is invalid or regressed')
        self._last_tick = tick
        return tick

    def _still_active(self):
        _guard(self._matches_active_source() and _same(self._second(), self._second_proof),
               'authoritative owner or prior native strobe changed during the virtual silent epoch')

    def _matches_active_source(self):
        return _same(self._sim(), self._active_proof)

    def advance(self):
        if not self.enabled or not self._armed or getattr(self, '_retired', False):
            return
        tick = self._tick()
        self._still_active()
        if not self._pending and not self._consumed and tick >= self._deadline:
            self._pending, self._irq = True, True
            self._virtual_events += 1
            self._on_irq(True)

    def _request_registers(self, sp):
        return {0: 0, 1: BASE, 2: BASE + 0x20, 3: 1, 4: BASE, 5: 0x67B7C, 6: 1,
            7: 0x67D2C, 10: SIM_STACK, 11: SIM_STACK + SIM_STACK_SIZE - 4,
            13: sp, 14: 0x0817EE47}

    def read_override(self, address, width, *, pc, sp, r2=None):
        if not self.enabled or getattr(self, '_retired', False):
            return None
        if address == BASE and not self._issued:
            if pc != READ_PC:
                return None  # Earlier masked CONT reader keeps its existing owner.
            _guard(type(address) is int and type(width) is int and width == 2
                and type(pc) is int and pc == READ_PC, 'only the exact first cold CONT halfword is prepared')
            entry = tuple(self._regs(n) for n in range(15))
            expected = self._request_registers(sp)
            _guard(all(type(v) is int and 0 <= v <= 0xFFFFFFFF for v in entry)
                and all(entry[n] == value for n, value in expected.items())
                and type(self._regs(15)) is int and self._regs(15) == READ_PC
                and (r2 is None or type(r2) is int and r2 == entry[2]), 'cold CONT register context changed')
            frame = self._native_frame(sp)
            proof, second = self._quiet_prefix(sp)
            self._tick()
            self._entry, self._sp, self._frame, self._proof, self._second_proof = entry, sp, frame, proof, second
            self._issued, self._next = True, OR_PC
            return 0  # Explicit virtual WO/reserved read-zero convention, not physical knowledge.
        if self._armed and address == STATUS:
            _guard(type(address) is int and type(width) is int and width == 2 and type(pc) is int
                and pc == STATUS_PC, 'only the native SIM failure-consumer status read is prepared')
            self.advance()
            _guard(self._pending and not self._consumed, 'the deliberate virtual no-ATR deadline has not produced a fresh event')
            self._failure_context(sp)
            self._pending, self._consumed, self._irq = False, True, False
            self._on_irq(False)
            return 0x20  # One explicit virtual failure input, never a full physical status model.
        if self._issued and type(address) is int and BASE <= address < BASE + 0x1000:
            raise Trap('Unsupported OT208 virtual SIM follow-up; no generic control/status/card response or deactivation is prepared')
        return None

    def _failure_context(self, sp):
        _guard(type(sp) is int and not sp & 3 and self._regs(15) == STATUS_PC
            and self._regs(0) == BASE and self._regs(14) == FAILURE_CALLER
            and self._regs(4) == 25 and self._regs(5) == 0xF4F4
            and self._regs(6) == 0xF41C and self._regs(7) == 0xC8,
            'failure status was not requested by the registered native SIM HISR callback')
        hisr = self._ordinary(self._word(0xF420), 0x48)
        word = lambda o: int.from_bytes(hisr[o:o + 4], 'little')
        start, size = word(0x24), word(0x30)
        _guard(word(0xC) == 0x48495352 and hisr[0x10:0x18] == b'DRVHISR\0'
            and word(0x44) == 0x080D7379 and size == 0x3F8 and word(0x28) == start + size - 4
            and start <= sp < sp + 0x28 <= start + size and self._regs(13) == sp
            and self._word(sp + 0x24) == FAILURE_CALLER
            and self._ordinary(0xF41C, 1) == bytes([25]) and self._word(0xF4F4) == (FAILURE_ENTRY | 1),
            'native DRIVER HISR registration, stack or saved dispatcher return changed')
        self._code(FAILURE_WINDOWS)

    def _store(self, address, width, value, pc, sp):
        _guard(self.sequence_pending and self._next == POST_PC and type(address) is int and address == BASE
            and type(width) is int and width == 2 and type(value) is int and value == 1
            and type(pc) is int and pc == WRITE_PC and self._regs(15) == WRITE_PC
            and self._regs(0) == 1 and self._regs(1) == BASE and sp == self._sp,
            'only the actual ordered native cold1 store is admitted during the request window')

    def write_override(self, address, width, value, *, pc, sp=None):
        if not self.enabled or getattr(self, '_retired', False):
            return False
        if self.sequence_pending:
            self._store(address, width, value, pc, sp)
            _guard(not self._board_store, 'duplicate Board cold-request observation')
            self._board_store = True
            return True
        if self._issued and type(address) is int and BASE <= address < BASE + 0x1000:
            raise Trap('Unsupported OT208 virtual SIM follow-up write; deactivation and further requests remain diagnostic')
        return False

    def observe_guest_write(self, address, size, value, *, pc):
        if not self.sequence_pending:
            return
        self._store(address, size, value, pc, self._regs(13))
        _guard(not self._global_store, 'duplicate global cold-request observation')
        self._global_store = True

    def observe_instruction(self, pc, *, r0=None, r1=None, r2=None, cpsr=None, sp=None):
        if not self.sequence_pending:
            return
        _guard(type(pc) is int and pc == self._next and self._regs(15) == pc and sp == self._sp,
               'native cold-request sequence diverged before its post-store gate')
        self._code(CODE_WINDOWS)
        target = 0 if pc == OR_PC else 1
        _guard(type(r0) is int and r0 == target and self._regs(0) == target
            and r1 == BASE and r2 == self._entry[2]
            and all(type(self._regs(n)) is int and self._regs(n) == self._entry[n] for n in range(1, 15))
            and type(cpsr) is int and cpsr == (0x80000033 if pc == OR_PC else 0x33)
            and self._ordinary(sp, 0x80) == self._frame
            and _same(self._sim(), self._proof) and _same(self._second(), self._second_proof),
            'native cold-request registers/flags/frame or quiet prefix changed')
        if pc == OR_PC:
            self._next = WRITE_PC
        elif pc == WRITE_PC:
            self._next = POST_PC
        else:
            _guard(self._board_store and self._global_store, 'both actual native cold-store observations are required')
            tick = self._tick()
            self._activation(pc=WRITE_PC, value=1)
            after = self._sim()
            expected = deepcopy(self._proof)
            expected['control_knowledge'].update(known_mask=0, known_value=None, accepted_writes=1)
            expected['status_eligibility'].update(known_mask=0, known_value=None, unknown_mask=0xFFFF)
            expected['fifo']['count'] = None
            _guard(_same(after, expected),
                'owner did not invalidate stale preactivation status/control/FIFO knowledge')
            self._active_proof = deepcopy(after)
            self._start, self._deadline = tick, tick + self._delay
            self._armed, self._next = True, None

    def record_deactivation_handoff(self, *, pc, value, frame_sp, guard_snapshot):
        """Retire only after another owner proves the real next CONT1 store.

        This does not accept a bus command, add a response or change history.
        Call before the new owner records its producer, after both native store
        observations and its exact EE9A post-store gate. Unapproved or missing
        deactivation behavior still has no route through this metadata method.
        """
        _guard(self.enabled and self._armed and self._consumed and self._virtual_events == 1
            and not self._pending and not self._irq and not self.sequence_pending
            and not getattr(self, '_retired', False),
            'only the completed consumed cold epoch can hand off once')
        _guard(type(pc) is int and pc == 0x0817EE98 and type(value) is int and value == 1
            and type(frame_sp) is int and frame_sp == self._sp - 0x18,
            'deactivation handoff store/value/frame does not match this cold epoch')
        expected = dict(enabled=True, firmware_sha256=UNLOCKED_SHA256,
            phase='clock-on-store-verified', sequence_pending=False, frame_sp=frame_sp,
            activation_frame_sp=self._sp, first_read_pc=0x0817EE90, first_store_pc=0x0817EE98,
            first_post_pc=0x0817EE9A, first_board_store_validated=True,
            first_global_store_observed=True, first_control_value=1, virtual_outputs=0, irq_asserted=False)
        _guard(_matches(guard_snapshot, expected), 'the exact new-owner post-store proof is incomplete')
        _guard(all(type(self._regs(n)) is int and self._regs(n) == target for n, target in
            ((0, 5), (1, 1), (2, 2), (6, BASE), (13, frame_sp), (14, 0x0817F343), (15, 0x0817EE9A)))
            and self._word(frame_sp + 0x24) == 0x0817F343,
            'native deactivation handoff CPU/saved-return context changed')
        self._code(((0x0817EE84, 0xC0), (0x0817F1C8, 0x1F4)))
        self._still_active()  # The producer must not have changed before ownership transfers.
        self._tick()
        self._retired = True
        self._handoff = dict(pc=pc, value=value, frame_sp=frame_sp, post_pc=0x0817EE9A)

    def snapshot(self):
        return dict(enabled=self.enabled, policy='EMULATOR POLICY: explicit virtual WO/reserved read0 and delayed no-ATR20 test input',
            firmware_sha256=UNLOCKED_SHA256, sequence_pending=self.sequence_pending,
            native_control_read_issued=self._issued, board_store_validated=self._board_store,
            global_store_observed=self._global_store, activation_epoch_started=self._armed,
            frame_sp=self._sp,
            native_request_pc=WRITE_PC, virtual_status_pc=STATUS_PC, virtual_status_value=0x20,
            virtual_events=self._virtual_events, virtual_status_inputs=int(self._consumed), irq_asserted=self._irq,
            retired_for_deactivation=getattr(self, '_retired', False),
            deactivation_handoff=deepcopy(getattr(self, '_handoff', None)),
            start_tick=self._start, deadline=self._deadline, delay_ticks=self._delay,
            virtual_cycles=VIRTUAL_CYCLES, activation_parameter=ATIME, deactivation_parameter=DTIME,
            silence_cycles=SILENCE_CYCLES, timing='POLICY: 3*(ATIME+1)+40000 SIMCLK cycles; not a chip ATRERR formula',
            nominal_clock='BRR selector1: 3 SIMCLK cycles per TDMA qbit', instructions_per_qbit=self.instructions_per_qbit,
            clock_start_policy='actual native cold1 store, both observers, then EE68 post-store gate',
            virtual_card_response='deliberate silence; no RX/ATR bytes', physical_card_presence='UNKNOWN',
            physical_control_WO_reserved_readback='UNKNOWN; explicit virtual read-zero convention only',
            physical_status_known_mask=0, physical_ATRERR_deadline='UNKNOWN', deactivation='UNIMPLEMENTED; diagnostic')
