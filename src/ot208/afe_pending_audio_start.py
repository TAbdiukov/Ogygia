"""Capture one MCU audio-start request, without executing the AFE engine.

The shared word records the authored request, not a physical readback. AAFEON
starts an unimplemented reset/sample/interrupt engine, so operation reads and
all future stop/restart sequences remain diagnostic.
"""
import hashlib
import struct

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256
from .dsp_upsample_fir_copy import DESTINATION, SOURCE, STORE_PC, WORD_COUNT


OPERATION = 0x80400020
CONFIGURATION = 0x80400024
START_PC = 0x081845A2
CONFIG_READ_PC = 0x081845A4
CONFIG_WRITE_PC = 0x081845B0
RETURN_PC = 0x08184B36
FRAME_SP = 0x40005C14
CODE_WINDOWS = ((0x0818458C, 0x34), (0x08184AF8, 0x40), (0x080D9740, 0x54),
                (0x080D97CC, 0x2C))


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 pending AFE audio start: ' + detail)


class AFEPendingAudioStart:
    def __init__(self, firmware_data, backing_dict, *, memory_read, registers,
                 fir_snapshot, enabled=False):
        if type(enabled) is not bool:
            raise ValueError('AFE pending audio-start capture enable must be boolean')
        if not isinstance(firmware_data, (bytes, bytearray, memoryview)):
            raise ValueError('AFE pending audio start requires the external unlocked image')
        self._image = bytes(firmware_data)
        if len(self._image) != 0x400000 or hashlib.sha256(self._image).hexdigest() != UNLOCKED_IMAGE_SHA256:
            raise ValueError('AFE pending audio-start unlocked image identity mismatch')
        if not isinstance(backing_dict, dict) or not all(callable(callback) for callback in
                (memory_read, registers, fir_snapshot)):
            raise ValueError('AFE pending audio start requires shared configuration and native provenance callbacks')
        self.enabled, self.backing = enabled, backing_dict
        self._read, self._regs, self._fir = memory_read, registers, fir_snapshot
        self._start = self._config_read = self._config_write = None

    @property
    def sequence_pending(self):
        return False  # No opaque CPU value or instruction retirement is used.

    def _ordinary(self, address, size):
        _guard(type(address) is int and type(size) is int and size > 0 and any(
            start <= address < address + size <= end for start, end in (
                (0, 0x100000), (0x08000000, 0x08400000), (0x40000000, 0x4000A000))),
            'guard source is outside bounded ordinary memory')
        data = self._read(address, size)
        _guard(isinstance(data, (bytes, bytearray, memoryview)) and len(data) == size,
               'ordinary-memory provenance is incomplete')
        return bytes(data)

    def _context(self, pc, sp, *, r0, r2):
        expected = {0: r0, 1: OPERATION, 2: r2, 3: 1, 4: 0, 5: 2, 6: 64, 7: 64,
                    13: FRAME_SP, 14: RETURN_PC | 1, 15: pc}
        _guard(type(sp) is int and sp == FRAME_SP and all(
            type(self._regs(register)) is int and self._regs(register) == value
            for register, value in expected.items()),
            'native helper operands, type2/sampling-code0040 arguments or caller changed')
        _guard(self._ordinary(0x45BAC, 24) == struct.pack('<6I', 0, 0, 1, 1, 0x08184AF9, 0x20040)
               and self._ordinary(0x45B78, 1) == b'\0',
               'the first native audio request is not currently dequeued by its CPU callback')
        _guard(self._ordinary(FRAME_SP + 0x14, 20) == struct.pack('<5I',
                0x45BAC, 1, 0x580002A4, 0, 0x080D977F),
               'the copied-frame audio dispatcher/callback return changed')
        for address, size in CODE_WINDOWS:
            offset = address - 0x08000000
            _guard(self._ordinary(address, size) == self._image[offset:offset + size],
                   'live clock helper, caller, dispatcher or original enqueue code changed')
        state = self._fir()
        _guard(isinstance(state, dict) and state.get('enabled') is True
               and state.get('firmware_sha256') == UNLOCKED_IMAGE_SHA256
               and type(state.get('captured_halfwords')) is int and state['captured_halfwords'] == WORD_COUNT
               and state.get('mcu_copy_stores_complete') is True,
               'the actual preceding sixteen-word MCU FIR copy is not complete')
        writes = state.get('captured_writes')
        _guard(isinstance(writes, list) and len(writes) == WORD_COUNT,
               'the preceding FIR-copy output history is incomplete')
        for index, record in enumerate(writes):
            offset = SOURCE - 0x08000000 + 2 * index
            expected_record = dict(index=index, address=DESTINATION + 2 * index, width=2,
                value=int.from_bytes(self._image[offset:offset + 2], 'little'), pc=STORE_PC)
            _guard(isinstance(record, dict) and record == expected_record and all(
                type(record.get(key)) is int for key in expected_record),
                'the preceding FIR-copy output payload/order changed')
        _guard(type(self.backing.get(0x80400000)) is int and self.backing[0x80400000] == 0
               and type(self.backing.get(CONFIGURATION)) is int and self.backing[CONFIGURATION] == 0x900,
               'voice control or retained dither/BYPASS10 configuration changed')

    def read_override(self, address, width, *, pc, sp=None, r2=None):
        if self._start is None:
            return None
        if address == OPERATION:
            _guard(False, 'physical operation readback/reset/engine completion remains UNKNOWN after the request')
        if address != CONFIGURATION:
            return None
        if self._config_write is not None:
            # The first helper's receipt is complete. CON1 remains an ordinary
            # R/W configuration latch for other native users; it is not an
            # operation-status reply owned forever by this request token.
            return None
        _guard(self.enabled and type(address) is int and type(width) is int and width == 2 and type(pc) is int
               and pc == CONFIG_READ_PC and self._config_read is None and self._config_write is None,
               'only the single following native configuration read belongs to this request token')
        self._context(pc, sp, r0=0, r2=1)
        _guard(type(self.backing.get(OPERATION)) is int and self.backing[OPERATION] == 1,
               'the pending MCU start request was overwritten')
        self._config_read = dict(address=address, width=width, value=0x900, pc=pc)
        return 0x900  # Established MCU-authored R/W configuration, never operation status.

    def write_override(self, address, width, value, *, pc, sp=None):
        if self._start is not None:
            if address == OPERATION:
                _guard(False, 'a future stop/restart/request overwrite is unsupported while the engine is pending')
            if address == CONFIGURATION and self._config_write is not None:
                return False  # Preserve the receipt; delegate later CON1 writes.
            if address != CONFIGURATION and pc != CONFIG_WRITE_PC:
                return False
            _guard(self.enabled and type(address) is int and address == CONFIGURATION
                   and type(width) is int and width == 2 and type(value) is int and value == 0x900
                   and type(pc) is int and pc == CONFIG_WRITE_PC
                   and self._config_read is not None and self._config_write is None,
                   'only the single unchanged native configuration reassert belongs to this request token')
            self._context(pc, sp, r0=0x900, r2=0x900)
            _guard(type(self.backing.get(OPERATION)) is int and self.backing[OPERATION] == 1,
                   'the pending MCU start request was overwritten')
            self._config_write = dict(address=address, width=width, value=value, pc=pc)
            self.backing[CONFIGURATION] = value
            return True
        if not self.enabled:
            return False
        if pc != START_PC and (address != OPERATION or value == 0):
            return False  # Existing passive initialization remains owned by AFEConfiguration.
        _guard(type(address) is int and address == OPERATION and type(width) is int and width == 2
               and type(value) is int and value == 1 and type(pc) is int and pc == START_PC,
               'only the exact first native halfword operation request is captured')
        self._context(pc, sp, r0=0, r2=1)
        _guard(type(self.backing.get(OPERATION)) is int and self.backing[OPERATION] == 0,
               'audio operation must be known off before the first request')
        self._start = dict(address=address, width=width, value=value, pc=pc)
        self.backing[OPERATION] = value  # MCU request only; never falsely retain known-off zero.
        return True

    def snapshot(self):
        return dict(enabled=self.enabled, firmware_sha256=UNLOCKED_IMAGE_SHA256,
            classification='CONFIRMED MCU-authored start request; physical AFE engine behavior UNKNOWN',
            scope='one native audio-clock start plus its following unchanged900 configuration reassert',
            mcu_start_requests=int(self._start is not None), pending_engine_request=self._start is not None,
            mcu_configuration_reads=int(self._config_read is not None),
            mcu_configuration_reasserts=int(self._config_write is not None),
            captured_start=dict(self._start) if self._start else None,
            captured_configuration_read=dict(self._config_read) if self._config_read else None,
            captured_configuration_reassert=dict(self._config_write) if self._config_write else None,
            shared_operation_bus_word=self.backing.get(OPERATION),
            physical_operation_readback_reset_completion='UNKNOWN; diagnostic after request',
            dsp_samples_audio_interrupts_mcu_irqs='unimplemented; none generated',
            dsp_playback_acknowledgement_5800041c='UNKNOWN; request1 does not establish response2',
            future_stop_restart_readback='unsupported', sequence_pending=False)

    def trace_snapshot(self):
        return self.snapshot()
