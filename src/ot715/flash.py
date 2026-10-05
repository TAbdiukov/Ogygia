"""Configurable OT-715 NOR command device with persistent byte deltas.

Original Thumb code confirms 16-bit commands at target-page+AAA/+554,
program/erase transactions, DQ7/DQ5 erase polls and DQ6/DQ5 program polls.
Chip identity, full address decode and erase geometry remain model parameters.
There is deliberately no default chip ID or automatically writable ROM map.
"""
from bisect import bisect_right
from dataclasses import dataclass
from hashlib import sha256
import json
import os
from pathlib import Path
import tempfile

from phoneemu.errors import Trap


@dataclass
class _Operation:
    kind: str
    address: int
    end: int
    expected: int
    ready_at: int
    reads_remaining: int | None
    staged: bytes | None
    error: str | None = None
    finished: bool = False
    toggle: bool = False


class NorFlash:
    """One independently configured NOR window; all addresses are absolute.

    ``writable_ranges`` contains (start, exclusive_end) pairs and defaults empty.
    Omitted sector geometry stays unknown and blocks erase. Block unlock needs
    geometry only when an existing lock can change; an empty lock set stays empty.
    With no supplied initial image the array starts erased; an image never grants it
    executable-memory or bus-alias behavior. The machine owns those bindings.
    ``sector_regions`` optionally supplies (start, exclusive_end, sector_size)
    for only the established regions; unlisted extents remain unknown. Full
    ``sector_size``/``sector_sizes`` geometry is an alternative, not an overlay.
    ``advance`` completes an operation at its device-time deadline. Standalone
    callers can additionally select bounded status-poll completion with a
    positive ``busy_reads``; the OT deadline experiment uses ``None`` so reads
    cannot spend device time or complete an operation. Until completion array bytes and
    persistence stay unchanged. DQ5 failures are sticky until reset.
    """
    FILE_FORMAT = "ot715-nor-delta-v1"

    def __init__(self, base, size, *, sector_size=None, sector_sizes=None, sector_regions=None,
                 initial=None, path=None, fresh=False, read_only=False,
                 writable_ranges=None, locked_sectors=(),
                 manufacturer_id=None, device_id=None, query_words=None,
                 busy_ticks=2, busy_reads=4, trace=None, context=None, on_change=None):
        if (type(base) is not int or base < 0 or base % 0x1000 or
                type(size) is not int or size <= 0 or base + size > 1 << 32):
            raise ValueError("NOR requires a page-aligned base and bounded positive size")
        if sum(value is not None for value in (sector_size, sector_sizes, sector_regions)) > 1:
            raise ValueError("Specify only one of sector_size, sector_sizes or sector_regions")
        if sector_size is not None:
            if type(sector_size) is not int or sector_size <= 0 or size % sector_size:
                raise ValueError("Uniform sector_size must divide the NOR size")
            sector_sizes = (sector_size,) * (size // sector_size)
        sizes = None if sector_sizes is None else tuple(sector_sizes)
        if sizes is not None and (not sizes or
                any(type(n) is not int or n < 0x1000 or n & (n - 1) for n in sizes)
                or sum(sizes) != size):
            raise ValueError("Sector sizes must be powers of two >= 4096 covering the NOR exactly")
        regions = None if sector_regions is None else tuple(tuple(region) for region in sector_regions)
        previous_end = base
        for region in regions or ():
            if len(region) != 3:
                raise ValueError("Sector regions require (start, exclusive_end, sector_size)")
            start, end, stride = region
            if (any(type(n) is not int for n in region) or stride < 0x1000 or stride & (stride - 1)
                    or not base <= start < end <= base + size or start < previous_end
                    or (start - base) % stride or (end - start) % stride):
                raise ValueError("Sector regions must be ordered, disjoint, aligned extents within NOR")
            previous_end = end
        if type(busy_ticks) is not int or busy_ticks <= 0:
            raise ValueError("busy_ticks must be positive; completion cannot be unconditional")
        if busy_reads is not None and (type(busy_reads) is not int or busy_reads <= 0):
            raise ValueError("busy_reads must be positive or None for device-time-only completion")
        for name, value in (("manufacturer_id", manufacturer_id), ("device_id", device_id)):
            if value is not None and (type(value) is not int or not 0 <= value <= 0xffff):
                raise ValueError(f"{name} must be a halfword or None")
        self.base, self.size = base, size
        self.sector_sizes = sizes
        self.sector_regions = regions
        self._sector_bounds = []
        start = base
        for n in sizes or ():
            self._sector_bounds.append((start, start + n))
            start += n
        for start, end, stride in regions or ():
            self._sector_bounds.extend((address, address + stride) for address in range(start, end, stride))
        self._sector_starts = [start for start, _ in self._sector_bounds]
        ranges = () if writable_ranges is None else tuple(writable_ranges)
        self.writable_ranges = tuple(sorted(ranges))
        previous_end = base
        for start, end in self.writable_ranges:
            if (type(start) is not int or type(end) is not int or start % 2 or end % 2 or
                    start < previous_end or not base <= start < end <= base + size):
                raise ValueError("Writable ranges must be disjoint aligned extents within NOR")
            previous_end = end
        merged = []
        for start, end in self.writable_ranges:
            if merged and merged[-1][1] == start:
                merged[-1] = (merged[-1][0], end)
            else:
                merged.append((start, end))
        self.writable_ranges = tuple(merged)
        self.locked_sectors = set(locked_sectors)
        if any(type(n) is not int or not 0 <= n < len(self._sector_bounds) for n in self.locked_sectors):
            raise ValueError("Locked sector index is outside the configured geometry")
        baseline = bytes([0xff]) * size if initial is None else bytes(initial)
        if len(baseline) != size:
            raise ValueError("Initial NOR bytes must exactly match the configured size")
        self._baseline = baseline
        self._baseline_hash = sha256(baseline).hexdigest()
        self.data = bytearray(baseline)
        self.path = Path(path) if path is not None else None
        self.read_only = bool(read_only)
        self.manufacturer_id, self.device_id = manufacturer_id, device_id
        self.query_words = dict(query_words or {})
        if any(type(k) is not int or not 0 <= k < size or k % 2 or
               type(v) is not int or not 0 <= v <= 0xffff for k, v in self.query_words.items()):
            raise ValueError("Query words require aligned byte offsets and halfword values")
        self.busy_ticks, self.busy_reads = busy_ticks, busy_reads
        self.trace = trace or (lambda *args, **kwargs: None)
        self.context = context or (lambda: {})
        self.on_change = on_change
        self.on_bus_change = None
        self.time = 0
        self.state = "ARRAY"
        self.pending = None
        self.last_change = None
        self.completed = 0
        self.failed = 0
        self.command_page = None
        self.dirty = bool(fresh or (self.path and not self.path.exists()))
        if self.path and self.path.exists() and not fresh:
            self._load()
        self._log("initialize", base=base, size=size, sector_sizes=None if sizes is None else list(sizes),
                  sector_regions=self._region_state(),
                  writable_ranges=self.writable_ranges, read_only=self.read_only,
                  geometry_confidence="UNKNOWN; explicitly configured",
                  identity_confidence="UNKNOWN; explicit IDs required for identification")

    @property
    def state(self):
        return self._state

    @state.setter
    def state(self, value):
        self._state = value
        if self.on_bus_change is not None:
            self.on_bus_change()

    @property
    def pending(self):
        return self._operation

    @pending.setter
    def pending(self, value):
        self._operation = value
        if self.on_bus_change is not None:
            self.on_bus_change()

    def _log(self, event, **fields):
        # The machine context uses state/mode for ARM/Thumb and CPSR mode.
        if "state" in fields:
            fields["flash_state"] = fields.pop("state")
        if "mode" in fields:
            fields["flash_mode"] = fields.pop("mode")
        self.trace("flash", event, **(dict(self.context()) | fields))

    def _extent(self, address, width):
        if (type(address) is not int or type(width) is not int or width not in (1, 2, 4)
                or not self.base <= address < address + width <= self.base + self.size):
            raise Trap(f"Out-of-range/unsupported OT715 NOR access: {address:#x}, width={width}")
        return address - self.base

    def _known_sector(self, address):
        self._extent(address, 1)
        index = bisect_right(self._sector_starts, address) - 1
        if index >= 0:
            start, end = self._sector_bounds[index]
            if address < end:
                return index, start, end
        return None

    def _sector(self, address):
        sector = self._known_sector(address)
        if sector is None:
            raise Trap(f"OT715 NOR sector geometry is unknown at {address:#010x}; "
                       "configure it before erase/block unlock")
        return sector

    def _region_state(self):
        return None if self.sector_regions is None else [list(region) for region in self.sector_regions]

    def _writable(self, start, end):
        return any(a <= start and end <= b for a, b in self.writable_ranges)

    def array_read(self, address, width):
        """Read the committed array as a little-endian integer without status."""
        offset = self._extent(address, width)
        return int.from_bytes(self.data[offset:offset + width], "little")

    def read(self, address, width):
        self._extent(address, width)
        if self.state in ("AUTOSELECT", "QUERY"):
            return self._identification_read(address, width)
        self._finish_if_due()
        operation = self.pending
        overlap = operation and address < operation.end and operation.address < address + width
        if overlap:
            if not operation.finished and operation.reads_remaining == 0:
                self._complete()
                operation = self.pending
            if operation is not None:
                raw = bytearray(self.data[address - self.base:address - self.base + width])
                operation.toggle = not operation.toggle
                for n in range(width):
                    bus_address = address + n
                    if operation.address <= bus_address < operation.end and bus_address % 2 == 0:
                        # DQ7 complements requested data; DQ6 toggles while the
                        # transaction runs or remains in sticky failure status.
                        raw[n] = (raw[n] & ~0xe0) | ((operation.expected ^ 0x80) & 0x80)
                        if operation.toggle:
                            raw[n] |= 0x40
                        if operation.finished and operation.error:
                            raw[n] |= 0x20
                if operation.reads_remaining:
                    operation.reads_remaining -= 1
                value = int.from_bytes(raw, "little")
                self._log("poll", address=address, width=width, value=value,
                          remaining=operation.reads_remaining, error=operation.error,
                          complete=operation.finished)
                return value
        return self.array_read(address, width)

    def _identification_read(self, address, width):
        if width != 2 or address % 2:
            raise Trap("OT715 NOR identification supports observed aligned halfword reads only")
        offset = address - self.base
        if self.state == "AUTOSELECT":
            value = {0: self.manufacturer_id, 2: self.device_id}.get(offset)
        else:
            value = self.query_words.get(offset)
        if value is None:
            raise Trap(f"OT715 NOR {self.state} word at {address:#010x} is not established/configured")
        self._log("identification", address=address, width=width, value=value, mode=self.state)
        return value

    def advance(self, ticks=1):
        if type(ticks) is not int or ticks < 0:
            raise ValueError("NOR time advancement must be a nonnegative integer")
        self.time += ticks
        self._finish_if_due()

    def _finish_if_due(self):
        if self.pending and not self.pending.finished and self.time >= self.pending.ready_at:
            self._complete()

    def _complete(self):
        operation = self.pending
        if operation is None or operation.finished:
            return
        if operation.staged is not None:
            offset = operation.address - self.base
            old = self.data[offset:offset + len(operation.staged)]
            if old != operation.staged:
                self.data[offset:offset + len(operation.staged)] = operation.staged
                self.dirty = True
                self.last_change = (operation.address, operation.staged)
                if self.on_change is not None:
                    self.on_change(operation.address, operation.staged)
        operation.finished = True
        if operation.error:
            self.failed += 1
        else:
            self.completed += 1
            self.pending = None
        self.state = "ARRAY" if not operation.error else "FAILED"
        self._log("complete", operation=operation.kind, address=operation.address,
                  size=operation.end - operation.address, error=operation.error)

    def _start(self, kind, address, end, expected, staged, error=None):
        self.pending = _Operation(kind, address, end, expected,
                                  self.time + self.busy_ticks, self.busy_reads, staged, error)
        self.state = "BUSY"
        self._log("begin", operation=kind, address=address, size=end - address,
                  ready_at=self.pending.ready_at, status_reads=self.busy_reads, error=error)

    def _protection(self, address, end):
        if self.read_only or not self._writable(address, end):
            return "write_protected"
        if self.locked_sectors:
            first = self._sector(address)[0]
            last = self._sector(end - 1)[0]
            if any(index in self.locked_sectors for index in range(first, last + 1)):
                return "sector_locked"
        return None

    def _program(self, address, value):
        error = self._protection(address, address + 2)
        offset = address - self.base
        requested = value.to_bytes(2, "little")
        actual = bytes(old & new for old, new in zip(self.data[offset:offset + 2], requested))
        staged = None if error else actual
        if error is None and actual != requested:
            error = "attempted_zero_to_one"
        self._start("program", address, address + 2, value, staged, error)

    def _erase(self, address):
        _, start, end = self._sector(address)
        error = self._protection(start, end)
        self._start("erase", start, end, 0xffff, None if error else bytes([0xff]) * (end - start), error)

    def _reset(self, address):
        aborted = self.pending is not None and not self.pending.finished
        self.pending = None
        self.command_page = None
        self.state = "ARRAY"
        self._log("reset", address=address, discarded_uncommitted_operation=aborted)

    def write(self, address, width, value):
        self._extent(address, width)
        if width != 2 or address % 2:
            raise Trap(f"OT715 NOR command/program store must be aligned halfword: {address:#x}, width={width}")
        if type(value) is not int or not 0 <= value <= 0xffff:
            raise ValueError("NOR store value must fit a halfword")
        self.last_change = None
        self._finish_if_due()
        self._log("write", address=address, width=width, value=value, state=self.state)
        if self.state == "PROGRAM":
            self._program(address, value)  # F0/FF are data after a program command.
            return
        if value in (0xf0, 0xff):
            self._reset(address)
            return
        if self.pending:
            raise Trap("OT715 NOR received a new command before completion/error reset")
        if value == 0x98 and (address & 0xfff) in (0xaa, 0xaaa):
            self.state = "QUERY"
            self._log("query", address=address, policy="explicit query words; unknown values trap")
            return
        page = self.command_page
        first = page is not None and address == page + 0xaaa
        second = page is not None and address == page + 0x554
        next_state = None
        if self.state == "UNLOCK1" and second and value == 0x55:
            next_state = "UNLOCK2"
        elif self.state == "UNLOCK2" and first:
            next_state = {0xa0: "PROGRAM", 0x80: "ERASE_UNLOCK1", 0x60: "BLOCK_UNLOCK",
                          0x90: "AUTOSELECT"}.get(value)
        elif self.state == "ERASE_UNLOCK1" and first and value == 0xaa:
            next_state = "ERASE_UNLOCK2"
        elif self.state == "ERASE_UNLOCK2" and second and value == 0x55:
            next_state = "ERASE_CONFIRM"
        elif self.state == "ERASE_CONFIRM" and value == 0x30:
            self._erase(address)
            return
        elif self.state == "BLOCK_UNLOCK" and value == 0xd0:
            locks_before = len(self.locked_sectors)
            sector = None
            if self._known_sector(address) is not None or self.locked_sectors:
                sector, _, _ = self._sector(address)
                self.locked_sectors.discard(sector)
            # Native 035FC774 issues D0 followed by F0 without a status poll.
            # An already-empty model lock set needs no invented sector extent.
            # This never changes host writability or commits an array operation.
            self.state = "ARRAY"
            self._log("block_unlock", address=address, sector=sector,
                      geometry_known=sector is not None,
                      locks_before=locks_before, locks_after=len(self.locked_sectors),
                      empty_lock_state_unchanged=locks_before == 0,
                      confidence="STRONG INFERENCE; never overrides host write protection")
            return
        if next_state is not None:
            previous, self.state = self.state, next_state
            self._log("state", previous=previous, state=next_state, address=address)
            return
        if value == 0xaa and (address & 0xfff) == 0xaaa:
            self.command_page = address & ~0xfff
            self.state = "UNLOCK1"
            self._log("state", state=self.state, address=address)
            return
        previous = self.state
        self.state, self.command_page = "ARRAY", None
        self._log("unsupported_command", address=address, value=value, previous=previous)
        raise Trap(f"Unsupported OT715 NOR sequence: {previous} store {value:#06x} at {address:#010x}")

    def _changes(self):
        changes = []
        start = None
        for n, (old, new) in enumerate(zip(self._baseline, self.data)):
            if old != new and start is None:
                start = n
            elif old == new and start is not None:
                changes.append(dict(offset=start, data=self.data[start:n].hex()))
                start = None
        if start is not None:
            changes.append(dict(offset=start, data=self.data[start:].hex()))
        return changes

    def _load(self):
        state = json.loads(self.path.read_text(encoding="utf8"))
        expected = dict(format=self.FILE_FORMAT, base=self.base, size=self.size,
                        baseline_sha256=self._baseline_hash)
        if not isinstance(state, dict) or any(state.get(k) != v for k, v in expected.items()):
            raise ValueError("NOR state does not match the configured image and geometry")
        changes = state.get("changes")
        if not isinstance(changes, list):
            raise ValueError("NOR state requires a list of byte deltas")
        geometry = dict(sector_sizes=None if self.sector_sizes is None else list(self.sector_sizes),
                        sector_regions=self._region_state())
        if any(state.get(k) != v for k, v in geometry.items()):
            if changes:
                raise ValueError("NOR state does not match the configured image and geometry")
            # Old protected bring-up runs saved no changed bytes and no geometry.
            # Identity must match first; an empty delta leaves the baseline exact.
            # Rewrite metadata only on explicit save, preserving read-only use.
            self.dirty = True
            self._log("empty_geometry_migration", path=str(self.path),
                      previous_sector_sizes=state.get("sector_sizes"),
                      previous_sector_regions=state.get("sector_regions"), **geometry)
        parsed, previous_end = [], 0
        for change in changes:
            if not isinstance(change, dict) or set(change) != {"offset", "data"}:
                raise ValueError("Malformed NOR byte delta")
            offset, encoded = change["offset"], change["data"]
            if type(offset) is not int or not isinstance(encoded, str):
                raise ValueError("Malformed NOR byte delta")
            try:
                raw = bytes.fromhex(encoded)
            except ValueError as error:
                raise ValueError("Malformed NOR byte delta encoding") from error
            if (not raw or offset < previous_end or offset + len(raw) > self.size
                    or not self._writable(self.base + offset, self.base + offset + len(raw))):
                raise ValueError("NOR byte delta is overlapping, out of bounds or protected")
            parsed.append((offset, raw))
            previous_end = offset + len(raw)
        for offset, raw in parsed:
            self.data[offset:offset + len(raw)] = raw
        self._log("loaded", path=str(self.path), changed_runs=len(parsed))

    def save(self):
        """Atomically persist committed changed bytes, never an unchanged ROM."""
        if self.path is None or self.read_only or not self.dirty:
            return False
        state = dict(format=self.FILE_FORMAT, base=self.base, size=self.size,
                     sector_sizes=None if self.sector_sizes is None else list(self.sector_sizes),
                     sector_regions=self._region_state(),
                     baseline_sha256=self._baseline_hash,
                     changes=self._changes())
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf8", newline="\n",
                                             dir=self.path.parent, prefix=self.path.name + ".",
                                             suffix=".tmp", delete=False) as stream:
                temporary = Path(stream.name)
                json.dump(state, stream, sort_keys=True, separators=(",", ":"))
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, self.path)
            self.dirty = False
            self._log("saved", path=str(self.path), changed_runs=len(state["changes"]))
            return True
        finally:
            if temporary is not None and temporary.exists():
                temporary.unlink()

    def snapshot(self):
        operation = self.pending
        pending = None if operation is None else dict(operation=operation.kind,
            address=operation.address, end=operation.end, ready_at=operation.ready_at,
            reads_remaining=operation.reads_remaining, error=operation.error, finished=operation.finished)
        return dict(base=self.base, size=self.size,
                    sector_sizes=None if self.sector_sizes is None else list(self.sector_sizes),
                    sector_regions=self._region_state(),
                    writable_ranges=self.writable_ranges, locked_sectors=sorted(self.locked_sectors),
                    state=self.state, pending=pending, time=self.time, completed=self.completed,
                    failed=self.failed, dirty=self.dirty, path=str(self.path) if self.path else None,
                    manufacturer_id=self.manufacturer_id, device_id=self.device_id)
