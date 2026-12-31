"""LG W5200 display defaults and host controls over shared framebuffer capture."""
from time import sleep

from phoneemu.display import Display as FramebufferDisplay, Frame, PixelFormat, ScreenDescriptor
from phoneemu.display import decode_framebuffer as _decode_framebuffer
from phoneemu.window import PhoneWindowSpec, SharedPhoneWindow


def decode_framebuffer(raw, width=128, height=128, bpp=2, *, bit_order="lsb",
                       palette=None, plane_order=None):
    """Legacy W5200 defaults; pixel decoding belongs to phoneemu.display."""
    return _decode_framebuffer(raw, width, height, bpp, bit_order=bit_order,
                               palette=palette, plane_order=plane_order)


class Display(FramebufferDisplay):
    """Adapt the existing W5200 profile and capture API to shared descriptors."""
    def __init__(self, config, output_dir, trace=None):
        self.config = dict(config)
        screens = [self._descriptor("main")]
        secondary = self._descriptor("secondary")
        if secondary is not None:
            screens.append(secondary)
        super().__init__(screens, output_dir, trace, dump_frames=self.config.get("dump_frames", True))

    def _descriptor(self, name):
        cfg = self.config
        secondary = name == "secondary"
        prefix = "secondary_" if secondary else ""
        address = cfg.get(prefix + "framebuffer", 0xFEF880 if secondary else 0xFEE880)
        if address is None and secondary:
            return None
        fmt = PixelFormat(bpp=cfg.get(prefix + "bpp", 1 if secondary else 2),
            bit_order=cfg.get(prefix + "bit_order", cfg.get("bit_order", "lsb")),
            palette=cfg.get(prefix + "palette", [255, 0] if secondary else [255, 170, 85, 0]),
            plane_order=cfg.get(prefix + "plane_order"))
        return ScreenDescriptor(name, address, cfg.get(prefix + "width", 96 if secondary else 128),
            cfg.get(prefix + "height", 64 if secondary else 128), fmt, "TENTATIVE")

    def screen(self, name="main"):
        if name not in ("main", "secondary"):
            return None
        return self._descriptor(name)

    def capture(self, memory_read, secondary=False):
        self.dump_frames = self.config.get("dump_frames", True)
        return super().capture(memory_read, "secondary" if secondary else "main")


class PygameUI(SharedPhoneWindow):
    """W5200 presentation configuration for the shared host window."""
    def __init__(self, display, controls_config=None, emulation_config=None, *, host_settings=None,
                 internet_supported=False, startup_optimizations=False):
        from .input import PhysicalKeyMap, VIRTUAL_ROWS, LABELS
        from .config import validate_scale
        from .splash import StartupSplash
        custom_rows = (controls_config or {}).get('virtual_rows')
        accessory_row = VIRTUAL_ROWS.index(["VolumeUp", "VolumeDown"])
        spec = PhoneWindowSpec("LG W5200", PhysicalKeyMap, tuple(VIRTUAL_ROWS),
                               LABELS, validate_scale, splash_factory=StartupSplash,
                               menu_names=('scale', 'numpad', 'secondary', 'allow_any'),
                               device_id='lg-w5200', text_input_supported=True,
                               internet_supported=internet_supported,
                               startup_optimizations=startup_optimizations,
                               default_screen_palette='lg-blue',
                               direction_keys=('Up', 'Right', 'Down', 'Left'),
                               keypad_split_row=None if custom_rows else accessory_row)
        super().__init__(display, controls_config, emulation_config, spec=spec, host_settings=host_settings)

    def show_trap(self, message):
        self.release_state_inputs()
        self.splash = None
        self.set_status('Phone paused after a trap. Reboot or load a save state.')
        self.set_notice(message, timeout=None)
        self.present()

    def wait_for_recovery(self):
        """Keep host controls available while the faulted guest is stopped."""
        while True:
            self.poll()
            if self.closed:
                return 'window_closed'
            while self.host_commands:
                command = self.host_commands.popleft()
                if command == 'internet_toggle':
                    return 'internet_toggle_requested'
                if not isinstance(command, tuple):
                    continue
                action = command[0]
                if action == 'select_state_slot':
                    self.apply_state_slot_selection(command[1])
                elif action == 'optimization_apply':
                    self._optimization_request = command[1]
                    return 'optimization_apply_requested'
                elif action in ('reset', 'delete_nvram', 'import_nvram', 'export_nvram',
                                'load_state', 'next_state_slot'):
                    return action + '_requested'
            self.present()
            sleep(0.02)
