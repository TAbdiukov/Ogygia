"""Stateful guest RTOS objects without CPU or ABI dependencies.

Handles, message pointers, and allocator results remain 32-bit guest values.
FIFO ordering and first-fit allocation are deterministic emulator policies;
original RTOS ordering and implementation details remain UNKNOWN.
"""
from bisect import insort
from collections import deque
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

U32_LIMIT = 1 << 32


def _u32(value, name="value"):
    if not isinstance(value, int) or not 0 <= value < U32_LIMIT:
        raise ValueError(f"{name} must fit an unsigned guest word")
    return value


def _alignment(value):
    if not isinstance(value, int) or value <= 0 or value & (value - 1):
        raise ValueError("Alignment must be a positive power of two")
    return value


def _region(base, size):
    _u32(base, "Pool base")
    if not isinstance(size, int) or size < 0 or base + size > U32_LIMIT:
        raise ValueError("Pool extent must fit the 32-bit guest address space")


class TaskState(str, Enum):
    CREATED_SUSPENDED = "CREATED_SUSPENDED"
    READY = "READY"
    RUNNING = "RUNNING"
    BLOCKED_QUEUE = "BLOCKED_QUEUE"
    BLOCKED_SEMAPHORE = "BLOCKED_SEMAPHORE"
    BLOCKED_EVENT = "BLOCKED_EVENT"
    BLOCKED_UNSUPPORTED = "BLOCKED_UNSUPPORTED"
    TERMINATED = "TERMINATED"

    def __str__(self):
        return self.value


@dataclass
class Task:
    handle: int
    name: str
    entry: int
    stack_base: int
    stack_size: int
    priority: int
    tcb: int
    context: Any = None
    state: str = TaskState.CREATED_SUSPENDED
    wait: Any = None

    @property
    def entry_pc(self):
        return self.entry & ~1

    @property
    def entry_thumb(self):
        return bool(self.entry & 1)

    def initial_sp(self, alignment=8):
        """STRONG INFERENCE: descending stack starts at aligned base + size."""
        alignment = _alignment(alignment)
        return (self.stack_base + self.stack_size) & -alignment


@dataclass
class FIFOQueue:
    messages: deque = field(default_factory=deque)
    waiters: deque = field(default_factory=deque)

    def receive(self, waiter=None, blocking=True):
        """Return one guest pointer, or None; optionally register a blocked waiter."""
        if self.messages:
            return self.messages.popleft()
        if blocking and waiter is not None:
            self.waiters.append(waiter)
        return None

    def send(self, pointer):
        """Return the receiver for a direct handoff, or queue the pointer.

        The ABI owner must write pointer to the returned receiver's output cell
        before waking it. The object never copies/dereferences a guest payload.
        """
        _u32(pointer, "Message pointer")
        if self.waiters:
            return self.waiters.popleft()
        self.messages.append(pointer)
        return None


@dataclass
class Semaphore:
    count: int = 0
    waiters: deque = field(default_factory=deque)

    def __post_init__(self):
        if not isinstance(self.count, int) or self.count < 0:
            raise ValueError("Semaphore count must be nonnegative; decode ABI sentinels before construction")

    def acquire(self, waiter=None, blocking=True):
        if self.count:
            self.count -= 1
            return True
        if blocking and waiter is not None:
            self.waiters.append(waiter)
        return False

    def release(self, count=1):
        """Reserve released units for FIFO waiters, returning those to wake."""
        if not isinstance(count, int) or count < 0:
            raise ValueError("Release count must be a nonnegative integer")
        self.count += count
        awakened = []
        while self.count and self.waiters:
            awakened.append(self.waiters.popleft())
            self.count -= 1
        return awakened


@dataclass(frozen=True)
class EventWait:
    waiter: Any
    mask: int
    all_bits: bool = False


@dataclass
class EventFlags:
    flags: int = 0
    waiters: deque = field(default_factory=deque)

    def __post_init__(self):
        _u32(self.flags, "Event flags")

    def matched(self, mask, all_bits=False):
        _u32(mask, "Event mask")
        bits = self.flags & mask
        if all_bits:
            return bits if bits == mask else None
        return bits if bits else None

    def wait(self, mask, waiter=None, all_bits=False, blocking=True):
        """Return matching bits or None; no implicit clearing of event state."""
        bits = self.matched(mask, all_bits)
        if bits is None and blocking and waiter is not None:
            self.waiters.append(EventWait(waiter, mask, all_bits))
        return bits

    def update(self, mask, value):
        """Apply (flags & ~mask) | (value & mask); wake all satisfied waiters.

        Each result is (original waiter, observed matching bits). Explicit guest
        clear calls own consumption; waking one waiter does not clear another's
        event. This follows the firmware's separate masked-clear operation.
        """
        _u32(mask, "Event mask")
        _u32(value, "Event value")
        self.flags = (self.flags & ~mask) | (value & mask)
        awakened = []
        pending = deque()
        while self.waiters:
            item = self.waiters.popleft()
            bits = self.matched(item.mask, item.all_bits)
            if bits is None:
                pending.append(item)
            else:
                awakened.append((item.waiter, bits))
        self.waiters.extend(pending)
        return awakened


class FixedPool:
    def __init__(self, base, block_size, count):
        if not isinstance(block_size, int) or block_size <= 0:
            raise ValueError("Fixed pool block size must be positive")
        if not isinstance(count, int) or count < 0:
            raise ValueError("Fixed pool block count must be nonnegative")
        _region(base, block_size * count)
        self.base = base
        self.block_size = block_size
        self.count = count
        self.size = block_size * count
        self.free_blocks = [base + i * block_size for i in range(count)]
        self.allocations = {}

    def allocate(self):
        if not self.free_blocks:
            return None
        pointer = self.free_blocks.pop(0)
        self.allocations[pointer] = self.block_size
        return pointer

    def allocation_size(self, pointer):
        _u32(pointer, "Allocation pointer")
        if pointer not in self.allocations:
            raise ValueError(f"Not an allocated fixed-pool block: 0x{pointer:08x}")
        return self.allocations[pointer]

    def free(self, pointer):
        self.allocation_size(pointer)
        del self.allocations[pointer]
        insort(self.free_blocks, pointer)


class VariablePool:
    def __init__(self, base, size, alignment=4):
        _region(base, size)
        self.base = base
        self.size = size
        self.alignment = _alignment(alignment)
        self.free_ranges = [(base, size)] if size else []
        self.allocations = {}

    def allocate(self, size):
        """Allocate an aligned positive size; return None without mutation on OOM."""
        if not isinstance(size, int) or size <= 0:
            raise ValueError("Variable allocation size must be positive")
        actual_size = (size + self.alignment - 1) & -self.alignment
        for i, (start, extent) in enumerate(self.free_ranges):
            pointer = (start + self.alignment - 1) & -self.alignment
            prefix = pointer - start
            if prefix + actual_size > extent:
                continue
            replacement = []
            if prefix:
                replacement.append((start, prefix))
            suffix = extent - prefix - actual_size
            if suffix:
                replacement.append((pointer + actual_size, suffix))
            self.free_ranges[i:i + 1] = replacement
            self.allocations[pointer] = actual_size
            return pointer
        return None

    def allocation_size(self, pointer):
        _u32(pointer, "Allocation pointer")
        if pointer not in self.allocations:
            raise ValueError(f"Not an allocated variable-pool address: 0x{pointer:08x}")
        return self.allocations[pointer]

    def free(self, pointer):
        size = self.allocation_size(pointer)
        del self.allocations[pointer]
        insort(self.free_ranges, (pointer, size))
        merged = []
        for start, extent in self.free_ranges:
            if merged and merged[-1][0] + merged[-1][1] == start:
                prior_start, prior_size = merged[-1]
                merged[-1] = (prior_start, prior_size + extent)
            else:
                merged.append((start, extent))
        self.free_ranges[:] = merged
