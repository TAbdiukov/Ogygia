"""Actual recorded IRQ dataflow plus isolated exhaustive native arithmetic.

Recorded callback/memory replay is a labelled component fixture, not firmware
acceptance or an IRQ-capable archive. Root Machine integration is independent.
"""
from collections import defaultdict
from copy import deepcopy
import json
import os
from pathlib import Path
import struct
from types import SimpleNamespace

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn import arm_const as arm

from ot208.fm_irq_spill import (FMIRQSpillRestore, IRQ_PC, IRQ_SP, IRQ_WORD,
    TASK_WORD, TASK_SAVED_SP, RETURN_PC, RESTORE_PC, FM_SP, PREFIX, COPY, VALUE)
from ot208.virtual_fm_no_ack import ALL_STARTUP_REQUESTS, GATE_PC
from ot208.variant import load_unlocked
from phoneemu.errors import Trap
from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.savestates import load_state
from ot208.opaque_sim_t0_diagnostics import STATUS_PC, DEBUG_PC, GATE_PC as SIM_GATE_PC


REGS = tuple(getattr(arm, 'UC_ARM_REG_R' + str(n)) for n in range(13)) + (
    arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC)


@pytest.fixture(scope='module')
def evidence():
    firmware, archive = (os.environ.get(k) for k in ('OT208_UNLOCKED_FIRMWARE', 'OT208_FM_IRQ_PRE_READ_STATE'))
    if not firmware or not archive:
        pytest.skip('external image and genuine pre770 archive with labelled IRQ trace are required')
    root = Path(archive).parent
    native = root / 'isolated-irq-dataflow3'
    proof = json.loads((root / 'proof.json').read_text())
    experiment = json.loads((native / 'proof.json').read_text())
    assert proof['result'] == 'genuine_sample770_pre_read' and proof['source_changes'] == []
    assert experiment['result'] == 'original_native_irq_return' and experiment['source_changes'] == []
    assert experiment['detached_failed_guard'] and not experiment['archive_emitted']
    diagnostic = json.loads((native / 'guarded-entry-diagnostic.json').read_text())
    settings = json.loads((root / 'diagnostic.json').read_text())['settings']
    machine = load_state(OT208Machine(firmware, OT208Profile(**settings)), Path(archive))
    pilot = root.parent / 'fm-irq40-pilot2-20261104-041000' / 'diagnostic.json'
    nested = json.loads(pilot.read_text())
    return dict(image=load_unlocked(firmware)[0].data, root=root, proof=proof, experiment=experiment,
        diagnostic=diagnostic, low=(root / 'low-ram.bin').read_bytes(), sram=(root / 'sram.bin').read_bytes(),
        trace=json.loads((native / 'trace.json').read_text()), memory=json.loads((native / 'memory.json').read_text()),
        child=machine.opaque_sim_t0_diagnostics, card=nested['virtual_sim_card'], dma=nested['sim_dma'])


@pytest.fixture
def f(evidence):
    d = evidence['diagnostic']; initial = evidence['experiment']['initial']
    f = SimpleNamespace(image=evidence['image'], low=bytearray(evidence['low']), sram=bytearray(evidence['sram']),
        regs=initial['regs'][:], cpsr=initial['cpsr'], spsr=initial['spsr'], gpio=deepcopy(d['gpio']),
        exception=dict(kind='irq', pc=RETURN_PC, saved_cpsr=0x80000033, cpsr=0x80000092,
            lr=RETURN_PC + 4, vector=IRQ_PC), state=deepcopy(d['virtual_fm_no_ack']))
    records = f.state.pop('records')
    f.state.update(record_count=len(records), latest_record=deepcopy(records[-1]))
    entry = tuple(evidence['proof']['hits'][0]['regs'][:15])
    f.fm = SimpleNamespace(_entry=entry, _frame=bytes(f.low[FM_SP:FM_SP + 0x100]), _proof=deepcopy(f.gpio),
        _sp=FM_SP, _step=0, sequence_pending=True, _records=deepcopy(records), _completed=769,
        _last_write_epoch=f.gpio['accepted_writes'], _requests=lambda: ALL_STARTUP_REQUESTS,
        trace_snapshot=lambda: deepcopy(f.state))
    f.active = f.fm
    def read(a, n):
        for base, data in ((0, f.low), (0x40000000, f.sram), (0x08000000, f.image)):
            if base <= a < a + n <= base + len(data): return bytes(data[a - base:a - base + n])
        pytest.fail('proof attempted an unbounded/device read')
    def write(a, n, v):
        for base, data in ((0, f.low), (0x40000000, f.sram)):
            if base <= a < a + n <= base + len(data):
                data[a - base:a - base + n] = v.to_bytes(n, 'little'); return
    f.read, f.write = read, write
    f.kwargs = dict(memory_read=read, registers=lambda n: f.regs[n], cpsr=lambda: f.cpsr,
        spsr=lambda: f.spsr, last_exception=lambda: f.exception, fm_owner=lambda: f.fm,
        active_control=lambda: f.active, gpio_snapshot=lambda: f.gpio)
    f.owner = FMIRQSpillRestore(f.image, **f.kwargs, enabled=True)
    f.events = defaultdict(list)
    for row in evidence['memory']: f.events[row['cpu']].append(row)
    f.index = 0; f.trace = evidence['trace']
    return f


def replay(f, *, stop_pc=None, before_events=False, nested=False):
    """Replay recorded native observations in detached component test data."""
    while f.index < len(f.trace):
        row = f.trace[f.index]; f.index += 1
        f.regs, f.cpsr, f.spsr = row['regs'][:], row['cpsr'], row['spsr']
        suspended = f.owner.observe_instruction(row['pc'])
        assert suspended is (row['pc'] != RETURN_PC)
        if nested and f.owner.nested_active:
            f.child.observe_instruction(row['pc'], r0=f.regs[0], r1=f.regs[1], r2=f.regs[2],
                cpsr=f.cpsr, sp=f.regs[13])
            if row['pc'] == SIM_GATE_PC:
                f.owner.finish_nested(f.child); f.active = f.fm
        if row['pc'] == stop_pc and before_events: return
        for event in f.events[row['cpu']]:
            a, n, v, pc = (event[k] for k in ('address', 'width', 'value', 'pc'))
            if event['kind'] == 'read':
                f.owner.check_guest_read(a, n)
                if nested:
                    f.child.check_guest_read(a, n)
                    if a == 0x80140070 and pc == DEBUG_PC:
                        assert f.child.read_override(a, n, pc=pc, sp=f.regs[13], r2=f.regs[2]) == 0
            else:
                if a >= 0x80000000:
                    assert f.owner.preflight_device_write(a, n, v, pc=pc, sp=f.regs[13])
                assert f.owner.observe_guest_write(a, n, v, pc=pc)
                if nested:
                    if f.child.sequence_pending: f.child.observe_guest_write(a, n, v, pc=pc)
                    else: f.child.observe_persistent_write(a, n, v, pc=pc)
                f.write(a, n, v)
        if row['pc'] == stop_pc: return


def finish_foreground_metadata(f):
    # Explicit validation-only receipt fixture. Native extraction for every
    # opaque lane combination is tested separately below, not claimed here.
    f.fm._records.append(deepcopy(f.owner._expected_completion)); f.fm._completed = 770
    f.fm._step = None; f.fm.sequence_pending = False; f.active = None


def test_default_off_and_unrelated_irq_delegate_without_runtime_queries(f):
    def forbidden(*args): pytest.fail('disabled actor inspected runtime')
    owner = FMIRQSpillRestore(f.image, **{key: forbidden for key in f.kwargs})
    assert not owner.observe_instruction(IRQ_PC)
    assert not owner.preflight_device_write(0, 2, 0, pc=0, sp=0)
    owner.validate_state()
    f.active = None
    assert not f.owner.observe_instruction(IRQ_PC) and f.owner.snapshot()['phase'] == 'unissued'


@pytest.mark.parametrize('bad', ['sample', 'phase', 'cpsr', 'spsr', 'link', 'exception', 'task', 'frame', 'gpio', 'code'])
def test_fresh_irq_claim_rejects_wrong_foreground_or_exception_source_atomically(f, bad):
    if bad == 'sample': f.state['admitted_reads'] = 771
    elif bad == 'phase': f.fm._step = 1
    elif bad == 'cpsr': f.cpsr ^= 0x20
    elif bad == 'spsr': f.spsr ^= 0x80
    elif bad == 'link': f.regs[14] += 2
    elif bad == 'exception': f.exception['saved_cpsr'] ^= 0x80
    elif bad == 'task': f.sram[0x6594] ^= 1
    elif bad == 'frame': f.low[FM_SP] ^= 1
    elif bad == 'gpio': f.gpio = dict(f.gpio, accepted_writes=f.gpio['accepted_writes'] + 1)
    else: f.sram[0xD78] ^= 1
    before = f.owner.snapshot()
    with pytest.raises(Trap): f.owner.observe_instruction(IRQ_PC)
    assert f.owner.snapshot() == before


def test_recorded_real_irq_save_scheduler_copy_and_return_preserve_persistent_taint(f):
    replay(f)
    state = f.owner.snapshot()
    assert state['completed'] and not f.owner.irq_active and f.owner._last_pc == RETURN_PC
    assert [(r['kind'], r['pc']) for r in state['native_transfers']] == [
        ('native-opaque-copy', 0x40000D8C), ('irq-source-read', COPY[0]),
        ('native-opaque-copy', 0x400009C8), ('task-source-read', RESTORE_PC), ('foreground-restored', RETURN_PC)]
    assert state['unknown_bytes'] == [dict(address=a, unknown_mask=mask) for a, mask in (
        (TASK_WORD, 255), (TASK_WORD + 1, 191), (IRQ_WORD, 255), (IRQ_WORD + 1, 191))]
    assert f.read(IRQ_WORD, 4) == f.read(TASK_WORD, 4) == b'\0\x40\0\0'
    assert f.regs[:15] == [VALUE, *f.fm._entry[1:]] and f.cpsr == 0x80000033
    finish_foreground_metadata(f); f.owner.validate_state()


@pytest.mark.parametrize('reader', ['guest', 'functional', 'fetch'])
@pytest.mark.parametrize('address', [IRQ_WORD, TASK_WORD])
def test_old_stack_copies_stay_unknown_after_register_restore_and_foreground_completion(f, reader, address):
    replay(f); finish_foreground_metadata(f)
    check = dict(guest=f.owner.check_guest_read, functional=f.owner.check_functional_read,
        fetch=f.owner.check_code_fetch)[reader]
    with pytest.raises(Trap): check(address, 1)
    # The high16 bits of each zero-extended H16 register are known zero.
    f.owner.check_functional_read(address + 2, 2)


@pytest.mark.parametrize('stage', ['prefix', 'copy', 'restore'])
def test_opaque_register_phases_cannot_preflight_any_mmio_store(f, stage):
    replay(f, stop_pc=dict(prefix=0x40000D8C, copy=0x400009C8, restore=RESTORE_PC)[stage], before_events=True)
    with pytest.raises(Trap): f.owner.preflight_device_write(0x80000114, 2, 3,
        pc=f.regs[15], sp=f.regs[13])


def test_other_opaque_owner_and_nested_irq_remain_diagnostic(f):
    replay(f, stop_pc=PREFIX[-1]); f.active = object()
    with pytest.raises(Trap): f.owner.observe_instruction(0x40000D9C)
    f.active = f.fm; f.regs[15] = IRQ_PC
    with pytest.raises(Trap): f.owner.observe_instruction(IRQ_PC)


@pytest.mark.parametrize('wrong', ['width', 'pc', 'replay'])
def test_unknown_source_load_requires_exact_observed_native_word_transfer(f, wrong):
    replay(f, stop_pc=COPY[0], before_events=True)
    a, n = IRQ_WORD, 4
    if wrong == 'width': n = 2
    elif wrong == 'pc': f.regs[15] += 4
    else: f.owner.check_guest_read(a, n)
    with pytest.raises(Trap): f.owner.check_guest_read(a, n)


def test_known_native_overwrite_releases_only_actual_written_bytes_and_never_new_fm_taint(f):
    replay(f); finish_foreground_metadata(f)
    f.active = f.fm; f.fm.sequence_pending = True
    with pytest.raises(Trap): f.owner.observe_guest_write(TASK_WORD, 1, 0xAA, pc=0x080E360E)
    f.active = None; f.fm.sequence_pending = False
    assert not f.owner.observe_guest_write(TASK_WORD, 1, 0xAA, pc=0x08000000)
    f.write(TASK_WORD, 1, 0xAA)
    f.owner.check_functional_read(TASK_WORD, 1)
    with pytest.raises(Trap): f.owner.check_functional_read(TASK_WORD + 1, 1)
    f.owner.validate_state()


@pytest.mark.parametrize('bad', ['partial', 'receipt', 'release', 'mask', 'representative', 'source', 'exception', 'prior', 'completion'])
def test_partial_or_rebased_archive_history_is_rejected(f, bad):
    if bad == 'partial':
        replay(f, stop_pc=PREFIX[-1])
    else:
        replay(f); finish_foreground_metadata(f)
        if bad == 'receipt': f.owner._receipts[0]['width'] = True
        elif bad == 'release': f.owner._unknown.pop(IRQ_WORD)
        elif bad == 'mask': f.owner._unknown[TASK_WORD] = 0
        elif bad == 'representative': f.write(IRQ_WORD, 1, 1)
        elif bad == 'source': f.owner._source['sample'] = 771
        elif bad == 'exception': f.owner._source['exception']['pc'] += 2
        elif bad == 'prior': f.fm._records[768]['attempt'] = 1
        else: f.fm._records[769]['command_attempt'] = 1
    with pytest.raises(ValueError): f.owner.validate_state()


def nested_ready(f, evidence):
    """Existing real actor/source dictionaries; no missing epoch is invented."""
    from copy import copy
    child = copy(evidence['child'])
    for key, value in vars(child).copy().items():
        if not callable(value): setattr(child, key, deepcopy(value))
    child._read, child._regs = f.read, lambda n: f.regs[n]
    child._sim, child._virtual = lambda: evidence['card'], lambda: evidence['dma']
    f.child = child; f.owner._sim = lambda: child
    replay(f, stop_pc=STATUS_PC, before_events=True, nested=True)
    assert child._epoch_id == 59 and child._known_overwrite_bytes == 600
    # The original actor executes its own real source/frame/logger admission.
    assert child.read_override(0x80140074, 2, pc=STATUS_PC, sp=f.regs[13], r2=f.regs[2]) == 0
    assert child._epoch_id == 60 and child._step == 0


def test_one_actual_sim_command61_logger_nests_with_its_own_unchanged_guard_and_persistent_taint(f, evidence):
    nested_ready(f, evidence)
    f.owner.begin_nested(f.child); f.active = f.child
    assert f.owner.nested_active
    replay(f, nested=True)
    assert not f.owner.nested_active and f.owner.snapshot()['completed']
    row = f.owner.snapshot()['nested_diagnostics'][0]
    assert row['source']['epoch'] == 60 and row['source']['frame_sp'] == 0x2460C
    assert (row['reads'], row['stores'], len(row['unknown_bytes_at_gate'])) == (2, 26, 10)
    finish_foreground_metadata(f); f.owner.validate_state()
    saved = deepcopy(f.owner._nested_history)
    f.owner._nested_history.clear()
    with pytest.raises(ValueError): f.owner.validate_state()
    f.owner._nested_issued = False
    with pytest.raises(ValueError): f.owner.validate_state()
    f.owner._nested_history = saved; f.owner._nested_issued = True
    f.owner.validate_state()


@pytest.mark.parametrize('bad', ['identity', 'epoch', 'frame', 'owner'])
def test_nested_admission_never_accepts_another_actor_or_reconstructed_context(f, evidence, bad):
    nested_ready(f, evidence)
    control = f.child
    if bad == 'identity': control = object()
    elif bad == 'epoch': f.child._epoch_id = 61
    elif bad == 'frame': f.child._sp += 4
    else: f.active = object()
    before = f.owner.snapshot()
    with pytest.raises(Trap): f.owner.begin_nested(control)
    assert f.owner.snapshot() == before and not f.owner.nested_active


def test_nested_opaque_registers_cannot_overwrite_saved_fm_lanes_or_finish_early(f, evidence):
    nested_ready(f, evidence); f.owner.begin_nested(f.child); f.active = f.child
    for address in (IRQ_WORD, TASK_WORD):
        with pytest.raises(Trap): f.owner.observe_guest_write(address, 4, VALUE, pc=STATUS_PC)
    with pytest.raises(Trap): f.owner.finish_nested(f.child)
    assert f.owner.nested_active
    with pytest.raises(ValueError): f.owner.validate_state()


@pytest.mark.parametrize('value,pc', [(-1, 0x08000000), (256, 0x08000000), (1, -1), (1, 0x100000000)])
def test_known_overwrite_values_and_pc_are_architecturally_bounded(f, value, pc):
    replay(f); finish_foreground_metadata(f)
    before = f.owner.snapshot()
    with pytest.raises(Trap): f.owner.observe_guest_write(TASK_WORD, 1, value, pc=pc)
    assert f.owner.snapshot() == before


def test_all_32768_opaque_lane_patterns_native_irq_spill_copy_restore_and_extract(evidence):
    """Isolated native segments; no hardware response or accepted IRQ archive."""
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for base, data in ((0, evidence['low']), (0x40000000, evidence['sram']), (0x08000000, evidence['image'])):
        cpu.mem_map(base, len(data)); cpu.mem_write(base, data)
    original = evidence['proof']['hits'][0]['regs'][:15]
    states = {row['pc']: row for row in evidence['trace'] if row['pc'] in (IRQ_PC, COPY[0], RESTORE_PC)}
    stop = {'pc': PREFIX[-1]}
    cpu.hook_add(UC_HOOK_CODE, lambda uc, pc, n, user: uc.emu_stop() if pc == stop['pc'] else None)
    outcomes = [set(), set(), set()]
    for bits in range(32768):
        word = (bits & 0x3FFF) | ((bits & 0x4000) << 1) | VALUE
        # IRQ prefix proves the first copy and known R0 clobber for every word.
        row = states[IRQ_PC]; cpu.reg_write(arm.UC_ARM_REG_CPSR, row['cpsr'])
        cpu.reg_write(arm.UC_ARM_REG_SPSR, row['spsr'])
        for reg, value in zip(REGS, row['regs']): cpu.reg_write(reg, value)
        cpu.reg_write(REGS[0], word); stop['pc'] = PREFIX[-1]
        cpu.emu_start(IRQ_PC, 0, count=32)
        assert int.from_bytes(cpu.mem_read(IRQ_WORD, 4), 'little') == word
        outcomes[0].add((tuple(cpu.reg_read(r) for r in REGS), cpu.reg_read(arm.UC_ARM_REG_CPSR)))
        # Recorded exact native copy context is an explicit arithmetic fixture.
        row = states[COPY[0]]; cpu.reg_write(arm.UC_ARM_REG_CPSR, row['cpsr'])
        for reg, value in zip(REGS, row['regs']): cpu.reg_write(reg, value)
        stop['pc'] = COPY[-1]; cpu.emu_start(COPY[0], 0, count=32)
        assert int.from_bytes(cpu.mem_read(TASK_WORD, 4), 'little') == word
        outcomes[1].add((tuple(cpu.reg_read(r) for r in REGS), cpu.reg_read(arm.UC_ARM_REG_CPSR)))
        # Supply the same saved context shape to the original LDM^; only the
        # mathematical opaque word varies, then native extraction discards it.
        saved = [word, *original[1:], RETURN_PC]
        cpu.mem_write(TASK_WORD, struct.pack('<16I', *saved))
        row = states[RESTORE_PC]; cpu.reg_write(arm.UC_ARM_REG_CPSR, row['cpsr'])
        cpu.reg_write(arm.UC_ARM_REG_SPSR, row['spsr'])
        for reg, value in zip(REGS, row['regs']): cpu.reg_write(reg, value)
        stop['pc'] = GATE_PC; cpu.emu_start(RESTORE_PC, 0, count=32)
        outcomes[2].add((tuple(cpu.reg_read(r) for r in REGS), cpu.reg_read(arm.UC_ARM_REG_CPSR)))
        assert int.from_bytes(cpu.mem_read(TASK_WORD, 4), 'little') == word
    assert all(len(values) == 1 for values in outcomes)
    assert next(iter(outcomes[2]))[0][0] == 1
