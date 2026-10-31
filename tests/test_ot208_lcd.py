"""LCD transport and decoder tests use independent synthetic pixels/registers."""
import pytest

from ot208.lcd import BASE, COMMAND_PORT, DATA_PORT, LCDController, decode_rgb565
from phoneemu.errors import Trap


def test_rgb565_little_endian_primary_colors_and_bit_replication():
    pixels = (0xF800, 0x07E0, 0x001F, 0xFFFF, 0, 0x8410)
    raw = b''.join(pixel.to_bytes(2, 'little') for pixel in pixels)
    assert decode_rgb565(raw, 3, 2) == bytes((
        255, 0, 0, 0, 255, 0, 0, 0, 255,
        255, 255, 255, 0, 0, 0, 132, 130, 132,
    ))


def test_rgb565_stride_discards_row_padding_including_final_row():
    raw = b'\x00\xf8\xa5\xa5\xe0\x07\x5a\x5a'
    assert decode_rgb565(raw, 1, 2, stride=4) == b'\xff\x00\x00\x00\xff\x00'
    assert decode_rgb565(memoryview(raw), 1, 2, stride=4) == decode_rgb565(bytearray(raw), 1, 2, 4)


@pytest.mark.parametrize('data,width,height,stride', [
    (b'', 0, 1, None), (b'', 1, -1, None), (b'\x00\x00', True, 1, None),
    (b'\x00\x00', 1, 1, 1), (b'\x00\x00', 1, 1, 3),
    (b'\x00\x00', 1, 1, True), (b'\x00', 1, 1, None),
    (b'\x00\x00\x00', 1, 1, None), (b'\x00' * 6, 1, 2, 4),
    (2, 1, 1, None),
])
def test_rgb565_rejects_invalid_geometry_stride_and_nonexact_buffer(data, width, height, stride):
    with pytest.raises(ValueError):
        decode_rgb565(data, width, height, stride)


def test_exact_width_register_latches_cover_four_layers_and_native_init_rmw():
    lcd = LCDController()
    for address in lcd.WORD_REGISTERS:
        assert lcd.read(address, 4) == 0
        lcd.write(address, 4, 0x12345678)
        assert lcd.read(address, 4) == 0x12345678
    for address in lcd.HALF_REGISTERS:
        assert lcd.read(address, 2) == 0
        lcd.write(address, 2, 0xA123)
        assert lcd.read(address, 2) == 0xA123
    lcd.write(BASE + 0x14, 2, (lcd.read(BASE + 0x14, 2) & 0x3FFF) | 0x8000)
    assert lcd.read(BASE + 0x14, 2) == 0xA123
    assert len(lcd.WORD_REGISTERS) == 5 + 4 * 4


def test_ordered_command_data_wire_history_and_no_fake_panel_reads():
    lcd = LCDController()
    sequence = ((COMMAND_PORT, 0x2A), (DATA_PORT, 0), (DATA_PORT, 0x7F),
                (COMMAND_PORT, 0x2C), (DATA_PORT, 0x55))
    for address, value in sequence:
        lcd.write(address, 1, value)
        lcd.write(BASE, 1, 0)
    assert lcd.port_writes == [(address, 1, value) for address, value in sequence]
    assert lcd.command_state()['current_command'] == 0x2C
    assert lcd.command_state()['data'] == [0x55]
    for address in (COMMAND_PORT, DATA_PORT):
        for width in (1, 2, 4):
            with pytest.raises(Trap):
                lcd.read(address, width)


def test_transfer_receives_independent_register_and_wire_state_then_completes_idle():
    transfers = []
    lcd = LCDController(lambda registers, commands: transfers.append((registers, commands)))
    lcd.write(BASE + 0x78, 4, 0x12340000)
    lcd.write(COMMAND_PORT, 1, 0x2C)
    lcd.write(BASE + 0x0C, 2, 0)
    assert transfers == [] and lcd.transfer_count == 0
    lcd.write(BASE + 0x0C, 2, 0x8000)
    assert lcd.read(BASE, 2) == 0
    assert lcd.transfer_count == lcd.completed_transfers == 1
    registers, commands = transfers[0]
    assert registers[BASE + 0x78] == 0x12340000
    assert commands['current_command'] == 0x2C
    registers[BASE + 0x78] = 0
    commands['port_writes'].clear()
    assert lcd.read(BASE + 0x78, 4) == 0x12340000
    assert lcd.port_writes == [(COMMAND_PORT, 1, 0x2C)]


def test_explicit_delayed_completion_keeps_busy_and_rejects_second_transfer():
    lcd = LCDController(lambda registers, commands: None, immediate_idle=False)
    lcd.write(BASE + 0x0C, 2, 0x8000)
    assert lcd.read(BASE, 2) == 1
    with pytest.raises(Trap, match='prior transfer'):
        lcd.write(BASE + 0x0C, 2, 0x8000)
    lcd.complete_transfer()
    assert lcd.read(BASE, 2) == 0 and lcd.completed_transfers == 1
    with pytest.raises(Trap, match='without an active'):
        lcd.complete_transfer()


def test_missing_framebuffer_handler_traps_without_claiming_completion():
    lcd = LCDController()
    with pytest.raises(Trap, match='not configured'):
        lcd.write(BASE + 0x0C, 2, 0x8000)
    assert lcd.transfer_count == 1 and lcd.completed_transfers == 0


def test_failed_transfer_handler_stays_busy_and_diagnostic():
    def unmodeled(registers, commands):
        raise Trap('active frame layout is unmodeled')
    lcd = LCDController(unmodeled)
    with pytest.raises(Trap, match='layout is unmodeled'):
        lcd.write(BASE + 0x0C, 2, 0x8000)
    assert lcd.busy and lcd.completed_transfers == 0


@pytest.mark.parametrize('address,width,value', [
    (BASE, 2, 0), (BASE, 1, 1), (BASE + 0x50, 2, 0),
    (BASE + 0x14, 4, 0), (BASE + 0x15, 2, 0),
    (BASE + 0x68, 4, 0), (BASE + 0xB0, 4, 0),
    (COMMAND_PORT, 2, 0x2C), (DATA_PORT, 4, 0),
    (BASE + 0x0C, 2, 1), (BASE + 0x10, 2, 0x10000),
    (BASE + 0x10, True, 0),
])
def test_unknown_registers_wrong_widths_and_unsupported_values_trap(address, width, value):
    lcd = LCDController()
    with pytest.raises(Trap):
        lcd.write(address, width, value)


@pytest.mark.parametrize('address,width', [
    (BASE, 1), (BASE, 4), (BASE + 0x0C, 2),
    (BASE + 0x50, 2), (BASE + 0x14, 4), (BASE + 0x68, 4),
])
def test_unknown_essential_reads_remain_diagnostic(address, width):
    with pytest.raises(Trap):
        LCDController().read(address, width)


def test_reset_values_are_explicit_validated_configuration():
    lcd = LCDController(reset_values={BASE + 0x14: 0x8000, BASE + 0x50: 0x12345678})
    assert lcd.read(BASE + 0x14, 2) == 0x8000
    assert lcd.read(BASE + 0x50, 4) == 0x12345678
    assert lcd.snapshot()['physical_panel_and_timing'] == 'UNKNOWN'
    for values in ({BASE: 0}, {BASE + 0x14: 0x10000}, {BASE + 0x50: -1}):
        with pytest.raises(ValueError):
            LCDController(reset_values=values)
