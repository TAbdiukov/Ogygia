"""One finite native MCU job; no receive result or completion is supplied.

Pure cases use explicit synthetic prior-MCU job/parameter states. The external
case executes the unchanged queue filler and command stores with captured RAM;
later result-consumption/parameter prefixes remain labelled ordinary fixtures.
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
from test_ot208_dsp_runtime_request_second_batch import complete_first, prepare_second


def prepare_job(c, serial):
    index, producer = serial % 4, (serial // 4 + 1) * 4
    if not index:
        for slot in range(4):
            struct.pack_into('<3I', c['low'], 0xBB628 + 12 * slot,
                0x1100 + serial + slot, 0x2200 + serial + slot, 0x3300 + serial + slot)
    prepare(c, index)
    struct.pack_into('<2I', c['low'], 0xBB620, producer, serial + 1)
    c['bsi']['passive_timed_slot_configuration']['control_write_count'] = 5 * (serial + 1)
    c['bpi']['data_writes'] = 5 * (serial + 2)
    consumed = max(0, producer - 12)
    limit = min(runtime.JOB_TARGET, max(runtime.JOB_WRAP,
        ((producer + runtime.JOB_WRAP - 1) // runtime.JOB_WRAP) * runtime.JOB_WRAP))
    # Explicit ordinary-MCU fixtures for the captured job and prior result
    # consumption. No device register or input adapter is populated here.
    struct.pack_into('<11I', c['low'], runtime.JOB, *runtime.JOB_CALLBACKS,
        runtime.JOB_WRAP, runtime.JOB_TARGET, producer, consumed, limit,
        producer % runtime.JOB_WRAP, consumed % runtime.JOB_WRAP, 0)
    struct.pack_into('<2I', c['low'], 0xB9F20, 0x0819A761, 0x080EF275)
    struct.pack_into('<2I', c['low'], 0x6AE5C, runtime.JOB, 0x1583D0)
    queue = [0] * 25
    queue[4] = 0 if producer == runtime.JOB_TARGET else runtime.JOB
    queue[5:7] = [producer, consumed]
    queue[7:23] = [runtime.JOB] * 16
    queue[23:25] = [consumed, consumed]
    struct.pack_into('<25I', c['low'], runtime.JOB_QUEUE, *queue)


def selected(c):
    c['model'] = runtime.DSPRuntimeRequestCapture(c['image'], enabled=True,
        allow_job_batches=True, **c['args'])
    return c['model']


def admit_prefix(c, count):
    for serial in range(count):
        prepare_job(c, serial)
        assert request(c)


def held_eight(c):
    complete_first(c, selected=True)
    for index in range(4):
        prepare_second(c, index)
        assert request(c)
    return deepcopy(c['model'].snapshot()['requests'])


def test_held_job_selection_preserves_all_eight_historical_records_and_arms_no_output(context):
    original = held_eight(context)
    before_reads = list(context['reads'])
    context['model'].configure_job_batches(enabled=True)
    assert context['reads'] == before_reads
    assert context['model'].snapshot()['requests'] == original
    assert context['model'].snapshot()['identified_job']['last_validated_state'] is None
    for serial in range(8, 20):
        prepare_job(context, serial)
        before = bytes(context['low']), bytes(context['sram'])
        assert request(context)
        assert before == (bytes(context['low']), bytes(context['sram']))
    state = context['model'].snapshot()
    assert state['requests'][:8] == original
    assert state['request_count'] == state['pending_request_count'] == 20
    assert state['requests'][8]['native_job']['issued'] == 12
    assert state['requests'][-1]['native_job']['address'] == runtime.JOB
    assert not state['sequence_pending'] and state['pending']
    assert state['dsp_execution_acknowledgements_readiness_results_irqs'] == 'unsupported'


def test_constructor_job_intent_runs_every_admission_and_stops_at_finite_target(context, monkeypatch):
    selected(context)
    admit_prefix(context, runtime.JOB_TARGET)
    state = context['model'].trace_snapshot()
    assert state['record_count'] == state['pending_request_count'] == runtime.JOB_TARGET
    assert state['native_request_limit'] == runtime.JOB_TARGET
    assert state['latest_request']['logical_serial'] == runtime.JOB_TARGET
    assert state['latest_request']['native_job']['scheduling_retired']
    assert state['latest_request']['native_job']['issue_index'] == 0
    assert state['latest_request']['native_job']['consumed'] < runtime.JOB_TARGET
    assert state['timeout_or_completion'] == 'not implemented or inferred'
    assert 'requests' not in state
    original_copy = context['model']._copy_request
    copies = []
    def counted_copy(record):
        copies.append(record['logical_serial'])
        return original_copy(record)
    monkeypatch.setattr(context['model'], '_copy_request', counted_copy)
    def no_serialization(*args, **kwargs):
        pytest.fail('queries must reuse the digest cached at the actual fourth admission')
    monkeypatch.setattr(runtime.json, 'dumps', no_serialization)
    for serial in (1, runtime.JOB_WRAP, runtime.JOB_TARGET, runtime.JOB_TARGET + 1):
        result = context['model'].request_snapshot_for(serial)
        assert result['record_count'] == result['request_count'] == runtime.JOB_TARGET
        assert result['requested_logical_serial'] == serial
        assert result['native_request_limit'] == runtime.JOB_TARGET
        assert 'requests' not in result and 'latest_request' not in result
        if serial <= runtime.JOB_TARGET:
            assert result['request']['logical_serial'] == serial
        else:
            assert result['request'] is None
    assert copies == [1, runtime.JOB_WRAP, runtime.JOB_TARGET]
    prepare_job(context, runtime.JOB_TARGET)
    with pytest.raises(Trap, match='already captured'):
        request(context)
    assert context['model'].snapshot()['pending_request_count'] == runtime.JOB_TARGET


@pytest.mark.parametrize('count', [0, 1, 4, 7])
def test_held_configuration_requires_all_eight_prior_admissions(context, count):
    context['model'] = runtime.DSPRuntimeRequestCapture(context['image'], enabled=True,
        allow_second_batch=True, **context['args'])
    admit_prefix(context, count)
    before = context['model'].snapshot()
    with pytest.raises(Trap, match='all eight earlier'):
        context['model'].configure_job_batches(enabled=True)
    assert context['model'].snapshot() == before


@pytest.mark.parametrize('value', [None, 0, 1, 'yes', [], {}])
def test_job_selection_requires_real_booleans(context, value):
    with pytest.raises(ValueError, match='identified-job'):
        runtime.DSPRuntimeRequestCapture(context['image'], **context['args'], allow_job_batches=value)
    with pytest.raises(ValueError, match='identified-job'):
        context['model'].configure_job_batches(enabled=value)


@pytest.mark.parametrize('failure', ['job_callback', 'parser', 'done', 'wrap', 'target', 'flags',
    'active_address', 'other_active', 'early_retirement', 'issued', 'consumed', 'pending_producer',
    'pending_consumer', 'result_consumer', 'result_future', 'result_capacity', 'pending_job',
    'issue_limit', 'issue_index', 'consume_index', 'credit_job', 'credit_period', 'filler_callback',
    'filler_code', 'credit_code', 'row', 'partial_queue', 'skipped_consumer', 'bsi_stale', 'bpi_stale'])
def test_changed_job_fifo_code_frame_or_parameter_contract_stops_atomically(context, failure):
    held_eight(context)
    context['model'].configure_job_batches(enabled=True)
    prepare_job(context, 8)
    addresses = dict(job_callback=runtime.JOB, parser=runtime.JOB + 4, done=runtime.JOB + 8,
        wrap=runtime.JOB + 0xC, target=runtime.JOB + 0x10, flags=runtime.JOB + 0x28,
        active_address=0x45860, other_active=0x45850, early_retirement=0x45860,
        issued=runtime.JOB + 0x14, consumed=runtime.JOB + 0x18,
        pending_producer=0x45864, pending_consumer=0x45868, result_consumer=0x458B0,
        result_future=0x458AC, result_capacity=0x458AC, pending_job=0x4588C,
        issue_limit=runtime.JOB + 0x1C, issue_index=runtime.JOB + 0x20,
        consume_index=runtime.JOB + 0x24, credit_job=0x6AE5C, credit_period=0x6AE60,
        filler_callback=0xB9F20, partial_queue=0xBB620, skipped_consumer=0xBB624)
    if failure in addresses:
        address = addresses[failure]
        value = struct.unpack_from('<I', context['low'], address)[0] ^ 1
        if failure == 'other_active': value = runtime.JOB
        elif failure == 'early_retirement': value = 0
        elif failure == 'result_future': value = 9
        elif failure == 'result_capacity': value = 5
        elif failure == 'partial_queue': value = 11
        struct.pack_into('<I', context['low'], address, value)
    elif failure in ('filler_code', 'credit_code', 'row'):
        address = dict(filler_code=0x081834E8, credit_code=0x0819BA3C, row=runtime.ROW)[failure]
        context['image'][address - 0x08000000] ^= 1
    elif failure == 'bsi_stale':
        context['bsi']['passive_timed_slot_configuration']['control_write_count'] = 40
    else:
        context['bpi']['data_writes'] = 45
    before = context['model'].snapshot()
    with pytest.raises(Trap):
        request(context)
    assert context['model'].snapshot() == before


def test_pending_capacity_and_consumption_regression_remain_diagnostic(context):
    selected(context)
    admit_prefix(context, 16)
    prepare_job(context, 16)  # Producer20, previous consumed4.
    for address in (runtime.JOB + 0x18, 0x45868, 0x458AC, 0x458B0):
        struct.pack_into('<I', context['low'], address, 3)
    struct.pack_into('<I', context['low'], runtime.JOB + 0x24, 3)
    with pytest.raises(Trap, match='capacity'):
        request(context)  # Native pending-job depth17 is impossible.
    prepare_job(context, 16)
    assert request(context)
    prepare_job(context, 17)
    for address in (runtime.JOB + 0x18, 0x45868, 0x458AC, 0x458B0):
        struct.pack_into('<I', context['low'], address, 7)
    struct.pack_into('<I', context['low'], runtime.JOB + 0x24, 7)
    with pytest.raises(Trap, match='regressed'):
        request(context)


def test_job_capture_preserves_first_mode_epoch_and_read_retirement(context):
    configure_fresh_mode(context)
    callbacks = context['mode_callbacks']
    context['model'] = runtime.DSPRuntimeRequestCapture(context['image'], enabled=True,
        allow_job_batches=True, **context['args'], **callbacks)
    admit_prefix(context, 1)
    context['config'].update(runtime_zero_mode_calls=2, runtime_zero_mode_validated_requests=8)
    for serial in range(1, 12):
        prepare_job(context, serial)
        assert request(context)
    assert context['model'].snapshot()['fresh_mode_readback']['baseline'] == [1, 4]
    assert read_fresh_mode(context) == 0
    trace = context['model'].trace_snapshot()
    trace['latest_request']['native_job']['consumed'] = 999
    trace['identified_job']['last_validated_state']['consumed'] = 999
    assert context['model'].trace_snapshot()['latest_request']['native_job']['consumed'] == 0
    context['model'].configure_job_batches()
    context['model'].enabled = False
    for address in (0x50000000, 0x58000002, 0x5000008A, *runtime.RECEIVE_RESULT_WORDS):
        with pytest.raises(Trap, match='pending without an implemented DSP response'):
            context['model'].read_override(address, 2)
    assert context['model'].snapshot()['pending_request_count'] == 12


@pytest.mark.parametrize('serial', [None, True, False, 0, -1, 1.0, '1', b'1', [], {}])
def test_request_query_rejects_nonpositive_or_noninteger_serial_without_callbacks(context, serial):
    def unexpected(*args, **kwargs):
        pytest.fail('metadata queries must not inspect guest state or request providers')
    for name in ('_read', '_regs', '_peer', '_bsi', '_bpi', '_tdma_enables'):
        setattr(context['model'], name, unexpected)
    with pytest.raises(ValueError, match='positive integer logical serial'):
        context['model'].request_snapshot_for(serial)
    assert context['model']._requests == []


def test_empty_and_future_request_queries_return_no_record_and_do_not_read_guest_state(context):
    initial_reads = list(context['reads'])
    empty = context['model'].request_snapshot_for(1)
    assert empty['record_count'] == 0 and empty['request'] is None
    assert empty['first_four_request_digest'] is None and not empty['pending']
    assert context['reads'] == initial_reads
    held_eight(context)
    before = deepcopy(context['model'].snapshot())
    memory_before = bytes(context['low']), bytes(context['sram'])
    reads_before = list(context['reads'])
    def unexpected(*args, **kwargs):
        pytest.fail('metadata queries must not inspect guest state or advance any provider')
    for name in ('_read', '_regs', '_peer', '_bsi', '_bpi', '_tdma_enables'):
        setattr(context['model'], name, unexpected)
    for serial in (9, runtime.JOB_TARGET + 1, 10 ** 12):
        query = context['model'].request_snapshot_for(serial)
        assert query['request'] is None
        assert query['record_count'] == query['pending_request_count'] == 8
        assert query['requested_logical_serial'] == serial
        assert query['pending'] and not query['sequence_pending']
    assert context['model'].snapshot() == before
    assert context['reads'] == reads_before
    assert memory_before == (bytes(context['low']), bytes(context['sram']))


def test_request_query_returns_detached_records_and_constant_metadata(context):
    selected(context)
    admit_prefix(context, 12)
    model = context['model']
    records = model.snapshot()['requests']
    expected_digest = hashlib.sha256(json.dumps(
        records[:4], sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    first, ninth = model.request_snapshot_for(1), model.request_snapshot_for(9)
    assert first['request'] == records[0] and ninth['request'] == records[8]
    assert first['first_four_request_digest'] == ninth['first_four_request_digest'] == expected_digest
    first['request']['bsi_data_words'].clear()
    first['request']['bpi_data_words'].clear()
    first['request']['native_job']['consumed'] = -1
    first['request']['logical_serial'] = -1
    ninth['identified_job']['last_validated_state']['issued'] = -1
    ninth['identified_job']['callbacks'].clear()
    assert model.snapshot()['requests'] == records
    assert model.request_snapshot_for(1)['first_four_request_digest'] == expected_digest
    assert model.request_snapshot_for(9)['identified_job']['last_validated_state']['issued'] == 12


def test_held_older_record_schema_caches_actual_history_digest_once(context, monkeypatch):
    records = held_eight(context)
    model = context['model']
    # A held pre-helper object has these actual admitted records but no cache.
    # No new job fields or re-read/reconstructed ring records may be added.
    del model._first_four_request_digest
    assert all('native_job' not in record for record in records)
    expected = hashlib.sha256(json.dumps(
        records[:4], sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    serialization_calls = []
    original_dumps = runtime.json.dumps
    def counted_dumps(value, **kwargs):
        serialization_calls.append(deepcopy(value))
        return original_dumps(value, **kwargs)
    monkeypatch.setattr(runtime.json, 'dumps', counted_dumps)
    reads_before = list(context['reads'])
    for serial in (9, 1, 8, 4):
        query = model.request_snapshot_for(serial)
        assert query['first_four_request_digest'] == expected
        assert query['request'] == (records[serial - 1] if serial <= 8 else None)
    assert serialization_calls == [records[:4]]
    assert model.snapshot()['requests'] == records
    assert context['reads'] == reads_before


def test_external_native_filler_and_command_stores_capture_several_further_epochs():
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    checkpoint = os.environ.get('OT208_RUNTIME_JOB_CHECKPOINT')
    if not firmware or not checkpoint:
        pytest.skip('external unlocked firmware and identified-job checkpoint are not configured')
    from ot208.variant import load_unlocked
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
    import unicorn.arm_const as ar
    root = Path(checkpoint)
    d = json.loads((root / 'diagnostic.json').read_text())
    image = load_unlocked(firmware)[0].data
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for address, size, data in ((0, 0x100000, (root / 'low-ram.bin').read_bytes()),
        (0x40000000, 0xA000, (root / 'sram.bin').read_bytes()),
        (0x08000000, 0x400000, image), (0x50000000, 0x1000, bytes(0x1000))):
        cpu.mem_map(address, size); cpu.mem_write(address, data)
    ids = [getattr(ar, f'UC_ARM_REG_R{n}') for n in range(13)] + [ar.UC_ARM_REG_SP, ar.UC_ARM_REG_LR, ar.UC_ARM_REG_PC]
    bsi, bpi = deepcopy(d['bsi']), deepcopy(d['bpi'])
    for field in ('write_controls', 'data_registers'):
        bsi[field] = {int(key): value for key, value in bsi[field].items()}
    bpi['write_slots'] = {int(key): value for key, value in bpi['write_slots'].items()}
    model = runtime.DSPRuntimeRequestCapture(image, memory_read=cpu.mem_read,
        registers=lambda n: cpu.reg_read(ids[n]), peer_snapshot=lambda: d['dsp_boot_peer'],
        bsi_snapshot=lambda: bsi, bpi_snapshot=lambda: bpi,
        tdma_enable_snapshot=lambda: {0x80200158: 0, 0x8020015C: 0}, enabled=True)
    model._requests = deepcopy(d['dsp_runtime_request']['requests'])
    model._sp = d['dsp_runtime_request']['frame_sp']
    assert len(model._requests) == 8
    original = deepcopy(model.snapshot()['requests'])
    model.configure_job_batches(enabled=True)
    stop_pc, filler_returns, writes, device_reads = 0x40009FFC, [], [], []
    def code(uc, pc, width, user):
        if pc == stop_pc:
            filler_returns.append(pc); uc.emu_stop()
    def write(uc, access, address, width, value, user):
        writes.append((cpu.reg_read(ids[15]), address, width, value))
        assert model.write_override(address, width, value, pc=cpu.reg_read(ids[15]), sp=cpu.reg_read(ids[13]))
    cpu.hook_add(UC_HOOK_CODE, code)
    cpu.hook_add(UC_HOOK_MEM_WRITE, write, begin=0x50000000, end=0x50000FFF)
    cpu.hook_add(UC_HOOK_MEM_READ, lambda *a: device_reads.append(a[2]), begin=0x50000000, end=0xFFFFFFFF)
    for serial in range(8, 20):
        slot = serial % 4
        if serial in (12, 16):
            if serial == 16:
                # Explicit prior native result-consumption fixture, with no
                # device samples or result-input adapter enabled in this test.
                for address in (runtime.JOB + 0x18, 0x45868, 0x458AC, 0x458B0, runtime.JOB + 0x24):
                    cpu.mem_write(address, struct.pack('<I', 8))
            cpu.reg_write(ar.UC_ARM_REG_SP, 0x40005A00)
            cpu.reg_write(ar.UC_ARM_REG_LR, stop_pc | 1)
            cpu.reg_write(ar.UC_ARM_REG_CPSR, 0x33)
            cpu.emu_start(0x081834E9, 0, count=20000)
            assert cpu.reg_read(ids[15]) == stop_pc
        sp = model._sp
        cpu.mem_write(0xBB624, struct.pack('<I', serial + 1))
        cpu.mem_write(sp + 0x18, bytes(cpu.mem_read(0xBB628 + 12 * slot, 12)))
        for offset, value in ((0x28, runtime.ROW + 5 + slot), (0x2C, runtime.ROW + 1 + slot),
            (0x38, 0xBB5C4), (0x64, 0xBB5D4), (0x68, 0xBB5E4), (0x7C, 0x40003575)):
            cpu.mem_write(sp + offset, struct.pack('<I', value))
        cpu.mem_write(0x45A28, bytes((slot,))); cpu.mem_write(0x45A2A, bytes((slot,)))
        # Separate native BSI/BPI helpers have their own tests. This fragment
        # declares their fresh complete programming prefixes, not RF replies.
        bsi['passive_timed_slot_configuration']['control_write_count'] = 5 * (serial + 1)
        bpi['data_writes'] = 5 * (serial + 2)
        values = {0: 3, 1: 0x50000080 + 4 * slot, 2: 0x50000080,
            4: slot, 5: slot, 6: slot, 7: 0xBB544, 12: 0x080EDE11,
            13: sp, 14: 0x080EE047}
        for register, value in values.items(): cpu.reg_write(ids[register], value)
        cpu.reg_write(ar.UC_ARM_REG_CPSR, 0x33)
        cpu.emu_start(0x080EE047, 0x080EE050, count=10)
    assert filler_returns == [stop_pc] * 2
    assert writes == [(runtime.REQUEST_PC, runtime.COMMAND_SLOTS[i % 4], 2, 3) for i in range(12)]
    assert device_reads == [] and model.snapshot()['pending_request_count'] == 20
    assert model.snapshot()['requests'][:8] == original
    assert model.trace_snapshot()['latest_request']['native_job']['issued'] == 20
    assert bytes(cpu.mem_read(0x08000000, len(image))) == image
