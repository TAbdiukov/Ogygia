"""Original offline mode0/mode2 voice calibration, with strict factory boundary."""
import pytest

from phoneemu.errors import Trap
from phoneemu.memory import MemoryRegion
from test_ot715_sound_resources import abi, firmware, sound  # noqa: F401


def native_voice_parameters(machine, *, mode=0, stop=0x03C0525C, mutate=None):
    # Isolate the observed original1921 prologue; wrapper/getter, index-table
    # loads and all bitfield calculations execute the external firmware.
    stack = 0x00100FC0
    machine.cpu.set_reg(13, stack)
    if not any(region.base <= 0x25D4 < region.base + region.size for region in machine.memory.descriptors):
        machine.memory.map(MemoryRegion(0x2000, 0x1000, 'fixture native task word', 'rw', 0))
    machine.w32(0x25D4, 0x19A0)
    for register, value in {4: mode, 5: 0x0307EBE4, 6: 0, 7: 0x0307EB84}.items():
        machine.cpu.set_reg(register, value)
    for offset, value in {16: 0x0307EB9C, 32: 0x1921, 36: 0x9983}.items():
        machine.w32(stack + offset, value)
    machine.write(0x0307EB98, bytes((mode,)))
    machine.write(0x0307EBF8, b'\xff\xff\x07\0')
    if mutate:
        mutate(machine, stack)
    def reached(uc, address, size, data):
        machine.pending = ('stop', 'native voice calibration consumed')
        uc.emu_stop()
    hook = machine._code_hook(reached, stop)
    try:
        machine.cpu.branch(0x03C051C7)  # Original mode-index table and skip branch.
        assert machine.run(1, quantum=10000) == 'native voice calibration consumed'
    finally:
        machine.uc.hook_del(hook)


@pytest.mark.parametrize('mode,loads,packed', [(0, 3, '06830000'), (2, 2, '06ff0000')])
def test_original_voice_byte_halfword_mask_and_row_loads_execute_unchanged(sound, mode, loads, packed):
    protected = sound.read(0x03A00000, len(sound.firmware.data))
    native_voice_parameters(sound, mode=mode)
    guard = sound.factory_fallback.sound_resources
    assert guard.voice_calibration_loads == loads
    assert guard.mask_loads == guard.row_loads == 1
    assert {0, 2, 3, 5}.issubset(guard.active)
    assert (4 in guard.active) == (mode == 0)  # Original mode2 skip, no1704 read.
    assert sound.cpu.reg(6) == guard.fields[0][0] + 11 * mode
    assert sound.cpu.reg(0) == 0
    # Original packing clears only the fields addressed by the calibration.
    assert sound.read(0x0307EBF8, 4) == bytes.fromhex(packed)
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
    with pytest.raises(Trap, match='exact native1921.*context'):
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
    with pytest.raises(Trap, match='exact native1921.*context'):
        native_mode_parameters(sound, 0)
    assert sound.factory_fallback.sound_resources.mask_loads == 0


def test_new1705_element_reuses_padding_without_moving_later_aligned_fields(sound):
    guard = sound.factory_fallback.sound_resources
    assert guard.fields[4][1] == 1 and guard.fields[5][1] == 2
    assert guard.fields[5][0] == guard.fields[4][0] + 1
    assert guard.fields[6][0] == guard.fields[4][0] + 3
    assert guard.fields[6][1] == 1
    sound.factory_fallback.tone_resources.validate()


@pytest.mark.parametrize('change', ['mode1', 'mode3', 'task', 'event', 'service-return',
                                   'timer-pointer', 'cache', 'globals-base', 'dispatch', 'handler'])
def test_handsfree_mode2_requires_original_event_task_source_and_dispatch(sound, change):
    def mutate(machine, stack):
        if change in ('mode1', 'mode3'):
            mode = 1 if change == 'mode1' else 3
            machine.cpu.set_reg(4, mode)
            machine.write(0x0307EB98, bytes((mode,)))
        elif change == 'globals-base':
            machine.cpu.set_reg(5, 0x0307EB84)
        else:
            address = {'task': 0x25D4, 'event': stack+32, 'service-return': stack+36,
                       'timer-pointer': stack+16, 'cache': 0x0307EB98,
                       'dispatch': 0x03C46B30, 'handler': 0x03C46930}[change]
            machine.write(address, bytes((machine.read(address, 1)[0] ^ 1,)))
    with pytest.raises(Trap, match='voice calibration'):
        native_voice_parameters(sound, mode=2, mutate=mutate)
    assert sound.factory_fallback.sound_resources.voice_calibration_loads == 0


@pytest.mark.parametrize('change', ['pointer', 'element0', 'element2', 'data', 'index-table'])
def test_handsfree1705_load_requires_exact_new_element_and_pointer(sound, change):
    native_voice_parameters(sound, mode=2, stop=0x03C051F4)
    guard = sound.factory_fallback.sound_resources
    assert sound.cpu.reg(1) == 1
    if change == 'pointer':
        sound.cpu.set_reg(0, sound.cpu.reg(0)+1)
    elif change in ('element0', 'element2'):
        sound.cpu.set_reg(1, 0 if change == 'element0' else 2)
    else:
        address = guard.fields[5][0]+1 if change == 'data' else 0x03C465C8+2
        sound.write(address, b'\xff')
    with pytest.raises(Trap, match='unsupplied pointer|provisional zero data|native code changed'):
        guard.voice_calibration_load(None, 0x03C051F4, 2, None)


def test_handsfree_cannot_borrow_mode0_1704_getter_or_storage(sound):
    native_voice_parameters(sound, mode=2, stop=0x03C051F4)
    machine, guard = sound, sound.factory_fallback.sound_resources
    # Ordinary isolated caller data, pointing at the original getter entry;
    # mode2's original skip cannot authorize a1704 pointer.
    machine.cpu.set_reg(13, 0x00100FB8)
    machine.cpu.set_reg(2, 0x00100FB8)
    machine.cpu.set_reg(14, 0x03C2188F)
    machine.w32(0x00100FBC, 0x03C051D5)
    with pytest.raises(Trap, match='skips original1704'):
        guard.field(4, length=False)
    guard.active.add(4)
    machine.cpu.set_reg(13, 0x00100FC0)
    machine.cpu.set_reg(0, guard.fields[4][0])
    machine.cpu.set_reg(6, 0)
    machine.cpu.branch(0x03C051D5)
    with pytest.raises(Trap, match='unsupplied pointer or table element'):
        guard.voice_calibration_load(None, 0x03C051D4, 2, None)


def test_prior_voice_layout_archive_is_rejected_without_changing_current_guest(firmware, tmp_path):
    from hashlib import sha256
    import json
    import zipfile

    from ot715.machine import OT715Machine
    from ot715 import state
    from phoneemu import savestates

    machine = OT715Machine(firmware, native_hooks='python', output_dir=tmp_path,
                          fresh_nvram=True, audio_config={'enabled': False, 'playback': False})
    try:
        current = state.configuration(machine)
        assert current['factory_sound_layout'] == 'native-voice-mode0-handsfree2-v3'
        archive_path = tmp_path / 'previous-voice-layout.ppst'
        manifest = savestates.save_state(machine, archive_path)
        previous = dict(current, factory_sound_layout='native-voice-mode0-v2')
        manifest['identity']['configuration_sha256'] = sha256(savestates._json(previous)).hexdigest()
        with zipfile.ZipFile(archive_path) as archive:
            entries = {name: archive.read(name) for name in archive.namelist()}
        entries['manifest.json'] = json.dumps(manifest).encode('utf-8')
        with zipfile.ZipFile(archive_path, 'w') as archive:
            for name, data in entries.items():
                archive.writestr(name, data)

        before = (machine.cpu.snapshot(), machine.read(0x03000000, 0x200000),
                  bytes(machine.flash.data))
        with pytest.raises(ValueError, match='different device, firmware, CPU/backend version or configuration'):
            savestates.load_state(machine, archive_path)
        assert (machine.cpu.snapshot(), machine.read(0x03000000, 0x200000),
                bytes(machine.flash.data)) == before
        assert state.configuration(machine) == current
    finally:
        state.dispose(machine)
