"""A passive observer distinguishes guest note length from host silence."""
import importlib.util
from pathlib import Path
from types import SimpleNamespace


path = Path(__file__).resolve().parents[1]/'scripts/measure_ot715_tone_timing.py'
spec = importlib.util.spec_from_file_location('measure_ot715_tone_timing', path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def test_tone_measurement_observes_long_host_gap_without_creating_guest_progress():
    clock = iter((0, 1_000_000_000, 1_010_000_000, 3_000_000_000, 3_010_000_000))
    observer = module.ToneTiming(monotonic=lambda: next(clock))
    audio = SimpleNamespace(channels={}, recent=[], sample_rate=22050)
    machine = SimpleNamespace(host_audio=audio, time=200,
        cpu=SimpleNamespace(reg=lambda i: 0x03C0293C))
    tone = SimpleNamespace(machine=machine, descriptor=b'original', output_error=None)
    calls = []
    def original(owner, value, ticks, *, elapsed_ticks=0):
        calls.append((owner, value, ticks, elapsed_ticks))
        audio.recent.append(dict(frames=6615))
        return 'original-return'
    assert observer.emit(tone, original, 0x8001, 520) == 'original-return'
    assert machine.time == 200
    machine.time = 720  # Actual caller progress, never observer progress.
    observer.emit(tone, original, 0x8002, 520)
    assert calls == [(tone, 0x8001, 520, 0), (tone, 0x8002, 520, 0)]
    report = observer.snapshot()
    assert report['intervals'] == [dict(descriptor=b'original'.hex(), control=0x8001,
        guest_seconds=0.3, host_seconds=2.0, clip_seconds=0.3,
        host_overrun_seconds=1.7, host_gap_seconds=1.7, previous_host_clip_busy=False)]
    assert machine.time == 720 and tone.output_error is None


def test_tone_measurement_does_not_join_different_sounds_or_restored_suffixes():
    observer = module.ToneTiming(monotonic=lambda: 0)
    base = dict(host_seconds=1.0, guest_ticks=100, frames=2205, sample_rate=22050,
                control=0x8001, elapsed_ticks=0, previous_host_clip_busy=False)
    observer.events = [dict(base, descriptor='first'),
        dict(base, descriptor='second'), dict(base, descriptor='second', elapsed_ticks=10)]
    assert observer.snapshot()['intervals'] == []


def test_held_output_overrun_is_not_reported_as_a_finite_clip_silent_gap():
    observer = module.ToneTiming(monotonic=lambda: 0)
    left = dict(descriptor='native', host_seconds=1.0, guest_ticks=100,
                frames=2205, sample_rate=22050, control=0x8001,
                elapsed_ticks=0, previous_host_clip_busy=False, host_playback='held_oscillator')
    right = dict(left, host_seconds=2.0, guest_ticks=620, previous_host_clip_busy=True)
    observer.events = [left, right]
    row = observer.snapshot()['intervals'][0]
    assert row['host_overrun_seconds'] == 0.9
    assert row['host_gap_seconds'] is None and row['previous_host_clip_busy']
