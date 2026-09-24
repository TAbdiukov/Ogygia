import pytest

from ot715.audio import AudioControl
from phoneemu.errors import Trap
from test_ot715_factory_resources import firmware  # noqa: F401


def test_strict_initial_reads_trap_but_written_configuration_is_retained():
    audio = AudioControl()
    with pytest.raises(Trap, match='unknown initial register'):
        audio.read(audio.OSCILLATOR_CONFIG, 2)
    audio.write(audio.OSCILLATOR_CONFIG, 2, 0xA558)
    assert audio.read(audio.OSCILLATOR_CONFIG, 2) == 0xA558
    with pytest.raises(Trap, match='unknown initial register'):
        audio.read(audio.PATH_CONTROL, 2)


def test_silent_resets_are_limited_to_known_rmw_controls():
    events = []
    audio = AudioControl(silent=True, trace=lambda *args, **kw: events.append((args, kw)))
    assert audio.read(audio.OSCILLATOR_CONFIG, 2) == 0
    assert events[-1][0] == ('audio', 'provisional_reset_read')
    for address in audio.PWM + audio.PADS:
        with pytest.raises(Trap, match='unknown initial register'):
            audio.read(address, 2)
    assert not audio.written and audio.writes == 0


def test_native_initializer_masks_preserve_unrelated_configuration_bits():
    audio = AudioControl(silent=True)
    audio.write(audio.OSCILLATOR_CONFIG, 2, 0xA557)
    audio.write(audio.OSCILLATOR_CONFIG, 2, (audio.read(audio.OSCILLATOR_CONFIG, 2) & 0xFFF0) + 8)
    assert audio.read(audio.OSCILLATOR_CONFIG, 2) == 0xA558
    audio.write(audio.PATH_CONTROL, 2, 0xB5A5)
    audio.write(audio.PATH_CONTROL, 2, audio.read(audio.PATH_CONTROL, 2) & 0xFF00)
    audio.write(audio.PATH_CONTROL, 2, audio.read(audio.PATH_CONTROL, 2) & 0xFEFF)
    assert audio.read(audio.PATH_CONTROL, 2) == 0xB400
    audio.write(audio.PATH_MODE, 2, 0xA5FF)
    audio.write(audio.PATH_MODE, 2, audio.read(audio.PATH_MODE, 2) & 0xFFFC)
    audio.write(audio.PATH_MODE, 2, audio.read(audio.PATH_MODE, 2) & 0xFFFB)
    assert audio.read(audio.PATH_MODE, 2) == 0xA5F8
    audio.write(audio.PATH_CONFIG, 2, 0xF0A7)
    audio.write(audio.PATH_CONFIG, 2, audio.read(audio.PATH_CONFIG, 2) & 0xFFF8)
    audio.write(audio.PATH_CONFIG, 2, (audio.read(audio.PATH_CONFIG, 2) & 0xFFF7) + 8)
    assert audio.read(audio.PATH_CONFIG, 2) == 0xF0A8


def test_native_enable_disable_commands_preserve_settings_and_trace_lifecycle():
    events = []
    audio = AudioControl(silent=True, trace=lambda *args, **kw: events.append((args, kw)))
    audio.write(audio.OSCILLATOR_CONTROL, 2, 0x1234)
    audio.write(audio.OSCILLATOR_CONTROL, 2, audio.read(audio.OSCILLATOR_CONTROL, 2) | 0x8000)
    audio.write(audio.OSCILLATOR_CONTROL, 2, audio.read(audio.OSCILLATOR_CONTROL, 2) & 0x7FFF)
    assert audio.read(audio.OSCILLATOR_CONTROL, 2) == 0x1234
    transitions = [fields['enabled'] for args, fields in events if args == ('audio', 'output_enable')]
    assert transitions == [True, False]
    audio.write(audio.PWM[3], 2, 0x703E)
    audio.write(audio.PWM[2], 2, 0x03FF)
    assert audio.read(audio.PWM[3], 2) == 0x703E
    assert audio.read(audio.PWM[2], 2) == 0x03FF


def test_digital_output_halfword_retains_off_and_on_without_status_or_irq():
    audio = AudioControl(silent=True)
    assert AudioControl.contains(0x06008020)
    with pytest.raises(Trap, match='unknown initial'):
        audio.read(0x06008020, 2)
    for value in (3, 0x8003, 3):
        audio.write(0x06008020, 2, value)
        assert audio.read(0x06008020, 2) == value
    assert audio.writes == 3
    with pytest.raises(Trap, match='unsupported register/width'):
        audio.write(0x06008020, 4, 0)


def test_unknown_audio_registers_and_widths_do_not_gain_success_values():
    audio = AudioControl(silent=True)
    for address, width in ((0x0600B008, 2), (0x060068D4, 2), (0x06008810, 2),
                           (audio.PATH_CONTROL, 4), (audio.PATH_CONTROL + 1, 1)):
        with pytest.raises(Trap, match='unsupported register/width'):
            audio.read(address, width)
        with pytest.raises(Trap, match='unsupported register/width'):
            audio.write(address, width, 0)
    for value in (-1, 0x10000, True):
        with pytest.raises(Trap, match='fit a halfword'):
            audio.write(audio.PATH_MODE, 2, value)
    with pytest.raises(ValueError):
        AudioControl(silent=1)


def test_external_original_output_initializer_preserves_native_configuration(firmware, tmp_path):
    from ot715.machine import OT715Machine
    from ot715.profile import OT715Profile

    machine = OT715Machine(firmware, native_hooks='python', output_dir=tmp_path,
                          profile=OT715Profile(factory_resource_fallback=True))

    def checkpoint(uc, address, size, data):
        machine.pending = ('stop', 'native_output_initializer_returned')
        uc.emu_stop()

    # This instruction follows the original BL to 03C027D6, after its return.
    machine._code_hook(checkpoint, 0x03C1CAA6)
    assert machine.run(3000, quantum=1000) == 'native_output_initializer_returned'
    audio = machine.audio
    expected = {audio.OSCILLATOR_CONFIG: 8, audio.PATH_CONTROL: 0,
                audio.PATH_MODE: 0, audio.PATH_CONFIG: 8,
                0x0600880C: 0x103E, 0x06008808: 0x03FF,
                0x0600801C: 0x8003, 0x06008034: 3,
                0x060080AC: 0x8003, 0x06008028: 3}
    for address, value in expected.items():
        assert audio.read(address, 2) == value
        assert address in audio.written
    assert machine.read(0x0307EB80, 2) == b'\0\0'
    assert machine.factory_fallback.read_ids['0x170d'] == 1
    assert machine.factory_fallback.read_ids['0x170e'] == 1
    raw = firmware.read_bytes()
    assert machine.read(0x03A00000, len(raw)) == bytes(machine.flash.data) == raw
    assert machine.read(0x03200000, 0x400000) == raw[0x200000:]
