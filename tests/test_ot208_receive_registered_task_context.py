"""Genuine NVRAM-interrupted first RX context; no new input policy.

Native three-load zeros below are explicitly isolated arithmetic fixtures.
The context helper supplies only observations, never those test words.
"""
from copy import deepcopy
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn import arm_const as arm

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208 import receive_registered_task_context as context
from ot208 import receive_cold_job_context as cold
from phoneemu.errors import Trap
from phoneemu.savestates import load_state


REGS = tuple(getattr(arm, 'UC_ARM_REG_R' + str(n)) for n in range(13)) + (
    arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC)


@pytest.fixture(scope='module')
def actual():
    firmware, archive = (os.environ.get(k) for k in ('OT208_UNLOCKED_FIRMWARE', 'OT208_INITIAL_NVRAM_RX_STATE'))
    if not firmware or not archive:
        pytest.skip('external image and genuine NVRAM-interrupted first-read archive required')
    path = Path(archive)
    settings = json.loads(path.with_name('next-boundary-diagnostic.json').read_text())['settings']
    m = load_state(OT208Machine(firmware, OT208Profile(**settings)), path)
    assert (m.instruction_clock(), m.device_clock(), m.cpu.reg(15)) == (101063558, 112588640, 0x081835CE)
    assert m.virtual_receive_underflow.snapshot()['issued_test_words'] == 0
    return m


@pytest.fixture
def f(actual):
    f = SimpleNamespace(image=actual.firmware.data, low=bytearray(actual.diagnostic_memory_read(0, 0x100000)),
        sram=bytearray(actual.diagnostic_memory_read(0x40000000, 0xA000)),
        regs=[actual.cpu.reg(n) for n in range(16)], cpsr=actual.cpu.cpsr,
        request=deepcopy(actual.dsp_runtime_request.snapshot()),
        timing=deepcopy(actual.tdma_clock.snapshot()), tick=actual.device_clock())
    def read(a, n):
        for base, data in ((0, f.low), (0x40000000, f.sram), (0x08000000, f.image)):
            if base <= a < a + n <= base + len(data): return bytes(data[a - base:a - base + n])
        pytest.fail('context proof attempted an unbounded/device read')
    f.read = read
    f.owner = SimpleNamespace(_image=f.image, _ordinary=read, _u32=lambda a: int.from_bytes(read(a, 4), 'little'),
        _regs=lambda n: f.regs[n], _clock=lambda: f.tick, _cold_context=None,
        _first_tick=None, _last_tick=None, _next=0, _sp=None, _request_digest=None, _request=lambda: f.request)
    return f


def capture(f):
    source = context.request_source(f.request, task_address=context.TASK)
    candidate = context.callback_context(f.owner, context.FRAME_SP, source)
    return context.timing_context(f.owner, f.timing, candidate)


def seal(f, *, words=1):
    record, tick = capture(f)
    f.owner._cold_context = record
    f.owner._first_tick = f.owner._last_tick = tick
    f.owner._next, f.owner._sp, f.owner._request_digest = words, context.FRAME_SP, record['request_digest']
    return record


def test_actual_source_is_ordinary_first_job_and_separate_from_persisted_bpi_setup(f):
    source = context.request_source(f.request, task_address=context.TASK)
    assert source == dict(context_kind=context.TAG, request_digest=context.digest(f.request['requests'][:4]))
    assert cold.request_source(f.request) is None
    assert all('bpi_prefix_proof' not in row for row in f.request['requests'])
    assert context.request_source(f.request, task_address=0x29490) is None
    assert context.request_source(f.request) is None


def test_actual_saved_r5_r6_and_frame_pointer_explain_callback_high_registers_without_outputs(f):
    before = bytes(f.low), bytes(f.sram), deepcopy(f.request)
    record, tick = capture(f)
    assert record['callee_saved_registers'] == [0xE, 0x67208, 0x21F24]
    assert record['saved_register_sources'] == [0x21B70, 0x21B74, 0x21B88]
    assert record['task_saved_words'][10:12] == [0, 0]  # Saved R8/R9 are different.
    assert (record['fifo_producer'], record['fifo_consumer']) == (318, 315)
    assert (record['consumed_callback'], record['marker_callback'], record['deferred_callback']) == (
        0xB9E94, 0xB9E9C, 0xB9EAC)
    assert record['tdma_frame'] == 703 and record['validation_count'] == 704 and tick == f.tick
    assert 'native_initial_history_sha256' not in record and 'value' not in record
    assert (bytes(f.low), bytes(f.sram), f.request) == before


@pytest.mark.parametrize('bad', ['order', 'job', 'pending', 'width', 'hash', 'programming', 'bool-counter'])
def test_no_context_can_create_or_replace_original_pending_command_proof(f, bad):
    rows = f.request['requests']
    if bad == 'order': rows[1]['queue_consumer'] = 1
    elif bad == 'job': rows[0]['native_job']['address'] = 0x44590
    elif bad == 'pending': f.request['pending_request_count'] = 0
    elif bad == 'width': rows[0]['width'] = True
    elif bad == 'hash': rows[0]['queue_record_sha256'] = '0' * 63
    elif bad == 'programming': rows[0]['bpi_data_words'].clear()
    else: f.request['request_count'] = True
    with pytest.raises(Trap): context.request_source(f.request, task_address=context.TASK)


def test_legacy_and_real_cold_source_shapes_are_never_relabelled(f):
    legacy = deepcopy(f.request); legacy['requests'][0].pop('logical_serial')
    assert context.request_source(legacy, task_address=context.TASK) is None
    separate = deepcopy(f.request); separate['requests'][0]['bpi_prefix_proof'] = dict(initial_setup_data_writes=4)
    assert context.request_source(separate, task_address=context.TASK) is None


@pytest.mark.parametrize('bad', ['r8', 'r9', 'r11', 'task', 'task-name', 'stack', 'entry',
    'saved-sp', 'saved-marker', 'saved-r5', 'saved-r6', 'saved-frame-pointer', 'saved-pc',
    'scratch', 'fifo-depth', 'arg6', 'marker', 'delimiter', 'deferred', 'irq-code', 'callback-code'])
def test_changed_task_save_fifo_or_native_code_does_not_relax_existing_caller_guards(f, bad):
    if bad in ('r8', 'r9', 'r11'): f.regs[int(bad[1:])] ^= 1
    elif bad == 'task': f.sram[0x6594] ^= 1
    elif bad == 'task-name': f.low[context.TASK + 0x10] ^= 1
    elif bad == 'stack': f.low[context.TASK + 0x24] ^= 1
    elif bad == 'entry': f.low[context.TASK + 0x5C] ^= 1
    elif bad == 'saved-sp': f.low[context.TASK + 0x2C] ^= 4
    elif bad.startswith('saved-'):
        f.low[dict(**{'saved-marker': 0x21B54, 'saved-r5': 0x21B70, 'saved-r6': 0x21B74,
            'saved-frame-pointer': 0x21B88, 'saved-pc': 0x21B98})[bad]] ^= 1
    elif bad == 'scratch': f.sram[0x5414] ^= 1
    elif bad == 'fifo-depth': f.low[0xB9E3C] ^= 1
    elif bad == 'arg6': f.low[0xB9E94] ^= 1
    elif bad == 'marker': f.low[0xB9E9C] ^= 1
    elif bad == 'delimiter': f.low[0xB9EA4] = 1
    elif bad == 'deferred': f.low[0xB9EAC] ^= 1
    elif bad == 'irq-code': f.sram[0x9BC] ^= 1
    else:
        original = f.owner._ordinary
        f.owner._ordinary = lambda a, n: bytes(n) if a == 0x08183580 else original(a, n)
    with pytest.raises(Trap): capture(f)
    assert f.owner._cold_context is None and f.owner._next == 0


@pytest.mark.parametrize('bad', ['stale-pair', 'asserted', 'counts', 'validation', 'clock', 'next-frame'])
def test_real_current_dtirq_and_first_frame_are_required(f, bad):
    if bad == 'next-frame': seal(f)
    events = f.timing['timed_events']
    if bad == 'stale-pair':
        for row in events['recent']:
            if row.get('kind') == 'dtirq_timing_request': row['instruction'] -= 160000
    elif bad == 'asserted': events['dsp_interrupt_request']['asserted'] = True
    elif bad == 'counts': events['dsp_interrupt_request']['event_counts']['asserted'] = 3
    elif bad == 'validation': events['validation_count'] += 1
    elif bad == 'clock': f.tick += 1
    else: f.owner._first_tick -= 160000
    with pytest.raises(Trap): capture(f)


def test_first_successful_word_seals_task_and_fifo_without_consuming_another_credit(f):
    record = seal(f)
    assert capture(f)[0] == record
    assert f.owner._next == 1
    f.owner._cold_context['fifo_producer'] += 16
    with pytest.raises(Trap): capture(f)
    assert f.owner._next == 1


def test_closed_union_retention_and_completed_initial_descriptor_require_all_nine_actual_receipts(f):
    record = seal(f, words=9)
    context.validate_retained(f.owner)
    initial = dict(native_cold_receive_context=deepcopy(record), issued_test_words=9,
        pending_request_digest=record['request_digest'], first_device_tick=f.tick, last_device_tick=f.tick)
    assert context.initial_descriptor(initial, f.request) == record
    detached = context.snapshot(record); detached['callee_saved_registers'][0] = 0
    assert f.owner._cold_context == record
    initial['issued_test_words'] = 8
    with pytest.raises(Trap): context.initial_descriptor(initial, f.request)
    # New deferred caller has not run: source reuse cannot supply another word.
    with pytest.raises(Trap): context.deferred_callback_context(f.owner, record)


@pytest.mark.parametrize('bad', ['extra', 'tag', 'saved-word', 'source', 'counter'])
def test_retained_tag_cannot_hide_missing_history_or_reinterpret_old_cold_shape(f, bad):
    seal(f)
    if bad == 'extra': f.owner._cold_context['native_initial_history_sha256'] = '0' * 64
    elif bad == 'tag': f.owner._cold_context['context_kind'] = 'persisted-cold'
    elif bad == 'saved-word': f.owner._cold_context['task_saved_words'][7] ^= 1
    elif bad == 'source': f.request['requests'][0]['native_frame_sha256'] = '0' * 64
    else: f.owner._next = 0
    with pytest.raises(Trap): context.validate_retained(f.owner)


def test_original_three_native_loads_preserve_inherited_high_registers_and_task_frame(f):
    """Isolated arithmetic zero words; this helper supplies no hardware input."""
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for address, data in ((0, f.low), (0x40000000, f.sram), (0x08000000, f.image)):
        cpu.mem_map(address, len(data)); cpu.mem_write(address, bytes(data))
    cpu.reg_write(arm.UC_ARM_REG_CPSR, f.cpsr)
    for reg, value in zip(REGS, f.regs): cpu.reg_write(reg, value)
    owner = SimpleNamespace(**vars(f.owner))
    owner._ordinary = lambda a, n: bytes(cpu.mem_read(a, n))
    owner._u32 = lambda a: int.from_bytes(cpu.mem_read(a, 4), 'little')
    owner._regs = lambda n: cpu.reg_read(REGS[n])
    high = tuple(f.regs[n] for n in (8, 9, 11)); reads = []; writes = []
    def read(cpu, offset, width, user):
        assert (offset, width, cpu.reg_read(REGS[15])) == (
            (0xB0, 0xB6, 0xB8)[len(reads)], 2, (0x081835CE, 0x081835E6, 0x081835EA)[len(reads)])
        source = context.request_source(f.request, task_address=context.TASK)
        candidate = context.callback_context(owner, context.FRAME_SP, source)
        record, tick = context.timing_context(owner, f.timing, candidate)
        if owner._cold_context is None: owner._cold_context = record
        assert tuple(cpu.reg_read(REGS[n]) for n in (8, 9, 11)) == high
        reads.append(offset)
        return 0  # Explicit mathematical test value, never returned by context helper.
    cpu.mmio_map(0x50000000, 0x1000, read, None, None, None)
    cpu.hook_add(UC_HOOK_MEM_WRITE, lambda uc, access, a, n, v, user: writes.append((a, n, v)))
    cpu.hook_add(UC_HOOK_CODE, lambda uc, pc, n, user: uc.emu_stop() if pc == 0x081835EC else None)
    cpu.emu_start(0x081835CF, 0, count=24)
    assert reads == [0xB0, 0xB6, 0xB8] and writes == []
    assert tuple(cpu.reg_read(REGS[n]) for n in (8, 9, 11)) == high
    assert bytes(cpu.mem_read(0, len(f.low))) == bytes(f.low)
    assert bytes(cpu.mem_read(0x40000000, len(f.sram))) == bytes(f.sram)
