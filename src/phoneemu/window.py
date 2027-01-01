"""Shared pygame phone window; model adapters own input and firmware behavior."""
from collections import deque
from dataclasses import dataclass
from datetime import datetime
from io import BytesIO
from itertools import count
from math import isfinite, pi
from pathlib import Path
from time import monotonic
from types import MappingProxyType
from typing import Callable, Mapping

from . import APP_NAME, window_placement
from .about_logo import AboutLogo, set_window_icon
from .gateway_combo import GatewayCombo
from .host_actions import ABOUT_LABEL, MEDIA_PLAYER_LABEL, REBOOT_PHONE_LABEL
from .info_dialog import draw_about_dialog, draw_attribution, draw_info_dialog, fit_text, layout_info_dialog
from .menu_bar import (DESTRUCTIVE_BUTTON_FILL, MENU_FOCUS, MENU_HEIGHT, MENU_MARGIN, MUTED, draw_bar,
                       draw_checkbox, draw_popup, draw_row, draw_status_strip, layout_popup, layout_tabs,
                       status_strip_rect, tab_label, tab_width)
from .palette_menu import PaletteMenu
from .screen_palettes import (DEVICE_DEFAULT, SCREEN_PALETTES, load_palette_preference,
                              palette_preference_path, resolve_palette_id, save_palette_preference,
                              tint_lcd)
from .startup_settings import DEFAULT_MODE, MODE_LABELS, MODES, restarts_now, validate_mode
from .wap_gateway import (GATEWAY_ENTRY_HINT, GATEWAY_INPUT_LIMIT, OPEN_ID_GATEWAY, REMOTE_GATEWAY_ERROR,
                          REMOTE_GATEWAY_HINT, REMOTE_GATEWAY_LABEL, format_gateway)
from .wap_udp import endpoint


_NO_SIM_GUIDE_LABEL = 'Why start without a SIM?'
_RESET_NVRAM_LABEL = 'Reset NVRAM'
_INTERNET_GATEWAY = object()


@dataclass(frozen=True)
class PhoneHackOption:
    """Model-declared guest changes exposed by the host menu."""
    name: str
    label: str
    enable_action: str
    disable_action: str
    requires_restart: bool = False

    def __post_init__(self):
        if any(not isinstance(value, str) or not value.strip() for value in
               (self.name, self.label, self.enable_action, self.disable_action)):
            raise ValueError("Host hack names, labels and actions must be nonempty strings")
        if self.enable_action == self.disable_action:
            raise ValueError("Host hack enable and disable actions must differ")
        if type(self.requires_restart) is not bool:
            raise ValueError("Host hack restart policy must be boolean")


@dataclass(frozen=True)
class PhoneWindowSpec:
    title: str
    keymap_factory: Callable
    rows: tuple
    labels: Mapping[str, str]
    validate_scale: Callable
    splash_factory: Callable | None = None
    menu_names: tuple[str, ...] = ("secondary", "scale", "allow_any", "numpad")
    toolbar_actions: tuple[str, ...] = ("delete_nvram", "reset", "sim")
    max_scale: int = 16
    keypad_width: int = 300
    row_height: int = 37
    row_pitch: int = 43
    help_text: str = ""
    rotation_controls: bool = False
    device_id: str | None = None
    text_input_supported: bool = False
    pace_keyboard: bool = False
    # Native logical names in clockwise order. A phone without a D-pad can
    # leave this empty; firmware key numbers belong to its own keymap.
    direction_keys: tuple[str, ...] = ()
    hack_options: tuple[PhoneHackOption, ...] = ()
    hack_heading: str = 'Hacks'
    interface_submenus: bool = False
    file_transfer_supported: bool = False
    file_transfer_types: tuple[tuple[str, str], ...] = ()
    startup_optimizations: bool = False
    default_screen_palette: str = "grayscale"
    keypad_split_row: int | None = None
    internet_supported: bool = False

    def __post_init__(self):
        object.__setattr__(self, "rows", tuple(tuple(row) for row in self.rows))
        object.__setattr__(self, "labels", MappingProxyType(dict(self.labels)))
        object.__setattr__(self, "menu_names", tuple(self.menu_names))
        object.__setattr__(self, "toolbar_actions", tuple(self.toolbar_actions))
        object.__setattr__(self, "direction_keys", tuple(self.direction_keys))
        object.__setattr__(self, "hack_options", tuple(self.hack_options))
        if (any(not isinstance(option, PhoneHackOption) for option in self.hack_options)
                or len({option.name for option in self.hack_options}) != len(self.hack_options)):
            raise ValueError("Unsupported or duplicate host hack options")
        if self.direction_keys and (len(self.direction_keys) != 4
                                    or len(set(self.direction_keys)) != 4):
            raise ValueError("Host directions require four distinct logical keys")
        if (not self.menu_names or len(set(self.menu_names)) != len(self.menu_names)
                or not set(self.menu_names) <= {"secondary", "scale", "allow_any", "numpad"}):
            raise ValueError("Unsupported or duplicate host menu items")
        if (len(set(self.toolbar_actions)) != len(self.toolbar_actions)
                or not set(self.toolbar_actions) <= {"delete_nvram", "reset", "sim"}):
            raise ValueError("Unsupported or duplicate host toolbar actions")
        if self.keypad_width < 160 or self.row_height < 24 or self.row_pitch <= self.row_height:
            raise ValueError("Host keypad dimensions are too small")
        if self.keypad_split_row is not None and (type(self.keypad_split_row) is not int
                                                  or not 0 < self.keypad_split_row < len(self.rows)):
            raise ValueError("Keypad split must be between two rows")
        if type(self.max_scale) is not int or self.max_scale < 1:
            raise ValueError("Host maximum scale must be a positive integer")
        if type(self.interface_submenus) is not bool:
            raise ValueError("Interface submenus must be a boolean")
        if type(self.internet_supported) is not bool:
            raise ValueError("Internet support must be a boolean")
        if type(self.file_transfer_supported) is not bool:
            raise ValueError("File transfer support must be a boolean")
        if type(self.startup_optimizations) is not bool:
            raise ValueError("Startup optimization support must be a boolean")
        if type(self.rotation_controls) is not bool:
            raise ValueError("Host rotation controls must be a boolean")
        if self.default_screen_palette not in SCREEN_PALETTES:
            raise ValueError("Unknown default screen palette")


class SharedPhoneWindow:
    """Resizable host UI; all guest input still belongs to the machine."""
    EMULATION_MENU_TOP = MENU_HEIGHT
    EMULATION_ROW_HEIGHT = 30
    EMULATION_ROW_GAP = 5
    HACK_HEADING_HEIGHT = 18
    OPTIMIZATION_THUMB_SIZE = (16, 22)
    KEYPAD_REFERENCE_LCD_EDGE = 400
    SAVE_STATE_ACTIONS = ('save_state', 'load_state')
    FOOTER_TEXT = "With 🩶 by Tim Abdiukov"
    TOOLBAR_WIDTH = 374
    STATUS_DETAIL_HEIGHT = 0
    MENU_NAMES = ("secondary", "scale", "allow_any", "numpad")
    def __init__(self, display, controls_config=None, emulation_config=None, *, spec, host_settings=None):
        import pygame
        self.spec = spec
        self.optimization_mode = DEFAULT_MODE if spec.startup_optimizations else None
        self._optimization_request = None
        self.optimization_confirm_yes = False
        self._reset_optimization_draft()
        hack_names = tuple('hack:' + option.name for option in spec.hack_options)
        self._restart_hack_rows = {'hack:' + option.name: option for option in spec.hack_options
                                   if option.requires_restart}
        self._emulation_inline_heights = {'state_slot': 123, **dict.fromkeys(self._restart_hack_rows, 42)}
        if spec.startup_optimizations:
            self._emulation_inline_heights['optimizations'] = 158
        self.MENU_NAMES = (spec.menu_names + ('rotation',)
                           + hack_names
                           + ('state_slot',) + self.SAVE_STATE_ACTIONS
                           + (('optimizations',) if spec.startup_optimizations else ()))
        self.hack_enabled = {option.name: False for option in spec.hack_options}
        self.TOOLBAR_WIDTH = 374
        self.pg = pygame
        self.gateway_combo = GatewayCombo(pygame, device_id=spec.device_id)
        self.display = display
        self.output_dir = Path(getattr(display, 'output_dir', None) or 'artifacts')
        self._screenshot_key_held = False
        self.controls_config = dict(controls_config or {})
        host_settings = host_settings or {}
        self._palette_preference = palette_preference_path(spec.device_id) if spec.device_id else None
        saved = load_palette_preference(self._palette_preference) if self._palette_preference else None
        palette = host_settings.get('screen_palette')
        self._screen_palette_choice = (DEVICE_DEFAULT if palette == DEVICE_DEFAULT else
                                      resolve_palette_id(palette) or saved or DEVICE_DEFAULT)
        self._palette_preview = None
        if 'numpad_arrangement' in host_settings:
            self.controls_config['numpad_arrangement'] = host_settings['numpad_arrangement']
        if 'allow_any' not in spec.menu_names:
            self.controls_config['allow_any'] = False
        elif 'allow_any_input' in host_settings:
            self.controls_config['allow_any'] = host_settings['allow_any_input']
        self.keymap = spec.keymap_factory(self.controls_config)
        self._validate_direction_keys()
        self._direction_owners = {}
        self.numpad_arrangement = self.controls_config.get("numpad_arrangement", "phone")
        self.state_slot = 1
        self.savestates = None
        self.occupied_state_slots = frozenset()
        self._state_keys_held = set()
        self._state_key_by_scancode = {getattr(pygame, f"KSCAN_F{n}"): n for n in (2, 3, 4)}
        self._state_key_by_symbol = {getattr(pygame, f"K_F{n}"): n for n in (2, 3, 4)}
        self.rotation_controls = host_settings.get("rotation_controls", display.config.get("rotation_controls", spec.rotation_controls))
        if type(self.rotation_controls) is not bool:
            raise ValueError("Display rotation controls must be a boolean")
        self.rotation = host_settings.get("rotation", display.config.get("rotation", 0))
        self._validate_rotation(self.rotation)
        self.pending_key_events = deque()
        self._keypad_clicks = None
        self._keypad_clock_owner = None
        self._keypad_cancel_filters = None
        self._immediate_click_releases = []
        self.closed = False
        self.mouse_key = None
        self._mouse_button_held = False
        self.host_commands = deque()
        self.sim_inserted = False
        self.sim_operator_name = ""
        self.sim_available = True
        self.sim_mouse_held = False
        self.sim_key_held = False
        self.presented = None
        self.dirty = True
        self.scale_mode = display.config.get("scale", "auto")
        spec.validate_scale(self.scale_mode)
        self._rotation_scale_limit = self.scale_mode if self.rotation and self.scale_mode != "auto" else None
        self._resize_bounds = None
        self.show_secondary = bool(display.config.get("show_secondary", True)) and display.screen("secondary") is not None
        self.allow_any = 'allow_any' in self.MENU_NAMES and bool(self.controls_config.get("allow_any", False))
        self.at_interfaces = None
        self.internet_enabled = False
        self.dialup_monitor_enabled = False
        self._toggle_dialup_monitor = None
        self._internet_gateway = None
        self._gateway_probe = None
        self.gateway_probe_status = ''
        self._at_signature = None
        self.interface_error = ""
        self.interface_channel = None
        self.socket_editing = None
        self.socket_host = ""
        self.socket_port = ""
        self.socket_focus = 0
        self.socket_replace = True
        self.socket_error = ""
        self.menu_open = False
        self.menu_group = 'emulation'
        self.menu_focus = 0
        self.language_help_open = False
        self.no_sim_help_open = False
        self.about_open = False
        self.about_logo = AboutLogo(pygame)
        self.info_scroll = self.info_scroll_limit = 0
        from .host_actions import HELP_LINKS, language_guide, no_sim_guide
        self.help_links = HELP_LINKS
        self.language_steps = language_guide(spec.device_id)
        self.no_sim_steps = no_sim_guide(spec.device_id)
        self.open_firmware_path = None
        self.dashboard_requested = False
        from .player_media import player_devices

        self.player_available = spec.device_id is not None and spec.device_id in player_devices()
        self.player_firmware = None
        self._nvram_path = None
        self._file_path = None
        from .file_transfer_view import FileTransferPanel
        self.file_transfer_panel = FileTransferPanel() if spec.file_transfer_supported else None
        self._file_transfer_keys_held = set()
        self._file_transfer_mouse_held = False
        self.delete_confirmation = False
        self.delete_focus = 1
        self.restart_requested = None
        self.scale_editing = False
        self.scale_text = ""
        self.scale_replace = False
        self.scale_error = ""
        self.text_suppressed = False
        self.notice = ""
        self._notice_deadline = None
        if self.allow_any and not spec.text_input_supported:
            self.set_notice('Direct typing is not supported for this phone yet. Use its keypad.')
        self.status = "Waiting for original firmware display"
        self.status_detail = ""
        self._automatic_host_status = True
        pygame.display.init()
        pygame.font.init()
        set_window_icon(pygame)
        from .host_font import HostFont
        self.font = HostFont(pygame, None, 22)
        self.small = HostFont(pygame, None, 18)
        self.menu_font = self.small
        self._keypad_font = self.small
        self._keypad_font_size = 18
        self.palette_font = HostFont(pygame, None, 16)
        self._rotation_icons = None
        self.splash = spec.splash_factory(pygame) if spec.splash_factory and display.config.get("startup_logo", True) else None
        configured_rows = (controls_config or {}).get("virtual_rows")
        self.rows = [list(row) for row in (configured_rows or spec.rows)]
        if any(not row or len(row) > 4 for row in self.rows):
            raise ValueError("Each virtual keypad row must contain one to four logical keys")
        listed = [key for row in self.rows for key in row if key is not None]
        if len(set(listed)) != len(listed):
            raise ValueError("Virtual keypad must not repeat logical keys")
        if any(key not in self.keymap.logical_keys for key in listed):
            raise ValueError("Virtual keypad references an unknown logical key")
        extra = [key for key in self.keymap.logical_keys if key not in listed]
        self.rows.extend([extra[i:i + 3] for i in range(0, len(extra), 3)])
        self.labels = spec.labels
        work_area = window_placement.startup_work_area(pygame)
        self.available_bounds = window_placement.client_bounds(work_area)
        self.scale = self._layout_scale()
        self.screen = None
        self._window_size = None
        self._set_window_size(self.layout_size(self.scale))
        window_placement.center_initial_window(pygame, work_area)
        # Query after initial placement so mixed-DPI monitors use the target
        # window's real frame, in the same coordinates as its SDL surface.
        frame_insets = window_placement.window_frame_insets(pygame, work_area)
        if frame_insets is not None:
            self.available_bounds = window_placement.client_bounds(work_area, frame_insets)
            self.scale = self._layout_scale()
            self._set_window_size(self.layout_size(self.scale))
            window_placement.center_initial_window(pygame, work_area, frame_insets)
        if self._rotation_scale_limit is not None:
            self._rotation_scale_limit = self.scale
        self._layout()
        self._sync_text_input()
        pygame.display.set_caption(f"{APP_NAME} - {spec.title}")
        self.display.trace("key", "host_controls", policy="emulator UI arrangement, not handset geometry",
                           bindings=[vars(binding) for binding in self.keymap.bindings])
        self.present()

    def layout_size(self, scale):
        """Natural size at an integer LCD zoom, including all host controls."""
        secondary = self.display.screen("secondary")
        main_width, main_height = self._screen_size("main")
        width = max(main_width * scale, 224 if self.rotation_controls else 0)
        bottom = 48 + main_height * scale + (38 if self.rotation_controls else 0)
        if self.show_secondary and secondary is not None:
            secondary_width, secondary_height = self._screen_size("secondary")
            width = max(width, secondary_width * scale)
            bottom += 38 + secondary_height * scale
        keypad_width, row_height, row_pitch = self._keypad_dimensions(scale)
        split_offset = self._keypad_split_offset(row_height, row_pitch)
        extra = 40 if self.spec.help_text else 0
        interface_height = 0
        if self.at_interfaces is not None and self.at_interfaces.channels:
            heights = [40 + 29 * (1 + len(channel.endpoints)
                + ('socket' in channel.endpoints) + bool(getattr(channel, 'activation_label', None)))
                for channel in self.at_interfaces.channels]
            file_row = 43 if self.spec.file_transfer_supported else 0
            interface_height = (98 + max(29 + max(heights), 43 * len(heights) + file_row)
                                if self._uses_interface_submenus() else 98 + sum(heights) + file_row)
        return (max(width + keypad_width + 60, self.TOOLBAR_WIDTH + 40,
                    self._menu_bar_min_width()),
                max(bottom + 88 + self.STATUS_DETAIL_HEIGHT,
                    48 + len(self.rows) * row_pitch + split_offset + 48 + extra + self.STATUS_DETAIL_HEIGHT,
                    48 + self._keypad_height(row_height, row_pitch) + split_offset + 80 + self.STATUS_DETAIL_HEIGHT,
                    self.EMULATION_MENU_TOP + self._emulation_menu_height() + 10, interface_height))

    def _emulation_rows_height(self):
        return sum(self._emulation_inline_heights.get(name, self.EMULATION_ROW_HEIGHT) + self.EMULATION_ROW_GAP
                   for name in self.MENU_NAMES
                   if name not in self.SAVE_STATE_ACTIONS)

    def _emulation_menu_height(self):
        hack_heading = self.HACK_HEADING_HEIGHT if self.spec.hack_options else 0
        footer = 24 if 'scale' in self.MENU_NAMES else 15
        return self._emulation_rows_height() + hack_heading + footer

    def _keypad_factor(self, scale):
        lcd_edge = min(self._screen_size("main")) * scale
        return max(1, lcd_edge / self.KEYPAD_REFERENCE_LCD_EDGE)

    def _keypad_dimensions(self, scale):
        factor = self._keypad_factor(scale)
        return (round(self.spec.keypad_width * factor), round(self.spec.row_height * factor),
                round(self.spec.row_pitch * factor))

    def _keypad_height(self, row_height, row_pitch):
        return (len(self.rows) - 1) * row_pitch + row_height if self.rows else 0

    def _keypad_split_offset(self, row_height, row_pitch):
        if self.spec.keypad_split_row is None:
            return 0
        return max(0, row_height // 2 - (row_pitch - row_height))

    def fit_scale(self, size, *, limit=None):
        """Find the largest whole-number zoom that fits the LCD and host controls."""
        width, height = self._screen_size("main")
        scale = min(int(size[0]) // width, int(size[1]) // height)
        if limit is not None:
            scale = min(scale, limit)
        while scale > 1:
            needed_width, needed_height = self.layout_size(scale)
            if needed_width <= size[0] and needed_height <= size[1]:
                return scale
            scale -= 1
        return 1

    def _layout_scale(self):
        if self.scale_mode == "auto" or self._rotation_scale_limit is not None:
            return self.fit_scale(self.available_bounds, limit=self._rotation_scale_limit)
        return self.scale_mode

    def _menu_bar_min_width(self):
        monochrome = any(mono for _, _, mono in self._display_geometry())
        return 2 * MENU_MARGIN + sum(tab_width(self.menu_font, name)
                                     for name in self._menu_groups(monochrome))

    def _menu_groups(self, monochrome):
        return tuple(name for name, visible in (
            ('file', True), ('emulation', True), ('nvram', True), ('phone', True),
            ('sim', 'sim' in self.spec.toolbar_actions), ('interfaces', self._has_interfaces()),
            ('internet', self.spec.internet_supported), ('screen', monochrome), ('help', True),
        ) if visible)

    def _has_interfaces(self):
        return self.spec.file_transfer_supported or bool(self.at_interfaces is not None and self.at_interfaces.channels)

    def _layout(self):
        pg, scale = self.pg, self.scale
        self._geometry = self._display_geometry()
        self._monochrome_screens = frozenset(name for name, _, mono in self._geometry if mono)
        secondary = self.display.screen("secondary")
        main_width, main_height = self._screen_size("main")
        self.main_rect = pg.Rect(20, 48, main_width * scale, main_height * scale)
        self.secondary_rect = None
        bottom, panel_width = self.main_rect.bottom, self.main_rect.width
        self.rotation_buttons = {}
        self.rotation_label_rect = None
        if self.rotation_controls:
            button_width, angle_width, gap = 42, 38, 4
            half_row = angle_width // 2 + gap + button_width
            self.main_rect.centerx = max(self.main_rect.centerx, 8 + half_row)
            angle_left = self.main_rect.centerx - angle_width // 2
            self.rotation_label_rect = pg.Rect(angle_left, bottom + 8, angle_width, 26)
            self.rotation_buttons = {
                "left": pg.Rect(angle_left - gap - button_width, bottom + 8, button_width, 26),
                "right": pg.Rect(self.rotation_label_rect.right + gap, bottom + 8, button_width, 26),
            }
            panel_width = max(panel_width, 224)
            bottom += 38
        if self.show_secondary and secondary is not None:
            secondary_width, secondary_height = self._screen_size("secondary")
            self.secondary_rect = pg.Rect(20, bottom + 38,
                secondary_width * scale, secondary_height * scale)
            bottom = self.secondary_rect.bottom
            panel_width = max(panel_width, self.secondary_rect.width)
        self.buttons = []
        x = panel_width + 44
        # Reserve the menu strip and the status/help/footer area, then center
        # the full keypad row span within the remaining window height.
        keypad_width, row_height, row_pitch = self._keypad_dimensions(scale)
        split_offset = self._keypad_split_offset(row_height, row_pitch)
        keypad_height = self._keypad_height(row_height, row_pitch) + split_offset
        status_top = self.screen.get_height() - 72 - self.STATUS_DETAIL_HEIGHT
        row_y = 48 + (status_top - 48 - keypad_height) // 2
        font_size = round(18 * self._keypad_factor(scale))
        if font_size != self._keypad_font_size:
            from .host_font import HostFont
            self._keypad_font = self.small if font_size == 18 else HostFont(pg, None, font_size)
            self._keypad_font_size = font_size
        for row_index, row in enumerate(self.rows):
            if row_index == self.spec.keypad_split_row:
                row_y += split_offset
            cell_w = keypad_width // len(row)
            for column, key in enumerate(row):
                if key is None:
                    continue
                rect = pg.Rect(x + cell_w * column, row_y, cell_w - 5, row_height)
                self.buttons.append((rect, key, self.labels.get(key, key)))
            row_y += row_pitch
        self.menu_tabs = layout_tabs(pg, self.menu_font, self._menu_groups(self._monochrome_screens))

        def popup(group, actions):
            tab = self.menu_tabs.get(group, self.menu_tabs['phone'])
            return layout_popup(pg, self.screen.get_width(), tab, actions, 304)

        self.palette_buttons = {}
        self.palette_menu = self.palette_menu_rect = None
        if 'screen' in self.menu_tabs:
            self._layout_screen_palettes(panel_width)
        elif self.menu_open and self.menu_group == 'screen':
            self._close_menu()
        self.help_menu_rect, self.help_items = popup('help', (*self.help_links, 'about'))
        self.menu_button = self.menu_tabs['emulation']
        self.menu_rect = pg.Rect(self.menu_button.left, self.EMULATION_MENU_TOP,
                                 304, self._emulation_menu_height())
        mx, my = self.menu_rect.topleft
        self.menu_rows = []
        self.hack_heading_rect = None
        row_y = my + 10
        for name in self.MENU_NAMES:
            if name in self.SAVE_STATE_ACTIONS:
                self.menu_rows.append(self.state_action_buttons[name])
                continue
            if name.startswith('hack:') and self.hack_heading_rect is None:
                self.hack_heading_rect = pg.Rect(mx + 8, row_y, 288, self.HACK_HEADING_HEIGHT)
                row_y += self.HACK_HEADING_HEIGHT
            height = self._emulation_inline_heights.get(name, self.EMULATION_ROW_HEIGHT)
            rect = pg.Rect(mx + 8, row_y, 288, height)
            self.menu_rows.append(rect)
            if name == 'state_slot':
                left, right = rect.left + 8, rect.right - 8
                gap = 8
                slot_size = (right - left - 4 * gap) // 5
                slot_top = rect.top + 29
                self.state_slot_buttons = tuple(
                    pg.Rect(left + index * (slot_size + gap), slot_top, slot_size, slot_size)
                    for index in range(5))
                action_top = self.state_slot_buttons[0].bottom + 10
                action_width = (right - left - gap) // 2
                self.state_action_buttons = {
                    'save_state': pg.Rect(left, action_top, action_width, 32),
                    'load_state': pg.Rect(right - action_width, action_top, action_width, 32),
                }
            row_y += height + self.EMULATION_ROW_GAP
        self.menu_items = dict(zip(self.MENU_NAMES, self.menu_rows))
        self.hack_items = {option.name: self.menu_items['hack:' + option.name]
                           for option in self.spec.hack_options}
        control_left, control_right = mx + 80, self.menu_rect.right - 16
        control_gap, control_height = 6, self.EMULATION_ROW_HEIGHT
        hidden_row = pg.Rect(0, -100, 0, 0)
        sy = self.menu_items.get("scale", hidden_row).top
        self.scale_auto_rect = pg.Rect(control_left, sy, 52, control_height)
        self.scale_minus_rect = pg.Rect(self.scale_auto_rect.right + control_gap, sy, 28, control_height)
        self.scale_plus_rect = pg.Rect(control_right - 28, sy, 28, control_height)
        edit_left = self.scale_minus_rect.right + control_gap
        self.scale_edit_rect = pg.Rect(edit_left, sy, self.scale_plus_rect.left - control_gap - edit_left,
                                       control_height)
        ny = self.menu_items.get("numpad", hidden_row).top
        self.numpad_original_rect = pg.Rect(control_left, ny, 94, control_height)
        phone_left = self.numpad_original_rect.right + control_gap
        self.numpad_phone_rect = pg.Rect(phone_left, ny, control_right - phone_left, control_height)
        player_actions = ('player',) if self.player_available else ()
        file_actions = ('open_firmware', 'dashboard', *player_actions, 'screenshot', 'close')
        self.file_menu_rect, self.file_items = popup('file', file_actions)
        phone_actions = tuple(name for name in self.spec.toolbar_actions
                              if name not in ('sim', 'delete_nvram')) + ('language',)
        self.phone_menu_rect, self.phone_items = popup('phone', phone_actions)
        self.nvram_menu_rect, self.nvram_items = popup('nvram', ('import_nvram', 'export_nvram', 'delete_nvram'))
        self.confirm_rect = pg.Rect(self.nvram_menu_rect.topleft, (self.nvram_menu_rect.width, 150))
        confirm_left, confirm_top = self.confirm_rect.topleft
        self.delete_confirm_rect = pg.Rect(confirm_left + 16, confirm_top + 99, 128, 32)
        self.delete_cancel_rect = pg.Rect(confirm_left + 160, confirm_top + 99, 128, 32)
        sim_actions = ()
        if 'sim' in self.menu_tabs:
            sim_actions = ('sim', 'no_sim') if self.no_sim_steps else ('sim',)
        self.sim_menu_rect, self.sim_items = popup('sim', sim_actions)
        internet_actions = ('internet_toggle', 'internet_gateway') if self.spec.internet_supported else ()
        if internet_actions and self._toggle_dialup_monitor is not None:
            internet_actions += ('dialup_monitor',)
        self.internet_menu_rect, self.internet_items = popup('internet', internet_actions)
        self.toolbar_actions = {name: (self.sim_items if name == 'sim' else self.nvram_items
                                      if name == 'delete_nvram' else self.phone_items)[name]
                                for name in self.spec.toolbar_actions}
        self._layout_interfaces()
        if self.optimization_mode is not None:
            self._layout_optimization()
        self.import_button = self.nvram_items['import_nvram']
        self.export_button = self.nvram_items['export_nvram']
        self.delete_button = self.nvram_items['delete_nvram']
        self.reset_button = self.toolbar_actions.get('reset')
        self.sim_button = self.toolbar_actions.get('sim')
        self.language_help_rect, self.language_close_rect = layout_info_dialog(pg, self.screen.get_width())
        self.about_rect, self.about_close_rect = layout_info_dialog(pg, self.screen.get_width(), about=True)
        self.footer_rect = status_strip_rect(self.screen)
        self.footer_rect.x, self.footer_rect.width = x, keypad_width
        self.status_rect = pg.Rect(20, status_top, self.screen.get_width() - 40, 18)
        self.status_detail_rect = self.status_rect.move(0, 20) if self.STATUS_DETAIL_HEIGHT else None
        self.help_rect = pg.Rect(20, self.screen.get_height() - 52, self.screen.get_width() - 40, 18)
        self.dirty = True

    def _layout_screen_palettes(self, lcd_panel_width):
        left = max(self.menu_tabs['screen'].left, 24 + lcd_panel_width)
        self.palette_menu = PaletteMenu(self.pg, self.screen.get_width(), left)
        self.palette_menu_rect = self.palette_menu.rect
        self.palette_buttons = self.palette_menu.buttons

    def _set_window_size(self, size):
        """Ignore SDL echoes of our own natural-size window changes."""
        target = tuple(map(int, size))
        if target != self._window_size:
            self.screen = self.pg.display.set_mode(target, self.pg.RESIZABLE)
            self._window_size = target
            # set_mode may enqueue old/new resize notifications. They describe
            # our presentation choice, not a user change to the available canvas.
            self.pg.event.clear([self.pg.VIDEORESIZE, self.pg.WINDOWRESIZED, self.pg.WINDOWSIZECHANGED])

    def _apply_zoom(self):
        self.scale = self._layout_scale()
        self._set_window_size(self.layout_size(self.scale))
        self._layout()

    def resize(self, size):
        """A user resize establishes bounds independently of the chosen zoom."""
        self._resize_bounds = self.available_bounds = tuple(max(1, int(value)) for value in size)
        if self.scale_mode == "auto":
            self._rotation_scale_limit = None
        elif self._rotation_scale_limit is not None:
            self._rotation_scale_limit = self.scale_mode
        self.scale = self._layout_scale()
        if self._rotation_scale_limit is not None:
            self._rotation_scale_limit = self.scale
        minimum = self.layout_size(self.scale)
        target = tuple(max(value, minimum[i]) for i, value in enumerate(self.available_bounds))
        self._set_window_size(target)
        self._layout()

    def rebind_display(self, display, emulation_config, *, preserve_input_latches=False):
        """Attach a restarted machine without carrying old guest input or pixels."""
        sim_latches = self.sim_key_held, self.sim_mouse_held, self._mouse_button_held
        self._release_all()
        self.host_commands.clear()
        self.pending_key_events.clear()
        self._immediate_click_releases.clear()
        if self._keypad_clicks is not None:
            from .keypad_clicks import KeypadClicks
            self._keypad_clicks = KeypadClicks(self._keypad_clicks.clock,
                                              pace_keyboard=self.spec.pace_keyboard)
        if preserve_input_latches:
            self.sim_key_held, self.sim_mouse_held, self._mouse_button_held = sim_latches
        else:
            self._mouse_button_held = False
            self._screenshot_key_held = False
            self.pg.event.clear([self.pg.KEYDOWN, self.pg.KEYUP, self.pg.TEXTINPUT,
                                 self.pg.TEXTEDITING, self.pg.MOUSEBUTTONDOWN, self.pg.MOUSEBUTTONUP])
        self.display = display
        self.display.config.update(scale=self.scale_mode, show_secondary=self.show_secondary,
                                   rotation=self.rotation, rotation_controls=self.rotation_controls)
        self._nvram_path = None
        self._file_path = None
        self.set_file_transfer(None)
        self.controls_config = dict(emulation_config.get("input", self.controls_config))
        self.controls_config["numpad_arrangement"] = self.numpad_arrangement
        self.controls_config['allow_any'] = self.allow_any
        self.keymap = self.spec.keymap_factory(self.controls_config)
        self._validate_direction_keys()
        self.splash = self.spec.splash_factory(self.pg) if self.spec.splash_factory and display.config.get("startup_logo", True) else None
        self.sim_inserted, self.sim_operator_name = False, ""
        self.restart_requested = None
        self.set_notice("")
        if self.allow_any and not self.spec.text_input_supported:
            self.set_notice('Direct typing is not supported for this phone yet. Use its keypad.')
        self.status = "Waiting for original firmware display"
        self._automatic_host_status = True
        self.presented = None
        self._close_menu()
        self._layout()
        self.present()

    @staticmethod
    def _validate_rotation(value):
        if type(value) is not int or value not in (0, 90, 180, 270):
            raise ValueError("Display rotation must be 0, 90, 180 or 270 degrees")

    def _screen_size(self, name):
        descriptor = self.display.screen(name)
        if descriptor is None:
            return None
        width, height = descriptor.size
        return (height, width) if self.rotation in (90, 270) else (width, height)

    def rotate_image(self, turns):
        """Rotate host pixels and D-pad intent, preserving native phone data."""
        rotation = (self.rotation + 90 * turns) % 360
        if rotation == self.rotation:
            return
        # Release the old native direction before remapping. Keep keyboard
        # physical latches until KEYUP so an OS repeat cannot press a new
        # direction halfway through the same hold. Other contacts stay held.
        for owner, (code, active) in tuple(self._direction_owners.items()):
            if active:
                self.pending_key_events.append((code, 0, owner))
                self._direction_owners[owner] = (code, False)
        if self.mouse_key and self.mouse_key[1].removeprefix('Virtual:') in self.spec.direction_keys:
            self.pending_key_events.append((self.mouse_key[0], 0, self.mouse_key[1]))
            self.mouse_key = None
        direction_codes = self._direction_codes()
        self._cancel_keypad_clicks(lambda code, owner: code in direction_codes)
        # Measure the current monitor before changing the window's footprint.
        placement = window_placement.current_window_placement(self.pg)
        if placement is not None:
            self.available_bounds = placement.client_size
            if self._resize_bounds is not None:
                self.available_bounds = tuple(map(min, self.available_bounds, self._resize_bounds))
        # Keep the pre-rotation zoom as the ceiling across turns, so a
        # temporary reduction can be restored when the layout fits again.
        if self._rotation_scale_limit is None:
            self._rotation_scale_limit = self.scale
        self.rotation = rotation
        self.display.config["rotation"] = self.rotation
        self._apply_zoom()
        if placement is not None:
            placement.keep_visible(self.pg)

    def _validate_direction_keys(self):
        if any(key not in self.keymap.logical_keys for key in self.spec.direction_keys):
            raise ValueError("Host direction references an unknown logical key")
        if len(set(self._direction_codes())) != len(self.spec.direction_keys):
            raise ValueError("Host directions require distinct native key codes")

    def _direction_codes(self):
        return tuple(self.keymap.logical_keys[key] for key in self.spec.direction_keys)

    def _screen_key_code(self, key):
        """Inverse rotation: screen Up at clockwise 90 means native Left."""
        directions = self.spec.direction_keys
        if key in directions:
            key = directions[(directions.index(key) - self.rotation // 90) % 4]
        return self.keymap.logical_keys[key]

    def _keyboard_transition(self, result):
        if result is None:
            return None
        code, action, owner = result
        if action:
            binding = next((binding for binding in self.keymap.pressed.values()
                            if binding.host_physical == owner), None)
            if binding is not None and binding.phone_key in self.spec.direction_keys:
                if self.rotation:
                    code = self._screen_key_code(binding.phone_key)
                self._direction_owners[owner] = code, True
        elif owner in self._direction_owners:
            code, active = self._direction_owners.pop(owner)
            if not active:
                return None  # Rotation already published this exact release.
        return code, action, owner

    def set_state_slot(self, slot):
        if type(slot) is not int or not 1 <= slot <= 5:
            raise ValueError("Save-state slot must be between 1 and 5")
        if self.state_slot != slot:
            self.state_slot = slot
            self.dirty = True

    def set_savestates(self, store):
        self.savestates = store
        self._refresh_state_slots()
        slot = store.slot
        # Keep the selection already shown for slot changes queued behind a
        # save, load or cycle that the model has just processed.
        for command in self.host_commands:
            if not isinstance(command, tuple):
                continue
            if command[0] == 'select_state_slot':
                slot = command[1]
            elif command[0] == 'next_state_slot':
                slot = slot % 5 + 1
        self.set_state_slot(slot)

    def _refresh_state_slots(self):
        occupied = self.savestates.occupied_slots() if self.savestates is not None else frozenset()
        if occupied != self.occupied_state_slots:
            self.occupied_state_slots = occupied
            self.dirty = True

    def _queue_state_slot(self, slot):
        if self.state_slot != slot:
            self.set_state_slot(slot)
            self.host_commands.append(('select_state_slot', slot))

    def apply_state_slot_selection(self, slot):
        if self.savestates is not None:
            self.savestates.select_slot(slot)

    def set_hack_enabled(self, name, enabled):
        """Reflect the active machine only after its change has succeeded."""
        if name not in self.hack_enabled or type(enabled) is not bool:
            raise ValueError("Host hack requires a declared name and boolean state")
        self.hack_enabled[name] = enabled
        self.dirty = True

    def release_state_inputs(self):
        """Publish real host releases before a resumable guest snapshot."""
        # A rotation/live remap may already have unlatched a contact and
        # queued its release without a poll yet. Preserve that release too.
        events = [event for event in self.pending_key_events if event[1] == 0]
        events.extend(self._release_all())
        events.extend(self._immediate_click_releases)
        self._immediate_click_releases.clear()
        self.pending_key_events.clear()
        return list(dict.fromkeys(events))

    def set_keypad_clock(self, clock, *, owner=None):
        """Pace host matrix contacts with the running phone's guest clock.

        LG already serializes native key callbacks and leaves this disabled.
        Matrix phones bind once per machine; repeated bounded run calls must
        retain queued taps and their original deadlines.
        """
        owner = clock if owner is None else owner
        if self._keypad_clicks is not None and self._keypad_clock_owner is owner:
            return
        from .keypad_clicks import KeypadClicks
        self._cancel_keypad_clicks()
        self._keypad_clicks = KeypadClicks(clock, pace_keyboard=self.spec.pace_keyboard)
        self._keypad_clock_owner = owner

    def _cancel_keypad_clicks(self, predicate=None):
        if self._keypad_cancel_filters is not None:
            self._keypad_cancel_filters.append(predicate)
        if self._keypad_clicks is not None:
            self._immediate_click_releases.extend(self._keypad_clicks.cancel(predicate))

    def _state_action(self, action):
        self.pending_key_events.extend(self._release_all())
        if action == "next_state_slot":
            self.set_state_slot(self.state_slot % 5 + 1)
        self.host_commands.append((action, None))

    def set_option(self, path, value, *, notify=True):
        """Apply host presentation options immediately, then inform the machine."""
        option_names = {'display.scale': 'scale', 'display.show_secondary': 'secondary',
                        'input.numpad_arrangement': 'numpad', 'input.allow_any': 'allow_any',
                        'display.rotation_controls': 'rotation'}
        if option_names.get(path) not in self.MENU_NAMES:
            raise ValueError(f"Unsupported live UI option: {path}")
        if path == "display.scale":
            self.spec.validate_scale(value)
            self.scale_mode = value
            self._rotation_scale_limit = None
            self.display.config["scale"] = value
            self._apply_zoom()
        elif path == "display.show_secondary":
            self.show_secondary = bool(value) and self.display.screen("secondary") is not None
            self.display.config["show_secondary"] = self.show_secondary
            self._apply_zoom()
        elif path == "input.numpad_arrangement":
            if value not in ("phone", "original"):
                raise ValueError("Numpad arrangement must be phone or original")
            self.pending_key_events.extend(self._release_all())
            self.numpad_arrangement = value
            self.controls_config["numpad_arrangement"] = value
            self.keymap = self.spec.keymap_factory(self.controls_config)
            self._validate_direction_keys()
            self.text_suppressed = False
        elif path == "input.allow_any":
            self.allow_any = bool(value)
            self.controls_config['allow_any'] = self.allow_any
            if self.allow_any and not self.spec.text_input_supported:
                self.set_notice('Direct typing is not supported for this phone yet. Use its keypad.')
            self.text_suppressed = False
            self._sync_text_input()
        elif path == "display.rotation_controls":
            if type(value) is not bool:
                raise ValueError("Display rotation controls must be a boolean")
            self.rotation_controls = value
            self.display.config['rotation_controls'] = value
            self._apply_zoom()
        else:
            raise ValueError(f"Unknown live UI option: {path}")
        self.dirty = True
        # Rotation and directional remapping remain host presentation; they
        # must not enter the phone's guest-visible live-settings dispatcher.
        if notify and path != 'display.rotation_controls':
            self.host_commands.append(("set_option", path, value))

    def set_at_interfaces(self, manager):
        """Render the active device's channel contract and use its live manager."""
        self.at_interfaces = manager
        if manager is not None:
            from .at_terminal import ATTerminal
            manager.set_console_factory(ATTerminal)
        self._at_signature = None
        self.interface_error = ""
        self._close_menu()
        self.TOOLBAR_WIDTH = 420 if manager is not None and manager.channels else 374
        minimum = self.layout_size(self.scale)
        self._set_window_size(tuple(max(current, needed) for current, needed
                                    in zip(self.screen.get_size(), minimum)))
        self._layout()

    def _uses_interface_submenus(self):
        return self.spec.interface_submenus or (
            self.at_interfaces is not None and len(self.at_interfaces.channels) >= 3)

    @staticmethod
    def _interface_status(state, reason):
        warning = reason or state.get('last_error')
        if warning:
            return warning
        endpoint = state['endpoint']
        if endpoint == 'socket':
            address = state.get('address')
            socket = f"TCP {address[0]}:{address[1]}" if address else 'TCP socket'
            return socket + (' · connected' if state.get('connected') else ' · listening')
        return {'console': 'Console open', 'stdio': 'Command line connected'}.get(endpoint, 'Off')

    def _interface_menu_width(self, channels, port_list):
        manager = self.at_interfaces
        width = max(320, self.small.size(self.interface_error)[0] + 32)
        for channel in channels:
            reason = manager.availability(channel.id)
            status = self._interface_status(manager.state(channel.id), reason)
            if port_list:
                width = max(width, self.small.size(channel.label)[0] + self.small.size(status)[0] + 64)
                continue
            labels = [(channel.label, 32), (status, 32)]
            if channel.activation_label:
                labels.append((manager.preparation_label(channel.id), 60))
                if reason:
                    labels.append((manager.preparation_hint(channel.id), 32))
            width = max(width, *(self.small.size(label)[0] + padding for label, padding in labels if label))
        return min(width, 420, self.screen.get_width() - 24)

    def _layout_interfaces(self):
        pg = self.pg
        self.interface_rows = []
        self.interface_items = {}
        channels = self.at_interfaces.channels if self.at_interfaces is not None else ()
        if self.interface_channel not in {channel.id for channel in channels}:
            self.interface_channel = None
        port_list = self._uses_interface_submenus() and self.interface_channel is None
        if self.interface_channel is not None:
            channels = tuple(channel for channel in channels if channel.id == self.interface_channel)
        width = self._interface_menu_width(channels, port_list)
        tab = self.menu_tabs.get('interfaces', pg.Rect(MENU_MARGIN, 4, 0, 0))
        left = min(tab.left, self.screen.get_width() - width - MENU_MARGIN)
        y = 48
        if port_list:
            actions = [(channel.id, 'open') for channel in channels]
            if self.spec.file_transfer_supported:
                actions.append(('', 'send_file'))
            self.interface_menu_rect, self.interface_items = layout_popup(
                pg, self.screen.get_width(), tab, actions, width)
            self.interface_rows = [(*action, rect) for action, rect in self.interface_items.items()]
            channels = ()
        elif self.interface_channel is not None:
            rect = pg.Rect(left + 8, y, width - 16, 28)
            self.interface_rows.append(('', 'back', rect))
            self.interface_items[('', 'back')] = rect
            y += 29
        for channel in channels:
            self.interface_rows.append((channel.id, 'heading', pg.Rect(left + 8, y, width - 16, 34)))
            y += 36
            actions = ['prepare'] if getattr(channel, 'activation_label', None) else []
            actions += ['off'] + [endpoint for endpoint in ('console', 'stdio', 'socket') if endpoint in channel.endpoints]
            if 'socket' in channel.endpoints:
                actions.append('settings')
            for action in actions:
                rect = pg.Rect(left + 8, y, width - 16, 28)
                self.interface_rows.append((channel.id, action, rect))
                self.interface_items[(channel.id, action)] = rect
                y += 29
            y += 4
        if not port_list and self.interface_channel is None and self.spec.file_transfer_supported:
            rect = pg.Rect(left + 8, y, width - 16, 36)
            self.interface_rows.append(('', 'send_file', rect))
            self.interface_items[('', 'send_file')] = rect
            y += 43
        footer_height = 32 if channels else 10
        if not port_list:
            self.interface_menu_rect = pg.Rect(left, MENU_HEIGHT, width,
                                               max(60, y - MENU_HEIGHT + footer_height))
        self._layout_socket_settings()

    def _layout_socket_settings(self):
        pg = self.pg
        gateway = self.socket_editing is _INTERNET_GATEWAY
        self.socket_rect = pg.Rect(0, 0, min(440, self.screen.get_width() - 24), 254 if gateway else 264)
        self.socket_rect.center = self.screen.get_rect().center
        self.socket_host_rect = pg.Rect(self.socket_rect.left + 112, self.socket_rect.top + 76,
                                       self.socket_rect.width - 128, 32)
        self.socket_port_rect = pg.Rect(self.socket_rect.left + 112, self.socket_rect.top + 118,
                                       self.socket_rect.width - 128, 32)
        self.gateway_combo.layout(self.socket_host_rect if gateway else None, self.screen.get_rect(), font=self.small)
        self.gateway_nonloopback_rect = pg.Rect(self.socket_rect.left + 16, self.socket_rect.top + 119,
                                               self.socket_rect.width - 32, 28)
        self.gateway_probe_rect = pg.Rect(self.socket_rect.left + 16, self.socket_rect.bottom - 46, 80, 30)
        self.socket_save_rect = pg.Rect(self.socket_rect.right - 188, self.socket_rect.bottom - 46, 80, 30)
        self.socket_cancel_rect = pg.Rect(self.socket_rect.right - 96, self.socket_rect.bottom - 46, 80, 30)

    def _activate_interface(self, item):
        channel_id, action = item
        if item == ('', 'send_file'):
            self._activate_host_action('send_file')
            return
        self.interface_error = ""
        if action in ('open', 'back'):
            previous = self.interface_channel
            self.interface_channel = channel_id if action == 'open' else None
            self._layout_interfaces()
            self.menu_focus = (tuple(self.interface_items).index((previous, 'open'))
                               if action == 'back' else 0)
            self.dirty = True
            return
        manager = self.at_interfaces
        self.menu_focus = tuple(self.interface_items).index(item)
        if action in ('console', 'stdio', 'socket') and manager.availability(channel_id):
            self.interface_error = manager.availability(channel_id)
            self._layout_interfaces()
            self.dirty = True
            return
        try:
            if action == 'off':
                manager.disable(channel_id)
            elif action == 'console':
                manager.enable_console(channel_id)
                self._close_menu()
            elif action == 'stdio':
                manager.enable_stdio(channel_id)
                self._close_menu()
            elif action == 'socket':
                if manager.state(channel_id)['endpoint'] != 'socket':
                    manager.enable_socket(channel_id)
            elif action == 'prepare':
                preparation = manager.preparation_action(channel_id)
                if preparation and not getattr(manager,'perform_preparation',lambda channel:False)(channel_id):
                    self.host_commands.append(preparation)
                    self._close_menu()
            elif action == 'settings':
                self._edit_socket_settings(channel_id, *manager.socket_settings(channel_id))
        except (ValueError, OSError) as error:
            self.interface_error = str(error)
        if self.menu_open:
            self._layout_interfaces()
        self.dirty = True

    def _edit_socket_settings(self, target, host, port):
        self.socket_editing = target
        if target is _INTERNET_GATEWAY:
            self.gateway_value = format_gateway(host, port)
            self.gateway_combo.close()
        else:
            self.socket_host, self.socket_port = host, str(port)
        self.socket_focus, self.socket_replace, self.socket_error = 0, True, ''
        self._layout_socket_settings()
        self._sync_text_input()
        self.dirty = True

    def _socket_settings_port(self):
        if not self.socket_port.isascii() or not self.socket_port.isdecimal():
            raise ValueError('Port must be a number from 0 to 65535.')
        return int(self.socket_port)

    def _gateway_values(self):
        allow = self.gateway_allow_nonloopback
        _, (host, port) = endpoint(self.gateway_value, allow,
                                   nonloopback_error=REMOTE_GATEWAY_ERROR)
        return host, port, allow

    def _save_socket_settings(self):
        try:
            if self.socket_editing is _INTERNET_GATEWAY:
                self._internet_gateway = self._apply_internet_gateway(*self._gateway_values())
            else:
                self.at_interfaces.set_socket_settings(self.socket_editing, self.socket_host, self._socket_settings_port())
        except (ValueError, OSError) as error:
            self.socket_error = str(error)
        else:
            self._close_socket_settings()
        self.dirty = True

    def _reset_gateway_probe(self):
        if self._gateway_probe is not None:
            self._gateway_probe.close()
            self._gateway_probe = None
        self.gateway_probe_status = ''

    def _close_socket_settings(self):
        self._reset_gateway_probe()
        self.gateway_combo.close()
        self.socket_editing = None
        self._sync_text_input()

    def _toggle_gateway_nonloopback(self):
        self._reset_gateway_probe()
        self.gateway_allow_nonloopback = not self.gateway_allow_nonloopback
        self.socket_error = ''

    def _use_gateway_choice(self, gateway, allow_nonloopback):
        self._reset_gateway_probe()
        self.gateway_value = gateway
        if allow_nonloopback is not None:
            self.gateway_allow_nonloopback = allow_nonloopback
        self.socket_replace = True
        self.socket_error = ''

    def _type_socket_settings(self, text):
        if self.socket_editing is _INTERNET_GATEWAY:
            self.gateway_combo.close()
            name, limit = 'gateway_value', GATEWAY_INPUT_LIMIT
        elif self.socket_focus == 0:
            name, limit = 'socket_host', 253
        else:
            name, limit = 'socket_port', 5
            text = ''.join(c for c in text if c in '0123456789')
        typed = ''.join(c for c in text if c.isprintable())
        if not typed:
            return
        self._reset_gateway_probe()
        value = '' if self.socket_replace else getattr(self, name)
        setattr(self, name, (value + typed)[:limit])
        self.socket_replace = False
        self.socket_error = ''
        self.dirty = True

    def _start_gateway_probe(self):
        if self._gateway_probe is not None:
            return
        self.socket_error = ''
        try:
            host, port, allow = self._gateway_values()
            self._gateway_probe = self._probe_internet_gateway(host, port, allow)
        except (ValueError, OSError) as error:
            self.socket_error = str(error)
        else:
            self.gateway_probe_status = ('Checking invitation and WAP connection…'
                                         if format_gateway(host, port) == OPEN_ID_GATEWAY
                                         else 'Waiting for WAP ConnectReply…')
        self.dirty = True

    def _poll_gateway_probe(self):
        if self._gateway_probe is None:
            return
        try:
            status = self._gateway_probe.poll()
        except (ValueError, OSError) as error:
            self._reset_gateway_probe()
            self.socket_error = str(error)
        else:
            if status is None:
                return
            self._reset_gateway_probe()
            self.gateway_probe_status = status
        self.dirty = True

    def set_notice(self, message, *, timeout=7.0):
        """Routine host feedback expires; actionable failures pass timeout=None."""
        if timeout is not None and (type(timeout) not in (int, float)
                                    or not isfinite(timeout) or timeout <= 0):
            raise ValueError("Notice timeout must be positive finite seconds or None")
        text = str(message)
        # A repeated notice starts a fresh interval even when its pixels did
        # not change. No guest clock/timer or frame counter is involved.
        self._notice_deadline = monotonic() + timeout if text and timeout is not None else None
        if self.notice != text:
            self.notice = text
            self.dirty = True

    def _expire_notice(self):
        if self._notice_deadline is not None and monotonic() >= self._notice_deadline:
            self.set_notice("")

    def set_status(self, text):
        self._automatic_host_status = False
        if self.status != str(text):
            self.status = str(text)
            self.dirty = True

    def set_status_detail(self, text):
        if self.status_detail != text:
            self.status_detail = text
            self.dirty = True

    def set_sim_state(self, inserted, operator_name="", *, available=True):
        value = bool(inserted), str(operator_name)
        if value != (self.sim_inserted, self.sim_operator_name) or self.sim_available != bool(available):
            self.sim_inserted, self.sim_operator_name = value
            self.sim_available = bool(available)
            self.dirty = True

    @property
    def sim_label(self):
        if not self.sim_available:
            return "SIM unavailable"
        return "Eject SIM (F9)" if self.sim_inserted else "Insert SIM (F9)"

    def set_internet_enabled(self, enabled):
        if enabled != self.internet_enabled:
            self.internet_enabled = enabled
            self.dirty = True

    def configure_internet_gateway(self, host, port, allow_nonloopback, *, apply, probe):
        self._internet_gateway = host, port, allow_nonloopback
        self._apply_internet_gateway = apply
        self._probe_internet_gateway = probe

    def configure_dialup_monitor(self, toggle):
        self._toggle_dialup_monitor = toggle
        self._layout()

    def _release_all(self):
        self._cancel_keypad_clicks()
        self.sim_key_held = self.sim_mouse_held = False
        self._state_keys_held.clear()
        events = [mapped for result in self.keymap.release_all()
                  if (mapped := self._keyboard_transition(result)) is not None]
        self._direction_owners.clear()
        if self.mouse_key is not None:
            code, physical = self.mouse_key
            events.append((code, 0, physical))
            self.mouse_key = None
        self.dirty = True
        return events

    def _sync_text_input(self):
        if (getattr(self.at_interfaces, 'console_focused', False) or self.scale_editing or self.socket_editing
                or (self.allow_any and not self.menu_open and self.spec.text_input_supported)):
            self.pg.key.start_text_input()
        else:
            self.pg.key.stop_text_input()

    def _close_menu(self):
        self._preview_screen_palette(None)
        self._reset_optimization_draft()
        self.menu_open = self.scale_editing = self.delete_confirmation = self.language_help_open = False
        self.no_sim_help_open = False
        self.about_open = False
        self.info_scroll = self.info_scroll_limit = 0
        self._reset_gateway_probe()
        self.gateway_combo.close()
        self.socket_editing = None
        if self.interface_channel is not None:
            self.interface_channel = None
            self._layout_interfaces()
        self.scale_error = ""
        self.text_suppressed = False
        self._sync_text_input()
        self.dirty = True

    def _select_menu_group(self, group):
        self._preview_screen_palette(None)
        if group != 'emulation':
            self._reset_optimization_draft()
        else:
            self._refresh_state_slots()
        if group == 'interfaces':
            self.interface_error = ""
            self.interface_channel = None
            self._layout_interfaces()
        self.menu_group = group
        self.menu_focus = 0

    def _preview_screen_palette(self, palette):
        if palette != self._palette_preview:
            self._palette_preview = palette
            self.dirty = True

    def _palette_at(self, pos):
        return next((name for name, rect in self.palette_buttons.items() if rect.collidepoint(pos)), None)

    def _effective_palette(self, palette):
        return self.spec.default_screen_palette if palette == DEVICE_DEFAULT else palette

    @property
    def screen_palette(self):
        return self._effective_palette(self._screen_palette_choice)

    @property
    def about_palette(self):
        if self._screen_palette_choice == DEVICE_DEFAULT and not self._monochrome_screens:
            return None
        return self.screen_palette

    def _select_screen_palette(self, palette):
        self._screen_palette_choice = palette
        self._preview_screen_palette(None)
        self.dirty = True
        if self._palette_preference is not None:
            try:
                save_palette_preference(self._palette_preference, palette)
            except OSError as error:
                self.set_notice(f"Cannot remember palette: {error}")

    def _edit_scale(self):
        self.scale_editing = True
        self.scale_text = str(self.scale)
        self.scale_replace = True
        self.scale_error = ""
        self.menu_focus = self.MENU_NAMES.index('scale')
        self._sync_text_input()
        self.dirty = True

    def _commit_scale(self):
        if not self.scale_text.isascii() or not self.scale_text.isdecimal() or not 1 <= int(self.scale_text) <= self.spec.max_scale:
            self.scale_error = f"Choose a scale from 1 to {self.spec.max_scale}."
            self.dirty = True
            return False
        self.set_option("display.scale", int(self.scale_text))
        self.scale_editing = False
        self.scale_error = ""
        self._sync_text_input()
        return True

    def _activate_menu_row(self, row):
        self.menu_focus = row
        name = self.MENU_NAMES[row]
        if name == 'secondary':
            self.set_option("display.show_secondary", not self.show_secondary)
        elif name == 'scale':
            self._edit_scale()
        elif name == 'allow_any':
            self.set_option("input.allow_any", not self.allow_any)
        elif name == 'numpad':
            self.set_option("input.numpad_arrangement", "original" if self.numpad_arrangement == "phone" else "phone")
        elif name == 'optimizations':
            self._apply_optimization()
        elif name == 'rotation':
            self.set_option("display.rotation_controls", not self.rotation_controls)
        elif name.startswith('hack:'):
            self._activate_hack(tuple(self.hack_enabled).index(name.removeprefix('hack:')))
        elif name == 'state_slot':
            self.menu_focus = self.MENU_NAMES.index('save_state')
            self.dirty = True
        elif name in self.SAVE_STATE_ACTIONS and self._state_action_available(name):
            self._state_action(name)
            self._close_menu()

    def _state_action_available(self, name):
        return self.savestates is not None and (
            name == 'save_state' or self.state_slot in self.occupied_state_slots)

    def _hack_requires_restart(self, option):
        return option.requires_restart

    def _activate_hack(self, index):
        option = self.spec.hack_options[index]
        action = option.disable_action if self.hack_enabled[option.name] else option.enable_action
        # Keep the checkmark tied to the active guest until the model adapter
        # applies the action successfully.
        if self._hack_requires_restart(option):
            self._request_restart(action)
        else:
            self.host_commands.append((action, None))
            self._close_menu()

    def _request_restart(self, action):
        self.pending_key_events.extend(self._release_all())
        self.host_commands.append((action, None))
        self.restart_requested = action
        self._close_menu()

    def take_nvram_path(self):
        path, self._nvram_path = self._nvram_path, None
        return path

    def take_file_path(self):
        path, self._file_path = self._file_path, None
        return path

    def _menu_click(self, pos):
        self._optimization_drag_offset = None
        if self.menu_group == 'emulation' and self.optimization_mode is not None:
            if self.menu_items['optimizations'].collidepoint(pos):
                self._click_optimization(pos)
                return
            if self.optimization_confirmation:
                return
        if self.socket_editing:
            gateway = self.socket_editing is _INTERNET_GATEWAY
            if gateway and self.gateway_combo.click(pos, self._use_gateway_choice):
                self.socket_focus, self.socket_replace = 0, True
            elif self.socket_save_rect.collidepoint(pos):
                self._save_socket_settings()
            elif self.socket_cancel_rect.collidepoint(pos) or not self.socket_rect.collidepoint(pos):
                self._close_socket_settings()
            elif gateway and self.gateway_nonloopback_rect.collidepoint(pos):
                self.socket_focus = 1
                self._toggle_gateway_nonloopback()
            elif gateway and self.gateway_probe_rect.collidepoint(pos):
                self.socket_focus = 2
                self._start_gateway_probe()
            elif not gateway:
                for index, rect in enumerate((self.socket_host_rect, self.socket_port_rect)):
                    if rect.collidepoint(pos):
                        self.socket_focus, self.socket_replace = index, True
            self.dirty = True
            return
        if self.phone_help_open or self.about_open:
            rect, close = ((self.language_help_rect, self.language_close_rect) if self.phone_help_open
                           else (self.about_rect, self.about_close_rect))
            if close.collidepoint(pos) or not rect.collidepoint(pos):
                self._close_menu()
            elif self.about_open and self.about_logo.click(pos, self.about_palette):
                self.dirty = True
            return
        if self.delete_confirmation:
            if self.delete_confirm_rect.collidepoint(pos):
                self._request_restart("delete_nvram")
            elif self.delete_cancel_rect.collidepoint(pos) or not self.confirm_rect.collidepoint(pos):
                self.delete_confirmation = False
            self.dirty = True
            return
        if self.menu_group == 'interfaces':
            item = next((name for name, rect in self.interface_items.items() if rect.collidepoint(pos)), None)
            if item is not None:
                self._activate_interface(item)
            elif not self.interface_menu_rect.collidepoint(pos):
                self._close_menu()
            return
        if self.menu_group == 'screen':
            palette = self._palette_at(pos)
            if palette is not None:
                self._select_screen_palette(palette)
            elif not self.palette_menu_rect.collidepoint(pos):
                self._close_menu()
            return
        if self.menu_group != 'emulation':
            items = self._host_menu_items()
            action = next((name for name, rect in items.items() if rect.collidepoint(pos)), None)
            if action is None:
                self._close_menu()
            else:
                self._activate_host_action(action)
            return
        if not self.menu_rect.collidepoint(pos):
            self._close_menu()
            return
        if self.menu_items['state_slot'].collidepoint(pos):
            self.scale_editing = False
            self.scale_error = ''
            self._sync_text_input()
            for slot, rect in enumerate(self.state_slot_buttons, 1):
                if rect.collidepoint(pos):
                    self.menu_focus = self.MENU_NAMES.index('state_slot')
                    self._queue_state_slot(slot)
                    break
            for action, rect in self.state_action_buttons.items():
                if rect.collidepoint(pos):
                    self._activate_menu_row(self.MENU_NAMES.index(action))
                    break
        elif self.scale_auto_rect.collidepoint(pos):
            self.scale_editing = False
            self.scale_error = ""
            self.set_option("display.scale", "auto")
            self._sync_text_input()
        elif self.scale_minus_rect.collidepoint(pos) or self.scale_plus_rect.collidepoint(pos):
            delta = 1 if self.scale_plus_rect.collidepoint(pos) else -1
            if delta > 0 and self.scale >= self.spec.max_scale:
                return
            self.scale_editing = False
            self.scale_error = ""
            self.set_option("display.scale", min(self.spec.max_scale, max(1, self.scale + delta)))
            self._sync_text_input()
        elif self.scale_edit_rect.collidepoint(pos):
            self._edit_scale()
        elif self.numpad_original_rect.collidepoint(pos) or self.numpad_phone_rect.collidepoint(pos):
            self.set_option("input.numpad_arrangement", "original" if self.numpad_original_rect.collidepoint(pos) else "phone")
        else:
            for index, rect in enumerate(self.menu_rows):
                if rect.collidepoint(pos):
                    self.scale_editing = False
                    self.scale_error = ""
                    self._activate_menu_row(index)
                    self._sync_text_input()
                    break
        self.dirty = True

    def _menu_is_modal(self):
        return self.delete_confirmation or self.optimization_confirmation

    def _menu_drag(self, pos):
        if self._optimization_drag_offset is None:
            return
        x = pos[0] - self._optimization_drag_offset
        selected = min(range(len(MODES)), key=lambda index: abs(self.optimization_stops[index] - x))
        if selected != self.optimization_draft:
            self.optimization_draft = selected
            self.dirty = True

    def _host_menu_items(self):
        return {'file': self.file_items, 'phone': self.phone_items, 'sim': self.sim_items,
                'internet': self.internet_items, 'nvram': self.nvram_items,
                'help': self.help_items}[self.menu_group]

    def _scroll_info(self, amount):
        self.info_scroll = max(0, min(self.info_scroll_limit, self.info_scroll + amount))
        self.dirty = True

    def _menu_key(self, event):
        pg = self.pg
        if event.type != pg.KEYDOWN or getattr(event, "repeat", False):
            return
        key = getattr(event, "key", None)
        if self._optimization_key(key):
            return
        if self.socket_editing:
            gateway = self.socket_editing is _INTERNET_GATEWAY
            modifiers = getattr(event, 'mod', 0)
            if gateway and self.socket_focus == 0 and self.gateway_combo.key(key, modifiers, self._use_gateway_choice):
                self.dirty = True
                return
            if key == pg.K_ESCAPE:
                self._close_socket_settings()
            elif key == pg.K_TAB:
                step = -1 if modifiers & pg.KMOD_SHIFT else 1
                self.socket_focus = (self.socket_focus + step) % (5 if gateway else 4)
                self.socket_replace = True
            elif (key in (pg.K_RETURN, pg.K_KP_ENTER)
                  or (key == pg.K_SPACE and gateway and self.socket_focus >= 1)):
                if self.socket_focus == (4 if gateway else 3):
                    self._close_socket_settings()
                elif gateway and self.socket_focus == 1:
                    self._toggle_gateway_nonloopback()
                elif gateway and self.socket_focus == 2:
                    self._start_gateway_probe()
                else:
                    self._save_socket_settings()
            elif gateway and self.socket_focus == 0 and modifiers & pg.KMOD_CTRL and key == pg.K_a:
                self.socket_replace = True
            elif gateway and self.socket_focus == 0 and modifiers & pg.KMOD_CTRL and key == pg.K_v:
                self._type_socket_settings(pg.scrap.get_text() or '')
            elif key in (pg.K_BACKSPACE, pg.K_DELETE) and self.socket_focus < (1 if gateway else 2):
                self._reset_gateway_probe()
                name = 'gateway_value' if gateway else ('socket_host' if self.socket_focus == 0 else 'socket_port')
                value = getattr(self, name)
                setattr(self, name, '' if self.socket_replace or key == pg.K_DELETE else value[:-1])
                self.socket_replace = False
                self.socket_error = ''
            self.dirty = True
            return
        if self.phone_help_open or self.about_open:
            if key in (pg.K_ESCAPE, pg.K_RETURN, pg.K_KP_ENTER):
                self._close_menu()
            elif key in (pg.K_UP, pg.K_DOWN, pg.K_PAGEUP, pg.K_PAGEDOWN):
                self._scroll_info({pg.K_UP: -1, pg.K_DOWN: 1, pg.K_PAGEUP: -5, pg.K_PAGEDOWN: 5}[key])
            return
        if self.delete_confirmation:
            if key == pg.K_ESCAPE:
                self.delete_confirmation = False
            elif key in (pg.K_TAB, pg.K_LEFT, pg.K_RIGHT):
                self.delete_focus = 1 - self.delete_focus
            elif key in (pg.K_RETURN, pg.K_KP_ENTER, pg.K_SPACE):
                if self.delete_focus == 0:
                    self._request_restart("delete_nvram")
                else:
                    self.delete_confirmation = False
            self.dirty = True
            return
        if key == pg.K_ESCAPE:
            if self.scale_editing:
                self.scale_editing = False
                self.scale_error = ""
                self._sync_text_input()
                self.dirty = True
            elif self.menu_group == 'interfaces' and self.interface_channel is not None:
                self._activate_interface(('', 'back'))
            else:
                self._close_menu()
        elif self.menu_group == 'screen':
            active = self._palette_preview or self._screen_palette_choice
            if key in (pg.K_LEFT, pg.K_RIGHT, pg.K_UP, pg.K_DOWN, pg.K_TAB):
                self._preview_screen_palette(self.palette_menu.move(active, key))
            elif key in (pg.K_RETURN, pg.K_KP_ENTER, pg.K_SPACE):
                self._select_screen_palette(active)
        elif key in (pg.K_LEFT, pg.K_RIGHT) and not self.scale_editing:
            if self.menu_group == 'emulation' and self.MENU_NAMES[self.menu_focus] == 'state_slot':
                delta = -1 if key == pg.K_LEFT else 1
                self._queue_state_slot((self.state_slot - 1 + delta) % 5 + 1)
                return
            if self.menu_group == 'interfaces' and self._uses_interface_submenus():
                if key == pg.K_LEFT and self.interface_channel is not None:
                    self._activate_interface(('', 'back'))
                    return
                if key == pg.K_RIGHT and self.interface_channel is None and self.interface_items:
                    item = tuple(self.interface_items)[self.menu_focus]
                    if item[1] == 'open':
                        self._activate_interface(item)
                        return
            groups = tuple(self.menu_tabs)
            step = -1 if key == pg.K_LEFT else 1
            self._select_menu_group(groups[(groups.index(self.menu_group) + step) % len(groups)])
            self.dirty = True
        elif self.scale_editing:
            if key in (pg.K_RETURN, pg.K_KP_ENTER):
                self._commit_scale()
            elif key in (pg.K_BACKSPACE, pg.K_DELETE):
                self.scale_text = "" if self.scale_replace or key == pg.K_DELETE else self.scale_text[:-1]
                self.scale_replace = False
                self.dirty = True
        elif key in (pg.K_UP, pg.K_DOWN, pg.K_TAB):
            names = (self.MENU_NAMES if self.menu_group == 'emulation' else
                     tuple(self.interface_items) if self.menu_group == 'interfaces' else tuple(self._host_menu_items()))
            if not names:
                return
            self.menu_focus = (self.menu_focus + (-1 if key == pg.K_UP else 1)) % len(names)
            self.dirty = True
        elif key in (pg.K_RETURN, pg.K_KP_ENTER, pg.K_SPACE):
            if self.menu_group == 'emulation':
                self._activate_menu_row(self.menu_focus)
            elif self.menu_group == 'interfaces':
                self._activate_interface(tuple(self.interface_items)[self.menu_focus])
            else:
                self._activate_host_action(tuple(self._host_menu_items())[self.menu_focus])

    def _activate_host_action(self, action):
        if action == 'reset':
            self._request_restart('reset')
        elif action == 'delete_nvram':
            self.delete_confirmation = True
            self.delete_focus = 1
        elif action in ('import_nvram', 'export_nvram'):
            from .host_actions import choose_nvram
            self._close_menu()
            try:
                selected = choose_nvram(export=action == 'export_nvram', device_id=self.spec.device_id)
                if selected:
                    self._nvram_path = selected
                    self.host_commands.append((action, selected))
                    self.restart_requested = action
            except Exception as error:
                self.set_notice(f'Cannot choose NVRAM file: {error}', timeout=None)
        elif action == 'send_file' and self.spec.file_transfer_supported:
            from .host_actions import choose_phone_file
            self._close_menu()
            try:
                selected = (choose_phone_file(self.spec.file_transfer_types)
                            if self.spec.file_transfer_types else choose_phone_file())
                if selected:
                    self._file_path = selected
                    self.host_commands.append((action, selected))
            except Exception as error:
                self.set_notice(f'Cannot choose file to send: {error}', timeout=None)
        elif action == 'sim':
            if self.sim_available and not self.sim_mouse_held:
                self.sim_mouse_held = True
                self.host_commands.append('sim_toggle')
                self._close_menu()
        elif action == 'internet_toggle' and self.spec.internet_supported:
            self.host_commands.append(action)
            self._close_menu()
        elif action == 'internet_gateway' and self._internet_gateway is not None:
            host, port, self.gateway_allow_nonloopback = self._internet_gateway
            self._edit_socket_settings(_INTERNET_GATEWAY, host, port)
        elif action == 'dialup_monitor' and self._toggle_dialup_monitor is not None:
            self._close_menu()
            self.dialup_monitor_enabled = self._toggle_dialup_monitor()
            self.set_notice('Dial-up monitor on. Simulated tones play during WAP activity.'
                            if self.dialup_monitor_enabled else 'Dial-up monitor off.')
        elif action == 'language':
            self.language_help_open = True
            self.info_scroll = self.info_scroll_limit = 0
        elif action == 'no_sim' and self.no_sim_steps:
            self.no_sim_help_open = True
            self.info_scroll = self.info_scroll_limit = 0
        elif action == 'about':
            from .host_actions import about_details
            self.about_version, self.about_devices = about_details()
            self.about_open = True
            self.about_logo.reset()
            self.info_scroll = self.info_scroll_limit = 0
        elif action in self.help_links:
            from .host_actions import open_help_link
            self._close_menu()
            try:
                if not open_help_link(action):
                    self.set_notice('Cannot open the browser: ' + self.help_links[action][1], timeout=None)
            except Exception as error:
                self.set_notice(f'Cannot open the browser: {error}', timeout=None)
        elif action == 'screenshot':
            self._close_menu()
            self._take_screenshot()
        elif action == 'close':
            self.closed = True
        elif action == 'dashboard':
            self.dashboard_requested = True
            self.closed = True
        elif action == 'player':
            from .host_actions import launch_player
            try:
                launch_player(self.spec.device_id, self.player_firmware,
                              volume=self.player_volume(), palette=self._screen_palette_choice)
            except (ValueError, OSError) as error:
                self.set_notice(f'Cannot open {MEDIA_PLAYER_LABEL}: {error}', timeout=None)
            self._close_menu()
        elif action == 'open_firmware':
            from .host_actions import choose_firmware, firmware_command
            try:
                selected = choose_firmware()
                if selected:
                    firmware_command(selected)  # Validate before retiring this phone.
                    self.open_firmware_path = selected
                    self.closed = True
            except Exception as error:
                # Optional platform dialog errors must not stop the guest.
                self.set_notice(f'Cannot open firmware: {error}', timeout=None)
            self._close_menu()
        self._sync_text_input()
        self.dirty = True

    def player_volume(self):
        return None

    def _take_screenshot(self):
        stamp = datetime.now().strftime('%Y%m%d-%H%M%S-%f')
        try:
            self.present()
            screens = ('main', 'secondary') if self.secondary_rect is not None else ('main',)
            images = {}
            for name in screens:
                frame = self.display.frames.get(name)
                if frame is None:
                    continue
                image = self._lcd_image(name, frame.image, self.screen_palette)
                if self.rotation:
                    image = image.rotate(-self.rotation, expand=True)
                png = BytesIO()
                image.save(png, format='PNG')
                images[name] = png.getvalue()
            if not images:
                self.set_notice('No LCD frame available to capture.')
                return

            directory = self.output_dir / 'screenshots'
            directory.mkdir(parents=True, exist_ok=True)
            for number in count(1):
                suffix = f'-{number}' if number > 1 else ''
                stem = f'screenshot-{stamp}{suffix}'
                targets = {'main': directory / f'{stem}.png',
                           'secondary': directory / f'{stem}-secondary.png'}
                if any(path.exists() for path in targets.values()):
                    continue
                paths = []
                try:
                    for name, png in images.items():
                        path = targets[name]
                        with path.open('xb') as stream:
                            paths.append(path)
                            stream.write(png)
                except OSError as error:
                    for path in paths:
                        path.unlink(missing_ok=True)
                    if isinstance(error, FileExistsError):
                        continue
                    raise
                break
        except (OSError, self.pg.error) as error:
            self.set_notice(f'Cannot save screenshot: {error}', timeout=None)
        else:
            notice = f'Saved {paths[0].name}'
            if len(paths) > 1:
                notice += ' + secondary'
            self.set_notice(notice, timeout=5.0)
            self.present()
            for path in paths:
                print(f'[{APP_NAME}] Screenshot saved to {path.absolute()}', flush=True)

    def set_file_transfer(self, progress):
        """Store progress for drawing without accessing the display during shutdown."""
        panel = self.file_transfer_panel
        if panel is None or not self.spec.file_transfer_supported:
            return
        if progress is not None and not isinstance(progress, Mapping):
            raise ValueError('File-transfer progress must be a mapping or None')
        if panel.update(progress):
            self.dirty = True

    def dismiss_file_transfer(self):
        if self.file_transfer_panel is not None:
            self.file_transfer_panel.dismiss()
            self.dirty = True

    def show_file_transfer(self):
        panel = self.file_transfer_panel
        if panel is not None and panel.progress is not None:
            panel.visible = panel.focused = True
            self.dirty = True

    def _file_transfer_event(self, event):
        pg, panel = self.pg, self.file_transfer_panel
        key = getattr(event, 'key', None)
        if event.type in (pg.KEYDOWN, pg.KEYUP) and key in self._file_transfer_keys_held:
            if event.type == pg.KEYUP:
                self._file_transfer_keys_held.discard(key)
            return True
        if event.type == pg.MOUSEBUTTONUP and event.button == 1 and self._file_transfer_mouse_held:
            self._file_transfer_mouse_held = self._mouse_button_held = False
            return True
        if panel is None or panel.progress is None or self.menu_open:
            return False
        panel.layout(self)
        if event.type == pg.MOUSEBUTTONDOWN and event.button == 1:
            hit = panel.rect.collidepoint(event.pos) if panel.visible else panel.reopen_rect.collidepoint(event.pos)
            if hit:
                if not self._mouse_button_held:
                    self._file_transfer_mouse_held = self._mouse_button_held = True
                    panel.focused = True
                    panel.cancel_focused = False
                    if not panel.visible:
                        self.show_file_transfer()
                    elif panel.dismiss_rect.collidepoint(event.pos):
                        self.dismiss_file_transfer()
                    elif panel.progress.can_cancel and panel.cancel_rect.collidepoint(event.pos):
                        panel.cancel_focused = True
                        self.host_commands.append('cancel_file_transfer')
                        self.dirty = True
                return True
            panel.focused = False
        if panel.visible and event.type == pg.KEYDOWN:
            if key in (pg.K_ESCAPE, pg.K_TAB) or (panel.focused and key in (pg.K_RETURN, pg.K_KP_ENTER, pg.K_SPACE)):
                self._file_transfer_keys_held.add(key)
                self.text_suppressed = True
                if key == pg.K_TAB:
                    panel.cancel_focused = panel.progress.can_cancel and panel.focused and not panel.cancel_focused
                    panel.focused = True
                    self.dirty = True
                elif key != pg.K_ESCAPE and panel.cancel_focused and panel.progress.can_cancel:
                    self.host_commands.append('cancel_file_transfer')
                else:
                    self.dismiss_file_transfer()
                return True
            panel.focused = False
        return False

    def poll(self):
        if self.closed:
            return []
        self._poll_gateway_probe()
        if self.gateway_combo.poll():
            self.dirty = True
            if self.gateway_combo.selected is None:
                self.set_notice(self.gateway_combo.directory.notice)
        pg, events = self.pg, list(self.pending_key_events)
        cancel_filters = self._keypad_cancel_filters = []
        self.pending_key_events.clear()
        for event in pg.event.get():
            if self.at_interfaces is not None and self.at_interfaces.handle_event(event):
                self.dirty = True
                continue
            # SDL identifies additional windows; their events must never become
            # keypad presses, host shortcuts, main resizes or emulator closes.
            if getattr(event, 'window', None) is not None:
                continue
            if (event.type in (pg.KEYDOWN, pg.KEYUP)
                    and (getattr(event, 'scancode', None) == pg.KSCAN_F12
                         or getattr(event, 'key', None) == pg.K_F12)):
                down = event.type == pg.KEYDOWN
                if down and not self._screenshot_key_held and not getattr(event, 'repeat', False):
                    self._take_screenshot()
                self._screenshot_key_held = down
                continue
            if self._file_transfer_event(event):
                continue
            if self.restart_requested and event.type not in (pg.KEYUP, pg.MOUSEBUTTONUP,
                                                             pg.QUIT, pg.WINDOWFOCUSLOST):
                continue
            if event.type in (pg.QUIT, pg.WINDOWCLOSE):
                events.extend(self._release_all())
                self.closed = True
                break
            elif event.type == pg.WINDOWFOCUSLOST:
                self._mouse_button_held = False
                self._screenshot_key_held = False
                self._file_transfer_mouse_held = False
                self._file_transfer_keys_held.clear()
                events.extend(self._release_all())
                self._close_menu()
            elif event.type == pg.WINDOWFOCUSGAINED:
                self._sync_text_input()
            elif event.type == pg.WINDOWEXPOSED:
                self.dirty = True
            elif event.type == pg.MOUSEWHEEL and (self.phone_help_open or self.about_open):
                self._scroll_info(-event.y * 3)
            elif event.type == pg.MOUSEWHEEL and self.socket_editing is _INTERNET_GATEWAY:
                if self.gateway_combo.scroll(-event.y * 40):
                    self.dirty = True
            elif event.type == pg.VIDEORESIZE:
                if tuple(event.size) != self._window_size:
                    self.resize(event.size)
            elif event.type in (pg.WINDOWRESIZED, pg.WINDOWSIZECHANGED):
                if (event.x, event.y) != self._window_size:
                    self.resize((event.x, event.y))
            elif event.type == pg.TEXTINPUT:
                if self.socket_editing:
                    if self.socket_focus < (1 if self.socket_editing is _INTERNET_GATEWAY else 2):
                        self._type_socket_settings(event.text)
                elif self.scale_editing:
                    typed = "".join(c for c in event.text if c in "0123456789")
                    if typed:
                        self.scale_text = (("" if self.scale_replace else self.scale_text) + typed)[:2]
                        self.scale_replace = False
                        self.scale_error = ""
                        self.dirty = True
                elif self.allow_any and not self.menu_open and not self.text_suppressed:
                    if self.spec.text_input_supported:
                        self.host_commands.append(("text_input", event.text))
                    else:
                        self.set_notice('Direct typing is not supported for this phone yet. Use its keypad.')
            elif event.type in (pg.KEYDOWN, pg.KEYUP):
                scan = getattr(event, "scancode", None)
                state_key = (self._state_key_by_scancode.get(scan) if scan is not None else
                             self._state_key_by_symbol.get(getattr(event, "key", None)))
                if self.phone_help_open or self.about_open or self.socket_editing:
                    self._menu_key(event)
                    continue
                if state_key is not None:
                    self.text_suppressed = event.type == pg.KEYDOWN
                    if event.type == pg.KEYDOWN:
                        if state_key not in self._state_keys_held and not getattr(event, "repeat", False):
                            self._state_action({2: "save_state", 3: "next_state_slot", 4: "load_state"}[state_key])
                        self._state_keys_held.add(state_key)
                    else:
                        self._state_keys_held.discard(state_key)
                    continue
                if self.menu_open:
                    self._menu_key(event)
                    if self.closed:
                        break
                    continue
                scan = getattr(event, "scancode", None)
                sim_key = scan == pg.KSCAN_F9 or getattr(event, 'key', None) == pg.K_F9
                if event.type == pg.KEYDOWN:
                    # SDL TEXTINPUT already handles layout, modifiers and IME.
                    # Suppress only keys consumed by the handset/host controls;
                    # treating AltGr as Ctrl+Alt would discard legitimate text.
                    is_bound = getattr(self.keymap, 'is_bound', None)
                    self.text_suppressed = (is_bound(event) if is_bound else scan in self.keymap.by_scancode) or sim_key
                if sim_key:
                    if (event.type == pg.KEYDOWN and not self.sim_key_held
                            and not getattr(event, 'repeat', False) and self.sim_available
                            and 'sim' in self.toolbar_actions):
                        self.host_commands.append("sim_toggle")
                    self.sim_key_held = event.type == pg.KEYDOWN
                    continue
                transition_event = getattr(self.keymap, 'transition_event', None)
                result = (transition_event(event) if transition_event else
                          self.keymap.transition(scan, 1 if event.type == pg.KEYDOWN else 0))
                result = self._keyboard_transition(result)
                if result is not None:
                    events.append(result)
                    self.dirty = True
            elif event.type == pg.MOUSEBUTTONDOWN and event.button == 1:
                if self._mouse_button_held:
                    continue
                self._mouse_button_held = True
                if self._menu_is_modal():
                    self._menu_click(event.pos)
                    continue
                group = next((name for name, rect in self.menu_tabs.items() if rect.collidepoint(event.pos)), None)
                if group is not None and not self.phone_help_open and not self.about_open and not self.socket_editing:
                    events.extend(self._release_all())
                    if self.menu_open and self.menu_group == group:
                        self._close_menu()
                    else:
                        self.menu_open = True
                        self._select_menu_group(group)
                        self.scale_editing = False
                        self.scale_error = ''
                        self._sync_text_input()
                    self.dirty = True
                    continue
                if self.menu_open:
                    self._menu_click(event.pos)
                    if self.closed:
                        break
                    continue
                rotation = next((name for name, rect in self.rotation_buttons.items()
                                 if rect.collidepoint(event.pos)), None)
                if rotation is not None:
                    self.rotate_image(-1 if rotation == "left" else 1)
                    events.extend(self.pending_key_events)
                    self.pending_key_events.clear()
                    continue
                for rect, key, _ in self.buttons:
                    if rect.collidepoint(event.pos) and self.mouse_key is None and not self.sim_mouse_held:
                        self.mouse_key = self._screen_key_code(key), "Virtual:" + key
                        events.append((self.mouse_key[0], 1, self.mouse_key[1]))
                        self.dirty = True
                        break
            elif event.type == pg.MOUSEBUTTONUP and event.button == 1:
                self._mouse_button_held = False
                self.sim_mouse_held = False
                self.dirty = True
                if self.mouse_key is not None:
                    events.append((self.mouse_key[0], 0, self.mouse_key[1]))
                    self.mouse_key = None
            elif event.type == pg.WINDOWLEAVE:
                self._preview_screen_palette(None)
                self._mouse_button_held = False
                if self.mouse_key is not None:
                    events.append((self.mouse_key[0], 0, self.mouse_key[1]))
                    self.mouse_key = None
                    self.dirty = True
            elif event.type == pg.MOUSEMOTION and self.menu_open and self.menu_group == 'screen':
                self._preview_screen_palette(self._palette_at(event.pos))
            elif event.type == pg.MOUSEMOTION and self.menu_open and self._mouse_button_held:
                self._menu_drag(event.pos)
            elif event.type == pg.MOUSEMOTION and self.mouse_key is not None:
                held_rect = next((rect for rect, key, _ in self.buttons
                                  if self.mouse_key[1] == 'Virtual:' + key), None)
                if held_rect is not None and not held_rect.collidepoint(event.pos):
                    events.append((self.mouse_key[0], 0, self.mouse_key[1]))
                    self.mouse_key = None
                    self.dirty = True
        events.extend(self.pending_key_events)
        self.pending_key_events.clear()
        if self._keypad_clicks is not None:
            if cancel_filters:
                # A click collected before a menu/focus/state boundary in
                # this very SDL batch must not be replayed after cancellation.
                events = [event for event in events if not self._keypad_clicks.paces(event[2])
                    or not any(predicate is None or predicate(event[0], event[2])
                               for predicate in cancel_filters)]
            events = self._immediate_click_releases + self._keypad_clicks.feed(events)
            self._immediate_click_releases.clear()
        self._keypad_cancel_filters = None
        return events

    def _draw_menu(self):
        pg = self.pg
        draw_bar(pg, self.screen, self.menu_font, self.menu_tabs,
                 self.menu_group if self.menu_open else None, title=self.spec.title)
        if not self.menu_open:
            return
        if self.socket_editing:
            self._draw_socket_settings()
            return
        if self.phone_help_open:
            if self.no_sim_help_open:
                self._draw_no_sim_help()
            else:
                self._draw_language_help()
            return
        if self.about_open:
            self._draw_about()
            return
        panel = self.confirm_rect if self.delete_confirmation else (self.menu_rect if self.menu_group == 'emulation'
                         else {'file': self.file_menu_rect, 'phone': self.phone_menu_rect,
                               'nvram': self.nvram_menu_rect,
                               'sim': self.sim_menu_rect, 'interfaces': self.interface_menu_rect,
                               'internet': self.internet_menu_rect,
                               'help': self.help_menu_rect, 'screen': self.palette_menu_rect}[self.menu_group])
        if self.menu_group == 'screen':
            self.palette_menu.draw(self.screen, self.small, self.palette_font,
                                   selected=self._screen_palette_choice, focused=self._palette_preview,
                                   default_palette=self.spec.default_screen_palette)
            return
        draw_popup(pg, self.screen, panel)
        if self.delete_confirmation:
            for index, line in enumerate(("Clear saved phone data", "and reboot the phone?")):
                self.screen.blit(self.font.render(line, True, (238, 242, 249)),
                                 (panel.left + 16, panel.top + 20 + 23 * index))
            for index, (rect, label) in enumerate(((self.delete_confirm_rect, _RESET_NVRAM_LABEL), (self.delete_cancel_rect, "Cancel"))):
                color = DESTRUCTIVE_BUTTON_FILL if index == 0 else (65, 78, 94)
                pg.draw.rect(self.screen, color, rect, border_radius=4)
                if index == self.delete_focus:
                    pg.draw.rect(self.screen, (204, 216, 230), rect, 2, border_radius=4)
                rendered = self.small.render(label, True, (242, 244, 248))
                self.screen.blit(rendered, rendered.get_rect(center=rect.center))
            return
        if self.menu_group == 'interfaces':
            self._draw_interfaces()
            return
        if self.menu_group != 'emulation':
            labels = {'open_firmware': 'Open another ROM…', 'dashboard': 'Return to dashboard',
                      'player': f'{MEDIA_PLAYER_LABEL}…', 'screenshot': 'Take screenshot (F12)',
                      'close': 'Close emulator',
                      'import_nvram': 'Import…', 'export_nvram': 'Export…',
                      'delete_nvram': _RESET_NVRAM_LABEL, 'reset': REBOOT_PHONE_LABEL,
                      'sim': self.sim_label, 'no_sim': _NO_SIM_GUIDE_LABEL,
                      'internet_toggle': 'Enable Internet',
                      'internet_gateway': 'WAP gateway…',
                      'dialup_monitor': 'Listen to dial-up',
                      'language': 'Change language…'}
            labels.update({name: item[0] for name, item in self.help_links.items()})
            labels['about'] = ABOUT_LABEL
            items = self._host_menu_items()
            checks = {'internet_toggle': self.internet_enabled, 'dialup_monitor': self.dialup_monitor_enabled}
            for index, (name, rect) in enumerate(items.items()):
                draw_row(pg, self.screen, self.menu_font, rect, labels[name],
                         focused=index == self.menu_focus,
                         checked=checks.get(name),
                         enabled=(name != 'sim' or self.sim_available)
                         and (name != 'internet_gateway' or self._internet_gateway is not None))
            return
        menu_labels = {'secondary': ("Show secondary screen", self.show_secondary),
                       'scale': ("Scale", None), 'allow_any': ("Direct typing", self.allow_any),
                       'numpad': ("Numpad", None),
                       'rotation': ("Screen and D-pad rotation", self.rotation_controls)}
        menu_labels.update({'hack:' + option.name: (option.label, self.hack_enabled[option.name])
                            for option in self.spec.hack_options})
        if self.hack_heading_rect is not None:
            rect = self.hack_heading_rect
            heading = self.small.render(self.spec.hack_heading, True, (178, 192, 209))
            self.screen.blit(heading, heading.get_rect(midleft=(rect.left + 8, rect.centery)))
        for index, name in enumerate(self.MENU_NAMES):
            rect = self.menu_rows[index]
            if name == 'state_slot':
                self._draw_save_states(rect, self.MENU_NAMES[self.menu_focus])
                continue
            if name in self.SAVE_STATE_ACTIONS:
                continue
            if name == 'optimizations':
                self._draw_optimization(rect, index == self.menu_focus)
                continue
            label, enabled = menu_labels[name]
            if index == self.menu_focus:
                pg.draw.rect(self.screen, MENU_FOCUS, rect, border_radius=4)
            text = self.small.render(label, True, (238, 242, 249))
            text_left = rect.left + (36 if enabled is not None else 8)
            text_rect = text.get_rect(midleft=(text_left, rect.centery))
            if name in self._restart_hack_rows:
                option = self._restart_hack_rows[name]
                message = ('Restarts phone. Keeps saved data.' if self._hack_requires_restart(option)
                           else 'Applies without rebooting.')
                note = self._fit_text(message, rect.right - text_left - 8,
                                      (178, 192, 209))
                text_rect.y -= (note.get_height() + 2) // 2
                self.screen.blit(note, (text_left, text_rect.bottom + 2))
            if enabled is not None:
                draw_checkbox(pg, self.screen, rect.left + 8, text_rect.centery, enabled)
            self.screen.blit(text, text_rect)
        controls = [
                (self.scale_auto_rect, "Auto", self.scale_mode == "auto"),
                (self.scale_minus_rect, "-", False),
                (self.scale_edit_rect, self.scale_text if self.scale_editing else f"{self.scale}x", self.scale_editing),
                (self.scale_plus_rect, "+", False),
                (self.numpad_original_rect, "Original", self.numpad_arrangement == "original"),
                (self.numpad_phone_rect, "Phone layout", self.numpad_arrangement == "phone")]
        for rect, text, selected in controls:
            if rect.top < 0:
                continue
            pg.draw.rect(self.screen, (54, 115, 133) if selected else (65, 78, 94), rect, border_radius=4)
            rendered = self.small.render(text, True, (242, 244, 248))
            self.screen.blit(rendered, rendered.get_rect(center=rect.center))
        if self.scale_editing:
            hint = self.scale_error or 'Enter to apply · Esc to cancel'
            rendered = self._fit_text(hint, self.menu_rect.width - 32,
                                      (255, 183, 143) if self.scale_error else (178, 192, 209))
            self.screen.blit(rendered, rendered.get_rect(bottomleft=(self.menu_rect.left + 16,
                                                                     self.menu_rect.bottom - 4)))

    def _draw_save_states(self, section, focused):
        pg = self.pg
        muted = (178, 192, 209)
        bright = (242, 244, 248)
        pg.draw.line(self.screen, (67, 82, 99), (section.left + 8, section.top + 1),
                     (section.right - 8, section.top + 1))
        title = self.small.render('Save states · F3 to cycle', True, muted)
        self.screen.blit(title, (section.left + 8, section.top + 8))
        saved = self.state_slot in self.occupied_state_slots
        status = self.small.render(f'Slot {self.state_slot} · {"Saved" if saved else "Empty"}', True, muted)
        self.screen.blit(status, status.get_rect(topright=(section.right - 8, section.top + 8)))
        for slot, rect in enumerate(self.state_slot_buttons, 1):
            occupied = slot in self.occupied_state_slots
            pg.draw.rect(self.screen, (44, 105, 104) if occupied else (65, 78, 94), rect, border_radius=8)
            if occupied:
                pg.draw.circle(self.screen, (131, 222, 204), (rect.right - 9, rect.top + 9), 3)
            if slot == self.state_slot:
                pg.draw.rect(self.screen, (143, 180, 248), rect, 2, border_radius=8)
                if focused == 'state_slot':
                    pg.draw.line(self.screen, bright, (rect.centerx - 8, rect.bottom + 3),
                                 (rect.centerx + 8, rect.bottom + 3), 2)
            label = self.font.render(str(slot), True, bright)
            self.screen.blit(label, label.get_rect(center=rect.center))
        for action, label in (('save_state', 'Save state (F2)'), ('load_state', 'Load state (F4)')):
            rect = self.state_action_buttons[action]
            enabled = self._state_action_available(action)
            pg.draw.rect(self.screen, (54, 106, 130) if enabled else (49, 60, 74), rect, border_radius=6)
            if action == focused:
                pg.draw.rect(self.screen, (238, 242, 249), rect, 2, border_radius=6)
            text = self.small.render(label, True, bright if enabled else (142, 153, 169))
            self.screen.blit(text, text.get_rect(center=rect.center))

    def _layout_optimization(self):
        section = self.menu_items['optimizations']
        self.optimization_slider = self.pg.Rect(section.left + 12, section.top + 31,
                                                section.width - 24, 44)
        inset = self.OPTIMIZATION_THUMB_SIZE[0] // 2
        travel = self.optimization_slider.width - 2 * inset
        self.optimization_stops = tuple(self.optimization_slider.left + inset + index * travel // (len(MODES) - 1)
                                        for index in range(len(MODES)))
        self.optimization_buttons = (
            self.pg.Rect(section.left + 8, section.bottom - 35, 128, 33),
            self.pg.Rect(section.right - 136, section.bottom - 35, 128, 33),
        )

    @property
    def _optimization_index(self):
        return MODES.index(self.optimization_mode) if self.optimization_draft is None else self.optimization_draft

    def _optimization_thumb(self):
        thumb = self.pg.Rect((0, 0), self.OPTIMIZATION_THUMB_SIZE)
        thumb.center = self.optimization_stops[self._optimization_index], self.optimization_slider.centery
        return thumb

    def _reset_optimization_draft(self):
        self.optimization_draft = None
        self.optimization_confirmation = False
        self._optimization_drag_offset = None

    def _click_optimization(self, pos):
        self.menu_focus = self.MENU_NAMES.index('optimizations')
        if self.scale_editing:
            self.scale_editing = False
            self.scale_error = ''
            self._sync_text_input()
        if self.optimization_buttons[0].collidepoint(pos):
            if self.optimization_confirmation:
                self._cancel_optimization_reboot()
            else:
                self._close_menu()
        elif self.optimization_buttons[1].collidepoint(pos):
            self._apply_optimization()
        elif not self.optimization_confirmation and self.optimization_slider.collidepoint(pos):
            thumb = self._optimization_thumb()
            self._optimization_drag_offset = pos[0] - thumb.centerx if thumb.collidepoint(pos) else 0
            self._menu_drag(pos)
        self.dirty = True

    def _cancel_optimization_reboot(self):
        self.optimization_confirmation = False
        self.dirty = True

    def _apply_optimization(self):
        mode = MODES[self._optimization_index]
        if mode == self.optimization_mode:
            return
        if restarts_now(mode) and not self.optimization_confirmation:
            self.optimization_confirmation = True
            self._optimization_drag_offset = None
            self.optimization_confirm_yes = False
            self.dirty = True
        else:
            self.host_commands.append(('optimization_apply', mode))
            self._close_menu()

    def _optimization_key(self, key):
        pg = self.pg
        if self.optimization_confirmation:
            if key == pg.K_ESCAPE:
                self._cancel_optimization_reboot()
            elif key in (pg.K_LEFT, pg.K_RIGHT, pg.K_TAB):
                self.optimization_confirm_yes = (not self.optimization_confirm_yes if key == pg.K_TAB
                                                 else key == pg.K_RIGHT)
            elif key in (pg.K_RETURN, pg.K_KP_ENTER, pg.K_SPACE):
                if self.optimization_confirm_yes:
                    self._apply_optimization()
                else:
                    self._cancel_optimization_reboot()
        elif (key in (pg.K_LEFT, pg.K_RIGHT) and self.menu_group == 'emulation' and not self.scale_editing
                and self.optimization_mode is not None
                and self.MENU_NAMES[self.menu_focus] == 'optimizations'):
            self._optimization_drag_offset = None
            step = -1 if key == pg.K_LEFT else 1
            self.optimization_draft = max(0, min(len(MODES) - 1, self._optimization_index + step))
        else:
            return False
        self.dirty = True
        return True

    def _draw_optimization(self, section, focused):
        pg = self.pg
        muted = (178, 192, 209)
        accent = (143, 180, 248)
        heading = self.small.render('Optimizations', True, muted)
        self.screen.blit(heading, (section.left + 8, section.top + 12))
        pg.draw.line(self.screen, (67, 82, 99),
                     (section.left + 8, section.top + 2), (section.right - 8, section.top + 2))

        def line(text, y, color):
            label = self._fit_text(text, section.width - 16, color)
            self.screen.blit(label, label.get_rect(midtop=(section.centerx, section.top + y)))

        index = self._optimization_index
        changed = MODES[index] != self.optimization_mode
        if self.optimization_confirmation:
            line(MODE_LABELS[index], 48, accent)
            line('Reboot the phone to apply this mode?', 78, (238, 242, 249))
            line('Unsaved phone changes may be lost.', 102, muted)
            labels = ('No', 'Yes')
        else:
            thumb = self._optimization_thumb()
            first, last = self.optimization_stops[0], self.optimization_stops[-1]
            y = thumb.centery
            track = pg.Rect(first, y - 2, last - first + 1, 4)
            pg.draw.rect(self.screen, (95, 110, 136), track, border_radius=2)
            progress = pg.Rect(first, track.top, thumb.centerx - first, track.height)
            pg.draw.rect(self.screen, accent, progress, border_radius=2)
            for position, x in enumerate(self.optimization_stops):
                color = accent if position == index else muted
                pg.draw.line(self.screen, color, (x, y + 14), (x, y + 20))
            pg.draw.rect(self.screen, accent, thumb, border_radius=6)
            if focused:
                pg.draw.rect(self.screen, (255, 255, 255), thumb, 2, border_radius=6)
            line(MODE_LABELS[index], 80, accent)
            if not changed:
                status = 'Current selection'
            elif restarts_now(MODES[index]):
                status = 'Apply asks before rebooting.'
            else:
                status = 'Applies to future startups.'
            line(status, 100, muted)
            labels = ('Cancel', 'Apply')
        for i, (rect, text) in enumerate(zip(self.optimization_buttons, labels)):
            enabled = i == 0 or self.optimization_confirmation or changed
            color = (54, 115, 133) if i and enabled else (65, 78, 94)
            pg.draw.rect(self.screen, color, rect, border_radius=4)
            if self.optimization_confirmation and i == int(self.optimization_confirm_yes):
                pg.draw.rect(self.screen, (204, 216, 230), rect, 2, border_radius=4)
            label = self.small.render(text, True, (242, 244, 248) if enabled else (144, 155, 172))
            self.screen.blit(label, label.get_rect(center=rect.center))

    def take_optimization_request(self):
        mode, self._optimization_request = self._optimization_request, None
        return mode

    def set_optimization_mode(self, mode):
        if not self.spec.startup_optimizations:
            raise ValueError('Startup optimizations are unavailable for this phone')
        self.optimization_mode = validate_mode(mode)
        self.dirty = True

    def _fit_text(self, text, width, color):
        return fit_text(self.small, str(text), width, color)

    def _draw_interfaces(self):
        pg, manager = self.pg, self.at_interfaces
        channels = {channel.id: channel for channel in manager.channels} if manager is not None else {}
        names = tuple(self.interface_items)
        footer_error = self.interface_error
        footer_hint = None
        for channel_id, action, rect in self.interface_rows:
            if action == 'send_file':
                draw_row(pg, self.screen, self.menu_font, rect, 'Send file to phone…',
                         focused=names.index((channel_id, action)) == self.menu_focus)
                continue
            if action == 'back':
                if self.menu_focus == 0:
                    pg.draw.rect(self.screen, MENU_FOCUS, rect, border_radius=4)
                self.screen.blit(self.small.render(f"‹ {tab_label('interfaces')}", True, (238, 242, 249)),
                                 (rect.left + 8, rect.top + 4))
                continue
            channel = channels[channel_id]
            state = manager.state(channel_id)
            reason = manager.availability(channel_id)
            if action in ('heading', 'open'):
                status = self._interface_status(state, reason)
                if status == footer_error:
                    footer_error = ""
                color = (255, 183, 143) if reason or state.get('last_error') else (177, 187, 201)
                if action == 'open':
                    draw_row(pg, self.screen, self.menu_font, rect, channel.label,
                             focused=names.index((channel_id, action)) == self.menu_focus)
                    arrow = self.small.render('›', True, (238, 242, 249))
                    arrow_rect = arrow.get_rect(midright=(rect.right - 8, rect.centery))
                    self.screen.blit(arrow, arrow_rect)
                    status_right = arrow_rect.left - 8
                    status_width = status_right - rect.left - 20 - self.menu_font.size(channel.label)[0]
                    if status_width >= self.small.size('…')[0]:
                        detail = self._fit_text(status, status_width, color)
                        self.screen.blit(detail, detail.get_rect(midright=(status_right, rect.centery)))
                    continue
                self.screen.blit(self._fit_text(channel.label, rect.width - 16, (242, 244, 248)),
                                 (rect.left + 8, rect.top))
                if not reason:
                    footer_hint = 'Select Off before switching connections.'
                elif not footer_hint:
                    footer_hint = manager.preparation_hint(channel_id)
                self.screen.blit(self._fit_text(status, rect.width - 16, color), (rect.left + 8, rect.top + 16))
                continue
            item = channel_id, action
            selected = state['endpoint'] == action
            disabled = bool(reason) if action in ('console', 'stdio', 'socket') else (
                action == 'prepare' and manager.preparation_action(channel_id) is None)
            focused = names.index(item) == self.menu_focus
            checked = manager.preparation_checked(channel_id) if action == 'prepare' else None
            button = action == 'prepare' and checked is None and not disabled
            if button:
                color = (68, 112, 132) if focused else (47, 90, 110)
                pg.draw.rect(self.screen, color, rect, border_radius=4)
            elif focused:
                pg.draw.rect(self.screen, MENU_FOCUS, rect, border_radius=4)
            label = {'off': 'Off', 'console': 'Console', 'stdio': 'Command line (stdin/stdout)', 'socket': 'TCP socket',
                     'settings': 'Socket settings…', 'prepare': manager.preparation_label(channel_id)}[action]
            if action in ('off', 'console', 'stdio', 'socket'):
                circle = (rect.left + 17, rect.centery)
                pg.draw.circle(self.screen, (102, 203, 191) if selected else (116, 131, 150), circle, 6, 0 if selected else 1)
            elif checked is not None:
                box = pg.Rect(rect.left+11,rect.centery-6,12,12)
                pg.draw.rect(self.screen,(116,131,150),box,1)
                if checked:
                    pg.draw.lines(self.screen,(102,203,191),False,
                                  ((box.left+2,box.centery),(box.left+5,box.bottom-3),(box.right-2,box.top+2)),2)
            inset = 12 if button else 34
            text = self._fit_text(label, rect.width - inset - 10,
                                  (142, 153, 169) if disabled else (238, 242, 249))
            self.screen.blit(text, (rect.left + inset, rect.centery - text.get_height() // 2))
        if footer_error or footer_hint:
            hint = self._fit_text(footer_error or footer_hint, self.interface_menu_rect.width - 32,
                                  (255, 183, 143) if footer_error else (177, 187, 201))
            self.screen.blit(hint, (self.interface_menu_rect.left + 16, self.interface_menu_rect.bottom - 23))

    def _draw_socket_settings(self):
        pg, rect = self.pg, self.socket_rect
        shade = pg.Surface(self.screen.get_size(), pg.SRCALPHA)
        shade.fill((0, 0, 0, 150))
        self.screen.blit(shade, (0, 0))
        pg.draw.rect(self.screen, (38, 48, 61), rect, border_radius=7)
        gateway = self.socket_editing is _INTERNET_GATEWAY
        if gateway:
            title = 'WAP gateway'
            description = self.gateway_combo.compatibility_note(self.gateway_value) or GATEWAY_ENTRY_HINT
        else:
            channel = next(channel for channel in self.at_interfaces.channels if channel.id == self.socket_editing)
            title, description = 'Socket settings', channel.label
        self.screen.blit(self.font.render(title, True, (242, 244, 248)), (rect.left + 16, rect.top + 16))
        self.screen.blit(self._fit_text(description, rect.width - 32, (177, 187, 201)), (rect.left + 16, rect.top + 42))
        if gateway:
            self.screen.blit(self.small.render('Address', True, (238, 242, 249)),
                             (rect.left + 16, self.socket_host_rect.top + 8))
            self.gateway_combo.draw_field(self.screen, self.small, self.gateway_value, focused=self.socket_focus == 0)
            draw_row(pg, self.screen, self.small, self.gateway_nonloopback_rect, REMOTE_GATEWAY_LABEL,
                     focused=self.socket_focus == 1, checked=self.gateway_allow_nonloopback)
            help_text = self._fit_text(REMOTE_GATEWAY_HINT, rect.width - 58, (177, 187, 201))
            self.screen.blit(help_text, (rect.left + 50, rect.top + 148))
            hints = (self.socket_error or self.gateway_probe_status or 'Default UDP port: 9201.',)
        else:
            fields = ((self.socket_host_rect, 'Bind address', self.socket_host),
                      (self.socket_port_rect, 'Port', self.socket_port))
            for index, (field, label, value) in enumerate(fields):
                self.screen.blit(self.small.render(label, True, (238, 242, 249)), (rect.left + 16, field.top + 8))
                pg.draw.rect(self.screen, (26, 31, 39), field, border_radius=4)
                if self.socket_focus == index:
                    pg.draw.rect(self.screen, (102, 203, 191), field, 2, border_radius=4)
                text = self._fit_text(value, field.width - 16, (242, 244, 248))
                self.screen.blit(text, (field.left + 8, field.top + 8))
            hints = (self.socket_error, '') if self.socket_error else (
                'Port 0 chooses a free port; changes apply on next enable.',
                'A non-loopback address explicitly permits network access.')
        for index, hint in enumerate(hints):
            self.screen.blit(self._fit_text(hint, rect.width - 32,
                             (255, 183, 143) if self.socket_error else (177, 187, 201)),
                             (rect.left + 16, rect.top + (176 if gateway else 164) + index * 20))
        buttons = ((self.socket_save_rect, 'Save'), (self.socket_cancel_rect, 'Cancel'))
        if gateway:
            buttons = ((self.gateway_probe_rect, 'Probe'), *buttons)
        for index, (button, label) in enumerate(buttons, 2):
            pg.draw.rect(self.screen, (65, 78, 94), button, border_radius=4)
            if self.socket_focus == index:
                pg.draw.rect(self.screen, (102, 203, 191), button, 2, border_radius=4)
            text = self.small.render(label, True, (242, 244, 248))
            self.screen.blit(text, text.get_rect(center=button.center))
        if gateway:
            self.gateway_combo.draw_popup(self.screen, self.small)

    @property
    def phone_help_open(self):
        return self.language_help_open or self.no_sim_help_open

    def _draw_no_sim_help(self):
        paragraphs = tuple(f'{index + 1}. {step}' for index, step in enumerate(self.no_sim_steps))
        self._draw_info_dialog(f'{_NO_SIM_GUIDE_LABEL} · {self.spec.title}',
                               'Use the phone\'s own keypad.', paragraphs,
                               self.language_help_rect, self.language_close_rect)

    def _draw_language_help(self):
        """An in-window, host-only guide; it sends no guest input or setting write."""
        steps = self.language_steps or ('Language instructions are not available for this phone.',
                                        'Use the phone\'s own Settings menu to change its language.')
        paragraphs = tuple(f'{index + 1}. {step}' if self.language_steps else step
                           for index, step in enumerate(steps))
        self._draw_info_dialog('Change language · ' + self.spec.title,
                               'Choose the language on the phone.', paragraphs,
                               self.language_help_rect, self.language_close_rect)

    def _draw_about(self):
        self.info_scroll, self.info_scroll_limit = draw_about_dialog(
            self.pg, self.screen, self.font, self.small, self.about_version, self.about_devices,
            self.about_rect, self.about_close_rect, self.info_scroll, logo=self.about_logo,
            palette=self.about_palette, current_phone=self.spec.title)

    def _draw_info_dialog(self, title, subtitle, paragraphs, rect, close):
        self.info_scroll, self.info_scroll_limit = draw_info_dialog(
            self.pg, self.screen, self.font, self.small, title, subtitle, paragraphs, rect, close,
            self.info_scroll)

    def _draw_footer(self):
        draw_status_strip(self.pg, self.screen)
        draw_attribution(self.pg, self.screen, self.small, self.footer_rect)

    def _draw_rotation(self):
        if self.rotation_label_rect is None:
            return
        pg = self.pg
        if self._rotation_icons is None:
            # Draw the icon to avoid relying on a curved-arrow glyph in the SDL font.
            size, scale = 22, 4
            symbol = pg.Surface((size * scale, size * scale), pg.SRCALPHA)
            color = (242, 244, 248)
            arc = pg.Rect(4 * scale, 4 * scale, 14 * scale, 14 * scale)
            pg.draw.arc(symbol, color, arc, pi / 4, 7 * pi / 4, 2 * scale)
            pg.draw.polygon(symbol, color, [(x * scale, y * scale) for x, y in ((19, 10), (13, 8), (17, 4))])
            clockwise = pg.transform.smoothscale(symbol, (size, size))
            self._rotation_icons = {"left": pg.transform.flip(clockwise, True, False), "right": clockwise}
        for name, rect in self.rotation_buttons.items():
            pg.draw.rect(self.screen, (48, 59, 74), rect, border_radius=4)
            icon = self._rotation_icons[name]
            self.screen.blit(icon, icon.get_rect(center=rect.center))
        angle = self.small.render(f"{self.rotation}°", True, (177, 187, 201))
        self.screen.blit(angle, angle.get_rect(center=self.rotation_label_rect.center))

    def _display_geometry(self):
        return tuple((name, descriptor.size if descriptor is not None else None,
                      getattr(getattr(descriptor, 'format', None), 'is_monochrome', False))
                     for name in ('main', 'secondary')
                     for descriptor in (self.display.screen(name),))

    def _lcd_image(self, name, image, palette):
        return tint_lcd(image, palette) if name in self._monochrome_screens else image

    def _draw_status(self):
        transfer = self.file_transfer_panel
        compact_transfer = transfer is not None and transfer.progress is not None and not transfer.visible
        if compact_transfer:
            transfer.layout(self)
        for rect, text, color in (
                (self.status_rect, self.notice or self.status, (255, 183, 143) if self.notice else (177, 187, 201)),
                (self.status_detail_rect, self.status_detail, (177, 187, 201)),
                (self.help_rect, self.spec.help_text, (177, 187, 201))):
            if rect is None:
                continue
            if compact_transfer and rect.colliderect(transfer.reopen_rect):
                rect = rect.copy()
                rect.width = max(1, transfer.reopen_rect.left-rect.left-12)
            if self.small.size(text)[0] > rect.width:
                while text and self.small.size(text + '...')[0] > rect.width:
                    text = text[:-1]
                text += '...'
            self.screen.blit(self.small.render(text, True, color), rect)

    def _render_key_label(self, key, label):
        """Adapters may draw a printed symbol without changing key identity."""
        return self._keypad_font.render(label, True, (242, 244, 248))

    def _draw_key_button(self, rect, key, held):
        """Adapters may distinguish native acknowledgement from a host press."""
        color = (64, 129, 145) if held else (58, 67, 80)
        self.pg.draw.rect(self.screen, color, rect, border_radius=5)

    def present(self):
        if self.closed:
            return
        self._expire_notice()
        if self._automatic_host_status and 'main' in self.display.frames:
            self.set_status("Running original firmware")
        if self.at_interfaces is not None:
            signature = tuple((channel.id, repr(self.at_interfaces.state(channel.id)),
                               self.at_interfaces.availability(channel.id),
                               self.at_interfaces.preparation_action(channel.id),
                               getattr(self.at_interfaces,'preparation_checked',lambda channel:None)(channel.id))
                              for channel in self.at_interfaces.channels)
            if signature != self._at_signature:
                self._at_signature = signature
                if self.menu_open and self.menu_group == 'interfaces':
                    self._layout_interfaces()
                self.dirty = True
        if self._display_geometry() != self._geometry:
            self.scale = self._layout_scale()
            minimum = self.layout_size(self.scale)
            self._set_window_size(tuple(max(current, needed) for current, needed
                                        in zip(self.screen.get_size(), minimum)))
            self._layout()
        splash_index = self.splash.frame_index() if self.splash and "main" not in self.display.frames else None
        signature = (tuple((name, frame.digest) for name, frame in sorted(self.display.frames.items())), splash_index)
        animate_about = self.about_open and self.about_logo.needs_redraw()
        if signature == self.presented and not self.dirty and not animate_about:
            return
        self.presented = signature
        self.dirty = False
        pg = self.pg
        self.screen.fill((26, 31, 39))
        for name, rect in (("main", self.main_rect), ("secondary", self.secondary_rect)):
            if rect is None:
                continue
            if name == "secondary":
                self.screen.blit(self.small.render("Secondary LCD", True, (177, 187, 201)), (rect.left, rect.top - 24))
            pg.draw.rect(self.screen, (55, 62, 70), rect.inflate(6, 6))
            frame = self.display.frames.get(name)
            if frame is not None:
                palette = self._effective_palette(self._palette_preview) or self.screen_palette
                rgb = self._lcd_image(name, frame.image, palette)
                if rgb.mode != "RGB":
                    rgb = rgb.convert("RGB")
                surface = pg.image.frombytes(rgb.tobytes(), rgb.size, "RGB")
                if self.rotation:
                    surface = pg.transform.rotate(surface, -self.rotation)
                self.screen.blit(pg.transform.scale(surface, rect.size), rect)
            elif name == "main" and splash_index is not None:
                surface = self.splash.render(splash_index)
                if self.rotation:
                    surface = pg.transform.rotate(surface, -self.rotation)
                self.screen.blit(pg.transform.scale(surface, rect.size), rect)
            else:
                pg.draw.rect(self.screen, (10, 13, 18), rect)
                lines = ["Waiting for firmware LCD flush"] if rect.width >= 240 else ["Waiting for", "firmware LCD flush"]
                clip = self.screen.get_clip()
                self.screen.set_clip(rect)
                for line, text in enumerate(lines):
                    self.screen.blit(self.small.render(text, True, (180, 189, 203)),
                                     (rect.left + 8, rect.top + 12 + line * 18))
                self.screen.set_clip(clip)

        held = {b.firmware_code for b in self.keymap.pressed.values()
                if b.host_physical not in self._direction_owners}
        held.update(code for code, active in self._direction_owners.values() if active)
        if self.mouse_key:
            held.add(self.mouse_key[0])
        for rect, key, label in self.buttons:
            self._draw_key_button(rect, key, self._screen_key_code(key) in held)
            text = self._render_key_label(key, label)
            self.screen.blit(text, text.get_rect(center=rect.center))
        self._draw_footer()
        self._draw_rotation()
        self._draw_status()
        if self.file_transfer_panel is not None:
            self.file_transfer_panel.draw(self)
        self._draw_menu()
        pg.display.flip()

    def close(self):
        self._notice_deadline = None
        self._reset_gateway_probe()
        if self.closed and not self.pg.display.get_init():
            return
        self._release_all()
        self.closed = True
        if self.at_interfaces is not None:
            self.at_interfaces.close()
        self.pg.key.stop_text_input()
        self.pg.display.quit()
