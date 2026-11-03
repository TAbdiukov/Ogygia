"""Disabled second-stop candidate: genuine pre-store and explicit virtual fixtures.

Archives are loaded by the regular loader. The isolated seven-event test uses
unchanged ROM/RAM and native ISR/HISR/task code, but deliberately chosen IRQ
bank/timing conventions and test MMIO inputs. It is not live input, physical
DSP behavior, a complete architectural checkpoint replay or UI acceptance.
"""
import copy
from dataclasses import replace
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn import arm_const as arm

from ot208.machine import OT208Machine
from ot208.profile import load_profile
from ot208.interrupts import InterruptController
from ot208.sherif import DATA_SLICES
from ot208.virtual_second_wt_stop_service import VirtualSecondWTStopService
from ot208.virtual_wt_stop_service import STOP_PC, STOP_COMMIT_PC, STOP_BYTE, CONTROL
from phoneemu.errors import Trap
from phoneemu.savestates import load_state
from tests.test_ot208_virtual_wt_stop_native import REGISTERS

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope='module')
def actual_second_stop():
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    directory = os.environ.get('OT208_SECOND_WT_STOP_RUN')
    if not firmware or not directory:
        pytest.skip('external unlocked image and genuine second-stop archive run are required')
    root = Path(directory)
    historical = replace(load_profile(ROOT / 'profiles/ot208-unlocked.toml'),
        second_wt_stop_policy='strict', second_keytone_start_policy='strict', third_wt_stop_policy='strict',
        keytone_cycle_policy='strict')
    fresh = OT208Machine(firmware, historical)
    m = load_state(fresh, root / 'pre-store.ppst')
    assert m.cpu.reg(15) == STOP_PC and m.diagnostic_memory_read(STOP_BYTE, 1) == b'\0'
    assert m.virtual_wt_stop_service.snapshot()['issued_notifications'] == 7
    assert m.virtual_keytone_start.snapshot()['issued_test_inputs'] == 2
    return m


@pytest.fixture
def second_fixture(actual_second_stop):
    m = actual_second_stop
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    low = m.diagnostic_memory_read(0, 0x100000)
    sram = m.diagnostic_memory_read(0x40000000, 0xA000)
    image = m.firmware.data
    for address, size, data in ((0, len(low), low), (0x08000000, len(image), image),
                                (0x40000000, len(sram), sram)):
        cpu.mem_map(address, size)
        cpu.mem_write(address, data)
    cpu.reg_write(arm.UC_ARM_REG_CPSR, m.cpu.cpsr)
    for n, register in enumerate(REGISTERS): cpu.reg_write(register, m.cpu.reg(n))
    # Copy the genuine first owner, changing only fixture memory/register
    # callbacks. Its request/seven-input history is never reconstructed/reset.
    first = copy.copy(m.virtual_wt_stop_service)
    first._read = cpu.mem_read
    first._regs = lambda n: cpu.reg_read(REGISTERS[n])
    keytone = copy.deepcopy(m.virtual_keytone_start.snapshot())
    parents = {name: copy.deepcopy(getattr(m, name).snapshot()) for name in
               ('virtual_initial_playback_ack', 'afe_pending_audio_start',
                'vbi_pending_audio_notification', 'analog_audio_power_request')}
    words = copy.deepcopy(m.board.sherif.known_words)
    authority = copy.deepcopy(m.board.sherif.snapshot())
    clock, pulses = {'now': m.device_clock()}, []
    kwargs = dict(memory_read=cpu.mem_read, registers=lambda n: cpu.reg_read(REGISTERS[n]),
        first_wt_snapshot=first.snapshot, keytone_snapshot=lambda: keytone,
        initial_ack_snapshot=lambda: parents['virtual_initial_playback_ack'],
        afe_start_snapshot=lambda: parents['afe_pending_audio_start'],
        vbi_snapshot=lambda: parents['vbi_pending_audio_notification'],
        analog_power_snapshot=lambda: parents['analog_audio_power_request'],
        sherif_snapshot=lambda: authority,
        authored_word=lambda address: (words[address], 0xFFFF),
        device_clock=lambda: clock['now'], on_irq=lambda: pulses.append(clock['now']))
    owner = VirtualSecondWTStopService(image, **kwargs)
    return SimpleNamespace(cpu=cpu, low=low, sram=sram, image=image, first=first, keytone=keytone,
        parents=parents, words=words, authority=authority, clock=clock, pulses=pulses,
        kwargs=kwargs, owner=owner, machine=m)


def observe_native_request(f):
    writes = []
    def code(cpu, pc, width, user):
        if pc == STOP_PC:
            f.first.observe_native_instruction(pc)
            assert f.owner.observe_native_instruction(pc)
        elif pc == STOP_COMMIT_PC:
            f.clock['now'] += 1
            assert f.owner.observe_native_instruction(pc)
            cpu.emu_stop()
    def store(cpu, access, address, width, value, user):
        writes.append((address, width, value, cpu.reg_read(arm.UC_ARM_REG_PC)))
        f.first.observe_native_store(address, width, value, pc=STOP_PC)
        f.owner.observe_native_store(address, width, value, pc=STOP_PC,
                                    sp=cpu.reg_read(arm.UC_ARM_REG_SP))
    hooks = (f.cpu.hook_add(UC_HOOK_CODE, code, begin=STOP_PC, end=STOP_COMMIT_PC),
             f.cpu.hook_add(UC_HOOK_MEM_WRITE, store, begin=STOP_BYTE, end=STOP_BYTE))
    try:
        f.cpu.emu_start(STOP_PC | 1, 0, count=2)
    finally:
        for hook in hooks: f.cpu.hook_del(hook)
    return writes


def test_actual_native_second_store_creates_only_a_disabled_fresh_token(second_fixture):
    f = second_fixture
    old = f.first.snapshot()
    assert observe_native_request(f) == [(STOP_BYTE, 1, 1, STOP_PC)]
    expected = bytearray(f.low)
    expected[STOP_BYTE] = 1  # Expected native difference; never written by this assertion.
    assert bytes(f.cpu.mem_read(0, len(f.low))) == expected
    assert bytes(f.cpu.mem_read(0x40000000, len(f.sram))) == f.sram
    state = f.owner.snapshot()
    assert state['request']['source'] == 'continuously-observed-second-native-store'
    assert state['recorded_native_stop_requests'] == 1 and not state['enabled']
    assert state['issued_notifications'] == 0 and state['virtual_inputs'] == []
    f.clock['now'] += 10000
    assert not f.owner.advance() and f.owner.next_deadline() is None and not f.pulses
    assert f.owner.read_override(CONTROL, 2, pc=0x080DCBB6) is None
    assert f.first.snapshot()['request'] == old['request']
    assert f.first.snapshot()['virtual_inputs'] == old['virtual_inputs']
    assert f.keytone['issued_test_inputs'] == 2


def test_committed_flag_or_future_poll_cannot_create_missing_second_history(second_fixture):
    f = second_fixture
    f.cpu.mem_write(STOP_BYTE, b'\1')  # Deliberately malformed unit future; not runtime evidence.
    f.cpu.reg_write(arm.UC_ARM_REG_PC, STOP_COMMIT_PC)
    assert not f.owner.observe_native_instruction(STOP_COMMIT_PC)
    assert f.owner.snapshot()['recorded_native_stop_requests'] == 0
    assert not f.owner.advance() and not f.pulses


@pytest.mark.parametrize('address,data', [(0x1C9EC, bytes.fromhex('e4af2808')),
    (0x1C9F0, (0x3A6).to_bytes(4, 'little')), (0x1C54C + 0x234, b'\1\0\0\0'),
    (0x45BB4, b'\1\0\0\0'), (0x735C, b'1\0\0\0')])
def test_other_asset_channels_queue_or_editor_cannot_capture_second_request(second_fixture, address, data):
    f = second_fixture
    f.cpu.mem_write(address, data)  # Explicit negative fixture corruption.
    with pytest.raises(Trap): f.owner.observe_native_instruction(STOP_PC)
    assert f.owner.snapshot()['request'] is None and not f.pulses


def test_original_first_cycle_delegates_without_reading_second_context(second_fixture):
    f = second_fixture
    f.keytone['issued_test_inputs'] = 0
    f.keytone['start_reply'] = None
    f.owner._read = lambda *args: pytest.fail('first stop inspected second request context')
    assert not f.owner.observe_native_instruction(STOP_PC)
    assert f.owner.read_override(CONTROL, 2, pc=0x08188112) is None
    assert not f.owner.write_override(CONTROL, 2, 3, pc=0x080DCCA8)
    assert not f.owner.advance() and not f.pulses


@pytest.mark.parametrize('kind', ['first-budget', 'first-input', 'keytone-budget', 'keytone-request',
    'keytone-rewrite', 'cursor', 'wrong-pc'])
def test_missing_changed_or_unmatched_predecessors_cannot_create_credit(second_fixture, kind):
    f = second_fixture
    first_state = f.first.snapshot()
    if kind == 'first-budget': first_state['issued_notifications'] = 6
    elif kind == 'first-input': first_state['virtual_inputs'][0]['control'] = 0
    elif kind == 'keytone-budget': f.keytone['issued_test_inputs'] = 1
    elif kind == 'keytone-request': f.keytone['request']['source'] = 'held-poll'
    elif kind == 'keytone-rewrite': f.keytone['invalidating_native_write'] = {'value': 1}
    elif kind == 'cursor': f.keytone['observed_absolute_writes'] -= 1
    else: f.cpu.reg_write(arm.UC_ARM_REG_PC, STOP_PC + 2)
    f.owner._first = lambda: first_state
    if kind in ('first-budget', 'keytone-budget'):
        assert not f.owner.observe_native_instruction(STOP_PC)
    else:
        with pytest.raises(Trap): f.owner.observe_native_instruction(STOP_PC)
    assert f.owner.snapshot()['request'] is None and not f.pulses


@pytest.mark.parametrize('kind', ['width', 'pc', 'value', 'sp', 'replay'])
def test_native_store_shape_and_replay_are_guarded(second_fixture, kind):
    f = second_fixture
    assert f.owner.observe_native_instruction(STOP_PC)
    args = dict(address=STOP_BYTE, width=1, value=1, pc=STOP_PC, sp=f.cpu.reg_read(arm.UC_ARM_REG_SP))
    if kind == 'replay':
        assert f.owner.observe_native_store(**args)
        with pytest.raises(Trap): f.owner.observe_native_store(**args)
    else:
        args[{'width': 'width', 'pc': 'pc', 'value': 'value', 'sp': 'sp'}[kind]] += 1
        with pytest.raises(Trap): f.owner.observe_native_store(**args)
    assert f.owner.snapshot()['request'] is None and not f.pulses


def test_snapshot_is_detached_and_old_budgets_are_never_reset(second_fixture):
    f = second_fixture
    observe_native_request(f)
    expected = f.owner.snapshot()
    changed = f.owner.snapshot()
    changed['request']['parents']['first_stop'] = 'changed test-only copy'
    changed['virtual_inputs'].append({'not': 'a real input'})
    assert f.owner.snapshot() == expected
    assert f.first.snapshot()['issued_notifications'] == 7 and f.keytone['issued_test_inputs'] == 2


@pytest.mark.parametrize('kind', ['no-event', 'wrong-stage'])
def test_authoritative_output_preflight_cannot_relax_unproved_control3(second_fixture, kind):
    f = second_fixture
    observe_native_request(f)
    if kind == 'no-event':
        assert not f.owner.preflight_native_control_output(CONTROL, 2, 3, pc=0x080DCCA8)
    else:
        f.owner.enabled = True
        f.owner._event = 6  # Deliberately incomplete synthetic future; no real event supplied.
        with pytest.raises(Trap): f.owner.preflight_native_control_output(CONTROL, 2, 3, pc=0x080DCCA8)
    assert f.owner.snapshot()['captured_native_control3'] is None and not f.pulses


def test_seven_proposed_inputs_execute_native_second_irq_hisr_task_and_queue_shutdown(second_fixture):
    """Synthetic IRQ banks/timing only; actual native producer and software flow."""
    f, cpu = second_fixture, second_fixture.cpu
    m = f.machine
    controller = InterruptController(reset_mask=m.interrupts.mask, reset_mode=m.interrupts.mode)
    controller.config = dict(m.interrupts.config)
    pulses = []
    def irq():
        pulses.append(f.clock['now'])
        controller.request(31)
    f.owner = VirtualSecondWTStopService(f.image, **dict(f.kwargs, on_irq=irq))
    observe_native_request(f)
    f.owner.enabled = True  # Isolated deliberate virtual-policy test; never active profile input.
    backing, accesses, hits = dict(m.board.config), [], []
    run = {'predicate': lambda: False, 'interrupted': False, 'stopped': False}
    def read(cpu, offset, width, base):
        address, pc = base + offset, cpu.reg_read(arm.UC_ARM_REG_PC)
        value = f.owner.read_override(address, width, pc=pc, sp=cpu.reg_read(arm.UC_ARM_REG_SP))
        if value is None:
            if base == 0x80020000: value = controller.read(address, width)
            elif (address, width) == (0x80000114, 2): value = backing[address]
            elif (address, width) == (0x80200000, 2): value = m.tdma_clock.counter
            else: raise AssertionError(f'Unowned fixture read {address:08X}/{width} at {pc:08X}')
        accesses.append(('read', address, width, value, pc))
        return value
    def write(cpu, offset, width, value, base):
        address, pc = base + offset, cpu.reg_read(arm.UC_ARM_REG_PC)
        accesses.append(('write', address, width, value, pc))
        if f.owner.write_override(address, width, value, pc=pc, sp=cpu.reg_read(arm.UC_ARM_REG_SP)): return
        if base == 0x80020000: controller.write(address, width, value)
        elif (address, width, value) == (0x80000114, 2, 0): backing[address] = value
        elif (address, width, value) == (0x80040008, 2, 0x1971): pass  # Existing watchdog output.
        elif width == 2 and any(begin <= address < end for begin, end in DATA_SLICES):
            f.words[address] = value  # MCU stores only, never virtual input promotion.
            f.authority['counts']['writes'] += 1
            f.keytone['observed_absolute_writes'] += 1
            if address == CONTROL:
                record = dict(address=address, width=width, value=value, pc=pc)
                f.parents['virtual_initial_playback_ack']['invalidating_native_write'] = record
                f.keytone['invalidating_native_write'] = copy.deepcopy(record)
        else: raise AssertionError(f'Unowned fixture write {address:08X}/{width}={value:X} at {pc:08X}')
    for base in (0x80000000, 0x80020000, 0x80040000, 0x80200000, 0x80320000, 0x50000000, 0x58000000):
        cpu.mmio_map(base, 0x1000, read, base, write, base)
    def observer(cpu, pc, width, user):
        f.clock['now'] += 1
        if pc in f.owner.hook_pcs:
            f.first.observe_native_instruction(pc)
            f.owner.observe_native_instruction(pc)
        if pc in (0x080E9BAC, 0x080F1090, 0x080DCBB0, 0x080DCD14, 0x0813D36C): hits.append(pc)
        if run['predicate']():
            run['stopped'] = True
            cpu.emu_stop()
        elif controller.can_deliver and not cpu.reg_read(arm.UC_ARM_REG_CPSR) & 0x80:
            run['interrupted'] = True
            cpu.emu_stop()
    def store(cpu, access, address, width, value, user):
        pc, sp = cpu.reg_read(arm.UC_ARM_REG_PC), cpu.reg_read(arm.UC_ARM_REG_SP)
        f.first.observe_native_store(address, width, value, pc=pc, sp=sp)
        f.owner.observe_native_store(address, width, value, pc=pc, sp=sp)
    cpu.hook_add(UC_HOOK_CODE, observer)
    cpu.hook_add(UC_HOOK_MEM_WRITE, store, begin=STOP_BYTE, end=STOP_BYTE)
    cpsr = cpu.reg_read(arm.UC_ARM_REG_CPSR)
    cpu.reg_write(arm.UC_ARM_REG_CPSR, 0x92)
    cpu.reg_write(arm.UC_ARM_REG_SP, 0x400053AC)  # Explicit isolated IRQ-stack fixture.
    cpu.reg_write(arm.UC_ARM_REG_CPSR, cpsr)
    def execute_until(predicate):
        run.update(predicate=predicate, stopped=False)
        for _ in range(64):
            if controller.can_deliver and not cpu.reg_read(arm.UC_ARM_REG_CPSR) & 0x80:
                saved, pc = cpu.reg_read(arm.UC_ARM_REG_CPSR), cpu.reg_read(arm.UC_ARM_REG_PC)
                cpu.reg_write(arm.UC_ARM_REG_CPSR, (saved & ~0x3F) | 0x92)
                cpu.reg_write(arm.UC_ARM_REG_SPSR, saved)
                cpu.reg_write(arm.UC_ARM_REG_LR, pc + 4)
                cpu.reg_write(arm.UC_ARM_REG_PC, 0x40000D78)
            run['interrupted'] = False
            pc, cpsr = cpu.reg_read(arm.UC_ARM_REG_PC), cpu.reg_read(arm.UC_ARM_REG_CPSR)
            cpu.emu_start(pc | (1 if cpsr & 0x20 else 0), 0, count=100000)
            if run['stopped']: return
            assert run['interrupted'], 'unexpected native fixture boundary'
        pytest.fail('second-stop native fixture exceeded its finite software boundary')
    progress = []
    for event in range(1, 8):
        f.clock['now'] = max(f.clock['now'] + 1, f.owner.next_deadline())
        assert f.owner.advance()
        execute_until(lambda event=event: f.owner._completed == event)
        progress.append((bytes(cpu.mem_read(0x12748, 2)), bytes(cpu.mem_read(0x6B63C, 2))))
    execute_until(lambda: cpu.reg_read(arm.UC_ARM_REG_PC) == 0x080D9FE8
        and bytes(cpu.mem_read(0x45BB4, 8)) == b'\x04\0\0\0\x03\0\0\0')
    assert len(pulses) == 7 and progress == [(b'\x05\0', bytes((head, 4))) for head in (0, 1, 2, 3, 4, 4, 4)]
    assert hits.count(0x080E9BAC) == hits.count(0x080F1090) == hits.count(0x080DCBB0) == 7
    assert [row[3] for row in accesses if row[0] == 'read' and row[1] == CONTROL] == [2] * 6 + [0]
    assert f.words[CONTROL] == 3 and f.owner.snapshot()['issued_notifications'] == 7
    assert f.owner.snapshot()['native_state2_observed'] is False and f.owner.next_deadline() is None
    assert f.first.snapshot()['issued_notifications'] == 7 and f.keytone['issued_test_inputs'] == 2
    assert bytes(cpu.mem_read(0x45BD4, 8)) == bytes.fromhex('f5970d0800000000')
