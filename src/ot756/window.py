"""OT-756 host presentation and physical-contact input over shared chrome.

The window displays the existing native LCD projection and changes only host
key ownership. It does not publish guest key messages, assert keypad IRQs,
advance board time or establish a successful menu/Home interaction.
"""
from hashlib import sha256
import sys
from types import SimpleNamespace

from phoneemu.display import Frame
from phoneemu.window import PhoneWindowSpec, SharedPhoneWindow

from .input import KEY_LOGICAL_CODES, OT756HostKeyMap
from .text_input import NativeTextInput
from .native_errors import NativeErrorObserver
from .startup_settings import DEFAULT_MODE, MODE_LABELS, MODES, restarts_now


def report_error(reason):
    """Keep diagnostics visible immediately, without breaking window recovery."""
    try:
        if sys.stderr is not None:
            print('[emulator] ' + reason, file=sys.stderr, flush=True)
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
    file_transfer_supported=True,
    direction_keys=('up', 'right', 'down', 'left'),
    help_text='Arrows: move | Enter: OK | Backspace: C | F10: Accept | F11: Deny',
)


class OT756Window(SharedPhoneWindow):
    """Shared host controls; the OT-756 keypad retains contact ownership."""
    EMULATION_INLINE_ROWS = (('optimizations', 158),)
    OPTIMIZATION_THUMB_SIZE = (16, 22)

    def __init__(self, machine, *, host_settings=None, scale='auto'):
        validate_scale(scale)
        self.machine = machine
        self._owners = {}
        self._action = None
        self._optimization_request = None
        self._icons = {}
        self._resources_closed = False
        self._view = _WindowDisplay(machine, scale)
        self.text_input = None
        self.native_errors = None
        self._input_cancelled_during_poll = False
        self.optimization_mode = DEFAULT_MODE
        self.optimization_draft = None
        self.optimization_confirmation = False
        self.optimization_confirm_yes = False
        self._optimization_drag_offset = None
        import pygame
        try:
            super().__init__(self._view, spec=OT756_WINDOW,
                             host_settings=host_settings)
            self.set_sim_state(machine.sim_card.inserted, machine.sim_card.operator_name)
            self.text_input = NativeTextInput(machine)
            self.text_input.set_enabled(self.allow_any)
            self.native_errors = NativeErrorObserver(machine)
        except pygame.error as error:
            pygame.display.quit()
            raise OSError(f'OT756 display initialization failed: {error}') from error

    @property
    def lcd_rect(self):
        return self.main_rect

    def _layout(self):
        super()._layout()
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

    def _activate_menu_row(self, row):
        if self.MENU_NAMES[row] == 'optimizations':
            self._apply_optimization()
        else:
            super()._activate_menu_row(row)

    def _reset_optimization_draft(self):
        self.optimization_draft = None
        self.optimization_confirmation = False
        self._optimization_drag_offset = None

    def _select_menu_group(self, group):
        if group != 'emulation':
            self._reset_optimization_draft()
        super()._select_menu_group(group)

    def _close_menu(self):
        self._reset_optimization_draft()
        super()._close_menu()

    def _menu_is_modal(self):
        return self.optimization_confirmation or super()._menu_is_modal()

    def _menu_click(self, pos):
        self._optimization_drag_offset = None
        if self.menu_group != 'emulation' or not self.menu_items['optimizations'].collidepoint(pos):
            if self.optimization_confirmation:
                return
            return super()._menu_click(pos)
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

    def _menu_drag(self, pos):
        if self._optimization_drag_offset is None:
            return
        x = pos[0] - self._optimization_drag_offset
        selected = min(range(len(MODES)), key=lambda index: abs(self.optimization_stops[index] - x))
        if selected != self.optimization_draft:
            self.optimization_draft = selected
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

    def _menu_key(self, event):
        pg = self.pg
        if event.type != pg.KEYDOWN or getattr(event, 'repeat', False):
            return
        key = getattr(event, 'key', None)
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
                and self.MENU_NAMES[self.menu_focus] == 'optimizations'):
            self._optimization_drag_offset = None
            step = -1 if key == pg.K_LEFT else 1
            self.optimization_draft = max(0, min(len(MODES) - 1, self._optimization_index + step))
        else:
            return super()._menu_key(event)
        self.dirty = True

    def _draw_emulation_inline_row(self, name, section, focused):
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
                pg.draw.rect(self.screen, (226, 237, 255), thumb, 2, border_radius=6)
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
            if not owners:
                self._owners.pop(name, None)

    def _release_all(self):
        # Shared chrome invokes this on focus loss, menus and close as well
        # as state actions. No queued host text survives those boundaries.
        if self.text_input is not None:
            self.text_input.cancel_pending()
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
        for name in tuple(self._owners):
            self.machine.board.keypad.set_host_key(name, False)
            self._owners.pop(name)
        self.machine.board.keypad.release_host_contacts()

    def _render_key_label(self, key, label):
        if key == 'alternate_phone':
            image = super()._render_key_label(key, label)
            width = min(rect.width for rect, name, _ in self.buttons if name == key) - 8
            if image.get_width() > width:
                height = max(1, image.get_height() * width // image.get_width())
                image = self.pg.transform.smoothscale(image, (width, height))
            return image
        if key not in ('camera', 'accept', 'deny'):
            return super()._render_key_label(key, label)
        if key not in self._icons:
            pg, size, factor = self.pg, 26, 4
            image = pg.Surface((size * factor, size * factor), pg.SRCALPHA)
            if key == 'camera':
                gray = (190, 190, 190)
                pg.draw.rect(image, gray, (3*factor, 7*factor, 20*factor, 15*factor),
                             width=2*factor, border_radius=2*factor)
                pg.draw.rect(image, gray, (7*factor, 4*factor, 8*factor, 4*factor),
                             border_radius=factor)
                pg.draw.circle(image, gray, (13*factor, 14*factor), 5*factor, 2*factor)
                pg.draw.circle(image, gray, (20*factor, 10*factor), factor)
            else:
                color = (83, 194, 108) if key == 'accept' else (222, 91, 91)
                points = (((3, 1), (7, 1), (10, 6), (8, 9), (10, 12),
                           (13, 15), (16, 17), (19, 15), (23, 18), (23, 22),
                           (21, 24), (17, 23), (12, 20), (7, 15), (3, 10),
                           (1, 5), (1, 3)) if key == 'accept' else
                          ((2, 15), (2, 12), (5, 9), (9, 7), (13, 6),
                           (17, 7), (21, 9), (24, 12), (24, 15), (20, 17),
                           (17, 16), (17, 13), (13, 12), (9, 13), (9, 16),
                           (6, 17)))
                pg.draw.polygon(image, color, [(x*factor, y*factor) for x, y in points])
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
            elif action in ('save_state', 'next_state_slot', 'load_state', 'reset'):
                self._action = action + '_requested'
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

    def take_optimization_request(self):
        mode, self._optimization_request = self._optimization_request, None
        return mode

    def set_optimization_mode(self, mode):
        self.optimization_mode = mode
        self.dirty = True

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
        cleanup_error = None
        actions = [self.release_state_inputs]
        if self.text_input is not None:
            actions.append(lambda: self.text_input.close(disposing=True))
        if self.native_errors is not None:
            actions.append(self.native_errors.close)
        for cleanup in actions:
            try:
                cleanup()
            except BaseException as error:
                if cleanup_error is None: cleanup_error = error
        self.machine = machine
        self.text_input = replacement
        self.native_errors = errors
        self._owners.clear()
        self._action = None
        self._view = _WindowDisplay(machine, self.scale_mode)
        super().rebind_display(self._view, {}, preserve_input_latches=True)
        self.set_sim_state(machine.sim_card.inserted, machine.sim_card.operator_name)
        if cleanup_error is not None:
            raise cleanup_error

    def present(self):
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
                    try:
                        super().close()
                    finally:
                        self._resources_closed = True
