"""Genuine fourth pre-stop plus isolated original seven-event execution."""
from copy import deepcopy
import json
import os
from pathlib import Path
import struct
from types import SimpleNamespace

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn import arm_const as arm

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.interrupts import InterruptController
from ot208.sherif import DATA_SLICES
from ot208.virtual_wt_stop_cycle import VirtualWTStopCycle, AM_BASE, PRODUCER, CONSUMER
from ot208.virtual_wt_stop_service import (STOP_PC, STOP_COMMIT_PC, STOP_BYTE, OBJECT, FRAME_SP,
    CONTROL, MAILBOX, STATUS, END_COMMIT)
from phoneemu.errors import Trap
from phoneemu.savestates import load_state


REGS = tuple(getattr(arm, 'UC_ARM_REG_R'+str(n)) for n in range(13))+(arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC)


@pytest.fixture(scope='module')
def actual():
    firmware, state = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_WT_STOP_CYCLE_STATE')
    if not firmware or not state:
        pytest.skip('external unlocked image and genuine fourth native pre-stop archive are required')
    # A historical proof must not acquire policies added to the launch profile.
    profile = OT208Profile(**json.loads(
        (Path(state).parent / 'diagnostic.json').read_text(encoding='utf-8'))['settings'])
    m = load_state(OT208Machine(firmware, profile), state)
    assert m.cpu.reg(15) == STOP_PC and m.instruction_clock() == 200748024 and m.device_clock() == 435961146
    assert m.diagnostic_memory_read(OBJECT, 2) == b'\x03\0'
    return m


@pytest.fixture
def fixture(actual):
    m, cpu = actual, Uc(UC_ARCH_ARM, UC_MODE_ARM)
    low, sram = m.diagnostic_memory_read(0, 0x100000), m.diagnostic_memory_read(0x40000000, 0xA000)
    for base, data in ((0, low), (0x08000000, m.firmware.data), (0x40000000, sram)):
        cpu.mem_map(base, len(data)); cpu.mem_write(base, data)
    cpu.reg_write(arm.UC_ARM_REG_CPSR, m.cpu.cpsr)
    for n, reg in enumerate(REGS): cpu.reg_write(reg, m.cpu.reg(n))
    stops = [deepcopy(getattr(m, n).snapshot()) for n in ('virtual_wt_stop_service', 'virtual_second_wt_stop_service', 'virtual_third_wt_stop_service')]
    starts = [deepcopy(getattr(m, n).snapshot()) for n in ('virtual_keytone_start', 'virtual_second_keytone_start', 'virtual_keytone_cycle')]
    sources = {n: deepcopy(getattr(m, n).snapshot()) for n in ('virtual_initial_playback_ack', 'afe_pending_audio_start',
        'vbi_pending_audio_notification', 'analog_audio_power_request', 'native_audio_programming_cycle')}
    words, authority = deepcopy(m.board.sherif.known_words), deepcopy(m.board.sherif.snapshot())
    clock, pulses = {'now': m.device_clock()}, []
    kwargs = dict(memory_read=cpu.mem_read, registers=lambda n: cpu.reg_read(REGS[n]),
        completed_stop_snapshots=tuple((lambda state=state: state) for state in stops),
        completed_start_snapshots=tuple((lambda state=state: state) for state in starts),
        initial_ack_snapshot=lambda: sources['virtual_initial_playback_ack'],
        programming_snapshot=lambda: sources['native_audio_programming_cycle'],
        afe_start_snapshot=lambda: sources['afe_pending_audio_start'],
        vbi_snapshot=lambda: sources['vbi_pending_audio_notification'],
        analog_power_snapshot=lambda: sources['analog_audio_power_request'], sherif_snapshot=lambda: authority,
        authored_word=lambda address: (words[address], 0xFFFF), device_clock=lambda: clock['now'],
        on_irq=lambda: pulses.append(clock['now']))
    return SimpleNamespace(cpu=cpu, machine=m, image=m.firmware.data, low=low, sram=sram, stops=stops,
        starts=starts, sources=sources, words=words, authority=authority, clock=clock, pulses=pulses,
        kwargs=kwargs, owner=VirtualWTStopCycle(m.firmware.data, **kwargs))


def request(f):
    def code(cpu, pc, width, user):
        assert f.owner.observe_native_instruction(pc)
        if pc == STOP_COMMIT_PC:
            cpu.emu_stop()
    def store(cpu, access, address, width, value, user):
        assert f.owner.observe_native_store(address, width, value,
            pc=cpu.reg_read(REGS[15]), sp=cpu.reg_read(REGS[13]))
        f.clock['now'] += 1
    hooks = (f.cpu.hook_add(UC_HOOK_CODE, code, begin=STOP_PC, end=STOP_COMMIT_PC),
        f.cpu.hook_add(UC_HOOK_MEM_WRITE, store, begin=STOP_BYTE, end=STOP_BYTE))
    try: f.cpu.emu_start(STOP_PC|1, 0, count=2)
    finally:
        for hook in hooks: f.cpu.hook_del(hook)


def test_actual_native_request_creates_separate_disabled_epoch_and_dynamic_slot7(fixture):
    f = fixture
    before = deepcopy((f.stops, f.starts, f.sources))
    request(f)
    state = f.owner.snapshot()
    assert state['cycle_serial'] == 4 and state['issued_notifications'] == 0
    assert state['request']['source'] == 'continuously-observed-native-stop-cycle'
    assert state['request']['am_cursor_before'] == 7 and state['request']['shutdown_slot'] == 0x45BF4
    assert state['enabled'] is False and not f.owner.advance() and not f.pulses
    assert (f.stops, f.starts, f.sources) == before
    expected = bytearray(f.low); expected[STOP_BYTE] = 1
    assert bytes(f.cpu.mem_read(0, len(expected))) == expected
    assert bytes(f.cpu.mem_read(0x40000000, len(f.sram))) == f.sram


@pytest.mark.parametrize('kind', ['old-budget', 'old-input', 'tone-budget', 'tone-token', 'tone-wait', 'tone-cursor',
    'program-cursor', 'program-epoch', 'am', 'queue', 'slot', 'asset', 'channels', 'ring', 'frame', 'code'])
def test_changed_fresh_source_or_old_evidence_cannot_create_input_credit(fixture, kind):
    f = fixture
    if kind == 'old-budget': f.stops[0]['issued_notifications'] = 6
    elif kind == 'old-input': f.stops[1]['virtual_inputs'][0]['control'] = 0
    elif kind == 'tone-budget': f.starts[0]['issued_test_inputs'] = 1
    elif kind == 'tone-token': f.starts[-1]['accepted_native_store'] = None
    elif kind == 'tone-wait': f.starts[-1]['native_sleep_return']['kernel_clock'] = 1895
    elif kind == 'tone-cursor': f.starts[-1]['observed_absolute_writes'] -= 1
    elif kind == 'program-cursor': f.sources['native_audio_programming_cycle']['observed_absolute_writes'] -= 1
    elif kind == 'program-epoch': f.sources['native_audio_programming_cycle']['cycle_serial'] = 3
    else:
        address = dict(am=PRODUCER, queue=0x45B7C, slot=0x45BF4, asset=0x1C9EC,
            channels=0x1C54C+0x234, ring=0x6B63C, frame=FRAME_SP+0x24, code=0x080E90CE)[kind]
        f.cpu.mem_write(address, bytes([bytes(f.cpu.mem_read(address, 1))[0]^1]))
    if kind == 'old-budget': assert not f.owner.observe_native_instruction(STOP_PC)
    else:
        with pytest.raises(Trap): f.owner.observe_native_instruction(STOP_PC)
    assert f.owner.snapshot()['request'] is None and not f.pulses


def test_missing_pre_store_cannot_adopt_held_stop1(fixture):
    f = fixture
    f.cpu.mem_write(STOP_BYTE, b'\1')  # Labelled malformed isolated future; never a runtime importer.
    f.cpu.reg_write(REGS[15], STOP_COMMIT_PC)
    assert not f.owner.observe_native_instruction(STOP_COMMIT_PC)
    assert f.owner.snapshot()['request'] is None


def test_retired_epoch_ignores_later_native_end_commit(fixture):
    f = fixture
    f.owner._end_store = True
    f.owner._invalid = {'reason': 'later actual native stop'}
    f.owner._read = lambda *args: pytest.fail('retired epoch inspected a later native queue')
    assert not f.owner.observe_native_instruction(END_COMMIT)


def test_seven_event_original_native_irq_hisr_task_and_shutdown_enqueue8(fixture):
    """Explicit virtual IRQ-stack/timing fixture; unchanged native software."""
    f, cpu, m = fixture, fixture.cpu, fixture.machine
    controller = InterruptController(reset_mask=m.interrupts.mask, reset_mode=m.interrupts.mode)
    controller.config = dict(m.interrupts.config)
    pulses = []
    def irq(): pulses.append(f.clock['now']); controller.request(31)
    f.owner = VirtualWTStopCycle(f.image, **(f.kwargs | dict(on_irq=irq)))
    request(f)
    f.owner.enabled = True
    backing, accesses = dict(m.board.config), []
    run = {'predicate': lambda: False, 'interrupted': False, 'stopped': False}
    def read(cpu, offset, width, base):
        address, pc = base+offset, cpu.reg_read(REGS[15])
        value = f.owner.read_override(address, width, pc=pc, sp=cpu.reg_read(REGS[13]))
        if value is None:
            if base == 0x80020000: value = controller.read(address, width)
            elif (address, width) == (0x80000114, 2): value = backing[address]
            elif (address, width) == (0x80200000, 2): value = m.tdma_clock.counter
            else: raise AssertionError(f'Unowned isolated read{address:08X}/{width}@{pc:08X}')
        accesses.append(('read', address, width, value, pc)); return value
    def write(cpu, offset, width, value, base):
        address, pc = base+offset, cpu.reg_read(REGS[15])
        accesses.append(('write', address, width, value, pc))
        if f.owner.write_override(address, width, value, pc=pc, sp=cpu.reg_read(REGS[13])): return
        if base == 0x80020000: controller.write(address, width, value)
        elif (address, width, value) == (0x80000114, 2, 0): backing[address] = value
        elif (address, width, value) == (0x80040008, 2, 0x1971): pass
        elif width == 2 and any(lo <= address < hi for lo, hi in DATA_SLICES):
            f.words[address] = value
            f.authority['counts']['writes'] += 1
            for tone in f.starts: tone['observed_absolute_writes'] += 1
            f.sources['native_audio_programming_cycle']['observed_absolute_writes'] += 1
            if address == CONTROL:
                row = dict(address=address, width=width, value=value, pc=pc)
                f.sources['virtual_initial_playback_ack']['invalidating_native_write'] = row
                for tone in f.starts: tone['invalidating_native_write'] = deepcopy(row)
        else: raise AssertionError(f'Unowned isolated write{address:08X}/{width}={value:X}@{pc:08X}')
    for base in (0x80000000, 0x80020000, 0x80040000, 0x80200000, 0x80320000, 0x50000000, 0x58000000):
        cpu.mmio_map(base, 0x1000, read, base, write, base)
    def observer(cpu, pc, size, user):
        f.clock['now'] += 1
        if pc in f.owner.hook_pcs: f.owner.observe_native_instruction(pc)
        if run['predicate'](): run['stopped'] = True; cpu.emu_stop()
        elif controller.can_deliver and not cpu.reg_read(arm.UC_ARM_REG_CPSR)&0x80:
            run['interrupted'] = True; cpu.emu_stop()
    def store(cpu, access, address, width, value, user):
        f.owner.observe_native_store(address, width, value, pc=cpu.reg_read(REGS[15]), sp=cpu.reg_read(REGS[13]))
    cpu.hook_add(UC_HOOK_CODE, observer)
    cpu.hook_add(UC_HOOK_MEM_WRITE, store, begin=STOP_BYTE, end=STOP_BYTE)
    cpu.hook_add(UC_HOOK_MEM_WRITE, store, begin=f.owner.ordinary_write_range[0], end=f.owner.ordinary_write_range[1])
    cpsr = cpu.reg_read(arm.UC_ARM_REG_CPSR)
    cpu.reg_write(arm.UC_ARM_REG_CPSR, 0x92); cpu.reg_write(arm.UC_ARM_REG_SP, 0x400053AC)
    cpu.reg_write(arm.UC_ARM_REG_CPSR, cpsr)
    def execute_until(predicate):
        run.update(predicate=predicate, stopped=False)
        for _ in range(64):
            if controller.can_deliver and not cpu.reg_read(arm.UC_ARM_REG_CPSR)&0x80:
                saved, pc = cpu.reg_read(arm.UC_ARM_REG_CPSR), cpu.reg_read(REGS[15])
                cpu.reg_write(arm.UC_ARM_REG_CPSR, (saved&~0x3F)|0x92)
                cpu.reg_write(arm.UC_ARM_REG_SPSR, saved); cpu.reg_write(arm.UC_ARM_REG_LR, pc+4)
                cpu.reg_write(REGS[15], 0x40000D78)
            run['interrupted'] = False
            pc, cpsr = cpu.reg_read(REGS[15]), cpu.reg_read(arm.UC_ARM_REG_CPSR)
            cpu.emu_start(pc|(1 if cpsr&0x20 else 0), 0, count=100000)
            if run['stopped']: return
            assert run['interrupted'], 'unexpected original native boundary'
        pytest.fail('finite native stop fixture exceeded its software boundary')
    for event in range(1, 8):
        f.clock['now'] = max(f.clock['now']+1, f.owner.next_deadline())
        assert f.owner.advance()
        execute_until(lambda event=event: f.owner._completed == event)
    execute_until(lambda: cpu.reg_read(REGS[15]) == 0x080D9FE8 and
        bytes(cpu.mem_read(PRODUCER, 8)) == struct.pack('<2I', 8, 7))
    assert len(pulses) == 7
    owned = {STATUS, 0x58000004, MAILBOX, 0x5800000A, 0x5800000C, CONTROL}
    assert len([r for r in accesses if r[0] == 'read' and r[1] in owned]) == 42
    assert [r[3] for r in accesses if r[0] == 'read' and r[1] == CONTROL] == [2]*6+[0]
    state = f.owner.snapshot()
    assert state['issued_notifications'] == state['completed_native_tick_events'] == 7
    assert state['native_shutdown_enqueue']['cursor_before'] == 7
    assert state['native_shutdown_enqueue']['cursor_after'] == 8
    assert state['native_shutdown_enqueue']['slot'] == 0x45BF4
    assert len(state['native_shutdown_stores']) == 3 and state['native_shutdown_dequeue'] is None
    assert bytes(cpu.mem_read(0x45BF4, 8)) == struct.pack('<2I', 0x080D97F5, 0)
    assert state['native_state2_observed'] is False and state['captured_pending_vbi839'] is None
    assert [s['issued_notifications'] for s in f.stops] == [7]*3
    assert [s['issued_test_inputs'] for s in f.starts] == [2]*3
