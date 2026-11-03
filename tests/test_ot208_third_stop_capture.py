"""Actual third-stop capture: finite virtual inputs and unchanged native drain."""
from hashlib import sha256
import json
import os
from pathlib import Path
import struct

import pytest


@pytest.fixture(scope='module')
def capture():
    value = os.environ.get('OT208_THIRD_WT_RUN')
    if not value:
        pytest.skip('external genuine third-WT runtime capture is required')
    root = Path(value)
    for name, digest in {
        'boundary-diagnostic.json': 'ea02075899d573296474211f32196d2d0589e5a8872be12a39402ef4d7bd1ef6',
        'diagnostic.json': '20a96bd3373464a225f297893209f9cdfce604c800acafb32ba7fc65f4793fd0',
        'next-boundary.ppst': 'c163c7d37f31cbf5c901b9876f05cac9fe8f32506ade5283d7d319e0bc1b2aa9',
        'low-ram.bin': '3f40122d50f6fed048ac448975412fac8a140b3a0dbfbdbb53a66bafd9244196',
    }.items():
        assert sha256((root/name).read_bytes()).hexdigest() == digest
    return dict(boundary=json.loads((root/'boundary-diagnostic.json').read_text()),
        diagnostic=json.loads((root/'diagnostic.json').read_text()),
        manifest=json.loads((root/'execution-source-manifest.json').read_text()),
        low=(root/'low-ram.bin').read_bytes(),
        trace=[json.loads(line) for line in (root/'trace.jsonl').read_text().splitlines()])


def test_third_service_has_exactly_seven_notifications_and_42_ordered_h16_inputs(capture):
    rows = capture['trace']
    irqs = [r for r in rows if r['event'] == 'virtual_third_wt_stop_irq']
    reads = [r for r in rows if r['event'] == 'virtual_third_wt_stop_read']
    assert len(irqs) == 7 and len(reads) == 42
    assert all((r['logical_source'], r['hardware_line']) == (31, 31) for r in irqs)
    for ordinal in range(1, 8):
        assert [r['event_stage'] for r in reads if r['issued_notifications'] == ordinal] == [1, 2, 3, 5, 6, 7]
    owner = capture['boundary']['virtual_third_wt_stop_service']
    assert owner['request']['source'] == 'continuously-observed-third-native-store'
    assert owner['request']['store_device_tick'] == 365621888
    assert owner['request']['commit_device_tick'] == 365621889
    assert owner['issued_notifications'] == owner['completed_native_tick_events'] == 7
    assert owner['captured_native_control3'] == dict(address=0x5800041C, width=2, value=3, pc=0x080DCCA8)
    assert owner['captured_pending_vbi839'] == dict(address=0x80320004, width=2, value=0x839, pc=0x080D9844)
    assert owner['native_state2_observed'] is False and owner['next_deadline'] is None


def test_real_callback_queue_and_editor_are_preserved_at_unknown_upper14_boundary(capture):
    low = capture['low']
    assert struct.unpack_from('<4I', low, 0x45BAC) == (0, 0, 6, 6)
    assert struct.unpack_from('<2I', low, 0x45BE4) == (0x080D97F5, 0)
    assert low[0x12748:0x1274A] == b'\x05\0'
    assert low[0x735C:0x7362] == bytes.fromhex('2a0031000000')
    assert 'known_mask=0x0003' in capture['diagnostic']['error']
    assert capture['manifest']['source_changes'] == []
    assert capture['manifest']['guest_patches'] is capture['manifest']['reconstructed_history'] is False
    assert capture['manifest']['desktop_automation'] is False
