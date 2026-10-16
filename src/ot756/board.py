"""Width-aware early board contracts, recovered from original reset stores.

Write acceptance here records configuration only. It does not manufacture
status, timer progress, IRQ completion or successful peripheral operations.
"""
from collections import deque
from phoneemu.errors import Trap
from .firmware import IMAGE_SHA256
from .interrupts import InterruptController
from .keypad import Keypad
from .power import PowerControl
from .pwm import PwmConfig
from .serial_fifo import SerialFIFO
from .timers import Timers

# Binary reset 03C005AC..03C007C4 writes these halfword registers. Their
# downstream physical effects remain unknown; none is readable by default.
RESET_CONFIG = frozenset(
    [0x06002898, 0x0600289C, 0x060028D4, 0x060028D8, 0x0600300C]
    + [0x06002000 + offset for offset in
       (0, 4, 8, 12, 16, 20, 24, 28, 32, 36, 40, 44, 48)]
    + [0x06008000 + offset for offset in
       (0, 4, 8, 12, 16, 20, 24, 28, 32, 36, 40, 44, 48, 52,
        128, 132, 136, 140, 144, 148, 160, 164, 168, 172, 176, 180, 184, 188)])
PLATFORM_CONFIG = {0x06000800: 0x03B4223C, 0x06000808: 0x03B4224C,
                   0x0600604C: 0x03B4225A}
CLOCK_COMMANDS = {0x06000010: 0x03BB904A, 0x06000014: 0x03BB9066}
CLOCK_CONFIG_READ_SITES = {0x06000004: frozenset((0x03B38C30, 0x03B2BD0E))}
CLOCK_CONFIG_WRITE_SITES = {0x06000000: frozenset((0x03B38C4C, 0x03B38C5C)),
                            0x06000004: frozenset((0x03B38C44, 0x03B2BD16))}
CONFIG_READ_SITES = {0x06002024: frozenset((0x03BBA912, 0x03BBA936,
                                         0x03BBA94E, 0x03BBA966, 0x03BBA984))}
REVISION_SITES = frozenset((0x03B4A7B2, 0x03B46868))
POLICY = 'ot756-bounded-config-virtual-revision-clock-v2'


class Board:
    def __init__(self, machine):
        self.machine = machine
        # Virtual initial bit8=0. Native B38C30 retains only this bit while its
        # first profile write replaces the remaining fields; no ready bit is set.
        self.configuration = {0x06000004: 0}
        # Virtual reset policy: no requested clocks. Original BB9034/BB9050
        # expose a set/clear bitmap, but no physical reset value or clock rate.
        # This records requests only; it neither completes work nor advances time.
        self.requested_clock_mask = 0
        self.transactions = deque(maxlen=64)
        self.interrupts = InterruptController()
        self.timers = Timers(trace=machine.trace)
        self.serial = SerialFIFO(machine)
        self.keypad = Keypad(machine)
        self.power = PowerControl(machine)
        self.pwm = PwmConfig(machine)

    def _record(self, operation, address, width, value=None):
        record = dict(operation=operation, address=address, width=width,
                      value=value, **self.machine.context())
        self.transactions.append(record)
        self.machine.trace('mmio', 'transaction', **record)

    def validate_state(self):
        """Saved data cannot authorize new registers or break the next access."""
        if (type(getattr(self, 'requested_clock_mask', None)) is not int
                or not 0 <= self.requested_clock_mask <= 0xFFFF):
            raise ValueError('Invalid OT756 saved requested clock mask')
        allowed = {address for address in RESET_CONFIG
                   if not self.interrupts.handles(address)} | set(PLATFORM_CONFIG) | set(CLOCK_CONFIG_WRITE_SITES)
        if (type(self.configuration) is not dict
                or 0x06000004 not in self.configuration
                or any(type(address) is not int or address not in allowed
                       or type(value) is not int or not 0 <= value <= 0xFFFF
                       or address == 0x06000800 and value != 0x14
                       or address == 0x06000000 and value & 0x8000
                       for address, value in self.configuration.items())):
            raise ValueError('Invalid OT756 saved board configuration')
        if not isinstance(self.transactions, deque) or self.transactions.maxlen != 64:
            raise ValueError('Invalid OT756 saved transaction history')
        keys = {'operation', 'address', 'width', 'value', 'pc', 'cpsr', 'mode', 'state', 'lr', 'sp'}
        for record in self.transactions:
            if (type(record) is not dict or set(record) != keys
                    or record['operation'] not in ('read', 'write', 'nor_read', 'nor_write')
                    or type(record['address']) is not int or not 0 <= record['address'] <= 0xFFFFFFFF
                    or type(record['width']) is not int or record['width'] not in (1, 2, 4, 8)
                    or any(type(record[key]) is not int or not 0 <= record[key] <= 0xFFFFFFFF
                           for key in ('pc', 'cpsr', 'lr', 'sp'))
                    or type(record['mode']) is not int or record['mode'] != record['cpsr'] & 31
                    or record['state'] != ('Thumb' if record['cpsr'] & 32 else 'ARM')):
                raise ValueError('Invalid OT756 saved transaction record')
            value = record['value']
            if (record['operation'] in ('read', 'nor_read') and value is not None
                    or record['operation'] in ('write', 'nor_write') and
                    (type(value) is not int or not 0 <= value < 1 << (8 * record['width']))):
                raise ValueError('Invalid OT756 saved transaction value')

    def read(self, address, width):
        self._record('read', address, width)
        if self.keypad.handles(address):
            return self.keypad.read(address, width)
        if self.power.handles(address):
            return self.power.read(address, width)
        if self.pwm.handles(address):
            return self.pwm.read(address, width)
        if self.serial.handles(address):
            return self.serial.read(address, width)
        if self.interrupts.handles(address):
            return self.interrupts.read(address, width)
        if self.timers.handles(address):
            return self.timers.read(address, width)
        if address == 0x0600080C and width in (2, 4):
            # ARM B6AECC reads a word; Thumb B477DC reads a halfword.
            # Both observe the same virtual latch, with no read acknowledgement.
            # Virtual cold-start latch, not an electrical factory reset value.
            return self.machine.profile.startup_latch
        if address == 0x06000818 and width == 2:
            # Original 03B4873E tests bit zero separately from the startup latch.
            return self.machine.profile.reset_cause
        if address in CLOCK_CONFIG_READ_SITES:
            context = self.machine.context()
            pc = context['pc']
            if (width != 2 or pc not in CLOCK_CONFIG_READ_SITES[address]
                    or context['state'] != 'Thumb' or context['mode'] != 0x13
                    or self.machine.firmware.sha256 != IMAGE_SHA256
                    or self.machine.read(pc, 2) != self.machine.firmware.data[pc-0x03000000:pc-0x03000000+2]):
                raise Trap(f'OT756 unsupported clock-configuration read context; {context}')
            # B38C30 preserves bit8 while replacing other fields from native
            # resource1A00; B2BD0E explicitly ORs bit8. Neither polls status.
            return self.configuration[address]
        if address == 0x0600403C:
            context = self.machine.context()
            pc = context['pc']
            value = self.machine.profile.virtual_revision_id
            if value is None:
                raise Trap(f'OT756 revision identity unresolved; virtual policy disabled; {context}')
            if (width != 2 or pc not in REVISION_SITES or context['state'] != 'Thumb'
                    or context['mode'] != 0x13 or self.machine.firmware.sha256 != IMAGE_SHA256
                    or self.machine.read(pc, 2) != self.machine.firmware.data[pc-0x03000000:pc-0x03000000+2]):
                raise Trap(f'OT756 unsupported revision-identity context; {context}')
            # Original full-word comparisons recognize these alternatives.
            # Selecting one is virtual policy; the physical factory ID is unknown.
            return value
        if address in CONFIG_READ_SITES and address in self.configuration and width == 2:
            context = self.machine.context()
            pc = context['pc']
            offset = pc - 0x03000000
            if (pc not in CONFIG_READ_SITES[address] or context['state'] != 'Thumb'
                    or context['mode'] != 0x13
                    or self.machine.firmware.sha256 != IMAGE_SHA256
                    or self.machine.read(pc, 2) != self.machine.firmware.data[offset:offset+2]):
                raise Trap(f'OT756 unimplemented configuration-read context; {context}')
            # Original ARM reset C00680 writes 8A6A. These Thumb consumers
            # inspect two-bit routing fields to choose pin-configuration banks;
            # they do not poll readiness or acknowledge a peripheral cause.
            return self.configuration[address]
        # Original 03BBA8C6 performs a halfword read/modify/write on this
        # initialized pin-configuration bank. This is storage, never ready bits.
        if 0x06008000 <= address <= 0x060080BC and address in self.configuration and width == 2:
            return self.configuration[address]
        raise Trap(f'OT756 unimplemented MMIO read {address:#010x} width={width}; '
                   f'{self.machine.context()}')

    def write(self, address, width, value):
        self._record('write', address, width, value)
        if self.keypad.handles(address):
            return self.keypad.write(address, width, value)
        if self.power.handles(address) and not (address == 0x06000800 and value == 0x14):
            # Original startup command14 remains the separate guarded init;
            # the power endpoint owns only the cold shutdown command10/1 path.
            return self.power.write(address, width, value)
        if self.pwm.handles(address):
            return self.pwm.write(address, width, value)
        if self.serial.handles(address):
            return self.serial.write(address, width, value)
        if self.interrupts.handles(address):
            return self.interrupts.write(address, width, value)
        if self.timers.handles(address):
            return self.timers.write(address, width, value)
        if address in CLOCK_CONFIG_WRITE_SITES:
            context = self.machine.context()
            pc = context['pc']
            if (width != 2 or type(value) is not int or not 0 <= value <= 0xFFFF
                    or address == 0x06000000 and value & 0x8000
                    or pc not in CLOCK_CONFIG_WRITE_SITES[address]
                    or context['state'] != 'Thumb' or context['mode'] != 0x13
                    or self.machine.firmware.sha256 != IMAGE_SHA256
                    or self.machine.read(pc, 2) != self.machine.firmware.data[pc-0x03000000:pc-0x03000000+2]):
                raise Trap(f'OT756 unsupported clock-configuration write context; {context}')
            self.configuration[address] = value
            return
        if address in CLOCK_COMMANDS:
            context = self.machine.context()
            pc = CLOCK_COMMANDS[address]
            offset = pc - 0x03000000
            if (width != 2 or type(value) is not int or not 0 <= value <= 0xFFFF
                    or context['pc'] != pc or context['state'] != 'Thumb'
                    or context['mode'] != 0x13
                    or self.machine.firmware.sha256 != IMAGE_SHA256
                    or self.machine.read(pc, 2) != self.machine.firmware.data[offset:offset+2]):
                raise Trap(f'OT756 unimplemented clock-control context; {context}')
            if address == 0x06000010:
                self.requested_clock_mask |= value
            else:
                self.requested_clock_mask &= ~value
            return
        if address in PLATFORM_CONFIG and width == 2:
            context = self.machine.context()
            if (context['pc'] != PLATFORM_CONFIG[address] or context['state'] != 'Thumb'
                    or context['mode'] != 0x13 or address == 0x06000800 and value != 0x14):
                raise Trap(f'OT756 unimplemented platform-control write {address:#010x} '
                           f'width={width} value={value:#x}; {context}')
            self.configuration[address] = value
            return
        if address in RESET_CONFIG and width == 2:
            self.configuration[address] = value
            return
        raise Trap(f'OT756 unimplemented MMIO write {address:#010x} width={width} '
                   f'value={value:#x}; {self.machine.context()}')
