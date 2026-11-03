"""Offline physical-Star observer checks; no visible window or OS input.

Positive traces below are explicitly synthetic. The external regression uses
the actual recording whose physical F3 arrived only after a terminal native
assertion; earlier unattributed contact edges must not be reassigned to it.
"""
import copy
import hashlib
import json
import os
from pathlib import Path
import struct
from types import SimpleNamespace

import pytest


@pytest.fixture(scope='module')
def physical_star_recording():
    path = os.environ.get('OT208_PHYSICAL_STAR_RUN')
    if not path:
        pytest.skip('the external physical-Star chronology recording is not configured')
    root = Path(path)
    assert not (root / 'INVALID-CAPTURE.json').exists()
    trace = (root / 'trace.jsonl').read_bytes()
    assert hashlib.sha256(trace).hexdigest() == 'd6701c505f3db55d5b07169330a82174766c6f22637551170f5155b35f73288f'
    return [json.loads(line) for line in trace.splitlines()]


def synthetic_success_rows():
    """Declared synthetic full causal order, never a physical acceptance run."""
    return [
        dict(category='lcd', event='native_frame', frame=8,
             native_key_event_count=0, native_sha256='a' * 64),
        dict(category='input', event='host_scancode', scancode=60, pressed=True, repeat=False),
        dict(category='input', event='contact', contact=7, pressed=True, source='virtual physical contact'),
        dict(category='input', event='host_scancode', scancode=60, pressed=False, repeat=False),
        dict(category='input', event='contact', contact=7, pressed=False, source='virtual physical contact'),
        dict(category='input', event='native_ui_key_callback', sequence=1,
             code=18, kind=1, handler=0x08027EC1, instruction=100),
        dict(category='input', event='native_ui_key_callback', sequence=2,
             code=18, kind=0, handler=0x08065C6D, instruction=120),
        dict(category='lcd', event='native_frame', frame=16,
             native_key_event_count=2, native_sha256='b' * 64),
    ]


def test_actual_late_f3_cannot_claim_the_earlier_native_star_transition(physical_star_recording):
    from scripts.probe_ot208_physical_star import physical_star_trace_proof
    rows = physical_star_recording
    terminal = next(index for index, row in enumerate(rows)
                    if row.get('event') == 'native_firmware_assertion')
    f3 = [index for index, row in enumerate(rows)
          if row.get('event') == 'host_scancode' and row.get('scancode') == 60]
    callbacks = [index for index, row in enumerate(rows)
                 if row.get('event') == 'native_ui_key_callback' and row.get('code') == 18]
    assert terminal == 454 and f3 == [459, 461] and callbacks == [437, 440]
    assert max(callbacks) < terminal < min(f3)
    before = copy.deepcopy(rows)
    proof = physical_star_trace_proof(rows)
    assert proof['causal'] is False
    assert proof.get('reason')
    assert rows == before


def test_explicitly_synthetic_order_is_causal_without_mutating_its_rows():
    from scripts.probe_ot208_physical_star import physical_star_trace_proof
    rows = synthetic_success_rows()
    before = copy.deepcopy(rows)
    assert physical_star_trace_proof(rows)['causal'] is True
    assert rows == before


@pytest.mark.parametrize('change', [
    lambda rows: rows.pop(2),
    lambda rows: rows.pop(4),
    lambda rows: rows[1].update(repeat=True),
    lambda rows: rows[3].update(repeat=True),
    lambda rows: rows[1].update(scancode=61),
    lambda rows: rows[2].update(contact=21),
    lambda rows: rows[5].update(code=19),
    lambda rows: rows.pop(6),
    lambda rows: rows.pop(7),
    lambda rows: rows.insert(1, dict(category='input', event='contact', contact=7, pressed=True)),
    lambda rows: rows.insert(1, dict(category='assertion', event='native_firmware_assertion', passed=False)),
    lambda rows: rows.insert(6, dict(category='assertion', event='native_firmware_assertion', passed=False)),
])
def test_missing_repeated_held_wrong_or_terminal_synthetic_edges_are_not_accepted(change):
    from scripts.probe_ot208_physical_star import physical_star_trace_proof
    rows = synthetic_success_rows()
    change(rows)
    assert physical_star_trace_proof(rows)['causal'] is False


def test_synthetic_callback_or_changed_frame_before_f3_does_not_supply_future_credit():
    from scripts.probe_ot208_physical_star import physical_star_trace_proof
    rows = synthetic_success_rows()
    rows[1:1] = [rows.pop(), rows.pop(), rows.pop()]
    assert physical_star_trace_proof(rows)['causal'] is False


@pytest.fixture
def synthetic_probe(tmp_path, monkeypatch):
    """Unit-only machine/window doubles, with no CPU or visible SDL surface."""
    from scripts import probe_ot208_physical_star as module
    monkeypatch.setattr(module.helpers, 'InternalStarProbe',
        lambda *a, **kw: pytest.fail('physical observer instantiated the internal-contact injector'))
    rows, forwarded = [], []
    class Gate:
        armed = False
        def arm(self): self.armed = True
        def disarm(self): self.armed = False
    class CPU:
        native_hooks = SimpleNamespace(pending_code_hook=lambda *a: Gate())
        def reg(self, n): return 0x0801F1B8 if n == 15 else 0
    class UC:
        stops = 0
        def hook_add(self, *a, **kw): return object()
        def emu_stop(self): self.stops += 1
    machine = SimpleNamespace(cpu=CPU(), uc=UC(), pending=None,
        keypad=SimpleNamespace(pressed=set(), edge_count=2),
        instruction_clock=lambda: 100, device_clock=lambda: 200,
        synthetic_screen=0x36E5, synthetic_text='')
    def trace(category, event, **fields): rows.append(dict(category=category, event=event, **fields))
    def set_contact(contact, pressed):
        changed = (contact in machine.keypad.pressed) != pressed
        if not changed: return False
        machine.keypad.pressed.add(contact) if pressed else machine.keypad.pressed.remove(contact)
        machine.keypad.edge_count += 1
        forwarded.append((contact, pressed))
        trace('input', 'contact', contact=contact, pressed=pressed, source='synthetic unit matrix transport')
        return True
    def read(address, size):
        if address == 0x712C6: return struct.pack('<2H', machine.synthetic_screen, machine.synthetic_screen)
        if address == 0x735C: return (machine.synthetic_text.encode('utf-16le') + b'\0' * size)[:size]
        return bytes(size)
    machine.trace, machine.set_contact, machine.diagnostic_memory_read = trace, set_contact, read
    machine.display = SimpleNamespace(on_frame=lambda frame: trace('lcd', 'native_frame', **frame.metadata))
    probe = module.PhysicalStarProbe(machine, tmp_path, trace_records=rows)
    window = SimpleNamespace(variant='alnl1-unlocked', scancode_contacts={60: 7}, _owners={})
    def window_contact(contact, owner, pressed):
        owners = window._owners.setdefault(contact, set())
        before = bool(owners)
        owners.add(owner) if pressed else owners.discard(owner)
        after = bool(owners)
        if not owners: window._owners.pop(contact, None)
        if before != after: probe.contact(contact, after)
    window._contact = window_contact
    probe.attach_window(window)
    probe.ready = dict(synthetic_unit_ready=True)
    return SimpleNamespace(probe=probe, machine=machine, window=window, rows=rows, forwarded=forwarded)


def synthetic_window_edge(f, pressed):
    """Model the real Window.poll callback order without creating a window."""
    f.probe.host_key_event(scancode=60, pressed=pressed, repeat=False)
    f.window._contact(7, ('keyboard', 60), pressed)


def test_normal_f3_envelopes_are_the_only_unit_contact_forwarding(synthetic_probe):
    f = synthetic_probe
    synthetic_window_edge(f, True)
    synthetic_window_edge(f, False)
    assert f.forwarded == [(7, True), (7, False)]
    assert f.probe.contact_down is not None and f.probe.contact_up is not None
    assert f.probe._expected_contact is None
    assert f.machine.pending is None and not f.probe.frozen


@pytest.mark.parametrize('kind', ['mouse', 'held', 'before-ready', 'wrong-contact', 'repeat-first'])
def test_mouse_held_repeat_or_unready_edges_cannot_become_a_physical_f3(synthetic_probe, kind):
    f = synthetic_probe
    if kind == 'mouse':
        f.window._owners[7] = {('mouse', 1)}
        f.probe.contact(7, True)
    elif kind == 'held':
        f.window._owners[7] = {('mouse', 1)}
        f.machine.keypad.pressed.add(7)
        f.probe.host_key_event(scancode=60, pressed=True)
    elif kind == 'before-ready':
        f.probe.ready = None
        f.probe.host_key_event(scancode=60, pressed=True)
    elif kind == 'wrong-contact':
        f.probe.host_key_event(scancode=60, pressed=True)
        f.window._owners[7] = {('keyboard', 60)}
        f.probe.contact(21, True)
    else:
        f.probe.host_key_event(scancode=60, pressed=True, repeat=True)
        assert f.probe.host_down is None and f.probe._expected_contact is None
        f.window._owners[7] = {('keyboard', 60)}
        f.probe.contact(7, True)
    assert not f.forwarded
    assert f.probe.frozen and f.probe.rejection


def test_freeze_prevents_all_later_forwarding_and_preserves_the_terminal_state(synthetic_probe):
    f = synthetic_probe
    f.machine.pending = ('trap', 'synthetic prior terminal failure')
    f.probe.freeze('synthetic-terminal')
    before = copy.deepcopy(f.probe.snapshot()), copy.deepcopy(f.rows), f.machine.pending
    for pressed in (True, False):
        f.probe.host_key_event(scancode=60, pressed=pressed)
        f.probe.contact(7, pressed)
    f.probe.freeze('attempted-rebase')
    assert not f.forwarded
    assert before == (f.probe.snapshot(), f.rows, f.machine.pending)


def test_mouse_overlap_is_rejected_even_when_window_ownership_emits_no_matrix_edge(synthetic_probe):
    f = synthetic_probe
    synthetic_window_edge(f, True)
    assert f.forwarded == [(7, True)]
    f.window._contact(7, ('mouse', 1), True)
    assert f.probe.frozen and 'owner' in f.probe.rejection
    assert f.forwarded == [(7, True)]
    # UI ownership may release after freeze, but cannot modify captured guest state.
    f.window._contact(7, ('keyboard', 60), False)
    f.window._contact(7, ('mouse', 1), False)
    assert not f.window._owners
    assert f.machine.keypad.pressed == {7} and f.forwarded == [(7, True)]


@pytest.mark.parametrize('kind', ['variant', 'mapping', 'reattach'])
def test_window_variant_mapping_and_single_attachment_are_required(synthetic_probe, kind):
    f = synthetic_probe
    if kind != 'reattach': f.probe.window = None
    window = SimpleNamespace(variant='original' if kind == 'variant' else 'alnl1-unlocked',
                             scancode_contacts={60: 21 if kind == 'mapping' else 7})
    with pytest.raises(ValueError): f.probe.attach_window(window)
    assert not f.forwarded


def test_synthetic_visible_glyph_can_pause_before_keyup_then_freeze_without_cpu_or_redraw(synthetic_probe):
    f = synthetic_probe
    white = bytes([255, 255, 255]) * (128 * 128)
    glyph = bytearray(white)
    glyph[3 * (40 * 128 + 10):3 * (40 * 128 + 10) + 3] = b'\0\0\0'
    f.probe.baseline = SimpleNamespace(rgb=white)
    synthetic_window_edge(f, True)
    f.rows.extend(synthetic_success_rows()[5:7])
    f.machine.synthetic_screen, f.machine.synthetic_text = 0x36ED, '*'
    frame = SimpleNamespace(rgb=bytes(glyph), raw=b'synthetic pixels', width=128, height=128,
        metadata=dict(frame=16, native_key_event_count=2))
    f.probe.native_frame(frame)
    f.probe.frame_boundary(f.machine.uc, 0, 2, None)
    assert f.probe.visible_star is not None and f.probe.waiting_for_release and not f.probe.frozen
    assert f.machine.pending == ('stop', 'physical_star_wait_release')
    before = (len(f.probe.frames), copy.deepcopy(f.probe.frame_records), f.machine.uc.stops)
    synthetic_window_edge(f, False)
    assert f.probe.frozen and f.probe.terminal_reason == 'physical_native_star_visible'
    assert f.probe.snapshot()['successful']
    assert f.forwarded == [(7, True), (7, False)]
    assert before == (len(f.probe.frames), f.probe.frame_records, f.machine.uc.stops)
    assert not hasattr(f.machine.uc, 'emu_start')  # This unit proof could not execute guest code.


def test_observer_manifest_includes_its_own_and_normal_window_sources():
    from scripts import probe_ot208_physical_star as module
    manifest = module.source_manifest()
    for relative in ('scripts/probe_ot208_physical_star.py', 'src/ot208/window.py'):
        assert manifest[relative]['sha256'] == hashlib.sha256((module.REPOSITORY / relative).read_bytes()).hexdigest()


def test_status_updates_redraw_only_when_changed_without_recreating_window_mode():
    from scripts.probe_ot208_physical_star import set_probe_status
    draws = []
    window = SimpleNamespace(status_text='old', _draw=lambda: draws.append('draw'),
        set_status=lambda *a: pytest.fail('status used mode-changing layout'),
        _layout=lambda *a: pytest.fail('status recreated the window'))
    set_probe_status(window, 'new')
    set_probe_status(window, 'new')
    assert window.status_text == 'new' and draws == ['draw']
