"""Minimal host window for original RGB frames and physical keypad contacts.

The unlocked bindings compose native matrix, driver-to-UI and factory-label
tables. Original-image bindings retain their historical layout. This host
shell does not draw handset UI, translate guest events or assert an interrupt.
Importing this module does not initialize pygame or open a window.
"""
from phoneemu import APP_NAME
from phoneemu.about_logo import set_window_icon
from phoneemu.window_placement import startup_work_area, client_bounds, center_initial_window


# Historical original-image layout; keep the public constant compatible.
BUTTON_ROWS = (
    (('LSK', 7), ('OK', 18), ('RSK', 21)),
    (('Left', 16), ('Send', 14), ('Right', 3)),
    (('1', 11), ('2', 4), ('3', 25)),
    (('4', 10), ('5', 1), ('6', 22)),
    (('7', 9), ('8', 2), ('9', 23)),
    (('*', 15), ('0', 0), ('End', 17)),
)

# Exact ALNL1 matrix -> driver KeyInfo -> UI code -> factory-label composition.
UNLOCKED_BUTTON_ROWS = (
    (('LSK', 18), ('Up', 16), ('RSK', 24)),
    (('Left', 14), ('OK', 15), ('Right', 17)),
    (('Send', 8), ('Down', 3), ('End', 6)),
    (('1', 11), ('2', 4), ('3', 25)),
    (('4', 10), ('5', 1), ('6', 22)),
    (('7', 9), ('8', 2), ('9', 23)),
    (('*', 7), ('0', 0), ('#', 21)),
)


class OT208Window:
    def __init__(self, scale=4, on_contact=None, on_key_event=None, *, variant='original'):
        if type(scale) is not int or not 1 <= scale <= 12:
            raise ValueError('OT208 display scale must be an integer in 1..12')
        if not callable(on_contact):
            raise ValueError('OT208 on_contact must be callable')
        if on_key_event is not None and not callable(on_key_event):
            raise ValueError('OT208 on_key_event must be callable or None')
        if variant not in ('original', 'alnl1-unlocked'):
            raise ValueError('OT208 window variant must be original or alnl1-unlocked')
        import pygame
        self.pg = pygame
        self.scale = scale
        self.requested_scale = scale
        self.on_contact = on_contact
        self.on_key_event = on_key_event
        self.variant = variant
        self.button_rows = UNLOCKED_BUTTON_ROWS if variant == 'alnl1-unlocked' else BUTTON_ROWS
        self.running = True
        self.closed = False
        self.frame_count = 0
        self.frame_bytes = None
        self.status_text = None
        self.native_size = (128, 128)
        self._frame = None
        self._owners = {}
        self._key_contacts = {}
        self._mouse_contacts = {}
        self.scancode_contacts = {
            pygame.KSCAN_RETURN: 18, pygame.KSCAN_KP_ENTER: 18,
            pygame.KSCAN_F1: 7, pygame.KSCAN_F2: 21,
            pygame.KSCAN_LEFT: 16, pygame.KSCAN_RIGHT: 3,
            pygame.KSCAN_ESCAPE: 17,
            **{getattr(pygame, f'KSCAN_{digit}'): contact
               for digit, contact in zip('1234567890', (11, 4, 25, 10, 1, 22, 9, 2, 23, 0))},
        }
        if variant == 'alnl1-unlocked':
            self.scancode_contacts.update({
                pygame.KSCAN_RETURN: 15, pygame.KSCAN_KP_ENTER: 15,
                pygame.KSCAN_F1: 18, pygame.KSCAN_F2: 24,
                pygame.KSCAN_F3: 7, pygame.KSCAN_F4: 21,
                pygame.KSCAN_UP: 16, pygame.KSCAN_DOWN: 3,
                pygame.KSCAN_LEFT: 14, pygame.KSCAN_RIGHT: 17,
                pygame.KSCAN_ESCAPE: 6,
            })
        try:
            pygame.display.init()
            pygame.font.init()
            set_window_icon(pygame)
            self.font = pygame.font.Font(None, 22)
            pygame.display.set_caption(f'{APP_NAME} - Alcatel OT-208')
            self.work_area = startup_work_area(pygame)
            self._layout()
            center_initial_window(pygame, self.work_area)
            self._draw()
        except BaseException:
            self.running = False
            self.closed = True
            pygame.display.quit()
            raise

    def _layout(self):
        pg = self.pg
        available_width, available_height = client_bounds(self.work_area)
        self.scale = self.requested_scale
        while True:
            width = max(300, self.native_size[0] * self.scale + 24)
            status_height = max(26, len(self._status_lines(width - 24)) * self.font.get_linesize() + 4)
            height = self.native_size[1] * self.scale + 52 + len(self.button_rows) * 36 + status_height
            if self.scale == 1 or (width <= available_width and height <= available_height):
                break
            self.scale -= 1
        panel_width, panel_height = (value * self.scale for value in self.native_size)
        width = max(300, panel_width + 24)
        self.panel_rect = pg.Rect((width - panel_width) // 2, 30, panel_width, panel_height)
        self.lcd_rect = self.panel_rect
        button_top = self.panel_rect.bottom + 14
        gap, button_height = 6, 30
        button_width = (width - 24 - gap * 2) // 3
        self.buttons = []
        for row_index, row in enumerate(self.button_rows):
            for column, (label, contact) in enumerate(row):
                rect = pg.Rect(12 + column * (button_width + gap),
                               button_top + row_index * (button_height + gap),
                               button_width, button_height)
                self.buttons.append((rect, contact, label))
        status_top = button_top + len(self.button_rows) * (button_height + gap)
        self.status_rect = pg.Rect(12, status_top, width - 24, status_height)
        self.screen = pg.display.set_mode((width, self.status_rect.bottom + 8))

    def _status_lines(self, width):
        status = self.status_text or ('Waiting for firmware frame' if self._frame is None else f'Firmware frame {self.frame_count}')
        lines, line = [], ''
        for word in status.split():
            candidate = f'{line} {word}' if line else word
            if line and self.font.size(candidate)[0] > width:
                lines.append(line)
                line = word
            else:
                line = candidate
        return lines + [line]

    def _draw(self):
        pg = self.pg
        self.screen.fill((29, 31, 35))
        title = self.font.render('Original firmware display', True, (224, 226, 230))
        self.screen.blit(title, (12, 8))
        self.screen.fill((0, 0, 0), self.panel_rect)
        if self._frame is not None:
            # transform.scale uses nearest-neighbor integer replication.
            self.screen.blit(pg.transform.scale(self._frame, self.panel_rect.size), self.panel_rect)
        for rect, contact, label in self.buttons:
            color = (86, 111, 139) if contact in self._owners else (55, 59, 67)
            pg.draw.rect(self.screen, color, rect, border_radius=4)
            text = self.font.render(label, True, (242, 243, 245))
            self.screen.blit(text, text.get_rect(center=rect.center))
        for index, line in enumerate(self._status_lines(self.status_rect.width)):
            self.screen.blit(self.font.render(line, True, (182, 187, 195)),
                (self.status_rect.x, self.status_rect.y + index * self.font.get_linesize()))
        pg.display.flip()

    def set_status(self, text):
        if not isinstance(text, str):
            raise ValueError('Window status must be text')
        self.status_text = text
        self._layout()
        self._draw()

    def displayRGBframe(self, imagebytes, width, height):
        if self.closed:
            raise RuntimeError('OT208 window is closed')
        if any(type(value) is not int or value <= 0 for value in (width, height)):
            raise ValueError('RGB frame dimensions must be positive integers')
        if not isinstance(imagebytes, (bytes, bytearray, memoryview)):
            raise ValueError('RGB frame must be a byte buffer')
        raw = bytes(imagebytes)
        if len(raw) != width * height * 3:
            raise ValueError('RGB frame length must be exactly width * height * 3')
        if (width, height) != self.native_size:
            self.native_size = (width, height)
            self._layout()
        self.frame_bytes = raw
        self._frame = self.pg.image.frombytes(raw, (width, height), 'RGB')
        self.frame_count += 1
        self._draw()

    def _contact(self, contact, owner, pressed):
        owners = self._owners.setdefault(contact, set())
        was_pressed = bool(owners)
        if pressed:
            owners.add(owner)
        else:
            owners.discard(owner)
        is_pressed = bool(owners)
        if not owners:
            self._owners.pop(contact, None)
        if was_pressed != is_pressed:
            self.on_contact(contact, is_pressed)

    def _release_all(self):
        held = sorted(self._owners)
        self._owners.clear()
        self._key_contacts.clear()
        self._mouse_contacts.clear()
        for contact in held:
            self.on_contact(contact, False)

    def poll(self):
        if self.closed:
            return False
        pg = self.pg
        for event in pg.event.get():
            if event.type in (pg.QUIT, pg.WINDOWCLOSE):
                self.close()
                return False
            if event.type == pg.WINDOWFOCUSLOST or (
                    event.type == pg.ACTIVEEVENT and not getattr(event, 'gain', 1)
                    and getattr(event, 'state', 0) & 6):
                self._release_all()
            elif event.type in (pg.KEYDOWN, pg.KEYUP):
                scancode = getattr(event, 'scancode', None)
                if self.on_key_event is not None:
                    self.on_key_event(scancode=scancode, pressed=event.type == pg.KEYDOWN,
                                      repeat=bool(getattr(event, 'repeat', False)))
                if event.type == pg.KEYDOWN:
                    if getattr(event, 'repeat', False) or scancode in self._key_contacts:
                        continue
                    contact = self.scancode_contacts.get(scancode)
                    if contact is not None:
                        self._key_contacts[scancode] = contact
                        self._contact(contact, ('keyboard', scancode), True)
                else:
                    contact = self._key_contacts.pop(scancode, None)
                    if contact is not None:
                        self._contact(contact, ('keyboard', scancode), False)
            elif event.type == pg.MOUSEBUTTONDOWN and event.button == 1:
                contact = next((contact for rect, contact, _ in self.buttons if rect.collidepoint(event.pos)), None)
                previous = self._mouse_contacts.pop(event.button, None)
                if previous is not None and previous != contact:
                    self._contact(previous, ('mouse', event.button), False)
                if contact is not None:
                    self._mouse_contacts[event.button] = contact
                    self._contact(contact, ('mouse', event.button), True)
            elif event.type == pg.MOUSEBUTTONUP:
                contact = self._mouse_contacts.pop(event.button, None)
                if contact is not None:
                    self._contact(contact, ('mouse', event.button), False)
        self._draw()
        return self.running

    def close(self):
        if self.closed:
            return
        self.running = False
        self.closed = True
        try:
            self._release_all()
        finally:
            self.pg.display.quit()
