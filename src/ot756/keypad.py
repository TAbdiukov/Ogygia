"""Polling-only physical contact matrix; IRQ acknowledgement is still unknown.

The original code drives five active-low lines and samples seven sense bits.
Only the 25 positions represented by its logical table are exposed. Contacts
never publish guest messages, alter startup flags or assert an interrupt.
"""
from phoneemu.errors import Trap
from phoneemu.firmware import FirmwareImage

from .firmware import IMAGE_SHA256

POLICY = 'ot756-polling-contact-matrix-v1'
SENSE, DRIVE, STATUS = 0x06000820, 0x06000824, 0x06004014
TABLE_RAW = 0xB86F88


class Keypad:
    def __init__(self, machine):
        self.machine = machine
        # Host-only immutable-image cache, loaded lazily for board-only fixtures.
        # The shared state container excludes fields named firmware.
        self.firmware = None
        # Virtual reset: all low drive bits clear, contacts released. This is
        # not a recovered electrical power-on value or a host power-key label.
        self.drive_latch = 0
        self.contacts = []  # Sorted sense*5+drive positions, not logical key IDs.

    @staticmethod
    def handles(address):
        return address in (SENSE, DRIVE, STATUS)

    def _fail(self, reason):
        context = getattr(self.machine, 'context', None)
        raise Trap(f'OT756 keypad: {reason}; {context() if callable(context) else {}}')

    def _tables(self):
        firmware = getattr(self.machine, 'firmware', None)
        cached = getattr(self, 'firmware', None)
        if cached is None:
            if firmware is None or firmware.sha256 != IMAGE_SHA256:
                self._fail('unsupported or unavailable external image')
            self.firmware = firmware
        elif firmware is not cached:
            self._fail('external image ownership changed')
        if type(firmware) is FirmwareImage:
            if type(firmware.data) is not bytes or firmware.data is not firmware.file_data:
                self._fail('raw external image backing changed')
        elif firmware.sha256 != IMAGE_SHA256:
            self._fail('external image identity changed')
        data = firmware.data[TABLE_RAW:TABLE_RAW+35]
        if len(data) != 35 or data[:5] != bytes(0x1F ^ (1 << drive) for drive in range(5)):
            self._fail('unsupported native drive/table extent')
        return data[:5], data[5:10], data[10:]

    def set_contact(self, sense, drive, pressed):
        if (type(sense) is not int or type(drive) is not int
                or not 0 <= sense < 5 or not 0 <= drive < 5 or type(pressed) is not bool):
            raise ValueError('OT756 contact requires sense/drive 0..4 and a boolean pressed value')
        self._tables()
        index = 5*sense + drive
        host = getattr(self, '_host_contacts', {})
        if index in host:
            # Scripted startup and a held host key are independent owners.
            # Native startup release must not release a still-held host key.
            host[index] = pressed
            return
        if pressed and index not in self.contacts:
            self.contacts.append(index)
            self.contacts.sort()
        elif not pressed and index in self.contacts:
            self.contacts.remove(index)

    def set_host_contact(self, sense, drive, pressed):
        """Host-only ownership layered over the existing physical contacts."""
        if (type(sense) is not int or type(drive) is not int
                or not 0 <= sense < 5 or not 0 <= drive < 5 or type(pressed) is not bool):
            raise ValueError('OT756 host contact requires sense/drive 0..4 and a boolean')
        index = sense*5+drive
        if self._tables()[2][index] == 0xFF:
            raise ValueError('OT756 has no native key at this contact')
        host = getattr(self, '_host_contacts', None)
        if host is None:
            host = self._host_contacts = {}
        if pressed:
            if index in host:
                return
            host[index] = index in self.contacts
            if index not in self.contacts:
                self.contacts.append(index)
                self.contacts.sort()
        elif index in host:
            manual = host.pop(index)
            if not manual and index in self.contacts:
                self.contacts.remove(index)

    def set_host_key(self, name, pressed):
        from .input import KEY_LOGICAL_CODES
        if name not in KEY_LOGICAL_CODES:
            raise ValueError(f'Unknown OT756 host key: {name!r}')
        logical = KEY_LOGICAL_CODES[name]
        keys = self._tables()[2]
        if keys.count(logical) != 1:
            raise ValueError('OT756 host key requires one native matrix contact')
        self.set_host_contact(*divmod(keys.index(logical), 5), pressed)

    def release_host_contacts(self):
        for index in tuple(getattr(self, '_host_contacts', {})):
            self.set_host_contact(*divmod(index, 5), False)

    def read(self, address, width):
        if address == STATUS:
            self._fail('unimplemented keypad IRQ-status/acknowledgement protocol')
        if address not in (SENSE, DRIVE) or type(width) is not int or width != 2:
            self._fail(f'unsupported read address/width {address:#x}/{width}')
        self._tables()
        if address == DRIVE:
            return self.drive_latch
        value = 0x7F
        for index in self.contacts:
            sense, drive = divmod(index, 5)
            if not self.drive_latch & (1 << drive):
                value &= ~(1 << sense)
        # Sense lines 5/6 remain released under the limited contact policy.
        # Halfword bits 7..15 are virtual zero, not physical reset facts.
        return value

    def write(self, address, width, value):
        if (address != DRIVE or type(width) is not int or width != 2
                or type(value) is not int or not 0 <= value <= 0xFFFF):
            self._fail(f'unsupported drive write address/width/value {address:#x}/{width}/{value}')
        self._tables()
        # Native startup uses halfword RMW preserving upper bits. Retain the
        # whole latch; only the five evidenced low selection bits affect sense.
        self.drive_latch = value

    def validate_state(self):
        drive, contacts = getattr(self, 'drive_latch', None), getattr(self, 'contacts', None)
        if (type(drive) is not int or not 0 <= drive <= 0xFFFF
                or type(contacts) is not list
                or any(type(index) is not int or not 0 <= index < 25 for index in contacts)
                or contacts != sorted(set(contacts))):
            raise ValueError('Invalid OT756 keypad drive/contact state')
        host = getattr(self, '_host_contacts', {})
        if (type(host) is not dict or any(type(index) is not int or not 0 <= index < 25
                or type(manual) is not bool or index not in contacts
                for index, manual in host.items())):
            raise ValueError('Invalid OT756 transient host contact ownership')

    def summary(self):
        keys = self._tables()[2] if self.contacts else None
        return dict(policy=POLICY, drive_latch=self.drive_latch,
                    active_contacts=[dict(sense=index//5, drive=index % 5,
                                          logical_key=keys[index], logical_key_hex=f'0x{keys[index]:02X}',
                                          physical_label='UNKNOWN') for index in self.contacts],
                    sense_bits=7, exposed_contacts=25, irq_status='unsupported',
                    coverage='physical polling contacts only; no host menu or IRQ admission claim')
