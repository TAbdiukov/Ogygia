"""Actual post-shutdown cold IDLE interruption; external archive, no RAM import."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import struct
from types import SimpleNamespace

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.virtual_deferred_receive_underflow import VirtualDeferredReceiveUnderflowInputs, READS
from phoneemu import savestates
from phoneemu.errors import Trap
from tests.ot208_state_comparison import compare


@pytest.fixture(scope='module')
def evidence():
    firmware, path = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_SHUTDOWN_PERSISTED_DEFERRED')
    if not firmware or not path:
        pytest.skip('external unlocked image and genuine post-shutdown pre-deferred archive required')
    path = Path(path)
    assert sha256(path.read_bytes()).hexdigest() == '4ca5ca61142309dc9fddbde3f3302ed4453520c5ac1952908bfac05e60cf7865'
    proof = json.loads((path.parent / 'proof.json').read_text())
    assert proof['result'] == 'pre_deferred' and proof['error'] is None and proof['source_changes'] == []
    assert proof['accepted_storage_unchanged'] and proof['initial']['full_container_matches_accepted']
    assert proof['initial']['cpu_clock'] == proof['initial']['device_clock'] == 0
    assert proof['final']['completed_decryptions'] == proof['final']['completed_encryptions'] == 2
    assert proof['manually_injected_contacts'] == [] and proof['native_key_callbacks'] == 0
    manifest = json.loads((path.parent / 'source-manifest.json').read_text())
    assert manifest['normal_trace_overlay']['sha256'] == '382e3b2e41db8461673797408bf8cc169b4c60a47726588d504edaeac7015453'
    settings = json.loads((path.parent / 'selected-profile.json').read_text())['settings']
    return firmware, path, OT208Profile(**settings)


@pytest.fixture(scope='module')
def actual(evidence):
    m = savestates.load_state(OT208Machine(evidence[0], evidence[2]), evidence[1])
    assert (m.instruction_clock(), m.device_clock(), m.cpu.reg(15)) == (47025943, 94348660, 0x0818365E)
    assert m.virtual_receive_underflow.snapshot()['issued_test_words'] == 9
    assert m.virtual_deferred_receive_underflow.snapshot()['issued_test_words'] == 0
    return m


@pytest.fixture
def source(actual):
    m = actual
    f = SimpleNamespace(image=m.firmware.data, low=bytearray(m.diagnostic_memory_read(0, 0x100000)),
        sram=bytearray(m.diagnostic_memory_read(0x40000000, 0xA000)), regs=[m.cpu.reg(n) for n in range(16)],
        cpsr=m.cpu.cpsr, requests=deepcopy(m.dsp_runtime_request.snapshot()),
        initial=deepcopy(m.virtual_receive_underflow.snapshot()), marker=deepcopy(m.virtual_frame_marker.snapshot()),
        timing=deepcopy(m.tdma_clock.snapshot()), clock=m.device_clock())
    def read(address, size):
        for begin, data in ((0, f.low), (0x08000000, f.image), (0x40000000, f.sram)):
            if begin <= address < address + size <= begin + len(data):
                return bytes(data[address - begin:address - begin + size])
        pytest.fail('caller proof inspected MMIO or an unbounded source')
    f.kwargs = dict(memory_read=read, registers=lambda n: f.regs[n], request_snapshot=lambda: f.requests,
        initial_policy_snapshot=lambda: f.initial, marker_snapshot=lambda: f.marker,
        timing_snapshot=lambda: f.timing, device_clock=lambda: f.clock)
    f.owner = VirtualDeferredReceiveUnderflowInputs(f.image, **f.kwargs, enabled=True)
    return f


def issue(f, width=2):
    return f.owner.read_override(0x50000110, width, pc=0x0818365E, sp=0x40005C38)


def test_current_registered_idle_frame_is_proved_without_changing_any_source(source):
    f = source
    assert f.initial['native_cold_receive_context']['interrupted_task'] == 0x29798
    before = bytes(f.low), bytes(f.sram), deepcopy((f.requests, f.initial, f.marker, f.timing))
    assert issue(f) == 0
    assert f.owner.snapshot()['issued_test_words'] == 1
    assert (bytes(f.low), bytes(f.sram), (f.requests, f.initial, f.marker, f.timing)) == before


@pytest.mark.parametrize('kind', ['current-task', 'task-magic', 'task-name', 'stack-base', 'stack-size',
    'task-entry', 'frame-pointer', 'saved-sp', 'saved-kind', 'saved-cpsr', 'saved-r5', 'saved-r6',
    'saved-stack', 'saved-frame', 'saved-native-sp', 'saved-link', 'saved-pc', 'scratch-r5',
    'scratch-r6', 'live-r8', 'live-r9', 'live-r11', 'initial-task', 'initial-inheritance',
    'initial-bool', 'irq-code', 'mask-code', 'idle-code', 'dispatcher-code', 'fifo', 'timing', 'width'])
def test_changed_identity_inheritance_source_or_caller_rejects_atomically(source, kind):
    f = source
    low = {'task-magic': 0x297A4, 'task-name': 0x297A8, 'stack-base': 0x297BC,
        'stack-size': 0x297C8, 'task-entry': 0x297F4, 'frame-pointer': 0x297C0, 'saved-sp': 0x297C4,
        'fifo': 0xB9E40}
    sram = {'current-task': 0x6594, 'saved-kind': 0x7B4C, 'saved-cpsr': 0x7B50,
        'saved-r5': 0x7B68, 'saved-r6': 0x7B6C, 'saved-stack': 0x7B7C, 'saved-frame': 0x7B80,
        'saved-native-sp': 0x7B88, 'saved-link': 0x7B8C, 'saved-pc': 0x7B90,
        'scratch-r5': 0x5414, 'scratch-r6': 0x5418, 'irq-code': 0x984,
        'mask-code': 0xE28, 'idle-code': 0xE74, 'dispatcher-code': 0x1868}
    if kind in low:
        f.low[low[kind]] ^= 1
    elif kind in sram:
        f.sram[sram[kind]] ^= 1
    elif kind.startswith('live-r'):
        f.regs[int(kind[6:])] ^= 1
    elif kind == 'initial-task':
        f.initial['native_cold_receive_context']['interrupted_task'] = 0x1FB48
    elif kind == 'initial-inheritance':
        f.initial['native_cold_receive_context']['callee_saved_registers'][0] ^= 1
    elif kind == 'initial-bool':
        f.initial['native_cold_receive_context']['callee_saved_registers'][1] = True
    elif kind == 'timing':
        f.timing['timed_events']['validation_count'] += 1
    before = bytes(f.low), bytes(f.sram), deepcopy((f.requests, f.initial, f.marker, f.timing))
    with pytest.raises(Trap):
        issue(f, 1 if kind == 'width' else 2)
    assert f.owner.snapshot()['issued_test_words'] == 0
    assert (bytes(f.low), bytes(f.sram), (f.requests, f.initial, f.marker, f.timing)) == before


def test_default_off_delegates_without_consuming_any_new_input(source):
    f = source
    owner = VirtualDeferredReceiveUnderflowInputs(f.image, **f.kwargs)
    assert owner.read_override(0x50000110, 2, pc=0x0818365E, sp=0x40005C38) is None
    assert owner.snapshot()['issued_test_words'] == 0


def test_unchanged_native_three_read_callback_publishes_its_own_fourth_result(source):
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE, UC_HOOK_MEM_READ
    from unicorn import arm_const as arm
    f = source; cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for base, data in ((0, f.low), (0x08000000, f.image), (0x40000000, f.sram), (0x50000000, bytes(0x1000))):
        cpu.mem_map(base, len(data)); cpu.mem_write(base, bytes(data))
    ids = [getattr(arm, f'UC_ARM_REG_R{n}') for n in range(13)] + [arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC]
    cpu.reg_write(arm.UC_ARM_REG_CPSR, f.cpsr)
    for register, value in zip(ids, f.regs): cpu.reg_write(register, value)
    def timing():
        f.timing['last_instruction'] = f.clock; f.timing['counter'] = f.clock // 32 % 5000
        f.timing['timed_events']['total_qbits'] = f.clock // 32
        return f.timing
    owner = VirtualDeferredReceiveUnderflowInputs(f.image, **(f.kwargs | dict(memory_read=cpu.mem_read,
        registers=lambda n: cpu.reg_read(ids[n]), timing_snapshot=timing)), enabled=True)
    reads = []
    before = deepcopy((f.requests, f.initial, f.marker))
    def code(cpu, pc, width, user):
        if pc == 0x400018D0: cpu.emu_stop()
        else: f.clock += 1
    def read(cpu, access, address, width, value, user):
        pc, sp = cpu.reg_read(ids[15]), cpu.reg_read(ids[13])
        value = owner.read_override(address, width, pc=pc, sp=sp)
        assert value == 0
        reads.append((address, pc, width, sp)); cpu.mem_write(address, value.to_bytes(width, 'little'))
    cpu.hook_add(UC_HOOK_CODE, code)
    cpu.hook_add(UC_HOOK_MEM_READ, read, begin=0x50000000, end=0x50000FFF)
    cpu.emu_start(0x0818365F, 0, count=10000)
    assert cpu.reg_read(ids[15]) == 0x400018D0
    assert reads == [(a, p, 2, 0x40005C38 if n == 0 else 0x40005C24) for n, (a, p, _) in enumerate(READS)]
    assert bytes(cpu.mem_read(0x458B4, 24)) == struct.pack('<3H', 0, 0, 2) * 4
    assert struct.unpack('<4h', cpu.mem_read(0xBAA2C, 8)) == (-887,) * 4
    assert (f.requests, f.initial, f.marker) == before
    assert owner.snapshot()['issued_test_words'] == 3
    with pytest.raises(Trap): owner.read_override(0x50000110, 2, pc=0x0818365E, sp=0x40005C38)


def test_installed_native_pass_and_archive_keep_all_old_histories(actual, evidence, tmp_path):
    m = savestates.load_state(OT208Machine(evidence[0], evidence[2]), evidence[1])
    before = deepcopy((m.virtual_receive_underflow.snapshot(), m.dsp_runtime_request.snapshot(),
        m.virtual_frame_marker.snapshot(), m.keypad.snapshot(), m.interrupts.snapshot()))
    for _ in range(1000):
        if m.virtual_deferred_receive_underflow.snapshot()['issued_test_words'] == 3: break
        assert m.run(1, quantum=1) == 'budget_exhausted'
    else: pytest.fail('native deferred reads did not execute')
    assert (m.virtual_receive_underflow.snapshot(), m.dsp_runtime_request.snapshot(),
        m.virtual_frame_marker.snapshot(), m.keypad.snapshot(), m.interrupts.snapshot()) == before
    target = tmp_path / 'post-shutdown-idle-deferred.ppst'
    savestates.save_state(m, target)
    restored = savestates.load_state(OT208Machine(evidence[0], evidence[2]), target)
    assert compare(m, restored)['equal']
