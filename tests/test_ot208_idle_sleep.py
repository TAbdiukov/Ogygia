"""Verified sleep blocks at post-store; only actual eligible IRQ metadata wakes."""
import hashlib
import os
import struct

import pytest

from ot208 import idle_sleep as sleep
from ot208.interrupts import InterruptController
from phoneemu.errors import Trap


def make_context(image):
    image = bytearray(image)
    low, sram = bytearray(0x100000), bytearray(0xA000)
    sram[sleep.HELPER - 0x40000000:sleep.HELPER - 0x40000000 + sleep.HELPER_SIZE] = image[
        sleep.HELPER_SOURCE - 0x08000000:sleep.HELPER_SOURCE - 0x08000000 + sleep.HELPER_SIZE]
    sp, tcb = 0x40007B9C, 0x29798
    struct.pack_into('<I', sram, sp - 0x40000000 + 0x24, sleep.SAVED_RETURN)
    struct.pack_into('<I', sram, sleep.CURRENT_TCB - 0x40000000, tcb)
    struct.pack_into('<I', sram, 0x6130, 2)
    struct.pack_into('<I', low, tcb + 0xC, 0x5441534B)
    low[tcb + 0x10:tcb + 0x18] = b'IDLE\0\0\0\0'
    low[tcb + 0x1A] = 255
    for offset, value in ((0x24, 0x400079E0), (0x30, 0x1F8), (0x5C, sleep.HELPER | 1)):
        struct.pack_into('<I', low, tcb + offset, value)
    regs = dict(enumerate([3, 0x80000100, 0, 3, 0x17, 0x13, 1, 0x4000612C,
        0, 0, 0x400079E0, 0x40007BD4, 0x080D6B31, sp, 0x080D6B3F, 0x40000F10]))
    state = {'time': 69920868}
    reads = []
    def read(address, size):
        reads.append((address, size))
        for base, data in ((0, low), (0x08000000, image), (0x40000000, sram)):
            if base <= address < address + size <= base + len(data):
                return bytes(data[address - base:address - base + size])
        raise AssertionError('sleep guard read a device/unbounded memory')
    args = dict(memory_read=read, registers=regs.__getitem__, clock=lambda: state['time'])
    model = sleep.MCUIdleSleep(image, enabled=True, **args)
    return dict(model=model, args=args, image=image, low=low, sram=sram, regs=regs,
                state=state, reads=reads, sp=sp, tcb=tcb)


@pytest.fixture
def context(monkeypatch):
    image = b'\xA5' * 0x400000
    monkeypatch.setattr(sleep, 'UNLOCKED_SHA256', hashlib.sha256(image).hexdigest())
    return make_context(image)


def request(context, value=3, **changes):
    pc = 0x40000F10 if value == 3 else 0x40000F16
    context['regs'][15] = pc
    context['regs'][0] = 3 if value == 3 else 0x80000100
    args = dict(address=sleep.ADDRESS, width=2, value=value, pc=pc, sp=context['sp'])
    args.update(changes)
    return context['model'].write_override(**args)


def commit(context, value=3, **changes):
    pc = 0x40000F12 if value == 3 else 0x40000F18
    context['regs'][15] = pc
    args = dict(r0=context['regs'][0], r1=context['regs'][1], r2=context['regs'][2],
                cpsr=0xF3, sp=context['sp'])
    args.update(changes)
    return context['model'].commit_instruction(pc, **args)


def enter(context, value=3):
    assert request(context, value)
    assert commit(context, value)
    return context['model']


def test_default_off_and_write_only_reads_never_consult_runtime_state(context):
    def unexpected(*args): pytest.fail('disabled sleep consulted state')
    model = sleep.MCUIdleSleep(context['image'], memory_read=unexpected, registers=unexpected, clock=unexpected)
    assert model.write_override(sleep.ADDRESS, 2, 3, pc=0x40000F10, sp=context['sp']) is False
    assert model.read_override(sleep.ADDRESS, 2) is None
    assert not model.wake({}) and not model.sleeping


@pytest.mark.parametrize('value', [1, 3])
def test_native_store_is_pending_until_exact_poststore_boundary_then_blocks(context, value):
    model = context['model']
    before = bytes(context['low']), bytes(context['sram'])
    assert request(context, value) and model.sequence_pending and not model.sleeping
    assert model.snapshot()['requests'] == 0 and model.snapshot()['last_request'] is None
    assert commit(context, value) and model.sleeping and not model.sequence_pending
    assert model.snapshot()['requests'] == 1
    assert model.snapshot()['last_request']['stop_mcu']
    assert model.snapshot()['last_request']['stop_ahb'] == (value == 3)
    assert (bytes(context['low']), bytes(context['sram'])) == before
    assert not model.commit_instruction(0x1234)


@pytest.mark.parametrize('changes', [dict(width=1), dict(width=4), dict(width=True), dict(value=2),
    dict(value=4), dict(value=8), dict(value=True), dict(pc=0x40000F12), dict(pc=float(0x40000F10)),
    dict(sp=None), dict(sp=0x40007B9E), dict(sp=0x80000100)])
def test_sleep_accepts_no_other_width_dsp_stop_or_native_source(context, changes):
    with pytest.raises(Trap): request(context, **changes)
    assert not context['model'].sleeping and context['model'].requests == 0


@pytest.mark.parametrize('failure', ['helper', 'source', 'literal', 'caller', 'saved_return', 'tcb_ptr',
    'magic', 'name', 'priority', 'entry', 'stack', 'r1', 'r6', 'r7', 'state'])
def test_native_code_task_and_frame_proofs_are_required(context, failure):
    if failure in ('helper', 'literal', 'saved_return', 'tcb_ptr', 'state'):
        address = dict(helper=sleep.HELPER, literal=0x40000F40,
            saved_return=context['sp'] + 0x24, tcb_ptr=sleep.CURRENT_TCB, state=0x40006130)[failure]
        context['sram'][address - 0x40000000] ^= 1
    elif failure in ('source', 'caller'):
        context['image'][(sleep.HELPER_SOURCE if failure == 'source' else sleep.CALLER) - 0x08000000] ^= 1
    elif failure.startswith('r'): context['regs'][int(failure[1:])] ^= 1
    else:
        offset = dict(magic=0xC, name=0x10, priority=0x1A, entry=0x5C, stack=0x24)[failure]
        context['low'][context['tcb'] + offset] ^= 1 if failure != 'stack' else 0xFF
    with pytest.raises(Trap): request(context)
    assert context['model'].requests == 0


@pytest.mark.parametrize('failure', ['wrong_pc', 'sp', 'reg', 'r0', 'flags', 'code', 'task'])
def test_store_does_not_become_a_request_after_changed_poststore_context(context, failure):
    request(context)
    if failure == 'reg': context['regs'][8] ^= 1
    if failure == 'code': context['sram'][sleep.HELPER - 0x40000000] ^= 1
    if failure == 'task': context['low'][context['tcb'] + 0x10] = ord('X')
    args = dict(sp=context['sp'] + 4) if failure == 'sp' else (
        dict(r0=0) if failure == 'r0' else dict(cpsr=0x13) if failure == 'flags' else {})
    with pytest.raises(Trap):
        if failure == 'wrong_pc': context['model'].commit_instruction(0x40000F18, **args)
        else: commit(context, **args)
    assert context['model'].requests == 0 and context['model'].sequence_pending


def test_existing_zero_clear_delegates_but_cannot_run_while_cpu_blocked(context):
    model = context['model']
    assert model.write_override(sleep.ADDRESS, 2, 0, pc=0x08127032) is False
    assert model.write_override(sleep.ADDRESS + 2, 2, 3, pc=0) is False
    enter(context)
    with pytest.raises(Trap): request(context)
    with pytest.raises(Trap): model.write_override(sleep.ADDRESS, 2, 0, pc=0x08127032)


def test_actual_eligible_controller_request_wakes_without_cpu_flag_or_ack_mutation(context):
    model = enter(context)
    irq = InterruptController(reset_mask=0)
    irq.request(3)
    before_irq, before_regs = irq.snapshot(), dict(context['regs'])
    context['state']['time'] += 1234
    assert model.wake(irq.snapshot(), time=context['state']['time'])
    assert not model.sleeping and model.wakes == 1 and model.elapsed_sleep_ticks == 1234
    assert irq.snapshot() == before_irq and context['regs'] == before_regs
    assert model.snapshot()['last_request']['committed_cpsr'] == 0xF3
    assert model.snapshot()['last_wake']['hardware_lines'] == [3]
    assert not model.wake(irq.snapshot())  # No second wake is manufactured.
    first = model.snapshot()['first_request']
    enter(context, 1)
    assert model.snapshot()['first_request'] == first and model.requests == 2


def test_masked_or_in_service_controller_does_not_wake_until_real_eligibility(context):
    model = enter(context)
    irq = InterruptController()
    irq.request(0)
    assert not model.wake(irq.snapshot()) and model.sleeping
    irq.write(irq.base + 0x20, 4, 1)
    assert irq.read(irq.base + 0x40, 4) == 0  # Claimed source remains in service.
    irq.request(1)
    irq.write(irq.base + 0x20, 4, 2)
    assert not model.wake(irq.snapshot())
    irq.write(irq.base + 0x2C, 4, 1)
    assert model.wake(irq.snapshot())


@pytest.mark.parametrize('failure', ['mask', 'request_formula', 'eligibility', 'active', 'time', 'backwards'])
def test_wake_needs_consistent_actual_controller_and_device_time(context, failure):
    model = enter(context)
    irq = InterruptController(reset_mask=0)
    irq.request(0)
    state = irq.snapshot()
    if failure == 'mask': state['mask'] = False
    elif failure == 'request_formula': state['requests'] = 0
    elif failure == 'eligibility': state['can_deliver'] = False
    elif failure == 'active': state['active'] = 32
    elif failure == 'backwards': context['state']['time'] -= 1
    with pytest.raises(Trap):
        model.wake(state, time=context['state']['time'] + 1 if failure == 'time' else None)
    assert model.sleeping and model.wakes == 0


@pytest.mark.parametrize('value', [1, 3])
def test_external_actual_native_halfword_sleep_store_commits_before_cpu_stops(value):
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path: pytest.skip('external unlocked firmware is not configured')
    from ot208.variant import load_unlocked
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_MEM_WRITE, UC_HOOK_CODE
    import unicorn.arm_const as arm
    context = make_context(load_unlocked(path)[0].data)
    request(context, value)  # Establish the independently verified fixture register values.
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for address, data in ((0, context['low']), (0x08000000, context['image']), (0x40000000, context['sram'])):
        cpu.mem_map(address, len(data)); cpu.mem_write(address, bytes(data))
    cpu.mem_map(0x80000000, 0x1000)
    ids = [getattr(arm, 'UC_ARM_REG_R' + str(n)) for n in range(13)]
    ids += [arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC]
    for n, data in context['regs'].items(): cpu.reg_write(ids[n], data)
    cpu.reg_write(arm.UC_ARM_REG_CPSR, 0xF3)
    model = sleep.MCUIdleSleep(context['image'], memory_read=cpu.mem_read,
        registers=lambda n: cpu.reg_read(ids[n]), clock=lambda: context['state']['time'], enabled=True)
    stores = []
    def written(cpu, access, address, size, data, user):
        assert model.write_override(address, size, data, pc=cpu.reg_read(ids[15]), sp=cpu.reg_read(ids[13]))
        assert not model.sleeping and model.requests == 0
        stores.append((address, size, data))
    def code(cpu, pc, size, user):
        if model.sequence_pending:
            assert model.commit_instruction(pc, r0=cpu.reg_read(ids[0]), r1=cpu.reg_read(ids[1]),
                r2=cpu.reg_read(ids[2]), cpsr=cpu.reg_read(arm.UC_ARM_REG_CPSR), sp=cpu.reg_read(ids[13]))
            cpu.emu_stop()
    cpu.hook_add(UC_HOOK_MEM_WRITE, written)
    cpu.hook_add(UC_HOOK_CODE, code)
    pc, post = (0x40000F10, 0x40000F12) if value == 3 else (0x40000F16, 0x40000F18)
    cpu.emu_start(pc | 1, 0, count=2)
    assert stores == [(sleep.ADDRESS, 2, value)]
    assert cpu.reg_read(ids[15]) == post and model.sleeping and model.requests == 1
    assert cpu.mem_read(sleep.ADDRESS, 2) == struct.pack('<H', value)  # Isolated bus fixture, not physical WO readback.
