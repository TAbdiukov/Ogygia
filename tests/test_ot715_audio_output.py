"""OT DSP output uses the shared PCM sink without replacing firmware status."""
from array import array
import sys
import wave

import pytest

from ot715 import cli
from ot715.machine import OT715Machine
from ot715.session import restart_phone
from ot715.state import dispose
from phoneemu.audio import PCMOutput
from phoneemu.savestates import load_state, save_state
from test_ot715_cli import lifecycle  # noqa: F401
from test_ot715_factory_resources import firmware  # noqa: F401


def test_ot715_routes_signed_pcm_and_captures_without_a_playback_device(firmware, tmp_path):
    machine = OT715Machine(firmware, output_dir=tmp_path,
                          audio_config={'playback': False, 'volume': 0.5})
    try:
        sink = machine.host_audio
        assert isinstance(sink, PCMOutput)
        assert sink.config['enabled'] and sink.config['wav_dump']
        assert not sink.config['keyclick_fallback']
        pcm = array('h', [-32768, -1000, 0, 1000, 32767])
        if sys.byteorder != 'little': pcm.byteswap()
        before = machine.cpu.snapshot(), machine.audio.snapshot(), machine.dsp.snapshot()
        assert sink.firmware_pcm(pcm.tobytes(), sink.sample_rate, channel='ot715-test')
        assert (machine.cpu.snapshot(), machine.audio.snapshot(), machine.dsp.snapshot()) == before
        sink.close()
        with wave.open(str(tmp_path / 'audio.wav'), 'rb') as output:
            assert (output.getnchannels(), output.getsampwidth(), output.getframerate()) == (1, 2, 22050)
            result = array('h', output.readframes(5))
            if sys.byteorder != 'little': result.byteswap()
            assert list(result) == [-16384, -500, 0, 500, 16384]
        assert machine.snapshot()['host_audio']['frames_written'] == 5
    finally:
        dispose(machine)


def test_audio_reset_retires_output_and_preserves_host_preferences(firmware, tmp_path):
    machine = OT715Machine(firmware, output_dir=tmp_path,
                          audio_config={'playback': False, 'enabled': False, 'volume': 0.7})
    current = machine
    try:
        current = restart_phone(machine)
        assert machine.host_audio.closed
        assert current.host_audio is not machine.host_audio and not current.host_audio.closed
        assert current.host_audio.config == machine.host_audio.config
        assert current.host_audio.frames_written == 0
        assert current.time == 0 and current.cpu.reg(15) == 0
    finally:
        dispose(current)


def test_audio_state_load_uses_fresh_host_output_without_replaying_a_recording(firmware, tmp_path):
    machine = OT715Machine(firmware, output_dir=tmp_path,
                          audio_config={'playback': False, 'volume': 0.7})
    restored = None
    try:
        machine.host_audio.firmware_pcm(bytes.fromhex('e80318fc'), 22050)
        assert machine.host_audio.frames_written == 2
        machine.write(0x1000, b'guest state')
        save_state(machine, tmp_path / 'slot1.ppst')
        restored = load_state(machine, tmp_path / 'slot1.ppst')
        assert restored.read(0x1000, 11) == b'guest state'
        assert restored.host_audio.config == machine.host_audio.config
        assert restored.host_audio.frames_written == 0
        assert restored.host_audio._writer is None and not restored.host_audio.channels
        assert not restored.host_audio.closed
        assert restored.host_audio.wav_path != machine.host_audio.wav_path
    finally:
        dispose(machine)
        if restored is not None: dispose(restored)


@pytest.mark.parametrize('headless,mute,volume', [(False, False, None), (True, False, 0.5), (True, True, 0)])
def test_cli_audio_flags_select_host_output_only(lifecycle, headless, mute, volume):
    arguments = []
    if headless: arguments.append('--headless')
    if mute: arguments.append('--mute')
    if volume is not None: arguments.extend(('--volume', str(volume)))
    assert lifecycle.invoke(*arguments) == 0
    expected = {'enabled': not mute, 'playback': not headless}
    if volume is not None: expected['volume'] = volume
    assert lifecycle.kwargs['audio_config'] == expected


@pytest.mark.parametrize('volume', ['nan', 'inf', '-0.1', '1.1'])
def test_cli_invalid_audio_volume_fails_before_opening_outputs(lifecycle, volume):
    with pytest.raises(SystemExit) as error:
        lifecycle.invoke('--volume', volume)
    assert error.value.code == 2 and not lifecycle.output.exists()
    assert not lifecycle.events


def test_cli_closes_audio_before_window_and_retains_capture_summary(lifecycle, monkeypatch):
    original = cli.OT715Machine
    def construct(*args, **kwargs):
        machine = original(*args, **kwargs)
        machine.host_audio = type('Sink', (), {'close': lambda self: lifecycle.events.append('audio_close')})()
        return machine
    monkeypatch.setattr(cli, 'OT715Machine', construct)
    assert lifecycle.invoke() == 0
    assert lifecycle.events.index('audio_close') < lifecycle.events.index('window_close')
    assert lifecycle.events.count('audio_close') == 1


@pytest.mark.parametrize('role', ['firmware', 'profile', 'host', 'nvram'])
def test_cli_audio_capture_cannot_replace_an_input_or_phone_storage(tmp_path, role):
    output = tmp_path / 'capture'
    output.mkdir()
    source = output / 'audio.wav'
    source.write_bytes(b'protected input')
    firmware = source if role == 'firmware' else tmp_path / 'firmware.dat'
    nvram = source if role == 'nvram' else tmp_path / 'phone.nv'
    profile = source if role == 'profile' else None
    host = source if role == 'host' else None
    with pytest.raises(ValueError, match='conflicts with generated output'):
        cli._validate_paths(firmware, nvram, output, profile, host)
    assert source.read_bytes() == b'protected input'
