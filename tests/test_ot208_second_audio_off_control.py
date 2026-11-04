"""Second native clear: actual archive replay and labelled constructed proofs.

The actual archive is loaded through the regular coherent-state loader. Native
tail tests execute original instructions without a DSP reply or ordinary patch.
"""
import copy
import hashlib
import os
from pathlib import Path
import struct

import pytest

from ot208 import opaque_second_audio_off_control as second
from ot208 import opaque_audio_off_control as first
from ot208 import sherif
from ot208.variant import load_unlocked
from phoneemu.errors import Trap
from test_ot208_opaque_audio_off_control import context as original_context


def context(image):
    c = original_context(image)
    old_sp, sp = c['regs'][13], second.FRAME_SP
    c['sram'][sp - 0x40000000:sp - 0x40000000 + 40] = bytes(
        c['sram'][old_sp - 0x40000000:old_sp - 0x40000000 + 40])
    c['regs'][13] = sp
    struct.pack_into('<12I', c['low'], first.AM_BASE, 0, 0, 4, 4,
        0x08184AF9, 0x20040, 0x080D97F5, 0, 0x08184AF9, 0x20040, 0x080D97F5, 0)
    c['owner'].record_audio_ctrl2_clear()
    prior = c['model'].snapshot()
    prior.update(issued=True, completed=True, board_store_validated=True,
                 global_store_observed=True, known_mask=3, unknown_mask=0xFFFC, representative=0)
    parent = dict(enabled=True, firmware_sha256=second.UNLOCKED_SHA256,
        recorded_native_stop_requests=1, issued_notifications=7,
        completed_native_tick_events=7, event_stage=7, sequence_pending=False,
        native_state2_observed=False, invalidating_stop_write=None, next_deadline=None,
        request=dict(source='continuously-observed-second-native-store', address=0x12749,
            width=1, value=1, pc=0x080E90CE, frame_sp=0x27FE4,
            store_device_tick=10, commit_device_tick=11, parents=dict(first='constructed')),
        captured_native_stop_clear=dict(address=0x12749, width=1, value=0, pc=0x0813D390),
        captured_native_control3=dict(address=0x5800041C, width=2, value=3, pc=0x080DCCA8),
        captured_pending_vbi839=dict(address=0x80320004, width=2, value=0x839, pc=0x080D9844),
        virtual_inputs=[dict(ordinal=i, device_tick=11 + i, logical_source=31,
            mailbox=0x58000008, notification=19, control=0 if i == 7 else 2) for i in range(1, 8)])
    args = dict(c['args'], record_partial=c['owner'].record_second_audio_ctrl2_clear,
                first_audio_off_snapshot=lambda: prior, second_wt_snapshot=lambda: parent)
    c.update(args=args, prior=prior, second=parent, initial_regs=tuple(c['regs']))
    c['model'] = second.OpaqueSecondDSPAudioOffControl(image, enabled=True, **args)
    return c


@pytest.fixture
def c(monkeypatch):
    image = b'\xA5' * 0x400000
    digest = hashlib.sha256(image).hexdigest()
    monkeypatch.setattr(first, 'UNLOCKED_SHA256', digest)
    monkeypatch.setattr(second, 'UNLOCKED_SHA256', digest)
    monkeypatch.setattr(sherif, 'UNLOCKED_IMAGE_SHA256', digest)
    return context(image)


def issue(c, **changes):
    args = dict(address=first.ADDRESS, width=2, pc=first.READ_PC,
                sp=second.FRAME_SP, r2=0x80320000)
    args.update(changes)
    return c['model'].read_override(**args)


def step(c, index):
    regs = c['regs']
    regs[0], regs[1] = (1 if index >= 7 else first.ADDRESS), 0
    regs[13], regs[15] = second.FRAME_SP + (8 if index >= 4 else 0), first.PATH[index]
    flags = (0x20000033 if index == 0 else 0x00000033 if index == 7
             else 0x60000033 if index == 8 else 0x40000033)
    c['model'].observe_instruction(regs[15], r0=regs[0], r1=regs[1], r2=regs[2],
                                   cpsr=flags, sp=regs[13])


def stores(c, global_first=False):
    model = c['model']
    board = lambda: model.write_override(first.ADDRESS, 2, 0,
                                         pc=first.STORE_PC, sp=second.FRAME_SP)
    observed = lambda: model.observe_guest_write(first.ADDRESS, 2, 0, pc=first.STORE_PC)
    if global_first:
        observed()
        assert board()
    else:
        assert board()
        observed()


def test_intrinsic_default_and_early_phase_delegate_without_reading_guest_sources(c):
    def unexpected(*args): raise AssertionError('not this phase')
    args = dict(c['args'], memory_read=unexpected, registers=unexpected,
        sherif_snapshot=unexpected, first_audio_off_snapshot=unexpected,
        second_wt_snapshot=unexpected, word_known_mask=unexpected, record_partial=unexpected)
    model = second.OpaqueSecondDSPAudioOffControl(c['image'], **args)
    assert model.read_override(first.ADDRESS, 2, pc=first.READ_PC, sp=second.FRAME_SP) is None
    args['second_wt_snapshot'] = lambda: dict(issued_notifications=0)
    model = second.OpaqueSecondDSPAudioOffControl(c['image'], enabled=True, **args)
    assert model.read_override(first.ADDRESS, 2, pc=first.READ_PC, sp=second.FRAME_SP) is None


@pytest.mark.parametrize('global_first', [False, True])
def test_second_clear_appends_one_event_and_preserves_first_word_history_and_parents(c, global_first):
    before = c['owner'].snapshot()
    prior, parent = copy.deepcopy(c['prior']), copy.deepcopy(c['second'])
    assert issue(c) == 0
    for index in range(3): step(c, index)
    stores(c, global_first)
    for index in range(3, len(first.PATH)): step(c, index)
    state, authority = c['model'].snapshot(), c['owner'].snapshot()
    assert state['issued'] and state['completed'] and not state['sequence_pending']
    assert authority['partial_words'] == before['partial_words']
    assert authority['known_words_sha256'] == before['known_words_sha256']
    assert authority['counts']['partial_updates'] == before['counts']['partial_updates'] + 1
    assert authority['counts'][second.SECOND_COUNTER] == 1
    assert authority['recent'][-1]['operation'] == 'second_partial_audio_ctrl2_clear'
    assert before['recent'][-1] in authority['recent']
    assert c['prior'] == prior and c['second'] == parent
    with pytest.raises(Trap, match='unknown bits'): c['owner'].read_override(first.ADDRESS, 2)
    assert issue(c) is None
    with pytest.raises(Trap, match='no replay'): c['owner'].record_second_audio_ctrl2_clear()


@pytest.mark.parametrize('bad', ['width', 'bool_width', 'pc', 'sp', 'r0', 'r1', 'r2', 'r4', 'r5',
    'lr', 'frame', 'caller', 'live', 'copy', 'state', 'countdown', 'queue', 'old_slot', 'new_slot',
    'argument', 'flag77', 'flag78', 'source0', 'sourcefull', 'sourcevalue', 'first', 'first_mask',
    'request', 'request_time', 'control3', 'vbi', 'event_value', 'event_time', 'duplicate', 'already_state2'])
def test_only_exact_second_context_and_intact_source_partial_can_issue(c, bad):
    changes = {}
    if bad == 'width': changes['width'] = 4
    elif bad == 'bool_width': changes['width'] = True
    elif bad == 'pc': changes['pc'] = first.READ_PC + 2
    elif bad == 'sp': changes['sp'] = second.FRAME_SP - 4
    elif bad in ('r0', 'r1', 'r2', 'r4', 'r5', 'lr'):
        c['regs'][14 if bad == 'lr' else int(bad[1:])] ^= 1
    elif bad in ('frame', 'caller'):
        c['sram'][second.FRAME_SP - 0x40000000 + (0 if bad == 'frame' else 36)] ^= 1
    elif bad == 'live': c['live'][first.READ_PC - 0x08000000] ^= 1
    elif bad == 'copy': c['sram'][0x3250] ^= 1
    elif bad in ('state', 'countdown', 'queue', 'old_slot', 'new_slot', 'argument', 'flag77', 'flag78'):
        address = dict(state=first.AM_BASE, countdown=first.AM_BASE + 4, queue=first.AM_BASE + 12,
            old_slot=first.AM_BASE + 24, new_slot=first.AM_BASE + 40,
            argument=first.AM_BASE + 44, flag77=0x45B77, flag78=0x45B78)[bad]
        c['low'][address] ^= 1
    elif bad == 'source0': c['owner']._known_masks[first.ADDRESS] = 0
    elif bad == 'sourcefull': c['owner']._known_masks[first.ADDRESS] = 0xFFFF
    elif bad == 'sourcevalue': c['owner']._words[first.ADDRESS] = 4
    elif bad == 'first': c['prior']['completed'] = False
    elif bad == 'first_mask': c['prior']['known_mask'] = True
    elif bad == 'request': c['second']['request']['source'] = 'diagnostic reconstruction'
    elif bad == 'request_time': c['second']['request']['commit_device_tick'] = 9
    elif bad == 'control3': c['second']['captured_native_control3']['value'] = 0
    elif bad == 'vbi': c['second']['captured_pending_vbi839']['value'] = 0x838
    elif bad == 'event_value': c['second']['virtual_inputs'][0]['control'] = 0
    elif bad == 'event_time': c['second']['virtual_inputs'][1]['device_tick'] = 12
    elif bad == 'duplicate': c['owner'].counts[second.SECOND_COUNTER] = 1
    elif bad == 'already_state2': c['second']['native_state2_observed'] = True
    with pytest.raises(Trap): issue(c, **changes)
    assert not c['model'].snapshot()['issued']


@pytest.mark.parametrize('bad', ['first_history', 'second_history', 'queue', 'frame', 'register', 'code', 'known_word'])
def test_parent_and_context_cannot_change_while_unknown_register_is_live(c, bad):
    assert issue(c) == 0
    if bad == 'first_history': c['prior']['policy'] += ' changed'
    elif bad == 'second_history': c['second']['request']['parents']['first'] = 'changed'
    elif bad == 'queue': c['low'][first.AM_BASE + 8] ^= 1
    elif bad == 'frame': c['sram'][second.FRAME_SP - 0x40000000 + 12] ^= 1
    elif bad == 'register': c['regs'][7] ^= 1
    elif bad == 'code': c['live'][first.PATH[0] - 0x08000000] ^= 1
    else: c['owner'].write_override(0x580002A6, 2, 0xAAAA)
    with pytest.raises(Trap): step(c, 0)


@pytest.mark.parametrize('bad', ['no_board', 'no_global', 'duplicate_board', 'duplicate_global', 'wrong_value', 'wrong_width'])
def test_exact_sameword_store_requires_both_observers(c, bad):
    assert issue(c) == 0
    for index in range(3): step(c, index)
    model = c['model']
    with pytest.raises(Trap):
        if bad == 'no_board':
            model.observe_guest_write(first.ADDRESS, 2, 0, pc=first.STORE_PC)
            step(c, 3)
        elif bad == 'no_global':
            assert model.write_override(first.ADDRESS, 2, 0, pc=first.STORE_PC, sp=second.FRAME_SP)
            step(c, 3)
        elif bad in ('duplicate_board', 'duplicate_global'):
            stores(c)
            if bad == 'duplicate_board':
                model.write_override(first.ADDRESS, 2, 0, pc=first.STORE_PC, sp=second.FRAME_SP)
            else: model.observe_guest_write(first.ADDRESS, 2, 0, pc=first.STORE_PC)
        else:
            model.observe_guest_write(first.ADDRESS, 4 if bad == 'wrong_width' else 2,
                                      4 if bad == 'wrong_value' else 0, pc=first.STORE_PC)


@pytest.mark.parametrize('bad', [True, 1, -1, None])
def test_second_publication_rejects_untyped_nonzero_values(c, bad):
    with pytest.raises(Trap): c['owner'].record_second_audio_ctrl2_clear(value=bad)
    assert c['owner'].counts.get(second.SECOND_COUNTER, 0) == 0


def test_second_publication_requires_existing_partial_and_cannot_be_generic_store(c):
    owner = c['owner']
    with pytest.raises(Trap): owner.record_second_audio_ctrl2_clear(pc=first.STORE_PC + 2)
    with pytest.raises(Trap): owner.write_override(first.ADDRESS, 2, 0, pc=first.STORE_PC)
    owner._known_masks[first.ADDRESS] = 0xFFFF
    with pytest.raises(Trap): owner.record_second_audio_ctrl2_clear()
    assert owner.counts.get(second.SECOND_COUNTER, 0) == 0


def external_image():
    value = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not value: pytest.skip('external OT208_UNLOCKED_FIRMWARE is required')
    return load_unlocked(value)[0].data


def cpu_fixture(c, regs=None, cpsr=0x20000033):
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM
    import unicorn.arm_const as arm
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for base, data in ((0, c['low']), (0x40000000, c['sram']),
                       (0x08000000, c['image']), (0x58000000, bytes(0x1000))):
        cpu.mem_map(base, len(data))
        cpu.mem_write(base, bytes(data))
    ids = [getattr(arm, f'UC_ARM_REG_R{n}') for n in range(13)] + [arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC]
    for register, value in zip(ids, regs or c['regs']): cpu.reg_write(register, value)
    cpu.reg_write(arm.UC_ARM_REG_CPSR, cpsr)
    return cpu, ids, arm


def test_all_16384_upper14_representatives_preserve_sameword_and_converge_without_ram_store():
    """Constructed ordinary queue/frame, real external code, every unknown lane."""
    from unicorn import UC_HOOK_MEM_WRITE
    c = context(external_image())
    cpu, ids, arm = cpu_fixture(c)
    writes, baseline = [], None
    cpu.hook_add(UC_HOOK_MEM_WRITE, lambda uc, kind, a, n, v, user: writes.append((a, n, v)))
    for upper in range(1 << 14):
        value = upper << 2
        cpu.mem_write(first.ADDRESS, value.to_bytes(2, 'little'))
        for register, scalar in zip(ids, c['initial_regs']): cpu.reg_write(register, scalar)
        cpu.reg_write(arm.UC_ARM_REG_CPSR, 0x20000033)
        cpu.emu_start(first.READ_PC | 1, first.PATH[-1], count=20)
        state = tuple(cpu.reg_read(register) for register in ids) + (cpu.reg_read(arm.UC_ARM_REG_CPSR),)
        if baseline is None: baseline = state
        assert state == baseline
        assert writes[-1] == (first.ADDRESS, 2, value)
    assert len(writes) == 16384 and baseline[0:2] == (1, 0) and baseline[-1] == 0x60000033
    assert bytes(cpu.mem_read(0, len(c['low']))) == bytes(c['low'])
    assert bytes(cpu.mem_read(0x40000000, len(c['sram']))) == bytes(c['sram'])


def test_actual_complete_next_boundary_archive_runs_native_second_clear_and_clobbers():
    """Load the genuine archive normally; execute its exact native tail in isolation."""
    from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
    from ot208.machine import OT208Machine
    from ot208.profile import OT208Profile
    import json
    from phoneemu.savestates import load_state
    value = os.environ.get('OT208_SECOND_AUDIO_OFF_CHECKPOINT')
    if not value: pytest.skip('complete external OT208_SECOND_AUDIO_OFF_CHECKPOINT is required')
    root = Path(value).resolve()
    repo = Path(__file__).resolve().parents[1]
    assert not root.is_relative_to(repo)
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not firmware: pytest.skip('external OT208_UNLOCKED_FIRMWARE is required')
    profile = OT208Profile(**json.loads((root / 'boundary-diagnostic.json').read_text())['settings'])
    machine = load_state(OT208Machine(firmware, profile),
                         root / 'next-boundary.ppst')
    # The coherent archive precedes admission of the attempted read. The later
    # diagnostic includes that admission and is one tick/instruction ahead.
    assert machine.cpu.reg(15) == first.READ_PC and machine.instruction_clock() == 198629057
    assert machine.device_clock() == 361389179
    image, owner = external_image(), machine.board.sherif
    prior = copy.deepcopy(machine.opaque_audio_off_control.snapshot())
    parent = copy.deepcopy(machine.virtual_second_wt_stop_service.snapshot())
    authority = owner.snapshot()
    low = machine.diagnostic_memory_read(0, 0x100000)
    sram = machine.diagnostic_memory_read(0x40000000, 0xA000)
    regs = [machine.cpu.reg(n) for n in range(16)]
    c = dict(image=image, low=low, sram=sram, regs=regs)
    cpu, ids, arm = cpu_fixture(c, regs, machine.cpu.cpsr)
    model = second.OpaqueSecondDSPAudioOffControl(image, enabled=True,
        memory_read=cpu.mem_read, registers=lambda n: cpu.reg_read(ids[n]),
        sherif_snapshot=owner.snapshot, record_partial=owner.record_second_audio_ctrl2_clear,
        word_known_mask=owner.word_known_mask,
        first_audio_off_snapshot=machine.opaque_audio_off_control.snapshot,
        second_wt_snapshot=machine.virtual_second_wt_stop_service.snapshot)
    writes = []
    def read(uc, kind, address, size, value, user):
        result = model.read_override(address, size, pc=uc.reg_read(ids[15]),
            sp=uc.reg_read(ids[13]), r2=uc.reg_read(ids[2]))
        assert result == 0
        uc.mem_write(address, result.to_bytes(size, 'little'))
    def write(uc, kind, address, size, value, user):
        writes.append((address, size, value, uc.reg_read(ids[15])))
        assert model.write_override(address, size, value,
            pc=uc.reg_read(ids[15]), sp=uc.reg_read(ids[13]))
        model.observe_guest_write(address, size, value, pc=uc.reg_read(ids[15]))
    def code(uc, pc, size, user):
        if model.sequence_pending:
            model.observe_instruction(pc, r0=uc.reg_read(ids[0]), r1=uc.reg_read(ids[1]),
                r2=uc.reg_read(ids[2]), cpsr=uc.reg_read(arm.UC_ARM_REG_CPSR), sp=uc.reg_read(ids[13]))
        if pc == first.PATH[-1]: uc.emu_stop()
    cpu.hook_add(UC_HOOK_MEM_READ, read, begin=first.ADDRESS, end=first.ADDRESS + 1)
    cpu.hook_add(UC_HOOK_MEM_WRITE, write)
    cpu.hook_add(UC_HOOK_CODE, code)
    cpu.emu_start(first.READ_PC | 1, 0, count=20)
    assert model.snapshot()['completed'] and writes == [(first.ADDRESS, 2, 0, first.STORE_PC)]
    assert bytes(cpu.mem_read(0, len(low))) == low and bytes(cpu.mem_read(0x40000000, len(sram))) == sram
    assert machine.opaque_audio_off_control.snapshot() == prior
    assert machine.virtual_second_wt_stop_service.snapshot() == parent
    assert owner.snapshot()['partial_words'] == authority['partial_words']
    assert owner.snapshot()['full_known_words_sha256'] == authority['full_known_words_sha256']
    assert owner.counts[second.SECOND_COUNTER] == 1
    assert owner.counts['partial_updates'] == authority['counts']['partial_updates'] + 1
    with pytest.raises(Trap, match='unknown bits'): owner.read_override(first.ADDRESS, 2)
    assert machine.cpu.reg(15) == first.READ_PC  # Isolated replay never steps the archived Machine.
