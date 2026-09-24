"""Image-specific boundary for the deliberately minimal offline DSP mailbox."""
from phoneemu.errors import Trap


class DspMailboxGuard:
    RESOURCE_SETUP = (0x045D, 4, 0x03FE, 0xA000)
    SELECTOR = (0x027C, 0xFF06)
    AUDIO_SETUP = (0x035E, 0x8000, 0)
    AUDIO_SETUPS = (AUDIO_SETUP, (0x035E, 0x8300, 0), (0x035E, 0x8304, 0))
    COMMANDS = ((0x012B,), (0x0437, 1, 0x3024, 1), (0x0336, 1, 0x3023),
                RESOURCE_SETUP, SELECTOR) + AUDIO_SETUPS
    # Copied low code is derived from the original scatterload source, not
    # regenerated from the C representation. Include tables/literal pools.
    RANGES = ((0x5808, 0x64A4, 0x507188),
              (0x03C1C200, 0x03C1C37C, -0x03A00000),
              (0x03C25346, 0x03C254E0, -0x03A00000))
    SETUP_RANGES = ((0x14ABC, 0x14AE4, 0x507188),
                    (0xC6A4, 0xCCB8, 0x507188),
                    (0x03CC7BDC, 0x03CC7D50, -0x03A00000),
                    (0x03C1E0AE, 0x03C1E2B4, -0x03A00000))
    SELECTOR_RANGES = ((0x03C1A080, 0x03C1A374, -0x03A00000),
                       (0x31808, 0x31840, 0x507188),
                       (0x03CD8C16, 0x03CD8C28, -0x03A00000),
                       (0x03CD8C9C, 0x03CD8CA0, -0x03A00000))
    AUDIO_RANGES = ((0x03C02A94, 0x03C02AAE, -0x03A00000),
                    (0x03C02B6C, 0x03C02B70, -0x03A00000),
                    (0x03C02CE0, 0x03C02D26, -0x03A00000),
                    (0x03C02FB0, 0x03C0308C, -0x03A00000),
                    (0x03C03408, 0x03C03418, -0x03A00000),
                    (0x03C464D8, 0x03C46504, -0x03A00000))

    def __init__(self, machine):
        if machine.factory_fallback is None:
            raise Trap('OT715 DSP mailbox requires the exact-image factory guard')
        self.machine = machine
        self.code = [(start, machine.firmware.data[start + delta:end + delta])
                     for start, end, delta in self.RANGES]
        self.setup_code = [(start, machine.firmware.data[start + delta:end + delta])
                           for start, end, delta in self.SETUP_RANGES]
        self.selector_code = [(start, machine.firmware.data[start + delta:end + delta])
                              for start, end, delta in self.SELECTOR_RANGES]
        self.audio_code = [(start, machine.firmware.data[start + delta:end + delta])
                           for start, end, delta in self.AUDIO_RANGES]

    def __call__(self, packet):
        packet = tuple(packet)
        if packet not in self.COMMANDS:
            raise Trap(f'OT715 offline DSP command is not modeled: {packet!r}')
        for address, expected in self.code:
            if self.machine.read(address, len(expected)) != expected:
                raise Trap(f'OT715 DSP mailbox original code changed at {address:#010x}')
        if packet in self.AUDIO_SETUPS:
            for address, expected in self.audio_code:
                if self.machine.read(address, len(expected)) != expected:
                    raise Trap(f'OT715 DSP audio setup original code changed at {address:#010x}')
            if self.machine.read(0x0307EBF8, 4) != b''.join(word.to_bytes(2, 'little') for word in packet[1:]):
                raise Trap('OT715 DSP audio setup native configuration changed')
            return True
        if packet in (self.RESOURCE_SETUP, self.SELECTOR):
            for address, expected in self.setup_code:
                if self.machine.read(address, len(expected)) != expected:
                    raise Trap(f'OT715 DSP resource setup original code changed at {address:#010x}')
            # Original C1E0AE creates this descriptor; C1E0F6 returns its base
            # for CC7BDC's packet. It is not a host-created DSP address range.
            if (self.machine.u32(0x030815A0) != 0x03FEA000
                    or self.machine.u32(0x030815A4) != 0x03FF8FB8):
                raise Trap('OT715 DSP resource setup has an unverified native range descriptor')
            if packet == self.SELECTOR:
                for address, expected in self.selector_code:
                    if self.machine.read(address, len(expected)) != expected:
                        raise Trap(f'OT715 DSP selector original code changed at {address:#010x}')
                # C1A080 retains the request selector, unavailable flag and
                # callback. Require that original queued request throughout
                # delayed completion and the receiver's copy/acknowledgement.
                if (self.machine.read(0x030806E2, 2) != b'\x06\0'
                        or self.machine.u32(0x030806D8) != 0x03C1E0FB
                        or self.machine.read(0x0308159C, 1) != b'\1'
                        or self.machine.read(0x0308159E, 1) != b'\1'):
                    raise Trap('OT715 DSP selector lacks its original pending request')
            return True
        if packet != (0x012B,) and self.machine.read(0x030808E6, 1) != b'\1':
            raise Trap('OT715 offline DSP memory operation requires the original self-test context')
        return True
