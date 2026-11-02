"""Explicit whole-job input stays disabled and follows actual MCU/native state."""
import copy
import hashlib
import json
import os
from pathlib import Path
import struct

import pytest

from ot208 import virtual_receive_job_underflow as virtual
from phoneemu.errors import Trap
from tests.test_ot208_virtual_deferred_receive_underflow import context as base_context


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


@pytest.fixture
def context(base_context, monkeypatch):
    c = base_context
    for band in (2, 3):
        for row in (0, 1):
            struct.pack_into('<3I', c['image'], 0x236F20 + 0x18 * (band - 2) + 12 * row,
                0, 0x1005 if row else 5, (140 if band == 2 else 148) + 160 * row)
    image_hash = hashlib.sha256(c['image']).hexdigest()
    monkeypatch.setattr(virtual, 'UNLOCKED_IMAGE_SHA256', image_hash)
    for owner in ('requests', 'initial', 'marker'):
        c[owner]['firmware_sha256'] = image_hash
    c['queries'] = []
    records = c['requests']['requests']
    for request in records:
        request['native_frame_sha256'] = hashlib.sha256(bytes([request['sequence']])).hexdigest()
        request['bsi_data_words'] = {0x80220068 + 0x10 * request['slot']: gain_code_for(request['sequence'])}
    for serial in range(9, 2741):
        slot, batch = (serial - 1) % 4, (serial - 1) // 4 + 1
        records.append(dict(sequence=serial, logical_serial=serial, batch=batch, slot=slot,
            queue_ring_index=slot, address=0x5000008A + 4 * slot, width=2, command=3,
            pc=0x080EE04E, queue_producer=4 * batch, queue_consumer=serial,
            queue_record_address=0xBB628 + 12 * slot,
            queue_record_sha256=hashlib.sha256(str(serial).encode()).hexdigest(),
            native_frame_sha256=hashlib.sha256(str(-serial).encode()).hexdigest(),
            bsi_data_words={0x80220068 + 0x10 * slot: gain_code_for(serial)},
            native_job=dict(address=virtual.JOB, issued=4 * batch,
                pending_job_producer=4 * batch, consumed=max(0, serial - 2))))
    c['requests'].update(job_batches_enabled=True, native_request_limit=2740,
        identified_job=dict(address=virtual.JOB, wrap=548, target=2740, callbacks=list(virtual.JOB_CALLBACKS)))
    c['initial']['pending_request_digest'] = digest(records[:4])
    c['deferred'] = dict(enabled=True, firmware_sha256=virtual.UNLOCKED_IMAGE_SHA256,
        issued_test_words=3, source_request_sequence=4, source_batch=1, source_slot=3,
        sequence_pending=False, last_device_tick=108428597, pending_request_digest=digest(records[:8]))
    c['args'] = dict(memory_read=c['args']['memory_read'], registers=c['regs'].__getitem__,
        initial_policy_snapshot=lambda: c['initial'], deferred_policy_snapshot=lambda: c['deferred'],
        marker_snapshot=lambda: c['marker'], timing_snapshot=lambda: c['timing'],
        device_clock=lambda: c['clock']['now'])
    def query(serial):
        c['queries'].append(serial)
        state = {k: copy.deepcopy(v) for k, v in c['requests'].items() if k != 'requests'}
        state.update(record_count=state['request_count'], requested_logical_serial=serial,
            first_four_request_digest=digest(records[:4]),
            request=copy.deepcopy(records[serial - 1]) if serial <= state['request_count'] else None)
        return state
    c['args']['request_query'] = query
    c['policy'] = virtual.VirtualReceiveJobUnderflowInputs(c['image'], enabled=True, **c['args'])
    c['low'][0xBB5F2] = 4
    c['low'][0x6ACC4:0x6AD00] = b''.join(struct.pack('<3I', *row) for row in virtual.CHANNEL_ROWS)
    for band in (2, 3):
        # Synthetic, deliberately regular correction rows exercise bounded
        # decoding without embedding the supplied calibration-table contents.
        for index in range(13):
            struct.pack_into('<hbB', c['low'], 0x4065C + 0x34 * band + 4 * index,
                (index + 1) * 100 if index < 12 else -1, 16 if band == 2 else 8, 0)
    struct.pack_into('<2I', c['low'], 0x6AE5C, virtual.JOB, 0x1583D0)
    struct.pack_into('<2I', c['low'], 0xB9F20, 0x0819A761, 0x080EF275)
    c['low'][0x458B4:0x458CC] = struct.pack('<3H', 0, 0, 2) * 4
    struct.pack_into('<4h', c['low'], 0xBAA2C, *([-887] * 4))
    prepare(c, 5, 0)
    return c


def gains_for(batch):
    # Synthetic ordinary-MCU values deliberately vary across batch/pass. This
    # fixture checks correlation and must not claim a recovered gain algorithm.
    return (24 * (13 - ((batch - 1) // 137) % 3) - 144,) * 4


def gain_code_for(serial):
    batch = (serial - 1) // 4 + 1
    return 5 | ((13 - ((batch - 1) // 137) % 3) << 7)


def prepare(c, serial, stage, *, pause_frames=0, captured_count=None):
    batch, slot = (serial - 1) // 4 + 1, (serial - 1) % 4
    count = captured_count if captured_count is not None else min(2740, 4 * (batch + (slot == 3)))
    result = serial - 1
    consumed = result if slot == 3 else 4 * (batch - 1) - 1
    issued = min(2740, count + 4)
    limit = min(2740, 548 * ((issued + 547) // 548))
    c['requests'].update(request_count=count, pending_request_count=count,
        captured_batch_count=count // 4, complete_mcu_output_batches=count // 4)
    struct.pack_into('<11I', c['low'], virtual.JOB, *virtual.JOB_CALLBACKS, 548, 2740,
        issued, consumed, limit, issued % 548, consumed % 548, 0)
    struct.pack_into('<25I', c['low'], 0x45850, 0, 0, 0, 0,
        0 if issued == 2740 else virtual.JOB, issued, consumed, *([virtual.JOB] * 16), result, consumed)
    channels = tuple(virtual.channel_for(count - 3 + index) for index in range(4))
    struct.pack_into('<4H', c['low'], 0xBB5F4, *channels)
    struct.pack_into('<4h', c['low'], 0xBB600, *gains_for(count // 4))
    struct.pack_into('<Hh', c['low'], 0xBB61C, virtual.channel_for(4 * batch), gains_for(batch)[3])
    struct.pack_into('<2I', c['low'], 0xBB620, min(2740, count + 4), count)
    first_sp = 0x40005C38 if slot == 3 else 0x40005C1C
    sp = first_sp - (0x14 if slot == 3 and stage else 0)
    if slot < 3:
        for offset, value in ((0x14, 0xB9F28), (0x18, 0xB9EE8), (0x2C, 0x400018D1)):
            struct.pack_into('<I', c['sram'], first_sp - 0x40000000 + offset, value)
    else:
        struct.pack_into('<I', c['sram'], first_sp - 0x40000000 + 0x10, 0x400018D1)
    pc = (virtual.IMMEDIATE_PCS if slot < 3 else virtual.DEFERRED_PCS)[stage]
    # R8/R9/R11 and unrelated scratch/saved values may belong to another
    # interrupted task. They do not participate in these native data operands.
    c['regs'].update({n: 0x12345678 + serial + n for n in range(16)})
    c['regs'].update({0: 0x500000A0 + 32 * slot, 1: 0xBB544 if slot < 3 else 0x60 if stage == 0 else 0,
        2: (0x500000A0 if stage == 0 else 0) if slot < 3 else 0x123 if stage == 0 else 1,
        3: virtual.READ_OFFSETS[stage], 13: sp, 15: pc})
    if slot < 3:
        c['regs'].update({4: slot, 5: 3})
        if stage == 2:
            c['regs'][6] = 0
    elif stage == 2:
        c['regs'][5] = 0
    consumer = 0x120 + 4 * (batch - 1) if slot < 3 else 0x120 + 4 * batch - 1
    struct.pack_into('<2I', c['low'], 0xB9E3C, consumer + 3, consumer)
    rows = ((0x08183581, 6), (0x08197419, 0), (0, 0), (0x08183655, 3)) if slot < 3 else (
        (0x08183655, 3), (0x08183581, 6), (0x08197419, 0), (0, 0))
    for offset, row in enumerate(rows, -1):
        struct.pack_into('<2I', c['low'], 0xB9E44 + 8 * ((consumer + offset) % 16), *row)
    frame = 675 + batch + (slot == 3) + pause_frames
    counter = 3393 if slot == 3 else 3402
    tick = frame * 160000 + 32 * counter + stage + (slot * 20 if slot < 3 else 0)
    total = tick // 32
    c['clock']['now'] = tick
    c['timing'].update(counter=total % 5000, last_instruction=tick)
    events = c['timing']['timed_events']
    events.update(validation_count=frame + 1, total_qbits=total)
    events['dsp_interrupt_request']['event_counts'] = dict(
        asserted=batch + 1 + (slot == 3) + pause_frames,
        withdrawn=batch + 1 + (slot == 3) + pause_frames)
    c['marker'].update(issued_test_inputs=batch + (slot == 3),
                       consumed_observed_requests=batch + (slot == 3))


def issue(c, **changes):
    serial, stage = c['policy']._serial, c['policy']._stage
    slot = (serial - 1) % 4
    args = dict(address=0x500000A0 + 32 * slot + virtual.READ_OFFSETS[stage], width=2,
        pc=(virtual.IMMEDIATE_PCS if slot < 3 else virtual.DEFERRED_PCS)[stage], sp=c['regs'][13])
    args.update(changes)
    return c['policy'].read_override(**args)


def native_result_fixture(c, serial):
    # Independent synthetic completed native record for component admission
    # checks. The external test below executes the real callbacks instead.
    struct.pack_into('<3H', c['low'], 0x458B4 + 6 * ((serial - 1) % 4), 0, 0, 2)


def test_default_off_does_not_read_memory_or_query_history(context):
    c = context
    c['policy'] = virtual.VirtualReceiveJobUnderflowInputs(c['image'], **c['args'])
    assert issue(c) is None and not c['queries'] and not c['reads']
    assert c['policy'].snapshot()['issued_test_words'] == 0


@pytest.mark.parametrize('initial,deferred', [(0, 0), (9, 0), (9, 2)])
def test_early_finite_provider_phases_delegate_without_claiming_new_input(context, initial, deferred):
    context['initial']['issued_test_words'], context['deferred']['issued_test_words'] = initial, deferred
    assert issue(context) is None and not context['queries'] and not context['reads']


def test_all_identified_job_results_follow_native_progress_with_bounded_queries(context):
    c = context
    original = copy.deepcopy((c['initial'], c['deferred']))
    # Synthetic native scheduling exercises every channel-table boundary, all
    # five548-result passes, callback-ring wraps and terminal scheduling unlink.
    for serial in range(5, 2741):
        for stage in range(3):
            prepare(c, serial, stage)
            assert issue(c) == 0
        native_result_fixture(c, serial)
    state = c['policy'].snapshot()
    assert state['issued_test_words'] == 8208 and state['published_triplets'] == 2736
    assert state['next_logical_serial'] == 2741 and not state['sequence_pending']
    assert (c['initial'], c['deferred']) == original
    assert len(c['queries']) == 8208 + 8
    assert c['requests']['pending_request_count'] == 2740
    with pytest.raises(Trap, match='limit is exhausted'):
        c['policy'].read_override(0x500000B0, 2, pc=virtual.IMMEDIATE_PCS[0], sp=0x40005C1C)


def test_callback_must_really_publish_the_previous_record_before_next_input(context):
    c = context
    for stage in range(3):
        prepare(c, 5, stage)
        assert issue(c) == 0
    prepare(c, 6, 0)
    c['low'][0x458B4:0x458BA] = b'\xFF' * 6
    with pytest.raises(Trap, match='preceding native callback'):
        issue(c)


def test_captured_native_producer_cannot_be_replayed_or_skipped(context):
    c = context
    assert issue(c) == 0
    with pytest.raises(Trap):
        issue(c, pc=virtual.IMMEDIATE_PCS[0], address=0x500000B0)
    for stage in (1, 2):
        prepare(c, 5, stage)
        assert issue(c) == 0
    prepare(c, 6, 0)
    struct.pack_into('<I', c['low'], 0x458AC, 4)
    with pytest.raises(Trap, match='next bounded request'):
        issue(c)


def test_later_deferred_uses_saved_older_gain_not_new_immediate_array(context):
    c = context
    for serial in (5, 6, 7):
        for stage in range(3):
            prepare(c, serial, stage)
            assert issue(c) == 0
        native_result_fixture(c, serial)
    prepare(c, 8, 0)
    struct.pack_into('<4h', c['low'], 0xBB600, 80, 81, 82, 83)
    assert issue(c) == 0
    prepare(c, 8, 1)
    struct.pack_into('<Hh', c['low'], 0xBB61C, 11, 83)
    with pytest.raises(Trap, match='saved earlier logical request batch'):
        issue(c)


def test_timing_credit_pauses_allow_fresh_real_request_epochs(context):
    c = context
    for serial in (5, 6, 7, 8, 9):
        pause = 7 if serial >= 8 else 0
        for stage in range(3):
            prepare(c, serial, stage, pause_frames=pause)
            assert issue(c) == 0
        native_result_fixture(c, serial)
    assert c['policy'].snapshot()['published_triplets'] == 5


@pytest.mark.parametrize('count,accepted', [(8, True), (16, False)])
def test_deferred_capture_lag_is_same_or_one_following_batch_only(context, count, accepted):
    c = context
    for serial in (5, 6, 7):
        for stage in range(3):
            prepare(c, serial, stage)
            assert issue(c) == 0
        native_result_fixture(c, serial)
    for stage in range(3):
        prepare(c, 8, stage, captured_count=count, pause_frames=4)
        if accepted:
            assert issue(c) == 0
        else:
            with pytest.raises(Trap, match='saved earlier logical request batch'):
                issue(c)
            break


@pytest.mark.parametrize('changes', [dict(width=1), dict(width=4), dict(width=True),
    dict(address=0x500000B6), dict(pc=virtual.DEFERRED_PCS[0]), dict(sp=0x40005C1E)])
def test_wrong_width_order_slot_or_frame_stops_before_input(context, changes):
    with pytest.raises(Trap):
        issue(context, **changes)
    assert context['policy'].snapshot()['issued_test_words'] == 0


@pytest.mark.parametrize('register', [0, 1, 2, 3, 4, 5, 13, 15])
def test_required_native_operands_are_checked(context, register):
    context['regs'][register] ^= 1
    with pytest.raises(Trap):
        issue(context)


def test_unrelated_interrupted_task_registers_are_not_misidentified_as_operands(context):
    for register in (7, 8, 9, 10, 11, 12, 14):
        context['regs'][register] = register
    assert issue(context) == 0


@pytest.mark.parametrize('address', [0x444CC, 0x444E0, 0x444E4, 0x444E8, 0x444EC,
    0x45850, 0x45860, 0x45864, 0x45868, 0x458AC, 0x458B0, 0x458B4,
    0xBB5F2, 0xBB5F4, 0xBB5FC, 0xBB600, 0xBB61C, 0xBB620, 0xBB624, 0xB9E3C, 0xB9E40, 0x6AE5C,
    0x6ACC4, 0xB9F20, 0xB9F24, 0xB9F3C])
def test_native_job_channel_callback_fifo_and_prefix_cannot_be_substituted(context, address):
    context['low'][address] ^= 1
    with pytest.raises(Trap):
        issue(context)


@pytest.mark.parametrize('code', [0, 5, 0xFFFF, 0x1005 | (9 << 7), 0x45 | (13 << 7)])
def test_only_native_gain_code_rows_and_ranges_are_decoded(context, code):
    c = context
    c['requests']['requests'][4]['bsi_data_words'][0x80220068] = code
    c['deferred']['pending_request_digest'] = digest(c['requests']['requests'][:8])
    with pytest.raises(Trap, match='gain code'):
        issue(c)


@pytest.mark.parametrize('index,limit', [(0, -1), (3, 100), (12, 2000)])
def test_gain_correction_scan_is_bounded_to_its_complete_table(context, index, limit):
    struct.pack_into('<h', context['low'], 0x4065C + 0x34 * 2 + 4 * index, limit)
    with pytest.raises(Trap, match='gain-correction table'):
        issue(context)


def test_even_unused_correction_padding_cannot_change_mid_triplet(context):
    assert issue(context) == 0
    prepare(context, 5, 1)
    context['low'][0x4065C + 0x34 * 2 + 3] ^= 1
    with pytest.raises(Trap, match='provenance changed'):
        issue(context)


@pytest.mark.parametrize('failure', ['request', 'count', 'pending', 'capability', 'job', 'first_digest',
    'history', 'code', 'copied', 'timing', 'active_pulse', 'marker', 'clock', 'new_epoch'])
def test_provenance_failure_keeps_output_diagnostic(context, failure):
    c = context
    if failure == 'request': c['requests']['requests'][4]['command'] = 7
    elif failure == 'count': c['requests']['request_count'] = 4
    elif failure == 'pending': c['requests']['pending_request_count'] = 7
    elif failure == 'capability': c['requests']['job_batches_enabled'] = False
    elif failure == 'job': c['requests']['identified_job']['target'] = 2741
    elif failure == 'first_digest': c['initial']['pending_request_digest'] = 'stale'
    elif failure == 'history': c['deferred']['pending_request_digest'] = 'stale'
    elif failure == 'code': c['image'][0x183580] ^= 1
    elif failure == 'copied': c['sram'][0x230C] ^= 1
    elif failure == 'timing': c['timing']['timed_events']['dsp_interrupt_request']['event_counts']['withdrawn'] -= 1
    elif failure == 'active_pulse': c['timing']['timed_events']['dsp_interrupt_request']['asserted'] = True
    elif failure == 'marker': c['marker']['consumed_observed_requests'] = 1
    elif failure == 'clock': c['clock']['now'] += 1
    else:
        assert issue(c) == 0
        prepare(c, 5, 1, pause_frames=1)
    with pytest.raises(Trap):
        issue(c)


def test_unknown_ports_other_consumers_and_writes_delegate(context):
    assert issue(context, address=0x50000178) is None
    assert issue(context, pc=0x080ED3DA) is None
    assert not context['policy'].write_override(0x5000008A, 2, 3, pc=0x080EE04E)
    assert context['reads'] == context['queries'] == []


@pytest.mark.parametrize('change', [dict(enabled=1), dict(request_query=None),
    dict(initial_policy_snapshot=None), dict(deferred_policy_snapshot=None), dict(device_clock=1)])
def test_invalid_constructor_contract_is_rejected(context, change):
    with pytest.raises(ValueError):
        virtual.VirtualReceiveJobUnderflowInputs(context['image'], **(context['args'] | change))


def test_external_unchanged_native_second_immediate_batch():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    capture = os.environ.get('OT208_RECEIVE_JOB_CHECKPOINT')
    if not path or not capture:
        pytest.skip('external unlocked firmware and receive-job checkpoint are not configured')
    from ot208.variant import load_unlocked
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE, UC_HOOK_MEM_READ, arm_const as arm
    image = load_unlocked(path)[0].data
    root = Path(capture)
    diagnostic = json.loads((root / 'diagnostic.json').read_text())
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for address, size in ((0, 0x100000), (0x08000000, 0x400000), (0x40000000, 0xA000), (0x50000000, 0x1000)):
        cpu.mem_map(address, size)
    cpu.mem_write(0x08000000, image)
    cpu.mem_write(0, (root / 'low-ram.bin').read_bytes())
    cpu.mem_write(0x40000000, (root / 'sram.bin').read_bytes())
    ids = [getattr(arm, f'UC_ARM_REG_R{n}') for n in range(13)] + [arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC]
    cpu.reg_write(arm.UC_ARM_REG_CPSR, diagnostic['registers']['cpsr'])
    for register, value in zip(ids, diagnostic['registers']['registers']):
        cpu.reg_write(register, value)
    requests = copy.deepcopy(diagnostic['dsp_runtime_request'])
    initial = copy.deepcopy(diagnostic['virtual_receive_underflow'])
    deferred = copy.deepcopy(diagnostic['virtual_deferred_receive_underflow'])
    marker = copy.deepcopy(diagnostic['virtual_frame_marker'])
    timing = copy.deepcopy(diagnostic['tdma_clock'])
    clock, queries = {'now': diagnostic['device_clock_ticks'] - 1}, []
    first_digest = digest(requests['requests'][:4])
    def query(serial):
        queries.append(serial)
        result = {key: copy.deepcopy(value) for key, value in requests.items() if key != 'requests'}
        result.update(record_count=len(requests['requests']), requested_logical_serial=serial,
            first_four_request_digest=first_digest, request=copy.deepcopy(requests['requests'][serial - 1]))
        return result
    def timing_snapshot():
        timing['last_instruction'] = clock['now']
        timing['counter'] = (clock['now'] // 32) % 5000
        timing['timed_events']['total_qbits'] = clock['now'] // 32
        return timing
    policy = virtual.VirtualReceiveJobUnderflowInputs(image, memory_read=cpu.mem_read,
        registers=lambda n: cpu.reg_read(ids[n]), request_query=query,
        initial_policy_snapshot=lambda: initial, deferred_policy_snapshot=lambda: deferred,
        marker_snapshot=lambda: marker, timing_snapshot=timing_snapshot,
        device_clock=lambda: clock['now'], enabled=True)
    reads = []
    def code(cpu, pc, width, user):
        if pc == 0x400018D0:
            cpu.emu_stop()
        else:
            clock['now'] += 1
    def read(cpu, access, address, width, value, user):
        pc, sp = cpu.reg_read(ids[15]), cpu.reg_read(ids[13])
        result = policy.read_override(address, width, pc=pc, sp=sp)
        assert result == 0
        reads.append((address, pc, width))
        cpu.mem_write(address, result.to_bytes(width, 'little'))
    cpu.hook_add(UC_HOOK_CODE, code)
    cpu.hook_add(UC_HOOK_MEM_READ, read, begin=0x50000000, end=0x50000FFF)
    cpu.emu_start(0x081835CF, 0, count=10000)
    assert cpu.reg_read(ids[15]) == 0x400018D0
    assert reads == [(0x500000A0 + 32 * slot + offset, pc, 2)
        for slot in range(3) for offset, pc in zip(virtual.READ_OFFSETS, virtual.IMMEDIATE_PCS)]
    assert len(queries) == 8 + 9 and policy.snapshot()['issued_test_words'] == 9
    assert bytes(cpu.mem_read(0x458AC, 8)) == struct.pack('<2I', 7, 3)
    assert bytes(cpu.mem_read(0x458B4, 24)) == struct.pack('<3H', 0, 0, 2) * 4
    assert struct.unpack('<8h', cpu.mem_read(0xBAA2C, 16)) == (-887,) * 7 + (-608,)
    assert requests == diagnostic['dsp_runtime_request'] and requests['pending_request_count'] == 8
    assert initial == diagnostic['virtual_receive_underflow'] and deferred == diagnostic['virtual_deferred_receive_underflow']
    assert bytes(cpu.mem_read(0x08000000, len(image))) == image


def test_external_gain_decoder_matches_all_2740_independent_native_cases():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    artifact = os.environ.get('OT208_RECEIVE_JOB_CHARACTERIZATION')
    if not path or not artifact:
        pytest.skip('external unlocked firmware and independent receive-job numerical characterization are not configured')
    from ot208.variant import load_unlocked
    image = load_unlocked(path)[0].data
    report = json.loads(Path(artifact).read_text())
    assert report['firmware_sha256'] == virtual.UNLOCKED_IMAGE_SHA256
    assert len(report['iterations']) == 2740 and report['rom_unchanged'] is True
    assert report['unexpected_device_accesses'] == []
    low = (Path(report['source_capture']) / 'low-ram.bin').read_bytes()
    def read(address, size):
        if 0 <= address < address + size <= len(low):
            return low[address:address + size]
        if 0x08000000 <= address < address + size <= 0x08400000:
            return image[address - 0x08000000:address - 0x08000000 + size]
        raise AssertionError('numeric decoder read outside its ordinary native data')
    policy = virtual.VirtualReceiveJobUnderflowInputs(image, memory_read=read, registers=lambda n: 0,
        request_query=lambda n: {}, initial_policy_snapshot=lambda: {}, deferred_policy_snapshot=lambda: {},
        marker_snapshot=lambda: {}, timing_snapshot=lambda: {})
    for serial, record in enumerate(report['iterations'], 1):
        policy._serial = serial
        assert record['serial'] == serial and record['channel'] == virtual.channel_for(serial)
        assert policy._gain_proof(record['gain_code'])[0] == record['gain']
        assert record['power_category'] == 2
    assert policy.snapshot()['issued_test_words'] == 0  # comparison publishes no input
