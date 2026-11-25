"""Command-line capture through the OT-208 host renderer."""
import json
from types import SimpleNamespace
import wave

import pytest

from ot208 import cli, host_midi


@pytest.fixture
def invocation(tmp_path, monkeypatch):
    firmware = tmp_path / 'firmware'
    firmware.mkdir()
    source = tmp_path / 'external.midi'
    track = bytes.fromhex('00c0730090457f7880450000ff2f00')
    source.write_bytes(bytes.fromhex('4d54686400000006000000010078')
                       + b'MTrk' + len(track).to_bytes(4, 'big') + track)
    output = tmp_path / 'capture'
    monkeypatch.setattr(host_midi, 'load_unlocked',
                        lambda path: (SimpleNamespace(sha256='a' * 64), None))
    monkeypatch.setattr(cli, 'OT208Machine', lambda *args: pytest.fail('MIDI constructed a phone'))
    args = [str(firmware), '--headless', '--play-midi', str(source),
            '--output', str(output), '--mute']
    return args, source, output


def test_muted_midi_exports_complete_audible_samples_without_mixer(invocation, monkeypatch):
    args, _, output = invocation
    monkeypatch.setattr(host_midi.HostAudio, '_open_mixer',
                        lambda *args: pytest.fail('Mute opened the mixer'))
    assert cli.main(args) == 0
    with wave.open(str(output / 'audio.wav'), 'rb') as capture:
        assert (capture.getframerate(), capture.getnframes()) == (22050, 11025)
        assert any(capture.readframes(11025))
    receipt = json.loads((output / 'run-manifest.json').read_text())
    assert receipt['status'] == 'complete'
    assert not any(receipt[key] for key in ('guest_executed', 'storage_opened', 'playback_completed'))


@pytest.mark.parametrize('invalid', ['guest-option', 'malformed-midi', 'inside-package', 'occupied'])
def test_invalid_midi_launch_preserves_inputs(invocation, invalid):
    args, source, output = invocation
    sentinel = None
    if invalid == 'guest-option':
        args += ['--load-state', 'does-not-exist.ppst']
    elif invalid == 'malformed-midi':
        source.write_bytes(source.read_bytes()[:-1])
    elif invalid == 'inside-package':
        output = source.parent / 'firmware' / 'capture'
        args[args.index('--output') + 1] = str(output)
    else:
        output.mkdir()
        sentinel = output / 'audio.wav'
        sentinel.write_bytes(b'previous capture')
    before = source.read_bytes()
    assert cli.main(args) == 1
    assert source.read_bytes() == before
    if sentinel is not None:
        assert sentinel.read_bytes() == b'previous capture'
    else:
        assert not output.exists()
