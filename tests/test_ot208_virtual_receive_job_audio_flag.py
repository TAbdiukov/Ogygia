"""A pending MCU audio request can coexist with the verified receive callbacks."""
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
from tests.test_ot208_virtual_receive_job_underflow_empty_boundary import restore_captured_policy


def pending_audio(c):
    struct.pack_into('<HHII', c['low'], 0xBB544, 2, 2, 5000, 256)
    struct.pack_into('<6I', c['low'], 0x45BAC, 0, 0, 1, 0, 0x08184AF9, 0x00020040)
    c['low'][0xBB4C0] = 0


def test_exact_pending_cpu_audio_entry_allows_existing_immediate_and_deferred_consumers(context):
    c = context
    before_requests = copy.deepcopy(c['requests']['requests'])
    for serial in (5, 6, 7, 8, 9):
        for stage in range(3):
            prepare(c, serial, stage)
            pending_audio(c)
            assert issue(c) == 0
            assert c['policy'].snapshot()['latest_input']['coexisting_pending_mcu_audio_request'] is True
        native_result_fixture(c, serial)
    assert c['requests']['requests'] == before_requests
    assert c['policy'].snapshot()['issued_test_words'] == 15
    assert c['low'][0x45BAC:0x45BC4] == struct.pack('<6I', 0, 0, 1, 0, 0x08184AF9, 0x00020040)


@pytest.mark.parametrize('address', [0x45BAC, 0x45BB0, 0x45BB4, 0x45BB8, 0x45BBC, 0x45BC0, 0xBB4C0])
def test_pending_audio_queue_state_order_callback_and_argument_provenance_are_exact(context, address):
    pending_audio(context)
    context['low'][address] ^= 1
    message = ('actual pending native audio request' if address == 0xBB4C0
               else 'actual job2 programming source')
    with pytest.raises(Trap, match=message):
        issue(context)
    assert context['policy'].snapshot()['issued_test_words'] == 0


@pytest.mark.parametrize('current,previous', [(2, 0), (2, 4), (0x1002, 2), (0x2002, 2), (2, 0x1002)])
def test_other_flag_bits_or_pairs_remain_diagnostic(context, current, previous):
    pending_audio(context)
    struct.pack_into('<2H', context['low'], 0xBB544, current, previous)
    with pytest.raises(Trap): issue(context)


@pytest.mark.parametrize('address', [row[0] for row in virtual.AUDIO_FLAG_CODE_WINDOWS])
def test_live_enqueue_flag_producer_and_fir_caller_code_are_unchanged(context, address):
    pending_audio(context)
    context['image'][address - 0x08000000] ^= 1
    with pytest.raises(Trap, match='producer code changed'): issue(context)


@pytest.mark.parametrize('first_flag', [0, 2])
def test_current_flag_provenance_cannot_switch_inside_a_triplet(context, first_flag):
    pending_audio(context)
    struct.pack_into('<H', context['low'], 0xBB544, first_flag)
    assert issue(context) == 0
    prepare(context, 5, 1)
    pending_audio(context)
    struct.pack_into('<H', context['low'], 0xBB544, 2 if first_flag == 0 else 0)
    with pytest.raises(Trap, match='changed its pending-audio/current-flag provenance'):
        issue(context)
    assert context['policy'].snapshot()['issued_test_words'] == 1


@pytest.mark.parametrize('word_count', [3, 12])
def test_external_native_deferred2212_and_following_immediate_drain(word_count):
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    capture = os.environ.get('OT208_RECEIVE_JOB_AUDIO_FLAG_CHECKPOINT')
    if not path or not capture:
        pytest.skip('external unlocked firmware and complete audio/deferred2212 checkpoint are not configured')
    from ot208.variant import load_unlocked
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE, UC_HOOK_MEM_READ, arm_const as arm
    image, root = load_unlocked(path)[0].data, Path(capture)
    assert not (root / 'INVALID-CAPTURE.json').exists()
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
    initial_words = policy.snapshot()['issued_test_words']
    assert initial_words == 6621 and policy.snapshot()['next_logical_serial'] == 2212
    ordinary_audio = bytes(cpu.mem_read(0x45BAC, 24))
    before_filters = [bytes(cpu.mem_read(0xBAA2C + 2 * channel, 2)) for channel in range(19, 23)]
    reads = []
    def code(cpu, pc, width, user):
        if pc == 0x400018D0 and policy.snapshot()['issued_test_words'] == initial_words + word_count:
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
    cpu.emu_start(0x0818365F, 0, count=10000)
    assert cpu.reg_read(ids[15]) == 0x400018D0
    expected_reads = [(address, pc, 2) for address, pc, _ in virtual.DEFERRED_READS]
    if word_count == 12:
        expected_reads += [(0x500000A0 + 32 * slot + offset, pc, 2)
            for slot in range(3) for offset, pc in zip(virtual.READ_OFFSETS, virtual.IMMEDIATE_PCS)]
    assert reads == expected_reads and len(queries) == word_count
    assert policy.snapshot()['issued_test_words'] == initial_words + word_count
    assert policy.snapshot()['latest_input']['coexisting_pending_mcu_audio_request'] is True
    assert bytes(cpu.mem_read(0x458AC, 8)) == struct.pack('<2I', 2211 + word_count // 3, 2211)
    for index in range(word_count // 3):
        assert bytes(cpu.mem_read(0xBAA2C + 2 * (19 + index), 2)) != before_filters[index]
    assert bytes(cpu.mem_read(0xBB544, 4)) == struct.pack('<2H', 2, 2)
    assert bytes(cpu.mem_read(0x45BAC, 24)) == ordinary_audio
    assert requests == diagnostic['dsp_runtime_request'] and requests['pending_request_count'] == 2216
    assert bytes(cpu.mem_read(0x08000000, len(image))) == image
