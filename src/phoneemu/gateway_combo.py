"""Editable WAP gateway presets shared by the phone and dashboard editors."""

from dataclasses import dataclass
from math import pi

from .host_font import wrap_lines
from .info_dialog import fit_text
from .menu_bar import ACCENT, BORDER, MENU_FOCUS, MUTED, TEXT, draw_popup, draw_row
from .wap_compatibility import ot715_compatibility, ot715_compatibility_label
from .wap_directory import DIRECTORY_HOST, GatewayDirectory
from .wap_gateway import (DEFAULT_GATEWAY, OPEN_ID_GATEWAY, OPEN_ID_GATEWAY_DESCRIPTION,
                          OPEN_ID_GATEWAY_LABEL)


_REFRESH = 'refresh'
_REFRESH_WIDTH = 76
_HEADER_HEIGHT = 26
_HEADER_INSET = 8
_HEADER_GAP = 5
_SINGLE_LINE = 28
_LINE_PITCH = 16
_FOOTER_HEIGHT = 36


@dataclass(frozen=True)
class _GatewayChoice:
    title: str
    allow_nonloopback: bool | None
    notes: tuple[str, ...] = ()
    ot715_compatible: bool | None = None


class GatewayCombo:
    def __init__(self, pg, *, directory=None, device_id=None):
        self.pg = pg
        self.directory = directory if directory is not None else GatewayDirectory()
        self.field = None
        self.selected = None
        self.offset = 0
        self.device_id = device_id

    def set_device(self, device_id):
        if self.device_id != device_id:
            self.close()
            self.device_id = device_id

    def compatibility_note(self, gateway):
        if self.device_id == 'alcatel-ot715' and gateway.strip():
            return ot715_compatibility_label(ot715_compatibility(gateway))
        return ''

    def layout(self, field, bounds, *, font=None):
        self.field = field
        if field is None:
            self.close()
            return
        self.bounds = bounds
        self.font = font
        self.arrow = self.pg.Rect(field.right - 26, field.y, 26, field.height)
        if self.selected is not None:
            self._layout_popup()

    def _layout_popup(self):
        field, bounds = self.field, self.bounds
        public_gateways = {
            preset.address: _GatewayChoice(preset.service, True,
                                           tuple(filter(None, (preset.qualifier, preset.description))),
                                           preset.ot715_compatible)
            for preset in self.directory.entries
        }
        sections = (
            ('Loopback', {DEFAULT_GATEWAY: _GatewayChoice('Local gateway', False, (),
                                                        ot715_compatibility(DEFAULT_GATEWAY))}),
            (DIRECTORY_HOST, public_gateways),
            ('Custom', {OPEN_ID_GATEWAY: _GatewayChoice(OPEN_ID_GATEWAY_LABEL, True,
                                                       (OPEN_ID_GATEWAY_DESCRIPTION,),
                                                       ot715_compatibility(OPEN_ID_GATEWAY)),
                        '': _GatewayChoice('Enter a custom gateway…', None)}),
        )
        self.choices = {key: choice for _, section in sections for key, choice in section.items()}
        if self.device_id == 'alcatel-ot715':
            self.choices = {key: _GatewayChoice(choice.title, choice.allow_nonloopback,
                ((ot715_compatibility_label(choice.ot715_compatible),) if key else ()) + choice.notes,
                choice.ot715_compatible) for key, choice in self.choices.items()}
        width = min(455, bounds.width - 12)
        header_width = width - 15
        refresh_left = header_width - _REFRESH_WIDTH - 3
        stamp = self.directory.last_updated
        self.updated_label = f'Last updated {stamp}'
        self.updated_on_second_line = False
        if self.font is not None:
            inline_width = refresh_left - _HEADER_INSET - 2 * _HEADER_GAP - self.font.size(DIRECTORY_HOST)[0]
            self.updated_on_second_line = self.font.size(stamp)[0] > inline_width
            if not self.updated_on_second_line and self.font.size(self.updated_label)[0] > inline_width:
                self.updated_label = stamp
        self.notes = {key: tuple(line for note in choice.notes for line in
                                 (wrap_lines(self.font, note, width - 31) if self.font else (note,)))
                      for key, choice in self.choices.items()}
        row_heights = {key: _SINGLE_LINE + _LINE_PITCH * len(lines) for key, lines in self.notes.items()}
        content_height = len(sections) * _HEADER_HEIGHT + sum(row_heights.values())
        if self.updated_on_second_line:
            content_height += _LINE_PITCH
        height = min(content_height + _FOOTER_HEIGHT + 10, bounds.height - 12)
        top = field.bottom + 2 if field.bottom + height + 2 <= bounds.bottom else field.top - height - 2
        self.popup = self.pg.Rect(field.right - width, top, width, height).clamp(bounds.inflate(-12, -12))
        self.viewport = self.pg.Rect(self.popup.left + 5, self.popup.top + 5, width - 10,
                                     height - _FOOTER_HEIGHT - 10)
        self.max_offset = max(0, content_height - self.viewport.height)
        self.offset = min(self.offset, self.max_offset)
        self.headers, self.rows = {}, {}
        y = self.viewport.top - self.offset
        for title, section in sections:
            header = self.pg.Rect(self.viewport.left, y, header_width, _HEADER_HEIGHT)
            if title == DIRECTORY_HOST:
                self.rows[_REFRESH] = self.pg.Rect(header.left + refresh_left, y + 2,
                                                   _REFRESH_WIDTH, _HEADER_HEIGHT - 4)
                if self.updated_on_second_line:
                    header.height += _LINE_PITCH
            self.headers[title] = header
            y = header.bottom
            for key in section:
                self.rows[key] = self.pg.Rect(header.left, y, header.width, row_heights[key])
                y += row_heights[key]
        if self.selected not in self.rows:
            self.selected = DEFAULT_GATEWAY

    def close(self):
        self.selected = None
        self.offset = 0

    def _toggle(self):
        if self.selected is None:
            self.directory.open()
            self.selected = DEFAULT_GATEWAY
            self._layout_popup()
        else:
            self.close()

    def _choose(self, key, apply):
        if key == _REFRESH:
            self.selected = key
            self.directory.refresh()
        else:
            allow = self.choices[key].allow_nonloopback
            self.close()
            apply(key, allow)

    def poll(self):
        if not self.directory.poll():
            return False
        if self.selected is not None:
            self._layout_popup()
            self._show_selected()
        return True

    def scroll(self, amount):
        if self.selected is None:
            return False
        self.offset = max(0, min(self.offset + amount, self.max_offset))
        self._layout_popup()
        return True

    def _show_selected(self):
        row = self.rows[self.selected]
        if row.top < self.viewport.top:
            self.scroll(row.top - self.viewport.top)
        elif row.bottom > self.viewport.bottom:
            self.scroll(row.bottom - self.viewport.bottom)

    def click(self, pos, apply):
        if self.field is None:
            return False
        if self.selected is not None and self.popup.collidepoint(pos):
            if self.viewport.collidepoint(pos):
                for key, row in self.rows.items():
                    if row.collidepoint(pos):
                        self._choose(key, apply)
                        break
            return True
        if self.arrow.collidepoint(pos):
            self._toggle()
            return True
        self.close()
        return self.field.collidepoint(pos)

    def key(self, key, modifiers, apply):
        pg = self.pg
        if self.field is None:
            return False
        if key == pg.K_F4 or key == pg.K_DOWN and modifiers & pg.KMOD_ALT:
            self._toggle()
        elif self.selected is None:
            return False
        elif key == pg.K_ESCAPE:
            self.close()
        elif key in (pg.K_UP, pg.K_DOWN, pg.K_HOME, pg.K_END):
            keys = tuple(self.rows)
            if key in (pg.K_HOME, pg.K_END):
                index = 0 if key == pg.K_HOME else -1
            else:
                step = -1 if key == pg.K_UP else 1
                index = (keys.index(self.selected) + step) % len(keys)
            self.selected = keys[index]
            self._show_selected()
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
        pg = self.pg
        draw_popup(pg, screen, self.popup)
        clip = screen.get_clip()
        screen.set_clip(clip.clip(self.viewport))
        refresh = self.rows[_REFRESH]
        for title, header in self.headers.items():
            y = header.top + _HEADER_HEIGHT // 2
            text = font.render(title, True, ACCENT)
            label = text.get_rect(midleft=(header.left + _HEADER_INSET, y))
            screen.blit(text, label)
            if title == DIRECTORY_HOST:
                if self.updated_on_second_line:
                    text = fit_text(font, self.updated_label, header.width - 2 * _HEADER_INSET, MUTED)
                    screen.blit(text, text.get_rect(midleft=(label.left, header.bottom - _LINE_PITCH // 2)))
                else:
                    right = refresh.left - _HEADER_GAP
                    text = fit_text(font, self.updated_label, right - label.right - _HEADER_GAP, MUTED)
                    screen.blit(text, text.get_rect(midright=(right, y)))
        refreshing = self.directory.refreshing
        pg.draw.rect(screen, BORDER, refresh, 1, border_radius=4)
        draw_row(pg, screen, font, refresh, 'Refresh', focused=self.selected == _REFRESH, enabled=not refreshing)
        # Draw the two arrows so the control works with the bundled SDL font.
        x, y = refresh.right - 13, refresh.centery
        color = MUTED if refreshing else TEXT
        arc = pg.Rect(x - 6, y - 6, 12, 12)
        pg.draw.arc(screen, color, arc, pi / 6, 5 * pi / 6, 1)
        pg.draw.arc(screen, color, arc, 7 * pi / 6, 11 * pi / 6, 1)
        pg.draw.polygon(screen, color, ((x + 6, y), (x + 2, y - 3), (x + 6, y - 4)))
        pg.draw.polygon(screen, color, ((x - 6, y), (x - 2, y + 3), (x - 6, y + 4)))
        for key, choice in self.choices.items():
            row = self.rows[key]
            if not row.colliderect(self.viewport):
                continue
            if not key:
                draw_row(pg, screen, font, row, choice.title, focused=key == self.selected)
                continue
            if key == self.selected:
                pg.draw.rect(screen, MENU_FOCUS, row, border_radius=4)
            address = fit_text(font, key, row.width // 2, MUTED)
            headline = fit_text(font, choice.title, row.width - address.get_width() - 28, TEXT)
            y = row.top + _SINGLE_LINE // 2
            screen.blit(headline, headline.get_rect(midleft=(row.left + 8, y)))
            screen.blit(address, address.get_rect(midright=(row.right - 8, y)))
            for i, note in enumerate(self.notes[key], 1):
                warning = self.device_id == 'alcatel-ot715' and choice.ot715_compatible is False and i == 1
                text = fit_text(font, note, row.width - 16, '#ffb78f' if warning else MUTED)
                screen.blit(text, text.get_rect(midleft=(row.left + 8, y + i * _LINE_PITCH)))
        screen.set_clip(clip)
        if self.max_offset:
            height = self.viewport.height * self.viewport.height // (self.viewport.height + self.max_offset)
            top = self.viewport.top + (self.viewport.height - height) * self.offset // self.max_offset
            pg.draw.rect(screen, BORDER, (self.viewport.right - 3, top, 3, height), border_radius=2)
        x, y = self.viewport.left + 8, self.viewport.bottom + 4
        notice = self.directory.notice
        if not notice:
            return
        for i, line in enumerate(wrap_lines(font, notice, self.viewport.width - 16)[:2]):
            screen.blit(font.render(line, True, MUTED), (x, y + i * _LINE_PITCH))
