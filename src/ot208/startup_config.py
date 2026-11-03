"""Exact passive configuration registers used by unlocked startup.

Native 0811CE8C writes six DMA limiters then updates ACIF_CON0. MT6223
Rev2.10 section3.4.2 documents low8 limiter bits, R/W and reset0; its
CONFG+0700 ACIF_CON0 is R/W. This model performs no DMA or completion.
"""
from phoneemu.errors import Trap


DMA_LIMITERS = frozenset((0x80030128, 0x80030428, 0x80030528,
                          0x80030628, 0x80030728, 0x80030828))
SIM_BYTE_LIMITER = 0x80030528  # Actual native STRB0 at080DC3E0; same documented low8 field.
ACIF_CON0 = 0x80000700
_UNSET = object()


class StartupConfiguration:
    def __init__(self, backing_dict):
        if not isinstance(backing_dict, dict):
            raise ValueError('Startup configuration requires a shared backing dictionary')
        self.backing = backing_dict
        for address in DMA_LIMITERS:
            self.backing.setdefault(address, 0)
        # Earlier native halfword writes own the initial ACIF_CON0 value. Do
        # not overwrite or invent it when adding the later word RMW view.

    @staticmethod
    def _known(address):
        return type(address) is int and (address in DMA_LIMITERS or address == ACIF_CON0)

    @staticmethod
    def _validate(address, width, value=_UNSET):
        if type(width) is not int or not (width == 4 or address == SIM_BYTE_LIMITER and width == 1):
            raise Trap(f'Unsupported OT208 startup configuration width: {address:#010x}, width={width!r}')
        if value is not _UNSET:
            maximum = 0xFF if address in DMA_LIMITERS else 0xFFFFFFFF
            if type(value) is not int or not 0 <= value <= maximum:
                raise Trap(f'Unsupported OT208 startup configuration value: {address:#010x}, value={value!r}')

    def read_override(self, address, width):
        """Return retained configuration or None for an unowned address."""
        if not self._known(address):
            return None
        self._validate(address, width)
        if address not in self.backing:
            raise Trap(f'OT208 startup configuration has no prior native value: {address:#010x}')
        value = self.backing[address]
        self._validate(address, width, value)
        return value

    def write_override(self, address, width, value):
        """Retain an exact native word store; unowned accesses return False."""
        if not self._known(address):
            return False
        self._validate(address, width, value)
        self.backing[address] = value
        return True
