import pytest
from phoneemu.errors import Trap
from ot208.gpio import GPIO


def test_native_halfword_set_clear_aliases_preserve_parent():
    gpio = GPIO(input0=0x8000, input1=2)
    gpio.write(0x80120010, 2, 0x5555)
    gpio.write(0x80120014, 2, 2)
    assert gpio.read(0x80120010, 2) == 0x5557
    gpio.write(0x80120018, 2, 2)
    assert gpio.read(0x80120010, 2) == 0x5555
    assert gpio.read(0x80120100, 2) == 0x8000
    assert gpio.read(0x80120110, 2) == 2


@pytest.mark.parametrize('address,width', [(0x80120120, 2), (0x80120010, 4),
    (0x80120018, 2), (0x80120204, 2)])
def test_unknown_read_or_wrong_width_traps(address, width):
    with pytest.raises(Trap):
        GPIO().read(address, width)


@pytest.mark.parametrize('address,width,value', [(0x80120100, 2, 1),
    (0x80120154, 2, 1), (0x80120014, 4, 1), (0x80120010, 2, 0x10000)])
def test_inputs_unknown_aliases_and_invalid_writes_trap(address, width, value):
    with pytest.raises(Trap):
        GPIO().write(address, width, value)
