"""Actual gain4/gain4 RMW stays a passive configuration, without audio input."""
import json
import os
from pathlib import Path

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM
from unicorn import arm_const as arm

from ot208.afe_config import AFEConfiguration
from ot208.variant import load_unlocked
from phoneemu.errors import Trap


PORT = 0x80500200


def test_gain_update_preserves_other_afe_controls_and_rejects_unsupported_values():
    model = AFEConfiguration({})
    model.write_override(PORT, 2, 0x77)
    before = model.snapshot()
    assert model.write_override(PORT, 2, 0x44)
    after = model.snapshot()
    before['registers'][f'{PORT:08x}'] = 0x44
    assert after == before
    assert model.read_override(PORT, 2) == 0x44
    for width, value in ((1, 0x44), (4, 0x44), (2, 0x55), (2, 0xC44)):
        with pytest.raises(Trap): model.write_override(PORT, width, value)
    assert model.snapshot() == after


def test_actual_native_table_gain_rmw_requests44_without_touching_ram_or_other_ports():
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    capture = os.environ.get('OT208_AFE_GAIN_CHECKPOINT')
    if not firmware or not capture:
        pytest.skip('external unlocked image and complete native gain-write checkpoint are not configured')
    root = Path(capture)
    assert not (root / 'INVALID-CAPTURE.json').exists()
    image = load_unlocked(firmware)[0].data
    d = json.loads((root / 'diagnostic.json').read_text())
    low, sram = (root / 'low-ram.bin').read_bytes(), (root / 'sram.bin').read_bytes()
    registers = d['registers']['registers']
    assert registers[0] == 4 and registers[4] == PORT and registers[15] == 0x081AD114
    assert d['afe_configuration']['registers'][f'{PORT:08x}'] == 0x77
    assert low[0x45B24 + 4 * 8 + 0xD] >> 4 == 4
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for base, size, data in ((0, 0x100000, low), (0x08000000, 0x400000, image), (0x40000000, 0xA000, sram)):
        cpu.mem_map(base, size); cpu.mem_write(base, data)
    regs = tuple(getattr(arm, f'UC_ARM_REG_R{n}') for n in range(13)) + (
        arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC)
    cpu.reg_write(arm.UC_ARM_REG_CPSR, d['registers']['cpsr'])
    for reg, value in zip(regs, registers): cpu.reg_write(reg, value)
    # Re-enter immediately before the documented read; the byte comes from
    # the real captured mode4 record, before its native right shift.
    cpu.reg_write(regs[1], low[0x45B24 + 4 * 8 + 0xD])
    model, accesses = AFEConfiguration({PORT: 0x77}), []
    def read(uc, offset, width, user):
        assert offset == 0 and width == 2
        value = model.read_override(PORT, width)
        accesses.append(('read', width, value)); return value
    def write(uc, offset, width, value, user):
        assert offset == 0 and model.write_override(PORT, width, value)
        accesses.append(('write', width, value))
    cpu.mmio_map(PORT & ~0xFFF, 0x1000,
        lambda uc, offset, width, user: read(uc, offset - (PORT & 0xFFF), width, user), None,
        lambda uc, offset, width, value, user: write(uc, offset - (PORT & 0xFFF), width, value, user), None)
    cpu.emu_start(0x081AD104 | 1, 0x081AD116, count=16)
    assert cpu.reg_read(regs[15]) == 0x081AD116
    assert accesses == [('read', 2, 0x77), ('write', 2, 0x44)]
    assert model.backing[PORT] == 0x44
    assert bytes(cpu.mem_read(0, len(low))) == low
    assert bytes(cpu.mem_read(0x40000000, len(sram))) == sram
