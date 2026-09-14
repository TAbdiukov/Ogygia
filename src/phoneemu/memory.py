"""Vendor-neutral, bounded 32-bit memory maps for the Unicorn backend.

RAM is unified storage: instructions are ordinary guest bytes, never host copies
of a firmware scatter table. No data/instruction cache, MMU or timing model is
simulated. Cache policies we cannot implement are rejected explicitly.
"""
from dataclasses import dataclass
from unicorn import UC_PROT_READ, UC_PROT_WRITE, UC_PROT_EXEC, UC_PROT_ALL
from .errors import Trap

PAGE_SIZE = 4096
ADDRESS_LIMIT = 1 << 32
# ARMv4T/v5TEJ accesses are at most eight bytes; multi-register transfers
# issue separate words. ARM and Thumb instructions are at most four bytes.
MAX_ACCESS_BYTES = 8


def rounded(size):
    return (size + PAGE_SIZE - 1) & ~(PAGE_SIZE - 1)


def permissions(value):
    if not isinstance(value, str) or not value or any(c not in 'rwx' for c in value):
        raise ValueError('Memory permissions must use r, w, x')
    return sum(bit for letter, bit in [('r', UC_PROT_READ), ('w', UC_PROT_WRITE),
                                      ('x', UC_PROT_EXEC)] if letter in value)


@dataclass(frozen=True)
class MemoryRegion:
    base: int
    size: int
    name: str = 'RAM'
    permissions: str = 'rw'
    fill: int | None = None
    cache_policy: str = 'unified'

    def __post_init__(self):
        if (type(self.base) is not int or self.base < 0 or self.base % PAGE_SIZE
                or type(self.size) is not int or self.size <= 0
                or self.base + rounded(self.size) > ADDRESS_LIMIT):
            raise ValueError('Memory regions need a page-aligned base and positive 32-bit extent')
        permissions(self.permissions)
        if self.fill is not None and (type(self.fill) is not int or not 0 <= self.fill <= 255):
            raise ValueError('Memory fill must be a byte or None')
        if self.cache_policy != 'unified':
            raise ValueError('Only unified memory is implemented; hardware caches are not emulated')

    @property
    def executable(self):
        return 'x' in self.permissions

    def snapshot(self):
        return dict(base=self.base, size=self.size, mapped_size=rounded(self.size),
                    name=self.name, permissions=self.permissions, fill=self.fill,
                    executable=self.executable, cache_policy=self.cache_policy)


class AddressSpace:
    def __init__(self, cpu, trace, *, padding_handler=None):
        self.cpu, self.uc, self.trace = cpu, cpu.uc, trace
        self.padding_handler = padding_handler
        self.regions = []
        self.descriptors = []

    def check_extent(self, base, size):
        # Shared validation also applies to device windows.
        MemoryRegion(base, size)
        extent = rounded(size)
        if any(base < start + length and start < base + extent
               for start, length, name in self.regions):
            raise Trap(f'Mapping collision {base:#x}')
        return extent

    def map(self, region):
        from unicorn import UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, UC_HOOK_CODE, UC_MEM_FETCH
        extent = self.check_extent(region.base, region.size)
        if extent != region.size and self.padding_handler is None:
            raise ValueError('Unaligned region size requires a padding access handler')
        self.uc.mem_map(region.base, extent, permissions(region.permissions))
        self.regions.append((region.base, extent, region.name))
        self.descriptors.append(region)
        if extent != region.size:
            end = region.base + region.size
            # Include accesses starting in the preceding page that cross end.
            tail = max(region.base, end - (MAX_ACCESS_BYTES - 1))
            def access(uc, kind, address, width, value, data):
                if address + width > end:
                    self.padding_handler(uc, kind, address, width, value, data)
            def fetch(uc, address, width, data):
                if address + width > end:
                    self.padding_handler(uc, UC_MEM_FETCH, address, width, 0, data)
            self.uc.hook_add(UC_HOOK_MEM_READ | UC_HOOK_MEM_WRITE, access,
                             begin=tail, end=region.base + extent - 1)
            if region.executable:
                self.uc.hook_add(UC_HOOK_CODE, fetch, begin=tail, end=region.base + extent - 1)
        if region.fill is not None:
            self.uc.mem_write(region.base, bytes([region.fill]) * extent)
        self.trace('cpu', 'mapping', base=region.base, confirmed_size=region.size,
                   mapped_size=extent, kind=region.name, permissions=permissions(region.permissions))
        return region

    def map_device(self, base, size, name, read, write):
        extent = self.check_extent(base, size)
        if extent != size:
            raise ValueError('Device extents must be page aligned; model padding explicitly')
        self.uc.mmio_map(base, extent, read, None, write, None)
        self.regions.append((base, extent, name))

    def read(self, address, size):
        return bytes(self.uc.mem_read(address, size))

    def write(self, address, data):
        self.uc.mem_write(address, bytes(data))

    def write_code(self, address, data):
        """Host debugger/code installation, with translated-code invalidation.

        Ordinary firmware RAM copies still execute original guest stores. This
        explicit host operation is separate from a simulated hardware cache.
        """
        data = bytes(data)
        if not data:
            return
        self.write(address, data)
        self.uc.ctl_remove_cache(address, address + len(data))

    def snapshot(self):
        return dict(address_bits=32, cache_model='none; unified storage',
                    regions=[region.snapshot() for region in self.descriptors])
