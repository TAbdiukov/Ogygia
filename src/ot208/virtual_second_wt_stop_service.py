"""Default-OFF, separately guarded virtual service for one second WT stop.

The native tick/HISR/task progression is shared with the first-stop contract;
request provenance and every input/output record belong to this new owner.
No first-stop budget, keytone reply, guest state byte or callback is reset.
"""
import copy
import struct

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256
from .wt_early_sos_stop import (before_voice_analog, live_voice_stop, native_voice_end,
    pending_second_voice_stop, published_second_voice_stop, voice_source, voice_stop_receipt,
    PENDING_SOS_AM, PENDING_SOS_QUEUE, SOS_VOICE_SERVICE_INTERVAL)
from .second_wt_stop_object import object_address as second_object_address,validate_registered
from .virtual_wt_stop_service import (
    VirtualWTStopService, STOP_PC, STOP_COMMIT_PC, STOP_BYTE, OBJECT,
    FRAME_SP, MED_TCB, CONTROL, MAILBOX, VBI_STOP, END_COMMIT, _digest)


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 virtual second WT stop service: ' + detail)


def _exact(record, expected):
    return (isinstance(record, dict) and record == expected
        and all(type(record[key]) is type(value) for key, value in expected.items()))


class VirtualSecondWTStopService(VirtualWTStopService):
    def __init__(self, firmware_data, *, memory_read, registers, first_wt_snapshot,
                 keytone_snapshot, initial_ack_snapshot, afe_start_snapshot,
                 vbi_snapshot, analog_power_snapshot, sherif_snapshot,
                 authored_word, device_clock, on_irq, enabled=False):
        if not callable(first_wt_snapshot) or not callable(keytone_snapshot):
            raise ValueError('Second WT stop requires actual first-stop and keytone histories')
        super().__init__(firmware_data, memory_read=memory_read, registers=registers,
            initial_ack_snapshot=initial_ack_snapshot, afe_start_snapshot=afe_start_snapshot,
            vbi_snapshot=vbi_snapshot, analog_power_snapshot=analog_power_snapshot,
            sherif_snapshot=sherif_snapshot, authored_word=authored_word,
            device_clock=device_clock, on_irq=on_irq, enabled=enabled)
        self._first, self._keytone = first_wt_snapshot, keytone_snapshot

    def _ready(self):
        first, keytone = self._first(), self._keytone()
        return (isinstance(first, dict) and first.get('issued_notifications') == 7
            and first.get('native_state2_observed') is True and isinstance(keytone, dict)
            and keytone.get('issued_test_inputs') == 2 and keytone.get('start_reply') is not None)

    def _registered(self):
        validate_registered(self,self._object_address())

    def _object_address(self):
        return second_object_address(self)

    def _parents(self):
        first, keytone, ack = self._first(), self._keytone(), self._ack()
        for state, expected, name in (
            (first, dict(recorded_native_stop_requests=1, issued_notifications=7,
                completed_native_tick_events=7, event_stage=7, native_state2_observed=True), 'spent first stop'),
            (keytone, dict(issued_test_inputs=2, issued_idle_inputs=1, issued_start_replies=1,
                recorded_native_requests=1, initial_authored_polls=1), 'spent first keytone'),
            (ack, dict(recorded_native_requests=1, issued_test_inputs=1), 'spent initial reply')):
            _guard(isinstance(state, dict) and state.get('enabled') is True
                and state.get('firmware_sha256') == UNLOCKED_IMAGE_SHA256
                and state.get('sequence_pending') is False
                and all(type(state.get(k)) is type(v) and state[k] == v for k, v in expected.items()),
                name + ' history is absent, reset or changed')
        stop_byte=self._object_address()+1
        expected_invalid = (self._native_clear if self._native_clear is not None else
            dict(address=stop_byte, width=1, value=1, pc=STOP_PC) if self._saw_store else
            dict(pc=STOP_PC, reason='repeated playing stop'))
        _guard(_exact(first.get('invalidating_stop_write'), expected_invalid)
            and len(first.get('virtual_inputs', ())) == 7
            and isinstance(first.get('request'), dict)
            and first['request'].get('source') == 'continuously-observed-native-store'
            and all(first.get(name) is not None for name in (
                'captured_native_stop_clear', 'captured_native_control3', 'captured_pending_vbi839')),
            'the earlier first-stop token was repaired or its exact native retirement changed')
        previous_tick = -1
        for ordinal, event in enumerate(first['virtual_inputs'], 1):
            expected = dict(ordinal=ordinal, logical_source=31, mailbox=MAILBOX,
                            notification=19, control=0 if ordinal == 7 else 2)
            _guard(isinstance(event, dict) and set(event) == set(expected) | {'device_tick'}
                and all(type(event.get(k)) is int and event[k] == v for k, v in expected.items())
                and type(event.get('device_tick')) is int and event['device_tick'] > previous_tick,
                'earlier seven-notification values/order/timing history changed')
            previous_tick = event['device_tick']
        for field in ('idle_input', 'request', 'initial_authored_poll', 'native_sleep_call',
                      'native_sleep_return', 'start_reply'):
            _guard(isinstance(keytone.get(field), dict), 'keytone native chronology is incomplete')
        _guard(keytone['request'].get('source') == 'continuously-observed-new-native-store'
            and keytone['start_reply'].get('value') == 2 and keytone['start_reply'].get('iteration') == 1
            and keytone['start_reply'].get('request_write_ordinal') == keytone['request'].get('write_ordinal'),
            'the spent keytone reply lacks its genuine new native request')
        _guard(all(type(keytone[field].get('device_tick')) is int for field in (
                'idle_input', 'request', 'initial_authored_poll', 'native_sleep_call', 'native_sleep_return', 'start_reply'))
            and [keytone[field]['device_tick'] for field in (
                'idle_input', 'request', 'initial_authored_poll', 'native_sleep_call', 'native_sleep_return', 'start_reply')]
                == sorted(keytone[field]['device_tick'] for field in (
                'idle_input', 'request', 'initial_authored_poll', 'native_sleep_call', 'native_sleep_return', 'start_reply'))
            and keytone['request'].get('write_ordinal') == keytone['idle_input'].get('write_baseline', -1) + 1,
            'the earlier keytone native request/wait chronology changed')
        rewrite = self._control_stop
        _guard(keytone.get('invalidating_native_write') == rewrite
            and ack.get('invalidating_native_write') == (rewrite or
                dict(address=CONTROL, width=2, value=1, pc=0x08188108)),
            'retired control histories do not match the actual second control3 transition')
        authority = self._sherif()
        total = authority.get('counts', {}).get('writes') if isinstance(authority, dict) else None
        _guard(type(total) is int and type(keytone.get('observed_absolute_writes')) is int
            and total == keytone['observed_absolute_writes']
            and total >= keytone['request']['write_ordinal'], 'continuous authoritative write cursor was lost')
        fixed = []
        for state, removed in ((first, ('invalidating_stop_write',)),
                               (keytone, ('invalidating_native_write', 'observed_absolute_writes')),
                               (ack, ('invalidating_native_write',))):
            normalized = dict(state)
            for name in removed:
                normalized.pop(name, None)
            fixed.append(_digest(normalized))
        analog = self._analog()
        if self._request is not None and 'pending_sos_voice_on' in self._request:
            source = voice_source(self, 4)
            if source is not None:
                analog = before_voice_analog(analog, source)
                _guard(analog is not None, 'the queued VoiceOn lost its actual earlier analog authority')
        return dict(first_stop=fixed[0], first_keytone=fixed[1], initial_reply=fixed[2],
            afe=_digest(self._afe()), vbi=_digest(self._vbi()), analog=_digest(analog))

    def _first_context(self, *, committed):
        object_=self._object_address()
        expected = {0: 1, 1: 1, 2: 0, 3: 6, 4: object_, 5: 0x1C54C, 6: 0, 7: 0x082482D8,
            10: 0x274B0, 11: MED_TCB - 8, 13: FRAME_SP, 14: 0x081B5EA9,
            15: STOP_COMMIT_PC if committed else STOP_PC}
        _guard(all(type(self._regs(r)) is int and self._regs(r) == v for r, v in expected.items())
            and self._u32(0x40006594) == MED_TCB
            and self._ordinary(MED_TCB + 0xC, 8) == struct.pack('<I', 0x5441534B) + b'MED\0',
            'second native playing-stop operands, current MED task or frame changed')
        _guard(self._ordinary(object_, 2) == (b'\x03\x01' if committed else b'\x03\0')
            and self._ordinary(0x6B63C, 2) == b'\0\0'
            and self._ordinary(0x6B578, 8) == struct.pack('<4H', 1, 0, 6, 0)
            and all(self._u32(FRAME_SP + off) == value for off, value in
                ((0x24, 0x081B5EA9), (0x4C, 0x0810BEC9), (0x64, 0x081B6761)))
            and self._u32(0x46510) == 0x080E9195 and self._u32(0x293E8) == 0x08030E65,
            'second stop byte, native key parent or untouched ring changed')
        _guard(live_voice_stop(self, 4) or pending_second_voice_stop(self) is not None or self._ordinary(0x45BAC, 40) == struct.pack('<10I',
            0x10, 0, 3, 3, 0x08184AF9, 0x20040, 0x080D97F5, 0, 0x08184AF9, 0x20040),
            'actual second playing audio queue3/3 changed')
        self._registered()
        self._code()
        self._known_control(1)
        return self._parents()

    def observe_native_instruction(self, pc):
        _guard(type(pc) is int and self._regs(15) == pc, 'instruction observer is not at its real PC')
        if pc == STOP_PC:
            if not self._ready():
                return False  # The first cycle keeps its original, separate owner.
            if (self._pre is not None and self._request is None and not self._saw_store
                    and self._tick() == self._pre['device_tick']
                    and self._u32(0x40005ED8) == self._pre['kernel_tick']
                    and tuple(self._regs(r) for r in range(16)) == self._pre['registers']
                    and self._first_context(committed=False) == self._pre['parents']):
                return True
            if self._request is not None or self._pre is not None:
                self._invalid = dict(pc=pc, reason='repeated second playing stop')
                return False
            parents = self._first_context(committed=False)
            self._pre = dict(device_tick=self._tick(), kernel_tick=self._u32(0x40005ED8),
                parents=parents, registers=tuple(self._regs(r) for r in range(16)))
            pending = pending_second_voice_stop(self)
            if pending is not None:
                self._pre['pending_sos_voice_on'] = pending
            return True
        if pc == STOP_COMMIT_PC and self._pre is not None and self._request is None:
            parents = self._first_context(committed=True)
            _guard(self._saw_store and parents == self._pre['parents'], 'second native store observation was lost')
            tick = self._tick()
            _guard(tick >= self._pre['device_tick'], 'second native store chronology regressed')
            self._request = dict(source='continuously-observed-second-native-store', address=self._object_address()+1,
                width=1, value=1, pc=STOP_PC, frame_sp=FRAME_SP,
                store_device_tick=self._pre['device_tick'], commit_device_tick=tick, parents=parents)
            pending = pending_second_voice_stop(self)
            _guard(pending == self._pre.get('pending_sos_voice_on'),
                'the pending native VoiceOn queue changed during the stop-byte store')
            if pending is not None:
                self._request['pending_sos_voice_on'] = pending
            else:
                voice = voice_stop_receipt(self, 4)
                if voice is not None:
                    self._request['sos_voice_stop'] = voice
                self._deadline = tick + 1
            self._last_tick = tick
            return True
        if pc == END_COMMIT and self._end_store and self._invalid is None:
            if native_voice_end(self, 4, 'second'):
                self._native_state2 = True
                return True
            _guard(self._ordinary(self._object_address(), 2) == b'\x02\0' and self._u16(0x45BAC) == 0
                and self._u32(0x45BB4) == self._u32(0x45BB8) == 4 and self._vbi_stop is not None,
                'second native state2 lacks the actual drained queue4/4 shutdown')
            self._native_state2 = True
            return True
        return super().observe_native_instruction(pc)

    def observe_published_voice_on(self):
        request = self._request or {}
        pending = request.get('pending_sos_voice_on')
        if pending is None or 'sos_voice_stop' in request:
            return False
        receipt = published_second_voice_stop(self, pending)
        _guard(receipt is not None and self.enabled and not self._event
            and self._deadline is None and self._invalid is None
            and self._parents() == request['parents'],
            'the native VoiceOn publication did not close the earlier pending stop')
        request['sos_voice_stop'] = receipt
        # Separate the native tick that drained VoiceOn from the stop IRQ. The
        # verified AM service interval on this board is 160,000 device ticks.
        self._deadline = self._tick() + SOS_VOICE_SERVICE_INTERVAL + 1
        return True

    def validate_pending_sos_voice(self):
        """Check saved request/receipt ordering without rereading a reused queue."""
        pending = (self._pre or {}).get('pending_sos_voice_on')
        request = self._request or {}
        if pending is None and 'pending_sos_voice_on' not in request:
            return
        expected = dict(am_queue_hex=PENDING_SOS_AM.hex(), register_queue_hex=PENDING_SOS_QUEUE.hex())
        if not self.enabled or pending != expected or self._request is not None and request.get(
                'pending_sos_voice_on') != expected:
            raise ValueError('Invalid saved OT208 pending SOS VoiceOn queue ownership')
        receipt = request.get('sos_voice_stop')
        if receipt is None:
            if self._event or self._deadline is not None:
                raise ValueError('Pending SOS stop is not authorized to issue notifications')
            return
        from .voice_dac_route_requests import checked_analog_record
        try:
            voice = checked_analog_record(self._analog().get('captured_voice_dac_route_request'))['proof']
        except Trap as error:
            raise ValueError('Pending SOS stop lost its actual VoiceOn output') from error
        tick = voice['device_tick']
        deadline = tick + SOS_VOICE_SERVICE_INTERVAL + 1
        if (receipt != dict(cursor=4, source_sha256=_digest(voice))
                or voice['source_analog_history_sha256'] != request['parents']['analog']
                or not request['commit_device_tick'] < tick <= self._tick()
                or self._event == 0 and self._deadline != deadline
                or self._event and self._inputs[0]['device_tick'] < deadline):
            raise ValueError('Invalid saved OT208 SOS VoiceOn/stop chronology')

    def preflight_native_control_output(self, address, width, value, *, pc, sp=None):
        if address != CONTROL or not self._event:
            return False
        _guard(self.enabled is True and self._invalid is None
            and all(type(v) is int for v in (address, width, value, pc))
            and (width, value, pc, self._event, self._stage) == (2, 3, 0x080DCCA8, 6, 7)
            and self._control_stop is None and self._regs(15) == pc
            and self._regs(0) == 3 and self._regs(5) == 0x58000400,
            'only the genuine second event6 native control3 output may pass retired owners')
        self._progress(6)
        return True

    def write_override(self, address, width, value, *, pc, sp=None):
        if address == CONTROL and self._event:
            self.preflight_native_control_output(address, width, value, pc=pc, sp=sp)
            self._control_stop = dict(address=address, width=width, value=value, pc=pc)
            return False  # Root must retain authoritative KnownMCUSherif capture.
        if address != VBI_STOP or not self._event:
            return super().write_override(address, width, value, pc=pc, sp=sp)
        _guard(self.enabled is True and self._invalid is None
            and all(type(v) is int for v in (address, width, value, pc, sp))
            and (width, value, pc, self._event, self._stage) == (2, 0x839, 0x080D9844, 7, 7)
            and self._vbi_stop is None and self._regs(15) == pc and self._regs(13) == sp
            and 0x400054B0 <= sp < sp + 40 <= 0x40005CB0
            and self._ordinary(0x45BAC, 16) == struct.pack('<4I', 0, 0, 4, 4)
            and self._ordinary(0x45B78, 1) == b'\1'
            and self._u32(0x45BC4 + 16) == 0x080D97F5 and self._u32(0x45BC8 + 16) == 0
            and self._regs(0) == 0 and self._regs(1) == 0x839 and self._regs(2) == 0x80320000
            and self._regs(4) == 0x45BAC and self._u32(sp) == 0x45BAC
            and self._u32(sp + 4) == 0x080D977F and self._u32(sp + 36) == 0x40003255,
            'only the actual second dequeued shutdown839/queue4/4 is supported')
        self._code()
        _guard(self._parents() == self._request['parents'], 'second-stop predecessor changed at shutdown')
        self._vbi_stop = dict(address=address, width=width, value=value, pc=pc)
        return True

    def snapshot(self):
        state = super().snapshot()
        state.update(policy='EMULATOR POLICY: one separately approved second WT stop; seven virtual test notifications',
            request_scope='second playing stop only; first WT and keytone budgets remain spent',
            subsequent_notifications_restarts_reads='unsupported; third stops and event8 remain diagnostic')
        return state
