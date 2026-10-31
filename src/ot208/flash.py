"""Narrow external NOR identification protocol for the virtual OT-208 board.

The configured IDs select a firmware-supported table entry. They are emulator
policy, not evidence of the historical flash chip. Array bytes remain owned by
the bus; command cycles never modify them. Erase/program/status behavior is
unsupported until an executed caller establishes the required contract.
"""
from collections import deque

from phoneemu.errors import Trap


class NorFlash:
    def __init__(self, manufacturer_id=0x01, device_id=0x227E, *, history_limit=32):
        for name, value in (('manufacturer_id', manufacturer_id), ('device_id', device_id)):
            if type(value) is not int or not 0 <= value <= 0xFFFF:
                raise ValueError(f'{name} must be an unsigned halfword')
        if type(history_limit) is not int or history_limit <= 0:
            raise ValueError('history_limit must be a positive integer')
        self.manufacturer_id = manufacturer_id
        self.device_id = device_id
        self.state = 'ARRAY'
        self.recent_commands = deque(maxlen=history_limit)

    def _reject(self, offset, width, value=None):
        detail = f'offset={offset!r} width={width!r}'
        if value is not None:
            detail += f' value={value!r}'
        raise Trap(f'Unsupported OT208 NOR access: {detail}; state={self.state}')

    def command(self, offset, width, value):
        """Consume one exact architectural command store or stop diagnostically."""
        self.recent_commands.append(dict(offset=offset, width=width, value=value,
                                         state=self.state))
        if (type(offset) is not int or offset < 0 or offset & 1 or
                type(width) is not int or width != 2 or type(value) is not int or
                not 0 <= value <= 0xFFFF):
            self._reject(offset, width, value)
        transitions = {
            ('ARRAY', 0, 0xF0): 'ARRAY',
            ('ARRAY', 0xAAA, 0xAA): 'AMD_UNLOCK_1',
            ('AMD_UNLOCK_1', 0x554, 0x55): 'AMD_UNLOCK_2',
            ('AMD_UNLOCK_2', 0xAAA, 0x90): 'AMD_AUTOSELECT',
            ('AMD_AUTOSELECT', 0, 0xF0): 'ARRAY',
            ('ARRAY', 0, 0x50): 'INTEL_CLEAR_STATUS',
            ('INTEL_CLEAR_STATUS', 0, 0x90): 'INTEL_READ_ID',
            ('INTEL_READ_ID', 0, 0xFF): 'ARRAY',
        }
        following = transitions.get((self.state, offset, value))
        if following is None:
            self._reject(offset, width, value)
        self.state = following

    def read_override(self, offset, width):
        """Override the two identification halfwords; ordinary reads use the bus."""
        if self.state not in ('AMD_AUTOSELECT', 'INTEL_READ_ID'):
            return None
        if (type(offset) is not int or offset not in (0, 2) or
                type(width) is not int or width != 2):
            self._reject(offset, width)
        return self.manufacturer_id if offset == 0 else self.device_id

    def snapshot(self):
        return dict(state=self.state, manufacturer_id=self.manufacturer_id,
                    device_id=self.device_id, policy='configured-identification-only',
                    physical_chip='UNKNOWN',
                    recent_commands=[dict(item) for item in self.recent_commands])
