"""Format-only host audio rendering; no phone statuses or invented samples."""
from hashlib import sha256
import io
import os
import struct
import wave

import pytest

from ot208.audio_renderer import render_payload
from ot208.variant import load_unlocked


def midi():
    track = bytes.fromhex('00c0000090457f7880450000ff2f00')
    return b'MThd'+struct.pack('>IHHH', 6, 0, 1, 120)+b'MTrk'+struct.pack('>I', len(track))+track


def test_midi_preserves_source_pitch_gate_and_tempo_with_labelled_approximate_pcm():
    payload = midi()
    output = render_payload(payload)
    assert output.source_format == 'Standard MIDI' and output.duration_us == 500000
    assert output.sample_rate == 22050 and len(output.pcm) == 22050
    assert output.source_sha256 == sha256(payload).hexdigest() and output.source_samples is False
    assert [(n.pitch, n.start_us, n.duration_us) for n in output.notes] == [(69, 0, 500000)]
    assert any(output.pcm) and output.pcm == render_payload(payload).pcm
    assert output.snapshot()['rendering'].startswith('host approximation:')
    assert output.snapshot()['physical_dsp_timbre_samples_timing'].startswith('UNKNOWN')


def test_wave_uses_actual_header_rate_and_samples_without_resynthesis():
    source = io.BytesIO()
    values = (-32768, -12000, 0, 12000, 32767)*80
    with wave.open(source, 'wb') as stream:
        stream.setnchannels(1); stream.setsampwidth(2); stream.setframerate(8000)
        stream.writeframes(struct.pack('<'+'h'*len(values), *values))
    output = render_payload(source.getvalue())
    assert output.source_format == 'WAVE PCM' and output.source_samples is True
    assert output.pcm == struct.pack('<'+'h'*len(values), *values)
    assert output.sample_rate == 8000 and output.duration_us == 50000 and output.notes == ()


@pytest.mark.parametrize('payload', [b'', b'unknown', b'.SEQ'+bytes(16), b'.IAL'+bytes(16),
    b'MThd', b'RIFF'+bytes(4)+b'WAVE', midi()[:-1], midi()+b'\0'])
def test_unknown_compressed_or_incomplete_container_does_not_produce_guessed_pcm(payload):
    with pytest.raises(ValueError): render_payload(payload)


@pytest.mark.parametrize('rate', [True, 0, 7999, 96001, 22050.0])
def test_renderer_requires_bounded_integer_host_rate(rate):
    with pytest.raises(ValueError): render_payload(midi(), sample_rate=rate)


def test_actual_native_wood_midi_renders_two_verified_notes_to_non_silent_pcm():
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not firmware: pytest.skip('external exact unlocked firmware is required')
    image = load_unlocked(firmware)[0].data
    payload = image[0x2929AC:0x2929AC+0x84]
    assert sha256(payload).hexdigest() == '0590464b46646d252718cb74b13b53ec779d7f5cd9b9212af2f5c7a1c3ee6d86'
    output = render_payload(payload)
    assert output.duration_us == 100000 and output.sample_rate == 22050 and len(output.pcm) == 4410
    assert [(n.channel, n.pitch, n.program, n.start_us, n.duration_us) for n in output.notes] == [
        (0, 81, 115, 35000, 65000), (1, 81, 115, 35000, 65000)]
    samples = struct.unpack('<2205h', output.pcm)
    assert max(abs(v) for v in samples) > 1000 and all(v == 0 for v in samples[:770])
    assert output.snapshot()['source_samples'] is False
