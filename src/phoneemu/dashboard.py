"""Browse local firmware and launch a selected phone."""

from pathlib import Path
from threading import Event

from . import APP_NAME
from .artifacts import user_data_root
from .dashboard_launch import launch_arguments, launch_settings, save_launch_settings, selected_values
from .device_definition import select_firmware_device
from .firmware_library import FirmwareSource, discover_firmware, library_directory
from .firmware_preview import read_device_preview
from .host_actions import (MEDIA_PLAYER_LABEL, choose_firmware, choose_firmware_directory,
                           launch_firmware, launch_player)
from .host_font import HostFont
from .library_window import ACCENT, BORDER, INSET, MUTED, PANEL, LibraryWindow
from .player_media import player_devices


class Dashboard(LibraryWindow):
    def __init__(self, directory, only_device=None):
        palette_path = user_data_root() / 'dashboard' / 'screen-palette.txt'
        super().__init__(f'{APP_NAME} · Firmware', (914, 674), palette_path=palette_path)
        semibold = self.pg.font.match_font('segoe ui semibold')
        self.action_font = HostFont(self.pg, semibold, 16) if semibold else self.small
        self.launch_settings_path = palette_path.with_name('launch-settings.json')
        self.editing_launch = None
        self.launch_focus = 0
        self.media_devices = frozenset(player_devices())
        self.directory = directory.resolve()
        self.only_device = only_device
        self.cards = []
        self.card_rects = []
        self.previews = {}
        self.follow_selection = False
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
        selected = self.selected_card()
        directory = self.directory
        self.cards.clear()
        self.card_rects.clear()
        self.previews.clear()
        self.selected = self.first = 0
        self.loading = True
        self.set_status('Reading firmware…')

        def show_cards(cards, _):
            if cancel.is_set():
                return
            self.cards = cards
            if selected is not None:
                self.selected = next((index for index, card in enumerate(cards)
                                      if card.path == selected.path), 0)
            self.follow_selection = True
            if cards:
                self.set_status('Reading previews…')

        def show_preview(result, _):
            if not cancel.is_set():
                path, preview = result
                self.previews[path] = preview

        def scan():
            cards, skipped = discover_firmware(directory, only_device=self.only_device,
                                               cancelled=cancel.is_set)
            self.messages.put((show_cards, cards, None))
            for card in cards:
                if cancel.is_set():
                    break
                try:
                    preview = read_device_preview(card.path, card.device_id)
                except (OSError, ValueError):
                    preview = None
                self.messages.put((show_preview, (card.path, preview), None))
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
            path = Path(path)
            device, _ = select_firmware_device(path)
            self.boot(FirmwareSource.for_device(path, device))

    def selected_card(self):
        return self.cards[self.selected] if self.cards else None

    def boot(self, source):
        arguments = launch_arguments(self.launch_settings_path, source)
        launch_firmware(source.path, library_directory=self.directory, arguments=arguments)
        self.closed = True

    def launch_selected(self):
        card = self.selected_card()
        if card is not None:
            self.boot(card)

    def edit_launch_settings(self):
        card = self.selected_card()
        if card is not None:
            self.editing_launch = (card, launch_settings(card), selected_values(self.launch_settings_path, card))
            self.launch_focus = 0
            self.dirty = True

    def close_launch_settings(self):
        self.editing_launch = None
        self.dirty = True

    def apply_launch_settings(self):
        card, _, values = self.editing_launch
        save_launch_settings(self.launch_settings_path, card, values)
        self.close_launch_settings()
        self.set_status(f'Saved launch settings for {card.model}')

    def change_launch_setting(self, index, step):
        _, settings, values = self.editing_launch
        option = settings[index]
        choices = tuple(value for value, _ in option.choices)
        values[option.name] = choices[(choices.index(values[option.name]) + step) % len(choices)]
        self.launch_focus = index
        self.dirty = True

    def select_card(self, index):
        if index == self.selected:
            self.launch_selected()
        else:
            self.selected = index

    def open_player(self):
        card = self.selected_card()
        if card is not None and card.device_id in self.media_devices:
            launch_player(card.device_id, card.path, library_directory=self.directory)
        else:
            launch_player(library_directory=self.directory)

    def menus(self):
        if self.editing_launch is not None:
            return {'File': [('Save launch settings', self.apply_launch_settings),
                             ('Cancel', self.close_launch_settings)],
                    'Screen': (), 'Help': self.help_menu()}
        menus = {'File': [('Open firmware…', self.open_firmware),
                          ('Firmware folder…', self.choose_directory),
                          ('Run selected firmware', self.launch_selected if self.cards else None),
                          ('Launch settings…', self.edit_launch_settings if self.cards else None),
                          ('Refresh', self.refresh),
                          ('Quit', lambda: setattr(self, 'closed', True))], 'Screen': ()}
        if any(card.device_id in self.media_devices for card in self.cards):
            menus[MEDIA_PLAYER_LABEL] = [(f'Open {MEDIA_PLAYER_LABEL}…', self.open_player)]
        menus['Help'] = self.help_menu()
        return menus

    def dispatch(self, event):
        if (event.type == self.pg.MOUSEBUTTONDOWN and event.button == 3
                and self.menu is None and self.about is None and self.editing_launch is None):
            for rect, index in self.card_rects:
                if rect.collidepoint(event.pos):
                    self.selected = index
                    self.invoke(self.edit_launch_settings)
                    return
        super().dispatch(event)

    def key(self, event):
        pg = self.pg
        if self.editing_launch is not None:
            if event.key == pg.K_ESCAPE:
                self.close_launch_settings()
            elif event.key in (pg.K_RETURN, pg.K_KP_ENTER):
                self.invoke(self.apply_launch_settings)
            elif event.key in (pg.K_UP, pg.K_DOWN, pg.K_TAB):
                step = -1 if event.key == pg.K_UP else 1
                self.launch_focus = (self.launch_focus + step) % len(self.editing_launch[1])
            elif event.key in (pg.K_LEFT, pg.K_RIGHT):
                self.change_launch_setting(self.launch_focus, 1 if event.key == pg.K_RIGHT else -1)
        elif event.key in (pg.K_RETURN, pg.K_KP_ENTER):
            self.invoke(self.launch_selected)
        elif event.key == pg.K_F2:
            self.invoke(self.edit_launch_settings)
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
            self.follow_selection = True

    def scroll(self, amount):
        if self.editing_launch is not None:
            return
        last_row = (max(0, len(self.cards) - 1) // self.columns) * self.columns
        self.first = min(max(0, self.first + amount * self.columns),
                         max(0, last_row - self.visible + self.columns))
        self.dirty = True

    def draw(self):
        self.card_rects.clear()
        if self.editing_launch is not None:
            self.draw_launch_settings()
            return
        pg = self.pg
        width, height = self.screen.get_size()
        self.paint_text('Firmware library', 25, 59, font=self.large)
        actions_width = 476 if self.cards and width >= 720 else 335 if self.cards else 220
        self.paint_text(str(self.directory), 27, 98, font=self.small, color=MUTED,
                        width=max(20, width - actions_width))
        if width >= 520 and self.cards:
            self.button(pg.Rect(width - 148, 64, 121, 40), 'Run selected', self.launch_selected,
                        subdued=True, font=self.action_font)
            self.button(pg.Rect(width - 306, 64, 146, 40), 'Open firmware…', self.open_firmware,
                        font=self.action_font)
            if width >= 720:
                self.button(pg.Rect(width - 448, 64, 130, 40), 'Launch settings…',
                            self.edit_launch_settings, font=self.action_font)
        elif width >= 380:
            self.button(pg.Rect(width - 173, 64, 146, 40), 'Open firmware…', self.open_firmware,
                        font=self.action_font)
        if not self.cards:
            if not self.loading:
                self.paint_text('No firmware found', 27, 162)
                self.paint_text('Add phone dumps to the firmware folder, or open a file.',
                                27, 191, font=self.small, color=MUTED, width=width - 54)
                self.button(pg.Rect(27, 225, 162, 40), 'Choose folder…', self.choose_directory,
                            font=self.action_font)
            return
        gap, card_height = 14, 224
        columns = self.columns = min(4, max(1, (width - 36) // 218))
        card_width = (width - 54 - (columns - 1) * gap) // columns
        self.visible = columns * max(1, (height - 146 + gap) // (card_height + gap))
        last_first = max(0, ((len(self.cards) - 1) // columns + 1) * columns - self.visible)
        self.first = min(self.first // columns * columns, last_first)
        if self.follow_selection:
            row_start = self.selected // columns * columns
            self.first = max(row_start - self.visible + columns, min(self.first, row_start))
            self.follow_selection = False
        for slot, card in enumerate(self.cards[self.first:self.first + self.visible]):
            row, col = divmod(slot, columns)
            index = self.first + slot
            rect = pg.Rect(27 + col*(card_width+gap), 129 + row*(card_height+gap), card_width, card_height)
            pg.draw.rect(self.screen, PANEL, rect, border_radius=8)
            pg.draw.rect(self.screen, ACCENT if index == self.selected else BORDER,
                         rect, 2 if index == self.selected else 1, border_radius=8)
            art = pg.Rect(rect.x + 9, rect.y + 9, rect.width - 18, 159)
            pg.draw.rect(self.screen, INSET, art, border_radius=5)
            preview = self.previews.get(card.path)
            if preview is not None:
                self.artwork(preview, art.inflate(-14, -12))
            else:
                label = 'Preview unavailable' if card.path in self.previews or not self.loading else 'Reading preview…'
                self.paint_text(label, art.centerx - self.small.size(label)[0] // 2,
                                art.centery - 8, font=self.small, color=MUTED)
            model = f'{card.model} · {card.release_year}' if card.release_year else card.model
            self.paint_text(model, rect.x + 12, rect.y + 178, width=rect.width - 24)
            self.paint_text(card.filename_label, rect.x + 12, rect.y + 203, font=self.small,
                            color=MUTED, width=rect.width - 24)
            self.card_rects.append((rect, index))
            self.buttons.append((rect, lambda index=index: self.select_card(index)))
        if len(self.cards) > self.visible and height >= 391:
            label = f'{self.first + 1}–{min(len(self.cards), self.first + self.visible)} of {len(self.cards)}'
            self.paint_text(label, 27, height - 48, font=self.small, color=MUTED)

    def draw_launch_settings(self):
        pg = self.pg
        width, height = self.screen.get_size()
        card, settings, values = self.editing_launch
        compact = height < 146 + len(settings) * 50 + 60
        top = 106 if compact else 146
        self.paint_text('Launch settings', 25, 43 if compact else 59, font=self.large)
        self.paint_text(card.model, 27, 84 if compact else 103, color=MUTED)
        wide = width >= 610
        row_width = min(660, width - 54)
        row_height = min(70, max(50, (height - top - 60) // len(settings)))
        for index, option in enumerate(settings):
            row = pg.Rect(27, top + index * row_height, row_width, row_height - 6)
            pg.draw.rect(self.screen, PANEL, row, border_radius=5)
            pg.draw.rect(self.screen, ACCENT if index == self.launch_focus else BORDER,
                         row, 1, border_radius=5)
            label_y = row.centery - self.small.get_height() // 2 if wide else row.y + 4
            area = pg.Rect(row.right - 354 if wide else row.x + 8,
                           row.centery - 15 if wide else row.bottom - 29,
                           342 if wide else row.width - 16, 30 if wide else 25)
            label_width = area.left - row.left - 20 if wide else row.width - 24
            self.paint_text(option.label, row.x + 12, label_y, font=self.small, width=label_width)
            self.button(pg.Rect(area.left, area.y, 27, area.height), '‹',
                        lambda index=index: self.change_launch_setting(index, -1))
            self.button(pg.Rect(area.right - 27, area.y, 27, area.height), '›',
                        lambda index=index: self.change_launch_setting(index, 1))
            label = dict(option.choices)[values[option.name]]
            self.paint_text(label, area.x + 37, area.centery - self.small.get_height() // 2,
                            font=self.small, width=max(15, area.width - 74))
        bottom = top + len(settings) * row_height + 12
        self.button(pg.Rect(27, bottom, 120, 38), 'Save', self.apply_launch_settings, primary=True)
        self.button(pg.Rect(157, bottom, 100, 38), 'Cancel', self.close_launch_settings)

    def close(self):
        self.cancel_scan.set()
        super().close()


def main(*, only_device=None):
    return Dashboard(library_directory(), only_device).run()
