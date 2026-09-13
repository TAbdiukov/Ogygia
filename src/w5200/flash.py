"""Evidence-based AMD-style NOR and persistent W5200 user-data storage.

CONFIRMED supplied-image cycles: AA@base+AAA, 55@base+555, A0/program;
AA,55,80,AA,55,30/sector erase. Original instructions use STRH, including
an odd second unlock address. Sector size and bounded busy latency below
are configurable emulator policies, not confirmed historical geometry.
"""
from pathlib import Path
import os
import tempfile


class NorFlash:
    def __init__(self, image_base, image, nvram_base, size, path=None,
                 fresh=False, read_only=False, trace=None, *,
                 sector_size=0x10000, busy_reads=1):
        if size <= 0 or sector_size <= 0 or sector_size & (sector_size - 1):
            raise ValueError('NOR size must be positive and sector size a power of two')
        if busy_reads < 0:
            raise ValueError('NOR busy_reads must be nonnegative')
        if min(image_base, nvram_base) < 0 or max(image_base + len(image), nvram_base + size) > 1 << 32:
            raise ValueError('NOR address range is outside the 32-bit bus')
        self.image_base = image_base
        self.image = bytes(image)
        self.nvram_base = nvram_base
        self.size = size
        self.sector_size = sector_size
        self.busy_reads = busy_reads
        self.path = Path(path) if path else None
        self.read_only = read_only
        self.trace = trace
        self.data = bytearray([0xff]) * size
        if self.path and self.path.exists() and not fresh:
            initial = self.path.read_bytes()
            if len(initial) != size:
                raise ValueError(f'NVRAM file has {len(initial)} bytes; expected {size}')
            self.data[:] = initial
        self.dirty = bool(fresh or (self.path and not self.path.exists()))
        self.state = 'ARRAY'
        self.pending = None
        self.last_change = None
        self._log('initialize', base=nvram_base, size=size, sector_size=sector_size,
                  read_only=read_only, busy_reads=busy_reads,
                  geometry_confidence='UNKNOWN', geometry_policy='configurable sector size')

    def _log(self, event, **fields):
        if self.trace:
            self.trace('flash', event, **fields)

    @staticmethod
    def _width(size):
        if size not in (1, 2, 4):
            raise ValueError(f'Unsupported NOR access width: {size} bytes')

    def _nvram(self, address, size):
        return self.nvram_base <= address and address + size <= self.nvram_base + self.size

    def _array(self, address, size):
        if self._nvram(address, size):
            offset = address - self.nvram_base
            return int.from_bytes(self.data[offset:offset + size], 'little')
        if self.image_base <= address and address + size <= self.image_base + len(self.image):
            offset = address - self.image_base
            return int.from_bytes(self.image[offset:offset + size], 'little')
        raise ValueError(f'Unmapped NOR access at 0x{address:08x} width {size}')

    def read(self, address, size):
        self._width(size)
        value = self._array(address, size)
        pending = self.pending
        if pending and pending['address'] <= address < pending['end']:
            if pending['error'] or pending['reads'] > 0:
                # During polling DQ7 is the complement of requested data;
                # DQ5 is clear while busy, set on write-protect/program failure.
                expected = (pending['expected'] >> (8 * ((address - pending['address']) % pending['width']))) & 0xff
                value = (value & ~0xa0) | ((expected ^ 0x80) & 0x80)
                if pending['error']:
                    value |= 0x20
                else:
                    pending['reads'] -= 1
                self._log('poll', address=address, width=size, value=value,
                          error=pending['error'], reads_remaining=pending['reads'])
                return value
            self.pending = None
            self._log('complete', operation=pending['operation'], address=pending['address'])
        return value

    def _pending(self, operation, address, size, expected, error=None):
        self.pending = dict(operation=operation, address=address, end=address + size,
                            expected=expected, width=min(size, 4), reads=self.busy_reads,
                            error=error)
        self.state = 'ARRAY'
        self._log(operation, address=address, size=size, error=error)

    def _program(self, address, size, value):
        if not self._nvram(address, size):
            self._pending('program', address, size, value, 'executable_or_unmapped_write_protected')
            return
        if self.read_only:
            self._pending('program', address, size, value, 'nvram_write_protected')
            return
        offset = address - self.nvram_base
        requested = value.to_bytes(size, 'little')
        before = self.data[offset:offset + size]
        actual = bytes(old & new for old, new in zip(before, requested))
        self.data[offset:offset + size] = actual
        self.dirty |= actual != before
        self.last_change = (address, actual)
        error = 'attempted_zero_to_one' if actual != requested else None
        self._pending('program', address, size, value, error)

    def _erase(self, address):
        if not self._nvram(address, 1) or self.read_only:
            self._pending('erase', address, 1, 0xff, 'write_protected')
            return
        offset = ((address - self.nvram_base) // self.sector_size) * self.sector_size
        length = min(self.sector_size, self.size - offset)
        erased = bytes([0xff]) * length
        self.dirty |= self.data[offset:offset + length] != erased
        self.data[offset:offset + length] = erased
        self.last_change = (self.nvram_base + offset, erased)
        self._pending('erase', self.nvram_base + offset, length, 0xffffffff)

    def write(self, address, size, value):
        self._width(size)
        if not 0 <= value < 1 << (8 * size):
            raise ValueError('NOR write value does not fit access width')
        self.last_change = None
        command = value & 0xff
        unlock1, unlock2 = self.image_base + 0xaaa, self.image_base + 0x555
        self._log('write', address=address, width=size, value=value, state=self.state)
        # In program mode all bit patterns are data, including 0xF0.
        if self.state == 'PROGRAM':
            self._program(address, size, value)
            return
        if command == 0xf0:
            self.state, self.pending = 'ARRAY', None
            self._log('reset', address=address)
            return
        transition = {
            ('ARRAY', unlock1, 0xaa): 'UNLOCK1',
            ('UNLOCK1', unlock2, 0x55): 'UNLOCK2',
            ('UNLOCK2', unlock1, 0xa0): 'PROGRAM',
            ('UNLOCK2', unlock1, 0x80): 'ERASE_UNLOCK1',
            ('ERASE_UNLOCK1', unlock1, 0xaa): 'ERASE_UNLOCK2',
            ('ERASE_UNLOCK2', unlock2, 0x55): 'ERASE_CONFIRM',
        }.get((self.state, address, command))
        if transition:
            self.state = transition
            self.pending = None
            return
        if self.state == 'ERASE_CONFIRM' and command == 0x30:
            self._erase(address)
            return
        self._log('ignored_write', address=address, width=size, value=value,
                  reason='not_an_evidence_supported_command_sequence', state=self.state)
        # A new AA starts a new sequence after a malformed sequence.
        self.state = 'UNLOCK1' if address == unlock1 and command == 0xaa else 'ARRAY'

    def save(self):
        """Atomically replace persistent user data; never writes firmware bytes."""
        if self.path is None or self.read_only or not self.dirty:
            return False
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(mode='wb', dir=self.path.parent,
                                             prefix=self.path.name + '.', suffix='.tmp',
                                             delete=False) as stream:
                temporary = Path(stream.name)
                stream.write(self.data)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, self.path)
            self.dirty = False
            self._log('saved', path=str(self.path), size=self.size)
            return True
        finally:
            if temporary is not None and temporary.exists():
                temporary.unlink()