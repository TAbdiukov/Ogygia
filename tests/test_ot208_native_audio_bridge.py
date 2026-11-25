"""Deferred host audio and genuine native request/archive source proofs."""
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
import os
from pathlib import Path
import struct
from types import SimpleNamespace
import wave

import pytest

from ot208.machine import OT208Machine
from ot208.profile import load_profile
from ot208 import native_audio_bridge as audio
from phoneemu.savestates import load_state
from tests.ot208_state_comparison import fingerprint, compare


@pytest.fixture(scope='module')
def source():
    firmware, state = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_KEYTONE_POWER_ZERO_STATE')
    if not firmware or not state:
        pytest.skip('external exact unlocked image and genuine cycle3 preZero archive are required')
    return load_state(OT208Machine(firmware, load_profile('profiles/ot208-unlocked.toml')), state)


class Sink:
    def __init__(self): self.calls = []
    def firmware_pcm_clip(self, pcm, rate, **kwargs): self.calls.append(('pcm', pcm, rate, kwargs)); return True
    def stop(self, channel): self.calls.append(('stop', channel))
    def service(self): self.calls.append(('service',))


@pytest.fixture
def fixture(source):
    """Explicit isolated commit-context projection of real retained histories.

    Only this fixture arranges the current task/register PC. It is not used
    to grant a guest value, restore a live request or establish runtime proof.
    """
    m = source
    f = SimpleNamespace(image=m.firmware.data, low=bytearray(m.diagnostic_memory_read(0, 0x100000)),
        sram=bytearray(m.diagnostic_memory_read(0x40000000, 0xA000)),
        owner=deepcopy(m.virtual_keytone_cycle.snapshot()), sink=Sink())
    f.regs = list(f.owner['native_request_pre']['registers']); f.regs[15] = audio.START_COMMIT
    struct.pack_into('<I', f.sram, 0x6594, 0x280AC)
    f.clock = f.owner['native_request_commit']['device_tick']
    def read(address, size):
        if 0x08000000 <= address < 0x08400000: return f.image[address-0x08000000:address-0x08000000+size]
        data, offset = (f.sram, address-0x40000000) if address >= 0x40000000 else (f.low, address)
        return bytes(data[offset:offset+size])
    f.read = read
    f.bridge = audio.NativeAudioBridge(f.image, memory_read=read, registers=lambda n: f.regs[n],
        device_clock=lambda: f.clock, output=f.sink)
    return f


def test_cpu_observer_only_copies_source_and_never_renders_or_calls_host(fixture, monkeypatch):
    f = fixture
    before = bytes(f.low), bytes(f.sram), deepcopy(f.owner)
    def forbidden(*a, **k): pytest.fail('rendering occurred inside native CPU observer')
    with monkeypatch.context() as context:
        context.setattr(audio, 'render_payload', forbidden)
        row = f.bridge.observe_start(f.owner)
    assert row['rendering_pending'] and not row['host_submitted'] and f.sink.calls == []
    assert (bytes(f.low), bytes(f.sram), f.owner) == before
    f.bridge.service()
    calls = [r for r in f.sink.calls if r[0] == 'pcm']
    assert len(calls) == 1 and len(calls[0][1]) == 4410 and calls[0][2] == 22050
    assert f.bridge.snapshot()['history'][0]['rendered']['note_count'] == 2
    with pytest.raises(ValueError): f.bridge.observe_start(f.owner)


def test_stop_or_rebind_cancels_pending_old_audio_without_playback(fixture):
    f = fixture
    f.bridge.observe_start(f.owner)
    f.bridge.stop_host()
    f.bridge.service()
    assert not [c for c in f.sink.calls if c[0] == 'pcm']
    assert f.bridge.snapshot()['active'] is None


def test_replacement_retires_presented_clip_and_reuses_completed_render(monkeypatch):
    image = bytes(0x400000)
    monkeypatch.setattr(audio, 'UNLOCKED_IMAGE_SHA256', sha256(image).hexdigest())
    frame = bytes(0x60)
    memory = {0x40006594: struct.pack('<I', audio.MED_TCB), audio.FRAME_SP: frame,
              0x127D8: b'\x03\x01'}
    regs = {4: 0x127D8, 13: audio.FRAME_SP, 15: audio.START_COMMIT}
    sink = Sink()
    bridge = audio.NativeAudioBridge(image, memory_read=lambda address, size: memory[address],
        registers=regs.__getitem__, device_clock=lambda: 11, output=sink)
    real_render = audio.render_payload
    rendered = []

    def render(payload):
        if rendered:
            assert sink.calls[-1] == ('stop', audio.CHANNEL)
        rendered.append(payload)
        return real_render(payload)

    monkeypatch.setattr(audio, 'render_payload', render)
    frame_hash = sha256(frame).hexdigest()

    def source(owner, **kwargs):
        # Isolate host channel ordering from firmware receipt validation.
        ordinal, pitch = owner['ordinal'], owner['pitch']
        track = bytes((0, 0x90, pitch, 100, 120, 0x80, pitch, 0, 0, 0xFF, 0x2F, 0))
        midi = bytes.fromhex('4d54686400000006000000010078') + b'MTrk' + struct.pack('>I', len(track)) + track
        return dict(write_ordinal=ordinal, frame_sha256=frame_hash), dict(request_sha256=str(ordinal)), midi

    monkeypatch.setattr(bridge, '_source', source)
    for ordinal, pitch in enumerate((60, 60, 61), start=1):
        bridge.observe_start(dict(ordinal=ordinal, pitch=pitch, native_request_commit={'device_tick': 10}))
        bridge.service()
    assert len(rendered) == 2 and bridge.snapshot()['render_cache_hits'] == 1
    assert [row[0] for row in sink.calls if row[0] != 'service'] == ['pcm', 'stop', 'pcm', 'stop', 'pcm']
    assert bridge.snapshot()['history'][-1]['ordinal'] == 3

    regs[15] = audio.STOP_COMMIT
    request = dict(address=0x127D9, width=1, value=1, pc=audio.STOP_PC,
                   source='continuously-observed-test-projection', parents={},
                   store_device_tick=11, commit_device_tick=11)
    bridge.observe_stop(dict(request=request))
    bridge.service()
    assert sink.calls[-2] == ('stop', audio.CHANNEL)
    assert bridge.snapshot()['active'] is None


@pytest.mark.parametrize('kind', ['pre', 'commit', 'accepted', 'frame', 'cursor', 'invalidated', 'pc', 'task', 'asset', 'code'])
def test_missing_or_changed_native_source_never_reaches_host(fixture, kind):
    f = fixture
    if kind == 'pre': f.owner['native_request_pre'] = None
    elif kind == 'commit': f.owner['native_request_commit'] = None
    elif kind == 'accepted': f.owner['accepted_native_store'] = None
    elif kind == 'frame': f.low[0x27FA4] ^= 1
    elif kind == 'cursor': f.owner['observed_absolute_writes'] = 0
    elif kind == 'invalidated': f.owner['invalidating_native_write'] = {}
    elif kind == 'pc': f.regs[15] += 2
    elif kind == 'task': f.sram[0x6594] ^= 1
    elif kind == 'asset': f.low[0x127E0] ^= 1
    else: f.image = f.image[:0x188108]+bytes([f.image[0x188108]^1])+f.image[0x188109:]
    with pytest.raises(ValueError): f.bridge.observe_start(f.owner)
    f.bridge.service()
    assert not [c for c in f.sink.calls if c[0] == 'pcm']


def test_host_failure_stays_outside_guest_values_callbacks_and_clocks(fixture):
    f = fixture
    before = bytes(f.low), bytes(f.sram), deepcopy(f.owner), f.clock
    f.sink.firmware_pcm_clip = lambda *a, **k: (_ for _ in ()).throw(OSError('isolated unavailable mixer'))
    f.bridge.observe_start(f.owner)
    f.bridge.service()
    assert f.bridge.snapshot()['errors'] == ['isolated unavailable mixer']
    assert (bytes(f.low), bytes(f.sram), f.owner, f.clock) == before


def test_archive_audition_exports_real_pcm_without_executing_the_guest(tmp_path, monkeypatch):
    firmware, run = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_HOME_RETURN_RUN')
    if not firmware or not run: pytest.skip('external exact image and genuine Home archive are required')
    monkeypatch.setattr(OT208Machine, 'run', lambda *a, **k: pytest.fail('archive audition executed firmware'))
    output = tmp_path/'audition'
    assert audio.main(['--firmware', firmware, '--state', str(Path(run)/'home-stable.ppst'), '--output', str(output)]) == 0
    with wave.open(str(output/'audio.wav'), 'rb') as clip:
        assert (clip.getnchannels(), clip.getsampwidth(), clip.getframerate(), clip.getnframes()) == (1, 2, 22050, 2205)
        assert any(clip.readframes(2205))


def test_genuine_native_commit_reaches_shared_host_sink_only_after_run_boundary(tmp_path):
    firmware, state = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_AUDIO_BRIDGE_START_STATE')
    if not firmware or not state: pytest.skip('external exact image and genuine pre-idle third-tone archive are required')
    profile = replace(load_profile('profiles/ot208-unlocked.toml'), keytone_cycle_policy='strict')
    if hasattr(profile, 'audio_cycle_policy'): profile = replace(profile, audio_cycle_policy='strict')
    m = load_state(OT208Machine(firmware, profile), state)
    assert m.cpu.reg(15) == 0x081880E6
    # Prospective isolated selection at the genuine unexecuted idle boundary;
    # no request, age or hardware reply is reconstructed by the bridge.
    m.profile = replace(m.profile, keytone_cycle_policy='virtual-cycle3-start')
    m.virtual_keytone_cycle.enabled = True
    before = fingerprint(m)
    audio.configure_host(m, dict(playback=False, output_directory=str(tmp_path)))
    try:
        assert compare(before, fingerprint(m))['equal']
        assert audio.host_snapshot(m)['bridge']['history'] == []
        assert m.run(1, quantum=16) == 'budget_exhausted'
        host = audio.host_snapshot(m)
        starts = [r for r in host['bridge']['history'] if r['event'] == 'start']
        assert len(starts) == 1 and starts[0]['ordinal'] == 55699 and starts[0]['host_submitted'] is True
        assert starts[0]['rendered']['pcm_bytes'] == 4410 and starts[0]['rendered']['source_samples'] is False
        assert m.virtual_keytone_cycle.snapshot()['issued_start_replies'] == 0
        assert m.board.sherif.known_words[0x5800041C] == 1
        assert not host['errors']
    finally: audio.close_host(m)


def test_normal_shared_window_plays_fresh_native_clip_and_rebind_never_replays_it(tmp_path, monkeypatch):
    from ot208.shared_window import OT208SharedWindow
    from phoneemu.savestates import save_state
    firmware, state = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_AUDIO_BRIDGE_START_STATE')
    if not firmware or not state: pytest.skip('external image and genuine pre-idle third-tone archive are required')
    monkeypatch.setenv('SDL_VIDEODRIVER', 'dummy'); monkeypatch.setenv('SDL_AUDIODRIVER', 'dummy')
    profile = replace(load_profile('profiles/ot208-unlocked.toml'), keytone_cycle_policy='strict')
    if hasattr(profile, 'audio_cycle_policy'): profile = replace(profile, audio_cycle_policy='strict')
    m = load_state(OT208Machine(firmware, profile), state)
    m.profile = replace(m.profile, keytone_cycle_policy='virtual-cycle3-start')
    m.virtual_keytone_cycle.enabled = True
    ui = OT208SharedWindow(m, scale=1, host_settings={'audio': {'playback': True, 'output_directory': str(tmp_path)}})
    try:
        assert m.run(1, quantum=16) == 'budget_exhausted'
        host = audio.host_snapshot(m)
        assert host['output']['backend'] == 'pygame.mixer' and host['output']['counts']['played'] == 1
        assert host['output']['frames_written'] == 2205 and host['errors'] == []
        before = fingerprint(m)
        ui.present(); assert ui.pump()
        assert compare(before, fingerprint(m))['equal']
        ui.set_input_enabled(False)
        assert audio.host_snapshot(m)['bridge']['active'] is None
        target = tmp_path/'fresh-tone-with-host-audio.ppst'
        save_state(m, target)
        restored = load_state(OT208Machine(firmware, m.profile), target)
        saved = fingerprint(restored)
        ui.rebind(restored)
        assert audio.host_snapshot(m) is None
        assert audio.host_snapshot(restored)['bridge']['history'] == []
        assert audio.host_snapshot(restored)['output']['frames_written'] == 0
        assert compare(saved, fingerprint(restored))['equal']
    finally: ui.close()
