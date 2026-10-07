"""Read original OT-715 channel-9 instrument selectors from external firmware.

The manufacturer's ExportSEQ.dll routine10004800 maps channel9 note numbers
through a paired-byte selector table and a ten-entry descriptor table. Both
tables occur byte-identically in the supplied image at03FEA1C0/03FEA3F4.
The channel9 branch assigns the descriptor's fixed pitch; melodic programs
use a separate table and retain their requested pitch. No General MIDI kit,
ringtone title, acoustic recording or manufacturer DLL is a runtime input.
See ot715-rom-percussion-selection.md for source identity and limitations.
"""
from __future__ import annotations

from dataclasses import replace
from hashlib import sha256
import struct

from .sequence import SequenceInstrument, SequenceNote


EXPECTED_SHA256 = '00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462'
IMAGE_BASE = 0x03A00000
PERCUSSION_MAP_ADDRESS = 0x03FEA1C0
PERCUSSION_DESCRIPTORS_ADDRESS = 0x03FEA3F4
NOISE_BASIS_ADDRESS = 0x03FEA470
NOISE_BASIS_SHA256 = '92050b8f98f023a39cc843c844430f034d5c0181f36a3677fb720162ec0f54da'
INSTRUMENT_RESOLUTION_POLICY = 'mseq-rom-channel9-map-v1'
# These bounded blocks have independent manufacturer-converter anchors.
# Preset17's second word differs in that converter; retain the actual ROM word.
# Other presets have no established parameter address and stay explicit unknowns.
ROM_PRESETS = {17: (0x03FEA3C4, 28), 18: (0x03FEA240, 108), 19: (0x03FEA2AC, 96)}


class InstrumentResources:
    """The supported firmware's original kit0 note map and descriptors."""

    def __init__(self, raw: bytes):
        if not isinstance(raw, bytes) or sha256(raw).hexdigest() != EXPECTED_SHA256:
            raise ValueError('OT715 instrument resolution requires the exact original image SHA256')
        start = PERCUSSION_MAP_ADDRESS - IMAGE_BASE
        self.note_map = raw[start:start + 128]
        start = PERCUSSION_DESCRIPTORS_ADDRESS - IMAGE_BASE
        self.descriptors = struct.unpack('<10H', raw[start:start + 20])
        if len(self.note_map) != 128 or any(value >= 10 for value in self.note_map):
            raise ValueError('OT715 original percussion note selector exceeds its descriptor table')
        self.parameters = {
            preset: (address, struct.unpack(f'<{size // 2}H',
                raw[address - IMAGE_BASE:address - IMAGE_BASE + size]))
            for preset, (address, size) in ROM_PRESETS.items()}
        noise = raw[NOISE_BASIS_ADDRESS - IMAGE_BASE:NOISE_BASIS_ADDRESS - IMAGE_BASE + 470]
        if sha256(noise).hexdigest() != NOISE_BASIS_SHA256:
            raise ValueError('OT715 original noise basis identity differs')
        self.noise_basis = struct.unpack('<235h', noise)

    def percussion(self, pitch: int) -> SequenceInstrument:
        if type(pitch) is not int or not 0 <= pitch <= 127:
            raise ValueError('OT715 percussion lookup requires an original seven-bit note selector')
        # Original10004848 tests the low note bit: even uses the high byte
        # of its u16 pair, odd the low byte. Firmware byte order is preserved.
        selector = self.note_map[pitch ^ 1]
        descriptor = self.descriptors[selector]
        preset = descriptor & 0x7f
        engine = (descriptor >> 7) & 3
        parameter_address, parameters = self.parameters.get(preset, (None, ()))
        return SequenceInstrument('rom_percussion', selector, preset,
                                  engine, descriptor >> 9,
                                  PERCUSSION_DESCRIPTORS_ADDRESS + selector * 2,
                                  PERCUSSION_MAP_ADDRESS + (pitch ^ 1),
                                  parameter_address, parameters,
                                  self.noise_basis if engine == 3 else ())

    def resolve(self, note: SequenceNote) -> SequenceNote:
        """Apply the original channel dispatch without changing command state."""
        if not isinstance(note, SequenceNote):
            raise ValueError('OT715 instrument resolution requires a decoded note')
        if note.channel != 9:
            return note
        return replace(note, instrument=self.percussion(note.pitch))
