"""Host sound and codecs work without a handset package or firmware hooks."""
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

import pytest

from phoneemu.audio import HostAudio, PCMOutput, SoundDevice
from w5200.sound import W5200Audio, W5200SoundAdapter


def test_shared_audio_operates_when_handset_and_cpu_imports_are_forbidden(tmp_path):
    source = r'''
import importlib.abc
import sys
from binascii import crc_hqx
from pathlib import Path
import wave

class NoHandsetOrCPU(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in ('w5200', 'unicorn'):
            raise AssertionError('Shared audio imported handset/CPU: ' + fullname)

sys.path.insert(0, sys.argv[2])
sys.meta_path.insert(0, NoHandsetOrCPU())
from phoneemu.audio import HostAudio, PCMOutput, decode_yamaha_adpcm
from phoneemu.audio.smaf_score import decode_smaf_score, render_smaf_score

def chunk(tag, data):
    return tag + len(data).to_bytes(4, 'big') + data

# Synthetic, single A4 note; no captured firmware data.
sequence = bytes.fromhex('00 00 31 00 00 00 30 02 00 00 37 7f 00 00 32 00 '
                         '00 29 0a 0a ff 00 00 00 00 00')
track = bytes.fromhex('00 00 10 10 aa aa') + chunk(b'Mtsq', sequence)
body = chunk(b'CNTI', bytes(5)) + chunk(b'MTR\x01', track)
blob = b'MMMD' + (len(body) + 2).to_bytes(4, 'big') + body
blob += (crc_hqx(blob, 0xffff) ^ 0xffff).to_bytes(2, 'big')
score = decode_smaf_score(blob)
assert score.notes[0].pitch == 69
assert any(render_smaf_score(score))
audio = HostAudio({'playback': False, 'keyclick_fallback': False},
                  lambda *args, **kwargs: None, Path(sys.argv[1]))
assert isinstance(audio, PCMOutput)
assert not hasattr(audio, 'attach')
assert not hasattr(audio, 'score_device')
assert not hasattr(audio, 'firmware_request')
assert audio.firmware_pcm(decode_yamaha_adpcm(b'\x77' * 80), 8000, channel='sample')
assert audio.firmware_score(score, channel='score')
audio.close()
with wave.open(str(audio.wav_path), 'rb') as output:
    assert output.getnframes() > 2205
assert not any(name.split('.')[0] in ('w5200', 'unicorn') for name in sys.modules)
'''
    result = subprocess.run([sys.executable, '-c', source, str(tmp_path),
                             str(Path(__file__).resolve().parents[1] / 'src')],
                            capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stdout + result.stderr


def test_accessory_code_filter_belongs_to_handset_not_pcm_sink(tmp_path):
    config = dict(playback=False)
    sink = HostAudio(config, lambda *args, **kwargs: None, tmp_path / 'shared')
    handset = W5200Audio(config, lambda *args, **kwargs: None, tmp_path / 'w5200')
    try:
        assert sink.key(250, 1)
        assert not handset.key(250, 1)
        assert handset.pressed == {250}
        assert not handset.key(250, 0)
        assert handset.pressed == set()
        assert not handset.wav_path.exists()
    finally:
        sink.close()
        handset.close()


def test_explicit_adapter_factory_owns_attachment_snapshot_and_close(tmp_path):
    events = []

    class Adapter:
        def __init__(self, machine, sink):
            events.append(('attach', machine, sink))
            self.score_device = object()
            self.start_policy = object()

        def snapshot(self):
            return dict(score_device={'adapter': 'injected'}, start_policy=None)

        def close(self):
            events.append(('close',))

    audio = W5200Audio({'playback': False}, lambda *args, **kwargs: None,
                       tmp_path, adapter_factory=Adapter)
    machine = object()
    assert audio.adapter is None
    audio.attach(machine)
    assert isinstance(audio.adapter, SoundDevice)
    assert events == [('attach', machine, audio)]
    assert audio.score_device is audio.adapter.score_device
    assert audio.start_policy is audio.adapter.start_policy
    assert audio.snapshot()['score_device'] == {'adapter': 'injected'}
    with pytest.raises(ValueError, match='already attached'):
        audio.attach(machine)
    audio.close()
    audio.close()
    assert events[-1] == ('close',)
    assert events.count(('close',)) == 1


def test_w5200_observer_accepts_independently_constructed_shared_sink(tmp_path):
    sink = HostAudio({'playback': False, 'keyclick_fallback': False},
                     lambda *args, **kwargs: None, tmp_path)
    observer = SimpleNamespace(sink=sink)
    try:
        assert W5200SoundAdapter.firmware_request(observer, 4, 2) is None
        assert W5200SoundAdapter.firmware_request(observer, 4, 1, format_id=2) is None
        assert sink.counts == {'firmware_requests': 2, 'firmware_starts': 1}
        assert not sink.wav_path.exists()
    finally:
        sink.close()


def test_old_score_import_is_same_codec_for_existing_instrumentation():
    import phoneemu.audio.smaf_score as shared
    import w5200.smaf_score as legacy
    from w5200.audio import HostAudio as LegacyAudio

    assert legacy is shared
    assert LegacyAudio is W5200Audio
