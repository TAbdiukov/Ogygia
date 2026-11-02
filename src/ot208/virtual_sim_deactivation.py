"""Opt-in approved policy: one explicit virtual SIM deactivation epoch.

CONT read conventions and delayed SIMOFF40 are deliberate test inputs. Neither
electrical deactivation nor the physical completion time has been recovered.
"""
from copy import deepcopy
import hashlib

from phoneemu.errors import Trap
from .provisioning import UNLOCKED_SHA256
from .opaque_sim_status import SIM_STACK, SIM_STACK_SIZE, SIM_ENTRY
from .virtual_sim_no_atr import STATUS_PC, FAILURE_ENTRY, FAILURE_CALLER, FAILURE_WINDOWS


BASE, STATUS = 0x80140000, 0x80140014
FIRST_READ, FIRST_STORE, FIRST_POST = 0x0817EE90, 0x0817EE98, 0x0817EE9A
IRQ_STORE, SECOND_READ, SECOND_STORE, SECOND_POST = 0x0817EEB2, 0x0817EEB4, 0x0817EEBA, 0x0817EEBC
FIRST_PATH = (0x0817EE92, 0x0817EE94, 0x0817EE96, FIRST_STORE, FIRST_POST)
SECOND_PATH = (0x0817EEB6, 0x0817EEB8, SECOND_STORE, SECOND_POST)
WINDOWS = ((0x0817EE84, 0xB4), (0x0817F1C8, 0x1E0), (0x080F6DE8, 0x18C), (0x080F6AF8, 0x30))
EVENT_CLEAR_RETURN, EVENT_CLEAR_IP = 0x40003E29, 0x40003D8D
EVENT_CLEAR_ROM = ((0x080D8A50, 0x0C), (0x08188F0C, 0x30), (0x08183C30, 0x0C))
# Exact native scatter copies on the executed event-clear path. POP {...,pc}
# restores the caller's execution address, while LR retains the last inner BLX.
EVENT_CLEAR_COPIES = ((0x40001668, 0x0827DBF8, 0x24),
                      (0x400047EC, 0x08280D7C, 0x0C),
                      (0x40003D8C, 0x0828031C, 0xA4),
                      (0x40000668, 0x0827CBF8, 0x8C),
                      (0x400006F4, 0x0827CC84, 0x60),
                      (0x40000220, 0x0827C7B0, 0x14))
DTIME = 0x3E7
CLEANUP_WRITE, CLEANUP_GATE = 0x0817EEFC, 0x0817EF12
CLEANUP_PATH = tuple(range(0x0817EEFE, CLEANUP_GATE + 1, 2))
CLEANUP_TIMER_RETURN = 0x40001B9D
CLEANUP_TIMER_COPY = (0x40001B74, 0x0827E104, 0x64)


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 virtual SIM deactivation: ' + detail)


def _same(left, right):
    if type(left) is not type(right):
        return False
    if isinstance(left, dict):
        return left.keys() == right.keys() and all(_same(left[k], right[k]) for k in left)
    if isinstance(left, (list, tuple)):
        return len(left) == len(right) and all(_same(a, b) for a, b in zip(left, right))
    return left == right


def _matches(state, fields):
    return isinstance(state, dict) and all(key in state and _same(state[key], value) for key, value in fields.items())


class VirtualSIMDeactivation:
    def __init__(self, firmware_data, *, memory_read, registers, sim_snapshot,
                 cold_snapshot, diagnostic_snapshot, probe_snapshot, clock, on_irq,
                 on_handoff=None, on_write=None, instructions_per_qbit=32, enabled=False):
        callbacks = (memory_read, registers, sim_snapshot, cold_snapshot, diagnostic_snapshot,
                     probe_snapshot, clock, on_irq)
        if type(enabled) is not bool or type(instructions_per_qbit) is not int or instructions_per_qbit <= 0:
            raise ValueError('Virtual SIM deactivation requires a boolean and positive nominal clock ratio')
        if not isinstance(firmware_data, (bytes, bytearray, memoryview)) or any(not callable(fn) for fn in callbacks):
            raise ValueError('Virtual SIM deactivation requires the external image and explicit provenance callbacks')
        if any(fn is not None and not callable(fn) for fn in (on_handoff, on_write)) or enabled and any(
                not callable(fn) for fn in (on_handoff, on_write)):
            raise ValueError('Enabled virtual SIM deactivation requires authoritative handoff/write observers')
        self._image = bytes(firmware_data)
        if len(self._image) != 0x400000 or hashlib.sha256(self._image).hexdigest() != UNLOCKED_SHA256:
            raise ValueError('Virtual SIM deactivation unlocked image identity mismatch')
        self._enabled, self._read, self._regs, self._sim = enabled, memory_read, registers, sim_snapshot
        self._cold, self._diagnostic, self._probe = cold_snapshot, diagnostic_snapshot, probe_snapshot
        self._clock, self._on_irq, self._handoff, self._on_write = clock, on_irq, on_handoff, on_write
        self.instructions_per_qbit = instructions_per_qbit
        # POLICY: three stages of DTIME+1 nominal13MHz clocks, rounded up once.
        self._delay = (3 * (DTIME + 1) * instructions_per_qbit + 11) // 12
        self._phase = 'initial'
        self._sp = self._entry = self._frame = self._proof = self._cold_proof = None
        self._next = self._path = self._step = self._last_tick = None
        self._board = self._global = False
        self._first_board = self._first_global = self._second_board = self._second_global = False
        self._irq_writes = self._read_inputs = self._events = self._status_inputs = 0
        self._start = self._deadline = self._flags_v = None
        self._pending = self._irq = False
        self._initialize_cleanup_metadata()

    def _initialize_cleanup_metadata(self):
        # Idempotent metadata migration for an already stopped, consumed epoch.
        for name, value in (('_cleanup_flushes', 0), ('_cleanup_ram_stores', 0),
                            ('_cleanup_origin_global', False), ('_cleanup_entry', None),
                            ('_cleanup_last_pc', None)):
            if not hasattr(self, name):
                setattr(self, name, value)

    def configure_cleanup_tracking(self, *, on_write=None):
        """Install new metadata code on a held consumed epoch, never reset it."""
        if on_write is not None and not callable(on_write):
            raise ValueError('SIM cleanup requires a callable authoritative write observer')
        _guard(self.enabled and self._phase == 'consumed' and not self.sequence_pending
            and type(self._events) is int and type(self._status_inputs) is int
            and self._events == self._status_inputs == 1 and not self._pending and not self._irq,
            'only the single consumed shutdown epoch can configure cleanup tracking')
        self._stable()
        self._initialize_cleanup_metadata()
        _guard(type(self._cleanup_flushes) is int and type(self._cleanup_ram_stores) is int
            and self._cleanup_flushes == self._cleanup_ram_stores == 0
            and self._cleanup_origin_global is False and self._cleanup_entry is None,
            'cleanup refresh cannot replay or erase native history')
        if on_write is not None:
            self._on_write = on_write

    @property
    def enabled(self):
        return self._enabled

    @property
    def sequence_pending(self):
        return self._next is not None

    @property
    def irq_asserted(self):
        return self._irq

    def _ordinary(self, address, size):
        _guard(type(address) is int and type(size) is int and size > 0 and any(
            begin <= address < address + size <= end for begin, end in
            ((0, 0x100000), (0x08000000, 0x08400000), (0x40000000, 0x4000A000))),
            'guard source is outside bounded ordinary memory')
        data = self._read(address, size)
        _guard(isinstance(data, (bytes, bytearray, memoryview)) and len(data) == size,
               'ordinary-memory evidence is incomplete')
        return bytes(data)

    def _word(self, address):
        return int.from_bytes(self._ordinary(address, 4), 'little')

    def _code(self, windows=WINDOWS):
        for address, size in windows:
            start = address - 0x08000000
            _guard(self._ordinary(address, size) == self._image[start:start + size],
                   'native deactivation, worker, callback or literal changed')

    def _frame_now(self, sp, *, result=0xFD, status=0x20):
        _guard(type(sp) is int and not sp & 3 and SIM_STACK <= sp < sp + 0x98 <= SIM_STACK + SIM_STACK_SIZE,
               'native deactivation frame is outside the registered SIM stack')
        task = self._ordinary(self._word(0x40006594), 0x60)
        word = lambda n: int.from_bytes(task[n:n + 4], 'little')
        _guard(word(0xC) == 0x5441534B and task[0x10:0x14] == b'SIM\0'
            and word(0x24) == SIM_STACK and word(0x30) == SIM_STACK_SIZE and word(0x5C) == SIM_ENTRY,
            'the native current task is not the verified SIM task')
        # Do not read diagnostic unknowns at frame+38/+3C or below this frame.
        offsets = (0x14, 0x18, 0x1C, 0x20, 0x24, 0x48, 0x4C, 0x50, 0x64, 0x94)
        values = tuple(self._word(sp + offset) for offset in offsets)
        expected = (0x67CAC, 0x67CBC, 0x67D1C, 0x67D2C, 0x0817F343,
                    0, 0x67CDC, 0x67CFC, 0x080F6EE1, 0x080F6B1D)
        _guard(values == expected and self._ordinary(0x67CC8, 1) == bytes([result])
            and self._word(0x67D24) == status, 'native result/status or saved caller frame changed')
        return values

    def _event_clear_return(self):
        _guard(all(type(self._regs(n)) is int and self._regs(n) == value
                   for n, value in ((3, 0xFFFFFFF8), (12, EVENT_CLEAR_IP), (14, EVENT_CLEAR_RETURN))),
               'native event-clear clobbers do not match the copied return path')
        self._code(EVENT_CLEAR_ROM)
        for address, source, size in EVENT_CLEAR_COPIES:
            offset = source - 0x08000000
            _guard(self._ordinary(address, size) == self._image[offset:offset + size],
                   'native copied event-clear wrapper, implementation or IRQ-return code changed')

    def _provenance(self, sp, *, retired):
        cold, diagnostic, probe = self._cold(), self._diagnostic(), self._probe()
        _guard(_matches(cold, dict(enabled=True, firmware_sha256=UNLOCKED_SHA256,
            sequence_pending=False, activation_epoch_started=True, frame_sp=sp + 0x18,
            virtual_events=1, virtual_status_inputs=1, irq_asserted=False,
            retired_for_deactivation=retired)), 'the completed single cold no-ATR epoch/handoff is required')
        _guard(_matches(diagnostic, dict(enabled=True, firmware_sha256=UNLOCKED_SHA256,
            completed=True, sequence_pending=False, frame_sp=sp + 0x28,
            admitted_opaque_reads=2, known_configuration_reads=1, stack_writes_observed=32)),
            'the genuine native disabled-logger window is required')
        _guard(_matches(probe, dict(enabled=True, firmware_sha256=UNLOCKED_SHA256, issued=True,
            completed=True, sequence_pending=False, admitted_reads=1, completed_discards=1,
            frame_sp=sp, read_pc=0x0817EE8A, clobber_gate=0x0817EE8E,
            modeled_rw_known_mask=3, modeled_rw_value=1, physical_full_control_known_mask=0)),
            'the actual second masked CONT probe is required')
        return deepcopy(cold)

    def _owner(self, controllers, mask, writer):
        state = self._sim()
        _guard(_matches(state, dict(base=BASE, access_width=2, irq_enable=mask,
            accepted_active_commands=3, disable_writes=1, last_write_pc=0x080F6EB4))
            and _matches(state.get('control_knowledge'), dict(known_mask=0, known_value=None,
                accepted_writes=controllers))
            and _matches(state.get('status_eligibility'), dict(known_mask=0, known_value=None,
                unknown_mask=0xFFFF, clear_strobe_epoch=2, last_strobe_pc=0x0817EE4C,
                accepted_rx_producer_inputs=0))
            and _matches(state.get('interrupt_mask'), dict(enabled=True, requests=1, value=mask,
                last_write_pc=writer))
            and _matches(state.get('configuration'), dict(value=3, reads=2, writes=3,
                last_write_pc=0x0817EE3C))
            and _matches(state.get('fifo'), dict(count=None, flush_writes=2, reads=0)),
            'authoritative owner history is stale or out of order')
        return deepcopy(state)

    def _tick(self):
        tick = self._clock()
        _guard(type(tick) is int and tick >= 0 and (self._last_tick is None or tick >= self._last_tick),
               'device clock is invalid or regressed')
        self._last_tick = tick
        return tick

    def _stable(self):
        _guard(_same(self._sim(), self._proof) and _same(self._cold(), self._cold_proof),
               'authoritative handoff/producer history changed')

    def read_override(self, address, width, *, pc, sp, r2=None):
        if not self.enabled or self._phase == 'retired':
            return None
        if address == BASE and pc in (FIRST_READ, SECOND_READ):
            _guard(type(address) is int and type(width) is int and width == 2 and type(pc) is int,
                   'only the exact two native CONT halfwords are proposed')
            first = pc == FIRST_READ
            _guard(self._phase == ('initial' if first else 'irq-mask-retained') and not self.sequence_pending,
                   'deactivation reads cannot replay or arrive out of order')
            self._code()
            frame = self._frame_now(sp)
            cold = self._provenance(sp, retired=not first)
            proof = self._owner(1 if first else 2, 0x122 if first else 0x40,
                                0x0817EE4A if first else IRQ_STORE)
            entry = tuple(self._regs(n) for n in range(15))
            _guard(all(type(v) is int and 0 <= v <= 0xFFFFFFFF for v in entry)
                and type(self._regs(15)) is int and self._regs(15) == pc and entry[13] == sp
                and entry[6] == BASE and entry[10] == SIM_STACK
                and entry[11] == SIM_STACK + SIM_STACK_SIZE - 4
                and (r2 is None or type(r2) is int and r2 == entry[2]), 'native read register context changed')
            if first:
                _guard(entry[0] == 0x80000000 and entry[1:8] == (0, 1, 0, 0x67CAC, 0x67CBC, BASE, 0x67D2C)
                    and entry[14] == 0x0817F343, 'first read is not the native post-failure deactivation')
            else:
                _guard(sp == self._sp and frame == self._frame and entry[0] == 0x40
                    and entry[4:8] == (0x67B7C, 0x67CFC, BASE, 0x67D2C),
                    'second read lacks the actual IRQ40/event-clear prefix')
                self._event_clear_return()
            self._tick()
            self._sp, self._frame, self._entry, self._proof, self._cold_proof = sp, frame, entry, proof, cold
            self._path, self._step = (FIRST_PATH if first else SECOND_PATH), 0
            self._next, self._board, self._global = self._path[0], False, False
            self._phase = 'clock-read' if first else 'off-read'
            self._read_inputs += 1
            return 1  # Explicit new virtual read convention, not physical CONT knowledge.
        if address == STATUS and self._phase in ('waiting', 'consumed'):
            _guard(type(width) is int and width == 2 and type(pc) is int and pc == STATUS_PC,
                   'only the exact registered SIM HISR status consumer is proposed')
            self.advance()
            _guard(self._pending and not self._status_inputs, 'no fresh virtual SIMOFF event is available')
            self._hisr(sp)
            self._pending, self._irq, self._status_inputs, self._phase = False, False, 1, 'consumed'
            self._on_irq(False)
            return 0x40  # One explicit virtual completion input, never recovered hardware.
        if self._phase != 'initial' and type(address) is int and BASE <= address < BASE + 0x1000:
            raise Trap('Unsupported virtual SIM follow-up: retries, generic status/control/data and further deactivation remain strict')
        return None

    def _store(self, address, width, value, pc, sp):
        target = FIRST_STORE if self._phase == 'clock-read' else SECOND_STORE
        data = 1 if self._phase == 'clock-read' else 0
        _guard(self.sequence_pending and self._next == (FIRST_POST if target == FIRST_STORE else SECOND_POST)
            and all(type(v) is int for v in (address, width, value, pc, sp))
            and (address, width, value, pc, sp) == (BASE, 2, data, target, self._sp)
            and self._regs(15) == pc and self._regs(6) == BASE,
            'only the actual ordered native CONT store is admitted')

    def _record_owner(self, address, value, pc):
        before = deepcopy(self._sim())
        self._on_write(address=address, width=2, value=value, pc=pc)
        expected = deepcopy(before)
        if address == BASE:
            expected['control_knowledge']['accepted_writes'] += 1
        elif address == BASE + 0x34:
            expected['fifo'].update(flush_writes=before['fifo']['flush_writes'] + 1, last_write_pc=pc)
        else:
            expected['irq_enable'] = value
            expected['interrupt_mask'].update(value=value, last_write_pc=pc)
        _guard(_same(self._sim(), expected), 'foreign write observer changed unexpected history or retained stale knowledge')
        self._proof = deepcopy(expected)

    def write_override(self, address, width, value, *, pc, sp=None):
        if not self.enabled or self._phase == 'retired':
            return False
        if self._phase == 'consumed' and address == BASE + 0x34:
            self._begin_cleanup(address, width, value, pc, sp)
            return True
        if self.sequence_pending:
            _guard(self._phase != 'cleanup', 'no device write is allowed during the cleanup result check')
            self._store(address, width, value, pc, sp)
            _guard(not self._board, 'duplicate Board CONT observation')
            self._board = True
            return True
        if self._phase == 'clock-on-store-verified' and address == BASE + 0x10:
            _guard(all(type(v) is int for v in (address, width, value, pc, sp))
                and (width, value, pc, sp) == (2, 0x40, IRQ_STORE, self._sp)
                and self._regs(15) == pc and self._regs(0) == 0x40 and self._regs(6) == BASE
                and self._regs(4) == 0x67B7C and self._regs(5) == 0x67CFC
                and self._frame_now(sp) == self._frame,
                'IRQ40 is not the unchanged native post-event-clear store')
            self._event_clear_return()
            self._code()
            self._stable()
            self._record_owner(address, value, pc)
            self._irq_writes, self._phase = 1, 'irq-mask-retained'
            return True  # Actual MCU R/W control output; no interrupt response.
        if self._phase != 'initial' and type(address) is int and BASE <= address < BASE + 0x1000:
            raise Trap('Unsupported virtual SIM follow-up write; retries and further requests remain strict')
        return False

    def observe_guest_write(self, address, size, value, *, pc):
        if not self.sequence_pending:
            return
        if self._phase == 'cleanup':
            self._observe_cleanup_write(address, size, value, pc)
            return
        self._store(address, size, value, pc, self._regs(13))
        _guard(not self._global, 'duplicate global CONT observation')
        self._global = True

    def observe_instruction(self, pc, *, r0=None, r1=None, r2=None, cpsr=None, sp=None):
        if not self.sequence_pending:
            return
        if self._phase == 'cleanup':
            self._observe_cleanup_instruction(pc, r0, r1, r2, cpsr, sp)
            return
        first = self._phase == 'clock-read'
        _guard(type(pc) is int and pc == self._next and self._regs(15) == pc and sp == self._sp,
               'native CONT RMW diverged before its post-store gate')
        self._stable()
        self._code()
        _guard(type(cpsr) is int and cpsr & 0xFF == 0x33, 'native task mode/interrupt controls changed')
        if first:
            expected_r0 = self._entry[0] if pc == 0x0817EE92 else 5
            expected_r2 = self._entry[2] if pc <= 0x0817EE94 else 2
            _guard(r0 == expected_r0 and r1 == 1 and r2 == expected_r2,
                   'native CSTOP-clear did not retain the chosen virtual RW word1')
            expected_flags = 0x80000000 if pc == 0x0817EE92 else 0
            _guard(cpsr & 0xF0000000 == expected_flags, 'native CSTOP-clear flags changed')
        else:
            if self._flags_v is None:
                self._flags_v = cpsr & 0x10000000
            target = 1 if pc == 0x0817EEB6 else 0
            _guard(r0 == target and r1 == self._entry[1] and r2 == self._entry[2],
                   'native SIMON-clear changed the proposed off word')
            if pc != 0x0817EEB6:
                flags = (0x60000000 if pc == 0x0817EEB8 else 0x40000000) | self._flags_v
                _guard(cpsr & 0xF0000000 == flags, 'native off-word shift flags changed')
        for n in range(3, 15):
            _guard(type(self._regs(n)) is int and self._regs(n) == self._entry[n],
                   'unrelated native CONT-RMW context changed')
        if pc not in (FIRST_POST, SECOND_POST):
            self._step += 1
            self._next = self._path[self._step]
            return
        _guard(self._board and self._global and self._frame_now(sp) == self._frame,
               'both real CONT-store observations and unchanged caller frame are required')
        if first:
            self._first_board = self._first_global = True
            handoff = dict(enabled=True, firmware_sha256=UNLOCKED_SHA256,
                phase='clock-on-store-verified', sequence_pending=False, frame_sp=self._sp,
                activation_frame_sp=self._sp + 0x18, first_read_pc=FIRST_READ,
                first_store_pc=FIRST_STORE, first_post_pc=FIRST_POST,
                first_board_store_validated=True, first_global_store_observed=True,
                first_control_value=1, virtual_outputs=0, irq_asserted=False)
            self._handoff(pc=FIRST_STORE, value=1, frame_sp=self._sp, guard_snapshot=handoff)
            expected = deepcopy(self._cold_proof)
            expected['retired_for_deactivation'] = True
            expected['deactivation_handoff'] = dict(pc=FIRST_STORE, value=1,
                frame_sp=self._sp, post_pc=FIRST_POST)
            _guard(_same(self._cold(), expected), 'cold owner was not exclusively retired with its history preserved')
            self._cold_proof = deepcopy(expected)
            self._record_owner(BASE, 1, FIRST_STORE)
            self._phase = 'clock-on-store-verified'
        else:
            self._second_board = self._second_global = True
            self._record_owner(BASE, 0, SECOND_STORE)
            tick = self._tick()
            self._start, self._deadline, self._phase = tick, tick + self._delay, 'waiting'
        self._next = None

    def _begin_cleanup(self, address, width, value, pc, sp):
        self._initialize_cleanup_metadata()
        _guard(all(type(item) is int for item in (address, width, value, pc, sp))
            and (address, width, value, pc, sp) == (BASE + 0x34, 2, 1, CLEANUP_WRITE, self._sp)
            and not self.sequence_pending and type(self._events) is int and type(self._status_inputs) is int
            and self._events == self._status_inputs == 1 and not self._pending and not self._irq
            and type(self._cleanup_flushes) is int and type(self._cleanup_ram_stores) is int
            and self._cleanup_flushes == self._cleanup_ram_stores == 0
            and self._cleanup_origin_global is False and self._cleanup_entry is None,
            'only the actual first post-SIMOFF COUNT1 cleanup is supported')
        entry = tuple(self._regs(n) for n in range(15))
        expected = {0: 1, 1: BASE + 0x20, 4: 0x67B7C, 5: 0x67D1C, 6: 0x67D2C,
                    7: 0, 10: SIM_STACK, 11: SIM_STACK + SIM_STACK_SIZE - 4,
                    13: sp, 14: CLEANUP_TIMER_RETURN}
        _guard(all(type(item) is int and 0 <= item <= 0xFFFFFFFF for item in entry)
            and all(entry[n] == target for n, target in expected.items())
            and type(self._regs(15)) is int and self._regs(15) == CLEANUP_WRITE,
            'cleanup was not issued by the native resumed SIM task')
        self._code()
        target, source, size = CLEANUP_TIMER_COPY
        offset = source - 0x08000000
        _guard(self._ordinary(target, size) == self._image[offset:offset + size],
            'copied native timer-stop return path changed')
        _guard(self._frame_now(sp, result=3, status=0x40) == self._frame
            and self._word(sp) == 0xFFFFFFFF
            and _same(self._provenance(sp, retired=True), self._cold_proof),
            'native result3/status40 or genuine wait/caller provenance is missing')
        self._stable()
        self._record_owner(address, value, pc)
        self._cleanup_entry, self._cleanup_last_pc = entry, CLEANUP_WRITE
        self._cleanup_flushes = 1
        self._phase, self._next = 'cleanup', CLEANUP_PATH[0]

    def _observe_cleanup_write(self, address, size, value, pc):
        _guard(all(type(item) is int for item in (address, size, value, pc)),
            'cleanup write metadata is not an exact integer')
        if pc == CLEANUP_WRITE:
            _guard(self._cleanup_last_pc == CLEANUP_WRITE and not self._cleanup_origin_global
                and (address, size, value) == (BASE + 0x34, 2, 1),
                'duplicate or changed optional origin cleanup observation')
            self._cleanup_origin_global = True
            return  # May precede hook installation; it is not one of the later RAM stores.
        expected_pc = (0x0817EF06, 0x0817EF10)
        index = self._cleanup_ram_stores
        _guard(type(index) is int and 0 <= index < 2 and pc == self._cleanup_last_pc == expected_pc[index]
            and (address, size, value) == (0x67CC7, 1, 10),
            'unexpected native cleanup state write')
        self._cleanup_ram_stores += 1

    def _observe_cleanup_instruction(self, pc, r0, r1, r2, cpsr, sp):
        _guard(type(pc) is int and pc == self._next and self._regs(15) == pc and sp == self._sp,
            'native cleanup path diverged before its result check')
        self._stable()
        self._code()
        _guard(self._cleanup_ram_stores == int(pc > 0x0817EF06) + int(pc > 0x0817EF10),
            'a native cleanup state store was skipped or duplicated')
        index = CLEANUP_PATH.index(pc)
        expected_r0 = 1 if pc <= 0x0817EF02 else 10
        expected_r1 = (BASE + 0x20 if pc == 0x0817EEFE else 0x67B7C if pc == 0x0817EF00
                       else 0x67C7B if pc <= 0x0817EF04 else 0x67CBC)
        expected_r2 = self._cleanup_entry[2] if pc <= 0x0817EF0A else 3
        expected_r3 = self._cleanup_entry[3] if pc <= 0x0817EF08 else 12
        current = tuple(self._regs(n) for n in range(15))
        _guard(all(type(item) is int for item in (r0, r1, r2, cpsr, sp))
            and all(type(item) is int and 0 <= item <= 0xFFFFFFFF for item in current)
            and (r0, r1, r2) == (expected_r0, expected_r1, expected_r2)
            and current[:4] == (r0, r1, r2, expected_r3)
            and current[4:] == self._cleanup_entry[4:]
            and 0 <= cpsr <= 0xFFFFFFFF and cpsr & 0xFF == 0x33,
            'native cleanup registers, stack or task mode changed')
        if pc >= 0x0817EF0E:
            _guard(cpsr & 0xF0000000 == 0x60000000,
                'native CMP result3 did not select the normal cleanup return')
        _guard(self._frame_now(sp, result=3, status=0x40) == self._frame
            and self._word(sp) == 0xFFFFFFFF,
            'native cleanup caller/result changed during its store-free stack window')
        self._cleanup_last_pc = pc
        if pc == CLEANUP_GATE:
            self._phase, self._next = 'retired', None
        else:
            self._next = CLEANUP_PATH[index + 1]

    def next_deadline(self):
        return self._deadline if self.enabled and self._phase == 'waiting' and not self._pending else None

    def advance(self):
        if not self.enabled or self._phase not in ('waiting', 'consumed'):
            return
        tick = self._tick()
        self._stable()
        if not self._pending and not self._status_inputs and tick >= self._deadline:
            self._pending, self._irq, self._events = True, True, 1
            self._on_irq(True)

    def _hisr(self, sp):
        _guard(type(sp) is int and not sp & 3 and self._regs(15) == STATUS_PC and self._regs(0) == BASE
            and self._regs(14) == FAILURE_CALLER and self._regs(4) == 25
            and self._regs(5) == 0xF4F4 and self._regs(6) == 0xF41C and self._regs(7) == 0xC8,
            'virtual SIMOFF was not requested by the verified native SIM HISR')
        hisr = self._ordinary(self._word(0xF420), 0x48)
        word = lambda n: int.from_bytes(hisr[n:n + 4], 'little')
        start, size = word(0x24), word(0x30)
        _guard(word(0xC) == 0x48495352 and hisr[0x10:0x18] == b'DRVHISR\0'
            and word(0x44) == 0x080D7379 and size == 0x3F8 and word(0x28) == start + size - 4
            and start <= sp < sp + 0x28 <= start + size and self._regs(13) == sp
            and self._word(sp + 0x24) == FAILURE_CALLER
            and self._ordinary(0xF41C, 1) == bytes([25]) and self._word(0xF4F4) == (FAILURE_ENTRY | 1),
            'native DRIVER HISR registration/stack/return changed')
        self._code(FAILURE_WINDOWS)

    def snapshot(self):
        return dict(enabled=self.enabled, firmware_sha256=UNLOCKED_SHA256, phase=self._phase,
            sequence_pending=self.sequence_pending, frame_sp=self._sp,
            activation_frame_sp=self._sp + 0x18 if self._sp is not None else None,
            control_read_inputs=self._read_inputs, first_read_pc=FIRST_READ,
            first_store_pc=FIRST_STORE, first_post_pc=FIRST_POST,
            first_board_store_validated=self._first_board, first_global_store_observed=self._first_global,
            second_read_pc=SECOND_READ, off_store_pc=SECOND_STORE, off_post_pc=SECOND_POST,
            off_board_store_validated=self._second_board, off_global_store_observed=self._second_global,
            irq_mask_writes=self._irq_writes, retained_irq_mask=0x40 if self._irq_writes else None,
            virtual_events=self._events, virtual_status_inputs=self._status_inputs, irq_asserted=self._irq,
            cleanup_flush_writes=getattr(self, '_cleanup_flushes', 0), cleanup_write_pc=CLEANUP_WRITE,
            cleanup_gate=CLEANUP_GATE, cleanup_ram_stores_observed=getattr(self, '_cleanup_ram_stores', 0),
            cleanup_origin_global_observed=getattr(self, '_cleanup_origin_global', False),
            native_result3_verified=self._phase == 'retired', retired_after_cleanup=self._phase == 'retired',
            start_tick=self._start, deadline=self._deadline, delay_ticks=self._delay,
            deactivation_parameter=DTIME, nominal_13mhz_cycles=3 * (DTIME + 1),
            timing='POLICY: ceil(3*(DTIME+1)*qbit_ratio/12), not a recovered physical SIMOFF formula',
            policy='EMULATOR POLICY: two approved CONT1 read conventions and one delayed virtual SIMOFF40',
            physical_cont_readback_and_deactivation_completion='UNKNOWN',
            effects='no guest RAM write, RTOS call, card data, protocol retry or physical completion claim')
