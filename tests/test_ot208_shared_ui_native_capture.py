"""Actual user keypad-to-native-editor evidence; never keyboard acceptance."""
import hashlib
import json
import os
from pathlib import Path
import struct

import pytest
from PIL import Image


@pytest.fixture(scope='module')
def shared_capture():
    value = os.environ.get('OT208_SHARED_UI_RUN')
    if not value:
        pytest.skip('the external normal shared-UI runtime capture is not configured')
    root = Path(value)
    d = json.loads((root / 'diagnostic.json').read_text())
    rows = [json.loads(line) for line in (root / 'trace.jsonl').read_text().splitlines()]
    frames = root / 'frames' / Path(d['frames_directory']).name
    return d, rows, frames, (root / 'low-ram.bin').read_bytes()


def test_actual_window_contact_precedes_native_star_without_a_keyboard_claim(shared_capture):
    d, rows, frames, low = shared_capture
    assert d['result'] == 'window_closed' and d['error'] is None
    contacts = [(n, r) for n, r in enumerate(rows) if r.get('event') == 'contact']
    assert [(r['contact'], r['pressed']) for _, r in contacts[:2]] == [(7, True), (7, False)]
    callbacks = [(n, r) for n, r in enumerate(rows) if r.get('event') == 'native_ui_key_callback']
    assert [(r['code'], r['kind'], r['handler']) for _, r in callbacks] == [
        (18, 1, 0x08027EC1), (18, 0, 0x08065C6D)]
    glyph = next(n for n, r in enumerate(rows) if r.get('event') == 'native_frame' and r['frame'] == 19)
    assert contacts[0][0] < contacts[1][0] < callbacks[0][0] < callbacks[1][0] < glyph < contacts[2][0]
    assert not [r for r in rows if r.get('event') == 'host_scancode']
    # Native kind0 is the editor replay. No raw keyboard or hardware key-up
    # provenance is inferred from these two native dispatch records.
    assert struct.unpack_from('<2H', low, 0x712C6) == (0x36ED, 0x36ED)
    assert low[0x735C:0x7360] == b'\x2a\0\0\0'


def test_native_ram_raw_capture_and_png_are_the_same_firmware_frame(shared_capture):
    d, rows, frames, low = shared_capture
    last = d['display']['last_frame']
    raw = (frames / 'last-frame.rgb565').read_bytes()
    assert len(raw) == 32768 and low[last['source_address']:last['source_address'] + 32768] == raw
    assert hashlib.sha256(raw).hexdigest() == last['native_sha256'] == last['canvas_sha256'] == \
        'a6fe4f331f1d1ee08517b15d1c5529a7a9d7912c909703de30a32f47b18f722a'
    rgb = Image.open(frames / 'last-frame.png').convert('RGB').tobytes()
    assert hashlib.sha256(rgb).hexdigest() == last['rgb_sha256'] == \
        '1ae677e82fd4eb5d885b095747dead75f05bb421eea145427873b08f0f49c024'
    base = (frames / 'first-frame.rgb565').read_bytes()
    assert hashlib.sha256(base).hexdigest() == 'b004b92e0fdf36b14ed040e8c9a5e6dd418e28ac243b65667d35c0f406e5a9cc'
    assert sum(raw[n:n+2] != base[n:n+2] for n in range(0, len(raw), 2)) == 1632


def test_later_contacts_and_spent_audio_inputs_do_not_claim_another_transition(shared_capture):
    d, rows, frames, low = shared_capture
    assert d['native_key_event_count'] == 2 and d['keypad']['edge_count'] == 18
    assert d['keypad']['pressed'] == []
    assert low[0x42E38:0x42E3A] == bytes((3, 16))
    assert low[0x12748:0x1274A] == bytes((3, 1))  # Subsequent native playing-stop is still pending.
    assert d['virtual_initial_playback_ack']['issued_test_inputs'] == 1
    stop, tone = d['virtual_wt_stop_service'], d['virtual_keytone_start']
    assert stop['issued_notifications'] == stop['completed_native_tick_events'] == 7
    assert stop['native_state2_observed'] and stop['invalidating_stop_write']['value'] == 1
    assert tone['issued_idle_inputs'] == tone['issued_start_replies'] == 1
    assert tone['issued_test_inputs'] == 2
