"""Optional native observers for the pinned Unicorn 2.1.4 Python binding.

Only cheap host-side filters/ring writes move to C. ARM7 compatibility decoding,
validation, traps, MMIO cancellation and exception propagation remain unchanged.
Missing/incompatible native helpers retain the complete Python implementation.
"""
import ctypes
from pathlib import Path
import sys

from unicorn import UcError, UC_HOOK_BLOCK, UC_HOOK_CODE, UC_HOOK_MEM_READ
from unicorn.unicorn_py3 import unicorn as binding

ABI_VERSION = 1
DLL_NAME = "w5200_native.dll"


class _BlockEntry(ctypes.Structure):
    _fields_ = [("address", ctypes.c_uint64), ("size", ctypes.c_uint32)]


class _BlockRing(ctypes.Structure):
    _fields_ = [("total", ctypes.c_uint64), ("next", ctypes.c_uint32),
                ("count", ctypes.c_uint32), ("entries", _BlockEntry * 32)]


class _PendingCodeState(ctypes.Structure):
    _fields_ = [("callback", ctypes.c_void_p), ("active", ctypes.c_uint32)]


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

    @property
    def active(self):
        return bool(self._state.active)

    def arm(self):
        if self.hook is None:
            raise RuntimeError('Cannot arm a closed instruction-boundary hook')
        self._state.active = 1

    def disarm(self):
        self._state.active = 0

    def _python(self, uc, address, size, data):
        if self.active:
            self.callback(uc, address, size, data)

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

    def _register(self, uc, kind, function, context, keepalive):
        handle = binding.uc_hook_h()
        error = binding.uclib.uc_hook_add(uc._uch, ctypes.byref(handle), kind,
            function, context, ctypes.c_uint64(1), ctypes.c_uint64(0))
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

    def pending_code_hook(self, uc, callback):
        """Observe the next actual instruction after arm(), even in cached code.

        The global hook is installed before translation and remains present.
        No address prediction, branch substitution or block-end deferral is
        involved. Callback exceptions use Unicorn's original guarded wrapper.
        """
        if not callable(callback):
            raise TypeError('Instruction-boundary callback must be callable')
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

    def snapshot(self):
        result = {"requested": self.mode,
                  "backend": "native" if self.available else "python",
                  "alignment": self.alignment,
                  "block_history": "native" if self.history is not None else "python",
                  "pending_code": "native" if self.pending_code_available else "python"}
        if self.path is not None:
            result["library"] = str(self.path)
            result["abi"] = ABI_VERSION
        if self.reason:
            result["fallback_reason"] = self.reason
        if self.history is not None:
            result["total_blocks"] = self.history.total_blocks
        return result
