"""Optional native observers for the pinned Unicorn 2.1.4 Python binding.

Only cheap host-side filters/ring writes move to C. ARM7 compatibility decoding,
validation, traps, MMIO cancellation and exception propagation remain unchanged.
Missing/incompatible native helpers retain the complete Python implementation.
"""
import ctypes
from pathlib import Path
import sys

from unicorn import UcError, UC_ARCH_ARM, UC_HOOK_BLOCK, UC_HOOK_CODE, UC_HOOK_MEM_READ
from unicorn.unicorn_py3 import unicorn as binding
from unicorn import arm_const
from unicorn.arm_const import UC_ARM_REG_PC, UC_ARM_REG_CPSR

ABI_VERSION = 1
DLL_NAME = "w5200_native.dll"
_ARM_ADDRESS_REGISTERS = frozenset(
    [getattr(arm_const, f'UC_ARM_REG_R{n}') for n in range(13)]
    + [arm_const.UC_ARM_REG_SP, arm_const.UC_ARM_REG_LR, UC_ARM_REG_PC])


class _BlockEntry(ctypes.Structure):
    _fields_ = [("address", ctypes.c_uint64), ("size", ctypes.c_uint32)]


class _BlockRing(ctypes.Structure):
    _fields_ = [("total", ctypes.c_uint64), ("next", ctypes.c_uint32),
                ("count", ctypes.c_uint32), ("entries", _BlockEntry * 32)]


class _PendingCodeState(ctypes.Structure):
    _fields_ = [("callback", ctypes.c_void_p), ("active", ctypes.c_uint32)]


class _PendingGroupState(ctypes.Structure):
    _fields_ = [('active', ctypes.c_uint32), ('count', ctypes.c_uint32),
                ('stopped', ctypes.c_uint32), ('reserved', ctypes.c_uint32),
                ('callbacks', ctypes.c_void_p * 32)]


class _CachedMMIOState(ctypes.Structure):
    _fields_ = [("read_callback", ctypes.c_void_p), ("write_callback", ctypes.c_void_p),
                ("reg_read", ctypes.c_void_p), ("offset", ctypes.c_uint64),
                ("value", ctypes.c_uint64), ("skipped", ctypes.c_uint64),
                ("remaining", ctypes.c_uint64), ("width", ctypes.c_uint32),
                ("pc", ctypes.c_uint32), ("cpsr", ctypes.c_uint32),
                ("pc_register", ctypes.c_uint32), ("cpsr_register", ctypes.c_uint32),
                ("active", ctypes.c_uint32), ("expected_address", ctypes.c_uint32),
                ("address_register", ctypes.c_uint32), ("address_addend", ctypes.c_int64)]


class _FilteredMemoryReadState(ctypes.Structure):
    _fields_ = [("callback", ctypes.c_void_p), ("begin", ctypes.c_uint64),
                ("end", ctypes.c_uint64), ("width_mask", ctypes.c_uint32),
                ("active", ctypes.c_uint8)]


def _candidate_paths():
    package = Path(__file__).resolve().parent
    yield package / "native" / DLL_NAME
    # The helper ABI and packaged DLL retain their existing distribution name.
    # These observers have no dependency on firmware or the LG device model.
    yield package.parent / "w5200" / "native" / DLL_NAME
    if not getattr(sys, "frozen", False):
        yield package.parents[1] / "build" / "native" / DLL_NAME


def _load_library():
    if sys.platform != "win32" or ctypes.sizeof(ctypes.c_void_p) != 8:
        raise OSError("the bundled native observers require 64-bit Windows")
    candidates = list(_candidate_paths())
    path = next((p for p in candidates if p.is_file()), None)
    if path is None:
        raise OSError("native helper is absent; run python scripts/build_native_hooks.py")
    library = ctypes.CDLL(str(path))
    library.w5200_hooks_abi.argtypes = []
    library.w5200_hooks_abi.restype = ctypes.c_uint32
    library.w5200_block_ring_size.argtypes = []
    library.w5200_block_ring_size.restype = ctypes.c_uint32
    if library.w5200_hooks_abi() != ABI_VERSION:
        raise ValueError("native helper ABI differs; rebuild it with scripts/build_native_hooks.py")
    if library.w5200_block_ring_size() != ctypes.sizeof(_BlockRing):
        raise ValueError("native helper block-history layout differs; rebuild the helper")
    library.w5200_alignment_filter.argtypes = [ctypes.c_void_p, ctypes.c_int,
        ctypes.c_uint64, ctypes.c_int, ctypes.c_int64, ctypes.c_void_p]
    library.w5200_alignment_filter.restype = None
    library.w5200_block_history.argtypes = [ctypes.c_void_p, ctypes.c_uint64,
        ctypes.c_uint32, ctypes.c_void_p]
    library.w5200_block_history.restype = None
    # Optional, ABI1-compatible extension. Older helpers keep the full Python
    # path while retaining their existing alignment and block-history support.
    if (hasattr(library, 'phoneemu_pending_code_filter')
            and hasattr(library, 'phoneemu_pending_code_size')):
        library.phoneemu_pending_code_size.argtypes = []
        library.phoneemu_pending_code_size.restype = ctypes.c_uint32
        if library.phoneemu_pending_code_size() != ctypes.sizeof(_PendingCodeState):
            raise ValueError('native pending-code layout differs; rebuild the helper')
        library.phoneemu_pending_code_filter.argtypes = [ctypes.c_void_p, ctypes.c_uint64,
            ctypes.c_uint32, ctypes.c_void_p]
        library.phoneemu_pending_code_filter.restype = None
    if (hasattr(library, 'phoneemu_pending_group_filter')
            and hasattr(library, 'phoneemu_pending_group_size')):
        library.phoneemu_pending_group_size.argtypes = []
        library.phoneemu_pending_group_size.restype = ctypes.c_uint32
        if library.phoneemu_pending_group_size() != ctypes.sizeof(_PendingGroupState):
            raise ValueError('native pending-group layout differs; rebuild the helper')
        library.phoneemu_pending_group_filter.argtypes = [ctypes.c_void_p, ctypes.c_uint64,
            ctypes.c_uint32, ctypes.c_void_p]
        library.phoneemu_pending_group_filter.restype = None
    cached_exports = ('phoneemu_cached_mmio_size', 'phoneemu_cached_mmio_read',
                      'phoneemu_cached_mmio_write')
    if all(hasattr(library, name) for name in cached_exports):
        library.phoneemu_cached_mmio_size.argtypes = []
        library.phoneemu_cached_mmio_size.restype = ctypes.c_uint32
        if library.phoneemu_cached_mmio_size() != ctypes.sizeof(_CachedMMIOState):
            raise ValueError('native cached-MMIO layout differs; rebuild the helper')
        library.phoneemu_cached_mmio_read.argtypes = [ctypes.c_void_p, ctypes.c_uint64,
                                                     ctypes.c_uint32, ctypes.c_void_p]
        library.phoneemu_cached_mmio_read.restype = ctypes.c_uint64
        library.phoneemu_cached_mmio_write.argtypes = [ctypes.c_void_p, ctypes.c_uint64,
            ctypes.c_uint32, ctypes.c_uint64, ctypes.c_void_p]
        library.phoneemu_cached_mmio_write.restype = None
    if (hasattr(library, 'phoneemu_filtered_memory_read_size')
            and hasattr(library, 'phoneemu_filtered_memory_read')):
        library.phoneemu_filtered_memory_read_size.argtypes = []
        library.phoneemu_filtered_memory_read_size.restype = ctypes.c_uint32
        if library.phoneemu_filtered_memory_read_size() != ctypes.sizeof(_FilteredMemoryReadState):
            raise ValueError('native filtered-read layout differs; rebuild the helper')
        library.phoneemu_filtered_memory_read.argtypes = [ctypes.c_void_p, ctypes.c_int,
            ctypes.c_uint64, ctypes.c_int, ctypes.c_int64, ctypes.c_void_p]
        library.phoneemu_filtered_memory_read.restype = None
    return library, path


class PendingCodeHook:
    """Preinstalled instruction-boundary callback, armed by its work producer.

    A native flag avoids Python entry when no work exists. The same host
    thread owns publication, guest execution and callback consumption. This
    class does not clear the flag automatically: consumers disarm before
    draining, so new work published during the drain can arm it again.
    """
    def __init__(self, uc, callback):
        self.uc, self.callback = uc, callback
        self._state = _PendingCodeState()
        self.hook = None
        self.backend = 'python'
        self._group = None
        self._slot = None

    @property
    def active(self):
        if self._group is not None:
            return bool(self._group._state.active & (1 << self._slot))
        return bool(self._state.active)

    def arm(self):
        if self.hook is None:
            raise RuntimeError('Cannot arm a closed instruction-boundary hook')
        if self._group is not None:
            self._group._state.active |= 1 << self._slot
        else:
            self._state.active = 1

    def disarm(self):
        if self._group is not None:
            self._group._state.active &= ~(1 << self._slot)
        else:
            self._state.active = 0

    def _python(self, uc, address, size, data):
        if self.active:
            self.callback(uc, address, size, data)

    def close(self):
        self.disarm()
        if self.hook is not None:
            if self._group is None:
                self.uc.hook_del(self.hook)
            else:
                self._group._state.callbacks[self._slot] = None
            self.hook = None


class PendingCodeGroup:
    """Explicitly grouped consumers, preceding subsequent code observers.

    Register before translation and before any observer whose ordering matters.
    Members run in registration order, with live arm/disarm state. Stops through
    the supplied live engine.emu_stop() and callback errors prevent later
    consumers. This is an explicit contract, not universal equivalence to
    separate Unicorn hooks. Recursive engine.emu_start() from a consumer
    is rejected: Unicorn does not expose a nested dispatch stop context. Method
    overrides installed by a consumer survive dispatch. Consumers must call
    the live engine.emu_stop method supplied during dispatch; a previously
    cached or class-level method, a direct native stop, or an override invoked before this
    callback returns cannot publish the group's stop marker. This explicit
    contract is required only by opted-in consumers. No phone
    addresses, timing rules or guest behavior belong to this host observer.
    """
    LIMIT = 32

    def __init__(self, uc):
        self.uc = uc
        self._state = _PendingGroupState()
        self._members = []
        self._callbacks = []
        self._dispatching = False
        self.hook = None

    def add(self, callback):
        if self.hook is None:
            raise RuntimeError('Cannot add a member to a closed pending group')
        if self._dispatching:
            raise RuntimeError('Pending-group members must register outside dispatch')
        if len(self._members) >= self.LIMIT:
            raise ValueError('Pending group supports at most 32 registered members')
        if not callable(callback):
            raise TypeError('Pending-group callback must be callable')
        gate = PendingCodeHook(self.uc, callback)
        gate._group, gate._slot = self, len(self._members)
        gate.hook, gate.backend = self.hook, 'native'

        @binding.uccallback(self.uc, binding.HOOK_CODE_CFUNC)
        def guarded(engine, address, size, unused):
            if self._dispatching:
                self._state.stopped = 1
                raise RuntimeError('Reentrant pending-group dispatch is unsupported')
            # The native group cannot inspect Unicorn's private stop_request.
            # Mark a standard stop only during this active callback, preserving
            # its method and exception handling outside the dispatch.
            missing = object()
            saved_stop = engine.__dict__.get('emu_stop', missing)
            saved_start = engine.__dict__.get('emu_start', missing)
            original_stop = engine.emu_stop
            def stopped():
                self._state.stopped = 1
                return original_stop()
            def reject_reentry(*args, **kwargs):
                raise RuntimeError('Recursive emu_start during pending-group dispatch is unsupported')
            engine.emu_stop = stopped
            engine.emu_start = reject_reentry
            self._dispatching = True
            try:
                callback(engine, address, size, None)
            except BaseException:
                self._state.stopped = 1
                raise
            finally:
                # Do not overwrite a persistent method replacement installed
                # by this callback, or leave a bound-method instance shadow.
                for name, wrapper, saved in (
                        ('emu_stop', stopped, saved_stop),
                        ('emu_start', reject_reentry, saved_start)):
                    if engine.__dict__.get(name) is wrapper:
                        if saved is missing:
                            delattr(engine, name)
                        else:
                            setattr(engine, name, saved)
                self._dispatching = False
        self._state.callbacks[gate._slot] = ctypes.cast(guarded, ctypes.c_void_p)
        self._callbacks.append(guarded)
        self._members.append(gate)
        self._state.count = len(self._members)
        return gate

    def close(self):
        if self._dispatching:
            raise RuntimeError('Cannot close a pending group during dispatch')
        if self.hook is not None:
            self._state.active = 0
            for gate in self._members:
                gate.hook = None
            self.uc.hook_del(self.hook)
            self.hook = None
            self._callbacks.clear()


class FilteredMemoryReadHook:
    """Pause a side-effect-free read observer only for an authorized span.

    The machine owns the proof that mapped bytes already equal the device's
    established read result. This observer never supplies data or changes CPU
    state: original memory loads and independent ARM7 correction still execute.
    The complete Python observer remains installed on fallback helpers.
    """
    def __init__(self, uc, callback, begin, end, widths, user_data):
        self.uc, self.callback, self.user_data = uc, callback, user_data
        self._state = _FilteredMemoryReadState(begin=begin, end=end,
                                               width_mask=sum(1 << width for width in widths))
        self.hook = None
        self.backend = 'python'

    @property
    def active(self):
        return bool(self._state.active)

    def arm(self):
        if self.hook is None:
            raise RuntimeError('Cannot arm a closed filtered read observer')
        self._state.active = 1

    def disarm(self):
        self._state.active = 0

    def _python(self, uc, access, address, width, value, data):
        self.callback(uc, access, address, width, value, self.user_data)

    def close(self):
        self.disarm()
        if self.hook is not None:
            self.uc.hook_del(self.hook)
            self.hook = None


class NativeBlockHistory:
    """Oldest-to-newest view of the last 32 Unicorn blocks; read when CPU is paused.

    The emulation and snapshot caller are the same host thread. No concurrent
    access or locks are introduced into the hot path.
    """
    def __init__(self):
        self._ring = _BlockRing()
        self.hook = None

    @property
    def total_blocks(self):
        return self._ring.total

    def __len__(self):
        return self._ring.count

    def __iter__(self):
        ring = self._ring
        start = (ring.next - ring.count) & 31
        return iter([[ring.entries[(start + i) & 31].address,
                      ring.entries[(start + i) & 31].size]
                     for i in range(ring.count)])


class CachedMMIORead:
    """One explicitly authorized, finite repeated read of an MMIO mapping.

    A board must prove when a register is unchanged before arming this cache.
    Every hit executes its original load and checks the live PC, full CPSR and
    original effective-address register plus its proved constant displacement.
    Misses and all writes disarm before entering the original guarded callback;
    the callback may drain diagnostic counts and arm a new established value.
    Counts survive misses/disarm/rearm until drain(). No hardware state, time,
    IRQ or instruction is synthesized here.
    """
    def __init__(self, uc, base, size, read_callback, write_callback):
        self.uc, self.base, self.size = uc, base, size
        self.read_callback, self.write_callback = read_callback, write_callback
        self._state = _CachedMMIOState(pc_register=UC_ARM_REG_PC, cpsr_register=UC_ARM_REG_CPSR)
        self.backend = 'python'
        self.closed = False

    @property
    def active(self):
        return bool(self._state.active)

    def arm(self, offset, width, value, pc, cpsr, limit, *, address_register=None, address_addend=0):
        if self.closed:
            raise RuntimeError('Cannot arm a closed MMIO cache')
        if type(width) is not int or width not in (1, 2, 4, 8):
            raise ValueError('Cached MMIO width must be 1, 2, 4 or 8')
        if type(offset) is not int or offset < 0 or offset + width > self.size or offset % width:
            raise ValueError('Cached MMIO offset must be aligned and within its mapping')
        if type(value) is not int or not 0 <= value < 1 << (width * 8):
            raise ValueError('Cached MMIO value must fit its access width')
        if type(cpsr) is not int or not 0 <= cpsr <= 0xFFFFFFFF:
            raise ValueError('Cached MMIO CPSR must fit u32')
        if type(pc) is not int or not 0 <= pc <= 0xFFFFFFFF or pc % (2 if cpsr & 0x20 else 4):
            raise ValueError('Cached MMIO PC must be aligned for its ARM/Thumb state')
        if type(limit) is not int or not 1 <= limit <= 0xFFFFFFFFFFFFFFFF:
            raise ValueError('Cached MMIO limit must be a positive u64')
        if type(address_register) is not int or address_register not in _ARM_ADDRESS_REGISTERS:
            raise ValueError('Cached MMIO requires an original effective-address ARM register')
        if type(address_addend) is not int or not -(1 << 31) <= address_addend < 1 << 31:
            raise ValueError('Cached MMIO address displacement must fit i32')
        self.disarm()
        state = self._state
        state.offset, state.width, state.value = offset, width, value
        state.pc, state.cpsr, state.remaining = pc, cpsr, limit
        state.expected_address = self.base + offset
        state.address_register, state.address_addend = address_register, address_addend
        state.active = 1

    def disarm(self):
        self._state.active = 0

    def drain(self):
        skipped, self._state.skipped = self._state.skipped, 0
        return skipped

    def _python_read(self, uc, offset, width, data):
        state = self._state
        if (state.active and offset == state.offset and width == state.width
                and not offset % width and state.remaining
                and uc.reg_read(UC_ARM_REG_PC) == state.pc
                and uc.reg_read(UC_ARM_REG_CPSR) == state.cpsr
                and ((uc.reg_read(state.address_register) + state.address_addend) & 0xFFFFFFFF) == state.expected_address):
            state.remaining -= 1
            state.skipped += 1
            return state.value
        return self._read_slow(uc, offset, width)

    def _read_slow(self, uc, offset, width):
        self.disarm()
        try:
            return self.read_callback(uc, offset, width, None)
        except BaseException as error:
            # Match Unicorn's guarded callback semantics and keep an integer
            # ABI return even after a stopped read, avoiding ctypes' secondary
            # None-to-integer warning while the original exception propagates.
            if uc._hook_exception is None:
                uc._hook_exception = error
            uc.emu_stop()
            return 0

    def _python_write(self, uc, offset, width, value, data):
        self.disarm()
        self.write_callback(uc, offset, width, value, None)

    def close(self):
        """Release this owned mapping when execution is paused."""
        if self.closed:
            return
        self.disarm()
        self.uc.mem_unmap(self.base, self.size)
        self.closed = True


class NativeHooks:
    def __init__(self, mode="auto"):
        if mode not in {"auto", "python", "native"}:
            raise ValueError("native_hooks must be auto, python, or native")
        self.mode = mode
        self.library = None
        self.path = None
        self.reason = None
        self.alignment = "disabled"
        self.history = None
        self.pending_group = None
        if mode != "python":
            try:
                self.library, self.path = _load_library()
            except (OSError, ValueError, AttributeError) as error:
                self.reason = str(error)
                if mode == "native":
                    raise RuntimeError(f"Native hooks required but unavailable: {error}") from error

    @property
    def available(self):
        return self.library is not None

    def _register(self, uc, kind, function, context, keepalive, *, begin=1, end=0):
        handle = binding.uc_hook_h()
        error = binding.uclib.uc_hook_add(uc._uch, ctypes.byref(handle), kind,
            function, context, ctypes.c_uint64(begin), ctypes.c_uint64(end))
        if error:
            raise UcError(error)
        # Match binding hook lifetime: hook_del removes the complete retained
        # tuple only after Unicorn no longer has its native function/context.
        uc._callbacks[handle.value] = (self, *keepalive)
        return handle.value

    def alignment_hook(self, uc, callback):
        if not self.available:
            self.alignment = "python"
            return uc.hook_add(UC_HOOK_MEM_READ, callback)

        @binding.uccallback(uc, binding.HOOK_MEM_ACCESS_CFUNC)
        def guarded(engine, access, address, size, value, unused):
            callback(engine, access, address, size, value, None)

        handle = self._register(uc, UC_HOOK_MEM_READ,
            self.library.w5200_alignment_filter,
            ctypes.cast(guarded, ctypes.c_void_p), (guarded,))
        self.alignment = "native"
        return handle

    def block_history(self, uc):
        """Install native block history, or return None for the Python fallback."""
        if not self.available:
            return None
        if self.history is not None:
            raise RuntimeError("Block history is already installed")
        history = NativeBlockHistory()
        history.hook = self._register(uc, UC_HOOK_BLOCK,
            self.library.w5200_block_history, ctypes.byref(history._ring), (history,))
        self.history = history
        return history

    @property
    def pending_code_available(self):
        return (self.available and hasattr(self.library, 'phoneemu_pending_code_filter')
                and hasattr(self.library, 'phoneemu_pending_code_size'))

    @property
    def pending_group_available(self):
        return (self.available and hasattr(self.library, 'phoneemu_pending_group_filter')
                and hasattr(self.library, 'phoneemu_pending_group_size'))

    def enable_pending_code_group(self, uc):
        """Opt in before other code observers; fallbacks retain separate hooks."""
        if self.pending_group is not None:
            raise RuntimeError('Pending instruction group is already installed')
        if not self.pending_group_available:
            return None
        group = PendingCodeGroup(uc)
        group.hook = self._register(uc, UC_HOOK_CODE,
            self.library.phoneemu_pending_group_filter, ctypes.byref(group._state), (group,))
        self.pending_group = group
        return group

    def pending_code_hook(self, uc, callback):
        """Observe the next actual instruction after arm(), even in cached code.

        The global hook is installed before translation and remains present.
        No address prediction, branch substitution or block-end deferral is
        involved. Callback exceptions use Unicorn's original guarded wrapper.
        """
        if not callable(callback):
            raise TypeError('Instruction-boundary callback must be callable')
        if self.pending_group is not None:
            if self.pending_group.uc is not uc:
                raise ValueError('Pending group belongs to another engine')
            return self.pending_group.add(callback)
        gate = PendingCodeHook(uc, callback)
        if not self.pending_code_available:
            gate.hook = uc.hook_add(UC_HOOK_CODE, gate._python)
            return gate

        @binding.uccallback(uc, binding.HOOK_CODE_CFUNC)
        def guarded(engine, address, size, unused):
            callback(engine, address, size, None)

        gate._state.callback = ctypes.cast(guarded, ctypes.c_void_p)
        gate.hook = self._register(uc, UC_HOOK_CODE,
            self.library.phoneemu_pending_code_filter, ctypes.byref(gate._state), (gate, guarded))
        gate.backend = 'native'
        return gate

    @property
    def cached_mmio_available(self):
        return self.available and all(hasattr(self.library, name) for name in (
            'phoneemu_cached_mmio_size', 'phoneemu_cached_mmio_read',
            'phoneemu_cached_mmio_write'))

    def map_mmio(self, uc, base, size, read_callback, write_callback):
        """Map a device with an optional exact-context repeated-read filter.

        Device callbacks keep Unicorn's (uc, offset, width, data) read and
        (uc, offset, width, value, data) write conventions; data is None.
        Older native helpers use the complete guarded Python implementation.
        The returned cache owns the mapping; close() unmaps it while paused.
        """
        if not callable(read_callback) or not callable(write_callback):
            raise TypeError('MMIO read and write callbacks must be callable')
        if uc._arch != UC_ARCH_ARM:
            raise ValueError('Cached MMIO register guards currently require an ARM engine')
        if (type(base) is not int or type(size) is not int or base < 0 or size <= 0
                or base % 0x1000 or size % 0x1000 or base + size > 0x100000000):
            raise ValueError('MMIO mapping must be a valid ARM page-aligned extent')
        cache = CachedMMIORead(uc, base, size, read_callback, write_callback)
        if not self.cached_mmio_available:
            uc.mmio_map(base, size, cache._python_read, None, cache._python_write, None)
            return cache

        @binding.uccallback(uc, binding.MMIO_READ_CFUNC)
        def guarded_read(engine, offset, width, data):
            return cache._read_slow(engine, offset, width)

        @binding.uccallback(uc, binding.MMIO_WRITE_CFUNC)
        def guarded_write(engine, offset, width, value, data):
            cache.disarm()
            write_callback(engine, offset, width, value, None)

        cache._state.read_callback = ctypes.cast(guarded_read, ctypes.c_void_p)
        cache._state.write_callback = ctypes.cast(guarded_write, ctypes.c_void_p)
        cache._state.reg_read = ctypes.cast(binding.uclib.uc_reg_read, ctypes.c_void_p)
        error = binding.uclib.uc_mmio_map(uc._uch, base, size,
            self.library.phoneemu_cached_mmio_read, ctypes.byref(cache._state),
            self.library.phoneemu_cached_mmio_write, ctypes.byref(cache._state))
        if error:
            raise UcError(error)
        # The original binding releases this mapping's retained objects only
        # after mem_unmap succeeds. Keep callbacks, state and library together.
        uc._mmio_callbacks[(base, base + size)] = (guarded_read, guarded_write, cache, self)
        cache.backend = 'native'
        return cache

    cached_mmio_read = map_mmio

    @property
    def filtered_read_available(self):
        return (self.available and hasattr(self.library, 'phoneemu_filtered_memory_read_size')
                and hasattr(self.library, 'phoneemu_filtered_memory_read'))

    def filtered_read_hook(self, uc, callback, *, begin, end, widths=(1, 2, 4), user_data=None):
        """Keep a native read observer with an explicit clean-array fast path.

        Bounds are inclusive, matching Unicorn's hook range convention. Even
        while armed, out-of-range fragments and unapproved widths invoke the
        original guarded callback. In-range unaligned accesses may skip this
        observer only; independent CPU alignment compatibility is unchanged.
        """
        if not callable(callback):
            raise TypeError('Filtered read observer must be callable')
        if (type(begin) is not int or type(end) is not int
                or not 0 <= begin <= end <= 0xFFFFFFFFFFFFFFFF):
            raise ValueError('Filtered read bounds must be an ordered unsigned 64-bit span')
        try:
            widths = tuple(widths)
        except TypeError as error:
            raise ValueError('Filtered read widths must be a nonempty set of access widths') from error
        if (not widths
                or any(type(width) is not int or width not in (1, 2, 4, 8, 16) for width in widths)
                or len(set(widths)) != len(widths)):
            raise ValueError('Filtered read widths must be distinct values from 1, 2, 4, 8 or 16')
        gate = FilteredMemoryReadHook(uc, callback, begin, end, widths, user_data)
        if not self.filtered_read_available:
            gate.hook = uc.hook_add(UC_HOOK_MEM_READ, gate._python, begin=begin, end=end)
            return gate

        @binding.uccallback(uc, binding.HOOK_MEM_ACCESS_CFUNC)
        def guarded(engine, access, address, width, value, unused):
            callback(engine, access, address, width, value, user_data)

        gate._state.callback = ctypes.cast(guarded, ctypes.c_void_p)
        gate.hook = self._register(uc, UC_HOOK_MEM_READ,
            self.library.phoneemu_filtered_memory_read, ctypes.byref(gate._state),
            (gate, guarded), begin=begin, end=end)
        gate.backend = 'native'
        return gate

    filtered_memory_read_hook = filtered_read_hook

    def snapshot(self):
        result = {"requested": self.mode,
                  "backend": "native" if self.available else "python",
                  "alignment": self.alignment,
                  "block_history": "native" if self.history is not None else "python",
                  "pending_code": "native" if self.pending_code_available else "python",
                  "pending_code_group": 'native' if self.pending_group is not None else 'separate',
                  "cached_mmio": "native" if self.cached_mmio_available else "python",
                  "filtered_read": "native" if self.filtered_read_available else "python"}
        if self.path is not None:
            result["library"] = str(self.path)
            result["abi"] = ABI_VERSION
        if self.reason:
            result["fallback_reason"] = self.reason
        if self.history is not None:
            result["total_blocks"] = self.history.total_blocks
        return result
