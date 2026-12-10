"""Optimization policy, factory data and host confirmation contracts."""
from io import BytesIO
from struct import unpack_from
from types import SimpleNamespace

from PIL import Image
import pytest

from ot756 import session, startup_settings as settings
from ot756.sound_inspection import _Volume
from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from test_ot756_cli_defaults import window_fixture
from test_ot756_machine import firmware  # noqa: F401
from test_ot756_rom_library import controlled_library  # noqa: F401
from test_ot756_sim_host import post, window  # noqa: F401


@pytest.mark.parametrize('fresh', [False, True])
@pytest.mark.parametrize('mode', settings.MODES)
def test_startup_mode_resolves_against_committed_nvram(monkeypatch, fresh, mode):
    machine = SimpleNamespace(flash=SimpleNamespace(read_only=False, sectors={} if fresh else {1: b'delta'}))
    monkeypatch.setattr(settings, 'attach', lambda machine: None)
    settings.arm(machine, mode)
    expected = {'original-always': 'original', 'optimized-always': 'optimized',
                'optimized-first': 'optimized' if fresh else None}.get(mode)
    assert machine.startup_settings_mode == expected


def test_preference_round_trip_and_default(tmp_path):
    path = tmp_path / 'settings.json'
    assert settings.load_preferences(path) == 'optimized-first'
    for mode in settings.MODES:
        settings.save_preferences(path, mode)
        assert settings.load_preferences(path) == mode
    path.write_text('{"english": true, "light_grey": false}', encoding='utf8')
    assert settings.load_preferences(path) == settings.DEFAULT_MODE
    path.write_text('{"mode": true}', encoding='utf8')
    with pytest.raises(ValueError, match='optimization mode'):
        settings.load_preferences(path)


def click(ui, pos):
    post(ui, ui.pg.MOUSEBUTTONDOWN, button=1, pos=pos)
    post(ui, ui.pg.MOUSEBUTTONUP, button=1, pos=pos)


def test_optimization_slider_draws_inline_and_drags_between_four_stops(window):
    ui, pg = window, window.pg
    click(ui, ui.menu_tabs['emulation'].center)
    ui.present()
    section = ui.menu_items['optimizations']
    slider = ui.optimization_slider
    assert ui.menu_rect.contains(section) and ui.screen.get_rect().contains(ui.menu_rect)
    assert section.top >= ui.menu_items['load_state'].bottom
    assert section.contains(slider) and all(section.contains(rect) for rect in ui.optimization_buttons)
    assert len(ui.optimization_stops) == len(settings.MODES)
    assert ui.optimization_draft is None
    assert ui.optimization_mode == 'optimized-first'
    thumb_x, y = ui.optimization_stops[2], slider.centery
    thumb = ui._optimization_thumb()
    assert thumb.center == (thumb_x, y)
    assert (thumb.width, thumb.height) == (16, 22)
    post(ui, pg.KEYDOWN, key=pg.K_UP)
    assert ui.MENU_NAMES[ui.menu_focus] == 'optimizations'
    ui.present()
    assert ui.screen.get_at(thumb.midtop)[:3] == (255, 255, 255)
    mark_y = y + 17
    for x in ui.optimization_stops:
        assert ui.screen.get_at((x, mark_y)) != ui.screen.get_at((x + 1, mark_y))

    for index, x in enumerate(ui.optimization_stops):
        click(ui, (x, mark_y))
        assert ui.optimization_draft == index
        assert ui._optimization_thumb().centerx == x
    click(ui, (thumb_x, y))

    grip = 5
    post(ui, pg.MOUSEBUTTONDOWN, button=1, pos=(thumb_x + grip, y - 6))
    for index in (1, 0, 1, 2, 3):
        post(ui, pg.MOUSEMOTION, pos=(ui.optimization_stops[index] + grip, y - 6))
        assert ui.optimization_draft == index
        assert ui._optimization_thumb().centerx == ui.optimization_stops[index]
    post(ui, pg.MOUSEBUTTONUP, button=1, pos=(ui.optimization_stops[3] + grip, y - 6))
    post(ui, pg.MOUSEMOTION, pos=(slider.left, y))
    assert ui.optimization_draft == 3 and ui.take_action() is None
    assert ui.optimization_mode == settings.DEFAULT_MODE

    click(ui, ui.numpad_original_rect.center)
    assert ui.numpad_arrangement == 'original' and ui.menu_open
    click(ui, ui.menu_tabs['phone'].center)
    assert ui.menu_group == 'phone' and ui.optimization_draft is None
    click(ui, ui.menu_tabs['emulation'].center)
    assert ui._optimization_thumb().centerx == thumb_x


def test_optimization_slider_requires_apply_then_yes(window):
    ui, pg = window, window.pg
    click(ui, ui.menu_tabs['emulation'].center)
    click(ui, (ui.optimization_stops[3], ui.optimization_slider.centery))
    assert ui.optimization_draft == 3 and ui.take_action() is None
    click(ui, ui.optimization_buttons[1].center)
    assert ui.optimization_confirmation is True and ui.take_action() is None
    click(ui, ui.numpad_original_rect.center)
    assert ui.numpad_arrangement == 'phone' and ui.optimization_confirmation
    post(ui, pg.KEYDOWN, key=pg.K_RETURN)
    assert ui.optimization_confirmation is False and ui.take_action() is None
    assert ui.optimization_mode == settings.DEFAULT_MODE
    click(ui, ui.optimization_buttons[1].center)
    click(ui, ui.optimization_buttons[1].center)
    assert not ui.menu_open
    assert ui.take_action() == 'optimization_apply_requested'
    assert ui.take_optimization_request() == 'optimized-always'


def test_optimization_slider_keyboard_cancel_and_apply(window):
    ui, pg = window, window.pg
    for action in (pg.K_ESCAPE, pg.K_RETURN):
        click(ui, ui.menu_tabs['emulation'].center)
        post(ui, pg.KEYDOWN, key=pg.K_UP)
        assert ui.MENU_NAMES[ui.menu_focus] == 'optimizations'
        post(ui, pg.KEYDOWN, key=pg.K_LEFT)
        assert ui.optimization_draft == 1
        post(ui, pg.KEYDOWN, key=action)
        assert not ui.menu_open and ui.optimization_draft is None
        if action == pg.K_ESCAPE:
            assert ui.take_action() is None
    assert ui.take_action() == 'optimization_apply_requested'
    assert ui.take_optimization_request() == 'no-action'


@pytest.mark.parametrize('mode,reboots', [('original-always', True), ('no-action', False),
                                         ('optimized-first', False), ('optimized-always', True)])
def test_applied_slider_mode_persists_and_restarts_only_when_required(monkeypatch, tmp_path, mode, reboots):
    machine, replacement, ui, _, host = window_fixture(monkeypatch, tmp_path,
                                                        ['optimization_apply_requested'])
    machine.flash = SimpleNamespace(read_only=False)
    ui.take_optimization_request = lambda: mode
    modes, armed = [], []
    ui.set_optimization_mode = modes.append
    monkeypatch.setattr(settings, 'arm', lambda machine, mode: armed.append((machine, mode)))
    path = tmp_path / 'optimization.json'
    adopted, _, status, report = session.run_windowed(machine, host, max_quanta=1,
                                                      startup_preferences=path)
    assert status == 0 and report['resets'] == int(reboots)
    assert adopted is (replacement if reboots else machine)
    assert armed == ([(replacement, mode)] if reboots else [])
    assert modes == [settings.DEFAULT_MODE, mode]
    assert settings.load_preferences(path) == mode


def simulate_native_calls(mode, original):
    records, writes, traces = dict(original), {}, []
    scratch = bytearray(520)
    machine = SimpleNamespace(startup_settings_mode=mode,
        read=lambda address, size: scratch[address:address + size],
        write=lambda address, data: scratch.__setitem__(slice(address, address + len(data)), data),
        u32=lambda address: int.from_bytes(scratch[address:address + 4], 'little'),
        trace=lambda *args, **kwargs: traces.append(kwargs))
    bridge = object.__new__(settings.StartupSettings)
    bridge.machine, bridge.scratch = machine, 0
    application = bridge.apply(mode)
    status = None
    contents = {0x1234: b'\x00\x00\x00\x18ftyp3gp5', 0x5678: b'\xff\xd8\xff\xe0'}
    while True:
        try:
            operation, args = application.send(status)
        except StopIteration:
            return records, writes, traces
        if operation == settings.READ:
            selector, _, width = args
            machine.write(0, records[selector].to_bytes(width, 'little'))
        elif operation == settings.WRITE:
            selector, _, width = args
            assert width == settings.SETTINGS[selector][1]
            records[selector] = writes[selector] = int.from_bytes(scratch[:width], 'little')
        elif operation == settings.OPEN_IMAGE:
            current = contents[args[0]]
            machine.write(0, b'\0')
        elif operation == settings.READ_IMAGE:
            machine.write(0, current)
            machine.write(args[3], len(current).to_bytes(4, 'little'))
        else:
            assert operation == settings.CLOSE_IMAGE
        status = 0


def test_optimized_only_replaces_animated_power_media_and_original_restores_exact_values(capsys):
    factory = {selector: original for selector, (_, _, original) in settings.SETTINGS.items()}
    inputs = factory | {0x603A: 0x1234, 0x603B: 0x5678, 0x4444: 99}
    applied, writes, traces = simulate_native_calls('optimized', inputs)
    assert writes == {0x6073: 5, 0x607E: 1, 0x607F: 0, 0x603D: settings.STATIC_IMAGE,
                      0x603A: settings.STATIC_IMAGE, 0x608E: settings.ELECTRIC_BLUE,
                      0x6115: settings.STATIC_IMAGE, 0x6114: 2}
    assert applied[0x603B] == 0x5678 and applied[0x4444] == 99
    assert {t['selector']: t['previous'] for t in traces} == {key: inputs[key] for key in writes}
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == len(writes)
    prefix = '[OT756] Startup optimization (optimized defaults) | '
    assert prefix + 'Language (0x6073): Russian (0x99) -> English (0x05)' in lines
    assert prefix + 'Power-on image (0x603a): 0x00001234 -> Urban_Bridge.GIF (0x90a2a208)' in lines
    assert not simulate_native_calls('optimized', applied)[1]
    assert capsys.readouterr().out == ''
    restored, restore_writes, _ = simulate_native_calls('original', applied)
    assert restored == factory | {0x4444: 99}
    assert set(restore_writes) == set(writes) | {0x603B}


def test_startup_setting_reports_only_after_native_write_succeeds(capsys):
    bridge = object.__new__(settings.StartupSettings)
    bridge.machine = SimpleNamespace(startup_settings_mode='optimized', write=lambda address, data: None)
    bridge.scratch = 0
    operation = bridge.set(0x6073, 1, 5, current=0x99)
    assert next(operation) == (settings.WRITE, (0x6073, 0, 1))
    assert capsys.readouterr().out == ''
    with pytest.raises(Trap, match='startup settings write 0x6073 returned 0x1'):
        operation.send(1)
    assert capsys.readouterr().out == ''


def test_factory_settings_and_assets_match_supported_original_journals(firmware):
    raw = firmware.read_bytes()
    volume = _Volume(raw)
    for selector, (_, width, original) in settings.SETTINGS.items():
        logical = (0xE7 if selector < 0x6100 else 0x1CE) + (selector & 255)
        row, = volume.headers[logical]
        assert row['kind'] == 14
        p = row['payload']
        size, count = unpack_from('<HH', raw, p)
        active, = (i for i in range(count) if (raw[p + 4 + i // 2] >> (4 if i % 2 == 0 else 0)) & 15 == 1)
        offset = p + 4 + (count + 1) // 2 + active * size
        assert width <= size and int.from_bytes(raw[offset:offset + width], 'little') == original

    def asset(base, resource_id, name):
        group, count = unpack_from('<II', raw, base)
        assert group & 255 == (resource_id >> 8) & 255
        offsets = unpack_from(f'<{count + 1}I', raw, base + 8)
        index = (resource_id & 255) - 1
        row = base + offsets[0] + 64 * index
        size, key = unpack_from('<II', raw, row + 4)
        assert key == resource_id & 0xFFFF
        assert raw[row + 16:row + 64].split(b'\0', 1)[0] == name
        start = base + offsets[index + 1]
        return raw[start:start + size]

    wallpaper = asset(0x8B1370, settings.STATIC_IMAGE, b'Urban_Bridge.GIF')
    with Image.open(BytesIO(wallpaper)) as image:
        assert image.size == (128, 160) and image.n_frames == 1
    assert settings._gif_animated(wallpaper) is False
    animation = asset(0x8B1370, 0x90A2A201, b'Color_Stripes_ani.GIF')
    assert settings._gif_animated(animation) is True
    assert settings._gif_animated(animation[:512]) is None
    assert len(asset(0x8C24CC, settings.ELECTRIC_BLUE, b'Electric Blue.SKI')) == 76
    assert asset(0x9A5450, 0x90AFAF01, b'Blind.3GP')[4:8] == b'ftyp'


def test_save_restores_pending_native_startup_policy_with_fresh_hook(controlled_library, tmp_path):
    machine = controlled_library
    machine.flash.read_only = False
    settings.arm(machine, 'optimized-always')
    path = tmp_path / 'before-startup.ppst'
    save_state(machine, path)
    restored = load_state(machine, path)
    assert restored.startup_settings_mode == 'optimized'
    assert restored._startup_settings.machine is restored
    assert restored._startup_settings.work is None
