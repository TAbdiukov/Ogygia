"""Narrow external NOR identification protocol for the virtual OT-208 board.

The configured IDs select a firmware-supported table entry, not a claim about
the physical chip. An explicit writable range permits the executed AMD AA/55/A0
halfword-program sequence. Explicit native sector geometry permits bounded
AA/55/80/AA/55/30 sector erase. The bus owns array mutations; command cycles
are never data. Chip erase and other status protocols remain diagnostic.
"""
from collections import deque
import hashlib

from phoneemu.errors import Trap


NATIVE_ERASE_SECTORS = (tuple((offset, 0x10000) for offset in range(0x3A0000, 0x3F0000, 0x10000))
                        + tuple((offset, 0x2000) for offset in range(0x3F0000, 0x3F8000, 0x2000)))


class NorFlash:
    def __init__(self, manufacturer_id=0x01, device_id=0x227E, *, history_limit=32,
                 writable_regions=(), secsi_regions=(), secsi_policy=None, erase_sectors=()):
        for name, value in (('manufacturer_id', manufacturer_id), ('device_id', device_id)):
            if type(value) is not int or not 0 <= value <= 0xFFFF:
                raise ValueError(f'{name} must be an unsigned halfword')
        if type(history_limit) is not int or history_limit <= 0:
            raise ValueError('history_limit must be a positive integer')
        self.manufacturer_id = manufacturer_id
        self.device_id = device_id
        self.writable_regions = tuple(tuple(region) for region in writable_regions)
        for region in self.writable_regions:
            if (len(region) != 2 or any(type(value) is not int for value in region)
                    or not 0 <= region[0] < region[1] <= 0x100000000
                    or region[0] & 1 or region[1] & 1):
                raise ValueError('NOR writable regions must be aligned nonempty offset ranges')
        self.state = 'ARRAY'
        self.command_base = 0
        self.programmed_halfwords = 0
        self.program_requests = 0
        self.recent_commands = deque(maxlen=history_limit)
        self.secsi_entries = 0
        self.secsi_reads = 0
        self.configure_secsi(secsi_regions, policy=secsi_policy)
        self.configure_erase_sectors(erase_sectors)

    def configure_erase_sectors(self, sectors):
        """Opt in only to the nine native filesystem sectors, never code erase."""
        try:
            sectors = tuple(sectors)
        except TypeError as error:
            raise ValueError('NOR erase geometry must contain explicit offset/size pairs') from error
        checked = []
        for sector in sectors:
            if (not isinstance(sector, (tuple, list)) or len(sector) != 2
                    or any(type(value) is not int for value in sector)
                    or tuple(sector) not in NATIVE_ERASE_SECTORS or tuple(sector) in checked):
                raise ValueError('NOR erase geometry must use distinct evidenced native sectors')
            offset, size = sector
            if not self.writable(offset, size):
                raise ValueError('NOR erase sector must be entirely inside one writable region')
            checked.append((offset, size))
        self.erase_sectors = tuple(sorted(checked))
        self.erase_requests = getattr(self, 'erase_requests', 0)
        self.erased_sectors = getattr(self, 'erased_sectors', 0)

    def erase_size(self, offset):
        return next((size for start, size in self.erase_sectors if start == offset), None)

    def configure_secsi(self, regions, *, policy):
        """Configure explicit read-only bytes, separately from the ordinary array.

        The native driver's byte window is evidence; its relationship to the
        historical part's physical SecSi layout/identity remains UNKNOWN.
        An empty configuration never falls through to ordinary firmware bytes.
        """
        try:
            regions = tuple(regions)
        except TypeError as error:
            raise ValueError('SecSi regions must be explicit offset/data pairs') from error
        if policy is not None and (not isinstance(policy, str) or not policy.strip() or len(policy) > 256):
            raise ValueError('SecSi data requires an explicit nonempty policy label')
        checked = []
        for region in regions:
            if not isinstance(region, (tuple, list)) or len(region) != 2:
                raise ValueError('SecSi regions must be explicit offset/data pairs')
            offset, payload = region
            if not isinstance(payload, (bytes, bytearray, memoryview)):
                raise ValueError('SecSi region data must be an explicit byte buffer')
            payload = bytes(payload)
            if (type(offset) is not int or not payload or not 0 <= offset < offset + len(payload) <= 0x200
                    or any(offset < end and start < offset + len(payload) for start, end, _ in checked)):
                raise ValueError('SecSi regions must be nonempty, bounded and nonoverlapping')
            checked.append((offset, offset + len(payload), payload))
        if checked and (policy is None or policy == 'unknown'):
            raise ValueError('SecSi data requires an explicit nonempty policy label')
        self.secsi_regions = tuple(checked)
        self.secsi_policy = policy or 'unknown'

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
        if self.state == 'AMD_PROGRAM':
            if not self.writable(offset, width):
                self._reject(offset, width, value)
            self.state = 'ARRAY'
            self.command_base = 0
            self.program_requests += 1
            return ('program', offset, value)
        if (self.state == 'ARRAY' and value == 0xAA and offset & 0xFFF == 0xAAA
                and self.writable(offset, width)):
            self.command_base = offset & ~0xFFF
            self.state = 'AMD_UNLOCK_1'
            return
        relative = offset - self.command_base
        if (self.state == 'AMD_UNLOCK_2' and relative == 0xAAA and value == 0x80
                and self.erase_size(self.command_base) is not None):
            self.state = 'AMD_ERASE_SETUP'
            return
        if (self.state == 'AMD_ERASE_UNLOCK_2' and relative == 0 and value == 0x30
                and self.erase_size(offset) is not None):
            size = self.erase_size(offset)
            self.state = 'ARRAY'
            self.command_base = 0
            self.erase_requests += 1
            return ('erase', offset, size)
        if (self.state == 'AMD_UNLOCK_2' and relative == 0xAAA and value == 0xA0
                and self.writable(offset, width)):
            self.state = 'AMD_PROGRAM'
            return
        if (self.state == 'AMD_UNLOCK_2' and self.command_base == 0
                and offset == 0xAAA and value == 0x88):
            self.state = 'AMD_SECSI'
            self.secsi_entries += 1
            return
        transitions = {
            ('ARRAY', 0, 0xF0): 'ARRAY',
            ('ARRAY', 0xAAA, 0xAA): 'AMD_UNLOCK_1',
            ('AMD_UNLOCK_1', 0x554, 0x55): 'AMD_UNLOCK_2',
            ('AMD_UNLOCK_2', 0xAAA, 0x90): 'AMD_AUTOSELECT',
            ('AMD_AUTOSELECT', 0, 0xF0): 'ARRAY',
            ('ARRAY', 0, 0x50): 'INTEL_CLEAR_STATUS',
            ('INTEL_CLEAR_STATUS', 0, 0x90): 'INTEL_READ_ID',
            ('INTEL_READ_ID', 0, 0xFF): 'ARRAY',
            ('AMD_SECSI', 0xAAA, 0xAA): 'AMD_SECSI_UNLOCK_1',
            ('AMD_SECSI_UNLOCK_1', 0x554, 0x55): 'AMD_SECSI_UNLOCK_2',
            ('AMD_SECSI_UNLOCK_2', 0xAAA, 0x90): 'AMD_SECSI_EXIT',
            ('AMD_SECSI_EXIT', 0, 0): 'ARRAY',
            ('AMD_ERASE_SETUP', 0xAAA, 0xAA): 'AMD_ERASE_UNLOCK_1',
            ('AMD_ERASE_UNLOCK_1', 0x554, 0x55): 'AMD_ERASE_UNLOCK_2',
        }
        following = transitions.get((self.state, relative, value))
        if following is None:
            self._reject(offset, width, value)
        self.state = following
        if following == 'ARRAY':
            self.command_base = 0

    def writable(self, offset, width):
        return any(start <= offset < offset + width <= end
                   for start, end in self.writable_regions)

    def read_override(self, offset, width):
        """Override explicit identity views; ordinary ARRAY reads use the bus."""
        if self.state.startswith('AMD_SECSI'):
            if (self.state != 'AMD_SECSI' or type(offset) is not int or type(width) is not int
                    or width != 1 or offset < 0):
                self._reject(offset, width)
            for start, end, payload in self.secsi_regions:
                if start <= offset < end:
                    self.secsi_reads += 1
                    return payload[offset - start]
            raise Trap(f'Unknown essential OT208 SecSi byte: offset={offset:#x}; policy={self.secsi_policy}')
        if self.state not in ('AMD_AUTOSELECT', 'INTEL_READ_ID'):
            return None
        if (type(offset) is not int or offset not in (0, 2) or
                type(width) is not int or width != 2):
            self._reject(offset, width)
        return self.manufacturer_id if offset == 0 else self.device_id

    def snapshot(self):
        return dict(state=self.state, manufacturer_id=self.manufacturer_id,
                    device_id=self.device_id,
                    writable_regions=list(self.writable_regions),
                    programmed_halfwords=self.programmed_halfwords,
                    program_requests=self.program_requests,
                    erase_sectors=[dict(offset=offset, size=size) for offset, size in self.erase_sectors],
                    erase_requests=self.erase_requests, erased_sectors=self.erased_sectors,
                    policy=('configured-identification-and-bounded-immediate-program-and-sector-erase'
                            if self.erase_sectors else 'configured-identification-and-bounded-immediate-program'
                            if self.writable_regions else 'configured-identification-only'),
                    physical_chip='UNKNOWN',
                    secsi=dict(policy=self.secsi_policy, factory_identity='UNKNOWN',
                               native_to_physical_layout='UNKNOWN', entries=self.secsi_entries,
                               byte_reads=self.secsi_reads,
                               regions=[dict(offset=start, length=end - start,
                                             sha256=hashlib.sha256(payload).hexdigest())
                                        for start, end, payload in self.secsi_regions]),
                    recent_commands=[dict(item) for item in self.recent_commands])
