"""Complete OT states retain separate LCD and game RAM descriptors."""
from hashlib import sha256

import pytest
from unicorn import UC_HOOK_MEM_WRITE

from ot715.display import LCD_DATA_PORT, SURFACE_SIZE
from ot715.machine import OT715Machine
from ot715.profile import OT715Profile
from ot715 import state
from phoneemu.savestates import export_context, load_state, save_state
from test_ot715_factory_resources import firmware  # noqa: F401


def store_game_words(machine, address):
    # Original copied ARM STM. The external image supplies the instruction.
    pc = 0x2DC4C
    machine.write(pc, machine.firmware.data[pc + 0x507188:pc + 0x507188 + 4])
    machine.cpu.set_reg(0, address)
    for register in (3, 4, 12, 14):
        machine.cpu.set_reg(register, 0x01234567 + register)
    machine.cpu.branch(pc)
    machine._run_cpu(1)
    assert machine.pending is None
    assert machine.cpu.reg(0) == address + 16


@pytest.mark.parametrize('native_hooks,replace_observer', [('auto', False), ('auto', True), ('python', False)])
def test_lcd_state_keeps_full_game_ram_extent_and_its_native_write_hook(
        firmware, tmp_path, native_hooks, replace_observer):
    machine = OT715Machine(firmware, output_dir=tmp_path,
        native_hooks=native_hooks,
        profile=OT715Profile(auto_power_on=False), read_only_nvram=True,
        audio_config=dict(playback=False, wav_dump=False))
    clone = None
    try:
        address = 0x03029084
        machine.w32(0x030DA06C, address)
        machine.display.bind_surface(address)
        # Native driver observation selects the LCD descriptor, leaving the
        # game's 160x104 RAM surface separately bound for future guest stores.
        machine.display.observe_lcd_word((99 << 5) | 18, 0xFFFF, 0xFFFF)
        assert machine.display.screens['main'] is not machine.display.ram_surface
        # The original stores extend beyond the smaller 100x150 LCD extent.
        store_game_words(machine, address + 3744)
        assert machine.display.write_count == 4
        previous = machine.display._ram_write_counter
        if previous is not None:
            assert previous.accepted == 4
        cpu = export_context(machine.cpu.save(), machine.cpu)
        ram = sha256(machine.read(0x03000000, 0x200000)).hexdigest()
        save_state(machine, tmp_path / 'lcd-game.ppst')
        clone = load_state(machine, tmp_path / 'lcd-game.ppst')
        assert export_context(clone.cpu.save(), clone.cpu) == cpu
        assert sha256(clone.read(0x03000000, 0x200000)).hexdigest() == ram
        assert clone.display.ram_surface is not clone.display.screens['main']
        assert clone.display.ram_surface.framebuffer == address
        assert (clone.display.ram_surface.width, clone.display.ram_surface.height) == (160, 104)
        assert clone.display.ram_surface.byte_size == SURFACE_SIZE
        assert clone.display.screens['main'].framebuffer == LCD_DATA_PORT
        assert (clone.display.screens['main'].width, clone.display.screens['main'].height) == (100, 150)
        assert clone.display.write_count == 4
        counter = clone.display._ram_write_counter
        if previous is not None:
            assert counter is not previous and counter.accepted == 0

        observed = []
        fallback = []
        original_mark = clone.mark

        def mark(name, **fields):
            fallback.append(fields['address'])
            original_mark(name, **fields)

        def observe(uc, access, addr, width, value, data):
            observed.append((clone.display.write_count, clone.read(addr, width)))
            if replace_observer and len(observed) == 1:
                clone.mark = mark

        clone.uc.hook_add(UC_HOOK_MEM_WRITE, observe, begin=address + 3760, end=address + 3775)
        store_game_words(clone, address + 3760)
        assert observed == [(count, bytes(4)) for count in range(5, 9)]
        assert clone.display.write_count == 8
        assert clone.read(address + 3760, 16) == machine.read(address + 3744, 16)
        assert fallback == (list(range(address + 3764, address + 3776, 4)) if replace_observer else [])
        if counter is not None:
            assert counter.accepted == (1 if replace_observer else 4)
    finally:
        if clone is not None:
            state.dispose(clone)
        state.dispose(machine)
