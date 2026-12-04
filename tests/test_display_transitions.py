import json
from types import SimpleNamespace

from ot208.display_views import CURRENT_SCREEN, display_view as ot208_view
from ot208.variant import UNLOCKED_IMAGE_SHA256
from ot715.display import GUI_IMAGE_SHA256
from ot715.display_views import ACTIVE_VIEW, display_view as ot715_view
from ot715.text_targets import VIEW_DEPTH
from phoneemu.display_transitions import DisplayTransitions
from phoneemu.trace import Trace


def test_console_lists_both_views_and_ignores_redraws(capsys):
    machine = SimpleNamespace(view='Home')
    reporter = DisplayTransitions('OT208', lambda phone: phone.view)
    reporter.observe(machine, 'frame-1')
    reporter.observe(machine, 'frame-2')
    machine.view = 'Menu'
    reporter.observe(machine, 'frame-2')  # Only the UI metadata changed.
    reporter.observe(machine, 'frame-3')
    machine.view = None
    reporter.observe(machine, 'frame-4')  # The firmware is between views.
    machine.view = 'Home'
    reporter.observe(machine, 'frame-5')
    assert capsys.readouterr().out.splitlines() == [
        '[OT208] Display: No frame -> Home',
        '[OT208] Display: Home -> Menu',
        '[OT208] Display: Menu -> Home',
    ]


def test_console_display_observation_uses_frames_outside_trace_filter(tmp_path):
    trace = Trace(tmp_path, 'bootstrap')
    frames = []
    trace.on_lcd_frame = frames.append
    try:
        trace('lcd', 'port_write_sample', address=1)
        trace('lcd', 'frame', display='main', changed=True, digest='frame')
        trace('bootstrap', 'example')
    finally:
        trace.close()
    assert frames == [dict(display='main', changed=True, digest='frame')]
    assert [json.loads(line)['event'] for line in
            (tmp_path / 'trace.jsonl').read_text().splitlines()] == ['example']


def test_ot208_unsupported_screen_id_remains_visible_as_an_id():
    machine = SimpleNamespace(firmware_sha256=UNLOCKED_IMAGE_SHA256)

    def read(address, size):
        assert (address, size) == (CURRENT_SCREEN, 2)
        return b'\x34\x12'

    machine.diagnostic_memory_read = read
    assert ot208_view(machine) == 'Native screen 0x1234'


def test_ot715_reads_the_bound_view_and_skips_unbound_sentinel():
    descriptor = 0x03001000
    values = {VIEW_DEPTH: b'\x02', descriptor: b'\x19\x00'}
    machine = SimpleNamespace(firmware=SimpleNamespace(sha256=GUI_IMAGE_SHA256),
                              read=lambda address, size: values[address],
                              u32=lambda address: {ACTIVE_VIEW: descriptor}[address])
    assert ot715_view(machine) == 'Home'
    values[descriptor] = b'\xff\x0f'
    assert ot715_view(machine) is None


def test_ot715_reused_menu_view_has_distinct_tools_and_settings_labels():
    descriptor, header, context = 0x03001000, 0x03001010, 0x03001080
    pointers = {ACTIVE_VIEW: descriptor, ACTIVE_VIEW - 8: header,
                ACTIVE_VIEW - 4: context, header + 0x1C: 0x03D572F5}
    values = {VIEW_DEPTH: b'\x03', descriptor: b'\xc7\x00',
              header + 0x36: b'\x04\x00', context + 0x22: b'\x13\x15\x17\x18'}
    machine = SimpleNamespace(firmware=SimpleNamespace(sha256=GUI_IMAGE_SHA256),
                              read=lambda address, size: values[address],
                              u32=pointers.__getitem__)
    assert ot715_view(machine) == 'Tools'
    values[context + 0x22] = b'\x51\x52\x53\x54'
    assert ot715_view(machine) == 'Settings'
