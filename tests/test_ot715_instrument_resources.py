"""Original channel9 table routing; no acoustic capture or DLL runtime fixture."""
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
import os
import struct

import pytest

from ot715.instrument_resources import (InstrumentResources, PERCUSSION_MAP_ADDRESS,
    PERCUSSION_DESCRIPTORS_ADDRESS, NOISE_BASIS_ADDRESS, NOISE_BASIS_SHA256)
from ot715.melody_resources import MelodyResources, _approximate_score
from ot715.sequence import SequenceNote
from ot715.percussion_parameters import modal_parameters


@pytest.fixture(scope='module')
def raw():
    filename = os.environ.get('OT715_FIRMWARE')
    if not filename:
        pytest.skip('Set OT715_FIRMWARE to the external original OT-715 raw image')
    return Path(filename).read_bytes()


@pytest.mark.parametrize('note,selector,preset,engine,pitch', [
    (36, 8, 18, 2, 61), (37, 1, 11, 3, 0), (38, 9, 19, 3, 0),
    (42, 1, 11, 3, 0), (46, 1, 11, 3, 0), (47, 3, 13, 2, 57),
    (49, 0, 10, 3, 12), (67, 6, 16, 2, 90), (68, 5, 15, 2, 83),
    (80, 7, 17, 2, 101), (81, 7, 17, 2, 101),
])
def test_original_note_pairs_select_original_descriptors(raw, note, selector, preset, engine, pitch):
    resolved = InstrumentResources(raw).percussion(note)
    assert (resolved.kind, resolved.selector, resolved.preset_id, resolved.engine,
            resolved.synthesis_pitch) == ('rom_percussion', selector, preset, engine, pitch)
    assert resolved.map_address == PERCUSSION_MAP_ADDRESS + (note ^ 1)
    assert resolved.descriptor_address == PERCUSSION_DESCRIPTORS_ADDRESS + 2 * selector


@pytest.mark.parametrize('pitch', [-1, 128, True, 49.0, None])
def test_invalid_note_selector_is_not_masked_or_silently_fallback(raw, pitch):
    with pytest.raises(ValueError, match='seven-bit'):
        InstrumentResources(raw).percussion(pitch)


def test_instrument_source_requires_exact_external_image(raw):
    for invalid in (b'', bytearray(raw), raw[:-1], raw[:32] + b'\xff' + raw[33:]):
        with pytest.raises(ValueError, match='SHA256'):
            InstrumentResources(invalid)


@pytest.mark.parametrize('note,address,size', [(81, 0x03FEA3C4, 28),
                                             (36, 0x03FEA240, 108), (38, 0x03FEA2AC, 96)])
def test_proven_preset_parameters_are_read_from_rom_without_substitution(raw, note, address, size):
    resolved = InstrumentResources(raw).percussion(note)
    assert resolved.parameter_address == address
    assert struct.pack(f'<{len(resolved.parameters)}H', *resolved.parameters) == (
        raw[address - 0x03A00000:address - 0x03A00000 + size])
    if note == 81:
        assert resolved.parameters[1] == 0x09f1  # Preserve ROM/CD difference.


@pytest.mark.parametrize('note', [37, 47, 49, 67, 68])
def test_missing_preset_parameter_identity_is_explicit(raw, note):
    resolved = InstrumentResources(raw).percussion(note)
    assert resolved.parameter_address is None and resolved.parameters == ()


@pytest.mark.parametrize('filename,note,preset', [('Ding.SEQ', 81, 17), ('Claps.SEQ', 49, 10)])
def test_external_effects_keep_commands_and_use_authentic_kit_identity(raw, filename, note, preset):
    catalogue = MelodyResources(raw)
    resource = next(value for value in catalogue.resources if value.filename == filename)
    descriptor = resource.source.to_bytes(4, 'little') + bytes((1, 1, 0, 2, 255, 255, 1, 0))
    plan = catalogue.plan(descriptor, approximate=True)
    decoded, _ = _approximate_score(plan.source_body, plan.tick_microseconds)
    assert plan.programs == () and plan.source_body == plan.section_data[:-2] + plan.section_data
    assert [(value.pitch, value.channel, value.program) for value in plan.score.notes] == [
        (value.pitch, value.channel, value.program) for value in decoded.notes]
    assert all(value.pitch == note and value.instrument.preset_id == preset for value in plan.score.notes)
    assert replace(plan.score, notes=tuple(replace(value, instrument=None) for value in plan.score.notes)) == decoded
    assert not any(control.opcode == 3 for control in plan.score.controls)


def test_explicit_channel9_program_cannot_redirect_its_note_map(raw):
    original, _ = _approximate_score(struct.pack('<5H', (127 << 9) | (9 << 5) | 3,
        (80 << 9) | (9 << 5) | 4, (81 << 9) | (9 << 5) | 2, (50 << 6) | 55, 0x01fe), 1000)
    value = original.notes[0]
    resolved = InstrumentResources(raw).resolve(value)
    assert resolved.program == 127 and resolved.pitch == 81
    assert resolved.instrument.preset_id == 17 and resolved.instrument.synthesis_pitch == 101


def test_melodic_program8_is_not_redirected_to_note_specific_kit(raw):
    original = SequenceNote(0, 81, 8, 80, 55, 0, 50)
    assert InstrumentResources(raw).resolve(original) is original
    assert original.instrument is None and original.pitch == 81 and original.program == 8


@pytest.mark.parametrize('pitch', [37, 38, 49])
def test_noise_engines_use_only_authentic_shared_rom_basis(raw, pitch):
    resolved = InstrumentResources(raw).percussion(pitch)
    assert resolved.engine == 3 and len(resolved.noise_basis) == 235
    packed = struct.pack('<235h', *resolved.noise_basis)
    assert packed == raw[NOISE_BASIS_ADDRESS - 0x03A00000:NOISE_BASIS_ADDRESS - 0x03A00000 + 470]
    assert sha256(packed).hexdigest() == NOISE_BASIS_SHA256
    assert InstrumentResources(raw).percussion(81).noise_basis == ()


def test_rom_modal_blocks_decode_original_variable_mode_layout(raw):
    resources = InstrumentResources(raw)
    ding = modal_parameters(resources.percussion(81).parameters)
    assert len(ding) == 4
    assert tuple(value[0] for value in ding) == (1., 1125 / 1024, 1296 / 1024, 1337 / 1024)
    assert tuple(value[1] for value in ding) == (704, -13248, 5056, -14464)
    low = modal_parameters(resources.percussion(36).parameters)
    assert len(low) == 22
    assert tuple(value[0] for value in low[:8]) == (1., 2., 7., 8., 9., 10., 11., 12.)
    assert tuple(value[0] for value in low[8:11]) == (96 / 1024, 262 / 1024, 504 / 1024)
