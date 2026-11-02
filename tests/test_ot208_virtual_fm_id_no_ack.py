"""Prepared final FM ID address failures; no whole-phone acceptance claim."""
from collections import deque
from copy import deepcopy
import hashlib
import os
import struct

import pytest

from ot208 import virtual_fm_id_no_ack as model
from phoneemu.errors import Trap


SP = 0x2938C


def context(image, *, enabled=True):
    low, sram, live = bytearray(0x100000), bytearray(0xA000), bytearray(image)
    def word(address, value): struct.pack_into('<I', low, address, value)
    struct.pack_into('<I', sram, 0x6594, 0x29490)
    for off, value in ((0xC, 0x5441534B), (0x24, model.STACK),
                       (0x30, model.STACK_SIZE), (0x5C, model.TASK_ENTRY)):
        word(0x29490 + off, value)
    low[0x294A0:0x294A4] = b'MMI\0'
    fields = {0x14: 0xFFFFFFFF, 0x18: 0x08231B78, 0x1C: 0x08231B79,
        0x20: 0x20, 0x24: model.CALLER, 0x2C: 0, 0x30: SP + 0x6C,
        0x34: 0x20, 0x38: 0x21, 0x3C: 0x08190809, 0x40: 1,
        0x44: 0x20, 0x48: SP + 0x68, 0x4C: SP + 0x6C, 0x50: 1,
        0x54: SP + 0x78, 0x64: 0x08122E1B, 0x68: 6, 0x6C: 0,
        0x74: 0x08122FBD, 0x7C: 0xFF, 0x84: 0x081A5505,
        0x94: 0x08079A57, 0x9C: 0x08079A13}
    for off, value in fields.items(): word(SP + off, value)
    low[SP + 0x88] = 0xFA
    low[model.MUTEX_STATE] = 1
    word(model.MUTEX_STATE + 4, 0x30000)
    regs = [model.ADDRESS, 13, 0x801200C0, 0x2000, 46, 0, 0x082305DC,
        0x40644, 0, 0, model.STACK, model.STACK + model.STACK_SIZE - 4,
        0, SP, model.CALLER, model.READ_PC]
    gpio = dict(registers={0x80120020: 0x2000, 0x801200E0: 0x2000,
        0x801200A0: 0, 0x801201A0: 5}, inputs={0x80120100: 0, 0x80120110: 0},
        accepted_writes=100, write_counter_origin='from-construction')
    legacy = dict(enabled=True, firmware_sha256=model.UNLOCKED_SHA256, sequence_pending=False,
        admitted_reads=2625, completed_masks=2625, fully_sampled_commands=375,
        native_command_limit=375, startup_rmw_probes_enabled=True,
        remaining_startup_probes_enabled=True, physical_known_mask=0)
    history = [dict(address=a, width=w, value=v, pc=pc, direction='write')
        for a, w, v, pc in model.ADDRESS_WRITE_TAIL]
    def read(address, size):
        for base, data in ((0, low), (0x40000000, sram), (0x08000000, live)):
            if base <= address < address + size <= base + len(data):
                return bytes(data[address - base:address - base + size])
        raise AssertionError('proof tried a device or unbounded source')
    args = dict(memory_read=read, registers=lambda n: regs[n], gpio_snapshot=lambda: deepcopy(gpio),
        mmio_history=lambda: deepcopy(history), legacy_snapshot=lambda: deepcopy(legacy))
    return dict(model=model.VirtualFMIDNoAck(image, enabled=enabled, **args), args=args,
        low=low, sram=sram, live=live, regs=regs, gpio=gpio, history=history, legacy=legacy)


@pytest.fixture
def c(monkeypatch):
    image = bytearray(b'\xA5' * 0x400000)
    image[0x231B78:0x231B7A] = b'\xAD\xAE'
    image = bytes(image)
    monkeypatch.setattr(model, 'UNLOCKED_SHA256', hashlib.sha256(image).hexdigest())
    return context(image)


def issue(c, **changes):
    fields = dict(address=model.ADDRESS, width=2, pc=model.READ_PC, sp=SP)
    fields.update(changes)
    return c['model'].read_override(**fields)


def complete(c):
    for index, pc in enumerate(model.PATH):
        c['regs'][0] = (model.BIT_MASK, model.BIT_MASK, model.BIT_MASK, 1, 0x80000000, 1)[index]
        c['regs'][4], c['regs'][15] = 46 if index == 0 else 14, pc
        c['model'].observe_instruction(pc, r0=c['regs'][0], r1=c['regs'][1], r2=c['regs'][2],
            cpsr=(0x80000033, 0x20000033, 0x20000033, 0x33, 0x80000033, 0x33)[index], sp=SP)


def prepare(c, attempt):
    struct.pack_into('<I', c['low'], SP + 0x2C, attempt)
    c['regs'][:5] = [model.ADDRESS, 13, 0x801200C0, 0x2000, 46]
    c['regs'][15] = model.READ_PC
    if attempt: c['gpio']['accepted_writes'] += len(model.ADDRESS_WRITE_TAIL)


def test_default_off_delegates_initial_legacy_context_and_pure_preflight(c):
    disabled = model.VirtualFMIDNoAck(bytes(c['live']), **c['args'])
    assert disabled.read_override(model.ADDRESS, 2, pc=model.READ_PC, sp=SP) is None
    before = c['model'].snapshot(), bytes(c['low']), deepcopy(c['gpio'])
    c['model']._request(SP)
    assert before == (c['model'].snapshot(), bytes(c['low']), c['gpio'])
    c['regs'][14] = 0x080DB9E9
    assert issue(c) is None
    assert not c['model'].snapshot()['admitted_reads']


def test_six_fresh_attempts_preserve_legacy_completion_and_immutable_records(c):
    legacy = deepcopy(c['legacy'])
    for attempt in range(6):
        prepare(c, attempt)
        assert issue(c) == model.BIT_MASK
        complete(c)
        assert c['model'].snapshot()['completed_masks'] == attempt + 1
    assert c['legacy'] == legacy and c['low'][SP + 0x6C] == 0
    state = c['model'].snapshot()
    state['records'][0]['virtual_pin46'] = 0
    assert c['model'].snapshot()['records'][0]['virtual_pin46'] == 1
    prepare(c, 6)
    with pytest.raises(Trap, match='six ordered'): issue(c)
    assert c['model'].snapshot()['admitted_reads'] == 6


@pytest.mark.parametrize('bad', ['width', 'task', 'caller_frame', 'retry', 'address', 'buffer',
    'count', 'upper_caller', 'top_byte', 'mutex', 'mutex_pointer', 'legacy_count', 'legacy_pending',
    'legacy_mode', 'waveform', 'gpio_direction', 'gpio_input', 'code', 'pins'])
def test_unproved_generic_id_context_remains_diagnostic(c, bad):
    options = {}
    if bad == 'width': options['width'] = 4
    elif bad == 'task': struct.pack_into('<I', c['sram'], 0x6594, 0x24860)
    elif bad == 'caller_frame': struct.pack_into('<I', c['low'], SP + 0x3C, 0x08190815)
    elif bad == 'retry': struct.pack_into('<I', c['low'], SP + 0x2C, 1)
    elif bad == 'address': struct.pack_into('<I', c['low'], SP + 0x44, 0x21)
    elif bad == 'buffer': c['low'][SP + 0x6C] = 0x80
    elif bad == 'count': struct.pack_into('<I', c['low'], SP + 0x50, 2)
    elif bad == 'upper_caller': struct.pack_into('<I', c['low'], SP + 0x94, 0x08079A13)
    elif bad == 'top_byte': c['low'][SP + 0x88] = 0
    elif bad == 'mutex': c['low'][model.MUTEX_STATE] = 0
    elif bad == 'mutex_pointer': struct.pack_into('<I', c['low'], model.MUTEX_STATE + 4, 0)
    elif bad == 'legacy_count': c['legacy']['completed_masks'] -= 1
    elif bad == 'legacy_pending': c['legacy']['sequence_pending'] = True
    elif bad == 'legacy_mode': c['legacy']['remaining_startup_probes_enabled'] = False
    elif bad == 'waveform': c['history'][-4]['value'] ^= 1
    elif bad == 'gpio_direction': c['gpio']['registers'][0x80120020] |= 0x4000
    elif bad == 'gpio_input': c['gpio']['inputs'][model.ADDRESS] = 0x4000
    elif bad == 'code': c['live'][0x1AAAE4] ^= 1
    else: c['live'][0x231B78] ^= 1
    before = c['model'].snapshot()
    with pytest.raises(Trap): issue(c, **options)
    assert c['model'].snapshot() == before


@pytest.mark.parametrize('bad', ['pc', 'scalar', 'flags', 'frame', 'gpio', 'legacy', 'write'])
def test_other_unknown_lanes_cannot_escape_pending_extraction(c, bad):
    assert issue(c) == model.BIT_MASK
    c['regs'][15] = model.PATH[0]
    c['regs'][0] = model.BIT_MASK
    fields = dict(pc=model.PATH[0], r0=model.BIT_MASK, r1=c['regs'][1],
        r2=c['regs'][2], cpsr=0x80000033, sp=SP)
    if bad == 'write':
        with pytest.raises(Trap): c['model'].observe_guest_write(0x1234, 1, 0, pc=model.PATH[0])
        return
    if bad == 'pc': fields['pc'] += 2
    elif bad == 'scalar': fields['r0'] ^= 1
    elif bad == 'flags': fields['cpsr'] ^= 0x20000000
    elif bad == 'frame': c['low'][SP] ^= 1
    elif bad == 'gpio': c['gpio']['accepted_writes'] += 1
    else: c['legacy']['admitted_reads'] -= 1
    with pytest.raises(Trap): c['model'].observe_instruction(**fields)
    assert c['model'].sequence_pending and not c['model'].snapshot()['completed_masks']


def test_each_attempt_needs_fresh_native_waveform_not_a_reset_retry_counter(c):
    assert issue(c) == model.BIT_MASK
    complete(c)
    prepare(c, 1)
    c['gpio']['accepted_writes'] -= len(model.ADDRESS_WRITE_TAIL)
    with pytest.raises(Trap, match='fresh complete'): issue(c)
    assert c['model'].snapshot()['admitted_reads'] == 1


def test_native_generic_id_loop_executes_six_address_failures_without_receiving_tuner_data():
    """Explicit post-lock frame; stop before mutex release, no callee stubs."""
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path: pytest.skip('external unlocked firmware is not configured')
    from ot208.variant import load_unlocked
    from ot208.gpio import GPIO
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
    import unicorn.arm_const as ar
    image = load_unlocked(path)[0].data
    c, cpu, gpio = context(image), Uc(UC_ARCH_ARM, UC_MODE_ARM), GPIO()
    for address, value in c['gpio']['registers'].items(): gpio.registers[address] = value
    for base, size, data in ((0, 0x100000, c['low']), (0x40000000, 0xA000, c['sram']),
        (0x08000000, 0x400000, image), (0x80120000, 0x1000, bytes(0x1000))):
        cpu.mem_map(base, size); cpu.mem_write(base, bytes(data))
    ids = [getattr(ar, f'UC_ARM_REG_R{n}') for n in range(13)] + [ar.UC_ARM_REG_SP, ar.UC_ARM_REG_LR, ar.UC_ARM_REG_PC]
    for n, value in {4: 0, 5: SP + 0x6C, 6: 0x20, 7: 0x21, 10: model.STACK,
        11: model.STACK + model.STACK_SIZE - 4, 13: SP + 0x40, 14: 0x08122E1B}.items():
        cpu.reg_write(ids[n], value)
    history, stops, branches, stores, finished = deque(maxlen=128), [], [], [], []
    m = model.VirtualFMIDNoAck(image, memory_read=cpu.mem_read,
        registers=lambda n: cpu.reg_read(ids[n]), gpio_snapshot=gpio.snapshot,
        mmio_history=lambda: list(history), legacy_snapshot=lambda: deepcopy(c['legacy']), enabled=True)
    def read(uc, access, address, size, value, user):
        pc = cpu.reg_read(ids[15])
        result = m.read_override(address, size, pc=pc, sp=cpu.reg_read(ids[13]))
        if result is None: result = gpio.read(address, size)
        cpu.mem_write(address, result.to_bytes(size, 'little'))
        history.append(dict(address=address, width=size, value=result, pc=pc, direction='read'))
    def write(uc, access, address, size, value, user):
        pc = cpu.reg_read(ids[15])
        if m.sequence_pending: m.observe_guest_write(address, size, value, pc=pc)
        if 0x80120000 <= address < 0x80121000:
            gpio.write(address, size, value)
            history.append(dict(address=address, width=size, value=value, pc=pc, direction='write'))
        else: stores.append((address, size, value, pc))
    def code(uc, pc, size, user):
        if m.sequence_pending:
            m.observe_instruction(pc, r0=cpu.reg_read(ids[0]), r1=cpu.reg_read(ids[1]),
                r2=cpu.reg_read(ids[2]), cpsr=cpu.reg_read(ar.UC_ARM_REG_CPSR), sp=cpu.reg_read(ids[13]))
        if pc == 0x08190808: branches.append(cpu.reg_read(ids[0]))
        if pc == 0x08100D90: stops.append(pc)
        assert pc != 0x081AAA8C, 'address failure must not enter the native receive-byte routine'
        if pc == 0x08190834: finished.append(pc); cpu.emu_stop()
    cpu.hook_add(UC_HOOK_MEM_READ, read, begin=0x80120000, end=0x80120FFF)
    cpu.hook_add(UC_HOOK_MEM_WRITE, write)
    cpu.hook_add(UC_HOOK_CODE, code)
    cpu.reg_write(ar.UC_ARM_REG_CPSR, 0x33)
    cpu.emu_start(0x081907FF, 0, count=50000)
    assert finished == [0x08190834] and cpu.reg_read(ids[4]) == 6
    assert branches == [1] * 6 and stops == [0x08100D90] * 6
    assert m.snapshot()['admitted_reads'] == m.snapshot()['completed_masks'] == 6
    assert bytes(cpu.mem_read(SP + 0x6C, 1)) == b'\0'
    assert not any(address <= SP + 0x6C < address + size for address, size, _, _ in stores)
    assert bytes(cpu.mem_read(0x08000000, 0x400000)) == image
    assert gpio.inputs == {0x80120100: 0, 0x80120110: 0}


def test_native_generic_mask_discards_all_other_32768_din_lane_combinations():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path: pytest.skip('external unlocked firmware is not configured')
    from ot208.variant import load_unlocked
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM
    import unicorn.arm_const as ar
    image = load_unlocked(path)[0].data
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    cpu.mem_map(0x08000000, len(image))
    cpu.mem_write(0x08000000, image)
    cpu.reg_write(ar.UC_ARM_REG_LR, model.CALLER)
    for scalar in range(0x10000):
        if not scalar & model.BIT_MASK: continue
        cpu.reg_write(ar.UC_ARM_REG_R0, scalar)
        cpu.reg_write(ar.UC_ARM_REG_R1, 0x76543210)
        cpu.reg_write(ar.UC_ARM_REG_R4, 46)
        cpu.reg_write(ar.UC_ARM_REG_CPSR, 0x80000033)
        cpu.emu_start(model.PATH[0] | 1, model.GATE_PC, count=10)
        assert cpu.reg_read(ar.UC_ARM_REG_R0) == 1
        assert cpu.reg_read(ar.UC_ARM_REG_R1) == 0x76543210
        assert cpu.reg_read(ar.UC_ARM_REG_R4) == 14
        assert cpu.reg_read(ar.UC_ARM_REG_LR) == model.CALLER
        assert cpu.reg_read(ar.UC_ARM_REG_CPSR) == 0x33
    assert bytes(cpu.mem_read(0x08000000, len(image))) == image
