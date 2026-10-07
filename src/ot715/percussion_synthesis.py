"""OT715 ROM-selected percussion voices, with explicit synthesis uncertainty.

The note/patch/fixed-pitch mapping is authentic external firmware data. These
compact generators are approximations, not execution of the unidentified DSP.
Preset17 uses the ROM's modal frequency ratios, pole losses and packed amplitudes
corroborated by the original converter and field recording. Stochastic voices
use the original ROM noise basis. Preset19 uses original all-pole coefficients.
Unrecovered patches use explicitly reported engine-family models.
No field waveform, spectrum, ringtone label or manufacturer DLL enters playback.
"""
from __future__ import annotations

from array import array
from dataclasses import asdict
import math

from .sequence import SequenceInstrument
from .percussion_parameters import manufacturer_parameters, modal_parameters, source_metadata
from phoneemu.audio.reconstruction import SincReconstructor, TAPS as RECONSTRUCTION_TAPS

POLICY = 'ot715-rom-kit-compact-generators-v1'
MODEL_RATE = 8000  # Original converter's synthesis rate; hardware clock unproved.
MAX_WORK = 50_000_000
# Generation already admits at most MAX_WORK output positions. Account for
# the new tap cost without rejecting previously supported long note gates.
MAX_RECONSTRUCTION_WORK = MAX_WORK * RECONSTRUCTION_TAPS


def validate(instrument):
    if (not isinstance(instrument, SequenceInstrument)
            or instrument.kind != 'rom_percussion'
            or type(instrument.selector) is not int or not 0 <= instrument.selector < 10
            or type(instrument.preset_id) is not int or not 10 <= instrument.preset_id <= 19
            or instrument.preset_id != instrument.selector + 10
            or type(instrument.engine) is not int or instrument.engine not in (2, 3)
            or type(instrument.synthesis_pitch) is not int
            or not 0 <= instrument.synthesis_pitch <= 127
            or not isinstance(instrument.parameters, tuple)
            or any(type(v) is not int or not 0 <= v <= 65535 for v in instrument.parameters)
            or not isinstance(instrument.noise_basis, tuple)
            or (instrument.engine == 3 and (len(instrument.noise_basis) != 235
                or any(type(v) is not int or not -32768 <= v <= 32767
                       for v in instrument.noise_basis)))
            or (instrument.engine == 2 and instrument.noise_basis)):
        raise ValueError('OT715 percussion requires a resolved original ROM instrument')
    supported = ((3, 12), (3, 0), (3, 0), (2, 57), (2, 61),
                 (2, 83), (2, 90), (2, 101), (2, 61), (3, 0))
    if (instrument.engine, instrument.synthesis_pitch) != supported[instrument.selector]:
        raise ValueError('OT715 percussion engine/pitch differs from the original ROM descriptor')
    sizes = {17: 14, 18: 54, 19: 48}
    if instrument.preset_id in sizes and len(instrument.parameters) != sizes[instrument.preset_id]:
        raise ValueError('OT715 percussion original parameter extent differs')
    if instrument.preset_id not in sizes and instrument.parameters:
        raise ValueError('OT715 percussion parameter provenance is unknown')


def metadata(instrument):
    validate(instrument)
    preview_parameters = source_metadata(instrument.preset_id) if not instrument.parameters else None
    return dict(**asdict(instrument), resolution='original ROM kit0 note map',
        classification='model_fit: compact percussion approximation', policy=POLICY,
        original_dsp_algorithm=False, model_rate=MODEL_RATE,
        noise_reconstruction='bounded Kaiser8.6 sinc; radius64; phases4096; no field EQ',
        manufacturer_parameters=preview_parameters,
        parameter_scope=('ROM modal ratios/pole losses/packed amplitudes' if instrument.preset_id in (17, 18) else
                         'ROM all-pole coefficients' if instrument.preset_id == 19 else
                         'ROM block retained; generator interpretation approximate' if instrument.parameters else
                         'manufacturer parameters; handset application approximate' if preview_parameters else
                         'preset coefficients unrecovered; explicit engine-family approximation'))


def _frequency(pitch, pitch_table):
    return (440 * 2 ** ((pitch - 69) / 12) if pitch_table is None else
            pitch_table[pitch % 12] * 2 ** (pitch // 12 - 5))


def _modes(instrument, pitch_table):
    frequency = _frequency(instrument.synthesis_pitch, pitch_table)
    p = instrument.parameters or manufacturer_parameters(instrument.preset_id)
    if p is not None:
        # One common gain scale preserves the original amplitude shifts and
        # signed16 wrapping across patches. It is a model gain, not a fitted
        # per-patch balance. Analytic phase/envelope still approximate fixed DSP.
        return tuple((frequency * ratio, amplitude / 16384,
                      -1 / (MODEL_RATE * math.log(loss / 32768)))
                     for ratio, amplitude, loss in modal_parameters(p))
    # Explicit substitute for an unexercised modal preset whose coefficients
    # remain unidentified. Fixed pitch comes from ROM, never the selector.
    return ((frequency, 1., .10), (frequency * 1.5, .35, .055),
            (frequency * 2.1, .18, .025))


def _signed(word):
    return word if word < 32768 else word - 65536


def _noise_excitation(basis, frames):
    """Original five-plane ROM basis, selected by the converter's phase PRNG.

    Its 32-sample callback blocks and signed phase update are manufacturer observations,
    not evidence of the handset's exact output clock or global noise state.
    Independent notes initialize their own state as the original voice does.
    """
    result, phase = [], 0
    while len(result) < frames:
        phase = ((2 * _signed(phase) * 10037 + 25798) >> 2) & 65535
        count = min(32, frames - len(result))
        for index in range(count):
            value = 0
            for plane in range(5):
                value += basis[plane * 47 + index] * (1 if phase & (1 << plane) else -1)
                value = max(-32768, min(32767, value))
            result.append(value / 32768)
    return result


def _noise_voice(instrument, gate_frames, frames):
    excitation = _noise_excitation(instrument.noise_basis, frames)
    p = instrument.parameters or manufacturer_parameters(instrument.preset_id)
    if p is None:
        # Explicit unrecovered engine3 substitute; no measured spectral-bin
        # table or capture response is fitted. The excitation itself is ROM data.
        return [(.75 * value - .75 * (excitation[index - 1] if index else 0.))
                * (.35 + .65 * math.exp(-index / max(40., gate_frames * .45)))
                for index, value in enumerate(excitation)]
    first_count, second_count = (p[2] >> 6) & 63, p[2] & 63
    if not 0 < first_count <= 63 or not 0 < second_count <= 63 or 8 + first_count + second_count != len(p):
        raise ValueError('OT715 percussion all-pole parameter extent differs')
    first_scale, second_scale = p[1] & 15, (p[2] >> 12) & 15
    feedback_shift = 7-first_scale if first_scale < second_scale else 7+second_scale-2*first_scale
    input_shift = 7-max(first_scale, second_scale)
    # Original L_mult's factor two and round>>16 leave Q15. A one-sample
    # original-code impulse verifies preset19's additional signed shift -2:
    # first coefficient -7868, history1000 -> output60, not120.
    coefficient_scale = 2 ** feedback_shift / 32768
    stages = (tuple(_signed(v) * coefficient_scale for v in p[8:8+first_count]),
              tuple(_signed(v) * coefficient_scale for v in p[8+first_count:]))
    if abs(input_shift) > 8 or any(abs(v) > 4 for stage in stages for v in stage):
        raise ValueError('OT715 percussion all-pole scale exceeds supported bounds')
    release = min(gate_frames, (p[0] & 63) * 16)
    attack = min(max(0, gate_frames-release), (p[0] >> 2) & 0xff0)
    # Original stage counts are in generated samples, not host samples. The
    # second coefficient set starts after the initial stage, with history reset.
    # Float feedback/phase and final level are approximations of fixed arithmetic.
    amplitude = ((p[1] >> 1) & 0x7ff8) / 32768
    excitation_gain = p[7] / 32768 * 2 ** input_shift
    history, result, previous_stage = [], [], None
    for index, value in enumerate(excitation):
        if index >= gate_frames:
            result.append(0.)
            continue
        stage = 0 if index < attack else 1 if index < gate_frames-release else 2
        coefficients = stages[stage != 0]
        if stage != previous_stage and (stage == 0 or previous_stage == 0):
            history = [0.] * len(coefficients)
        previous_stage = stage
        amplitude *= 1-p[3+stage] / 524288
        output = amplitude * excitation_gain * value - sum(a*b for a,b in zip(coefficients, history))
        if not math.isfinite(output) or abs(output) > 4:
            raise ValueError('OT715 percussion feedback exceeds bounded generator range')
        history.insert(0, output)
        history.pop()
        result.append(output)
    return result


def mix_percussion(notes, score, sample_rate, *, pitch_table=None):
    """Return a wide pre-mix contribution; quantization belongs to final mixing.

    Independent native gates, volume/velocity and absolute onset positions are
    retained. Generated noise runs at the original preview model rate and is
    bandlimited to the host rate without linear interpolation's spectral loss.
    This is synthesis, not reference resampling or a physical DAC-filter claim.
    """
    frames = round(score.duration_us * sample_rate / 1_000_000)
    plans, work, reconstruction_work = [], 0, 0
    for note in notes:
        validate(note.instrument)
        if not note.volume or not note.velocity or not note.duration_ticks:
            continue
        start = note.start_tick * score.tick_microseconds / 1_000_000
        gate = note.duration_ticks * score.tick_microseconds / 1_000_000
        release = min(.015, gate / 8)
        first = math.ceil(start * sample_rate)
        last = min(frames, math.ceil((start + gate + release * 8) * sample_rate))
        modes = _modes(note.instrument, pitch_table) if note.instrument.engine == 2 else ()
        modes = tuple(mode for mode in modes if mode[0] < min(MODEL_RATE, sample_rate) / 2)
        p = note.instrument.parameters or manufacturer_parameters(note.instrument.preset_id)
        noise_work = (max((p[2] >> 6) & 63, p[2] & 63) if p is not None else 2
                      ) + 5 if note.instrument.engine == 3 else 0
        source_frames = math.ceil((gate + release * 8) * MODEL_RATE) + 2
        work += max(0, last - first) * max(1, len(modes)) + source_frames * noise_work
        if work > MAX_WORK:
            raise ValueError('OT715 percussion exceeds bounded generator work')
        if note.instrument.engine == 3:
            # Integer positions need no reconstruction. Preflight the actual
            # optional native/Python kernel cost separately from generation.
            origin = (first / sample_rate - start) * MODEL_RATE
            step = MODEL_RATE / sample_rate
            exact = origin == int(origin) and step == int(step)
            reconstruction_work += max(0, last-first) * (1 if exact else RECONSTRUCTION_TAPS)
            if reconstruction_work > MAX_RECONSTRUCTION_WORK:
                raise ValueError('OT715 percussion exceeds bounded reconstruction work')
        plans.append((note, start, gate, release, first, last, modes, source_frames))
    mixed = array('d', [0.]) * frames
    for note, start, gate, release, first, last, modes, source_frames in plans:
        level = 12000 * (note.volume / 127) * (note.velocity / 63)
        noise = None
        if note.instrument.engine == 3:
            source = _noise_voice(note.instrument, round(gate * MODEL_RATE), source_frames)
            noise = SincReconstructor(source).render(
                (first / sample_rate - start) * MODEL_RATE,
                MODEL_RATE / sample_rate, max(0, last-first))
        for index in range(first, last):
            time = index / sample_rate - start
            envelope = min(1., time / min(.001, gate / 8))
            if time > gate:
                envelope *= math.exp(-(time - gate) / release)
            if noise is not None:
                value = noise[index-first]
            else:
                value = sum(weight * math.sin(math.tau * frequency * time) * math.exp(-time / decay)
                            for frequency, weight, decay in modes)
            mixed[index] += level * envelope * value
    return mixed
