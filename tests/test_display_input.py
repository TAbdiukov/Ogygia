import struct
import pytest
from PIL import Image
from w5200.display import Display, PygameUI, decode_framebuffer
from w5200.input import (LOGICAL_KEYS, PhysicalKeyMap, build_key_message,
                         default_bindings, key_payload, scancode_names)


def test_two_plane_column_major_geometry_and_all_intensities():
    raw = bytearray(4096)
    # Deliberately asymmetric locations detect transposition, wrong page stride,
    # horizontal bit packing and accidental plane interleaving.
    samples = [(0, 0, 1), (3, 7, 2), (5, 8, 3), (127, 127, 2)]
    for x, y, value in samples:
        for plane in range(2):
            if value & (1 << plane):
                raw[plane * 2048 + x * 16 + y // 8] |= 1 << (y % 8)
    image = decode_framebuffer(raw)
    assert image.size == (128, 128)
    assert image.getpixel((0, 1)) == 255
    for x, y, value in samples:
        assert image.getpixel((x, y)) == [255, 170, 85, 0][value]
    assert image.getpixel((7, 3)) == 255


def test_tentative_pixel_interpretation_can_be_overridden():
    raw = bytes([1, 0])
    image = decode_framebuffer(raw, 1, 8, 2, bit_order="msb", plane_order=[1, 0], palette=[0, 10, 20, 30])
    assert image.getpixel((0, 7)) == 20
    assert image.getpixel((0, 0)) == 0


def test_secondary_geometry():
    raw = bytearray(768)
    raw[95 * 8 + 7] = 0x80
    image = decode_framebuffer(raw, 96, 64, 1)
    assert image.size == (96, 64)
    assert image.getpixel((95, 63)) == 0
    assert image.getpixel((94, 63)) == 255


@pytest.mark.parametrize("kwargs", [
    {"height": 127}, {"width": 0}, {"bpp": 3}, {"bit_order": "guess"},
    {"plane_order": [0, 0]}, {"palette": [0, 255]},
])
def test_reject_unsupported_display_configuration(kwargs):
    with pytest.raises(ValueError):
        decode_framebuffer(bytes(4096), **kwargs)


def test_capture_dumps_real_pixels_and_raw_and_deduplicates(tmp_path):
    traces = []
    display = Display({}, tmp_path, lambda *a, **k: traces.append((a, k)))
    raw = bytearray(4096)
    raw[0] = 1
    reads = []
    def read(address, size):
        reads.append((address, size))
        return raw
    first = display.capture(read)
    assert reads == [(0xFEE880, 4096)]
    assert (tmp_path / "main-000001.raw").read_bytes() == bytes(raw)
    with Image.open(tmp_path / "main-000001.png") as image:
        assert image.size == (128, 128)
        assert image.getpixel((0, 0)) == 170
    assert display.capture(read) == first
    assert not (tmp_path / "main-000002.png").exists()
    raw[0] = 0
    assert display.capture(read) != first
    assert display.counts["main"] == 3
    assert display.changed["main"] == 2
    assert traces[-1][1]["changed"]
    assert (tmp_path / "main-latest.raw").read_bytes() == raw


def test_secondary_capture_and_no_dump_config(tmp_path):
    display = Display({"dump_frames": False}, tmp_path)
    def read(address, size):
        assert (address, size) == (0xFEF880, 768)
        return bytes(size)
    display.capture(read, secondary=True)
    assert display.frames["secondary"].image.size == (96, 64)
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("host,phone,code,position", [
    (7, 1, 6, (-1, 1)), (8, 2, 11, (0, 1)), (9, 3, 16, (1, 1)),
    (4, 4, 7, (-1, 0)), (5, 5, 12, (0, 0)), (6, 6, 17, (1, 0)),
    (1, 7, 8, (-1, -1)), (2, 8, 13, (0, -1)), (3, 9, 18, (1, -1)),
])
def test_mandatory_physical_coordinate_mapping(host, phone, code, position):
    physical = f"Numpad{host}"
    mapping = PhysicalKeyMap()
    scan = scancode_names()[physical]
    binding = mapping.by_scancode[scan]
    assert (binding.phone_key, binding.firmware_code, binding.host_position) == (f"Digit{phone}", code, position)
    assert mapping.transition(scan, 1) == (code, 1, physical)
    assert mapping.transition(scan, 1) is None  # OS repeat has no semantic transition.
    assert mapping.transition(scan, 0) == (code, 0, physical)
    assert mapping.transition(scan, 0) is None


def test_unknown_accessory_is_unbound_until_explicitly_configured():
    assert "Auxiliary" not in LOGICAL_KEYS
    with pytest.raises(ValueError, match="explicit u16"):
        PhysicalKeyMap({"bindings": [{"host_physical": "F3", "phone_key": "Auxiliary"}]})
    mapping = PhysicalKeyMap({"bindings": [{"host_physical": "F3", "phone_key": "Auxiliary", "firmware_code": 123}]})
    assert mapping.transition(scancode_names()["F3"], 1) == (123, 1, "F3")


def test_every_default_non_digit_binding_has_physical_adjacency():
    for binding in default_bindings():
        assert binding.host_position is not None or binding.host_adjacency


@pytest.mark.parametrize('arrangement,physical,phone_key', [
    ('original', 'NumpadAdd', 'VolumeUp'),
    ('original', 'NumpadSubtract', 'VolumeDown'),
    ('phone', 'NumpadAdd', 'VolumeDown'),
    ('phone', 'NumpadSubtract', 'VolumeUp'),
])
def test_numpad_volume_uses_layout_and_preserves_repeat_release(arrangement, physical, phone_key):
    mapping = PhysicalKeyMap({'numpad_arrangement': arrangement})
    scan = scancode_names()[physical]
    code = LOGICAL_KEYS[phone_key]
    assert mapping.transition(scan, 1) == (code, 1, physical)
    assert mapping.transition(scan, 1) is None
    assert mapping.transition(scan, 0) == (code, 0, physical)
    assert mapping.transition(scan, 0) is None
    # The established editing-cluster keys retain their direction in either layout.
    assert mapping.by_scancode[scancode_names()['PageUp']].phone_key == 'VolumeUp'
    assert mapping.by_scancode[scancode_names()['PageDown']].phone_key == 'VolumeDown'


def test_key_wire_format_uses_real_pool_identity_and_four_byte_payload():
    message = build_key_message(6, 1, pool_class=2, ownership=1, source=9)
    assert message[0:3] == bytes([2, 1, 1])
    assert message[4:6] == bytes([9, 64])
    assert struct.unpack_from("<HH", message, 8) == (4, 0x1A01)
    assert message[12:] == b"\x06\x00\x01\x00"
    assert key_payload(253, 0) == b"\xfd\x00\x00\x00"
    with pytest.raises(ValueError):
        key_payload(6, 2)


def test_ui_uses_scancode_even_when_key_symbol_and_numlock_disagree(tmp_path, monkeypatch):
    monkeypatch.setenv("SDL_VIDEODRIVER", "dummy")
    import pygame
    display = Display({"scale": 1, "dump_frames": False}, tmp_path)
    ui = PygameUI(display)
    try:
        pygame.event.clear()
        for symbol, modifier in [(pygame.K_KP7, pygame.KMOD_NUM), (pygame.K_HOME, 0)]:
            pygame.event.post(pygame.event.Event(pygame.KEYDOWN, scancode=pygame.KSCAN_KP7,
                                                key=symbol, mod=modifier, unicode="wrong"))
            pygame.event.post(pygame.event.Event(pygame.KEYUP, scancode=pygame.KSCAN_KP7,
                                                key=symbol, mod=modifier))
            assert ui.poll() == [(6, 1, "Numpad7"), (6, 0, "Numpad7")]
        visible = {key for _, key, _ in ui.buttons}
        assert visible == set(LOGICAL_KEYS)
        rect, _, _ = next(button for button in ui.buttons if button[1] == "Digit1")
        pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=rect.center))
        assert ui.poll() == [(6, 1, "Virtual:Digit1")]
        pygame.event.post(pygame.event.Event(pygame.WINDOWFOCUSLOST))
        assert ui.poll() == [(6, 0, "Virtual:Digit1")]
        display.capture(lambda address, size: bytes(size))
        ui.present()
    finally:
        ui.close()


def test_virtual_layout_is_configurable_without_hiding_implemented_keys(tmp_path, monkeypatch):
    monkeypatch.setenv("SDL_VIDEODRIVER", "dummy")
    ui = PygameUI(Display({"scale": 1, "dump_frames": False}, tmp_path),
                  {"virtual_rows": [["Digit0", "Confirm"]]})
    try:
        assert [key for _, key, _ in ui.buttons[:2]] == ["Digit0", "Confirm"]
        assert ui.spec.keypad_split_row is None
        assert {key for _, key, _ in ui.buttons} == set(LOGICAL_KEYS)
    finally:
        ui.close()


@pytest.mark.parametrize("width,height,bpp", [(1, 8, 1), (13, 24, 1), (96, 64, 1),
                                              (1, 8, 2), (13, 24, 2), (128, 128, 2)])
@pytest.mark.parametrize("bit_order", ["lsb", "msb"])
@pytest.mark.parametrize("reverse_planes", [False, True])
def test_native_decoder_matches_independent_pixel_reference(width, height, bpp, bit_order, reverse_planes):
    import random
    raw = bytearray(random.Random(831).randbytes(width * (height // 8) * bpp))
    order = list(reversed(range(bpp))) if reverse_planes else list(range(bpp))
    palette = [29, 211] if bpp == 1 else [13, 239, 72, 157]
    image = decode_framebuffer(raw, width, height, bpp, bit_order=bit_order,
                               plane_order=order, palette=palette)
    expected = bytearray()
    plane_size = width * (height // 8)
    for y in range(height):
        for x in range(width):
            byte = x * (height // 8) + y // 8
            bit = y % 8 if bit_order == "lsb" else 7 - y % 8
            intensity = 0
            for weight, plane in enumerate(order):
                if raw[plane * plane_size + byte] & (1 << bit):
                    intensity |= 1 << weight
            expected.append(palette[intensity])
    assert image.mode == "L"
    assert image.size == (width, height)
    assert image.tobytes() == bytes(expected)


@pytest.mark.parametrize('digit',range(10))
def test_original_numpad_uses_pc_digit_labels(digit):
    mapping=PhysicalKeyMap({'numpad_arrangement':'original'})
    physical=f'Numpad{digit}'
    scan=scancode_names()[physical]
    expected=LOGICAL_KEYS[f'Digit{digit}']
    assert mapping.transition(scan,1)==(expected,1,physical)
    assert mapping.transition(scan,0)==(expected,0,physical)


def test_numpad_choice_preserves_navigation_and_explicit_profile_bindings():
    original=PhysicalKeyMap({'numpad_arrangement':'original'})
    phone=PhysicalKeyMap({'numpad_arrangement':'phone'})
    for physical in ('ArrowUp','Enter','F1','NumpadDecimal','NumpadMultiply'):
        scan=scancode_names()[physical]
        assert original.by_scancode[scan]==phone.by_scancode[scan]
    custom=PhysicalKeyMap({'numpad_arrangement':'original','bindings':[
        {'host_physical':'Numpad7','phone_key':'Digit5'}]})
    assert custom.transition(scancode_names()['Numpad7'],1)==(12,1,'Numpad7')


@pytest.mark.parametrize('value',['other',True,3,None])
def test_invalid_numpad_arrangement_is_rejected(value):
    with pytest.raises(ValueError,match='numpad_arrangement'):
        PhysicalKeyMap({'numpad_arrangement':value})



def test_names_softkey_is_distinct_from_clear_and_keeps_repeat_suppression():
    mapping = PhysicalKeyMap()
    names, clear = scancode_names()['F11'], scancode_names()['Backspace']
    assert LOGICAL_KEYS['Soft2'] == 21 and LOGICAL_KEYS['Back'] == 15
    assert mapping.transition(names, 1) == (21, 1, 'F11')
    assert mapping.transition(names, 1) is None
    assert mapping.transition(clear, 1) == (15, 1, 'Backspace')
    assert mapping.transition(names, 0) == (21, 0, 'F11')
    assert mapping.transition(clear, 0) == (15, 0, 'Backspace')


def test_save_state_function_keys_are_reserved_and_call_moves_to_f10():
    mapping = PhysicalKeyMap()
    for name in ('F2', 'F3', 'F4', 'F12'):
        assert mapping.transition(scancode_names()[name], 1) is None
    assert mapping.transition(scancode_names()['F10'], 1) == (22, 1, 'F10')


def test_legacy_f12_profile_binding_moves_to_an_unused_key():
    config = {'bindings': [
        {'host_physical': 'F12', 'phone_key': 'Soft2'},
        {'host_physical': 'Insert', 'phone_key': 'Back'},
    ]}
    mapping = PhysicalKeyMap(config)
    scans = scancode_names()
    assert mapping.transition(scans['F12'], 1) is None
    assert mapping.transition(scans['Home'], 1) == (21, 1, 'Home')
    assert mapping.transition(scans['Home'], 0) == (21, 0, 'Home')
    assert mapping.transition(scans['Insert'], 1) == (15, 1, 'Insert')
    assert config['bindings'][0]['host_physical'] == 'F12'


def test_virtual_keypad_groups_controls_and_sends_native_codes(tmp_path, monkeypatch):
    monkeypatch.setenv('SDL_VIDEODRIVER', 'dummy')
    monkeypatch.setenv('SDL_AUDIODRIVER', 'dummy')
    ui = PygameUI(Display({'scale': 1}, tmp_path))
    try:
        assert ui.rows[:4] == [
            ['Soft1', 'Up', 'Soft2'], ['Left', 'Confirm', 'Right'], [None, 'Down', None],
            ['SendCall', 'Back', 'EndPower'],
        ]
        assert ui.rows[7:] == [
            ['Star', 'Digit0', 'Hash'], ['VolumeUp', 'VolumeDown'],
            ['HookOn', 'HookOff'], ['FlipOpen', 'FlipClosed'],
        ]
        buttons = {key: (rect, label) for rect, key, label in ui.buttons}
        assert buttons['Down'][0].centerx == buttons['Back'][0].centerx
        assert ui.spec.keypad_split_row == 8
        for key, code, label in [
            ('Soft1', 23, 'Left softkey'), ('Soft2', 21, 'Right softkey'),
            ('SendCall', 22, 'Call'), ('Back', 15, 'Clear/C'), ('EndPower', 0, 'End/Power'),
            ('VolumeUp', 5, 'Volume +'), ('VolumeDown', 10, 'Volume -'),
            ('HookOn', 251, 'Hook on'), ('HookOff', 250, 'Hook off'),
            ('FlipOpen', 252, 'Flip open'), ('FlipClosed', 253, 'Flip closed'),
        ]:
            rect, caption = buttons[key]
            assert caption == label
            assert ui._render_key_label(key, caption).get_width() <= rect.width
            ui.pg.event.post(ui.pg.event.Event(ui.pg.MOUSEBUTTONDOWN, button=1, pos=rect.center))
            ui.pg.event.post(ui.pg.event.Event(ui.pg.MOUSEBUTTONUP, button=1, pos=rect.center))
            assert ui.poll() == [(code, 1, 'Virtual:' + key), (code, 0, 'Virtual:' + key)]
    finally:
        ui.close()


def test_trap_uses_shared_orange_notice_and_keeps_host_controls(tmp_path, monkeypatch):
    monkeypatch.setenv('SDL_VIDEODRIVER', 'dummy')
    monkeypatch.setenv('LOCALAPPDATA', str(tmp_path / 'host-data'))
    display = Display({'scale': 1, 'dump_frames': False}, tmp_path)
    display.capture(lambda address, size: bytes([1]) * size)
    ui = PygameUI(display)
    frame = display.frames['main']
    try:
        ui.show_trap('Trap: read at 0x0000000e, width=1')
        assert ui._notice_deadline is None
        status = ui.screen.subsurface(ui.status_rect)
        pixels = {tuple(status.get_at((x, y)))[:3]
                  for y in range(status.get_height()) for x in range(status.get_width())}
        assert any(red >= 200 and red > green > blue for red, green, blue in pixels)
        ui.host_commands.extend([('text_input', 'x'), ('save_state',), ('reset',)])
        assert ui.wait_for_recovery() == 'reset_requested'
        assert display.frames['main'] is frame and not ui.closed
        ui.rebind_display(display, {})
        assert ui.notice == ''
    finally:
        ui.close()
