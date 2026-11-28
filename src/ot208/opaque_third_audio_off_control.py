"""One third native DP_AUDIO_CTRL2 clear, retaining all unknown upper14 bits.

Only the original LSR2/LSL2/same-word STRH and register/flag clobber path are
admitted. This is CPU output confinement, never a DSP reply or completion.
"""
import struct

from .opaque_audio_off_control import (
    OpaqueDSPAudioOffControl, ADDRESS, READ_PC, STORE_PC, AM_BASE,
    FLAG_ADDRESS, OFF_FLAG_ADDRESS, KNOWN_MASK, UNKNOWN_MASK, PATH, _guard)
from .opaque_second_audio_off_control import _digest, _matches
from .provisioning import UNLOCKED_SHA256


FRAME_SP = 0x40005C34
THIRD_COUNTER = 'third_audio_ctrl2_clears'


from .wt_early_sos_stop import consumed_voice_off, retained_voice


class OpaqueThirdDSPAudioOffControl(OpaqueDSPAudioOffControl):
    def __init__(self, firmware_data, *, memory_read, registers, sherif_snapshot,
                 record_partial, word_known_mask, first_audio_off_snapshot,
                 second_audio_off_snapshot, third_wt_snapshot, enabled=False):
        if any(not callable(fn) for fn in (first_audio_off_snapshot, second_audio_off_snapshot, third_wt_snapshot)):
            raise ValueError('Third opaque audio-off requires both preserved clear histories and the actual third stop')
        super().__init__(firmware_data, memory_read=memory_read, registers=registers,
            sherif_snapshot=sherif_snapshot, record_partial=record_partial,
            word_known_mask=word_known_mask, enabled=enabled)
        self._first, self._second, self._third = first_audio_off_snapshot, second_audio_off_snapshot, third_wt_snapshot
        self._parents_hash = None

    def _retained_voice(self):
        return retained_voice(self._third(), 6)

    def observe_instruction(self, pc, *, r0=None, r1=None, r2=None, cpsr=None, sp=None):
        if self.sequence_pending and self._entry[14] == 0x080D983B:
            return self._observe_retained_tone(pc, r0=r0, r1=r1, r2=r2, cpsr=cpsr, sp=sp)
        return super().observe_instruction(pc, r0=r0, r1=r1, r2=r2, cpsr=cpsr, sp=sp)

    def _ready(self):
        state = self._third()
        return _matches(state, dict(issued_notifications=7, completed_native_tick_events=7,
            event_stage=7, sequence_pending=False)) and (
                self._retained_voice() or isinstance(state.get('captured_pending_vbi839'), dict))

    def _object_address(self):
        """Retain the actual third stop's player, never today's allocation."""
        state = self._third()
        request = state.get('request') if isinstance(state, dict) else None
        address = request.get('address') if isinstance(request, dict) else None
        _guard(_matches(request, dict(source='continuously-observed-third-native-store',
            width=1, value=1, pc=0x080E90CE,
            frame_sp=0x27FEC if 'native_call_stop' in state else 0x27FE4))
            and type(address) is int and 0 < address-1 < address-1+0x34 <= 0x100000
            and not (address-1) & 3,
            'third clear lacks its actual continuously observed aligned player request')
        return address-1

    def _parents(self):
        first, second, third = self._first(), self._second(), self._third()
        completed = dict(enabled=True, firmware_sha256=UNLOCKED_SHA256, address=ADDRESS,
            read_pc=READ_PC, store_pc=STORE_PC, clobber_gate=PATH[-1], issued=True, completed=True,
            sequence_pending=False, board_store_validated=True, global_store_observed=True,
            known_mask=KNOWN_MASK, unknown_mask=UNKNOWN_MASK, representative=0)
        for state, name in ((first, 'first'), (second, 'second')):
            _guard(_matches(state, completed), 'the intact completed ' + name + ' opaque clear is required')
        _guard(_matches(second, dict(source_known_mask=KNOWN_MASK, source_unknown_mask=UNKNOWN_MASK))
            and isinstance(second.get('predecessor_history_sha256'), str)
            and len(second['predecessor_history_sha256']) == 64
            and all(c in '0123456789abcdef' for c in second['predecessor_history_sha256']),
            'the second clear must retain its original two-bit source and predecessor proof')
        _guard(_matches(third, dict(enabled=True, firmware_sha256=UNLOCKED_SHA256,
            recorded_native_stop_requests=1, issued_notifications=7, completed_native_tick_events=7,
            event_stage=7, sequence_pending=False, native_state2_observed=False,
            invalidating_stop_write=None, next_deadline=None)),
            'the third seven-event shutdown must be complete and awaiting its native end handler')
        request = third.get('request')
        keys = {'first_stop', 'second_stop', 'first_keytone', 'second_keytone', 'initial_reply', 'afe', 'vbi', 'analog'}
        stop_byte = self._object_address() + 1
        _guard(_matches(request, dict(source='continuously-observed-third-native-store', address=stop_byte,
            width=1, value=1, pc=0x080E90CE,
            frame_sp=0x27FEC if 'native_call_stop' in third else 0x27FE4))
            and type(request.get('store_device_tick')) is int and type(request.get('commit_device_tick')) is int
            and 0 <= request['store_device_tick'] <= request['commit_device_tick']
            and isinstance(request.get('parents'), dict) and set(request['parents']) == keys
            and all(isinstance(value, str) and len(value) == 64
                and all(c in '0123456789abcdef' for c in value) for value in request['parents'].values()),
            'third shutdown lacks its actual pre/store/commit token and preserved1/7/2/7/2 parents')
        for key, expected in (
            ('captured_native_stop_clear', dict(address=stop_byte, width=1, value=0, pc=0x0813D390)),
            ('captured_native_control3', dict(address=0x5800041C, width=2, value=3, pc=0x080DCCA8)),
            ('captured_pending_vbi839', dict(address=0x80320004, width=2, value=0x839, pc=0x080D9844))):
            if key == 'captured_pending_vbi839' and self._retained_voice():
                continue
            _guard(_matches(third.get(key), expected) and set(third[key]) == set(expected),
                'third native stop-clear/control3/839 output history changed')
        events = third.get('virtual_inputs')
        _guard(isinstance(events, list) and len(events) == 7, 'third shutdown must retain exactly its seven spent inputs')
        previous = request['commit_device_tick']
        for ordinal, event in enumerate(events, 1):
            expected = dict(ordinal=ordinal, logical_source=31, mailbox=0x58000008,
                notification=19, control=0 if ordinal == 7 else 2)
            _guard(_matches(event, expected) and set(event) == set(expected) | {'device_tick'}
                and type(event.get('device_tick')) is int and event['device_tick'] > previous,
                'third finite notification values or chronology changed')
            previous = event['device_tick']
        return _digest((first, second, third))

    def _context(self):
        if self._retained_voice():
            _guard(consumed_voice_off(self, 6),
                   'native SOS shutdown callback or retained tone changed')
        else:
            _guard(self._ordinary(AM_BASE, 64) == struct.pack('<16I',
                0, 0, 6, 6, 0x08184AF9, 0x20040, 0x080D97F5, 0,
                0x08184AF9, 0x20040, 0x080D97F5, 0, 0x08184AF9, 0x20040, 0x080D97F5, 0)
                and self._word(FLAG_ADDRESS, 1) == self._word(OFF_FLAG_ADDRESS, 1) == 1
                and self._ordinary(self._object_address(), 2) == b'\x05\0'
                and self._ordinary(0x6B578, 8) == struct.pack('<4H', 0, 1, 6, 0)
                and self._ordinary(0x6B63C, 2) == b'\x04\x04',
                'third native AM6/6 callback slot, request flags, state5 or ending ring changed')
        parents = self._parents()
        if self._parents_hash is not None:
            _guard(parents == self._parents_hash, 'preserved clear/third-stop histories changed during opaque confinement')
        return parents

    def _metadata(self, expected_mask):
        # Both earlier computations already establish these exact two zeros.
        # Repeating their native RMW adds no bit and no full-word knowledge.
        digest = super()._metadata(KNOWN_MASK)
        counts = self._sherif().get('counts', {})
        _guard(type(counts.get('second_audio_ctrl2_clears')) is int and counts['second_audio_ctrl2_clears'] == 1,
            'the original second clear publication must remain present and unchanged')
        count = counts.get(THIRD_COUNTER, 0)
        _guard(type(count) is int and count == int(self._global_store),
            'the separate third partial-clear publication is missing, pre-existing or replayed')
        return digest

    def read_override(self, address, width, *, pc, sp, r2=None):
        if not self.enabled or address != ADDRESS or self._issued:
            return None
        if not self._ready():
            return None
        _guard(all(type(value) is int for value in (address, width, pc, sp))
            and width == 2 and pc == READ_PC and sp == (0x40005C34 if self._retained_voice() else FRAME_SP),
            'only the exact third native H16 control clear at its captured frame is supported')
        entry = tuple(self._regs(n) for n in range(15))
        tone = self._retained_voice()
        expected = (ADDRESS, 0x400 if tone else 0x45B74, 7 if tone else 0x80320000,
            4, AM_BASE, 1, 0x580002A4, 0, 19, 1, 0x400054B0, 0x40007BD4, 0x080D9651,
            sp, 0x080D983B if tone else 0x080D9853)
        _guard(all(type(value) is int for value in entry) and entry == expected and self._regs(15) == READ_PC
            and (r2 is None or type(r2) is int and r2 == entry[2]),
            'third native audio-off operands/task/copied caller differ from the actual request')
        _guard(self._word(sp) == AM_BASE and self._word(sp+4) == 0x080D977F
            and self._word(sp+36) == 0x40003255,
            'third callback/dispatcher/copied audio-frame return chain changed')
        self._code()
        parents, digest = self._context(), self._metadata(KNOWN_MASK)
        self._entry, self._sp, self._frame = entry, sp, self._ordinary(sp, 40)
        self._known_hash, self._parents_hash = digest, parents
        self._issued, self._step = True, 0
        return 0  # Same-word opaque representative only; upper14 remain unknown.

    def snapshot(self):
        state = super().snapshot()
        state.update(policy='MCU OUTPUT CONFINEMENT: third exact audio-off clear; upper14 remain unknown',
            request_scope='third consumed AM6/6 callback only; first and second clear histories unchanged',
            predecessor_history_sha256=self._parents_hash,
            source_known_mask=KNOWN_MASK, source_unknown_mask=UNKNOWN_MASK)
        return state

    def validate_state(self):
        """Archives retain unissued or fully disposed proof, never a live echo.

        The native frame and predecessor hashes are owned receipts. Do not
        re-read expired stack bytes or recompute a later-mutated owner graph.
        """
        names = ('enabled', '_issued', '_completed', '_board_store', '_global_store',
            '_step', '_last_pc', '_sp', '_entry', '_frame', '_known_hash', '_parents_hash')
        _guard(all(hasattr(self, name) for name in names), 'archived third-clear receipt field is missing')
        _guard(all(type(getattr(self, name)) is bool for name in
            ('enabled', '_issued', '_completed', '_board_store', '_global_store')),
            'archived third-clear stage flags must be typed booleans')
        if not self._issued:
            _guard(not (self._completed or self._board_store or self._global_store)
                and all(getattr(self, name) is None for name in
                    ('_step', '_last_pc', '_sp', '_entry', '_frame', '_known_hash', '_parents_hash')),
                'unissued third clear cannot contain a store, prefix or invented source')
            return
        sha = lambda value: type(value) is str and len(value) == 64 and all(c in '0123456789abcdef' for c in value)
        tone = self._retained_voice()
        expected_sp = 0x40005C34 if tone else FRAME_SP
        expected = (ADDRESS, 0x400 if tone else 0x45B74, 7 if tone else 0x80320000,
            4, AM_BASE, 1, 0x580002A4, 0, 19, 1, 0x400054B0, 0x40007BD4, 0x080D9651,
            expected_sp, 0x080D983B if tone else 0x080D9853)
        _guard(self._completed and self._board_store and self._global_store
            and self._step is None and type(self._last_pc) is int and self._last_pc == PATH[-1]
            and type(self._sp) is int and self._sp == expected_sp
            and type(self._entry) is tuple and self._entry == expected
            and all(type(value) is int for value in self._entry)
            and type(self._frame) is bytes and len(self._frame) == 40
            and self._frame[:8] == struct.pack('<2I', AM_BASE, 0x080D977F)
            and self._frame[36:] == struct.pack('<I', 0x40003255)
            and sha(self._known_hash) and sha(self._parents_hash),
            'completed third clear lacks its actual entry/source/store/clobber receipts')
