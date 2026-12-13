"""Independent graphical playback for external files and native sound libraries."""

import argparse
from pathlib import Path
from time import monotonic

from . import APP_NAME
from .device_definition import get_device_definition, load_device_entrypoint, select_firmware_device
from .firmware_preview import read_device_preview
from .host_actions import MEDIA_PLAYER_LABEL, choose_firmware, choose_player_file, receive_player_volume
from .library_window import ACCENT, BORDER, INSET, MUTED, PANEL, LibraryWindow
from .player_media import guest_tracks, open_track, player_devices, render_track, save_wav


def _validate_source(path, device_id):
    if 'media_validate' in get_device_definition(device_id).entrypoints:
        load_device_entrypoint(device_id, 'media_validate')(path)
    else:
        select_firmware_device(path, device_id)


class Player(LibraryWindow):
    player_menus = True

    def __init__(self, device_id, firmware=None, volume=None):
        definition = get_device_definition(device_id)
        model = definition.display_name
        self.extensions = definition.media_extensions
        if not self.extensions:
            raise ValueError('No Media Player is available for this phone.')
        super().__init__(f'{APP_NAME} {MEDIA_PLAYER_LABEL} · {model}', (870, 620))
        self.device_id = device_id
        self.model = model
        self.firmware = firmware
        self.volume = volume
        self.preview = None
        self.guest = ()
        self.track = None
        self.clip = None
        self.first = 0
        self.visible = 1
        self.loading = False
        self.rendering = False
        self.channel = None
        self.sound = None
        self.started = 0
        if firmware is not None:
            self.load_guest()

    def load_guest(self):
        firmware, volume = self.firmware, self.volume
        self.preview = None
        self.default_palette = None
        self.guest = ()
        self.first = 0
        self.loading = True
        self.set_status('Reading phone sounds…')

        def cover(value, error):
            if firmware == self.firmware:
                self.preview = value
                self.default_palette = value.default_palette if value is not None else None

        def tracks(value, error):
            if firmware != self.firmware:
                return
            self.loading = False
            if error:
                self.set_status(error)
                return
            self.guest = tuple(sorted(value, key=lambda row: row.name.casefold()))
            self.set_status('' if value else 'No supported guest sounds were found in this image.')

        self.background(lambda: read_device_preview(firmware, self.device_id), cover)
        self.background(lambda: guest_tracks(self.device_id, firmware, volume), tracks)

    def choose_guest(self):
        path = choose_firmware()
        if path:
            candidate = Path(path).resolve(strict=True)
            _validate_source(candidate, self.device_id)
            self.firmware, self.volume = candidate, None
            self.select(None)
            self.load_guest()

    def open_external(self):
        source = choose_player_file(self.extensions)
        if source:
            self.select(open_track(source, self.device_id))

    def select(self, track):
        self.stop()
        self.track, self.clip = track, None
        self.set_status('')

    def _use_clip(self, action):
        if self.track is None or self.rendering:
            return
        if self.clip is not None:
            action(self.clip)
            return
        track, firmware = self.track, self.firmware
        self.rendering = True
        self.set_status('Rendering audio…')

        def complete(clip, error):
            self.rendering = False
            if self.track is not track:
                return
            if error:
                self.set_status(error)
            else:
                self.clip = clip
                self.set_status('')
                self.invoke(lambda: action(clip))
        self.background(lambda: render_track(self.device_id, track, firmware), complete)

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
        track = self.track
        destination = choose_player_file((), wav_name=Path(track.name).stem + '.wav')
        if not destination:
            return

        def save(clip):
            save_wav(clip, destination, protected=(track.path, self.firmware))
            self.set_status(f'Saved {destination}')
        self._use_clip(save)

    def menus(self):
        available = self.track is not None and not self.rendering
        return {'File': [('Open sound file…', self.open_external),
                         ('Open guest sound library…', self.choose_guest),
                         ('Save as WAV…', self.export if available else None),
                         (f'Close {MEDIA_PLAYER_LABEL}', lambda: setattr(self, 'closed', True))],
                'Playback': [('Play', self.play if available else None),
                             ('Stop', self.stop if self.channel is not None else None)],
                'Screen': ()}

    def key(self, event):
        pg = self.pg
        if event.key in (pg.K_SPACE, pg.K_RETURN, pg.K_KP_ENTER):
            self.invoke(self.stop if self.channel is not None else self.play)
        elif event.key == pg.K_o and event.mod & pg.KMOD_CTRL:
            self.invoke(self.open_external)
        elif event.key in (pg.K_UP, pg.K_DOWN) and self.guest:
            found = next((index for index, row in enumerate(self.guest) if row is self.track), -1)
            index = min(len(self.guest) - 1, max(0, found + (1 if event.key == pg.K_DOWN else -1)))
            self.select(self.guest[index])
            if index < self.first:
                self.first = index
            elif index >= self.first + self.visible:
                self.first = index - self.visible + 1

    def scroll(self, amount):
        self.first = min(max(0, self.first + amount), max(0, len(self.guest) - self.visible))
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

    def draw(self):
        pg = self.pg
        width, height = self.screen.get_size()
        side = min(302, max(182, width // 3))
        x = side + 47
        self.paint_text(self.model, 22, 58, font=self.large, width=width - 44)
        cover = pg.Rect(22, 110, side, min(248, max(70, height - 272)))
        pg.draw.rect(self.screen, INSET, cover, border_radius=8)
        if self.preview:
            self.artwork(self.preview, cover.inflate(-24, -24))
        else:
            self.paint_text(MEDIA_PLAYER_LABEL, cover.centerx - self.large.size(MEDIA_PLAYER_LABEL)[0] // 2,
                            cover.centery - 15, font=self.large, color=MUTED)
        name = self.track.name if self.track else 'Choose a sound'
        y = cover.bottom + 14
        self.paint_text(name, 22, y, width=side)
        elapsed = min(monotonic() - self.started, self.clip.duration) if self.channel else 0
        duration = self.clip.duration if self.clip else 0
        bar = pg.Rect(22, y + 29, side, 4)
        pg.draw.rect(self.screen, PANEL, bar, border_radius=2)
        if elapsed and duration:
            pg.draw.rect(self.screen, ACCENT, (bar.x, bar.y, int(side * elapsed / duration), 4),
                         border_radius=2)
        self.paint_text(f'{self._time(elapsed)}  /  {self._time(duration)}', 22, y + 42,
                        font=self.small, color=MUTED)
        ready = self.track is not None and not self.rendering
        self.button(pg.Rect(22, y + 69, 67, 35), 'Play', self.play if ready else None, primary=True)
        self.button(pg.Rect(95, y + 69, 66, 35), 'Stop',
                    self.stop if self.channel is not None else None)
        self.button(pg.Rect(22, y + 112, 139, 35), 'Save as WAV…', self.export if ready else None)
        if width - x < 145:
            return
        self.paint_text('Guest sound library', x, 113, width=width-x-22)
        if self.firmware is not None:
            self.paint_text(self.firmware.name, x, 143, font=self.small, color=MUTED, width=width-x-22)
        self.button(pg.Rect(x, 165, 139, 33), 'Open file…', self.open_external)
        self.button(pg.Rect(x, 204, 139, 33), 'Choose firmware…', self.choose_guest)
        row_top = 253
        row_width = width - x - 22
        self.visible = max(1, (height - row_top - 52) // 33)
        self.first = min(self.first, max(0, len(self.guest) - self.visible))
        for index, track in enumerate(self.guest[self.first:self.first + self.visible]):
            row = pg.Rect(x, row_top + 33 * index, row_width, 29)
            pg.draw.rect(self.screen, PANEL, row, border_radius=4)
            if self.track is track:
                pg.draw.rect(self.screen, BORDER, row, 1, border_radius=4)
            self.paint_text(track.name, row.x + 10, row.y + 7, font=self.small,
                            width=row_width - 18, color=ACCENT if self.track is track else MUTED)
            self.buttons.append((row, lambda track=track: self.select(track)))
        if len(self.guest) > self.visible:
            label = f'{self.first + 1}–{self.first + self.visible} of {len(self.guest)}'
            self.paint_text(label, x, height - 48, font=self.small, color=MUTED)

    def close(self):
        self.stop()
        super().close()


def main(argv, *, only_device=None):
    parser = argparse.ArgumentParser(prog='ogygia --player', description=f'Open the {APP_NAME} {MEDIA_PLAYER_LABEL}')
    models = tuple(device_id for device_id in player_devices() if only_device in (None, device_id))
    parser.add_argument('model', choices=models)
    parser.add_argument('firmware', nargs='?', type=Path)
    parser.add_argument('--volume-handoff', help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    volume = receive_player_volume(args.volume_handoff) if args.volume_handoff else None
    firmware = args.firmware.resolve(strict=True) if args.firmware is not None else None
    if firmware is not None:
        _validate_source(firmware, args.model)
    return Player(args.model, firmware, volume).run()
