"""Physical contact matrix with virtual aggregate-edge source-2 status.

The original code drives five active-low lines and samples seven sense bits.
Only the 25 table positions are exposed. Empty-to-held and held-to-empty edges
latch scan/release bits after native wiring exists. STATUS snapshots/consumes
those bits under explicit virtual ACK policy; physical ACK remains unknown.
All native scans, messages, filtering and GUI routing execute unchanged.
"""
from phoneemu.errors import Trap
from phoneemu.firmware import FirmwareImage

from .firmware import IMAGE_SHA256

POLICY = 'ot756-matrix-contact-edge-irq2-v2'
SENSE, DRIVE, STATUS = 0x06000820, 0x06000824, 0x06004014
TABLE_RAW = 0xB86F88
SOURCE, OWNER, SLOT, HANDLER = 2, 'contact-matrix', 0x3C310, 0x03B47E1B
# Original kernel initializer fills all28slots with this diagnostic stub.
# It is an uninstalled state, never a keypad handler or an IRQ permission.
DEFAULT_HANDLER = 0x03C00529
PREINSTALL_CODE = ((0, 0x4F4), (0x03BB9270, 0x70), (0x03C00528, 8))
CODE = ((0, 0x4F4), (0x03B47E1A, 0x3C), (0x03B47E68, 0x32),
        (0x03B47F9C, 0x2C), (0x03B86F88, 35))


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
        self.irq_armed = False
        self.irq_latch = 0

    @staticmethod
    def handles(address):
        return type(address) is int and address in (SENSE, DRIVE, STATUS)

    def _fail(self, reason):
        context = getattr(getattr(self, 'machine', None), 'context', None)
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

    def _structure(self):
        expected = {'machine', 'firmware', 'drive_latch', 'contacts', 'irq_armed', 'irq_latch'}
        if (set(vars(self)) not in (expected, expected | {'_host_contacts'})
                or type(self.drive_latch) is not int or not 0 <= self.drive_latch <= 0xFFFF
                or type(self.contacts) is not list
                or any(type(index) is not int or not 0 <= index < 25 for index in self.contacts)
                or self.contacts != sorted(set(self.contacts))
                or type(self.irq_armed) is not bool or type(self.irq_latch) is not int
                or not 0 <= self.irq_latch <= 3 or not self.irq_armed and self.irq_latch):
            self._fail('invalid typed matrix/IRQ state')
        host = getattr(self, '_host_contacts', {})
        if (type(host) is not dict or any(type(index) is not int or not 0 <= index < 25
                or type(manual) is not bool or index not in self.contacts
                for index, manual in host.items())):
            self._fail('invalid transient host contact ownership')

    def _irq_preflight(self):
        """Pure ownership/wiring proof, never arm or replay an earlier edge."""
        from .board import Board
        from .interrupts import InterruptController, SOURCE_MASK
        from .rom_library import RomLibrary
        m = self.machine
        b = getattr(m, 'board', None)
        # Existing lazy polling-only fixtures have no physical IRQ controller.
        if b is None:
            if self.irq_armed or self.irq_latch:
                self._fail('armed keypad has no owning Board')
            return None, False
        if (type(b) is not Board or b.machine is not m or b.keypad is not self
                or type(b.interrupts) is not InterruptController):
            self._fail('foreign Board/keypad/interrupt attachment')
        if getattr(m, 'device_transaction', None) is not None:
            self._fail('keypad input/status cannot inherit a live bus lease')
        irq = b.interrupts
        if (type(irq.owners) is not dict
                or any(type(k) is not int or not 0 <= k < 28 or type(v) is not str or not v
                       for k, v in irq.owners.items())
                or type(irq.mask) is not int or not 0 <= irq.mask <= SOURCE_MASK
                or type(irq.causes) is not int or not 0 <= irq.causes <= SOURCE_MASK
                or type(irq.depth) is not int or not 0 <= irq.depth <= 0xFFFF
                or type(irq.configuration) is not list or len(irq.configuration) != 28):
            self._fail('invalid typed interrupt controller')
        owner = irq.owners.get(SOURCE)
        if (owner not in (None, OWNER) or (owner == OWNER) != self.irq_armed
                or bool(irq.causes & (1 << SOURCE)) != bool(self.irq_latch)):
            self._fail('foreign or incoherent source-2 owner/cause/latch')
        lib = getattr(m, 'rom_library', None)
        if type(lib) is not RomLibrary or lib.machine is not m:
            self._fail('foreign supported-image service')
        lib._image()
        if not any(r.base <= SLOT and SLOT+4 <= r.base+r.size
                   and 'r' in r.permissions and 'w' in r.permissions
                   for r in m.memory.descriptors):
            self._fail('source-2 slot outside ordinary writable memory')
        slot = int.from_bytes(m.read(SLOT, 4), 'little')
        configured = irq.configuration[SOURCE]
        preinstalled_default = (slot == DEFAULT_HANDLER and not self.irq_armed
            and self.irq_latch == 0 and owner is None and not irq.causes & (1 << SOURCE)
            and bool(irq.mask & (1 << SOURCE))
            and type(configured) is int and configured == 0x0D
            and type(irq.initialization_control) is int and irq.initialization_control == 0
            and m.remapped is True)
        if (slot not in (0, HANDLER) and not preinstalled_default
                or configured is not None and (type(configured) is not int or configured != 0x0D)
                or irq.initialization_control is not None and (type(irq.initialization_control) is not int
                    or irq.initialization_control not in (0, 6))
                or type(irq.fiq_selection) is not int or irq.fiq_selection != 0):
            self._fail('unrecognized source-2 installed wiring/configuration')
        if preinstalled_default:
            for address, size in PREINSTALL_CODE:
                lib._original(address, size)
            return irq, False
        ready = (slot == HANDLER and type(configured) is int and configured == 0x0D
                 and type(irq.initialization_control) is int and irq.initialization_control == 0
                 and type(irq.fiq_selection) is int and irq.fiq_selection == 0
                 and m.remapped is True)
        if self.irq_armed and not ready:
            self._fail('owned source-2 native wiring disappeared')
        if ready:
            for address, size in CODE:
                lib._original(address, size)
        return irq, ready

    def _edge_plan(self, contacts):
        self._structure()
        edge = 2 if not self.contacts and contacts else 1 if self.contacts and not contacts else 0
        if not edge and not self.irq_armed:
            return None
        irq, ready = self._irq_preflight()
        if not edge or not ready:
            return None
        return irq, edge, self.irq_latch | edge

    def _commit_contacts(self, contacts, plan):
        self.contacts[:] = contacts
        if plan is None:
            return
        irq, edge, latch = plan
        if not self.irq_armed:
            irq.register_source(SOURCE, OWNER)
            self.irq_armed = True
        self.irq_latch = latch
        irq.set_source(SOURCE, True, owner=OWNER)
        self._trace('contact_edge_latched', edge=edge, latch=latch)

    def _trace(self, event, **fields):
        trace = getattr(self.machine, 'trace', None)
        if callable(trace):
            trace('keypad', event, **fields)

    def set_contact(self, sense, drive, pressed):
        if (type(sense) is not int or type(drive) is not int
                or not 0 <= sense < 5 or not 0 <= drive < 5 or type(pressed) is not bool):
            raise ValueError('OT756 contact requires sense/drive 0..4 and a boolean pressed value')
        self._tables()
        self._structure()
        index = 5*sense + drive
        host = getattr(self, '_host_contacts', {})
        if index in host:
            # Scripted startup and a held host key are independent owners.
            # Native startup release must not release a still-held host key.
            host[index] = pressed
            return
        contacts = sorted(set(self.contacts) | {index}) if pressed else [i for i in self.contacts if i != index]
        plan = self._edge_plan(contacts)
        self._commit_contacts(contacts, plan)

    def set_host_contact(self, sense, drive, pressed):
        """Host-only ownership layered over the existing physical contacts."""
        if (type(sense) is not int or type(drive) is not int
                or not 0 <= sense < 5 or not 0 <= drive < 5 or type(pressed) is not bool):
            raise ValueError('OT756 host contact requires sense/drive 0..4 and a boolean')
        index = sense*5+drive
        if self._tables()[2][index] == 0xFF:
            raise ValueError('OT756 has no native key at this contact')
        self._structure()
        host = getattr(self, '_host_contacts', {})
        if pressed:
            if index in host:
                return
            contacts = sorted(set(self.contacts) | {index})
            plan = self._edge_plan(contacts)
            if not hasattr(self, '_host_contacts'):
                self._host_contacts = host
            host[index] = index in self.contacts
            self._commit_contacts(contacts, plan)
        elif index in host:
            contacts = list(self.contacts) if host[index] else [i for i in self.contacts if i != index]
            plan = self._edge_plan(contacts)
            host.pop(index)
            self._commit_contacts(contacts, plan)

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
        if (type(address) is not int or address not in (SENSE, DRIVE, STATUS)
                or type(width) is not int or width != 2):
            self._fail(f'unsupported read address/width {address!r}/{width!r}')
        self._tables()
        self._structure()
        if address == STATUS:
            irq, _ = self._irq_preflight()
            value = self.irq_latch or 0x8000
            if self.irq_latch:
                self.irq_latch = 0
                irq.set_source(SOURCE, False, owner=OWNER)
                self._trace('status_snapshot_consumed', returned=value)
            return value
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
        if (type(address) is not int or address != DRIVE or type(width) is not int or width != 2
                or type(value) is not int or not 0 <= value <= 0xFFFF):
            self._fail(f'unsupported drive write address/width/value {address!r}/{width!r}/{value!r}')
        self._tables()
        self._structure()
        # Native startup uses halfword RMW preserving upper bits. Retain the
        # whole latch; only the five evidenced low selection bits affect sense.
        self.drive_latch = value

    def validate_state(self):
        try:
            self._structure()
            self._irq_preflight()
        except Trap as error:
            raise ValueError('Invalid OT756 keypad drive/contact state/IRQ') from error

    def summary(self):
        keys = self._tables()[2] if self.contacts else None
        return dict(policy=POLICY, drive_latch=self.drive_latch,
                    active_contacts=[dict(sense=index//5, drive=index % 5,
                                          logical_key=keys[index], logical_key_hex=f'0x{keys[index]:02X}',
                                          physical_label='UNKNOWN') for index in self.contacts],
                    sense_bits=7, exposed_contacts=25, irq_armed=self.irq_armed, irq_latch=self.irq_latch,
                    irq_status='virtual read-consume; physical ACK UNKNOWN',
                    coverage='physical matrix/aggregate edges only; original IRQ/scan/messages/UI remain native')
