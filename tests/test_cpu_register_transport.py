"""Fixed ARM observations read live banks and retain independent snapshots."""
import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from phoneemu.cpu import CPUModel, REGS, UnicornCPU


@pytest.mark.parametrize('model',['TI925T','ARM926'])
@pytest.mark.parametrize('endianness',['little','big'])
def test_fixed_register_reads_and_batch_snapshot_follow_live_banked_backend(model,endianness):
    cpu = UnicornCPU(CPUModel(model,endianness=endianness),
        native_hooks='python',arm7_unaligned=endianness == 'little')
    for mode in (0x13,0x11,0x12):
        cpu.uc.reg_write(UC_ARM_REG_CPSR,0xA00000C0 | mode)
        for index,register in enumerate(REGS):
            cpu.uc.reg_write(register,(0x12340000 | mode << 8 | index*4))
    snapshots = []
    for mode in (0x13,0x11,0x12,0x13):
        cpu.uc.reg_write(UC_ARM_REG_CPSR,0xA00000C0 | mode)
        expected = {'registers':[cpu.uc.reg_read(register) for register in REGS],
                    'cpsr':cpu.uc.reg_read(UC_ARM_REG_CPSR)}
        assert [cpu.reg(index) for index in range(16)] == expected['registers']
        assert cpu.reg(-1) == expected['registers'][15]
        assert cpu.cpsr == expected['cpsr']
        assert cpu.execution_position() == (expected['registers'][15],expected['cpsr'])
        saved = cpu.snapshot()
        assert saved == expected
        snapshots.append((saved,expected))
    cpu.set_reg(0,0xFFFFFFFF)
    assert cpu.reg(0) == 0xFFFFFFFF
    assert all(saved == expected for saved,expected in snapshots)
    assert cpu.snapshot()['registers'][0] == 0xFFFFFFFF


def test_register_index_errors_and_live_external_writes_retain_public_contract():
    cpu = UnicornCPU(native_hooks='python')
    for invalid in (16,-17):
        with pytest.raises(IndexError):
            cpu.reg(invalid)
    with pytest.raises(TypeError):
        cpu.reg('0')
    for value in (0,0xFFFFFFFF,0x80000000,7):
        cpu.uc.reg_write(REGS[4],value)
        assert cpu.reg(4) == value
        assert cpu.snapshot()['registers'][4] == value
