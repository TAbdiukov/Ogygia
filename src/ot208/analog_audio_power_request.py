"""Capture one queued MCU analog-audio power request; no analog execution.

Primary low-five control fields are R/W, but full-word physical readback and
reserved lanes are not established. No stabilization, samples or IRQ is given.
"""
import hashlib
import struct

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256


PORT = 0x80500208
STORE_PC = 0x080D8EAA
RETURN_PC = 0x080D9784
FRAME_SP = 0x40005C14
CODE_WINDOWS = ((0x080D8E20, 0x104), (0x080D9650, 0x164), (0x08184AF8, 0x10C))


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 pending analog audio power request: ' + detail)


class AnalogAudioPowerRequest:
    def __init__(self, firmware_data, backing_dict, *, memory_read, registers,
                 afe_start_snapshot, vbi_snapshot, enabled=False):
        if type(enabled) is not bool:
            raise ValueError('Analog audio power-request capture enable must be boolean')
        if not isinstance(firmware_data, (bytes, bytearray, memoryview)):
            raise ValueError('Analog audio power request requires the external unlocked image')
        self._image = bytes(firmware_data)
        if len(self._image) != 0x400000 or hashlib.sha256(self._image).hexdigest() != UNLOCKED_IMAGE_SHA256:
            raise ValueError('Analog audio power-request unlocked image identity mismatch')
        if not isinstance(backing_dict, dict) or not all(callable(callback) for callback in
                (memory_read, registers, afe_start_snapshot, vbi_snapshot)):
            raise ValueError('Analog audio power request requires shared AFE and native provenance callbacks')
        self.enabled, self.backing = enabled, backing_dict
        self._read, self._regs, self._afe, self._vbi = memory_read, registers, afe_start_snapshot, vbi_snapshot
        self._request = None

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

    def _proof(self, sp):
        expected = {0: 0xFF, 1: PORT, 3: FRAME_SP, 4: 0x45B24, 5: 0x45B64, 6: 0,
                    13: FRAME_SP, 14: RETURN_PC | 1, 15: STORE_PC}
        _guard(type(sp) is int and sp == FRAME_SP and all(
            type(self._regs(register)) is int and self._regs(register) == value
            for register, value in expected.items()),
            'native queued-write operands, manager base or caller frame changed')
        _guard(self._ordinary(0x45B7C, 16) == struct.pack('<4I', 1, 1, PORT, 0xFF)
               and self._ordinary(FRAME_SP + 0x10, 8) == struct.pack('<2I', PORT, 0xFF),
               'the exact first queued address/value has not been consumed and copied to the native frame')
        _guard(self._ordinary(FRAME_SP + 0x18, 16) == struct.pack('<4I',
                    0x45BAC, 1, 0x580002A4, RETURN_PC | 1),
               'the native audio-manager caller saved frame changed')
        _guard(self._ordinary(0x45BAC, 24) == struct.pack('<6I', 0x10, 0, 1, 1, 0x08184AF9, 0x20040)
               and self._ordinary(0x45B75, 1) == b'\0'
               and self._ordinary(0x45B77, 2) == b'\0\0',
               'consumed audio packet/state or following native operation-disable guards changed')
        for address, size in CODE_WINDOWS:
            offset = address - 0x08000000
            _guard(self._ordinary(address, size) == self._image[offset:offset + size],
                   'live register-queue helper, audio manager or callback code changed')
        afe, vbi = self._afe(), self._vbi()
        for state, expected_state in ((afe, dict(enabled=True, firmware_sha256=UNLOCKED_IMAGE_SHA256,
                mcu_start_requests=1, pending_engine_request=True, mcu_configuration_reads=1,
                mcu_configuration_reasserts=1, shared_operation_bus_word=1)),
                (vbi, dict(enabled=True, firmware_sha256=UNLOCKED_IMAGE_SHA256,
                    mcu_notification_requests=1, pending_notification=True))):
            _guard(isinstance(state, dict) and all(type(state.get(key)) is type(value) and state[key] == value
                for key, value in expected_state.items()), 'the actual MCU AFE/VBI predecessor requests must remain pending')
        for key, expected_record in (
                ('captured_start', dict(address=0x80400020, width=2, value=1, pc=0x081845A2)),
                ('captured_configuration_read', dict(address=0x80400024, width=2, value=0x900, pc=0x081845A4)),
                ('captured_configuration_reassert', dict(address=0x80400024, width=2, value=0x900, pc=0x081845B0))):
            record = afe.get(key)
            _guard(isinstance(record, dict) and record == expected_record
                   and all(type(record.get(field)) is int for field in expected_record),
                   'AFE predecessor request/configuration provenance changed')
        record = vbi.get('captured_request')
        _guard(isinstance(record, dict) and all(type(record.get(key)) is int and record[key] == value
            for key, value in dict(address=0x80320004, width=2, value=0x838, pc=0x08184B86).items())
            and isinstance(record.get('proof'), dict) and record['proof'].get('afe_start_pending') is True,
            'the actual pending VBI notification is not tied to this AFE start request')
        _guard(all(type(self.backing.get(address)) is int and self.backing[address] == value
            for address, value in {0x80400000: 0, 0x80400020: 1, 0x80400024: 0x900,
                0x80500200: 0x77, 0x80500204: 0x1120, PORT: 0}.items()),
            'known native AFE/MIXED configuration changed before the first analog power request')

    def write_override(self, address, width, value, *, pc, sp=None):
        if self._request is not None:
            if address == PORT or pc == STORE_PC:
                _guard(False, 'future power stop/retry/reconfiguration remains unsupported while the request is pending')
            return False
        if not self.enabled:
            return False
        if pc != STORE_PC and (address != PORT or value == 0):
            return False  # Existing known-zero startup initialization keeps its owner.
        _guard(type(address) is int and address == PORT and type(width) is int and width == 2
               and type(value) is int and value == 0xFF and type(pc) is int and pc == STORE_PC,
               'only the exact first queued native halfword00FF request is captured')
        self._proof(sp)
        self._request = dict(address=address, width=width, value=value, pc=pc)
        self.backing[PORT] = value  # Authored control request; physical power state stays UNKNOWN.
        return True

    def read_override(self, address, width, *, pc=None, sp=None, r2=None):
        if address == PORT and self._request is not None:
            _guard(False, 'full-word reserved-lane readback and physical power state remain UNKNOWN after request00FF')
        return None

    def snapshot(self):
        return dict(enabled=self.enabled, firmware_sha256=UNLOCKED_IMAGE_SHA256,
            classification='CONFIRMED queued MCU power-control output; physical analog execution UNKNOWN',
            mcu_power_requests=int(self._request is not None), pending_analog_power_request=self._request is not None,
            captured_request=dict(self._request) if self._request else None,
            authored_configuration_word=self.backing.get(PORT), documented_rw_control_mask=0x1F,
            requested_undocumented_reserved_lanes=0xE0 if self._request else None,
            physical_readback_power_stabilization='UNKNOWN; no full-word readback or ready state supplied',
            audio_samples_dsp_results_interrupts_acknowledgements='unimplemented; none generated',
            future_stop_retry_reconfiguration='unsupported', sequence_pending=False)

    def trace_snapshot(self):
        return self.snapshot()
