"""CPU audio state10 changes receive bookkeeping, never DSP completion."""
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
from tests.test_ot208_virtual_receive_job_audio_flag import pending_audio
from tests.test_ot208_virtual_receive_job_underflow_empty_boundary import restore_captured_policy


def audio_active(c, *, omitted=True):
    struct.pack_into('<HHII', c['low'], 0xBB544, 0, 0x1002, 5000, 256)
    struct.pack_into('<6I', c['low'], 0x45BAC, 0x10, 0, 1, 1, 0x08184AF9, 0x20040)
    c['low'][0x45B78] = 0
    c['low'][0xBB4C0] = 1
    if omitted:
        producer, consumer = struct.unpack_from('<2I', c['low'], 0xB9E3C)
        struct.pack_into('<I', c['low'], 0xB9E3C, consumer + 2)
        immediate = (c['policy']._serial - 1) % 4 < 3
        tail = ((0, 0), (0x08183655, 3)) if immediate else ((0x08183581, 6), (0, 0))
        for index, row in enumerate(tail):
            struct.pack_into('<2I', c['low'], 0xB9E44 + 8 * ((consumer + index) % 16), *row)


@pytest.fixture
def active_context(context):
    c = context
    # Synthetic component setup first exercises actual provider admissions for
    # three pending-audio immediate triplets; native2216 is tested separately.
    for serial in (5, 6, 7):
        for stage in range(3):
            prepare(c, serial, stage)
            pending_audio(c)
            assert issue(c) == 0
        native_result_fixture(c, serial)
    afe = dict(enabled=True, firmware_sha256=virtual.UNLOCKED_IMAGE_SHA256,
        mcu_start_requests=1, pending_engine_request=True, mcu_configuration_reads=1,
        mcu_configuration_reasserts=1, shared_operation_bus_word=1,
        captured_start=dict(address=0x80400020, width=2, value=1, pc=0x081845A2),
        captured_configuration_read=dict(address=0x80400024, width=2, value=0x900, pc=0x081845A4),
        captured_configuration_reassert=dict(address=0x80400024, width=2, value=0x900, pc=0x081845B0))
    notification = dict(enabled=True, firmware_sha256=virtual.UNLOCKED_IMAGE_SHA256,
        mcu_notification_requests=1, pending_notification=True,
        captured_request=dict(address=0x80320004, width=2, value=0x838, pc=0x08184B86,
            proof=dict(afe_start_pending=True)))
    c.update(afe_start=afe, notification=notification)
    c['policy'].configure_audio_active_provenance(afe_start_snapshot=lambda: copy.deepcopy(afe),
        vbi_notification_snapshot=lambda: copy.deepcopy(notification))
    for destination, source, size in virtual.AUDIO_ACTIVE_COPIES:
        c['sram'][destination - 0x40000000:destination - 0x40000000 + size] = c['image'][source - 0x08000000:source - 0x08000000 + size]
    prepare(c, 8, 0)
    audio_active(c)
    return c


def test_exact_audio_transition_and_same_epoch_immediate_consumers_keep_original_scope(active_context):
    c = active_context
    before = copy.deepcopy((c['requests'], c['afe_start'], c['notification']))
    for serial in (8, 9, 10, 11):
        for stage in range(3):
            prepare(c, serial, stage)
            audio_active(c)
            assert issue(c) == 0
        native_result_fixture(c, serial)
    state = c['policy'].snapshot()
    assert state['issued_test_words'] == 21 and state['next_logical_serial'] == 12
    assert state['latest_input']['coexisting_mcu_audio_state10']
    assert state['latest_input']['native_marker_omitted_in_transition']
    assert (c['requests'], c['afe_start'], c['notification']) == before


def test_normal_marker_bearing_later_epoch_keeps_existing_fresh_marker_requirement(active_context):
    c = active_context
    for serial in (8, 9, 10, 11):
        for stage in range(3):
            prepare(c, serial, stage)
            audio_active(c)
            assert issue(c) == 0
        native_result_fixture(c, serial)
    prepare(c, 12, 0)
    audio_active(c, omitted=False)
    c['marker'].update(issued_test_inputs=3, consumed_observed_requests=3)
    with pytest.raises(Trap, match='frame-marker consumer history'): issue(c)
    c['marker'].update(issued_test_inputs=4, consumed_observed_requests=4)
    assert issue(c) == 0
    assert not c['policy'].snapshot()['latest_input']['native_marker_omitted_in_transition']


@pytest.mark.parametrize('failure', ['missing_afe', 'missing_vbi', 'afe_complete', 'afe_count',
    'afe_request', 'afe_read', 'afe_reassert', 'vbi_complete', 'vbi_value', 'vbi_proof'])
def test_audio_state_requires_real_pending_output_predecessors(active_context, failure):
    c = active_context
    if failure == 'missing_afe': c['policy']._afe_start = None
    elif failure == 'missing_vbi': c['policy']._vbi_notification = None
    elif failure == 'afe_complete': c['afe_start']['pending_engine_request'] = False
    elif failure == 'afe_count': c['afe_start']['mcu_start_requests'] = True
    elif failure == 'afe_request': c['afe_start']['captured_start']['pc'] ^= 2
    elif failure == 'afe_read': c['afe_start']['captured_configuration_read']['value'] = 0
    elif failure == 'afe_reassert': c['afe_start']['captured_configuration_reassert']['width'] = 4
    elif failure == 'vbi_complete': c['notification']['pending_notification'] = False
    elif failure == 'vbi_value': c['notification']['captured_request']['value'] ^= 1
    else: c['notification']['captured_request']['proof']['afe_start_pending'] = False
    before = c['policy'].snapshot()['issued_test_words']
    with pytest.raises(Trap): issue(c)
    assert c['policy'].snapshot()['issued_test_words'] == before


@pytest.mark.parametrize('address', [0x45BAC, 0x45BB0, 0x45BB4, 0x45BB8, 0x45BBC, 0x45BC0, 0x45B78, 0xBB4C0])
def test_audio_state_queue_packet_and_marker_postcondition_are_exact(active_context, address):
    active_context['low'][address] ^= 1
    with pytest.raises(Trap): issue(active_context)


@pytest.mark.parametrize('current,previous', [(2, 0x1002), (0, 0x1000), (0, 0x1006),
    (0x1000, 0x1002), (0, 0x2002), (0, 0xFFFF)])
def test_other_audio_flag_pairs_and_arbitrary_masks_stay_diagnostic(active_context, current, previous):
    struct.pack_into('<2H', active_context['low'], 0xBB544, current, previous)
    with pytest.raises(Trap): issue(active_context)


@pytest.mark.parametrize('address', [row[0] for row in virtual.AUDIO_ACTIVE_CODE_WINDOWS])
def test_native_callback_and_audio_manager_return_are_pinned(active_context, address):
    active_context['image'][address - 0x08000000] ^= 1
    with pytest.raises(Trap, match='producer changed'): issue(active_context)


@pytest.mark.parametrize('address', [row[0] for row in virtual.AUDIO_ACTIVE_COPIES])
def test_actual_copied_flag_marker_reset_and_trampoline_are_pinned(active_context, address):
    active_context['sram'][address - 0x40000000] ^= 1
    with pytest.raises(Trap, match='thunk changed'): issue(active_context)


@pytest.mark.parametrize('failure', ['prior_not_pending', 'not_next_frame', 'not_next_request', 'marker_present', 'stale_marker'])
def test_first_audio_epoch_needs_the_actual_queued_request_transition(active_context, failure):
    c = active_context
    if failure == 'prior_not_pending': c['policy']._triplet['coexisting_audio_request'] = False
    elif failure == 'not_next_frame': c['policy']._triplet['epoch'] = tuple(value - 1 for value in c['policy']._triplet['epoch'])
    elif failure == 'not_next_request': c['policy']._latest['logical_serial'] -= 1
    elif failure == 'marker_present':
        prepare(c, 8, 0)
        audio_active(c, omitted=False)
    else: c['marker'].update(issued_test_inputs=1, consumed_observed_requests=1)
    with pytest.raises(Trap): issue(c)


def test_omitted_marker_cannot_be_reused_in_a_later_epoch(active_context):
    c = active_context
    for serial in (8, 9, 10, 11):
        for stage in range(3):
            prepare(c, serial, stage)
            audio_active(c)
            assert issue(c) == 0
        native_result_fixture(c, serial)
    prepare(c, 12, 0)
    audio_active(c)
    with pytest.raises(Trap, match='restricted to the actual audio transition epoch'):
        issue(c)


def test_audio_state_and_marker_mode_cannot_switch_inside_a_triplet(active_context):
    c = active_context
    assert issue(c) == 0
    prepare(c, 8, 1)
    audio_active(c, omitted=False)
    with pytest.raises(Trap, match='marker scheduling mode'): issue(c)
    assert c['policy'].snapshot()['issued_test_words'] == 10


def test_callback_epoch_cannot_invent_a_marker_between_completed_triplets(active_context):
    c = active_context
    for stage in range(3):
        prepare(c, 8, stage)
        audio_active(c)
        assert issue(c) == 0
    native_result_fixture(c, 8)
    prepare(c, 9, 0)
    audio_active(c, omitted=False)
    with pytest.raises(Trap, match='one native callback epoch changed'): issue(c)


@pytest.mark.parametrize('changes', [dict(afe_start_snapshot=None), dict(vbi_notification_snapshot=None),
    dict(afe_start_snapshot=False), dict(vbi_notification_snapshot=1)])
def test_predecessor_constructor_callbacks_must_be_a_typed_pair(context, changes):
    args = dict(context['args'], afe_start_snapshot=lambda: {}, vbi_notification_snapshot=lambda: {})
    args.update(changes)
    with pytest.raises(ValueError): virtual.VirtualReceiveJobUnderflowInputs(context['image'], **args)


def test_attaching_provenance_preserves_all_existing_admission_history_and_is_once_only(context):
    policy = context['policy']
    before = copy.deepcopy(policy.snapshot())
    policy.configure_audio_active_provenance(afe_start_snapshot=lambda: {}, vbi_notification_snapshot=lambda: {})
    assert policy.snapshot() == before
    with pytest.raises(ValueError):
        policy.configure_audio_active_provenance(afe_start_snapshot=lambda: {}, vbi_notification_snapshot=lambda: {})


@pytest.mark.parametrize('word_count', [3, 12])
def test_external_native_deferred2216_and_following_immediate_without_hardware_completion(word_count):
    path, capture = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_RECEIVE_JOB_AUDIO_STATE_CHECKPOINT')
    if not path or not capture:
        pytest.skip('external unlocked firmware and complete audio-state/deferred2216 checkpoint are not configured')
    from ot208.variant import load_unlocked
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE, UC_HOOK_MEM_READ, arm_const as arm
    image, root = load_unlocked(path)[0].data, Path(capture)
    diagnostic = json.loads((root / 'diagnostic.json').read_text())
    assert diagnostic['registers']['registers'][15] == 0x0818365E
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
    marker, timing = copy.deepcopy(diagnostic['virtual_frame_marker']), copy.deepcopy(diagnostic['tdma_clock'])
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
        marker_snapshot=lambda: marker, timing_snapshot=timing_snapshot,
        device_clock=lambda: clock['now'], enabled=True,
        afe_start_snapshot=lambda: afe, vbi_notification_snapshot=lambda: notification)
    restore_captured_policy(policy, root)
    assert policy.snapshot()['issued_test_words'] == 6633 and policy.snapshot()['next_logical_serial'] == 2216
    before_audio = bytes(cpu.mem_read(0x45BAC, 24)), bytes(cpu.mem_read(0xBB544, 12)), bytes(cpu.mem_read(0xBB4C0, 1))
    before_filters = [bytes(cpu.mem_read(0xBAA2C + 2 * channel, 2)) for channel in range(23, 27)]
    reads = []
    def code(cpu, pc, width, user):
        if pc == 0x400018D0 and policy.snapshot()['issued_test_words'] == 6633 + word_count:
            cpu.emu_stop()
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
    state = policy.snapshot()
    assert state['issued_test_words'] == 6633 + word_count
    assert state['latest_input']['coexisting_mcu_audio_state10']
    assert state['latest_input']['native_marker_omitted_in_transition']
    assert bytes(cpu.mem_read(0x458AC, 8)) == struct.pack('<2I', 2215 + word_count // 3, 2215)
    for index in range(word_count // 3):
        assert bytes(cpu.mem_read(0xBAA2C + 2 * (23 + index), 2)) != before_filters[index]
    assert (bytes(cpu.mem_read(0x45BAC, 24)), bytes(cpu.mem_read(0xBB544, 12)), bytes(cpu.mem_read(0xBB4C0, 1))) == before_audio
    assert requests == diagnostic['dsp_runtime_request'] and requests['pending_request_count'] == 2220
    assert afe == diagnostic['afe_pending_audio_start'] and notification == diagnostic['vbi_pending_audio_notification']
    assert bytes(cpu.mem_read(0x08000000, len(image))) == image
