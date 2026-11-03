"""Actual separate NVRAM deferred caller; helper provides no input word."""
from copy import deepcopy
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn import arm_const as arm

from ot208.variant import load_unlocked
from ot208 import receive_registered_task_deferred as deferred
from phoneemu.errors import Trap


REGS = tuple(getattr(arm, 'UC_ARM_REG_R' + str(n)) for n in range(13)) + (
    arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC)


@pytest.fixture(scope='module')
def evidence():
    firmware, archive = (os.environ.get(k) for k in ('OT208_UNLOCKED_FIRMWARE', 'OT208_REGISTERED_DEFERRED_STATE'))
    if not firmware or not archive:
        pytest.skip('external image and genuine registered deferred pre-read archive required')
    root = Path(archive).parent
    d = json.loads((root / 'next-boundary-diagnostic.json').read_text())
    assert (d['instruction_admissions'], d['device_clock_ticks'], d['registers']['registers'][15]) == (
        101223566, 112748648, 0x0818365E)
    assert d['virtual_receive_underflow']['issued_test_words'] == 9
    assert d['virtual_deferred_receive_underflow']['issued_test_words'] == 0
    return load_unlocked(firmware)[0].data, d, (root / 'low-ram.bin').read_bytes(), (root / 'sram.bin').read_bytes()


@pytest.fixture
def f(evidence):
    image, d, low, sram = evidence
    f = SimpleNamespace(image=image, regs=d['registers']['registers'][:], cpsr=d['registers']['cpsr'],
        low=bytearray(low), sram=bytearray(sram),
        initial=deepcopy(d['virtual_receive_underflow']['native_cold_receive_context']))
    def read(a, n):
        for base, data in ((0, f.low), (0x40000000, f.sram), (0x08000000, f.image)):
            if base <= a < a + n <= base + len(data): return bytes(data[a - base:a - base + n])
        pytest.fail('caller proof attempted a device/unbounded read')
    f.read = read
    f.owner = SimpleNamespace(_image=image, _ordinary=read,
        _u32=lambda a: int.from_bytes(read(a, 4), 'little'), _regs=lambda n: f.regs[n], _next=0)
    return f


def test_actual_callback_is_again_nvram_with_new_arm_saved_frame_not_old_drvhisr(f):
    before = bytes(f.low), bytes(f.sram), deepcopy(f.initial)
    proof = deferred.callback_context(f.owner, f.initial)
    assert proof['interrupted_task'] == 0x21F2C and proof['task_saved_sp'] == 0x21A2C
    assert proof['callee_saved_registers'] == [0x20B1, 0, 0x21F24]
    assert proof['saved_register_sources'] == [0x21A48, 0x21A4C, 0x21A60]
    assert (proof['fifo_producer'], proof['fifo_consumer'], proof['consumed_callback']) == (321, 318, 0xB9EAC)
    assert f.initial['task_saved_sp'] == 0x21B54 and f.initial['callee_saved_registers'] == [0xE, 0x67208, 0x21F24]
    assert (bytes(f.low), bytes(f.sram), f.initial) == before and f.owner._next == 0
    assert 'value' not in proof


@pytest.mark.parametrize('bad', ['r8', 'r9', 'r11', 'sp', 'stage', 'task', 'task-name', 'stack', 'task-entry',
    'saved-sp', 'saved-flags', 'saved-r5', 'saved-r6', 'saved-r11', 'saved-pc', 'saved-lr',
    'scratch', 'fifo-producer', 'fifo-consumer', 'arg3', 'arg6', 'marker', 'null', 'restore-code', 'consumer-code'])
def test_different_task_frame_high_register_or_pending_callback_stays_diagnostic(f, bad):
    if bad in ('r8', 'r9', 'r11'): f.regs[int(bad[1:])] ^= 1
    elif bad == 'sp': f.regs[13] -= 4
    elif bad == 'stage': f.owner._next = True
    elif bad == 'task': f.sram[0x6594] ^= 1
    elif bad == 'task-name': f.low[deferred.TASK + 0x10] ^= 1
    elif bad == 'stack': f.low[deferred.TASK + 0x24] ^= 1
    elif bad == 'task-entry': f.low[deferred.TASK + 0x5C] ^= 1
    elif bad == 'saved-sp': f.low[deferred.TASK + 0x2C] ^= 4
    elif bad.startswith('saved-'):
        address = {'saved-flags': 0x21A30, 'saved-r5': 0x21A48, 'saved-r6': 0x21A4C,
            'saved-r11': 0x21A60, 'saved-pc': 0x21A70, 'saved-lr': 0x21A6C}[bad]
        f.low[address] ^= 1
    elif bad == 'scratch': f.sram[0x5414] ^= 1
    elif bad == 'fifo-producer': f.low[0xB9E3C] ^= 1
    elif bad == 'fifo-consumer': f.low[0xB9E40] ^= 1
    elif bad == 'arg3': f.low[0xB9EAC] ^= 1
    elif bad == 'arg6': f.low[0xB9EB4] ^= 1
    elif bad == 'marker': f.low[0xB9EBC] ^= 1
    elif bad == 'null': f.low[0xB9E44] = 1
    elif bad == 'restore-code': f.sram[0xE3C] ^= 1
    else:
        original = f.owner._ordinary
        f.owner._ordinary = lambda a, n: bytes(n) if a == 0x08183654 else original(a, n)
    with pytest.raises(Trap): deferred.callback_context(f.owner, f.initial)


@pytest.mark.parametrize('bad', ['missing', 'bpi-cold', 'fifo', 'frame-hash'])
def test_separate_initial_source_tag_cannot_be_replaced_or_minted(f, bad):
    if bad == 'missing': f.initial.pop('request_digest')
    elif bad == 'bpi-cold': f.initial['native_initial_history_sha256'] = '0' * 64
    elif bad == 'fifo': f.initial['fifo_producer'] += 16
    else: f.initial['task_saved_frame_sha256'] = '0' * 64
    with pytest.raises(Trap): deferred.callback_context(f.owner, f.initial)


def test_original_deferred_three_loads_preserve_nvram_inherited_registers_and_ram(f):
    """Isolated mathematical zeros, not a new runtime input or timing policy."""
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for base, data in ((0, f.low), (0x40000000, f.sram), (0x08000000, f.image)):
        cpu.mem_map(base, len(data)); cpu.mem_write(base, bytes(data))
    cpu.reg_write(arm.UC_ARM_REG_CPSR, f.cpsr)
    for reg, value in zip(REGS, f.regs): cpu.reg_write(reg, value)
    owner = SimpleNamespace(**vars(f.owner))
    owner._ordinary = lambda a, n: bytes(cpu.mem_read(a, n))
    owner._u32 = lambda a: int.from_bytes(cpu.mem_read(a, 4), 'little')
    owner._regs = lambda n: cpu.reg_read(REGS[n])
    high = tuple(f.regs[n] for n in (8, 9, 11)); reads = []; writes = []
    def read(cpu, offset, width, user):
        assert (offset, width, cpu.reg_read(REGS[15])) == (
            (0x110, 0x116, 0x118)[len(reads)], 2, (0x0818365E, 0x08183676, 0x0818367A)[len(reads)])
        proof = deferred.callback_context(owner, f.initial)
        assert proof['callee_saved_registers'] == list(high)
        reads.append(offset); owner._next += 1
        return 0  # Explicit arithmetic fixture; caller helper never returns this.
    cpu.mmio_map(0x50000000, 0x1000, read, None, None, None)
    cpu.hook_add(UC_HOOK_MEM_WRITE, lambda uc, kind, a, n, v, user: writes.append((a, n, v)))
    cpu.hook_add(UC_HOOK_CODE, lambda uc, pc, n, user: uc.emu_stop() if pc == 0x0818367C else None)
    cpu.emu_start(0x0818365F, 0, count=24)
    assert reads == [0x110, 0x116, 0x118] and writes == []
    assert tuple(cpu.reg_read(REGS[n]) for n in (8, 9, 11)) == high
    assert bytes(cpu.mem_read(0, len(f.low))) == bytes(f.low)
    assert bytes(cpu.mem_read(0x40000000, len(f.sram))) == bytes(f.sram)
