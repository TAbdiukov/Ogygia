"""Actual external pre-store bytes establish a fresh passive stop token.

This test executes the original STRB, with no guest-memory edits or virtual
DSP inputs. Broader service IRQ fixtures are separately labelled synthetic.
"""
import copy
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn import arm_const as arm

from ot208.virtual_wt_stop_service import (VirtualWTStopService, STOP_PC,
                                          STOP_COMMIT_PC, STOP_BYTE, CONTROL)
from ot208.interrupts import InterruptController
from ot208.sherif import DATA_SLICES
from tests.test_ot208_virtual_wt_stop_service import wt_image


REGISTERS = tuple(getattr(arm, 'UC_ARM_REG_R' + str(n)) for n in range(13)) + (
    arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC)


def restore_captured_wt_state(owner, root):
    """Restore actual bounded host fields while retaining constructor callbacks."""
    state = json.loads((Path(root) / 'wt-observer-state.json').read_text())
    for key, value in state.items():
        if value == 'callable/immutable-source-omitted':
            continue
        assert key in owner.__dict__, key
        if key == '_pre' and value is not None:
            value['registers'] = tuple(value['registers'])
        owner.__dict__[key] = copy.deepcopy(value)


@pytest.fixture
def native_stop_fixture(wt_image):
    capture = os.environ.get('OT208_WT_STOP_PRESTORE_CHECKPOINT')
    if not capture:
        pytest.skip('complete external actual native playing-stop pre-store capture is not configured')
    root = Path(capture)
    assert not (root / 'INVALID-CAPTURE.json').exists()
    diagnostic = json.loads((root / 'diagnostic.json').read_text())
    low, sram = (root / 'low-ram.bin').read_bytes(), (root / 'sram.bin').read_bytes()
    assert low[STOP_BYTE] == 0
    assert diagnostic['registers']['registers'][15] == STOP_PC
    words = {int(k, 16): value for k, value in
             json.loads((root / 'sherif-authored-words.json').read_text()).items()}
    assert words[CONTROL] == 1
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for address, size, data in ((0, 0x100000, low), (0x08000000, 0x400000, wt_image),
                                (0x40000000, 0xA000, sram)):
        cpu.mem_map(address, size)
        cpu.mem_write(address, data)
    cpu.reg_write(arm.UC_ARM_REG_CPSR, diagnostic['registers']['cpsr'])
    for register, value in zip(REGISTERS, diagnostic['registers']['registers']):
        cpu.reg_write(register, value)
    clock = {'now': diagnostic['device_clock_ticks']}
    parents = {key: copy.deepcopy(diagnostic[key]) for key in (
        'virtual_initial_playback_ack', 'afe_pending_audio_start',
        'vbi_pending_audio_notification', 'analog_audio_power_request')}
    pulses = []
    kwargs = dict(memory_read=cpu.mem_read,
        registers=lambda n: cpu.reg_read(REGISTERS[n]),
        initial_ack_snapshot=lambda: parents['virtual_initial_playback_ack'],
        afe_start_snapshot=lambda: parents['afe_pending_audio_start'],
        vbi_snapshot=lambda: parents['vbi_pending_audio_notification'],
        analog_power_snapshot=lambda: parents['analog_audio_power_request'],
        sherif_snapshot=lambda: diagnostic['known_mcu_sherif'],
        authored_word=lambda address: (words[address], 0xFFFF),
        device_clock=lambda: clock['now'], on_irq=lambda: pulses.append(clock['now']))
    owner = VirtualWTStopService(wt_image, **kwargs)
    return SimpleNamespace(root=root, diagnostic=diagnostic, low=low, sram=sram,
        cpu=cpu, clock=clock, parents=parents, words=words, pulses=pulses, owner=owner,
        image=wt_image, kwargs=kwargs)


def execute_native_stop(f, *, pause_replay=False):
    writes = []
    def code(cpu, address, width, user):
        if address == STOP_PC:
            assert f.owner.observe_native_instruction(address)
            if pause_replay:
                assert f.owner.observe_native_instruction(address)
        elif address == STOP_COMMIT_PC:
            f.clock['now'] += 1
            assert f.owner.observe_native_instruction(address)
            cpu.emu_stop()
    def store(cpu, access, address, width, value, user):
        writes.append((address, width, value, cpu.reg_read(arm.UC_ARM_REG_PC)))
        assert f.owner.observe_native_store(address, width, value,
            pc=cpu.reg_read(arm.UC_ARM_REG_PC), sp=cpu.reg_read(arm.UC_ARM_REG_SP))
    hooks = (f.cpu.hook_add(UC_HOOK_CODE, code, begin=STOP_PC, end=STOP_COMMIT_PC),
             f.cpu.hook_add(UC_HOOK_MEM_WRITE, store, begin=STOP_BYTE, end=STOP_BYTE))
    try:
        f.cpu.emu_start(STOP_PC | 1, 0, count=10)
    finally:
        for hook in hooks:
            f.cpu.hook_del(hook)
    return writes


@pytest.mark.parametrize('pause_replay', [False, True])
def test_original_native_stop_store_creates_one_passive_request_without_input(native_stop_fixture, pause_replay):
    f = native_stop_fixture
    writes = execute_native_stop(f, pause_replay=pause_replay)
    expected = bytearray(f.low)
    expected[STOP_BYTE] = 1  # Expected difference, not a guest-memory write.
    assert bytes(f.cpu.mem_read(0, len(f.low))) == expected
    assert bytes(f.cpu.mem_read(0x40000000, len(f.sram))) == f.sram
    assert writes == [(STOP_BYTE, 1, 1, STOP_PC)]
    state = f.owner.snapshot()
    assert state['recorded_native_stop_requests'] == 1
    assert state['invalidating_stop_write'] is None
    assert state['issued_notifications'] == 0 and f.pulses == []
    f.clock['now'] += 100000
    assert not f.owner.advance() and f.pulses == []


def test_seven_proposed_notifications_execute_native_cirq_hisr_task_and_queue_shutdown(native_stop_fixture):
    """Isolated synthetic device/exception convention; no live input or UI claim.

    Actual ordinary pre-store bytes and native code are unchanged. Only the
    candidate's documented virtual reads and IRQ pulses are supplied. A chosen
    architectural IRQ stack is a fixture, not a full banked-CPU checkpoint.
    No software callback is invoked from Python and no RAM value is patched.
    """
    f, cpu = native_stop_fixture, native_stop_fixture.cpu
    controller = InterruptController(reset_mask=f.diagnostic['interrupts']['mask'],
                                     reset_mode=f.diagnostic['interrupts']['mode'])
    controller.config = {int(k): v for k, v in f.diagnostic['interrupts']['config'].items()}
    # Bind the real fixture controller at construction, before the real stop
    # store. No observer or notification callback is attached retrospectively.
    class Pulses(list):
        def append(self, tick):
            super().append(tick)
            controller.request(31)
    pulses = Pulses()
    kwargs = dict(f.kwargs, on_irq=lambda: pulses.append(f.clock['now']))
    f.owner = VirtualWTStopService(f.image, **kwargs)
    execute_native_stop(f)
    f.owner.enabled = True
    backing = {int(k, 16): value for k, value in
               json.loads((f.root / 'board-config-authored.json').read_text()).items()}
    accesses, hits, progress = [], [], []
    run = {'predicate': lambda: False, 'interrupt': False, 'stopped': False}

    def read(cpu, offset, width, base):
        address, pc = base + offset, cpu.reg_read(arm.UC_ARM_REG_PC)
        value = f.owner.read_override(address, width, pc=pc, sp=cpu.reg_read(arm.UC_ARM_REG_SP))
        if value is None:
            if base == 0x80020000:
                value = controller.read(address, width)
            elif (address, width) == (0x80000114, 2):
                value = backing[address]  # Existing selected request-shadow policy.
            elif (address, width) == (0x80200000, 2):
                value = f.diagnostic['tdma_clock']['counter']  # Frozen isolated timing fixture.
            else:
                raise AssertionError(f'Unowned synthetic-fixture read {address:08X}/{width} at {pc:08X}')
        accesses.append(('read', address, width, value, pc))
        return value

    def write(cpu, offset, width, value, base):
        address, pc = base + offset, cpu.reg_read(arm.UC_ARM_REG_PC)
        accesses.append(('write', address, width, value, pc))
        if f.owner.write_override(address, width, value, pc=pc, sp=cpu.reg_read(arm.UC_ARM_REG_SP)):
            return
        if base == 0x80020000:
            controller.write(address, width, value)
        elif (address, width, value) == (0x80000114, 2, 0):
            backing[address] = value
        elif (address, width, value) == (0x80040008, 2, 0x1971):
            pass  # Existing native watchdog restart output.
        elif width == 2 and any(begin <= address < end for begin, end in DATA_SLICES):
            f.words[address] = value  # Actual MCU store only; no DSP read values seeded here.
            if address == CONTROL:
                f.parents['virtual_initial_playback_ack']['invalidating_native_write'] = dict(
                    address=address, width=width, value=value, pc=pc)
        else:
            raise AssertionError(f'Unowned synthetic-fixture write {address:08X}/{width}={value:X} at {pc:08X}')

    for base in (0x80000000, 0x80020000, 0x80040000, 0x80200000, 0x80320000,
                 0x50000000, 0x58000000):
        cpu.mmio_map(base, 0x1000, read, base, write, base)

    def observer(cpu, pc, width, user):
        f.clock['now'] += 1
        if pc in f.owner.hook_pcs:
            f.owner.observe_native_instruction(pc)
        if pc in (0x080E9BAC, 0x080F1090, 0x080E9418, 0x080DCBB0,
                  0x080DCD14, 0x0813D36C, 0x081CA38C):
            hits.append(pc)
        if run['predicate']():
            run['stopped'] = True
            cpu.emu_stop()
        elif controller.can_deliver and not cpu.reg_read(arm.UC_ARM_REG_CPSR) & 0x80:
            run['interrupt'] = True
            cpu.emu_stop()

    def ordinary_store(cpu, access, address, width, value, user):
        f.owner.observe_native_store(address, width, value,
            pc=cpu.reg_read(arm.UC_ARM_REG_PC), sp=cpu.reg_read(arm.UC_ARM_REG_SP))

    cpu.hook_add(UC_HOOK_CODE, observer)
    cpu.hook_add(UC_HOOK_MEM_WRITE, ordinary_store, begin=STOP_BYTE, end=STOP_BYTE)
    original_cpsr = cpu.reg_read(arm.UC_ARM_REG_CPSR)
    cpu.reg_write(arm.UC_ARM_REG_CPSR, 0x92)
    cpu.reg_write(arm.UC_ARM_REG_SP, 0x400053AC)  # Explicit isolated architectural fixture.
    cpu.reg_write(arm.UC_ARM_REG_CPSR, original_cpsr)

    def execute_until(predicate):
        run.update(predicate=predicate, interrupt=False, stopped=False)
        for _ in range(64):
            if controller.can_deliver and not cpu.reg_read(arm.UC_ARM_REG_CPSR) & 0x80:
                saved, pc = cpu.reg_read(arm.UC_ARM_REG_CPSR), cpu.reg_read(arm.UC_ARM_REG_PC)
                cpu.reg_write(arm.UC_ARM_REG_CPSR, (saved & ~0x3F) | 0x92)
                cpu.reg_write(arm.UC_ARM_REG_SPSR, saved)
                cpu.reg_write(arm.UC_ARM_REG_LR, pc + 4)
                cpu.reg_write(arm.UC_ARM_REG_PC, 0x40000D78)
            run['interrupt'] = False
            pc, cpsr = cpu.reg_read(arm.UC_ARM_REG_PC), cpu.reg_read(arm.UC_ARM_REG_CPSR)
            cpu.emu_start(pc | (1 if cpsr & 0x20 else 0), 0, count=100000)
            if run['stopped']:
                return
            assert run['interrupt'], 'isolated fixture stopped without the expected native boundary'
        pytest.fail('native notification did not reach its bounded expected software boundary')

    for event in range(1, 8):
        f.clock['now'] = max(f.clock['now'] + 1, f.owner.next_deadline())
        assert f.owner.advance()
        execute_until(lambda event=event: f.owner._completed == event)
        progress.append((bytes(cpu.mem_read(0x12748, 2)), bytes(cpu.mem_read(0x6B63C, 2))))
    execute_until(lambda: cpu.reg_read(arm.UC_ARM_REG_PC) == 0x080D9FE8
                  and bytes(cpu.mem_read(0x45BB4, 8)) == b'\x02\0\0\0\x01\0\0\0')
    assert len(pulses) == 7
    assert progress == [(b'\x05\0', bytes((head, 4))) for head in (0, 1, 2, 3, 4, 4, 4)]
    assert hits.count(0x080E9BAC) == hits.count(0x080F1090) == hits.count(0x080DCBB0) == 7
    assert hits.count(0x080DCD14) == 2 and 0x0813D36C in hits and 0x081CA38C in hits
    assert f.words[CONTROL] == 3  # The native CPU authored it; input0 did not overwrite it.
    assert bytes(cpu.mem_read(0x45BC4, 8)) == b'\xF5\x97\x0D\x08\0\0\0\0'
    assert not f.owner.snapshot()['native_state2_observed']
    assert f.owner.next_deadline() is None
    assert [row[3] for row in accesses if row[0] == 'read' and row[1] == CONTROL] == [2] * 6 + [0]
    assert [row[3] for row in accesses if row[0] == 'read' and row[1] == 0x58000008] == [19] * 7
    # This test intentionally ends at the real queued frame-work wait. It
    # does not generate a TDMA frame, drain the queue or claim software state2.


def test_actual_approved_native_vbi839_store_preserves_all_seven_inputs_and_guest_memory(wt_image):
    capture = os.environ.get('OT208_WT_STOP_VBI_CHECKPOINT')
    if not capture:
        pytest.skip('complete actual seven-event native VBI839 checkpoint is not configured')
    root = Path(capture)
    assert not (root / 'INVALID-CAPTURE.json').exists()
    diagnostic = json.loads((root / 'diagnostic.json').read_text())
    low, sram = (root / 'low-ram.bin').read_bytes(), (root / 'sram.bin').read_bytes()
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for address, size, data in ((0, 0x100000, low), (0x08000000, 0x400000, wt_image),
                                (0x40000000, 0xA000, sram)):
        cpu.mem_map(address, size)
        cpu.mem_write(address, data)
    cpu.reg_write(arm.UC_ARM_REG_CPSR, diagnostic['registers']['cpsr'])
    for register, value in zip(REGISTERS, diagnostic['registers']['registers']):
        cpu.reg_write(register, value)
    assert cpu.reg_read(arm.UC_ARM_REG_PC) == 0x080D9844
    words = {int(k, 16): value for k, value in
             json.loads((root / 'sherif-authored-words.json').read_text()).items()}
    clock, pulses, writes = diagnostic['device_clock_ticks'], [], []
    owner = VirtualWTStopService(wt_image, memory_read=cpu.mem_read,
        registers=lambda n: cpu.reg_read(REGISTERS[n]),
        initial_ack_snapshot=lambda: diagnostic['virtual_initial_playback_ack'],
        afe_start_snapshot=lambda: diagnostic['afe_pending_audio_start'],
        vbi_snapshot=lambda: diagnostic['vbi_pending_audio_notification'],
        analog_power_snapshot=lambda: diagnostic['analog_audio_power_request'],
        sherif_snapshot=lambda: diagnostic['known_mcu_sherif'],
        authored_word=lambda address: (words[address], 0xFFFF),
        device_clock=lambda: clock, on_irq=lambda: pulses.append('unexpected'))
    restore_captured_wt_state(owner, root)
    before = owner.snapshot()
    assert before['issued_notifications'] == before['completed_native_tick_events'] == 7
    assert before['captured_pending_vbi839'] is None
    assert low[0x45BAC:0x45BBC] == b'\0' * 8 + b'\x02\0\0\0' * 2
    assert low[0x45B78] == 1 and low[0x45B77] == 0
    # Raw D9048 loads this literal. Its STRB+4 targets45B78, not AM+4.
    assert wt_image[0xD9050:0xD9054] == b'\x74\x5B\x04\0'
    def unexpected_read(*args):
        raise AssertionError('the native VBI store must not read a response')
    def write(cpu, offset, width, value, user):
        address, pc = 0x80320000 + offset, cpu.reg_read(arm.UC_ARM_REG_PC)
        writes.append((address, width, value, pc))
        assert owner.write_override(address, width, value, pc=pc,
                                    sp=cpu.reg_read(arm.UC_ARM_REG_SP))
    cpu.mmio_map(0x80320000, 0x1000, unexpected_read, None, write, None)
    cpu.emu_start(0x080D9845, 0, count=1)
    after = owner.snapshot()
    assert cpu.reg_read(arm.UC_ARM_REG_PC) == 0x080D9846
    assert writes == [(0x80320004, 2, 0x839, 0x080D9844)]
    assert after['captured_pending_vbi839'] == dict(address=0x80320004, width=2,
                                                  value=0x839, pc=0x080D9844)
    assert after['virtual_inputs'] == before['virtual_inputs']
    assert after['request'] == before['request']
    assert after['issued_notifications'] == after['completed_native_tick_events'] == 7
    assert not after['native_state2_observed'] and pulses == []
    assert bytes(cpu.mem_read(0, len(low))) == low
    assert bytes(cpu.mem_read(0x40000000, len(sram))) == sram
    assert words[CONTROL] == 3
