"""Unknown high bits remain unknown while native code authors one control bit."""
import hashlib
import os
import struct

import pytest

from ot208 import opaque_dsp_bit0_control as echo
from ot208 import sherif
from ot208.variant import load_unlocked
from phoneemu.errors import Trap
from test_ot208_sherif import build_context


SP = 0x40005C54


def context(image):
    owner = build_context(image)['memory']
    assert owner.try_activate()
    low, sram = bytearray(0x100000), bytearray(0xA000)
    low[echo.MODE_ADDRESS] = 1
    for offset, value in ((4, 0x0819A63B), (0x1C, 0x080EF065), (0x34, 0x0819A26B),
                          (0x3C, 0x40000E63), (0x44, 0x08127069)):
        struct.pack_into('<I', sram, SP - 0x40000000 + offset, value)
    regs = [0x58000360, 1, 0x80230000, 1, echo.MODE_ADDRESS, 0xFB34, 0, 0x24830,
            0, 0, 0x400054B0, 0x2485C, 0x08196C11, SP, 0x080EFBB3, echo.READ_PC]
    live = bytearray(image)
    def read(address, size):
        for base, data in ((0, low), (0x08000000, live), (0x40000000, sram)):
            if base <= address < address + size <= base + len(data):
                return bytes(data[address - base:address - base + size])
        raise AssertionError('a proof attempted a device or unbounded read')
    reg_reader = [lambda n: regs[n]]
    args = dict(memory_read=read, registers=lambda n: reg_reader[0](n),
        sherif_snapshot=owner.snapshot, word_known_mask=owner.word_known_mask,
        record_partial=owner.record_bit0_control_update)
    model = echo.OpaqueDSPBit0ControlEcho(image, enabled=True, **args)
    return dict(model=model, owner=owner, low=low, sram=sram, live=live, image=image,
                regs=regs, reg_reader=reg_reader, args=args)


@pytest.fixture
def c(monkeypatch):
    image = b'\xA5' * 0x400000
    digest = hashlib.sha256(image).hexdigest()
    monkeypatch.setattr(echo, 'UNLOCKED_SHA256', digest)
    monkeypatch.setattr(sherif, 'UNLOCKED_IMAGE_SHA256', digest)
    return context(image)


def issue(c, **changes):
    args = dict(address=echo.ADDRESS, width=2, pc=echo.READ_PC, sp=SP, r2=c['regs'][2])
    args.update(changes)
    return c['model'].read_override(**args)


def test_disabled_default_and_unknown_generic_read_never_learn_a_reset_value(c):
    model = echo.OpaqueDSPBit0ControlEcho(c['image'], **c['args'])
    assert model.read_override(echo.ADDRESS, 2, pc=echo.READ_PC, sp=SP) is None
    assert not model.sequence_pending and not model.snapshot()['issued']
    assert not model.write_override(echo.ADDRESS, 2, 1, pc=echo.STORE_PC)
    with pytest.raises(Trap, match='no prior MCU-authored'):
        c['owner'].read_override(echo.ADDRESS, 2)


@pytest.mark.parametrize('bad', ['width', 'pc', 'sp', 'register', 'mode', 'frame', 'code', 'known_word'])
def test_missing_exact_context_remains_diagnostic_without_partial_update(c, bad):
    options = {}
    if bad == 'width': options['width'] = 4
    elif bad == 'pc': options['pc'] = echo.READ_PC + 2
    elif bad == 'sp': options['sp'] = SP - 4
    elif bad == 'register': c['regs'][14] = 0x080EFFB3  # Disproved transposed caller.
    elif bad == 'mode': c['low'][echo.MODE_ADDRESS] = 0
    elif bad == 'frame': c['sram'][SP - 0x40000000 + 4] ^= 1
    elif bad == 'code': c['live'][echo.READ_PC - 0x08000000] ^= 1
    else: c['owner'].write_override(echo.ADDRESS, 2, 0, pc=0x08000000)
    with pytest.raises(Trap): issue(c, **options)
    assert not c['model'].snapshot()['issued']
    assert c['owner'].word_known_mask(echo.ADDRESS) == (0xFFFF if bad == 'known_word' else 0)


def test_store_cannot_bypass_exact_native_gate_or_be_marked_fully_known(c):
    assert issue(c) == 0
    with pytest.raises(Trap): c['model'].write_override(echo.ADDRESS, 2, 1, pc=echo.STORE_PC, sp=SP)
    with pytest.raises(Trap): c['owner'].write_override(echo.ADDRESS, 2, 1, pc=echo.STORE_PC)
    assert c['owner'].word_known_mask(echo.ADDRESS) == 0


@pytest.mark.parametrize('bad', ['pc', 'flags', 'r0', 'r1', 'r2', 'sp', 'preserved', 'mode', 'frame'])
def test_first_native_step_cannot_escape_before_clobber(c, bad):
    assert issue(c) == 0
    c['regs'][15], c['regs'][1] = echo.PATH[0], 0
    args = dict(pc=echo.PATH[0], r0=c['regs'][0], r1=0, r2=c['regs'][2], cpsr=0x60000033, sp=SP)
    if bad == 'flags': args['cpsr'] ^= 1
    elif bad in args: args[bad] ^= 2 if bad == 'pc' else 1
    elif bad == 'preserved': c['regs'][7] ^= 1
    elif bad == 'mode': c['low'][echo.MODE_ADDRESS] = 0
    else: c['sram'][SP - 0x40000000] ^= 1
    with pytest.raises(Trap): c['model'].observe_instruction(**args)
    assert c['model'].sequence_pending and c['owner'].word_known_mask(echo.ADDRESS) == 0


def external_image():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE') or os.environ.get('OT208_UNLOCKED_DIR')
    if not path:
        pytest.skip('external unlocked firmware input is not configured')
    return load_unlocked(path)[0].data


def native_fixture(image):
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM
    import unicorn.arm_const as arm
    c = context(image)
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for base, data in ((0, c['low']), (0x40000000, c['sram']), (0x08000000, image),
                       (0x58000000, bytes(0x1000))):
        cpu.mem_map(base, len(data)); cpu.mem_write(base, bytes(data))
    ids = [getattr(arm, f'UC_ARM_REG_R{n}') for n in range(13)] + [arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC]
    for reg, value in zip(ids, c['regs']): cpu.reg_write(reg, value)
    c['reg_reader'][0] = lambda n: cpu.reg_read(ids[n])
    c['model']._read = cpu.mem_read
    return c, cpu, ids, arm


@pytest.mark.parametrize('global_first', [False, True])
def test_unchanged_native_echo_and_caller_clobber_record_only_the_one_authored_bit(global_first):
    from unicorn import UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, UC_HOOK_CODE
    image = external_image()
    c, cpu, ids, arm = native_fixture(image)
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
        if global_first: observed(); assert board()
        else: assert board(); observed()
    def code(uc, pc, size, user):
        if model.sequence_pending:
            model.observe_instruction(pc, r0=uc.reg_read(ids[0]), r1=uc.reg_read(ids[1]),
                r2=uc.reg_read(ids[2]), cpsr=uc.reg_read(arm.UC_ARM_REG_CPSR), sp=uc.reg_read(ids[13]))
        if pc == echo.GATE_PC: uc.emu_stop()
    cpu.hook_add(UC_HOOK_MEM_READ, read, begin=echo.ADDRESS, end=echo.ADDRESS + 1)
    cpu.hook_add(UC_HOOK_MEM_WRITE, write)
    cpu.hook_add(UC_HOOK_CODE, code)
    cpu.reg_write(arm.UC_ARM_REG_CPSR, 0x60000033)
    cpu.emu_start(echo.READ_PC | 1, 0, count=30)
    assert model.snapshot()['completed'] and not model.sequence_pending
    assert writes == [(echo.STORE_PC, echo.ADDRESS, 2, 1)]
    assert c['owner'].word_known_mask(echo.ADDRESS) == 1 and echo.ADDRESS not in c['owner'].known_words
    with pytest.raises(Trap, match='consume unknown bits'): c['owner'].read_override(echo.ADDRESS, 2)
    assert bytes(cpu.mem_read(0x08000000, len(image))) == image
    assert cpu.reg_read(ids[0]) == 1 and cpu.reg_read(ids[1]) == echo.CLOBBER_VALUE
    assert cpu.reg_read(arm.UC_ARM_REG_CPSR) == 0x80000033
    # A later actual full MCU overwrite may establish all bits; this guard does
    # not admit another partially unknown read or silently reuse the old input.
    assert model.read_override(echo.ADDRESS, 2, pc=echo.READ_PC, sp=SP) is None
    c['owner'].write_override(echo.ADDRESS, 2, 0xA55A, pc=0x08000000)
    assert c['owner'].read_override(echo.ADDRESS, 2) == 0xA55A


def test_all_65536_native_source_words_echo_only_to_same_word_and_converge_at_real_caller_gate():
    from unicorn import UC_HOOK_MEM_WRITE
    image = external_image()
    c, cpu, ids, arm = native_fixture(image)
    stores = []
    cpu.hook_add(UC_HOOK_MEM_WRITE, lambda uc, kind, address, size, value, user: stores.append((address, size, value)))
    expected = None
    for scalar in range(0x10000):
        cpu.mem_write(echo.ADDRESS, scalar.to_bytes(2, 'little'))
        for n in (0, 1, 2, 14): cpu.reg_write(ids[n], c['regs'][n])
        cpu.reg_write(arm.UC_ARM_REG_CPSR, 0x60000033)
        cpu.emu_start(echo.READ_PC | 1, echo.GATE_PC, count=30)
        state = tuple(cpu.reg_read(reg) for reg in ids) + (cpu.reg_read(arm.UC_ARM_REG_CPSR),)
        if expected is None: expected = state
        assert state == expected
        assert stores[-1] == (echo.ADDRESS, 2, scalar | 1)
    assert len(stores) == 0x10000
    assert expected[0:3] == (1, echo.CLOBBER_VALUE, 1) and expected[-1] == 0x80000033
    assert bytes(cpu.mem_read(0x08000000, len(image))) == image
