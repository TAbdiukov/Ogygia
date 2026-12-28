"""Shared host chrome for the firmware library and independent Player."""

from queue import Empty, SimpleQueue
from threading import Thread

from PIL import Image

from . import host_actions
from .about_logo import AboutLogo, set_window_icon
from .host_font import HostFont
from .info_dialog import draw_about_dialog, draw_attribution, layout_info_dialog
from .menu_bar import (ACCENT, BORDER, MENU_FONT_SIZE, MUTED, PANEL, STATUS_FONT_SIZE, TEXT,
                       draw_bar, draw_popup, draw_row, draw_status_strip, layout_popup, layout_tabs,
                       popup_capacity)
from .palette_menu import PaletteMenu
from .screen_palettes import DEVICE_DEFAULT, load_palette_preference, save_palette_preference

BACKGROUND = '#111923'
INSET = '#101721'


class LibraryWindow:
    """One SDL window per process, with menus above persistent content."""

    player_menus = False
    primary_button_colors = (ACCENT, BACKGROUND)

    def __init__(self, title, size, *, palette_path=None):
        import pygame as pg

        self.pg = pg
        pg.display.init()
        pg.font.init()
        set_window_icon(pg)
        self.screen = pg.display.set_mode(size, pg.RESIZABLE)
        pg.display.set_caption(title)
        self.font = HostFont(pg, None, 21)
        self.menu_font = HostFont(pg, None, MENU_FONT_SIZE)
        self.small = HostFont(pg, None, STATUS_FONT_SIZE)
        self.palette_font = HostFont(pg, None, 16)
        self.large = HostFont(pg, None, 36)
        self.menu = None
        self.menu_index = 0
        self.menu_tabs = {}
        self.menu_rows = []
        self.buttons = []
        self.closed = False
        self.dirty = True
        self.palette_path = palette_path
        self.palette = load_palette_preference(palette_path) if palette_path is not None else None
        self.palette_preview = None
        self.palette_menu = None
        self.default_palette = None
        self.status = ''
        self.about = None
        self.about_logo = AboutLogo(pg)
        self.about_close = None
        self.about_scroll = self.about_scroll_limit = 0
        self.messages = SimpleQueue()
        self.clock = pg.time.Clock()

    def set_status(self, message):
        self.status = str(message)
        self.dirty = True

    def invoke(self, action):
        self.select_menu(None)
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

    def button(self, rect, text, action, *, primary=False, subdued=False, font=None):
        font = self.font if font is None else font
        if primary and action:
            fill, foreground = self.primary_button_colors
        else:
            fill = INSET if subdued else PANEL
            foreground = MUTED if subdued or not action else TEXT
        self.pg.draw.rect(self.screen, fill, rect, border_radius=5)
        if not primary or action is None:
            self.pg.draw.rect(self.screen, BORDER, rect, 1, border_radius=5)
        x = rect.centerx - font.size(text)[0] // 2
        self.paint_text(text, x, rect.centery - font.get_height() // 2, font=font, color=foreground)
        if action:
            self.buttons.append((rect, action))

    def artwork(self, preview, area):
        active = self.palette_preview or self.palette
        image = preview.display_image(None if active == DEVICE_DEFAULT else active).convert('RGB')
        zoom = min(area.width / image.width, area.height / image.height)
        size = tuple(max(1, round(side * zoom)) for side in image.size)
        if size != image.size:
            # Fractional fits need even stroke weights on fine logo text.
            resampling = Image.Resampling.NEAREST if zoom.is_integer() else Image.Resampling.LANCZOS
            image = image.resize(size, resampling)
        image_surface = self.pg.image.frombytes(image.tobytes(), image.size, 'RGB')
        self.screen.blit(image_surface, image_surface.get_rect(center=area.center))

    def preview_palette(self, palette):
        if self.palette_preview != palette:
            self.palette_preview = palette
            self.dirty = True

    def select_palette(self, palette):
        self.palette = palette
        self.preview_palette(None)
        self.dirty = True
        if self.palette_path is not None:
            try:
                save_palette_preference(self.palette_path, palette)
            except OSError as error:
                self.set_status(f'Cannot remember palette: {error}')

    def select_menu(self, name):
        self.menu = name
        self.menu_index = 0
        self.menu_rows = []
        self.preview_palette(None)
        self.dirty = True

    def draw_menus(self):
        menus = self.menus()
        if self.menu is not None and self.menu not in menus:
            self.select_menu(None)
        self.menu_tabs = layout_tabs(self.pg, self.menu_font, menus, player=self.player_menus,
                                     screen_width=self.screen.get_width())
        draw_bar(self.pg, self.screen, self.menu_font, self.menu_tabs, self.menu,
                 player=self.player_menus)
        self.palette_menu = PaletteMenu(self.pg, self.screen.get_width(), self.menu_tabs['Screen'].x)
        self.menu_rows = []
        if self.menu is None:
            return
        if self.menu == 'Screen':
            self.palette_menu.draw(self.screen, self.menu_font, self.palette_font,
                                   selected=self.palette or DEVICE_DEFAULT,
                                   focused=self.palette_preview,
                                   default_palette=self.default_palette, player=self.player_menus)
            return
        rows = menus[self.menu]
        width = max(210 if self.player_menus else 304,
                    max(self.menu_font.size(label)[0] for label, _ in rows) + 52)
        fit = popup_capacity(self.screen.get_height(), player=self.player_menus)
        self.menu_index = min(self.menu_index, len(rows) - 1)
        first = min(max(0, len(rows) - fit), max(0, self.menu_index - fit + 1))
        visible = range(first, min(first + fit, len(rows)))
        popup, rects = layout_popup(self.pg, self.screen.get_width(), self.menu_tabs[self.menu],
                                    visible, width, player=self.player_menus)
        draw_popup(self.pg, self.screen, popup, player=self.player_menus)
        for i in visible:
            label, action = rows[i]
            rect = rects[i]
            draw_row(self.pg, self.screen, self.menu_font, rect, label,
                     focused=i == self.menu_index, enabled=action is not None, player=self.player_menus)
            self.menu_rows.append((rect, action))

    def draw_status(self):
        rect = draw_status_strip(self.pg, self.screen)
        credit_left = draw_attribution(self.pg, self.screen, self.menu_font, rect,
                                       align_right=bool(self.status))
        if self.status and credit_left > rect.left + 18:
            self.paint_text(self.status, rect.left, rect.centery - self.small.get_height() // 2,
                            font=self.small, color=MUTED, width=credit_left - rect.left - 12)

    def help_menu(self):
        return [*((label, lambda name=name: self.show_help_link(name))
                  for name, (label, _) in host_actions.HELP_LINKS.items()),
                (host_actions.ABOUT_LABEL, self.show_about)]

    def show_help_link(self, name):
        if not host_actions.open_help_link(name):
            self.set_status('Cannot open ' + host_actions.HELP_LINKS[name][0])

    def show_about(self):
        self.about = host_actions.about_details()
        self.about_logo.reset()
        self.about_scroll = self.about_scroll_limit = 0
        self.dirty = True

    @property
    def about_palette(self):
        return self.default_palette if self.palette in (None, DEVICE_DEFAULT) else self.palette

    def draw_about(self):
        rect, self.about_close = layout_info_dialog(self.pg, self.screen.get_width(), about=True)
        version, devices = self.about
        self.about_scroll, self.about_scroll_limit = draw_about_dialog(
            self.pg, self.screen, self.font, self.small, version, devices, rect, self.about_close,
            self.about_scroll, logo=self.about_logo, palette=self.about_palette)

    def dispatch_about(self, event):
        pg = self.pg
        if event.type == pg.KEYDOWN:
            if event.key in (pg.K_ESCAPE, pg.K_RETURN, pg.K_KP_ENTER, pg.K_SPACE):
                self.about = None
            else:
                self.about_scroll += {pg.K_UP: -1, pg.K_DOWN: 1}.get(event.key, 0)
        elif event.type == pg.MOUSEWHEEL:
            self.about_scroll -= event.y
        elif event.type == pg.MOUSEBUTTONDOWN and event.button == 1:
            if self.about_close is not None and self.about_close.collidepoint(event.pos):
                self.about = None
            else:
                self.about_logo.click(event.pos, self.about_palette)
        else:
            return
        self.about_scroll = min(max(0, self.about_scroll), self.about_scroll_limit)
        self.dirty = True

    def dispatch(self, event):
        pg = self.pg
        if event.type in (pg.QUIT, pg.WINDOWCLOSE):
            self.closed = True
        elif event.type in (pg.VIDEORESIZE, pg.WINDOWRESIZED, pg.WINDOWEXPOSED):
            self.dirty = True
        elif self.about is not None:
            self.dispatch_about(event)
        elif event.type == pg.WINDOWFOCUSLOST:
            self.select_menu(None)
        elif event.type == pg.WINDOWLEAVE:
            self.preview_palette(None)
        elif event.type == pg.MOUSEMOTION and self.menu == 'Screen' and self.palette_menu is not None:
            self.preview_palette(self.palette_menu.at(event.pos))
        elif event.type == pg.MOUSEBUTTONDOWN and event.button == 1:
            for label, rect in self.menu_tabs.items():
                if rect.collidepoint(event.pos):
                    self.select_menu(label if self.menu != label else None)
                    return
            if self.menu == 'Screen' and self.palette_menu is not None:
                palette = self.palette_menu.at(event.pos)
                if palette is not None:
                    self.select_palette(palette)
                elif not self.palette_menu.rect.collidepoint(event.pos):
                    self.select_menu(None)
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
                self.select_menu(None if self.menu else next(iter(self.menus())))
            elif self.menu:
                menus = self.menus()
                if event.key == pg.K_ESCAPE or self.menu not in menus:
                    self.select_menu(None)
                elif self.menu == 'Screen' and self.palette_menu is not None:
                    active = self.palette_preview or self.palette or DEVICE_DEFAULT
                    if event.key in (pg.K_LEFT, pg.K_RIGHT, pg.K_UP, pg.K_DOWN, pg.K_TAB):
                        self.preview_palette(self.palette_menu.move(active, event.key))
                    elif event.key in (pg.K_RETURN, pg.K_KP_ENTER, pg.K_SPACE):
                        self.select_palette(active)
                elif event.key in (pg.K_LEFT, pg.K_RIGHT):
                    names = list(menus)
                    step = 1 if event.key == pg.K_RIGHT else -1
                    self.select_menu(names[(names.index(self.menu) + step) % len(names)])
                elif event.key in (pg.K_UP, pg.K_DOWN):
                    step = 1 if event.key == pg.K_DOWN else -1
                    self.menu_index = (self.menu_index + step) % len(menus[self.menu])
                elif event.key in (pg.K_RETURN, pg.K_KP_ENTER):
                    rows = menus[self.menu]
                    self.invoke(rows[min(self.menu_index, len(rows) - 1)][1])
            else:
                self.key(event)
            self.dirty = True
        elif event.type == pg.MOUSEWHEEL:
            if self.menu is None:
                self.scroll(-event.y)
            elif self.menu != 'Screen' and (rows := self.menus().get(self.menu)):
                self.menu_index = max(0, min(self.menu_index - event.y, len(rows) - 1))
                self.dirty = True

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
                if self.dirty or (self.about is not None and self.about_logo.needs_redraw()):
                    self.screen = self.pg.display.get_surface()
                    self.screen.fill(BACKGROUND)
                    self.buttons.clear()
                    self.draw()
                    self.draw_status()
                    self.draw_menus()
                    if self.about is not None:
                        self.draw_about()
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
