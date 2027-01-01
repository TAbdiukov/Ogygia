"""OT-756 status detail uses bounded RAM samples and host-only refresh timing."""
from struct import pack

import pytest

from ot756 import window
from ot756.window_gauges import gauge_line
from ot756.view_names import format_view, view_name
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401


def _native_gauges(machine, view, queue, reclaim):
    machine.write(0x032A69A4, b'\x01\x02')
    machine.write(0x032A69B0, b'\x02')
    machine.write(0x032A695B, b'\x01')  # Working cursor is on the lower row.
    machine.w32(0x032A680C + 24 * 2 + 4, 0x03010000)
    machine.write(0x03010000, pack('<H', view))
    handle = 0x03162000
    machine.w32(0x03161594, handle)
    machine.write(handle + 0x1C, pack('<HHH', queue, handle & 0xFFFF, ~handle & 0xFFFF))
    machine.write(0x031615B8, bytes([reclaim]))


def test_foreground_view_and_storage_queue_use_native_widths_and_bounded_pointers(
        controlled_library, monkeypatch):
    machine = controlled_library
    _native_gauges(machine, 0x012A, 23, 3)
    original = machine.read
    reads = []

    def read(address, size):
        reads.append((address, size))
        return original(address, size)

    monkeypatch.setattr(machine, 'read', read)
    assert gauge_line(machine, 15000) == 'queue 23 | reclaim 3 | view 0x012A | epoch 15000'
    assert reads == [
        (0x032A69A4, 13), (0x032A680C + 24 * 2 + 4, 4), (0x03010000, 2),
        (0x03161594, 4), (0x0316201C, 6), (0x031615B8, 1),
    ]

    machine.w32(0x032A680C + 24 * 2 + 4, 0x02000000)
    machine.w32(0x03161594, 0x02000000)
    reads.clear()
    assert gauge_line(machine, 15001) == 'queue — | reclaim 3 | view — | epoch 15001'
    assert len(reads) == 4


def test_window_draws_a_separate_gauge_row_and_throttles_reads_across_rebind(
        controlled_library, monkeypatch):
    monkeypatch.setenv('SDL_VIDEODRIVER', 'dummy')
    machine = controlled_library
    now = [10.0]
    epochs = []
    monkeypatch.setattr(window, 'monotonic', lambda: now[0])
    monkeypatch.setattr(window, 'gauge_line',
                        lambda owner, epoch: epochs.append((owner, epoch)) or gauge_line(owner, epoch))
    ui = window.OT756Window(machine, scale=1)
    try:
        ui.set_status('Boot progress: 5000/~70000 quanta')
        _native_gauges(machine, 27, 0, 5)
        machine.quanta = 5000
        for _ in range(20):
            ui.present()
        assert epochs == [(machine, 0)]
        now[0] += 1.0
        ui.present()
        assert epochs[-1] == (machine, 5000)
        assert ui.status_detail == 'queue 0 | reclaim 5 | view Home (static) (0x001B) | epoch 5000'
        rect = ui.status_detail_rect
        assert ui.status_rect.bottom < rect.top < rect.bottom < ui.help_rect.top
        assert ui.small.size(ui.status_detail)[0] < rect.width
        assert len(set(ui.screen.subsurface(rect).get_buffer().raw)) > 1

        ui.set_file_transfer(dict(filename='test', size=1, stage='cleanup', active=True))
        ui.file_transfer_panel.visible = False
        ui.present()
        assert not rect.colliderect(ui.file_transfer_panel.reopen_rect)
        now[0] += 10.0
        ui.present()
        assert len(epochs) == 2

        replacement = machine.reset()
        try:
            ui.rebind(replacement)
            assert epochs[-1] == (replacement, 0)
            assert ui.status_detail == 'queue — | reclaim 0 | view — | epoch 0'
        finally:
            ui.close()
            from ot756.state import dispose
            dispose(replacement)
    finally:
        ui.close()


@pytest.mark.parametrize('view,name,identifier', [
    (27, 'Home (static)', '0x001B'),
    (28, 'Home (animated)', '0x001C'),
    (172, 'Contacts', '0x00AC'),
    (264, 'Main menu (12 items)', '0x0108'),
])
def test_identified_views_have_readable_aliases_and_keep_native_ids(
        controlled_library, view, name, identifier):
    assert view_name(view) == name
    machine = controlled_library
    _native_gauges(machine, view, 0, 5)
    assert gauge_line(machine, 20000) == f'queue 0 | reclaim 5 | view {name} ({identifier}) | epoch 20000'


def test_unknown_and_unavailable_views_do_not_gain_invented_names():
    assert view_name(0x012A) is view_name(None) is None
    assert format_view(0x012A) == '0x012A'
    assert format_view(None) == '—'
