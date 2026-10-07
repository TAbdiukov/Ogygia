"""Verify ROM instrument tables against the external original PC Suite converter.

Pure, bounded x86 lookup/voice-initialization and a one-sample impulse execute
in Unicorn. No host DLL is loaded, no reference C is compiled, and no firmware
or PCM file is exported. The manufacturer code is not the handset DSP ISA.
The manufacturer preview is independent evidence, not a shipping dependency.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))

from unicorn import Uc, UC_ARCH_X86, UC_MODE_32, UC_HOOK_CODE
from unicorn.x86_const import UC_X86_REG_EAX, UC_X86_REG_EIP, UC_X86_REG_ESP
from ot715.instrument_resources import (InstrumentResources, IMAGE_BASE,
    PERCUSSION_MAP_ADDRESS, PERCUSSION_DESCRIPTORS_ADDRESS)
from ot715.percussion_parameters import manufacturer_parameters, source_metadata, modal_parameters


CONVERTER_SHA256 = '73eb9c16b914cbed85e2cbe62adc5c9bb7670ca5529ac3915c50b3929e27d7a4'
CONVERTER_SOURCE_ID = 'alcatel-ot715-pc-suite-exportseq-2002'
FIRMWARE_SOURCE_ID = 'ot715-kk188451-original-image'


def inspect(firmware: bytes, converter: bytes) -> dict:
    instruments = InstrumentResources(firmware)
    if sha256(converter).hexdigest() != CONVERTER_SHA256:
        raise ValueError('Instrument evidence requires the exact original ExportSEQ.dll SHA256')
    anchors = [(0x1001D474, PERCUSSION_MAP_ADDRESS, 128),
               (0x1001D460, PERCUSSION_DESCRIPTORS_ADDRESS, 20),
               (0x1001D440, 0x03FEA69E, 32)]
    tables = []
    for dll_address, rom_address, size in anchors:
        original = converter[dll_address - 0x10000000:dll_address - 0x10000000 + size]
        native = firmware[rom_address - IMAGE_BASE:rom_address - IMAGE_BASE + size]
        if original != native:
            raise ValueError('The original converter and ROM instrument table differ')
        tables.append(dict(converter_address=dll_address, firmware_address=rom_address,
                           bytes=size, sha256=sha256(native).hexdigest(), byte_identical=True))

    converter_parameters = []
    for preset in (10, 11, 13, 15, 16):
        metadata = source_metadata(preset)
        start = metadata['converter_address'] - 0x10000000
        original = converter[start:start + metadata['parameter_bytes']]
        words = manufacturer_parameters(preset)
        if (original != struct.pack(f'<{len(words)}H', *words)
                or sha256(original).hexdigest() != metadata['parameter_sha256']):
            raise ValueError('Compact original converter parameters differ from the source')
        converter_parameters.append(dict(preset_id=preset, **metadata,
                                         converter_bytes_verified=True))

    vm = Uc(UC_ARCH_X86, UC_MODE_32)
    vm.mem_map(0x10000000, 0x140000)
    # This DLL's text/rdata/data file offsets equal their original RVAs.
    # Uninitialized data stays zero, as in the original PE image. Imports are
    # neither resolved nor stubbed: the admitted lookup calls no external code.
    vm.mem_write(0x10000000, converter[:0x2B000])
    context, stack, stop = 0x60000000, 0x7000F000, 0x71000000
    vm.mem_map(context, 0x1000)
    vm.mem_map(0x70000000, 0x10000)
    vm.mem_map(stop, 0x1000)
    vm.mem_write(stop, b'\xf4')
    vm.hook_add(UC_HOOK_CODE, lambda vm, pc, size, data: vm.emu_stop(), begin=stop, end=stop)
    vm.mem_write(context + 0x12, b'\xff\xff')  # Use original per-channel state.

    def lookup(channel: int, note: int) -> tuple[int, int]:
        vm.mem_write(stack, struct.pack('<4I', stop, context, channel, note))
        vm.reg_write(UC_X86_REG_ESP, stack)
        vm.emu_start(0x10004800, stop + 1, count=256)
        if vm.reg_read(UC_X86_REG_EIP) != stop:
            raise ValueError('Original note lookup exceeded its bounded instruction budget')
        pointer = vm.reg_read(UC_X86_REG_EAX)
        if not 0x1001D440 <= pointer <= 0x1001D472 or pointer & 1:
            raise ValueError('Original note lookup returned an unknown descriptor')
        return pointer, struct.unpack('<H', vm.mem_read(pointer, 2))[0]

    rows = []
    for note in range(128):
        pointer, descriptor = lookup(9, note)
        resolved = instruments.percussion(note)
        expected = instruments.descriptors[resolved.selector]
        if pointer != 0x1001D460 + 2 * resolved.selector or descriptor != expected:
            raise ValueError('Original executed lookup disagrees with the ROM resolution')
        rows.append(dict(note_selector=note, selector=resolved.selector,
                         preset_id=resolved.preset_id, engine=resolved.engine,
                         synthesis_pitch=resolved.synthesis_pitch, descriptor=descriptor,
                         converter_descriptor_address=pointer,
                         firmware_descriptor_address=resolved.descriptor_address))
    # Melodic program8 is a different family descriptor, with no kit routing.
    vm.mem_write(0x1002B8D2, struct.pack('<H', 0))
    pointer, descriptor = lookup(0, 81)
    if (pointer, descriptor) != (0x1001D440, 0x0100):
        raise ValueError('Original melodic state lookup differs')
    # Opcode3 stores family=packed_program>>3 in this word (variation is
    # separate at1002B8D0). Packed program8 therefore means family1.
    vm.mem_write(0x1002B8D2, struct.pack('<H', 1))
    pointer, descriptor = lookup(0, 81)
    if (pointer, descriptor) != (0x1001D442, 0x0101):
        raise ValueError('Original melodic program8 lookup differs')

    def original_call(address: int, *args: int) -> int:
        vm.mem_write(stack, struct.pack('<' + 'I' * (1 + len(args)), stop, *args))
        vm.reg_write(UC_X86_REG_ESP, stack)
        vm.emu_start(address, stop + 1, count=1_000_000)
        if vm.reg_read(UC_X86_REG_EIP) != stop:
            raise ValueError('Original voice function exceeded its bounded instruction budget')
        return vm.reg_read(UC_X86_REG_EAX) & 65535

    modal_initializers = []
    for preset, pitch in ((13, 57), (15, 83), (16, 90), (17, 101), (18, 61)):
        parameter_pointer = struct.unpack('<I', vm.mem_read(0x10022060 + preset * 4, 4))[0]
        parameters = (instruments.parameters[preset][1] if preset in instruments.parameters
                      else manufacturer_parameters(preset))
        modes = modal_parameters(parameters)
        vm.mem_write(context, struct.pack('<HH', 63, pitch) + bytes(0x1000 - 4))
        original_call(0x10001000, 8000, context, parameter_pointer)
        state = struct.unpack(f'<{5 + len(modes) * 5}h', vm.mem_read(context, (5 + len(modes) * 5) * 2))
        expected = tuple(amplitude * 2 * 63 >> 7 for _, amplitude, _ in modes)
        actual = state[5::5]
        if state[4] != len(modes) or actual != expected:
            raise ValueError('Original modal initializer disagrees with parameter conversion')
        modal_initializers.append(dict(preset_id=preset, pitch=pitch, velocity=63,
            modes=len(modes), original_initializer_address=0x10001000,
            initialized_amplitudes=list(actual), amplitudes_match=True,
            parameters_source=('firmware_observation' if preset in instruments.parameters
                               else 'manufacturer_converter_observation')))

    # Isolate one all-pole feedback step without copying manufacturer audio.
    # Muting the VM's excitation parameter leaves the historical output impulse.
    scratch = context + 0x800
    parameter_pointer = struct.unpack('<I', vm.mem_read(0x10022060 + 19 * 4, 4))[0]
    p = instruments.parameters[19][1]
    modified = p[:7] + (0,) + p[8:]
    vm.mem_write(context, struct.pack('<HH', 63, 0) + bytes(0x1000 - 4))
    vm.mem_write(scratch, struct.pack('<48H', *modified))
    original_call(0x10001de0, 0x1002ab1c)
    noise_basis = bytes(vm.mem_read(0x1002ab1c, 470))
    if noise_basis != struct.pack('<235h', *instruments.noise_basis):
        raise ValueError('Original noise initializer disagrees with the ROM basis')
    original_call(0x100028c0, 8000, context, scratch)
    before = struct.unpack('<HHH', vm.mem_read(context, 6))
    old_amplitude = (before[0] << 16) | before[1]
    first_count = (p[2] >> 6) & 63
    vm.mem_write(context + 18 + (first_count - 1) * 2, struct.pack('<h', 1000))
    original_call(0x10002c10, 1, 8000, context, scratch, 1, context + 0x700)
    output = struct.unpack('<h', vm.mem_read(context + 0x700, 2))[0]
    after = struct.unpack('<HH', vm.mem_read(context, 4))
    new_amplitude = (after[0] << 16) | after[1]
    expected_amplitude = old_amplitude - ((2 * (old_amplitude >> 16) * p[3]) >> 4)
    if output != 60 or new_amplitude != expected_amplitude:
        raise ValueError(f'Original all-pole impulse or fixed-point envelope differs: '
                         f'output={output}, amplitude={new_amplitude}, expected={expected_amplitude}')
    all_pole_impulse = dict(preset_id=19, original_render_address=0x10002c10,
        manufacturer_parameter_pointer=parameter_pointer,
        historical_output=1000, first_signed_coefficient=-7868,
        feedback_shift=-2, output=output, exact_output_match=True,
        fixed_point_envelope_match=True, old_amplitude=old_amplitude,
        new_amplitude=new_amplitude,
        float_envelope_factor='1-stage_coefficient/524288',
        vm_parameter_change='excitation gain zero; original coefficients unchanged')
    return dict(classification='manufacturer_converter_observation and firmware_observation',
        converter_source_id=CONVERTER_SOURCE_ID, converter_sha256=CONVERTER_SHA256,
        firmware_source_id=FIRMWARE_SOURCE_ID, firmware_sha256=sha256(firmware).hexdigest(),
        original_lookup_entry=0x10004800, original_lookup_executed=True,
        original_dsp_executed=False, instruction_limit_per_lookup=256,
        all_128_lookups_match=True, tables=tables, note_resolutions=rows,
        converter_parameters=converter_parameters,
        modal_initializers=modal_initializers, all_pole_impulse=all_pole_impulse,
        original_noise_basis_initialized=True,
        generated_noise_basis_sha256=sha256(noise_basis).hexdigest(),
        original_modal_initializer_executed=True, original_all_pole_step_executed=True,
        instruction_limit_per_voice_function=1_000_000,
        program8_descriptor=descriptor, program8_descriptor_address=pointer,
        caveat='Mapping is original; the converter alone does not establish handset PCM or DSP architecture.')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--firmware', required=True, type=Path)
    parser.add_argument('--original-converter', required=True, type=Path)
    parser.add_argument('--report', required=True, type=Path)
    args = parser.parse_args(argv)
    if args.report.resolve() in (args.firmware.resolve(), args.original_converter.resolve()):
        parser.error('Report cannot replace an evidence input')
    report = inspect(args.firmware.read_bytes(), args.original_converter.read_bytes())
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({key: report[key] for key in ('all_128_lookups_match',
        'original_lookup_executed', 'original_modal_initializer_executed',
        'original_all_pole_step_executed', 'original_noise_basis_initialized',
        'original_dsp_executed')}))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
