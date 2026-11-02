"""Finite native post-cleanup SIM parameters; no card/status engine."""
from copy import deepcopy
import hashlib

from phoneemu.errors import Trap
from .provisioning import UNLOCKED_SHA256
from .sim_startup import BASE, RETRY_LIMITS, CONFIGURATION, FIFO_COUNT, FIFO_TIDE, IRQ_ENABLE
from .opaque_sim_status import SIM_STACK, SIM_STACK_SIZE, SIM_ENTRY


WINDOWS = ((0x0817EDE0, 0xA4), (0x0817F1C8, 0x1F4),
           (0x080F6DE8, 0x18C), (0x080F6AF8, 0x30), (0x081A9B88, 0x14))
SELECTOR_BYTES = (b'\1\4\2', b'\1\2\2', b'\1\2\4')
CONFIGURATIONS = (0x43, 0x40, 0)
ACK_FLAGS = (1, 0, 0)
FIRST_LIMIT_VALUES, LIMIT_VALUES = (0x101, 0x100, 0), (0x101, 0, 0)
FIRST_LIMIT_PCS, SECOND_LIMIT_PCS = (0x0817EE1C, 0x0817EE30, 0x0817EE30), (0x0817EE26, 0x0817EE36, 0x0817EE36)


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 post-cleanup SIM configuration: ' + detail)


def _same(left, right):
    if type(left) is not type(right):
        return False
    if isinstance(left, dict):
        return left.keys() == right.keys() and all(_same(left[k], right[k]) for k in left)
    if isinstance(left, (tuple, list)):
        return len(left) == len(right) and all(_same(a, b) for a, b in zip(left, right))
    return left == right


def _matches(state, fields):
    return isinstance(state, dict) and all(k in state and _same(state[k], value) for k, value in fields.items())


class SIMRetryConfiguration:
    """Keep native reconfiguration separate from historical startup requests.

    The startup owner's first timeout/handshake/mask request counters remain
    historical. Actual retained-register and store counters are cumulative.
    This component supplies only documented retained parameter reads; unknown
    CONT/STS, activation responses, retry execution and interrupts stay strict.
    A separate default-off selection permits exactly three remaining parameter
    epochs and records guarded foreign stores; it supplies no input itself.
    """
    def __init__(self, firmware_data, *, owner, memory_read, registers, shutdown_snapshot, enabled=False):
        if type(enabled) is not bool or any(not callable(fn) for fn in (memory_read, registers, shutdown_snapshot)):
            raise ValueError('SIM retry configuration requires a boolean and explicit native proof callbacks')
        if not isinstance(firmware_data, (bytes, bytearray, memoryview)):
            raise ValueError('SIM retry configuration requires the external unlocked image')
        self._image = bytes(firmware_data)
        if len(self._image) != 0x400000 or hashlib.sha256(self._image).hexdigest() != UNLOCKED_SHA256:
            raise ValueError('SIM retry configuration unlocked image identity mismatch')
        self._enabled, self._owner = enabled, owner
        self._read, self._regs, self._shutdown = memory_read, registers, shutdown_snapshot
        self._phase, self._sp = 'initial', None
        self._expected = self._cleanup = None
        self._retry_writes = self._config_writes = self._flush_writes = 0
        self._tide_writes = self._irq_writes = self._strobes = 0
        self._repeated_epochs, self._epoch_id, self._completed_epochs = False, 0, []

    def _initialize_repeat_state(self):
        """Canonicalize old single-use metadata without changing its evidence."""
        if hasattr(self, '_completed_epochs'):
            return
        _guard(self._sp is None or self._phase in ('first-limit-retained', 'limits-retained',
            'configuration-retained', 'fifo-flushed', 'tide-retained', 'irq-mask-retained',
            'status-strobe-recorded'), 'legacy passive sequence has unsupported progress')
        self._repeated_epochs, self._epoch_id, self._completed_epochs = False, int(self._sp is not None), []

    def configure_repeated_epochs(self, *, enabled=False):
        if type(enabled) is not bool:
            raise ValueError('SIM repeated parameter accounting requires a boolean')
        self._initialize_repeat_state()
        _guard(self._phase in ('initial', 'status-strobe-recorded', 'epoch-retired'),
            'cannot change repeated accounting inside a native request/parameter sequence')
        self._repeated_epochs = enabled

    @property
    def enabled(self):
        return self._enabled

    def _ordinary(self, address, size):
        _guard(type(address) is int and type(size) is int and size > 0 and any(
            start <= address < address + size <= end for start, end in
            ((0, 0x100000), (0x08000000, 0x08400000), (0x40000000, 0x4000A000))),
            'proof source is not bounded ordinary memory')
        value = self._read(address, size)
        _guard(isinstance(value, (bytes, bytearray, memoryview)) and len(value) == size,
               'ordinary-memory proof is incomplete')
        return bytes(value)

    def _word(self, address):
        return int.from_bytes(self._ordinary(address, 4), 'little')

    def _task_and_code(self):
        task = self._ordinary(self._word(0x40006594), 0x60)
        word = lambda offset: int.from_bytes(task[offset:offset + 4], 'little')
        _guard(word(0x0C) == 0x5441534B and task[0x10:0x14] == b'SIM\0'
            and word(0x24) == SIM_STACK and word(0x30) == SIM_STACK_SIZE and word(0x5C) == SIM_ENTRY,
            'current task is not the verified native SIM task')
        for address, size in WINDOWS:
            offset = address - 0x08000000
            _guard(self._ordinary(address, size) == self._image[offset:offset + size],
                   'native activation helper, selector loop or caller code changed')

    def _context(self, pc, *, helper=False, epoch=None):
        epoch = (getattr(self, '_epoch_id', 0) or 1) if epoch is None else epoch
        _guard(type(epoch) is int and 1 <= epoch <= 3, 'only three bounded native parameter epochs are known')
        sp = self._regs(13)
        _guard(type(pc) is int and type(self._regs(15)) is int and self._regs(15) == pc
            and type(sp) is int and not sp & 3 and SIM_STACK <= sp < sp + 0x80 <= SIM_STACK + SIM_STACK_SIZE,
            'native parameter writer/frame changed')
        _guard(all(type(self._regs(n)) is int and 0 <= self._regs(n) <= 0xFFFFFFFF for n in range(15)),
               'native register proof is incomplete or has invalid types')
        _guard(all(type(self._regs(n)) is int and self._regs(n) == value for n, value in
            ((5, 0x67B7C), (6, 1), (7, 0x67D2C), (10, SIM_STACK),
             (11, SIM_STACK + SIM_STACK_SIZE - 4), (14, 0x0817EE47 if helper else 0x0817F239))),
            'native parameter caller/register context changed')
        _guard(all(self._word(sp + offset) == value for offset, value in
            ((0x0C, 0x0817F239), (0x4C, 0x080F6EE1), (0x7C, 0x080F6B1D)))
            and self._ordinary(0x67CB2, 3) == SELECTOR_BYTES[epoch - 1]
            and self._ordinary(0x67CFB, 1) == bytes([ACK_FLAGS[epoch - 1]])
            and self._ordinary(0x67CC1, 1) == b'\0' and self._word(sp + 0x30) == 1,
            'actual cold-selector retry or saved caller chain changed')
        self._task_and_code()
        if self._sp is not None:
            _guard(sp == self._sp, 'native retry frame changed within the sequence')
        return sp

    def _start(self, pc):
        self._initialize_repeat_state()
        epoch = self._epoch_id + 1
        sp = self._context(pc, epoch=epoch)
        if epoch > 1:
            _guard(self._repeated_epochs and epoch <= 3 and len(self._completed_epochs) == epoch - 1
                and self._phase == ('new-worker-flushed' if epoch == 2 else 'epoch-retired'),
                'a fresh native completed-cleanup epoch and explicit finite selection are required')
            self._stable(retry_read=True)
            self._epoch_id = epoch
            return
        cleanup = self._shutdown()
        _guard(_matches(cleanup, dict(enabled=True, firmware_sha256=UNLOCKED_SHA256, phase='retired',
            sequence_pending=False, frame_sp=sp - 0x18, activation_frame_sp=sp,
            control_read_inputs=2, virtual_events=1, virtual_status_inputs=1, irq_asserted=False,
            cleanup_flush_writes=1, cleanup_gate=0x0817EF12, cleanup_ram_stores_observed=2,
            cleanup_origin_global_observed=True, native_result3_verified=True, retired_after_cleanup=True)),
            'the genuine first shutdown cleanup/result3 retirement is required')
        state = self._owner.snapshot()
        requirements = (
            ('control_knowledge', dict(known_mask=0, known_value=None, accepted_writes=3)),
            ('retry_limits', dict(enabled=True, value=0x101, reads=3, writes=2, last_write_pc=0x0817EE26)),
            ('configuration', dict(enabled=True, value=3, reads=2, writes=3, last_write_pc=0x0817EE3C)),
            ('fifo', dict(enabled=True, count=None, flush_writes=3, reads=0, last_write_pc=0x0817EEFC)),
            ('tide_configuration', dict(enabled=True, value=1, reads=1, writes=1, last_write_pc=0x081A9B94)),
            ('interrupt_mask', dict(enabled=True, requests=1, value=0x40, last_write_pc=0x0817EEB2)),
            ('status_eligibility', dict(known_mask=0, known_value=None, unknown_mask=0xFFFF,
                clear_strobe_epoch=2, last_strobe_pc=0x0817EE4C, accepted_rx_producer_inputs=0)),
            ('timeout_request', dict(requests=1, disable_requests=1, last_requested_enable=False)),
            ('handshake_configuration', dict(requests=1, value=3)),
        )
        _guard(_matches(state, dict(base=BASE, access_width=2, irq_enable=0x40,
            disable_writes=1, last_write_pc=0x080F6EB4, accepted_active_commands=3))
            and all(_matches(state.get(name), fields) for name, fields in requirements),
            'cumulative first-epoch register/producer history changed')
        self._sp, self._expected, self._cleanup = sp, deepcopy(state), deepcopy(cleanup)
        self._epoch_id = epoch

    def _stable(self, *, retry_read=False, tide_read=False):
        expected = deepcopy(self._expected)
        if retry_read:
            expected['retry_limits']['reads'] += 1
        if tide_read:
            expected['tide_configuration']['reads'] += 1
        _guard(_same(self._shutdown(), self._cleanup) and _same(self._owner.snapshot(), expected),
               'unexpected register read, producer or completed-cleanup history change')
        self._expected = expected

    def read_override(self, address, width):
        if (self.enabled and getattr(self, '_repeated_epochs', False) and address == RETRY_LIMITS
                and self._owner.retry_limit_value in (0x100, 0)):
            _guard(type(width) is int and width == 2, 'cleared limit read width changed')
            phase = self._phase
            if phase == 'first-limit-retained' and self._epoch_id in (2, 3):
                epoch, pc, value = self._epoch_id, 0x0817EE32, FIRST_LIMIT_VALUES[self._epoch_id - 1]
            elif phase == 'epoch-retired' and self._epoch_id == 2:
                epoch, pc, value = 3, 0x0817EE2A, 0
            else:
                raise Trap('Unsupported OT208 cleared SIM retry limit read outside the exact native RMW')
            self._context(pc, epoch=epoch); self._stable()
            _guard(self._owner.retry_limit_value == value, 'actual cleared retry limit latch changed')
            self._owner.retry_limit_reads += 1
            self._owner._retry_read_value = value
            return value  # Actual native R/W parameter; no retry result or protocol execution.
        if not self.enabled or not self._config_writes or address != CONFIGURATION:
            return None
        _guard(type(width) is int and width == 2, 'retained configuration read width changed')
        self._stable()
        value = CONFIGURATIONS[self._epoch_id - 1]
        _guard(self._owner.configuration_value == value,
               'native retained SIMSEL/ACK word changed')
        self._owner.configuration_reads += 1
        self._expected = deepcopy(self._owner.snapshot())
        return value  # Actual preceding MCU write, never a physical voltage or protocol result.

    def write_override(self, address, width, value, *, pc):
        if not self.enabled:
            return False
        self._initialize_repeat_state()
        if self._repeated_epochs and self._phase == 'epoch-retired' and pc == 0x0817F1D2:
            return self._new_worker_flush(address, width, value, pc)
        starting = self._phase in ('initial', 'epoch-retired', 'new-worker-flushed')
        if starting:
            if not _matches(self._shutdown(), dict(phase='retired', retired_after_cleanup=True)):
                return False  # Original startup keeps its existing owner.
            epoch = self._epoch_id + 1
            _guard(1 <= epoch <= 3, 'only three remaining initial parameter sequences are supported')
            _guard((address, width, value, pc) == (RETRY_LIMITS, 2,
                FIRST_LIMIT_VALUES[epoch - 1], FIRST_LIMIT_PCS[epoch - 1])
                and all(type(v) is int for v in (address, width, value, pc)),
                'only the actual ordered ACK-dependent limit rewrite can start reconfiguration')
            self._start(pc)
        else:
            _guard(all(type(v) is int for v in (address, width, value, pc)) and width == 2,
                   'parameter access width/type changed')
        owner = self._owner
        if starting or self._phase == 'first-limit-retained':
            first = starting
            index = self._epoch_id - 1
            target = FIRST_LIMIT_PCS[index] if first else SECOND_LIMIT_PCS[index]
            old = (0x101 if first and self._epoch_id < 3 else 0 if first else FIRST_LIMIT_VALUES[index])
            data = FIRST_LIMIT_VALUES[index] if first else LIMIT_VALUES[index]
            self._context(pc)
            if not first:
                self._stable(retry_read=True)
            _guard((address, value, pc) == (RETRY_LIMITS, data, target)
                and type(owner._retry_read_value) is int and owner._retry_read_value == old
                and self._regs(0) == RETRY_LIMITS and self._regs(1) == CONFIGURATIONS[self._epoch_id - 1]
                and self._regs(3 if first or self._epoch_id > 1 else 2) == value and self._regs(4) == 0x67CAC,
                'actual ACK-dependent rewrite lacks its ordered native read/RMW')
            owner.retry_limit_value = value
            owner.retry_limit_writes += 1
            owner.last_retry_limit_write_pc, owner._retry_read_value = pc, None
            self._retry_writes += 1
            self._phase = 'first-limit-retained' if first else 'limits-retained'
        elif self._phase == 'limits-retained':
            self._context(pc); self._stable()
            _guard((address, value, pc) == (CONFIGURATION, CONFIGURATIONS[self._epoch_id - 1], 0x0817EE3C)
                and self._regs(1) == value and self._regs(4) == BASE,
                'only the native ACK3/exact requested SIMSEL configuration is supported')
            owner.configuration_value = value
            owner.configuration_writes += 1
            owner.last_configuration_write_pc = pc
            self._config_writes += 1
            self._phase = 'configuration-retained'
        elif self._phase == 'configuration-retained':
            self._context(pc); self._stable()
            _guard((address, value, pc) == (FIFO_COUNT, 1, 0x0817EE3E)
                and self._regs(0) == RETRY_LIMITS and self._regs(4) == BASE,
                'only the following actual native COUNT1 flush is supported')
            owner.fifo_count = 0
            owner.fifo_flush_writes += 1
            owner.last_fifo_flush_pc = pc
            self._flush_writes += 1
            self._phase = 'fifo-flushed'
        elif self._phase == 'fifo-flushed':
            self._context(pc, helper=True); self._stable(tide_read=True)
            _guard((address, value, pc) == (FIFO_TIDE, 1, 0x081A9B94)
                and self._regs(0) == 1 and self._regs(1) == 0 and self._regs(2) == RETRY_LIMITS
                and type(owner._tide_read_value) is int and owner._tide_read_value == 1,
                'only the native argument2/subtract1 retained tide rewrite is supported')
            owner.tide_writes += 1
            owner.last_tide_write_pc, owner._tide_read_value = pc, None
            self._tide_writes += 1
            self._phase = 'tide-retained'
        elif self._phase == 'tide-retained':
            self._context(pc, helper=True); self._stable()
            _guard((address, value, pc) == (IRQ_ENABLE, 0x122, 0x0817EE4A)
                and self._regs(0) == value and self._regs(4) == BASE,
                'only the following actual native IRQ122 request is supported')
            owner.irq_enable_value, owner.last_interrupt_mask_write_pc = value, pc
            self._irq_writes += 1
            self._phase = 'irq-mask-retained'
        else:
            raise Trap('Unsupported OT208 SIM retry follow-up: activation, status and further requests remain diagnostic')
        self._expected = deepcopy(owner.snapshot())
        return True

    def _new_worker_flush(self, address, width, value, pc):
        """Retain the real FIFO clear when the outer loop enters worker two."""
        sp = self._regs(13)
        _guard(self._epoch_id == 1 and len(self._completed_epochs) == 1
            and all(type(v) is int for v in (address, width, value, pc, sp))
            and (address, width, value, pc) == (FIFO_COUNT, 2, 1, 0x0817F1D2)
            and sp == self._sp + 0x10 and self._regs(15) == pc
            and all(type(self._regs(n)) is int and self._regs(n) == v for n, v in
                ((0, 1), (1, RETRY_LIMITS), (7, 2), (14, 0x080F6EE1)))
            and self._word(sp + 0x3C) == 0x080F6EE1 and self._word(sp + 0x6C) == 0x080F6B1D,
            'only the one actual second-worker COUNT1 flush is supported')
        self._task_and_code(); self._stable()
        self._owner.fifo_count = 0
        self._owner.fifo_flush_writes += 1
        self._owner.last_fifo_flush_pc = pc
        self._flush_writes += 1
        self._phase = 'new-worker-flushed'
        self._expected = deepcopy(self._owner.snapshot())
        return True

    def record_external_epoch_write(self, *, address, width, value, pc, epoch, guard_snapshot):
        """Observe another guard's actual native store, never admit it here."""
        self._initialize_repeat_state()
        stages = {
            0x0817EE66: ('status-strobe-recorded', 'activation-requested', BASE, 1, 'activation', 0x0817EE68),
            0x0817EE98: ('activation-requested', 'clock-on-requested', BASE, 1, 'clock-on', 0x0817EE9A),
            0x0817EEB2: ('clock-on-requested', 'shutdown-mask-retained', IRQ_ENABLE, 0x40, 'irq-mask', 0x0817EEB2),
            0x0817EEBA: ('shutdown-mask-retained', 'off-requested', BASE, 0, 'off', 0x0817EEBC),
            0x0817EEFC: ('off-requested', 'cleanup-flushed', FIFO_COUNT, 1, 'cleanup', 0x0817EEFC),
        }
        _guard(self.enabled and self._repeated_epochs and type(epoch) is int and epoch == self._epoch_id
            and 1 <= epoch <= 3 and len(self._completed_epochs) == epoch - 1
            and all(type(v) is int for v in (address, width, value, pc)) and width == 2 and pc in stages,
            'finite external writer selection, epoch or access type changed')
        prior, following, target, data, stage, native_pc = stages[pc]
        _guard(self._phase == prior and (address, value) == (target, data)
            and type(self._regs(15)) is int and self._regs(15) == native_pc
            and type(self._regs(13)) is int and self._regs(13) == self._sp - (0 if stage == 'activation' else 0x18)
            and _matches(guard_snapshot, dict(enabled=True, firmware_sha256=UNLOCKED_SHA256,
                epoch_id=epoch, stage=stage, native_pc=native_pc, post_pc=native_pc, value=value,
                frame_sp=self._regs(13), activation_frame_sp=self._sp,
                board_store_validated=True, global_store_observed=True)),
            'foreign writer requires exact current native guard and both store observations')
        self._task_and_code(); self._stable()
        if stage == 'cleanup':
            _guard(_matches(guard_snapshot, dict(virtual_events=1, virtual_status_inputs=1,
                irq_asserted=False, cleanup_native_result3_present=True))
                and self._ordinary(0x67CC8, 1) == b'\3' and self._word(0x67D24) == 0x40,
                'native SIMOFF result3/status40 is required before cleanup accounting')
        if address == BASE:
            self._owner.accepted_controller_writes += 1
        elif address == IRQ_ENABLE:
            self._owner.irq_enable_value, self._owner.last_interrupt_mask_write_pc = value, pc
        else:
            self._owner.fifo_count = 0
            self._owner.fifo_flush_writes += 1
            self._owner.last_fifo_flush_pc = pc
        self._phase, self._expected = following, deepcopy(self._owner.snapshot())

    def finish_epoch(self, *, epoch, guard_snapshot):
        """Archive real native result3 cleanup without resetting any owner count."""
        self._initialize_repeat_state()
        _guard(self.enabled and self._repeated_epochs and type(epoch) is int and epoch == self._epoch_id
            and 1 <= epoch <= 3 and len(self._completed_epochs) == epoch - 1
            and self._phase == 'cleanup-flushed' and self._regs(15) == 0x0817EF12
            and self._regs(13) == self._sp - 0x18
            and _matches(guard_snapshot, dict(enabled=True, firmware_sha256=UNLOCKED_SHA256,
                epoch_id=epoch, stage='cleanup-retired', native_pc=0x0817EF12,
                phase='retired', sequence_pending=False, frame_sp=self._sp - 0x18,
                activation_frame_sp=self._sp, control_read_inputs=2,
                virtual_events=1, virtual_status_inputs=1, irq_asserted=False,
                cleanup_flush_writes=1, cleanup_ram_stores_observed=2,
                cleanup_gate=0x0817EF12, native_result3_verified=True, retired_after_cleanup=True,
                selector=SELECTOR_BYTES[epoch - 1][2], configuration=CONFIGURATIONS[epoch - 1])),
            'only a fresh native completed cleanup may retire a finite retry epoch')
        _guard(_matches(guard_snapshot.get('activation'), dict(epoch_id=epoch, virtual_events=1,
                virtual_status_inputs=1, retired_for_deactivation=True, irq_asserted=False))
            and _matches(guard_snapshot.get('deactivation'), dict(epoch_id=epoch, phase='retired',
                native_result3_verified=True, retired_after_cleanup=True))
            and _matches(guard_snapshot.get('diagnostic'), dict(epoch_id=epoch, issued=True,
                completed=True, admitted_opaque_reads=2, known_configuration_reads=1,
                stack_writes_observed=32)), 'current failure/logger/shutdown history is incomplete')
        self._task_and_code(); self._stable()
        self._completed_epochs.append(dict(epoch_id=epoch, selector=SELECTOR_BYTES[epoch - 1][2],
            configuration=CONFIGURATIONS[epoch - 1], cleanup=deepcopy(guard_snapshot),
            owner=deepcopy(self._expected)))
        self._phase = 'epoch-retired'

    def record_status_read_strobe(self, *, pc):
        _guard(self.enabled and self._phase == 'irq-mask-retained' and type(pc) is int and pc == 0x0817EE4C
            and self._regs(15) == 0x0817EE50 and self._regs(0) == 0x67B7C,
            'only the exact completed retry status clobber may record a strobe')
        self._context(0x0817EE50, helper=True); self._stable()
        self._owner.status_clear_strobe_epoch += 1
        self._owner.last_status_strobe_pc = pc
        self._strobes += 1
        self._phase = 'status-strobe-recorded'
        self._expected = deepcopy(self._owner.snapshot())

    def snapshot(self):
        self._initialize_repeat_state()
        return dict(enabled=self.enabled, firmware_sha256=UNLOCKED_SHA256, phase=self._phase,
            epoch_id=self._epoch_id or None,
            frame_sp=self._sp, retry_writes=self._retry_writes, configuration_writes=self._config_writes,
            fifo_flush_writes=self._flush_writes, tide_writes=self._tide_writes,
            irq_mask_writes=self._irq_writes, status_read_strobes=self._strobes,
            repeated_epochs_enabled=self._repeated_epochs, completed_epochs=deepcopy(self._completed_epochs),
            policy='documented retained parameter rewrites and exact native SIMSEL-pin requests only',
            effects='no CONT/status/card response, protocol retry, timer, IRQ, guest-memory write or unknown-lane release')
