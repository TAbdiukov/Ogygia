"""A separate finite WT stop convention after the second Wood start.

Seven state-gated notifications and42 ordered H16 test reads exercise native
IRQ/HISR/task/ring/AM code. No old token, input budget or physical DSP result
is reused; native cleanup and state2 must still execute in the guest.
"""
import struct
from .wt_early_sos_stop import (before_voice_analog, early_followup, live_voice_stop, native_voice_end,
    voice_source, voice_stop_receipt)

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256
from .virtual_wt_stop_service import (
    VirtualWTStopService, STOP_PC, STOP_COMMIT_PC, STOP_BYTE, OBJECT,
    FRAME_SP, MED_TCB, CONTROL, MAILBOX, VBI_STOP, END_COMMIT, _digest)
from . import third_wt_stop_object as native_object
from .second_wt_stop_object import validate_registered as registered_wood


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 virtual third WT stop service: ' + detail)


def _matches(state, expected):
    return isinstance(state, dict) and all(type(state.get(k)) is type(v) and state[k] == v
                                          for k, v in expected.items())


def _exact(state, expected):
    return _matches(state, expected) and set(state) == set(expected)


def _sha(value):
    return isinstance(value, str) and len(value) == 64 and all(c in '0123456789abcdef' for c in value)


class VirtualThirdWTStopService(VirtualWTStopService):
    def __init__(self, firmware_data, *, memory_read, registers, first_wt_snapshot,
                 second_wt_snapshot, first_keytone_snapshot, second_keytone_snapshot,
                 initial_ack_snapshot, afe_start_snapshot, vbi_snapshot,
                 analog_power_snapshot, sherif_snapshot, authored_word,
                 device_clock, on_irq, enabled=False):
        if any(not callable(fn) for fn in (first_wt_snapshot, second_wt_snapshot,
                                          first_keytone_snapshot, second_keytone_snapshot)):
            raise ValueError('Third WT stop requires intact first/second stop and keytone histories')
        super().__init__(firmware_data, memory_read=memory_read, registers=registers,
            initial_ack_snapshot=initial_ack_snapshot, afe_start_snapshot=afe_start_snapshot,
            vbi_snapshot=vbi_snapshot, analog_power_snapshot=analog_power_snapshot,
            sherif_snapshot=sherif_snapshot, authored_word=authored_word,
            device_clock=device_clock, on_irq=on_irq, enabled=enabled)
        self._first_wt, self._second_wt = first_wt_snapshot, second_wt_snapshot
        self._first_keytone, self._second_keytone = first_keytone_snapshot, second_keytone_snapshot

    def _early_string_stop(self):
        if self._pre is not None:
            return self._pre.get('native_call_stop')
        return early_followup(self, 3, live=True)

    def _ready(self):
        if self._early_string_stop() is not None:
            return _matches(self._second_wt(), dict(issued_notifications=7, native_state2_observed=True))
        return (_matches(self._first_wt(), dict(issued_notifications=7, native_state2_observed=True))
            and _matches(self._second_wt(), dict(issued_notifications=7, native_state2_observed=True))
            and _matches(self._second_keytone(), dict(issued_test_inputs=2, issued_start_replies=1)))

    def _registered(self):
        if self._early_string_stop() is not None:
            super()._registered()
            _guard(self._ordinary(0x1C9EC, 12) == struct.pack('<3I', 0x082929AC, 0x84, 1)
                and self._u32(0x1C54C+8) == 0x082929EE and self._ordinary(0x1C54C+0x234, 64) == bytes(64),
                'early SOS string stop lost its registered Wood playback')
            return
        if native_object.descriptor(self) is not None:
            registered_wood(self, self._object_address())
            _guard(self._u32(0x1C54C+8) == 0x082929EE,
                'actual third-stop Wood parser position changed')
            return
        super()._registered()
        _guard(self._ordinary(0x1C9EC, 12) == struct.pack('<3I', 0x082929AC, 0x84, 1)
            and self._ordinary(0x127D8, 24) == struct.pack('<6I', 0x240001, 0, 0x082929AC, 0x84, 0x11, 0)
            and self._u32(0x1C54C+8) == 0x082929EE
            and self._ordinary(0x1C54C+0x234, 64) == bytes(64),
            'current playing Wood_mid asset, format or null native channels changed')

    def _object_address(self):
        return native_object.object_address(self)

    def _code(self):
        super()._code()
        for address, size in ((0x08030DFC, 0x70), (0x08039304, 0x70)):
            offset = address-0x08000000
            _guard(self._ordinary(address, size) == self._image[offset:offset+size],
                'native MMI getter/down/preprocessing code changed')

    def _parents(self):
        first, second, tone1, tone2, ack, afe, vbi, analog = (
            self._first_wt(), self._second_wt(), self._first_keytone(), self._second_keytone(),
            self._ack(), self._afe(), self._vbi(), self._analog())
        early = self._early_string_stop()
        if early is not None:
            _guard(all(_matches(stop, dict(native_state2_observed=True, issued_notifications=7,
                completed_native_tick_events=7, event_stage=7)) for stop in (first, second)),
                'early SOS string stop lost the actual spent startup and prior stop')
            first.pop('invalidating_stop_write', None)
            second.pop('invalidating_stop_write', None)
            for state in (tone1, tone2):
                state.pop('invalidating_native_write', None)
                state.pop('observed_absolute_writes', None)
            ack.pop('invalidating_native_write', None)
            return dict(first_stop=_digest(first), second_stop=_digest(second), first_keytone=_digest(tone1),
                second_keytone=_digest(early), initial_reply=_digest(ack), afe=_digest(afe),
                vbi=_digest(vbi), analog=_digest(analog))
        live_analog = analog
        common = dict(enabled=True, firmware_sha256=UNLOCKED_IMAGE_SHA256, sequence_pending=False)
        initial_order = native_object.descriptor(self) is not None
        source = voice_source(self, 6) if initial_order else None
        if source is not None:
            analog = before_voice_analog(analog, source)
        stop_byte = self._object_address() + 1
        stop_done = dict(recorded_native_stop_requests=1, issued_notifications=7,
            completed_native_tick_events=7, event_stage=7, native_state2_observed=True)
        tone_done = dict(issued_idle_inputs=1, issued_start_replies=1, issued_test_inputs=2,
            recorded_native_requests=1, initial_authored_polls=1)
        analog_expected = dict(mcu_power_requests=1, pending_analog_power_request=True,
            authored_configuration_word=0xFF, documented_rw_control_mask=0x1F,
            mcu_second_shutdown_low2_clears=1, mcu_second_keytone_zero_requests=1,
            mcu_second_keytone_ff_requests=1)
        if not initial_order:
            analog_expected['mcu_pending_ff_restart_requests'] = 1
        for state, expected, name in (
            (first, stop_done, 'spent first WT'), (second, stop_done, 'spent second WT'),
            (tone1, tone_done, 'spent first keytone'), (tone2, tone_done, 'spent second keytone'),
            (ack, dict(recorded_native_requests=1, issued_test_inputs=1), 'spent initial reply'),
            (afe, dict(mcu_start_requests=1, pending_engine_request=True, mcu_configuration_reads=1,
                mcu_configuration_reasserts=1, shared_operation_bus_word=1), 'original pending AFE'),
            (vbi, dict(mcu_notification_requests=1, pending_notification=True), 'original pending838'),
            (analog, analog_expected, 'retained analog/second1C/zero/FF')):
            _guard(_matches(state, common | expected), 'actual ' + name + ' predecessor is absent or changed')
        for state, source, reason in (
            (first, 'continuously-observed-native-store', 'repeated playing stop'),
            (second, 'continuously-observed-second-native-store', 'repeated second playing stop')):
            expected_invalid = (self._native_clear if self._native_clear is not None else
                dict(address=stop_byte, width=1, value=1, pc=STOP_PC) if self._saw_store else
                dict(pc=STOP_PC, reason=reason))
            _guard(_exact(state.get('invalidating_stop_write'), expected_invalid)
                and _matches(state.get('request'), dict(source=source, address=stop_byte, width=1,
                    value=1, pc=STOP_PC, frame_sp=FRAME_SP))
                and isinstance(state['request'].get('parents'), dict)
                and state['request']['parents'].get('afe') == _digest(afe)
                and state['request']['parents'].get('vbi') == _digest(vbi),
                'earlier stop retirement, native token or original pending-output identity changed')
            for key, expected in (
                ('captured_native_stop_clear', dict(address=stop_byte, width=1, value=0, pc=0x0813D390)),
                ('captured_native_control3', dict(address=CONTROL, width=2, value=3, pc=0x080DCCA8)),
                ('captured_pending_vbi839', dict(address=VBI_STOP, width=2, value=0x839, pc=0x080D9844))):
                _guard(_exact(state.get(key), expected), 'preserved native stop/clear/control3/839 record changed')
            inputs = state.get('virtual_inputs')
            _guard(isinstance(inputs, list) and len(inputs) == 7, 'earlier seven-input history is incomplete')
            previous = -1
            for n, event in enumerate(inputs):
                expected = dict(ordinal=n+1, logical_source=31, mailbox=MAILBOX,
                                notification=19, control=2 if n < 6 else 0)
                _guard(_matches(event, expected) and set(event) == set(expected) | {'device_tick'}
                    and type(event.get('device_tick')) is int and event['device_tick'] > previous,
                    'earlier finite notification values/order/chronology changed')
                previous = event['device_tick']
        authority = self._sherif()
        total = authority.get('counts', {}).get('writes') if isinstance(authority, dict) else None
        _guard(_matches(authority, dict(enabled=True, active=True, firmware_sha256=UNLOCKED_IMAGE_SHA256))
            and type(total) is int, 'actual authoritative SHERIF cursor is unavailable')
        for tone, source in ((tone1, 'continuously-observed-new-native-store'),
                             (tone2, 'continuously-observed-second-keytone-store')):
            stages = ('idle_input', 'request', 'initial_authored_poll', 'native_sleep_call', 'native_sleep_return', 'start_reply')
            _guard(all(isinstance(tone.get(k), dict) and type(tone[k].get('device_tick')) is int
                and type(tone[k].get('kernel_clock')) is int for k in stages)
                and [tone[k]['device_tick'] for k in stages] == sorted(tone[k]['device_tick'] for k in stages)
                and _matches(tone['idle_input'], dict(address=CONTROL, width=2, value=0, pc=0x081880E6))
                and _matches(tone['request'], dict(source=source, address=CONTROL, width=2, value=1, pc=0x08188108))
                and _matches(tone['initial_authored_poll'], dict(pc=0x08188112, value=1))
                and _matches(tone['native_sleep_call'], dict(pc=0x08188136))
                and _matches(tone['native_sleep_return'], dict(pc=0x0818813A))
                and _matches(tone['start_reply'], dict(address=CONTROL, width=2, value=2, pc=0x08188112, iteration=1))
                and type(tone['request'].get('write_ordinal')) is int
                and type(tone['idle_input'].get('write_baseline')) is int
                and tone['request']['write_ordinal'] == tone['idle_input']['write_baseline']+1
                and tone['start_reply'].get('request_write_ordinal') == tone['request']['write_ordinal']
                and _sha(tone['request'].get('frame_sha256'))
                and _sha(tone['request'].get('predecessor_history_sha256'))
                and 2 <= ((tone['native_sleep_return']['kernel_clock']-tone['native_sleep_call']['kernel_clock']) & 0xFFFFFFFF) < 0x80000000
                and type(tone.get('observed_absolute_writes')) is int and tone['observed_absolute_writes'] == total,
                'earlier keytone request/first native wait/reply or continuously observed cursor changed')
        _guard(tone2['request']['write_ordinal'] > tone1['request']['write_ordinal']
            and tone2.get('accepted_native_store') == tone2['request']
            and _matches(tone2.get('native_request_pre'), dict(pc=0x08188108))
            and _matches(tone2.get('native_request_commit'), dict(pc=0x0818810A))
            and all(record.get('frame_sha256') == tone2['request']['frame_sha256']
                for record in (tone2['native_request_pre'], tone2['native_request_commit'], tone2['native_sleep_call'], tone2['native_sleep_return']))
            and tone2['native_request_pre'].get('predecessor_history_sha256') == tone2['request']['predecessor_history_sha256'],
            'second keytone lacks its original continuously recorded pre/store/commit/first-wait history')
        prior_one = dict(address=CONTROL, width=2, value=1, pc=0x08188108)
        rewrite = self._control_stop
        _guard(_exact(ack.get('invalidating_native_write'), rewrite or prior_one)
            and _exact(tone1.get('invalidating_native_write'), rewrite or prior_one)
            and (tone2.get('invalidating_native_write') is None if rewrite is None
                 else _exact(tone2.get('invalidating_native_write'), rewrite))
            and isinstance(ack.get('request'), dict) and ack['request'].get('source') == 'observed-native-store'
            and _matches(ack.get('latest_input'), dict(address=CONTROL, width=2, value=2, pc=0x08188112, iteration=1)),
            'retired playback control histories do not match this actual third control3 transition')
        ff = dict(address=0x80500208, width=2, value=0xFF, pc=0x080D8EAA)
        analog_records = [
            ('captured_request', ff), ('captured_second_keytone_ff', ff),
            ('captured_second_keytone_zero', dict(address=0x80500208, width=2, value=0, pc=0x080D8EAA)),
            ('captured_second_shutdown_low2_clear', dict(address=0x80500208, width=2, value=0x1C,
                pc=0x081842BC, source_known_value=0x1F, known_mask=0x1F, unknown_mask=0xFFE0))]
        if not initial_order:
            analog_records.append(('captured_pending_ff_restart', ff))
        for key, expected in analog_records:
            _guard(_exact(analog.get(key), expected), 'native analog output history was reset or replaced')
        _guard(_exact(analog.get('partial_control_word'), dict(representative=0x1F, known_mask=0x1F, unknown_mask=0xFFE0))
            and (initial_order or not any(k in analog for k in ('mcu_partial_low2_clears', 'captured_partial_low2_clear',
                'mcu_second_queued_zero_requests', 'captured_second_queued_zero', 'mcu_third_queued_ff_requests', 'captured_third_queued_ff'))),
            'physical analog upper11 must remain unknown and alternate histories absent')
        if initial_order:
            native_object.validate_initial_history(self, analog, second)
        fixed = []
        for state, fields in ((first, ('invalidating_stop_write',)), (second, ('invalidating_stop_write',)),
            (tone1, ('invalidating_native_write', 'observed_absolute_writes')),
            (tone2, ('invalidating_native_write', 'observed_absolute_writes')), (ack, ('invalidating_native_write',))):
            normalized = dict(state)
            for key in fields:
                normalized.pop(key)
            fixed.append(_digest(normalized))
        return dict(first_stop=fixed[0], second_stop=fixed[1], first_keytone=fixed[2], second_keytone=fixed[3],
            initial_reply=fixed[4], afe=_digest(afe), vbi=_digest(vbi), analog=_digest(live_analog))

    def _first_context(self, *, committed):
        object_ = self._object_address()
        initial_order = native_object.descriptor(self) is not None
        early = self._early_string_stop()
        frame_sp = 0x27FEC if early is not None else FRAME_SP
        expected = {0: 1, 1: 1, 2: 0, 3: 6, 4: object_, 5: 0x1C54C, 6: 0, 7: 0x082482D8,
            10: 0x274B0, 11: MED_TCB-8, 13: frame_sp, 14: 0x081B5EA9,
            15: STOP_COMMIT_PC if committed else STOP_PC}
        _guard(all(type(self._regs(r)) is int and self._regs(r) == v for r, v in expected.items())
            and self._u32(0x40006594) == MED_TCB
            and self._ordinary(MED_TCB+0xC, 8) == struct.pack('<I', 0x5441534B)+b'MED\0',
            'third native playing-stop operands, MED task or frame changed')
        _guard(self._ordinary(object_, 2) == (b'\x03\x01' if committed else b'\x03\0')
            and self._ordinary(0x6B63C, 2) == bytes(2)
            and self._ordinary(0x6B578, 8) == struct.pack('<4H', 1, 0, 6, 0)
            and (early is not None and early_followup(self, 3, live=True) == early
                or early is None and all(self._u32(FRAME_SP+o) == v for o, v in
                    ((0x24, 0x081B5EA9), (0x4C, 0x0810BEC9), (0x64, 0x081B6761))))
            and (early is not None or (self._u32(0x46510) == 0x080E9195
            and all(self._u32(a) == v for a, v in ((0x29380, 0x080050FB), (0x293A0, 0x0800490D),
                (0x293B0, 0x0800498B), (0x293C0, 0x08030BEF), (0x293D0, 0x08039369), (0x293E8, 0x08030E65)))))
            and (early is not None or initial_order or (self._ordinary(0x712C6, 4) == bytes.fromhex('ed36ed36')
            and self._ordinary(0x735C, 6) == b'*\0' + b'1\0\0\0'
            and self._ordinary(0x42DF0, 6) == b'\xFF'*6
            and self._ordinary(0x42DF8, 12) == bytes.fromhex('000a010a0001010100170117')
            and self._ordinary(0x42E38, 2) == b'\x05\x06')),
            'released End down/up, native *1 editor/preprocessing parent or untouched ring changed')
        _guard(early is not None or initial_order and live_voice_stop(self, 6) or (
            self._ordinary(0x45BAC, 56) == struct.pack('<14I',
            0x10, 0, 5, 5, 0x08184AF9, 0x20040, 0x080D97F5, 0,
            0x08184AF9, 0x20040, 0x080D97F5, 0, 0x08184AF9, 0x20040)
            and self._ordinary(0x45B74, 8) == bytes(8)
            and self._ordinary(0x45B7C, 40) == struct.pack('<10I', *(
                (5, 5, 0x80500208, 0xFF, 0x80500208, 0, 0x80500208, 0xFF, 0x80500208, 0) if initial_order else
                (4, 4, 0x80500208, 0xFF, 0x80500208, 0xFF, 0x80500208, 0, 0x80500208, 0xFF)))),
            'actual playing AM5/5 and retained FF/FF/zero/FF register queue4/4 changed')
        self._registered()
        self._code()
        self._known_control(1)
        return self._parents()

    def observe_native_store(self, address, width, value, *, pc, sp=None):
        if (self._pre is not None and self._request is None and 'native_call_stop' in self._pre
                and (address, width, value, pc, sp) == (self._object_address() + 1, 1, 1, STOP_PC, 0x27FEC)):
            _guard(not self._saw_store and self._ordinary(address, 1) == bytes(1),
                'the early SOS stop byte was not observed before its native store')
            self._saw_store = True
            return True
        return super().observe_native_store(address, width, value, pc=pc, sp=sp)

    def observe_native_instruction(self, pc):
        _guard(type(pc) is int and self._regs(15) == pc, 'instruction observer is not at its actual PC')
        if pc == STOP_PC:
            if not self._ready():
                return False
            if (self._pre is not None and self._request is None and not self._saw_store
                and self._tick() == self._pre['device_tick']
                and self._u32(0x40005ED8) == self._pre['kernel_tick']
                and tuple(self._regs(r) for r in range(16)) == self._pre['registers']
                and self._first_context(committed=False) == self._pre['parents']):
                return True
            if self._request is not None or self._pre is not None:
                self._invalid = dict(pc=pc, reason='repeated third playing stop')
                return False
            parents = self._first_context(committed=False)
            early = self._early_string_stop()
            self._pre = dict(device_tick=self._tick(), kernel_tick=self._u32(0x40005ED8),
                parents=parents, registers=tuple(self._regs(r) for r in range(16)))
            if early is not None:
                self._pre['native_call_stop'] = early
            return True
        if pc == STOP_COMMIT_PC and self._pre is not None and self._request is None:
            parents = self._first_context(committed=True)
            _guard(self._saw_store and parents == self._pre['parents'], 'continuous third stop-store observation was lost')
            tick = self._tick()
            _guard(tick >= self._pre['device_tick'], 'third native stop commit predates its observed store')
            self._request = dict(source='continuously-observed-third-native-store', address=self._object_address() + 1,
                width=1, value=1, pc=STOP_PC, frame_sp=FRAME_SP,
                store_device_tick=self._pre['device_tick'], commit_device_tick=tick, parents=parents)
            early = self._early_string_stop()
            voice = voice_stop_receipt(self, 6)
            if early is not None:
                self._request['frame_sp'] = 0x27FEC
                self._request['native_call_stop_sha256'] = _digest(early)
                from .voice_dac_route_requests import checked_analog_record
                voice = dict(cursor=6, source_sha256=_digest(checked_analog_record(
                    self._analog()['captured_voice_dac_route_request'])['proof']))
            if voice is not None:
                self._request['sos_voice_stop'] = voice
            self._deadline, self._last_tick = tick+1, tick
            return True
        if pc == END_COMMIT and self._end_store and self._invalid is None:
            if native_voice_end(self, 6, 'third'):
                self._native_state2 = True
                return True
            _guard(self._event == 7 and self._stage == 7 and self._request is not None
                and self._completed == 7 and len(self._inputs) == 7 and self._tick_done and self._hisr_done
                and self._ordinary(self._object_address(), 2) == b'\x02\0' and self._u16(0x45BAC) == 0
                and self._u32(0x45BB4) == self._u32(0x45BB8) == 6 and self._vbi_stop is not None,
                'third native state2 requires its actual drained queue6/6 and pending839 output')
            self._native_state2 = True
            return True
        return super().observe_native_instruction(pc)

    def preflight_native_control_output(self, address, width, value, *, pc, sp=None):
        if address != CONTROL or not self._event:
            return False
        _guard(self.enabled is True and self._invalid is None
            and all(type(v) is int for v in (address, width, value, pc))
            and (width, value, pc, self._event, self._stage) == (2, 3, 0x080DCCA8, 6, 7)
            and self._control_stop is None and self._regs(15) == pc
            and self._regs(0) == 3 and self._regs(5) == 0x58000400,
            'only genuine third event6 native control3 may pass the retired output owners')
        self._progress(6)
        return True

    def write_override(self, address, width, value, *, pc, sp=None):
        if address == CONTROL and self._event:
            self.preflight_native_control_output(address, width, value, pc=pc, sp=sp)
            self._control_stop = dict(address=address, width=width, value=value, pc=pc)
            return False  # The real authoritative SHERIF owner must capture MCU3.
        if address != VBI_STOP or not self._event:
            return super().write_override(address, width, value, pc=pc, sp=sp)
        _guard(self.enabled is True and self._invalid is None
            and all(type(v) is int for v in (address, width, value, pc, sp))
            and (width, value, pc, self._event, self._stage) == (2, 0x839, 0x080D9844, 7, 7)
            and self._completed == 7 and len(self._inputs) == 7 and self._tick_done and self._hisr_done
            and self._vbi_stop is None and self._regs(15) == pc and self._regs(13) == sp
            and 0x400054B0 <= sp < sp+40 <= 0x40005CB0
            and self._ordinary(0x45BAC, 16) == struct.pack('<4I', 0, 0, 6, 6)
            and self._ordinary(0x45B78, 1) == b'\x01'
            and self._u32(0x45BE4) == 0x080D97F5 and self._u32(0x45BE8) == 0
            and self._regs(0) == 0 and self._regs(1) == 0x839 and self._regs(2) == 0x80320000
            and self._regs(4) == 0x45BAC and self._u32(sp) == 0x45BAC
            and self._u32(sp+4) == 0x080D977F and self._u32(sp+36) == 0x40003255,
            'only the actual sixth dequeued AM callback/queue6/6 shutdown839 is supported')
        self._code()
        _guard(self._parents() == self._request['parents'], 'third-stop immutable predecessor histories changed at shutdown')
        self._vbi_stop = dict(address=address, width=width, value=value, pc=pc)
        return True

    def snapshot(self):
        state = super().snapshot()
        state.update(policy='EMULATOR POLICY: one third WT stop after released End from *1; seven finite virtual notifications',
            request_scope='third playing stop only; original1/7/2/7/2 histories and budgets remain spent',
            subsequent_notifications_restarts_reads='unsupported; fourth stop, event8 and subsequent playback remain diagnostic')
        if self._pre is not None and 'native_call_stop' in self._pre:
            state['native_call_stop'] = self._pre['native_call_stop'].copy()
        if native_object.descriptor(self) is not None:
            state.update(policy='EMULATOR POLICY: one third WT playing stop after the actual second Wood start; seven finite virtual notifications',
                request_scope='third playing stop in the original cleanup order; earlier1/7/2/7/2 histories and budgets remain spent')
        return state
