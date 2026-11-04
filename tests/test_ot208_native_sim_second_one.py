"""Real rendered11 after one second1 DOWN and its already released UP."""
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest
from PIL import Image

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.savestates import load_state, save_state
from tests.ot208_state_comparison import compare


@pytest.fixture(scope='module')
def evidence():
    fw, value = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_NATIVE_SIM_SECOND_ONE_RUN')
    if not fw or not value:
        pytest.skip('external image and genuine native visible11 capture required')
    root = Path(value)
    proof = json.loads((root/'proof.json').read_text())
    diagnostic = json.loads((root/'diagnostic.json').read_text())
    archive = root/'coherent-boundary.ppst'
    assert sha256(archive.read_bytes()).hexdigest() == '97762dd6116ad0287e9a07f8dd8c7d055903aff277460272d14a1ea580de3907'
    assert proof['error'] is None and proof['source_changes'] == [] and proof['no_new_contacts']
    return fw, OT208Profile(**diagnostic['settings']), root, archive, proof, diagnostic


def test_native_two_glyphs_pixels_buffer_handlers_and_one_released_contact(evidence):
    fw, profile, root, archive, proof, diagnostic = evidence
    raw, rgb = (root/'lcd.raw').read_bytes(), (root/'lcd.rgb').read_bytes()
    assert sha256(raw).hexdigest() == '164baaa020c6c794f781d1ab4ccdf4e320b979ba306b741a30fdf8ff024c0d8a'
    assert sha256(rgb).hexdigest() == '82e02897e0ab3ba1b07f984cd34787ead729a959edff70f0d6cee2f7d2a6fa52'
    assert Image.open(root/'last-frame.png').convert('RGB').tobytes() == rgb
    points = [(x, y) for y in range(20, 110) for x in range(128)
        if all(v < 64 for v in rgb[(y*128+x)*3:(y*128+x)*3+3])]
    assert len(points) == 168
    assert (min(x for x, y in points), min(y for x, y in points),
        max(x for x, y in points), max(y for x, y in points)) == (93, 80, 118, 102)
    assert proof['ring'] == '0808' and proof['editor_utf16'].startswith('310031000000')
    assert proof['native_keys'] == 9 and proof['keypad']['pressed'] == [] and proof['keypad']['edge_count'] == 10
    assert proof['keypad']['recent_edges'][-2:] == [dict(contact=11, pressed=True, sequence=9),
        dict(contact=11, pressed=False, sequence=10)]
    assert [(k['code'], k['kind'], k['handler']) for k in diagnostic['native_key_events'][-2:]] == [
        (1, 0, 0x08031C65), (1, 1, 0x08031C71)]
    m = load_state(OT208Machine(fw, profile), archive)
    assert (m.instruction_clock(), m.device_clock()) == (212415053, 397290112)
    assert m.display.last_frame.raw == raw and m.display.last_frame.rgb == rgb
    assert m.diagnostic_memory_read(0x59CE0, len(raw)) == raw
    assert m.diagnostic_memory_read(0x735C, 6) == b'1\0' * 2 + b'\0\0'
    assert m.diagnostic_memory_read(0x42E38, 2) == b'\x08\x08'
    assert m.virtual_sim_card.snapshot()['t0_commands'] == m.sim_dma.snapshot()['accepted_starts'] == 139
    assert m.virtual_keytone_epoch.snapshot()['issued_test_inputs'] == 2
    assert m.keytone_power_output_epoch.snapshot()['completed']


def test_complete_visible11_state_and_native_continuation_restore_identically(evidence, tmp_path):
    fw, profile, root, archive, proof, diagnostic = evidence
    m = load_state(OT208Machine(fw, profile), archive)
    target = tmp_path/'native-visible11.ppst'
    save_state(m, target)
    r = load_state(OT208Machine(fw, profile), target)
    eq = compare(m, r)
    assert eq['equal'], eq['differences']
    assert m.run(1, quantum=64) == r.run(1, quantum=64) == 'budget_exhausted'
    eq = compare(m, r)
    assert eq['equal'], eq['differences']
    assert not m.keypad.pressed and m.keypad.snapshot()['edge_count'] == 10
