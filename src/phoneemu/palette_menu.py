"""Shared Screen menu swatches."""

from .menu_bar import (ACCENT, BORDER, MENU_BORDER, MENU_HEIGHT, MENU_MARGIN, MENU_TEXT,
                       MUTED, PANEL, TEXT, draw_popup)
from .screen_palettes import BACKLIGHT_PALETTE_GROUPS, DEVICE_DEFAULT, SCREEN_PALETTES, palette_swatches


PALETTE_CHOICES = (*SCREEN_PALETTES, DEVICE_DEFAULT)


class PaletteMenu:
    def __init__(self, pg, screen_width, left):
        self.pg = pg
        self.buttons = {}
        self.headings = {}
        cell = min(60, max(32, (screen_width - 48) // 4))
        width = 4 * cell + 24
        left = max(0, min(left, screen_width - width - MENU_MARGIN))
        self.rect = pg.Rect(left, MENU_HEIGHT, width, 190)
        x, y = left + 8, self.rect.top + 40
        for label, names in BACKLIGHT_PALETTE_GROUPS.items():
            group_width = len(names) * cell
            self.headings[label] = (x + group_width // 2, y - 14)
            for index, name in enumerate(names):
                self.buttons[name] = pg.Rect(x + index * cell, y, cell, 65)
            x += group_width + 8
        self.divider = y + 67
        standalone = (name for name in PALETTE_CHOICES if name not in self.buttons)
        for index, name in enumerate(standalone):
            column = 0 if name == DEVICE_DEFAULT else index + 1
            self.buttons[name] = pg.Rect(left + 8 + column * (cell + 2), self.divider + 6, cell, 65)

    def at(self, pos):
        return next((name for name, rect in self.buttons.items() if rect.collidepoint(pos)), None)

    def move(self, active, key):
        pg = self.pg
        if key in (pg.K_UP, pg.K_DOWN):
            current = self.buttons[active]
            return min((name for name, rect in self.buttons.items() if rect.top != current.top),
                       key=lambda name: abs(self.buttons[name].centerx - current.centerx))
        offset = -1 if key == pg.K_LEFT else 1
        return PALETTE_CHOICES[(PALETTE_CHOICES.index(active) + offset) % len(PALETTE_CHOICES)]

    def draw(self, surface, title_font, label_font, *, selected, focused, default_palette=None, player=False):
        pg, panel = self.pg, self.rect
        draw_popup(pg, surface, panel, player=player)
        surface.blit(title_font.render('LCD palette', True, MUTED), (panel.left + 12, panel.top + 9))
        for label, anchor in self.headings.items():
            text = label_font.render(label, True, MUTED)
            surface.blit(text, text.get_rect(midtop=anchor))
        pg.draw.line(surface, BORDER if player else MENU_BORDER,
                     (panel.left + 12, self.divider), (panel.right - 12, self.divider))
        for name, rect in self.buttons.items():
            edge = min(44, rect.width - 4)
            tile = pg.Rect(rect.centerx - edge // 2, rect.top + 3, edge, edge)
            swatch = tile.inflate(-8, -8)
            pg.draw.rect(surface, PANEL if player else '#414e5e', tile, border_radius=8)
            if name == DEVICE_DEFAULT:
                colors = (palette_swatches(default_palette) if default_palette else
                          (*palette_swatches('lg-blue')[::3], *palette_swatches('ot715-blue')[::3]))
                labels = ('Device', 'default')
            else:
                colors = palette_swatches(name)
                labels = (SCREEN_PALETTES[name][0],)
            step = swatch.width // 4
            for i, color in enumerate(colors):
                pg.draw.rect(surface, color, (swatch.x + i * step, swatch.y, step, swatch.height),
                             border_top_left_radius=5 if i == 0 else 0,
                             border_bottom_left_radius=5 if i == 0 else 0,
                             border_top_right_radius=5 if i == 3 else 0,
                             border_bottom_right_radius=5 if i == 3 else 0)
            if name == focused or name == selected:
                outline = TEXT if name == focused else ACCENT if player else '#99afc4'
                pg.draw.rect(surface, outline, tile, 2, border_radius=8)
            top = tile.bottom + (2 if name == DEVICE_DEFAULT else 4)
            for label in labels:
                text = label_font.render(label, True, TEXT if player else MENU_TEXT)
                surface.blit(text, text.get_rect(midtop=(rect.centerx, top)))
                top += text.get_height() - 1
