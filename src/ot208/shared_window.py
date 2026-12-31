"""OT-208 native pixels and matrix contacts over the shared host window.

This adapter owns presentation and host input only. It does not draw handset
screens, publish native messages, complete peripherals or advance guest time.
The older diagnostic window remains available to historical probes.
"""
from dataclasses import dataclass
from hashlib import sha256
from time import monotonic
from types import SimpleNamespace

from phoneemu.controls import numpad_digit
from phoneemu.display import Frame
from phoneemu.host_actions import PHONE_OFF_REBOOT_STATUS
from phoneemu.keypad_icons import call_icon
from phoneemu.window import PhoneWindowSpec, SharedPhoneWindow
from . import native_audio_bridge, startup_settings
from .persistence import supports_storage
from .profile import sim_selection_available


STARTUP_QUEUE_TARGET = 800
QUEUE_PROGRESS_INTERVAL = 0.2
UNLOCKED_CONTACTS = {
    'left_soft': 18, 'up': 16, 'right_soft': 24,
    'left': 14, 'select': 15, 'right': 17,
    'send': 8, 'down': 3, 'end': 6,
    **dict(zip('1234567890', (11, 4, 25, 10, 1, 22, 9, 2, 23, 0))),
    '*': 7, '#': 21,
}
ORIGINAL_CONTACTS = {
    'left_soft': 7, 'select': 18, 'right_soft': 21,
    'left': 16, 'send': 14, 'right': 3,
    **dict(zip('1234567890', (11, 4, 25, 10, 1, 22, 9, 2, 23, 0))),
    '*': 15, 'end': 17,
}
UNLOCKED_ROWS = (
    ('left_soft', 'up', 'right_soft'), ('left', 'select', 'right'),
    ('send', 'down', 'end'), ('1', '2', '3'), ('4', '5', '6'),
    ('7', '8', '9'), ('*', '0', '#'),
)
ORIGINAL_ROWS = (
    ('left_soft', 'select', 'right_soft'), ('left', None, 'right'),
    ('send', None, 'end'), ('1', '2', '3'), ('4', '5', '6'),
    ('7', '8', '9'), ('*', '0', None),
)
LABELS = {**{str(n): str(n) for n in range(10)}, '*': '*', '#': '#',
          'left_soft': 'Left soft', 'right_soft': 'Right soft',
          'up': 'Up', 'down': 'Down', 'left': 'Left', 'right': 'Right',
          'select': 'OK', 'send': 'Send', 'end': 'End'}


def validate_scale(value):
    if value != 'auto' and (type(value) is not int or not 1 <= value <= 12):
        raise ValueError('OT208 display scale must be auto or an integer in 1..12')


@dataclass(frozen=True)
class Binding:
    host_physical: str
    phone_key: str
    firmware_code: int


class OT208HostKeyMap:
    """Keep shared host shortcuts separate from native contact identifiers."""
    def __init__(self, config=None):
        import pygame
        self.pg = pygame
        self.config = config or {}
        self.logical_keys = dict(UNLOCKED_CONTACTS if self.config.get('variant') == 'alnl1-unlocked'
                                 else ORIGINAL_CONTACTS)
        arrangement = self.config.get('numpad_arrangement', 'phone')
        numpad_digit(0, arrangement)
        self.bindings, self.by_scancode, self._keys, self.pressed = [], {}, {}, {}
        self.on_key_event = self.config.get('on_key_event')

        def add(key, scan, owner, phone):
            if phone not in self.logical_keys:
                return
            binding = Binding(owner, phone, self.logical_keys[phone])
            self.bindings.append(binding)
            self.by_scancode[getattr(pygame, 'KSCAN_' + scan)] = binding
            self._keys[getattr(pygame, 'K_' + key)] = binding

        for digit in range(10):
            add(str(digit), str(digit), f'Digit{digit}', str(digit))
            add(f'KP{digit}', f'KP{digit}', f'Numpad{digit}', str(numpad_digit(digit, arrangement)))
        for key, owner, phone in (
            ('UP', 'ArrowUp', 'up'), ('DOWN', 'ArrowDown', 'down'),
            ('LEFT', 'ArrowLeft', 'left'), ('RIGHT', 'ArrowRight', 'right'),
            ('RETURN', 'Enter', 'select'), ('KP_ENTER', 'NumpadEnter', 'select'),
            ('ESCAPE', 'Escape', 'end'), ('F5', 'F5', 'left_soft'),
            ('F6', 'F6', 'right_soft'), ('F7', 'F7', '*'), ('F8', 'F8', '#'),
            ('F10', 'F10', 'send'), ('F11', 'F11', 'end'),
            ('KP_MULTIPLY', 'NumpadMultiply', '*'), ('KP_PERIOD', 'NumpadDecimal', '#'),
        ):
            add(key, key, owner, phone)

    @staticmethod
    def _identity(event):
        scan = getattr(event, 'scancode', None)
        if type(scan) is int and scan > 0:
            return 'scan', scan
        key = getattr(event, 'key', None)
        return ('key', key) if type(key) is int else None

    def _binding(self, event):
        return self.by_scancode.get(getattr(event, 'scancode', None)) or self._keys.get(getattr(event, 'key', None))

    def is_bound(self, event):
        return self._identity(event) in self.pressed or self._binding(event) is not None

    def transition_event(self, event):
        identity = self._identity(event)
        if identity is None:
            return None
        if event.type == self.pg.KEYDOWN:
            if identity in self.pressed or getattr(event, 'repeat', False):
                return None
            binding = self._binding(event)
            if binding is None:
                return None
            self.pressed[identity] = binding
            pressed = True
        elif event.type == self.pg.KEYUP:
            binding = self.pressed.pop(identity, None)
            if binding is None:
                return None
            pressed = False
        else:
            return None
        if self.on_key_event is not None:
            self.on_key_event(scancode=getattr(event, 'scancode', None), pressed=pressed,
                              contact=binding.firmware_code)
        return binding.firmware_code, int(pressed), binding.host_physical

    def release_all(self):
        events = [(binding.firmware_code, 0, binding.host_physical) for binding in self.pressed.values()]
        self.pressed.clear()
        return events


class _WindowDisplay:
    """Read-only view of the model's already composed native LCD frame."""
    def __init__(self, machine, scale, output_dir):
        self.source = machine.display
        self.output_dir = output_dir
        self.trace = machine.trace
        self.config = dict(scale=scale, show_secondary=False, startup_logo=False)
        self.frames = {}
        self._frame = None
        self.refresh()

    def screen(self, name='main'):
        if name != 'main':
            return None
        frame = self._frame
        width, height = (frame.width, frame.height) if frame is not None else (128, 128)
        return SimpleNamespace(width=width, height=height, size=(width, height))

    def refresh(self):
        frame = self.source.last_frame
        if frame is self._frame:
            return
        if frame is None:
            self.frames.clear()
        else:
            from PIL import Image
            if type(frame.rgb) is not bytes or len(frame.rgb) != frame.width * frame.height * 3:
                raise ValueError('Invalid OT208 native RGB frame extent')
            self.frames['main'] = Frame(Image.frombytes('RGB', (frame.width, frame.height), frame.rgb),
                frame.raw, sha256(frame.rgb).hexdigest(), frame.metadata['frame'], False)
        self._frame = frame


class OT208SharedWindow(SharedPhoneWindow):
    """Shared chrome with device-owned matrix delivery and stopped-state gate."""
    def __init__(self, machine, *, scale='auto', host_settings=None, on_key_event=None, output_dir=None):
        validate_scale(scale)
        self.machine = machine
        self._owners = {}
        self._frozen_host_contacts = {}
        self._action = None
        self._input_enabled = True
        self._resources_closed = False
        self._on_key_event = on_key_event
        self._view = _WindowDisplay(machine, scale, output_dir)
        unlocked = machine.profile.variant == 'alnl1-unlocked'
        self.STATUS_DETAIL_HEIGHT = 20 if unlocked else 0
        self._queue_sequence = None
        self._next_queue_progress = 0
        spec = PhoneWindowSpec(title='Alcatel OT-208', keymap_factory=OT208HostKeyMap,
            rows=UNLOCKED_ROWS if unlocked else ORIGINAL_ROWS, labels=LABELS,
            validate_scale=validate_scale, menu_names=('scale', 'numpad'),
            startup_optimizations=startup_settings.available(machine),
            toolbar_actions=('reset', 'sim'), max_scale=12, device_id='alcatel-ot208',
            direction_keys=('up', 'right', 'down', 'left') if unlocked else (), keypad_split_row=3,
            help_text='F5/F6: softkeys | F7/F8: */# | Enter: OK | F10/F11: Send/End')
        controls = {'variant': machine.profile.variant, 'on_key_event': self._host_key_event}
        import pygame
        try:
            super().__init__(self._view, controls, spec=spec, host_settings=host_settings)
            self._sync_sim_state()
            self._configure_audio((host_settings or {}).get('audio'))
            if getattr(self.machine, 'powered_off', False) is True:
                self.set_input_enabled(False)
                self.set_status(PHONE_OFF_REBOOT_STATUS)
        except pygame.error as error:
            pygame.display.quit()
            raise OSError(f'OT208 display initialization failed: {error}') from error

    @property
    def lcd_rect(self):
        return self.main_rect

    def _render_key_label(self, key, label):
        if key in ('send', 'end'):
            size = round(26 * self._keypad_factor(self.scale))
            return call_icon(self.pg, hang_up=key == 'end', size=size).copy()
        return super()._render_key_label(key, label)

    def _configure_audio(self, config=None):
        if getattr(self.machine, 'powered_off', False) is True:
            native_audio_bridge.stop_host(self.machine)
            return
        try: native_audio_bridge.configure_host(self.machine, config)
        except (ValueError, OSError) as error:
            self.set_notice('Audio: '+str(error), timeout=None)

    def set_volume(self, value):
        native_audio_bridge.set_volume(self.machine, value)

    def set_muted(self, value):
        native_audio_bridge.set_muted(self.machine, value)

    def _host_key_event(self, **fields):
        if self._input_enabled and self._on_key_event is not None:
            self._on_key_event(**fields)

    def _apply_keys(self, events):
        if not self._input_enabled:
            return
        for contact, pressed, owner in events:
            owners = self._owners.setdefault(contact, set())
            was_down = bool(owners)
            if pressed:
                owners.add(owner)
            else:
                owners.discard(owner)
            if was_down != bool(owners):
                self.machine.set_contact(contact, bool(owners))
            if not owners:
                self._owners.pop(contact, None)

    def set_input_enabled(self, enabled):
        if type(enabled) is not bool:
            raise ValueError('OT208 input gate must be a boolean')
        if enabled:
            if not self._input_enabled:
                raise ValueError('A stopped OT208 input gate can only reopen by rebinding a phone')
            return
        if self._input_enabled:
            # Keep the sources actually delivered to this guest, not later
            # keyups/focus releases which cannot execute after its stop.
            self._frozen_host_contacts = {
                contact: frozenset(owners) for contact, owners in self._owners.items() if owners}
        self._input_enabled = False
        native_audio_bridge.stop_host(self.machine)
        self._drop_host_sources()

    @property
    def has_held_host_contacts(self):
        """Whether saving would retain a live or frozen physical host hold."""
        return bool(self._owners or self._frozen_host_contacts)

    def _drop_host_sources(self):
        """Clear presentation latches without publishing guest releases."""
        self._owners.clear()
        self._release_all()
        self.pending_key_events.clear()

    def release_state_inputs(self):
        if self._frozen_host_contacts:
            raise ValueError('Cannot save OT208 state with host contacts held when the guest stopped. '
                             'Reboot or load a state first.')
        self._apply_keys(super().release_state_inputs())
        if self._input_enabled:
            for contact in tuple(self._owners):
                self.machine.set_contact(contact, False)
        self._owners.clear()
        return []

    def _sync_sim_state(self):
        profile = self.machine.profile
        controller = getattr(self.machine, 'virtual_sim_card', None)
        operator = controller.card.operator_name if controller is not None else ''
        self.set_sim_state(profile.sim_policy == 'virtual-card', operator,
                           available=sim_selection_available(profile))

    def _activate_host_action(self, action):
        if action in ('import_nvram', 'export_nvram', 'delete_nvram') and not supports_storage(self.machine):
            self._close_menu()
            self.set_notice('NVRAM requires the unlocked OT-208 virtual storage profile.', timeout=None)
            return
        if action == 'open_firmware':
            self._close_menu()
            self.set_notice('Open ROM is not available in this session. Launch another external image from the launcher; unlocked OT-208 requires its explicit configuration.', timeout=None)
            return
        super()._activate_host_action(action)

    def pump(self):
        if self.closed:
            self.close()
            return False
        self._apply_keys(super().poll())
        while self.host_commands and self._action is None:
            command = self.host_commands.popleft()
            action = command if isinstance(command, str) else command[0]
            if action == 'reset':
                self._action = 'reset_requested'
            elif action == 'sim_toggle' and self.sim_available:
                self._action = 'sim_toggle_requested'
            elif action == 'optimization_apply' and self.spec.startup_optimizations:
                self._optimization_request = command[1]
                self._action = 'optimization_apply_requested'
            elif action == 'select_state_slot':
                self.apply_state_slot_selection(command[1])
            elif action in ('save_state', 'load_state', 'next_state_slot'):
                if self.savestates is None:
                    self.set_notice('OT-208 save states are not available yet.', timeout=None)
                else:
                    self._action = action + '_requested'
            elif action in ('import_nvram', 'export_nvram', 'delete_nvram') and supports_storage(self.machine):
                self._action = action + '_requested'
            elif action == 'text_input':
                self.set_notice('This OT-208 host service is not implemented.', timeout=None)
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

    def rebind(self, machine):
        if machine.profile.variant != self.machine.profile.variant:
            raise ValueError('OT208 rebind requires the same selected firmware variant')
        if self._input_enabled:
            self.release_state_inputs()
        else:
            self._drop_host_sources()
        audio_settings = native_audio_bridge.host_settings(self.machine)
        native_audio_bridge.close_host(self.machine)
        self.machine = machine
        self._owners.clear()
        self._frozen_host_contacts.clear()
        self._action = None
        self._input_enabled = True
        self._view = _WindowDisplay(machine, self.scale_mode, self.output_dir)
        self._queue_sequence = None
        self._next_queue_progress = 0
        self.set_status_detail('')
        controls = {'variant': machine.profile.variant, 'on_key_event': self._host_key_event}
        super().rebind_display(self._view, {'input': controls})
        self._sync_sim_state()
        self._configure_audio(audio_settings)
        if getattr(self.machine, 'powered_off', False) is True:
            self.set_input_enabled(False)
            self.set_status(PHONE_OFF_REBOOT_STATUS)

    def _show_queue_progress(self):
        evidence = getattr(self.machine, 'queue_evidence', None)
        if evidence is None:
            return
        sequence = evidence.exchanges[-1]['send_sequence'] if evidence.exchanges else 0
        progress = min(sequence, STARTUP_QUEUE_TARGET)
        if self._queue_sequence is not None and progress <= self._queue_sequence:
            return
        now = monotonic()
        if progress < STARTUP_QUEUE_TARGET and now < self._next_queue_progress:
            return
        self._queue_sequence = progress
        self._next_queue_progress = now + QUEUE_PROGRESS_INTERVAL
        self.set_status_detail(f'Startup queue progress: {progress}/{STARTUP_QUEUE_TARGET}')

    def present(self):
        if self._input_enabled and getattr(self.machine, 'powered_off', False) is not True:
            native_audio_bridge.service_host(self.machine)
            notice = native_audio_bridge.take_host_notice(self.machine)
            if notice is not None and not self.notice:
                self.set_notice('Audio: '+notice, timeout=None)
        self._view.refresh()
        self._show_queue_progress()
        super().present()

    def close(self):
        if not self._resources_closed:
            try:
                if self._input_enabled:
                    self.release_state_inputs()
                else:
                    self._drop_host_sources()
            finally:
                native_audio_bridge.close_host(self.machine)
                super().close()
                self._resources_closed = True
