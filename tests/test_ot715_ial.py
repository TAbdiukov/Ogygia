"""IAL event semantics confirmed against the original binary-to-text exporter."""
import hashlib
import importlib.util
import os
from pathlib import Path
import struct

import pytest

from ot715.ial import decode_ial


SCRIPT = Path(__file__).resolve().parents[1] / 'scripts' / 'inspect_ot715_ringtones.py'
spec = importlib.util.spec_from_file_location('ial_asset_inventory', SCRIPT)
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)


def asset(payload, *, tempo=120, style=0, volume=7):
    return (b'.IAL' + len(payload).to_bytes(2, 'little') + b'\x10\x20'
            + ((tempo << 6) | (style << 4) | volume).to_bytes(2, 'big') + payload)


@pytest.fixture(scope='module')
def original():
    filename = os.environ.get('OT715_FIRMWARE')
    if not filename:
        pytest.skip('Set OT715_FIRMWARE to the external original OT-715 raw image')
    raw = Path(filename).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == tool.SUPPORTED_SHA256
    return raw


def test_notes_rests_repeat_previous_pitch_and_header_controls_are_independent():
    data = asset(bytes((0x10, 0x40, 0x23, 0x2D, 0x98, 0x45, 0x0F)), style=2, volume=11)
    score = decode_ial(data)
    assert (score.tempo_bpm, score.style, score.initial_volume) == (120, 2, 11)
    assert score.notation() == 'c2r4c5f3:'
    assert [(e.kind, e.midi_pitch, e.repeated_note, e.start_us, e.duration_us)
            for e in score.events] == [
        ('note', 60, False, 0, 500000), ('rest', None, False, 500000, 125000),
        ('note', 60, True, 625000, 62500), ('note', 65, False, 687500, 437500)]
    assert score.duration_us == 1125000
    assert score.metadata()['style'] == 2  # No speculative style gate is applied.


@pytest.mark.parametrize('modifier,fraction,notation', [
    (0, (1, 1), 'c2'), (1, (3, 2), 'c2.'),
    (2, (7, 4), 'c2:'), (3, (2, 3), 'c2;'),
])
def test_notated_lengths_preserve_dotted_and_triplet_ratios(modifier, fraction, notation):
    score = decode_ial(asset(bytes(((modifier << 6) | 0x10, 0x40, 0x0F))))
    assert score.events[0].duration_us == round(500000 * fraction[0] / fraction[1])
    assert score.notation() == notation


def test_absolute_timing_does_not_accumulate_triplet_rounding_error():
    score = decode_ial(asset(bytes((0xD0, 0x40, 0xD0, 0x42, 0xD0, 0x44, 0x0F))))
    assert score.duration_us == 1000000
    assert [e.start_us for e in score.events] == [0, 333333, 666667]
    assert [e.duration_us for e in score.events] == [333333, 333334, 333333]


def test_volume_change_is_retained_without_guessing_dsp_update_phase():
    score = decode_ial(asset(bytes((0x12, 0x40, 0x14, 0x42, 0x0F))))
    assert [e.volume_change for e in score.events] == [1, 2]
    assert score.notation() == 'c2+d2-'
    assert score.initial_volume == 7


@pytest.mark.parametrize('data,reason', [
    (b'.IAL', 'header'),
    (asset(b'\x10\x40\x0F')[:-1], 'length'),
    (asset(b'\x10'), 'Truncated'),
    (asset(b'\x2D\x0F'), 'preceding'),
    (asset(b'\x09\x0F'), 'control'),
    (asset(b'\x01\x00\x0F'), 'control'),
    (asset(b'\x0F\x10\x40'), 'boundary'),
    (asset(b'\x10\x40'), 'terminal'),
    (asset(b'\x10\x4C\x0F'), 'pitch'),
    (asset(b'\x10\x90\x0F'), 'octave'),
    (asset(b'\x10\x00\x0F'), 'zero-octave'),
    (asset(b'\x30\x40\x0F'), 'duration code'),
    (asset(b'\x16\x40\x0F'), 'volume-change'),
    (asset(b'\x10\x40\x0F', tempo=24), 'tempo'),
    (asset(b'\x10\x40\x0F', tempo=188), 'tempo'),
    (asset(b'\x10\x40\x0F', style=3), 'style'),
    (asset(b'\x10\x40\x0F')[:7] + b'\x10' + asset(b'\x10\x40\x0F')[8:], 'version/format'),
])
def test_unknown_or_malformed_ial_does_not_become_a_generic_success(data, reason):
    with pytest.raises(ValueError, match=reason):
        decode_ial(data)


def _native_export(raw, address, size):
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM
    from unicorn.arm_const import (UC_CPU_ARM_TI925T, UC_ARM_REG_SP, UC_ARM_REG_LR,
                                   UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
                                   UC_ARM_REG_R3, UC_ARM_REG_PC)
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    cpu.ctl_set_cpu_model(UC_CPU_ARM_TI925T)
    cpu.mem_map(0, 0x60000)
    cpu.mem_write(0, raw[0x507188:0x567188])
    cpu.mem_map(0x03000000, 0x200000)
    cpu.mem_map(0x00100000, 0x2000)
    cpu.mem_map(0x03A00000, 0x600000)
    cpu.mem_write(0x03A00000, raw)
    # Original memory-stream descriptor: outer pointer/mode, inner buffer/offset.
    cpu.mem_write(0x03000000, struct.pack('<II', 0x03000100, 0))
    cpu.mem_write(0x03000100, struct.pack('<II', address, 0))
    cpu.mem_write(0x03000010, struct.pack('<II', 0x03000200, 0))
    cpu.mem_write(0x03000200, struct.pack('<II', 0x03010000, 0))
    for register, value in ((UC_ARM_REG_R0, 0x03000000), (UC_ARM_REG_R1, size),
                            (UC_ARM_REG_R2, 0x03000010), (UC_ARM_REG_R3, 0x03000300),
                            (UC_ARM_REG_SP, 0x00101000), (UC_ARM_REG_LR, 0x00100001)):
        cpu.reg_write(register, value)
    cpu.mem_write(0x00101000, struct.pack('<I', 4096))  # Fifth native argument: capacity.
    cpu.emu_start(0x03C48C37, 0x00100000, count=200000)
    assert cpu.reg_read(UC_ARM_REG_PC) == 0x00100000
    assert cpu.reg_read(UC_ARM_REG_R0) == 0
    amount = int.from_bytes(cpu.mem_read(0x03000300, 2), 'little')
    assert 0 < amount <= 4096
    assert int.from_bytes(cpu.mem_read(0x03000104, 4), 'little') == size
    return bytes(cpu.mem_read(0x03010000, amount)).decode('ascii').replace('\r\n ', '')


@pytest.mark.parametrize('filename', [
    'Rendez-vous.IAL', 'Suspens.IAL', 'Cucaracha.IAL', 'Danse.IAL', 'Bip bip.IAL',
    'Ring.IAL', 'Ring2.IAL', 'Ring3.IAL', 'Film.IAL', 'Mozart.IAL',
])
def test_each_original_ial_agrees_with_unpatched_native_binary_to_imelody_exporter(original, filename):
    row = next(r for r in tool.inventory(original)['resources'] if r['filename'] == filename)
    data = tool._read(original, row['address'], row['bytes'])
    score = decode_ial(data)
    assert score.notation() == _native_export(original, row['address'], row['bytes'])
    assert score.initial_volume == 7
    assert score.events and score.duration_us > 0


def test_original_ial_header_tempo_is_decoded_by_original_sound_parser(original):
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM
    from unicorn.arm_const import (UC_CPU_ARM_TI925T, UC_ARM_REG_SP, UC_ARM_REG_LR,
                                   UC_ARM_REG_R0, UC_ARM_REG_PC)
    row = next(r for r in tool.inventory(original)['resources'] if r['filename'] == 'Ring2.IAL')
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    cpu.ctl_set_cpu_model(UC_CPU_ARM_TI925T)
    cpu.mem_map(0, 0x60000)
    cpu.mem_write(0, original[0x507188:0x567188])
    cpu.mem_map(0x03000000, 0x200000)
    cpu.mem_map(0x00100000, 0x2000)
    cpu.mem_map(0x03A00000, 0x250000)
    cpu.mem_write(0x03A00000, original[:0x250000])
    cpu.mem_write(0x0307EBDC, struct.pack('<I', row['address']))  # Sourcekind0/format0: IAL.
    cpu.reg_write(UC_ARM_REG_SP, 0x00101000)
    cpu.reg_write(UC_ARM_REG_LR, 0x00100001)
    cpu.emu_start(0x03C03F71, 0x00100000, count=10000)
    assert cpu.reg_read(UC_ARM_REG_PC) == 0x00100000 and cpu.reg_read(UC_ARM_REG_R0) == 0
    score = decode_ial(tool._read(original, row['address'], row['bytes']))
    assert int.from_bytes(cpu.mem_read(0x0307EBD0, 4), 'little') == score.tempo_bpm == 186
    assert int.from_bytes(cpu.mem_read(0x0307EBC8, 4), 'little') == row['bytes'] - 10
