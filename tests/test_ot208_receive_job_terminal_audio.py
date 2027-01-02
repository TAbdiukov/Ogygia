"""Empty audio scheduling preserves the approved job and marker ownership."""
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
from tests.test_ot208_virtual_receive_job_audio_state import active_context, audio_active
from tests.test_ot208_receive_job_audio_marker_history import normal_context, marker
from tests.test_ot208_virtual_receive_job_underflow_empty_boundary import restore_captured_policy


def prepare_terminal(c, stage):
    # Synthetic component fixture for guards. The separate external regression
    # below restores the actual final2740 RAM and host history unchanged.
    serial = c['empty_audio_serial']
    batch = serial // 4
    prepare(c, serial, stage, captured_count=serial)
    struct.pack_into('<2I', c['low'], virtual.JOB + 0x1C, serial, 0)
    struct.pack_into('<I', c['low'], virtual.JOB + 0x14, serial)
    struct.pack_into('<I', c['low'], 0x45864, serial)
    struct.pack_into('<I', c['low'], 0xBB620, serial)
    c['low'][0xBB5F2] = 0
    struct.pack_into('<HHII', c['low'], 0xBB544, 0, 0x1000, 5000, 256)
    struct.pack_into('<6I', c['low'], 0x45BAC, 0x10, 0, 1, 1, 0x08184AF9, 0x20040)
    c['low'][0xBB4C0] = 1
    c['low'][0x45B78] = 0
    struct.pack_into('<H', c['low'], 0xBB57C, 0x3006)
    producer, consumer = struct.unpack_from('<2I', c['low'], 0xB9E3C)
    struct.pack_into('<I', c['low'], 0xB9E3C, consumer + 1)
    struct.pack_into('<2I', c['low'], 0xB9E44 + 8 * (consumer % 16), 0, 0)
    events = c['timing']['timed_events']
    events['enabled'] = 0x3006
    events['dsp_interrupt_request'].update(enabled=False,
        event_counts=dict(asserted=batch + 1, withdrawn=batch + 1))
    marker(c, count=batch, serial=batch + 5, owner=1100, barrier=1000, superseded=4)


@pytest.fixture
def terminal(normal_context, request):
    c = normal_context
    serial = c['empty_audio_serial'] = getattr(request, 'param', virtual.JOB_TARGET)
    batch = serial // 4
    assert issue(c) == 0  # Actual component guard creates its synthetic marker anchor.
    history = copy.deepcopy(c['policy']._triplet['audio_marker_history'])
    for destination, source, size in virtual.EMPTY_COPIES:
        c['sram'][destination - 0x40000000:destination - 0x40000000 + size] = c['image'][source - 0x08000000:source - 0x08000000 + size]
    prepare_terminal(c, 0)
    frame = c['clock']['now'] // 160000
    previous = (frame - 1, frame, batch + 1)
    history.update(last_epoch=list(previous), marker_count=batch - 1, request_serial=batch + 4,
        owner_write_count=1000, accepted_barrier=900, superseded=4)
    policy = c['policy']
    policy._serial, policy._stage, policy._words = serial, 0, 3 * (serial - 5)
    policy._batch = dict(number=batch, channels=struct.unpack_from('<4H', c['low'], 0xBB5F4),
        gains=struct.unpack_from('<4h', c['low'], 0xBB600), epoch=previous)
    policy._triplet.update(first_sp=0x40005C1C, epoch=previous, empty_boundary=False,
        coexisting_audio_request=False, coexisting_active_audio_state=True,
        audio_marker_omitted=False, audio_marker_history=history)
    policy._last_tick = c['clock']['now'] - 159296
    policy._latest.update(logical_serial=serial - 1, slot=2, stage=2, batch=batch, value=0,
        device_tick=policy._last_tick, coexisting_mcu_audio_state10=True)
    policy._last_job = dict(issued=serial, consumed=serial - 5, issue_limit=serial, result_producer=serial - 2)
    return c


def test_terminal_empty_audio_supplies_only_last_three_previously_approved_words(terminal):
    c = terminal
    before = copy.deepcopy((c['requests'], c['marker'], c['afe_start'], c['notification']))
    for stage in range(3):
        prepare_terminal(c, stage)
        assert issue(c) == 0
    state = c['policy'].snapshot()
    assert state['issued_test_words'] == 8208 and state['next_logical_serial'] == 2741
    assert state['latest_input']['empty_scheduling_boundary']
    assert state['latest_input']['coexisting_mcu_audio_state10']
    assert state['latest_input']['native_marker_omitted_in_transition'] is False
    assert state['audio_marker_accounting']['marker_count'] == 685
    assert state['audio_marker_accounting']['request_serial'] == 690
    assert state['audio_marker_accounting']['last_epoch'][2] == 686
    assert (c['requests'], c['marker'], c['afe_start'], c['notification']) == before
    assert c['requests']['pending_request_count'] == 2740
    with pytest.raises(Trap, match='limit is exhausted'): issue(c)


@pytest.mark.parametrize('terminal', [1096], indirect=True)
@pytest.mark.parametrize('failure', [None, 'unexpected_consumption', 'missing_replacement', 'reset_barrier', 'extra_withdrawal'])
def test_audio_batch_after_empty_credit_tracks_only_observed_marker_replacements(terminal, failure):
    c = terminal
    for stage in range(3):
        prepare_terminal(c, stage)
        assert issue(c) == 0
    empty = c['policy'].snapshot()
    assert empty['next_logical_serial'] == 1097
    assert empty['latest_input']['empty_scheduling_boundary']
    proof = empty['audio_marker_accounting']
    for stage in range(3):
        prepare(c, 1097, stage, pause_frames=4)
        audio_active(c, omitted=False)
        c['low'][0xBB5F2] = 4
        struct.pack_into('<H', c['low'], 0xBB57C, 0x3007)
        struct.pack_into('<I', c['low'], virtual.JOB + 0x18, 1096)
        struct.pack_into('<I', c['low'], virtual.JOB + 0x24, 0)
        struct.pack_into('<I', c['low'], 0x45868, 1096)
        struct.pack_into('<I', c['low'], 0x458B0, 1096)
        withdrawals = proof['last_epoch'][2] + 1 + (failure == 'extra_withdrawal')
        events = c['timing']['timed_events']
        events['enabled'] = 0x3007
        events['dsp_interrupt_request'].update(enabled=True,
            event_counts=dict(asserted=withdrawals, withdrawn=withdrawals))
        replacements = 4 - (failure == 'missing_replacement')
        consumed = failure == 'unexpected_consumption'
        marker(c, count=proof['marker_count'] + consumed,
            serial=proof['request_serial'] + replacements, owner=1200,
            barrier=proof['accepted_barrier'] + (failure == 'reset_barrier'),
            superseded=proof['superseded'] + replacements - consumed)
        if failure:
            with pytest.raises(Trap, match='actual unconsumed marker replacements'):
                issue(c)
            assert c['policy'].snapshot() == empty
            return
        assert issue(c) == 0
    resumed = c['policy'].snapshot()
    assert resumed['next_logical_serial'] == 1098
    assert resumed['audio_marker_accounting']['marker_count'] == proof['marker_count']
    assert resumed['audio_marker_accounting']['anchor'] == proof['anchor']
    assert c['requests']['pending_request_count'] == 1100


@pytest.mark.parametrize('failure', ['source_nonempty', 'wrong_serial', 'not_full_prefix', 'previous_not_active',
    'previous_omitted', 'previous_not_immediate', 'missing_marker_history', 'wrong_flags', 'wrong_audio_state',
    'wrong_packet', 'extra_callback', 'not_null', 'enabled_request', 'new_withdrawal', 'stale_marker',
    'stale_token', 'stale_barrier', 'extra_superseded', 'copied_reset', 'copied_disable'])
def test_terminal_context_keeps_source_job_audio_fifo_timing_and_consumption_guards_exact(terminal, failure):
    c = terminal
    if failure == 'source_nonempty': struct.pack_into('<I', c['low'], 0xBB620, 2741)
    elif failure == 'wrong_serial': c['policy']._serial = 2192
    elif failure == 'not_full_prefix': c['policy']._words -= 3
    elif failure == 'previous_not_active': c['policy']._triplet['coexisting_active_audio_state'] = False
    elif failure == 'previous_omitted': c['policy']._triplet['audio_marker_omitted'] = True
    elif failure == 'previous_not_immediate': c['policy']._latest['slot'] = 1
    elif failure == 'missing_marker_history': c['policy']._triplet['audio_marker_history'] = None
    elif failure == 'wrong_flags': struct.pack_into('<H', c['low'], 0xBB546, 0x1002)
    elif failure == 'wrong_audio_state': c['low'][0x45BAC] ^= 1
    elif failure == 'wrong_packet': c['low'][0x45BC0] ^= 1
    elif failure == 'extra_callback':
        p, q = struct.unpack_from('<2I', c['low'], 0xB9E3C)
        struct.pack_into('<I', c['low'], 0xB9E3C, p + 1)
    elif failure == 'not_null':
        p, q = struct.unpack_from('<2I', c['low'], 0xB9E3C)
        struct.pack_into('<2I', c['low'], 0xB9E44 + 8 * (q % 16), 0x08183581, 6)
    elif failure == 'enabled_request': c['timing']['timed_events']['dsp_interrupt_request']['enabled'] = True
    elif failure == 'new_withdrawal': c['timing']['timed_events']['dsp_interrupt_request']['event_counts'] = dict(asserted=687, withdrawn=687)
    elif failure == 'stale_marker': marker(c, count=684, serial=689, owner=1100, barrier=1000, superseded=4)
    elif failure == 'stale_token': marker(c, count=685, serial=689, owner=1100, barrier=1000, superseded=3)
    elif failure == 'stale_barrier': c['marker']['accepted_write_barrier'] = 999
    elif failure == 'extra_superseded': marker(c, count=685, serial=691, owner=1100, barrier=1000, superseded=5)
    else:
        address = 0x4000183E if failure == 'copied_reset' else 0x400036EE
        c['sram'][address - 0x40000000] ^= 1
    before = copy.deepcopy(c['policy'].snapshot())
    with pytest.raises(Trap): issue(c)
    assert c['policy'].snapshot() == before


def test_normal_active_audio_still_requires_a_fresh_request_withdrawal(terminal):
    c = terminal
    c['low'][0xBB5F2] = 4
    struct.pack_into('<HHII', c['low'], 0xBB544, 0, 0x1002, 5000, 256)
    struct.pack_into('<H', c['low'], 0xBB57C, 0x3007)
    p, q = struct.unpack_from('<2I', c['low'], 0xB9E3C)
    struct.pack_into('<I', c['low'], 0xB9E3C, q + 3)
    for index, row in enumerate(((0x08183581, 6), (0x08197419, 0), (0, 0))):
        struct.pack_into('<2I', c['low'], 0xB9E44 + 8 * ((q + index) % 16), *row)
    c['timing']['timed_events']['enabled'] = 0x3007
    c['timing']['timed_events']['dsp_interrupt_request']['enabled'] = True
    with pytest.raises(Trap, match='own later actual timing request'): issue(c)


def test_terminal_audio_cannot_enable_a_future_logical_job_or_output(terminal):
    terminal['policy'].enabled = False
    before = copy.deepcopy(terminal['policy'].snapshot())
    assert issue(terminal) is None
    assert terminal['policy'].snapshot() == before
    assert not terminal['policy'].write_override(0x5800041C, 2, 2, pc=0x08188112)


def test_external_native_terminal_three_reads_preserve_all_pending_commands():
    path, capture = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_RECEIVE_JOB_TERMINAL_CHECKPOINT')
    if not path or not capture:
        pytest.skip('external unlocked image and complete terminal audio receive checkpoint are not configured')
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
    marker_state, timing = copy.deepcopy(diagnostic['virtual_frame_marker']), copy.deepcopy(diagnostic['tdma_clock'])
    afe, vbi = copy.deepcopy(diagnostic['afe_pending_audio_start']), copy.deepcopy(diagnostic['vbi_pending_audio_notification'])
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
        marker_snapshot=lambda: marker_state, timing_snapshot=timing_snapshot,
        device_clock=lambda: clock['now'], enabled=True,
        afe_start_snapshot=lambda: afe, vbi_notification_snapshot=lambda: vbi)
    restore_captured_policy(policy, root)
    assert policy.snapshot()['issued_test_words'] == 8205 and policy.snapshot()['next_logical_serial'] == 2740
    # The unchanged native conversion maps saved channel885 to filter671.
    before_filter = bytes(cpu.mem_read(0xBAA2C + 2 * 671, 2))
    assert struct.unpack('<h', before_filter) == (-1296,)
    before_state = bytes(cpu.mem_read(0x45BAC, 24)), bytes(cpu.mem_read(0xBB544, 12))
    before_marker = copy.deepcopy(marker_state)
    before_dtirq = copy.deepcopy(timing['timed_events']['dsp_interrupt_request'])
    reads = []
    def code(cpu, pc, width, user):
        if pc == 0x400018D0: cpu.emu_stop()
        else: clock['now'] += 1
    def read(cpu, access, address, width, value, user):
        result = policy.read_override(address, width, pc=cpu.reg_read(ids[15]), sp=cpu.reg_read(ids[13]))
        assert result == 0
        reads.append((address, cpu.reg_read(ids[15]), width))
        cpu.mem_write(address, result.to_bytes(width, 'little'))
    cpu.hook_add(UC_HOOK_CODE, code)
    cpu.hook_add(UC_HOOK_MEM_READ, read, begin=0x50000000, end=0x50000FFF)
    cpu.emu_start(0x0818365F, 0, count=10000)
    assert cpu.reg_read(ids[15]) == 0x400018D0
    assert reads == [(address, pc, 2) for address, pc, _ in virtual.DEFERRED_READS]
    assert queries == [2740] * 3
    state = policy.snapshot()
    assert state['issued_test_words'] == 8208 and state['next_logical_serial'] == 2741
    assert state['latest_input']['empty_scheduling_boundary'] and state['latest_input']['coexisting_mcu_audio_state10']
    assert state['latest_input']['native_marker_omitted_in_transition'] is False
    assert state['audio_marker_accounting']['marker_count'] == 685
    assert state['audio_marker_accounting']['request_serial'] == 984
    assert state['audio_marker_accounting']['last_epoch'] == [1377, 1378, 686]
    assert bytes(cpu.mem_read(0x458AC, 8)) == struct.pack('<2I', 2740, 2739)
    assert bytes(cpu.mem_read(0x458B4 + 6 * 3, 6)) == struct.pack('<3H', 0, 0, 2)
    assert struct.unpack('<h', cpu.mem_read(0xBAA2C + 2 * 671, 2)) == (-1325,)
    assert (bytes(cpu.mem_read(0x45BAC, 24)), bytes(cpu.mem_read(0xBB544, 12))) == before_state
    assert marker_state == before_marker and timing['timed_events']['dsp_interrupt_request'] == before_dtirq
    assert requests == diagnostic['dsp_runtime_request'] and requests['pending_request_count'] == 2740
    assert afe == diagnostic['afe_pending_audio_start'] and vbi == diagnostic['vbi_pending_audio_notification']
    assert struct.unpack('<I', cpu.mem_read(virtual.JOB + 0x18, 4)) == (2739,)  # Job consumption remains native later work.
    with pytest.raises(Trap, match='limit is exhausted'):
        policy.read_override(0x50000110, 2, pc=virtual.DEFERRED_PCS[0], sp=0x40005C38)
