"""Second shutdown's native AAPDN low2 clear; retain unknown upper11 bits.

This is the unchanged same-word MCU output path after actual FF/FF requests.
It appends a separate publication and never supplies power status or DSP work.
"""
import copy
import struct

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256
from .opaque_second_analog_audio_power_read import _digest, _matches
from .opaque_analog_audio_power_low2_clear import (
    OpaqueAnalogAudioPowerLow2Clear, ADDRESS, READ_PC, STORE_PC, FRAME_SP,
    KNOWN_MASK, UNKNOWN_MASK, REPRESENTATIVE, CLEAR_REPRESENTATIVE, PATH)


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 second opaque analog low2 clear: ' + detail)


class OpaqueSecondAnalogAudioPowerLow2Clear(OpaqueAnalogAudioPowerLow2Clear):
    def __init__(self, firmware_data, *, memory_read, registers, analog_power_snapshot,
                 authored_power_word, second_read_snapshot, first_low2_snapshot,
                 afe_start_snapshot, second_wt_stop_snapshot, restart_snapshot,
                 record_partial_clear, enabled=False):
        if not callable(first_low2_snapshot) or not callable(restart_snapshot):
            raise ValueError('Second analog clear requires original low2 and restart histories')
        super().__init__(firmware_data, memory_read=memory_read, registers=registers,
            analog_power_snapshot=analog_power_snapshot, authored_power_word=authored_power_word,
            first_read_snapshot=second_read_snapshot, afe_start_snapshot=afe_start_snapshot,
            wt_stop_snapshot=second_wt_stop_snapshot, record_partial_clear=record_partial_clear,
            enabled=enabled)
        self._old_low2, self._restart = first_low2_snapshot, restart_snapshot

    def _context(self):
        _guard(self._ordinary(0x45B74, 8) == b'\0\0\0\0\x01\0\0\0'
            and self._ordinary(0x45BAC, 48) == struct.pack('<12I',
                0, 0, 4, 4, 0x08184AF9, 0x20040, 0x080D97F5, 0,
                0x08184AF9, 0x20040, 0x080D97F5, 0)
            and self._ordinary(0x45B7C, 40) == struct.pack('<10I',
                2, 2, ADDRESS, 0xFF, ADDRESS, 0xFF, 0, 0, 0, 0)
            and self._ordinary(0x12748, 2) == b'\x02\0'
            and self._ordinary(0x6B63C, 2) == b'\x04\x04',
            'actual second-shutdown flags, AM4/4, intact FF/FF queue2/2 or native state2 changed')
        _guard(self._u32(FRAME_SP + 0x20) == 0x45B74
            and self._u32(FRAME_SP + 0x34) == 0x080E9673
            and self._u32(FRAME_SP + 0x54) == 0x081D79E1
            and self._u32(FRAME_SP + 0x5C) == 0x08101AE3,
            'the actual native driver/configuration return chain changed')

    def _metadata(self):
        analog, first, afe, wt = self._analog(), self._first(), self._afe(), self._wt()
        old, restart = self._old_low2(), self._restart()
        for state, expected, label in (
            (analog, dict(mcu_power_requests=1, pending_analog_power_request=True,
                documented_rw_control_mask=KNOWN_MASK, mcu_pending_ff_restart_requests=1), 'FF/FF history'),
            (first, dict(address=ADDRESS, read_pc=0x080D8EE8, clobber_gate=0x080D978A,
                issued=True, completed=True, known_mask=KNOWN_MASK,
                unknown_mask=UNKNOWN_MASK, representative=REPRESENTATIVE,
                request_scope='second shutdown only; intact FF/FF restart and AM queue4/4'), 'completed second opaque reader'),
            (old, dict(address=ADDRESS, read_pc=READ_PC, store_pc=STORE_PC,
                issued=False, completed=False, board_store_validated=False,
                global_store_observed=False, known_mask=0, unknown_mask=0xFFFF,
                representative=None), 'unissued original low2 clear'),
            (afe, dict(mcu_start_requests=1, pending_engine_request=True,
                mcu_configuration_reads=1, mcu_configuration_reasserts=1,
                shared_operation_bus_word=1), 'original pending AFE output'),
            (wt, dict(recorded_native_stop_requests=1, issued_notifications=7,
                completed_native_tick_events=7, event_stage=7, native_state2_observed=True,
                invalidating_stop_write=None, next_deadline=None), 'completed second native stop'),
            (restart, dict(mcu_restart_ff_requests=1, pending_power_request=True,
                authored_bus_word=0xFF, representative=REPRESENTATIVE,
                known_mask=KNOWN_MASK, unknown_mask=UNKNOWN_MASK), 'pending-FF restart')):
            _guard(_matches(state, dict(enabled=True, firmware_sha256=UNLOCKED_IMAGE_SHA256,
                sequence_pending=False)) and _matches(state, expected),
                'actual ' + label + ' predecessor is missing or changed')
        request = dict(address=ADDRESS, width=2, value=0xFF, pc=0x080D8EAA)
        source = self._source_analog if self._global_store else analog
        _guard(isinstance(source, dict)
            and all(_matches(source.get(key), request) and set(source[key]) == set(request)
                for key in ('captured_request', 'captured_pending_ff_restart'))
            and not any(key in source for key in ('captured_partial_low2_clear',
                'captured_second_queued_zero', 'captured_third_queued_ff',
                'captured_second_shutdown_low2_clear'))
            and source.get('partial_control_word') == dict(representative=REPRESENTATIVE,
                known_mask=KNOWN_MASK, unknown_mask=UNKNOWN_MASK),
            'source history is mixed with the original cleanup ordering or an earlier publication')
        native = wt.get('request')
        _guard(_matches(native, dict(source='continuously-observed-second-native-store',
            address=0x12749, width=1, value=1, pc=0x080E90CE, frame_sp=0x27FE4))
            and isinstance(native.get('parents'), dict)
            and native['parents'].get('analog') == _digest(source),
            'the second native request no longer binds this intact source FF/FF history')
        for key, record in (
            ('captured_native_stop_clear', dict(address=0x12749, width=1, value=0, pc=0x0813D390)),
            ('captured_native_control3', dict(address=0x5800041C, width=2, value=3, pc=0x080DCCA8)),
            ('captured_pending_vbi839', dict(address=0x80320004, width=2, value=0x839, pc=0x080D9844))):
            _guard(_matches(wt.get(key), record) and set(wt[key]) == set(record),
                'the continuously observed second native stop/control3/839 output changed')
        expected = copy.deepcopy(source)
        if self._global_store:
            expected.update(authored_configuration_word=CLEAR_REPRESENTATIVE,
                mcu_second_shutdown_low2_clears=1,
                captured_second_shutdown_low2_clear=dict(address=ADDRESS, width=2,
                    value=CLEAR_REPRESENTATIVE, pc=STORE_PC, source_known_value=REPRESENTATIVE,
                    known_mask=KNOWN_MASK, unknown_mask=UNKNOWN_MASK),
                partial_control_word=dict(representative=CLEAR_REPRESENTATIVE,
                    known_mask=KNOWN_MASK, unknown_mask=UNKNOWN_MASK))
        _guard(analog == expected and type(self._word()) is int
            and self._word() == (CLEAR_REPRESENTATIVE if self._global_store else 0xFF),
            'partial publication changed old FF/FF history, lost upper uncertainty or has stale backing')
        if self._fixed_parents is not None:
            _guard(_digest((first, afe, wt)) == self._fixed_parents,
                'second reader, original AFE or spent second-stop history changed during publication')
        return _digest((analog, first, afe, wt, old, restart))

    def snapshot(self):
        state = super().snapshot()
        state.update(policy='MCU OUTPUT CONFINEMENT: second-shutdown AAPDN low2 clear; upper11 unknown',
            request_scope='after intact FF/FF restart and completed second shutdown only',
            earlier_analog_clear='remains unissued; original FF and restart FF records are retained')
        return state
