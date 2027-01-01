"""Shared host presentation capabilities without importing a phone model."""
from dataclasses import FrozenInstanceError, replace
from datetime import datetime
from types import SimpleNamespace

from PIL import Image
import pytest

from phoneemu import APP_SLUG
from phoneemu.display import PixelFormat, ScreenDescriptor
from phoneemu.savestates import SlotStore
from phoneemu.menu_bar import CHROME
from phoneemu.screen_palettes import DEVICE_DEFAULT, SCREEN_PALETTES, palette_swatches, tint_lcd
from phoneemu.window import PhoneHackOption, PhoneWindowSpec, SharedPhoneWindow


class FixtureKeys:
    def __init__(self, config):
        self.logical_keys = {'accept': 'first', 'cancel': 'second'}
        self.bindings = [SimpleNamespace(phone_key='accept', firmware_code='first', host_physical='A')]
        self.pressed = {}
        self.by_scancode = {}

    def is_bound(self, event):
        return getattr(event, 'unicode', '') == 'a'

    def transition_event(self, event):
        import pygame
        if event.type == pygame.KEYUP:
            binding = self.pressed.pop(event.key, None)
            return (binding.firmware_code, 0, 'A') if binding else None
        if event.key not in self.pressed and self.is_bound(event) and not getattr(event, 'repeat', False):
            self.pressed[event.key] = self.bindings[0]
            return 'first', 1, 'A'
        return None

    def release_all(self):
        result = [(binding.firmware_code, 0, 'A') for binding in self.pressed.values()]
        self.pressed.clear()
        return result


def validate_scale(value):
    if value != 'auto' and (type(value) is not int or not 1 <= value <= 12):
        raise ValueError('scale')


def fixture_display(size=(50, 80)):
    image = Image.new('RGB', size, (30, 50, 70))
    descriptor = SimpleNamespace(size=size, width=size[0], height=size[1])
    return SimpleNamespace(config={'scale': 2}, frames={'main': SimpleNamespace(image=image, digest='fixture')},
                           screen=lambda name: descriptor if name == 'main' else None,
                           trace=lambda *args, **kwargs: None)


@pytest.fixture(autouse=True)
def use_temporary_host_preferences(tmp_path, monkeypatch):
    monkeypatch.setenv('LOCALAPPDATA', str(tmp_path / 'host-data'))


@pytest.fixture
def slot_store(tmp_path):
    machine = SimpleNamespace(model_id='alcatel-ot715', firmware=SimpleNamespace(sha256='a' * 64))
    return SlotStore(machine, tmp_path / 'states')


@pytest.fixture
def ui(monkeypatch, tmp_path):
    monkeypatch.setenv('SDL_VIDEODRIVER', 'dummy')
    monkeypatch.setenv('SDL_AUDIODRIVER', 'dummy')
    spec = PhoneWindowSpec('Fixture phone', FixtureKeys, ((None, 'accept', None), ('cancel', None, None)),
                           {'accept': 'OK', 'cancel': 'C'}, validate_scale,
                           menu_names=('scale',), toolbar_actions=('reset', 'sim'),
                           max_scale=12, keypad_width=180, help_text='Host help')
    display = fixture_display()
    display.output_dir = tmp_path
    window = SharedPhoneWindow(display, spec=spec)
    window.pg.event.clear()
    yield window
    window.close()


def open_phone(ui):
    ui.menu_open, ui.menu_group, ui.menu_focus = True, "phone", 0


def test_startup_optimization_slider_is_opt_in(ui):
    assert 'optimizations' not in ui.menu_items
    assert not hasattr(ui, 'optimization_slider')
    with pytest.raises(ValueError, match='unavailable'):
        ui.set_optimization_mode('optimized-first')


def test_internet_menu_has_toggle_and_gateway_on_supported_phones(ui):
    assert 'internet' not in ui.menu_tabs and not ui.internet_items
    ui.spec = replace(ui.spec, internet_supported=True)
    ui._apply_zoom()
    pg = ui.pg
    assert ui.screen.get_rect().contains(ui.menu_tabs['internet'])
    assert list(ui.internet_items) == ['internet_toggle', 'internet_gateway']
    for enabled in (False, True):
        ui.set_internet_enabled(enabled)
        tab = ui.menu_tabs['internet']
        post(ui, pg.MOUSEBUTTONDOWN, button=1, pos=tab.center)
        post(ui, pg.MOUSEBUTTONUP, button=1, pos=tab.center)
        assert ui.menu_open and ui.menu_group == 'internet'
        ui._draw_menu()
        row = ui.internet_items['internet_toggle']
        color = (102, 203, 191) if enabled else (48, 62, 77)
        assert ui.screen.get_at((row.x + 16, row.centery - 3)) == pg.Color(*color)
        assert not post(ui, pg.KEYDOWN, key=pg.K_RETURN)
        assert tuple(ui.host_commands) == ('internet_toggle',)
        ui.host_commands.clear()
        assert not ui.menu_open


def test_internet_menu_shows_dialup_monitor_only_when_configured(ui):
    ui.spec = replace(ui.spec, internet_supported=True)
    ui._apply_zoom()
    choices = iter((True, False))
    ui.configure_dialup_monitor(lambda: next(choices))
    assert list(ui.internet_items) == ['internet_toggle', 'internet_gateway', 'dialup_monitor']
    pg = ui.pg
    for enabled in (True, False):
        tab = ui.menu_tabs['internet']
        post(ui, pg.MOUSEBUTTONDOWN, button=1, pos=tab.center)
        post(ui, pg.MOUSEBUTTONUP, button=1, pos=tab.center)
        row = ui.internet_items['dialup_monitor']
        post(ui, pg.MOUSEBUTTONDOWN, button=1, pos=row.center)
        post(ui, pg.MOUSEBUTTONUP, button=1, pos=row.center)
        assert ui.dialup_monitor_enabled is enabled
        assert not ui.internet_enabled


def test_internet_gateway_editor_probes_before_saving_and_cancels_without_applying(ui):
    from ot756.wap_udp import endpoint

    ui.spec = replace(ui.spec, internet_supported=True)
    ui._apply_zoom()
    pg = ui.pg
    saved, probed, closed, replies = [], [], [], []

    def apply(host, port, allow):
        saved.append((host, port, allow))
        return saved[-1]

    def probe(host, port, allow):
        endpoint(f'{host}:{port}', allow)
        probed.append((host, port, allow))
        return SimpleNamespace(poll=lambda: replies.pop() if replies else None,
                               close=lambda: closed.append(True))

    def click(rect):
        assert not post(ui, pg.MOUSEBUTTONDOWN, button=1, pos=rect.center)
        assert not post(ui, pg.MOUSEBUTTONUP, button=1, pos=rect.center)

    ui.configure_internet_gateway('127.0.0.1', 9201, False, apply=apply, probe=probe)
    click(ui.menu_tabs['internet'])
    assert not post(ui, pg.KEYDOWN, key=pg.K_DOWN)
    assert not post(ui, pg.KEYDOWN, key=pg.K_RETURN)
    assert ui.gateway_value == '127.0.0.1:9201'
    assert not ui.gateway_probe_rect.colliderect(ui.socket_save_rect)
    assert not post(ui, pg.TEXTINPUT, text='gateway.example:9218')
    click(ui.gateway_probe_rect)
    assert not saved and not probed and 'Allow remote gateways' in ui.socket_error
    click(ui.gateway_nonloopback_rect)
    assert not post(ui, pg.KEYDOWN, key=pg.K_TAB)
    assert not post(ui, pg.KEYDOWN, key=pg.K_RETURN)
    assert not saved and probed == [('gateway.example', 9218, True)]
    assert 'Waiting' in ui.gateway_probe_status
    ui.present()
    replies.append('Gateway replied to WAP Connect.')
    assert ui.poll() == [] and closed == [True]
    assert ui.gateway_probe_status == 'Gateway replied to WAP Connect.'
    assert not post(ui, pg.KEYDOWN, key=pg.K_TAB)
    assert not post(ui, pg.KEYDOWN, key=pg.K_RETURN)
    assert saved == [('gateway.example', 9218, True)]
    assert ui.socket_editing is None and not ui.internet_enabled and not ui.host_commands

    click(ui.internet_items['internet_gateway'])
    assert (ui.gateway_value, ui.gateway_allow_nonloopback) == ('gateway.example:9218', True)
    assert not post(ui, pg.TEXTINPUT, text='127.0.0.1')
    click(ui.gateway_probe_rect)
    assert probed[-1] == ('127.0.0.1', 9201, True)
    click(ui.socket_cancel_rect)
    assert closed == [True, True] and len(saved) == 1 and ui.socket_editing is None

    click(ui.internet_items['internet_gateway'])
    assert not post(ui, pg.KEYDOWN, key=pg.K_F4)
    assert not post(ui, pg.KEYDOWN, key=pg.K_END)
    assert not post(ui, pg.KEYDOWN, key=pg.K_UP)
    assert not post(ui, pg.KEYDOWN, key=pg.K_RETURN)
    preset = ('wap.open.id.au', 9201, True)
    assert (ui.gateway_value, ui.gateway_allow_nonloopback) == ('wap.open.id.au:9201', True)
    assert len(saved) == 1 and len(probed) == 2 and not ui.internet_enabled
    click(ui.gateway_probe_rect)
    assert probed[-1] == preset
    assert 'Checking invitation' in ui.gateway_probe_status
    click(ui.socket_save_rect)
    assert saved[-1] == preset and closed == [True, True, True]
    assert not ui.internet_enabled and not ui.host_commands

    click(ui.internet_items['internet_gateway'])
    click(ui.gateway_combo.arrow)
    assert not post(ui, pg.KEYDOWN, key=pg.K_END)
    click(ui.gateway_combo.rows[''])
    assert ui.gateway_value == '' and ui.gateway_allow_nonloopback
    assert not post(ui, pg.TEXTINPUT, text='custom.example:9210')
    click(ui.socket_save_rect)
    assert saved[-1] == ('custom.example', 9210, True) and probed[-1] == preset


def open_nvram(ui):
    ui.menu_open, ui.menu_group, ui.menu_focus = True, "nvram", 0


def test_ot715_menu_labels_static_incompatibility_without_probing(monkeypatch, tmp_path):
    from phoneemu import wap_compatibility, wap_directory

    monkeypatch.setitem(wap_compatibility.OT715_COMPATIBILITY, '8.8.8.8:9201', False)
    spec = PhoneWindowSpec('OT-715 fixture', FixtureKeys, (('accept',), ('cancel',)),
                           {'accept': 'OK', 'cancel': 'C'}, validate_scale,
                           menu_names=('scale',), device_id='alcatel-ot715', internet_supported=True)
    display = fixture_display()
    display.output_dir = tmp_path
    ui = SharedPhoneWindow(display, spec=spec)
    saved = []
    try:
        pg = ui.pg
        pg.event.clear()
        ui.gateway_combo.directory = wap_directory.GatewayDirectory(
            tmp_path / 'directory.json', clock=lambda: wap_directory._BUNDLED_AT)
        ui.gateway_combo.directory.entries = (
            wap_directory.GatewayPreset('8.8.8.8', 9201, 'Fixture gateway', '', ''),)

        def probe(*args):
            pytest.fail('Displaying or selecting static compatibility must not probe')

        ui.configure_internet_gateway('8.8.8.8', 9201, True,
            apply=lambda *args: saved.append(args) or args, probe=probe)

        def click(rect):
            post(ui, pg.MOUSEBUTTONDOWN, button=1, pos=rect.center)
            post(ui, pg.MOUSEBUTTONUP, button=1, pos=rect.center)

        click(ui.menu_tabs['internet'])
        click(ui.internet_items['internet_gateway'])
        assert ui.gateway_combo.device_id == 'alcatel-ot715'
        labels = []
        fit = ui._fit_text
        monkeypatch.setattr(ui, '_fit_text', lambda text, *args: labels.append(text) or fit(text, *args))
        ui._draw_socket_settings()
        assert 'Incompatible with OT-715' in labels
        pg.image.save(ui.screen, str(tmp_path / 'phone-compatibility.png'))
        click(ui.gateway_combo.arrow)
        assert ui.gateway_combo.choices['8.8.8.8:9201'].notes[0] == 'Incompatible with OT-715'
        ui.gateway_combo._show_selected()
        ui._draw_socket_settings()
        click(ui.gateway_combo.rows['8.8.8.8:9201'])
        click(ui.socket_save_rect)
        assert saved == [('8.8.8.8', 9201, True)]
        assert not ui.internet_enabled and not ui.host_commands
    finally:
        ui.close()


def open_sim(ui):
    ui.menu_open, ui.menu_group, ui.menu_focus = True, "sim", 0


def post(ui, kind, **fields):
    ui.pg.event.post(ui.pg.event.Event(kind, **fields))
    return ui.poll()


@pytest.fixture
def screenshot_stamp(monkeypatch):
    fixed = datetime(2026, 11, 27, 14, 35, 9, 123456)
    monkeypatch.setattr('phoneemu.window.datetime', SimpleNamespace(now=lambda: fixed))
    return 'screenshot-20261127-143509-123456'


def test_f12_and_file_menu_save_unique_timestamped_pngs(ui, screenshot_stamp, tmp_path, monkeypatch):
    pg = ui.pg
    clock = SimpleNamespace(now=100.0)
    monkeypatch.setattr('phoneemu.window.monotonic', lambda: clock.now)
    ui.set_status('Emulation stopped')
    ui.present()
    status = ui.screen.subsurface(ui.status_rect)
    stopped_pixels = pg.image.tobytes(status, 'RGB')
    expected = ui.display.frames['main'].image
    stamp = screenshot_stamp
    assert post(ui, pg.KEYDOWN, scancode=pg.KSCAN_F12, unicode='a') == []
    assert ui.notice == f'Saved {stamp}.png'
    assert ui.small.size(ui.notice)[0] <= ui.status_rect.width
    assert ui._notice_deadline == 105.0
    notice_pixels = pg.image.tobytes(status, 'RGB')
    assert notice_pixels != stopped_pixels
    assert post(ui, pg.KEYDOWN, key=pg.K_F12, unicode='a') == []
    assert post(ui, pg.KEYDOWN, key=pg.K_F12, repeat=True) == []
    assert post(ui, pg.KEYUP, key=pg.K_F12) == []

    folder = tmp_path / 'screenshots'
    first = folder / f'{stamp}.png'
    assert list(folder.iterdir()) == [first]
    with Image.open(first) as image:
        assert image.format == 'PNG' and image.size == expected.size
        assert image.convert('RGB').tobytes() == expected.tobytes()

    clock.now = 105.0
    ui.present()
    assert not ui.notice and pg.image.tobytes(status, 'RGB') == stopped_pixels
    assert post(ui, pg.MOUSEBUTTONDOWN, button=1, pos=ui.menu_tabs['file'].center) == []
    assert post(ui, pg.MOUSEBUTTONUP, button=1, pos=ui.menu_tabs['file'].center) == []
    ui.present()
    assert ui.menu_open and ui.screen.get_rect().contains(ui.file_menu_rect)
    assert post(ui, pg.MOUSEBUTTONDOWN, button=1, pos=ui.file_items['screenshot'].center) == []
    assert not ui.menu_open and not ui.host_commands and not ui.keymap.pressed
    assert ui.notice == f'Saved {stamp}-2.png' and ui._notice_deadline == 110.0
    assert pg.image.tobytes(status, 'RGB') not in (stopped_pixels, notice_pixels)
    assert sorted(path.name for path in folder.iterdir()) == [f'{stamp}-2.png', f'{stamp}.png']
    with Image.open(folder / f'{stamp}-2.png') as image:
        assert image.size == expected.size and image.convert('RGB').tobytes() == expected.tobytes()


def test_f12_captures_each_visible_w5200_lcd_at_native_resolution(
        tmp_path, monkeypatch, screenshot_stamp):
    from w5200.display import Display, PygameUI

    monkeypatch.setenv('SDL_VIDEODRIVER', 'dummy')
    monkeypatch.setenv('SDL_AUDIODRIVER', 'dummy')
    display = Display({'scale': 2, 'dump_frames': False, 'startup_logo': False}, tmp_path)
    display.capture(lambda _, size: (b'\x03\x72' * size)[:size])
    display.capture(lambda _, size: (b'\x29\xb1' * size)[:size], secondary=True)
    ui = PygameUI(display)
    try:
        ui.rotate_image(1)
        ui.menu_open, ui.menu_group = True, 'file'
        ui.dirty = True
        pg = ui.pg
        folder = tmp_path / 'screenshots'
        stamp = screenshot_stamp
        # An existing secondary file must never get paired with a new main file.
        folder.mkdir()
        existing = folder / f'{stamp}-secondary.png'
        existing.write_bytes(b'existing screenshot')
        assert post(ui, pg.KEYDOWN, key=pg.K_F12) == []
        assert ui.notice == f'Saved {stamp}-2.png + secondary'
        assert post(ui, pg.KEYUP, key=pg.K_F12) == []
        assert sorted(path.name for path in folder.iterdir()) == [
            f'{stamp}-2-secondary.png', f'{stamp}-2.png', existing.name]
        assert existing.read_bytes() == b'existing screenshot'
        for name, suffix in (('main', ''), ('secondary', '-secondary')):
            expected = tint_lcd(display.frames[name].image, 'lg-blue').rotate(-90, expand=True)
            with Image.open(folder / f'{stamp}-2{suffix}.png') as image:
                assert image.format == 'PNG' and image.size == expected.size
                assert image.convert('RGB').tobytes() == expected.tobytes()

        ui.set_option('display.show_secondary', False, notify=False)
        assert post(ui, pg.KEYDOWN, key=pg.K_F12) == []
        assert ui.notice == f'Saved {stamp}-3.png'
        assert (folder / f'{stamp}-3.png').is_file()
        assert len(list(folder.iterdir())) == 4
    finally:
        ui.close()


@pytest.mark.parametrize('palette', SCREEN_PALETTES)
def test_palette_swatch_matches_the_four_rendered_intensities(palette):
    image = Image.new('L', (4, 1))
    image.putdata((255, 170, 85, 0))
    colors = tuple(tint_lcd(image, palette).convert('RGB').get_flattened_data())
    assert colors == palette_swatches(palette)
    assert len(set(colors)) == 4
    assert tuple(image.get_flattened_data()) == (255, 170, 85, 0)


@pytest.mark.parametrize('model,default,background', [
    ('lg-w5200', 'lg-blue', (170, 224, 244)),
    ('alcatel-ot715', 'ot715-blue', (117, 159, 239)),
])
def test_monochrome_screen_menu_previews_and_applies_without_a_guest_frame(
        model, default, background, tmp_path, monkeypatch):
    monkeypatch.setenv('SDL_VIDEODRIVER', 'dummy')
    monkeypatch.setenv('SDL_AUDIODRIVER', 'dummy')
    if model == 'lg-w5200':
        from w5200.display import Display, PygameUI

        display = Display({'scale': 1, 'startup_logo': False}, tmp_path)
        display.capture(lambda _, size: bytes(size))
        display.capture(lambda _, size: bytes(size), secondary=True)

        def launch(host_settings=None):
            return PygameUI(display, host_settings=host_settings)
    else:
        from ot715.display import CANDIDATE_FRAMEBUFFER, OT715Display
        from ot715.input import Keypad
        from ot715.window import OT715Window

        display = OT715Display(tmp_path)
        display.observe_write(CANDIDATE_FRAMEBUFFER, 1)
        display.capture_if_dirty(lambda _, size: bytes(size))

        def launch(host_settings=None):
            return OT715Window(display, Keypad(), scale=1, host_settings=host_settings)

    preference = tmp_path / 'host-data' / APP_SLUG / model / 'screen-palette.txt'
    window = launch()

    def lcd_background():
        window.present()
        return [tuple(window.screen.get_at(rect.topleft))[:3]
                for rect in (window.main_rect, window.secondary_rect) if rect is not None]

    def click(pos):
        assert post(window, pg.MOUSEBUTTONDOWN, pos=pos, button=1) == []
        assert post(window, pg.MOUSEBUTTONUP, pos=pos, button=1) == []

    try:
        pg = window.pg
        pg.event.clear()
        screens = len(display.frames)
        assert window.screen_palette == default
        assert not preference.exists()
        assert lcd_background() == [background] * screens

        tabs = ('file', 'emulation', 'nvram', 'phone', 'sim')
        if model == 'alcatel-ot715':
            tabs += ('interfaces', 'internet')
        assert tuple(window.menu_tabs) == (*tabs, 'screen', 'help')
        assert window.menu_tabs['screen'].right == window.menu_tabs['help'].left
        click(window.menu_tabs['screen'].center)
        assert window.main_rect.right <= window.palette_menu_rect.left
        hover = window.palette_buttons['green']
        assert post(window, pg.MOUSEMOTION, pos=hover.center) == []
        assert lcd_background() == [(177, 207, 112)] * screens
        assert window.screen_palette == default
        assert not preference.exists()
        swatch_pixel = (hover.centerx - 14, hover.centery - 4)
        assert tuple(window.screen.get_at(swatch_pixel))[:3] == (177, 207, 112)
        assert post(window, pg.MOUSEMOTION, pos=(0, 200)) == []
        assert lcd_background() == [background] * screens

        click(window.palette_buttons['ot311'].center)
        assert lcd_background() == [(239, 166, 47)] * screens
        assert window.screen_palette == 'ot311'
        assert preference.read_text().strip() == 'ot311'
        assert post(window, pg.KEYDOWN, key=pg.K_RIGHT) == []
        assert lcd_background() == [(177, 207, 112)] * screens
        assert post(window, pg.KEYDOWN, key=pg.K_ESCAPE) == []
        assert lcd_background() == [(239, 166, 47)] * screens
        assert preference.read_text().strip() == 'ot311'

        click(window.menu_tabs['screen'].center)
        assert post(window, pg.KEYDOWN, key=pg.K_RIGHT) == []
        assert post(window, pg.KEYDOWN, key=pg.K_RIGHT) == []
        assert post(window, pg.KEYDOWN, key=pg.K_RETURN) == []
        assert post(window, pg.KEYDOWN, key=pg.K_ESCAPE) == []
        assert window.screen_palette == 'grayscale'
        assert lcd_background() == [(255, 255, 255)] * screens
        assert not window.host_commands and not window.keymap.pressed

        if model == 'lg-w5200':
            window.rebind_display(display, {})
        else:
            window.rebind(display, Keypad())
        assert window.screen_palette == 'grayscale'
        assert lcd_background() == [(255, 255, 255)] * screens

        for name, frame in display.frames.items():
            assert frame.image.mode == 'L' and frame.image.getpixel((0, 0)) == 255
            with Image.open(tmp_path / f'{name}-latest.png') as capture:
                assert capture.mode == 'L' and capture.tobytes() == frame.image.tobytes()
    finally:
        window.close()


    for startup_override, expected in ((None, 'grayscale'), ({'screen_palette': 'green'}, 'green'),
                                       (None, 'grayscale')):
        window = launch(startup_override)
        try:
            assert window.screen_palette == expected
        finally:
            window.close()
    assert preference.read_text().strip() == 'grayscale'

    preference.write_text('amber\n', encoding='utf8')
    window = launch()
    try:
        assert window.screen_palette == 'siemens-c45'
        assert lcd_background() == [(246, 193, 85)] * screens
        click(window.menu_tabs['screen'].center)
        assert post(window, pg.KEYDOWN, key=pg.K_RETURN) == []
        assert preference.read_text().strip() == 'siemens-c45'
    finally:
        window.close()
    preference.write_bytes(b'\xff')

    window = launch()
    try:
        assert window.screen_palette == default
        pg.event.clear()
        click(window.menu_tabs['screen'].center)
        click(window.palette_buttons['one-day'].center)
        assert preference.read_text().strip() == 'one-day'
        assert lcd_background() == [(185, 177, 239)] * screens
        tile = window.palette_buttons[DEVICE_DEFAULT]
        assert post(window, pg.MOUSEMOTION, pos=tile.center) == []
        assert lcd_background() == [background] * screens
        assert preference.read_text().strip() == 'one-day'
        click(tile.center)
        assert window.screen_palette == default
        assert preference.read_text().strip() == DEVICE_DEFAULT
    finally:
        window.close()
    window = launch()
    try:
        assert window.screen_palette == default
        assert lcd_background() == [background] * screens
    finally:
        window.close()


def test_one_day_uses_the_four_artwork_shades():
    assert palette_swatches('one-day') == (
        (185, 177, 239), (99, 94, 198), (69, 65, 110), (32, 40, 41),
    )


@pytest.mark.parametrize('layout', ['vertical-bitplanes', 'packed'])
def test_monochrome_format_gives_new_models_the_shared_palettes(ui, layout):
    main = ScreenDescriptor('main', 0, 64, 80, PixelFormat(layout=layout))
    display = fixture_display(size=main.size)
    display.screen = {'main': main}.get
    display.frames.clear()
    window = SharedPhoneWindow(display, spec=ui.spec)
    try:
        assert window.screen_palette == 'grayscale'
        assert 'screen' in window.menu_tabs
        assert tuple(window.palette_buttons) == (*SCREEN_PALETTES, DEVICE_DEFAULT)
        assert window.palette_menu_rect.contains(window.palette_buttons['grayscale'])
        assert tuple(window.palette_menu.headings) == ('Blue', 'Amber')
        blue, amber = (window.palette_buttons[name] for name in ('ot715-blue', 'siemens-c45'))
        assert blue.top == amber.top and blue.right < amber.left
        assert amber.top == window.palette_buttons['ot311'].top
        assert 'amber' not in window.palette_buttons
        assert amber.bottom < window.palette_buttons['one-day'].top
        assert all(window.palette_font.size(SCREEN_PALETTES[name][0])[0] <= rect.width - 6
                   for name, rect in window.palette_buttons.items() if name != DEVICE_DEFAULT)
    finally:
        window.close()


def test_mixed_formats_tint_only_the_monochrome_lcd_and_follow_descriptor_changes(ui):
    rgb = PixelFormat(layout='rgb565', bpp=16)
    mono = PixelFormat(layout='packed', bpp=2)
    descriptors = {
        'main': ScreenDescriptor('main', 0, 64, 80, rgb),
        'secondary': ScreenDescriptor('secondary', 10240, 32, 24, mono),
    }
    display = fixture_display(size=descriptors['main'].size)
    display.screen = descriptors.get
    display.frames['secondary'] = SimpleNamespace(
        image=Image.new('L', descriptors['secondary'].size, 255), digest='secondary')
    window = SharedPhoneWindow(display, spec=ui.spec, host_settings={'screen_palette': 'amber'})
    try:
        pg = window.pg
        pg.event.clear()
        assert 'screen' in window.menu_tabs
        assert tuple(window.screen.get_at(window.main_rect.topleft))[:3] == (30, 50, 70)
        assert tuple(window.screen.get_at(window.secondary_rect.topleft))[:3] == (246, 193, 85)

        assert post(window, pg.MOUSEBUTTONDOWN, pos=window.menu_tabs['screen'].center, button=1) == []
        assert post(window, pg.MOUSEBUTTONUP, pos=window.menu_tabs['screen'].center, button=1) == []
        assert post(window, pg.KEYDOWN, key=pg.K_DOWN) == []
        window.present()
        assert tuple(window.screen.get_at(window.secondary_rect.topleft))[:3] == (255, 255, 255)
        assert post(window, pg.KEYDOWN, key=pg.K_ESCAPE) == []
        assert post(window, pg.MOUSEBUTTONDOWN, pos=window.menu_tabs['screen'].center, button=1) == []
        assert post(window, pg.MOUSEBUTTONUP, pos=window.menu_tabs['screen'].center, button=1) == []
        assert post(window, pg.KEYDOWN, key=pg.K_RIGHT) == []
        assert post(window, pg.KEYDOWN, key=pg.K_RETURN) == []
        window.present()
        assert window.screen_palette == 'ot311'
        assert tuple(window.screen.get_at(window.secondary_rect.topleft))[:3] == (239, 166, 47)

        old = descriptors['secondary']
        descriptors['secondary'] = ScreenDescriptor(old.name, old.framebuffer, *old.size, rgb)
        window.present()
        assert 'screen' not in window.menu_tabs
        assert not window.menu_open
        assert tuple(window.screen.get_at(window.secondary_rect.topleft))[:3] == (255, 255, 255)
    finally:
        window.close()


def test_screenshot_waits_for_an_lcd_frame(ui, tmp_path):
    ui.display.frames.clear()
    assert post(ui, ui.pg.KEYDOWN, key=ui.pg.K_F12) == []
    assert ui.notice == 'No LCD frame available to capture.'
    assert not (tmp_path / 'screenshots').exists()


def test_screenshot_failure_is_a_host_notice(ui, tmp_path):
    blocked = tmp_path / 'screenshots'
    blocked.write_bytes(b'existing file')
    assert post(ui, ui.pg.KEYDOWN, key=ui.pg.K_F12) == []
    assert ui.notice.startswith('Cannot save screenshot:')
    assert not ui.closed and blocked.read_bytes() == b'existing file'


def test_spec_freezes_rows_labels_and_capability_lists():
    rows, labels, menu = [['accept']], {'accept': 'OK'}, ['scale']
    spec = PhoneWindowSpec('Fixture', FixtureKeys, rows, labels, validate_scale, menu_names=menu)
    rows[0].append('cancel')
    labels['accept'] = 'Changed'
    menu.append('at')
    assert spec.rows == (('accept',),) and spec.labels == {'accept': 'OK'}
    assert spec.menu_names == ('scale',)
    with pytest.raises(FrozenInstanceError):
        spec.title = 'Changed'
    with pytest.raises(TypeError):
        spec.labels['accept'] = 'Changed'


def test_one_shell_filters_controls_preserves_printed_labels_and_blank_positions(ui):
    assert set(ui.toolbar_actions) == {'reset', 'sim'}
    assert ui.delete_button == ui.nvram_items['delete_nvram']
    assert ui.MENU_NAMES == ('scale', 'rotation', 'state_slot', 'save_state', 'load_state')
    assert set(ui.menu_items) == set(ui.MENU_NAMES)
    assert [(key, label) for _, key, label in ui.buttons] == [('accept', 'OK'), ('cancel', 'C')]
    accept, cancel = [rect for rect, _, _ in ui.buttons]
    assert accept.left > cancel.left
    ui.menu_open = True
    ui.dirty = True
    ui.present()
    assert ui.screen.get_rect().contains(ui.menu_rect)
    for path in ('at.enabled', 'input.allow_any', 'input.numpad_arrangement', 'display.show_secondary'):
        with pytest.raises(ValueError, match='Unsupported live UI option'):
            ui.set_option(path, True)
    assert not ui.host_commands


@pytest.mark.parametrize('direct_typing', [False, True])
def test_direct_typing_preference_follows_the_menu_capability(ui, direct_typing):
    from dataclasses import replace

    menu_names = ('scale', 'allow_any') if direct_typing else ('scale',)
    spec = replace(ui.spec, menu_names=menu_names, text_input_supported=True)
    window = SharedPhoneWindow(fixture_display(), {'allow_any': False}, spec=spec,
                               host_settings={'allow_any_input': True})
    try:
        window.pg.event.clear()
        assert ('allow_any' in window.menu_items) is direct_typing
        assert window.allow_any is direct_typing
        assert window.controls_config['allow_any'] is direct_typing
        assert post(window, window.pg.TEXTINPUT, text='Hello') == []
        assert list(window.host_commands) == ([('text_input', 'Hello')] if direct_typing else [])
        window.host_commands.clear()
        window.rebind_display(fixture_display(), {'input': {'allow_any': True}})
        assert window.controls_config['allow_any'] is direct_typing
    finally:
        window.close()


def test_hack_metadata_is_immutable_validated_and_absent_without_model_capability(ui):
    assert not ui.spec.hack_options and not ui.hack_items and 'hack' not in ui.menu_items
    options = [PhoneHackOption('fixture', 'Enable fixture', 'enable_fixture', 'disable_fixture')]
    spec = PhoneWindowSpec('Fixture', FixtureKeys, (('accept',),), {'accept': 'OK'},
                           validate_scale, hack_options=options)
    options.clear()
    assert len(spec.hack_options) == 1
    with pytest.raises(FrozenInstanceError):
        spec.hack_options[0].label = 'Changed'
    with pytest.raises(ValueError, match='duplicate'):
        PhoneWindowSpec('Fixture', FixtureKeys, (('accept',),), {'accept': 'OK'},
                        validate_scale, hack_options=spec.hack_options * 2)
    with pytest.raises(ValueError, match='differ'):
        PhoneHackOption('fixture', 'Enable fixture', 'same', 'same')
    with pytest.raises(ValueError, match='nonempty'):
        PhoneHackOption('', 'Enable fixture', 'enable_fixture', 'disable_fixture')
    with pytest.raises(ValueError, match='declared'):
        ui.set_hack_enabled('undeclared', True)


def test_future_phone_without_sim_capability_omits_menu_and_f9_action(ui):
    from dataclasses import replace
    window = SharedPhoneWindow(fixture_display(), spec=replace(ui.spec, toolbar_actions=('reset',)))
    try:
        window.pg.event.clear()
        assert set(window.menu_tabs) == {'file', 'emulation', 'phone', 'nvram', 'help'}
        assert not window.sim_items and window.sim_button is None
        assert set(window.phone_items) == {'reset', 'language'}
        assert set(window.nvram_items) == {'import_nvram', 'export_nvram', 'delete_nvram'}
        post(window, window.pg.KEYDOWN, key=window.pg.K_F9)
        post(window, window.pg.KEYUP, key=window.pg.K_F9)
        assert not window.host_commands and not window.keymap.pressed
    finally:
        window.close()


def test_save_state_shortcuts_are_host_actions_and_repeat_is_suppressed(ui, slot_store):
    pg = ui.pg
    ui.menu_open = True
    assert post(ui, pg.KEYDOWN, key=pg.K_F2, scancode=pg.KSCAN_F2) == []
    assert post(ui, pg.KEYDOWN, key=pg.K_F2, scancode=pg.KSCAN_F2, repeat=True) == []
    assert post(ui, pg.KEYDOWN, key=pg.K_F2, scancode=pg.KSCAN_F2) == []
    assert post(ui, pg.KEYUP, key=pg.K_F2, scancode=pg.KSCAN_F2) == []
    assert post(ui, pg.KEYDOWN, key=pg.K_F4, scancode=pg.KSCAN_F4) == []
    assert list(ui.host_commands) == [('save_state', None), ('load_state', None)]
    assert not ui.keymap.pressed
    for _ in range(5):
        post(ui, pg.KEYDOWN, key=pg.K_F3, scancode=pg.KSCAN_F3)
        post(ui, pg.KEYUP, key=pg.K_F3, scancode=pg.KSCAN_F3)
    assert ui.state_slot == 1
    assert list(ui.host_commands)[2:] == [('next_state_slot', None)] * 5
    slot_store.select_slot(4)
    ui.set_savestates(slot_store)
    assert ui.state_slot == 4
    with pytest.raises(ValueError, match='slot'):
        ui.set_state_slot(6)


def test_save_state_releases_only_owned_host_keys_and_discards_pending_duplicate_events(ui):
    pg = ui.pg
    post(ui, pg.KEYDOWN, key=pg.K_a, unicode='a')
    ui.pending_key_events.append(('first', 0, 'A'))
    assert ui.release_state_inputs() == [('first', 0, 'A')]
    assert not ui.pending_key_events and not ui.keymap.pressed
    assert ui.release_state_inputs() == []


@pytest.mark.parametrize('action', ['save_state', 'load_state'])
def test_save_state_menu_items_emit_the_same_boundary_actions(ui, slot_store, action):
    slot_store.path.parent.mkdir(parents=True)
    slot_store.path.write_bytes(b'archive presence')
    ui.set_savestates(slot_store)
    ui.menu_open = True
    assert post(ui, ui.pg.MOUSEBUTTONDOWN, button=1, pos=ui.state_action_buttons[action].center) == []
    assert list(ui.host_commands) == [(action, None)]
    assert not ui.menu_open and not ui.keymap.pressed


def test_compact_slots_select_and_show_current_firmware_archive_presence(ui, slot_store):
    ui.set_savestates(slot_store)
    directory = slot_store.path.parent
    directory.mkdir(parents=True)
    (directory / 'slot4.ppst').write_bytes(b'archive presence')
    (directory / 'slot2.ppst').mkdir()
    foreign = directory.parent / ('b' * 64)
    foreign.mkdir()
    (foreign / 'slot3.ppst').write_bytes(b'foreign archive')
    pg = ui.pg
    post(ui, pg.MOUSEBUTTONDOWN, button=1, pos=ui.menu_button.center)
    post(ui, pg.MOUSEBUTTONUP, button=1, pos=ui.menu_button.center)
    assert ui.occupied_state_slots == {4}
    assert len(ui.state_slot_buttons) == 5
    assert all(rect.width == rect.height == 48 for rect in ui.state_slot_buttons)
    section = ui.menu_items['state_slot']
    save, load = (ui.state_action_buttons[name] for name in ('save_state', 'load_state'))
    assert save.top == load.top
    assert save.top - max(rect.bottom for rect in ui.state_slot_buttons) >= 10
    assert section.bottom - save.bottom >= 4
    assert save.left == ui.state_slot_buttons[0].left and load.right == ui.state_slot_buttons[-1].right
    assert all(section.contains(rect) for rect in (save, load))
    ui.present()
    empty, full = ui.state_slot_buttons[2:4]
    assert ui.screen.get_at((empty.left + 6, empty.centery)) != ui.screen.get_at((full.left + 6, full.centery))
    for slot in (1, 3, 5, 2, 4):
        button = ui.state_slot_buttons[slot - 1]
        post(ui, pg.MOUSEBUTTONDOWN, button=1, pos=button.center)
        post(ui, pg.MOUSEBUTTONUP, button=1, pos=button.center)
        assert ui.menu_open and ui.state_slot == slot
    assert list(ui.host_commands) == [('select_state_slot', slot) for slot in (3, 5, 2, 4)]
    selected = ui.state_slot_buttons[3]
    marker = (selected.centerx, selected.bottom + 3)
    ui.present()
    assert ui.screen.get_at(selected.midleft) == pg.Color(143, 180, 248)
    assert ui.screen.get_at(marker) == pg.Color(242, 244, 248)
    for _ in range(2):
        post(ui, pg.MOUSEBUTTONDOWN, button=1, pos=ui.menu_button.center)
        post(ui, pg.MOUSEBUTTONUP, button=1, pos=ui.menu_button.center)
    assert ui.menu_open and ui.state_slot == 4
    ui.present()
    assert ui.screen.get_at(selected.midleft) == pg.Color(143, 180, 248)
    assert ui.screen.get_at(marker) != pg.Color(242, 244, 248)
    (directory / 'slot4.ppst').unlink()
    ui.set_savestates(slot_store)
    assert ui.state_slot == 4 and not ui.occupied_state_slots
    post(ui, pg.MOUSEBUTTONDOWN, button=1, pos=ui.state_action_buttons['load_state'].center)
    assert ui.menu_open and all(command[0] == 'select_state_slot' for command in ui.host_commands)


def test_rotation_is_optional_and_changes_only_host_image(ui):
    pg = ui.pg
    frame = ui.display.frames['main']
    frame.image.putdata([(x * 3, y * 2, (x + y) % 256)
                         for y in range(frame.image.height) for x in range(frame.image.width)])
    original = frame.image.tobytes(), frame.digest, ui.display.screen('main').size
    assert not ui.rotation_controls and not ui.rotation_buttons and ui.rotation == 0
    ui.set_option('display.rotation_controls', True, notify=False)
    for turns in range(1, 5):
        post(ui, pg.MOUSEBUTTONDOWN, button=1, pos=ui.rotation_buttons['right'].center)
        post(ui, pg.MOUSEBUTTONUP, button=1, pos=(-1, -1))
        ui.present()
        assert ui.rotation == (turns * 90) % 360
        expected = frame.image.rotate(-ui.rotation, expand=True).resize(ui.main_rect.size, Image.Resampling.NEAREST)
        assert pg.image.tobytes(ui.screen.subsurface(ui.main_rect), 'RGB') == expected.tobytes()
        native_size = (frame.image.height, frame.image.width) if turns % 2 else frame.image.size
        assert ui.main_rect.size == tuple(value * ui.scale for value in native_size)
        assert (frame.image.tobytes(), frame.digest, ui.display.screen('main').size) == original
        for rect in ui.rotation_buttons.values():
            assert ui.screen.get_rect().contains(rect)
            assert not rect.colliderect(ui.main_rect.inflate(6, 6))
            assert all(not rect.colliderect(button) for button, _, _ in ui.buttons)
    assert not ui.host_commands and not ui.keymap.pressed


def test_native_geometry_and_status_remain_outside_original_pixels(ui):
    ui.set_notice('Retained error')
    ui.set_status('New progress')
    ui.display = fixture_display((80, 60))
    ui.present()
    assert ui.main_rect.size == (160, 120)
    for rect in (ui.status_rect, ui.help_rect, ui.footer_rect):
        assert ui.screen.get_rect().contains(rect)
        assert not rect.colliderect(ui.main_rect.inflate(6, 6))
        assert all(not rect.colliderect(button) for button, _, _ in ui.buttons)
    assert ui.notice == 'Retained error'
    expected = ui.display.frames['main'].image.resize(ui.main_rect.size, Image.Resampling.NEAREST)
    assert ui.pg.image.tobytes(ui.screen.subsurface(ui.main_rect), 'RGB') == expected.tobytes()
    assert ui.FOOTER_TEXT == 'With 🩶 by Tim Abdiukov'
    assert ui.screen.get_at((0, ui.footer_rect.centery)) == ui.pg.Color(CHROME)
    attribution = ui.screen.subsurface(ui.footer_rect)
    middle = ui.pg.Rect(0, 0, 100, attribution.get_height())
    middle.centerx = attribution.get_width() // 2
    assert bytes((166, 172, 181)) in ui.pg.image.tobytes(attribution.subsurface(middle), 'RGB')


@pytest.mark.parametrize('device', ['lg-w5200', 'alcatel-ot715'])
@pytest.mark.parametrize('size,scale,rotation', [((100, 100), 1, 0),
                                               ((1280, 720), 2, 90),
                                               ((1280, 1024), 4, 270)])
def test_device_keypads_stay_centered_and_clickable_across_resize_and_rotation(
        tmp_path, monkeypatch, device, size, scale, rotation):
    monkeypatch.setenv('SDL_VIDEODRIVER', 'dummy')
    monkeypatch.setenv('SDL_AUDIODRIVER', 'dummy')
    if device == 'lg-w5200':
        from w5200.display import Display, PygameUI
        display = Display({'scale': scale, 'dump_frames': False, 'startup_logo': False}, tmp_path)
        window = PygameUI(display)
    else:
        from ot715.input import Keypad
        from ot715.window import OT715Window
        window = OT715Window(SimpleNamespace(frames={}), Keypad(), scale=scale)
    try:
        window.set_option('display.rotation_controls', True, notify=False)
        window.rotate_image(rotation // 90)
        window.resize(size)
        rects = [rect for rect, _, _ in window.buttons]
        top, bottom = min(rect.top for rect in rects), max(rect.bottom for rect in rects)
        # Equal free space above and below the phone controls, with the host
        # menus and bottom status area still accessible at the minimum size.
        assert top >= 48 and bottom < window.status_rect.top
        assert abs((top - 48) - (window.status_rect.top - bottom)) <= 1
        assert all(window.screen.get_rect().contains(rect) for rect in rects)
        assert all(not rect.colliderect(window.main_rect) for rect in rects)
        if window.secondary_rect:
            assert all(not rect.colliderect(window.secondary_rect) for rect in rects)
        rect, key, _ = window.buttons[0]
        # The visual D-pad stays screen-relative after turning the LCD.
        direction_names = window.spec.direction_keys
        target = (direction_names[(direction_names.index(key) - rotation // 90) % 4]
                  if key in direction_names else key)
        window.pg.event.clear()
        assert post(window, window.pg.MOUSEBUTTONDOWN, button=1, pos=rect.center) == [
            (window.keymap.logical_keys[target], 1, f'Virtual:{key}')]
        assert post(window, window.pg.MOUSEBUTTONUP, button=1, pos=(-1, -1)) == [
            (window.keymap.logical_keys[target], 0, f'Virtual:{key}')]
    finally:
        window.close()


def test_event_adapter_receives_symbols_without_changing_scancode_contract(ui):
    pg = ui.pg
    # Only this model-supplied adapter interprets Unicode; the shell uses the
    # original scancode path when transition_event/is_bound are absent.
    assert post(ui, pg.KEYDOWN, key=pg.K_z, scancode=pg.KSCAN_KP9, unicode='a') == [('first', 1, 'A')]
    assert post(ui, pg.KEYUP, key=pg.K_z, scancode=pg.KSCAN_KP9) == [('first', 0, 'A')]


def test_explicit_unavailable_sim_ignores_mouse_and_f9(ui):
    ui.set_sim_state(False, available=False)
    pg = ui.pg
    post(ui, pg.KEYDOWN, key=pg.K_F9, unicode='')
    post(ui, pg.KEYUP, key=pg.K_F9)
    open_sim(ui)
    post(ui, pg.MOUSEBUTTONDOWN, button=1, pos=ui.sim_button.center)
    post(ui, pg.MOUSEBUTTONUP, button=1, pos=ui.sim_button.center)
    assert not ui.host_commands and ui.sim_label == 'SIM unavailable'
    ui.set_sim_state(False, available=True)
    ui._close_menu()
    post(ui, pg.KEYDOWN, key=pg.K_F9, unicode='')
    assert list(ui.host_commands) == ['sim_toggle']


def test_pending_restart_still_consumes_physical_releases(ui):
    pg = ui.pg
    post(ui, pg.KEYDOWN, key=pg.K_a, unicode='a')
    ui._request_restart('reset')
    assert post(ui, pg.KEYUP, key=pg.K_a) == [('first', 0, 'A')]
    assert not ui.keymap.pressed
    assert post(ui, pg.KEYDOWN, key=pg.K_a, unicode='a') == []
    assert list(ui.host_commands) == [('reset', None)]


@pytest.mark.parametrize('operation', ['import_nvram', 'export_nvram'])
def test_portable_nvram_actions_choose_path_at_host_boundary_without_guest_input(ui, monkeypatch, operation):
    from phoneemu import host_actions
    choices = []
    monkeypatch.setattr(host_actions, 'choose_nvram',
                        lambda **options: choices.append(options) or 'user choice.ppnv')
    open_nvram(ui)
    assert post(ui, ui.pg.MOUSEBUTTONDOWN, button=1,
                pos=ui.nvram_items[operation].center) == []
    assert choices == [{'export': operation == 'export_nvram', 'device_id': ui.spec.device_id}]
    assert list(ui.host_commands) == [(operation, 'user choice.ppnv')]
    assert ui.take_nvram_path() == 'user choice.ppnv' and ui.take_nvram_path() is None
    assert not ui.menu_open and not ui.keymap.pressed


@pytest.mark.parametrize('outcome', ['cancel', 'failure'])
def test_nvram_chooser_cancel_or_failure_retains_running_phone(ui, monkeypatch, outcome):
    from phoneemu import host_actions

    def choose(**options):
        if outcome == 'failure':
            raise OSError('desktop chooser unavailable')
        return None

    monkeypatch.setattr(host_actions, 'choose_nvram', choose)
    open_nvram(ui)
    post(ui, ui.pg.MOUSEBUTTONDOWN, button=1, pos=ui.nvram_items['import_nvram'].center)
    assert not ui.host_commands and not ui.closed and ui.take_nvram_path() is None
    assert ui.restart_requested is None
    if outcome == 'failure':
        assert 'desktop chooser unavailable' in ui.notice and ui._notice_deadline is None


def test_shared_reset_nvram_confirmation_defaults_to_cancel_even_without_legacy_capability(ui, monkeypatch):
    rendered = []
    render = ui.font.render

    def record(text, *args):
        rendered.append(text)
        return render(text, *args)

    monkeypatch.setattr(ui.font, 'render', record)
    open_nvram(ui)
    post(ui, ui.pg.MOUSEBUTTONDOWN, button=1, pos=ui.delete_button.center)
    post(ui, ui.pg.MOUSEBUTTONUP, button=1, pos=ui.delete_button.center)
    assert ui.delete_confirmation and not ui.host_commands
    assert ui.confirm_rect.topleft == ui.nvram_menu_rect.topleft
    assert ui.delete_focus == 1
    assert ui.confirm_rect.contains(ui.delete_confirm_rect)
    assert ui.confirm_rect.contains(ui.delete_cancel_rect)
    ui.present()
    assert rendered[-2:] == ['Clear saved phone data', 'and reboot the phone?']
    assert all(ui.font.size(line)[0] <= ui.confirm_rect.width - 32 for line in rendered[-2:])
    post(ui, ui.pg.KEYDOWN, key=ui.pg.K_RETURN)
    assert not ui.delete_confirmation and not ui.host_commands
    post(ui, ui.pg.MOUSEBUTTONDOWN, button=1, pos=ui.delete_button.center)
    post(ui, ui.pg.MOUSEBUTTONUP, button=1, pos=ui.delete_button.center)
    post(ui, ui.pg.KEYDOWN, key=ui.pg.K_LEFT)
    assert ui.delete_focus == 0
    post(ui, ui.pg.KEYDOWN, key=ui.pg.K_ESCAPE)
    post(ui, ui.pg.MOUSEBUTTONDOWN, button=1, pos=ui.delete_button.center)
    post(ui, ui.pg.MOUSEBUTTONUP, button=1, pos=ui.delete_button.center)
    assert ui.delete_confirmation and ui.delete_focus == 1
    post(ui, ui.pg.MOUSEBUTTONDOWN, button=1, pos=ui.delete_confirm_rect.center)
    assert list(ui.host_commands) == [('delete_nvram', None)]


def test_rebind_retains_sim_mouse_latch_and_queued_release_when_requested(ui):
    pg = ui.pg
    open_sim(ui)
    post(ui, pg.MOUSEBUTTONDOWN, button=1, pos=ui.sim_button.center)
    assert list(ui.host_commands) == ['sim_toggle']
    ui.rebind_display(fixture_display(), {}, preserve_input_latches=True)
    open_sim(ui)
    post(ui, pg.MOUSEBUTTONDOWN, button=1, pos=ui.sim_button.center)
    assert not ui.host_commands
    post(ui, pg.MOUSEBUTTONUP, button=1, pos=ui.sim_button.center)
    post(ui, pg.KEYDOWN, key=pg.K_F9, unicode='')
    pg.event.post(pg.event.Event(pg.KEYUP, key=pg.K_F9))
    ui.rebind_display(fixture_display(), {}, preserve_input_latches=True)
    ui.poll()
    assert not ui.sim_key_held
    post(ui, pg.KEYDOWN, key=pg.K_F9, unicode='')
    assert list(ui.host_commands) == ['sim_toggle']


@pytest.mark.parametrize('ending', ['drag', 'leave', 'quit'])
def test_mouse_release_and_quit_preserve_keyboard_ownership(ui, ending):
    pg = ui.pg
    post(ui, pg.KEYDOWN, key=pg.K_a, unicode='a')
    cancel = next(rect for rect, key, _ in ui.buttons if key == 'cancel')
    assert post(ui, pg.MOUSEBUTTONDOWN, button=1, pos=cancel.center) == [('second', 1, 'Virtual:cancel')]
    if ending == 'drag':
        events = post(ui, pg.MOUSEMOTION, pos=(-1, -1))
    elif ending == 'leave':
        events = post(ui, pg.WINDOWLEAVE)
    else:
        pg.event.post(pg.event.Event(pg.QUIT))
        pg.event.post(pg.event.Event(pg.KEYDOWN, key=pg.K_b, unicode='a'))
        events = ui.poll()
    assert ('second', 0, 'Virtual:cancel') in events
    assert bool(ui.keymap.pressed) is (ending != 'quit')
    if ending == 'quit':
        assert ui.closed and ui.poll() == []
