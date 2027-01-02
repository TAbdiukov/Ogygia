"""Independent graphical playback for external files and native sound libraries."""

import argparse
from pathlib import Path
from time import monotonic

from . import APP_NAME
from .device_definition import get_device_definition, load_device_entrypoint, select_firmware_device
from .firmware_library import FirmwareSource, discover_firmware, identify_firmware, library_directory
from .firmware_preview import read_device_preview
from .host_font import wrap_lines
from .host_actions import MEDIA_PLAYER_LABEL, choose_firmware, choose_player_file, receive_player_volume
from .library_window import ACCENT, BORDER, INSET, MUTED, PANEL, LibraryWindow
from .player_media import (GuestCatalogue, SoundGroup, guest_tracks, open_track, player_devices,
                           render_track, save_original, save_wav)
from .screen_palettes import DEVICE_DEFAULT, SCREEN_PALETTES


SAVE_ORIGINAL_LABEL = 'Save original…'


def _validate_source(path, device_id):
    if 'media_validate' in get_device_definition(device_id).entrypoints:
        load_device_entrypoint(device_id, 'media_validate')(path)
    else:
        select_firmware_device(path, device_id)


class Player(LibraryWindow):
    player_menus = True

    def __init__(self, device_id=None, firmware=None, volume=None, *,
                 directory=None, only_device=None, palette=None):
        self.devices = {model: get_device_definition(model) for model in player_devices()
                        if only_device in (None, model)}
        if device_id is not None and device_id not in self.devices:
            raise ValueError('No Media Player is available for this phone.')
        super().__init__(f'{APP_NAME} {MEDIA_PLAYER_LABEL}', (870, 620))
        self.palette = palette
        self.directory = library_directory() if directory is None else directory
        self.sources = {}
        self.recent_sources = {}
        self.device_tabs = ()
        self.device_id = None
        self.source = None
        self.handoff = (device_id, firmware)
        self.handoff_volume = volume
        self.preview = None
        self.guest = GuestCatalogue()
        self.track = None
        self.track_notice = ''
        self.clip = None
        self.first = 0
        self.visible = 1
        self.guest_request = None
        self.render_request = None
        self.channel = None
        self.sound = None
        self.started = 0
        if firmware is not None:
            self.open_source(FirmwareSource.for_device(firmware, device_id))
        elif device_id is not None:
            self.select_device(device_id)
        else:
            self.set_status('Looking for firmware…')
        self.background(lambda: discover_firmware(self.directory, only_device=only_device), self.load_devices)

    @property
    def firmware(self):
        return self.source.path if self.source is not None else None

    @property
    def has_guest_track(self):
        return any(track is self.track for track in self.guest.tracks)

    def remember_sources(self, sources):
        for source in sources:
            if source.device_id in self.devices:
                self.sources.setdefault(source.device_id, {})[source.path] = source
        self.update_device_tabs()

    def update_device_tabs(self):
        models = self.sources.keys() | self.recent_sources.keys()
        self.device_tabs = tuple(sorted(models, key=lambda device: (
            self.devices[device].release_year or 10000,
            self.devices[device].display_name.casefold(), device)))

    def load_devices(self, result, error):
        if error:
            if self.device_id is None:
                self.set_status(error)
            return
        sources, _ = result
        self.remember_sources(sources)
        if self.device_id is None:
            if self.device_tabs:
                self.select_device(self.device_tabs[0])
            else:
                self.set_status('Choose firmware to add a device.')
        elif self.source is None and self.track is None and self.device_id in self.sources:
            self.select_device(self.device_id)

    def select_device(self, device_id):
        source = self.recent_sources.get(device_id)
        if source is None and device_id in self.sources:
            source = min(self.sources[device_id].values(), key=lambda item: item.order)
        self.switch_source(device_id, source)

    def open_source(self, source):
        self.remember_sources((source,))
        self.switch_source(source.device_id, source)

    def switch_source(self, device_id, source):
        if (self.device_id, self.source) == (device_id, source):
            return
        self.device_id, self.source = device_id, source
        self.recent_sources[device_id] = source
        self.update_device_tabs()
        self.select(None)
        self.guest_request = None
        self.preview = self.default_palette = None
        self.guest = GuestCatalogue()
        self.first = 0
        if source is not None:
            self.load_guest(source)

    def load_guest(self, source):
        request = self.guest_request = object()
        device_id, firmware = source.device_id, source.path
        volume = self.handoff_volume if (device_id, firmware) == self.handoff else None
        self.set_status('Reading phone sounds…')

        def cover(value, _):
            if self.guest_request is request:
                self.preview = value
                self.default_palette = value.default_palette if value is not None else None

        def sounds(value, error):
            if self.guest_request is not request:
                return
            if error is None:
                self.guest = value
            if self.track is None:
                empty_notice = '' if self.guest.tracks else 'No supported guest sounds were found in this image.'
                self.set_status(error if error is not None else empty_notice)

        self.background(lambda: read_device_preview(firmware, device_id), cover)
        self.background(lambda: GuestCatalogue(guest_tracks(device_id, firmware, volume)), sounds)

    def choose_guest(self):
        path = choose_firmware(initial=self.directory)
        if path:
            candidate = Path(path).resolve(strict=True)
            source = identify_firmware(candidate)
            if source is None and self.device_id is not None:
                _validate_source(candidate, self.device_id)
                source = FirmwareSource.for_device(candidate, self.device_id)
            if source is None:
                raise ValueError('Choose a recognized phone firmware image.')
            if source.device_id not in self.devices:
                raise ValueError('No Media Player is available for this phone.')
            self.open_source(source)

    def open_external(self):
        if self.device_id is None:
            return
        source = choose_player_file(self.devices[self.device_id].media_extensions)
        if source:
            self.select(open_track(source, self.device_id))

    def select(self, track):
        self.stop()
        self.track, self.clip = track, None
        self.track_notice = ''
        if track is not None and 'media_notice' in self.devices[self.device_id].entrypoints:
            self.track_notice = load_device_entrypoint(self.device_id, 'media_notice')(track)
        self.render_request = None
        self.set_status('')

    def _use_clip(self, action):
        if self.track is None or self.render_request is not None:
            return
        if self.clip is not None:
            action(self.clip)
            return
        device_id, track, firmware = self.device_id, self.track, self.firmware
        request = self.render_request = object()
        self.set_status('Rendering audio…')

        def complete(clip, error):
            if self.render_request is not request:
                return
            self.render_request = None
            if error:
                self.set_status(error)
            else:
                self.clip = clip
                self.set_status('')
                try:
                    action(clip)
                except Exception as error:
                    self.set_status(error)
        self.background(lambda: render_track(device_id, track, firmware), complete)

    def _play(self, clip):
        mixer = self.pg.mixer
        self.stop()
        if mixer.get_init() != (clip.rate, -16, 1):
            mixer.quit()
            mixer.init(frequency=clip.rate, size=-16, channels=1, allowedchanges=0)
        self.sound = mixer.Sound(buffer=clip.pcm)
        self.sound.set_volume(0.35)
        self.channel = self.sound.play()
        if self.channel is None:
            raise ValueError('No playback channel is available.')
        self.started = monotonic()
        self.set_status('Playing')

    def play(self):
        self._use_clip(self._play)

    def stop(self):
        if self.channel is not None:
            self.channel.stop()
            self.channel, self.sound = None, None
            self.set_status('Stopped')

    def export(self):
        track, firmware = self.track, self.firmware
        destination = choose_player_file((), wav_name=Path(track.name).stem + '.wav')
        if not destination:
            return

        def save(clip):
            save_wav(clip, destination, protected=(track.path, firmware))
            self.set_status(f'Saved {destination}')
        self._use_clip(save)

    def export_original(self):
        if not self.has_guest_track:
            return
        track = self.track
        destination = choose_player_file((), original_name=track.name)
        if destination:
            save_original(track, destination, protected=(self.firmware,))
            self.set_status(f'Saved {destination}')

    def menus(self):
        available = self.track is not None and self.render_request is None
        files = [('Choose firmware…', self.choose_guest),
                 ('Open sound file…', self.open_external if self.device_id else None),
                 ('Save as WAV…', self.export if available else None)]
        if self.has_guest_track:
            files.append((SAVE_ORIGINAL_LABEL, self.export_original))
        files.append((f'Close {MEDIA_PLAYER_LABEL}', lambda: setattr(self, 'closed', True)))
        menus = {'File': files,
                 'Playback': [('Play', self.play if available else None),
                              ('Stop', self.stop if self.channel is not None else None)]}
        if self.device_tabs:
            menus['Device'] = [(self.devices[model].display_name, lambda model=model: self.select_device(model))
                               for model in self.device_tabs]
        sources = self.sources.get(self.device_id, {})
        if len(sources) > 1:
            menus['Firmware'] = [(source.filename_label, lambda source=source: self.open_source(source))
                                 for source in sorted(sources.values(), key=lambda item: item.order)]
        menus['Screen'] = ()
        return menus

    def key(self, event):
        pg = self.pg
        if event.key in (pg.K_SPACE, pg.K_RETURN, pg.K_KP_ENTER):
            self.invoke(self.stop if self.channel is not None else self.play)
        elif event.key == pg.K_o and event.mod & pg.KMOD_CTRL:
            self.invoke(self.open_external)
        elif event.key == pg.K_TAB and event.mod & pg.KMOD_CTRL and self.device_tabs:
            index = self.device_tabs.index(self.device_id)
            step = -1 if event.mod & pg.KMOD_SHIFT else 1
            self.select_device(self.device_tabs[(index + step) % len(self.device_tabs)])
        elif event.key in (pg.K_UP, pg.K_DOWN):
            step = 1 if event.key == pg.K_DOWN else -1
            selection = self.guest.step(self.track if self.has_guest_track else None, step)
            if selection is not None:
                track, row = selection
                self.select(track)
                self.first = min(max(self.first, row - self.visible + 1), row)
        elif event.key in (pg.K_LEFT, pg.K_RIGHT) and self.guest.has_headings:
            group = self.guest.group_for(self.track) if self.has_guest_track else self.guest.groups[0]
            if group is not None:
                self.guest.set_collapsed(group, event.key == pg.K_LEFT)
                self._reveal_group(group)

    def scroll(self, amount):
        self.first = min(max(0, self.first + amount), max(0, len(self.guest.rows) - self.visible))
        self.dirty = True

    def update(self):
        super().update()
        if self.channel is not None:
            if not self.channel.get_busy():
                self.channel, self.sound = None, None
                self.set_status('Playback finished')
            self.dirty = True

    @staticmethod
    def _time(seconds):
        minutes, seconds = divmod(int(seconds), 60)
        return f'{minutes}:{seconds:02d}'

    def open_device_menu(self):
        self.select_menu('Device')
        self.menu_index = self.device_tabs.index(self.device_id)

    def draw_device_tabs(self, width):
        if not self.device_tabs or width < 220:
            return
        pg = self.pg
        tabs = [(model, self.devices[model].display_name) for model in self.device_tabs]
        gap = 5
        room = width - 44
        overflow = sum(self.small.size(label)[0] + 20 + gap for _, label in tabs) - gap > room
        if overflow:
            tabs = [(self.device_id, self.devices[self.device_id].display_name)]
            room -= 122
        x = 22
        for model, label in tabs:
            rect = pg.Rect(x, 56, min(max(1, room), self.small.size(label)[0] + 20), 34)
            active = model == self.device_id
            pg.draw.rect(self.screen, '#2e434b' if active else PANEL, rect, border_radius=5)
            if active:
                pg.draw.line(self.screen, ACCENT, (rect.left + 6, rect.bottom - 2),
                             (rect.right - 7, rect.bottom - 2))
            self.paint_text(label, rect.x + 10, rect.centery - self.small.get_height() // 2,
                            font=self.small, width=rect.width - 20)
            self.buttons.append((rect, lambda model=model: self.select_device(model)))
            x = rect.right + gap
        if overflow:
            self.button(pg.Rect(x, 56, 116, 34), 'All devices…', self.open_device_menu, font=self.small)

    def draw(self):
        pg = self.pg
        width, height = self.screen.get_size()
        side = min(302, max(144, width // 3))
        x = side + 47
        self.draw_device_tabs(width)
        notice = wrap_lines(self.small, self.track_notice, side) if self.track_notice else ()
        line_height = self.small.get_linesize() + 2
        notice_height = len(notice) * line_height
        gap = 8
        save_width = min(139, (side - gap) // 2)
        stack_exports = save_width < 114
        has_original = self.has_guest_track
        if stack_exports or not has_original:
            save_width = 139
        extra_height = 42 if stack_exports else 0
        cover_height = min(226, max(56, height - 348 - notice_height - extra_height))
        cover = pg.Rect(22, 110, side, cover_height)
        pg.draw.rect(self.screen, INSET, cover, border_radius=8)
        if self.preview:
            self.artwork(self.preview, cover.inflate(-24, -24))
        else:
            self.paint_text(MEDIA_PLAYER_LABEL, cover.centerx - self.large.size(MEDIA_PLAYER_LABEL)[0] // 2,
                            cover.centery - 15, font=self.large, color=MUTED)
        name = self.track.name if self.track else 'Choose a sound'
        y = cover.bottom + 14
        self.paint_text(name, 22, y, width=side)
        for index, line in enumerate(notice):
            self.paint_text(line, 22, y + 24 + index * line_height, font=self.small,
                            color='#e3ba7e', width=side)
        y += notice_height
        elapsed = min(monotonic() - self.started, self.clip.duration) if self.channel else 0
        duration = self.clip.duration if self.clip else 0
        bar = pg.Rect(22, y + 29, side, 4)
        pg.draw.rect(self.screen, PANEL, bar, border_radius=2)
        if elapsed and duration:
            pg.draw.rect(self.screen, ACCENT, (bar.x, bar.y, int(side * elapsed / duration), 4),
                         border_radius=2)
        self.paint_text(f'{self._time(elapsed)}  /  {self._time(duration)}', 22, y + 42,
                        font=self.small, color=MUTED)
        ready = self.track is not None and self.render_request is None
        self.button(pg.Rect(22, y + 69, 67, 35), 'Play', self.play if ready else None, primary=True)
        self.button(pg.Rect(95, y + 69, 66, 35), 'Stop',
                    self.stop if self.channel is not None else None)
        self.button(pg.Rect(22, y + 112, 139, 35), 'Open sound file…',
                    self.open_external if self.device_id else None, font=self.small)
        wav_rect = pg.Rect(22, y + 154, save_width, 35)
        self.button(wav_rect, 'Save as WAV…', self.export if ready else None)
        if has_original:
            original_rect = wav_rect.move(0, 42) if stack_exports else wav_rect.move(save_width + gap, 0)
            self.button(original_rect, SAVE_ORIGINAL_LABEL, self.export_original)
        if width - x >= 145:
            self._draw_guest_library(x, width - x - 22, height)

    def _draw_guest_library(self, x, width, height):
        pg = self.pg
        self.paint_text('Guest sound library', x, 113, width=width)
        if self.source is not None:
            self.paint_text(self.source.filename_label, x, 143, font=self.small, color=MUTED, width=width)
        self.button(pg.Rect(x, 165, 139, 33), 'Choose firmware…', self.choose_guest, font=self.small)
        row_top = 214
        self.visible = max(1, (height - row_top - 52) // 33)
        self.first = min(self.first, max(0, len(self.guest.rows) - self.visible))
        visible_rows, before, after = self.guest.page(self.first, self.visible)
        for index, track in enumerate(visible_rows):
            row = pg.Rect(x, row_top + 33 * index, width, 29)
            if isinstance(track, SoundGroup):
                pg.draw.rect(self.screen, PANEL, row, border_radius=4)
                self._draw_disclosure(row.x + 8, row.centery, not self.guest.is_collapsed(track))
                self.paint_text(track.name or 'Other sounds', row.x + 22, row.y + 5,
                                width=row.width - 28)
                self.buttons.append((row, lambda group=track: self.toggle_group(group)))
                continue
            pg.draw.rect(self.screen, PANEL, row, border_radius=4)
            if self.track is track:
                pg.draw.rect(self.screen, BORDER, row, 1, border_radius=4)
            indent = 22 if self.guest.has_headings else 10
            self.paint_text(track.name, row.x + indent, row.y + 7, font=self.small,
                            width=row.width - indent - 8, color=ACCENT if self.track is track else MUTED)
            self.buttons.append((row, lambda track=track: self.select(track)))
        if len(self.guest.rows) > self.visible:
            count = sum(not isinstance(row, SoundGroup) for row in self.guest.rows)
            label = f'{before + 1}–{after} of {count}' if before < after else f'{count} sounds'
            self.paint_text(label, x, height - 48, font=self.small, color=MUTED, width=width)

    def toggle_group(self, group):
        self.guest.toggle(group)
        self._reveal_group(group)

    def _reveal_group(self, group):
        row = next((index for index, item in enumerate(self.guest.rows) if item is group), None)
        if row is not None and (row < self.first or row >= self.first + self.visible):
            self.first = row
        self.dirty = True

    def _draw_disclosure(self, x, y, expanded):
        if expanded:
            points = ((x, y - 2), (x + 8, y - 2), (x + 4, y + 4))
        else:
            points = ((x, y - 4), (x, y + 4), (x + 6, y))
        self.pg.draw.polygon(self.screen, MUTED, points)

    def close(self):
        self.stop()
        super().close()


def main(argv, *, only_device=None):
    parser = argparse.ArgumentParser(prog='ogygia --player', description=f'Open the {APP_NAME} {MEDIA_PLAYER_LABEL}')
    models = tuple(device_id for device_id in player_devices() if only_device in (None, device_id))
    parser.add_argument('model', nargs='?', choices=models)
    parser.add_argument('firmware', nargs='?', type=Path)
    parser.add_argument('--firmware-directory', type=Path, help='directory to scan for available devices')
    parser.add_argument('--screen-palette', choices=(DEVICE_DEFAULT, *SCREEN_PALETTES), help=argparse.SUPPRESS)
    parser.add_argument('--volume-handoff', help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    volume = receive_player_volume(args.volume_handoff) if args.volume_handoff else None
    firmware = args.firmware.resolve(strict=True) if args.firmware is not None else None
    if firmware is not None:
        _validate_source(firmware, args.model)
    directory = args.firmware_directory.resolve() if args.firmware_directory is not None else None
    return Player(args.model, firmware, volume, directory=directory, only_device=only_device,
                  palette=args.screen_palette).run()
