"""Editable WAP gateway presets shared by the phone and dashboard editors."""

from .info_dialog import fit_text
from .menu_bar import ACCENT, BORDER, MENU_FOCUS, MUTED, TEXT, draw_popup, draw_row
from .wap_gateway import GATEWAY_CHOICES


_CHOICES = (*GATEWAY_CHOICES, ('', None))


class GatewayCombo:
    def __init__(self, pg):
        self.pg = pg
        self.field = None
        self.selected = None

    def layout(self, field, bounds):
        self.field = field
        if field is None:
            self.close()
            return
        self.arrow = self.pg.Rect(field.right - 26, field.y, 26, field.height)
        height = len(_CHOICES) * 28 + 8
        top = field.bottom + 2 if field.bottom + height + 2 <= bounds.bottom else field.top - height - 2
        self.popup = self.pg.Rect(field.x, top, field.width, height).clamp(bounds)
        self.rows = tuple(self.pg.Rect(self.popup.x + 4, self.popup.y + 4 + i * 28,
                                      self.popup.width - 8, 28) for i in range(len(_CHOICES)))

    def close(self):
        self.selected = None

    def _choose(self, index, apply):
        self.close()
        apply(*_CHOICES[index])

    def click(self, pos, apply):
        if self.field is None:
            return False
        if self.arrow.collidepoint(pos):
            self.selected = 0 if self.selected is None else None
            return True
        if self.selected is not None:
            for index, row in enumerate(self.rows):
                if row.collidepoint(pos):
                    self._choose(index, apply)
                    return True
            self.close()
        return self.field.collidepoint(pos)

    def key(self, key, modifiers, apply):
        pg = self.pg
        if key == pg.K_F4 or key == pg.K_DOWN and modifiers & pg.KMOD_ALT:
            self.selected = 0 if self.selected is None else None
        elif self.selected is None:
            return False
        elif key == pg.K_ESCAPE:
            self.close()
        elif key in (pg.K_UP, pg.K_DOWN):
            step = -1 if key == pg.K_UP else 1
            self.selected = (self.selected + step) % len(_CHOICES)
        elif key in (pg.K_RETURN, pg.K_KP_ENTER):
            self._choose(self.selected, apply)
        else:
            self.close()
            return False
        return True

    def draw_field(self, screen, font, value, *, focused):
        pg = self.pg
        pg.draw.rect(screen, '#1a1f27', self.field, border_radius=4)
        pg.draw.rect(screen, ACCENT if focused else BORDER, self.field, 1, border_radius=4)
        pg.draw.rect(screen, MENU_FOCUS, self.arrow.inflate(-2, -2), border_radius=4)
        x, y = self.arrow.center
        pg.draw.lines(screen, TEXT, False, ((x - 4, y - 2), (x, y + 2), (x + 4, y - 2)), 1)
        text = fit_text(font, value or 'Type a hostname or IP address', self.field.width - self.arrow.width - 16,
                        TEXT if value else MUTED)
        screen.blit(text, text.get_rect(midleft=(self.field.left + 8, self.field.centery)))

    def draw_popup(self, screen, font):
        if self.field is None or self.selected is None:
            return
        draw_popup(self.pg, screen, self.popup)
        for index, (row, (value, _)) in enumerate(zip(self.rows, _CHOICES)):
            draw_row(self.pg, screen, font, row, value or 'Enter a custom gateway…', focused=index == self.selected)
