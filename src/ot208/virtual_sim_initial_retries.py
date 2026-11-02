"""Default-off approved test policy for three remaining initial SIM requests.

These deliberately repeated20/40 inputs require explicit selection. Original epoch
objects and absolute hardware counters are preserved, never normalized/reset.
"""
from copy import deepcopy
import hashlib

from phoneemu.errors import Trap
from .provisioning import UNLOCKED_SHA256
from .opaque_sim_status import SIM_STACK, SIM_STACK_SIZE, SIM_ENTRY
from .opaque_sim_deactivation_probe import OpaqueSIMDeactivationProbe
from .opaque_sim_diagnostics import _signature
from .virtual_sim_no_atr import (VirtualSIMNoATR, BASE, STATUS, READ_PC, OR_PC,
    WRITE_PC, POST_PC, STATUS_PC, CODE_WINDOWS)
from .virtual_sim_deactivation import VirtualSIMDeactivation


SELECTORS, CONFIGURATIONS, REQUESTED = (2, 2, 4), (0x43, 0x40, 0), (4, 2, 2)
ACK_FLAGS, RETRY_VALUES = (1, 0, 0), (0x101, 0, 0)
RETRY_WRITERS = (0x0817EE26, 0x0817EE36, 0x0817EE36)
FLUSHES_BEFORE_ACT = (4, 7, 9)


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 initial SIM retry proposal: ' + detail)


def _same(left, right):
    if type(left) is not type(right): return False
    if isinstance(left, dict):
        return left.keys() == right.keys() and all(_same(left[k], right[k]) for k in left)
    if isinstance(left, (list, tuple)):
        return len(left) == len(right) and all(_same(a, b) for a, b in zip(left, right))
    return left == right


def _matches(value, fields):
    return isinstance(value, dict) and all(k in value and _same(value[k], v) for k, v in fields.items())


class _RetryActivation(VirtualSIMNoATR):
    def __init__(self, master, epoch):
        self._master, self._epoch_id = master, epoch
        super().__init__(master._image, memory_read=master._diagnostic_read,
            registers=master._regs, sim_snapshot=master._sim,
            second_status_snapshot=master._status, clock=master._clock,
            on_irq=master._irq_callback, on_activation=self._record_activation,
            instructions_per_qbit=master.instructions_per_qbit, enabled=True)

    def _native_frame(self, sp):
        _guard(type(sp) is int, 'native activation stack is not an exact integer')
        for address in (0x40006594, sp + 0x0C, sp + 0x4C, sp + 0x7C):
            self._master._semantic(address, 4)
        return super()._native_frame(sp)  # Whole-frame bytes are only compared, never learned.

    def _quiet_prefix(self, sp):
        return self._master._request_proof(self._epoch_id, sp)

    def _request_registers(self, sp):
        # The second outer worker cleared its real ACK-mode byte. Its native
        # EE2A/EE30/EE36 path leaves R3=0, unlike the first worker's EE1C path.
        expected = super()._request_registers(sp)
        expected[3] = ACK_FLAGS[self._epoch_id - 1]
        return expected

    def _record_activation(self, *, pc, value):
        self._master._record_write(BASE, value, pc, self, post_pc=POST_PC)

    def observe_instruction(self, pc, *, r0=None, r1=None, r2=None, cpsr=None, sp=None):
        if not self.sequence_pending: return
        _guard(type(pc) is int and pc == self._next and self._regs(15) == pc and sp == self._sp,
            'native retry activation diverged before its post-store gate')
        self._code(CODE_WINDOWS)
        target = 0 if pc == OR_PC else 1
        _guard(type(r0) is int and r0 == target and self._regs(0) == target
            and r1 == BASE and r2 == self._entry[2]
            and all(type(self._regs(n)) is int and self._regs(n) == self._entry[n] for n in range(1, 15))
            and type(cpsr) is int and cpsr == (0x80000033 if pc == OR_PC else 0x33)
            and self._ordinary(sp, 0x80) == self._frame
            and _same(self._sim(), self._proof) and _same(self._second(), self._second_proof),
            'retry activation context, flags or genuine setup/strobe proof changed')
        if pc == OR_PC: self._next = WRITE_PC
        elif pc == WRITE_PC: self._next = POST_PC
        else:
            _guard(self._board_store and self._global_store, 'both real retry ACT1 observers are required')
            tick = self._tick()
            self._activation(pc=WRITE_PC, value=1)
            expected = deepcopy(self._proof)
            expected['control_knowledge'].update(known_mask=0, known_value=None,
                accepted_writes=expected['control_knowledge']['accepted_writes'] + 1)
            expected['status_eligibility'].update(known_mask=0, known_value=None, unknown_mask=0xFFFF)
            expected['fifo']['count'] = None
            _guard(_same(self._sim(), expected), 'retry ACT1 did not preserve absolute owner history')
            self._active_proof = deepcopy(expected)
            self._start, self._deadline = tick, tick + self._delay
            self._armed, self._next = True, None

    def snapshot(self):
        result = super().snapshot()
        result.update(epoch_id=self._epoch_id,
            policy='EMULATOR POLICY: one explicitly selected additional native ACT1/noATR20 epoch',
            activation_owner_signature=_signature(self._active_proof) if self._active_proof is not None else None)
        return result


class _RetryFailureProbe(OpaqueSIMDeactivationProbe):
    def __init__(self, master, epoch, activation):
        self._master, self._epoch_id = master, epoch
        super().__init__(master._image, memory_read=master._diagnostic_read, registers=master._regs,
            sim_snapshot=master._sim, failure_snapshot=activation.snapshot,
            diagnostic_snapshot=master._diagnostics.snapshot, enabled=True)

    def _context(self, sp):
        for offset in (0x24, 0x64, 0x94): self._master._semantic(sp + offset, 4)
        return super()._context(sp)

    def _proof_now(self, sp):
        state, failure, diagnostic = self._sim(), self._failure(), self._diagnostic()
        epoch = self._epoch_id
        self._master._active_owner(epoch, 3 * epoch + 1, 0x122)
        _guard(_matches(failure, dict(epoch_id=epoch, enabled=True, frame_sp=sp + 0x18,
            virtual_events=1, virtual_status_inputs=1, irq_asserted=False,
            retired_for_deactivation=False))
            and failure.get('activation_owner_signature') == _signature(state),
            'new failure probe has no matching fresh consumed retry failure')
        _guard(_matches(diagnostic.get('current_epoch'), dict(epoch_id=epoch,
            issued=True, completed=True, frame_sp=sp + 0x28, admitted_opaque_reads=2,
            known_configuration_reads=1, stack_writes_observed=32)),
            'the current shared logger epoch is not genuinely complete')
        return deepcopy(state), deepcopy(failure), deepcopy(diagnostic)

    def snapshot(self):
        return dict(super().snapshot(), epoch_id=self._epoch_id,
            policy='bounded retained-RW1 mask only; unknown high control lanes remain unknown')


class _RetryShutdown(VirtualSIMDeactivation):
    def __init__(self, master, epoch, activation, probe):
        self._master, self._epoch_id = master, epoch
        super().__init__(master._image, memory_read=master._semantic, registers=master._regs,
            sim_snapshot=master._sim, cold_snapshot=activation.snapshot,
            diagnostic_snapshot=master._diagnostics.snapshot, probe_snapshot=probe.snapshot,
            clock=master._clock, on_irq=master._irq_callback,
            on_handoff=activation.record_deactivation_handoff, on_write=self._foreign_write,
            instructions_per_qbit=master.instructions_per_qbit, enabled=True)

    def _owner(self, controllers, mask, writer):
        return self._master._active_owner(self._epoch_id, 3 * self._epoch_id + controllers, mask,
            writer=writer)

    def _provenance(self, sp, *, retired):
        cold, diagnostic, probe = self._cold(), self._diagnostic(), self._probe()
        epoch = self._epoch_id
        _guard(_matches(cold, dict(epoch_id=epoch, enabled=True, firmware_sha256=UNLOCKED_SHA256,
            sequence_pending=False, activation_epoch_started=True, frame_sp=sp + 0x18,
            virtual_events=1, virtual_status_inputs=1, irq_asserted=False,
            retired_for_deactivation=retired)), 'retry shutdown cannot reuse an old activation epoch')
        _guard(_matches(diagnostic.get('current_epoch'), dict(epoch_id=epoch,
            issued=True, completed=True, frame_sp=sp + 0x28, admitted_opaque_reads=2,
            known_configuration_reads=1, stack_writes_observed=32))
            and _matches(probe, dict(epoch_id=epoch, enabled=True, issued=True, completed=True,
                sequence_pending=False, admitted_reads=1, frame_sp=sp,
                modeled_rw_known_mask=3, modeled_rw_value=1)),
            'retry shutdown needs this epoch\'s diagnostic and masked-probe proofs')
        return deepcopy(cold)

    def _foreign_write(self, *, address, width, value, pc):
        self._master._record_write(address, value, pc, self)

    def snapshot(self):
        return dict(super().snapshot(), epoch_id=self._epoch_id,
            policy='EMULATOR POLICY: one explicitly selected additional native OFF0/SIMOFF40 epoch')


class _RetainedZeroProbe:
    def __init__(self, master, kind):
        self._master, self._kind, self._next = master, kind, None
        self._entry = self._frame = self._proof = self._sp = self._flags = None
        self._issued = False

    @property
    def sequence_pending(self): return self._next is not None

    def read_override(self, address, width, *, pc, sp, r2=None):
        _guard(not self._issued and all(type(v) is int for v in (address, width, pc, sp))
            and (address, width, pc) == (BASE, 2, 0x0817EE8A), 'only one exact retained-zero probe is prepared')
        m, caller = self._master, 0x0817F1E7 if self._kind == 'new-worker' else 0x080F6DD9
        registers = tuple(m._regs(n) for n in range(15))
        _guard(all(type(v) is int and 0 <= v <= 0xFFFFFFFF for v in registers)
            and registers[6] == BASE and registers[13] == sp and registers[14] == caller
            and type(m._regs(15)) is int and m._regs(15) == pc
            and SIM_STACK <= sp < sp + 0x30 <= SIM_STACK + SIM_STACK_SIZE
            and int.from_bytes(m._semantic(sp + 0x24, 4), 'little') == caller,
            'native retained-zero caller/frame changed')
        m._task()
        m._code(((0x0817EE84, 0xB4), (0x0817F1C8, 0x38), (0x080F6DC8, 0x20)))
        state = m._sim()
        expected_count = 6 if self._kind == 'new-worker' else 12
        _guard(_matches(state.get('control_knowledge'), dict(accepted_writes=expected_count,
            known_mask=0, known_value=None)) and not m.irq_asserted
            and len(m._records) == (1 if self._kind == 'new-worker' else 3)
            and m._records[-1]['deactivation']['retired_after_cleanup'],
            'retained-zero probe lacks the exact latest native OFF0/cleanup history')
        self._entry, self._sp = registers, sp
        self._frame, self._proof = m._diagnostic_read(sp, 0x30), deepcopy(state)
        self._issued, self._next = True, 0x0817EE8C
        return 0  # Only actual last-written R/W0 is used; unknown high lanes die at LSLS31.

    def observe_instruction(self, pc, *, r0=None, r1=None, r2=None, cpsr=None, sp=None):
        m = self._master
        _guard(type(pc) is int and pc == self._next and m._regs(15) == pc and sp == self._sp
            and r0 == m._regs(0) == 0 and r1 == self._entry[1] and r2 == self._entry[2]
            and all(type(m._regs(n)) is int and m._regs(n) == self._entry[n] for n in range(1, 15))
            and type(cpsr) is int and cpsr & 0xFF == 0x33
            and m._diagnostic_read(sp, 0x30) == self._frame and _same(m._sim(), self._proof),
            'retained-zero scalar did not follow its exact native store-free mask')
        m._code(((pc, 2),))
        if pc == 0x0817EE8C: self._flags, self._next = cpsr, 0x0817EE8E
        else:
            _guard(cpsr == ((self._flags & ~0xE0000000) | 0x40000000),
                'retained-zero LSLS31 failed to establish known NZC')
            self._next = None

    def observe_guest_write(self, *args, **kwargs):
        _guard(not self.sequence_pending, 'unexpected write during a retained-zero probe')

    def write_override(self, *args, **kwargs):
        _guard(not self.sequence_pending, 'unexpected device write during a retained-zero probe')
        return False

    def snapshot(self):
        return dict(kind=self._kind, issued=self._issued, completed=self._issued and not self.sequence_pending,
            sequence_pending=self.sequence_pending, frame_sp=self._sp, modeled_rw_mask=3,
            modeled_rw_value=0, physical_full_control_known_mask=0)


class VirtualSIMInitialRetries:
    def __init__(self, firmware_data, *, memory_read, diagnostic_memory_read, registers,
                 sim_snapshot, retry_snapshot, retry_status_snapshot, first_shutdown_snapshot,
                 diagnostics, clock, on_irq, on_write=None, on_epoch_complete=None,
                 instructions_per_qbit=32, enabled=False):
        if type(enabled) is not bool or type(instructions_per_qbit) is not int or instructions_per_qbit <= 0:
            raise ValueError('Initial SIM retries require an explicit boolean and positive nominal clock ratio')
        callbacks = (memory_read, diagnostic_memory_read, registers, sim_snapshot, retry_snapshot,
                     retry_status_snapshot, first_shutdown_snapshot, clock, on_irq)
        if any(not callable(fn) for fn in callbacks) or enabled and any(not callable(fn) for fn in (on_write, on_epoch_complete)):
            raise ValueError('Initial SIM retries require explicit memory, provenance and metadata callbacks')
        if not isinstance(firmware_data, (bytes, bytearray, memoryview)):
            raise ValueError('Initial SIM retries require the external unlocked image')
        if any(fn is not None and not callable(fn) for fn in (on_write, on_epoch_complete)):
            raise ValueError('Initial SIM retry metadata observers must be callable')
        if enabled and any(not callable(getattr(diagnostics, name, None)) for name in
                ('configure_repeated_epochs', 'prepare_next_epoch', 'check_functional_read', 'snapshot')):
            raise ValueError('Initial SIM retries require one persistent diagnostic authority')
        self._image = bytes(firmware_data)
        if len(self._image) != 0x400000 or hashlib.sha256(self._image).hexdigest() != UNLOCKED_SHA256:
            raise ValueError('Initial SIM retry external image identity mismatch')
        self._enabled, self.instructions_per_qbit = enabled, instructions_per_qbit
        self._memory, self._diagnostic_read, self._regs, self._sim = memory_read, diagnostic_memory_read, registers, sim_snapshot
        self._retry, self._status, self._first = retry_snapshot, retry_status_snapshot, first_shutdown_snapshot
        self._diagnostics, self._clock, self._irq_callback = diagnostics, clock, on_irq
        self._write_callback, self._finish_callback = on_write, on_epoch_complete
        self._epoch, self._phase = 0, 'await-request'
        self._activation = self._shutdown = self._probe = self._actor = None
        self._records, self._zero_records = [], []
        self._zero = None
        if enabled: diagnostics.configure_repeated_epochs(enabled=True)

    @property
    def enabled(self): return self._enabled

    @property
    def sequence_pending(self): return self._actor is not None and self._actor.sequence_pending

    @property
    def irq_asserted(self):
        return bool(self._activation is not None and self._activation.irq_asserted
            or self._shutdown is not None and self._shutdown.irq_asserted)

    def _semantic(self, address, size):
        self._diagnostics.check_functional_read(address, size)
        return self._memory(address, size)

    def _code(self, windows):
        for address, size in windows:
            offset = address - 0x08000000
            _guard(self._semantic(address, size) == self._image[offset:offset + size], 'native retry code or literal changed')

    def _task(self):
        pointer = int.from_bytes(self._semantic(0x40006594, 4), 'little')
        task = self._semantic(pointer, 0x60)
        word = lambda o: int.from_bytes(task[o:o + 4], 'little')
        _guard(word(0xC) == 0x5441534B and task[0x10:0x14] == b'SIM\0'
            and word(0x24) == SIM_STACK and word(0x30) == SIM_STACK_SIZE and word(0x5C) == SIM_ENTRY,
            'current native task is not the registered SIM worker')

    def _active_owner(self, epoch, controllers, mask, *, writer=None):
        state = self._sim()
        expected_writer = 0x0817EE4A if mask == 0x122 else 0x0817EEB2
        _guard(_matches(state, dict(base=BASE, access_width=2, irq_enable=mask, disable_writes=1,
            last_write_pc=0x080F6EB4, accepted_active_commands=3,
            status_pending_atr_clock_completion_and_data='UNKNOWN; unsupported'))
            and _matches(state.get('control_knowledge'), dict(known_mask=0, known_value=None, accepted_writes=controllers))
            and _matches(state.get('status_eligibility'), dict(known_mask=0, known_value=None, unknown_mask=0xFFFF,
                clear_strobe_epoch=2 + epoch, last_strobe_pc=0x0817EE4C, accepted_rx_producer_inputs=0))
            and _matches(state.get('configuration'), dict(value=CONFIGURATIONS[epoch - 1], reads=2,
                writes=3 + epoch, last_write_pc=0x0817EE3C))
            and _matches(state.get('fifo'), dict(count=None, flush_writes=FLUSHES_BEFORE_ACT[epoch - 1], reads=0))
            and _matches(state.get('retry_limits'), dict(enabled=True, value=RETRY_VALUES[epoch - 1],
                reads=2 + 2 * epoch, writes=2 + 2 * epoch, last_write_pc=RETRY_WRITERS[epoch - 1]))
            and _matches(state.get('tide_configuration'), dict(enabled=True, value=1,
                reads=1 + epoch, writes=1 + epoch, last_write_pc=0x081A9B94))
            and _matches(state.get('timeout_request'), dict(enabled=True, requests=1,
                disable_requests=1, last_requested_enable=False, pending_execution_unimplemented=True))
            and _matches(state.get('handshake_configuration'), dict(enabled=True, requests=1, value=3))
            and _matches(state.get('baud_rate'), dict(enabled=True, value=0x05D1, writes=1))
            and _matches(state.get('waiting_time'), dict(enabled=True, value=0x09D4, writes=1))
            and _matches(state.get('interrupt_mask'), dict(enabled=True, requests=1, value=mask,
                last_write_pc=expected_writer if writer is None else writer)),
            'absolute retry hardware history is stale, reset or incompatible')
        return deepcopy(state)

    def _request_proof(self, epoch, sp):
        state = self._active_owner(epoch, 3 * epoch, 0x122)
        ledger, status = self._retry(), self._status()
        _guard(_matches(ledger, dict(enabled=True, firmware_sha256=UNLOCKED_SHA256,
            epoch_id=epoch, phase='status-strobe-recorded', frame_sp=sp, retry_writes=2 * epoch,
            configuration_writes=epoch, fifo_flush_writes=(1, 3, 4)[epoch - 1],
            tide_writes=epoch, irq_mask_writes=epoch, status_read_strobes=epoch)),
            'the genuine cumulative passive retry ledger is required')
        current_status = status.get('current_epoch', status) if isinstance(status, dict) else None
        _guard(_matches(status, dict(enabled=True, firmware_sha256=UNLOCKED_SHA256))
            and _matches(current_status, dict(issued=True, completed=True, sequence_pending=False, read_pc=0x0817EE4C,
            clobber_gate=0x0817EE50, frame_sp=sp, owner_clear_strobe_epoch=2 + epoch,
            admitted_reads=1, completed_discards=1, physical_status_known_mask=0))
            and current_status.get('epoch_id', epoch if epoch == 1 else None) == epoch,
            'this request has no fresh immutable native status-clobber proof')
        _guard(self._semantic(0x67CB4, 1) == bytes([SELECTORS[epoch - 1]])
            and self._semantic(0x67CB3, 1) == bytes([REQUESTED[epoch - 1]])
            and self._semantic(0x67CFB, 1) == bytes([ACK_FLAGS[epoch - 1]])
            and self._semantic(0x67CC1, 1) == b'\0' and self._semantic(0x67CB1, 1) == b'\0',
            'the exact native cold-selector path changed; warm/card requests are unsupported')
        return state, deepcopy(status)

    def _begin(self):
        epoch = len(self._records) + 1
        _guard(1 <= epoch <= 3 and self._phase == 'await-request', 'only three ordered initial retry epochs are proposed')
        if epoch == 1:
            _guard(_matches(self._first(), dict(enabled=True, phase='retired', retired_after_cleanup=True,
                native_result3_verified=True, virtual_events=1, virtual_status_inputs=1, irq_asserted=False)),
                'the original first shutdown must remain completed and retired')
        else:
            _guard(self._records[-1]['deactivation']['retired_after_cleanup'], 'the prior retry cleanup is incomplete')
        self._epoch = epoch
        self._activation = _RetryActivation(self, epoch)
        self._probe = self._shutdown = None
        self._phase = 'activation-request'

    def _record_write(self, address, value, pc, actor, **extra):
        stages = {0x0817EE66: ('activation', 0x0817EE68), 0x0817EE98: ('clock-on', 0x0817EE9A),
                  0x0817EEB2: ('irq-mask', 0x0817EEB2), 0x0817EEBA: ('off', 0x0817EEBC),
                  0x0817EEFC: ('cleanup', 0x0817EEFC)}
        _guard(pc in stages, 'no foreign output is proposed for this writer')
        stage, post = stages[pc]
        proof = dict(actor.snapshot(), **extra)
        if stage == 'activation':
            board, global_store = proof['board_store_validated'], proof['global_store_observed']
        else:
            prefix = 'first' if stage in ('clock-on', 'irq-mask') else 'off'
            board, global_store = proof[prefix + '_board_store_validated'], proof[prefix + '_global_store_observed']
        proof.update(enabled=True, firmware_sha256=UNLOCKED_SHA256, epoch_id=self._epoch,
            stage=stage, native_pc=self._regs(15), post_pc=post, value=value,
            activation_frame_sp=self._activation.snapshot()['frame_sp'],
            board_store_validated=board, global_store_observed=global_store)
        if stage == 'cleanup':
            proof['cleanup_native_result3_present'] = (self._semantic(0x67CC8, 1) == b'\3'
                and self._semantic(0x67D24, 4) == b'\x40\0\0\0')
        self._write_callback(address=address, width=2, value=value, pc=pc,
            epoch=self._epoch, guard_snapshot=proof)

    def read_override(self, address, width, *, pc, sp, r2=None):
        if not self.enabled: return None
        if self._epoch == 0:
            # This owner is installed at reset, beside the separately approved
            # first request/shutdown owners. It has no authority before their
            # native cleanup retires; it must not intercept their first ACT.
            first = self._first()
            if not isinstance(first, dict) or first.get('retired_after_cleanup') is not True:
                return None
        if address == BASE and pc == READ_PC and self._phase == 'await-request': self._begin()
        if self._phase == 'activation-request':
            value = self._activation.read_override(address, width, pc=pc, sp=sp, r2=r2)
            if value is not None: self._actor = self._activation
            return value
        if address == STATUS and self._phase == 'no-atr-wait':
            value = self._activation.read_override(address, width, pc=pc, sp=sp, r2=r2)
            if value is not None:
                self._diagnostics.prepare_next_epoch(epoch_id=self._epoch,
                    virtual_sim_snapshot=self._activation.snapshot)
                self._phase = 'diagnostics'
            return value
        if self._phase == 'diagnostics':
            value = self._diagnostics.read_override(address, width, pc=pc, sp=sp, r2=r2)
            if value is not None: self._actor = self._diagnostics
            return value
        if address == BASE and pc == 0x0817EE8A and self._phase == 'failure-probe':
            self._probe = _RetryFailureProbe(self, self._epoch, self._activation)
            self._actor = self._probe
            return self._probe.read_override(address, width, pc=pc, sp=sp, r2=r2)
        if self._phase in ('deactivation', 'simoff-wait'):
            if self._shutdown is None:
                self._shutdown = _RetryShutdown(self, self._epoch, self._activation, self._probe)
            value = self._shutdown.read_override(address, width, pc=pc, sp=sp, r2=r2)
            if value is not None and self._shutdown.sequence_pending: self._actor = self._shutdown
            return value
        if address == BASE and pc == 0x0817EE8A and self._phase in ('await-request', 'finished'):
            kind = 'new-worker' if len(self._records) == 1 else 'final' if len(self._records) == 3 else None
            _guard(kind is not None and not any(r['kind'] == kind for r in self._zero_records),
                'no additional retained-zero probe is proposed for this boundary')
            self._zero = _RetainedZeroProbe(self, kind)
            self._actor = self._zero
            return self._zero.read_override(address, width, pc=pc, sp=sp, r2=r2)
        return None

    def write_override(self, address, width, value, *, pc, sp=None):
        if not self.enabled: return False
        actor = self._actor if self.sequence_pending else self._shutdown if self._phase in ('deactivation', 'simoff-wait') else None
        if actor is None: return False
        accepted = actor.write_override(address, width, value, pc=pc, sp=sp)
        if accepted and actor.sequence_pending: self._actor = actor
        return accepted

    def observe_guest_write(self, address, size, value, *, pc):
        if self.sequence_pending: self._actor.observe_guest_write(address, size, value, pc=pc)

    def observe_instruction(self, pc, **registers):
        if not self.sequence_pending: return
        actor = self._actor
        actor.observe_instruction(pc, **registers)
        if actor.sequence_pending: return
        self._actor = None
        if actor is self._activation: self._phase = 'no-atr-wait'
        elif actor is self._diagnostics: self._phase = 'failure-probe'
        elif actor is self._probe: self._phase = 'deactivation'
        elif actor is self._zero: self._zero_records.append(deepcopy(actor.snapshot()))
        elif actor is self._shutdown:
            if actor.snapshot()['phase'] == 'waiting': self._phase = 'simoff-wait'
            elif actor.snapshot()['retired_after_cleanup']:
                record = dict(epoch_id=self._epoch, selector=SELECTORS[self._epoch - 1],
                    configuration=CONFIGURATIONS[self._epoch - 1], activation=self._activation.snapshot(),
                    deactivation=actor.snapshot(), diagnostic=self._diagnostics.snapshot()['current_epoch'])
                before = deepcopy(self._sim())
                finish = dict(actor.snapshot(), stage='cleanup-retired', native_pc=self._regs(15),
                    selector=record['selector'], configuration=record['configuration'],
                    activation=record['activation'], deactivation=record['deactivation'], diagnostic=record['diagnostic'])
                self._finish_callback(epoch=self._epoch, guard_snapshot=deepcopy(finish))
                _guard(_same(before, self._sim()), 'epoch retirement reset or changed cumulative hardware history')
                self._records.append(deepcopy(record))
                self._phase = 'finished' if len(self._records) == 3 else 'await-request'

    def advance(self):
        if not self.enabled: return
        for actor in (self._activation, self._shutdown):
            if actor is not None: actor.advance()

    def next_deadline(self):
        if not self.enabled: return None
        values = [actor.next_deadline() for actor in (self._activation, self._shutdown) if actor is not None]
        values = [value for value in values if value is not None]
        return min(values) if values else None

    def snapshot(self):
        return dict(enabled=self.enabled, firmware_sha256=UNLOCKED_SHA256,
            policy='EMULATOR POLICY: exactly three additional noATR20/SIMOFF40 initial epochs; explicit selection required',
            phase=self._phase, epoch_id=self._epoch, sequence_pending=self.sequence_pending,
            completed_epochs=deepcopy(self._records), zero_probes=deepcopy(self._zero_records),
            current_activation=self._activation.snapshot() if self._activation is not None else None,
            current_deactivation=self._shutdown.snapshot() if self._shutdown is not None else None,
            irq_asserted=self.irq_asserted, physical_card_presence='UNKNOWN',
            physical_control_readback_and_event_timing='UNKNOWN; explicit test conventions only',
            effects='no card bytes, RTOS/queue call, guest-memory patch, assertion patch or original-history reset')
