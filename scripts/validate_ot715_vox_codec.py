"""Compare independent VOX PCM with the external original PC Suite preview.

The original converter executes only in a bounded, memory-only x86 Unicorn VM.
No original DLL is loaded into the host, compiled, copied to runtime paths or
distributed. Reports contain hashes/counts; encoded audio and PCM stay external.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))

from unicorn import Uc, UC_ARCH_X86, UC_MODE_32, UC_HOOK_CODE
from unicorn.x86_const import UC_X86_REG_EIP, UC_X86_REG_ESP
from ot715.vox_resources import VoxResources, _frames
from ot715.vox_codec import decode, ENGINE_POLICY, PACKING

CONVERTER_SHA256 = '3b063016c22523b79f28749f6d4d242773f4e8979802c2fadfee76e0fa26299a'


class OriginalPreview:
    """Precisely identified HR preview functions in the original external DLL."""
    CONTEXT = 0x60000000
    STOP = 0x71000000

    def __init__(self, original):
        if hashlib.sha256(original).hexdigest() != CONVERTER_SHA256:
            raise ValueError('Original preview requires the exact OT-715 CD ExportVox.dll SHA256')
        self.vm = Uc(UC_ARCH_X86, UC_MODE_32)
        self.vm.mem_map(0x10000000, 0x80000)
        # Identified .text/.rdata/.data map at their original ImageBase;
        # the remaining .data/BSS is zero, with no host DLL import resolution.
        self.vm.mem_write(0x10000000, original[:0x64000])
        self.vm.mem_map(self.CONTEXT, 0x10000)
        self.vm.mem_map(0x70000000, 0x10000)
        self.vm.mem_map(self.STOP, 0x1000)
        self.vm.mem_write(self.STOP, b'\xF4')
        self.vm.hook_add(UC_HOOK_CODE, self._returned, begin=self.STOP, end=self.STOP)

    def _returned(self, vm, pc, size, user):
        vm.emu_stop()

    def _call(self, address):
        stack = 0x7000F000
        self.vm.mem_write(stack, struct.pack('<II', self.STOP, self.CONTEXT))
        self.vm.reg_write(UC_X86_REG_ESP, stack)
        self.vm.emu_start(address, self.STOP + 1, count=20_000_000)
        if self.vm.reg_read(UC_X86_REG_EIP) != self.STOP:
            raise ValueError('Original preview exceeded its bounded instruction budget')

    def decode(self, frames, flags):
        if not frames or len(frames) != len(flags):
            raise ValueError('Original preview frame/flag extent differs')
        self._call(0x10023BA0)  # Original HR decoder reset.
        self.vm.mem_write(0x1005F294, b'\x01\0\0\0')  # Original home-state flag.
        pcm = bytearray()
        for frame, flag in zip(frames, flags):
            if len(frame) != 14 or flag not in (0x0200, 0x4200):
                raise ValueError('Original preview comparison admits only proven HR good-speech frames')
            self.vm.mem_write(self.CONTEXT, bytes(0x180))
            self.vm.mem_write(self.CONTEXT + 0x148, b'\x90\x09' + frame + bytes(2))
            # Original file-reader reconstructs codec2 into bits3..6,
            # and trailer bit14 into internal TAF bit1; BFI/UFI are zero.
            self.vm.mem_write(self.CONTEXT + 0x16C, struct.pack('<H', 0x10 | ((flag >> 14) & 1) * 2))
            self._call(0x10023A10)
            pcm.extend(self.vm.mem_read(self.CONTEXT + 8, 320))
        return bytes(pcm)


def compare(firmware, converter):
    resources = VoxResources(firmware)
    preview = OriginalPreview(converter)
    rows = []
    for resource in resources.resources:
        _,_,frames,flags = _frames(resource.data)
        original = preview.decode(frames, flags)
        independent = decode(frames, flags)
        rows.append(dict(filename=resource.filename, game_slot=resource.game_slot,
                         frames=len(frames), samples=independent.sample_count,
                         bit_identical=original == independent.pcm,
                         original_pcm_sha256=hashlib.sha256(original).hexdigest(),
                         independent_pcm_sha256=hashlib.sha256(independent.pcm).hexdigest()))
    return dict(classification='VERIFIED OBSERVATION: original external PC Suite preview comparison',
                firmware_sha256=hashlib.sha256(firmware).hexdigest(),
                converter_sha256=CONVERTER_SHA256, engine_policy=ENGINE_POLICY, packing=PACKING,
                sample_rate=8000, samples_per_frame=160, original_dsp_execution=False,
                all_identical=all(row['bit_identical'] for row in rows),
                clips=len(rows), frames=sum(row['frames'] for row in rows), results=rows)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--firmware', type=Path, required=True)
    parser.add_argument('--original-converter', type=Path, required=True,
                        help='external original CD Content_Manager_Plugins/ExportVox.dll')
    parser.add_argument('--report', type=Path, required=True,
                        help='private metadata-only report path, normally under ignored artifacts/')
    args = parser.parse_args(argv)
    report = compare(args.firmware.read_bytes(), args.original_converter.read_bytes())
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps({key: report[key] for key in ('all_identical','clips','frames','sample_rate')}))
    return 0 if report['all_identical'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
