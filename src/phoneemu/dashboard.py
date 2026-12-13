"""Browse local firmware and launch a selected phone."""

from collections import Counter
from dataclasses import dataclass
from pathlib import Path
import os
from threading import Event

from . import APP_NAME
from .artifacts import user_data_root
from .device_definition import get_device_definition, load_device_entrypoint, select_firmware_device
from .firmware_preview import FirmwarePreview, read_device_preview
from .host_actions import (HELP_LINKS, MEDIA_PLAYER_LABEL, about_details, choose_firmware,
                           choose_firmware_directory, launch_firmware, launch_player, open_help_link)
from .library_window import ACCENT, BORDER, INSET, MUTED, PANEL, LibraryWindow
from .player_media import player_devices

LIBRARY_DIRECTORY = 'firmware'
IMAGE_SUFFIXES = {'.bif', '.bin', '.dat', '.rom', '.7z', '.img'}


@dataclass(frozen=True)
class FirmwareCard:
    path: Path
    device_id: str
    model: str
    preview: FirmwarePreview | None
    variant: str | None = None

    @property
    def label(self):
        return f'{self.model} · {self.variant}' if self.variant else self.model


def firmware_sources(directory):
    """Enumerate supported containers and OT-208 scatter folders one level deep."""
    for path in sorted(directory.iterdir(), key=lambda path: (path.name.casefold(), path.name)):
        if path.is_dir():
            if (path / 'scat.sca').is_file():
                yield path
            continue
        if (path.is_file() and path.stat().st_size <= 32 * 1024 * 1024
                and (path.suffix.lower() in IMAGE_SUFFIXES or path.name == 'ROM')):
            yield path


def inspect_card(path, *, only_device=None):
    if only_device is None:
        device_id, detected = select_firmware_device(path)
    else:
        detected = load_device_entrypoint(only_device, 'detector')(path)
        if not detected:
            return None
        device_id = only_device
    if not detected and device_id == 'lg-w5200':
        if not path.is_file():
            return None
        with path.open('rb') as stream:
            header = stream.read(8)
        start = int.from_bytes(header[:4], 'little')
        end = int.from_bytes(header[4:], 'little')
        if start != 0x01000000 or end - start != path.stat().st_size - 8:
            # The launcher accepts explicitly configured raw LG images. The
            # library cannot classify arbitrary raw files as an LG firmware.
            return None
    definition = get_device_definition(device_id)
    variant = (load_device_entrypoint(device_id, 'firmware_variant')(path)
               if 'firmware_variant' in definition.entrypoints else None)
    try:
        preview = read_device_preview(path, device_id)
    except (OSError, ValueError):
        preview = None
    return FirmwareCard(path, device_id, definition.display_name, preview, variant)


class Dashboard(LibraryWindow):
    def __init__(self, directory, only_device=None):
        palette_path = user_data_root() / 'dashboard' / 'screen-palette.txt'
        super().__init__(f'{APP_NAME} · Firmware', (914, 674), palette_path=palette_path)
        self.media_devices = frozenset(player_devices())
        self.directory = directory.resolve()
        self.only_device = only_device
        self.cards = []
        self.selected = 0
        self.first = 0
        self.columns = 3
        self.visible = 6
        self.loading = False
        self.cancel_scan = Event()
        self.refresh()

    def refresh(self):
        self.cancel_scan.set()
        cancel = self.cancel_scan = Event()
        selected = self.cards[self.selected].path if self.cards else None
        directory = self.directory
        self.cards.clear()
        self.selected = self.first = 0
        self.loading = True
        self.set_status('Reading firmware…')

        def add(card, error):
            if cancel.is_set() or card is None:
                return
            if card.path == selected:
                self.selected = len(self.cards)
            self.cards.append(card)

        def scan():
            if not directory.exists():
                return 0
            skipped = 0
            for path in firmware_sources(directory):
                if cancel.is_set():
                    break
                try:
                    card = inspect_card(path, only_device=self.only_device)
                except (OSError, ValueError):
                    card = None
                if card is None:
                    skipped += 1
                else:
                    self.messages.put((add, card, None))
            return skipped

        def complete(skipped, error):
            if cancel.is_set():
                return
            self.loading = False
            if error:
                self.set_status(error)
            elif skipped:
                self.set_status(f'{skipped} unrecognised firmware file(s)')
            else:
                self.set_status('')
        self.background(scan, complete)

    def choose_directory(self):
        selected = choose_firmware_directory(self.directory)
        if selected:
            self.directory = Path(selected).resolve()
            self.refresh()

    def open_firmware(self):
        path = choose_firmware(initial=self.directory)
        if path:
            self.boot(path)

    def selected_card(self):
        return self.cards[self.selected] if self.cards else None

    def boot(self, path):
        launch_firmware(path, library_directory=self.directory)
        self.closed = True

    def launch_selected(self):
        card = self.selected_card()
        if card is not None:
            self.boot(card.path)

    def select_card(self, index):
        if index == self.selected:
            self.launch_selected()
        else:
            self.selected = index

    @staticmethod
    def show_about():
        from tkinter import messagebox

        version, devices = about_details()
        messagebox.showinfo(f'About {APP_NAME}',
                            f'{APP_NAME} {version}\nApache License 2.0\n\n' + '\n'.join(devices))

    def show_help_link(self, name):
        if not open_help_link(name):
            self.set_status('Cannot open ' + HELP_LINKS[name][0])

    def menus(self):
        menus = {'File': [('Open firmware…', self.open_firmware),
                          ('Firmware folder…', self.choose_directory),
                          ('Run selected firmware', self.launch_selected if self.cards else None),
                          ('Refresh', self.refresh),
                          ('Quit', lambda: setattr(self, 'closed', True))],
                 'Screen': ()}
        media_cards = [card for card in self.cards if card.device_id in self.media_devices]
        if media_cards:
            counts = Counter(card.label for card in media_cards)
            menus[MEDIA_PLAYER_LABEL] = [
                (f'{card.label} · {card.path.name}' if counts[card.label] > 1 else card.label,
                 lambda card=card: launch_player(card.device_id, card.path))
                for card in media_cards]
        menus['Help'] = [*((label, lambda name=name: self.show_help_link(name))
                           for name, (label, _) in HELP_LINKS.items()),
                         (f'About {APP_NAME}…', self.show_about)]
        return menus

    def key(self, event):
        pg = self.pg
        if event.key in (pg.K_RETURN, pg.K_KP_ENTER):
            self.invoke(self.launch_selected)
        elif event.key == pg.K_F5:
            self.refresh()
        elif event.key == pg.K_o and event.mod & pg.KMOD_CTRL:
            self.invoke(self.open_firmware)
        elif self.cards:
            step = {pg.K_LEFT: -1, pg.K_RIGHT: 1, pg.K_UP: -self.columns, pg.K_DOWN: self.columns,
                    pg.K_PAGEUP: -self.visible, pg.K_PAGEDOWN: self.visible}.get(event.key)
            if step is None:
                return
            self.selected = min(max(0, self.selected + step), len(self.cards) - 1)
            if self.selected < self.first:
                self.first = self.selected // self.columns * self.columns
            elif self.selected >= self.first + self.visible:
                self.first = self.selected // self.columns * self.columns - self.visible + self.columns

    def scroll(self, amount):
        last_row = (max(0, len(self.cards) - 1) // self.columns) * self.columns
        self.first = min(max(0, self.first + amount * self.columns),
                         max(0, last_row - self.visible + self.columns))
        self.dirty = True

    def draw(self):
        pg = self.pg
        width, height = self.screen.get_size()
        self.paint_text('Firmware library', 25, 59, font=self.large)
        self.paint_text(str(self.directory), 27, 98, font=self.small, color=MUTED, width=max(20, width - 335) if self.cards else max(20, width - 220))
        if width >= 520 and self.cards:
            self.button(pg.Rect(width-148, 66, 121, 36), 'Run selected', self.launch_selected, primary=True)
            self.button(pg.Rect(width-306, 66, 146, 36), 'Open firmware…', self.open_firmware)
        elif width >= 380:
            self.button(pg.Rect(width-173, 66, 146, 36), 'Open firmware…', self.open_firmware)
        if not self.cards:
            if not self.loading:
                self.paint_text('No firmware found', 27, 162)
                self.paint_text('Add phone dumps to the firmware folder, or open a file.',
                                27, 191, font=self.small, color=MUTED, width=width - 54)
                self.button(pg.Rect(27, 227, 162, 36), 'Choose folder…', self.choose_directory)
            return
        gap, card_height = 14, 224
        columns = self.columns = min(4, max(1, (width - 36) // 218))
        card_width = (width - 54 - (columns - 1) * gap) // columns
        self.visible = columns * max(1, (height - 146 + gap) // (card_height + gap))
        last_first = max(0, ((len(self.cards) - 1) // columns + 1) * columns - self.visible)
        self.first = min(self.first // columns * columns, last_first)
        for slot, card in enumerate(self.cards[self.first:self.first + self.visible]):
            row, col = divmod(slot, columns)
            index = self.first + slot
            rect = pg.Rect(27 + col*(card_width+gap), 129 + row*(card_height+gap), card_width, card_height)
            pg.draw.rect(self.screen, PANEL, rect, border_radius=8)
            pg.draw.rect(self.screen, ACCENT if index == self.selected else BORDER,
                         rect, 2 if index == self.selected else 1, border_radius=8)
            art = pg.Rect(rect.x + 9, rect.y + 9, rect.width - 18, 159)
            pg.draw.rect(self.screen, INSET, art, border_radius=5)
            if card.preview is not None:
                self.artwork(card.preview, art.inflate(-14, -12))
            else:
                label = 'Preview unavailable'
                self.paint_text(label, art.centerx - self.small.size(label)[0] // 2,
                                art.centery - 8, font=self.small, color=MUTED)
            self.paint_text(card.model, rect.x + 12, rect.y + 178, width=rect.width - 24)
            filename = f'{card.variant} · {card.path.name}' if card.variant else card.path.name
            self.paint_text(filename, rect.x + 12, rect.y + 203, font=self.small,
                            color=MUTED, width=rect.width - 24)
            self.buttons.append((rect, lambda index=index: self.select_card(index)))
        if len(self.cards) > self.visible and height >= 391:
            label = f'{self.first + 1}–{min(len(self.cards), self.first + self.visible)} of {len(self.cards)}'
            self.paint_text(label, 27, height - 48, font=self.small, color=MUTED)

    def close(self):
        self.cancel_scan.set()
        super().close()


def main(*, only_device=None):
    directory = Path(os.environ.get('OGYGIA_FIRMWARE_DIRECTORY', LIBRARY_DIRECTORY))
    return Dashboard(directory, only_device).run()
