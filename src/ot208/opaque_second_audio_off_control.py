"""One second native DP_AUDIO_CTRL2 clear; upper14 remain opaque.

This is MCU same-word output confinement, not a DSP input or acknowledgement.
The first clear and the separately approved second WT history are never reset.
"""
import hashlib
import json
import struct

from .opaque_audio_off_control import (
    OpaqueDSPAudioOffControl, ADDRESS, READ_PC, STORE_PC, AM_BASE,
    FLAG_ADDRESS, OFF_FLAG_ADDRESS, KNOWN_MASK, UNKNOWN_MASK, PATH, _guard)
from .provisioning import UNLOCKED_SHA256


FRAME_SP = 0x40005C34
SECOND_COUNTER = 'second_audio_ctrl2_clears'


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True,
        separators=(',', ':')).encode('ascii')).hexdigest()


def _matches(state, expected):
    return isinstance(state, dict) and all(
        type(state.get(key)) is type(value) and state[key] == value
        for key, value in expected.items())


from .wt_early_sos_stop import consumed_voice_off, retained_voice


class OpaqueSecondDSPAudioOffControl(OpaqueDSPAudioOffControl):
    def __init__(self, firmware_data, *, memory_read, registers,
                 sherif_snapshot, record_partial, word_known_mask,
                 first_audio_off_snapshot, second_wt_snapshot, enabled=False):
        if not callable(first_audio_off_snapshot) or not callable(second_wt_snapshot):
            raise ValueError('Second opaque audio-off requires both actual predecessor histories')
        super().__init__(firmware_data, memory_read=memory_read, registers=registers,
            sherif_snapshot=sherif_snapshot, record_partial=record_partial,
            word_known_mask=word_known_mask, enabled=enabled)
        self._first, self._second = first_audio_off_snapshot, second_wt_snapshot
        self._parents_hash = None

    def _retained_voice(self):
        return retained_voice(self._second(), 4)

    def observe_instruction(self, pc, *, r0=None, r1=None, r2=None, cpsr=None, sp=None):
        if self.sequence_pending and self._entry[14] == 0x080D983B:
            return self._observe_retained_tone(pc, r0=r0, r1=r1, r2=r2, cpsr=cpsr, sp=sp)
        return super().observe_instruction(pc, r0=r0, r1=r1, r2=r2, cpsr=cpsr, sp=sp)

    def _ready(self):
        second = self._second()
        return _matches(second, dict(issued_notifications=7,
            completed_native_tick_events=7, event_stage=7, sequence_pending=False)) and (
                self._retained_voice() or isinstance(second.get('captured_pending_vbi839'), dict))

    def _parents(self):
        first, second = self._first(), self._second()
        _guard(_matches(first, dict(enabled=True, firmware_sha256=UNLOCKED_SHA256,
            address=ADDRESS, read_pc=READ_PC, store_pc=STORE_PC, clobber_gate=PATH[-1],
            issued=True, completed=True, sequence_pending=False,
            board_store_validated=True, global_store_observed=True,
            known_mask=KNOWN_MASK, unknown_mask=UNKNOWN_MASK, representative=0)),
            'the completed first opaque clear history is absent or changed')
        _guard(_matches(second, dict(enabled=True, firmware_sha256=UNLOCKED_SHA256,
            recorded_native_stop_requests=1, issued_notifications=7,
            completed_native_tick_events=7, event_stage=7, sequence_pending=False,
            native_state2_observed=False, invalidating_stop_write=None, next_deadline=None)),
            'the actual second seven-event shutdown is incomplete or changed')
        request = second.get('request')
        stop_byte=request.get('address') if isinstance(request,dict) else None
        _guard(_matches(request, dict(source='continuously-observed-second-native-store',
            width=1, value=1, pc=0x080E90CE, frame_sp=0x27FE4))
            and type(stop_byte) is int and 0<stop_byte-1<stop_byte-1+0x34<=0x100000
            and not (stop_byte-1)&3
            and type(request.get('store_device_tick')) is int
            and type(request.get('commit_device_tick')) is int
            and 0 <= request['store_device_tick'] <= request['commit_device_tick']
            and isinstance(request.get('parents'), dict),
            'the second shutdown lacks its continuously observed native request')
        for key, record in (
            ('captured_native_stop_clear', dict(address=stop_byte, width=1, value=0, pc=0x0813D390)),
            ('captured_native_control3', dict(address=0x5800041C, width=2, value=3, pc=0x080DCCA8)),
            ('captured_pending_vbi839', dict(address=0x80320004, width=2, value=0x839, pc=0x080D9844))):
            if key == 'captured_pending_vbi839' and self._retained_voice():
                continue
            _guard(_matches(second.get(key), record) and set(second[key]) == set(record),
                   'the second native stop, control3 or839 output history changed')
        events = second.get('virtual_inputs')
        _guard(isinstance(events, list) and len(events) == 7,
               'the second service must retain exactly its seven spent notifications')
        tick = request['commit_device_tick']
        for ordinal, event in enumerate(events, 1):
            expected = dict(ordinal=ordinal, logical_source=31, mailbox=0x58000008,
                            notification=19, control=0 if ordinal == 7 else 2)
            _guard(_matches(event, expected) and set(event) == set(expected) | {'device_tick'}
                and type(event.get('device_tick')) is int and event['device_tick'] > tick,
                'the seven spent notification values or chronology changed')
            tick = event['device_tick']
        return _digest((first, second))

    def _context(self):
        if self._retained_voice():
            _guard(consumed_voice_off(self, 4),
                   'native SOS shutdown callback or retained tone changed')
        else:
            _guard(self._ordinary(AM_BASE, 48) == struct.pack('<12I',
                0, 0, 4, 4, 0x08184AF9, 0x20040, 0x080D97F5, 0,
                0x08184AF9, 0x20040, 0x080D97F5, 0)
                and self._word(FLAG_ADDRESS, 1) == self._word(OFF_FLAG_ADDRESS, 1) == 1,
                'the second native audio-off queue4/4, packets or flag bytes changed')
        parents = self._parents()
        if self._parents_hash is not None:
            _guard(parents == self._parents_hash,
                   'first or second shutdown history changed during opaque confinement')
        return parents

    def _metadata(self, expected_mask):
        # This second computation starts with the first clear's two known zero
        # bits. Repeating it establishes no further bit or full-word value.
        digest = super()._metadata(KNOWN_MASK)
        count = self._sherif().get('counts', {}).get(SECOND_COUNTER, 0)
        _guard(type(count) is int and count == int(self._global_store),
               'the second partial-clear publication was missing, replayed or pre-existing')
        return digest

    def read_override(self, address, width, *, pc, sp, r2=None):
        if not self.enabled or address != ADDRESS or self._issued:
            return None
        if not self._ready():
            return None  # Startup and the first shutdown retain their old owner.
        _guard(all(type(value) is int for value in (address, width, pc, sp))
            and width == 2 and pc == READ_PC and sp == (0x40005C34 if self._retained_voice() else FRAME_SP),
            'only the captured second native halfword clear is supported')
        entry = tuple(self._regs(n) for n in range(15))
        tone = self._retained_voice()
        _guard(all(type(value) is int for value in entry) and self._regs(15) == READ_PC
            and entry[0] == ADDRESS and entry[1] == (0x400 if tone else 0x45B74)
            and entry[2] == (5 if tone else 0x80320000)
            and entry[4] == AM_BASE and entry[5] == 1 and entry[13] == sp
            and entry[14] == (0x080D983B if tone else 0x080D9853)
            and (r2 is None or type(r2) is int and r2 == entry[2]),
            'second native audio-off operands or caller changed')
        _guard(self._word(sp) == AM_BASE and self._word(sp + 4) == 0x080D977F
            and self._word(sp + 36) == 0x40003255,
            'the second callback, dispatcher or copied-frame return chain changed')
        self._code()
        parents = self._context()
        digest = self._metadata(KNOWN_MASK)
        self._entry, self._sp, self._frame = entry, sp, self._ordinary(sp, 40)
        self._known_hash, self._parents_hash = digest, parents
        self._issued, self._step = True, 0
        return 0  # Same-word opaque representative; upper14 never become known.

    def snapshot(self):
        state = super().snapshot()
        state.update(policy='MCU OUTPUT CONFINEMENT: second exact audio-off clear; upper14 remain unknown',
            request_scope='second consumed AM queue4/4 callback only; first history unchanged',
            predecessor_history_sha256=self._parents_hash,
            source_known_mask=KNOWN_MASK, source_unknown_mask=UNKNOWN_MASK)
        return state
