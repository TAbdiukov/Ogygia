"""Genuine Home archives through the normal shared UI, using dummy SDL only.

No native run, contact, OS input or physical-key acceptance is supplied here.
Synthetic F2/F4 events exercise host state controls, never handset contacts.
"""
from dataclasses import asdict
from hashlib import sha256
import json
import os
from pathlib import Path

from PIL import Image
import pytest

from ot208.machine import OT208Machine
from ot208.profile import load_profile
from ot208.shared_window import OT208SharedWindow
from phoneemu.savestates import SlotStore, load_state
from tests.ot208_state_comparison import compare, fingerprint


ROOT = Path(__file__).resolve().parents[1]
RAW_SHA = 'b004b92e0fdf36b14ed040e8c9a5e6dd418e28ac243b65667d35c0f406e5a9cc'
RGB_SHA = '723ab9a92cf111cb722d0fcadbfd6325f212fef15d115a93cfb06e9ecd21b290'
ARCHIVES = {
    'home-return.ppst': 'b55d8201d4e2673861d946db7e07161f87db08c9454aa16a3e860ab185356cda',
    'home-stable.ppst': '5b4a1f139b0d2fc8e650700834d67fedd16c95551a9624c42e69056f544c46af',
}
POSITIONS = {
    # The first ready stop precedes consumption of the already released
    # End-up record. The later unchanged native continuation consumes it.
    199735093: (31, bytes((5, 6))),
    200735093: (32, bytes((6, 6))),
}


@pytest.fixture(scope='module')
def evidence():
    directory, firmware = os.environ.get('OT208_HOME_RETURN_RUN'), os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not directory or not firmware:
        pytest.skip('external OT208_HOME_RETURN_RUN and OT208_UNLOCKED_FIRMWARE are required')
    root = Path(directory).resolve()
    assert not root.is_relative_to(ROOT) and not (root / 'INVALID-CAPTURE.json').exists()
    diagnostic = json.loads((root / 'home-diagnostic.json').read_text())
    profile = load_profile(ROOT / 'profiles/ot208-unlocked.toml')
    # This validates the normal currently selected host profile, not an
    # implicitly weakened profile made by replacing policy fields at load.
    assert {key: asdict(profile)[key] for key in diagnostic['settings']} == diagnostic['settings']
    additions = set(asdict(profile)) - set(diagnostic['settings'])
    assert all(key.endswith('_policy') and asdict(profile)[key] == 'strict' for key in additions)
    for name, digest in ARCHIVES.items():
        assert sha256((root / name).read_bytes()).hexdigest() == digest
    return dict(root=root, firmware=Path(firmware), profile=profile)


@pytest.fixture
def preview(monkeypatch, evidence):
    monkeypatch.setenv('SDL_VIDEODRIVER', 'dummy')
    monkeypatch.setenv('SDL_AUDIODRIVER', 'dummy')

    def forbidden(*args, **kwargs):
        pytest.fail('Home preview/state action must not run firmware, drain frames or publish a contact')

    monkeypatch.setattr(OT208Machine, 'run', forbidden)
    monkeypatch.setattr(OT208Machine, 'set_contact', forbidden)
    monkeypatch.setattr(OT208Machine, 'drain_frames', forbidden)
    windows = []

    def make(name):
        initial = OT208Machine(evidence['firmware'], evidence['profile'])
        machine = load_state(initial, evidence['root'] / name)
        ui = OT208SharedWindow(machine, scale=2)
        ui.pg.event.clear()
        windows.append(ui)
        return machine, ui

    yield make
    for ui in reversed(windows):
        ui.close()


def assert_home(machine):
    assert machine.profile.variant == 'alnl1-unlocked'
    assert machine.diagnostic_memory_read(0x712C6, 4) == bytes.fromhex('e536e536')
    frame = machine.display.last_frame
    assert frame.width == frame.height == 128 and frame.metadata['source_address'] == 0x59CE0
    assert sha256(frame.raw).hexdigest() == RAW_SHA
    assert sha256(frame.rgb).hexdigest() == RGB_SHA
    assert machine.native_key_event_count == 5 and machine.keypad.edge_count == 8
    assert not machine.keypad.pressed and not machine._pending_contact_irq
    frame_count, ring = POSITIONS[machine.instruction_clock()]
    assert machine.display.frame_count == frame_count
    assert machine.diagnostic_memory_read(0x42E38, 2) == ring
    assert machine.diagnostic_memory_read(0x42DF0, 6) == b'\xFF' * 6
    budgets = (
        machine.virtual_initial_playback_ack.snapshot()['issued_test_inputs'],
        machine.virtual_wt_stop_service.snapshot()['issued_notifications'],
        machine.virtual_keytone_start.snapshot()['issued_test_inputs'],
        machine.virtual_second_wt_stop_service.snapshot()['issued_notifications'],
        machine.virtual_second_keytone_start.snapshot()['issued_test_inputs'],
        machine.virtual_third_wt_stop_service.snapshot()['issued_notifications'],
        machine.virtual_keytone_cycle.snapshot()['issued_test_inputs'],
    )
    assert budgets == (1, 7, 2, 7, 2, 7, 2)
    power = machine.keytone_power_output_cycle.snapshot()
    assert power['completed'] is True
    assert power['zero']['mcu_zero_requests'] == power['ff']['mcu_ff_requests'] == 1
    analog = machine.analog_audio_power_request.snapshot()
    assert analog['mcu_keytone_cycle_outputs'] == 2
    assert analog['partial_control_word'] == dict(representative=0x1F, known_mask=0x1F, unknown_mask=0xFFE0)
    assert machine.virtual_receive_job_underflow.snapshot()['issued_test_words'] == 8208
    assert machine.dsp_runtime_request.snapshot()['pending_request_count'] == 2740
    return budgets


def assert_pixels(ui, frame):
    expected = Image.frombytes('RGB', (128, 128), frame.rgb).resize(ui.lcd_rect.size, Image.Resampling.NEAREST)
    assert ui.pg.image.tobytes(ui.screen.subsurface(ui.lcd_rect), 'RGB') == expected.tobytes()
    assert ui.display.frames['main'].raw is frame.raw
    assert ui.display.frames['main'].number == frame.metadata['frame']


@pytest.mark.parametrize('name', ARCHIVES)
def test_genuine_home_and_stable_frames_present_exact_native_pixels_without_guest_changes(preview, name):
    machine, ui = preview(name)
    assert_home(machine)
    before = fingerprint(machine)
    frame, events = machine.display.last_frame, tuple(machine.frame_events)
    ui.present()
    assert ui.pump()
    assert_pixels(ui, frame)
    assert machine.display.last_frame is frame and tuple(machine.frame_events) == events
    assert not ui.has_held_host_contacts
    result = compare(before, fingerprint(machine))
    assert result['equal'], result['differences']


@pytest.mark.parametrize('name', ARCHIVES)
def test_normal_shared_host_slot_save_load_keeps_complete_home_and_spent_histories(preview, evidence, tmp_path, name):
    machine, ui = preview(name)
    assert_home(machine)
    original_sha = sha256((evidence['root'] / name).read_bytes()).hexdigest()
    store = SlotStore(machine, tmp_path / 'slots', protected_inputs=(evidence['firmware'], evidence['root'] / name))
    ui.set_savestates(store)
    # F2/F4 are shared host commands. These labelled synthetic SDL events
    # cannot publish a contact; the class-level set_contact guard enforces it.
    ui.pg.event.post(ui.pg.event.Event(ui.pg.KEYDOWN, scancode=ui.pg.KSCAN_F2, key=ui.pg.K_F2))
    assert ui.pump() and ui.take_action() == 'save_state_requested'
    ui.release_state_inputs()
    store.save()
    assert store.path.is_file()
    saved = fingerprint(machine)
    ui.pg.event.post(ui.pg.event.Event(ui.pg.KEYUP, scancode=ui.pg.KSCAN_F2, key=ui.pg.K_F2))
    ui.pg.event.post(ui.pg.event.Event(ui.pg.KEYDOWN, scancode=ui.pg.KSCAN_F4, key=ui.pg.K_F4))
    assert ui.pump() and ui.take_action() == 'load_state_requested'
    replacement = store.load()
    assert replacement is not machine and replacement.profile == evidence['profile']
    ui.rebind(replacement)
    ui.set_savestates(store)
    assert ui.machine is store.machine is replacement
    assert_home(replacement)
    result = compare(saved, fingerprint(replacement))
    assert result['equal'], result['differences']
    ui.present()
    assert_pixels(ui, replacement.display.last_frame)
    assert sha256((evidence['root'] / name).read_bytes()).hexdigest() == original_sha


def test_stopped_home_preview_and_host_close_preserve_guest_provenance(preview):
    machine, ui = preview('home-return.ppst')
    before = fingerprint(machine)
    ui.set_input_enabled(False)
    ui.present()
    assert ui.pump()
    assert_pixels(ui, machine.display.last_frame)
    ui.close()
    assert compare(before, fingerprint(machine))['equal']
    assert_home(machine)
