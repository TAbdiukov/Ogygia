"""ARMv4T exception state tested with independent synthetic guest instructions."""
import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR, UC_ARM_REG_SPSR
from phoneemu.cpu import UnicornCPU


def words(*values):
    return b''.join(value.to_bytes(4, 'little') for value in values)


def cpu(cpsr=0x13):
    core = UnicornCPU(native_hooks='python')
    core.uc.mem_map(0, 0x4000)
    core.uc.reg_write(UC_ARM_REG_CPSR, cpsr)
    core.branch(0x1000 | bool(cpsr & 0x20))
    return core


def test_reset_vector_at_address_zero_executes_original_instruction():
    core = cpu()
    # LDR pc,[pc,#0x18], followed by its actual literal at vector+0x20.
    core.uc.mem_write(0, words(0xE59FF018))
    core.uc.mem_write(0x20, words(0x1000))
    core.uc.mem_write(0x1000, words(0xE3A0002A))
    core.branch(0)
    core.run(2)
    assert core.reg(0) == 42 and core.reg(15) == 0x1004


@pytest.mark.parametrize('thumb', [False, True])
@pytest.mark.parametrize('kind,mode,vector,advance', [
    ('irq', 0x12, 0x18, 4), ('fiq', 0x11, 0x1C, 4),
    ('swi', 0x13, 0x08, None), ('undefined', 0x1B, 0x04, None),
    ('prefetch_abort', 0x17, 0x0C, 4), ('data_abort', 0x17, 0x10, 8)])
def test_exception_entry_preserves_flags_banks_and_records_architectural_link(thumb, kind, mode, vector, advance):
    original = 0xA000001F | (0x20 if thumb else 0)
    core = cpu(original)
    core.set_reg(13, 0x3000)
    core.set_reg(14, 0x1234)
    core.set_reg(8, 0x87654321)
    assert core.take_exception(kind)
    assert core.reg(15) == vector
    assert core.reg(14) == 0x1000 + (advance if advance is not None else 2 if thumb else 4)
    assert core.cpsr == (original & ~0x3F) | mode | (0xC0 if kind == 'fiq' else 0x80)
    assert core.uc.reg_read(UC_ARM_REG_SPSR) == original
    assert core.reg(13) == 0
    if kind == 'fiq':
        assert core.reg(8) == 0
    else:
        assert core.reg(8) == 0x87654321
    core.uc.reg_write(UC_ARM_REG_CPSR, original)
    assert core.reg(13) == 0x3000 and core.reg(14) == 0x1234
    assert core.reg(8) == 0x87654321


@pytest.mark.parametrize('kind,cpsr', [('irq', 0x93), ('fiq', 0x53)])
def test_masked_interrupt_does_not_change_any_visible_cpu_state(kind, cpsr):
    core = cpu(cpsr)
    core.uc.reg_write(UC_ARM_REG_SPSR, 0x11111111)
    before = core.snapshot()
    assert not core.take_exception(kind)
    assert core.snapshot() == before
    assert core.uc.reg_read(UC_ARM_REG_SPSR) == 0x11111111
    assert core.last_exception is None


@pytest.mark.parametrize('thumb', [False, True])
def test_guest_irq_exception_return_restores_arm_thumb_flags_and_banked_stack(thumb):
    original = 0xB0000013 | (0x20 if thumb else 0)
    core = cpu(original)
    core.set_reg(13, 0x3000)
    core.uc.mem_write(0x18, words(0xE25EF004))  # SUBS pc,lr,#4.
    core.uc.mem_write(0x1000, b'\x2a\x21' if thumb else words(0xE3A0102A))
    assert core.take_exception('irq')
    core.set_reg(13, 0x2800)
    core.run(1)
    assert core.reg(15) == 0x1000 and core.cpsr == original
    assert core.reg(13) == 0x3000
    core.run(1)
    assert core.reg(1) == 42
    core.uc.reg_write(UC_ARM_REG_CPSR, 0x12)
    assert core.reg(13) == 0x2800


def test_fiq_banked_registers_and_exception_return():
    core = cpu(0x13)
    for number in range(8, 15):
        core.set_reg(number, 0x11110000 + number)
    core.uc.mem_write(0x1C, words(0xE25EF004))
    assert core.take_exception('fiq')
    for number in range(8, 14):
        assert core.reg(number) == 0
        core.set_reg(number, 0x22220000 + number)
    core.run(1)
    for number in range(8, 15):
        assert core.reg(number) == 0x11110000 + number
    assert core.reg(15) == 0x1000 and core.cpsr == 0x13


def test_nested_irq_uses_guest_saved_spsr_and_stack_then_returns_twice():
    core = cpu(0xA000001F)
    core.set_reg(13, 0x3800)
    core.set_reg(0, 0x12345678)
    core.uc.reg_write(UC_ARM_REG_CPSR, 0x12)
    core.set_reg(13, 0x3000)
    core.uc.reg_write(UC_ARM_REG_CPSR, 0xA000001F)
    # The guest saves IRQ LR/SPSR before enabling IRQ in SVC, then restores
    # them after returning to IRQ mode. This deliberately exercises nested
    # overwrites of the IRQ bank, rather than emulating a host context stack.
    core.uc.mem_write(0x18, words(
        0xE24EE004, 0xE92D4001, 0xE14F0000, 0xE92D0001, 0xE321F013,
        0xE321F092, 0xE8BD0001, 0xE16FF000, 0xE8FD8001))
    assert core.take_exception('irq')
    core.run(5)
    assert core.reg(15) == 0x2C and core.cpsr & 0xFF == 0x13
    assert core.take_exception('irq')
    core.run(9)
    assert core.reg(15) == 0x2C and core.cpsr & 0xFF == 0x13
    core.run(4)
    assert core.reg(15) == 0x1000 and core.cpsr == 0xA000001F
    assert core.reg(13) == 0x3800 and core.reg(0) == 0x12345678
    core.uc.reg_write(UC_ARM_REG_CPSR, 0x12)
    assert core.reg(13) == 0x3000


@pytest.mark.parametrize('thumb', [False, True])
def test_original_swi_instruction_enters_vector_and_guest_movs_pc_lr_returns(thumb):
    core = cpu(0x1F | (0x20 if thumb else 0))
    core.enable_exception_vectors()
    core.uc.mem_write(0x1000, b'\x42\xdf' if thumb else words(0xEF000042))
    core.uc.mem_write(8, words(0xE1B0F00E))  # MOVS pc,lr.
    original = core.cpsr
    core.run(10)
    assert core.last_stop_reason == 'exception_entry'
    assert core.reg(15) == 8 and core.cpsr & 0xFF == 0x93
    assert core.uc.reg_read(UC_ARM_REG_SPSR) == original
    assert core.reg(14) == 0x1000 + (2 if thumb else 4)
    core.run(1)
    assert core.reg(15) == 0x1000 + (2 if thumb else 4)
    assert core.cpsr == original


@pytest.mark.parametrize('thumb', [False, True])
def test_original_undefined_instruction_enters_undefined_vector(thumb):
    core = cpu(0x1F | (0x20 if thumb else 0))
    core.enable_exception_vectors()
    # Reserved condition 0xE in Thumb; ARM permanently undefined encoding.
    core.uc.mem_write(0x1000, b'\x00\xde' if thumb else words(0xE7F000F0))
    core.run(5)
    assert core.last_stop_reason == 'exception_entry'
    assert core.reg(15) == 4 and core.cpsr & 0xFF == 0x9B
    assert core.reg(14) == 0x1000 + (2 if thumb else 4)


def test_exception_vector_base_and_invalid_arguments_are_explicit():
    core = cpu()
    before = core.snapshot()
    for kind, args in [('wrong', {}), ('irq', {'vector_base': 1}),
                       ('irq', {'instruction_address': 0x1001})]:
        with pytest.raises(ValueError):
            core.take_exception(kind, **args)
        assert core.snapshot() == before
    assert core.take_exception('irq', vector_base=0x2000)
    assert core.reg(15) == 0x2018
