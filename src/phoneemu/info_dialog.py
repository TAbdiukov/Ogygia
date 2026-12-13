"""Shared host information dialogs and application attribution."""

from . import APP_NAME
from .menu_bar import MUTED


def layout_info_dialog(pg, width):
    panel_width = min(560, max(1, width - 40))
    rect = pg.Rect((width - panel_width) // 2, 64, panel_width, 220)
    close = pg.Rect(rect.right - 96, 0, 80, 30)
    return rect, close


def fit_text(font, text, width, color):
    if font.size(text)[0] > width:
        while text and font.size(text + '…')[0] > width:
            text = text[:-1]
        text += '…'
    return font.render(text, True, color)


def draw_about_dialog(pg, screen, font, small, version, devices, rect, close, scroll, *, current_phone=None):
    names = ', '.join(devices) or 'Device list unavailable'
    paragraphs = ['Original-firmware phone emulator.', 'Supported devices: ' + names + '.']
    if current_phone is not None:
        paragraphs.append('Current phone: ' + current_phone + '.')
    paragraphs.append('Supply your own firmware. Cellular service is outside scope.')
    return draw_info_dialog(pg, screen, font, small, f'About {APP_NAME}',
                            f'Version {version} · Apache License 2.0', paragraphs, rect, close, scroll,
                            attribution=True)


def draw_info_dialog(pg, screen, font, small, title, subtitle, paragraphs, rect, close, scroll,
                     *, attribution=False):
    """Shared, bounded host popup; long per-device guidance can scroll."""
    lines = []
    for paragraph in paragraphs:
        if lines:
            lines.append('')
        line = ''
        for word in paragraph.split():
            candidate = (line + ' ' + word).strip()
            if line and small.size(candidate)[0] > rect.width - 32:
                lines.append(line)
                line = word
            else:
                line = candidate
        lines.append(line)
    extra = 32 if attribution else 0
    rect.height = min(114 + len(lines) * 19 + extra, screen.get_height() - 32)
    rect.centery = screen.get_height() // 2
    close.top = rect.bottom - 44
    body = pg.Rect(rect.left + 16, rect.top + 70, rect.width - 32, rect.height - 114 - extra)
    visible = max(1, body.height // 19)
    limit = max(0, len(lines) - visible)
    scroll = min(scroll, limit)
    shade = pg.Surface(screen.get_size(), pg.SRCALPHA)
    shade.fill((0, 0, 0, 150))
    screen.blit(shade, (0, 0))
    pg.draw.rect(screen, (38, 48, 61), rect, border_radius=7)
    screen.blit(font.render(title, True, (242, 244, 248)),
                (rect.left + 16, rect.top + 16))
    screen.blit(fit_text(small, subtitle, rect.width - 32, (177, 187, 201)),
                (rect.left + 16, rect.top + 42))
    clip = screen.get_clip()
    screen.set_clip(body)
    for index, line in enumerate(lines[scroll:scroll + visible]):
        screen.blit(small.render(line, True, (238, 242, 249)),
                    (body.left, body.top + index * 19))
    screen.set_clip(clip)
    if attribution:
        draw_attribution(pg, screen, small, pg.Rect(rect.left + 16, rect.bottom - 76, rect.width - 32, 24))
    if limit:
        screen.blit(fit_text(small, 'Scroll: wheel / Up / Down', rect.width - 128, (177, 187, 201)),
                    (rect.left + 16, rect.bottom - 36))
    pg.draw.rect(screen, (65, 78, 94), close, border_radius=4)
    label = small.render('Close', True, (242, 244, 248))
    screen.blit(label, label.get_rect(center=close.center))
    return scroll, limit


def draw_attribution(pg, screen, font, rect, *, align_right=False):
    """Render the exact attribution with a gray heart independent of fonts."""
    before = font.render("With ", True, MUTED)
    after = font.render(" by Tim Abdiukov", True, MUTED)
    heart_width = 16
    width = before.get_width() + heart_width + after.get_width()
    x = rect.right - width if align_right else rect.centerx - width // 2
    y = rect.centery
    screen.blit(before, (x, y - before.get_height() // 2))
    x += before.get_width()
    # U+1FA76 is absent from many SDL default fonts. Drawing the symbol
    # avoids a missing-glyph box while retaining its requested gray color.
    color = (166, 172, 181)
    pg.draw.circle(screen, color, (x + 4, y - 3), 4)
    pg.draw.circle(screen, color, (x + 11, y - 3), 4)
    pg.draw.polygon(screen, color, [(x, y - 2), (x + 15, y - 2), (x + 8, y + 7)])
    screen.blit(after, (x + heart_width, y - after.get_height() // 2))
