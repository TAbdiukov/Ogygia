"""OT-756 host presentation and physical-contact input over shared chrome.

The window displays the existing native LCD projection and changes only host
key ownership. It does not publish guest key messages, assert keypad IRQs,
advance board time or establish a successful menu/Home interaction.
"""
from dataclasses import replace
from hashlib import sha256
import sys
from time import monotonic
from types import SimpleNamespace

from phoneemu import APP_NAME
from phoneemu.display import Frame
from phoneemu.host_actions import PHONE_FILE_TYPES
from phoneemu.keypad_icons import call_icon
from phoneemu.window import PhoneHackOption, PhoneWindowSpec, SharedPhoneWindow

from .file_transfer import DOCUMENT_FORMATS, DOCUMENT_IMPORT_DEFAULT
from .input import KEY_LOGICAL_CODES, OT756HostKeyMap
from .text_input import NativeTextInput
from .native_errors import NativeErrorObserver
from .key_feedback import NativeKeyFeedback
from .window_gauges import gauge_line


def report_error(reason):
    """Keep diagnostics visible immediately, without breaking window recovery."""
    try:
        if sys.stderr is not None:
            print(f'[{APP_NAME}] ' + reason, file=sys.stderr, flush=True)
    except (OSError, ValueError):
        pass  # A missing/closed console must not hide the persistent UI notice.


KEY_ROWS = (
    ('left_soft', 'up', 'right_soft'),
    ('left', 'select', 'right'),
    ('camera', 'down', 'back'),
    ('accept', None, 'deny'),
    ('1', '2', '3'), ('4', '5', '6'), ('7', '8', '9'), ('*', '0', '#'),
    # Extra logical contact: host placement, not a recovered physical button.
    ('alternate_phone',),
)
KEY_LABELS = {
    **{str(n): str(n) for n in range(10)}, '*': '*', '#': '#',
    'left_soft': 'Left soft', 'right_soft': 'Right soft',
    'up': 'Up', 'left': 'Left', 'select': 'OK', 'right': 'Right',
    'down': 'Down', 'back': 'C', 'camera': 'Camera',
    'accept': 'Accept', 'deny': 'Deny', 'alternate_phone': 'Call / End (alt)',
}
FAST_NOR_ACTIONS = {'enable_fast_nor_requested': True, 'disable_fast_nor_requested': False}
HEAP_ACTIONS = {
    'enable_java_heap_requested': ('large_java_heap', True),
    'disable_java_heap_requested': ('large_java_heap', False),
    'enable_openwave_heap_requested': ('large_openwave_heap', True),
    'disable_openwave_heap_requested': ('large_openwave_heap', False),
}
DOCUMENT_FILE_PATTERN = ' '.join('*' + suffix.lower() for suffix in DOCUMENT_FORMATS)
FILE_TYPES = (
    ('Phone files', PHONE_FILE_TYPES[0][1] + ' ' + DOCUMENT_FILE_PATTERN),
    *PHONE_FILE_TYPES[1:],
    ('HTML documents (beta)', DOCUMENT_FILE_PATTERN),
)
REGISTERED_KEY_FILL = (42, 117, 68)
REGISTERED_KEY_BORDER = (126, 238, 157)


def validate_scale(value):
    if value != 'auto' and (type(value) is not int or not 1 <= value <= 12):
        raise ValueError('Display scale must be auto or between 1 and 12')


class _WindowDisplay:
    """Launcher-local view; images and preferences never enter phone state."""
    def __init__(self, machine, scale):
        self.source = machine.board.lcd
        self.output_dir = getattr(machine, 'output', None)
        self.trace = machine.trace
        self.config = dict(scale=scale, show_secondary=False, startup_logo=False)
        self.frames = {}
        self._rgb = None
        self._number = 0
        self.refresh()

    @staticmethod
    def screen(name='main'):
        if name != 'main':
            return None
        return SimpleNamespace(width=128, height=160, size=(128, 160))

    def refresh(self):
        projection = self.source.projection()
        if not projection['available']:
            self.frames.clear()
            self._rgb = None
            return
        rgb = projection['rgb']
        if ((projection['width'], projection['height']) != (128, 160)
                or type(rgb) is not bytes or len(rgb) != 128 * 160 * 3):
            raise ValueError('Invalid OT756 native LCD projection extent')
        if rgb is self._rgb:
            return
        from PIL import Image
        image = Image.frombytes('RGB', (128, 160), rgb)
        digest = sha256(rgb).hexdigest()
        self._number += 1
        self.frames['main'] = Frame(image, rgb, digest, self._number, False)
        self._rgb = rgb


OT756_WINDOW = PhoneWindowSpec(
    title='Alcatel OT-756', keymap_factory=OT756HostKeyMap,
    rows=KEY_ROWS, labels=KEY_LABELS, validate_scale=validate_scale,
    menu_names=('scale', 'numpad', 'allow_any'), toolbar_actions=('reset', 'sim'), max_scale=12,
    device_id='alcatel-ot756', text_input_supported=True,
    pace_keyboard=True,
    interface_submenus=True,
    internet_supported=True,
    file_transfer_supported=True, file_transfer_types=FILE_TYPES,
    startup_optimizations=True,
    hack_options=(PhoneHackOption('fast_nor', 'Fast NOR',
                                 'enable_fast_nor_requested', 'disable_fast_nor_requested'),
                  PhoneHackOption('large_java_heap', 'Larger Java heap',
                                  'enable_java_heap_requested', 'disable_java_heap_requested',
                                  requires_restart=True),
                  PhoneHackOption('large_openwave_heap', 'Extra Openwave heap',
                                  'enable_openwave_heap_requested', 'disable_openwave_heap_requested',
                                  requires_restart=True)),
    direction_keys=('up', 'right', 'down', 'left'),
    help_text='Arrows: move | Enter: OK | Backspace: C | F10: Accept | F11: Deny',
)


class OT756Window(SharedPhoneWindow):
    """Shared host controls; the OT-756 keypad retains contact ownership."""

    STATUS_DETAIL_HEIGHT = 20
    GAUGE_REFRESH_SECONDS = 1.0

    def __init__(self, machine, *, host_settings=None, scale='auto', document_import=DOCUMENT_IMPORT_DEFAULT):
        validate_scale(scale)
        self.machine = machine
        self._owners = {}
        self._action = None
        self._icons = {}
        self._resources_closed = False
        self._view = _WindowDisplay(machine, scale)
        self.text_input = None
        self.native_errors = None
        self.key_feedback = None
        self._registered_keys = frozenset()
        self._input_cancelled_during_poll = False
        self._gauges_epoch = None
        self._gauges_next_sample = 0.0
        import pygame
        try:
            spec = (OT756_WINDOW if document_import else
                    replace(OT756_WINDOW, file_transfer_types=PHONE_FILE_TYPES))
            super().__init__(self._view, spec=spec, host_settings=host_settings)
            self.player_firmware = getattr(getattr(machine, 'firmware', None), 'path', None)
            self.set_sim_state(machine.sim_card.inserted, machine.sim_card.operator_name)
            self.set_hack_enabled('fast_nor', machine.profile.fast_nor)
            self.set_hack_enabled('large_java_heap', machine.profile.large_java_heap)
            self.set_hack_enabled('large_openwave_heap', machine.profile.large_openwave_heap)
            self.text_input = NativeTextInput(machine)
            self.text_input.set_enabled(self.allow_any)
            self.native_errors = NativeErrorObserver(machine)
            self.key_feedback = NativeKeyFeedback(machine)
        except pygame.error as error:
            pygame.display.quit()
            raise OSError(f'OT756 display initialization failed: {error}') from error

    def player_volume(self):
        return self.machine.flash.committed_volume()

    @property
    def lcd_rect(self):
        return self.main_rect

    def _apply_keys(self, events):
        names = {code: name for name, code in KEY_LOGICAL_CODES.items()}
        for code, pressed, owner in events:
            name = names[code]
            owners = self._owners.setdefault(name, set())
            was_down = bool(owners)
            if pressed:
                owners.add(owner)
            else:
                owners.discard(owner)
            if was_down != bool(owners):
                self.machine.board.keypad.set_host_key(name, bool(owners))
                if self.key_feedback is not None:
                    self.key_feedback.set_held(code, bool(owners))
            if not owners:
                self._owners.pop(name, None)

    def _release_all(self):
        # Shared chrome invokes this on focus loss, menus and close as well
        # as state actions. No queued host text survives those boundaries.
        if self.text_input is not None:
            self.text_input.cancel_pending()
        if self.key_feedback is not None:
            self.key_feedback.clear()
        self._input_cancelled_during_poll = True
        self._discard_host_text()
        return super()._release_all()

    def _discard_host_text(self):
        # poll() collects a whole SDL batch before pump() handles commands.
        # Focus/menu/close and physical presses must also invalidate text
        # collected earlier in that same batch, retaining unrelated commands.
        commands = getattr(self, 'host_commands', None)
        if commands is not None:
            kept = [c for c in commands if not isinstance(c, tuple) or c[0] != 'text_input']
            commands.clear()
            commands.extend(kept)

    def set_volume(self, value):
        from .sound import set_volume
        set_volume(self.machine, value)

    def set_muted(self, value):
        from .sound import set_muted
        set_muted(self.machine, value)

    def set_option(self, path, value, *, notify=True):
        if path == 'input.allow_any' and self.text_input is not None:
            self.pending_key_events.extend(self._release_all())
        result = super().set_option(path, value, notify=notify)
        if path == 'input.allow_any' and self.text_input is not None:
            self.text_input.set_enabled(self.allow_any)
        return result

    def after_run(self, result):
        result = self.text_input.after_run(result)
        interfaces = getattr(self,'at_interfaces',None)
        if interfaces is not None:
            result = interfaces.after_run(result)
        if getattr(self.machine.board, 'sound', None) is not None:
            from .sound import take_host_error
            audio_error = take_host_error(self.machine)
            if audio_error is not None:
                self.set_notice('Audio: ' + audio_error, timeout=None)
        error = self.native_errors.take() if self.native_errors is not None else None
        if error is not None:
            reason = f"Firmware error {error['event']:#x}:{error['code']:#06x}"
            report_error(reason)
            self.set_status('Native firmware reported an error')
            self.set_notice(reason, timeout=None)
        return result

    def _release_contacts(self):
        if self.key_feedback is not None:
            self.key_feedback.clear()
        for name in tuple(self._owners):
            self.machine.board.keypad.set_host_key(name, False)
            self._owners.pop(name)
        self.machine.board.keypad.release_host_contacts()

    def _draw_key_button(self, rect, key, held):
        if not held or self._screen_key_code(key) not in self._registered_keys:
            return super()._draw_key_button(rect, key, held)
        pg = self.pg
        pg.draw.rect(self.screen, REGISTERED_KEY_FILL, rect, border_radius=5)
        pg.draw.rect(self.screen, REGISTERED_KEY_BORDER, rect, 2, border_radius=5)
        x, y = rect.right-12, rect.top+5
        pg.draw.lines(self.screen, REGISTERED_KEY_BORDER, False,
                      ((x-3, y+2), (x, y+5), (x+5, y-1)), 2)

    def _render_key_label(self, key, label):
        if key == 'alternate_phone':
            image = super()._render_key_label(key, label)
            width = min(rect.width for rect, name, _ in self.buttons if name == key) - 8
            if image.get_width() > width:
                height = max(1, image.get_height() * width // image.get_width())
                image = self.pg.transform.smoothscale(image, (width, height))
            return image
        if key in ('accept', 'deny'):
            return call_icon(self.pg, hang_up=key == 'deny').copy()
        if key != 'camera':
            return super()._render_key_label(key, label)
        if key not in self._icons:
            pg, size, factor = self.pg, 26, 4
            image = pg.Surface((size * factor, size * factor), pg.SRCALPHA)
            gray = (190, 190, 190)
            pg.draw.rect(image, gray, (3*factor, 7*factor, 20*factor, 15*factor),
                         width=2*factor, border_radius=2*factor)
            pg.draw.rect(image, gray, (7*factor, 4*factor, 8*factor, 4*factor),
                         border_radius=factor)
            pg.draw.circle(image, gray, (13*factor, 14*factor), 5*factor, 2*factor)
            pg.draw.circle(image, gray, (20*factor, 10*factor), factor)
            self._icons[key] = pg.transform.smoothscale(image, (size, size))
        return self._icons[key].copy()

    def pump(self):
        if self.closed:
            self.close()
            return False
        self._input_cancelled_during_poll = False
        events = super().poll()
        if any(pressed for _, pressed, _ in events):
            self.text_input.cancel_pending()
        if self._input_cancelled_during_poll or any(pressed for _, pressed, _ in events):
            self._discard_host_text()
        self._apply_keys(events)
        while self.host_commands and self._action is None:
            command = self.host_commands.popleft()
            action = command if isinstance(command, str) else command[0]
            if action == 'sim_toggle':
                self._action = ('eject_sim_requested' if self.machine.sim_card.inserted
                                else 'insert_sim_requested')
            elif action == 'internet_toggle':
                self._action = 'internet_toggle_requested'
            elif action == 'text_input':
                outcome = self.text_input.queue_text(command[1])
                if outcome['rejected']:
                    self.set_notice(outcome['rejected'][0]['reason'])
            elif action in ('import_nvram', 'export_nvram', 'delete_nvram'):
                self._action = action + '_requested'
                self._nvram_path = command[1]
            elif action == 'send_file':
                self._action = 'send_file_requested'
                self._file_path = command[1]
            elif action == 'cancel_file_transfer':
                self._action = 'cancel_file_transfer_requested'
            elif action == 'select_state_slot':
                self.apply_state_slot_selection(command[1])
            elif action in ('save_state', 'next_state_slot', 'load_state', 'reset'):
                self._action = action + '_requested'
            elif action in FAST_NOR_ACTIONS or action in HEAP_ACTIONS:
                self._action = action
            elif action == 'optimization_apply':
                self._optimization_request = command[1]
                self._action = 'optimization_apply_requested'
            # Presentation tuples have already applied in SharedPhoneWindow.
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

    def _hack_requires_restart(self, option):
        return option.requires_restart and self.machine.heap_requires_restart(option.name)

    def release_state_inputs(self):
        if self.text_input is not None:
            self.text_input.cancel_pending()
        self._apply_keys(super().release_state_inputs())
        self._release_contacts()
        return []

    def rebind(self, machine):
        # The caller already adopted a validated replacement. Cleanup failure
        # must not leave input/display attached to the retired source phone.
        replacement = NativeTextInput(machine)
        replacement.set_enabled(self.allow_any)
        errors = NativeErrorObserver(machine)
        feedback = NativeKeyFeedback(machine)
        cleanup_error = None
        actions = [self.release_state_inputs]
        if self.text_input is not None:
            actions.append(lambda: self.text_input.close(disposing=True))
        if self.native_errors is not None:
            actions.append(self.native_errors.close)
        if self.key_feedback is not None:
            actions.append(self.key_feedback.close)
        for cleanup in actions:
            try:
                cleanup()
            except BaseException as error:
                if cleanup_error is None: cleanup_error = error
        self.machine = machine
        self._gauges_epoch = None
        self._gauges_next_sample = 0.0
        self.text_input = replacement
        self.native_errors = errors
        self.key_feedback = feedback
        self._registered_keys = frozenset()
        self._owners.clear()
        self._action = None
        self._view = _WindowDisplay(machine, self.scale_mode)
        super().rebind_display(self._view, {}, preserve_input_latches=True)
        self.set_sim_state(machine.sim_card.inserted, machine.sim_card.operator_name)
        self.set_hack_enabled('fast_nor', machine.profile.fast_nor)
        self.set_hack_enabled('large_java_heap', machine.profile.large_java_heap)
        self.set_hack_enabled('large_openwave_heap', machine.profile.large_openwave_heap)
        if cleanup_error is not None:
            raise cleanup_error

    def present(self):
        registered = frozenset(self.key_feedback.registered) if self.key_feedback is not None else frozenset()
        if registered != self._registered_keys:
            self._registered_keys = registered
            self.dirty = True
        epoch = getattr(self.machine, 'quanta', None)
        if epoch != self._gauges_epoch:
            now = monotonic()
            if now >= self._gauges_next_sample:
                self.set_status_detail(gauge_line(self.machine, epoch))
                self._gauges_epoch = epoch
                self._gauges_next_sample = now + self.GAUGE_REFRESH_SECONDS
        self._view.refresh()
        super().present()

    def close(self):
        if not self._resources_closed:
            try:
                self.release_state_inputs()
                if self.text_input is not None:
                    self.text_input.close(disposing=True)
            finally:
                try:
                    if self.native_errors is not None:
                        self.native_errors.close()
                finally:
                    if self.key_feedback is not None:
                        self.key_feedback.close()
                    try:
                        super().close()
                    finally:
                        self._resources_closed = True
