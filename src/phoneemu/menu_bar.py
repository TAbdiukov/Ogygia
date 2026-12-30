"""Shared SDL menu geometry and styling for Ogygia's host windows."""

MENU_HEIGHT = 38
MENU_FONT_SIZE = 18
MENU_MARGIN = 12
STATUS_FONT_SIZE = 17
STATUS_INSET = 18
CHROME = '#1b2734'
PANEL = '#202e3e'
BORDER = '#364b61'
TEXT = '#edf4f9'
MUTED = '#aebecb'
ACCENT = '#81d9ee'
MENU_CHROME = '#26303d'
MENU_BORDER = '#364352'
MENU_FOCUS = '#303e4d'
MENU_TEXT = '#f2f4f8'
ACTIVE_TAB = '#447084'
DESTRUCTIVE_BUTTON_FILL = (153, 68, 68)

_LABELS = {'nvram': 'NVRAM', 'sim': 'SIM', 'interfaces': 'Interfacing', 'media player': 'Media Player'}
_OGYGIA_WIDTHS = {'file': 58, 'emulation': 116, 'nvram': 88, 'phone': 76,
                  'sim': 58, 'interfaces': 104, 'internet': 84, 'screen': 72,
                  'media player': 120, 'help': 64}


def tab_label(name):
    return _LABELS.get(name.lower(), name.capitalize())


def tab_width(font, name, *, player=False):
    if player:
        return max(62, font.size(tab_label(name))[0] + 22) + 3
    return _OGYGIA_WIDTHS[name.lower()]


def layout_tabs(pg, font, names, *, player=False, screen_width=None):
    left = MENU_MARGIN
    widths = {name: tab_width(font, name, player=player) for name in names}
    if player and screen_width is not None and left + sum(widths.values()) > screen_width:
        widths = {name: font.size(tab_label(name))[0] + 16 for name in widths}
    tabs = {}
    for name, width in widths.items():
        tabs[name] = pg.Rect(left, 4, width, 30 if player else 32)
        left += width
    return tabs


def draw_bar(pg, surface, font, tabs, active, *, title='', player=False):
    width = surface.get_width()
    pg.draw.rect(surface, CHROME if player else MENU_CHROME, (0, 0, width, MENU_HEIGHT))
    pg.draw.line(surface, BORDER if player else MENU_BORDER, (0, MENU_HEIGHT - 1), (width, MENU_HEIGHT - 1))
    for name, rect in tabs.items():
        if name == active:
            highlight = rect.inflate(-3, 0) if player else rect.inflate(-4, -4)
            pg.draw.rect(surface, ACTIVE_TAB, highlight, border_radius=4)
        text = font.render(tab_label(name), True, TEXT if player else MENU_TEXT)
        anchor = text.get_rect(midleft=(rect.left + 10, rect.centery)) if player else text.get_rect(center=rect.center)
        surface.blit(text, anchor)
    if title:
        text = font.render(title, True, MUTED)
        right = width - MENU_MARGIN
        if right - text.get_width() >= max(rect.right for rect in tabs.values()) + MENU_MARGIN:
            surface.blit(text, text.get_rect(midright=(right, MENU_HEIGHT // 2)))


def popup_capacity(screen_height, *, player=False):
    _, padding, pitch, _ = _popup_row_geometry(player)
    return max(1, (screen_height - MENU_HEIGHT - 2 * padding) // pitch)


def _popup_row_geometry(player):
    return (4, 4, 31, 31) if player else (8, 10, 43, 36)


def layout_popup(pg, screen_width, tab, actions, width, *, player=False):
    margin = 0 if player else min(MENU_MARGIN, screen_width // 4)
    inset, padding, pitch, row_height = _popup_row_geometry(player)
    width = min(width, screen_width - 2 * margin)
    popup = pg.Rect(min(tab.x, screen_width - width - margin), MENU_HEIGHT,
                    width, len(actions) * pitch + 2 * padding)
    rows = {action: pg.Rect(popup.x + inset, popup.y + padding + i * pitch,
                            width - 2 * inset, row_height)
            for i, action in enumerate(actions)}
    return popup, rows


def draw_popup(pg, surface, rect, *, player=False):
    if not player:
        pg.draw.rect(surface, '#0c1118', rect.move(3, 4), border_radius=7)
    radius = 5 if player else 7
    pg.draw.rect(surface, CHROME if player else MENU_CHROME, rect, border_radius=radius)
    pg.draw.rect(surface, BORDER if player else MENU_BORDER, rect, 1, border_radius=radius)


def status_strip_rect(surface):
    rect = surface.get_rect()
    rect.height = 29
    rect.bottom = surface.get_height()
    return rect


def draw_status_strip(pg, surface):
    rect = status_strip_rect(surface)
    pg.draw.rect(surface, CHROME, rect)
    return rect.inflate(-2 * STATUS_INSET, 0)


def draw_checkbox(pg, surface, x, centery, checked):
    box = pg.Rect(x, centery - 8, 16, 16)
    pg.draw.rect(surface, (102, 203, 191) if checked else (81, 95, 111), box,
                 0 if checked else 2, border_radius=3)
    if checked:
        pg.draw.lines(surface, (22, 44, 48), False,
                      [(box.left + 3, box.top + 8), (box.left + 7, box.top + 12),
                       (box.left + 13, box.top + 4)], 2)


def draw_row(pg, surface, font, rect, label, *, focused=False, enabled=True, player=False,
             checked=None):
    if focused:
        pg.draw.rect(surface, PANEL if player else MENU_FOCUS, rect, border_radius=4)
    inset = 26 if player else 8
    if checked is not None:
        draw_checkbox(pg, surface, rect.left + 8, rect.centery, checked)
        inset = 36
    available = rect.width - inset - 8
    if font.size(label)[0] > available:
        while label and font.size(label + '…')[0] > available:
            label = label[:-1]
        label += '…'
    color = (TEXT if player else MENU_TEXT) if enabled else MUTED
    text = font.render(label, True, color)
    surface.blit(text, text.get_rect(midleft=(rect.x + inset, rect.centery)))
