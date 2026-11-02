"""One omitted CPU callback is accounted for without rebasing marker counters."""
import copy
import hashlib
import json
import os
from pathlib import Path
import struct

import pytest

from ot208 import virtual_receive_job_underflow as virtual
from phoneemu.errors import Trap
from tests.test_ot208_virtual_receive_job_underflow import base_context, context, prepare, issue, native_result_fixture
from tests.test_ot208_virtual_receive_job_audio_state import active_context, audio_active
from tests.test_ot208_virtual_receive_job_underflow_empty_boundary import restore_captured_policy


def marker(c, *, count=3, serial=8, owner=1000, barrier=900, superseded=4):
    c['marker'].update(issued_test_inputs=count, consumed_observed_requests=count,
        observed_native_requests=serial, superseded_unconsumed_requests=superseded,
        accepted_write_barrier=barrier, pending_request_eligible=True,
        pending_request=dict(serial=serial, owner_write_count=owner, producer_sp=0x40005C5C, consumed=False))


@pytest.fixture
def normal_context(active_context):
    c = active_context
    for serial in (8, 9, 10, 11):
        for stage in range(3):
            prepare(c, serial, stage)
            audio_active(c)
            assert issue(c) == 0
        native_result_fixture(c, serial)
    prepare(c, 12, 0)
    audio_active(c, omitted=False)
    marker(c)
    return c


def test_current_marker_observation_binds_to_actual_completed_omission_without_a_fictional_cache(normal_context):
    c = normal_context
    assert c['policy']._triplet.get('audio_marker_history') is None
    before_marker, before_requests = copy.deepcopy(c['marker']), copy.deepcopy(c['requests'])
    assert issue(c) == 0
    state = c['policy'].snapshot()
    proof = state['audio_marker_accounting']
    assert proof['anchor']['verified_omission_count'] == 1
    assert proof['anchor']['completed_omitted_serial'] == 11
    assert proof['anchor']['first_normal_serial'] == 12
    assert proof['anchor']['first_observed_marker_count'] == 3
    assert proof['marker_count'] == 3 and proof['request_serial'] == 8
    assert state['latest_input']['single_audio_marker_omission_accounted']
    assert c['marker'] == before_marker and c['requests'] == before_requests
    proof['anchor']['verified_omission_count'] = 9
    assert c['policy'].snapshot()['audio_marker_accounting']['anchor']['verified_omission_count'] == 1


@pytest.mark.parametrize('failure', ['no_omission', 'no_active_state', 'wrong_serial', 'wrong_slot',
    'wrong_stage', 'wrong_latest_mode', 'wrong_last_tick', 'wrong_epoch', 'two_missing', 'missing_token',
    'consumed_token', 'wrong_pending_serial', 'not_eligible', 'old_barrier', 'unpaired_counts'])
def test_anchor_requires_actual_prior_omission_and_a_fresh_current_pending_marker(normal_context, failure):
    c = normal_context
    if failure == 'no_omission': c['policy']._triplet['audio_marker_omitted'] = False
    elif failure == 'no_active_state': c['policy']._triplet['coexisting_active_audio_state'] = False
    elif failure == 'wrong_serial': c['policy']._latest['logical_serial'] -= 1
    elif failure == 'wrong_slot': c['policy']._latest['slot'] = 1
    elif failure == 'wrong_stage': c['policy']._latest['stage'] = 1
    elif failure == 'wrong_latest_mode': c['policy']._latest['native_marker_omitted_in_transition'] = False
    elif failure == 'wrong_last_tick': c['policy']._latest['device_tick'] -= 1
    elif failure == 'wrong_epoch': c['policy']._triplet['epoch'] = tuple(value - 1 for value in c['policy']._triplet['epoch'])
    elif failure == 'two_missing': marker(c, count=2, serial=7)
    elif failure == 'missing_token': c['marker']['pending_request'] = None
    elif failure == 'consumed_token': c['marker']['pending_request']['consumed'] = True
    elif failure == 'wrong_pending_serial': c['marker']['pending_request']['serial'] -= 1
    elif failure == 'not_eligible': c['marker']['pending_request_eligible'] = False
    elif failure == 'old_barrier': c['marker']['pending_request']['owner_write_count'] = 900
    else: c['marker']['observed_native_requests'] += 1
    before = copy.deepcopy((c['policy']._triplet, c['policy'].snapshot(), c['marker']))
    with pytest.raises(Trap): issue(c)
    assert (c['policy']._triplet, c['policy'].snapshot(), c['marker']) == before


@pytest.mark.parametrize('failure', ['count', 'request', 'barrier', 'owner', 'superseded'])
def test_one_callback_epoch_requires_the_identical_actual_marker_history(normal_context, failure):
    c = normal_context
    assert issue(c) == 0
    prepare(c, 12, 1)
    audio_active(c, omitted=False)
    marker(c)
    if failure == 'count': marker(c, count=4, serial=9)
    elif failure == 'request': marker(c, serial=9, superseded=5)
    elif failure == 'barrier': c['marker']['accepted_write_barrier'] += 1
    elif failure == 'owner': c['marker']['pending_request']['owner_write_count'] += 1
    else: marker(c, serial=9, superseded=5)
    before = copy.deepcopy(c['policy']._triplet)
    with pytest.raises(Trap): issue(c)
    assert c['policy']._triplet == before


def complete_normal_epoch(c):
    for serial in (12, 13, 14, 15):
        for stage in range(3):
            if serial == 12 and stage == 0 and c['policy']._stage == 1:
                continue
            prepare(c, serial, stage)
            audio_active(c, omitted=False)
            marker(c)
            assert issue(c) == 0
        native_result_fixture(c, serial)


def test_later_epoch_requires_real_marker_consumption_and_a_fresh_pending_request(normal_context):
    c = normal_context
    complete_normal_epoch(c)
    prepare(c, 16, 0)
    audio_active(c, omitted=False)
    marker(c, count=4, serial=9, owner=1100, barrier=1000)
    assert issue(c) == 0
    state = c['policy'].snapshot()['audio_marker_accounting']
    assert state['marker_count'] == 4 and state['request_serial'] == 9
    assert state['anchor']['first_observed_marker_count'] == 3


@pytest.mark.parametrize('failure', ['not_consumed', 'old_token', 'no_barrier', 'new_omission',
    'two_tokens', 'counter_only', 'token_only', 'corrupt_anchor'])
def test_later_epoch_cannot_reuse_an_old_marker_or_accumulate_further_omissions(normal_context, failure):
    c = normal_context
    complete_normal_epoch(c)
    prepare(c, 16, 0)
    audio_active(c, omitted=False)
    marker(c, count=4, serial=9, owner=1100, barrier=1000)
    if failure == 'not_consumed': marker(c, count=3, serial=8, owner=1100, barrier=1000)
    elif failure == 'old_token': marker(c, count=4, serial=8, owner=1100, barrier=1000, superseded=3)
    elif failure == 'no_barrier': c['marker']['accepted_write_barrier'] = 999
    elif failure == 'new_omission': marker(c, count=3, serial=9, owner=1100, barrier=1000, superseded=5)
    elif failure == 'two_tokens': marker(c, count=4, serial=10, owner=1100, barrier=1000, superseded=5)
    elif failure == 'counter_only': marker(c, count=4, serial=9, owner=1000, barrier=900)
    elif failure == 'token_only': marker(c, count=3, serial=9, owner=1100, barrier=1000, superseded=5)
    else: c['policy']._triplet['audio_marker_history']['anchor']['verified_omission_count'] = 2
    before = copy.deepcopy(c['policy']._triplet)
    with pytest.raises(Trap): issue(c)
    assert c['policy']._triplet == before


def test_other_contexts_do_not_receive_a_blanket_minus_one_marker_floor(context):
    prepare(context, 5, 0)
    context['marker'].update(issued_test_inputs=1, consumed_observed_requests=1)
    with pytest.raises(Trap): issue(context)
    assert context['policy'].snapshot()['issued_test_words'] == 0


@pytest.mark.parametrize('word_count', [3, 12])
def test_external_native2220_and_following_immediate_reads_preserve_actual_marker_history(word_count):
    path, capture = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_RECEIVE_JOB_AUDIO_MARKER_CHECKPOINT')
    if not path or not capture:
        pytest.skip('external unlocked image and complete audio-marker2220 checkpoint are not configured')
    from ot208.variant import load_unlocked
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE, UC_HOOK_MEM_READ, arm_const as arm
    image, root = load_unlocked(path)[0].data, Path(capture)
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
    initial, deferred = copy.deepcopy(diagnostic['virtual_receive_underflow']), copy.deepcopy(diagnostic['virtual_deferred_receive_underflow'])
    current_marker, timing = copy.deepcopy(diagnostic['virtual_frame_marker']), copy.deepcopy(diagnostic['tdma_clock'])
    afe, notification = copy.deepcopy(diagnostic['afe_pending_audio_start']), copy.deepcopy(diagnostic['vbi_pending_audio_notification'])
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
        marker_snapshot=lambda: current_marker, timing_snapshot=timing_snapshot,
        device_clock=lambda: clock['now'], enabled=True,
        afe_start_snapshot=lambda: afe, vbi_notification_snapshot=lambda: notification)
    restore_captured_policy(policy, root)
    assert policy.snapshot()['issued_test_words'] == 6645 and policy.snapshot()['next_logical_serial'] == 2220
    assert policy._triplet.get('audio_marker_history') is None
    assert current_marker['issued_test_inputs'] == current_marker['consumed_observed_requests'] == 555
    assert current_marker['pending_request']['serial'] == 854
    before_audio = bytes(cpu.mem_read(0x45BAC, 24)), bytes(cpu.mem_read(0xBB544, 12))
    before_filters = [bytes(cpu.mem_read(0xBAA2C + 2 * channel, 2)) for channel in range(27, 31)]
    reads = []
    def code(cpu, pc, width, user):
        if pc == 0x400018D0 and policy.snapshot()['issued_test_words'] == 6645 + word_count: cpu.emu_stop()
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
    expected = [(address, pc, 2) for address, pc, _ in virtual.DEFERRED_READS]
    if word_count == 12:
        expected += [(0x500000A0 + 32 * slot + offset, pc, 2)
            for slot in range(3) for offset, pc in zip(virtual.READ_OFFSETS, virtual.IMMEDIATE_PCS)]
    assert reads == expected and len(queries) == word_count
    proof = policy.snapshot()['audio_marker_accounting']
    assert proof['anchor']['completed_omitted_serial'] == 2219
    assert proof['anchor']['first_normal_serial'] == 2220
    assert proof['marker_count'] == 555 and proof['request_serial'] == 854
    assert proof['owner_write_count'] == 30003 and proof['accepted_barrier'] == 29897
    assert bytes(cpu.mem_read(0x458AC, 8)) == struct.pack('<2I', 2219 + word_count // 3, 2219)
    for index in range(word_count // 3):
        assert bytes(cpu.mem_read(0xBAA2C + 2 * (27 + index), 2)) != before_filters[index]
    assert (bytes(cpu.mem_read(0x45BAC, 24)), bytes(cpu.mem_read(0xBB544, 12))) == before_audio
    assert current_marker == diagnostic['virtual_frame_marker']
    assert requests == diagnostic['dsp_runtime_request']
    assert requests['pending_request_count'] == requests['request_count'] == 2224
    assert afe == diagnostic['afe_pending_audio_start'] and notification == diagnostic['vbi_pending_audio_notification']
