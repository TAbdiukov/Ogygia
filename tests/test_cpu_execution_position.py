"""A cheap diagnostic read must remain a fresh, read-only architectural view."""
import pytest
from unicorn import UC_HOOK_CODE, UC_ERR_HANDLE, UcError
from unicorn.arm_const import UC_ARM_REG_CPSR
from phoneemu.cpu import CPUModel, ResetState, UnicornCPU
from phoneemu import cpu as module


@pytest.mark.parametrize('model', ['TI925T', 'ARM926'])
@pytest.mark.parametrize('mode', [0x10, 0x11, 0x12, 0x13, 0x17, 0x1B, 0x1F])
@pytest.mark.parametrize('thumb', [False, True])
def test_position_follows_live_registers_and_context_restore(model, mode, thumb):
    cpu = UnicornCPU(model, native_hooks='python')
    cpu.uc.mem_map(0x1000, 0x1000)
    cpu.uc.reg_write(UC_ARM_REG_CPSR, 0xA00000C0 | mode)
    cpu.branch(0x1001 if thumb else 0x1000)
    before = cpu.snapshot()
    first = cpu.execution_position()
    assert first == (before['registers'][15], before['cpsr'])
    assert cpu.snapshot() == before
    context = cpu.save()
    cpu.branch(0x1100)
    assert cpu.execution_position() == (0x1100, cpu.cpsr)
    cpu.uc.context_restore(context)
    assert cpu.execution_position() == first
    cpu.reset(ResetState(cpsr=0xD3))
    assert cpu.execution_position() == (0, 0xD3)


@pytest.mark.parametrize('endianness', ['little', 'big'])
def test_position_inside_native_callbacks(endianness):
    cpu = UnicornCPU(CPUModel(endianness=endianness), arm7_unaligned=False,
                     native_hooks='python')
    cpu.uc.mem_map(0x1000, 0x1000)
    cpu.uc.mem_write(0x1000, b''.join(op.to_bytes(4, endianness)
                                   for op in (0xE3A00001, 0xE3500001)))
    seen = []
    def observe(uc, address, size, data):
        position = cpu.execution_position()
        assert position == (cpu.reg(15), cpu.cpsr)
        seen.append(position)
    cpu.uc.hook_add(UC_HOOK_CODE, observe)
    cpu.branch(0x1000)
    cpu.run(2)
    assert [pc for pc, _ in seen] == [0x1000, 0x1004]
    assert cpu.execution_position() == (0x1008, cpu.cpsr)
    assert cpu.cpsr & 0x40000000  # CMP updated Z; no cached flags.


def test_position_propagates_backend_failure(monkeypatch):
    cpu = UnicornCPU(native_hooks='python')
    monkeypatch.setattr(module.binding.uclib, 'uc_reg_read_batch', lambda *args: UC_ERR_HANDLE)
    with pytest.raises(UcError) as error:
        cpu.execution_position()
    assert error.value.errno == UC_ERR_HANDLE
