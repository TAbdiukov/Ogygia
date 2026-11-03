"""Second-shutdown confinement with actual capture/native code, no new DSP reply."""
import copy
import json
import os
from pathlib import Path
import struct
from types import SimpleNamespace

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn import arm_const as arm

from phoneemu.errors import Trap
from ot208.variant import load_unlocked
from ot208.opaque_second_analog_audio_power_read import (
    OpaqueSecondAnalogAudioPowerRead, ADDRESS, READ_PC, FRAME_SP, PATH,
    REPRESENTATIVE, KNOWN_MASK, UNKNOWN_MASK)


REGS = tuple(getattr(arm, 'UC_ARM_REG_R' + str(n)) for n in range(13)) + (
    arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC)


@pytest.fixture(scope='module')
def evidence():
    firmware, capture = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_SECOND_ANALOG_READ_CHECKPOINT')
    if not firmware or not capture:
        pytest.skip('external unlocked image and actual second analog-read checkpoint are required')
    root = Path(capture)
    assert not (root / 'INVALID-CAPTURE.json').exists()
    diagnostic = json.loads((root / 'boundary-diagnostic.json').read_text())
    assert diagnostic['registers']['registers'][15] == READ_PC
    return (load_unlocked(firmware)[0].data, diagnostic,
            (root / 'low-ram.bin').read_bytes(), (root / 'sram.bin').read_bytes())


@pytest.fixture
def f(evidence):
    image, diagnostic, low, sram = evidence
    c = SimpleNamespace(image=image, diagnostic=diagnostic, low=bytearray(low),
        sram=bytearray(sram), regs=diagnostic['registers']['registers'][:], word=0xFF,
        analog=copy.deepcopy(diagnostic['analog_audio_power_request']),
        afe=copy.deepcopy(diagnostic['afe_pending_audio_start']),
        first=copy.deepcopy(diagnostic['opaque_analog_audio_power_read']),
        low2=copy.deepcopy(diagnostic['opaque_analog_audio_power_low2_clear']),
        wt=copy.deepcopy(diagnostic['virtual_second_wt_stop_service']),
        off=copy.deepcopy(diagnostic['opaque_second_audio_off_control']),
        restart=copy.deepcopy(diagnostic['analog_pending_ff_restart_request']))
    def read(address, size):
        if 0x08000000 <= address < 0x08400000:
            return image[address - 0x08000000:address - 0x08000000 + size]
        source, offset = (c.sram, address - 0x40000000) if address >= 0x40000000 else (c.low, address)
        return bytes(source[offset:offset + size])
    c.read = read
    c.kwargs = dict(memory_read=read, registers=lambda n: c.regs[n],
        analog_power_snapshot=lambda: c.analog, authored_power_word=lambda: c.word,
        afe_start_snapshot=lambda: c.afe, first_read_snapshot=lambda: c.first,
        first_low2_snapshot=lambda: c.low2, second_wt_stop_snapshot=lambda: c.wt,
        second_audio_off_snapshot=lambda: c.off, restart_snapshot=lambda: c.restart)
    c.owner = OpaqueSecondAnalogAudioPowerRead(image, **c.kwargs)
    return c


def issue(f, **changes):
    f.owner.enabled = True
    kwargs = dict(address=ADDRESS, width=2, pc=READ_PC, sp=FRAME_SP, r2=0)
    kwargs.update(changes)
    return f.owner.read_override(**kwargs)


def native_cpu(f):
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for address, size, data in ((0, 0x100000, f.low), (0x08000000, 0x400000, f.image),
                               (0x40000000, 0xA000, f.sram)):
        cpu.mem_map(address, size)
        cpu.mem_write(address, bytes(data))
    cpu.reg_write(arm.UC_ARM_REG_CPSR, f.diagnostic['registers']['cpsr'])
    for register, value in zip(REGS, f.regs):
        cpu.reg_write(register, value)
    return cpu


def test_intrinsic_default_and_early_boot_do_not_inspect_guest_or_supply_a_word(f):
    f.owner._read = lambda *a: pytest.fail('unready owner read guest memory')
    f.owner._regs = lambda *a: pytest.fail('unready owner read CPU registers')
    before = f.owner.snapshot()
    assert f.owner.read_override(ADDRESS, 2, pc=READ_PC, sp=FRAME_SP) is None
    assert f.owner.snapshot() == before
    f.owner.enabled = True
    f.wt['native_state2_observed'] = False
    assert f.owner.read_override(ADDRESS, 2, pc=0x08184500, sp=0) is None
    assert not f.owner.snapshot()['issued']


def test_actual_second_context_admits_only_known_nonzero_control_bits_without_mutation(f):
    before = (bytes(f.low), bytes(f.sram), copy.deepcopy(f.analog), copy.deepcopy(f.first),
              copy.deepcopy(f.low2), copy.deepcopy(f.wt), copy.deepcopy(f.off), copy.deepcopy(f.restart))
    assert issue(f) == REPRESENTATIVE == 0x1F
    state = f.owner.snapshot()
    assert state['known_mask'] == KNOWN_MASK and state['unknown_mask'] == UNKNOWN_MASK
    assert state['issued'] and state['sequence_pending'] and not state['completed']
    assert before == (bytes(f.low), bytes(f.sram), f.analog, f.first, f.low2, f.wt, f.off, f.restart)
    assert f.word == 0xFF


@pytest.mark.parametrize('bad', ['width', 'boolwidth', 'pc', 'sp', 'r2arg', 'r0', 'r1', 'r2',
    'r4', 'r5', 'r6', 'cpupc', 'word0', 'word1f', 'mask', 'restartcount', 'mixedpartial',
    'mixedzero', 'thirdff', 'firstissued', 'low2issued', 'offincomplete', 'offmask',
    'wtcount', 'wtcomplete', 'wtinvalid', 'wtsource', 'wtanalogbinding', 'control3',
    'vbi', 'eventvalue', 'eventtime', 'restartvalue', 'restartproof', 'gain',
    'flag', 'amqueue', 'packet', 'regqueue', 'regslot', 'futurequeue', 'object',
    'ring', 'frame', 'caller', 'copy', 'livecode'])
def test_only_exact_second_shutdown_and_intact_ff_ff_histories_are_admitted(f, bad):
    changes = {}
    if bad == 'width': changes['width'] = 4
    elif bad == 'boolwidth': changes['width'] = True
    elif bad == 'pc': changes['pc'] = READ_PC + 2
    elif bad == 'sp': changes['sp'] = FRAME_SP + 4
    elif bad == 'r2arg': changes['r2'] = True
    elif bad.startswith('r') and bad[1:].isdigit(): f.regs[int(bad[1:])] ^= 1
    elif bad == 'cpupc': f.regs[15] += 2
    elif bad == 'word0': f.word = 0
    elif bad == 'word1f': f.word = 0x1F
    elif bad == 'mask': f.analog['documented_rw_control_mask'] = 0xFFFF
    elif bad == 'restartcount': f.analog['mcu_pending_ff_restart_requests'] = True
    elif bad == 'mixedpartial': f.analog['captured_partial_low2_clear'] = {}
    elif bad == 'mixedzero': f.analog['captured_second_queued_zero'] = {}
    elif bad == 'thirdff': f.analog['captured_third_queued_ff'] = {}
    elif bad == 'firstissued': f.first['issued'] = True
    elif bad == 'low2issued': f.low2['completed'] = True
    elif bad == 'offincomplete': f.off['completed'] = False
    elif bad == 'offmask': f.off['known_mask'] = 0xFFFF
    elif bad == 'wtcount': f.wt['issued_notifications'] = 8
    elif bad == 'wtcomplete': f.wt['completed_native_tick_events'] = 6
    elif bad == 'wtinvalid': f.wt['invalidating_stop_write'] = dict(pc=0)
    elif bad == 'wtsource': f.wt['request']['source'] = 'diagnostic reconstruction'
    elif bad == 'wtanalogbinding': f.wt['request']['parents']['analog'] = 'changed'
    elif bad == 'control3': f.wt['captured_native_control3']['value'] = 0
    elif bad == 'vbi': f.wt['captured_pending_vbi839']['value'] = 0x838
    elif bad == 'eventvalue': f.wt['virtual_inputs'][0]['control'] = 0
    elif bad == 'eventtime': f.wt['virtual_inputs'][1]['device_tick'] = f.wt['virtual_inputs'][0]['device_tick']
    elif bad == 'restartvalue': f.restart['captured_request']['value'] = 0
    elif bad == 'restartproof': f.restart['captured_request']['proof']['pending_analog_ff_before_cleanup']['phase'] = 'changed'
    elif bad == 'gain': f.restart['captured_request']['proof']['known_gain_word'] = 0x77
    elif bad in ('flag', 'amqueue', 'packet', 'regqueue', 'regslot', 'futurequeue', 'object', 'ring'):
        address = dict(flag=0x45B77, amqueue=0x45BB8, packet=0x45BD4, regqueue=0x45B80,
                       regslot=0x45B90, futurequeue=0x45B94, object=0x12748, ring=0x6B63C)[bad]
        f.low[address] ^= 1
    elif bad in ('frame', 'caller', 'copy'):
        address = dict(frame=FRAME_SP - 0x40000000 + 0x18, caller=FRAME_SP - 0x40000000 + 0x44, copy=0x3220)[bad]
        f.sram[address] ^= 1
    elif bad == 'livecode':
        read = f.owner._read
        f.owner._read = lambda a, n: bytes([read(a, n)[0] ^ 1]) + read(a, n)[1:] if a == 0x080D8E20 else read(a, n)
    before = f.owner.snapshot()
    with pytest.raises(Trap): issue(f, **changes)
    assert f.owner.snapshot() == dict(before, enabled=True)


@pytest.mark.parametrize('bad', ['parent', 'frame', 'register', 'flags', 'pc', 'store'])
def test_every_pending_step_retains_provenance_and_confines_unknown_bits(f, bad):
    assert issue(f) == REPRESENTATIVE
    f.regs[15], f.regs[1] = PATH[0], REPRESENTATIVE
    pc, flags = PATH[0], 0x20000033
    if bad == 'parent': f.restart['classification'] += ' changed'
    elif bad == 'frame': f.sram[FRAME_SP - 0x40000000] ^= 1
    elif bad == 'register': f.regs[1] = 0
    elif bad == 'flags': flags ^= 0x40000000
    elif bad == 'pc': pc += 2
    before = f.owner.snapshot()
    with pytest.raises(Trap):
        if bad == 'store': f.owner.observe_guest_write(0x100, 4, 0, pc=pc)
        else: f.owner.observe_instruction(pc, r0=f.regs[0], r1=f.regs[1], r2=f.regs[2],
                                          cpsr=flags, sp=f.regs[13])
    assert f.owner.snapshot() == before


def test_original_native_second_read_branch_and_clobbers_leave_memory_and_all_parents_unchanged(f):
    cpu = native_cpu(f)
    kwargs = dict(f.kwargs, memory_read=cpu.mem_read, registers=lambda n: cpu.reg_read(REGS[n]), enabled=True)
    owner = OpaqueSecondAnalogAudioPowerRead(f.image, **kwargs)
    reads, writes, path = [], [], []
    parents = copy.deepcopy((f.analog, f.afe, f.first, f.low2, f.wt, f.off, f.restart))
    def read(cpu, offset, width, user):
        pc = cpu.reg_read(REGS[15])
        reads.append((0x80500000 + offset, width, pc))
        return owner.read_override(0x80500000 + offset, width, pc=pc,
            sp=cpu.reg_read(REGS[13]), r2=cpu.reg_read(REGS[2]))
    def write(cpu, access, address, width, value, user):
        writes.append((address, width, value))
        owner.observe_guest_write(address, width, value, pc=cpu.reg_read(REGS[15]))
    def code(cpu, pc, width, user):
        path.append(pc)
        if owner.sequence_pending:
            owner.observe_instruction(pc, r0=cpu.reg_read(REGS[0]), r1=cpu.reg_read(REGS[1]),
                r2=cpu.reg_read(REGS[2]), cpsr=cpu.reg_read(arm.UC_ARM_REG_CPSR), sp=cpu.reg_read(REGS[13]))
        if pc == PATH[-1]: cpu.emu_stop()
    cpu.mmio_map(0x80500000, 0x1000, read, None, None, None)
    cpu.hook_add(UC_HOOK_MEM_WRITE, write)
    cpu.hook_add(UC_HOOK_CODE, code)
    cpu.emu_start(READ_PC | 1, 0, count=32)
    assert path == [READ_PC, *PATH] and reads == [(ADDRESS, 2, READ_PC)] and not writes
    assert owner.snapshot()['completed'] and not owner.sequence_pending
    assert cpu.reg_read(REGS[0]) == 1 and cpu.reg_read(REGS[1]) == 0
    assert cpu.reg_read(arm.UC_ARM_REG_CPSR) == 0x60000033
    assert bytes(cpu.mem_read(0, len(f.low))) == bytes(f.low)
    assert bytes(cpu.mem_read(0x40000000, len(f.sram))) == bytes(f.sram)
    assert (f.analog, f.afe, f.first, f.low2, f.wt, f.off, f.restart) == parents and f.word == 0xFF
    assert owner.read_override(ADDRESS, 2, pc=READ_PC, sp=FRAME_SP) is None
    assert owner.snapshot()['known_mask'] == 0x1F and owner.snapshot()['unknown_mask'] == 0xFFE0


def test_all_2048_reserved_assignments_follow_the_same_actual_native_path_and_converge(f):
    cpu, source = native_cpu(f), {'word': REPRESENTATIVE}
    path, paths, outcomes, writes = [], set(), set(), []
    def read(cpu, offset, width, user):
        assert (offset, width) == (0x208, 2)
        return source['word']  # Exhaustive mathematical representatives, not supplied hardware results.
    def code(cpu, pc, width, user):
        path.append(pc)
        if pc == PATH[-1]: cpu.emu_stop()
    cpu.mmio_map(0x80500000, 0x1000, read, None, None, None)
    cpu.hook_add(UC_HOOK_CODE, code)
    cpu.hook_add(UC_HOOK_MEM_WRITE, lambda *args: writes.append(args))
    for upper in range(2048):
        source['word'] = REPRESENTATIVE | (upper << 5)
        path.clear()
        cpu.reg_write(arm.UC_ARM_REG_CPSR, f.diagnostic['registers']['cpsr'])
        for register, value in zip(REGS, f.regs): cpu.reg_write(register, value)
        cpu.emu_start(READ_PC | 1, 0, count=32)
        paths.add(tuple(path))
        outcomes.add((tuple(cpu.reg_read(register) for register in REGS), cpu.reg_read(arm.UC_ARM_REG_CPSR)))
    assert paths == {(READ_PC, *PATH)} and len(outcomes) == 1 and not writes
    assert bytes(cpu.mem_read(0, len(f.low))) == bytes(f.low)
    assert bytes(cpu.mem_read(0x40000000, len(f.sram))) == bytes(f.sram)


@pytest.mark.parametrize('callback', ['first_read_snapshot', 'first_low2_snapshot',
    'second_wt_stop_snapshot', 'second_audio_off_snapshot', 'restart_snapshot'])
def test_missing_second_phase_callback_is_not_a_constructor_default(f, callback):
    args = dict(f.kwargs, **{callback: None})
    with pytest.raises(ValueError): OpaqueSecondAnalogAudioPowerRead(f.image, **args)
