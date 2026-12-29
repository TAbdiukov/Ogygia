"""Host menus show device instructions and retire a phone before ROM launch."""
import json
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from phoneemu import about_logo, host_actions
from phoneemu.screen_palettes import DEVICE_DEFAULT
from ot715.input import Keypad
from ot715.window import OT715Window


def test_bundled_guides_keep_each_verified_phone_route_separate():
    lg = host_actions.language_guide('lg-w5200')
    ot = host_actions.language_guide('alcatel-ot715')
    ot756 = host_actions.language_guide('alcatel-ot756')
    ot208 = host_actions.language_guide('alcatel-ot208')
    assert any('F1 > click phone 4 > phone 3 > phone 4 (Language)' in step for step in lg)
    assert any('Tools' in step for step in ot)
    assert any('phone 6 (Settings), then phone 4 (Language)' in step for step in ot)
    assert any('Up x2 > Enter > Backspace (C) to save' in step for step in ot)
    assert any('Down once > Enter (OK)' in step for step in lg)
    assert len(lg) <= 4 and len(ot) <= 5
    assert any('Latin' in step and 'Input mode' in step for step in ot)
    assert not any('Tools' in step for step in lg)
    assert len(ot756) <= 4
    assert any('Enter > 8' in step and '> 5' in step and '> 2' in step for step in ot756)
    assert any('Up twice' in step and 'Backspace (C)' in step for step in ot756)
    assert len(ot208) <= 4
    assert any('Down x4' in step and 'Instellingen' in step for step in ot208)
    assert any('More settings' in step and 'Languages' in step for step in ot208)
    assert any('Down once > Enter' in step and 'English' in step for step in ot208)
    assert host_actions.language_guide('../alcatel-ot715') is None


@pytest.mark.parametrize('content', [None, '{', '[]', '{"device_id": "future-phone", "steps": []}',
                                     '{"device_id": "other", "steps": ["Wrong phone"]}',
                                     '{"device_id": "alcatel-ot715", "steps": [""]}',
                                     '{"device_id": "alcatel-ot715", "steps": [1]}'])
@pytest.mark.parametrize('name,loader', [('language-guide.json', host_actions.language_guide),
                                        ('no-sim-guide.json', host_actions.no_sim_guide)])
def test_missing_or_malformed_optional_guides_are_unavailable(tmp_path, monkeypatch, content, name, loader):
    monkeypatch.setattr(host_actions, 'definition_directory', lambda: tmp_path)
    folder = tmp_path / 'alcatel-ot715'
    folder.mkdir()
    if content is not None:
        (folder / name).write_text(content, encoding='utf8')
    assert loader('alcatel-ot715') is None
    assert loader('../alcatel-ot715') is None


def test_future_bundled_device_can_add_instructions_without_renderer_edits(tmp_path, monkeypatch):
    from phoneemu import device_definition
    monkeypatch.setattr(host_actions, 'definition_directory', lambda: tmp_path)
    monkeypatch.setattr(device_definition, 'device_ids', lambda: ('future-phone',))
    folder = tmp_path / 'future-phone'
    folder.mkdir()
    (folder / 'language-guide.json').write_text(json.dumps(dict(device_id='future-phone', steps=['Open Settings.'])))
    assert host_actions.language_guide('future-phone') == ('Open Settings.',)


def test_new_rom_launch_uses_detection_without_old_phone_specific_arguments(tmp_path, monkeypatch):
    image = tmp_path / 'other phone.dat'
    image.write_bytes(b'external fixture')
    args = host_actions.firmware_command(image)
    assert args == [host_actions.sys.executable, str(Path(host_actions.__file__).resolve().parents[2] / 'run.py'), str(image)]
    monkeypatch.setattr(host_actions.sys, 'frozen', True, raising=False)
    assert host_actions.firmware_command(image) == [host_actions.sys.executable, str(image)]
    with pytest.raises(ValueError, match='existing firmware'):
        host_actions.firmware_command(tmp_path / 'missing')


@pytest.mark.parametrize('device_id,filename', [
    ('lg-w5200', 'lg-w5200.ppnv'), ('alcatel-ot715', 'alcatel-ot715.ppnv'),
])
def test_export_nvram_suggests_the_current_device_filename(monkeypatch, device_id, filename):
    import sys
    from unittest.mock import Mock

    root = Mock()
    save = Mock(return_value='user choice.ppnv')
    monkeypatch.setitem(sys.modules, 'tkinter', SimpleNamespace(
        Tk=lambda: root, filedialog=SimpleNamespace(asksaveasfilename=save),
    ))
    assert host_actions.choose_nvram(export=True, device_id=device_id) == 'user choice.ppnv'
    assert save.call_args.kwargs['initialfile'] == filename
    assert save.call_args.kwargs['defaultextension'] == '.ppnv'
    root.destroy.assert_called_once_with()


@pytest.fixture
def ui(monkeypatch):
    monkeypatch.setenv('SDL_VIDEODRIVER', 'dummy')
    window = OT715Window(SimpleNamespace(frames={}), Keypad(), scale=1)
    window.pg.event.clear()
    yield window
    window.close()


def click(ui, rect):
    ui.pg.event.post(ui.pg.event.Event(ui.pg.MOUSEBUTTONDOWN, button=1, pos=rect.center))
    ui.pg.event.post(ui.pg.event.Event(ui.pg.MOUSEBUTTONUP, button=1, pos=rect.center))
    return ui.poll()


def test_top_menu_has_separate_sim_group_and_closes_owned_contacts(ui, monkeypatch):
    rendered = []
    render = ui.menu_font.render

    def record(text, *args):
        rendered.append(text)
        return render(text, *args)

    monkeypatch.setattr(ui.menu_font, 'render', record)
    pg = ui.pg
    pg.event.post(pg.event.Event(pg.KEYDOWN, key=pg.K_RETURN))
    assert ui.poll()
    assert click(ui, ui.menu_tabs['phone'])
    assert ui.menu_group == 'phone' and ui.menu_open
    assert not ui.keymap.pressed and not ui.host_commands
    ui.present()
    assert 'Reboot phone' in rendered
    assert tuple(ui.menu_tabs) == (
        'file', 'emulation', 'nvram', 'phone', 'sim', 'interfaces', 'internet', 'screen', 'help',
    )
    assert set(ui.phone_items) == {'reset', 'language'}
    assert set(ui.nvram_items) == {'import_nvram', 'export_nvram', 'delete_nvram'}
    assert set(ui.sim_items) == {'sim'}
    rendered.clear()
    click(ui, ui.menu_tabs['nvram'])
    ui.present()
    assert [text for text in rendered if text.startswith(('Import', 'Export', 'Reset'))] == [
        'Import…', 'Export…', 'Reset NVRAM']


@pytest.mark.parametrize('inserted', [False, True])
@pytest.mark.parametrize('method', ['mouse', 'keyboard'])
def test_sim_menu_toggles_only_host_card_action(ui, inserted, method):
    ui.set_sim_state(inserted, available=True)
    click(ui, ui.menu_tabs['sim'])
    assert ui.menu_group == 'sim' and ui.menu_open
    assert ui.sim_label == ('Eject SIM (F9)' if inserted else 'Insert SIM (F9)')
    if method == 'mouse':
        click(ui, ui.sim_items['sim'])
    else:
        ui.pg.event.post(ui.pg.event.Event(ui.pg.KEYDOWN, key=ui.pg.K_RETURN))
        assert ui.poll() == []
    assert list(ui.host_commands) == ['sim_toggle']
    assert ui.sim_inserted == inserted and not ui.keymap.pressed and not ui.menu_open


def test_sim_group_keyboard_navigation_and_unavailable_state(ui):
    ui.set_sim_state(False, available=False)
    click(ui, ui.menu_tabs['nvram'])
    for group in ('phone', 'sim'):
        ui.pg.event.post(ui.pg.event.Event(ui.pg.KEYDOWN, key=ui.pg.K_RIGHT))
        assert ui.poll() == [] and ui.menu_group == group
    ui.pg.event.post(ui.pg.event.Event(ui.pg.KEYDOWN, key=ui.pg.K_RETURN))
    assert ui.poll() == [] and not ui.host_commands and ui.sim_label == 'SIM unavailable'
    assert ui.menu_open
    for group in ('interfaces', 'internet', 'screen'):
        ui.pg.event.post(ui.pg.event.Event(ui.pg.KEYDOWN, key=ui.pg.K_RIGHT))
        assert ui.poll() == [] and ui.menu_group == group
    click(ui, ui.menu_tabs['help'])
    assert ui.menu_group == 'help'
    ui.pg.event.post(ui.pg.event.Event(ui.pg.KEYDOWN, key=ui.pg.K_RIGHT))
    assert ui.poll() == [] and ui.menu_group == 'file'


@pytest.mark.parametrize('action,url', [
    ('wiki', 'https://lpcwiki.miraheze.org/wiki/Main_Page'),
    ('support', 'https://discord.gg/83qJNqt48c'),
])
def test_community_links_open_only_on_explicit_host_action(ui, monkeypatch, action, url):
    import webbrowser
    opened = []
    monkeypatch.setattr(webbrowser, 'open', lambda address, *, new: opened.append((address, new)) or True)
    click(ui, ui.menu_tabs['help'])
    ui.present()
    assert opened == [] and ui.screen.get_rect().contains(ui.help_menu_rect)
    assert click(ui, ui.help_items[action]) == []
    assert opened == [(url, 2)] and not ui.menu_open
    assert not ui.host_commands and not ui.keymap.pressed
    with pytest.raises(ValueError, match='Unknown help link'):
        host_actions.open_help_link('arbitrary-url')
    assert len(opened) == 1


def test_shared_support_link_uses_the_requested_menu_label(ui):
    assert ui.help_links['support'][0] == 'ROMphonix Club Discord server'


@pytest.mark.parametrize('failure', [False, OSError('browser unavailable')])
def test_unavailable_browser_keeps_phone_running_with_notice(ui, monkeypatch, failure):
    def unavailable(action):
        if isinstance(failure, Exception):
            raise failure
        return failure
    monkeypatch.setattr(host_actions, 'open_help_link', unavailable)
    click(ui, ui.menu_tabs['help'])
    click(ui, ui.help_items['wiki'])
    assert not ui.closed and not ui.menu_open and 'Cannot open the browser' in ui.notice
    assert not ui.host_commands and not ui.keymap.pressed


@pytest.mark.parametrize('method', ['mouse', 'keyboard'])
def test_about_uses_shared_version_registry_attribution_and_blocks_guest_input(ui, method, monkeypatch):
    from phoneemu import __version__, info_dialog
    titles = []
    draw_info = info_dialog.draw_info_dialog

    def record_title(pg, screen, font, small, title, *args, **kwargs):
        titles.append(title)
        return draw_info(pg, screen, font, small, title, *args, **kwargs)

    monkeypatch.setattr(info_dialog, 'draw_info_dialog', record_title)
    ui.set_option('input.allow_any', True)
    ui.host_commands.clear()
    click(ui, ui.menu_tabs['help'])
    if method == 'mouse':
        click(ui, ui.help_items['about'])
    else:
        for _ in range(2):
            ui.pg.event.post(ui.pg.event.Event(ui.pg.KEYDOWN, key=ui.pg.K_DOWN))
        ui.pg.event.post(ui.pg.event.Event(ui.pg.KEYDOWN, key=ui.pg.K_RETURN))
        assert ui.poll() == []
    ui.present()
    assert ui.pg.display.get_caption()[0] == 'Ogygia - Alcatel OT-715'
    assert titles and set(titles) == {'About Ogygia'}
    assert ui.about_open and ui.about_version == __version__
    assert {'Alcatel OT-715', 'LG W5200'} <= set(ui.about_devices)
    assert ui.screen.get_rect().contains(ui.about_rect)
    assert ui.about_rect.contains(ui.about_close_rect)
    pixels = ui.pg.image.tobytes(ui.screen.subsurface(ui.about_rect), 'RGB')
    assert bytes((166, 172, 181)) in pixels  # Same font-independent gray heart.
    for key in (ui.pg.K_1, ui.pg.K_F2, ui.pg.K_F3, ui.pg.K_F4, ui.pg.K_F9):
        ui.pg.event.post(ui.pg.event.Event(ui.pg.KEYDOWN, key=key))
        ui.pg.event.post(ui.pg.event.Event(ui.pg.KEYUP, key=key))
    ui.pg.event.post(ui.pg.event.Event(ui.pg.TEXTINPUT, text='No phone input'))
    assert ui.poll() == [] and not ui.host_commands and not ui.keymap.pressed
    assert ui.state_slot == 1
    if method == 'mouse':
        click(ui, ui.about_close_rect)
    else:
        ui.pg.event.post(ui.pg.event.Event(ui.pg.KEYDOWN, key=ui.pg.K_ESCAPE))
        assert ui.poll() == []
    assert not ui.about_open and not ui.menu_open


def test_about_device_list_follows_new_bundled_devices_without_ui_edits(monkeypatch):
    from phoneemu import __version__, device_definition
    monkeypatch.setattr(device_definition, 'device_ids', lambda: ('future-phone',))
    monkeypatch.setattr(device_definition, 'get_device_definition',
                        lambda identity: SimpleNamespace(display_name='Future Phone'))
    assert host_actions.about_details() == (__version__, ('Future Phone',))


def test_about_animates_on_w5200_without_an_sdl_timer(monkeypatch, tmp_path):
    from w5200.display import Display, PygameUI

    monkeypatch.setenv('SDL_VIDEODRIVER', 'dummy')
    display = Display({'scale': 1, 'dump_frames': False}, tmp_path)
    display.capture(lambda address, size: bytes(size))
    ui = PygameUI(display, host_settings={'screen_palette': DEVICE_DEFAULT})
    try:
        ui.pg.event.clear()
        ticks = 0
        monkeypatch.setattr(ui.pg.time, 'get_ticks', lambda: 0)
        monkeypatch.setattr(about_logo, 'monotonic_ns', lambda: ticks * 1_000_000)
        assert click(ui, ui.menu_tabs['help']) == []
        assert click(ui, ui.help_items['about']) == []
        ui.present()

        assert ui.about_logo.rect is not None
        lcd = ui.screen.subsurface(ui.about_logo._lcd_rect(ui.about_logo.rect))
        first_frame = ui.pg.image.tobytes(lcd, 'RGB')
        assert not ui.dirty
        ticks += 600
        ui.present()
        assert ui.pg.image.tobytes(lcd, 'RGB') != first_frame
    finally:
        ui.close()


def test_about_lcd_animates_and_routes_only_the_crescent_to_the_browser(ui, monkeypatch, tmp_path):
    import webbrowser

    from phoneemu.about_logo import BREACH_MS, GRID, LANDING_MS, STARS, WAKE_MS
    from phoneemu.screen_palettes import palette_swatches

    pg = ui.pg
    ticks = 0
    opened = []
    monkeypatch.setattr(about_logo, 'monotonic_ns', lambda: ticks * 1_000_000)
    monkeypatch.setattr(webbrowser, 'open', lambda url, *, new: opened.append((url, new)))
    monkeypatch.setattr(ui, '_palette_preference', tmp_path / 'screen-palette.txt')
    ui.resize((770, 680))

    def open_about(palette):
        assert click(ui, ui.menu_tabs['screen']) == []
        assert click(ui, ui.palette_buttons[palette]) == []
        assert click(ui, ui.menu_tabs['help']) == []
        assert click(ui, ui.help_items['about']) == []
        ui.present()
        return ui.about_logo._lcd_rect(ui.about_logo.rect)

    def spot(area, x, y):
        return pg.Rect(area.x + area.width * x // 64, area.y + area.height * y // 78, 1, 1)

    def lcd_pixels(area):
        return pg.image.tobytes(ui.screen.subsurface(area), 'RGB')

    def lcd_band(lcd, first, last):
        top = spot(lcd, 0, first).top
        return pg.Rect(lcd.left, top, lcd.width, spot(lcd, 0, last).top - top)

    lcd = open_about('green')
    sky = spot(lcd, 38, 21)
    green = ui.screen.get_at(sky.center)
    water = lcd_band(lcd, 61, 78)
    shore = lcd_band(lcd, 43, 61)
    idle_sky = lcd_pixels(lcd_band(lcd, 14, 23))
    initial_water = lcd_pixels(water)
    initial_shore = lcd_pixels(shore)
    initial_birds = lcd_pixels(lcd_band(lcd, 24, 40))
    ticks = 80
    ui.present()
    assert lcd_pixels(water) == initial_water
    ticks = 160
    ui.present()
    assert lcd_pixels(lcd_band(lcd, 24, 40)) == initial_birds
    ticks = 600
    ui.present()
    assert lcd_pixels(lcd_band(lcd, 24, 40)) != initial_birds
    assert ui.about_logo.celestial is None and lcd_pixels(water) != initial_water
    assert lcd_pixels(shore) == initial_shore
    assert lcd_pixels(lcd_band(lcd, 14, 23)) == idle_sky
    before_sun = lcd_pixels(lcd)
    birds = lcd_pixels(lcd_band(lcd, 24, 40))
    unlit_water = lcd_pixels(water)
    assert click(ui, spot(lcd, 27, 25)) == []
    ui.present()
    assert ui.about_logo.celestial is not None and lcd_pixels(lcd) != before_sun
    assert lcd_pixels(lcd_band(lcd, 24, 40)) == birds
    reflection = lcd_pixels(water)
    assert reflection != unlit_water
    sx, sy = ui.about_logo.celestial
    assert click(ui, spot(lcd, sx, sy)) == [] and ui.about_logo.celestial == (sx, sy)
    assert click(ui, spot(lcd, 7, 25)) == [] and ui.about_logo.celestial is None
    ui.present()
    assert lcd_pixels(water) == unlit_water
    assert click(ui, spot(lcd, 27, 25)) == [] and ui.about_logo.celestial is not None
    ticks += 160
    ui.present()
    assert lcd_pixels(water) != reflection
    breach_started = ticks
    assert click(ui, spot(lcd, 32, 68)) == []
    sun = ui.about_logo.celestial
    assert sun is not None
    breach = ui.about_logo.breach
    assert breach[0] < GRID[0] // 2
    ticks = breach_started + 1600
    assert click(ui, spot(lcd, 55, 70)) == []
    assert ui.about_logo.celestial == sun
    ui.present()
    during_breach = lcd_pixels(lcd)
    assert ui.about_logo.breach == breach and ui.about_logo.wake is None
    ui.about_logo.breach = None
    ui.dirty = True
    ui.present()
    assert lcd_pixels(lcd) != during_breach
    ui.about_logo.breach = breach
    ticks = breach_started + BREACH_MS
    ui.present()
    assert ui.about_logo.breach is None and ui.about_logo.wake is not None
    assert ui.about_logo.wake[1] == breach_started + LANDING_MS
    assert ui.about_logo.wake[0] > GRID[0] // 2
    splash_water = lcd_pixels(water)
    wake = ui.about_logo.wake
    ui.about_logo.wake = None
    ui.dirty = True
    ui.present()
    assert lcd_pixels(water) != splash_water
    ui.about_logo.wake = wake
    ticks = breach_started + LANDING_MS + 1600
    ui.present()
    assert ui.about_logo.wake == wake
    late_wake = lcd_pixels(water)
    ui.about_logo.wake = None
    ui.dirty = True
    ui.present()
    assert lcd_pixels(water) != late_wake
    ui.about_logo.wake = wake
    ticks = breach_started + LANDING_MS + WAKE_MS
    ui.present()
    assert ui.about_logo.wake is None
    assert not opened
    assert click(ui, ui.about_close_rect) == []

    lcd = open_about('one-day')
    sky = spot(lcd, 38, 21)
    assert ui.screen.get_at(sky.center) != green
    assert click(ui, spot(lcd, 51, 53)) == []  # The island is inert.
    assert ui.about_logo.celestial is None
    star_area = lcd_band(lcd, 14, 23)
    stars = lcd_pixels(star_area)
    ticks += 480
    ui.present()
    assert lcd_pixels(star_area) != stars
    x, y, _ = STARS[1]
    star = pg.Rect(lcd.x + lcd.width * (2 * x + 1) // (2 * GRID[0]),
                   lcd.y + lcd.height * (2 * y + 1) // (2 * GRID[1]), 1, 1)
    assert tuple(ui.screen.get_at(star.center))[:3] in palette_swatches('one-day')
    assert click(ui, star) == [] and ui.about_logo.celestial is not None
    assert click(ui, star) == [] and ui.about_logo.celestial is None and not opened
    birds = lcd_pixels(lcd_band(lcd, 24, 40))
    water = lcd_band(lcd, 61, 78)
    unlit_water = lcd_pixels(water)
    untouched = pg.Rect(water.left, water.top, lcd.width // 8, water.height)
    outside_reflection = lcd_pixels(untouched)
    assert click(ui, spot(lcd, 27, 25)) == []
    ui.present()
    assert lcd_pixels(lcd_band(lcd, 24, 40)) == birds
    reflection = lcd_pixels(water)
    assert reflection != unlit_water and lcd_pixels(untouched) == outside_reflection
    ticks += 160
    ui.present()
    assert lcd_pixels(water) != reflection
    assert ui.about_logo.celestial is not None and not opened
    x, y = ui.about_logo.celestial
    assert click(ui, spot(lcd, x - 2, y + 2)) == []
    assert opened == [('https://youtu.be/rsbzM18flUY', 2)]
    assert not ui.host_commands and not ui.keymap.pressed


@pytest.mark.parametrize('dialog', ['about', 'language', 'no_sim'])
def test_long_host_information_stays_on_canvas_and_scrolls_without_guest_events(ui, monkeypatch, dialog):
    # About wraps a single comma-separated paragraph, which needs more entries than a step-by-step guide.
    long_names = tuple(f'Another supported phone {index}' for index in range(128))
    if dialog == 'about':
        monkeypatch.setattr(host_actions, 'about_details', lambda: ('test', long_names))
        click(ui, ui.menu_tabs['help'])
        click(ui, ui.help_items['about'])
    elif dialog == 'language':
        ui.language_steps = long_names
        click(ui, ui.menu_tabs['phone'])
        click(ui, ui.phone_items['language'])
    else:
        ui.no_sim_steps = long_names
        ui._layout()
        click(ui, ui.menu_tabs['sim'])
        click(ui, ui.sim_items['no_sim'])
    ui.resize((100, 100))
    ui.present()
    rect = ui.about_rect if dialog == 'about' else ui.language_help_rect
    close = ui.about_close_rect if dialog == 'about' else ui.language_close_rect
    assert ui.screen.get_rect().contains(rect) and rect.contains(close)
    assert ui.info_scroll == 0 and ui.info_scroll_limit > 0
    ui.pg.event.post(ui.pg.event.Event(ui.pg.MOUSEWHEEL, y=-1))
    ui.pg.event.post(ui.pg.event.Event(ui.pg.KEYDOWN, key=ui.pg.K_PAGEDOWN))
    assert ui.poll() == [] and 0 < ui.info_scroll <= ui.info_scroll_limit
    ui.present()
    assert not ui.host_commands and not ui.keymap.pressed
    ui.pg.event.post(ui.pg.event.Event(ui.pg.WINDOWFOCUSLOST))
    assert ui.poll() == [] and not ui.menu_open and not ui.about_open and not ui.phone_help_open


def test_language_help_is_host_only_and_blocks_phone_and_state_shortcuts(ui):
    click(ui, ui.menu_tabs['phone'])
    assert click(ui, ui.phone_items['language']) == []
    ui.present()
    assert ui.language_help_open and ui.screen.get_rect().contains(ui.language_help_rect)
    for key in (ui.pg.K_1, ui.pg.K_F2, ui.pg.K_F3, ui.pg.K_F4):
        ui.pg.event.post(ui.pg.event.Event(ui.pg.KEYDOWN, key=key))
        ui.pg.event.post(ui.pg.event.Event(ui.pg.KEYUP, key=key))
    assert ui.poll() == [] and not ui.host_commands and not ui.keymap.pressed
    assert ui.state_slot == 1
    click(ui, ui.language_close_rect)
    assert not ui.language_help_open and not ui.menu_open


def test_missing_language_help_is_still_a_usable_host_dialog(ui):
    ui.language_steps = None
    click(ui, ui.menu_tabs['phone'])
    click(ui, ui.phone_items['language'])
    ui.present()
    assert ui.language_help_open and not ui.host_commands
    click(ui, ui.language_close_rect)
    assert not ui.menu_open


def test_ot_c_and_phone_are_at_down_level(ui):
    buttons = {key: rect for rect, key, _ in ui.buttons}
    assert buttons['back'].top == buttons['down'].top == buttons['phone'].top
    assert buttons['back'].top > buttons['up'].top


def test_global_allow_any_is_opt_in_and_unsupported_device_typing_explains_it(ui):
    # OT now has a native text adapter. Exercise the shared unsupported-device
    # route explicitly instead of assuming every OT window lacks that adapter.
    ui.spec = replace(ui.spec, text_input_supported=False)
    assert not ui.allow_any
    click(ui, ui.menu_tabs['emulation'])
    click(ui, ui.menu_items['allow_any'])
    click(ui, ui.menu_tabs['emulation'])
    assert ui.allow_any and 'not supported' in ui.notice
    ui.host_commands.clear()
    ui.pg.event.post(ui.pg.event.Event(ui.pg.TEXTINPUT, text='Hello'))
    assert ui.poll() == [] and not ui.host_commands and not ui.keypad.held_keys
    ui.rebind(SimpleNamespace(frames={}), Keypad())
    assert ui.allow_any
    # A supported physical contact continues to work while the hack is enabled.
    # Numpad remains the physical phone keypad even with Direct typing on.
    ui.pg.event.post(ui.pg.event.Event(ui.pg.KEYDOWN, key=ui.pg.K_KP8,
                                     scancode=ui.pg.KSCAN_KP8))
    ui.pump()
    assert ui.keypad.held_keys == {'2'}


def test_file_cancel_keeps_phone_and_failed_dialog_reports_notice(ui, monkeypatch):
    monkeypatch.setattr(host_actions, 'choose_firmware', lambda: None)
    click(ui, ui.menu_tabs['file'])
    click(ui, ui.file_items['open_firmware'])
    assert not ui.closed and ui.open_firmware_path is None
    def fail():
        raise OSError('dialog unavailable')
    monkeypatch.setattr(host_actions, 'choose_firmware', fail)
    click(ui, ui.menu_tabs['file'])
    click(ui, ui.file_items['open_firmware'])
    assert not ui.closed and 'dialog unavailable' in ui.notice


def test_file_selection_retires_window_without_launching_before_phone_cleanup(ui, tmp_path, monkeypatch):
    image = tmp_path / 'another.dat'
    image.write_bytes(b'external fixture')
    monkeypatch.setattr(host_actions, 'choose_firmware', lambda: str(image))
    monkeypatch.setattr(host_actions, 'launch_firmware', lambda path: pytest.fail('The window must not launch before phone cleanup'))
    click(ui, ui.menu_tabs['file'])
    click(ui, ui.file_items['open_firmware'])
    assert ui.closed and ui.open_firmware_path == str(image)


@pytest.mark.parametrize('method', ['mouse', 'keyboard'])
def test_close_from_file_menu_stops_later_phone_events_in_same_batch(ui, method):
    pg = ui.pg
    click(ui, ui.menu_tabs['file'])
    if method == 'mouse':
        pg.event.post(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=ui.file_items['close'].center))
    else:
        ui.menu_focus = tuple(ui.file_items).index('close')
        pg.event.post(pg.event.Event(pg.KEYDOWN, key=pg.K_RETURN))
    pg.event.post(pg.event.Event(pg.KEYDOWN, key=pg.K_2))
    assert ui.poll() == []
    assert ui.closed and not ui.keymap.pressed and not ui.host_commands



@pytest.mark.parametrize('palette', [DEVICE_DEFAULT, 'green'])
def test_player_and_dashboard_use_independent_host_actions(ui, monkeypatch, tmp_path, palette):
    launched = []
    ui.player_firmware = 'original.dat'
    ui._palette_preference = tmp_path / 'screen-palette.txt'
    monkeypatch.setattr(host_actions, 'launch_player',
                        lambda device, firmware, **kw: launched.append((device, firmware, kw)))
    monkeypatch.setattr(host_actions, 'launch_dashboard',
                        lambda: pytest.fail('Dashboard launch must wait for phone cleanup'))
    click(ui, ui.menu_tabs['screen'])
    click(ui, ui.palette_buttons[palette])
    click(ui, ui.menu_tabs['file'])
    click(ui, ui.file_items['player'])
    assert launched == [('alcatel-ot715', 'original.dat', dict(volume=None, palette=palette))]
    assert not ui.closed
    click(ui, ui.menu_tabs['file'])
    click(ui, ui.file_items['dashboard'])
    assert ui.closed and ui.dashboard_requested
