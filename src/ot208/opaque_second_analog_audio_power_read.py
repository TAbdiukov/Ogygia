"""Second shutdown's known-nonzero AAPDN test; upper11 remain opaque.

The actual pending FF/FF output history establishes only low5=1F. Every
reserved-bit assignment follows the same branch and native clobbers. This
component provides no full-word power result, zero, DSP reply or completion.
"""
import hashlib
import json
import struct

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256
from .opaque_analog_audio_power_read import (
    OpaqueAnalogAudioPowerRead, ADDRESS, READ_PC, FRAME_SP, PATH,
    KNOWN_MASK, UNKNOWN_MASK, REPRESENTATIVE)


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 second opaque analog-audio control read: ' + detail)


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True,
        separators=(',', ':')).encode('ascii')).hexdigest()


def _matches(state, expected):
    return isinstance(state, dict) and all(type(state.get(key)) is type(value)
        and state[key] == value for key, value in expected.items())


INITIAL_SCOPE='second shutdown only; retained initial FF/1C/zero/FF ordering and AM queue4/4'


def _initial_cleanup(source):
    return isinstance(source,dict)and 'captured_third_queued_ff'in source


def _stop_byte(wt):
    native=wt.get('request')if isinstance(wt,dict)else None
    address=native.get('address')if isinstance(native,dict)else None
    _guard(type(address)is int and 0<address-1<address-1+0x34<=0x100000
        and not(address-1)&3,'second stop address lacks its bounded retained native object')
    return address


def _source_history(source,initial):
    request=dict(address=ADDRESS,width=2,value=0xFF,pc=0x080D8EAA)
    partial=dict(address=ADDRESS,width=2,value=0x1C,pc=0x081842BC,
        source_known_value=0x1F,known_mask=0x1F,unknown_mask=0xFFE0)
    expected={'captured_request':request}
    if initial:
        expected.update(captured_partial_low2_clear=partial,
            captured_second_queued_zero=dict(request,value=0),captured_third_queued_ff=request)
        counts=dict(mcu_partial_low2_clears=1,mcu_second_queued_zero_requests=1,mcu_third_queued_ff_requests=1)
        absent=('captured_pending_ff_restart','mcu_pending_ff_restart_requests')
    else:
        expected['captured_pending_ff_restart']=request;counts=dict(mcu_pending_ff_restart_requests=1)
        absent=('captured_partial_low2_clear','captured_second_queued_zero','captured_third_queued_ff',
            'mcu_partial_low2_clears','mcu_second_queued_zero_requests','mcu_third_queued_ff_requests')
    _guard(_matches(source,counts)and all(_matches(source.get(k),v)and set(source[k])==set(v)for k,v in expected.items())
        and not any(k in source for k in (*absent,'captured_second_shutdown_low2_clear'))
        and _matches(source.get('partial_control_word'),dict(representative=REPRESENTATIVE,
            known_mask=KNOWN_MASK,unknown_mask=UNKNOWN_MASK))and set(source['partial_control_word'])=={'representative','known_mask','unknown_mask'},
        'source history mixes native initial-cleanup and pending-FF restart orderings or loses upper uncertainty')


class OpaqueSecondAnalogAudioPowerRead(OpaqueAnalogAudioPowerRead):
    def __init__(self, firmware_data, *, memory_read, registers,
                 analog_power_snapshot, authored_power_word, afe_start_snapshot,
                 first_read_snapshot, first_low2_snapshot, second_wt_stop_snapshot,
                 second_audio_off_snapshot, restart_snapshot, enabled=False):
        if any(not callable(fn) for fn in (first_read_snapshot, first_low2_snapshot,
                second_wt_stop_snapshot, second_audio_off_snapshot, restart_snapshot)):
            raise ValueError('Second analog read requires actual original/restart/second-shutdown histories')
        super().__init__(firmware_data, memory_read=memory_read, registers=registers,
            analog_power_snapshot=analog_power_snapshot, authored_power_word=authored_power_word,
            afe_start_snapshot=afe_start_snapshot, wt_stop_snapshot=second_wt_stop_snapshot,
            enabled=enabled)
        self._old_first_read, self._old_low2 = first_read_snapshot, first_low2_snapshot
        self._second_off, self._restart = second_audio_off_snapshot, restart_snapshot

    def _context(self):
        initial=_initial_cleanup(self._analog());stop_byte=_stop_byte(self._wt())
        queue=((3,3,ADDRESS,0xFF,ADDRESS,0,ADDRESS,0xFF,0,0)if initial else
            (2,2,ADDRESS,0xFF,ADDRESS,0xFF,0,0,0,0))
        _guard(self._ordinary(0x45B74, 8) == b'\0\0\0\0\x01\0\0\0'
            and self._ordinary(0x45BAC, 48) == struct.pack('<12I',
                0, 0, 4, 4, 0x08184AF9, 0x20040, 0x080D97F5, 0,
                0x08184AF9, 0x20040, 0x080D97F5, 0)
            and self._ordinary(0x45B7C, 40) == struct.pack('<10I',*queue),
            'second audio-off flags, AM queue4/4 or intact consumed FF/FF queue2/2 changed')
        _guard(self._ordinary(FRAME_SP + 0x18, 16) == struct.pack('<4I',
                0x45BAC, 1, 0x580002A4, 0x080D9785)
            and self._u32(FRAME_SP + 0x44) == 0x40003255
            and self._ordinary(stop_byte-1, 2) == b'\x02\0'
            and self._ordinary(0x6B63C, 2) == b'\x04\x04',
            'the second native manager frame, drained synth ring or software state2 changed')

    def _metadata(self):
        analog, afe, wt = self._analog(), self._afe(), self._wt()
        first, low2, off, restart = (self._old_first_read(), self._old_low2(),
                                   self._second_off(), self._restart())
        initial=_initial_cleanup(analog);stop_byte=_stop_byte(wt)
        for state, expected, label in (
            (analog, dict(mcu_power_requests=1, pending_analog_power_request=True,
                authored_configuration_word=0xFF, documented_rw_control_mask=KNOWN_MASK), 'original FF and separate restart FF'),
            (afe, dict(mcu_start_requests=1, pending_engine_request=True,
                mcu_configuration_reads=1, mcu_configuration_reasserts=1,
                shared_operation_bus_word=1), 'original pending AFE output'),
            (first, dict(address=ADDRESS, read_pc=READ_PC, clobber_gate=PATH[-1],
                issued=initial, completed=initial, known_mask=KNOWN_MASK if initial else 0, unknown_mask=UNKNOWN_MASK if initial else 0xFFFF,
                representative=REPRESENTATIVE if initial else None), 'retained first analog reader'),
            (low2, dict(address=ADDRESS, read_pc=0x081842AC, store_pc=0x081842BC,
                issued=initial, completed=initial, board_store_validated=initial,
                global_store_observed=initial, known_mask=KNOWN_MASK if initial else 0, unknown_mask=UNKNOWN_MASK if initial else 0xFFFF,
                representative=0x1C if initial else None), 'retained first analog clear'),
            (off, dict(address=0x5800037E, read_pc=0x080D9856, store_pc=0x080D985C,
                clobber_gate=PATH[-1], issued=True, completed=True,
                board_store_validated=True, global_store_observed=True,
                known_mask=3, unknown_mask=0xFFFC, representative=0), 'completed second same-word DSP clear'),
            (restart, dict(mcu_restart_ff_requests=0 if initial else 1, pending_power_request=not initial,
                authored_bus_word=None if initial else 0xFF, representative=None if initial else REPRESENTATIVE,
                known_mask=0 if initial else KNOWN_MASK, unknown_mask=0xFFFF if initial else UNKNOWN_MASK), 'retained pending-FF restart output'),
            (wt, dict(recorded_native_stop_requests=1, issued_notifications=7,
                completed_native_tick_events=7, event_stage=7,
                native_state2_observed=True, invalidating_stop_write=None,
                next_deadline=None), 'completed second native software stop')):
            _guard(_matches(state, dict(enabled=True, firmware_sha256=UNLOCKED_IMAGE_SHA256,
                sequence_pending=False)) and _matches(state, expected),
                'actual ' + label + ' predecessor is missing or changed')
        request = dict(address=ADDRESS, width=2, value=0xFF, pc=0x080D8EAA)
        _source_history(analog,initial)
        _guard(type(self._word())is int and self._word()==0xFF,
            'source authored FF changed; full-word readback remains unknown')
        restart_record = restart.get('captured_request')
        _guard((initial and restart_record is None)or (not initial and _matches(restart_record, request) and isinstance(restart_record.get('proof'), dict)
            and _matches(restart_record['proof'], dict(known_gain_word=0x44))
            and isinstance(restart_record['proof'].get('pending_analog_ff_before_cleanup'), dict)
            and restart_record['proof']['pending_analog_ff_before_cleanup'].get('phase')
                == 'pending-firstFF-before-native-idle-refresh'),
            'the actual separate pending-FF restart proof is missing')
        native = wt.get('request')
        _guard(_matches(native, dict(source='continuously-observed-second-native-store',
            address=stop_byte, width=1, value=1, pc=0x080E90CE, frame_sp=0x27FE4))
            and type(native.get('store_device_tick')) is int
            and type(native.get('commit_device_tick')) is int
            and 0 <= native['store_device_tick'] <= native['commit_device_tick']
            and isinstance(native.get('parents'), dict)
            and native['parents'].get('analog') == _digest(analog),
            'the second request does not bind this intact analog output history')
        for key, record in (
            ('captured_native_stop_clear', dict(address=stop_byte, width=1, value=0, pc=0x0813D390)),
            ('captured_native_control3', dict(address=0x5800041C, width=2, value=3, pc=0x080DCCA8)),
            ('captured_pending_vbi839', dict(address=0x80320004, width=2, value=0x839, pc=0x080D9844))):
            _guard(_matches(wt.get(key), record) and set(wt[key]) == set(record),
                'native second stop clear, command3 or queued839 output provenance changed')
        events = wt.get('virtual_inputs')
        _guard(isinstance(events, list) and len(events) == 7,
            'the second stop must retain exactly its seven spent notifications')
        tick = native['commit_device_tick']
        for ordinal, event in enumerate(events, 1):
            expected = dict(ordinal=ordinal, logical_source=31, mailbox=0x58000008,
                notification=19, control=0 if ordinal == 7 else 2)
            _guard(_matches(event, expected) and set(event) == set(expected) | {'device_tick'}
                and type(event.get('device_tick')) is int and event['device_tick'] > tick,
                'spent second-stop notifications or chronology changed')
            tick = event['device_tick']
        return _digest((analog, afe, wt, first, low2, off, restart))

    def snapshot(self):
        state = super().snapshot()
        state.update(policy='MCU CONTROL CONFINEMENT: second-shutdown nonzero AAPDN test; upper11 unknown',
            request_scope='second shutdown only; intact FF/FF restart and AM queue4/4',
            predecessor_history_sha256=self._parents,
            earlier_analog_read_and_clear='remain unissued; their histories are not consumed or reset')
        if self._issued and self._old_first_read().get('completed')is True:
            state.update(request_scope=INITIAL_SCOPE,
                earlier_analog_read_and_clear='completed initial read/1C and queued zero/FF histories remain retained')
        return state
