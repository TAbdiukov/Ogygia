"""Shared host chrome for the firmware library and independent Player."""

from queue import Empty, SimpleQueue
from threading import Thread

from .host_font import HostFont
from .screen_palettes import SCREEN_PALETTES

BACKGROUND = '#111923'
CHROME = '#1b2734'
PANEL = '#202e3e'
INSET = '#101721'
BORDER = '#364b61'
TEXT = '#edf4f9'
MUTED = '#aebecb'
ACCENT = '#81d9ee'
ROW_HEIGHT = 31
MENU_HEIGHT = 38


class LibraryWindow:
    """One SDL window per process, with menus above persistent content."""

    def __init__(self, title, size):
        import pygame as pg

        self.pg = pg
        pg.display.init()
        pg.font.init()
        self.screen = pg.display.set_mode(size, pg.RESIZABLE)
        pg.display.set_caption(title)
        self.font = HostFont(pg, None, 21)
        self.small = HostFont(pg, None, 17)
        self.large = HostFont(pg, None, 36)
        self.menu = None
        self.menu_index = 0
        self.menu_tabs = []
        self.menu_rows = []
        self.buttons = []
        self.closed = False
        self.dirty = True
        self.palette = None
        self.status = ''
        self.messages = SimpleQueue()
        self.clock = pg.time.Clock()

    def set_status(self, message):
        self.status = str(message)
        self.dirty = True

    def invoke(self, action):
        self.menu = None
        self.dirty = True
        if action is not None:
            try:
                action()
            except Exception as error:
                self.set_status(error)

    def background(self, work, receive):
        """Return data and errors to the main thread without calling SDL there."""
        def run():
            try:
                value = work()
            except Exception as error:
                self.messages.put((receive, None, error))
            else:
                self.messages.put((receive, value, None))
        Thread(target=run, daemon=True).start()

    def paint_text(self, text, x, y, *, font=None, color=TEXT, width=None):
        font = self.font if font is None else font
        if width is not None and font.size(text)[0] > width:
            end = len(text)
            while end and font.size(text[:end] + '…')[0] > width:
                end -= 1
            text = text[:end] + '…'
        self.screen.blit(font.render(text, True, color), (x, y))

    def button(self, rect, text, action, *, primary=False):
        color = ACCENT if primary and action else PANEL
        fg = BACKGROUND if primary and action else TEXT if action else MUTED
        self.pg.draw.rect(self.screen, color, rect, border_radius=5)
        if not primary or action is None:
            self.pg.draw.rect(self.screen, BORDER, rect, 1, border_radius=5)
        x = rect.centerx - self.font.size(text)[0] // 2
        self.paint_text(text, x, rect.centery - self.font.get_height() // 2, color=fg)
        if action:
            self.buttons.append((rect, action))

    def artwork(self, preview, area):
        image = preview.display_image(self.palette).convert('RGB')
        raw = self.pg.image.frombytes(image.tobytes(), image.size, 'RGB')
        zoom = min(area.width / raw.get_width(), area.height / raw.get_height())
        width, height = (max(1, round(side * zoom)) for side in image.size)
        image_surface = self.pg.transform.scale(raw, (width, height))
        self.screen.blit(image_surface, image_surface.get_rect(center=area.center))

    def _select_palette(self, palette):
        self.palette = palette

    def screen_menu(self):
        return [('Device default', lambda: self._select_palette(None), self.palette is None),
                *((label, lambda key=key: self._select_palette(key), self.palette == key)
                  for key, (label, _) in SCREEN_PALETTES.items())]

    @staticmethod
    def item(label, action):
        return label, action, False

    def draw_menus(self):
        pg = self.pg
        available = self.menus()
        width = self.screen.get_width()
        self.menu_tabs = []
        self.menu_rows = []
        x = 12
        pg.draw.rect(self.screen, CHROME, (0, 0, width, MENU_HEIGHT))
        pg.draw.line(self.screen, BORDER, (0, MENU_HEIGHT - 1), (width, MENU_HEIGHT - 1))
        for label in available:
            rect = pg.Rect(x, 4, max(62, self.font.size(label)[0] + 22), MENU_HEIGHT - 8)
            self.menu_tabs.append((rect, label))
            if label == self.menu:
                pg.draw.rect(self.screen, PANEL, rect, border_radius=4)
            self.paint_text(label, x + 10, 11, color=ACCENT if label == self.menu else TEXT)
            x = rect.right + 3
        if self.menu is None:
            return
        x = next(rect.x for rect, label in self.menu_tabs if label == self.menu)
        rows = available[self.menu]
        menu_width = min(max(210, max(self.font.size(label)[0] for label, _, _ in rows) + 52), width)
        x = min(x, width - menu_width)
        popup = pg.Rect(x, MENU_HEIGHT, menu_width, ROW_HEIGHT * len(rows) + 8)
        pg.draw.rect(self.screen, CHROME, popup, border_radius=5)
        pg.draw.rect(self.screen, BORDER, popup, 1, border_radius=5)
        for i, (label, action, checked) in enumerate(rows):
            rect = pg.Rect(x + 4, MENU_HEIGHT + 4 + i * ROW_HEIGHT, menu_width - 8, ROW_HEIGHT)
            self.menu_rows.append((rect, action))
            if i == self.menu_index:
                pg.draw.rect(self.screen, PANEL, rect, border_radius=4)
            if checked:
                self.paint_text('✓', rect.x + 7, rect.y + 7, color=ACCENT)
            self.paint_text(label, rect.x + 26, rect.y + 7, color=TEXT if action else MUTED,
                            width=rect.width - 32)

    def draw_status(self):
        if self.status:
            width, height = self.screen.get_size()
            self.pg.draw.rect(self.screen, CHROME, (0, height - 29, width, 29))
            self.paint_text(self.status, 18, height - 22, font=self.small, color=MUTED, width=width-36)

    def dispatch(self, event):
        pg = self.pg
        if event.type in (pg.QUIT, pg.WINDOWCLOSE):
            self.closed = True
        elif event.type in (pg.VIDEORESIZE, pg.WINDOWRESIZED, pg.WINDOWEXPOSED):
            self.dirty = True
        elif event.type == pg.MOUSEBUTTONDOWN and event.button == 1:
            for rect, label in self.menu_tabs:
                if rect.collidepoint(event.pos):
                    self.menu = label if self.menu != label else None
                    self.menu_index = 0
                    self.dirty = True
                    return
            if self.menu:
                for rect, action in self.menu_rows:
                    if rect.collidepoint(event.pos):
                        self.invoke(action)
                        return
                self.invoke(None)
                return
            for rect, action in self.buttons:
                if rect.collidepoint(event.pos):
                    self.invoke(action)
                    return
        elif event.type == pg.KEYDOWN:
            if event.key in (pg.K_F10, pg.K_LALT, pg.K_RALT):
                self.menu = None if self.menu else next(iter(self.menus()))
                self.menu_index = 0
            elif self.menu:
                menus = self.menus()
                if event.key == pg.K_ESCAPE:
                    self.menu = None
                elif event.key in (pg.K_LEFT, pg.K_RIGHT):
                    names = list(menus)
                    step = 1 if event.key == pg.K_RIGHT else -1
                    self.menu = names[(names.index(self.menu) + step) % len(names)]
                    self.menu_index = 0
                elif event.key in (pg.K_UP, pg.K_DOWN):
                    step = 1 if event.key == pg.K_DOWN else -1
                    self.menu_index = (self.menu_index + step) % len(menus[self.menu])
                elif event.key in (pg.K_RETURN, pg.K_KP_ENTER):
                    self.invoke(menus[self.menu][self.menu_index][1])
            else:
                self.key(event)
            self.dirty = True
        elif event.type == pg.MOUSEWHEEL and self.menu is None:
            self.scroll(-event.y)

    def key(self, event):
        pass

    def scroll(self, amount):
        pass

    def update(self):
        while True:
            try:
                receive, value, error = self.messages.get_nowait()
            except Empty:
                break
            receive(value, error)
            self.dirty = True

    def run(self):
        try:
            while not self.closed:
                self.update()
                if self.dirty:
                    self.screen = self.pg.display.get_surface()
                    self.screen.fill(BACKGROUND)
                    self.buttons.clear()
                    self.draw()
                    self.draw_status()
                    self.draw_menus()
                    self.pg.display.flip()
                    self.dirty = False
                for event in self.pg.event.get():
                    self.dispatch(event)
                self.clock.tick(30)
        finally:
            self.close()
        return 0

    def close(self):
        self.pg.quit()
