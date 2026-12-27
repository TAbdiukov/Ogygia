"""OT-715 presentation/input adapter for the shared phone host window.

Printed key labels are separate from stable diagnostic names and firmware
codes. Only this adapter translates host transitions to OT matrix contacts.
"""
from dataclasses import dataclass
from collections import deque
from types import SimpleNamespace

from phoneemu.window import PhoneHackOption, PhoneWindowSpec, SharedPhoneWindow
from phoneemu.controls import numpad_digit
from phoneemu.display import PixelFormat
from .file_transfer import FILE_TYPES
from .input import KEY_LOGICAL_CODES


KEY_ROWS = ((None, "up", None), ("left", "select", "right"),
            ("back", "down", "phone"), ("1", "2", "3"), ("4", "5", "6"),
            ("7", "8", "9"), ("*", "0", "#"),
            ("personal",))
KEY_LABELS = {**{str(n): str(n) for n in range(10)}, "*": "*", "#": "#",
              "up": "Up", "down": "Down", "left": "Left", "right": "Right",
              "select": "OK", "back": "C", "phone": "📞",
              "personal": "Personal"}


def validate_scale(value):
    if value != "auto" and (type(value) is not int or not 1 <= value <= 12):
        raise ValueError("Display scale must be auto or between 1 and 12")


@dataclass(frozen=True)
class _Binding:
    host_physical: str
    phone_key: str
    firmware_code: int


class OT715HostKeyMap:
    """OT printed keys plus the shared physical phone/PC numpad policy."""
    def __init__(self, config=None):
        import pygame
        self.pg = pygame
        arrangement = (config or {}).get('numpad_arrangement', 'phone')
        self.config = config if config is not None else {}
        self._typing_keys = {getattr(pygame, f'K_{n}') for n in range(10)}
        self.logical_keys = dict(KEY_LOGICAL_CODES)
        self._keys = {getattr(pygame, f"K_{n}"): str(n) for n in range(10)}
        self._keys.update({getattr(pygame, f"K_KP{n}"): str(numpad_digit(n, arrangement)) for n in range(10)})
        self._keys.update({pygame.K_KP_MULTIPLY: "*", pygame.K_UP: "up",
                           pygame.K_DOWN: "down", pygame.K_LEFT: "left",
                           pygame.K_RIGHT: "right", pygame.K_RETURN: "select",
                           pygame.K_KP_ENTER: "select", pygame.K_ESCAPE: "back",
                           pygame.K_BACKSPACE: "back", pygame.K_F10: "phone",
                           pygame.K_KP_PERIOD: "#"})
        self._scans = {getattr(pygame, f"KSCAN_KP{n}"): str(numpad_digit(n, arrangement)) for n in range(10)}
        self._scans.update({pygame.KSCAN_KP_MULTIPLY: '*', pygame.KSCAN_KP_PERIOD: '#',
                            pygame.KSCAN_KP_ENTER: 'select'})
        self.bindings = [self._binding(key, name) for key, name in self._keys.items()]
        self.by_scancode = dict(self._scans)
        self.pressed = {}

    def _binding(self, key, name):
        return _Binding(f"Key:{key}", name, self.logical_keys[name])

    def _name(self, event):
        scan = getattr(event, 'scancode', None)
        if scan in self._scans:
            return self._scans[scan]
        key = getattr(event, "key", None)
        if self.config.get('allow_any', False) and key in self._typing_keys:
            return None  # Main typing row belongs to SDL text; numpad stays physical.
        symbol = getattr(event, "unicode", "")
        return (symbol if symbol in ("*", "#") and not self.config.get('allow_any', False)
                else self._keys.get(key))

    def is_bound(self, event):
        return self._name(event) is not None

    def transition_event(self, event):
        key = getattr(event, "key", None)
        scan = getattr(event, 'scancode', None)
        identity = ('scan', scan) if scan in self._scans else ('key', key)
        if event.type == self.pg.KEYDOWN:
            name = self._name(event)
            if name is None or identity in self.pressed or getattr(event, "repeat", False):
                return None
            binding = self.pressed[identity] = self._binding(identity, name)
            action = 1
        else:
            binding = self.pressed.pop(identity, None)
            if binding is None:
                return None
            action = 0
        return binding.firmware_code, action, binding.host_physical

    def release_all(self):
        events = [(b.firmware_code, 0, b.host_physical) for b in self.pressed.values()]
        self.pressed.clear()
        return events


class _WindowDisplay:
    """Read-only LCD view plus independent host presentation preferences."""
    pixel_format = PixelFormat(layout="packed", bpp=2, bit_order="msb")

    def __init__(self, source, scale):
        self.source = source
        self.output_dir = getattr(source, 'output_dir', None)
        self.config = dict(scale=scale, show_secondary=False, startup_logo=False)
        self.trace = getattr(source, "trace", lambda *args, **kwargs: None)

    @property
    def frames(self):
        return self.source.frames

    def screen(self, name="main"):
        if name != "main":
            return None
        frame = self.frames.get("main")
        width, height = frame.image.size if frame is not None else (100, 150)
        return SimpleNamespace(width=width, height=height, size=(width, height),
                               format=self.pixel_format)


OT715_WINDOW = PhoneWindowSpec(
    title="Alcatel OT-715", keymap_factory=OT715HostKeyMap, rows=KEY_ROWS,
    labels=KEY_LABELS, validate_scale=validate_scale, menu_names=("scale", "numpad", "allow_any"),
    toolbar_actions=("reset", "sim"), max_scale=12,
    device_id='alcatel-ot715', text_input_supported=True, rotation_controls=True,
    direction_keys=('up', 'right', 'down', 'left'),
    file_transfer_supported=True, file_transfer_types=FILE_TYPES,
    startup_optimizations=True, interface_submenus=True, default_screen_palette='ot715-blue',
    internet_supported=True,
    hack_options=(PhoneHackOption('cyberpoint', 'Enable Cyberpoint game',
                                 'enable_cyberpoint_requested', 'disable_cyberpoint_requested',
                                 requires_restart=True),),
    help_text="Arrows: move | Enter: OK | Esc: C | F10: Call | F9: SIM")


class OT715Window(SharedPhoneWindow):
    """Shared chrome; OT matrix ownership and restart actions stay local."""
    def __init__(self, display, keypad, *, scale='auto', sim=None, controls_config=None, host_settings=None):
        validate_scale(scale)
        self.keypad, self.sim = keypad, sim
        self._owners = {}
        self._action = None
        self._text_commands = deque()
        self._automatic_status = True
        self._resources_closed = False
        self._initializing = True
        import pygame
        try:
            super().__init__(_WindowDisplay(display, scale), controls_config,
                             spec=OT715_WINDOW, host_settings=host_settings)
            self.set_sim_state(bool(sim and sim.inserted), sim.operator_name if sim else "",
                               available=sim is not None)
            super().set_status("Starting phone. Original firmware may take a while.")
            self._automatic_status = True
            self.present()
        except pygame.error as error:
            pygame.display.quit()
            raise OSError(f"OT715 display initialization failed: {error}") from error
        finally:
            self._initializing = False

    @property
    def lcd_rect(self):
        return self.main_rect

    @property
    def _sim_key_down(self):
        return self.sim_key_held

    def _apply_keys(self, events):
        names = {code: key for key, code in self.keymap.logical_keys.items()}
        for code, pressed, owner in events:
            name = names[code]
            owners = self._owners.setdefault(name, set())
            was_down = bool(owners)
            if pressed:
                owners.add(owner)
            else:
                owners.discard(owner)
            if was_down != bool(owners):
                self.keypad.set_key(name, bool(owners))
            if not owners:
                self._owners.pop(name, None)

    def _render_key_label(self, key, label):
        if key != 'phone':
            return super()._render_key_label(key, label)
        # The bundled SDL font has no usable non-BMP receiver glyph. Draw the
        # printed 📞 as a monochrome host symbol, independently of OS emoji
        # fonts; supersampling matches the surrounding host text. This never
        # touches the original phone LCD or its stable "phone" matrix name.
        if not hasattr(self, '_receiver_label'):
            size, supersample = 22, 4
            symbol = self.pg.Surface((size * supersample, size * supersample), self.pg.SRCALPHA)
            points = ((3, 1), (7, 1), (10, 6), (8, 9), (10, 12), (13, 15),
                      (16, 17), (19, 15), (23, 18), (23, 22), (21, 24),
                      (17, 23), (12, 20), (7, 15), (3, 10), (1, 5), (1, 3))
            # Normalize this handset outline into a square with transparent
            # margins. Gray is explicit rather than a color-font paint choice.
            scaled = [(round(x * size * supersample / 26),
                       round(y * size * supersample / 26)) for x, y in points]
            self.pg.draw.polygon(symbol, (190, 190, 190), scaled)
            self._receiver_label = self.pg.transform.smoothscale(symbol, (size, size))
        return self._receiver_label.copy()

    def _release_contacts(self):
        for name in self._owners:
            self.keypad.set_key(name, False)
        self._owners.clear()

    def pump(self):
        if self.closed:
            return False
        self._apply_keys(super().poll())
        while self.host_commands and self._action is None:
            command = self.host_commands.popleft()
            action = command if isinstance(command, str) else command[0]
            if action == "sim_toggle" and self.sim is not None:
                self._action = "eject_sim_requested" if self.sim.inserted else "insert_sim_requested"
            elif action in ('import_nvram', 'export_nvram', 'delete_nvram'):
                self._action = action + '_requested'
                self._nvram_path = command[1]
                continue
            elif action == 'send_file':
                self._file_path = command[1]
                self._action = 'send_file_requested'
                continue
            elif action == 'cancel_file_transfer':
                self._action = 'cancel_file_transfer_requested'
                continue
            elif action == 'optimization_apply':
                self._optimization_request = command[1]
                self._action = 'optimization_apply_requested'
                continue
            elif action == 'select_state_slot':
                self.apply_state_slot_selection(command[1])
                continue
            elif action == 'internet_toggle':
                self._action = 'internet_toggle_requested'
                continue
            elif action == "reset":
                self._action = "reset_requested"
            elif action in ("attach_at_cable_requested", "detach_at_cable_requested",
                            "enable_cyberpoint_requested", "disable_cyberpoint_requested"):
                self._action = action
            elif action in ("save_state", "next_state_slot", "load_state"):
                self._action = action + "_requested"
                continue
            elif action == "text_input":
                self._text_commands.append(command[1])
                continue
            else:
                continue  # Shared presentation options have already applied.
            self.set_notice("")
            self.set_status("Rebooting phone. Saved phone data is retained.")
        if self.closed:
            self.close()
        else:
            self.present()
        return not self.closed

    def take_action(self):
        action, self._action = self._action, None
        if action is not None:
            self.restart_requested = None
        return action

    def take_text_input(self):
        result = list(self._text_commands)
        self._text_commands.clear()
        return result

    def set_option(self, path, value, *, notify=True):
        if path == 'input.allow_any' and hasattr(self, '_text_commands'):
            self.pending_key_events.extend(self._release_all())
            self._text_commands.clear()
        return super().set_option(path, value, notify=notify)

    def set_cyberpoint_enabled(self, enabled):
        self.set_hack_enabled('cyberpoint', enabled)

    def release_state_inputs(self):
        self._text_commands.clear()
        self._apply_keys(super().release_state_inputs())
        self._release_contacts()
        return []

    def rebind(self, display, keypad, *, sim=None):
        self._text_commands.clear()
        self._release_contacts()
        self.keypad, self.sim = keypad, sim
        self._action = None
        super().rebind_display(_WindowDisplay(display, self.scale_mode), {},
                               preserve_input_latches=True)
        self.set_sim_state(bool(sim and sim.inserted), sim.operator_name if sim else "",
                           available=sim is not None)
        super().set_status("Starting phone. Original firmware may take a while.")
        self._automatic_status = True
        self.present()

    def set_status(self, text):
        self._automatic_status = False
        super().set_status(text)

    def set_scale(self, scale):
        self.set_option("display.scale", scale, notify=False)

    def _set_window_size(self, size):
        try:
            super()._set_window_size(size)
        except self.pg.error as error:
            if self._initializing:
                raise  # The constructor reports initialization failure.
            self.close()
            raise OSError(f"OT715 display resize failed: {error}") from error

    def present(self):
        if self._automatic_status and self.display.frames:
            super().set_status("Running original firmware")
            self._automatic_status = False
        super().present()

    def close(self):
        if not self._resources_closed:
            self._text_commands.clear()
            self._release_contacts()
            super().close()
            self._resources_closed = True
