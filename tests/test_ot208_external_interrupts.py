import pytest
from phoneemu.errors import Trap
from ot208.external_interrupts import ExternalInterrupts


def test_external_pin_configuration_and_explicit_absent_connector():
    device = ExternalInterrupts()
    assert device.read(0x80020100, 4) == 0
    device.write(0x80020104, 4, 0x80)
    device.write(0x80020190, 2, 0)
    device.write(0x80020110, 4, 0x80)
    device.pending = 0xFF
    device.write(0x8002010C, 4, 0x80)
    assert device.pending == 0x7F
    assert device.read(0x80020104, 4) == 0x80
    assert device.last_mask_command == 0x80
    assert ExternalInterrupts(levels=0x80).read(0x80020100, 4) == 0x80


@pytest.mark.parametrize('address,width', [(0x80020100, 2), (0x80020108, 4),
    (0x80020104, 1), (0x80020190, 2)])
def test_unknown_external_reads_trap(address, width):
    with pytest.raises(Trap):
        ExternalInterrupts().read(address, width)


@pytest.mark.parametrize('address,width', [(0x800201A0, 2), (0x80020190, 4),
    (0x80020110, 2), (0x80020108, 4)])
def test_unknown_external_writes_trap(address, width):
    with pytest.raises(Trap):
        ExternalInterrupts().write(address, width, 0)
