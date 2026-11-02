"""Prepared passive RMW guard; constructed entry frames are test doubles.

External tests execute unchanged firmware instructions. Their AM queue/stack
entry is explicitly constructed, not a claim of a live WT-stop arrival.
"""
import hashlib
import json
import os
from pathlib import Path
import struct

import pytest

from ot208 import opaque_audio_off_control as echo
from ot208 import sherif
from ot208.variant import load_unlocked
from phoneemu.errors import Trap
from test_ot208_sherif import build_context


SP = 0x40005C24


def context(image):
    owner = build_context(image)['memory']
    assert owner.try_activate()
    low, sram = bytearray(0x100000), bytearray(0xA000)
    struct.pack_into('<HHHHIIIIII', low, echo.AM_BASE, 0, 0, 0, 0, 2, 2,
                     0x08184AF9, 0x00020040, 0x080D97F5, 0)
    low[echo.FLAG_ADDRESS] = 1
    low[echo.OFF_FLAG_ADDRESS] = 1
    for offset, value in ((0, echo.AM_BASE), (4, 0x080D977F), (36, 0x40003255)):
        struct.pack_into('<I', sram, SP - 0x40000000 + offset, value)
    for destination, source, size in echo.COPIES:
        sram[destination - 0x40000000:destination - 0x40000000 + size] = image[source - 0x08000000:source - 0x08000000 + size]
    regs = [echo.ADDRESS, 0x45B74, 0x80320000, 0, echo.AM_BASE, 1,
            0x580003E0, 0xBB544, 0, 0, 0x400054B0, 0x2485C, 0, SP, 0x080D9853, echo.READ_PC]
    live = bytearray(image)
    def read(address, size):
        for base, data in ((0, low), (0x08000000, live), (0x40000000, sram)):
            if base <= address < address + size <= base + len(data):
                return bytes(data[address - base:address - base + size])
        raise AssertionError('proof attempted a device or unbounded memory read')
    reg_reader = [lambda n: regs[n]]
    args = dict(memory_read=read, registers=lambda n: reg_reader[0](n),
        sherif_snapshot=owner.snapshot, record_partial=owner.record_audio_ctrl2_clear,
        word_known_mask=owner.word_known_mask)
    model = echo.OpaqueDSPAudioOffControl(image, enabled=True, **args)
    return dict(model=model, owner=owner, low=low, sram=sram, live=live, image=image,
                regs=regs, initial_regs=tuple(regs), reg_reader=reg_reader, args=args)


@pytest.fixture
def c(monkeypatch):
    image = b'\xA5' * 0x400000
    digest = hashlib.sha256(image).hexdigest()
    monkeypatch.setattr(echo, 'UNLOCKED_SHA256', digest)
    monkeypatch.setattr(sherif, 'UNLOCKED_IMAGE_SHA256', digest)
    return context(image)


def issue(c, **changes):
    args = dict(address=echo.ADDRESS, width=2, pc=echo.READ_PC, sp=SP, r2=0x80320000)
    args.update(changes)
    return c['model'].read_override(**args)


def step(c, index, **changes):
    regs = c['regs']
    regs[0] = 1 if index >= 7 else echo.ADDRESS
    regs[1] = 0
    regs[13] = SP if index < 4 else SP + 8
    regs[15] = echo.PATH[index]
    flags = (0x20000033 if index == 0 else 0x00000033 if index == 7
             else 0x60000033 if index == 8 else 0x40000033)
    args = dict(pc=regs[15], r0=regs[0], r1=regs[1], r2=regs[2], cpsr=flags, sp=regs[13])
    args.update(changes)
    c['model'].observe_instruction(**args)


def stores(c, global_first=False):
    model = c['model']
    board = lambda: model.write_override(echo.ADDRESS, 2, 0, pc=echo.STORE_PC, sp=SP)
    observed = lambda: model.observe_guest_write(echo.ADDRESS, 2, 0, pc=echo.STORE_PC)
    if global_first:
        observed()
        assert board()
    else:
        assert board()
        observed()


def test_intrinsic_default_does_not_read_sources_or_learn_initial_data(c):
    def unexpected(*args):
        raise AssertionError('disabled owner consulted metadata')
    model = echo.OpaqueDSPAudioOffControl(c['image'], **dict(c['args'],
        memory_read=unexpected, registers=unexpected, sherif_snapshot=unexpected,
        record_partial=unexpected, word_known_mask=unexpected))
    assert model.read_override(echo.ADDRESS, 2, pc=echo.READ_PC, sp=SP) is None
    assert not model.write_override(echo.ADDRESS, 2, 0, pc=echo.STORE_PC)
    assert not model.snapshot()['issued']
    with pytest.raises(Trap, match='no prior MCU-authored'):
        c['owner'].read_override(echo.ADDRESS, 2)


@pytest.mark.parametrize('global_first', [False, True])
def test_exact_sequence_records_only_two_known_zero_bits_then_discards_register_and_flags(c, global_first):
    assert issue(c) == 0
    for index in range(3):
        step(c, index)
    stores(c, global_first)
    for index in range(3, len(echo.PATH)):
        step(c, index)
    state = c['model'].snapshot()
    assert state['completed'] and not state['sequence_pending']
    assert state['known_mask'] == 3 and state['unknown_mask'] == 0xFFFC
    assert c['owner'].snapshot()['partial_words'][echo.ADDRESS] == dict(
        representative=0, known_mask=3, unknown_mask=0xFFFC)
    assert echo.ADDRESS not in c['owner'].known_words
    with pytest.raises(Trap, match='consume unknown bits'):
        c['owner'].read_override(echo.ADDRESS, 2)
    assert issue(c) is None
    assert not c['model'].write_override(echo.ADDRESS, 2, 0, pc=echo.STORE_PC, sp=SP)


@pytest.mark.parametrize('bad', ['width', 'bool_width', 'pc', 'sp', 'r0', 'r1', 'r2', 'r4', 'r5',
    'lr', 'saved_r4', 'callback_return', 'caller_return', 'code', 'copy', 'state', 'queue',
    'callback', 'argument', 'flag', 'countdown', 'off_flag', 'known', 'partial'])
def test_only_exact_initial_callback_and_uninitialized_word_can_start(c, bad):
    changes = {}
    if bad == 'width': changes['width'] = 4
    elif bad == 'bool_width': changes['width'] = True
    elif bad == 'pc': changes['pc'] = echo.READ_PC + 2
    elif bad == 'sp': changes['sp'] = SP - 4
    elif bad in ('r0', 'r1', 'r2', 'r4', 'r5', 'lr'):
        c['regs'][14 if bad == 'lr' else int(bad[1:])] ^= 1
    elif bad in ('saved_r4', 'callback_return', 'caller_return'):
        c['sram'][SP - 0x40000000 + dict(saved_r4=0, callback_return=4, caller_return=36)[bad]] ^= 1
    elif bad == 'code': c['live'][echo.READ_PC - 0x08000000] ^= 1
    elif bad == 'copy': c['sram'][0x3250] ^= 1
    elif bad in ('state', 'queue', 'callback', 'argument', 'flag', 'countdown', 'off_flag'):
        address = (echo.FLAG_ADDRESS if bad == 'flag' else echo.OFF_FLAG_ADDRESS if bad == 'off_flag'
                   else echo.AM_BASE + dict(state=0, queue=12, callback=24, argument=28, countdown=4)[bad])
        c['low'][address] ^= 1
    elif bad == 'known': c['owner'].write_override(echo.ADDRESS, 2, 0xA55A, pc=0x08000000)
    else: c['owner'].record_audio_ctrl2_clear()
    with pytest.raises(Trap):
        issue(c, **changes)
    assert not c['model'].snapshot()['issued']


@pytest.mark.parametrize('bad', ['pc', 'flags', 'r0', 'r1', 'r2', 'sp', 'preserved', 'frame',
                                'code', 'queue', 'known_words'])
def test_opaque_input_cannot_escape_into_unproved_instruction_or_context(c, bad):
    assert issue(c) == 0
    changes = {}
    if bad in ('pc', 'flags', 'r0', 'r1', 'r2', 'sp'):
        key = 'cpsr' if bad == 'flags' else bad
        changes[key] = dict(pc=echo.PATH[0] + 2, cpsr=0x60000033,
                           r0=0, r1=1, r2=0, sp=SP + 4)[key]
    elif bad == 'preserved': c['regs'][7] ^= 1
    elif bad == 'frame': c['sram'][SP - 0x40000000 + 12] ^= 1
    elif bad == 'code': c['live'][echo.PATH[0] - 0x08000000] ^= 1
    elif bad == 'queue': c['low'][echo.AM_BASE + 8] += 1
    else: c['owner'].write_override(0x580002A6, 2, 0xAAAA)
    with pytest.raises(Trap):
        step(c, 0, **changes)
    assert c['model'].sequence_pending and c['owner'].word_known_mask(echo.ADDRESS) == 0


@pytest.mark.parametrize('bad', ['no_board', 'no_global', 'duplicate_board', 'duplicate_global',
    'wrong_address', 'wrong_width', 'wrong_value', 'wrong_pc', 'write_before_store', 'generic_bypass'])
def test_partial_store_requires_both_exact_observers_without_other_writes(c, bad):
    assert issue(c) == 0
    if bad != 'write_before_store':
        for index in range(3): step(c, index)
    model = c['model']
    with pytest.raises(Trap):
        if bad == 'no_board':
            model.observe_guest_write(echo.ADDRESS, 2, 0, pc=echo.STORE_PC)
            step(c, 3)
        elif bad == 'no_global':
            model.write_override(echo.ADDRESS, 2, 0, pc=echo.STORE_PC, sp=SP)
            step(c, 3)
        elif bad in ('duplicate_board', 'duplicate_global'):
            stores(c)
            if bad == 'duplicate_board': model.write_override(echo.ADDRESS, 2, 0, pc=echo.STORE_PC, sp=SP)
            else: model.observe_guest_write(echo.ADDRESS, 2, 0, pc=echo.STORE_PC)
        elif bad == 'generic_bypass':
            c['owner'].write_override(echo.ADDRESS, 2, 0, pc=echo.STORE_PC)
        else:
            address, width, value, pc = echo.ADDRESS, 2, 0, echo.STORE_PC
            if bad == 'wrong_address': address += 2
            elif bad == 'wrong_width': width = 4
            elif bad == 'wrong_value': value = 4
            elif bad == 'wrong_pc': pc += 2
            model.observe_guest_write(address, width, value, pc=pc)


@pytest.mark.parametrize('bad', [True, 1, -1, 0x10000, None])
def test_authoritative_partial_clear_rejects_any_nonzero_or_untyped_representative(c, bad):
    with pytest.raises(Trap): c['owner'].record_audio_ctrl2_clear(value=bad)
    assert c['owner'].word_known_mask(echo.ADDRESS) == 0


def test_authoritative_clear_requires_exact_pc_active_owner_and_uninitialized_word(c):
    owner = c['owner']
    with pytest.raises(Trap): owner.record_audio_ctrl2_clear(pc=echo.STORE_PC + 2)
    owner.enabled = False
    with pytest.raises(Trap): owner.record_audio_ctrl2_clear()
    owner.enabled = True
    assert owner.record_audio_ctrl2_clear()
    with pytest.raises(Trap): owner.record_audio_ctrl2_clear()
    assert owner.word_known_mask(echo.ADDRESS) == 3
    assert owner.write_override(echo.ADDRESS, 2, 0xA55A, pc=0x08000000)
    assert owner.read_override(echo.ADDRESS, 2) == 0xA55A


def test_factory_requires_typed_enable_callbacks_and_external_identity(c):
    with pytest.raises(ValueError, match='boolean'):
        echo.OpaqueDSPAudioOffControl(c['image'], enabled=1, **c['args'])
    with pytest.raises(ValueError, match='identity'):
        echo.OpaqueDSPAudioOffControl(c['image'][:-1], **c['args'])
    with pytest.raises(ValueError, match='callbacks'):
        echo.OpaqueDSPAudioOffControl(c['image'], **dict(c['args'], registers=None))


def external_image():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE') or os.environ.get('OT208_UNLOCKED_DIR')
    if not path:
        pytest.skip('external unlocked firmware input is not configured')
    return load_unlocked(path)[0].data


def native_fixture():
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM
    import unicorn.arm_const as arm
    c = context(external_image())
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for base, data in ((0, c['low']), (0x40000000, c['sram']),
                       (0x08000000, c['image']), (0x58000000, bytes(0x1000))):
        cpu.mem_map(base, len(data))
        cpu.mem_write(base, bytes(data))
    ids = [getattr(arm, f'UC_ARM_REG_R{n}') for n in range(13)] + [arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC]
    for register, value in zip(ids, c['regs']): cpu.reg_write(register, value)
    c['reg_reader'][0] = lambda n: cpu.reg_read(ids[n])
    c['model']._read = cpu.mem_read
    return c, cpu, ids, arm


@pytest.mark.parametrize('global_first', [False, True])
def test_constructed_entry_runs_external_native_clear_pop_and_real_caller_clobber(global_first):
    from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
    c, cpu, ids, arm = native_fixture()
    model, writes = c['model'], []
    def read(uc, kind, address, size, value, user):
        result = model.read_override(address, size, pc=uc.reg_read(ids[15]), sp=uc.reg_read(ids[13]), r2=uc.reg_read(ids[2]))
        assert result == 0
        uc.mem_write(address, result.to_bytes(size, 'little'))
    def write(uc, kind, address, size, value, user):
        pc = uc.reg_read(ids[15])
        writes.append((pc, address, size, value))
        board = lambda: model.write_override(address, size, value, pc=pc, sp=uc.reg_read(ids[13]))
        observed = lambda: model.observe_guest_write(address, size, value, pc=pc)
        if global_first:
            observed()
            assert board()
        else:
            assert board()
            observed()
    def code(uc, pc, size, user):
        if model.sequence_pending:
            model.observe_instruction(pc, r0=uc.reg_read(ids[0]), r1=uc.reg_read(ids[1]),
                r2=uc.reg_read(ids[2]), cpsr=uc.reg_read(arm.UC_ARM_REG_CPSR), sp=uc.reg_read(ids[13]))
        if pc == echo.PATH[-1]: uc.emu_stop()
    cpu.hook_add(UC_HOOK_MEM_READ, read, begin=echo.ADDRESS, end=echo.ADDRESS + 1)
    cpu.hook_add(UC_HOOK_MEM_WRITE, write)
    cpu.hook_add(UC_HOOK_CODE, code)
    cpu.reg_write(arm.UC_ARM_REG_CPSR, 0x20000033)
    before_low, before_sram = bytes(c['low']), bytes(c['sram'])
    cpu.emu_start(echo.READ_PC | 1, 0, count=20)
    assert model.snapshot()['completed'] and writes == [(echo.STORE_PC, echo.ADDRESS, 2, 0)]
    assert tuple(cpu.reg_read(ids[n]) for n in (0, 1, 2, 13)) == (1, 0, 0x80320000, SP + 8)
    assert cpu.reg_read(arm.UC_ARM_REG_CPSR) == 0x60000033
    assert bytes(cpu.mem_read(0, len(before_low))) == before_low
    assert bytes(cpu.mem_read(0x40000000, len(before_sram))) == before_sram
    assert bytes(cpu.mem_read(0x08000000, len(c['image']))) == c['image']
    assert c['owner'].word_known_mask(echo.ADDRESS) == 3
    with pytest.raises(Trap, match='consume unknown bits'): c['owner'].read_override(echo.ADDRESS, 2)


def test_all_65536_native_words_preserve_upper14_in_same_word_and_converge_at_known_caller_gate():
    from unicorn import UC_HOOK_MEM_WRITE
    c, cpu, ids, arm = native_fixture()
    writes = []
    cpu.hook_add(UC_HOOK_MEM_WRITE, lambda uc, kind, address, size, value, user: writes.append((address, size, value)))
    baseline = None
    for scalar in range(0x10000):
        cpu.mem_write(echo.ADDRESS, scalar.to_bytes(2, 'little'))
        for register, value in zip(ids, c['initial_regs']): cpu.reg_write(register, value)
        cpu.reg_write(arm.UC_ARM_REG_CPSR, 0x20000033)
        cpu.emu_start(echo.READ_PC | 1, echo.PATH[-1], count=20)
        state = tuple(cpu.reg_read(register) for register in ids) + (cpu.reg_read(arm.UC_ARM_REG_CPSR),)
        if baseline is None: baseline = state
        assert state == baseline
        assert writes[-1] == (echo.ADDRESS, 2, scalar & 0xFFFC)
    assert len(writes) == 65536 and baseline[0:2] == (1, 0) and baseline[-1] == 0x60000033
    assert bytes(cpu.mem_read(0, len(c['low']))) == bytes(c['low'])
    assert bytes(cpu.mem_read(0x40000000, len(c['sram']))) == bytes(c['sram'])


def test_actual_839_capture_native_tail_preserves_zero_countdown_and_unknown_control_bits():
    """Actual captured RAM/registers; only the pending MCU output is recorded.

    This isolated tail fixture supplies no virtual WT event or DSP reply and
    does not claim that the live paused process accepted839 or reached state2.
    """
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
    import unicorn.arm_const as arm
    capture = os.environ.get('OT208_AUDIO_OFF_CHECKPOINT')
    if not capture:
        pytest.skip('complete external native839 checkpoint is not configured')
    root, image = Path(capture), external_image()
    diagnostic_bytes = (root / 'diagnostic.json').read_bytes()
    assert hashlib.sha256(diagnostic_bytes).hexdigest() == '2dc41364816eb66f9422923692fe9980796157da31cc0a8cea38979f36689286'
    diagnostic = json.loads(diagnostic_bytes)
    low, sram = (root / 'low-ram.bin').read_bytes(), (root / 'sram.bin').read_bytes()
    words = {int(address, 16): value for address, value in
             json.loads((root / 'sherif-authored-words.json').read_text()).items()}
    assert struct.unpack_from('<4I', low, echo.AM_BASE) == (0, 0, 2, 2)
    assert low[echo.FLAG_ADDRESS] == 0 and low[echo.OFF_FLAG_ADDRESS] == 1
    assert struct.unpack_from('<I', image, 0xD9050)[0] == 0x45B74
    owner = sherif.KnownMCUSherif(image, enabled=True,
        peer_snapshot=lambda: diagnostic['dsp_boot_peer'],
        configuration_snapshot=lambda: diagnostic['dsp_configuration'],
        audio_snapshot=lambda: diagnostic['dsp_audio_configuration'],
        opaque_snapshot=lambda: diagnostic['opaque_dsp_word'],
        peer_words=lambda: {}, configuration_words=lambda: {}, audio_words=lambda: {})
    # Restore the actual authoritative map/masks as captured. Active readiness
    # still revalidates the real diagnostic owners; it cannot reseed the map.
    owner._words = dict(words)
    owner._known_masks = {address: 0xFFFF for address in words}
    for address, state in diagnostic['known_mcu_sherif']['partial_words'].items():
        owner._words[int(address)] = state['representative']
        owner._known_masks[int(address)] = state['known_mask']
    owner.active = True
    owner.counts = dict(diagnostic['known_mcu_sherif']['counts'])
    assert owner.snapshot()['full_known_words_sha256'] == diagnostic['known_mcu_sherif']['full_known_words_sha256']
    assert owner.word_known_mask(echo.ADDRESS) == 0
    before_known = owner.known_words
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for base, data in ((0, low), (0x40000000, sram), (0x08000000, image),
                       (0x58000000, bytes(0x1000)), (0x80320000, bytes(0x1000))):
        cpu.mem_map(base, len(data))
        cpu.mem_write(base, data)
    ids = [getattr(arm, f'UC_ARM_REG_R{n}') for n in range(13)] + [arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC]
    cpu.reg_write(arm.UC_ARM_REG_CPSR, diagnostic['registers']['cpsr'])
    for register, value in zip(ids, diagnostic['registers']['registers']): cpu.reg_write(register, value)
    model = echo.OpaqueDSPAudioOffControl(image, memory_read=cpu.mem_read,
        registers=lambda n: cpu.reg_read(ids[n]), sherif_snapshot=owner.snapshot,
        word_known_mask=owner.word_known_mask, record_partial=owner.record_audio_ctrl2_clear, enabled=True)
    writes = []
    def read(uc, kind, address, size, value, user):
        assert address == echo.ADDRESS and size == 2
        result = model.read_override(address, size, pc=uc.reg_read(ids[15]),
            sp=uc.reg_read(ids[13]), r2=uc.reg_read(ids[2]))
        assert result == 0
        uc.mem_write(address, result.to_bytes(size, 'little'))
    def write(uc, kind, address, size, value, user):
        pc = uc.reg_read(ids[15])
        writes.append((pc, address, size, value))
        if model.sequence_pending:
            assert model.write_override(address, size, value, pc=pc, sp=uc.reg_read(ids[13]))
            model.observe_guest_write(address, size, value, pc=pc)
        else:
            assert (pc, address, size, value) in (
                (0x080D9844, 0x80320004, 2, 0x839),
                (0x081844F8, echo.FLAG_ADDRESS, 1, 1))
    def code(uc, pc, size, user):
        if model.sequence_pending:
            model.observe_instruction(pc, r0=uc.reg_read(ids[0]), r1=uc.reg_read(ids[1]),
                r2=uc.reg_read(ids[2]), cpsr=uc.reg_read(arm.UC_ARM_REG_CPSR), sp=uc.reg_read(ids[13]))
        if pc == echo.PATH[-1]: uc.emu_stop()
    cpu.hook_add(UC_HOOK_MEM_READ, read, begin=0x58000000, end=0x58000FFF)
    cpu.hook_add(UC_HOOK_MEM_READ, read, begin=0x80320000, end=0x80320FFF)
    cpu.hook_add(UC_HOOK_MEM_WRITE, write)
    cpu.hook_add(UC_HOOK_CODE, code)
    assert cpu.reg_read(ids[15]) == 0x080D9844
    cpu.emu_start(0x080D9845, 0, count=40)
    assert model.snapshot()['completed'] and cpu.reg_read(ids[15]) == echo.PATH[-1]
    assert writes == [(0x080D9844, 0x80320004, 2, 0x839),
                      (0x081844F8, echo.FLAG_ADDRESS, 1, 1),
                      (echo.STORE_PC, echo.ADDRESS, 2, 0)]
    expected_low = bytearray(low)
    expected_low[echo.FLAG_ADDRESS] = 1
    assert bytes(cpu.mem_read(0, len(low))) == expected_low
    assert bytes(cpu.mem_read(0x40000000, len(sram))) == sram
    assert bytes(cpu.mem_read(0x08000000, len(image))) == image
    assert owner.known_words == before_known and owner.word_known_mask(echo.ADDRESS) == 3
    assert cpu.reg_read(ids[0]) == 1 and cpu.reg_read(ids[1]) == 0
    assert cpu.reg_read(arm.UC_ARM_REG_CPSR) == 0x60000033
    with pytest.raises(Trap, match='consume unknown bits'): owner.read_override(echo.ADDRESS, 2)
