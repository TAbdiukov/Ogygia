"""Selected OT-756 status-register NOR software contract and durable deltas.

The native volume descriptor authorizes 54 128-KiB sectors in the lower bank.
Two separate 32-KiB factory policy slots are writable under their original
unlock/program/erase protocol. All remaining factory/code extents are protected.
No chip ID or CFI response is manufactured. Latencies and reset cancellation are virtual policy;
neither status reads nor host time advance an operation.
"""
import base64
from hashlib import sha256
import json
import os
from pathlib import Path
import tempfile
import time
import zlib

from phoneemu.errors import Trap
from .firmware import validate_image


BASE, BANK_SIZE = 0x02800000, 0x800000
SECTOR_SIZE, SECTOR_COUNT = 0x20000, 54
VOLUME_END = BASE + SECTOR_SIZE * SECTOR_COUNT
FACTORY_START, FACTORY_SLOT_SIZE, FACTORY_SLOTS = 0x02FE8000, 0x8000, 2
FACTORY_END = FACTORY_START + FACTORY_SLOT_SIZE * FACTORY_SLOTS
FACTORY_SECTOR = (FACTORY_START-BASE)//SECTOR_SIZE
WRITABLE_SECTORS = frozenset(range(SECTOR_COUNT)) | {FACTORY_SECTOR}
FACTORY_UNITS = frozenset(range(BANK_SIZE//SECTOR_SIZE, BANK_SIZE//SECTOR_SIZE+FACTORY_SLOTS))
UNLOCK_UNITS = frozenset(range(SECTOR_COUNT)) | FACTORY_UNITS
POLICY = 'ot756-status-volume-factory-slots-v2'
PREVIOUS_POLICY = 'ot756-status-volume-v1'
PROGRAM_TICKS, ERASE_TICKS = 3, 20
# Durability requires re-encoding each changed sector before publishing it.
# Level 2 speeds up that step while keeping a standard zlib stream.
_DELTA_COMPRESSION_LEVEL = 2


def _compact_json(value):
    return json.dumps(value, separators=(',', ':')).encode('ascii')


def replace_storage_file(temporary, destination):
    """Replace a closed file, retrying transient Windows sharing failures."""
    for delay in (0.01, 0.025, 0.05, 0.1, 0.2, None):
        try:
            os.replace(temporary, destination)
            return
        except PermissionError as error:
            if getattr(error, 'winerror', None) not in (5, 32, 33) or delay is None:
                raise
            time.sleep(delay)


class NorFlash:
    def __init__(self, raw_image, path=None, *, read_only=False, fresh=False, factory_overlay=()):
        raw_image = bytes(raw_image)
        validate_image(raw_image)
        from .battery_factory import build_overlay, validate_overlay
        validate_overlay(factory_overlay)
        if factory_overlay and factory_overlay!=build_overlay(raw_image,True):
            raise ValueError('OT756 battery overlay does not match original factory backing')
        self._factory_overlay=factory_overlay  # Derived immutable host view, excluded from states.
        if type(read_only) is not bool or type(fresh) is not bool:
            raise ValueError('OT756 NOR storage policies must be booleans')
        self.firmware_sha256 = sha256(raw_image).hexdigest()
        self._baseline = raw_image[:BANK_SIZE]
        self.path = None if path is None else Path(path)
        self.read_only = read_only
        self.sectors = {}
        self._compressed_sectors = {}  # Host-only; excluded from state graphs.
        self._commit_observer = None  # Fresh host ARRAY-view attachment, excluded from states.
        self._commit_owner = None  # Pinned host attachment; never guest or archive authority.
        self.elapsed_ticks = 0
        self.completed_operations = 0
        self.reset()
        if self.path is not None and self.path.exists() and not fresh:
            self.sectors = self._read_file(self.path)

    @staticmethod
    def handles(address):
        return BASE <= address < BASE + BANK_SIZE

    def _extent(self, address, width):
        if (type(address) is not int or type(width) is not int or width not in (1, 2, 4)
                or address < BASE or address + width > BASE + BANK_SIZE
                or address % width):
            raise Trap(f'OT756 invalid NOR extent address={address!r} width={width!r}')

    def validate_factory_overlay(self):
        from .battery_factory import validate_overlay
        validate_overlay(self._factory_overlay)

    def _project_array(self, address, data):
        self.validate_factory_overlay()
        spans=[(BASE+offset,replacement) for offset,replacement in self._factory_overlay
               if address<BASE+offset+len(replacement) and BASE+offset<address+len(data)]
        if not spans:return data
        projected=bytearray(data)
        for start,replacement in spans:
            a,z=max(address,start),min(address+len(data),start+len(replacement))
            projected[a-address:z-address]=replacement[a-start:z-start]
        return bytes(projected)

    def protected_backing_bytes(self, address, size):
        """Committed ARRAY projection, independent of command/status mode."""
        if (type(address) is not int or type(size) is not int or size<=0
                or not VOLUME_END<=address<address+size<=BASE+BANK_SIZE):
            raise ValueError('OT756 protected ARRAY backing extent')
        offset=address-BASE
        data=self._baseline[offset:offset+size]
        factory=self.sectors.get(FACTORY_SECTOR)
        if factory is not None:
            if not self.valid_sector(FACTORY_SECTOR,factory):
                raise ValueError('Invalid OT756 committed factory-slot backing')
            start=max(address,FACTORY_START);end=min(address+size,FACTORY_END)
            if start<end:
                data=bytearray(data);within=FACTORY_SECTOR*SECTOR_SIZE
                data[start-address:end-address]=factory[start-BASE-within:end-BASE-within]
                data=bytes(data)
        return self._project_array(address,data)

    @staticmethod
    def _unit(address):
        if BASE<=address<VOLUME_END:
            index=(address-BASE)//SECTOR_SIZE
            return index,BASE+index*SECTOR_SIZE,SECTOR_SIZE
        if FACTORY_START<=address<FACTORY_END:
            slot=(address-FACTORY_START)//FACTORY_SLOT_SIZE
            return BANK_SIZE//SECTOR_SIZE+slot,FACTORY_START+slot*FACTORY_SLOT_SIZE,FACTORY_SLOT_SIZE
        return None

    def valid_sector(self,index,data):
        if (type(index)is not int or index not in WRITABLE_SECTORS
                or type(data)is not bytes or len(data)!=SECTOR_SIZE):return False
        if index==FACTORY_SECTOR:
            offset=index*SECTOR_SIZE;first=FACTORY_START-BASE-offset;last=FACTORY_END-BASE-offset
            return (data[:first]==self._baseline[offset:offset+first]
                    and data[last:]==self._baseline[offset+last:offset+SECTOR_SIZE])
        return True

    def validate_array_bytes(self,data):
        if (type(data)is not bytes or len(data)!=BANK_SIZE
                or data[VOLUME_END-BASE:FACTORY_START-BASE]!=self._baseline[VOLUME_END-BASE:FACTORY_START-BASE]
                or data[FACTORY_END-BASE:]!=self._baseline[FACTORY_END-BASE:]):
            raise ValueError('OT756 storage changes protected factory/code bytes')

    def _array(self, address, width):
        offset = address - BASE
        sector = offset // SECTOR_SIZE
        data = self.sectors.get(sector)
        if data is None:
            return self._project_array(address,self._baseline[offset:offset + width])
        start = offset % SECTOR_SIZE
        return self._project_array(address,data[start:start + width])

    def read(self, address, width):
        self._extent(address, width)
        if self.mode == 'array':
            if self.pending is not None and not self.pending['suspended']:
                raise Trap('OT756 NOR array read while an owned operation remains busy')
            return int.from_bytes(self._array(address, width), 'little')
        if width != 2 or address != self.status_address:
            raise Trap('OT756 NOR status read outside its halfword transaction owner')
        return self.status

    def committed_volume(self):
        """Snapshot guest file storage without reading NOR command/status registers."""
        if not any(index < SECTOR_COUNT for index in self.sectors):
            return None
        return b''.join(self.sectors.get(index, self._baseline[index * SECTOR_SIZE:(index + 1) * SECTOR_SIZE])
                        for index in range(SECTOR_COUNT))

    def read_array_bytes(self, address, size):
        """Batch side-effect-free bytes after the ROM import's live NOR guard.

        This is not a bus read or a wider physical access. It is equivalent to
        the import's previous sequence of byte ARRAY reads while guest CPU/time
        are paused. Status, command phases and pending operations stay strict.
        """
        if (type(address) is not int or type(size) is not int or size <= 0
                or address < BASE or address + size > BASE + BANK_SIZE):
            raise Trap(f'OT756 invalid NOR ARRAY span address={address!r} size={size!r}')
        if (self.mode != 'array' or self.phase is not None or self.phase_address is not None
                or self.pending is not None):
            raise Trap('OT756 NOR ARRAY span requires idle ARRAY without phase/pending work')
        if (type(self._baseline) is not bytes or len(self._baseline) != BANK_SIZE
                or type(self.sectors) is not dict):
            raise Trap('OT756 NOR ARRAY span has invalid committed backing')
        offset, remaining = address - BASE, size
        parts = []
        while remaining:
            sector, within = divmod(offset, SECTOR_SIZE)
            take = min(remaining, SECTOR_SIZE - within)
            data = self.sectors.get(sector)
            if data is None:
                part = self._baseline[offset:offset + take]
            else:
                if type(data) is not bytes or len(data) != SECTOR_SIZE:
                    raise Trap('OT756 NOR ARRAY span has invalid committed sector')
                part = data[within:within + take]
            if len(part) != take:
                raise Trap('OT756 NOR ARRAY span lost committed extent')
            parts.append(part)
            offset += take
            remaining -= take
        return self._project_array(address,b''.join(parts))

    def _error(self, kind, address):
        self.status = 0x80 | (0x20 if kind == 'erase' else 0x10) | 2
        self.mode, self.status_address = 'status', address

    def _begin(self, kind, address, value=None):
        unit=self._unit(address)
        if unit is None or self.read_only or unit[0] not in self.unlocked:
            self._error(kind, address)
            return
        if kind == 'program':
            old = int.from_bytes(self._array(address, 2), 'little')
            if value & old != value:
                self.status, self.mode, self.status_address = 0x90, 'status', address
                return
        self.pending = dict(kind=kind, address=address, value=value,
                            remaining=PROGRAM_TICKS if kind == 'program' else ERASE_TICKS,
                            suspended=False)
        self.status, self.mode, self.status_address = 0, 'status', address

    def write(self, address, width, value):
        self._extent(address, width)
        if width != 2 or type(value) is not int or not 0 <= value <= 0xFFFF:
            raise Trap('OT756 NOR commands and program data require original halfword width')
        if self.phase is not None:
            if address != self.phase_address:
                raise Trap('OT756 NOR command/data phase changed transaction address')
            phase = self.phase
            if phase != 'program' and value != 0xD0:
                raise Trap('OT756 NOR unlock/erase requires its owned D0 confirmation')
            self.phase = self.phase_address = None
            if phase == 'unlock':
                unit=self._unit(address)
                if unit is None or self.read_only:
                    self.status = 0x82
                else:
                    self.unlocked.add(unit[0])
                    self.status = 0x80
                self.mode, self.status_address = 'status', address
            else:
                # Every halfword is data here, including FF/40/70/D0.
                self._begin(phase, address, value if phase == 'program' else None)
            return
        if self.pending is not None:
            operation = self.pending
            if address != operation['address']:
                raise Trap('OT756 busy NOR command changed operation owner')
            if value == 0xB0 and operation['kind'] == 'erase' and not operation['suspended']:
                operation['suspended'] = True
                self.status, self.mode = 0xC0, 'status'
                return
            if value == 0xD0 and operation['suspended']:
                operation['suspended'] = False
                self.status, self.mode = 0, 'status'
                return
            if value == 0x70:
                self.mode = 'status'
                return
            if value == 0x50 and operation['kind'] == 'erase' and operation['suspended']:
                # Original FT17 suspend cleanup writes 50 after observing C0.
                # Clear-status cannot resume/finish the retained erase or turn
                # its suspend-ready indication into ordinary completion.
                self.status, self.mode = 0xC0, 'status'
                return
            if value == 0xFF:
                self.mode = 'array'
                return
            raise Trap(f'OT756 unsupported command {value:#x} during owned NOR operation')
        if value == 0xFF:
            self.mode = 'array'
        elif value == 0x70:
            self.mode, self.status_address = 'status', address
        elif value == 0x50:
            self.status = 0x80
            self.mode, self.status_address = 'status', address
        elif value in (0x60, 0x20, 0x40):
            unit=self._unit(address)
            alignment = 0x2000 if value == 0x60 else (unit[2] if unit else SECTOR_SIZE) if value == 0x20 else 2
            if address % alignment:
                raise Trap(f'OT756 NOR command {value:#x} requires recovered alignment {alignment:#x}')
            self.phase = {0x60: 'unlock', 0x20: 'erase', 0x40: 'program'}[value]
            self.phase_address = address
        elif ((value == 0xB0 and self.mode == 'status' or value == 0xD0 and self.mode == 'array')
              and self.status == 0x80 and address == self.status_address
              and (unit := self._unit(address)) is not None
              and address == unit[1] and unit[0] in self.unlocked):
            # FT17 can sample busy before an epoch completes the erase. Its
            # suspend and later resume only bracket explicit status polls.
            return
        else:
            raise Trap(f'OT756 unsupported NOR command {value:#x} at {address:#x}; chip ID/CFI unavailable')

    def _validate_commit_owner(self):
        """Reject a detached/foreign projection before publishing durable bytes."""
        owner, callback = self._commit_owner, self._commit_observer
        if owner is None and callback is None:
            return  # Standalone NorFlash has no backed execute ARRAY to update.
        from .flash_execute import FlashExecute
        if (type(owner) is not FlashExecute
                or getattr(owner, '_mapped_flash', None) is not self
                or getattr(getattr(owner, 'machine', None), 'flash', None) is not self
                or getattr(getattr(owner, 'machine', None), 'flash_execute', None) is not owner
                or getattr(callback, '__self__', None) is not owner
                or getattr(callback, '__func__', None) is not FlashExecute._committed):
            raise Trap('OT756 NOR committed ARRAY observer ownership changed')

    def advance(self, ticks):
        if type(ticks) is not int or ticks < 0:
            raise ValueError('OT756 NOR advance requires nonnegative integer ticks')
        if (self.pending is not None and not self.pending['suspended']
                and ticks >= self.pending['remaining']):
            self._validate_commit_owner()
        self.elapsed_ticks += ticks
        if self.pending is None or self.pending['suspended']:
            return
        operation = self.pending
        operation['remaining'] -= min(ticks, operation['remaining'])
        if operation['remaining']:
            return
        self._complete_operation(operation)

    def _complete_operation(self, operation):
        sector = (operation['address'] - BASE) // SECTOR_SIZE
        sector_start = sector * SECTOR_SIZE
        current = self.sectors.get(sector)
        if current is None:
            current = self._baseline[sector_start:sector_start + SECTOR_SIZE]
        if operation['kind'] == 'erase':
            _, start, size = self._unit(operation['address'])
            offset = start - BASE - sector_start
            replacement = b'\xFF' * size
        else:
            offset = (operation['address'] - BASE) % SECTOR_SIZE
            replacement = operation['value'].to_bytes(2, 'little')
        end = offset + len(replacement)
        if type(current) is bytes and current[offset:end] == replacement:
            # A no-op still commits durably, but retains the same cached encoding.
            data = current
        else:
            span = memoryview(current)
            data = b''.join((span[:offset], replacement, span[end:]))
        candidate = dict(self.sectors)
        if self._baseline.startswith(data, sector_start):
            candidate.pop(sector, None)
        else:
            candidate[sector] = data
        # Durable storage must succeed before publishing completed array bytes.
        self._persist(candidate)
        self.sectors = candidate
        self.pending = None
        self.completed_operations += 1
        self.status = 0x80
        if self._commit_observer is not None:
            self._commit_observer(self,operation['address'],size if operation['kind']=='erase' else 2)

    def reset(self):
        """Virtual reset aborts unfinished work; committed sectors survive."""
        self.mode, self.status, self.status_address = 'array', 0x80, None
        self.phase = self.phase_address = self.pending = None
        self.unlocked = set()

    def _document(self, sectors, *, compressed=None):
        # Only exact immutable committed sector objects can reuse encoded data.
        # The local next cache is adopted by _persist only after durable success.
        previous = self._compressed_sectors
        records = []
        for index, data in sorted(sectors.items()):
            eligible = self.valid_sector(index,data)
            cached = previous.get(index) if eligible and type(previous) is dict else None
            if (type(cached) is tuple and len(cached) == 3 and cached[0] is data
                    and type(cached[1]) is str and type(cached[2]) is bytes):
                _, encoded, serialised = cached
            else:
                encoded = base64.b64encode(zlib.compress(data, _DELTA_COMPRESSION_LEVEL)).decode('ascii')
                serialised = None
            record = dict(index=index, zlib=encoded)
            records.append(record)
            if eligible and compressed is not None:
                if serialised is None:
                    serialised = _compact_json(record)
                compressed[index] = (data, encoded, serialised)
        return dict(format='ot756.nor-deltas', version=2, policy=POLICY,
                    firmware_sha256=self.firmware_sha256, base=BASE,
                    sector_size=SECTOR_SIZE, sector_count=SECTOR_COUNT,
                    factory_slots=dict(base=FACTORY_START,size=FACTORY_SLOT_SIZE,count=FACTORY_SLOTS),
                    sectors=records)

    def _persist(self, sectors):
        if self.path is None:
            return
        if self.read_only:
            raise Trap('OT756 read-only NOR attempted a durable commit')
        parent = self.path.parent
        temporary = None
        compressed = {}
        try:
            options = dict(dir=parent, prefix=self.path.name + '.', suffix='.tmp', delete=False)
            try:
                stream = tempfile.NamedTemporaryFile('wb', **options)
            except FileNotFoundError:
                parent.mkdir(parents=True, exist_ok=True)
                stream = tempfile.NamedTemporaryFile('wb', **options)
            with stream:
                temporary = Path(stream.name)
                document = self._document(sectors, compressed=compressed)
                records = document['sectors']
                document['sectors'] = []
                # The header ends with the empty sectors array. Reuse the
                # exact compact JSON of unchanged immutable sector records.
                stream.write(_compact_json(document)[:-2])
                stream.write(b','.join(compressed[rec['index']][2] if rec['index'] in compressed
                                       else _compact_json(rec) for rec in records))
                stream.write(b']}')
                stream.flush()
                os.fsync(stream.fileno())
            replace_storage_file(temporary, self.path)
            temporary = None  # The successful replacement moved this path.
        except OSError as error:
            raise Trap(f'OT756 NOR durable commit failed: {error}') from error
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
        # A failed compression/write/flush/fsync/replace/cleanup keeps the
        # previous cache. Successful commits retain only current sectors.
        self._compressed_sectors = compressed

    def _read_file(self, path):
        if path.stat().st_size > 16 * 1024 * 1024:
            raise ValueError('OT756 NOR delta file exceeds its bounded container size')
        document = json.loads(path.read_text(encoding='utf-8'))
        template = self._document({})
        legacy=dict(template);legacy.pop('factory_slots');legacy.update(version=1,policy=PREVIOUS_POLICY)
        old=(type(document)is dict and set(document)==set(legacy)
             and all(document[k]==legacy[k] for k in legacy if k!='sectors'))
        identity=legacy if old else template
        if (not isinstance(document, dict) or (set(document) != set(template) and not old)
                or any(document.get(key) != identity[key] for key in identity if key != 'sectors')
                or type(document['version']) is not int
                or not isinstance(document['sectors'], list) or len(document['sectors']) > len(WRITABLE_SECTORS)):
            raise ValueError('Incompatible OT756 NOR delta identity or policy')
        if not old and any(type(value)is not int for value in document['factory_slots'].values()):
            raise ValueError('Invalid OT756 factory-slot geometry')
        sectors = {}
        for record in document['sectors']:
            if (not isinstance(record, dict) or set(record) != {'index', 'zlib'}
                    or type(record['index']) is not int or record['index'] not in (range(SECTOR_COUNT) if old else WRITABLE_SECTORS)
                    or record['index'] in sectors or not isinstance(record['zlib'], str)):
                raise ValueError('Invalid OT756 NOR delta sector')
            try:
                packed = base64.b64decode(record['zlib'], validate=True)
                decoder = zlib.decompressobj()
                data = decoder.decompress(packed, SECTOR_SIZE + 1)
                if len(data) != SECTOR_SIZE or not decoder.eof or decoder.unused_data or decoder.unconsumed_tail:
                    raise ValueError('Invalid OT756 NOR delta extent')
            except (ValueError, zlib.error) as error:
                raise ValueError('Invalid OT756 NOR delta compression') from error
            if not self.valid_sector(record['index'],data):raise ValueError('Invalid OT756 protected delta bytes')
            sectors[record['index']] = data
        return sectors

    def snapshot(self):
        return dict(policy=POLICY, firmware_sha256=self.firmware_sha256,
                    mode=self.mode, status=self.status, status_address=self.status_address,
                    phase=self.phase, phase_address=self.phase_address,
                    pending=None if self.pending is None else dict(self.pending),
                    unlocked=sorted(self.unlocked), sectors=dict(self.sectors),
                    elapsed_ticks=self.elapsed_ticks, completed_operations=self.completed_operations)

    def restore(self, state):
        """Restore transient work in memory without writing the durable delta file."""
        if (not isinstance(state, dict) or set(state) != set(self.snapshot())
                or state['policy'] != POLICY or state['firmware_sha256'] != self.firmware_sha256
                or state['mode'] not in ('array', 'status')
                or type(state['status']) is not int or not 0 <= state['status'] <= 0xFF
                or state['phase'] not in (None, 'unlock', 'erase', 'program')):
            raise ValueError('Incompatible OT756 NOR transient state')
        for key in ('elapsed_ticks', 'completed_operations'):
            if type(state[key]) is not int or state[key] < 0:
                raise ValueError('Invalid OT756 NOR clock/commit state')
        for key in ('status_address', 'phase_address'):
            if state[key] is not None:
                try:
                    self._extent(state[key], 2)
                except Trap as error:
                    raise ValueError('Invalid OT756 NOR transaction address') from error
        if ((state['phase'] is None) != (state['phase_address'] is None)
                or state['mode'] == 'status' and state['status_address'] is None):
            raise ValueError('OT756 NOR state lost transaction ownership')
        if state['phase'] is not None:
            unit=self._unit(state['phase_address'])
            alignment = 0x2000 if state['phase'] == 'unlock' else (unit[2] if unit else SECTOR_SIZE) if state['phase'] == 'erase' else 2
            if state['phase_address'] % alignment:
                raise ValueError('OT756 NOR state violates recovered command alignment')
        if (not isinstance(state['sectors'], dict)
                or any(not self.valid_sector(index,data)
                       for index, data in state['sectors'].items())
                or not isinstance(state['unlocked'], list)
                or any(type(index) is not int or index not in UNLOCK_UNITS for index in state['unlocked'])
                or len(set(state['unlocked'])) != len(state['unlocked'])):
            raise ValueError('Invalid OT756 NOR sector/lock state')
        pending = state['pending']
        if pending is not None:
            if (not isinstance(pending, dict) or set(pending) != {'kind', 'address', 'value', 'remaining', 'suspended'}
                    or pending['kind'] not in ('program', 'erase') or state['phase'] is not None
                    or type(pending['address']) is not int or pending['address'] % 2
                    or self._unit(pending['address']) is None
                    or type(pending['remaining']) is not int or not 0 <= pending['remaining'] <=
                        (PROGRAM_TICKS if pending['kind'] == 'program' else ERASE_TICKS)
                    or type(pending['suspended']) is not bool
                    or pending['suspended'] and pending['kind'] != 'erase'
                    or state['status_address'] != pending['address']
                    or state['status'] != (0xC0 if pending['suspended'] else 0)
                    or pending['kind'] == 'erase' and pending['address']!=self._unit(pending['address'])[1]
                    or self._unit(pending['address'])[0] not in state['unlocked']
                    or self.read_only):
                raise ValueError('Invalid OT756 pending NOR operation')
            value = pending['value']
            if ((pending['kind'] == 'erase' and value is not None)
                    or pending['kind'] == 'program' and (type(value) is not int or not 0 <= value <= 0xFFFF)):
                raise ValueError('Invalid OT756 pending NOR program value')
            if pending['kind'] == 'program':
                sector = (pending['address'] - BASE) // SECTOR_SIZE
                offset = (pending['address'] - BASE) % SECTOR_SIZE
                data = state['sectors'].get(sector, self._baseline[sector * SECTOR_SIZE:(sector + 1) * SECTOR_SIZE])
                if value & int.from_bytes(data[offset:offset + 2], 'little') != value:
                    raise ValueError('OT756 pending NOR program would set erased bits without erase')
        # No mutation occurs until all identity, extent, ownership and phase checks pass.
        for key in ('mode', 'status', 'status_address', 'phase', 'phase_address',
                    'elapsed_ticks', 'completed_operations'):
            setattr(self, key, state[key])
        self.pending = None if pending is None else dict(pending)
        self.sectors = dict(state['sectors'])
        self.unlocked = set(state['unlocked'])
        self._compressed_sectors = {}  # Rebuild lazily from restored bytes.
