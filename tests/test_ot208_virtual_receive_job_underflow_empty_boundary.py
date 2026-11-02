"""Native empty credit boundary retains a prior request; it creates no new one."""
import copy
import hashlib
import json
import os
from pathlib import Path
import struct

import pytest

from ot208 import virtual_receive_job_underflow as virtual
from phoneemu.errors import Trap
from tests.test_ot208_virtual_receive_job_underflow import base_context, context, prepare, issue


def restore_captured_policy(policy, capture):
    """Test-only restore of immutable exported host metadata, never guest RAM."""
    state = json.loads((Path(capture) / 'receive-job-host-state.json').read_text())
    expected = {'enabled', '_serial', '_stage', '_words', '_prefix_digest', '_triplet_request_digest',
        '_prefix_history_digest', '_early_request_digests', '_batch', '_triplet', '_last_job',
        '_latest', '_last_tick', '_first_tick'}
    assert set(state) == expected
    state['_early_request_digests'] = {int(key): value for key, value in state['_early_request_digests'].items()}
    for key in ('channels', 'gains', 'epoch'):
        state['_batch'][key] = tuple(state['_batch'][key])
    state['_triplet']['epoch'] = tuple(state['_triplet']['epoch'])
    for key, value in state.items():
        setattr(policy, key, value)


def prepare_empty(c, stage):
    # Explicit synthetic ordinary-state fixture for negative guard checks. The
    # external regression below restores the actual captured host and RAM state.
    prepare(c, 548, stage, captured_count=548)
    struct.pack_into('<11I', c['low'], virtual.JOB, *virtual.JOB_CALLBACKS, 548, 2740,
                     548, 547, 548, 0, 547, 0)
    struct.pack_into('<25I', c['low'], 0x45850, 0, 0, 0, 0, virtual.JOB,
                     548, 547, *([virtual.JOB] * 16), 547, 547)
    struct.pack_into('<2I', c['low'], 0xBB620, 548, 548)
    c['low'][0xBB5F2] = 0
    struct.pack_into('<HHII', c['low'], 0xBB544, 0, 0, 5000, 256)
    struct.pack_into('<H', c['low'], 0xBB57C, 0x3006)
    struct.pack_into('<2I', c['low'], 0xB9E3C, 836, 835)
    struct.pack_into('<2I', c['low'], 0xB9E54, 0x08183655, 3)
    struct.pack_into('<2I', c['low'], 0xB9E5C, 0, 0)
    events = c['timing']['timed_events']
    events['enabled'] = 0x3006
    events['dsp_interrupt_request'].update(enabled=False,
        event_counts=dict(asserted=138, withdrawn=138))


@pytest.fixture
def boundary(context):
    c = context
    for destination, source, size in virtual.EMPTY_COPIES:
        c['sram'][destination - 0x40000000:destination - 0x40000000 + size] = c['image'][source - 0x08000000:source - 0x08000000 + size]
    prepare_empty(c, 0)
    policy = c['policy']
    policy._completed_prefix()
    policy._serial, policy._stage, policy._words = 548, 0, 1629
    policy._batch = dict(number=137, channels=struct.unpack_from('<4H', c['low'], 0xBB5F4),
        gains=struct.unpack_from('<4h', c['low'], 0xBB600), epoch=(812, 813, 138))
    policy._last_job = dict(issued=548, consumed=543, issue_limit=548, result_producer=546)
    policy._last_tick, policy._first_tick = 130029450, 108428867
    return c


def test_empty_plateau_supplies_only_existing_deferred_triplet_without_new_timing_credit(boundary):
    c = boundary
    before = copy.deepcopy((c['requests'], c['initial'], c['deferred'], c['marker']))
    for stage in range(3):
        prepare_empty(c, stage)
        assert issue(c) == 0
    state = c['policy'].snapshot()
    assert state['issued_test_words'] == 1632 and state['next_logical_serial'] == 549
    assert state['latest_input']['empty_scheduling_boundary'] is True
    assert (c['requests'], c['initial'], c['deferred'], c['marker']) == before
    assert c['requests']['pending_request_count'] == 548
    assert c['timing']['timed_events']['dsp_interrupt_request']['event_counts'] == dict(asserted=138, withdrawn=138)
    assert struct.unpack_from('<2I', c['low'], 0x458AC) == (547, 547)  # provider did not publish a native record
    with pytest.raises(Trap):
        c['policy'].read_override(0x50000110, 2, pc=virtual.DEFERRED_PCS[0], sp=0x40005C38)


@pytest.mark.parametrize('failure', ['source_pending', 'credit_not_exhausted', 'result_not_consumed',
    'flags', 'batch_count', 'native_enable_word', 'fifo_depth', 'fifo_next', 'request_enabled',
    'new_request_count', 'skipped_frame', 'flag_reset_code', 'marker_code', 'disable_code'])
def test_empty_context_requires_exact_exhausted_job_reset_fifo_and_retained_epoch(boundary, failure):
    c = boundary
    if failure == 'source_pending': struct.pack_into('<I', c['low'], 0xBB620, 552)
    elif failure == 'credit_not_exhausted': struct.pack_into('<I', c['low'], virtual.JOB + 0x1C, 1096)
    elif failure == 'result_not_consumed':
        for address in (virtual.JOB + 0x18, 0x45868, 0x458B0): struct.pack_into('<I', c['low'], address, 546)
        struct.pack_into('<I', c['low'], virtual.JOB + 0x24, 546)
    elif failure == 'flags': struct.pack_into('<H', c['low'], 0xBB546, 2)
    elif failure == 'batch_count': c['low'][0xBB5F2] = 4
    elif failure == 'native_enable_word': struct.pack_into('<H', c['low'], 0xBB57C, 0x3007)
    elif failure == 'fifo_depth': struct.pack_into('<I', c['low'], 0xB9E3C, 838)
    elif failure == 'fifo_next': struct.pack_into('<2I', c['low'], 0xB9E5C, 0x08183581, 6)
    elif failure == 'request_enabled': c['timing']['timed_events']['dsp_interrupt_request']['enabled'] = True
    elif failure == 'new_request_count':
        c['timing']['timed_events']['dsp_interrupt_request']['event_counts'] = dict(asserted=139, withdrawn=139)
    elif failure == 'skipped_frame':
        c['timing']['last_instruction'] += 160000
        c['clock']['now'] += 160000
        c['timing']['timed_events']['total_qbits'] += 5000
        c['timing']['timed_events']['validation_count'] += 1
    else:
        address = dict(flag_reset_code=0x4000183E, marker_code=0x40003208, disable_code=0x400036EE)[failure]
        c['sram'][address - 0x40000000] ^= 1
    with pytest.raises(Trap):
        issue(c)
    assert c['policy'].snapshot()['issued_test_words'] == 1629


def test_synthetic_terminal_empty_rule_keeps_native_scheduling_retirement_distinct(boundary):
    c = boundary
    # This is a guard regression, not a claim of a captured terminal frame.
    policy = c['policy']
    policy._serial, policy._words = 2740, (2740 - 5) * 3
    policy._batch = dict(number=685, channels=(882, 883, 884, 885), gains=(144,) * 4, epoch=(1360, 1361, 686))
    prepare(c, 2740, 0, captured_count=2740)
    struct.pack_into('<11I', c['low'], virtual.JOB, *virtual.JOB_CALLBACKS, 548, 2740,
                     2740, 2739, 2740, 0, 547, 0)
    struct.pack_into('<25I', c['low'], 0x45850, 0, 0, 0, 0, 0,
                     2740, 2739, *([virtual.JOB] * 16), 2739, 2739)
    c['low'][0xBB5F2] = 0
    struct.pack_into('<HHII', c['low'], 0xBB544, 0, 0, 5000, 256)
    struct.pack_into('<H', c['low'], 0xBB57C, 0x3006)
    struct.pack_into('<2I', c['low'], 0xB9E3C, 836, 835)
    struct.pack_into('<2I', c['low'], 0xB9E54, 0x08183655, 3)
    struct.pack_into('<2I', c['low'], 0xB9E5C, 0, 0)
    events = c['timing']['timed_events']
    events['enabled'] = 0x3006
    events['dsp_interrupt_request'].update(enabled=False,
        event_counts=dict(asserted=686, withdrawn=686))
    assert issue(c) == 0
    assert c['policy'].snapshot()['latest_input']['empty_scheduling_boundary'] is True
    assert struct.unpack_from('<I', c['low'], virtual.JOB + 0x18)[0] == 2739


def test_external_native_first_credit_deferred_three_reads():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    capture = os.environ.get('OT208_RECEIVE_JOB_CREDIT_CHECKPOINT')
    if not path or not capture:
        pytest.skip('external unlocked firmware and first-credit receive checkpoint are not configured')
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
    for register, value in zip(ids, diagnostic['registers']['registers']): cpu.reg_write(register, value)
    requests = copy.deepcopy(diagnostic['dsp_runtime_request'])
    initial = copy.deepcopy(diagnostic['virtual_receive_underflow'])
    deferred = copy.deepcopy(diagnostic['virtual_deferred_receive_underflow'])
    marker, timing = copy.deepcopy(diagnostic['virtual_frame_marker']), copy.deepcopy(diagnostic['tdma_clock'])
    first_digest = hashlib.sha256(json.dumps(requests['requests'][:4], sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    queries, clock = [], {'now': diagnostic['device_clock_ticks'] - 1}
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
    restore_captured_policy(policy, root)
    before_filter = bytes(cpu.mem_read(0xBAA2C + 2 * 671, 2))
    assert struct.unpack('<h', before_filter) == (-608,)
    reads = []
    def code(cpu, pc, width, user):
        if pc == 0x400018D0: cpu.emu_stop()
        else: clock['now'] += 1
    def read(cpu, access, address, width, value, user):
        pc, sp = cpu.reg_read(ids[15]), cpu.reg_read(ids[13])
        result = policy.read_override(address, width, pc=pc, sp=sp)
        assert result == 0
        reads.append((address, pc, width))
        cpu.mem_write(address, result.to_bytes(width, 'little'))
    cpu.hook_add(UC_HOOK_CODE, code)
    cpu.hook_add(UC_HOOK_MEM_READ, read, begin=0x50000000, end=0x50000FFF)
    cpu.emu_start(0x0818365F, 0, count=10000)
    assert cpu.reg_read(ids[15]) == 0x400018D0
    assert reads == [(address, pc, 2) for address, pc, _ in virtual.DEFERRED_READS]
    assert queries == [548] * 3 and policy.snapshot()['issued_test_words'] == 1632
    assert bytes(cpu.mem_read(0x458AC, 8)) == struct.pack('<2I', 548, 547)
    assert bytes(cpu.mem_read(0x458C6, 6)) == struct.pack('<3H', 0, 0, 2)
    assert struct.unpack('<h', cpu.mem_read(0xBAA2C + 2 * 671, 2)) == (-885,)
    assert requests == diagnostic['dsp_runtime_request'] and requests['pending_request_count'] == 548
    assert timing['timed_events']['dsp_interrupt_request']['event_counts'] == dict(asserted=138, withdrawn=138)
    assert timing['timed_events']['dsp_interrupt_request']['enabled'] is False
    assert bytes(cpu.mem_read(0x08000000, len(image))) == image
