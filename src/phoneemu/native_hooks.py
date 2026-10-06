"""Optional native observers for the pinned Unicorn 2.1.4 Python binding.

Only cheap host-side filters/ring writes move to C. ARM7 compatibility decoding,
validation, traps, MMIO cancellation and exception propagation remain unchanged.
Missing/incompatible native helpers retain the complete Python implementation.
"""
import bisect
import ctypes
from pathlib import Path
import sys

from unicorn import UcError, UC_ARCH_ARM, UC_HOOK_BLOCK, UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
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


class _SparseCodeNode(ctypes.Structure):
    _fields_ = [('callback', ctypes.c_void_p), ('next', ctypes.c_void_p),
                ('active', ctypes.c_uint32), ('reserved', ctypes.c_uint32)]


class _SparseCodeAddress(ctypes.Structure):
    _fields_ = [('address', ctypes.c_uint64), ('head', ctypes.c_void_p)]


class _SparseCodeState(ctypes.Structure):
    _fields_ = [('addresses', ctypes.c_void_p), ('count', ctypes.c_uint32),
                ('stopped', ctypes.c_uint32), ('meter_enabled', ctypes.c_uint32),
                ('last_size', ctypes.c_uint32), ('entries', ctypes.c_uint64),
                ('last_address', ctypes.c_uint64), ('last_seen_address', ctypes.c_uint64),
                ('last_seen_size', ctypes.c_uint32), ('last_seen_admitted', ctypes.c_uint32)]


class _CachedMMIOState(ctypes.Structure):
    _fields_ = [("read_callback", ctypes.c_void_p), ("write_callback", ctypes.c_void_p),
                ("reg_read", ctypes.c_void_p), ("offset", ctypes.c_uint64),
                ("value", ctypes.c_uint64), ("skipped", ctypes.c_uint64),
                ("remaining", ctypes.c_uint64), ("width", ctypes.c_uint32),
                ("pc", ctypes.c_uint32), ("cpsr", ctypes.c_uint32),
                ("pc_register", ctypes.c_uint32), ("cpsr_register", ctypes.c_uint32),
                ("active", ctypes.c_uint32), ("expected_address", ctypes.c_uint32),
                ("address_register", ctypes.c_uint32), ("address_addend", ctypes.c_int64)]


class _CounterRule(ctypes.Structure):
    _fields_ = [('offset', ctypes.c_uint64), ('addend', ctypes.c_int64),
                ('pc', ctypes.c_uint32), ('cpsr', ctypes.c_uint32),
                ('opcode', ctypes.c_uint32), ('code_size', ctypes.c_uint32),
                ('address_register', ctypes.c_uint32), ('operation', ctypes.c_uint32),
                ('poll_index', ctypes.c_uint32), ('reserved', ctypes.c_uint32)]


class _CounterPoll(ctypes.Structure):
    _fields_ = [('offset', ctypes.c_uint64), ('pc', ctypes.c_uint32),
                ('value', ctypes.c_uint32), ('repeat', ctypes.c_uint32),
                ('valid', ctypes.c_uint32)]


class _CounterRecord(ctypes.Structure):
    _fields_ = [('offset', ctypes.c_uint64), ('pc', ctypes.c_uint32),
                ('cpsr', ctypes.c_uint32), ('value', ctypes.c_uint32),
                ('repeat', ctypes.c_uint32)]


class _CounterMMIOState(ctypes.Structure):
    _fields_ = [('cached', ctypes.c_void_p), ('mem_read', ctypes.c_void_p),
                ('value', ctypes.c_uint32), ('maximum', ctypes.c_uint32),
                ('release_clear_mask', ctypes.c_uint32), ('active', ctypes.c_uint32),
                ('base', ctypes.c_uint32), ('rule_count', ctypes.c_uint32),
                ('poll_count', ctypes.c_uint32), ('record_count', ctypes.c_uint32),
                ('rules', _CounterRule * 128), ('polls', _CounterPoll * 128),
                ('records', _CounterRecord * 64)]


class _RepeatedWriteRule(ctypes.Structure):
    _fields_ = [('offset', ctypes.c_uint64), ('addend', ctypes.c_int64),
                ('value', ctypes.c_uint64), ('pc', ctypes.c_uint32),
                ('cpsr', ctypes.c_uint32), ('opcode', ctypes.c_uint32),
                ('code_size', ctypes.c_uint32), ('address_register', ctypes.c_uint32),
                ('source_register', ctypes.c_uint32), ('enabled', ctypes.c_uint32),
                ('reserved', ctypes.c_uint32)]


class _RepeatedCounterState(ctypes.Structure):
    _fields_ = [('counter', ctypes.c_void_p), ('write_observer', ctypes.c_void_p),
                ('active', ctypes.c_uint32), ('rule_count', ctypes.c_uint32),
                ('staged_offset', ctypes.c_uint64), ('staged_value', ctypes.c_uint64),
                ('staged_pc', ctypes.c_uint32), ('staged_cpsr', ctypes.c_uint32),
                ('staged', ctypes.c_uint32), ('fragment_error', ctypes.c_uint32),
                ('rules', _RepeatedWriteRule * 16)]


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
    if (hasattr(library, 'phoneemu_sparse_code_filter')
            and hasattr(library, 'phoneemu_sparse_code_size')):
        library.phoneemu_sparse_code_size.argtypes = []
        library.phoneemu_sparse_code_size.restype = ctypes.c_uint32
        if library.phoneemu_sparse_code_size() != ctypes.sizeof(_SparseCodeState):
            raise ValueError('native sparse-code layout differs; rebuild the helper')
        library.phoneemu_sparse_code_filter.argtypes = [ctypes.c_void_p, ctypes.c_uint64,
            ctypes.c_uint32, ctypes.c_void_p]
        library.phoneemu_sparse_code_filter.restype = None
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
    counter_exports = ('phoneemu_counter_mmio_size', 'phoneemu_counter_mmio_read',
                       'phoneemu_counter_mmio_write')
    if all(hasattr(library, name) for name in counter_exports):
        library.phoneemu_counter_mmio_size.argtypes = []
        library.phoneemu_counter_mmio_size.restype = ctypes.c_uint32
        if library.phoneemu_counter_mmio_size() != ctypes.sizeof(_CounterMMIOState):
            raise ValueError('native counter-MMIO layout differs; rebuild the helper')
        library.phoneemu_counter_mmio_read.argtypes = [ctypes.c_void_p, ctypes.c_uint64,
                                                      ctypes.c_uint32, ctypes.c_void_p]
        library.phoneemu_counter_mmio_read.restype = ctypes.c_uint64
        library.phoneemu_counter_mmio_write.argtypes = [ctypes.c_void_p, ctypes.c_uint64,
            ctypes.c_uint32, ctypes.c_uint64, ctypes.c_void_p]
        library.phoneemu_counter_mmio_write.restype = None
        if hasattr(library, 'phoneemu_counter_mmio_clear_polls'):
            library.phoneemu_counter_mmio_clear_polls.argtypes = [ctypes.c_void_p]
            library.phoneemu_counter_mmio_clear_polls.restype = None
    repeated_exports = ('phoneemu_repeated_counter_size', 'phoneemu_repeated_counter_read',
                        'phoneemu_repeated_counter_write', 'phoneemu_repeated_store_filter')
    if all(hasattr(library, name) for name in repeated_exports):
        library.phoneemu_repeated_counter_size.argtypes = []
        library.phoneemu_repeated_counter_size.restype = ctypes.c_uint32
        if library.phoneemu_repeated_counter_size() != ctypes.sizeof(_RepeatedCounterState):
            raise ValueError('native repeated-write layout differs; rebuild the helper')
        library.phoneemu_repeated_counter_read.argtypes = [ctypes.c_void_p, ctypes.c_uint64,
                                                         ctypes.c_uint32, ctypes.c_void_p]
        library.phoneemu_repeated_counter_read.restype = ctypes.c_uint64
        library.phoneemu_repeated_counter_write.argtypes = [ctypes.c_void_p, ctypes.c_uint64,
            ctypes.c_uint32, ctypes.c_uint64, ctypes.c_void_p]
        library.phoneemu_repeated_counter_write.restype = None
        library.phoneemu_repeated_store_filter.argtypes = [ctypes.c_void_p, ctypes.c_int,
            ctypes.c_uint64, ctypes.c_int, ctypes.c_int64, ctypes.c_void_p]
        library.phoneemu_repeated_store_filter.restype = None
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
        self._sparse_meter = None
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
                if self._sparse_meter is not None:
                    self._sparse_meter.publish_stopped(address, size)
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
                if self._sparse_meter is not None:
                    self._sparse_meter.publish_stopped(address, size)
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


class SparseCodeHandle:
    """Opaque exact-address registration; delete through its owning engine."""
    def __init__(self, owner, node):
        self.owner, self.node = owner, node

    @property
    def active(self):
        return bool(self.node.active)

    def close(self):
        self.node.active = 0


class SparseCodeHooks:
    """Explicit exact-address observers before later ordinary code observers.

    A sorted native address table replaces Unicorn's linear hook-list scan.
    Stable nodes preserve live deletion and registration order at each PC.
    Stops must use the supplied live emu_stop method, as in PendingCodeGroup;
    cached/class/direct native stop bypasses are outside this opt-in contract.
    Recursive emu_start and whole-dispatcher close during a callback are
    rejected. Host instruction admission meters are optional and do not claim
    committed instructions. No CPU instructions or device state are replaced.
    """
    ADDRESS_LIMIT = 1024
    CALLBACK_LIMIT = 4096

    def __init__(self, helper, uc):
        self.helper, self.uc = helper, uc
        self._table = (_SparseCodeAddress * self.ADDRESS_LIMIT)()
        self._state = _SparseCodeState(addresses=ctypes.addressof(self._table))
        self._pcs, self._nodes, self._callbacks = [], [], []
        self._heads, self._tails = {}, {}
        self._dispatching = False
        self.hook = helper._register(uc, UC_HOOK_CODE,
            helper.library.phoneemu_sparse_code_filter, ctypes.byref(self._state), (self,))
        self._original_add, self._original_del = uc.hook_add, uc.hook_del
        self._missing = object()
        self._saved_add = uc.__dict__.get('hook_add', self._missing)
        self._saved_del = uc.__dict__.get('hook_del', self._missing)

        def added(htype, callback, user_data=None, begin=1, end=0, aux1=0, aux2=0):
            # Match the public Unicorn signature, including argument errors;
            # an exact-PC fast path must not discard unknown/duplicate args.
            if (htype == UC_HOOK_CODE and type(begin) is int and type(end) is int
                    and begin == end and 0 <= begin <= 0xFFFFFFFFFFFFFFFF):
                return self.add(begin, callback, user_data)
            return self._original_add(htype, callback, user_data, begin, end, aux1, aux2)

        def deleted(handle):
            if isinstance(handle, SparseCodeHandle):
                if handle.owner is not self:
                    raise ValueError('Sparse code handle belongs to another engine')
                handle.close()
                return
            return self._original_del(handle)

        self._added, self._deleted = added, deleted
        uc.hook_add, uc.hook_del = added, deleted

    def add(self, address, callback, user_data=None):
        if self.hook is None:
            raise RuntimeError('Cannot add to a closed sparse-code dispatcher')
        if not callable(callback):
            raise TypeError('Sparse code callback must be callable')
        if type(address) is not int or not 0 <= address <= 0xFFFFFFFFFFFFFFFF:
            raise ValueError('Sparse code address must fit u64')
        if len(self._nodes) >= self.CALLBACK_LIMIT:
            raise ValueError('Sparse dispatcher callback limit reached')
        if address not in self._heads and len(self._pcs) >= self.ADDRESS_LIMIT:
            raise ValueError('Sparse dispatcher address limit reached')
        node = _SparseCodeNode(active=1)

        @binding.uccallback(self.uc, binding.HOOK_CODE_CFUNC)
        def guarded(engine, pc, size, unused):
            if self._dispatching:
                self._state.stopped = 1
                self.publish_stopped(pc, size)
                raise RuntimeError('Reentrant sparse-code dispatch is unsupported')
            missing = object()
            saved_stop = engine.__dict__.get('emu_stop', missing)
            saved_start = engine.__dict__.get('emu_start', missing)
            original_stop = engine.emu_stop
            def stopped():
                self._state.stopped = 1
                self.publish_stopped(pc, size)
                return original_stop()
            def reject_reentry(*args, **kwargs):
                raise RuntimeError('Recursive emu_start during sparse-code dispatch is unsupported')
            engine.emu_stop, engine.emu_start = stopped, reject_reentry
            self._dispatching = True
            try:
                callback(engine, pc, size, user_data)
            except BaseException:
                self._state.stopped = 1
                self.publish_stopped(pc, size)
                raise
            finally:
                for name, wrapper, saved in (
                        ('emu_stop', stopped, saved_stop),
                        ('emu_start', reject_reentry, saved_start)):
                    if engine.__dict__.get(name) is wrapper:
                        if saved is missing:
                            delattr(engine, name)
                        else:
                            setattr(engine, name, saved)
                self._dispatching = False

        node.callback = ctypes.cast(guarded, ctypes.c_void_p)
        if address in self._heads:
            self._tails[address].next = ctypes.addressof(node)
        else:
            self._heads[address] = node
            bisect.insort(self._pcs, address)
            for index, pc in enumerate(self._pcs):
                self._table[index] = _SparseCodeAddress(pc, ctypes.addressof(self._heads[pc]))
            self._state.count = len(self._pcs)
        self._tails[address] = node
        self._nodes.append(node)
        self._callbacks.append(guarded)
        return SparseCodeHandle(self, node)

    @property
    def instruction_entries(self):
        return self._state.entries

    def reset_meter(self, *, enabled=True):
        if type(enabled) is not bool:
            raise ValueError('Sparse admission meter selection must be boolean')
        self._state.meter_enabled = enabled
        self._state.entries = self._state.last_address = self._state.last_size = 0
        self._state.last_seen_address = self._state.last_seen_size = 0
        self._state.last_seen_admitted = 0

    def publish_stopped(self, address, size):
        if self._state.meter_enabled:
            self._state.last_seen_address, self._state.last_seen_size = address, size
            self._state.last_seen_admitted = 0

    def meter_snapshot(self):
        state = self._state
        return dict(enabled=bool(state.meter_enabled), entries=state.entries,
            last_address=state.last_address, last_size=state.last_size,
            last_seen_address=state.last_seen_address, last_seen_size=state.last_seen_size,
            last_seen_admitted=bool(state.last_seen_admitted),
            meaning='preinstruction admissions; later MMIO/CPU aborts require reconciliation')

    def close(self):
        if self._dispatching:
            raise RuntimeError('Cannot close sparse-code dispatcher during dispatch')
        if self.hook is None:
            return
        for node in self._nodes:
            node.active = 0
        self._original_del(self.hook)
        self.hook = None
        for name, wrapper, saved in (
                ('hook_add', self._added, self._saved_add),
                ('hook_del', self._deleted, self._saved_del)):
            if self.uc.__dict__.get(name) is wrapper:
                if saved is self._missing:
                    delattr(self.uc, name)
                else:
                    setattr(self.uc, name, saved)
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


class CounterMMIORead(CachedMMIORead):
    """Opt-in, bounded counter transactions at proved single-load contexts.

    The board supplies register policy, original instruction evidence and the
    diagnostic drain. This generic helper only implements increment, peek and
    saturating decrement of a live unsigned scalar. Every other transaction
    uses the existing guarded callback. No clock or phone address is implied.
    """
    INCREMENT, DECREMENT, PEEK = 1, 2, 3

    def __init__(self, uc, base, size, read_callback, write_callback):
        super().__init__(uc, base, size, read_callback, write_callback)
        self.counter = _CounterMMIOState(cached=ctypes.addressof(self._state),
            mem_read=ctypes.cast(binding.uclib.uc_mem_read, ctypes.c_void_p),
            base=base, maximum=0xFFFF)
        self.before_slow = None
        self._native_clear_polls = None

    @property
    def pending_reads(self):
        return self.counter.record_count

    @property
    def pending_transactions(self):
        return self.counter.record_count

    def begin_counter(self):
        if self.closed:
            raise RuntimeError('Cannot arm a closed MMIO counter')
        self.counter.active = int(self.backend == 'native')

    def end_counter(self):
        self.counter.active = 0

    def clear_counter_polls(self):
        if self._native_clear_polls is not None:
            self._native_clear_polls(ctypes.byref(self.counter))
            return
        for index in range(min(self.counter.poll_count, len(self.counter.polls))):
            self.counter.polls[index].valid = 0

    def learn_counter(self, *, offset, pc, cpsr, code, address_register,
                      address_addend, operation, value, repeat):
        """Publish a board-proved load after its ordinary callback succeeded."""
        if (type(offset) is not int or offset < 0 or offset + 2 > self.size or offset % 2
                or type(pc) is not int or not 0 <= pc <= 0xFFFFFFFF
                or type(cpsr) is not int or not 0 <= cpsr <= 0xFFFFFFFF
                or not isinstance(code, bytes) or len(code) != (2 if cpsr & 32 else 4)
                or pc % len(code)
                or address_register not in _ARM_ADDRESS_REGISTERS
                or address_register == UC_ARM_REG_PC
                or type(address_addend) is not int or not -(1 << 31) <= address_addend < 1 << 31
                or operation not in (self.INCREMENT, self.DECREMENT, self.PEEK)
                or type(value) is not int or not 0 <= value <= self.counter.maximum
                or type(repeat) is not int or not 1 <= repeat <= 0xFFFFFFFF):
            raise ValueError('Counter MMIO requires an aligned, bounded proved load context')
        # Independently constrain the opcode; an arbitrary supplied instruction
        # cannot turn a fragmented or multiple load into a scalar transaction.
        opcode = int.from_bytes(code, 'little')
        if cpsr & 32:
            valid = opcode & 0xF800 == 0x8800
            rn, rd = (opcode >> 3) & 7, opcode & 7
            displacement = ((opcode >> 6) & 31) * 2
        else:
            valid = opcode & 0xFFF00FFF == 0xE1D000B0
            rn, rd = (opcode >> 16) & 15, (opcode >> 12) & 15
            valid = valid and rn != 15 and rd != 15
            displacement = 0
        register = ([getattr(arm_const, f'UC_ARM_REG_R{n}') for n in range(13)]
                    + [arm_const.UC_ARM_REG_SP, arm_const.UC_ARM_REG_LR, UC_ARM_REG_PC])[rn]
        if not valid or register != address_register or displacement != address_addend:
            raise ValueError('Counter MMIO instruction does not prove its address operand')
        state = self.counter
        poll_index = next((i for i in range(state.poll_count)
            if state.polls[i].pc == pc and state.polls[i].offset == offset), None)
        if poll_index is None:
            if state.poll_count == len(state.polls):
                return False
            poll_index = state.poll_count
            state.poll_count += 1
        state.polls[poll_index] = _CounterPoll(offset, pc, value, repeat, 1)
        rule_index = next((i for i in range(state.rule_count)
            if state.rules[i].pc == pc and state.rules[i].cpsr == cpsr
                and state.rules[i].offset == offset), None)
        if rule_index is None:
            if state.rule_count == len(state.rules):
                return False
            rule_index = state.rule_count
            state.rule_count += 1
        state.rules[rule_index] = _CounterRule(offset, address_addend, pc, cpsr,
            opcode, len(code), address_register, operation, poll_index, 0)
        return True

    def drain_counter(self):
        # Ordinary counter mappers publish reads only. The separately opted-in
        # repeated-store wrapper marks no-effect writes with repeat=0 in this
        # same ordered ring, preserving read/write chronology at each drain.
        state = self.counter
        rows = [(entry.offset, entry.pc, entry.cpsr, entry.value, entry.repeat)
                for entry in state.records[:state.record_count]]
        state.record_count = 0
        return rows

    def _read_slow(self, uc, offset, width):
        try:
            if self.before_slow is not None:
                self.before_slow()
        except BaseException as error:
            if uc._hook_exception is None:
                uc._hook_exception = error
            uc.emu_stop()
            return 0
        return super()._read_slow(uc, offset, width)

    def close(self):
        self.end_counter()
        if self.before_slow is not None:
            self.before_slow()
        super().close()


class RepeatedCounterMMIO(CounterMMIORead):
    """Optional caller-proved no-effect STRH filtering; no register policy.

    Rules must follow a successful ordinary write. The owning device verifies
    its retained value, revokes proofs on direct/overlapping mutations, and
    drains write rows alongside counter reads before observations and saves.
    Every original store executes; this helper only avoids redundant callbacks.
    """

    def __init__(self, *args):
        super().__init__(*args)
        self.repeated = _RepeatedCounterState(counter=ctypes.addressof(self.counter))
        self.repeated_enabled = False
        self._store_hook = None
        self._store_callback = None
        self._helper = None

    def _check_fragment_error(self):
        if self.repeated.fragment_error:
            self.repeated.fragment_error = 0
            self.repeated.staged = 0
            raise RuntimeError('Repeated MMIO store has an unmatched architectural transaction')

    def install_write_hook(self, callback, *, begin, end):
        """Pair architectural-width observation with one exact MMIO fragment.

        A generic bus opts in explicitly instead of installing its ordinary
        UC_HOOK_MEM_WRITE callback. Misses use that callback unchanged; accepted
        stores stage their sole aligned fragment without a Python transaction.
        """
        if self._store_hook is not None or self._helper is None:
            raise RuntimeError('Repeated MMIO store observer requires one native mapper')

        @binding.uccallback(self.uc, binding.HOOK_MEM_ACCESS_CFUNC)
        def guarded(engine, access, address, width, value, unused):
            self._check_fragment_error()
            callback(engine, access, address, width, value, None)
        self._store_callback = guarded
        self.repeated.write_observer = ctypes.cast(guarded, ctypes.c_void_p)
        self._store_hook = self._helper._register(self.uc, UC_HOOK_MEM_WRITE,
            self._helper.library.phoneemu_repeated_store_filter,
            ctypes.byref(self.repeated), (self, guarded), begin=begin, end=end)
        return self._store_hook

    @property
    def pending_reads(self):
        return sum(bool(row.repeat) for row in self.counter.records[:self.counter.record_count])

    def begin_counter(self):
        super().begin_counter()
        self.repeated.active = int(self.counter.active and self.repeated_enabled
                                   and self._store_hook is not None)

    def end_counter(self):
        self.repeated.active = 0
        super().end_counter()
        if self.repeated.staged:
            raise RuntimeError('Repeated MMIO store did not consume its architectural transaction')

    def clear_repeated_writes(self, *, offset=None, width=None):
        if offset is None and width is None:
            if self.repeated.staged:
                self.repeated.fragment_error = 1
            self.repeated.active = 0
            self.repeated.rule_count = 0
            return
        if (type(offset) is not int or type(width) is not int or offset < 0
                or width <= 0 or offset + width > self.size):
            raise ValueError('Repeated-write invalidation requires a mapped span')
        if (self.repeated.staged and offset < self.repeated.staged_offset + 2
                and self.repeated.staged_offset < offset + width):
            self.repeated.fragment_error = 1
        for rule in self.repeated.rules[:self.repeated.rule_count]:
            if offset < rule.offset + 2 and rule.offset < offset + width:
                rule.enabled = 0

    def learn_repeated_write(self, *, offset, pc, cpsr, code, address_register,
                             address_addend, source_register, value):
        if (type(offset) is not int or offset < 0 or offset + 2 > self.size or offset % 2
                or type(pc) is not int or not 0 <= pc <= 0xFFFFFFFF
                or type(cpsr) is not int or not 0 <= cpsr <= 0xFFFFFFFF
                or not isinstance(code, bytes) or len(code) != (2 if cpsr & 32 else 4)
                or pc % len(code)
                or address_register not in _ARM_ADDRESS_REGISTERS
                or source_register not in _ARM_ADDRESS_REGISTERS
                or address_register == UC_ARM_REG_PC or source_register == UC_ARM_REG_PC
                or type(address_addend) is not int or not 0 <= address_addend <= 62
                or type(value) is not int or not 0 <= value <= 0xFFFF):
            raise ValueError('Repeated MMIO requires a bounded proved halfword store')
        opcode = int.from_bytes(code, 'little')
        if cpsr & 32:
            valid = opcode & 0xF800 == 0x8000
            rn, rd = (opcode >> 3) & 7, opcode & 7
            displacement = ((opcode >> 6) & 31) * 2
        else:
            valid = opcode & 0xFFF00FFF == 0xE1C000B0
            rn, rd = (opcode >> 16) & 15, (opcode >> 12) & 15
            valid = valid and rn != 15 and rd != 15
            displacement = 0
        registers = ([getattr(arm_const, f'UC_ARM_REG_R{n}') for n in range(13)]
                     + [arm_const.UC_ARM_REG_SP, arm_const.UC_ARM_REG_LR, UC_ARM_REG_PC])
        if (not valid or registers[rn] != address_register
                or registers[rd] != source_register or displacement != address_addend):
            raise ValueError('Repeated MMIO instruction does not prove its store operands')
        state = self.repeated
        index = next((i for i in range(state.rule_count) if state.rules[i].offset == offset
                      and state.rules[i].pc == pc and state.rules[i].cpsr == cpsr), None)
        if index is None:
            # Revoked contexts carry no live proof. Reuse their bounded slots
            # only after the new store's opcode/operands passed validation.
            index = next((i for i in range(state.rule_count) if not state.rules[i].enabled), None)
        if index is None:
            if state.rule_count == len(state.rules):
                return False
            index = state.rule_count
            state.rule_count += 1
        state.rules[index] = _RepeatedWriteRule(offset, address_addend, value, pc, cpsr,
            opcode, len(code), address_register, source_register, 1, 0)
        return True

    def close(self):
        super().close()
        if self._store_hook is not None:
            self.uc.hook_del(self._store_hook)
            self._store_hook = None
            self._store_callback = None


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
        self.sparse_code = None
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

    @property
    def sparse_code_available(self):
        return (self.available and hasattr(self.library, 'phoneemu_sparse_code_filter')
                and hasattr(self.library, 'phoneemu_sparse_code_size'))

    def enable_sparse_code_hooks(self, uc):
        """Opt in before exact-PC registration; old helpers retain ordinary hooks."""
        if self.sparse_code is not None:
            raise RuntimeError('Sparse-code dispatcher is already installed')
        if not self.sparse_code_available:
            return None
        self.sparse_code = SparseCodeHooks(self, uc)
        if self.pending_group is not None:
            self.pending_group._sparse_meter = self.sparse_code
        return self.sparse_code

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
    def counter_mmio_available(self):
        return self.cached_mmio_available and all(hasattr(self.library, name) for name in (
            'phoneemu_counter_mmio_size', 'phoneemu_counter_mmio_read',
            'phoneemu_counter_mmio_write'))

    @property
    def repeated_counter_available(self):
        return self.counter_mmio_available and all(hasattr(self.library, name) for name in (
            'phoneemu_repeated_counter_size', 'phoneemu_repeated_counter_read',
            'phoneemu_repeated_counter_write', 'phoneemu_repeated_store_filter'))

    def map_repeated_counter_mmio(self, uc, base, size, read_callback, write_callback):
        """Separate opt-in mapper; an older DLL retains the ordinary counter path."""
        return self.map_counter_mmio(uc, base, size, read_callback, write_callback,
                                     _repeat_writes=self.repeated_counter_available)

    def map_counter_mmio(self, uc, base, size, read_callback, write_callback, *, _repeat_writes=False):
        """Explicit opt-in mapper; ordinary map_mmio and other devices are unchanged."""
        if not self.counter_mmio_available and self.mode != 'python':
            # Optional extension absence must not discard an older helper's
            # established unchanged-value DSP cache on a normal phone launch.
            return self.map_mmio(uc, base, size, read_callback, write_callback)
        if not callable(read_callback) or not callable(write_callback):
            raise TypeError('MMIO read and write callbacks must be callable')
        if uc._arch != UC_ARCH_ARM:
            raise ValueError('Counter MMIO register guards require an ARM engine')
        if (type(base) is not int or type(size) is not int or base < 0 or size <= 0
                or base % 0x1000 or size % 0x1000 or base + size > 0x100000000):
            raise ValueError('MMIO mapping must be a valid ARM page-aligned extent')
        cache_class = RepeatedCounterMMIO if _repeat_writes else CounterMMIORead
        cache = cache_class(uc, base, size, read_callback, write_callback)
        if not self.counter_mmio_available:
            uc.mmio_map(base, size, cache._python_read, None, cache._python_write, None)
            return cache
        cache._native_clear_polls = getattr(self.library, 'phoneemu_counter_mmio_clear_polls', None)

        @binding.uccallback(uc, binding.MMIO_READ_CFUNC)
        def guarded_read(engine, offset, width, data):
            return cache._read_slow(engine, offset, width)

        @binding.uccallback(uc, binding.MMIO_WRITE_CFUNC)
        def guarded_write(engine, offset, width, value, data):
            if _repeat_writes:
                cache._check_fragment_error()
            if cache.before_slow is not None:
                cache.before_slow()
            cache.disarm()
            cache.clear_counter_polls()
            write_callback(engine, offset, width, value, None)

        cache._state.read_callback = ctypes.cast(guarded_read, ctypes.c_void_p)
        cache._state.write_callback = ctypes.cast(guarded_write, ctypes.c_void_p)
        cache._state.reg_read = ctypes.cast(binding.uclib.uc_reg_read, ctypes.c_void_p)
        read_function, write_function, context = (
            (self.library.phoneemu_repeated_counter_read,
             self.library.phoneemu_repeated_counter_write, ctypes.byref(cache.repeated))
            if _repeat_writes else (self.library.phoneemu_counter_mmio_read,
                                   self.library.phoneemu_counter_mmio_write, ctypes.byref(cache.counter)))
        error = binding.uclib.uc_mmio_map(uc._uch, base, size,
                                        read_function, context, write_function, context)
        if error:
            raise UcError(error)
        uc._mmio_callbacks[(base, base + size)] = (guarded_read, guarded_write, cache, self)
        cache.backend = 'native'
        if _repeat_writes:
            cache._helper = self
        return cache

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
                  "sparse_code": 'native' if self.sparse_code is not None else 'separate',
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
