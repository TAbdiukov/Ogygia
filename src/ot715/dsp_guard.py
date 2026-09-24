"""Image-specific boundary for the deliberately minimal offline DSP mailbox."""
from phoneemu.errors import Trap


class DspMailboxGuard:
    COMMANDS = ((0x012B,), (0x0437, 1, 0x3024, 1), (0x0336, 1, 0x3023))
    # Copied low code is derived from the original scatterload source, not
    # regenerated from the C representation. Include tables/literal pools.
    RANGES = ((0x5808, 0x64A4, 0x507188),
              (0x03C1C200, 0x03C1C37C, -0x03A00000),
              (0x03C25346, 0x03C254E0, -0x03A00000))

    def __init__(self, machine):
        if machine.factory_fallback is None:
            raise Trap('OT715 DSP mailbox requires the exact-image factory guard')
        self.machine = machine
        self.code = [(start, machine.firmware.data[start + delta:end + delta])
                     for start, end, delta in self.RANGES]

    def __call__(self, packet):
        packet = tuple(packet)
        if packet not in self.COMMANDS:
            raise Trap(f'OT715 offline DSP command is not modeled: {packet!r}')
        for address, expected in self.code:
            if self.machine.read(address, len(expected)) != expected:
                raise Trap(f'OT715 DSP mailbox original code changed at {address:#010x}')
        if packet != (0x012B,) and self.machine.read(0x030808E6, 1) != b'\1':
            raise Trap('OT715 offline DSP memory operation requires the original self-test context')
        return True
