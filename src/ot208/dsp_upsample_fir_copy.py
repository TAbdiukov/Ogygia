"""Capture one native MCU FIR-configuration copy, without executing the DSP.

The exact external image supplies the words. No general DSP memory map,
readback, acknowledgement, completion, output sample or IRQ is provided.
"""
import hashlib
import struct

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256


DESTINATION = 0x681073B4
SOURCE = 0x0823707E
WORD_COUNT = 16
STORE_PC = 0x080D97C4
LOOP_EXIT_PC = 0x080D97CC
COPY_CODE = (0x080D97B4, 0x40)
CALLER_CODE = (0x0818807E, 0x1C)
CALLER_RETURN = 0x08188097
FRAME_SP = 0x27F94


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 native upsampling FIR copy: ' + detail)


class DSPUpsampleFIRCopy:
    def __init__(self, firmware_data, *, memory_read, registers, enabled=False):
        if type(enabled) is not bool:
            raise ValueError('DSP upsampling FIR-copy capture enable must be boolean')
        if not isinstance(firmware_data, (bytes, bytearray, memoryview)):
            raise ValueError('DSP upsampling FIR-copy capture requires the external unlocked image')
        self._image = bytes(firmware_data)
        if len(self._image) != 0x400000 or hashlib.sha256(self._image).hexdigest() != UNLOCKED_IMAGE_SHA256:
            raise ValueError('DSP upsampling FIR-copy capture unlocked image identity mismatch')
        if not callable(memory_read) or not callable(registers):
            raise ValueError('DSP upsampling FIR-copy capture requires ordinary memory/register callbacks')
        self.enabled, self._read, self._regs = enabled, memory_read, registers
        offset = SOURCE - 0x08000000
        self._source = self._image[offset:offset + 2 * WORD_COUNT]
        self._writes = []

    @property
    def sequence_pending(self):
        return False

    def _ordinary(self, address, size):
        _guard(type(address) is int and type(size) is int and size > 0 and any(
            start <= address < address + size <= end for start, end in (
                (0, 0x100000), (0x08000000, 0x08400000), (0x40000000, 0x4000A000))),
            'guard source is outside bounded ordinary memory')
        data = self._read(address, size)
        _guard(isinstance(data, (bytes, bytearray, memoryview)) and len(data) == size,
               'ordinary-memory provenance is incomplete')
        return bytes(data)

    def _context(self, index, value, sp):
        expected = {0: WORD_COUNT - 1 - index, 1: SOURCE + 2 * (index + 1),
            2: DESTINATION + 2 * index, 3: value, 4: 64, 5: 2,
            13: FRAME_SP, 14: CALLER_RETURN, 15: STORE_PC}
        _guard(type(sp) is int and sp == FRAME_SP and all(
            type(self._regs(register)) is int and self._regs(register) == word
            for register, word in expected.items()),
            'native loop operands, bounded index or actual caller arguments(2,64) changed')
        _guard(self._ordinary(FRAME_SP, 16) == struct.pack('<4I', 0x6B634, 0, 0, CALLER_RETURN)
               and self._ordinary(FRAME_SP + 0x1C, 4) == struct.pack('<I', 0x0816CC6D)
               and self._ordinary(FRAME_SP + 0x28, 8) == struct.pack('<2I', 0x0813D2F9, 0x0813D36D),
               'captured MED caller frame/return provenance changed')
        for address, size in (COPY_CODE, CALLER_CODE, (SOURCE, len(self._source))):
            offset = address - 0x08000000
            _guard(self._ordinary(address, size) == self._image[offset:offset + size],
                   'live native copy/caller/source bytes differ from the external image')

    def write_override(self, address, width, value, *, pc, sp=None):
        if not self.enabled:
            return False
        owned = type(address) is int and DESTINATION <= address < DESTINATION + 2 * WORD_COUNT
        if pc != STORE_PC and not owned:
            return False
        index = len(self._writes)
        _guard(index < WORD_COUNT, 'the single native sixteen-word copy is already captured; repetition is unsupported')
        expected = int.from_bytes(self._source[2 * index:2 * index + 2], 'little')
        _guard(type(address) is int and address == DESTINATION + 2 * index
               and type(width) is int and width == 2 and type(value) is int and value == expected
               and type(pc) is int and pc == STORE_PC,
               'only the exact ordered native halfword address/width/value/PC is admitted')
        self._context(index, expected, sp)
        self._writes.append(dict(index=index, address=address, width=width, value=value, pc=pc))
        return True

    def read_override(self, address, width, *, pc=None, sp=None, r2=None):
        return None

    def snapshot(self):
        return dict(enabled=self.enabled, firmware_sha256=UNLOCKED_IMAGE_SHA256,
            classification='CONFIRMED MCU-authored bounded configuration copy; matching family source identifies upsampling FIR',
            scope='one16-halfword native copy only; no general6810 memory map or DSP execution',
            source_address=SOURCE, source_size=len(self._source),
            source_sha256=hashlib.sha256(self._source).hexdigest(),
            destination_start=DESTINATION, destination_end_exclusive=DESTINATION + 2 * WORD_COUNT,
            copy_store_pc=STORE_PC, native_caller_arguments=[2, 64], frame_sp=FRAME_SP,
            captured_halfwords=len(self._writes), mcu_copy_stores_complete=len(self._writes) == WORD_COUNT,
            captured_writes=[dict(record) for record in self._writes], sequence_pending=False,
            physical_dsp_memory_readback='UNKNOWN; no reads supplied',
            dsp_execution_outputs_acknowledgements_completion_irqs='unsupported; MCU copy completion is not DSP completion',
            repeated_invocations='unsupported')

    def trace_snapshot(self):
        return self.snapshot()
