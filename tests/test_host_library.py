"""Host menu and Player coverage with SDL's dummy video and audio drivers."""

from collections import Counter
import json
import os
from pathlib import Path
from time import monotonic, sleep
from types import SimpleNamespace
from unittest.mock import Mock
import wave

from PIL import Image
import pytest

from phoneemu import dashboard, firmware_library, host_actions, player
from phoneemu.dashboard_launch import (GATEWAY_SETTINGS, launch_arguments, launch_settings,
                                       save_launch_settings, selected_values)
from phoneemu.firmware_library import FirmwareSource
from phoneemu.firmware_preview import FirmwarePreview
from phoneemu.host_startup import start_host_window
from phoneemu.library_window import PANEL, LibraryWindow
from phoneemu.menu_bar import ACTIVE_TAB, CHROME, MENU_BORDER, MENU_CHROME, MENU_HEIGHT, status_strip_rect
from phoneemu.player_media import (AudioClip, GuestCatalogue, SoundGroup, Track, guest_tracks, open_track,
                                   render_track, save_original, save_wav)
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
    card = FirmwareSource(firmware, 'lg-w5200', 'LG W5200', 2002)
    monkeypatch.setattr(firmware_library, 'identify_firmware', lambda path, **kw: card)
    monkeypatch.setattr(dashboard, 'read_device_preview', lambda *args: None)
    launched = []
    monkeypatch.setattr(dashboard, 'launch_firmware', lambda path, **kw: launched.append((path, kw)))
    players = []
    monkeypatch.setattr(dashboard, 'launch_player', lambda *args, **kw: players.append((args, kw)))
    links = []
    monkeypatch.setattr(host_actions, 'open_help_link', lambda name: links.append(name) or True)
    window = dashboard.Dashboard(tmp_path)
    try:
        wait_for(window, lambda: not window.loading)
        window.draw()
        window.draw_status()
        window.draw_menus()
        controls = {action: rect for rect, action in window.buttons}
        assert window.open_firmware not in controls
        primary_fill = sdl.Color('#3f6667')
        for action in (window.choose_directory, window.launch_selected):
            rect = controls[action]
            assert window.screen.get_at((rect.x + 8, rect.y + 8)) == primary_fill
            assert window.screen.get_at(rect.midtop) == primary_fill
        settings = controls[window.edit_launch_settings]
        assert window.screen.get_at((settings.x + 8, settings.y + 8)) == sdl.Color(PANEL)
        footer = window.screen.subsurface((0, window.screen.get_height() - 29, window.screen.get_width(), 29))
        assert bytes((166, 172, 181)) in sdl.image.tobytes(footer, 'RGB')

        def click(rect):
            window.dispatch(sdl.event.Event(sdl.MOUSEBUTTONDOWN, button=1, pos=rect.center))
            window.draw_menus()

        assert tuple(window.menu_tabs) == ('File', 'Screen', 'Media Player', 'Help')
        assert window.screen.get_at((0, 0)) == sdl.Color('#26303d')
        assert window.screen.get_at((0, MENU_HEIGHT - 1)) == sdl.Color(MENU_BORDER)
        file_labels = [row[0] for row in window.menus()['File']]
        assert file_labels[:2] == ['Open firmware folder…', 'Open firmware file…']
        assert 'Return to dashboard' not in file_labels
        assert all('Media Player' not in label for label in file_labels)
        assert [label for label, _ in window.menus()['Media Player']] == ['Open Media Player…']
        click(window.menu_tabs['Media Player'])
        click(window.menu_rows[0][0])
        assert players == [(('lg-w5200', firmware), dict(library_directory=tmp_path, palette=None))]
        assert not window.closed
        click(window.menu_tabs['Screen'])
        tab = window.menu_tabs['Screen']
        assert window.screen.get_at((tab.centerx, tab.bottom - 5)) == sdl.Color(ACTIVE_TAB)
        other = window.menu_tabs['File']
        assert window.screen.get_at((other.centerx, other.bottom - 5)) == sdl.Color(MENU_CHROME)
        click(window.palette_menu.buttons['green'])
        assert window.palette == 'green'
        assert window.menu == 'Screen'
        click(window.palette_menu.buttons[DEVICE_DEFAULT])
        assert window.palette == DEVICE_DEFAULT
        click(window.palette_menu.buttons['one-day'])
        click(window.menu_tabs['Media Player'])
        click(window.menu_rows[0][0])
        assert players[-1] == (('lg-w5200', firmware), dict(library_directory=tmp_path, palette='one-day'))
        click(window.menu_tabs['Help'])
        click(window.menu_rows[0][0])
        assert links == ['wiki']
        click(window.menu_tabs['Help'])
        click(window.menu_rows[-1][0])
        window.draw_about()
        assert window.about_palette == 'one-day' and window.about_logo.rect is not None
        colors = sdl.image.tobytes(window.screen, 'RGB')
        assert bytes((166, 172, 181)) in colors  # Shared gray heart in About.
        assert 'LG W5200' in window.about[1]
        window.dispatch(sdl.event.Event(sdl.KEYDOWN, key=sdl.K_RETURN))
        assert window.about is None and not window.closed
        window.dispatch(sdl.event.Event(sdl.KEYDOWN, key=sdl.K_RETURN))
        assert window.closed
        assert launched == [(firmware, dict(library_directory=tmp_path, arguments=[]))]
    finally:
        window.close()


@pytest.mark.parametrize('size,minimum,stacked', [
    ((914, 674), 400, True), ((440, 560), 270, True), ((770, 340), 150, False),
])
def test_about_logo_fits_without_squeezing_details_or_showing_a_dark_badge(sdl, size, minimum, stacked):
    window = LibraryWindow('Ogygia', size)
    try:
        window.show_about()
        window.draw_about()
        artwork = window.about_logo.rect
        assert artwork.height >= minimum and window.screen.get_rect().contains(artwork)
        assert window.about_logo._landscape.get_size() == window.about_logo._lcd_rect(artwork).size
        assert window.about_scroll_limit == 0
        if stacked:
            assert artwork.centerx == window.screen.get_rect().centerx
            assert artwork.bottom + 18 < window.about_close.top
        else:
            assert artwork.right < window.screen.get_rect().centerx
        # The dark area alongside the lower handset is transparent in About.
        assert window.screen.get_at((artwork.left + artwork.width // 8,
                                     artwork.top + artwork.height * 2 // 3)) == sdl.Color(38, 48, 61)
    finally:
        window.close()


def test_right_click_opens_settings_for_the_clicked_firmware(sdl, monkeypatch, tmp_path):
    lg = FirmwareSource(tmp_path / 'lg.bif', 'lg-w5200', 'LG W5200', 2002)
    alcatel = FirmwareSource(tmp_path / 'ot756.bin', 'alcatel-ot756', 'Alcatel OT-756', 2004)
    monkeypatch.setattr(dashboard, 'discover_firmware', lambda *args, **kwargs: ([lg, alcatel], 0))
    monkeypatch.setattr(dashboard, 'read_device_preview', lambda *args: None)
    launched = []
    monkeypatch.setattr(dashboard, 'launch_firmware', lambda path, **kwargs: launched.append(path))
    window = dashboard.Dashboard(tmp_path)
    try:
        wait_for(window, lambda: not window.loading)
        window.draw()
        assert window.selected_card() == lg
        assert window.editing_launch is None

        window.dispatch(sdl.event.Event(sdl.MOUSEBUTTONDOWN, button=3, pos=(1, 120)))
        assert window.editing_launch is None
        rect, _ = window.card_rects[1]
        window.dispatch(sdl.event.Event(sdl.MOUSEBUTTONDOWN, button=3, pos=rect.center))
        assert window.selected_card() == alcatel
        assert window.editing_launch[0] == alcatel
        assert window.editing_launch[1] == launch_settings(alcatel) + GATEWAY_SETTINGS
        assert not launched and not window.closed

        window.dispatch(sdl.event.Event(sdl.KEYDOWN, key=sdl.K_ESCAPE))
        window.buttons.clear()
        window.draw()
        window.dispatch(sdl.event.Event(sdl.MOUSEBUTTONDOWN, button=1, pos=rect.center))
        assert launched == [alcatel.path]
    finally:
        window.close()


def test_dashboard_saves_and_reloads_model_launch_overrides(sdl, monkeypatch, tmp_path):
    image = tmp_path / 'ot756.bin'
    image.touch()
    card = FirmwareSource(image, 'alcatel-ot756', 'Alcatel OT-756')
    monkeypatch.setattr(firmware_library, 'identify_firmware', lambda path, **kw: card)
    monkeypatch.setattr(dashboard, 'read_device_preview', lambda *args: None)
    launches = []
    monkeypatch.setattr(dashboard, 'launch_firmware', lambda path, **kw: launches.append((path, kw)))
    window = dashboard.Dashboard(tmp_path)
    def key(window, code):
        window.dispatch(sdl.event.Event(sdl.KEYDOWN, key=code))
    try:
        wait_for(window, lambda: not window.loading)
        window.draw()
        settings = next(rect for rect, action in window.buttons if action == window.edit_launch_settings)
        window.dispatch(sdl.event.Event(sdl.MOUSEBUTTONDOWN, button=1, pos=settings.center))
        window.screen = sdl.display.set_mode((610, 470), sdl.RESIZABLE)
        window.buttons.clear()
        window.draw()
        assert all(window.screen.get_rect().contains(rect) for rect, _ in window.buttons)
        controls = {action: rect for rect, action in window.buttons}
        save = controls[window.apply_launch_settings]
        cancel = controls[window.close_launch_settings]
        assert window.screen.get_at(save.midtop) == sdl.Color(window.primary_button_colors[0])
        assert window.screen.get_at((cancel.x + 8, cancel.y + 8)) == sdl.Color(PANEL)
        for direction in (sdl.K_LEFT, sdl.K_LEFT, sdl.K_RIGHT, sdl.K_RIGHT, sdl.K_RIGHT):
            key(window, direction)
            key(window, sdl.K_DOWN)
        key(window, sdl.K_RETURN)
        assert window.editing_launch is None
    finally:
        window.close()

    reopened = dashboard.Dashboard(tmp_path)
    try:
        wait_for(reopened, lambda: not reopened.loading)
        key(reopened, sdl.K_F2)
        assert reopened.editing_launch[2] == {
            'sim': 'off', 'fast-nor': 'off', 'large-java-heap': 'on', 'startup-settings': 'original-always',
            'extra-openwave-heap': 'on',
            'enable-internet': False, 'wap-gateway': '127.0.0.1:9201', 'allow-nonloopback': False,
        }
        key(reopened, sdl.K_RIGHT)
        key(reopened, sdl.K_ESCAPE)
        key(reopened, sdl.K_RETURN)
        path, command = launches.pop()
        from ot756.cli import build_parser
        args = build_parser().parse_args([str(path), *command['arguments']])
        assert path == image and args.sim is False and args.fast_nor is False and args.large_java_heap is True
        assert args.startup_settings == 'original-always' and args.experimental_document_import is True
        assert args.extra_openwave_heap is True and not args.host_set
    finally:
        reopened.close()


def test_dashboard_html_import_is_available_with_a_stale_opt_out(tmp_path):
    from ot756.cli import build_parser

    source = FirmwareSource(tmp_path / 'ot756.bin', 'alcatel-ot756', 'Alcatel OT-756')
    settings = tmp_path / 'old-settings.json'
    settings.write_text('{"alcatel-ot756":{"experimental-document-import":"off"}}', encoding='utf-8')
    args = launch_arguments(settings, source)
    assert not args and build_parser().parse_args(args).experimental_document_import is True


def test_dashboard_ot715_sim_defaults_to_inserted_and_respects_saved_choices(tmp_path):
    source = FirmwareSource(tmp_path / 'ot715.dat', 'alcatel-ot715', 'Alcatel OT-715')
    path = tmp_path / 'launch-settings.json'
    sim = next(option for option in launch_settings(source) if option.name == 'sim')
    values = selected_values(path, source)
    assert dict(sim.choices)[values['sim']] == 'Dashboard default (Inserted)'
    assert launch_arguments(path, source) == ['--sim']

    for choice, flag in [('off', '--no-sim'), ('on', '--sim'), (None, '--sim')]:
        save_launch_settings(path, source, {**values, 'sim': choice})
        assert selected_values(path, source)['sim'] == choice
        assert launch_arguments(path, source) == [flag]


@pytest.mark.parametrize(('device_id', 'variant', 'names'), [
    ('lg-w5200', None, ('sim', 'startup-settings', 'screen_palette', 'enable-internet')),
    ('alcatel-ot715', None, ('sim', 'cyberpoint', 'startup-settings', 'screen_palette', 'enable-internet')),
    ('alcatel-ot756', None, ('sim', 'fast-nor', 'large-java-heap', 'extra-openwave-heap',
                            'startup-settings', 'enable-internet')),
    ('alcatel-ot208', 'Locked', ()),
    ('alcatel-ot208', 'Unlocked', ('sim', 'startup-settings')),
    ('alcatel-ot311', None, ('sim', 'startup-settings', 'screen_palette')),
])
def test_dashboard_offers_only_supported_launch_settings(device_id, variant, names):
    source = FirmwareSource(Path('firmware.bin'), device_id, device_id, variant=variant)
    assert tuple(option.name for option in launch_settings(source)) == names


@pytest.mark.parametrize('device_id', ('alcatel-ot756', 'alcatel-ot208'))
def test_dashboard_ignores_old_palette_choices_on_color_lcds(tmp_path, device_id):
    source = FirmwareSource(tmp_path / 'firmware.bin', device_id, device_id, variant='Unlocked')
    path = tmp_path / 'launch-settings.json'
    path.write_text(json.dumps({device_id: {'screen_palette': 'green'}}), encoding='utf-8')
    assert launch_arguments(path, source) == launch_arguments(tmp_path / 'missing.json', source)


def test_dashboard_opens_folder_before_launching_a_file(sdl, monkeypatch, tmp_path):
    folder = tmp_path / 'dumps'
    folder.mkdir()
    image = folder / 'phone.bif'
    card = FirmwareSource(image, 'lg-w5200', 'LG W5200')
    image.touch()
    monkeypatch.setattr(firmware_library, 'identify_firmware', lambda path, **kw: card)
    monkeypatch.setattr(dashboard, 'select_firmware_device', lambda path: (card.device_id, True))
    monkeypatch.setattr(dashboard, 'read_device_preview', lambda *args: None)
    monkeypatch.setattr(dashboard, 'choose_firmware_directory', lambda directory: folder)
    monkeypatch.setattr(dashboard, 'choose_firmware', lambda *, initial: image if initial == folder else None)
    launched = []
    monkeypatch.setattr(dashboard, 'launch_firmware', lambda path, **kw: launched.append((path, kw)))
    window = dashboard.Dashboard(tmp_path)

    def click(rect):
        window.dispatch(sdl.event.Event(sdl.MOUSEBUTTONDOWN, button=1, pos=rect.center))

    try:
        wait_for(window, lambda: not window.loading)
        window.screen = sdl.display.set_mode((365, 540), sdl.RESIZABLE)
        window.draw()
        [(control, action)] = window.buttons
        assert action == window.choose_directory
        assert window.screen.get_at(control.midtop) == sdl.Color(window.primary_button_colors[0])
        click(control)
        wait_for(window, lambda: not window.loading)
        assert window.directory == folder and window.cards == [card]
        window.draw_menus()
        click(window.menu_tabs['File'])
        window.draw_menus()
        click(window.menu_rows[1][0])
        assert window.closed
        assert launched == [(image, dict(library_directory=folder, arguments=[]))]
    finally:
        window.close()


@pytest.mark.parametrize('device', ['lg-w5200', 'alcatel-ot715', 'alcatel-ot756'])
def test_dashboard_internet_checkbox_and_shared_gateway(sdl, monkeypatch, tmp_path, device):
    from phoneemu.wap_gateway import gateway_preference_path, load_gateway_preferences

    card = FirmwareSource(tmp_path / 'firmware.bin', device, device)
    default_args = ['--sim'] if device == 'alcatel-ot715' else []
    monkeypatch.setattr(dashboard, 'discover_firmware', lambda *args, **kwargs: ([card], 0))
    monkeypatch.setattr(dashboard, 'read_device_preview', lambda *args: None)
    window = dashboard.Dashboard(tmp_path)

    def key(code):
        window.dispatch(sdl.event.Event(sdl.KEYDOWN, key=code, mod=0))

    try:
        wait_for(window, lambda: not window.loading)
        key(sdl.K_F2)
        _, settings, values = window.editing_launch
        assert not values['enable-internet']
        assert values['wap-gateway'] == '127.0.0.1:9201'
        window.screen = sdl.display.set_mode((610, 470), sdl.RESIZABLE)
        window.draw()
        key(sdl.K_UP)  # Allow non-loopback
        key(sdl.K_UP)  # Gateway
        window.dispatch(sdl.event.Event(sdl.TEXTINPUT, text='[2001:db8::1]:9220'))
        key(sdl.K_UP)  # Enable Internet
        key(sdl.K_SPACE)
        key(sdl.K_RETURN)
        assert 'Allow remote gateways' in window.status
        assert window.editing_launch is not None
        assert launch_arguments(window.launch_settings_path, card) == default_args
        key(sdl.K_DOWN)
        key(sdl.K_SPACE)
        key(sdl.K_RETURN)
        assert window.editing_launch is None
        assert launch_arguments(window.launch_settings_path, card) == [*default_args, '--enable-internet']
        assert load_gateway_preferences(gateway_preference_path(device)) == ('[2001:db8::1]:9220', True)
        key(sdl.K_F2)
        assert window.editing_launch[2] == values
        for _ in range(len(settings) - 3):
            key(sdl.K_DOWN)
        key(sdl.K_SPACE)
        key(sdl.K_RETURN)
        assert launch_arguments(window.launch_settings_path, card) == default_args
        assert load_gateway_preferences(gateway_preference_path(device)) == ('[2001:db8::1]:9220', True)
        key(sdl.K_F2)
        key(sdl.K_UP)
        key(sdl.K_UP)
        window.draw()
        window.dispatch(sdl.event.Event(sdl.MOUSEBUTTONDOWN, button=1, pos=window.gateway_combo.arrow.center))
        window.draw()
        combo = window.gateway_combo
        assert tuple(combo.headers) == ('Loopback', '15pmm01.com', 'Custom')
        public_gateway = combo.directory.entries[0].address
        window.dispatch(sdl.event.Event(sdl.MOUSEBUTTONDOWN, button=1, pos=combo.rows[public_gateway].center))
        values = window.editing_launch[2]
        assert (values['wap-gateway'], values['allow-nonloopback']) == (public_gateway, True)
        assert load_gateway_preferences(gateway_preference_path(device)) == ('[2001:db8::1]:9220', True)
        window.dispatch(sdl.event.Event(sdl.MOUSEBUTTONDOWN, button=1, pos=combo.arrow.center))
        key(sdl.K_END)
        key(sdl.K_UP)
        assert 'invite-only' in combo.choices[combo.selected].title
        key(sdl.K_RETURN)
        values = window.editing_launch[2]
        assert (values['wap-gateway'], values['allow-nonloopback']) == ('wap.open.id.au:9201', True)
        window.dispatch(sdl.event.Event(sdl.MOUSEBUTTONDOWN, button=1, pos=combo.arrow.center))
        key(sdl.K_END)
        window.dispatch(sdl.event.Event(sdl.MOUSEBUTTONDOWN, button=1, pos=combo.rows[''].center))
        assert values['wap-gateway'] == '' and values['allow-nonloopback']
        window.dispatch(sdl.event.Event(sdl.TEXTINPUT, text='example.test'))
        key(sdl.K_RETURN)
        assert load_gateway_preferences(gateway_preference_path(device)) == ('example.test:9201', True)
    finally:
        window.close()


@pytest.mark.parametrize('width', (365, 914))
def test_dashboard_ot715_static_compatibility_follows_the_selected_model(sdl, monkeypatch, tmp_path, width):
    from phoneemu import wap_compatibility, wap_directory

    monkeypatch.setitem(wap_compatibility.OT715_COMPATIBILITY, '8.8.8.8:9201', False)
    cards = [FirmwareSource(tmp_path / 'ot715.bin', 'alcatel-ot715', 'OT-715'),
             FirmwareSource(tmp_path / 'ot756.bin', 'alcatel-ot756', 'OT-756')]
    monkeypatch.setattr(dashboard, 'discover_firmware', lambda *args, **kwargs: (cards, 0))
    monkeypatch.setattr(dashboard, 'read_device_preview', lambda *args: None)
    window = dashboard.Dashboard(tmp_path)
    try:
        wait_for(window, lambda: not window.loading)
        window.screen = sdl.display.set_mode((width, 674), sdl.RESIZABLE)
        window.gateway_combo.directory = wap_directory.GatewayDirectory(
            tmp_path / 'directory.json', clock=lambda: wap_directory._BUNDLED_AT)
        window.gateway_combo.directory.entries = (
            wap_directory.GatewayPreset('8.8.8.8', 9201, 'Fixture gateway', '', ''),)
        labels = []
        paint = window.paint_text
        monkeypatch.setattr(window, 'paint_text', lambda text, *args, **kwargs:
                            labels.append(text) or paint(text, *args, **kwargs))
        for index, device in enumerate(('alcatel-ot715', 'alcatel-ot756')):
            window.selected = index
            window.edit_launch_settings()
            _, options, values = window.editing_launch
            values['wap-gateway'], values['allow-nonloopback'] = '8.8.8.8:9201', True
            window.focus_launch_setting(next(i for i, option in enumerate(options) if option.name == 'wap-gateway'))
            labels.clear()
            window.draw()
            assert window.gateway_combo.device_id == device
            assert any('Incompatible with OT-715' in label for label in labels) == (index == 0)
            window.dispatch(sdl.event.Event(sdl.MOUSEBUTTONDOWN, button=1, pos=window.gateway_combo.arrow.center))
            window.draw()
            notes = window.gateway_combo.choices['8.8.8.8:9201'].notes
            assert ('Incompatible with OT-715' in notes) == (index == 0)
            if index == 0:
                sdl.image.save(window.screen, str(tmp_path / f'dashboard-compatibility-{width}.png'))
            window.gateway_combo.selected = '8.8.8.8:9201'
            window.gateway_combo.key(sdl.K_RETURN, 0, window.use_gateway_choice)
            assert values['wap-gateway'] == '8.8.8.8:9201'
            window.close_launch_settings()
    finally:
        window.close()


@pytest.mark.parametrize(('width', 'height'), [(7, 4), (10, 6)], ids=['fractional', 'integer'])
def test_preview_resizing_keeps_thin_strokes_even(sdl, width, height):
    from PIL import Image

    image = Image.new('RGB', (5, 3))
    image.paste('white', (2, 0, 3, 3))
    preview = FirmwarePreview('alcatel-ot208', image, False)
    window = LibraryWindow('Firmware preview', (320, 240))
    try:
        backdrop = (40, 60, 80)
        window.screen.fill(backdrop)
        area = sdl.Rect(30, 30, width, 16)
        window.artwork(preview, area)

        fitted = sdl.Rect(0, 0, width, height)
        fitted.center = area.center
        assert tuple(window.screen.get_at((area.centerx, fitted.top - 1)))[:3] == backdrop
        stroke = [window.screen.get_at((x, area.centery)).r for x in range(area.left, area.right)]
        if width == 7:
            assert stroke == stroke[::-1]
            assert stroke[3] > stroke[2] > 0
        else:
            assert stroke == [0, 0, 0, 0, 255, 255, 0, 0, 0, 0]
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
            locked: FirmwareSource(locked, 'alcatel-ot208', 'Alcatel OT-208', 2010, 'Locked'),
            unlocked: FirmwareSource(unlocked, 'alcatel-ot208', 'Alcatel OT-208', 2010, 'Unlocked'),
        }
        monkeypatch.setattr(firmware_library, 'identify_firmware', lambda path, **kw: cards.get(path))
        monkeypatch.setattr(dashboard, 'read_device_preview', lambda *args: None)
        launches = []
        monkeypatch.setattr(dashboard, 'launch_player', lambda *args, **kw: launches.append((args, kw)))
        window.refresh()
        wait_for(window, lambda: not window.loading)
        shown = []
        monkeypatch.setattr(window, 'paint_text', lambda label, *args, **kwargs: shown.append(label))
        window.draw()
        assert f'Locked · {locked.name}' in shown
        assert f'Unlocked · {unlocked.name}' in shown
        menu = window.menus()['Media Player']
        assert len(menu) == 1
        menu[0][1]()
        assert launches == [(('alcatel-ot208', locked), dict(library_directory=tmp_path, palette=None))]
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
    card = firmware_library.identify_firmware(path)
    assert (card.device_id, card.variant, card.path) == ('alcatel-ot208', variant, path)
    assert dashboard.read_device_preview(path, card.device_id) is not None


def test_player_plays_and_exports_the_same_model_audio(sdl, monkeypatch, tmp_path):
    midi = tmp_path / 'sample.MID'
    events = bytes.fromhex('00c0730090457f7880450000ff2f00')
    midi.write_bytes(bytes.fromhex('4d54686400000006000000010078')
                     + b'MTrk' + len(events).to_bytes(4, 'big') + events)
    wav = tmp_path / 'sample.wav'
    monkeypatch.setattr(player, 'choose_player_file',
                        lambda *args, **kwargs: str(wav if kwargs else midi))
    window = player.Player('alcatel-ot208', directory=tmp_path)
    try:
        window.draw_menus()
        assert window.screen.get_at((0, 0)) == sdl.Color(CHROME)
        window.select_menu('Playback')
        window.draw_menus()
        tab = window.menu_tabs['Playback']
        assert window.screen.get_at((tab.centerx, tab.bottom - 5)) == sdl.Color(ACTIVE_TAB)
        window.select_menu(None)
        assert sdl.display.get_caption()[0].startswith('Ogygia Media Player')
        window.open_external()
        assert window.track.name == 'sample.MID'
        window.draw()
        assert window.export_original not in [action for _, action in window.buttons]
        assert 'Save original…' not in dict(window.menus()['File'])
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


@pytest.mark.parametrize('size', [(870, 620), (365, 540)])
def test_player_saves_the_selected_guest_file_without_rendering(sdl, monkeypatch, tmp_path, size):
    import sys

    track = Track('Original sound.seq', b'.SEQ\x00binary sound data\xff')
    destination = tmp_path / track.name
    save_dialog = Mock(side_effect=['', str(destination)])
    monkeypatch.setitem(sys.modules, 'tkinter', SimpleNamespace(
        Tk=Mock, filedialog=SimpleNamespace(asksaveasfilename=save_dialog),
    ))
    monkeypatch.setattr(player, 'render_track', lambda *args: pytest.fail('Original export must not render audio'))
    window = player.Player('alcatel-ot715', directory=tmp_path)
    try:
        window.screen = sdl.display.set_mode(size, sdl.RESIZABLE)
        window.guest = GuestCatalogue((track,))
        window.draw()
        assert 'Save original…' not in dict(window.menus()['File'])
        assert window.export_original not in [action for _, action in window.buttons]
        window.select(track)
        window.buttons.clear()
        window.draw()
        window.draw_menus()
        controls = {action: rect for rect, action in window.buttons}
        original, wav = controls[window.export_original], controls[window.export]
        assert original.bottom < status_strip_rect(window.screen).top
        assert not original.collidelistall([rect for action, rect in controls.items()
                                           if action != window.export_original])
        if size[0] == 870:
            assert original.top == wav.top and original.left > wav.right
        else:
            assert original.left == wav.left and original.top > wav.bottom

        window.dispatch(sdl.event.Event(sdl.MOUSEBUTTONDOWN, button=1, pos=original.center))
        save_dialog.assert_called_once()
        assert not destination.exists()
        window.invoke(dict(window.menus()['File'])['Save original…'])
        assert save_dialog.call_args.kwargs['initialfile'] == track.name
        assert save_dialog.call_args.kwargs['defaultextension'] == '.seq'
        assert destination.read_bytes() == track.data
        assert window.clip is None and window.status == f'Saved {destination}'
    finally:
        window.close()


def test_original_export_preserves_firmware_inputs(tmp_path):
    firmware = tmp_path / 'scat.sca'
    firmware.write_bytes(b'firmware input')
    track = Track('Original.mid', b'MThd\x00')
    for protected in (firmware, tmp_path):
        with pytest.raises(ValueError, match='preserve the input'):
            save_original(track, firmware, protected=(protected,))
        assert firmware.read_bytes() == b'firmware input'


def test_player_notice_follows_selected_ot715_synthesis_format(sdl, monkeypatch, tmp_path):
    window = player.Player('alcatel-ot715', directory=tmp_path)
    try:
        labels = []
        monkeypatch.setattr(window, 'paint_text', lambda label, *args, **kwargs: labels.append(label))
        for signature, notice in ((b'.SEQ', 'Experimental SEQ synthesis'),
                                  (b'.IAL', 'Experimental IAL synthesis'),
                                  (b'.VOX', ''), (b'unknown', '')):
            labels.clear()
            # The selected decoder follows the header, including for renamed host files.
            window.select(Track('chosen.vox', signature))
            window.set_status('Playing')
            window.draw()
            assert window.track_notice.startswith(notice)
            assert ('Experimental' in ' '.join(labels)) is bool(notice)
            assert window.status == 'Playing'
        window.select_device('alcatel-ot756')
        window.select(Track('chosen.seq', b'.SEQ'))
        assert window.track_notice == ''
    finally:
        window.close()


def test_guest_catalogue_keeps_untagged_tracks_and_omits_headings_for_flat_libraries():
    unnamed = Track('Untagged.mid', b'MThd')
    ringtone = Track('Classic.mid', b'MThd', group='Ringtones')
    game = Track('Race.mid', b'MThd', group='Games')
    catalogue = GuestCatalogue(iter((unnamed, ringtone, game)))
    assert catalogue.groups == (SoundGroup('Ringtones', (ringtone,)),
                                SoundGroup('Games', (game,)), SoundGroup(None, (unnamed,)))
    assert catalogue.tracks == (ringtone, game, unnamed)
    assert catalogue.step(game, 1) == (unnamed, 5)
    assert catalogue.page(0, 3) == ((catalogue.groups[0], ringtone), 0, 1)
    assert catalogue.page(3, 3) == ((game, catalogue.groups[2], unnamed), 1, 3)

    catalogue.toggle(catalogue.groups[0])
    assert catalogue.rows == (catalogue.groups[0], catalogue.groups[1], game,
                              catalogue.groups[2], unnamed)
    assert catalogue.step(None, 1) == (game, 2)
    assert catalogue.step(ringtone, 1) == (game, 2)
    assert catalogue.step(game, -1) == (game, 2)
    assert catalogue.page(0, 3) == ((catalogue.groups[0], catalogue.groups[1], game), 0, 1)
    catalogue.toggle(catalogue.groups[1])
    catalogue.toggle(catalogue.groups[2])
    assert catalogue.step(game, 1) is None
    assert catalogue.page(0, 3) == (catalogue.groups, 0, 0)

    flat = GuestCatalogue((unnamed,))
    assert flat.page(0, 3) == ((unnamed,), 0, 1)
    assert GuestCatalogue().step(None, 1) is None


def test_player_browses_grouped_sounds_without_selecting_headings(sdl, monkeypatch, tmp_path):
    source = FirmwareSource(tmp_path / 'phone.dat', 'alcatel-ot715', 'Alcatel OT-715', 2002)
    alpha = Track('Alpha.seq', b'.SEQ', group='Ringtones')
    zulu = Track('Zulu.vox', b'.VOX', group='Ringtones')
    bonus = Track('Bonus.vox', b'.VOX', group='Games')
    race = Track('Race.vox', b'.VOX', group='Games')
    monkeypatch.setattr(player, 'discover_firmware', lambda *args, **kwargs: ([source], 0))
    monkeypatch.setattr(player, 'read_device_preview', lambda *args: None)
    monkeypatch.setattr(player, 'guest_tracks', lambda *args: (zulu, race, alpha, bonus))
    window = player.Player(directory=tmp_path)
    try:
        wait_for(window, lambda: bool(window.guest.tracks))
        window.screen = sdl.display.set_mode((365, 420), sdl.RESIZABLE)
        labels = []
        monkeypatch.setattr(window, 'paint_text',
                            lambda label, x, *args, **kwargs: labels.append(label) if x >= 191 else None)

        def visible_sounds():
            labels.clear()
            window.buttons.clear()
            window.draw()
            return labels[3:]

        assert visible_sounds() == ['Ringtones', 'Alpha.seq', 'Zulu.vox', '1–2 of 4']
        window.dispatch(sdl.event.Event(sdl.MOUSEBUTTONDOWN, button=1, pos=(202, 225)))
        assert window.guest.is_collapsed(window.guest.groups[0])
        assert window.track is None
        assert visible_sounds() == ['Ringtones', 'Games', 'Bonus.vox', 'Race.vox']
        window.dispatch(sdl.event.Event(sdl.MOUSEBUTTONDOWN, button=1, pos=(202, 225)))
        assert not window.guest.is_collapsed(window.guest.groups[0])
        for track in (alpha, zulu, bonus):
            window.dispatch(sdl.event.Event(sdl.KEYDOWN, key=sdl.K_DOWN, mod=0))
            assert window.track is track
        assert visible_sounds() == ['Alpha.seq', 'Zulu.vox', 'Games', 'Bonus.vox', '1–3 of 4']
        window.dispatch(sdl.event.Event(sdl.MOUSEWHEEL, y=-1))
        assert visible_sounds() == ['Zulu.vox', 'Games', 'Bonus.vox', 'Race.vox', '2–4 of 4']
        window.dispatch(sdl.event.Event(sdl.KEYDOWN, key=sdl.K_UP, mod=0))
        assert window.track is zulu
        window.dispatch(sdl.event.Event(sdl.KEYDOWN, key=sdl.K_LEFT, mod=0))
        assert window.guest.is_collapsed(window.guest.groups[0])
        assert window.track is zulu
        window.first = 0
        assert visible_sounds() == ['Ringtones', 'Games', 'Bonus.vox', 'Race.vox']
        window.dispatch(sdl.event.Event(sdl.KEYDOWN, key=sdl.K_DOWN, mod=0))
        assert window.track is bonus
        window.dispatch(sdl.event.Event(sdl.KEYDOWN, key=sdl.K_LEFT, mod=0))
        assert window.guest.is_collapsed(window.guest.groups[1])
        window.first = 0
        assert visible_sounds() == ['Ringtones', 'Games']
        window.dispatch(sdl.event.Event(sdl.KEYDOWN, key=sdl.K_RIGHT, mod=0))
        assert not window.guest.is_collapsed(window.guest.groups[1])
        window.first = 0
        assert visible_sounds() == ['Ringtones', 'Games', 'Bonus.vox', 'Race.vox']
    finally:
        window.close()


def test_dashboard_decodes_previews_in_release_order_and_keeps_selection(sdl, monkeypatch, tmp_path):
    sources = [
        FirmwareSource(tmp_path / 'a.bin', 'alcatel-ot208', 'Alcatel OT-208', 2010, 'Unlocked'),
        FirmwareSource(tmp_path / 'b.bin', 'alcatel-ot756', 'Alcatel OT-756', 2004),
        FirmwareSource(tmp_path / 'c.bif', 'lg-w5200', 'LG W5200', 2002),
        FirmwareSource(tmp_path / 'd.dat', 'alcatel-ot715', 'Alcatel OT-715', 2002),
        FirmwareSource(tmp_path / 'e.bin', 'alcatel-ot208', 'Alcatel OT-208', 2010, 'Locked'),
    ]
    by_path = {source.path: source for source in sources}
    for path in by_path:
        path.touch()
    monkeypatch.setattr(firmware_library, 'identify_firmware', lambda path, **kw: by_path[path])
    previews = []
    monkeypatch.setattr(dashboard, 'read_device_preview', lambda path, device_id: previews.append(path))
    window = dashboard.Dashboard(tmp_path)
    try:
        wait_for(window, lambda: not window.loading)
        expected = [sources[i] for i in (2, 3, 1, 4, 0)]
        assert window.cards == expected
        assert previews == [source.path for source in expected]
        window.select_card(4)
        window.refresh()
        wait_for(window, lambda: not window.loading)
        assert window.selected_card() == sources[0]
    finally:
        window.close()


def test_global_player_switches_devices_and_variants_without_reloading_other_libraries(
        sdl, monkeypatch, tmp_path):
    lg = FirmwareSource(tmp_path / 'lg.bif', 'lg-w5200', 'LG W5200', 2002)
    locked = FirmwareSource(tmp_path / 'locked.bin', 'alcatel-ot208', 'Alcatel OT-208', 2010, 'Locked')
    unlocked = FirmwareSource(tmp_path / 'unlocked.7z', locked.device_id, locked.model, 2010, 'Unlocked')
    monkeypatch.setattr(player, 'discover_firmware', lambda *args, **kwargs: ([lg, locked, unlocked], 0))
    work = []
    monkeypatch.setattr(player.Player, 'background', lambda self, run, receive: work.append((run, receive)))
    reads = []

    def read_tracks(device, firmware, volume):
        reads.append((device, firmware, volume))
        return [Track(firmware.name, b'track')]

    monkeypatch.setattr(player, 'guest_tracks', read_tracks)
    monkeypatch.setattr(player, 'render_track', lambda *args: AudioClip(b'\x01\x00', 22050))
    window = player.Player(directory=tmp_path)
    try:
        assert window.device_id is None
        discover, receive = work.pop()
        receive(discover(), None)
        assert window.device_tabs == (lg.device_id, locked.device_id)
        assert window.source == lg
        lg_tracks = work.pop()
        work.clear()  # Artwork I/O is independent of the guest catalogue.
        lg_tracks[1](lg_tracks[0](), None)
        assert reads == [(lg.device_id, lg.path, None)]
        window.select(window.guest.tracks[0])
        window.play()
        render, rendered = work.pop()

        window.draw()
        # The locked and unlocked images share one device tab.
        alcatel_tab = [rect for rect, _ in window.buttons if rect.top == 56][1]
        window.dispatch(sdl.event.Event(sdl.MOUSEBUTTONDOWN, button=1, pos=alcatel_tab.center))
        assert window.source == locked
        window.screen = sdl.display.set_mode((365, 540), sdl.RESIZABLE)
        window.draw_menus()
        assert window.menu_tabs['Screen'].right <= window.screen.get_width()
        locked_tracks = work.pop()
        firmware_rows = window.menus()['Firmware']
        assert [label for label, _ in firmware_rows] == [locked.filename_label, unlocked.filename_label]
        firmware_rows[1][1]()
        unlocked_tracks = work.pop()
        assert window.source == unlocked
        unlocked_tracks[1](unlocked_tracks[0](), None)
        locked_tracks[1](locked_tracks[0](), None)
        rendered(render(), None)
        assert [track.name for track in window.guest.tracks] == [unlocked.path.name]
        assert window.clip is None and window.channel is None

        window.select_device(lg.device_id)
        window.select_device(locked.device_id)
        assert window.source == unlocked
    finally:
        window.close()


def test_player_device_picker_scrolls_beyond_the_visible_tabs(sdl, monkeypatch, tmp_path):
    from types import SimpleNamespace

    devices = [f'phone-{i:02d}' for i in range(24)]
    definitions = {model: SimpleNamespace(display_name=model, release_year=2000) for model in devices}
    sources = [FirmwareSource(tmp_path / f'{model}.bin', model, model, 2000) for model in devices]
    monkeypatch.setattr(player, 'player_devices', lambda: devices)
    monkeypatch.setattr(player, 'get_device_definition', definitions.__getitem__)
    monkeypatch.setattr(player, 'discover_firmware', lambda *args, **kwargs: (sources, 0))
    monkeypatch.setattr(player, 'read_device_preview', lambda *args: None)
    monkeypatch.setattr(player, 'guest_tracks', lambda *args: [])
    window = player.Player(directory=tmp_path)
    try:
        wait_for(window, lambda: bool(window.device_tabs))
        window.screen = sdl.display.set_mode((365, 540), sdl.RESIZABLE)
        window.draw()
        window.draw_menus()
        assert any(action == window.choose_guest for _, action in window.buttons)
        overflow = next(rect for rect, action in window.buttons if action == window.open_device_menu)
        window.dispatch(sdl.event.Event(sdl.MOUSEBUTTONDOWN, button=1, pos=overflow.center))
        assert window.menu == 'Device'
        window.dispatch(sdl.event.Event(sdl.MOUSEWHEEL, y=-len(devices)))
        window.draw_menus()
        assert len(window.menu_rows) < len(devices)
        last, _ = window.menu_rows[-1]
        window.dispatch(sdl.event.Event(sdl.MOUSEBUTTONDOWN, button=1, pos=last.center))
        assert window.device_id == devices[-1]
    finally:
        window.close()


def test_global_player_accepts_a_custom_firmware_directory(monkeypatch, tmp_path):
    calls = []

    def window(model, firmware, volume, **kwargs):
        calls.append((model, firmware, volume, kwargs))
        return type('Window', (), {'run': lambda self: 0})()

    monkeypatch.setattr(player, 'Player', window)
    assert player.main(['--firmware-directory', str(tmp_path)]) == 0
    assert calls == [(None, None, None, dict(directory=tmp_path, only_device=None, palette=None))]


@pytest.mark.parametrize('palette,cover_color', [
    ('green', (177, 207, 112)), (DEVICE_DEFAULT, (170, 224, 244)),
])
def test_player_renders_the_inherited_screen_palette(sdl, monkeypatch, tmp_path, palette, cover_color):
    card = FirmwareSource(tmp_path / 'phone.bif', 'lg-w5200', 'LG W5200', 2002)
    preview = FirmwarePreview(card.device_id, Image.new('L', (128, 80), 255), True, 'lg-blue')
    monkeypatch.setattr(player, 'discover_firmware', lambda *args, **kw: ([card], 0))
    monkeypatch.setattr(player, 'read_device_preview', lambda *args: preview)
    monkeypatch.setattr(player, 'guest_tracks', lambda *args: ())
    commands = []
    monkeypatch.setattr(host_actions.subprocess, 'Popen', commands.append)

    def check_cover(window):
        try:
            wait_for(window, lambda: window.preview is not None)
            assert window.palette == palette
            window.draw()
            assert window.screen.get_at((167, 223)) == sdl.Color(*cover_color)
            return 0
        finally:
            window.close()

    monkeypatch.setattr(player.Player, 'run', check_cover)
    host_actions.launch_player(library_directory=tmp_path, palette=palette)
    command, = commands
    assert start_host_window(command[command.index('--player'):]) == 0


def test_volume_handoff_launches_a_separate_process_and_is_consumed(tmp_path, monkeypatch):
    from ot756.sound_inspection import SECTOR_SIZE, SECTORS

    commands = []
    monkeypatch.setattr(host_actions.tempfile, 'gettempdir', lambda: str(tmp_path))
    monkeypatch.setattr(host_actions.subprocess, 'Popen', lambda command: commands.append(command))
    data = bytes(SECTOR_SIZE * SECTORS)
    host_actions.launch_player('alcatel-ot756', volume=data, palette='green')
    assert commands[0][-6:-1] == ['--player', 'alcatel-ot756', '--screen-palette', 'green', '--volume-handoff']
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
    save_original(track, path, protected=(source,))
    assert path.read_bytes() == track.data
    assert render_track(device, open_track(path, device), source) == rendered


@pytest.mark.parametrize('env,device,groups', [
    ('OT715_FIRMWARE', 'alcatel-ot715', {'Ringtones': 46, 'Games': 18}),
    ('OT756_FIRMWARE', 'alcatel-ot756', {'Factory sounds': 21, 'Melodies': 34, 'Composer': 3}),
    ('OT208_FIRMWARE', 'alcatel-ot208', {'Ringtones': 16, 'Games': 1}),
    ('OT208_UNLOCKED_FIRMWARE', 'alcatel-ot208', {'Ringtones': 16, 'Games': 1}),
])
def test_guest_sounds_follow_firmware_groups(env, device, groups):
    if env not in os.environ:
        pytest.skip(f'Set {env} to the external firmware source')
    tracks = guest_tracks(device, Path(os.environ[env]))
    assert Counter(track.group for track in tracks) == groups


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
    assert track.group == 'Melodies'
    assert render_track('alcatel-ot756', track, firmware).duration > 0
