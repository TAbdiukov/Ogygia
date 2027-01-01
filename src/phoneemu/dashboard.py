"""Browse local firmware and launch a selected phone."""

from pathlib import Path
from threading import Event

from . import APP_NAME
from .artifacts import user_data_root
from .dashboard_launch import (GATEWAY_SETTINGS, launch_arguments, launch_settings, save_launch_settings,
                               selected_values)
from .device_definition import select_firmware_device
from .firmware_library import FirmwareSource, discover_firmware, library_directory
from .firmware_preview import read_device_preview
from .gateway_combo import GatewayCombo
from .host_actions import (MEDIA_PLAYER_LABEL, choose_firmware, choose_firmware_directory,
                           launch_firmware, launch_player)
from .library_window import ACCENT, BORDER, INSET, MUTED, PANEL, LibraryWindow
from .menu_bar import TEXT, draw_checkbox, status_strip_rect
from .player_media import player_devices
from .wap_gateway import (DEFAULT_GATEWAY, GATEWAY_ENTRY_HINT, GATEWAY_INPUT_LIMIT, REMOTE_GATEWAY_ERROR,
                          REMOTE_GATEWAY_HINT, format_gateway, gateway_preference_path, load_gateway_preferences,
                          save_gateway_preferences)
from .wap_udp import endpoint


class Dashboard(LibraryWindow):
    primary_button_colors = ('#3f6667', TEXT)

    def __init__(self, directory, only_device=None):
        palette_path = user_data_root() / 'dashboard' / 'screen-palette.txt'
        super().__init__(f'{APP_NAME} · Firmware', (914, 674), palette_path=palette_path)
        self.launch_settings_path = palette_path.with_name('launch-settings.json')
        self.editing_launch = None
        self.launch_focus = 0
        self.launch_first = 0
        self.launch_visible = 1
        self.saved_gateway = None
        self.gateway_combo = GatewayCombo(self.pg)
        self.replace_gateway_text = False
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
            settings = launch_settings(card)
            if not settings:
                return
            values = selected_values(self.launch_settings_path, card)
            self.saved_gateway = None
            if 'enable-internet' in values:
                settings += GATEWAY_SETTINGS
                try:
                    self.saved_gateway = load_gateway_preferences(gateway_preference_path(card.device_id))
                except (OSError, ValueError) as error:
                    self.set_status(f'Could not load saved WAP gateway. {error}')
                values['wap-gateway'], values['allow-nonloopback'] = self.saved_gateway or (DEFAULT_GATEWAY, False)
            self.editing_launch = (card, settings, values)
            self.gateway_combo.set_device(card.device_id)
            self.launch_focus = self.launch_first = 0
            self.buttons.clear()
            self.dirty = True

    def close_launch_settings(self):
        self.pg.key.stop_text_input()
        self.gateway_combo.close()
        self.editing_launch = None
        self.buttons.clear()
        self.dirty = True

    def apply_launch_settings(self):
        card, _, values = self.editing_launch
        if 'wap-gateway' in values:
            gateway = values['wap-gateway'].strip()
            allow_nonloopback = values['allow-nonloopback']
            try:
                _, (host, port) = endpoint(gateway, allow_nonloopback,
                                           nonloopback_error=REMOTE_GATEWAY_ERROR)
            except ValueError as error:
                self.focus_launch_setting(next(i for i, option in enumerate(self.editing_launch[1])
                                               if option.name == 'wap-gateway'))
                raise ValueError(f'WAP gateway · {error}') from error
            if (gateway, allow_nonloopback) != self.saved_gateway:
                gateway = format_gateway(host, port)
                save_gateway_preferences(gateway_preference_path(card.device_id), gateway, allow_nonloopback)
                values['wap-gateway'] = gateway
                self.saved_gateway = gateway, allow_nonloopback
        save_launch_settings(self.launch_settings_path, card, values)
        self.close_launch_settings()
        self.set_status(f'Saved launch settings for {card.model}')

    def focus_launch_setting(self, index):
        self.launch_focus = index
        self.launch_first = max(index - self.launch_visible + 1, min(self.launch_first, index))
        if self.editing_launch[1][index].name == 'wap-gateway':
            self.pg.key.start_text_input()
            self.replace_gateway_text = True
        else:
            self.gateway_combo.close()
            self.pg.key.stop_text_input()
        self.dirty = True

    def change_launch_setting(self, index, step):
        _, settings, values = self.editing_launch
        option = settings[index]
        if option.checkbox:
            values[option.name] = not values[option.name]
        elif option.choices:
            choices = tuple(value for value, _ in option.choices)
            values[option.name] = choices[(choices.index(values[option.name]) + step) % len(choices)]
        self.focus_launch_setting(index)

    def type_gateway(self, text):
        self.gateway_combo.close()
        values = self.editing_launch[2]
        value = '' if self.replace_gateway_text else values['wap-gateway']
        values['wap-gateway'] = (value + ''.join(c for c in text if c.isprintable()))[:GATEWAY_INPUT_LIMIT]
        self.replace_gateway_text = False
        self.dirty = True

    def use_gateway_choice(self, gateway, allow_nonloopback):
        values = self.editing_launch[2]
        values['wap-gateway'] = gateway
        if allow_nonloopback is not None:
            values['allow-nonloopback'] = allow_nonloopback
        self.replace_gateway_text = True
        self.dirty = True

    def select_card(self, index):
        if index == self.selected:
            self.launch_selected()
        else:
            self.selected = index

    def open_player(self):
        card = self.selected_card()
        if card is not None and card.device_id in self.media_devices:
            launch_player(card.device_id, card.path, library_directory=self.directory, palette=self.palette)
        else:
            launch_player(library_directory=self.directory, palette=self.palette)

    def menus(self):
        if self.editing_launch is not None:
            return {'File': [('Save launch settings', self.apply_launch_settings),
                             ('Cancel', self.close_launch_settings)],
                    'Screen': (), 'Help': self.help_menu()}
        menus = {'File': [('Open firmware folder…', self.choose_directory),
                          ('Open firmware file…', self.open_firmware),
                          ('Run selected firmware', self.launch_selected if self.cards else None),
                          ('Launch settings…', self.edit_launch_settings
                           if self.cards and launch_settings(self.selected_card()) else None),
                          ('Refresh', self.refresh),
                          ('Quit', lambda: setattr(self, 'closed', True))], 'Screen': ()}
        if any(card.device_id in self.media_devices for card in self.cards):
            menus[MEDIA_PLAYER_LABEL] = [(f'Open {MEDIA_PLAYER_LABEL}…', self.open_player)]
        menus['Help'] = self.help_menu()
        return menus

    def dispatch(self, event):
        if event.type == self.pg.WINDOWFOCUSLOST:
            self.gateway_combo.close()
        if (event.type == self.pg.MOUSEBUTTONDOWN and event.button == 1
                and self.menu is None and self.about is None and self.editing_launch is not None):
            if self.gateway_combo.selected is not None:
                self.dirty = True
            if self.gateway_combo.click(event.pos, self.use_gateway_choice):
                self.focus_launch_setting(next(i for i, option in enumerate(self.editing_launch[1])
                                               if option.name == 'wap-gateway'))
                return
        if (event.type == self.pg.TEXTINPUT and self.menu is None and self.about is None
                and self.editing_launch is not None
                and self.editing_launch[1][self.launch_focus].name == 'wap-gateway'):
            self.type_gateway(event.text)
            return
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
            _, settings, values = self.editing_launch
            option = settings[self.launch_focus]
            if (option.name == 'wap-gateway'
                    and self.gateway_combo.key(event.key, getattr(event, 'mod', 0), self.use_gateway_choice)):
                return
            if event.key == pg.K_ESCAPE:
                self.close_launch_settings()
            elif event.key in (pg.K_RETURN, pg.K_KP_ENTER):
                self.invoke(self.apply_launch_settings)
            elif event.key in (pg.K_UP, pg.K_DOWN, pg.K_TAB):
                backwards = event.key == pg.K_UP or (event.key == pg.K_TAB and event.mod & pg.KMOD_SHIFT)
                self.focus_launch_setting((self.launch_focus + (-1 if backwards else 1)) % len(settings))
            elif option.name == 'wap-gateway':
                if event.key in (pg.K_BACKSPACE, pg.K_DELETE):
                    values[option.name] = ('' if self.replace_gateway_text or event.key == pg.K_DELETE
                                           else values[option.name][:-1])
                    self.replace_gateway_text = False
                elif event.key == pg.K_a and event.mod & pg.KMOD_CTRL:
                    self.replace_gateway_text = True
                elif event.key == pg.K_v and event.mod & pg.KMOD_CTRL:
                    self.invoke(lambda: self.type_gateway(pg.scrap.get_text()))
            elif event.key in (pg.K_LEFT, pg.K_RIGHT) or (event.key == pg.K_SPACE and option.checkbox):
                self.change_launch_setting(self.launch_focus, 1 if event.key == pg.K_RIGHT else -1)
        elif event.key in (pg.K_RETURN, pg.K_KP_ENTER):
            self.invoke(self.launch_selected)
        elif event.key == pg.K_F2:
            self.invoke(self.edit_launch_settings)
        elif event.key == pg.K_F5:
            self.refresh()
        elif event.key == pg.K_o and event.mod & pg.KMOD_CTRL:
            self.invoke(self.choose_directory if event.mod & pg.KMOD_SHIFT else self.open_firmware)
        elif self.cards:
            step = {pg.K_LEFT: -1, pg.K_RIGHT: 1, pg.K_UP: -self.columns, pg.K_DOWN: self.columns,
                    pg.K_PAGEUP: -self.visible, pg.K_PAGEDOWN: self.visible}.get(event.key)
            if step is None:
                return
            self.selected = min(max(0, self.selected + step), len(self.cards) - 1)
            self.follow_selection = True

    def scroll(self, amount):
        if self.editing_launch is not None:
            if self.gateway_combo.scroll(amount * 40):
                self.dirty = True
                return
            last = max(0, len(self.editing_launch[1]) - self.launch_visible)
            self.launch_first = min(max(0, self.launch_first + amount), last)
            self.dirty = True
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
        stacked = width < 500
        folder_y = 95 if stacked else 49
        path_y = 142 if stacked else 98
        self.paint_text('Firmware library', 25, 48, font=self.large)
        self.button(pg.Rect(27 if stacked else width - 217, folder_y, 190, 38),
                    'Open firmware folder…', self.choose_directory, primary=True, font=self.menu_font)
        self.paint_text(str(self.directory), 27, path_y, font=self.small, color=MUTED, width=width - 54)
        actions_y = path_y + 27
        if not self.cards:
            if not self.loading:
                self.paint_text('No supported firmware found in this folder.', 27, actions_y + 10,
                                width=width - 54)
            return
        self.button(pg.Rect(27, actions_y, 116, 34), 'Run selected', self.launch_selected,
                    primary=True, font=self.menu_font)
        if launch_settings(self.selected_card()):
            self.button(pg.Rect(153, actions_y, 137, 34), 'Launch settings…', self.edit_launch_settings,
                        font=self.menu_font)
        cards_top = actions_y + 44
        gap, card_height = 14, 224
        columns = self.columns = min(4, max(1, (width - 36) // 218))
        card_width = (width - 54 - (columns - 1) * gap) // columns
        self.visible = columns * max(1, (height - cards_top - 29 + gap) // (card_height + gap))
        last_first = max(0, ((len(self.cards) - 1) // columns + 1) * columns - self.visible)
        self.first = min(self.first // columns * columns, last_first)
        if self.follow_selection:
            row_start = self.selected // columns * columns
            self.first = max(row_start - self.visible + columns, min(self.first, row_start))
            self.follow_selection = False
        for slot, card in enumerate(self.cards[self.first:self.first + self.visible]):
            row, col = divmod(slot, columns)
            index = self.first + slot
            rect = pg.Rect(27 + col*(card_width+gap), cards_top + row*(card_height+gap), card_width, card_height)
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
        if len(self.cards) > self.visible and height - 48 >= cards_top + card_height * (self.visible // columns):
            label = f'{self.first + 1}–{min(len(self.cards), self.first + self.visible)} of {len(self.cards)}'
            self.paint_text(label, 27, height - 48, font=self.small, color=MUTED)

    def draw_launch_settings(self):
        pg = self.pg
        width, height = self.screen.get_size()
        card, settings, values = self.editing_launch
        top = 110
        self.paint_text('Launch settings', 25, 43, font=self.large)
        self.paint_text(card.model, 27, 84, color=MUTED)
        wide = width >= 520
        row_width = min(660, width - 54)
        row_height = 46 if wide else 55
        bottom = status_strip_rect(self.screen).top - 46
        self.launch_visible = max(1, (bottom - top) // row_height)
        self.launch_first = min(self.launch_first, max(0, len(settings) - self.launch_visible))
        gateway_field = None
        for slot, option in enumerate(settings[self.launch_first:self.launch_first + self.launch_visible]):
            index = self.launch_first + slot
            row = pg.Rect(27, top + slot * row_height, row_width, row_height - 6)
            focused = index == self.launch_focus
            pg.draw.rect(self.screen, PANEL, row, border_radius=5)
            pg.draw.rect(self.screen, ACCENT if focused else BORDER, row, 1, border_radius=5)
            if option.checkbox:
                remote = option.name == 'allow-nonloopback'
                label_y = row.centery - (self.small.get_height() if remote else self.small.get_height() // 2)
                draw_checkbox(pg, self.screen, row.x + 10, label_y + self.small.get_height() // 2,
                              values[option.name])
                self.paint_text(option.label, row.x + 36, label_y, font=self.small, width=row.width - 48)
                if remote:
                    self.paint_text(REMOTE_GATEWAY_HINT, row.x + 36, label_y + self.small.get_height(),
                                    font=self.small, color=MUTED, width=row.width - 48)
                self.buttons.append((row, lambda index=index: self.change_launch_setting(index, 1)))
                continue
            label_y = row.centery - self.small.get_height() // 2 if wide else row.y + 4
            control_width = min(342, row.width * 3 // 5) if wide else row.width - 16
            area = pg.Rect(row.right - control_width - 12 if wide else row.x + 8,
                           row.centery - 15 if wide else row.bottom - 29,
                           control_width, 30 if wide else 25)
            label_width = area.left - row.left - 20 if wide else row.width - 24
            if option.name == 'wap-gateway':
                compatibility = self.gateway_combo.compatibility_note(values[option.name])
                label = option.label if wide else f'{option.label} · {compatibility or "type or choose"}'
                gateway_y = row.centery - self.small.get_height() if wide else row.y + 4
                self.paint_text(label, row.x + 12, gateway_y, font=self.small, width=label_width)
                if wide:
                    self.paint_text(compatibility or GATEWAY_ENTRY_HINT, row.x + 12, row.centery,
                                    font=self.small, color=MUTED, width=label_width)
                gateway_field = area
                self.gateway_combo.layout(area, self.screen.get_rect(), font=self.small)
                self.gateway_combo.draw_field(self.screen, self.small, values[option.name], focused=focused)
                self.buttons.append((row, lambda index=index: self.focus_launch_setting(index)))
                continue
            self.paint_text(option.label, row.x + 12, label_y, font=self.small, width=label_width)
            self.button(pg.Rect(area.left, area.y, 27, area.height), '‹',
                        lambda index=index: self.change_launch_setting(index, -1), font=self.menu_font)
            self.button(pg.Rect(area.right - 27, area.y, 27, area.height), '›',
                        lambda index=index: self.change_launch_setting(index, 1), font=self.menu_font)
            label = dict(option.choices)[values[option.name]]
            self.paint_text(label, area.x + 37, area.centery - self.small.get_height() // 2,
                            font=self.small, width=max(15, area.width - 74))
        if self.launch_visible < len(settings):
            last = min(len(settings), self.launch_first + self.launch_visible)
            self.paint_text(f'{self.launch_first + 1}–{last} of {len(settings)}', 274, bottom + 12,
                            font=self.small, color=MUTED)
        self.button(pg.Rect(27, bottom, 120, 38), 'Save', self.apply_launch_settings,
                    primary=True, font=self.menu_font)
        self.button(pg.Rect(157, bottom, 100, 38), 'Cancel', self.close_launch_settings,
                    font=self.menu_font)
        if gateway_field is None:
            self.gateway_combo.layout(None, self.screen.get_rect())
        self.gateway_combo.draw_popup(self.screen, self.small)

    def update(self):
        super().update()
        if self.gateway_combo.poll():
            self.dirty = True
            if self.gateway_combo.selected is None:
                self.set_status(self.gateway_combo.directory.notice)

    def close(self):
        self.cancel_scan.set()
        super().close()


def main(*, only_device=None):
    return Dashboard(library_directory(), only_device).run()
