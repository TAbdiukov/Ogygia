"""Fit initial host windows inside the work area, including their native frames."""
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


def _windows_frame_insets(pg):
    """Measure the created SDL window in the caller's existing DPI coordinates."""
    import ctypes
    from ctypes import wintypes

    handle = pg.display.get_wm_info().get('window')
    if type(handle) is not int or handle <= 0:
        raise OSError('SDL has no native Windows handle')
    user32 = ctypes.windll.user32
    get_window_rect = user32.GetWindowRect
    get_window_rect.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.RECT)]
    get_window_rect.restype = wintypes.BOOL
    get_client_rect = user32.GetClientRect
    get_client_rect.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.RECT)]
    get_client_rect.restype = wintypes.BOOL
    client_to_screen = user32.ClientToScreen
    client_to_screen.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.POINT)]
    client_to_screen.restype = wintypes.BOOL
    outer, client, origin = wintypes.RECT(), wintypes.RECT(), wintypes.POINT()
    if (not get_window_rect(handle, ctypes.byref(outer))
            or not get_client_rect(handle, ctypes.byref(client))
            or not client_to_screen(handle, ctypes.byref(origin))):
        raise OSError('Cannot measure the native SDL window frame')
    width, height = client.right-client.left, client.bottom-client.top
    surface = pg.display.get_surface()
    if surface is None or surface.get_size() != (width, height):
        raise OSError('Native and SDL client coordinates differ')
    insets = (origin.x-outer.left, origin.y-outer.top,
              outer.right-origin.x-width, outer.bottom-origin.y-height)
    if any(value < 0 for value in insets):
        raise OSError('Invalid native SDL window frame')
    return insets


def window_frame_insets(pg, work_area):
    """Use measured borders only with a verified taskbar-free Windows work area."""
    if sys.platform == 'win32' and pg.display.get_driver() == 'windows':
        try:
            if _windows_work_area() == work_area:
                return _windows_frame_insets(pg)
        except (AttributeError, OSError, TypeError, ValueError, pg.error):
            pass
    return None


def client_bounds(work_area, frame_insets=None):
    """Subtract actual frame/title sizes, or retain the unknown-desktop reserve."""
    if frame_insets is None:
        horizontal, vertical = 64, 112
    else:
        if (len(frame_insets) != 4
                or any(type(value) is not int or value < 0 for value in frame_insets)):
            raise ValueError('Window frame requires four nonnegative integer insets')
        left, top, right, bottom = frame_insets
        horizontal, vertical = left+right, top+bottom
    return max(1, work_area[2]-horizontal), max(1, work_area[3]-vertical)


def center_initial_window(pg, work_area, frame_insets=None):
    """Place only the first window; later resizes retain the user's position."""
    try:
        # pygame-ce's surface display API still needs this compatibility
        # adapter; replacing display.set_mode is a separate renderer change.
        with warnings.catch_warnings():
            warnings.simplefilter('ignore', DeprecationWarning)
            window = pg.Window.from_display_module()
        width, height = window.size
        left, top, available_width, available_height = work_area
        if frame_insets is None:
            frame_insets = window_frame_insets(pg, work_area)
        if frame_insets is not None:
            border_left, border_top, border_right, border_bottom = frame_insets
            outer_width = width+border_left+border_right
            outer_height = height+border_top+border_bottom
            window.position = (left+max(0, (available_width-outer_width)//2)+border_left,
                               top+max(0, (available_height-outer_height)//2)+border_top)
            return
        # SDL positions the client origin. Keep additional space above it for
        # a title bar even when scale 1 is taller than the available desktop.
        window.position = (left + max(16, (available_width - width) // 2),
                           top + max(48, (available_height - height) // 2))
    except (AttributeError, pg.error):
        # Some embedded/headless drivers leave placement to their host.
        pass
