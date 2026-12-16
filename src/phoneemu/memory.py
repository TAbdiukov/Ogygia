"""Vendor-neutral, bounded 32-bit memory maps for the Unicorn backend.

RAM is unified storage: instructions are ordinary guest bytes, never host copies
of a firmware scatter table. No data/instruction cache, MMU or timing model is
simulated. Cache policies we cannot implement are rejected explicitly.
"""
from dataclasses import dataclass
import ctypes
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
        self.host_write_generation = 0
        self.regions = []
        self.descriptors = []
        self._shared = {}
        self._shared_read_pages = {}
        self._byte_proofs = {}
        self._compare_bytes = getattr(getattr(getattr(cpu, 'native_hooks', None), 'library', None),
                                      'phoneemu_memory_first_mismatch', None)
        self._region_hooks = {}
        self._alias_dirty = []
        self._alias_flush_hook = None
        self._alias_flush_gate = None
        # A caller can retain the CPU after dropping its AddressSpace. Keep
        # externally mapped storage alive for at least the backend lifetime.
        if not hasattr(self.uc, '_phoneemu_memory_backings'):
            self.uc._phoneemu_memory_backings = []

    def check_extent(self, base, size):
        # Shared validation also applies to device windows.
        MemoryRegion(base, size)
        extent = rounded(size)
        if any(base < start + length and start < base + extent
               for start, length, name in self.regions):
            raise Trap(f'Mapping collision {base:#x}')
        return extent

    def map(self, region):
        return self._map_region(region)

    def map_shared(self, region):
        """Map storage which may subsequently be exposed by map_alias().

        This is opt-in: existing ordinary RAM maps retain their backend-owned
        storage and hooks. Host and guest accesses to aliases share bytes,
        including writes through mappings with different permissions.
        """
        extent = rounded(region.size)
        allocation = ctypes.create_string_buffer(extent + PAGE_SIZE - 1)
        pointer = (ctypes.addressof(allocation) + PAGE_SIZE - 1) & ~(PAGE_SIZE - 1)
        result = self._map_region(region, pointer=pointer)
        self.uc._phoneemu_memory_backings.append(allocation)
        self._shared[region.base] = (region, allocation, pointer, 0, None)
        self._index_shared_reads(region, pointer)
        return result

    def map_alias(self, region, source_address):
        """Map an existing shared region's bytes without copying them.

        Source and destination must be page aligned and the alias must fit in
        one confirmed source region. Partial-page aliases keep normal bounds
        guards. An alias cannot initialize/fill its backing storage.
        """
        if type(source_address) is not int or source_address % PAGE_SIZE:
            raise ValueError('Alias source must be a page-aligned guest address')
        if region.fill is not None:
            raise ValueError('Alias mappings cannot fill shared storage')
        match = next((entry for entry in self._shared.values()
                      if entry[0].base <= source_address and
                      source_address + region.size <= entry[0].base + entry[0].size), None)
        if match is None:
            raise ValueError('Alias source must fit within a shared memory region')
        source, allocation, pointer, offset, _ = match
        offset += source_address - source.base
        result = self._map_region(region, pointer=pointer + source_address - source.base)
        self._shared[region.base] = (region, allocation,
            pointer + source_address - source.base, offset, source_address)
        self._index_shared_reads(region, pointer + source_address - source.base)
        self._refresh_alias_hooks()
        self.trace('cpu', 'alias_mapping', base=region.base, source=source_address,
                   size=region.size, permissions=region.permissions)
        return result

    def _index_shared_reads(self, region, pointer):
        # mem_map_ptr gives Unicorn this exact allocation. Reading it on the
        # emulation thread observes live bytes, including guest/alias stores;
        # this is not a decoded-value or code-validation cache. Only complete
        # confirmed spans qualify. Device windows retain their callback path.
        span = (region.base, region.base + region.size, pointer)
        for page in range(region.base // PAGE_SIZE,
                          (region.base + region.size - 1) // PAGE_SIZE + 1):
            self._shared_read_pages[page] = span

    def _map_region(self, region, *, pointer=None):
        from unicorn import UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, UC_HOOK_CODE, UC_MEM_FETCH
        extent = self.check_extent(region.base, region.size)
        if extent != region.size and self.padding_handler is None:
            raise ValueError('Unaligned region size requires a padding access handler')
        if pointer is None:
            self.uc.mem_map(region.base, extent, permissions(region.permissions))
        else:
            self.uc.mem_map_ptr(region.base, extent, permissions(region.permissions), pointer)
        self._byte_proofs.clear()
        self.regions.append((region.base, extent, region.name))
        self.descriptors.append(region)
        hooks = self._region_hooks[region.base] = []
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
            hooks.append(self.uc.hook_add(UC_HOOK_MEM_READ | UC_HOOK_MEM_WRITE, access,
                             begin=tail, end=region.base + extent - 1))
            if region.executable:
                hooks.append(self.uc.hook_add(UC_HOOK_CODE, fetch,
                             begin=tail, end=region.base + extent - 1))
        if region.fill is not None:
            self.uc.mem_write(region.base, bytes([region.fill]) * extent)
        self.trace('cpu', 'mapping', base=region.base, confirmed_size=region.size,
                   mapped_size=extent, kind=region.name, permissions=permissions(region.permissions))
        return region

    def _refresh_alias_hooks(self):
        from unicorn import UC_HOOK_MEM_WRITE
        for handle in getattr(self, '_alias_hooks', []):
            self.uc.hook_del(handle)
        self._alias_hooks = []
        for region, allocation, pointer, offset, source in self._shared.values():
            peers = [entry for entry in self._shared.values()
                     if entry[1] is allocation and entry[0].base != region.base
                     and entry[0].executable]
            if 'w' not in region.permissions or not peers:
                continue
            if self._alias_flush_hook is None:
                # This must exist before a block is translated; a code hook
                # installed inside its store callback can miss the successor.
                self._alias_flush_gate = self.cpu.native_hooks.pending_code_hook(self.uc, self._flush_alias_code)
                self._alias_flush_hook = self._alias_flush_gate.hook
            def written(uc, access, address, width, value, data,
                        mapped=region, start=offset, targets=peers):
                physical_start = start + address - mapped.base
                physical_end = physical_start + width
                for peer, _, _, peer_offset, _ in targets:
                    begin = max(physical_start, peer_offset)
                    end = min(physical_end, peer_offset + peer.size)
                    if begin < end:
                        self._alias_dirty.append((peer.base + begin - peer_offset,
                                                  peer.base + end - peer_offset))
                        self._alias_flush_gate.arm()
            self._alias_hooks.append(self.uc.hook_add(UC_HOOK_MEM_WRITE, written,
                begin=region.base, end=region.base + region.size - 1))

    def _flush_alias_code(self, uc, address, width, data):
        self._alias_flush_gate.disarm()
        pending, self._alias_dirty = self._alias_dirty, []
        for begin, end in pending:
            self.uc.ctl_remove_cache(begin, end)

    def unmap(self, base):
        """Remove one complete RAM/alias mapping while execution is stopped.

        Board remap controllers own when this occurs and what replaces it. No
        bytes are copied, including when an initial ROM alias becomes RAM.
        Device mappings are intentionally excluded from this operation.
        """
        region = next((item for item in self.descriptors if item.base == base), None)
        if region is None:
            raise ValueError('Unmap requires the base of a complete RAM/alias region')
        self._byte_proofs.clear()
        self.uc.mem_unmap(base, rounded(region.size))
        for handle in self._region_hooks.pop(base, []):
            self.uc.hook_del(handle)
        self.descriptors.remove(region)
        self.regions[:] = [item for item in self.regions if item[0] != base]
        self._shared.pop(base, None)
        for page in range(base // PAGE_SIZE, (base + region.size - 1) // PAGE_SIZE + 1):
            self._shared_read_pages.pop(page, None)
        self._refresh_alias_hooks()
        return region

    def map_device(self, base, size, name, read, write, *, mapper=None):
        extent = self.check_extent(base, size)
        if extent != size:
            raise ValueError('Device extents must be page aligned; model padding explicitly')
        handle = (mapper(self.uc, base, extent, read, write) if mapper is not None
                  else self.uc.mmio_map(base, extent, read, None, write, None))
        self.regions.append((base, extent, name))
        return handle

    def read(self, address, size):
        if type(address) is int and type(size) is int and size >= 0:
            span = self._shared_read_pages.get(address // PAGE_SIZE)
            if span is not None and span[0] <= address and address + size <= span[1]:
                return ctypes.string_at(span[2] + address - span[0], size)
        return bytes(self.uc.mem_read(address, size))

    def peek_c_string(self, address, limit):
        """Read a diagnostic string fully contained in one readable RAM or ROM region."""
        if type(address) is not int or address <= 0 or type(limit) is not int or limit <= 0:
            return None
        for region in self.descriptors:
            end = region.base + region.size
            if 'r' in region.permissions and region.base <= address < end:
                data = self.read(address, min(limit, end - address))
                text, terminator, _ = data.partition(b'\0')
                return text if terminator else None
        return None

    def first_mismatch(self, proofs):
        """Compare complete live bytes, optionally batching shared spans in C.

        Only pointers/expected bytes are retained, never successful results.
        Map changes retire every pointer proof before its allocation can change.
        Nonshared, crossing and MMIO spans retain ordinary read callbacks.
        """
        proofs = tuple(proofs)
        native = self._compare_bytes
        eligible = (native is not None and 0 < len(proofs) <= 1024
                    and getattr(self.read, '__func__', None) is AddressSpace.read)
        retained = self._byte_proofs.get(id(proofs)) if eligible else None
        entries = retained[1] if retained is not None and retained[0] is proofs else None
        if entries is None:
            if any(type(row) is not tuple or len(row) != 2 for row in proofs):
                raise ValueError('Byte proofs require immutable address/byte pairs')
            if any(type(address) is not int or address < 0 or type(expected) is not bytes
                    or not expected or address+len(expected) > ADDRESS_LIMIT
                    for address, expected in proofs):
                raise ValueError('Byte proofs require nonempty bytes at bounded guest addresses')
        if eligible:
            if entries is None:
                from .native_hooks import MemoryByteProof
                rows = []
                for address, expected in proofs:
                    span = self._shared_read_pages.get(address // PAGE_SIZE)
                    if span is None or not span[0] <= address < address+len(expected) <= span[1]:
                        break
                    rows.append(MemoryByteProof(span[2]+address-span[0],
                        ctypes.cast(ctypes.c_char_p(expected), ctypes.c_void_p), len(expected)))
                else:
                    entries = (MemoryByteProof * len(rows))(*rows)
                    if len(self._byte_proofs) == 16:
                        self._byte_proofs.clear()
                    # Retain this exact immutable proof tuple and byte storage.
                    # Its geometry is reusable; its comparison result never is.
                    self._byte_proofs[id(proofs)] = (proofs, entries)
            if entries is not None:
                unequal = native(entries, len(entries))
                if unequal > len(proofs):
                    raise RuntimeError('Native byte proof rejected its bounded address-space spans')
                return proofs[unequal-1][0] if unequal else None
        for address, expected in proofs:
            if self.read(address, len(expected)) != expected:
                return address
        return None

    def write(self, address, data):
        self.uc.mem_write(address, bytes(data))
        self.host_write_generation += 1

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
        for region, allocation, pointer, offset, source in self._shared.values():
            begin = max(address, region.base)
            end = min(address + len(data), region.base + region.size)
            if begin >= end:
                continue
            physical_begin = offset + begin - region.base
            physical_end = offset + end - region.base
            for peer, backing, _, peer_offset, _ in self._shared.values():
                if backing is not allocation or not peer.executable:
                    continue
                start = max(physical_begin, peer_offset)
                stop = min(physical_end, peer_offset + peer.size)
                if start < stop:
                    self.uc.ctl_remove_cache(peer.base + start - peer_offset,
                                            peer.base + stop - peer_offset)

    def snapshot(self):
        return dict(address_bits=32, cache_model='none; unified storage',
                    regions=[dict(region.snapshot(), **(
                        {'shared_storage': True, 'alias_source': self._shared[region.base][4]}
                        if region.base in self._shared else {})) for region in self.descriptors])
