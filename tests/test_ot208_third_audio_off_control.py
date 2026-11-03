"""Actual third-clear boundary and labelled malformed/unknown-lane fixtures.

The genuine archive is loaded normally. Original native shifts/store/clobbers
execute in an isolated CPU; no third stop, DSP reply or ordinary patch is made.
"""
from collections import deque
import copy
import json
import os
from pathlib import Path
import struct
from types import SimpleNamespace

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
from unicorn import arm_const as arm

from ot208 import opaque_third_audio_off_control as third
from ot208 import opaque_audio_off_control as original
from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.errors import Trap
from phoneemu.savestates import load_state


REGS = tuple(getattr(arm, 'UC_ARM_REG_R'+str(n)) for n in range(13)) + (
    arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC)


@pytest.fixture(scope='module')
def actual_boundary():
    firmware, archive = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_THIRD_AUDIO_OFF_STATE')
    if not firmware or not archive:
        pytest.skip('external unlocked image and genuine third-shutdown audio-off archive are required')
    settings = json.loads((Path(archive).parent / 'boundary-diagnostic.json').read_text())['settings']
    m = load_state(OT208Machine(firmware, OT208Profile(**settings)), archive)
    assert m.cpu.reg(15) == original.READ_PC and m.instruction_clock() == 199041027
    assert m.device_clock() == 365709179
    assert m.board.sherif.word_known_mask(original.ADDRESS) == 3
    assert m.virtual_third_wt_stop_service.snapshot()['issued_notifications'] == 7
    return m


@pytest.fixture
def fixture(actual_boundary):
    m = actual_boundary
    f = SimpleNamespace(image=m.firmware.data,
        low=bytearray(m.diagnostic_memory_read(0, 0x100000)),
        sram=bytearray(m.diagnostic_memory_read(0x40000000, 0xA000)),
        regs=[m.cpu.reg(n) for n in range(16)], cpsr=m.cpu.cpsr,
        first=copy.deepcopy(m.opaque_audio_off_control.snapshot()),
        second=copy.deepcopy(m.opaque_second_audio_off_control.snapshot()),
        wt=copy.deepcopy(m.virtual_third_wt_stop_service.snapshot()))
    # Copy the genuine authoritative object and mutable stores, retaining its
    # actual handoff callbacks. No request or previous clear is reconstructed.
    f.authority = copy.copy(m.board.sherif)
    for name in ('_words', '_known_masks', 'counts', 'seed_sources'):
        setattr(f.authority, name, copy.deepcopy(getattr(m.board.sherif, name)))
    f.authority.recent = deque(copy.deepcopy(m.board.sherif.recent), maxlen=m.board.sherif.recent.maxlen)
    def read(address, size):
        if 0x08000000 <= address < 0x08400000:
            return f.image[address-0x08000000:address-0x08000000+size]
        data, offset = (f.sram, address-0x40000000) if address >= 0x40000000 else (f.low, address)
        return bytes(data[offset:offset+size])
    f.read = read
    f.kwargs = dict(memory_read=read, registers=lambda n: f.regs[n],
        sherif_snapshot=f.authority.snapshot, record_partial=f.authority.record_third_audio_ctrl2_clear,
        word_known_mask=f.authority.word_known_mask, first_audio_off_snapshot=lambda: f.first,
        second_audio_off_snapshot=lambda: f.second, third_wt_snapshot=lambda: f.wt)
    f.owner = third.OpaqueThirdDSPAudioOffControl(f.image, **f.kwargs)
    return f


def issue(f, **changes):
    return f.owner.read_override(**(dict(address=original.ADDRESS, width=2, pc=original.READ_PC,
        sp=third.FRAME_SP, r2=0x80320000) | changes))


def step(f, index):
    f.regs[0], f.regs[1] = (1 if index >= 7 else original.ADDRESS), 0
    f.regs[13], f.regs[15] = third.FRAME_SP+(8 if index >= 4 else 0), original.PATH[index]
    flags = (0x20000033 if index == 0 else 0x00000033 if index == 7
             else 0x60000033 if index == 8 else 0x40000033)
    f.owner.observe_instruction(f.regs[15], r0=f.regs[0], r1=0, r2=f.regs[2], cpsr=flags, sp=f.regs[13])


def stores(f, *, global_first=False):
    board = lambda: f.owner.write_override(original.ADDRESS, 2, 0, pc=original.STORE_PC, sp=third.FRAME_SP)
    observed = lambda: f.owner.observe_guest_write(original.ADDRESS, 2, 0, pc=original.STORE_PC)
    if global_first:
        observed()
        assert board()
    else:
        assert board()
        observed()


def test_default_and_earlier_phase_do_not_inspect_guest_sources(fixture):
    f = fixture
    f.owner._read = lambda *args: pytest.fail('strict owner inspected guest RAM')
    before = f.owner.snapshot()
    assert issue(f) is None and f.owner.snapshot() == before
    f.owner.enabled = True
    f.wt['issued_notifications'] = 0
    assert issue(f) is None and not f.owner.snapshot()['issued']


@pytest.mark.parametrize('global_first', [False, True])
def test_third_clear_appends_one_record_without_changing_old_word_knowledge(fixture, global_first):
    f = fixture
    f.owner.enabled = True
    before, parents = copy.deepcopy(f.authority.snapshot()), copy.deepcopy((f.first, f.second, f.wt))
    assert issue(f) == 0
    for index in range(3): step(f, index)
    stores(f, global_first=global_first)
    for index in range(3, len(original.PATH)): step(f, index)
    state, after = f.owner.snapshot(), f.authority.snapshot()
    assert state['completed'] and state['board_store_validated'] and state['global_store_observed']
    assert not state['sequence_pending'] and state['known_mask'] == 3 and state['unknown_mask'] == 0xFFFC
    assert after['partial_words'] == before['partial_words']
    assert after['full_known_words_sha256'] == before['full_known_words_sha256']
    assert after['counts']['partial_updates'] == before['counts']['partial_updates']+1
    assert after['counts']['second_audio_ctrl2_clears'] == before['counts']['second_audio_ctrl2_clears'] == 1
    assert after['counts'][third.THIRD_COUNTER] == 1
    assert after['recent'][-1]['operation'] == 'third_partial_audio_ctrl2_clear'
    assert (f.first, f.second, f.wt) == parents
    assert issue(f) is None
    with pytest.raises(Trap): f.authority.record_third_audio_ctrl2_clear()
    with pytest.raises(Trap, match='unknown bits'): f.authority.read_override(original.ADDRESS, 2)


@pytest.mark.parametrize('kind', ['width', 'bool-width', 'pc', 'sp', 'r0', 'r3', 'r8', 'r9', 'r10', 'r11', 'r12',
    'frame', 'caller', 'state', 'producer', 'consumer', 'new-slot', 'argument', 'flag77', 'flag78',
    'object', 'ring', 'ending', 'first', 'second', 'second-source', 'third-source', 'third-parent',
    'control3', 'vbi', 'event-value', 'event-time', 'already-state2', 'source-mask', 'source-word',
    'second-count', 'duplicate', 'code', 'copied-caller'])
def test_only_actual_third_callback_history_and_sameword_source_can_issue(fixture, kind):
    f = fixture
    f.owner.enabled = True
    changes = {}
    if kind == 'width': changes['width'] = 4
    elif kind == 'bool-width': changes['width'] = True
    elif kind == 'pc': changes['pc'] = original.READ_PC+2
    elif kind == 'sp': changes['sp'] = third.FRAME_SP-4
    elif kind.startswith('r') and kind[1:].isdigit(): f.regs[int(kind[1:])] ^= 1
    elif kind in ('frame', 'caller'): f.sram[third.FRAME_SP-0x40000000+(0 if kind == 'frame' else 36)] ^= 1
    elif kind in ('state', 'producer', 'consumer', 'new-slot', 'argument', 'flag77', 'flag78', 'object', 'ring', 'ending'):
        address = dict(state=0x45BAC, producer=0x45BB4, consumer=0x45BB8, **{'new-slot': 0x45BE4},
            argument=0x45BE8, flag77=0x45B77, flag78=0x45B78, object=0x12748, ring=0x6B63C, ending=0x6B57A)[kind]
        f.low[address] ^= 1
    elif kind == 'first': f.first['completed'] = False
    elif kind == 'second': f.second['known_mask'] = 0xFFFF
    elif kind == 'second-source': f.second['source_known_mask'] = 0
    elif kind == 'third-source': f.wt['request']['source'] = 'retained-request'
    elif kind == 'third-parent': f.wt['request']['parents'].pop('second_keytone')
    elif kind == 'control3': f.wt['captured_native_control3']['value'] = 0
    elif kind == 'vbi': f.wt['captured_pending_vbi839']['value'] = 0x838
    elif kind == 'event-value': f.wt['virtual_inputs'][0]['control'] = 0
    elif kind == 'event-time': f.wt['virtual_inputs'][1]['device_tick'] = f.wt['virtual_inputs'][0]['device_tick']
    elif kind == 'already-state2': f.wt['native_state2_observed'] = True
    elif kind == 'source-mask': f.authority._known_masks[original.ADDRESS] = 0xFFFF
    elif kind == 'source-word': f.authority._words[original.ADDRESS] = 4
    elif kind == 'second-count': f.authority.counts['second_audio_ctrl2_clears'] = 0
    elif kind == 'duplicate': f.authority.counts[third.THIRD_COUNTER] = 1
    elif kind == 'code': f.image = f.image[:0xD9858]+bytes([f.image[0xD9858]^1])+f.image[0xD9859:]
    else: f.sram[0x3250] ^= 1
    with pytest.raises(Trap): issue(f, **changes)
    assert not f.owner.snapshot()['issued']


@pytest.mark.parametrize('kind', ['first', 'second', 'third', 'queue', 'frame', 'register', 'code', 'known-word'])
def test_provenance_cannot_change_while_unknown_register_is_live(fixture, kind):
    f = fixture
    f.owner.enabled = True
    assert issue(f) == 0
    if kind == 'first': f.first['policy'] += ' changed'
    elif kind == 'second': f.second['policy'] += ' changed'
    elif kind == 'third': f.wt['request']['parents']['first_stop'] = '0'*64
    elif kind == 'queue': f.low[0x45BB8] ^= 1
    elif kind == 'frame': f.sram[third.FRAME_SP-0x40000000+12] ^= 1
    elif kind == 'register': f.regs[7] ^= 1
    elif kind == 'code': f.image = f.image[:0xD9858]+bytes([f.image[0xD9858]^1])+f.image[0xD9859:]
    else: f.authority.write_override(0x580002A6, 2, 0xAAAA)
    with pytest.raises(Trap): step(f, 0)


@pytest.mark.parametrize('kind', ['no-board', 'no-global', 'duplicate-board', 'duplicate-global', 'wrong-value', 'wrong-width'])
def test_exact_original_store_needs_both_observers_once(fixture, kind):
    f = fixture
    f.owner.enabled = True
    assert issue(f) == 0
    for index in range(3): step(f, index)
    with pytest.raises(Trap):
        if kind == 'no-board':
            f.owner.observe_guest_write(original.ADDRESS, 2, 0, pc=original.STORE_PC)
            step(f, 3)
        elif kind == 'no-global':
            assert f.owner.write_override(original.ADDRESS, 2, 0, pc=original.STORE_PC, sp=third.FRAME_SP)
            step(f, 3)
        elif kind.startswith('duplicate'):
            stores(f)
            if kind == 'duplicate-board': f.owner.write_override(original.ADDRESS, 2, 0, pc=original.STORE_PC, sp=third.FRAME_SP)
            else: f.owner.observe_guest_write(original.ADDRESS, 2, 0, pc=original.STORE_PC)
        else:
            f.owner.observe_guest_write(original.ADDRESS, 4 if kind == 'wrong-width' else 2,
                4 if kind == 'wrong-value' else 0, pc=original.STORE_PC)


def cpu_fixture(f):
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for base, data in ((0, f.low), (0x40000000, f.sram), (0x08000000, f.image), (0x58000000, bytes(0x1000))):
        cpu.mem_map(base, len(data))
        cpu.mem_write(base, bytes(data))
    cpu.reg_write(arm.UC_ARM_REG_CPSR, f.cpsr)
    for reg, value in zip(REGS, f.regs): cpu.reg_write(reg, value)
    return cpu


def test_actual_native_third_clear_and_clobber_preserve_ram_and_unknown14(fixture):
    f, cpu = fixture, cpu_fixture(fixture)
    owner = third.OpaqueThirdDSPAudioOffControl(f.image, **(f.kwargs | dict(
        memory_read=cpu.mem_read, registers=lambda n: cpu.reg_read(REGS[n]), enabled=True)))
    before, parents = copy.deepcopy(f.authority.snapshot()), copy.deepcopy((f.first, f.second, f.wt))
    writes = []
    def read(cpu, access, address, size, value, user):
        result = owner.read_override(address, size, pc=cpu.reg_read(REGS[15]),
            sp=cpu.reg_read(REGS[13]), r2=cpu.reg_read(REGS[2]))
        assert result == 0
        cpu.mem_write(address, result.to_bytes(size, 'little'))
    def write(cpu, access, address, size, value, user):
        pc = cpu.reg_read(REGS[15])
        writes.append((address, size, value, pc))
        assert owner.write_override(address, size, value, pc=pc, sp=cpu.reg_read(REGS[13]))
        owner.observe_guest_write(address, size, value, pc=pc)
    def code(cpu, pc, size, user):
        if owner.sequence_pending:
            owner.observe_instruction(pc, r0=cpu.reg_read(REGS[0]), r1=cpu.reg_read(REGS[1]),
                r2=cpu.reg_read(REGS[2]), cpsr=cpu.reg_read(arm.UC_ARM_REG_CPSR), sp=cpu.reg_read(REGS[13]))
        if pc == original.PATH[-1]: cpu.emu_stop()
    cpu.hook_add(UC_HOOK_MEM_READ, read, begin=original.ADDRESS, end=original.ADDRESS+1)
    cpu.hook_add(UC_HOOK_MEM_WRITE, write)
    cpu.hook_add(UC_HOOK_CODE, code)
    cpu.emu_start(original.READ_PC|1, 0, count=20)
    assert owner.snapshot()['completed'] and writes == [(original.ADDRESS, 2, 0, original.STORE_PC)]
    assert bytes(cpu.mem_read(0, len(f.low))) == bytes(f.low)
    assert bytes(cpu.mem_read(0x40000000, len(f.sram))) == bytes(f.sram)
    assert (f.first, f.second, f.wt) == parents
    assert f.authority.snapshot()['partial_words'] == before['partial_words']
    assert f.authority.snapshot()['full_known_words_sha256'] == before['full_known_words_sha256']
    assert f.authority.counts[third.THIRD_COUNTER] == 1
    assert f.authority.counts['second_audio_ctrl2_clears'] == 1


def test_all_unknown_upper14_representatives_converge_and_only_write_the_same_word(fixture):
    """Enumerated ordinary test words prove code noninterference, not readback."""
    f, cpu = fixture, cpu_fixture(fixture)
    writes, converged = [], None
    cpu.hook_add(UC_HOOK_MEM_WRITE, lambda cpu, kind, a, n, value, user: writes.append((a, n, value)))
    for upper in range(1 << 14):
        value = upper << 2
        cpu.mem_write(original.ADDRESS, value.to_bytes(2, 'little'))
        for reg, scalar in zip(REGS, f.regs): cpu.reg_write(reg, scalar)
        cpu.reg_write(arm.UC_ARM_REG_CPSR, f.cpsr)
        cpu.emu_start(original.READ_PC|1, original.PATH[-1], count=20)
        state = tuple(cpu.reg_read(reg) for reg in REGS)+(cpu.reg_read(arm.UC_ARM_REG_CPSR),)
        if converged is None: converged = state
        assert state == converged and writes[-1] == (original.ADDRESS, 2, value)
    assert len(writes) == 16384 and converged[:2] == (1, 0) and converged[-1] == 0x60000033
    assert bytes(cpu.mem_read(0, len(f.low))) == bytes(f.low)
    assert bytes(cpu.mem_read(0x40000000, len(f.sram))) == bytes(f.sram)


@pytest.mark.parametrize('name', ['memory_read', 'registers', 'sherif_snapshot', 'record_partial', 'word_known_mask',
    'first_audio_off_snapshot', 'second_audio_off_snapshot', 'third_wt_snapshot'])
def test_constructor_requires_all_real_owner_callbacks(fixture, name):
    with pytest.raises(ValueError): third.OpaqueThirdDSPAudioOffControl(fixture.image, **(fixture.kwargs | {name: None}))
