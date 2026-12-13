"""Host menu and Player coverage with SDL's dummy video and audio drivers."""

import os
from pathlib import Path
from time import monotonic, sleep
import wave

import pytest

from phoneemu import dashboard, host_actions, player
from phoneemu.firmware_preview import FirmwarePreview
from phoneemu.menu_bar import ACTIVE_TAB, CHROME, MENU_BORDER, MENU_CHROME, MENU_HEIGHT
from phoneemu.player_media import guest_tracks, open_track, render_track, save_wav
from phoneemu.screen_palettes import DEVICE_DEFAULT


@pytest.fixture
def sdl(monkeypatch, tmp_path):
    pg = pytest.importorskip('pygame')
    monkeypatch.setenv('SDL_VIDEODRIVER', 'dummy')
    monkeypatch.setenv('SDL_AUDIODRIVER', 'dummy')
    monkeypatch.setenv('LOCALAPPDATA', str(tmp_path / 'appdata'))
    yield pg
    pg.quit()


def wait_for(window, ready):
    deadline = monotonic() + 15
    while not ready() and monotonic() < deadline:
        window.update()
        sleep(0.01)
    assert ready(), window.status


def test_dashboard_uses_screen_menu_and_launches_selected_rom(sdl, monkeypatch, tmp_path):
    firmware = tmp_path / 'phone.bif'
    firmware.touch()
    card = dashboard.FirmwareCard(firmware, 'lg-w5200', 'LG W5200', None)
    monkeypatch.setattr(dashboard, 'inspect_card', lambda path, **kw: card)
    launched = []
    monkeypatch.setattr(dashboard, 'launch_firmware', lambda path, **kw: launched.append((path, kw)))
    players = []
    monkeypatch.setattr(dashboard, 'launch_player', lambda device, path: players.append((device, path)))
    links = []
    monkeypatch.setattr(dashboard, 'open_help_link', lambda name: links.append(name) or True)
    window = dashboard.Dashboard(tmp_path)
    try:
        wait_for(window, lambda: not window.loading)
        window.draw()
        window.draw_menus()

        def click(rect):
            window.dispatch(sdl.event.Event(sdl.MOUSEBUTTONDOWN, button=1, pos=rect.center))
            window.draw_menus()

        assert tuple(window.menu_tabs) == ('File', 'Screen', 'Media Player', 'Help')
        assert window.screen.get_at((0, 0)) == sdl.Color(MENU_CHROME)
        assert window.screen.get_at((0, MENU_HEIGHT - 1)) == sdl.Color(MENU_BORDER)
        file_labels = [row[0] for row in window.menus()['File']]
        assert 'Return to dashboard' not in file_labels
        assert all('Media Player' not in label for label in file_labels)
        assert [label for label, _ in window.menus()['Media Player']] == ['LG W5200']
        click(window.menu_tabs['Media Player'])
        click(window.menu_rows[0][0])
        assert players == [('lg-w5200', firmware)]
        assert not window.closed
        click(window.menu_tabs['Screen'])
        tab = window.menu_tabs['Screen']
        assert window.screen.get_at((tab.centerx, tab.bottom - 5)) == sdl.Color(ACTIVE_TAB)
        click(window.palette_menu.buttons['green'])
        assert window.palette == 'green'
        assert window.menu == 'Screen'
        click(window.palette_menu.buttons[DEVICE_DEFAULT])
        assert window.palette == DEVICE_DEFAULT
        click(window.menu_tabs['Help'])
        click(window.menu_rows[0][0])
        assert links == ['wiki']
        window.dispatch(sdl.event.Event(sdl.KEYDOWN, key=sdl.K_RETURN))
        assert window.closed
        assert launched == [(firmware, dict(library_directory=tmp_path))]
    finally:
        window.close()


def test_dashboard_previews_and_remembers_palettes_like_the_phone_window(sdl, tmp_path):
    from PIL import Image

    window = dashboard.Dashboard(tmp_path)
    try:
        mono = FirmwarePreview('lg-w5200', Image.new('L', (1, 1), 255), True, 'lg-blue')
        other = FirmwarePreview('alcatel-ot715', mono.image, True, 'ot715-blue')
        rgb = FirmwarePreview('alcatel-ot756', Image.new('RGB', (1, 1), (13, 27, 85)), False)
        rect = sdl.Rect(600, 350, 20, 20)

        def color(preview):
            window.artwork(preview, rect)
            return tuple(window.screen.get_at(rect.center))[:3]

        def key(value):
            window.dispatch(sdl.event.Event(sdl.KEYDOWN, key=value))

        def mouse(event_type, pos):
            window.dispatch(sdl.event.Event(event_type, pos=pos, button=1))

        window.select_menu('Screen')
        window.draw_menus()
        assert color(mono) == (170, 224, 244)
        assert color(other) == (117, 159, 239)
        green = window.palette_menu.buttons['green']
        mouse(sdl.MOUSEMOTION, green.center)
        assert color(mono) == color(other) == (177, 207, 112)
        assert color(rgb) == (13, 27, 85)
        assert not window.palette_path.exists()
        mouse(sdl.MOUSEMOTION, rect.center)
        assert color(mono) == (170, 224, 244)
        mouse(sdl.MOUSEBUTTONDOWN, green.center)
        assert window.menu == 'Screen'
        key(sdl.K_RIGHT)
        assert window.palette_preview == 'grayscale'
        assert color(mono) == (255, 255, 255)
        key(sdl.K_ESCAPE)
        assert window.menu is None
        assert color(mono) == (177, 207, 112)
        window.select_menu('Screen')
        key(sdl.K_RIGHT)
        key(sdl.K_RETURN)
        assert window.palette == 'grayscale'
        assert window.menu == 'Screen'
        assert window.palette_path.read_text().strip() == 'grayscale'
    finally:
        window.close()

    restored = dashboard.Dashboard(tmp_path)
    try:
        assert restored.palette == 'grayscale'
    finally:
        restored.close()


def test_dashboard_shows_media_menu_only_for_detected_firmware(sdl, monkeypatch, tmp_path):
    (tmp_path / 'unknown.bin').touch()
    window = dashboard.Dashboard(tmp_path)
    try:
        wait_for(window, lambda: not window.loading)
        window.draw_menus()
        assert tuple(window.menu_tabs) == ('File', 'Screen', 'Help')
        locked = tmp_path / 'locked.bin'
        unlocked = tmp_path / 'unlocked.7z'
        locked.touch()
        unlocked.touch()
        cards = {
            locked: dashboard.FirmwareCard(locked, 'alcatel-ot208', 'Alcatel OT-208', None, 'Locked'),
            unlocked: dashboard.FirmwareCard(unlocked, 'alcatel-ot208', 'Alcatel OT-208', None, 'Unlocked'),
        }
        monkeypatch.setattr(dashboard, 'inspect_card', lambda path, **kw: cards.get(path))
        launches = []
        monkeypatch.setattr(dashboard, 'launch_player', lambda device, path: launches.append((device, path)))
        window.refresh()
        wait_for(window, lambda: not window.loading)
        shown = []
        monkeypatch.setattr(window, 'paint_text', lambda label, *args, **kwargs: shown.append(label))
        window.draw()
        assert f'Locked · {locked.name}' in shown
        assert f'Unlocked · {unlocked.name}' in shown
        menu = window.menus()['Media Player']
        assert [label for label, _ in menu] == ['Alcatel OT-208 · Locked', 'Alcatel OT-208 · Unlocked']
        for _, launch in menu:
            launch()
        assert launches == [('alcatel-ot208', locked), ('alcatel-ot208', unlocked)]
        window.select_menu('Media Player')
        locked.unlink()
        unlocked.unlink()
        window.refresh()
        wait_for(window, lambda: not window.loading)
        window.draw_menus()
        assert window.menu is None
        assert 'Media Player' not in window.menu_tabs
    finally:
        window.close()


@pytest.mark.parametrize('variable,variant', [
    ('OT208_FIRMWARE', 'Locked'),
    ('OT208_UNLOCKED_FIRMWARE', 'Unlocked'),
])
def test_dashboard_identifies_ot208_variant_from_firmware(variable, variant):
    if variable not in os.environ:
        pytest.skip(f'Set {variable} to the external firmware source')
    path = Path(os.environ[variable])
    card = dashboard.inspect_card(path)
    assert (card.device_id, card.variant, card.path) == ('alcatel-ot208', variant, path)
    assert card.preview is not None


def test_player_plays_and_exports_the_same_model_audio(sdl, monkeypatch, tmp_path):
    midi = tmp_path / 'sample.MID'
    events = bytes.fromhex('00c0730090457f7880450000ff2f00')
    midi.write_bytes(bytes.fromhex('4d54686400000006000000010078')
                     + b'MTrk' + len(events).to_bytes(4, 'big') + events)
    wav = tmp_path / 'sample.wav'
    monkeypatch.setattr(player, 'choose_player_file',
                        lambda *args, **kwargs: str(wav if kwargs else midi))
    window = player.Player('alcatel-ot208')
    try:
        window.draw_menus()
        assert window.screen.get_at((0, 0)) == sdl.Color(CHROME)
        assert sdl.display.get_caption()[0].startswith('Ogygia Media Player')
        window.open_external()
        assert window.track.name == 'sample.MID'
        window.play()
        wait_for(window, lambda: window.clip is not None)
        assert window.channel is not None
        window.stop()
        assert window.channel is None
        window.export()
        with wave.open(str(wav), 'rb') as capture:
            assert (capture.getnchannels(), capture.getsampwidth(), capture.getframerate()) == (1, 2, 22050)
            assert capture.readframes(capture.getnframes()) == window.clip.pcm
        with pytest.raises(ValueError, match='preserve the input'):
            save_wav(window.clip, midi, protected=(midi,))
    finally:
        window.close()


def test_volume_handoff_launches_a_separate_process_and_is_consumed(tmp_path, monkeypatch):
    from ot756.sound_inspection import SECTOR_SIZE, SECTORS

    commands = []
    monkeypatch.setattr(host_actions.tempfile, 'gettempdir', lambda: str(tmp_path))
    monkeypatch.setattr(host_actions.subprocess, 'Popen', lambda command: commands.append(command))
    data = bytes(SECTOR_SIZE * SECTORS)
    host_actions.launch_player('alcatel-ot756', volume=data)
    assert commands[0][-4:-1] == ['--player', 'alcatel-ot756', '--volume-handoff']
    assert host_actions.receive_player_volume(commands[0][-1]) == data
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize('env,device,magic', [
    ('W5200_FIRMWARE', 'lg-w5200', b'MMMD'),
    ('OT715_FIRMWARE', 'alcatel-ot715', b'.VOX'),
    ('OT715_FIRMWARE', 'alcatel-ot715', b'.SEQ'),
    ('OT715_FIRMWARE', 'alcatel-ot715', b'.IAL'),
    ('OT756_FIRMWARE', 'alcatel-ot756', b'MThd'),
    ('OT756_FIRMWARE', 'alcatel-ot756', b'RIFF'),
    ('OT208_FIRMWARE', 'alcatel-ot208', b'MThd'),
    ('OT208_UNLOCKED_FIRMWARE', 'alcatel-ot208', b'MThd'),
])
def test_guest_sound_can_be_rendered_and_opened_as_an_external_file(env, device, magic, tmp_path):
    if env not in os.environ:
        pytest.skip(f'Set {env} to the external firmware source')
    if magic == b'.VOX':
        from ot715.vox_codec import _load_library
        try:
            _load_library()
        except OSError as error:
            pytest.skip(str(error))
    source = Path(os.environ[env])
    candidates = (track for track in guest_tracks(device, source) if track.data.startswith(magic))
    track = next(candidates)
    rendered = render_track(device, track, source)
    assert rendered.duration > 0 and any(rendered.pcm)
    path = tmp_path / track.name
    path.write_bytes(track.data)
    assert render_track(device, open_track(path, device), source) == rendered



def test_ot756_player_reads_a_changed_committed_guest_filename():
    from struct import unpack_from
    from ot756.sound_inspection import DIRECTORY_BLOCK, SECTORS, SECTOR_SIZE, SOUND_DIRECTORY, _Volume

    source = os.environ.get('OT756_FIRMWARE')
    if source is None:
        pytest.skip('Set OT756_FIRMWARE to the external firmware source')
    firmware = Path(source)
    raw = firmware.read_bytes()
    volume = _Volume(raw)
    directories, _ = volume.read(DIRECTORY_BLOCK)
    directory = next(directories[i:i+92] for i in range(0, len(directories)-91, 92)
                     if directories[i+30:i+92].split(b'\0', 1)[0] == SOUND_DIRECTORY.encode())
    table_id = unpack_from('<H', directory)[0]
    table, extents = volume.read(table_id)
    files = volume.files()
    index = next(index for index, row in enumerate(files)
                 if row['payload'] and row['payload'].startswith(b'MThd'))
    offset = index * 76 + 30
    assert table[offset:offset + len(files[index]['name'])] == files[index]['name'].encode()
    selected = bytearray(raw[:SECTORS * SECTOR_SIZE])
    new_name = b'Player snapshot.mid'
    for extent in extents:
        start = extent['payload']
        size = extent['units'] * 32
        if offset + 46 <= size:
            selected[start+offset:start+offset+46] = new_name.ljust(46, b'\0')
            break
        offset -= size
    else:
        pytest.fail('Selected name did not fit in a native allocation span')
    tracks = guest_tracks('alcatel-ot756', firmware, bytes(selected))
    track = next(item for item in tracks if item.name == new_name.decode())
    assert track.data == files[index]['payload']
    assert render_track('alcatel-ot756', track, firmware).duration > 0
