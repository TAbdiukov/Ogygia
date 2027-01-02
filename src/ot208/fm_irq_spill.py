"""Confine one observed FM read across native IRQ/context-save and restore.

This actor supplies no input, invokes no callback and changes no guest state.
The existing virtual FM owner still owns bit14 and the foreground extraction.
The observed IRQ can preserve an unread DIN3 value or its partially
extracted value and carry. Saved lanes remain opaque until native overwrites.
"""
from copy import deepcopy
from hashlib import sha256
import json
import struct
from typing import NamedTuple

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256


IRQ_PC, IRQ_HANDLER = 0x18, 0x40000D78
RETURN_PC, IRQ_SP, FM_SP, MMI_TASK = 0x080E35FE, 0x4000542C, 0x29344, 0x29490
IRQ_WORD, TASK_WORD, TASK_SAVED_SP = 0x4000541C, 0x29304, 0x292FC
VALUE, UNKNOWN_MASK = 0x4000, 0xBFFF
PREFIX = (IRQ_PC, 0x40000D78, 0x40000D7C, 0x40000D80, 0x40000D84,
          0x40000D88, 0x40000D8C, 0x40000D90, 0x40000D94, 0x40000D98)
COPY = tuple(range(0x400009C4, 0x400009E4, 4))
RESTORE_PC = 0x40000568
RESTORE_FLAGS = tuple(range(0x40000550, RESTORE_PC, 4))
SERVICE_PUSH, SERVICE_POP, SERVICE_FLAGS = 0x0812702A, 0x08127076, 0x40005C9C
WINDOWS = ((0x40000D78, 0x0827D308, 0x40), (0x400009A0, 0x0827CF30, 0x50),
           (0x40000530, 0x0827CAC0, 0x3C))
FLAGS_WINDOWS = ((0x40004734, 0x08280CC4, 8), (0x08127028, 0x08127028, 0x50),
                 (0x40000DCC, 0x0827D35C, 4), (0x40000A14, 0x0827CFA4, 0x14))


class _SpillCase(NamedTuple):
    sample: int
    step: int
    frame_sp: int
    resume_pc: int
    value: int
    value_mask: int
    saved_cpsr: int
    flags_mask: int
    sim_epoch: int
    sim_sp: int

    @property
    def task_word(self):
        return self.frame_sp - 0x40

    @property
    def task_saved_sp(self):
        return self.task_word - 8

    @property
    def flags_word(self):
        return self.task_word - 4

    @property
    def irq_cpsr(self):
        return (self.saved_cpsr & 0xF0000000) | 0x92


_CASES = {
    770: _SpillCase(770, 0, FM_SP, RETURN_PC, VALUE, UNKNOWN_MASK, 0x80000033, 0, 60, 0x2460C),
    2233: _SpillCase(2233, 3, 0x29364, 0x080E360C, 1, 2, 0x33, 0x20000000, 84, 0x245F4),
}


def _guard(ok, detail):
    if not ok: raise Trap('Unsupported OT208 FM IRQ opaque spill: ' + detail)


def _digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def _byte_masks(address, mask):
    return {address+n: (mask >> (8*n)) & 0xFF for n in range(4) if (mask >> (8*n)) & 0xFF}


class FMIRQSpillRestore:
    guarded_word_ranges = ((IRQ_WORD, IRQ_WORD), (TASK_WORD, _CASES[2233].task_word),
                           (SERVICE_FLAGS, SERVICE_FLAGS))

    def __init__(self, image, *, memory_read, registers, cpsr, spsr, last_exception,
                 fm_owner, active_control, gpio_snapshot, sim_diagnostics=None, enabled=False):
        callbacks = (memory_read, registers, cpsr, spsr, last_exception, fm_owner, active_control, gpio_snapshot)
        if type(enabled) is not bool or any(not callable(fn) for fn in callbacks):
            raise ValueError('FM IRQ spill requires explicit native/foreground callbacks and boolean selection')
        if sim_diagnostics is not None and not callable(sim_diagnostics):
            raise ValueError('Nested SIM diagnostic binding must be callable or absent')
        if not isinstance(image, (bytes, bytearray, memoryview)):
            raise ValueError('FM IRQ spill requires the external unlocked image')
        self._image = bytes(image)
        if len(self._image) != 0x400000 or sha256(self._image).hexdigest() != UNLOCKED_IMAGE_SHA256:
            raise ValueError('FM IRQ spill external image identity mismatch')
        self.enabled = enabled
        self._read, self._regs, self._cpsr, self._spsr = memory_read, registers, cpsr, spsr
        self._exception, self._fm, self._active, self._gpio = last_exception, fm_owner, active_control, gpio_snapshot
        self._sim = sim_diagnostics
        self._phase = 'unissued'
        self._step = self._last_pc = self._entry = self._source = self._frame = self._gpio_proof = None
        self._expected_completion = None
        self._spill_written = self._spill_read = self._copy_written = self._restore_read = False
        self._completed = False
        self._instruction_writes = []
        self._unknown = {}
        self._receipts = []
        self._overwrites = []
        self._nested_owner = self._nested_source = None
        self._nested_history = []
        self._nested_issued = False

    @property
    def sequence_pending(self): return self._phase in ('prefix', 'irq-work', 'copy', 'restore-flags', 'restore')

    @property
    def pending(self): return self.sequence_pending

    @property
    def irq_active(self): return self.sequence_pending

    @property
    def nested_active(self): return self._nested_owner is not None

    def _case(self):
        return _CASES[self._source['sample']]

    def _foreground_registers(self, case):
        saved = dict(enumerate(self._entry))
        saved[0] = case.value
        if case.step:
            saved[4] = 14
        return saved

    def _ordinary(self, address, size):
        _guard(type(address) is int and type(size) is int and size > 0 and any(
            lo <= address < address + size <= hi for lo, hi in
            ((0, 0x100000), (0x40000000, 0x4000A000), (0x08000000, 0x08400000))),
            'proof is outside bounded ordinary memory')
        data = self._read(address, size)
        _guard(isinstance(data, (bytes, bytearray, memoryview)) and len(data) == size,
               'incomplete diagnostic proof bytes')
        return bytes(data)

    def _u32(self, address): return int.from_bytes(self._ordinary(address, 4), 'little')

    def _code(self, case=None):
        _guard(self._ordinary(IRQ_PC, 4) == self._image[IRQ_PC:IRQ_PC + 4]
               and self._u32(0x38) == IRQ_HANDLER, 'native IRQ vector changed')
        if case is None and self._source is not None:
            case = self._case()
        for target, source, size in WINDOWS + (FLAGS_WINDOWS if case and case.flags_mask else ()):
            _guard(self._ordinary(target, size) == self._image[source - 0x08000000:source - 0x08000000 + size],
                   'copied IRQ/context-save/exception-return code changed')

    def _foreground_state(self):
        fm = self._fm()
        state = fm.trace_snapshot()
        sample = state.get('admitted_reads') if type(state) is dict else None
        case = _CASES.get(sample) if type(sample) is int else None
        _guard(type(state) is dict and state.get('enabled') is True
               and state.get('firmware_sha256') == UNLOCKED_IMAGE_SHA256
               and case is not None
               and type(state.get('completed_masks')) is int and state['completed_masks'] == case.sample-1
               and state.get('sequence_pending') is True and type(fm._step) is int and fm._step == case.step
               and type(fm._sp) is int and fm._sp == case.frame_sp
               and type(fm._entry) is tuple and len(fm._entry) == 15
               and all(type(v) is int and 0 <= v <= 0xFFFFFFFF for v in fm._entry)
               and type(fm._frame) is bytes and len(fm._frame) == 0x100
               and type(fm._proof) is dict, 'the active FM sample and extraction phase lack a native spill proof')
        return fm, state, case

    def _exclusive(self):
        expected = self._nested_owner if self.nested_active else self._fm()
        _guard(self._active() is expected, 'a different opaque owner collided with suspended FM')

    def begin_nested(self, control):
        """Join the independently proved SIM logger for this native IRQ."""
        from .opaque_sim_t0_diagnostics import OpaqueSIMT0Diagnostics, STATUS_PC
        _guard(self.sequence_pending, 'nested logger requires a live native IRQ')
        case = self._case()
        epoch, frame_sp = case.sim_epoch, case.sim_sp
        _guard(self.enabled and self._phase == 'irq-work' and self._copy_written
               and not self._restore_read and not self.nested_active and not self._nested_history
               and not self._nested_issued and self._source['nested_required'] is True
               and self._sim is not None and control is self._sim()
               and type(control) is OpaqueSIMT0Diagnostics and self._active() is self._fm(),
               'only one exact existing SIM diagnostic may nest in known-register IRQ work')
        self._unchanged()
        _guard(self._regs(15) == STATUS_PC and self._u32(0x40006594) == 0x24860
               and control.enabled is True and control.sequence_pending
               and type(control._epoch_id) is int and control._epoch_id == epoch
               and control._step == 0 and type(control._step) is int
               and control._sp == frame_sp and type(control._sp) is int
               and control._reads == 1 and control._write_index == 0
               and control._total_reads == 2*epoch+1 and control._total_writes == 26*epoch
               and len(control._epoch_records) == epoch and not control._unknown
               and control._known_overwrite_bytes == 10*epoch
               and control._entry == tuple(self._regs(n) for n in range(15))
               and _digest(control._proof.get('tx')) == _digest([0xA0, 0xA4, 0, 0, 2]),
               'nested logger lacks its actual epoch, header and pre-read frame receipt')
        control._code()  # The existing actor independently pins its full logger.
        source = dict(epoch=epoch, command_serial=epoch+1, frame_sp=frame_sp, entry=tuple(control._entry),
            frame_sha256=sha256(control._frame).hexdigest(), card_sha256=_digest(control._proof),
            dma_sha256=_digest(control._virtual_proof), initial_reads=2*epoch+1, initial_stores=26*epoch,
            initial_known_overwrite_bytes=10*epoch, entry_pc=STATUS_PC)
        self._nested_source, self._nested_owner = source, control
        self._nested_issued = True

    def finish_nested(self, control):
        from .opaque_sim_t0_diagnostics import GATE_PC, UNKNOWN_OFFSETS
        epoch = self._case().sim_epoch
        _guard(self.nested_active and control is self._nested_owner and self._sim is not None
               and control is self._sim() and self._active() is control
               and self._phase == 'irq-work' and self._regs(15) == GATE_PC
               and not control.sequence_pending and control._completed is True
               and control._epoch_id == epoch and control._reads == 2 and control._write_index == 26
               and control._total_reads == 2*(epoch+1) and control._total_writes == 26*(epoch+1)
               and control._entry == self._nested_source['entry']
               and sha256(control._frame).hexdigest() == self._nested_source['frame_sha256']
               and _digest(control._proof) == self._nested_source['card_sha256']
               and _digest(control._virtual_proof) == self._nested_source['dma_sha256']
               and control._known_overwrite_bytes == 10*epoch
               and control._unknown == {control._sp + offset + b for offset in UNKNOWN_OFFSETS for b in (0, 1)},
               'nested SIM discard did not complete its own original gate/stores/uncertainty proof')
        self._nested_history.append(dict(source=deepcopy(self._nested_source), gate_pc=GATE_PC,
            completed=True, reads=2, stores=26, unknown_bytes_at_gate=sorted(control._unknown)))
        self._nested_owner = self._nested_source = None

    def _unchanged(self):
        self._exclusive()
        fm, state, case = self._foreground_state()
        _guard(_digest(state) == self._source['foreground_sha256']
               and tuple(fm._entry) == self._entry and fm._frame == self._frame
               and self._ordinary(case.frame_sp, len(self._frame)) == self._frame
               and fm._proof == self._gpio_proof and self._gpio() == self._gpio_proof,
               'the original native FM frame/request/GPIO changed while suspended')

    def _registers(self, expected, flags):
        _guard(type(self._cpsr()) is int and self._cpsr() == flags
               and all(type(self._regs(n)) is int and self._regs(n) == value for n, value in expected.items()),
               'native register/flag provenance escaped the exact spill or restore path')

    def _claim(self):
        fm, state, case = self._foreground_state()
        self._exclusive(); self._code(case)
        sim = self._sim() if self._sim is not None else None
        if case.flags_mask:
            _guard(sim is not None and sim._completed is True and not sim.sequence_pending
                and type(sim._epoch_id) is int and sim._epoch_id == case.sim_epoch-1,
                'partially extracted DIN3 requires the observed SIM startup IRQ context')
        entry = tuple(fm._entry)
        original = list(entry); original[0] = case.value
        if case.step:
            original[4] = 14
        expected = {n: value for n, value in enumerate(original)}
        expected.update({13: IRQ_SP, 14: case.resume_pc + 4, 15: IRQ_PC})
        self._registers(expected, case.irq_cpsr)
        exception = self._exception()
        _guard(type(exception) is dict and exception == dict(kind='irq', pc=case.resume_pc,
            saved_cpsr=case.saved_cpsr, cpsr=case.irq_cpsr, lr=case.resume_pc + 4, vector=IRQ_PC)
            and all(type(exception[k]) is int for k in exception if k != 'kind')
            and type(self._spsr()) is int and self._spsr() == case.saved_cpsr
            and self._u32(0x40006594) == MMI_TASK
            and self._ordinary(case.frame_sp, len(fm._frame)) == fm._frame
            and self._gpio() == fm._proof,
            'fresh native IRQ/SPSR/task/foreground frame receipt is missing')
        source = dict(sample=case.sample, extraction_step=case.step, foreground_sha256=_digest(state),
            foreground=deepcopy(state),
            nested_required=sim is not None,
            frame_sp=case.frame_sp, frame_sha256=sha256(fm._frame).hexdigest(), gpio_sha256=_digest(fm._proof),
            exception=deepcopy(exception), irq_sp=IRQ_SP, task=MMI_TASK,
            task_saved_sp=case.task_saved_sp, irq_word=IRQ_WORD, task_word=case.task_word)
        self._entry, self._frame, self._gpio_proof = entry, bytes(fm._frame), deepcopy(fm._proof)
        command, attempt = divmod(case.sample-1, 7)
        kind, register, value, caller, mask = fm._requests()[command]
        self._expected_completion = dict(attempt=case.sample, frame_sp=case.frame_sp,
            command_id=command+1, command_attempt=attempt+1,
            request_kind=kind, requested_mask=mask, requested_register=register, requested_data=value,
            native_caller_return=caller, actual_gpio_write_epoch=fm._last_write_epoch, virtual_pin46=1,
            gpio_write_counter_origin=fm._proof['write_counter_origin'], modeled_known_mask=VALUE,
            native_extracted_value=1, completed_gate=0x080E3610)
        self._source, self._phase, self._step = source, 'prefix', 0

    def _finish_writes(self):
        case = self._case()
        if self._last_pc == 0x40000D78:
            expected = [(IRQ_SP - 4, 4, self._entry[1])]
        elif self._last_pc == 0x40000D8C:
            expected = self._r0_stores(IRQ_WORD)
        elif self._last_pc == 0x400009C8:
            expected = self._r0_stores(case.task_word)
        elif self._last_pc == SERVICE_PUSH and case.flags_mask:
            expected = self._service_stores()
        else:
            self._instruction_writes.clear(); return
        _guard(self._instruction_writes == expected, 'native stack multi-store was incomplete, reordered or replayed')
        self._instruction_writes.clear()

    def _r0_stores(self, address):
        case = self._case()
        return [(address + 4*n, 4, value) for n, value in enumerate((case.value, *self._entry[1:4]))]

    def _service_stores(self):
        return [(SERVICE_FLAGS + 4*n, 4, value) for n, value in
            enumerate((self._case().saved_cpsr, 0x40000DC8, IRQ_WORD, 0x40000DCC))]

    def _prefix(self, pc):
        case = self._case()
        _guard(pc == PREFIX[self._step], 'IRQ prefix escaped before opaque R0 was safely saved/clobbered')
        e = self._foreground_registers(case)
        e.update({13: IRQ_SP, 14: case.resume_pc+4, 15: pc})
        flags = case.irq_cpsr if self._step < 4 else 0x40000092
        if self._step in (2, 3, 4): e[13] -= 4
        if self._step in (3, 4): e[1] = case.saved_cpsr
        if self._step >= 7: e[13] = IRQ_WORD
        if self._step >= 8: e[3] = case.resume_pc
        if self._step >= 9: e[0] = 0x40005F9C
        self._registers(e, flags)
        _guard(self._spsr() == case.saved_cpsr, 'saved foreground CPSR changed in IRQ prefix')
        if pc == PREFIX[-1]:
            _guard(self._spill_written, 'native opaque IRQ spill was not observed')
            self._phase, self._step = 'irq-work', None
        else: self._step += 1

    def _copy(self, pc):
        case = self._case()
        foreground = self._foreground_registers(case)
        _guard(pc == COPY[self._step], 'native task-context copy escaped while R0 was opaque')
        e = {0: 0x20000093, 1: case.task_word+0x1C, 2: self._entry[2], 3: case.resume_pc,
             4: case.saved_cpsr, 5: 0x40000DC8, 6: IRQ_WORD,
             7: foreground[4], 8: self._entry[5], 9: self._entry[6],
             10: self._entry[10], 11: self._entry[11], 12: self._entry[12],
             13: case.task_word+0x10, 14: self._entry[14], 15: pc}
        if self._step >= 1:
            e.update({n: foreground[n] for n in range(4)})
            _guard(self._spill_read, 'task-context copy lacks its actual unknown source read')
        if self._step >= 2: e[13] = case.task_word
        if self._step >= 3: e[13] = case.flags_word
        if self._step >= 4: e[1] = 1
        if self._step >= 5: e[13] = case.task_saved_sp
        if self._step >= 6: e[1] = 0x40006594
        if self._step >= 7: e[0] = MMI_TASK
        self._registers(e, 0x20000093)
        if pc == COPY[-1]:
            _guard(self._copy_written and (not case.flags_mask or self._last_flag_copy(case.flags_word)),
                'native task-context opaque spill was not observed')
            self._phase, self._step = 'irq-work', None
        else: self._step += 1

    def _restore(self):
        case = self._case()
        _guard(self._copy_written and not self._restore_read
               and self._u32(0x40006594) == MMI_TASK
               and self._u32(MMI_TASK + 0x2C) == case.task_saved_sp
               and self._ordinary(case.task_saved_sp, 8) == struct.pack('<2I', 1, case.saved_cpsr)
               and (not case.flags_mask or self._receipts[-1] == self._flag_read(case.flags_word, RESTORE_FLAGS[0])),
               'actual MMI context-save pointer/marker/SPSR is missing at restore')
        expected = [*self._foreground_registers(case).values(), case.resume_pc]
        _guard(self._ordinary(case.task_word, 64) == struct.pack('<16I', *expected)
               and type(self._spsr()) is int and self._spsr() == case.saved_cpsr,
               'saved original foreground registers or exception-return CPSR changed')
        self._registers({13: case.task_word, 15: RESTORE_PC}, 0x600000D3)
        self._phase, self._step = 'restore', None

    def _last_flag_copy(self, address):
        case = self._case()
        pc = 0x400009CC if address == case.flags_word else SERVICE_PUSH
        return bool(self._receipts and self._receipts[-1] == self._copy_receipt(
            address, pc, case.saved_cpsr, case.flags_mask))

    @staticmethod
    def _flag_read(address, pc):
        return dict(kind='flags-source-read', address=address, width=4, pc=pc)

    def _restore_flags(self, pc):
        case = self._case()
        if self._step == len(RESTORE_FLAGS):
            _guard(pc == RESTORE_PC, 'saved carry left the original SPSR restore path')
            self._restore()
            return
        _guard(pc == RESTORE_FLAGS[self._step], 'saved carry left the original SPSR restore path')
        expected = {13: case.flags_word if not self._step else case.task_word, 15: pc}
        if self._step:
            expected[0] = case.saved_cpsr
            _guard(self._receipts[-1] == self._flag_read(case.flags_word, RESTORE_FLAGS[0]),
                'SPSR restore lost its actual saved carry load')
        if self._step >= 2:
            expected[1] = 0x400065B8
        if self._step >= 4:
            expected[2] = 0
        self._registers(expected, 0x600000D3)
        self._step += 1

    def observe_instruction(self, pc, *, r0=None, r1=None, r2=None, cpsr=None, sp=None):
        if not self.enabled: return False
        _guard(type(pc) is int, 'untyped instruction PC')
        if self._phase == 'unissued':
            if pc != IRQ_PC: return False
            fm = self._fm()
            if self._active() is not fm or not getattr(fm, 'sequence_pending', False): return False
            self._claim()
        if self._completed: return False
        self._finish_writes(); self._unchanged()
        case = self._case()
        _guard(self._regs(15) == pc, 'instruction observer does not match live CPU')
        if self.nested_active:
            _guard(self._phase == 'irq-work' and pc not in (IRQ_PC, case.resume_pc, COPY[0], RESTORE_PC),
                   'nested discard escaped into an IRQ/foreground context transition')
            self._last_pc = pc
            return True  # Existing SIM actor, not this actor, checks every child instruction.
        if self._phase == 'prefix': self._prefix(pc)
        elif self._phase == 'copy': self._copy(pc)
        elif self._phase == 'restore-flags': self._restore_flags(pc)
        elif self._phase == 'restore':
            _guard(pc == case.resume_pc and self._restore_read, 'LDM exception return did not restore original FM PC')
            expected = self._foreground_registers(case)
            expected[15] = case.resume_pc
            self._registers(expected, case.saved_cpsr)
            self._receipts.append(dict(kind='foreground-restored', pc=pc, source=case.task_word))
            self._phase, self._completed = 'returned', True
            self._last_pc = pc
            return False  # The original foreground owner checks this same PC.
        elif self._phase == 'irq-work':
            _guard(pc not in (IRQ_PC, case.resume_pc), 'nested IRQ or early foreground return is unsupported')
            if pc == COPY[0]:
                _guard(not self._copy_written and self._spill_written, 'missing/replayed native task-context copy')
                self._code(); self._phase, self._step = 'copy', 0; self._copy(pc)
            elif case.flags_mask and pc == SERVICE_PUSH:
                self._code()
                _guard(self._last_flag_copy(case.flags_word), 'IRQ service lacks its original saved carry')
                expected = dict(enumerate((case.saved_cpsr, 0x40000DC8, IRQ_WORD), 4))
                expected.update({13: SERVICE_FLAGS+16, 14: 0x40000DCC, 15: pc})
                self._registers(expected, 0x200000B3)
            elif case.flags_mask and pc == RESTORE_FLAGS[0] and self._regs(13) == case.flags_word:
                self._code()
                _guard(self._receipts[-1] == self._flag_read(SERVICE_FLAGS, SERVICE_POP)
                    and self._u32(0x40006594) == MMI_TASK and self._u32(MMI_TASK+0x2C) == case.task_saved_sp,
                    'saved carry must return through the original MMI context')
                self._phase, self._step = 'restore-flags', 0
                self._restore_flags(pc)
            elif pc == RESTORE_PC:
                _guard(not case.flags_mask, 'partly opaque carry requires the original SPSR restore')
                self._code(); self._restore()
        self._last_pc = pc
        return True

    def _overlap(self, address, size):
        _guard(type(address) is int and type(size) is int and address >= 0 and size > 0
               and address + size <= 0x100000000, 'invalid memory access range')
        return [a for a in self._unknown if address <= a < address + size]

    def check_guest_read(self, address, size):
        if not self._overlap(address, size): return
        self._exclusive()
        pc = self._regs(15)
        case = self._case()
        if (self._phase == 'copy' and self._last_pc == COPY[0] and pc == COPY[0]
                and (address, size) == (IRQ_WORD, 4) and self._spill_written and not self._spill_read):
            _guard(self._u32(IRQ_WORD) == case.value, 'opaque IRQ source representative changed')
            self._spill_read = True
            self._receipts.append(dict(kind='irq-source-read', address=address, width=size, pc=pc)); return
        if case.flags_mask and self._last_pc == pc and size == 4:
            service_restore = self._phase == 'irq-work' and (address, pc) == (SERVICE_FLAGS, SERVICE_POP)
            task_restore = self._phase == 'restore-flags' and self._step == 1 and (address, pc) == (
                case.flags_word, RESTORE_FLAGS[0])
            if service_restore or task_restore:
                expected = self._copy_receipt(SERVICE_FLAGS, SERVICE_PUSH, case.saved_cpsr, case.flags_mask
                    ) if service_restore else self._flag_read(SERVICE_FLAGS, SERVICE_POP)
                _guard(self._receipts[-1] == expected and self._u32(address) == case.saved_cpsr,
                    'saved carry load lacks its original single copy')
                self._receipts.append(self._flag_read(address, pc))
                return
        if (self._phase == 'restore' and self._last_pc == RESTORE_PC and pc == RESTORE_PC
                and (address, size) == (case.task_word, 4) and not self._restore_read):
            _guard(self._u32(case.task_word) == case.value, 'opaque task source representative changed')
            self._restore_read = True
            self._receipts.append(dict(kind='task-source-read', address=address, width=size, pc=pc)); return
        _guard(False, 'unknown spill lanes reached an unsupported CPU consumer')

    def check_functional_read(self, address, size):
        _guard(not self._overlap(address, size), 'unknown spill lanes reached a functional/DMA read')

    def diagnostic_saved_flags(self, address):
        """Project only the known CPSR lanes into native task diagnostics."""
        if self._source is None:
            return None
        case = self._case()
        if (case.flags_mask and address == case.flags_word
                and _byte_masks(address, case.flags_mask).items() <= self._unknown.items()):
            known = 0xFFFFFFFF ^ case.flags_mask
            return self._u32(address) & known, known
        return None

    def check_code_fetch(self, address, size):
        _guard(not self._overlap(address, size), 'unknown spill lanes reached instruction fetch')

    def preflight_device_write(self, address, size, value, *, pc, sp=None):
        """Suspend only FM's guard, before any ordinary strict Board mutation."""
        if not self.sequence_pending: return False
        self._exclusive()
        _guard(all(type(v) is int for v in (address, size, value, pc, sp))
               and self._phase == 'irq-work' and not self.nested_active and self._last_pc == pc
               and self._regs(15) == pc and self._regs(13) == sp,
               'a device store occurred while opaque R0 was live or context was stale')
        return True  # The ordinary Board owner must still accept its exact store.

    @staticmethod
    def _copy_receipt(address, pc, value, mask):
        return dict(kind='native-opaque-copy', address=address, width=4, representative=value, unknown_mask=mask, pc=pc)

    def _taint(self, address, pc, value, mask):
        lanes = _byte_masks(address, mask)
        _guard(not lanes.keys() & self._unknown.keys(), 'an opaque word already owns these saved bytes')
        self._unknown.update(lanes)
        self._receipts.append(self._copy_receipt(address, pc, value, mask))

    def observe_guest_write(self, address, size, value, *, pc):
        _guard(all(type(v) is int for v in (address, size, value, pc)), 'untyped native store')
        overlap = self._overlap(address, size)
        if self.nested_active:
            self._exclusive()
            _guard(not overlap, 'nested opaque registers could contaminate a saved FM spill')
            return True
        if self.sequence_pending:
            self._exclusive()
            case = self._case()
            _guard(self._regs(15) == pc and self._last_pc == pc,
                   'native store PC differs from the observed current instruction')
            if self._phase == 'prefix':
                _guard(pc in (0x40000D78, 0x40000D8C), 'opaque IRQ R0 escaped through an unproved store')
                expected = [(IRQ_SP-4, 4, self._entry[1])] if pc == 0x40000D78 else self._r0_stores(IRQ_WORD)
                index = len(self._instruction_writes)
                _guard(index < len(expected) and (address, size, value) == expected[index], 'IRQ stack store order/value changed')
                self._instruction_writes.append((address, size, value))
                if pc == 0x40000D8C and index == 0:
                    _guard(not self._spill_written, 'duplicate native IRQ opaque spill')
                    self._taint(address, pc, case.value, case.value_mask); self._spill_written = True
                return True
            if self._phase == 'copy':
                if pc == 0x400009C8:
                    expected = self._r0_stores(case.task_word)
                    index = len(self._instruction_writes)
                    _guard(index < len(expected) and (address, size, value) == expected[index], 'task stack store order/value changed')
                    self._instruction_writes.append((address, size, value))
                    if index == 0:
                        _guard(self._spill_read and not self._copy_written, 'missing source load or duplicate task spill')
                        self._taint(address, pc, case.value, case.value_mask); self._copy_written = True
                    return True
                _guard((pc, address, size, value) in ((0x400009CC, case.flags_word, 4, case.saved_cpsr),
                    (0x400009D4, case.task_saved_sp, 4, 1)), 'opaque copied R0 reached an unsupported store')
                if pc == 0x400009CC and case.flags_mask:
                    self._taint(address, pc, value, case.flags_mask)
                return True
            _guard(self._phase == 'irq-work', 'a store occurred during exception return')
            if case.flags_mask and pc == SERVICE_PUSH:
                index = len(self._instruction_writes)
                expected = self._service_stores()
                _guard(index < len(expected) and (address, size, value) == expected[index],
                    'native IRQ service spill changed its address, order or preserved word')
                self._instruction_writes.append((address, size, value))
                if index == 0:
                    self._taint(address, pc, value, case.flags_mask)
                return True
            if overlap:
                _guard(self._copy_written and address <= IRQ_WORD and address + size >= IRQ_WORD + 2,
                       'known IRQ work overwrote the live task/source spill before safe transfer')
        elif overlap:
            _guard(self._completed and self._active() is None
                   and not getattr(self._fm(), 'sequence_pending', False),
                   'another live opaque register could contaminate a known overwrite')
        if overlap:
            _guard(size in (1, 2, 4) and 0 <= value < 1 << (8 * size) and 0 <= pc <= 0xFFFFFFFF,
                   'known-source overwrite width/value/PC is not an architectural byte/halfword/word store')
            for a in overlap: self._unknown.pop(a)
            self._overwrites.append(dict(address=address, width=size, value=value, pc=pc,
                released_bytes=overlap))
        return self.sequence_pending

    observe_persistent_write = observe_guest_write

    def snapshot(self):
        case = self._case() if self._source is not None else _CASES[770]
        return dict(enabled=self.enabled, firmware_sha256=UNLOCKED_IMAGE_SHA256,
            policy='CPU IRQ SPILL CONFINEMENT: no input, IRQ, delay, callback or device result supplied',
            sample=case.sample, phase=self._phase, sequence_pending=self.sequence_pending,
            completed=self._completed, captured_source=deepcopy(self._source),
            irq_word=IRQ_WORD, task_word=case.task_word, register_unknown_mask=case.value_mask,
            unknown_bytes=[dict(address=a, unknown_mask=self._unknown[a]) for a in sorted(self._unknown)],
            native_transfers=deepcopy(self._receipts), known_overwrites=deepcopy(self._overwrites),
            nested_active=self.nested_active, nested_diagnostics=deepcopy(self._nested_history),
            physical_gpio_lanes_and_irq_timing='UNKNOWN; normal devices and CPU interrupt execution retained')

    trace_snapshot = snapshot

    def validate_state(self):
        def check(ok, detail):
            if not ok: raise ValueError('Invalid OT208 FM IRQ spill history: ' + detail)
        check(type(self.enabled) is bool and type(self._nested_issued) is bool and all(type(v) is bool for v in (
            self._spill_written, self._spill_read, self._copy_written, self._restore_read, self._completed)),
            'untyped stage flags')
        check(type(self._unknown) is dict, 'unknown lane map changed')
        check(self._nested_owner is None and self._nested_source is None
              and type(self._nested_history) is list and len(self._nested_history) <= 1,
              'a live or repeated nested diagnostic is not an archive boundary')
        if self._phase == 'unissued':
            check(not any((self._spill_written, self._spill_read, self._copy_written, self._restore_read, self._completed))
                and all(v is None for v in (self._step, self._last_pc, self._entry, self._source, self._frame,
                                           self._gpio_proof, self._expected_completion))
                and not self._unknown and not self._receipts and not self._overwrites
                and not self._instruction_writes and not self._nested_history and not self._nested_issued,
                'unissued owner contains reconstructed/late history')
            return
        sample = self._source.get('sample') if type(self._source) is dict else None
        check(type(sample) is int and sample in _CASES, 'unknown saved FM sample')
        case = _CASES[sample]
        check(self.enabled and self._phase == 'returned' and self._completed
            and self._spill_written and self._spill_read and self._copy_written and self._restore_read
            and self._step is None and self._last_pc == case.resume_pc and not self._instruction_writes,
            'archive requires the complete native spill/copy/exception-return path')
        check(type(self._entry) is tuple and len(self._entry) == 15 and type(self._frame) is bytes
            and all(type(v) is int and 0 <= v <= 0xFFFFFFFF for v in self._entry)
            and len(self._frame) == 0x100 and type(self._source) is dict
            and self._source.get('frame_sha256') == sha256(self._frame).hexdigest()
            and self._source.get('gpio_sha256') == _digest(self._gpio_proof), 'source frame/GPIO identity changed')
        expected_source = dict(sample=sample, extraction_step=case.step, frame_sp=case.frame_sp, irq_sp=IRQ_SP,
            task=MMI_TASK, task_saved_sp=case.task_saved_sp, irq_word=IRQ_WORD, task_word=case.task_word)
        check(all(type(self._source.get(k)) is type(v) and self._source[k] == v for k, v in expected_source.items())
            and set(self._source) == set(expected_source) | {'foreground_sha256', 'foreground', 'frame_sha256', 'gpio_sha256', 'exception', 'nested_required'}
            and all(type(self._source.get(k)) is str and len(self._source[k]) == 64
                and all(c in '0123456789abcdef' for c in self._source[k])
                for k in ('foreground_sha256', 'frame_sha256', 'gpio_sha256')),
            'native source identity is incomplete or untyped')
        check(type(self._source['nested_required']) is bool
            and self._source['nested_required'] is (self._sim is not None and self._sim() is not None)
            and self._nested_issued is self._source['nested_required']
            and len(self._nested_history) == int(self._nested_issued),
            'actual nested diagnostic was omitted or reset')
        expected_exception = dict(kind='irq', pc=case.resume_pc, saved_cpsr=case.saved_cpsr,
            cpsr=case.irq_cpsr, lr=case.resume_pc+4, vector=IRQ_PC)
        foreground = self._source['foreground']
        fm = self._fm()
        check(_digest(self._source['exception']) == _digest(expected_exception)
            and type(foreground) is dict and _digest(foreground) == self._source['foreground_sha256']
            and foreground.get('admitted_reads') == sample and type(foreground.get('admitted_reads')) is int
            and foreground.get('completed_masks') == sample-1 and type(foreground.get('completed_masks')) is int
            and foreground.get('sequence_pending') is True and foreground.get('frame_sp') == case.frame_sp
            and type(fm._records) is list and len(fm._records) >= sample
            and type(fm._completed) is int and fm._completed >= sample
            and _digest(foreground.get('latest_record')) == _digest(fm._records[sample-2])
            and _digest(self._expected_completion) == _digest(fm._records[sample-1]),
            'the retained foreground receipt or its earlier source identity changed')
        expected_receipts = [self._copy_receipt(IRQ_WORD, 0x40000D8C, case.value, case.value_mask),
            dict(kind='irq-source-read', address=IRQ_WORD, width=4, pc=COPY[0]),
            self._copy_receipt(case.task_word, 0x400009C8, case.value, case.value_mask)]
        if case.flags_mask:
            expected_receipts.extend([
                self._copy_receipt(case.flags_word, 0x400009CC, case.saved_cpsr, case.flags_mask),
                self._copy_receipt(SERVICE_FLAGS, SERVICE_PUSH, case.saved_cpsr, case.flags_mask),
                self._flag_read(SERVICE_FLAGS, SERVICE_POP), self._flag_read(case.flags_word, RESTORE_FLAGS[0])])
        expected_receipts.extend([
            dict(kind='task-source-read', address=case.task_word, width=4, pc=RESTORE_PC),
            dict(kind='foreground-restored', pc=case.resume_pc, source=case.task_word)])
        unknown, representatives = {}, {}
        for row in expected_receipts:
            if row['kind'] == 'native-opaque-copy':
                lanes = _byte_masks(row['address'], row['unknown_mask'])
                unknown.update(lanes)
                for address in lanes:
                    representatives[address] = (row['representative'] >> (8*(address-row['address']))) & 0xFF
        check(_digest(self._receipts) == _digest(expected_receipts) and len(self._overwrites) <= len(unknown),
              'native transfer/overwrite history changed')
        for row in self._overwrites:
            check(type(row) is dict and set(row) == {'address', 'width', 'value', 'pc', 'released_bytes'}
                and all(type(row.get(k)) is int for k in ('address', 'width', 'value', 'pc'))
                and row['width'] in (1, 2, 4) and 0 <= row['value'] < 1 << (8 * row['width'])
                and 0 <= row['pc'] <= 0xFFFFFFFF
                and 0 <= row['address'] < row['address'] + row['width'] <= 0x100000000
                and type(row['released_bytes']) is list and row['released_bytes'], 'malformed native overwrite receipt')
            released = [a for a in unknown if row['address'] <= a < row['address'] + row['width']]
            check(row['released_bytes'] == released and all(type(a) is int for a in row['released_bytes']),
                  'overwrite releases bytes without actual prior taint')
            for address in released: unknown.pop(address)
        check(_digest(self._unknown) == _digest(unknown)
            and all(type(a) is int and type(mask) is int for a, mask in self._unknown.items()),
            'unknown lanes differ from actual native overwrite receipts')
        check(all(self._ordinary(address, 1) == bytes([representatives[address]])
            for address in self._unknown), 'remaining opaque spill representatives changed without a native overwrite')
        if self._nested_history:
            from .opaque_sim_t0_diagnostics import GATE_PC, STATUS_PC, UNKNOWN_OFFSETS, OpaqueSIMT0Diagnostics
            row = self._nested_history[0]; source = row.get('source') if type(row) is dict else None
            epoch, frame_sp = case.sim_epoch, case.sim_sp
            source_constants = dict(epoch=epoch, command_serial=epoch+1, frame_sp=frame_sp,
                initial_reads=2*epoch+1, initial_stores=26*epoch, initial_known_overwrite_bytes=10*epoch, entry_pc=STATUS_PC)
            check(type(row) is dict and set(row) == {'source', 'gate_pc', 'completed', 'reads', 'stores', 'unknown_bytes_at_gate'}
                and _digest({k: row[k] for k in ('gate_pc', 'completed', 'reads', 'stores')}) == _digest(
                    dict(gate_pc=GATE_PC, completed=True, reads=2, stores=26))
                and type(source) is dict and set(source) == set(source_constants) | {'entry', 'frame_sha256', 'card_sha256', 'dma_sha256'}
                and all(type(source.get(k)) is type(v) and source[k] == v for k, v in source_constants.items())
                and type(source['entry']) is tuple and len(source['entry']) == 15
                and all(type(v) is int and 0 <= v <= 0xFFFFFFFF for v in source['entry'])
                and source['entry'][13] == source['frame_sp']
                and all(type(source[k]) is str and len(source[k]) == 64
                    and all(c in '0123456789abcdef' for c in source[k])
                    for k in ('frame_sha256', 'card_sha256', 'dma_sha256'))
                and _digest(row['unknown_bytes_at_gate']) == _digest(
                    sorted(frame_sp + offset + b for offset in UNKNOWN_OFFSETS for b in (0, 1)))
                and self._sim is not None, 'nested diagnostic receipt is missing or changed')
            child = self._sim()
            check(type(child) is OpaqueSIMT0Diagnostics and type(child._epoch_id) is int and child._epoch_id >= epoch,
                  'nested SIM command history disappeared')
            if child._epoch_id == epoch:
                actual = dict(entry=child._entry, frame=child._frame, card_proof=child._proof,
                    dma_proof=child._virtual_proof, completed=child._completed, reads=child._reads, stores=child._write_index)
            else:
                check(len(child._epoch_records) > epoch, 'later SIM commands lost the nested command')
                actual = child._epoch_records[epoch]
            check(actual['entry'] == source['entry'] and actual['completed'] is True
                and actual['reads'] == 2 and actual['stores'] == 26
                and sha256(actual['frame']).hexdigest() == source['frame_sha256']
                and _digest(actual['card_proof']) == source['card_sha256']
                and _digest(actual['dma_proof']) == source['dma_sha256'],
                'retained nested SIM native source/completion changed')
