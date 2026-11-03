"""Second-shutdown low2 confinement; capture-based isolated native fragments."""
import copy
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn import arm_const as arm

from phoneemu.errors import Trap
from ot208.variant import load_unlocked
from ot208.analog_audio_power_request import AnalogAudioPowerRequest
from ot208.afe_config import AFEConfiguration
from ot208.opaque_second_analog_audio_power_low2_clear import (
    OpaqueSecondAnalogAudioPowerLow2Clear, ADDRESS, READ_PC, STORE_PC, FRAME_SP,
    PATH, REPRESENTATIVE, CLEAR_REPRESENTATIVE, KNOWN_MASK, UNKNOWN_MASK)


REGS = tuple(getattr(arm, 'UC_ARM_REG_R' + str(n)) for n in range(13)) + (
    arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC)


@pytest.fixture(scope='module')
def evidence():
    firmware, capture = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_SECOND_ANALOG_LOW2_CHECKPOINT')
    if not firmware or not capture:
        pytest.skip('external unlocked image and actual second-shutdown low2 checkpoint are required')
    root = Path(capture)
    assert not (root / 'INVALID-CAPTURE.json').exists()
    d = json.loads((root / 'boundary-diagnostic.json').read_text())
    assert d['registers']['registers'][15] == READ_PC
    return load_unlocked(firmware)[0].data, d, (root / 'low-ram.bin').read_bytes(), (root / 'sram.bin').read_bytes()


@pytest.fixture
def f(evidence):
    image, d, low, sram = evidence
    c = SimpleNamespace(image=image, diagnostic=d, low=bytearray(low), sram=bytearray(sram),
        regs=d['registers']['registers'][:], backing={ADDRESS: 0xFF},
        first=copy.deepcopy(d['opaque_second_analog_audio_power_read']),
        old=copy.deepcopy(d['opaque_analog_audio_power_low2_clear']),
        afe=copy.deepcopy(d['afe_pending_audio_start']),
        wt=copy.deepcopy(d['virtual_second_wt_stop_service']),
        restart=copy.deepcopy(d['analog_pending_ff_restart_request']))
    def read(a, n):
        if 0x08000000 <= a < 0x08400000: return image[a - 0x08000000:a - 0x08000000 + n]
        source, offset = (c.sram, a - 0x40000000) if a >= 0x40000000 else (c.low, a)
        return bytes(source[offset:offset + n])
    c.read = read
    # Labelled component fixture imports captured metadata only. Full native
    # continuation is performed separately through the genuine archive loader.
    c.analog = AnalogAudioPowerRequest(image, c.backing, memory_read=read,
        registers=lambda n: c.regs[n], afe_start_snapshot=lambda: c.afe,
        vbi_snapshot=lambda: d['vbi_pending_audio_notification'], enabled=True)
    c.analog._request = copy.deepcopy(d['analog_audio_power_request']['captured_request'])
    c.analog._pending_ff_restart = copy.deepcopy(d['analog_audio_power_request']['captured_pending_ff_restart'])
    assert c.analog.snapshot() == d['analog_audio_power_request']
    c.kwargs = dict(memory_read=read, registers=lambda n: c.regs[n],
        analog_power_snapshot=c.analog.snapshot, authored_power_word=lambda: c.backing[ADDRESS],
        second_read_snapshot=lambda: c.first, first_low2_snapshot=lambda: c.old,
        afe_start_snapshot=lambda: c.afe, second_wt_stop_snapshot=lambda: c.wt,
        restart_snapshot=lambda: c.restart, record_partial_clear=c.analog.record_second_shutdown_low2_clear)
    c.owner = OpaqueSecondAnalogAudioPowerLow2Clear(image, **c.kwargs)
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
        cpu.mem_map(address, size); cpu.mem_write(address, bytes(data))
    cpu.reg_write(arm.UC_ARM_REG_CPSR, f.diagnostic['registers']['cpsr'])
    for reg, value in zip(REGS, f.regs): cpu.reg_write(reg, value)
    return cpu


def run_native(f, *, stop=PATH[-1], global_first=True):
    cpu, reads, writes, path = native_cpu(f), [], [], []
    args = dict(f.kwargs, memory_read=cpu.mem_read, registers=lambda n: cpu.reg_read(REGS[n]), enabled=True)
    owner = OpaqueSecondAnalogAudioPowerLow2Clear(f.image, **args)
    def read(cpu, offset, width, user):
        pc = cpu.reg_read(REGS[15]); reads.append((0x80500000 + offset, width, pc))
        return owner.read_override(0x80500000 + offset, width, pc=pc,
            sp=cpu.reg_read(REGS[13]), r2=cpu.reg_read(REGS[2]))
    def write(cpu, offset, width, value, user):
        pc = cpu.reg_read(REGS[15]); writes.append((0x80500000 + offset, width, value, pc))
        assert owner.write_override(0x80500000 + offset, width, value, pc=pc, sp=cpu.reg_read(REGS[13]))
        if not global_first: owner.observe_guest_write(0x80500000 + offset, width, value, pc=pc)
    def global_write(cpu, access, address, size, value, user):
        if global_first: owner.observe_guest_write(address, size, value, pc=cpu.reg_read(REGS[15]))
    def code(cpu, pc, width, user):
        path.append(pc)
        if owner.sequence_pending:
            owner.observe_instruction(pc, r0=cpu.reg_read(REGS[0]), r1=cpu.reg_read(REGS[1]),
                r2=cpu.reg_read(REGS[2]), cpsr=cpu.reg_read(arm.UC_ARM_REG_CPSR), sp=cpu.reg_read(REGS[13]))
        if pc == stop: cpu.emu_stop()
    cpu.mmio_map(0x80500000, 0x1000, read, None, write, None)
    cpu.hook_add(UC_HOOK_MEM_WRITE, global_write); cpu.hook_add(UC_HOOK_CODE, code)
    cpu.emu_start(READ_PC | 1, 0, count=32)
    return cpu, owner, reads, writes, path


def test_default_disabled_and_earlier_second_read_phase_do_not_inspect_guest(f):
    f.owner._read = lambda *a: pytest.fail('unready owner read guest')
    f.owner._regs = lambda *a: pytest.fail('unready owner read registers')
    assert f.owner.read_override(ADDRESS, 2, pc=READ_PC, sp=FRAME_SP) is None
    f.owner.enabled = True; f.first['completed'] = False
    assert f.owner.read_override(ADDRESS, 2, pc=0, sp=0) is None
    assert not f.owner.snapshot()['issued']


@pytest.mark.parametrize('global_first', [False, True])
def test_actual_native_low2_clear_retains_ff_ff_history_and_only_appends_second_partial(f, global_first):
    parents = copy.deepcopy((f.first, f.old, f.afe, f.wt, f.restart))
    original = copy.deepcopy(f.analog.snapshot())
    cpu, owner, reads, writes, path = run_native(f, global_first=global_first)
    assert path == [READ_PC, *PATH] and reads == [(ADDRESS, 2, READ_PC)]
    assert writes == [(ADDRESS, 2, CLEAR_REPRESENTATIVE, STORE_PC)]
    assert owner.snapshot()['completed'] and not owner.sequence_pending
    assert owner.snapshot()['board_store_validated'] and owner.snapshot()['global_store_observed']
    state = f.analog.snapshot()
    assert state['captured_request'] == original['captured_request']
    assert state['captured_pending_ff_restart'] == original['captured_pending_ff_restart']
    assert state['mcu_second_shutdown_low2_clears'] == 1
    assert state['partial_control_word'] == dict(representative=0x1C, known_mask=0x1F, unknown_mask=0xFFE0)
    assert not any(k in state for k in ('captured_partial_low2_clear', 'captured_second_queued_zero', 'captured_third_queued_ff'))
    assert (f.first, f.old, f.afe, f.wt, f.restart) == parents and f.backing[ADDRESS] == 0x1C
    assert bytes(cpu.mem_read(0, len(f.low))) == bytes(f.low)
    assert bytes(cpu.mem_read(0x40000000, len(f.sram))) == bytes(f.sram)
    assert cpu.reg_read(REGS[0]) == ADDRESS and cpu.reg_read(REGS[2]) == 3
    assert cpu.reg_read(arm.UC_ARM_REG_CPSR) == 0x80000033
    assert owner.read_override(ADDRESS, 2, pc=READ_PC, sp=FRAME_SP) is None
    for action in (lambda: f.analog.read_override(ADDRESS, 2),
                   lambda: f.analog.record_partial_low2_clear(),
                   lambda: f.analog.record_second_queued_zero(),
                   lambda: f.analog.record_second_shutdown_low2_clear(),
                   lambda: AFEConfiguration(f.backing).write_override(ADDRESS, 2, 0)):
        with pytest.raises(Trap): action()


@pytest.mark.parametrize('bad', ['width', 'boolwidth', 'pc', 'sp', 'r0', 'r1', 'r2', 'r3',
    'r4', 'r5', 'r6', 'r7', 'lr', 'word', 'firstmask', 'oldissued', 'restartcount',
    'mixedpartial', 'mixedzero', 'repeatpartial', 'source', 'binding', 'wtcount', 'wtinvalid',
    'control3', 'vbi', 'offflag', 'queue', 'packets', 'regqueue', 'regslot', 'object',
    'frame', 'copy', 'code'])
def test_only_actual_second_shutdown_low2_context_can_supply_representative(f, bad):
    changes = {}
    if bad == 'width': changes['width'] = 4
    elif bad == 'boolwidth': changes['width'] = True
    elif bad == 'pc': changes['pc'] = READ_PC + 2
    elif bad == 'sp': changes['sp'] = FRAME_SP + 4
    elif bad.startswith('r') and bad[1:].isdigit(): f.regs[int(bad[1:])] ^= 1
    elif bad == 'lr': f.regs[14] ^= 1
    elif bad == 'word': f.backing[ADDRESS] = 0
    elif bad == 'firstmask': f.first['known_mask'] = 0xFFFF
    elif bad == 'oldissued': f.old['issued'] = True
    elif bad == 'restartcount': f.restart['mcu_restart_ff_requests'] = 0
    elif bad == 'mixedpartial': f.analog._partial_low2_clear = {}
    elif bad == 'mixedzero': f.analog._second_queued_zero = {}
    elif bad == 'repeatpartial': f.analog._second_shutdown_low2 = {}
    elif bad == 'source': f.wt['request']['source'] = 'diagnostic reconstruction'
    elif bad == 'binding': f.wt['request']['parents']['analog'] = 'changed'
    elif bad == 'wtcount': f.wt['issued_notifications'] = 8
    elif bad == 'wtinvalid': f.wt['invalidating_stop_write'] = dict(pc=0)
    elif bad == 'control3': f.wt['captured_native_control3']['value'] = 0
    elif bad == 'vbi': f.wt['captured_pending_vbi839']['value'] = 0x838
    elif bad in ('offflag', 'queue', 'packets', 'regqueue', 'regslot', 'object'):
        a = dict(offflag=0x45B78, queue=0x45BB8, packets=0x45BD4, regqueue=0x45B80,
                 regslot=0x45B90, object=0x12748)[bad]; f.low[a] ^= 1
    elif bad == 'frame': f.sram[FRAME_SP - 0x40000000 + 0x34] ^= 1
    elif bad == 'copy': f.sram[FRAME_SP - 0x40000000 + 0x20] ^= 1
    elif bad == 'code':
        original = f.owner._read
        f.owner._read = lambda a, n: b'\0' * n if a == 0x0818427C else original(a, n)
    before = f.owner.snapshot(), copy.deepcopy(f.analog.snapshot()), dict(f.backing)
    with pytest.raises(Trap): issue(f, **changes)
    assert (f.owner.snapshot(), f.analog.snapshot(), f.backing) == (dict(before[0], enabled=True), before[1], before[2])


@pytest.mark.parametrize('bad', ['parent', 'backing', 'frame', 'register', 'flags', 'pc'])
def test_pending_unknown_bits_cannot_escape_changed_continuation(f, bad):
    assert issue(f) == REPRESENTATIVE
    f.regs[0], f.regs[15] = REPRESENTATIVE, PATH[0]
    pc, flags = PATH[0], 0x60000033
    if bad == 'parent': f.restart['classification'] += ' changed'
    elif bad == 'backing': f.backing[ADDRESS] = 0
    elif bad == 'frame': f.sram[FRAME_SP - 0x40000000] ^= 1
    elif bad == 'register': f.regs[0] = 0
    elif bad == 'flags': flags ^= 0x40000000
    elif bad == 'pc': pc += 2
    before = f.owner.snapshot(), f.analog.snapshot()
    with pytest.raises(Trap):
        f.owner.observe_instruction(pc, r0=f.regs[0], r1=f.regs[1], r2=f.regs[2], cpsr=flags, sp=f.regs[13])
    assert (f.owner.snapshot(), f.analog.snapshot()) == before


@pytest.mark.parametrize('missing', ['Board', 'global'])
def test_both_actual_store_observations_are_required_before_native_continuation(f, missing):
    cpu, owner, _, writes, _ = run_native(f, stop=STORE_PC)
    assert writes == []
    if missing == 'Board': owner.observe_guest_write(ADDRESS, 2, 0x1C, pc=STORE_PC)
    else: assert owner.write_override(ADDRESS, 2, 0x1C, pc=STORE_PC, sp=FRAME_SP)
    cpu.reg_write(REGS[15], 0x081842BE)
    with pytest.raises(Trap, match='both Board and global'):
        owner.observe_instruction(0x081842BE, r0=0x1C, r1=0x80500200, r2=3, cpsr=0x33, sp=FRAME_SP)


@pytest.mark.parametrize('changes', [dict(value=True), dict(value=0), dict(value=0xFF), dict(pc=STORE_PC + 2)])
def test_authoritative_append_rejects_other_values_and_pcs_without_mutation(f, changes):
    before = f.analog.snapshot(), dict(f.backing)
    with pytest.raises(Trap): f.analog.record_second_shutdown_low2_clear(**changes)
    assert (f.analog.snapshot(), f.backing) == before


def test_all_2048_reserved_assignments_echo_to_only_the_same_word_and_converge(f):
    cpu, source = native_cpu(f), {'word': REPRESENTATIVE}
    paths, outcomes, path, writes = set(), set(), [], []
    def read(cpu, offset, width, user):
        assert (offset, width) == (0x208, 2); return source['word']
    def write(cpu, offset, width, value, user):
        writes.append((offset, width, value, cpu.reg_read(REGS[15])))
    def code(cpu, pc, width, user):
        path.append(pc)
        if pc == PATH[-1]: cpu.emu_stop()
    cpu.mmio_map(0x80500000, 0x1000, read, None, write, None); cpu.hook_add(UC_HOOK_CODE, code)
    for upper in range(2048):
        source['word'] = (upper << 5) | REPRESENTATIVE
        path.clear(); writes.clear()
        cpu.reg_write(arm.UC_ARM_REG_CPSR, f.diagnostic['registers']['cpsr'])
        for reg, value in zip(REGS, f.regs): cpu.reg_write(reg, value)
        cpu.emu_start(READ_PC | 1, 0, count=32)
        assert writes == [(0x208, 2, source['word'] & 0xFFFC, STORE_PC)]
        paths.add(tuple(path)); outcomes.add((tuple(cpu.reg_read(r) for r in REGS), cpu.reg_read(arm.UC_ARM_REG_CPSR)))
    assert paths == {(READ_PC, *PATH)} and len(outcomes) == 1
    assert bytes(cpu.mem_read(0, len(f.low))) == bytes(f.low)
    assert bytes(cpu.mem_read(0x40000000, len(f.sram))) == bytes(f.sram)
    assert f.backing[ADDRESS] == 0xFF and f.analog._second_shutdown_low2 is None
