"""Assertions at native startup boundaries; never perform the guest copies."""
from .profile import FIRMWARE_SHA256
from phoneemu.errors import Trap


COPIES = (
    (0x08272AD0, 0x478C, 0x9B7C),
    (0x0827C6A4, 0x40000000, 0x5EC0),
    (0x0826ED00, 0x140, 0xAA4),
    (0x0827C64C, 0xE0000, 0x58),
)
CLEARS = ((0xE308, 0xAD518), (0x40005EC0, 0x2530),
          (0x367C, 0x634), (0xE0058, 0xF0), (0xF0000, 0x2A8))


def assert_bootstrap(machine):
    if machine.firmware_sha256 != FIRMWARE_SHA256:
        raise Trap('Bootstrap assertion profile belongs to another image; '
                   'verify the variant or disable assert_bootstrap explicitly')
    for source, destination, size in COPIES:
        expected = machine.read(source, size)
        machine.assertion(f'copy_{destination:08x}', machine.read(destination, size) == expected,
                          source=source, destination=destination, size=size)
    for destination, size in CLEARS:
        machine.assertion(f'clear_{destination:08x}', machine.read(destination, size) == bytes(size),
                          destination=destination, size=size)
    machine.mark('native_scatterload_complete', pc=machine.cpu.reg(15))
