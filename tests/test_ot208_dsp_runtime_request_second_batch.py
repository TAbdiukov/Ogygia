"""A second finite MCU batch never completes the original pending requests.

Pure fixtures explicitly describe independent earlier MCU programming. The
external-checkpoint case restores saved request metadata, not hashes guessed
from a ring that native code has already overwritten.
"""
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import struct

import pytest

from ot208 import dsp_runtime_request as runtime
from phoneemu.errors import Trap
from test_ot208_dsp_runtime_request import (context, prepare, request,
    configure_fresh_mode, read_fresh_mode)


def complete_first(context, *, selected=False):
    if selected:
        context['model'] = runtime.DSPRuntimeRequestCapture(context['image'], enabled=True,
            allow_second_batch=True, **context['args'])
    for index in range(4):
        prepare(context, index)
        assert request(context)
    return deepcopy(context['model'].snapshot()['requests'])


def prepare_second(context, index):
    if index == 0:
        # Explicit synthetic MCU records for the new logical queue epoch.
        for slot in range(4):
            struct.pack_into('<3I', context['low'], 0xBB628 + 12 * slot,
                0x1100 + slot, 0x2200 + slot, 0x3300 + slot)
    prepare(context, index)
    struct.pack_into('<2I', context['low'], 0xBB620, 8, 5 + index)
    context['bsi']['passive_timed_slot_configuration']['control_write_count'] = 5 * (5 + index)
    context['bpi']['data_writes'] = 5 * (6 + index)


@pytest.mark.parametrize('selected', [False, True])
def test_second_batch_is_explicit_and_preserves_original_pending_records(context, selected):
    original = complete_first(context, selected=selected)
    if not selected:
        context['model'].configure_second_batch(enabled=True)
    for index in range(4):
        prepare_second(context, index)
        before = bytes(context['low']), bytes(context['sram']), bytes(context['image'])
        assert request(context)
        assert before == (bytes(context['low']), bytes(context['sram']), bytes(context['image']))
    state = context['model'].snapshot()
    assert state['requests'][:4] == original
    assert state['request_count'] == state['pending_request_count'] == 8
    assert state['captured_batch_count'] == state['complete_mcu_output_batches'] == 2
    assert state['native_request_limit'] == 8 and state['second_batch_enabled']
    assert [row['sequence'] for row in state['requests']] == list(range(1, 9))
    assert [row['logical_serial'] for row in state['requests']] == list(range(1, 9))
    assert [row['batch'] for row in state['requests']] == [1] * 4 + [2] * 4
    assert [row['slot'] for row in state['requests']] == list(range(4)) * 2
    assert [row['queue_ring_index'] for row in state['requests']] == list(range(4)) * 2
    assert [row['queue_consumer'] for row in state['requests']] == list(range(1, 9))
    assert [row['queue_producer'] for row in state['requests']] == [4] * 4 + [8] * 4
    assert [row['queue_record_address'] for row in state['requests']] == [0xBB628 + 12 * i for i in range(4)] * 2
    assert state['pending'] and not state['sequence_pending']
    assert state['dsp_execution_acknowledgements_readiness_results_irqs'] == 'unsupported'
    assert state['timeout_or_completion'] == 'not implemented or inferred'
    prepare_second(context, 0)
    struct.pack_into('<2I', context['low'], 0xBB620, 12, 9)
    with pytest.raises(Trap, match='already captured'):
        request(context)
    assert context['model'].snapshot()['pending_request_count'] == 8


def test_default_first_batch_scope_cannot_reuse_overwritten_ring(context):
    original = complete_first(context)
    prepare_second(context, 0)
    with pytest.raises(Trap, match='already captured'):
        request(context)
    assert context['model'].snapshot()['requests'] == original
    assert not context['model'].snapshot()['second_batch_enabled']


@pytest.mark.parametrize('count', range(4))
def test_held_selection_requires_all_four_previous_admissions(context, count):
    for index in range(count):
        prepare(context, index)
        assert request(context)
    before = context['model'].snapshot()
    with pytest.raises(Trap, match='all four earlier'):
        context['model'].configure_second_batch(enabled=True)
    assert context['model'].snapshot() == before


@pytest.mark.parametrize('value', [None, 0, 1, 'yes', [], {}])
def test_constructor_and_held_selection_require_real_booleans(context, value):
    with pytest.raises(ValueError, match='second-batch'):
        runtime.DSPRuntimeRequestCapture(context['image'], **context['args'], allow_second_batch=value)
    with pytest.raises(ValueError, match='second-batch'):
        context['model'].configure_second_batch(enabled=value)


@pytest.mark.parametrize('failure', ['producer_old', 'producer_short', 'producer_future',
    'consumer_old', 'consumer_replayed', 'consumer_future', 'slot_register', 'slot_address',
    'row_pointer', 'published_index', 'record', 'caller', 'frame', 'bsi_old', 'bsi_reset',
    'bpi_old', 'bpi_bool', 'bpi_missing', 'tdma_active'])
def test_second_batch_requires_actual_logical_epoch_frame_and_fresh_parameters(context, failure):
    original = complete_first(context)
    context['model'].configure_second_batch(enabled=True)
    prepare_second(context, 0)
    changes = {}
    if failure.startswith('producer_'):
        struct.pack_into('<I', context['low'], 0xBB620,
            {'producer_old': 4, 'producer_short': 7, 'producer_future': 12}[failure])
    elif failure.startswith('consumer_'):
        struct.pack_into('<I', context['low'], 0xBB624,
            {'consumer_old': 1, 'consumer_replayed': 4, 'consumer_future': 6}[failure])
    elif failure == 'slot_register':
        context['regs'][4] = 4  # Logical serial must never become physical slot4.
    elif failure == 'slot_address':
        changes['address'] = runtime.COMMAND_SLOTS[1]
    elif failure == 'row_pointer':
        context['sram'][context['sp'] - 0x40000000 + 0x28] ^= 1
    elif failure == 'published_index':
        context['low'][0x45A2A] = 1
    elif failure == 'record':
        context['low'][0xBB628] ^= 1
    elif failure == 'caller':
        context['image'][runtime.CALLER - 0x08000000] ^= 1
    elif failure == 'frame':
        context['regs'][13] += 4
        changes['sp'] = context['regs'][13]
    elif failure.startswith('bsi_'):
        context['bsi']['passive_timed_slot_configuration']['control_write_count'] = 20 if failure == 'bsi_old' else 5
    elif failure == 'bpi_old':
        context['bpi']['data_writes'] = 25
    elif failure == 'bpi_bool':
        context['bpi']['data_writes'] = True
    elif failure == 'bpi_missing':
        del context['bpi']['write_slots'][0]
    else:
        context['enables'][0x80200158] = 1
    with pytest.raises(Trap):
        request(context, **changes)
    assert context['model'].snapshot()['requests'] == original


def test_replayed_fifth_slot_cannot_capture_a_sixth_request(context):
    complete_first(context)
    context['model'].configure_second_batch(enabled=True)
    prepare_second(context, 0)
    assert request(context)
    before = context['model'].snapshot()
    with pytest.raises(Trap):
        request(context)
    assert context['model'].snapshot() == before


def test_second_batch_keeps_first_mode_baseline_and_all_aliases_retired(context):
    configure_fresh_mode(context)
    assert request(context)
    context['config'].update(runtime_zero_mode_calls=2, runtime_zero_mode_validated_requests=8)
    for index in range(1, 4):
        prepare(context, index)
        assert request(context)
    binding = context['model']._mode_binding_at_request
    context['model'].configure_second_batch(enabled=True)
    for index in range(4):
        prepare_second(context, index)
        assert request(context)
    assert context['model']._mode_binding_at_request is binding
    assert context['model'].snapshot()['fresh_mode_readback']['baseline'] == [1, 4]
    assert read_fresh_mode(context) == 0
    context['model'].configure_second_batch()
    context['model'].enabled = False
    for address in (0x50000000, 0x58000002, 0x5000008A, *runtime.RECEIVE_RESULT_WORDS):
        with pytest.raises(Trap, match='pending without an implemented DSP response'):
            context['model'].read_override(address, 2, pc=0x081835CE)
    assert context['model'].snapshot()['pending_request_count'] == 8


def test_trace_snapshot_is_bounded_and_copies_only_latest_metadata(context):
    original = complete_first(context, selected=True)
    for index in range(4):
        prepare_second(context, index)
        assert request(context)
    class UnreadHistoricalRecord(dict):
        def __iter__(self):
            raise AssertionError('compact trace must not copy historical records')
        def keys(self):
            raise AssertionError('compact trace must not copy historical records')
    context['model']._requests[0] = UnreadHistoricalRecord(context['model']._requests[0])
    trace = context['model'].trace_snapshot()
    assert 'requests' not in trace and trace['record_count'] == 8
    assert trace['latest_request']['sequence'] == 8 and trace['latest_request']['batch'] == 2
    assert len(trace['latest_request']['bsi_data_words']) == len(trace['latest_request']['bpi_data_words']) == 5
    trace['latest_request']['bsi_data_words'].clear()
    assert len(context['model'].trace_snapshot()['latest_request']['bsi_data_words']) == 5
    assert original[0]['queue_record_sha256'] == context['model']._requests[0]['queue_record_sha256']


def test_external_checkpoint_executes_four_more_unchanged_native_stores():
    image_path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    checkpoint_path = os.environ.get('OT208_RUNTIME_SECOND_BATCH_CHECKPOINT')
    if not image_path or not checkpoint_path:
        pytest.skip('external unlocked image and second-batch checkpoint are not configured')
    from ot208.variant import load_unlocked
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
    import unicorn.arm_const as ar
    image = load_unlocked(image_path)[0].data
    checkpoint = Path(checkpoint_path)
    diagnostic = json.loads((checkpoint / 'diagnostic.json').read_text())
    low, sram = (checkpoint / 'low-ram.bin').read_bytes(), (checkpoint / 'sram.bin').read_bytes()
    assert diagnostic['firmware_sha256'] == hashlib.sha256(image).hexdigest()
    assert diagnostic['instruction_admissions'] == 96744963
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for address, size, data in ((0, 0x100000, low), (0x08000000, 0x400000, image),
            (0x40000000, 0xA000, sram), (0x50000000, 0x1000, bytes(0x1000))):
        cpu.mem_map(address, size)
        cpu.mem_write(address, data)
    ids = [getattr(ar, f'UC_ARM_REG_R{n}') for n in range(13)] + [ar.UC_ARM_REG_SP, ar.UC_ARM_REG_LR, ar.UC_ARM_REG_PC]
    bsi, bpi = deepcopy(diagnostic['bsi']), deepcopy(diagnostic['bpi'])
    for field in ('write_controls', 'data_registers'):
        bsi[field] = {int(key): value for key, value in bsi[field].items()}
    bpi['write_slots'] = {int(key): value for key, value in bpi['write_slots'].items()}
    model = runtime.DSPRuntimeRequestCapture(image, memory_read=cpu.mem_read,
        registers=lambda index: cpu.reg_read(ids[index]), peer_snapshot=lambda: diagnostic['dsp_boot_peer'],
        bsi_snapshot=lambda: bsi, bpi_snapshot=lambda: bpi,
        tdma_enable_snapshot=lambda: {0x80200158: 0, 0x8020015C: 0}, enabled=True)
    # Explicit held-component metadata restoration. Preserve the saved hashes;
    # current native queue entries already belong to the next logical epoch.
    model._requests = deepcopy(diagnostic['dsp_runtime_request']['requests'])
    model._sp = diagnostic['dsp_runtime_request']['frame_sp']
    model._mode_baseline = tuple(diagnostic['dsp_runtime_request']['fresh_mode_readback']['baseline'])
    original = deepcopy(model.snapshot()['requests'])
    model.configure_second_batch(enabled=True)
    writes, reads = [], []
    def write(uc, access, address, width, value, user):
        writes.append((cpu.reg_read(ids[15]), address, width, value))
        assert model.write_override(address, width, value, pc=cpu.reg_read(ids[15]), sp=cpu.reg_read(ids[13]))
    cpu.hook_add(UC_HOOK_MEM_WRITE, write, begin=0x50000000, end=0x50000FFF)
    cpu.hook_add(UC_HOOK_MEM_READ, lambda *args: reads.append(args[2]), begin=0x50000000, end=0x50000FFF)
    sp = model._sp
    for index in range(4):
        regs = list(diagnostic['registers']['registers'])
        regs[1], regs[4], regs[5], regs[6] = 0x50000080 + 4 * index, index, index, index
        for register, value in zip(ids, regs):
            cpu.reg_write(register, value)
        cpu.reg_write(ar.UC_ARM_REG_CPSR, diagnostic['registers']['cpsr'])
        if index:
            # Explicit fixtures for later MCU dequeue/parameter programming;
            # those helpers have separate native BSI/BPI component regressions.
            cpu.mem_write(0xBB624, struct.pack('<I', 5 + index))
            cpu.mem_write(sp + 0x18, low[0xBB628 + 12 * index:0xBB628 + 12 * index + 12])
            cpu.mem_write(sp + 0x28, struct.pack('<I', runtime.ROW + 5 + index))
            cpu.mem_write(sp + 0x2C, struct.pack('<I', runtime.ROW + 1 + index))
            cpu.mem_write(0x45A28, bytes((index,)))
            cpu.mem_write(0x45A2A, bytes((index,)))
            bsi['passive_timed_slot_configuration']['control_write_count'] = 5 * (5 + index)
            bpi['data_writes'] = 5 * (6 + index)
        cpu.emu_start(0x080EE047, 0x080EE050, count=10)
    assert writes == [(runtime.REQUEST_PC, address, 2, 3) for address in runtime.COMMAND_SLOTS]
    assert reads == [] and model.snapshot()['pending_request_count'] == 8
    assert model.snapshot()['requests'][:4] == original
    assert model.snapshot()['fresh_mode_readback']['baseline'] == [1, 4]
    assert bytes(cpu.mem_read(0x08000000, len(image))) == image
