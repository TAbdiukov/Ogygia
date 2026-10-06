"""Original offline mode0 voice calibration, with strict factory boundary."""
import pytest

from phoneemu.errors import Trap
from test_ot715_sound_resources import abi, firmware, sound  # noqa: F401


def native_voice_parameters(machine, *, stop=0x03C0525C, mutate=None):
    # Isolate the observed original1921 prologue; wrapper/getter, index-table
    # loads and all bitfield calculations execute the external firmware.
    stack = 0x00100FC0
    machine.cpu.set_reg(13, stack)
    for register, value in {4: 0, 5: 0x0307EBE4, 6: 0, 7: 0x0307EB84}.items():
        machine.cpu.set_reg(register, value)
    for offset, value in {16: 0x0307EB9C, 32: 0x1921, 36: 0x9983}.items():
        machine.w32(stack + offset, value)
    machine.write(0x0307EB98, b'\0')
    machine.write(0x0307EBF8, b'\xff\xff\x07\0')
    if mutate:
        mutate(machine, stack)
    def reached(uc, address, size, data):
        machine.pending = ('stop', 'native voice calibration consumed')
        uc.emu_stop()
    hook = machine._code_hook(reached, stop)
    try:
        machine.cpu.branch(0x03C051CF)
        assert machine.run(1, quantum=10000) == 'native voice calibration consumed'
    finally:
        machine.uc.hook_del(hook)


def test_original_voice_byte_halfword_mask_and_row_loads_execute_unchanged(sound):
    protected = sound.read(0x03A00000, len(sound.firmware.data))
    native_voice_parameters(sound)
    guard = sound.factory_fallback.sound_resources
    assert guard.voice_calibration_loads == 3
    assert guard.mask_loads == guard.row_loads == 1
    assert {0, 2, 3, 4, 5}.issubset(guard.active)
    assert sound.cpu.reg(6) == guard.fields[0][0]
    assert sound.cpu.reg(0) == 0
    # Original packing clears only the fields addressed by the calibration.
    assert sound.read(0x0307EBF8, 4) == bytes.fromhex('06830000')
    assert guard.fields[2][0] % 4 == guard.fields[3][0] % 2 == 0
    # Adjacent IAL1707 still permits its original aligned halfword access.
    sound.factory_fallback.tone_resources.validate()
    assert sound.read(0x03A00000, len(sound.firmware.data)) == protected


@pytest.mark.parametrize('address,value', [
    (0x0307EB98, b'\1'), (0x00100FE0, (0x1918).to_bytes(4, 'little')),
    (0x00100FE4, (0x9985).to_bytes(4, 'little')),
    (0x00100FD0, (0x0307EB94).to_bytes(4, 'little')),
])
def test_voice_resources_reject_other_modes_or_event_ownership(sound, address, value):
    with pytest.raises(Trap, match='exact native1921 mode-zero context'):
        native_voice_parameters(sound, mutate=lambda m, sp: m.write(address, value))
    assert sound.factory_fallback.sound_resources.voice_calibration_loads == 0


@pytest.mark.parametrize('pc,index,register', [
    (0x03C051D4, 4, 6), (0x03C051F4, 5, 1), (0x03C0520A, 3, None),
])
@pytest.mark.parametrize('mutation', ['pointer', 'data', 'index-table'])
def test_voice_load_does_not_accept_changed_data_or_redirected_pointer(sound, pc, index, register, mutation):
    native_voice_parameters(sound, stop=pc)
    guard = sound.factory_fallback.sound_resources
    if mutation == 'pointer':
        sound.cpu.set_reg(0, sound.cpu.reg(0) + 1)
    elif mutation == 'data':
        sound.write(guard.fields[index][0], b'\1')
    else:
        sound.write(0x03C465BE, b'\1')
    with pytest.raises(Trap, match='unsupplied pointer|provisional zero data|native code changed'):
        guard.voice_calibration_load(None, pc, 2, None)


@pytest.mark.parametrize('pc,register', [(0x03C051D4, 6), (0x03C051F4, 1)])
def test_alignment_storage_is_not_authorization_for_another_table_element(sound, pc, register):
    native_voice_parameters(sound, stop=pc)
    sound.cpu.set_reg(register, 1)
    with pytest.raises(Trap, match='unsupplied pointer or table element'):
        sound.factory_fallback.sound_resources.voice_calibration_load(None, pc, 2, None)


def test_mode0_mask_requires_original_voice_event_context(sound):
    from test_ot715_sound_resources import native_mode_parameters
    with pytest.raises(Trap, match='exact native1921 mode-zero context'):
        native_mode_parameters(sound, 0)
    assert sound.factory_fallback.sound_resources.mask_loads == 0
