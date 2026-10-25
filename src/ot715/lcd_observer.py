"""Optional stable-ABI companion for already accepted LCD observation rows."""
import ctypes
from collections import Counter, deque
from functools import lru_cache
import hashlib
import json
import os
from pathlib import Path
import sys

from phoneemu.trace import Trace

_TRACE_CALL = Trace.__call__
_COUNTER_MISSING = Counter.__missing__

DLL_NAME = 'ot715_lcd_observer.dll'
METADATA_NAME = 'lcd-observer-build.json'
ABI = 2


def _candidate_paths():
    override = os.environ.get('OT715_LCD_OBSERVER_LIBRARY')
    if override:
        yield Path(override).resolve()
        return
    package = Path(__file__).resolve().parent
    yield package/'native'/DLL_NAME
    if not getattr(sys, 'frozen', False):
        yield package.parents[1]/'build'/'ot715-lcd'/DLL_NAME


class Observer:
    def __init__(self, path):
        self.path = path
        metadata = json.loads(path.with_name(METADATA_NAME).read_text())
        if (not isinstance(metadata, dict) or metadata.get('abi') != ABI
                or metadata.get('limited_api') != '0x030b0000' or metadata.get('library') != DLL_NAME
                or metadata.get('library_sha256') != hashlib.sha256(path.read_bytes()).hexdigest()
                or metadata.get('library_bytes') != path.stat().st_size):
            raise ValueError('LCD observer library identity differs')
        if not getattr(sys, 'frozen', False):
            source = Path(__file__).resolve().parent/'native'/'lcd_observer.c'
            if metadata.get('source_sha256') != hashlib.sha256(source.read_bytes()).hexdigest():
                raise ValueError('LCD observer source identity differs')
        self.metadata = metadata
        self.native = ctypes.PyDLL(str(path))
        self.native.ot715_lcd_observer_abi.argtypes = []
        self.native.ot715_lcd_observer_abi.restype = ctypes.c_uint32
        if self.native.ot715_lcd_observer_abi() != ABI:
            raise ValueError('LCD observer ABI differs')
        self.native.ot715_lcd_observer_replay.argtypes = [ctypes.py_object]*3
        self.native.ot715_lcd_observer_replay.restype = ctypes.c_ssize_t
        self._filtered = getattr(self.native, 'ot715_lcd_observer_replay_filtered_trace', None)
        if self._filtered is not None:
            self._filtered.argtypes = [ctypes.py_object]*4
            self._filtered.restype = ctypes.c_ssize_t

    def replay(self, bus, rows, time_unit):
        trace = bus.trace
        canonical = (type(trace) is Trace
                and Trace.__call__ is _TRACE_CALL
                and Trace.__getattribute__ is object.__getattribute__
                and Trace.__setattr__ is object.__setattr__)
        state = object.__getattribute__(trace, '__dict__') if canonical else {}
        if (self._filtered is not None and canonical
                and Counter.__missing__ is _COUNTER_MISSING
                and Counter.__getitem__ is dict.__getitem__
                and Counter.__setitem__ is dict.__setitem__
                and not any(name in Trace.__dict__ for name in
                            ('recent', 'counts', 'suppressed', 'seq', 'categories'))
                and type(state.get('recent')) is deque and type(state.get('counts')) is Counter
                and type(state.get('suppressed')) is Counter and type(state.get('seq')) is int
                and type(state.get('categories')) is set
                and all(type(category) is str for category in state['categories'])
                and 'lcd' not in state['categories'] and 'lcd_bytes' not in state['categories']):
            return self._filtered(bus, rows, time_unit, trace)
        return self.native.ot715_lcd_observer_replay(bus, rows, time_unit)


@lru_cache(maxsize=1)
def get_observer():
    if sys.platform != 'win32' or sys.version_info < (3, 11) or ctypes.sizeof(ctypes.c_void_p) != 8:
        return None
    try:
        path = next((path for path in _candidate_paths() if path.is_file()), None)
        return Observer(path) if path is not None else None
    except (OSError, ValueError, TypeError, AttributeError):
        return None
