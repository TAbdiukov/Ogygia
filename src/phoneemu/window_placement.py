"""Fit host windows inside the work area, including their native frames."""
from __future__ import annotations

import ctypes
from dataclasses import dataclass
from functools import cache
from pathlib import Path
import sys
import warnings


# Reserve space for decorations and desktop panels when the backend lacks
# more precise measurements.
_FALLBACK_FRAME = (32, 64, 32, 48)
_SDL_WM_MANAGED = 0x01 | 0x40 | 0x80  # FULLSCREEN, MINIMIZED, MAXIMIZED


@dataclass(frozen=True)
class WindowPlacement:
    work_area: tuple[int, int, int, int]
    frame_insets: tuple[int, int, int, int] | None
    position: tuple[int, int] | None

    @property
    def client_size(self):
        return client_bounds(self.work_area, self.frame_insets)

    def keep_visible(self, pg):
        if self.position is None:
            return
        x, y, width, height = self.work_area
        left, top, right, bottom = self.frame_insets or _FALLBACK_FRAME
        client_width, client_height = pg.display.get_window_size()
        min_x, min_y = x + left, y + top
        max_x = max(min_x, x + width - right - client_width)
        max_y = max(min_y, y + height - bottom - client_height)
        old_x, old_y = self.position
        position = (max(min_x, min(old_x, max_x)), max(min_y, min(old_y, max_y)))
        try:
            if position != pg.display.get_window_position():
                pg.display.set_window_position(position)
        except pg.error:
            # The window manager may take over placement during the resize.
            pass


class _SDLRect(ctypes.Structure):
    _fields_ = [(name, ctypes.c_int) for name in ('x', 'y', 'w', 'h')]


@cache
def _sdl_window_api(library):
    sdl = ctypes.CDLL(str(library))
    sdl.SDL_GetWindowFromID.argtypes = [ctypes.c_uint32]
    sdl.SDL_GetWindowFromID.restype = ctypes.c_void_p
    sdl.SDL_GetWindowDisplayIndex.argtypes = [ctypes.c_void_p]
    sdl.SDL_GetWindowDisplayIndex.restype = ctypes.c_int
    sdl.SDL_GetDisplayUsableBounds.argtypes = [ctypes.c_int, ctypes.POINTER(_SDLRect)]
    sdl.SDL_GetDisplayUsableBounds.restype = ctypes.c_int
    sdl.SDL_GetWindowBordersSize.argtypes = [ctypes.c_void_p] + [ctypes.POINTER(ctypes.c_int)] * 4
    sdl.SDL_GetWindowBordersSize.restype = ctypes.c_int
    sdl.SDL_GetWindowFlags.argtypes = [ctypes.c_void_p]
    sdl.SDL_GetWindowFlags.restype = ctypes.c_uint32
    return sdl


def _sdl_window_metrics(pg, window_id):
    """Query the SDL2 instance already used by pygame's display module."""
    if pg.get_sdl_version()[0] != 2:
        raise OSError('Window metrics require SDL2')
    library = Path(pg.display.__file__)
    if sys.platform == 'win32':
        library = library.with_name('SDL2.dll')
    sdl = _sdl_window_api(library)
    window = sdl.SDL_GetWindowFromID(window_id)
    if not window:
        raise OSError('No active SDL window')
    display_index = sdl.SDL_GetWindowDisplayIndex(window)
    area = _SDLRect()
    if (display_index < 0 or sdl.SDL_GetDisplayUsableBounds(display_index, ctypes.byref(area))
            or area.w <= 0 or area.h <= 0):
        raise OSError('No usable area for the SDL window')
    top, left, bottom, right = (ctypes.c_int() for _ in range(4))
    border_values = (top, left, bottom, right)
    insets = None
    if not sdl.SDL_GetWindowBordersSize(window, *(ctypes.byref(value) for value in border_values)):
        insets = (left.value, top.value, right.value, bottom.value)
        if min(insets) < 0:
            insets = None
    movable = not (sdl.SDL_GetWindowFlags(window) & _SDL_WM_MANAGED)
    return (area.x, area.y, area.w, area.h), insets, movable


def _display_window(pg):
    # Reuse the SDL window owned by the legacy surface display API.
    with warnings.catch_warnings():
        warnings.simplefilter('ignore', DeprecationWarning)
        return pg.Window.from_display_module()


def current_window_placement(pg):
    """Measure the active window's monitor before a layout change."""
    driver = pg.display.get_driver()
    if driver in ('dummy', 'offscreen'):
        return None
    try:
        area, insets, movable = _sdl_window_metrics(pg, _display_window(pg).id)
    except (AttributeError, OSError, pg.error):
        # Desktop sizes lack monitor origins and available work areas.
        desktops = pg.display.get_desktop_sizes()
        if len(desktops) == 1:
            return WindowPlacement((0, 0, *desktops[0]), None, None)
        return None

    position = None
    if movable and driver != 'wayland':
        try:
            position = pg.display.get_window_position()
        except pg.error:
            pass
    return WindowPlacement(area, insets, position)


def _windows_work_area():
    """Use the pointer's monitor and exclude its taskbar/docked desktop bars."""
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
        frame_insets = _FALLBACK_FRAME
    if (len(frame_insets) != 4
            or any(type(value) is not int or value < 0 for value in frame_insets)):
        raise ValueError('Window frame requires four nonnegative integer insets')
    left, top, right, bottom = frame_insets
    return max(1, work_area[2] - left - right), max(1, work_area[3] - top - bottom)


def center_initial_window(pg, work_area, frame_insets=None):
    """Center the first window within its monitor's usable area."""
    try:
        window = _display_window(pg)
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
