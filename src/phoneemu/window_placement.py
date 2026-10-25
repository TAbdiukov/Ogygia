"""Conservative initial host-window placement, independent of phone geometry."""
from __future__ import annotations

import sys
import warnings


def _windows_work_area():
    """Use the pointer's monitor and exclude its taskbar/docked desktop bars."""
    import ctypes
    from ctypes import wintypes

    class MonitorInfo(ctypes.Structure):
        _fields_ = [('size', wintypes.DWORD), ('monitor', wintypes.RECT),
                    ('work', wintypes.RECT), ('flags', wintypes.DWORD)]

    user32 = ctypes.windll.user32
    point = wintypes.POINT()
    if not user32.GetCursorPos(ctypes.byref(point)):
        raise OSError('Cannot locate the current monitor')
    monitor_from_point = user32.MonitorFromPoint
    monitor_from_point.argtypes = [wintypes.POINT, wintypes.DWORD]
    monitor_from_point.restype = wintypes.HANDLE
    get_monitor_info = user32.GetMonitorInfoW
    get_monitor_info.argtypes = [wintypes.HANDLE, ctypes.POINTER(MonitorInfo)]
    get_monitor_info.restype = wintypes.BOOL
    monitor = monitor_from_point(point, 2)  # MONITOR_DEFAULTTONEAREST
    info = MonitorInfo()
    info.size = ctypes.sizeof(info)
    if not monitor or not get_monitor_info(monitor, ctypes.byref(info)):
        raise OSError('Cannot read the current monitor work area')
    rect = info.work
    return rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top


def startup_work_area(pg):
    """Return screen coordinates in SDL's non-high-DPI window coordinate space."""
    if sys.platform == 'win32' and pg.display.get_driver() == 'windows':
        try:
            area = _windows_work_area()
            if area[2] > 0 and area[3] > 0:
                return area
        except (AttributeError, OSError):
            pass
    width, height = pg.display.get_desktop_sizes()[0]
    return 0, 0, max(1, width), max(1, height)


def client_bounds(work_area):
    """Leave room for frame/title, desktop panels and a forgiving outer margin."""
    return max(1, work_area[2] - 64), max(1, work_area[3] - 112)


def center_initial_window(pg, work_area):
    """Place only the first window; later resizes retain the user's position."""
    try:
        # pygame-ce's surface display API still needs this compatibility
        # adapter; replacing display.set_mode is a separate renderer change.
        with warnings.catch_warnings():
            warnings.simplefilter('ignore', DeprecationWarning)
            window = pg.Window.from_display_module()
        width, height = window.size
        left, top, available_width, available_height = work_area
        # SDL positions the client origin. Keep additional space above it for
        # a title bar even when scale 1 is taller than the available desktop.
        window.position = (left + max(16, (available_width - width) // 2),
                           top + max(48, (available_height - height) // 2))
    except (AttributeError, pg.error):
        # Some embedded/headless drivers leave placement to their host.
        pass
