"""Native interpolation selection is R/W configuration, never audio completion."""
import copy
import json
import os
from pathlib import Path

import pytest

from ot208.afe_config import AFEConfiguration
from phoneemu.errors import Trap


ADDRESS = 0x80400024


def test_actual_dither_preserving_bypass_word_is_retained_without_starting_operation():
    backing = {}
    model = AFEConfiguration(backing)
    assert model.write_override(ADDRESS, 2, 0x100)
    before = dict(backing)
    assert model.write_override(ADDRESS, 2, 0x900)
    assert model.read_override(ADDRESS, 2) == 0x900
    assert {address: word for address, word in backing.items() if address != ADDRESS} == {
        address: word for address, word in before.items() if address != ADDRESS}
    assert backing[0x80400000] == backing[0x80400020] == 0
    state = model.snapshot()['audio_path_configuration']
    assert state['retained_word'] == 0x900 and state['accepted_words'] == [0, 0x100, 0x900, 0x93C]
    assert 'no DAC operation' in state['effects']
    state['accepted_words'].clear()
    assert model.snapshot()['audio_path_configuration']['accepted_words'] == [0, 0x100, 0x900, 0x93C]
    assert model.write_override(ADDRESS, 2, 0x100)  # Native field clear remains a passive write.
    assert model.read_override(ADDRESS, 2) == 0x100


@pytest.mark.parametrize('operation', [0x80400000, 0x80400020])
@pytest.mark.parametrize('value', [1, 8, None, True])
def test_new_path_config_requires_known_off_operation_controls(operation, value):
    backing = {}
    model = AFEConfiguration(backing)
    model.write_override(ADDRESS, 2, 0x100)
    backing[operation] = value
    before = dict(backing)
    with pytest.raises(Trap, match='both known operation controls off'):
        model.write_override(ADDRESS, 2, 0x900)
    assert backing == before


@pytest.mark.parametrize('value', [0x800, 0x400, 0x500, 0xC00, 0xD00, 0x4900, 0x901,
    0x904, 0xFFFF, True, 0x900 + 0.0])
def test_unseen_bypass_other_audio_fields_and_bad_types_remain_diagnostic(value):
    model = AFEConfiguration({})
    before = model.snapshot()
    with pytest.raises(Trap, match='operation/configuration'):
        model.write_override(ADDRESS, 2, value)
    assert model.snapshot() == before


@pytest.mark.parametrize('width', [1, 4, True, 2.0])
def test_native_bypass_still_requires_an_exact_halfword(width):
    model = AFEConfiguration({})
    with pytest.raises(Trap, match='width'):
        model.write_override(ADDRESS, width, 0x900)
    assert model.read_override(ADDRESS, 2) == 0


def test_operation_start_and_unknown_analog_status_are_not_enabled_by_path_retention():
    model = AFEConfiguration({})
    model.write_override(ADDRESS, 2, 0x900)
    for address in (0x80400000, 0x80400020, 0x8050010C, 0x80500208):
        with pytest.raises(Trap): model.write_override(address, 2, 1)
    assert model.read_override(0x80500004, 2) is None
    assert not model.write_override(0x80500004, 2, 0x900)
    assert model.snapshot()['audio_output_and_interrupt_generation'] == 'unsupported'


def test_external_native_audio_path_helper_executes_its_two_reads_and_writes():
    path, capture = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_AFE_BYPASS_CHECKPOINT')
    if not path or not capture:
        pytest.skip('external unlocked firmware and native AFE-bypass checkpoint are not configured')
    from ot208.variant import load_unlocked
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, arm_const as arm
    image, root = load_unlocked(path)[0].data, Path(capture)
    diagnostic = json.loads((root / 'diagnostic.json').read_text())
    backing = {int(address, 16): value for address, value in diagnostic['afe_configuration']['registers'].items()}
    model = AFEConfiguration(backing, retain_iir_request=True)
    before = dict(backing)
    old_iir = copy.deepcopy(model.snapshot()['iir_request'])
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for address, size in ((0, 0x100000), (0x08000000, 0x400000), (0x40000000, 0xA000), (0x80400000, 0x1000)):
        cpu.mem_map(address, size)
    cpu.mem_write(0x08000000, image)
    cpu.mem_write(0, (root / 'low-ram.bin').read_bytes())
    cpu.mem_write(0x40000000, (root / 'sram.bin').read_bytes())
    ids = [getattr(arm, f'UC_ARM_REG_R{n}') for n in range(13)] + [arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC]
    cpu.reg_write(arm.UC_ARM_REG_CPSR, diagnostic['registers']['cpsr'])
    for register, value in zip(ids, diagnostic['registers']['registers']): cpu.reg_write(register, value)
    accesses = []
    def read(cpu, access, address, width, value, user):
        result = model.read_override(address, width)
        assert result == 0x100
        accesses.append(('read', cpu.reg_read(ids[15]), address, width, result))
        cpu.mem_write(address, result.to_bytes(width, 'little'))
    def write(cpu, access, address, width, value, user):
        assert model.write_override(address, width, value)
        accesses.append(('write', cpu.reg_read(ids[15]), address, width, value))
    cpu.hook_add(UC_HOOK_MEM_READ, read, begin=0x80400000, end=0x80400FFF)
    cpu.hook_add(UC_HOOK_MEM_WRITE, write, begin=0x80400000, end=0x80400FFF)
    cpu.emu_start(0x080D8FDD, 0x080D97D2, count=100)
    assert cpu.reg_read(ids[15]) == 0x080D97D2
    assert accesses == [('read', 0x080D8FDE, ADDRESS, 2, 0x100),
        ('write', 0x080D8FE6, ADDRESS, 2, 0x100), ('read', 0x080D8FE8, ADDRESS, 2, 0x100),
        ('write', 0x080D8FF0, ADDRESS, 2, 0x900)]
    assert backing[ADDRESS] == 0x900
    assert {address: value for address, value in backing.items() if address != ADDRESS} == {
        address: value for address, value in before.items() if address != ADDRESS}
    assert model.snapshot()['iir_request'] == old_iir
    assert bytes(cpu.mem_read(0x08000000, len(image))) == image
