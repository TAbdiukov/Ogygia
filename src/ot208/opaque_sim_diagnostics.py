"""Default-off native SIM diagnostic scalars, with persistent stack uncertainty.

Neither a control readback nor a FIFO occupancy is recovered. Representatives
are allowed only through a verified disabled logger, never a semantic use.
"""
from copy import deepcopy
import hashlib
import json

from phoneemu.errors import Trap
from .provisioning import UNLOCKED_SHA256
from .opaque_sim_status import SIM_STACK, SIM_STACK_SIZE, SIM_ENTRY


BASE, CONT_PC, COUNT_PC, CONFIG_PC, GATE_PC = 0x80140000, 0x0817F272, 0x0817F276, 0x0817F27E, 0x0817F29C
PATH = tuple(int(value, 16) for value in '''
0817f274 0817f276 0817f278 0817f27a 0817f27c 0817f27e 0817f280 0817f282
0817f284 0817f286 0817f288 0817f28a 0817f28c 0817f28e 0817f290 0817f292
0817f294 0817f296 0817f298 081ca308 081ca30a 081ca30c 081ca30e 081ca310
08127c88 08127c8a 08127c8c 08127c8e 08127c94 08127c96 081ca314 081ca316
081ca332 081d4344 081d4346 081d4348 081d434a 081d434c 081d434e 081d4354
081d4356 081ca336 081ca338 081ca33a 081ca33c 081ca33e 081ca364 081ca366
081ca368 081ca36a 081ca36c 081ca36e 081ca370 081ca372 081ca374 081ca376
081ca378 081ca37a 081ca37c 081ca37e 081ca380 0812812c 0812812e 08128130
08128132 08128134 08128136 08128138 0812813a 0812813c 0812813e 08128140
08128142 08128144 08128146 08128148 0812814a 0812814c 0812814e 08128150
08128152 08128154 08128156 08128158 0812821e 08128240 08128242 08128244
08128246 08128248 081ca384 081ca360 081ca362 0817f29c
'''.split())
WINDOWS = ((0x0817F1C8, 0x1E0), (0x081CA308, 0x80), (0x08127C88, 0x14),
           (0x081D4344, 0x20), (0x0812812C, 0x120), (0x080F6DE8, 0x18C),
           (0x080F6AF8, 0x30))
UNKNOWN_OFFSETS = (0x10, 0x14, -0x30, -0x2C, -0x60, -0x5C)
RETRY_SELECTORS, RETRY_CONFIGURATIONS = (2, 2, 4), (0x43, 0x40, 0)
RETRY_ACK_FLAGS, RETRY_LIMIT_VALUES = (1, 0, 0), (0x101, 0, 0)


def _signature(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 opaque SIM diagnostics: ' + detail)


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


class OpaqueSIMDiagnostics:
    def __init__(self, firmware_data, *, memory_read, registers, sim_snapshot,
                 virtual_sim_snapshot, enabled=False):
        if type(enabled) is not bool or any(not callable(fn) for fn in
                (memory_read, registers, sim_snapshot, virtual_sim_snapshot)):
            raise ValueError('Opaque SIM diagnostics require a boolean and explicit memory/register/provenance callbacks')
        if not isinstance(firmware_data, (bytes, bytearray, memoryview)):
            raise ValueError('Opaque SIM diagnostics require the external unlocked image')
        self._image = bytes(firmware_data)
        if len(self._image) != 0x400000 or hashlib.sha256(self._image).hexdigest() != UNLOCKED_SHA256:
            raise ValueError('Opaque SIM diagnostics unlocked image identity mismatch')
        self._enabled, self._read, self._regs = enabled, memory_read, registers
        self._sim, self._virtual = sim_snapshot, virtual_sim_snapshot
        self._issued = self._completed = False
        self._step = self._last_pc = self._sp = self._entry = self._frame = None
        self._proof = self._virtual_proof = None
        self._reads = self._known_config_reads = self._write_index = 0
        self._writes = ()
        self._unknown, self._read_permits = set(), set()
        self._known_overwrite_bytes = 0
        self._epoch_id = self._total_reads = self._total_config_reads = self._total_writes = 0
        self._epoch_records = []
        self._repeat_enabled = False
        self._epoch_conf, self._epoch_selector = 3, 4

    def configure_repeated_epochs(self, *, enabled=False):
        """Opt in to three prepared retry epochs, preserving the one taint owner."""
        if type(enabled) is not bool:
            raise ValueError('Repeated SIM diagnostics require an explicit boolean')
        _guard(self.enabled and not self.sequence_pending and getattr(self, '_epoch_id', 0) == 0,
            'retry configuration cannot reset a native diagnostic epoch')
        self._initialize_epoch_history()
        self._repeat_enabled = enabled

    def _initialize_epoch_history(self):
        for name, value in (('_epoch_id', 0), ('_total_reads', self._reads),
                            ('_total_config_reads', self._known_config_reads),
                            ('_total_writes', self._write_index), ('_epoch_records', []),
                            ('_repeat_enabled', False), ('_epoch_conf', 3), ('_epoch_selector', 4)):
            if not hasattr(self, name):
                setattr(self, name, value)
        if self._completed and not self._epoch_records:
            self._archive_epoch()

    def _epoch_summary(self):
        return dict(epoch_id=getattr(self, '_epoch_id', 0), issued=self._issued,
            completed=self._completed, frame_sp=self._sp, configuration=getattr(self, '_epoch_conf', 3),
            selector=getattr(self, '_epoch_selector', 4), admitted_opaque_reads=self._reads,
            known_configuration_reads=self._known_config_reads, stack_writes_observed=self._write_index,
            expected_stack_writes=len(self._writes))

    def _archive_epoch(self):
        record = self._epoch_summary()
        _guard(self._completed and not self.sequence_pending and not self._read_permits
            and len(self._epoch_records) == self._epoch_id,
            'only a genuinely completed diagnostic epoch can be archived once')
        record['unknown_bytes_at_archive'] = sorted(self._unknown)
        self._epoch_records.append(deepcopy(record))

    def prepare_next_epoch(self, *, epoch_id, virtual_sim_snapshot):
        """Prepare one fresh consumed failure; never clear taint or cumulative history."""
        _guard(getattr(self, '_repeat_enabled', False) and type(epoch_id) is int
            and epoch_id == getattr(self, '_epoch_id', 0) + 1 and 1 <= epoch_id <= 3
            and self._completed and not self.sequence_pending and not self._read_permits
            and callable(virtual_sim_snapshot), 'a bounded fresh native retry failure is required')
        self._initialize_epoch_history()
        failure, owner = virtual_sim_snapshot(), self._sim()
        _guard(_matches(failure, dict(enabled=True, firmware_sha256=UNLOCKED_SHA256,
            epoch_id=epoch_id, sequence_pending=False, activation_epoch_started=True,
            native_control_read_issued=True, board_store_validated=True, global_store_observed=True,
            virtual_events=1, virtual_status_inputs=1, irq_asserted=False,
            native_request_pc=0x0817EE66, virtual_status_pc=0x0822B8E6, virtual_status_value=0x20))
            and failure.get('activation_owner_signature') == _signature(owner),
            'the actual new retry activation and consumed failure do not match the authoritative owner')
        _guard(_matches(owner.get('control_knowledge'), dict(accepted_writes=3 * epoch_id + 1))
            and _matches(owner.get('configuration'), dict(value=RETRY_CONFIGURATIONS[epoch_id - 1]))
            and self._ordinary(0x67CFB, 1) == bytes([RETRY_ACK_FLAGS[epoch_id - 1]])
            and len(self._epoch_records) == epoch_id,
            'retry diagnostics cannot reuse an older producer/configuration epoch')
        self._epoch_id = epoch_id
        self._epoch_conf, self._epoch_selector = RETRY_CONFIGURATIONS[epoch_id - 1], RETRY_SELECTORS[epoch_id - 1]
        self._virtual = virtual_sim_snapshot
        self._issued = self._completed = False
        self._step = self._last_pc = self._sp = self._entry = self._frame = None
        self._proof = self._virtual_proof = None
        self._reads = self._known_config_reads = self._write_index = 0
        self._writes = ()

    @property
    def enabled(self):
        return self._enabled

    @property
    def sequence_pending(self):
        return self._step is not None

    @property
    def unknown_range(self):
        # Subscribe before admission; only the twelve actual written bytes
        # below are unknown, never the entire native SIM stack.
        return SIM_STACK, SIM_STACK + SIM_STACK_SIZE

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
        self.check_functional_read(address, 4)
        return int.from_bytes(self._ordinary(address, 4), 'little')

    def _code(self):
        for address, size in WINDOWS:
            offset = address - 0x08000000
            _guard(self._ordinary(address, size) == self._image[offset:offset + size],
                   'native worker, logger, filter or caller changed')

    def _prefix(self, sp):
        state, virtual = self._sim(), self._virtual()
        epoch = getattr(self, '_epoch_id', 0)
        if epoch:
            _guard(_matches(virtual, dict(enabled=True, firmware_sha256=UNLOCKED_SHA256,
                epoch_id=epoch, native_control_read_issued=True, board_store_validated=True,
                global_store_observed=True, sequence_pending=False, activation_epoch_started=True,
                native_request_pc=0x0817EE66, virtual_status_pc=0x0822B8E6,
                virtual_status_value=0x20, virtual_events=1, virtual_status_inputs=1,
                irq_asserted=False, frame_sp=sp - 0x10))
                and virtual.get('activation_owner_signature') == _signature(state),
                'the new native retry activation/failure is stale or incomplete')
            required = (('control_knowledge', dict(known_mask=0, known_value=None, accepted_writes=3 * epoch + 1)),
                ('status_eligibility', dict(known_mask=0, known_value=None, unknown_mask=0xFFFF,
                    clear_strobe_epoch=2 + epoch, last_strobe_pc=0x0817EE4C, accepted_rx_producer_inputs=0)),
                ('configuration', dict(enabled=True, value=self._epoch_conf, reads=2, writes=3 + epoch,
                    last_write_pc=0x0817EE3C)),
                ('fifo', dict(enabled=True, count=None, flush_writes=(4, 7, 9)[epoch - 1], reads=0,
                    last_write_pc=0x0817EE3E)),
                ('interrupt_mask', dict(enabled=True, requests=1, value=0x122, last_write_pc=0x0817EE4A)),
                ('retry_limits', dict(value=RETRY_LIMIT_VALUES[epoch - 1],
                    reads=2 + 2 * epoch, writes=2 + 2 * epoch,
                    last_write_pc=0x0817EE26 if epoch == 1 else 0x0817EE36)),
                ('tide_configuration', dict(value=1, reads=1 + epoch, writes=1 + epoch)),
                ('timeout_request', dict(requests=1, disable_requests=1, last_requested_enable=False)))
            _guard(_matches(state, dict(base=BASE, access_width=2, irq_enable=0x122,
                disable_writes=1, last_write_pc=0x080F6EB4, accepted_active_commands=3))
                and self._ordinary(0x67CFB, 1) == bytes([RETRY_ACK_FLAGS[epoch - 1]])
                and all(_matches(state.get(name), fields) for name, fields in required),
                'cumulative native retry configuration/producer history changed')
            return deepcopy(state), deepcopy(virtual)
        _guard(_matches(virtual, dict(enabled=True, firmware_sha256=UNLOCKED_SHA256,
            native_control_read_issued=True, board_store_validated=True, global_store_observed=True,
            sequence_pending=False, activation_epoch_started=True, native_request_pc=0x0817EE66,
            virtual_status_pc=0x0822B8E6, virtual_status_value=0x20, virtual_events=1,
            virtual_status_inputs=1, irq_asserted=False, frame_sp=sp - 0x10)),
            'one completed explicit virtual no-ATR epoch in this frame is required')
        _guard(_matches(state, dict(base=BASE, access_width=2, irq_enable=0x122,
            disable_writes=1, last_write_pc=0x080F6EB4, accepted_active_commands=3)),
            'native configuration history changed')
        required = (
            ('control_knowledge', dict(known_mask=0, known_value=None, accepted_writes=1)),
            ('status_eligibility', dict(known_mask=0, known_value=None, unknown_mask=0xFFFF,
                clear_strobe_epoch=2, last_strobe_pc=0x0817EE4C, accepted_rx_producer_inputs=0)),
            ('configuration', dict(enabled=True, value=3, reads=2, writes=3, last_write_pc=0x0817EE3C)),
            ('fifo', dict(enabled=True, count=None, flush_writes=2, reads=0, last_write_pc=0x0817EE3E)),
            ('interrupt_mask', dict(enabled=True, requests=1, value=0x122, last_write_pc=0x0817EE4A)),
            ('retry_limits', dict(value=0x101, writes=2)), ('tide_configuration', dict(value=1, writes=1)),
            ('timeout_request', dict(requests=1, disable_requests=1, last_requested_enable=False)),
        )
        _guard(all(_matches(state.get(name), fields) for name, fields in required),
               'authoritative startup producer knowledge is stale or incompatible')
        return deepcopy(state), deepcopy(virtual)

    def _trace_filter(self):
        _guard(self._word(0x4000659C) == 0 and self._ordinary(0x63281, 1) == b'\1'
            and self._ordinary(0x6327D, 1) != b'\1' and not self._ordinary(0x6532D, 1)[0] & 2,
            'the exact TASK message-filter-off path is required')

    def _begin(self, sp):
        _guard(not self._issued and type(sp) is int and not sp & 3
            and SIM_STACK <= sp - 0x144 and sp + 0x70 <= SIM_STACK + SIM_STACK_SIZE,
            'only one bounded native SIM-worker frame is supported')
        entry = tuple(self._regs(n) for n in range(15))
        required = {3: BASE, 4: 0x67CAC, 5: 0x67CBC, 6: 0x67D1C, 7: 0x67D2C,
            10: SIM_STACK, 11: SIM_STACK + SIM_STACK_SIZE - 4, 13: sp, 14: 0x0817F26D}
        _guard(all(type(v) is int and 0 <= v <= 0xFFFFFFFF for v in entry)
            and all(entry[n] == value for n, value in required.items())
            and entry[0] == entry[2] and type(self._regs(15)) is int and self._regs(15) == CONT_PC,
            'native worker registers changed')
        task = self._ordinary(self._word(0x40006594), 0x60)
        taskword = lambda n: int.from_bytes(task[n:n + 4], 'little')
        _guard(taskword(0xC) == 0x5441534B and task[0x10:0x14] == b'SIM\0'
            and taskword(0x24) == SIM_STACK and taskword(0x30) == SIM_STACK_SIZE
            and taskword(0x5C) == SIM_ENTRY and self._word(sp + 0x3C) == 0x080F6EE1
            and self._word(sp + 0x6C) == 0x080F6B1D and self._word(sp + 0x20) == 1
            and self._word(sp + 0x24) == 0x67CDC and self._word(sp + 0x28) == 0x67CFC
            and self._ordinary(0x67CC8, 1) == b'\xFD' and self._word(0x67D24) == 0x20,
            'native SIM TASK/frame/first-attempt virtual failure result changed')
        self._code()
        self._trace_filter()
        proof, virtual = self._prefix(sp)
        self._entry, self._sp, self._proof, self._virtual_proof = entry, sp, proof, virtual
        self._frame = self._ordinary(sp + 0x1C, 0x54)
        self._writes = self._expected_writes(entry[2])
        self._issued, self._step, self._last_pc, self._reads = True, 0, CONT_PC, 1
        self._total_reads += 1

    def _expected_writes(self, timestamp):
        config, selector = getattr(self, '_epoch_conf', 3), getattr(self, '_epoch_selector', 4)
        records = [(0x0817F278, 0x10, 0), (0x0817F27A, 0x14, 0),
            (0x0817F27C, 0x18, timestamp), (0x0817F286, 0xC, config),
            (0x0817F28A, 4, 0xFFFFFFFD), (0x0817F28C, 8, selector), (0x0817F290, 0, 975)]
        records += [(0x081CA308, -0x24 + 4 * n, value) for n, value in enumerate(
            (8, 0x9000F7, 0x0823C930, 10, 0x67CAC, 0x67CBC, 0x67D1C, 0x67D2C, 0x0817F29D))]
        records += [(pc, offset, value) for pc, offset, value in (
            (0x081CA36A, -0x34, config), (0x081CA36E, -0x30, 0), (0x081CA370, -0x2C, 0),
            (0x081CA372, -0x28, timestamp), (0x081CA374, -0x3C, 0xFFFFFFFD),
            (0x081CA376, -0x38, selector), (0x081CA378, -0x40, 975))]
        records += [(0x0812812C, -0x50 + 4 * n, value) for n, value in enumerate(
            (8, 0x9000F7, 0x0823C930, 10))]
        records += [(0x08128130, -0x64 + 4 * n, value) for n, value in enumerate(
            (10, 0, 0, timestamp, 0x081CA385))]
        return tuple((pc, self._sp + offset, 4, value) for pc, offset, value in records)

    def read_override(self, address, width, *, pc, sp, r2=None):
        if not self.enabled:
            return None
        if not self._issued and address == BASE and pc == CONT_PC:
            _guard(type(address) is int and type(width) is int and width == 2
                and type(pc) is int, 'the exact first CONT halfword read is required')
            self._begin(sp)
            return 0
        if self.sequence_pending and address in (BASE, BASE + 0x34, BASE + 4):
            _guard(type(address) is int and type(width) is int and width == 2
                and type(pc) is int and pc == self._last_pc and self._regs(15) == pc,
                'unexpected diagnostic device access')
            if address == BASE + 0x34:
                _guard(pc == COUNT_PC and self._reads == 1, 'only the exact following COUNT read is supported')
                self._reads = 2
                self._total_reads += 1
                return 0
            _guard(address == BASE + 4 and pc == CONFIG_PC and self._known_config_reads == 0,
                   'only the exact retained CONF3 read is supported')
            _guard(_same(self._sim(), self._proof), 'known CONF latch history changed')
            self._known_config_reads = 1
            self._total_config_reads += 1
            return getattr(self, '_epoch_conf', 3)
        return None

    def observe_instruction(self, pc, *, r0=None, r1=None, r2=None, cpsr=None, sp=None):
        if not self.sequence_pending:
            return
        _guard(type(pc) is int and pc == PATH[self._step]
            and type(self._regs(15)) is int and self._regs(15) == pc,
               'native disabled diagnostic path diverged')
        _guard(self._write_index == len(self._writes) or self._writes[self._write_index][0] != self._last_pc,
               'an actual native stack write was not observed')
        _guard(not self._read_permits, 'an allowed native stack copy was not observed')
        _guard(_same(self._sim(), self._proof) and _same(self._virtual(), self._virtual_proof),
               'producer history changed during the diagnostic window')
        self._last_pc = pc
        if pc == 0x081CA30E:
            self._read_permits = {(self._sp + 0x10, 4), (self._sp + 0x14, 4)}
        elif pc == 0x08128242:
            self._read_permits = {(self._sp - 0x60, 4), (self._sp - 0x5C, 4)}
        if pc == GATE_PC:
            self._code()
            self._trace_filter()
            expected = list(self._entry)
            expected[:4] = (0x12, 0, 1, 0x081CA385)
            expected[14] = 0x081CA385
            current = tuple(self._regs(n) for n in range(15))
            _guard(all(type(value) is int for value in current) and current == tuple(expected)
                and type(cpsr) is int and cpsr & 0xF00000FF == 0x40000033 and sp == self._sp
                and self._reads == 2 and self._known_config_reads == 1
                and self._write_index == len(self._writes)
                and self._ordinary(self._sp + 0x1C, 0x54) == self._frame,
                'known logger return did not discard all scalar registers/flags')
            self._step, self._completed = None, True
            self._archive_epoch()
        else:
            self._step += 1

    def write_override(self, address, width, value, *, pc, sp=None):
        _guard(not self.sequence_pending, 'no device write is permitted during diagnostic discard')
        return False

    def observe_guest_write(self, address, size, value, *, pc):
        if not self.sequence_pending:
            return
        actual = (pc, address, size, value)
        _guard(all(type(item) is int for item in actual) and pc == self._last_pc
            and self._write_index < len(self._writes) and actual == self._writes[self._write_index],
            'unexpected, missing or duplicate native diagnostic stack write')
        self._write_index += 1
        self._total_writes += 1
        self._apply_native_write_uncertainty(address, size)

    def _apply_native_write_uncertainty(self, address, size):
        target = {address, address + 1} if address - self._sp in UNKNOWN_OFFSETS else set()
        released = self._overlap(address, size) - target
        self._unknown.difference_update(released)
        self._known_overwrite_bytes += len(released)
        self._unknown.update(target)

    @staticmethod
    def _extent(address, size):
        _guard(type(address) is int and type(size) is int and address >= 0 and size >= 0
            and address + size <= 0x100000000, 'invalid memory extent')

    def _overlap(self, address, size):
        self._extent(address, size)
        return {a for a in self._unknown if address <= a < address + size}

    def check_guest_read(self, address, size):
        if not self._overlap(address, size):
            return
        token = (address, size)
        _guard(self.sequence_pending and self._regs(15) == self._last_pc and token in self._read_permits,
               'guest RAM read would consume unknown saved SIM diagnostic lanes')
        self._read_permits.remove(token)

    def check_functional_read(self, address, size):
        _guard(not self._overlap(address, size), 'functional read would consume unknown saved SIM diagnostic lanes')

    def check_code_fetch(self, address, size):
        _guard(not self._overlap(address, size), 'instruction fetch would consume unknown saved SIM diagnostic lanes')

    def observe_persistent_write(self, address, size, value, *, pc):
        overlap = self._overlap(address, size)
        if not overlap:
            return
        if self.sequence_pending:
            _guard(type(pc) is int and pc == self._last_pc and type(size) is int and size == 4
                and type(value) is int and (pc, address, size, value) in self._writes,
                'unexpected overwrite during diagnostic discard')
            self._apply_native_write_uncertainty(address, size)
            return  # Unknown-source stores preserve the same shared byte authority in either order.
        _guard(type(value) is int and value >= 0 and value.bit_length() <= size * 8,
               'invalid known overwrite value')
        self._unknown.difference_update(overlap)
        self._known_overwrite_bytes += len(overlap)

    def snapshot(self):
        return dict(enabled=self.enabled, firmware_sha256=UNLOCKED_SHA256,
            policy='EMULATOR POLICY: two nonessential SIM diagnostic scalars through exact disabled logger',
            issued=self._issued, completed=self._completed, sequence_pending=self.sequence_pending,
            read_pc=CONT_PC, count_read_pc=COUNT_PC, gate_pc=GATE_PC, frame_sp=self._sp,
            admitted_opaque_reads=getattr(self, '_total_reads', self._reads),
            known_configuration_reads=getattr(self, '_total_config_reads', self._known_config_reads),
            stack_writes_observed=getattr(self, '_total_writes', self._write_index), expected_stack_writes=len(self._writes),
            repeated_epochs_enabled=getattr(self, '_repeat_enabled', False),
            current_epoch=self._epoch_summary(), completed_epochs=deepcopy(getattr(self, '_epoch_records', [])),
            unknown_range=list(self.unknown_range), unknown_bytes=sorted(self._unknown),
            known_overwrite_bytes=self._known_overwrite_bytes,
            physical_control_readback_and_fifo_count='UNKNOWN; no semantic reply or occupancy supplied',
            status_read='not performed: native F276 reads COUNT34, not STS14',
            effects='no device/guest-memory write, logger call replacement, IRQ, timer/card result or unknown-lane release')
