"""Complete OT states retain separate LCD and game RAM descriptors."""
from hashlib import sha256

from ot715.display import LCD_DATA_PORT, SURFACE_SIZE
from ot715.machine import OT715Machine
from ot715.profile import OT715Profile
from ot715 import state
from phoneemu.savestates import export_context, load_state, save_state
from test_ot715_factory_resources import firmware  # noqa: F401


def test_lcd_state_keeps_full_game_ram_extent_and_its_native_write_hook(firmware, tmp_path):
    machine = OT715Machine(firmware, output_dir=tmp_path,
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
        # Execute the original copied ARM STM that exposed the false bound in
        # the real checkpoint. All bytes come from the external image; caller
        # registers isolate a valid 16-byte store beyond the smaller LCD extent.
        pc = 0x2DC4C
        clone.write(pc, clone.firmware.data[pc + 0x507188:pc + 0x507188 + 4])
        clone.cpu.set_reg(0, address + 3744)
        for register in (3, 4, 12, 14):
            clone.cpu.set_reg(register, 0x01234567 + register)
        clone.cpu.branch(pc)
        writes = clone.display.write_count
        clone.cpu.run(1)
        assert clone.pending is None
        assert clone.display.write_count > writes
        assert clone.cpu.reg(0) == address + 3760
    finally:
        if clone is not None:
            state.dispose(clone)
        state.dispose(machine)
