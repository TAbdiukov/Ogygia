"""Optional native observers for the pinned Unicorn 2.1.4 Python binding.

Only cheap host-side filters/ring writes move to C. ARM7 compatibility decoding,
validation, traps, MMIO cancellation and exception propagation remain unchanged.
Missing/incompatible native helpers retain the complete Python implementation.
"""
import bisect
import ctypes
from pathlib import Path
import struct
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


def _callback_kind(callback, default='observer'):
    """Capture an explicit board observer promise at registration.

    A board callback publishes diagnostics but cannot mutate the device-clock,
    latch, routing or trace policies protected by the owner's native proofs.
    Unannotated external callbacks always retain conservative observation.
    """
    return 'board' if getattr(callback, '_phoneemu_callback_kind', None) == 'board' else default


class _BlockEntry(ctypes.Structure):
    _fields_ = [("address", ctypes.c_uint64), ("size", ctypes.c_uint32)]


class MemoryByteProof(ctypes.Structure):
    _fields_ = [('actual', ctypes.c_void_p), ('expected', ctypes.c_void_p),
                ('size', ctypes.c_uint64)]


class _BlockRing(ctypes.Structure):
    _fields_ = [("total", ctypes.c_uint64), ("next", ctypes.c_uint32),
                ("count", ctypes.c_uint32), ("entries", _BlockEntry * 32)]


class _PendingCodeState(ctypes.Structure):
    _fields_ = [("callback", ctypes.c_void_p), ("active", ctypes.c_uint32)]


class _PendingGroupState(ctypes.Structure):
    _fields_ = [('active', ctypes.c_uint32), ('count', ctypes.c_uint32),
                ('stopped', ctypes.c_uint32), ('reserved', ctypes.c_uint32),
                ('callbacks', ctypes.c_void_p * 32)]


class _PendingSparseState(_PendingGroupState):
    _fields_ = [('tail_callback', ctypes.c_void_p), ('tail_context', ctypes.c_void_p)]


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


class _SparseCodeHashState(_SparseCodeState):
    _fields_ = [('buckets', ctypes.c_void_p)]


class _CachedMMIOState(ctypes.Structure):
    _fields_ = [("read_callback", ctypes.c_void_p), ("write_callback", ctypes.c_void_p),
                ("reg_read", ctypes.c_void_p), ("offset", ctypes.c_uint64),
                ("value", ctypes.c_uint64), ("skipped", ctypes.c_uint64),
                ("remaining", ctypes.c_uint64), ("width", ctypes.c_uint32),
                ("pc", ctypes.c_uint32), ("cpsr", ctypes.c_uint32),
                ("pc_register", ctypes.c_uint32), ("cpsr_register", ctypes.c_uint32),
                ("active", ctypes.c_uint32), ("expected_address", ctypes.c_uint32),
                ("address_register", ctypes.c_uint32), ("address_addend", ctypes.c_int64)]


class MMIOTransactionState(ctypes.Structure):
    _fields_ = [('mode', ctypes.c_uint32), ('reserved', ctypes.c_uint32),
                ('device', ctypes.c_uint64), ('next', ctypes.c_uint64), ('end', ctypes.c_uint64)]


class _FragmentTransportState(ctypes.Structure):
    _fields_ = [('cached', ctypes.c_void_p), ('counter', ctypes.c_void_p),
                ('transaction', ctypes.c_void_p), ('fallback', ctypes.c_void_p),
                ('device', ctypes.c_uint64), ('base', ctypes.c_uint64),
                ('consumed', ctypes.c_uint64)]


class _TransportCachedMMIOState(_CachedMMIOState):
    _fields_ = [('fragment', ctypes.c_void_p)]


class _PassiveWriteRule(ctypes.Structure):
    _fields_ = [('addend', ctypes.c_int64), ('pc', ctypes.c_uint32),
                ('cpsr', ctypes.c_uint32), ('opcode', ctypes.c_uint32),
                ('code_size', ctypes.c_uint32), ('address_register', ctypes.c_uint32),
                ('source_register', ctypes.c_uint32)]


class _PassiveWriteRecord(ctypes.Structure):
    _fields_ = [('address', ctypes.c_uint64), ('time', ctypes.c_uint64),
                ('pc', ctypes.c_uint32), ('cpsr', ctypes.c_uint32),
                ('value', ctypes.c_uint32), ('width', ctypes.c_uint32)]


class _PassiveWriteState(ctypes.Structure):
    _fields_ = [('fragment', ctypes.c_void_p), ('peer', ctypes.c_void_p),
                ('fallback', ctypes.c_void_p), ('mem_read', ctypes.c_void_p),
                ('guard', ctypes.c_void_p), ('address', ctypes.c_uint64),
                ('remaining', ctypes.c_uint64), ('time', ctypes.c_uint64),
                ('accepted', ctypes.c_uint64), ('guard_value', ctypes.c_uint32),
                ('active', ctypes.c_uint32), ('rule_count', ctypes.c_uint32),
                ('record_count', ctypes.c_uint32), ('peer_suspended', ctypes.c_uint32),
                ('peer_was_active', ctypes.c_uint32), ('rules', _PassiveWriteRule * 16),
                ('records', _PassiveWriteRecord * 256)]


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


_COUNTER_RECORD = struct.Struct('<QIIII')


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


class _ScalarReadRule(ctypes.Structure):
    _fields_ = [('offset', ctypes.c_uint64), ('addend', ctypes.c_int64),
                ('pc', ctypes.c_uint32), ('cpsr', ctypes.c_uint32),
                ('opcode', ctypes.c_uint32), ('code_size', ctypes.c_uint32),
                ('address_register', ctypes.c_uint32), ('value', ctypes.c_uint32),
                ('poll_index', ctypes.c_uint32), ('flags', ctypes.c_uint32)]


class _ScalarRepeatedState(ctypes.Structure):
    _fields_ = [('repeated', ctypes.c_void_p), ('active', ctypes.c_uint32),
                ('rule_count', ctypes.c_uint32), ('rules', _ScalarReadRule * 128)]


class _LiveScalarRepeatedState(_ScalarRepeatedState):
    _fields_ = [('sources', ctypes.c_void_p * 128), ('shifts', ctypes.c_uint32 * 128)]


class _ScalarValue(ctypes.Structure):
    _fields_ = [('offset', ctypes.c_uint64), ('value', ctypes.c_uint32),
                ('reserved', ctypes.c_uint32)]


class _NativeCodeEntry(ctypes.Structure):
    _fields_ = [('callback', ctypes.c_void_p), ('context', ctypes.c_void_p),
                ('prior_python', ctypes.c_uint32), ('reserved', ctypes.c_uint32)]


class _CommittedPollState(ctypes.Structure):
    _fields_ = [('scalar', ctypes.c_void_p), ('group', ctypes.c_void_p),
                ('sparse', ctypes.c_void_p), ('stop', ctypes.c_void_p),
                ('fallback', ctypes.c_void_p), ('slot_mask', ctypes.c_uint32),
                ('active', ctypes.c_uint32), ('pending', ctypes.c_uint32),
                ('accepted', ctypes.c_uint32), ('committed', ctypes.c_uint32),
                ('fallback_used', ctypes.c_uint32), ('error', ctypes.c_uint32),
                ('pc', ctypes.c_uint32), ('successor', ctypes.c_uint32),
                ('address', ctypes.c_uint32), ('address_register', ctypes.c_uint32),
                ('addend', ctypes.c_int64), ('result_register', ctypes.c_uint32),
                ('cpsr_mask', ctypes.c_uint32), ('cpsr_value', ctypes.c_uint32),
                ('read_cpsr', ctypes.c_uint32), ('code_size', ctypes.c_uint32),
                ('poll_index', ctypes.c_uint32), ('write_pending', ctypes.c_uint32),
                ('code', ctypes.c_ubyte * 16), ('epoch', ctypes.c_uint64),
                ('read_epoch', ctypes.c_uint64), ('write_next', ctypes.c_uint64),
                ('write_end', ctypes.c_uint64)]


class RequestLatchValues(ctypes.Structure):
    """Shared device state; the board retains its existing Python properties."""
    _fields_ = [('requested', ctypes.c_uint32), ('word', ctypes.c_uint32),
                ('due_valid', ctypes.c_uint32), ('reserved', ctypes.c_uint32),
                ('due', ctypes.c_uint64)]


class _RequestLatchState(ctypes.Structure):
    _fields_ = [('poll', ctypes.c_void_p), ('values', ctypes.c_void_p),
                ('request_offset', ctypes.c_uint64), ('status_offset', ctypes.c_uint64),
                ('ticks', ctypes.c_uint64), ('delay', ctypes.c_uint64),
                ('active', ctypes.c_uint32), ('allow_wait', ctypes.c_uint32),
                ('rule_count', ctypes.c_uint32), ('staged', ctypes.c_uint32),
                ('fragment_error', ctypes.c_uint32), ('reserved', ctypes.c_uint32),
                ('staged_offset', ctypes.c_uint64), ('staged_value', ctypes.c_uint64),
                ('rules', _RepeatedWriteRule * 16)]


class _BitMaskRule(ctypes.Structure):
    _fields_ = [('store', _RepeatedWriteRule), ('shadow', ctypes.c_void_p),
                ('operation', ctypes.c_uint32), ('shift', ctypes.c_uint32),
                ('allowed_mask', ctypes.c_uint32), ('reserved', ctypes.c_uint32)]


class _BitMaskRecord(ctypes.Structure):
    _fields_ = [(name, ctypes.c_uint32) for name in (
        'old_mask', 'new_mask', 'pending', 'routes', 'status', 'release_clear_mask')]


class _BitMaskState(ctypes.Structure):
    _fields_ = [('latch', ctypes.c_void_p), ('mask', ctypes.c_void_p),
                ('pending', ctypes.c_void_p), ('routes', ctypes.c_void_p),
                ('status', ctypes.c_void_p), ('input_mask', ctypes.c_uint32),
                ('primary_clear_bit', ctypes.c_uint32), ('routed_clear_bit', ctypes.c_uint32),
                ('live_reads', ctypes.c_uint32), ('active', ctypes.c_uint32),
                ('rule_count', ctypes.c_uint32), ('staged', ctypes.c_uint32),
                ('fragment_error', ctypes.c_uint32), ('staged_pc', ctypes.c_uint32),
                ('staged_cpsr', ctypes.c_uint32), ('staged_offset', ctypes.c_uint64),
                ('staged_value', ctypes.c_uint64), ('rules', _BitMaskRule * 16),
                ('records', _BitMaskRecord * 64)]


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
    if hasattr(library, 'phoneemu_repeated_store_publication'):
        library.phoneemu_repeated_store_publication.argtypes = []
        library.phoneemu_repeated_store_publication.restype = ctypes.c_uint32
        library._phoneemu_repeated_at_store = library.phoneemu_repeated_store_publication() == 1
    if (hasattr(library, 'phoneemu_memory_byte_proof_size')
            and hasattr(library, 'phoneemu_memory_first_mismatch')):
        library.phoneemu_memory_byte_proof_size.argtypes = []
        library.phoneemu_memory_byte_proof_size.restype = ctypes.c_uint32
        if library.phoneemu_memory_byte_proof_size() != ctypes.sizeof(MemoryByteProof):
            raise ValueError('native memory-byte proof layout differs; rebuild the helper')
        library.phoneemu_memory_first_mismatch.argtypes = [
            ctypes.POINTER(MemoryByteProof), ctypes.c_uint32]
        library.phoneemu_memory_first_mismatch.restype = ctypes.c_uint32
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
    library._phoneemu_pending_sparse_layout = False
    if all(hasattr(library, name) for name in (
            'phoneemu_pending_sparse_size', 'phoneemu_pending_sparse_filter')):
        library.phoneemu_pending_sparse_size.argtypes = []
        library.phoneemu_pending_sparse_size.restype = ctypes.c_uint32
        if library.phoneemu_pending_sparse_size() == ctypes.sizeof(_PendingSparseState):
            library._phoneemu_pending_sparse_layout = True
            library.phoneemu_pending_sparse_filter.argtypes = [ctypes.c_void_p, ctypes.c_uint64,
                ctypes.c_uint32, ctypes.c_void_p]
            library.phoneemu_pending_sparse_filter.restype = None
    if (hasattr(library, 'phoneemu_sparse_code_filter')
            and hasattr(library, 'phoneemu_sparse_code_size')):
        library.phoneemu_sparse_code_size.argtypes = []
        library.phoneemu_sparse_code_size.restype = ctypes.c_uint32
        if library.phoneemu_sparse_code_size() != ctypes.sizeof(_SparseCodeState):
            raise ValueError('native sparse-code layout differs; rebuild the helper')
        library.phoneemu_sparse_code_filter.argtypes = [ctypes.c_void_p, ctypes.c_uint64,
            ctypes.c_uint32, ctypes.c_void_p]
        library.phoneemu_sparse_code_filter.restype = None
    if (hasattr(library, 'phoneemu_sparse_code_hash_filter')
            and hasattr(library, 'phoneemu_sparse_code_hash_size')):
        library.phoneemu_sparse_code_hash_size.argtypes = []
        library.phoneemu_sparse_code_hash_size.restype = ctypes.c_uint32
        if library.phoneemu_sparse_code_hash_size() != ctypes.sizeof(_SparseCodeHashState):
            raise ValueError('native sparse-code hash layout differs; rebuild the helper')
        library.phoneemu_sparse_code_hash_filter.argtypes = [ctypes.c_void_p, ctypes.c_uint64,
            ctypes.c_uint32, ctypes.c_void_p]
        library.phoneemu_sparse_code_hash_filter.restype = None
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
    fragment_exports = ('phoneemu_fragment_cached_size', 'phoneemu_fragment_transport_size',
                        'phoneemu_fragment_transaction_size', 'phoneemu_fragment_transport_write')
    if all(hasattr(library, name) for name in fragment_exports):
        for name, layout in (('phoneemu_fragment_cached_size', _TransportCachedMMIOState),
                ('phoneemu_fragment_transport_size', _FragmentTransportState),
                ('phoneemu_fragment_transaction_size', MMIOTransactionState)):
            function = getattr(library, name)
            function.argtypes, function.restype = [], ctypes.c_uint32
            if function() != ctypes.sizeof(layout):
                raise ValueError('native MMIO fragment layout differs; rebuild the helper')
        library.phoneemu_fragment_transport_write.argtypes = [ctypes.c_void_p,
            ctypes.c_uint64, ctypes.c_uint32, ctypes.c_uint64, ctypes.c_void_p]
        library.phoneemu_fragment_transport_write.restype = None
    library._phoneemu_passive_writes_layout = False
    if all(hasattr(library, name) for name in (
            'phoneemu_passive_write_size', 'phoneemu_passive_write_filter')):
        library.phoneemu_passive_write_size.argtypes = []
        library.phoneemu_passive_write_size.restype = ctypes.c_uint32
        # This is an optional tail allocation with a separately exported size.
        # Older bounded journals keep every other native capability and use
        # the complete ordinary mapped writer for this one unsupported layout.
        if library.phoneemu_passive_write_size() == ctypes.sizeof(_PassiveWriteState):
            library._phoneemu_passive_writes_layout = True
            library.phoneemu_passive_write_filter.argtypes = [ctypes.c_void_p, ctypes.c_int,
                ctypes.c_uint64, ctypes.c_int, ctypes.c_int64, ctypes.c_void_p]
            library.phoneemu_passive_write_filter.restype = None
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
    scalar_exports = ('phoneemu_scalar_repeated_size', 'phoneemu_scalar_repeated_read',
                      'phoneemu_scalar_repeated_write', 'phoneemu_scalar_store_filter',
                      'phoneemu_scalar_begin', 'phoneemu_scalar_refresh',
                      'phoneemu_scalar_publish')
    if all(hasattr(library, name) for name in scalar_exports):
        library.phoneemu_scalar_repeated_size.argtypes = []
        library.phoneemu_scalar_repeated_size.restype = ctypes.c_uint32
        if library.phoneemu_scalar_repeated_size() != ctypes.sizeof(_ScalarRepeatedState):
            raise ValueError('native scalar-read layout differs; rebuild the helper')
        library.phoneemu_scalar_repeated_read.argtypes = [ctypes.c_void_p, ctypes.c_uint64,
                                                        ctypes.c_uint32, ctypes.c_void_p]
        library.phoneemu_scalar_repeated_read.restype = ctypes.c_uint64
        library.phoneemu_scalar_repeated_write.argtypes = [ctypes.c_void_p, ctypes.c_uint64,
            ctypes.c_uint32, ctypes.c_uint64, ctypes.c_void_p]
        library.phoneemu_scalar_repeated_write.restype = None
        library.phoneemu_scalar_store_filter.argtypes = [ctypes.c_void_p, ctypes.c_int,
            ctypes.c_uint64, ctypes.c_int, ctypes.c_int64, ctypes.c_void_p]
        library.phoneemu_scalar_store_filter.restype = None
        library.phoneemu_scalar_begin.argtypes = [ctypes.c_void_p]
        library.phoneemu_scalar_begin.restype = None
        library.phoneemu_scalar_refresh.argtypes = [ctypes.c_void_p, ctypes.c_uint64,
                                                    ctypes.c_uint32]
        library.phoneemu_scalar_refresh.restype = None
        library.phoneemu_scalar_publish.argtypes = [ctypes.c_void_p, ctypes.c_void_p,
                                                    ctypes.c_uint32]
        library.phoneemu_scalar_publish.restype = None
    live_scalar_exports = ('phoneemu_live_scalar_repeated_size',
                           'phoneemu_live_scalar_repeated_read',
                           'phoneemu_live_committed_poll_read',
                           'phoneemu_live_request_latch_read')
    if all(hasattr(library, name) for name in live_scalar_exports):
        library.phoneemu_live_scalar_repeated_size.argtypes = []
        library.phoneemu_live_scalar_repeated_size.restype = ctypes.c_uint32
        if library.phoneemu_live_scalar_repeated_size() != ctypes.sizeof(_LiveScalarRepeatedState):
            raise ValueError('native live scalar-read layout differs; rebuild the helper')
        for name in live_scalar_exports[1:]:
            function = getattr(library, name)
            function.argtypes = [ctypes.c_void_p, ctypes.c_uint64,
                                 ctypes.c_uint32, ctypes.c_void_p]
            function.restype = ctypes.c_uint64
    poll_exports = ('phoneemu_committed_poll_size', 'phoneemu_committed_poll_read',
                    'phoneemu_committed_poll_write', 'phoneemu_committed_poll_store',
                    'phoneemu_committed_poll_boundary', 'phoneemu_native_pending_support')
    if all(hasattr(library, name) for name in poll_exports):
        library.phoneemu_committed_poll_size.argtypes = []
        library.phoneemu_committed_poll_size.restype = ctypes.c_uint32
        if library.phoneemu_committed_poll_size() != ctypes.sizeof(_CommittedPollState):
            raise ValueError('native committed-poll layout differs; rebuild the helper')
        library.phoneemu_committed_poll_read.argtypes = [ctypes.c_void_p, ctypes.c_uint64,
                                                        ctypes.c_uint32, ctypes.c_void_p]
        library.phoneemu_committed_poll_read.restype = ctypes.c_uint64
        library.phoneemu_committed_poll_write.argtypes = [ctypes.c_void_p, ctypes.c_uint64,
            ctypes.c_uint32, ctypes.c_uint64, ctypes.c_void_p]
        library.phoneemu_committed_poll_write.restype = None
        library.phoneemu_committed_poll_store.argtypes = [ctypes.c_void_p, ctypes.c_int,
            ctypes.c_uint64, ctypes.c_int, ctypes.c_int64, ctypes.c_void_p]
        library.phoneemu_committed_poll_store.restype = None
        library.phoneemu_committed_poll_boundary.argtypes = [ctypes.c_void_p, ctypes.c_uint64,
                                                           ctypes.c_uint32, ctypes.c_void_p]
        library.phoneemu_committed_poll_boundary.restype = None
        library.phoneemu_native_pending_support.argtypes = []
        library.phoneemu_native_pending_support.restype = ctypes.c_uint32
    latch_exports = ('phoneemu_request_latch_size', 'phoneemu_request_latch_values_size',
                     'phoneemu_request_latch_read', 'phoneemu_request_latch_write',
                     'phoneemu_request_latch_store')
    if all(hasattr(library, name) for name in latch_exports):
        for name, layout in (('phoneemu_request_latch_size', _RequestLatchState),
                             ('phoneemu_request_latch_values_size', RequestLatchValues)):
            function = getattr(library, name)
            function.argtypes, function.restype = [], ctypes.c_uint32
            if function() != ctypes.sizeof(layout):
                raise ValueError('native request-latch layout differs; rebuild the helper')
        library.phoneemu_request_latch_read.argtypes = [ctypes.c_void_p, ctypes.c_uint64,
                                                       ctypes.c_uint32, ctypes.c_void_p]
        library.phoneemu_request_latch_read.restype = ctypes.c_uint64
        library.phoneemu_request_latch_write.argtypes = [ctypes.c_void_p, ctypes.c_uint64,
            ctypes.c_uint32, ctypes.c_uint64, ctypes.c_void_p]
        library.phoneemu_request_latch_write.restype = None
        library.phoneemu_request_latch_store.argtypes = [ctypes.c_void_p, ctypes.c_int,
            ctypes.c_uint64, ctypes.c_int, ctypes.c_int64, ctypes.c_void_p]
        library.phoneemu_request_latch_store.restype = None
    mask_exports = ('phoneemu_bit_mask_size', 'phoneemu_bit_mask_read',
                    'phoneemu_bit_mask_write', 'phoneemu_bit_mask_store')
    if all(hasattr(library, name) for name in mask_exports):
        library.phoneemu_bit_mask_size.argtypes = []
        library.phoneemu_bit_mask_size.restype = ctypes.c_uint32
        if library.phoneemu_bit_mask_size() != ctypes.sizeof(_BitMaskState):
            raise ValueError('native bit-mask layout differs; rebuild the helper')
        library.phoneemu_bit_mask_read.argtypes = [ctypes.c_void_p, ctypes.c_uint64,
                                                   ctypes.c_uint32, ctypes.c_void_p]
        library.phoneemu_bit_mask_read.restype = ctypes.c_uint64
        library.phoneemu_bit_mask_write.argtypes = [ctypes.c_void_p, ctypes.c_uint64,
            ctypes.c_uint32, ctypes.c_uint64, ctypes.c_void_p]
        library.phoneemu_bit_mask_write.restype = None
        library.phoneemu_bit_mask_store.argtypes = [ctypes.c_void_p, ctypes.c_int,
            ctypes.c_uint64, ctypes.c_int, ctypes.c_int64, ctypes.c_void_p]
        library.phoneemu_bit_mask_store.restype = None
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
        self._native_poll_owner = None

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

    def __init__(self, uc, *, native_members=False, chained=False):
        self.uc = uc
        self._state = _PendingSparseState() if chained else _PendingGroupState()
        self._members = []
        self._callbacks = []
        self._dispatching = False
        self._sparse_meter = None
        self.hook = None
        self.native_members = native_members
        self.preceded_by_sparse = False
        self.callback_runner = None
        self._chain_hook = None
        self._chain_sparse = None
        self._cancel_chain_reservation = None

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
        callback_kind = _callback_kind(callback)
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
                if gate._native_poll_owner is not None:
                    gate._native_poll_owner._fallback_entered()
                if self.callback_runner is None:
                    callback(engine, address, size, None)
                else:
                    self.callback_runner(callback_kind, callback, engine, address, size, None)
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
        if self._cancel_chain_reservation is not None:
            self._cancel_chain_reservation()
        self._state.active = 0
        if self.hook is not None:
            # Native producers can retain their old group pointer. With a
            # surviving sparse tail, a later producer arm must not dispatch
            # callback storage already released by this logical owner.
            self._state.count = self._state.reserved = 0
            for index in range(self.LIMIT):
                self._state.callbacks[index] = None
            for gate in self._members:
                gate.hook = None
            if self._chain_sparse is None or self._chain_sparse.hook is None:
                self.uc.hook_del(self.hook)
                self._chain_hook = None
            self.hook = None
            self._callbacks.clear()

    def add_native(self, callback, context):
        """Internal optional ABI1 extension with the same live slot ordering."""
        if not self.native_members:
            raise RuntimeError('Native pending members require the optional helper extension')
        gate = self.add(lambda *args: None)
        entry = _NativeCodeEntry(ctypes.cast(callback, ctypes.c_void_p), context, 0, 0)
        gate._native_entry = entry
        self._state.callbacks[gate._slot] = ctypes.addressof(entry)
        self._state.reserved |= 1 << gate._slot
        return gate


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

    A native address lookup replaces Unicorn's linear hook-list scan. New
    helpers use bounded hashing; older helpers retain the sorted table.
    Stable nodes preserve live deletion and registration order at each PC.
    Stops must use the supplied live emu_stop method, as in PendingCodeGroup;
    cached/class/direct native stop bypasses are outside this opt-in contract.
    Recursive emu_start and whole-dispatcher close during a callback are
    rejected. Host instruction admission meters are optional and do not claim
    committed instructions. No CPU instructions or device state are replaced.
    """
    ADDRESS_LIMIT = 1024
    CALLBACK_LIMIT = 4096
    HASH_BUCKETS = 2048

    def __init__(self, helper, uc, *, pending_chain=None):
        self.helper, self.uc = helper, uc
        self._table = (_SparseCodeAddress * self.ADDRESS_LIMIT)()
        self._buckets = None
        if helper.sparse_code_hash_available:
            self._buckets = (_SparseCodeAddress * self.HASH_BUCKETS)()
            self._state = _SparseCodeHashState(addresses=ctypes.addressof(self._table),
                buckets=ctypes.addressof(self._buckets))
            native_filter = helper.library.phoneemu_sparse_code_hash_filter
        else:
            self._state = _SparseCodeState(addresses=ctypes.addressof(self._table))
            native_filter = helper.library.phoneemu_sparse_code_filter
        self._pcs, self._nodes, self._callbacks = [], [], []
        self._heads, self._tails = {}, {}
        self._dispatching = False
        self._pending_chain = pending_chain
        if pending_chain is None:
            self.hook = helper._register(uc, UC_HOOK_CODE,
                native_filter, ctypes.byref(self._state), (self,))
        else:
            self.hook = pending_chain.hook
            pending_chain._chain_sparse = self
            pending_chain._state.tail_context = ctypes.addressof(self._state)
            pending_chain._state.tail_callback = ctypes.cast(native_filter, ctypes.c_void_p)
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
        callback_kind = _callback_kind(callback)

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
                self.helper._python_callback(callback_kind, callback, engine, pc, size, user_data)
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
            if self._buckets is not None:
                index = self._hash_index(address)
                while self._buckets[index].head:
                    index = (index + 1) & (self.HASH_BUCKETS - 1)
                self._buckets[index] = _SparseCodeAddress(address, ctypes.addressof(node))
            bisect.insort(self._pcs, address)
            for index, pc in enumerate(self._pcs):
                self._table[index] = _SparseCodeAddress(pc, ctypes.addressof(self._heads[pc]))
            self._state.count = len(self._pcs)
        self._tails[address] = node
        self._nodes.append(node)
        self._callbacks.append(guarded)
        return SparseCodeHandle(self, node)

    @staticmethod
    def _hash_index(address):
        return (((address >> 1) * 11400714819323198485) & 0xFFFFFFFFFFFFFFFF) >> 53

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
        if self._pending_chain is None:
            self._original_del(self.hook)
        else:
            group = self._pending_chain
            group._state.tail_callback = group._state.tail_context = None
            group._chain_sparse = None
            if group.hook is None:
                self._original_del(self.hook)
                group._chain_hook = None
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
        self._state = _TransportCachedMMIOState(pc_register=UC_ARM_REG_PC, cpsr_register=UC_ARM_REG_CPSR)
        self.backend = 'python'
        self.closed = False
        self.callback_runner = None
        self.read_callback_kind = _callback_kind(read_callback, 'mmio')
        self.write_callback_kind = _callback_kind(write_callback, 'mmio')
        self._helper = None
        self._fragment_transport = None

    @property
    def fragment_transport_available(self):
        return (self.backend == 'native' and self._helper is not None
                and self._helper.fragment_transport_available)

    def install_fragment_transport(self, transaction, device_token):
        """Opt in only when the callback implements Core.mapped_write.

        The original architectural callback still mutates the device. This
        transport may consume only its matching fragments, with no pending
        read history; every uncertain case invokes the original callback.
        """
        if not self.fragment_transport_available:
            return None
        if (not isinstance(transaction, MMIOTransactionState) or type(device_token) is not int
                or not 0 <= device_token <= 0xFFFFFFFFFFFFFFFF or self.closed
                or self._fragment_transport is not None):
            raise ValueError('MMIO fragments require one live shared transaction binding')
        state = _FragmentTransportState(cached=ctypes.addressof(self._state),
            counter=ctypes.addressof(self.counter) if isinstance(self, CounterMMIORead) else None,
            transaction=ctypes.addressof(transaction), fallback=self._state.write_callback,
            device=device_token, base=self.base)
        self._fragment_transport = (state, transaction)
        self._state.fragment = ctypes.addressof(state)
        self._state.write_callback = ctypes.cast(
            self._helper.library.phoneemu_fragment_transport_write, ctypes.c_void_p)
        return state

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
            if self.callback_runner is None:
                return self.read_callback(uc, offset, width, None)
            return self.callback_runner(self.read_callback_kind, self.read_callback,
                                        uc, offset, width, None)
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
        if self.callback_runner is None:
            self.write_callback(uc, offset, width, value, None)
        else:
            self.callback_runner(self.write_callback_kind, self.write_callback,
                                 uc, offset, width, value, None)

    def close(self):
        """Release this owned mapping when execution is paused."""
        if self.closed:
            return
        self.disarm()
        self.uc.mem_unmap(self.base, self.size)
        self.closed = True


class NativePassiveWriteJournal:
    """Bounded records for an explicitly proved passive byte sink.

    The owner must replay drained rows before any Python observer or CPU return,
    then resume the peer in the same board interval. Revocation never discards
    accepted history or the architectural fragment transaction.
    """
    def __init__(self, cache, fallback):
        self.cache = cache
        self._state = _PassiveWriteState(fragment=ctypes.addressof(cache._fragment_transport[0]),
            fallback=ctypes.cast(fallback, ctypes.c_void_p),
            mem_read=ctypes.cast(binding.uclib.uc_mem_read, ctypes.c_void_p))
        self._guard = self._peer = None
        self.closed = False

    @property
    def pending(self):
        return self._state.record_count

    @property
    def active(self):
        return bool(self._state.active)

    @property
    def accepted(self):
        return self._state.accepted

    def prepare(self, *, address, byte_budget, time, guard, guard_value, peer):
        if (self.closed or self.pending or self._state.peer_suspended
                or type(address) is not int or not self.cache.base <= address < self.cache.base+self.cache.size
                or type(byte_budget) is not int or not 0 < byte_budget <= 0xFFFFFFFFFFFFFFFF
                or type(time) is not int or not 0 <= time <= 0xFFFFFFFFFFFFFFFF
                or type(guard) is not ctypes.c_uint32
                or type(guard_value) is not int or not 0 <= guard_value <= 0xFFFFFFFF
                or not isinstance(peer, CounterMMIORead) or peer.uc is not self.cache.uc
                or peer.closed or peer.backend != 'native'):
            raise ValueError('Passive writes require a drained bounded interval and an owned live guard/peer')
        self.revoke()
        self._guard, self._peer = guard, peer
        state = self._state
        state.peer, state.guard = ctypes.addressof(peer.counter), ctypes.addressof(guard)
        state.address, state.remaining, state.time = address, byte_budget, time
        state.guard_value, state.active = guard_value, 1

    def learn_store(self, *, pc, cpsr, code, address_register, address_addend, source_register):
        if (self.closed or type(pc) is not int or not 0 <= pc <= 0xFFFFFFFF
                or type(cpsr) is not int or not 0 <= cpsr <= 0xFFFFFFFF
                or type(code) is not bytes or len(code) != (2 if cpsr & 32 else 4)
                or pc % len(code) or address_register not in _ARM_ADDRESS_REGISTERS
                or source_register not in _ARM_ADDRESS_REGISTERS
                or address_register == UC_ARM_REG_PC or source_register == UC_ARM_REG_PC
                or type(address_addend) is not int or not -4095 <= address_addend <= 4095):
            raise ValueError('Passive writes require an original immediate byte-store context')
        opcode = int.from_bytes(code, 'little')
        if cpsr & 32:
            valid = opcode & 0xF800 == 0x7000
            rn, rd, displacement = (opcode >> 3) & 7, opcode & 7, (opcode >> 6) & 31
        else:
            valid = opcode & 0xFF700000 == 0xE5400000
            rn, rd = (opcode >> 16) & 15, (opcode >> 12) & 15
            displacement = (opcode & 4095) * (1 if opcode & (1 << 23) else -1)
            valid = valid and rn != 15 and rd != 15
        registers = tuple(getattr(arm_const, f'UC_ARM_REG_R{n}') for n in range(13)) + (
            arm_const.UC_ARM_REG_SP, arm_const.UC_ARM_REG_LR, UC_ARM_REG_PC)
        if (not valid or registers[rn] != address_register or registers[rd] != source_register
                or displacement != address_addend):
            raise ValueError('Passive byte-store operands differ from its supplied instruction')
        state = self._state
        index = next((i for i in range(state.rule_count)
                      if state.rules[i].pc == pc and state.rules[i].cpsr == cpsr), None)
        if index is None:
            if state.rule_count == len(state.rules):
                return False
            index = state.rule_count
            state.rule_count += 1
        state.rules[index] = _PassiveWriteRule(address_addend, pc, cpsr, opcode, len(code),
                                              address_register, source_register)
        return True

    def revoke(self):
        self._state.active = 0

    def drain(self):
        rows = [(row.address, row.pc, row.cpsr, row.value, row.width, row.time)
                for row in self._state.records[:min(self.pending, len(self._state.records))]]
        self._state.record_count = 0
        return rows

    def resume_peer(self):
        if self.pending:
            raise RuntimeError('Replay passive write records before resuming their peer')
        state = self._state
        if state.peer_suspended:
            self._peer.counter.active = state.peer_was_active
            state.peer_suspended = 0

    def close(self):
        self.revoke()
        if self.pending or self._state.peer_suspended:
            raise RuntimeError('Close requires drained passive write history and a resumed peer')
        self.closed = True
        self._guard = self._peer = None


class PassiveWriteMMIO(CachedMMIORead):
    """An opt-in mapped sink; older helpers retain ordinary callbacks."""
    def __init__(self, *args):
        super().__init__(*args)
        self.journal = None
        self._write_hook = None

    @property
    def passive_writes_available(self):
        return (self.backend == 'native' and self._helper is not None
                and self._helper.passive_writes_available)

    def install_write_hook(self, callback, *, begin, end):
        if self._write_hook is not None:
            raise ValueError('Passive write mapping already owns its architectural observer')
        if not self.passive_writes_available or self._fragment_transport is None:
            self._write_hook = self.uc.hook_add(UC_HOOK_MEM_WRITE, callback, begin=begin, end=end)
            return
        callback_kind = _callback_kind(callback)

        @binding.uccallback(self.uc, binding.HOOK_MEM_ACCESS_CFUNC)
        def guarded(engine, access, address, width, value, unused):
            self._helper._python_callback(callback_kind, callback,
                engine, access, address, width, value, None)

        self.journal = NativePassiveWriteJournal(self, guarded)
        self._write_hook = self._helper._register(self.uc, UC_HOOK_MEM_WRITE,
            self._helper.library.phoneemu_passive_write_filter, ctypes.byref(self.journal._state),
            (self, self.journal, guarded), begin=begin, end=end)

    def close(self):
        if self.closed:
            return
        if self.journal is not None:
            self.journal.close()
        if self._write_hook is not None:
            self.uc.hook_del(self._write_hook)
            self._write_hook = None
        super().close()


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
        rows = [(offset, pc, cpsr, value,
                 0 if repeat & 0x28000000 else repeat & 0x0FFFFFFF)
                for offset, pc, cpsr, value, repeat in self._record_values()]
        state.record_count = 0
        return rows

    def drain_transactions(self):
        """Drain the one ordered ring with an explicit host transaction kind.

        Scalar-read records reserve bit31 of the diagnostic repeat storage;
        actual poll repetitions remain unflagged and bounded below 65536.
        The existing counter ABI and five-field drain stay compatible.
        """
        state = self.counter
        rows = [(offset, pc, cpsr, value,
                 0 if repeat & 0x28000000 else repeat & 0x0FFFFFFF,
                 'scalar' if repeat & 0x80000000 else
                 'poll' if repeat & 0x40000000 else
                 'bit_mask' if repeat & 0x08000000 else
                 'latch_request' if repeat & 0x20000000 and value else
                 'latch_abort' if repeat & 0x10000000 else
                 'latch_release' if repeat & 0x20000000 else
                 'counter' if repeat else 'write')
                for offset, pc, cpsr, value, repeat in self._record_values()]
        state.record_count = 0
        return rows

    def _record_values(self):
        # Decode the same fixed ABI ring in one buffer operation. Guest
        # execution is paused during a drain; its caller materializes the
        # records before clearing the count or invoking device observers.
        count = min(self.counter.record_count, len(self.counter.records))
        if sys.byteorder == 'little' and ctypes.sizeof(_CounterRecord) == _COUNTER_RECORD.size:
            raw = memoryview(self.counter.records).cast('B')[:count*_COUNTER_RECORD.size]
            return _COUNTER_RECORD.iter_unpack(raw)
        return ((entry.offset, entry.pc, entry.cpsr, entry.value, entry.repeat)
                for entry in self.counter.records[:count])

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
        self.scalar = _LiveScalarRepeatedState(repeated=ctypes.addressof(self.repeated))
        self.scalar_reads_available = False
        self.live_scalar_reads_available = False
        self._live_scalar_sources = {}
        self.poll = _CommittedPollState(scalar=ctypes.addressof(self.scalar))
        self.committed_polls_available = False
        self._committed_poll_owner = None
        self.latch_values = RequestLatchValues()
        self.latch = _RequestLatchState(poll=ctypes.addressof(self.poll),
                                       values=ctypes.addressof(self.latch_values))
        self.request_latches_available = False
        self._request_latch_owner = None
        self.bit_masks = _BitMaskState(latch=ctypes.addressof(self.latch))
        self.bit_mask_stores_available = False
        self._bit_mask_owner = None

    def _check_fragment_error(self):
        if self.bit_masks.fragment_error:
            self.bit_masks.fragment_error = self.bit_masks.staged = 0
            raise RuntimeError('Bit-mask store has an unmatched architectural transaction')
        if self.latch.fragment_error:
            self.latch.fragment_error = self.latch.staged = 0
            raise RuntimeError('Request-latch store has an unmatched architectural transaction')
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
        callback_kind = _callback_kind(callback, 'mmio')

        @binding.uccallback(self.uc, binding.HOOK_MEM_ACCESS_CFUNC)
        def guarded(engine, access, address, width, value, unused):
            self._check_fragment_error()
            self._helper._python_callback(callback_kind, callback,
                                         engine, access, address, width, value, None)
        self._store_callback = guarded
        self.repeated.write_observer = ctypes.cast(guarded, ctypes.c_void_p)
        function, context = ((self._helper.library.phoneemu_bit_mask_store,
                              ctypes.byref(self.bit_masks)) if self.bit_mask_stores_available else
                             (self._helper.library.phoneemu_request_latch_store,
                              ctypes.byref(self.latch)) if self.request_latches_available else
                             (self._helper.library.phoneemu_committed_poll_store,
                              ctypes.byref(self.poll)) if self.committed_polls_available else
                             (self._helper.library.phoneemu_scalar_store_filter,
                              ctypes.byref(self.scalar)) if self.scalar_reads_available else
                             (self._helper.library.phoneemu_repeated_store_filter,
                              ctypes.byref(self.repeated)))
        self._store_hook = self._helper._register(self.uc, UC_HOOK_MEM_WRITE,
            function, context, (self, guarded), begin=begin, end=end)
        return self._store_hook

    def begin_scalar_reads(self):
        """Retain proved contexts; require freshly published values this interval."""
        if self.closed:
            raise RuntimeError('Cannot begin a closed scalar MMIO interval')
        if self.scalar_reads_available:
            self._helper.library.phoneemu_scalar_begin(ctypes.byref(self.scalar))

    def end_scalar_reads(self):
        self.scalar.active = 0

    def resume_scalar_reads(self):
        """Reuse value proofs only after the owner has checked them afresh.

        Unlike begin_scalar_reads, this retains authorizations. The caller
        must revoke missing values and publish every changed value before
        guest execution resumes; instruction/operand guards still run in C.
        """
        if self.closed:
            raise RuntimeError('Cannot resume a closed scalar MMIO interval')
        if self.scalar_reads_available:
            self.scalar.active = int(bool(self.counter.active))

    def invalidate_scalar_reads(self):
        # Retain already observed history. Only live value proofs are revoked.
        self.scalar.rule_count = 0

    def set_scalar_value(self, offset, value):
        """Publish a board-proved value for all retained consumers at this offset."""
        if (type(offset) is not int or offset < 0 or offset + 2 > self.size or offset % 2
                or type(value) is not int or not 0 <= value <= 0xFFFF):
            raise ValueError('Scalar MMIO refresh requires an aligned mapped halfword')
        if self.scalar_reads_available:
            self._helper.library.phoneemu_scalar_refresh(ctypes.byref(self.scalar), offset, value)

    def publish_scalar_values(self, values):
        """Publish a bounded group of board values through one native call."""
        values = tuple(values)
        if not 1 <= len(values) <= 128:
            raise ValueError('Scalar MMIO publication requires one through 128 values')
        for offset, value in values:
            if (type(offset) is not int or offset < 0 or offset + 2 > self.size or offset % 2
                    or type(value) is not int or not 0 <= value <= 0xFFFF):
                raise ValueError('Scalar MMIO publication requires aligned mapped halfwords')
        if len({offset for offset, value in values}) != len(values):
            raise ValueError('Scalar MMIO publication offsets must be distinct')
        if self.scalar_reads_available:
            entries = (_ScalarValue * len(values))(*(_ScalarValue(offset, value, 0)
                                                   for offset, value in values))
            self._helper.library.phoneemu_scalar_publish(ctypes.byref(self.scalar), entries, len(values))

    def clear_scalar_values(self, offsets):
        """Revoke selected live values while retaining their proved consumers.

        The owner drains outstanding transactions before changing its device
        values. A later publication can refresh these same instruction guards.
        """
        offsets = frozenset(offsets)
        if (not 1 <= len(offsets) <= 128 or any(type(offset) is not int
                or offset < 0 or offset + 2 > self.size or offset % 2
                for offset in offsets)):
            raise ValueError('Scalar MMIO invalidation requires aligned mapped halfwords')
        for rule in self.scalar.rules[:self.scalar.rule_count]:
            if rule.offset in offsets:
                rule.flags &= ~1

    def learn_scalar_read(self, *, offset, pc, cpsr, code, address_register,
                          address_addend, value, repeat, stable_across_writes=False,
                          source=None, shift=0):
        """Authorize one stable LDRH after its complete ordinary read succeeded.

        The board owns consumer admission, interval boundaries and retained
        value provenance. Native hits still verify original live instructions,
        full CPSR, effective-address operand and diagnostic thresholds.
        Every architectural MMIO write revokes interval values unless the
        board explicitly proves that register is unchanged by all bus writes.
        This includes native no-effect repeated writes. End/begin always
        requires fresh values, even for such read-only register contexts.
        An optional board-owned uint32 source supplies its current halfword on
        every native hit; no successful value is cached for these live rules.
        """
        if (type(offset) is not int or offset < 0 or offset + 2 > self.size or offset % 2
                or type(pc) is not int or not 0 <= pc <= 0xFFFFFFFF
                or type(cpsr) is not int or not 0 <= cpsr <= 0xFFFFFFFF
                or not isinstance(code, bytes) or len(code) != (2 if cpsr & 32 else 4)
                or pc % len(code)
                or address_register not in _ARM_ADDRESS_REGISTERS
                or address_register == UC_ARM_REG_PC
                or type(address_addend) is not int or not -(1 << 31) <= address_addend < 1 << 31
                or type(value) is not int or not 0 <= value <= 0xFFFF
                or type(repeat) is not int or not 1 <= repeat <= 65535
                or type(stable_across_writes) is not bool):
            raise ValueError('Scalar MMIO requires an aligned bounded proved halfword load')
        if (type(shift) is not int or shift not in (0, 16)
                or (source is None and shift != 0)
                or (source is not None and (type(source) is not ctypes.c_uint32
                    or ((source.value >> shift) & 0xFFFF) != value))):
            raise ValueError('Live scalar MMIO requires a matching uint32 halfword source')
        opcode = int.from_bytes(code, 'little')
        if cpsr & 32:
            valid = opcode & 0xF800 == 0x8800
            rn = (opcode >> 3) & 7
            displacement = ((opcode >> 6) & 31) * 2
        else:
            valid = opcode & 0xFFF000F0 == 0xE1D000B0
            rn, rd = (opcode >> 16) & 15, (opcode >> 12) & 15
            valid = valid and rn != 15 and rd != 15
            displacement = ((opcode >> 4) & 0xF0) | (opcode & 15)
        registers = ([getattr(arm_const, f'UC_ARM_REG_R{n}') for n in range(13)]
                     + [arm_const.UC_ARM_REG_SP, arm_const.UC_ARM_REG_LR, UC_ARM_REG_PC])
        if not valid or registers[rn] != address_register or displacement != address_addend:
            raise ValueError('Scalar MMIO instruction does not prove its address operand')
        if (not self.scalar_reads_available or not self.scalar.active
                or (source is not None and not self.live_scalar_reads_available)):
            return False
        state, counter = self.scalar, self.counter
        poll_index = next((i for i in range(counter.poll_count)
            if counter.polls[i].pc == pc and counter.polls[i].offset == offset), None)
        if poll_index is None:
            if counter.poll_count == len(counter.polls):
                return False
            poll_index = counter.poll_count
            counter.poll_count += 1
        rule_index = next((i for i in range(state.rule_count)
            if state.rules[i].pc == pc and state.rules[i].cpsr == cpsr
                and state.rules[i].offset == offset), None)
        if rule_index is None:
            if state.rule_count == len(state.rules):
                return False
            rule_index = state.rule_count
            state.rule_count += 1
        counter.polls[poll_index] = _CounterPoll(offset, pc, value, repeat, 1)
        state.rules[rule_index] = _ScalarReadRule(offset, address_addend, pc, cpsr,
            opcode, len(code), address_register, value, poll_index,
            1 | (2 if stable_across_writes else 0) | (4 if source is not None else 0))
        # Relearning a slot must never retain an earlier rule's source. Keep
        # every published owner alive until close, including invalidated rules.
        state.sources[rule_index] = ctypes.addressof(source) if source is not None else None
        state.shifts[rule_index] = shift
        if source is not None:
            self._live_scalar_sources[id(source)] = source
        return True

    @property
    def pending_reads(self):
        return sum(bool(row.repeat) and not row.repeat & 0x28000000
                   for row in self.counter.records[:self.counter.record_count])

    def begin_counter(self):
        super().begin_counter()
        self.repeated.active = int(self.counter.active and self.repeated_enabled
                                   and self._store_hook is not None)

    def end_counter(self):
        self.repeated.active = 0
        self.scalar.active = 0
        # Architectural write fragments cannot outlive this CPU interval.
        # Logical poll disarm inside the write callback must retain this span
        # until the already observed store reaches its mapped fragment.
        self.poll.write_pending = 0
        self.latch.active = self.latch.allow_wait = 0
        self.bit_masks.active = 0
        super().end_counter()
        if self.latch.staged:
            raise RuntimeError('Request-latch store did not consume its architectural transaction')
        if self.bit_masks.staged:
            raise RuntimeError('Bit-mask store did not consume its architectural transaction')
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

    def revoke_future_repeated_writes(self):
        """Revoke future stores without cancelling an already observed one.

        Its original architectural transaction has already committed and is
        published before observers; the backend still owes its exact fragment.
        Explicit malformed-fragment/invalidation diagnostics stay separate.
        """
        self.repeated.active = 0
        for rule in self.repeated.rules[:self.repeated.rule_count]:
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
        self._live_scalar_sources.clear()


class NativeCommittedPoll:
    """Execute an authorized zero LDRH and stop at its committed successor.

    A board owns the unchanged-zero device predicate and scheduler result.
    Native read/commit guards retain the ordinary callback on a read miss and
    the original Python pending callback on a commit miss. No instruction,
    clock, peripheral deadline or guest register is changed by this helper.
    """
    def __init__(self, helper, cache, fallback_gate):
        self.helper, self.cache, self.uc = helper, cache, cache.uc
        self._fallback_gate = fallback_gate
        self._fallback_required = False
        fallback_gate._native_poll_owner = self
        self._state = cache.poll
        group = helper.pending_group
        state = self._state
        state.group = ctypes.addressof(group._state)
        state.stop = ctypes.cast(binding.uclib.uc_emu_stop, ctypes.c_void_p)
        state.fallback = group._state.callbacks[fallback_gate._slot]
        if helper.sparse_code is not None:
            state.sparse = ctypes.addressof(helper.sparse_code._state)
        self.gate = group.add_native(helper.library.phoneemu_committed_poll_boundary,
                                    ctypes.addressof(state))
        state.slot_mask = 1 << self.gate._slot
        cache._committed_poll_owner = self

    def arm(self, *, offset, pc, code, address_register, address_addend,
            result_register, cpsr_mask=0x20, cpsr_value=0x20, repeat=0, authorize=True):
        if self.gate.hook is None or self.cache.closed:
            raise RuntimeError('Cannot arm a closed native committed poll')
        if (type(offset) is not int or offset < 0 or offset + 2 > self.cache.size or offset % 2
                or type(pc) is not int or not 0 <= pc <= 0xFFFFFFFF
                or type(cpsr_mask) is not int or not 0 <= cpsr_mask <= 0xFFFFFFFF
                or not cpsr_mask & 32
                or type(cpsr_value) is not int or not 0 <= cpsr_value <= 0xFFFFFFFF
                or cpsr_value & ~cpsr_mask
                or not isinstance(code, bytes) or not 2 <= len(code) <= 16
                or address_register not in _ARM_ADDRESS_REGISTERS
                or result_register not in _ARM_ADDRESS_REGISTERS
                or type(address_addend) is not int or not -(1 << 31) <= address_addend < 1 << 31
                or type(repeat) is not int or not 0 <= repeat <= 65535
                or type(authorize) is not bool):
            raise ValueError('Committed poll requires an aligned bounded original load proof')
        size = 2 if cpsr_value & 32 else 4
        if pc % size or len(code) % size or pc+len(code) > 0x100000000:
            raise ValueError('Committed poll code extent is unaligned')
        opcode = int.from_bytes(code[:size], 'little')
        if size == 2:
            valid = opcode & 0xF800 == 0x8800
            rn, rd = (opcode >> 3) & 7, opcode & 7
            addend = ((opcode >> 6) & 31)*2
        else:
            valid = opcode & 0xFFF00FFF == 0xE1D000B0
            rn, rd = (opcode >> 16) & 15, (opcode >> 12) & 15
            valid = valid and rn != 15 and rd != 15
            addend = 0
        registers = ([getattr(arm_const, f'UC_ARM_REG_R{n}') for n in range(13)]
                     + [arm_const.UC_ARM_REG_SP, arm_const.UC_ARM_REG_LR, UC_ARM_REG_PC])
        if (not valid or registers[rn] != address_register or registers[rd] != result_register
                or addend != address_addend):
            raise ValueError('Committed poll instruction does not prove its operands')
        state, counter = self._state, self.cache.counter
        index = next((i for i in range(counter.poll_count)
            if counter.polls[i].offset == offset and counter.polls[i].pc == pc), None)
        if index is None:
            if counter.poll_count == len(counter.polls):
                return None
            index = counter.poll_count
            counter.poll_count += 1
        self.disarm()
        state.active = state.pending = state.accepted = state.committed = 0
        state.fallback_used = state.error = 0
        state.pc, state.successor = pc, pc+size
        state.address, state.address_register = self.cache.base+offset, address_register
        state.addend, state.result_register = address_addend, result_register
        state.cpsr_mask, state.cpsr_value = cpsr_mask, cpsr_value
        state.code_size, state.poll_index = len(code), index
        state.code[:] = code + bytes(16-len(code))
        state.epoch += 1
        counter.polls[index] = _CounterPoll(offset, pc, 0, repeat, int(bool(repeat)))
        state.active = int(authorize and self.cache.counter.active)
        return state.epoch

    @property
    def read_proof(self):
        state = self._state
        if not state.accepted:
            return None
        return dict(epoch=state.read_epoch, cpsr=state.read_cpsr, pc=state.pc,
                    successor=state.successor)

    def authorize_read(self):
        """Reauthorize a prepared proof after a fresh board predicate check."""
        state = self._state
        if (self.gate.hook is None or self.cache.closed or not state.epoch
                or not state.code_size or state.accepted or state.pending):
            raise RuntimeError('Cannot authorize an absent or already accepted poll proof')
        state.active = int(bool(self.cache.counter.active))

    def require_fallback(self):
        """Revoke future zero reads; validate any accepted successor in Python.

        An opaque observer may run inside the load, after its native MMIO
        response and before the successor's pending group. Move that proof to
        the original adjacent Python slot without fabricating or cancelling a
        committed boundary. Repeated revocations cannot rearm a delivered slot.
        """
        state = self._state
        state.active = 0
        if state.accepted and state.pending and not self._fallback_required:
            self.gate.disarm()
            self._fallback_required = True
            self._fallback_gate.arm()

    def _fallback_entered(self):
        if self._fallback_required:
            self._state.pending = 0
            self._state.fallback_used = 1

    def rearm_prepared(self, *, repeat=0, authorize=True):
        """Refresh an already validated guard after draining its old interval.

        No instruction/configuration is replaced. Live code, CPU operands and
        full read/commit contexts retain their original native checks.
        """
        state, counter = self._state, self.cache.counter
        if (self.gate.hook is None or self.cache.closed or not state.epoch
                or not state.code_size or state.pending
                or state.poll_index >= counter.poll_count):
            raise RuntimeError('Cannot refresh an absent or pending poll guard')
        if type(repeat) is not int or not 0 <= repeat <= 65535 or type(authorize) is not bool:
            raise ValueError('Prepared poll refresh requires bounded repetitions and boolean authorization')
        self.disarm()
        state.active = state.accepted = state.committed = state.fallback_used = state.error = 0
        state.epoch += 1
        counter.polls[state.poll_index] = _CounterPoll(state.address-self.cache.base,
            state.pc, 0, repeat, int(bool(repeat)))
        state.active = int(authorize and counter.active)
        return state.epoch

    def consume(self):
        proof = self.read_proof
        if proof is None:
            return None
        state = self._state
        result = dict(proof, committed=bool(state.committed),
                      fallback_used=bool(state.fallback_used), error=state.error)
        state.accepted = state.committed = state.fallback_used = state.error = 0
        return result

    def disarm(self):
        # Device callbacks may revoke a previous proof, perform the observed
        # write, then authorize a fresh proof before Unicorn's mapped fragment.
        # Its architectural transaction provenance is independent of either
        # proof and is cleared by the fragment or end_counter instead.
        self._state.active = self._state.pending = 0
        self.gate.disarm()
        if self._fallback_required:
            self._fallback_gate.disarm()
            self._fallback_required = False

    def close(self):
        self.disarm()
        self._fallback_gate._native_poll_owner = None
        self.gate.close()


class NativeRequestLatch:
    """A board-authorized request/release latch with immediately shared state.

    The owner supplies its unchanged interval clock and publishes deferred
    events/history before Python observations. The helper never completes a
    request or advances time. All misses retain the original bus callback.
    """
    def __init__(self, helper, cache, request_offset, status_offset):
        self.helper, self.cache = helper, cache
        self._state, self.values = cache.latch, cache.latch_values
        self._state.request_offset, self._state.status_offset = request_offset, status_offset
        cache._request_latch_owner = self

    @property
    def active(self):
        return bool(self._state.active)

    @property
    def ticks(self):
        return self._state.ticks

    @property
    def delay(self):
        return self._state.delay

    def publish(self, *, ticks, delay, allow_wait=False):
        if (type(ticks) is not int or type(delay) is not int or ticks < 0 or delay <= 0
                or ticks+delay > 0xFFFFFFFFFFFFFFFF or type(allow_wait) is not bool):
            raise ValueError('Request latch requires a bounded nonnegative interval and positive delay')
        if self.cache.closed:
            raise RuntimeError('Cannot publish a closed request latch')
        state = self._state
        state.ticks, state.delay = ticks, delay
        state.allow_wait = int(allow_wait)
        state.active = int(self.cache.counter.active)

    def revoke(self):
        # Already accepted reads retain their pending/fallback proof. Only
        # future native mutations and future zero responses lose permission.
        self._state.active = self._state.allow_wait = 0
        self.cache.poll.active = 0
        owner = self.cache._committed_poll_owner
        if owner is not None:
            owner.require_fallback()

    def end(self):
        self.revoke()
        if self._state.staged or self._state.fragment_error:
            raise RuntimeError('Request-latch store has an unfinished architectural transaction')

    def learn_store(self, *, value, pc, cpsr, code, address_register,
                    address_addend, source_register):
        if (type(value) is not int or value not in (0, 1)
                or type(pc) is not int or not 0 <= pc <= 0xFFFFFFFF
                or type(cpsr) is not int or not 0 <= cpsr <= 0xFFFFFFFF
                or not isinstance(code, bytes) or len(code) != (2 if cpsr & 32 else 4)
                or pc % len(code) or address_register not in _ARM_ADDRESS_REGISTERS
                or source_register not in _ARM_ADDRESS_REGISTERS
                or address_register == UC_ARM_REG_PC or source_register == UC_ARM_REG_PC
                or type(address_addend) is not int or not 0 <= address_addend <= 62):
            raise ValueError('Request latch requires an original bounded halfword store')
        opcode = int.from_bytes(code, 'little')
        if cpsr & 32:
            valid = opcode & 0xF800 == 0x8000
            rn, rd = (opcode >> 3) & 7, opcode & 7
            displacement = ((opcode >> 6) & 31)*2
        else:
            valid = opcode & 0xFFF00FFF == 0xE1C000B0
            rn, rd = (opcode >> 16) & 15, (opcode >> 12) & 15
            valid = valid and rn != 15 and rd != 15
            displacement = 0
        registers = ([getattr(arm_const, f'UC_ARM_REG_R{n}') for n in range(13)]
                     + [arm_const.UC_ARM_REG_SP, arm_const.UC_ARM_REG_LR, UC_ARM_REG_PC])
        if (not valid or registers[rn] != address_register
                or registers[rd] != source_register or displacement != address_addend):
            raise ValueError('Request latch instruction does not prove its store operands')
        state = self._state
        index = next((i for i in range(state.rule_count) if state.rules[i].pc == pc
                      and state.rules[i].cpsr == cpsr and state.rules[i].value == value), None)
        if index is None:
            if state.rule_count == len(state.rules):
                return False
            index = state.rule_count
            state.rule_count += 1
        state.rules[index] = _RepeatedWriteRule(state.request_offset, address_addend,
            value, pc, cpsr, opcode, len(code), address_register, source_register, 1, 0)
        return True

    def close(self):
        self.end()
        self._state.rule_count = 0


class NativeBitMaskStores:
    """Board-proved AND-clear / OR-set stores with immediate shared scalars.

    Records use the existing counter journal. The board reads ``records()``
    before draining that journal and publishes its captured event state before
    observers. Python callbacks must revoke permission and revalidate owners.
    """
    OR_SET, AND_CLEAR = 1, 2

    def __init__(self, helper, cache):
        self.helper, self.cache = helper, cache
        self._state = cache.bit_masks
        self._sources = None
        self._shadows = {}
        cache._bit_mask_owner = self

    @property
    def active(self):
        return bool(self._state.active)

    def publish(self, *, mask, pending, routes, status, input_mask,
                primary_clear_bit, routed_clear_bit):
        sources = (mask, pending, routes, status)
        if (any(type(source) is not ctypes.c_uint32 for source in sources)
                or len({ctypes.addressof(source) for source in sources}) != len(sources)
                or any(ctypes.addressof(source) == ctypes.addressof(shadow)
                       for source in sources for shadow in self._shadows.values())
                or any(type(value) is not int or not 0 <= value <= 0xFFFFFFFF
                       for value in (input_mask, primary_clear_bit, routed_clear_bit))):
            raise ValueError('Bit-mask stores require distinct live uint32 sources and bounded projection masks')
        if self.cache.closed:
            raise RuntimeError('Cannot publish closed bit-mask stores')
        state = self._state
        if state.staged:
            raise RuntimeError('Cannot replace bit-mask sources during an architectural transaction')
        self._sources = sources
        state.mask, state.pending, state.routes, state.status = (
            ctypes.addressof(source) for source in sources)
        state.input_mask = input_mask
        state.primary_clear_bit, state.routed_clear_bit = primary_clear_bit, routed_clear_bit
        state.active = int(bool(self.cache.counter.active))

    def revoke(self):
        """Revoke future stores; preserve an already accepted mapped fragment."""
        self._state.active = 0

    def end(self):
        self.revoke()
        if self._state.staged or self._state.fragment_error:
            raise RuntimeError('Bit-mask store has an unfinished architectural transaction')

    def records(self, decodedrows=None):
        """Materialize original mask details from the single ordered journal.

        Each tuple is offset, PC, CPSR, original low halfword, old mask, new
        mask, pending input, routes input, projected status, release condition.
        The details are captured at the original store, never reconstructed
        from a later value of the shared sources. An internal caller may pass
        the already decoded transaction rows immediately after draining: the
        fixed slots remain unchanged until the next guest execution. Capture
        all details before invoking any observer or allowing that execution.
        """
        counter = self.cache.counter
        result = []
        if decodedrows is not None:
            if type(decodedrows) not in (list, tuple) or len(decodedrows) > len(counter.records):
                raise ValueError('Bit-mask details require the bounded decoded transaction rows')
            indexes = []
            for index, row in enumerate(decodedrows):
                if (type(row) is not tuple or len(row) != 6 or type(row[5]) is not str
                        or row[5] not in ('scalar', 'poll', 'bit_mask', 'latch_request',
                                          'latch_abort', 'latch_release', 'counter', 'write')):
                    raise ValueError('Bit-mask details require decoded six-field transactions')
                if row[5] != 'bit_mask':
                    continue
                if (any(type(value) is not int for value in row[:5])
                        or row[4] != 0 or not 0 <= row[0] < self.cache.size or row[0] % 2
                        or not 0 <= row[1] <= 0xFFFFFFFF or not 0 <= row[2] <= 0xFFFFFFFF
                        or not 0 <= row[3] <= 0xFFFF):
                    raise ValueError('Bit-mask details require a bounded original halfword transaction')
                native = counter.records[index]
                if (native.repeat != 0x08000000
                        or (native.offset, native.pc, native.cpsr, native.value) != row[:4]):
                    raise ValueError('Decoded bit-mask transaction no longer owns its native journal slot')
                indexes.append(index)
        else:
            indexes = range(min(counter.record_count, len(counter.records)))
        for index in indexes:
            row = counter.records[index]
            if row.repeat == 0x08000000:
                details = self._state.records[index]
                result.append((row.offset, row.pc, row.cpsr, row.value,
                    details.old_mask, details.new_mask, details.pending,
                    details.routes, details.status, details.release_clear_mask))
        return result

    def learn_store(self, *, offset, pc, cpsr, code, address_register,
                    address_addend, source_register, operation, shift,
                    allowed_mask, shadow):
        if (type(offset) is not int or offset < 0 or offset % 2 or offset+2 > self.cache.size
                or type(pc) is not int or not 0 <= pc <= 0xFFFFFFFF
                or type(cpsr) is not int or not 0 <= cpsr <= 0xFFFFFFFF
                or type(code) is not bytes or len(code) != (2 if cpsr & 32 else 4)
                or pc % len(code) or address_register not in _ARM_ADDRESS_REGISTERS
                or source_register not in _ARM_ADDRESS_REGISTERS
                or address_register == UC_ARM_REG_PC or source_register == UC_ARM_REG_PC
                or type(address_addend) is not int or not 0 <= address_addend <= 255
                or type(operation) is not int or operation not in (self.OR_SET, self.AND_CLEAR)
                or type(shift) is not int or shift not in (0, 16)
                or type(allowed_mask) is not int or not 0 <= allowed_mask <= 0xFFFFFFFF
                or type(shadow) is not ctypes.c_uint32):
            raise ValueError('Bit-mask stores require an original bounded halfword store')
        if self._sources is not None and any(ctypes.addressof(shadow) == ctypes.addressof(source)
                                             for source in self._sources):
            raise ValueError('Bit-mask shadow must not alias a projection source')
        opcode = int.from_bytes(code, 'little')
        if cpsr & 32:
            valid = opcode & 0xF800 == 0x8000
            rn, rd = (opcode >> 3) & 7, opcode & 7
            displacement = ((opcode >> 6) & 31)*2
        else:
            # Conditional stores are admitted only in the exact flags context
            # in which that original instruction actually performed a write.
            valid = opcode & 0x0FF000F0 == 0x01C000B0 and opcode >> 28 != 15
            rn, rd = (opcode >> 16) & 15, (opcode >> 12) & 15
            displacement = ((opcode >> 4) & 0xF0) | (opcode & 15)
            n, z, c, v = (bool(cpsr & (1 << bit)) for bit in (31, 30, 29, 28))
            condition = opcode >> 28
            taken = (z, not z, c, not c, n, not n, v, not v,
                     c and not z, not c or z, n == v, n != v,
                     not z and n == v, z or n != v, True, False)[condition]
            valid = valid and rn != 15 and rd != 15 and taken
        registers = ([getattr(arm_const, f'UC_ARM_REG_R{n}') for n in range(13)]
                     + [arm_const.UC_ARM_REG_SP, arm_const.UC_ARM_REG_LR, UC_ARM_REG_PC])
        if (not valid or registers[rn] != address_register or registers[rd] != source_register
                or displacement != address_addend):
            raise ValueError('Bit-mask instruction does not prove its executed store operands')
        state = self._state
        index = next((i for i in range(state.rule_count)
            if state.rules[i].store.offset == offset and state.rules[i].store.pc == pc
            and state.rules[i].store.cpsr == cpsr), None)
        if index is None:
            if state.rule_count == len(state.rules):
                return False
            index = state.rule_count
            state.rule_count += 1
        state.rules[index] = _BitMaskRule(_RepeatedWriteRule(offset, address_addend, 0,
            pc, cpsr, opcode, len(code), address_register, source_register, 1, 0),
            ctypes.addressof(shadow), operation, shift, allowed_mask, 0)
        self._shadows[index] = shadow
        return True

    def close(self):
        self.end()
        self._state.rule_count = 0
        self._state.mask = self._state.pending = self._state.routes = self._state.status = None
        self._sources = None
        self._shadows.clear()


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
        self._code_hook_epoch = 0
        self._chain_reservation = None
        self._callback_before = self._callback_after = None
        self._callback_barrier_depth = 0
        self._callback_barrier_uc = None
        if mode != "python":
            try:
                self.library, self.path = _load_library()
            except (OSError, ValueError, AttributeError) as error:
                self.reason = str(error)
                if mode == "native":
                    raise RuntimeError(f"Native hooks required but unavailable: {error}") from error

    def set_python_callback_barrier(self, before, after=None):
        """Opt in to publication around actual Python observers/slow MMIO.

        Install the grouped dispatcher before registering ordinary engine
        hooks so its router retains every later observer. Nested callbacks do
        not recursively drain. No work is added to native-only instructions.
        """
        if ((before is not None and not callable(before))
                or (after is not None and not callable(after))):
            raise TypeError('Python callback barriers must be callable or None')
        self._callback_before, self._callback_after = before, after

    def _python_callback(self, kind, callback, *args):
        if self._callback_barrier_depth or (self._callback_before is None
                                           and self._callback_after is None):
            return callback(*args)
        self._callback_barrier_depth += 1
        try:
            if self._callback_before is not None:
                self._callback_before(kind)
            try:
                return callback(*args)
            finally:
                if self._callback_after is not None:
                    self._callback_after(kind)
        finally:
            self._callback_barrier_depth -= 1

    def _install_callback_router(self, uc):
        if self._callback_barrier_uc is not None:
            if self._callback_barrier_uc is not uc:
                raise ValueError('Python callback router belongs to another engine')
            return
        original_add = uc.hook_add
        original_mmio = uc.mmio_map
        def added(htype, callback, user_data=None, begin=1, end=0, aux1=0, aux2=0):
            if not callable(callback):
                return original_add(htype, callback, user_data, begin, end, aux1, aux2)
            callback_kind = _callback_kind(callback)
            def guarded(*args):
                return self._python_callback(callback_kind, callback, *args)
            handle = original_add(htype, guarded, user_data, begin, end, aux1, aux2)
            if htype & UC_HOOK_CODE:
                self._code_hook_epoch += 1
            return handle
        uc.hook_add = added
        def mapped(address, size, read_cb, read_ud, write_cb, write_ud):
            read_kind, write_kind = _callback_kind(read_cb), _callback_kind(write_cb)
            def guarded_read(*args):
                return self._python_callback(read_kind, read_cb, *args)
            def guarded_write(*args):
                return self._python_callback(write_kind, write_cb, *args)
            return original_mmio(address, size,
                guarded_read if callable(read_cb) else read_cb, read_ud,
                guarded_write if callable(write_cb) else write_cb, write_ud)
        uc.mmio_map = mapped
        self._callback_barrier_uc = uc

    @property
    def available(self):
        return self.library is not None

    def _register(self, uc, kind, function, context, keepalive, *, begin=1, end=0):
        handle = binding.uc_hook_h()
        error = binding.uclib.uc_hook_add(uc._uch, ctypes.byref(handle), kind,
            function, context, ctypes.c_uint64(begin), ctypes.c_uint64(end))
        if error:
            raise UcError(error)
        if kind & UC_HOOK_CODE:
            self._code_hook_epoch += 1
        # Match binding hook lifetime: hook_del removes the complete retained
        # tuple only after Unicorn no longer has its native function/context.
        uc._callbacks[handle.value] = (self, *keepalive)
        return handle.value

    def alignment_hook(self, uc, callback):
        if not self.available:
            self.alignment = "python"
            return uc.hook_add(UC_HOOK_MEM_READ, callback)
        callback_kind = _callback_kind(callback)

        @binding.uccallback(uc, binding.HOOK_MEM_ACCESS_CFUNC)
        def guarded(engine, access, address, size, value, unused):
            self._python_callback(callback_kind, callback, engine, access, address, size, value, None)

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

    @property
    def pending_sparse_available(self):
        return bool(self.pending_group_available
                    and getattr(self.library, '_phoneemu_pending_sparse_layout', False)
                    and all(hasattr(self.library, name) for name in (
                        'phoneemu_pending_sparse_size', 'phoneemu_pending_sparse_filter')))

    def _finish_chain_reservation(self, expected=None):
        reservation = self._chain_reservation
        if reservation is None or expected is not None and reservation['group'] is not expected:
            return reservation
        self._chain_reservation = None
        uc = reservation['group'].uc
        if uc.__dict__.get('emu_start') is reservation['wrapper']:
            if reservation['saved'] is reservation['missing']:
                delattr(uc, 'emu_start')
            else:
                uc.emu_start = reservation['saved']
        return reservation

    def enable_pending_code_group(self, uc, *, chain_sparse=False):
        """Opt in before other code observers; fallbacks retain separate hooks."""
        if type(chain_sparse) is not bool:
            raise ValueError('Pending/sparse chaining selection must be boolean')
        if self.pending_group is not None:
            raise RuntimeError('Pending instruction group is already installed')
        if not self.pending_group_available:
            return None
        # Python observer publication also protects scalar/poll extensions in
        # older helpers; it is independent of native request-latch exports.
        self._install_callback_router(uc)
        chained = chain_sparse and self.pending_sparse_available
        group = PendingCodeGroup(uc, native_members=self.committed_poll_available, chained=chained)
        group.callback_runner = self._python_callback
        group.preceded_by_sparse = self.sparse_code is not None
        function = (self.library.phoneemu_pending_sparse_filter if chained
                    else self.library.phoneemu_pending_group_filter)
        group.hook = self._register(uc, UC_HOOK_CODE, function, ctypes.byref(group._state), (group,))
        if chained:
            group._chain_hook = group.hook
        self.pending_group = group
        if chained:
            # A one-shot reservation proves the constructor's consecutive,
            # pretranslation contract. Public CODE registration or execution
            # between these calls prevents fusion; ordinary APIs stay separate.
            missing = object()
            saved = uc.__dict__.get('emu_start', missing)
            original = uc.emu_start
            reservation = dict(group=group, epoch=self._code_hook_epoch,
                add=uc.hook_add, missing=missing, saved=saved, executed=False)
            def started(*args, **kwargs):
                reservation['executed'] = True
                return original(*args, **kwargs)
            reservation['wrapper'] = started
            self._chain_reservation = reservation
            uc.emu_start = started
            group._cancel_chain_reservation = lambda: self._finish_chain_reservation(group)
        return group

    @property
    def sparse_code_available(self):
        return (self.available and hasattr(self.library, 'phoneemu_sparse_code_filter')
                and hasattr(self.library, 'phoneemu_sparse_code_size'))

    @property
    def sparse_code_hash_available(self):
        return (self.sparse_code_available
                and hasattr(self.library, 'phoneemu_sparse_code_hash_filter')
                and hasattr(self.library, 'phoneemu_sparse_code_hash_size'))

    def enable_sparse_code_hooks(self, uc, *, chain_pending=False):
        """Opt in before exact-PC registration; old helpers retain ordinary hooks."""
        if type(chain_pending) is not bool:
            raise ValueError('Pending/sparse chaining selection must be boolean')
        if self.sparse_code is not None:
            raise RuntimeError('Sparse-code dispatcher is already installed')
        if not self.sparse_code_available:
            self._finish_chain_reservation()
            return None
        group = None
        reservation = self._chain_reservation
        valid = bool(reservation is not None and reservation['group'].uc is uc
            and reservation['group'].hook is not None and not reservation['executed']
            and not reservation['group'].preceded_by_sparse
            and reservation['epoch'] == self._code_hook_epoch
            and uc.hook_add is reservation['add']
            and uc.__dict__.get('emu_start') is reservation['wrapper'])
        self._finish_chain_reservation()
        if chain_pending and self.pending_sparse_available:
            if not valid:
                raise ValueError('Pending/sparse fusion requires consecutive registration before guest execution')
            group = reservation['group']
        self.sparse_code = SparseCodeHooks(self, uc, pending_chain=group)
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
        callback_kind = _callback_kind(callback)

        @binding.uccallback(uc, binding.HOOK_CODE_CFUNC)
        def guarded(engine, address, size, unused):
            self._python_callback(callback_kind, callback, engine, address, size, None)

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

    def map_mmio(self, uc, base, size, read_callback, write_callback, *, _cache_class=CachedMMIORead):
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
        cache = _cache_class(uc, base, size, read_callback, write_callback)
        cache._helper = self
        cache.callback_runner = self._python_callback
        if not self.cached_mmio_available:
            uc.mmio_map(base, size, cache._python_read, None, cache._python_write, None)
            return cache

        @binding.uccallback(uc, binding.MMIO_READ_CFUNC)
        def guarded_read(engine, offset, width, data):
            return cache._read_slow(engine, offset, width)

        @binding.uccallback(uc, binding.MMIO_WRITE_CFUNC)
        def guarded_write(engine, offset, width, value, data):
            cache.disarm()
            self._python_callback(cache.write_callback_kind, write_callback,
                                  engine, offset, width, value, None)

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
    def passive_writes_available(self):
        return (self.fragment_transport_available and self.counter_mmio_available
                and getattr(self.library, '_phoneemu_passive_writes_layout', False)
                and all(hasattr(self.library, name) for name in (
                    'phoneemu_passive_write_size', 'phoneemu_passive_write_filter')))

    def map_passive_write_mmio(self, uc, base, size, read_callback, write_callback):
        """Opt in before translation; the board owns safety proofs and replay."""
        return self.map_mmio(uc, base, size, read_callback, write_callback,
                             _cache_class=PassiveWriteMMIO)

    @property
    def counter_mmio_available(self):
        return self.cached_mmio_available and all(hasattr(self.library, name) for name in (
            'phoneemu_counter_mmio_size', 'phoneemu_counter_mmio_read',
            'phoneemu_counter_mmio_write'))

    @property
    def fragment_transport_available(self):
        return self.cached_mmio_available and all(hasattr(self.library, name) for name in (
            'phoneemu_fragment_cached_size', 'phoneemu_fragment_transport_size',
            'phoneemu_fragment_transaction_size', 'phoneemu_fragment_transport_write'))

    @property
    def repeated_counter_available(self):
        return self.counter_mmio_available and all(hasattr(self.library, name) for name in (
            'phoneemu_repeated_counter_size', 'phoneemu_repeated_counter_read',
            'phoneemu_repeated_counter_write', 'phoneemu_repeated_store_filter'))

    @property
    def scalar_mmio_available(self):
        return self.repeated_counter_available and all(hasattr(self.library, name) for name in (
            'phoneemu_scalar_repeated_size', 'phoneemu_scalar_repeated_read',
            'phoneemu_scalar_repeated_write', 'phoneemu_scalar_store_filter',
            'phoneemu_scalar_begin', 'phoneemu_scalar_refresh',
            'phoneemu_scalar_publish'))

    @property
    def live_scalar_reads_available(self):
        return self.scalar_mmio_available and all(hasattr(self.library, name) for name in (
            'phoneemu_live_scalar_repeated_size', 'phoneemu_live_scalar_repeated_read',
            'phoneemu_live_committed_poll_read', 'phoneemu_live_request_latch_read'))

    @property
    def committed_poll_available(self):
        return self.scalar_mmio_available and all(hasattr(self.library, name) for name in (
            'phoneemu_committed_poll_size', 'phoneemu_committed_poll_read',
            'phoneemu_committed_poll_write', 'phoneemu_committed_poll_store',
            'phoneemu_committed_poll_boundary', 'phoneemu_native_pending_support')) and (
                self.library.phoneemu_native_pending_support() == 2)

    def committed_zero_poll(self, cache, fallback_gate):
        """Add an adjacent native member without moving any existing observer."""
        group = self.pending_group
        if (not self.committed_poll_available or group is None or not group.native_members
                or group.preceded_by_sparse
                or not isinstance(cache, RepeatedCounterMMIO) or not cache.committed_polls_available
                or cache._committed_poll_owner is not None
                or cache.closed or fallback_gate.hook is None
                or cache.uc is not group.uc or fallback_gate._group is not group
                or fallback_gate._slot != len(group._members)-1
                or len(group._members) == group.LIMIT):
            return None
        return NativeCommittedPoll(self, cache, fallback_gate)

    @property
    def request_latch_available(self):
        return self.committed_poll_available and all(hasattr(self.library, name) for name in (
            'phoneemu_request_latch_size', 'phoneemu_request_latch_values_size',
            'phoneemu_request_latch_read', 'phoneemu_request_latch_write',
            'phoneemu_request_latch_store'))

    def request_latch(self, cache, *, request_offset, status_offset):
        if (type(request_offset) is not int or type(status_offset) is not int
                or request_offset < 0 or status_offset < 0
                or request_offset % 2 or status_offset % 2
                or request_offset == status_offset
                or request_offset+2 > cache.size or status_offset+2 > cache.size):
            raise ValueError('Request latch requires distinct aligned mapped halfwords')
        if (not self.request_latch_available or not isinstance(cache, RepeatedCounterMMIO)
                or not cache.request_latches_available or cache._request_latch_owner is not None
                or self.pending_group is None or self._callback_barrier_uc is not cache.uc):
            return None
        return NativeRequestLatch(self, cache, request_offset, status_offset)

    @property
    def bit_mask_stores_available(self):
        return self.request_latch_available and all(hasattr(self.library, name) for name in (
            'phoneemu_bit_mask_size', 'phoneemu_bit_mask_read',
            'phoneemu_bit_mask_write', 'phoneemu_bit_mask_store'))

    def bit_mask_stores(self, cache):
        if (not self.bit_mask_stores_available or not isinstance(cache, RepeatedCounterMMIO)
                or not cache.bit_mask_stores_available or cache._bit_mask_owner is not None
                or cache.closed or self._callback_barrier_uc is not cache.uc):
            return None
        return NativeBitMaskStores(self, cache)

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
        cache._helper = self
        cache.callback_runner = self._python_callback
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
            self._python_callback(cache.write_callback_kind, write_callback,
                                  engine, offset, width, value, None)

        cache._state.read_callback = ctypes.cast(guarded_read, ctypes.c_void_p)
        cache._state.write_callback = ctypes.cast(guarded_write, ctypes.c_void_p)
        cache._state.reg_read = ctypes.cast(binding.uclib.uc_reg_read, ctypes.c_void_p)
        scalar_reads = _repeat_writes and self.scalar_mmio_available
        live_scalar_reads = scalar_reads and self.live_scalar_reads_available
        committed_polls = scalar_reads and self.committed_poll_available
        request_latches = committed_polls and self.request_latch_available
        bit_mask_stores = request_latches and self.bit_mask_stores_available
        if _repeat_writes:
            cache.scalar_reads_available = scalar_reads
            cache.live_scalar_reads_available = live_scalar_reads
            cache.committed_polls_available = committed_polls
            cache.request_latches_available = request_latches
            cache.bit_mask_stores_available = bit_mask_stores
            cache.bit_masks.live_reads = int(live_scalar_reads)
        read_function, write_function, context = (
            (self.library.phoneemu_request_latch_read,
             self.library.phoneemu_request_latch_write, ctypes.byref(cache.latch))
            if request_latches else (self.library.phoneemu_committed_poll_read,
             self.library.phoneemu_committed_poll_write, ctypes.byref(cache.poll))
            if committed_polls else (self.library.phoneemu_scalar_repeated_read,
             self.library.phoneemu_scalar_repeated_write, ctypes.byref(cache.scalar))
            if scalar_reads else (self.library.phoneemu_repeated_counter_read,
             self.library.phoneemu_repeated_counter_write, ctypes.byref(cache.repeated))
            if _repeat_writes else (self.library.phoneemu_counter_mmio_read,
                                   self.library.phoneemu_counter_mmio_write, ctypes.byref(cache.counter)))
        if live_scalar_reads:
            read_function = (self.library.phoneemu_live_request_latch_read if request_latches else
                             self.library.phoneemu_live_committed_poll_read if committed_polls else
                             self.library.phoneemu_live_scalar_repeated_read)
        if bit_mask_stores:
            read_function, write_function, context = (self.library.phoneemu_bit_mask_read,
                self.library.phoneemu_bit_mask_write, ctypes.byref(cache.bit_masks))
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
        callback_kind = _callback_kind(callback)

        @binding.uccallback(uc, binding.HOOK_MEM_ACCESS_CFUNC)
        def guarded(engine, access, address, width, value, unused):
            self._python_callback(callback_kind, callback,
                                  engine, access, address, width, value, user_data)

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
