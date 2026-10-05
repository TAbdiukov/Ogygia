"""Native IAL timing/register output with explicit absent-factory boundaries."""
from array import array
from fractions import Fraction
import math
from types import SimpleNamespace

import pytest

from ot715.tone import IALTone, CONTEXT, register_frequency, render_register_tone
from ot715.tone_resources import TONE_FIELDS
from phoneemu.errors import Trap
from test_ot715_factory_resources import abi, firmware, open_tag  # noqa: F401


@pytest.mark.parametrize('frequency,register', [(33, 3079), (50, 16250),
                                              (261, 3114), (397, 16373),
                                              (440, 14773), (4186, 1553), (7902, 821)])
def test_tone_register_inverts_original_native_divider(frequency, register):
    observed = register_frequency(register | 0x8000)
    assert 0 <= observed-frequency < frequency * 0.03
    assert register_frequency(register | 0xC000) == observed  # Retainedbit14.


@pytest.mark.parametrize('value', [-1, 65536, True, None, 0x8000, 0x8001])
def test_invalid_or_zero_tone_divider_is_explicit(value):
    with pytest.raises(ValueError):
        register_frequency(value)


def test_tone_output_contains_register_pitch_without_overflow():
    samples = array('h')
    samples.frombytes(render_register_tone(0x8000 | 14773, 22050, 22050))
    assert max(samples) <= 32767 and min(samples) >= -32768
    # Count positive zero crossings over one second instead of a waveform
    # snapshot: oscillator phase and approximate filtering are not hardware facts.
    crossings = sum(a <= 0 < b for a, b in zip(samples, samples[1:]))
    assert crossings == pytest.approx(register_frequency(0x8000 | 14773), abs=1)
    assert render_register_tone(14773, 25, 22050) == bytes(50)


@pytest.fixture
def ial_native(abi):
    handle = open_tag(abi, 0x17)
    abi.write(0x03084656, handle.to_bytes(2, 'little'))
    abi.ial_tone = IALTone(abi)
    resource = next(row for row in abi.ial_tone.resources().resources if row.data[:4] == b'.IAL')
    descriptor = resource.source.to_bytes(4, 'little') + bytes.fromhex('01000002ffff0100')
    _, score = abi.ial_tone.plan(descriptor)
    abi.ial_tone.pending_descriptor = descriptor
    abi.write(0x0307EBDC, descriptor)
    abi.write(0x0307EBBC, (0x03010000).to_bytes(4, 'little'))
    abi.write(0x03010000, resource.data[10:])
    abi.write(0x0307EBC8, (len(resource.data)-10).to_bytes(4, 'little'))
    abi.write(0x0307EBD0, score.tempo_bpm.to_bytes(4, 'little'))
    abi.write(CONTEXT+0x3A, score.tempo_bpm.to_bytes(2, 'little'))
    yield abi, descriptor, score
    abi.ial_tone.close()


@pytest.mark.parametrize('pitch', [0x40, 0x49, 0x80, 0x8B])
@pytest.mark.parametrize('duration,modifier', [(0, 0), (2, 0), (3, 1), (4, 2), (3, 3)])
def test_original_arm_pitch_duration_getter_and_division_execute(ial_native, pitch, duration, modifier):
    m, descriptor, score = ial_native
    before = m.read(0x03A00000, len(m.firmware.data))
    m.call(0x03C25F9E, pitch, duration+8*modifier, 1)
    count = int.from_bytes(m.read(CONTEXT+0x34, 2), 'little')
    nominal = (240000 // (score.tempo_bpm << duration))
    # Playback's original modifier3 is5/3 at03C47F58..59. The independent
    # exporter uses the iMelody ';' spelling; its nominal2/3 convention is
    # not the native playback engine's machine-level timing rule.
    fractions = (Fraction(1), Fraction(3, 2), Fraction(7, 4), Fraction(5, 3))
    expected = int(int(nominal*fractions[modifier]) / 9.23)
    assert count == expected
    base = int.from_bytes(TONE_FIELDS[7][2*(pitch & 15):2*(pitch & 15)+2], 'little')
    frequency = base >> (8-(pitch >> 4))
    register = int.from_bytes(m.read(CONTEXT+0x36, 2), 'little')
    assert register_frequency(register) == pytest.approx(frequency, rel=0.03)
    assert m.factory_fallback.tone_resources.loads == 1
    assert m.ial_tone.starts == 0  # The component test did not create a player.
    assert m.read(0x03A00000, len(m.firmware.data)) == before


def test_1707_unrelated_resource_caller_remains_blocked(ial_native):
    m, _, _ = ial_native
    handle = int.from_bytes(m.read(0x03084656, 2), 'little')
    with pytest.raises(Trap, match='exact original pitch/octave caller'):
        m.call(0x03C215BC, handle, 0x1707, 0x00100084)
    assert m.factory_fallback.tone_resources.loads == 0


def test_native_pitch_code_cannot_redirect_missing_factory_table(ial_native):
    m, _, _ = ial_native
    original = m.read(0x03C26002, 2)
    m.write(0x03C26002, b'\0\0')
    try:
        with pytest.raises(Trap, match='native code changed'):
            m.factory_fallback.tone_resources.validate()
    finally:
        m.write(0x03C26002, original)


def test_ial_admission_keeps_other_formats_and_request_forms_unknown(ial_native):
    m, descriptor, _ = ial_native
    assert m.ial_tone.admits(descriptor)
    for offset, value in ((4, 0), (5, 1), (7, 0), (7, 255), (10, 2), (11, 1)):
        changed = bytearray(descriptor)
        changed[offset] = value
        assert not m.ial_tone.admits(bytes(changed))


class Sink:
    def __init__(self):
        self.sample_rate = 22050
        self.frames = []
        self.stops = []
    def firmware_pcm_clip(self, pcm, rate, **kwargs):
        self.frames.append((len(pcm)//2, rate, kwargs))
    def stop(self, channel):
        self.stops.append(channel)


def test_native_register_countdown_uses_board_domain_and_preserves_guest_state(ial_native):
    m, descriptor, _ = ial_native
    tone = m.ial_tone
    tone.pending_descriptor, tone.descriptor, tone.active = None, descriptor, True
    tone.starts = 1
    m.audio = SimpleNamespace(values={0x0600B000: 0x8000 | 14773})
    m.frame_timer = SimpleNamespace(frame_ticks=8)
    m.host_audio, m.time = Sink(), 123
    m.write(CONTEXT+0x2C, b'\3\1')
    m.write(CONTEXT+0x32, b'\0\0')
    m.write(CONTEXT+0x34, (27).to_bytes(2, 'little'))
    m.write(CONTEXT+0x36, (14773).to_bytes(2, 'little'))
    m.cpu.set_reg(14, 0x03C26533)
    m.cpu.branch(0x03C0293D)
    before = m.cpu.snapshot(), m.read(CONTEXT, 0x44), m.time
    tone.register_changed(None, 0x03C0293C, 2, None)
    assert tone.note_due == 123+27*16
    assert m.host_audio.frames[0][0] == round(Fraction(27*16*22050*3, 5200))
    assert (m.cpu.snapshot(), m.read(CONTEXT, 0x44), m.time) == before
    m.time += 80
    tone.resume_audio()
    assert m.host_audio.frames[-1][0] == round(Fraction((27*16-80)*22050*3, 5200))
    tone.cancelled(None, 0x03C25D2C, 2, None)
    assert tone.active  # Original disable, not this observer, owns stopping.
    m.audio.values[0x0600B000] &= 0x7FFF
    tone.register_changed(None, 0x03C02948, 2, None)
    assert not tone.active and tone.cancellations == 1
    assert tone.note_due is None and m.host_audio.stops


def test_mode25_cannot_be_granted_by_a_generic_parameter_api(ial_native):
    m, _, _ = ial_native
    m.cpu.branch(0x03C02EF1)
    m.cpu.set_reg(4, 25)
    m.cpu.set_reg(5, 7)
    with pytest.raises(Trap, match='exact native mode25'):
        m.factory_fallback.tone_resources.mode_field()


def test_original_terminal_dispatch_completes_ial_state4(ial_native):
    m, descriptor, _ = ial_native
    tone = m.ial_tone
    tone.pending_descriptor, tone.descriptor, tone.active = None, descriptor, True
    tone.starts = tone.disable_writes = 1
    m.audio = SimpleNamespace(values={0x0600B000: 14773})
    m.write(CONTEXT+0x2C, b'\4\1')
    m.cpu.set_reg(13, 0x00100FF0)
    m.cpu.set_reg(14, 0x00100001)
    m.cpu.branch(0x03C263C3)
    def stop(uc, address, size, data):
        m.pending = ('stop', 'native IAL terminal notification')
        uc.emu_stop()
    hook = m._code_hook(stop, 0x03C263F8)
    try:
        assert m.run(1, quantum=10000) == 'native IAL terminal notification'
        assert not tone.active and tone.completions == 1
        assert m.read(CONTEXT+0x2C, 1) == b'\0'  # Original STRB, not the model.
        assert m.factory_fallback._original(0x03C263DC, 7) == bytes((6, 4, 10, 7, 13, 4, 17))
    finally:
        m.uc.hook_del(hook)


def test_ial_completion_does_not_accept_other_native_dispatch_context(ial_native):
    m, descriptor, _ = ial_native
    tone = m.ial_tone
    tone.pending_descriptor, tone.descriptor, tone.active = None, descriptor, True
    tone.starts = 1
    m.audio = SimpleNamespace(values={0x0600B000: 14773})
    m.write(CONTEXT+0x2C, b'\4\1')
    with pytest.raises(Trap, match='terminal state'):
        tone.completed(None, 0x03C263F6, 2, None)
    assert tone.active and tone.completions == 0


@pytest.mark.parametrize('volume,caller', [(7, 0x03C0318D), (6, 0x03C0318D), (7, 0x00100001)])
def test_original_mode25_row_getter_only_admits_its_proved_preview_column(ial_native, volume, caller):
    m, _, _ = ial_native
    m.cpu.set_reg(13, 0x00100FF0)
    m.cpu.set_reg(14, caller)
    m.cpu.set_reg(0, 25)
    m.cpu.set_reg(1, volume)
    m.write(0x0307EBA4, b'\0')
    m.cpu.branch(0x03C02ED5)
    def stop(uc, address, size, data):
        m.pending = ('stop', 'native IAL signed calibration read')
        uc.emu_stop()
    hook = m._code_hook(stop, 0x03C02EF4)
    try:
        if volume != 7 or caller != 0x03C0318D:
            with pytest.raises(Trap, match='exact native mode25'):
                m.run(1, quantum=10000)
            assert m.factory_fallback.tone_resources.rows == 0
        else:
            assert m.run(1, quantum=10000) == 'native IAL signed calibration read'
            assert m.cpu.reg(0) == 63
            assert m.factory_fallback.tone_resources.rows == 1
            assert m.factory_fallback.tone_resources.mode_candidate['read']
    finally:
        m.uc.hook_del(hook)


def test_suspended_ial_row_candidate_does_not_capture_another_task(ial_native):
    m, _, _ = ial_native
    tone = m.factory_fallback.tone_resources
    candidate = dict(stack=0x00100F80, read=False)
    tone.mode_candidate = candidate
    m.cpu.set_reg(13, 0x00100EC0)
    # Another task reaches these global native observer PCs. Its own native
    # driver context remains eligible; this IAL candidate is neither consumed
    # nor consulted solely because it exists.
    m.factory_fallback.sound_resources.update_row_index(None, 0x03C02EF0, 2, None)
    m.factory_fallback.sound_resources.update_row_load(None, 0x03C02EF2, 2, None)
    tone.mode_return(None, 0x03C02F1C, 2, None)
    assert tone.mode_candidate is candidate and candidate == dict(stack=0x00100F80, read=False)


@pytest.mark.parametrize('field,value', [('last_control', True), ('last_control', -1),
                                       ('starts', -1), ('completions', True),
                                       ('starts', 1), ('cancel_requested', True)])
def test_ial_rejects_malformed_retained_lifecycle(ial_native, field, value):
    m, _, _ = ial_native
    setattr(m.ial_tone, field, value)
    with pytest.raises(Trap, match='IAL state'):
        m.ial_tone.validate()


@pytest.mark.parametrize('candidate', [True, {}, {'stack': 0, 'read': False},
    {'stack': 0x00100F81, 'read': False}, {'stack': 0x00100F80, 'read': 1},
    {'stack': 0x00100F80, 'read': False, 'extra': 0}])
def test_ial_factory_rejects_malformed_suspended_candidate(ial_native, candidate):
    m, _, _ = ial_native
    m.factory_fallback.tone_resources.mode_candidate = candidate
    with pytest.raises(Trap, match='invalid native row candidate'):
        m.factory_fallback.tone_resources.validate()


def test_failed_ial_candidate_archive_keeps_current_phone_audio_and_cpu(firmware, tmp_path):
    from ot715.machine import OT715Machine
    from ot715.state import dispose
    from phoneemu.savestates import load_state, save_state
    m = OT715Machine(firmware, output_dir=tmp_path/'original', fresh_nvram=True,
                     audio_config={'enabled': True, 'playback': False})
    try:
        # A saved candidate is user-controlled state. Reject it before any
        # restored host samples can retire the currently installed mixer.
        m.factory_fallback.tone_resources.mode_candidate = {'stack': 0, 'read': False}
        path = tmp_path/'malformed-ial.ppst'
        before, output = m.cpu.snapshot(), m.host_audio
        save_state(m, path)
        with pytest.raises(ValueError, match='invalid native row candidate'):
            load_state(m, path)
        assert m.cpu.snapshot() == before and m.host_audio is output and not output.closed
    finally:
        dispose(m)
