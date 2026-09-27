"""OT-715 host controls; LCD pixels and phone input remain machine-owned.

The layout is an emulator convenience, not a reproduction of the handset.
No LG input mappings or firmware services are used here.
"""


class OT715Window:
    MIN_SIZE = (380, 440)
    BACKGROUND = (26, 31, 39)
    TEXT = (237, 241, 246)
    MUTED = (177, 187, 201)
    BUTTON = (58, 67, 80)
    PRESSED = (64, 129, 145)
    KEY_ROWS = ((None, 'up', None), ('left', 'select', 'right'),
                ('back', 'down', None), ('1', '2', '3'), ('4', '5', '6'),
                ('7', '8', '9'), ('*', '0', '#'))

    def __init__(self, display, keypad, *, scale=4, sim=None):
        if type(scale) is not int or not 1 <= scale <= 12:
            raise ValueError('Display scale must be between 1 and 12')
        import pygame
        self.pg = pygame
        self.display, self.keypad, self.sim = display, keypad, sim
        self.closed = False
        self.held = {}
        self.mouse_key = None
        self._mouse_down = False
        self._sim_key_down = False
        self._action = None
        self.scale_mode = scale
        self.scale = scale
        self.status = 'Starting phone. Original firmware may take a while.'
        self._automatic_status = True
        self.notice = ''
        self._digest = self._image_size = self._surface = None
        self.dirty = True
        try:
            pygame.display.init()
            self.screen = pygame.display.set_mode(self._natural_size(scale), pygame.RESIZABLE)
            pygame.display.set_caption(self._caption())
            pygame.font.init()
            self.font = pygame.font.Font(None, 23)
            self.small = pygame.font.Font(None, 18)
            desktop = pygame.display.get_desktop_sizes()[0]
            self.desktop_bounds = tuple(max(minimum, dimension - margin) for dimension, margin, minimum
                                        in zip(desktop, (80, 100), self.MIN_SIZE))
            self._set_window_size(tuple(min(a, b) for a, b in
                                        zip(self.screen.get_size(), self.desktop_bounds)))
        except pygame.error as error:
            pygame.display.quit()
            raise OSError(f'OT715 display initialization failed: {error}') from error
        self._keys = {getattr(pygame, f'K_{n}'): str(n) for n in range(10)}
        self._keys.update({getattr(pygame, f'K_KP{n}'): str(n) for n in range(10)})
        self._keys.update({pygame.K_KP_MULTIPLY: '*', pygame.K_UP: 'up',
                           pygame.K_DOWN: 'down', pygame.K_LEFT: 'left',
                           pygame.K_RIGHT: 'right', pygame.K_RETURN: 'select',
                           pygame.K_KP_ENTER: 'select', pygame.K_ESCAPE: 'back',
                           pygame.K_BACKSPACE: 'back'})
        self._layout()
        self.present()

    def _natural_size(self, scale):
        frame = self.display.frames.get('main')
        width, height = frame.image.size if frame is not None else (100, 150)
        return max(560, width * scale + 264), max(520, height * scale + 180)

    def _set_window_size(self, size):
        target = tuple(max(minimum, int(value)) for minimum, value in zip(self.MIN_SIZE, size))
        if self.screen.get_size() != target:
            self.screen = self.pg.display.set_mode(target, self.pg.RESIZABLE)
            # Consume only resize echoes. Key releases and quit must survive a
            # zoom, host resize or phone reset.
            self.pg.event.clear([self.pg.VIDEORESIZE, self.pg.WINDOWRESIZED,
                                 self.pg.WINDOWSIZECHANGED])

    def _layout(self):
        pg = self.pg
        width, height = self.screen.get_size()
        self.toolbar = {}
        x = 16
        for action, button_width in (('reset', 58), ('sim', 116), ('minus', 30),
                                     ('plus', 30), ('auto', 58)):
            self.toolbar[action] = pg.Rect(x, 40, button_width, 30)
            x += button_width + 6
        controls_width = 204 if width >= 560 else 164
        self.controls_rect = pg.Rect(width - 16 - controls_width, 96, controls_width, height - 180)
        area = pg.Rect(16, 96, self.controls_rect.left - 40, height - 180)
        frame = self.display.frames.get('main')
        self._image_size = frame.image.size if frame is not None else (100, 150)
        native_width, native_height = self._image_size
        fitted = max(1, min(area.width // native_width, area.height // native_height))
        self.scale = fitted if self.scale_mode == 'auto' else min(self.scale_mode, fitted)
        self.lcd_rect = pg.Rect(0, 0, native_width * self.scale, native_height * self.scale)
        self.lcd_rect.center = area.center
        self.main_rect = self.lcd_rect
        self.buttons = []
        rows = self.KEY_ROWS
        gap = 5
        button_height = max(24, min(40, (self.controls_rect.height - gap * (len(rows) - 1)) // len(rows)))
        cell_width = (controls_width - 2 * gap) // 3
        y = self.controls_rect.centery - (len(rows) * button_height + (len(rows) - 1) * gap) // 2
        for row in rows:
            for column, key in enumerate(row):
                if key is not None:
                    rect = pg.Rect(self.controls_rect.x + column * (cell_width + gap), y,
                                   cell_width, button_height)
                    self.buttons.append((rect, key, key.title() if len(key) > 1 else key))
            y += button_height + gap
        self.dirty = True

    def resize(self, size):
        try:
            self._set_window_size(size)
        except self.pg.error as error:
            self.close()
            raise OSError(f'OT715 display resize failed: {error}') from error
        self._layout()

    def set_scale(self, scale):
        if scale != 'auto' and (type(scale) is not int or not 1 <= scale <= 12):
            raise ValueError('Display scale must be auto or between 1 and 12')
        self.scale_mode = scale
        if scale != 'auto':
            self.resize(tuple(min(a, b) for a, b in
                              zip(self._natural_size(scale), self.desktop_bounds)))
        else:
            self._layout()

    def _caption(self):
        if self.sim is None:
            return 'Alcatel OT-715 — original firmware'
        if self.sim.inserted:
            return f'Alcatel OT-715 — {self.sim.operator_name} SIM inserted | F9: Eject SIM and restart'
        return f'Alcatel OT-715 — F9: Insert {self.sim.operator_name} SIM and restart'

    def set_status(self, text):
        text = str(text)
        self._automatic_status = False
        if text != self.status:
            self.status, self.dirty = text, True

    def set_notice(self, message):
        self.notice, self.dirty = str(message), True

    def _request(self, action):
        if self._action is not None:
            return
        if action == 'sim':
            if self.sim is None:
                return
            self._action = 'eject_sim_requested' if self.sim.inserted else 'insert_sim_requested'
        else:
            self._action = 'reset_requested'
        self.notice = ''
        self.set_status('Restarting phone. Saved phone data will be retained.')
        self.pg.display.set_caption('Alcatel OT-715 — Restarting...')
        self.dirty = True

    def _active_keys(self):
        return set(self.held.values()) | ({self.mouse_key} if self.mouse_key else set())

    def _release_mouse(self):
        key, self.mouse_key = self.mouse_key, None
        if key is not None and key not in self.held.values():
            self.keypad.set_key(key, False)
        self.dirty = True

    def _release_keys(self, *, preserve_latches=False):
        for key in self._active_keys():
            self.keypad.set_key(key, False)
        self.held.clear()
        self.mouse_key = None
        if not preserve_latches:
            self._sim_key_down = self._mouse_down = False
        self.dirty = True

    def take_action(self):
        action, self._action = self._action, None
        return action

    def rebind(self, display, keypad, *, sim=None):
        """Release old guest keys, retaining host latches until physical release."""
        self._release_keys(preserve_latches=True)
        self.display, self.keypad, self.sim = display, keypad, sim
        self._digest = self._surface = self._action = None
        self.notice = ''
        self.set_status('Starting phone. Original firmware may take a while.')
        self._automatic_status = True
        self.pg.display.set_caption(self._caption())
        self._layout()
        self.present()

    def pump(self):
        if self.closed:
            return False
        pg = self.pg
        for event in pg.event.get():
            if event.type == pg.QUIT:
                self.close()
                break
            if event.type == pg.WINDOWFOCUSLOST:
                self._release_keys()
            elif event.type == pg.KEYDOWN:
                if event.key == pg.K_F9:
                    if not self._sim_key_down and not getattr(event, 'repeat', False):
                        self._request('sim')
                    self._sim_key_down = True
                elif event.key not in self.held and not getattr(event, 'repeat', False):
                    # A fresh non-repeat press after focus returns is usable
                    # even when the OS did not deliver the intervening key-up.
                    key = getattr(event, 'unicode', '')
                    if key not in ('*', '#'):
                        key = self._keys.get(event.key)
                    if key is not None:
                        already_down = key in self._active_keys()
                        self.held[event.key] = key
                        if not already_down:
                            self.keypad.set_key(key, True)
                        self.dirty = True
            elif event.type == pg.KEYUP:
                if event.key == pg.K_F9:
                    self._sim_key_down = False
                key = self.held.pop(event.key, None)
                if key is not None and key not in self._active_keys():
                    self.keypad.set_key(key, False)
                self.dirty = True
            elif event.type == pg.MOUSEBUTTONDOWN and event.button == 1:
                if self._mouse_down:
                    continue
                self._mouse_down = True
                action = next((name for name, rect in self.toolbar.items() if rect.collidepoint(event.pos)), None)
                if action in ('reset', 'sim'):
                    self._request(action)
                elif action == 'auto':
                    self.set_scale('auto')
                elif action in ('minus', 'plus'):
                    self.set_scale(max(1, min(12, self.scale + (1 if action == 'plus' else -1))))
                else:
                    key = next((key for rect, key, _ in self.buttons if rect.collidepoint(event.pos)), None)
                    if key is not None:
                        already_down = key in self._active_keys()
                        self.mouse_key = key
                        if not already_down:
                            self.keypad.set_key(key, True)
                self.dirty = True
            elif event.type == pg.MOUSEBUTTONUP and event.button == 1:
                self._release_mouse()
                self._mouse_down = False
            elif event.type == pg.WINDOWLEAVE:
                self._release_mouse()
                self._mouse_down = False
            elif event.type == pg.MOUSEMOTION and self.mouse_key is not None:
                rect = next(rect for rect, key, _ in self.buttons if key == self.mouse_key)
                if not rect.collidepoint(event.pos):
                    self._release_mouse()
            elif event.type in (pg.VIDEORESIZE, pg.WINDOWRESIZED, pg.WINDOWSIZECHANGED):
                size = event.size if event.type == pg.VIDEORESIZE else (event.x, event.y)
                self.resize(size)
            elif event.type == pg.WINDOWEXPOSED:
                self.dirty = True
        if self.dirty and not self.closed:
            self.present()
        return not self.closed

    def _text(self, text, rect, *, font=None, color=None, center=False):
        font = font or self.small
        text = str(text)
        if font.size(text)[0] > rect.width:
            while text and font.size(text + '...')[0] > rect.width:
                text = text[:-1]
            text += '...'
        surface = font.render(text, True, color or self.TEXT)
        destination = surface.get_rect(center=rect.center) if center else rect.topleft
        self.screen.blit(surface, destination)

    def present(self):
        if self.closed:
            return
        pg = self.pg
        frame = self.display.frames.get('main')
        if frame is not None and self._automatic_status:
            self.status = 'Running original firmware'
            self._automatic_status = False
            self.dirty = True
        digest = frame.digest if frame is not None else None
        image_size = frame.image.size if frame is not None else (100, 150)
        if image_size != self._image_size:
            self._layout()
            self._surface = None
        if digest == self._digest and not self.dirty:
            return
        if digest != self._digest or (frame is not None and self._surface is None):
            self._surface = (pg.image.frombytes(frame.image.convert('RGB').tobytes(), image_size, 'RGB')
                             if frame is not None else None)
        self._digest = digest
        self.screen.fill(self.BACKGROUND)
        width, height = self.screen.get_size()
        self._text('Alcatel OT-715', pg.Rect(16, 14, width - 150, 26), font=self.font)
        self._text(f'LCD {self.scale}x' + (' / Auto' if self.scale_mode == 'auto' else ''),
                   pg.Rect(width - 124, 19, 108, 22), color=self.MUTED)
        sim_label = 'SIM unavailable' if self.sim is None else ('Eject SIM' if self.sim.inserted else 'Insert SIM')
        labels = {'reset': 'Reset', 'sim': sim_label, 'minus': '-', 'plus': '+', 'auto': 'Auto'}
        for name, rect in self.toolbar.items():
            pg.draw.rect(self.screen, self.PRESSED if name == 'auto' and self.scale_mode == 'auto' else self.BUTTON,
                         rect, border_radius=5)
            self._text(labels[name], rect, center=True,
                       color=self.MUTED if name == 'sim' and self.sim is None else self.TEXT)
        self._text('Original phone screen', pg.Rect(16, 77, self.controls_rect.left - 28, 18), color=self.MUTED)
        self._text('Phone keys', pg.Rect(self.controls_rect.x, 77, self.controls_rect.width, 18), color=self.MUTED)
        pg.draw.rect(self.screen, (55, 62, 70), self.lcd_rect.inflate(6, 6), border_radius=2)
        if self._surface is not None:
            self.screen.blit(pg.transform.scale(self._surface, self.lcd_rect.size), self.lcd_rect)
        else:
            pg.draw.rect(self.screen, (14, 19, 25), self.lcd_rect)
            for i, line in enumerate(('Starting', 'phone...', '', 'Original', 'firmware')):
                self._text(line, pg.Rect(self.lcd_rect.x, self.lcd_rect.centery - 42 + i * 18,
                                        self.lcd_rect.width, 18), center=True, color=self.MUTED)
        held = self._active_keys()
        for rect, key, label in self.buttons:
            pg.draw.rect(self.screen, self.PRESSED if key in held else self.BUTTON, rect, border_radius=5)
            self._text(label, rect, center=True)
        # Host progress and notices stay outside the captured firmware image.
        self._text(self.notice or self.status, pg.Rect(16, height - 75, width - 32, 18),
                   color=(255, 191, 131) if self.notice else self.MUTED)
        sim_state = ('Strict mode: local SIM unavailable' if self.sim is None else
                     (f'{self.sim.operator_name} SIM inserted' if self.sim.inserted else 'No SIM inserted'))
        self._text(sim_state + ' | SIM changes restart the phone', pg.Rect(16, height - 56, width - 32, 18), color=self.MUTED)
        self._text('Arrows / Enter: navigate   Esc / Backspace: Back',
                   pg.Rect(16, height - 37, width - 32, 18), color=self.MUTED)
        self._text('F9: SIM   0-9 * #: dial   Click and hold phone keys',
                   pg.Rect(16, height - 18, width - 32, 18), color=self.MUTED)
        pg.display.flip()
        self.dirty = False

    def close(self):
        if not self.closed:
            self._release_keys()
            self.pg.display.quit()
            self.closed = True
