"""Optional fresh native history/namespace scans; never a validation cache."""
import ctypes
from functools import lru_cache
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
import sysconfig
import weakref

from phoneemu.memory import AddressSpace, MemoryRegion

DLL_NAME = 'ot756_clock_history.dll'
METADATA_NAME = 'clock-history-build.json'
ABI = 1
KEYS = ('generation','tcb','stack_kind','stack_base','stack_size','interrupted_sp','sp',
        'first_ticks','first_epoch','retired_ticks','retired_epoch','status_first','status_final','irq_depth')


def _release_shape_programs(programs, release):
    for _, pointer in programs.values():
        release(pointer)
    programs.clear()


class Validator:
    def __init__(self, path):
        self.path = Path(path)
        metadata = json.loads(self.path.with_name(METADATA_NAME).read_text())
        if (type(metadata) is not dict or type(metadata.get('abi')) is not int or metadata.get('abi') != ABI
                or metadata.get('limited_api') != '0x030b0000'
                or metadata.get('library') != DLL_NAME
                or metadata.get('library_sha256') != sha256(self.path.read_bytes()).hexdigest()
                or type(metadata.get('library_bytes')) is not int
                or metadata.get('library_bytes') != self.path.stat().st_size):
            raise ValueError('OT756 clock history library identity differs')
        if not getattr(sys,'frozen',False):
            source = Path(__file__).resolve().parent/'native'/'clock_history.c'
            if metadata.get('source_sha256') != sha256(source.read_bytes()).hexdigest():
                raise ValueError('OT756 clock history source identity differs')
        self.native = ctypes.PyDLL(str(self.path))  # Keep the GIL for the entire fresh scan.
        self.native.ot756_clock_history_abi.argtypes = []
        self.native.ot756_clock_history_abi.restype = ctypes.c_uint32
        if self.native.ot756_clock_history_abi() != ABI:
            raise ValueError('OT756 clock history ABI differs')
        self.validate = self.native.ot756_clock_history_validate
        self.validate.argtypes = [ctypes.py_object]*5
        self.validate.restype = ctypes.c_int
        self.counts = self.native.ot756_clock_history_counts
        self.counts.argtypes = [ctypes.POINTER(ctypes.c_uint64)]
        self.counts.restype = None
        self.queued_history = getattr(self.native, 'ot756_queued_history_validate', None)
        if self.queued_history is not None:
            self.queued_history.argtypes = [ctypes.py_object]*3
            self.queued_history.restype = ctypes.c_int
        for name, symbol, arguments in (
                ('deadline_history', 'ot756_deadline_history_validate', 3),
                ('source0_history', 'ot756_source0_history_validate', 3),
                ('u16_tuple', 'ot756_u16_tuple_validate', 1),
                ('instruction_ranges', 'ot756_instruction_ranges_match', 4)):
            scan = getattr(self.native, symbol, None)
            if scan is not None:
                scan.argtypes = [ctypes.py_object]*arguments
                scan.restype = ctypes.c_int
            setattr(self, name, scan)
        self.class_shapes = self.type_dict_pointer = None
        self.ft17_owners = None
        try:
            # Resolve this optional 3.12+ API from the running CPython rather
            # than adding a newer symbol to the library's 3.11 stable imports.
            type_dict = ctypes.pythonapi.PyType_GetDict
            comparator = self.native.ot756_class_shapes_match
        except AttributeError:
            pass  # Older companions/runtimes retain the full Python proof.
        else:
            comparator.argtypes = [ctypes.py_object, ctypes.c_void_p]
            comparator.restype = ctypes.c_int
            self.class_shapes = comparator
            self.type_dict_pointer = ctypes.cast(type_dict, ctypes.c_void_p)
            ft17 = getattr(self.native, 'ot756_ft17_owners_match', None)
            if ft17 is not None:
                ft17.argtypes = [ctypes.py_object]*5 + [ctypes.c_void_p]
                ft17.restype = ctypes.c_int
                self.ft17_owners = ft17
        self.metadata = metadata
        self.shape_prepare = self.shape_match = self.owner_match = None
        self._shape_programs = {}
        self._original_shapes, self._original_owners = self.class_shapes, self.ft17_owners
        try:
            prepare = self.native.ot756_class_shapes_prepare
            release = self.native.ot756_class_shapes_release
            match = self.native.ot756_class_shapes_prepared_match
            owners = self.native.ot756_ft17_owners_prepared_match
        except AttributeError:
            pass
        else:
            prepare.argtypes = [ctypes.py_object]; prepare.restype = ctypes.c_void_p
            release.argtypes = [ctypes.c_void_p]; release.restype = None
            match.argtypes = [ctypes.c_void_p]*2; match.restype = ctypes.c_int
            owners.argtypes = [ctypes.py_object,ctypes.py_object,ctypes.c_void_p,
                               ctypes.py_object,ctypes.py_object,ctypes.c_void_p]
            owners.restype = ctypes.c_int
            self.shape_prepare, self.shape_match, self.owner_match = prepare, match, owners
            weakref.finalize(self, _release_shape_programs, self._shape_programs, release)

    def shape_program(self, shapes):
        """Retain only parsed immutable expected bindings, never live results."""
        row = self._shape_programs.get(id(shapes))
        if row is not None and row[0] is shapes:
            return row[1]
        if self.shape_prepare is None or len(self._shape_programs) >= 32:
            return None
        pointer = self.shape_prepare(shapes)
        if pointer:
            self._shape_programs[id(shapes)] = (shapes,pointer)
        return pointer


@lru_cache(maxsize=1)
def get_validator():
    # This companion targets the GIL ABI/python3.dll, not the separate abi3t.
    if (sys.implementation.name != 'cpython' or sys.platform != 'win32'
            or sys.version_info < (3,11) or ctypes.sizeof(ctypes.c_void_p) != 8
            or sysconfig.get_config_var('Py_GIL_DISABLED') or 't' in getattr(sys,'abiflags','')):
        return None
    override = os.environ.get('OT756_CLOCK_HISTORY_LIBRARY')
    package = Path(__file__).resolve().parent
    paths = [Path(override).resolve()] if override else [package/'native'/DLL_NAME]
    if not override and not getattr(sys,'frozen',False):
        paths.append(package.parents[1]/'build'/'ot756-clock'/DLL_NAME)
    try:
        path = next((p for p in paths if p.is_file()),None)
        return Validator(path) if path is not None else None
    except (OSError,ValueError,TypeError,AttributeError):
        return None


def status():
    """Host-only benchmark provenance; counters do not authorize any read."""
    validator = get_validator()
    if validator is None:
        return dict(policy='python-full-retired-history',available=False,
                    reason='Optional compatible CPython companion unavailable')
    counts = (ctypes.c_uint64*2)()
    validator.counts(counts)
    return dict(policy='native-fresh-retired-history-v1',available=True,
                path=str(validator.path),library_sha256=validator.metadata['library_sha256'],
                source_sha256=validator.metadata['source_sha256'],abi=ABI,
                calls=counts[0],accepted=counts[1],declined=counts[0]-counts[1])


def snapshot():
    return status()


def class_shapes_match(shapes):
    """Return True only after a fresh exact live class-namespace identity scan.

    None requests the original Python proof, including for a mismatch, custom
    metaclass, changed order, unsupported grammar or unavailable optional API.
    Only the original shape tuples and runtime function binding are retained;
    every namespace and every key/value identity is observed anew per call.
    """
    validator = get_validator()
    if type(validator) is not Validator or validator.class_shapes is None:
        return None
    if validator.class_shapes is validator._original_shapes and validator.shape_match is not None:
        pointer = validator.shape_program(shapes)
        if pointer:
            return True if validator.shape_match(pointer, validator.type_dict_pointer) == 1 else None
    return True if validator.class_shapes(shapes, validator.type_dict_pointer) == 1 else None


def ft17_owners_match(machine, view, classes, instances):
    """Batch fresh FT17 class and instance guards under the GIL."""
    validator = get_validator()
    if type(validator) is not Validator or validator.ft17_owners is None:
        return None
    if validator.ft17_owners is validator._original_owners and validator.owner_match is not None:
        pointer = validator.shape_program(classes)
        if pointer:
            return True if validator.owner_match(machine, view, pointer, instances,
                                                  '__mro__', validator.type_dict_pointer) == 1 else None
    if validator.ft17_owners(machine, view, classes, instances,
                             '__mro__', validator.type_dict_pointer) == 1:
        return True
    return None


def accepts(clock):
    """Success means this actual history passed every original scalar check.

    Decline is deliberately nondiagnostic: the original Python loop decides
    errors, supports arbitrary Python integers and custom ownership methods.
    Only immutable keys/library identity are reused between calls.
    """
    validator = get_validator()
    if validator is None:
        return False
    from . import frame_clock as f
    from . import time_grid
    from .machine import OT756Machine, COPY_RANGES, LOW_RAM_END, MAIN_RAM_END
    from .profile import OT756Profile
    if (type(clock) is not f.Source1PeriodicClock
            or f.Source1PeriodicClock.__getattribute__ is not object.__getattribute__
            or any(getattr(getattr(clock,name),'__func__',None) is not method
                for name,method in zip(('_ram','_frame_sp'),f._HISTORY_NATIVE_METHODS))
            or f.nonnegative_integer_fields is not f._HISTORY_NATIVE_METHODS[2]
            or f.ticks_for_frame is not f._HISTORY_NATIVE_METHODS[3]
            or time_grid.corrected is not f._HISTORY_NATIVE_METHODS[4]
            or any(type(getattr(time_grid,k)) is not t for k,t in (
                ('COUNTER_NUMERATOR',int),('COUNTER_DENOMINATOR',int),('LEGACY',str),('COUNTER',str)))
            or f._HISTORY_FIELDS is not f._HISTORY_NATIVE_GRAMMAR[0]
            or f._HISTORY_INTEGERS is not f._HISTORY_NATIVE_GRAMMAR[1]
            or type(clock.machine) is not OT756Machine
            or OT756Machine.__getattribute__ is not object.__getattribute__
            or any('profile' in vars(cls) or 'memory' in vars(cls) for cls in OT756Machine.__mro__)
            or type(clock.machine.profile) is not OT756Profile
            or OT756Profile.__getattribute__ is not object.__getattribute__
            or type(vars(OT756Profile).get('virtual_frame_timebase')) is not str
            or type(clock.machine.memory) is not AddressSpace
            or type(clock.machine.memory.descriptors) is not list
            or any(actual is not expected for actual,expected in zip(
                (AddressSpace.__getattribute__,vars(AddressSpace).get('descriptors')),
                f._HISTORY_NATIVE_MEMORY_ACCESS))
            or any(actual is not expected for actual,expected in zip(
                (MemoryRegion.__getattribute__,*(vars(MemoryRegion).get(k) for k in ('base','size','permissions'))),
                f._HISTORY_NATIVE_REGION_ACCESS))):
        return False
    regions = clock.machine.memory.descriptors
    if any(type(r) is not MemoryRegion for r in regions):
        return False
    bounds = tuple((r.base,r.size,r.permissions) for r in regions)
    context = (clock.serviced,f.ticks_for_frame(clock,1,clock.arm['ticks']),clock.arm['epoch'],
        clock.last_ticks,clock.last_epoch,f.HANDLER_SP,f.IRQ_WORKSPACE_LOW,f.DISPATCH_R8,
        f.BOOTSTRAP_BASE,f.BOOTSTRAP_SIZE,LOW_RAM_END,MAIN_RAM_END)
    return validator.validate(tuple(clock.history),bounds,context,COPY_RANGES,KEYS) == 1
