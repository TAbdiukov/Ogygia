"""Optional native transport for a proved passive RAM-write counter."""
import ctypes

from unicorn import UC_HOOK_MEM_WRITE
from unicorn.unicorn_py3 import unicorn as binding

from .native_hooks import MemoryByteProof


class _State(ctypes.Structure):
    _fields_ = [('callback', ctypes.c_void_p), ('proofs', ctypes.c_void_p),
                ('begin', ctypes.c_uint64), ('end', ctypes.c_uint64),
                ('value', ctypes.c_uint64), ('accepted', ctypes.c_uint64),
                ('proof_count', ctypes.c_uint32), ('active', ctypes.c_uint32)]


def create(hooks, uc, callback, *, begin, size, value=0, callback_kind=None, fixed_span=False):
    if type(fixed_span) is not bool:
        raise ValueError('Fixed RAM span selection must be boolean')
    library = hooks.library
    filter_name = ('phoneemu_counted_fixed_ram_write_filter' if fixed_span
                   else 'phoneemu_counted_memory_write_filter')
    function = getattr(library, filter_name, None)
    size_function = getattr(library, 'phoneemu_counted_memory_write_size', None)
    if function is None or size_function is None:
        return None
    size_function.argtypes, size_function.restype = [], ctypes.c_uint32
    if size_function() != ctypes.sizeof(_State):
        return None
    return CountedMemoryWrites(hooks, uc, callback, begin, size, value, callback_kind,
                               function, fixed_span)


class CountedMemoryWrites:
    """Share the diagnostic count at the original pre-write observation.

    Ownership proofs reference live host allocations, not copied guest values.
    The owner must revoke before callbacks that can change its observer policy.
    Full guarded Python delivery remains the fallback and exception boundary.
    """
    def __init__(self, hooks, uc, callback, begin, size, value, callback_kind, function, fixed_span):
        if (type(begin) is not int or type(size) is not int or begin < 0 or size <= 0
                or begin+size > 1 << 32 or not callable(callback)
                or callback_kind is not None and not callable(callback_kind)):
            raise ValueError('Counted RAM writes require a bounded ARM memory span and callback')
        self.hooks, self.uc, self.callback = hooks, uc, callback
        self.callback_kind = callback_kind
        self.fixed_span = fixed_span
        self._state = _State(begin=begin, end=begin+size)
        self.value = value
        self._proofs = self._owners = None

        @binding.uccallback(uc, binding.HOOK_MEM_ACCESS_CFUNC)
        def fallback(engine, access, address, width, stored, unused):
            kind = callback_kind() if callback_kind is not None else 'observer'
            hooks._python_callback(kind, callback, engine, access, address, width, stored, None)

        self._callback = fallback
        self._state.callback = ctypes.cast(fallback, ctypes.c_void_p)
        function.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_uint64,
                             ctypes.c_int, ctypes.c_int64, ctypes.c_void_p]
        function.restype = None
        self.hook = hooks._register(uc, UC_HOOK_MEM_WRITE, function,
            ctypes.byref(self._state), (self, fallback), begin=begin, end=begin+size-1)

    @property
    def begin(self):
        return self._state.begin

    @property
    def value(self):
        return self._state.value

    @value.setter
    def value(self, value):
        if type(value) is not int or not 0 <= value < 1 << 64:
            raise ValueError('Native diagnostic count must fit an unsigned 64-bit integer')
        self._state.value = value

    @property
    def accepted(self):
        return self._state.accepted

    @property
    def active(self):
        return bool(self._state.active)

    def prepare(self, proofs, *, owners=()):
        if self.hook is None:
            raise RuntimeError('Cannot publish a closed RAM-write observer')
        if self.fixed_span:
            raise RuntimeError('Fixed RAM-write observer cannot publish dynamic ownership proofs')
        proofs = tuple(proofs)
        if not 1 <= len(proofs) <= 16:
            raise ValueError('Counted RAM writes require one to sixteen live byte proofs')
        retained, rows = [], []
        for actual, expected in proofs:
            if (not isinstance(actual, ctypes.Array) or type(expected) is not bytes
                    or not expected or ctypes.sizeof(actual) != len(expected)):
                raise ValueError('RAM-write proofs require equally sized live arrays and immutable bytes')
            rows.append(MemoryByteProof(ctypes.addressof(actual),
                ctypes.cast(ctypes.c_char_p(expected), ctypes.c_void_p), len(expected)))
            retained.extend((actual, expected))
        self.revoke()
        self._proofs = (MemoryByteProof*len(rows))(*rows)
        self._owners = (*retained, *owners)
        self._state.proofs = ctypes.addressof(self._proofs)
        self._state.proof_count = len(rows)
        self.resume()

    def resume(self):
        if self.hook is None or (self._proofs is None and not self.fixed_span):
            raise RuntimeError('RAM-write observer has no live ownership proof')
        self._state.active = 1

    def revoke(self):
        self._state.active = 0

    def close(self):
        self.revoke()
        if self.hook is not None:
            self.uc.hook_del(self.hook)
            self.hook = None
        self._proofs = self._owners = None
