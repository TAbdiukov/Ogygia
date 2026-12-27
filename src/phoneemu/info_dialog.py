"""Shared host information dialogs and application attribution."""

from . import APP_NAME
from .host_font import wrap_lines
from .menu_bar import MENU_TEXT


def layout_info_dialog(pg, width, *, about=False):
    panel_width = min(700 if about else 560, max(1, width - 40))
    rect = pg.Rect((width - panel_width) // 2, 64, panel_width, 220)
    close = pg.Rect(rect.right - 96, 0, 80, 30)
    return rect, close


def fit_text(font, text, width, color):
    if font.size(text)[0] > width:
        while text and font.size(text + '…')[0] > width:
            text = text[:-1]
        text += '…'
    return font.render(text, True, color)


def draw_about_dialog(pg, screen, font, small, version, devices, rect, close, scroll, *,
                      logo, palette, current_phone=None):
    names = ', '.join(devices) or 'Device list unavailable'
    paragraphs = ['Original-firmware phone emulator.', 'Supported devices: ' + names + '.']
    if current_phone is not None:
        paragraphs.append('Current phone: ' + current_phone + '.')
    paragraphs.append('Supply your own firmware. Cellular service is outside scope.')
    return draw_info_dialog(pg, screen, font, small, f'About {APP_NAME}',
                            f'Version {version} · Apache License 2.0', paragraphs, rect, close, scroll,
                            attribution=True, logo=logo, palette=palette)


def draw_info_dialog(pg, screen, font, small, title, subtitle, paragraphs, rect, close, scroll,
                     *, attribution=False, logo=None, palette=None):
    """Shared, bounded host popup; long per-device guidance can scroll."""
    extra = 32 if attribution else 0
    height = screen.get_height() - 32
    body_height = height - 114 - extra
    text_width = max(1, rect.width - 32)
    side_space = 0
    top_space = 0
    artwork = None
    lines = []
    for paragraph in paragraphs:
        if lines and logo is None:
            lines.append('')
        lines.extend(wrap_lines(small, paragraph, text_width))
    if logo is not None:
        gap = 18
        max_art_height = min(540, body_height - min(len(lines), 5) * 19 - gap)
        if max_art_height < 160 and text_width >= 568 and body_height >= 64:
            # A short landscape window can use two columns with room for both.
            art_width, art_height = logo.fit(text_width - 400, body_height)
            artwork = pg.Rect(rect.left + 16, 0, art_width, art_height)
            side_space = art_width + 32
            text_width -= side_space
            lines = [line for paragraph in paragraphs for line in wrap_lines(small, paragraph, text_width)]
        elif max_art_height >= 64 and rect.width >= 104:
            art_width, art_height = logo.fit(rect.width - 40, max_art_height)
            artwork = pg.Rect(rect.centerx - art_width // 2, 0, art_width, art_height)
            top_space = art_height + gap
    content_height = max(len(lines) * 19 + top_space, artwork.height if artwork else 0)
    rect.height = min(114 + extra + content_height, height)
    rect.centery = screen.get_height() // 2
    close.top = rect.bottom - 44
    text_inset = top_space + (max(0, (artwork.height - len(lines) * 19) // 2) if side_space else 0)
    body = pg.Rect(rect.left + 16 + side_space, rect.top + 70 + text_inset,
                   text_width, rect.height - 114 - extra - text_inset)
    visible = max(1, body.height // 19)
    limit = max(0, len(lines) - visible)
    scroll = min(scroll, limit)
    shade = pg.Surface(screen.get_size(), pg.SRCALPHA)
    shade.fill((0, 0, 0, 150))
    screen.blit(shade, (0, 0))
    pg.draw.rect(screen, (38, 48, 61), rect, border_radius=7)
    heading = fit_text(font, title, rect.width - 32, (242, 244, 248))
    subheading = fit_text(small, subtitle, rect.width - 32, (177, 187, 201))
    screen.blit(heading, (rect.centerx - heading.get_width() // 2 if logo else rect.left + 16, rect.top + 16))
    screen.blit(subheading, (rect.centerx - subheading.get_width() // 2 if logo else rect.left + 16, rect.top + 42))
    if logo is not None:
        if artwork is not None:
            artwork.top = rect.top + 70
        logo.draw(screen, artwork, palette, pg.time.get_ticks())
    clip = screen.get_clip()
    screen.set_clip(body)
    for index, line in enumerate(lines[scroll:scroll + visible]):
        text = small.render(line, True, (238, 242, 249))
        x = body.centerx - text.get_width() // 2 if logo else body.left
        screen.blit(text, (x, body.top + index * 19))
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
    before = font.render("With ", True, MENU_TEXT)
    after = font.render(" by Tim Abdiukov", True, MENU_TEXT)
    heart_width = 16
    width = before.get_width() + heart_width + after.get_width()
    left = rect.right - width if align_right else rect.centerx - width // 2
    y = rect.centery
    screen.blit(before, (left, y - before.get_height() // 2))
    x = left + before.get_width()
    # U+1FA76 is absent from many SDL default fonts. Drawing the symbol
    # avoids a missing-glyph box while retaining its requested gray color.
    color = (166, 172, 181)
    pg.draw.circle(screen, color, (x + 4, y - 3), 4)
    pg.draw.circle(screen, color, (x + 11, y - 3), 4)
    pg.draw.polygon(screen, color, [(x, y - 2), (x + 15, y - 2), (x + 8, y + 7)])
    screen.blit(after, (x + heart_width, y - after.get_height() // 2))
    return left
