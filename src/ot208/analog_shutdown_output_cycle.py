"""Bounded native analog shutdown proofs, with a prospective cycle3 descriptor.

The two existing instruction proofs are reused without generating any result:
documented low5=1F determines the nonzero branch, then native code clears low2
while echoing unknown upper11. Future serials, zero reads and engine effects
remain diagnostic. Older owners and their exact records are untouched.
"""
from copy import deepcopy
import struct

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256
from .opaque_analog_audio_power_read import (
    OpaqueAnalogAudioPowerRead, ADDRESS, READ_PC as NONZERO_PC,
    FRAME_SP as NONZERO_SP, PATH as NONZERO_PATH, _digest)
from .opaque_analog_audio_power_low2_clear import (
    READ_PC as LOW2_PC, STORE_PC, FRAME_SP as LOW2_SP,
    PATH as LOW2_PATH, WINDOWS as LOW2_WINDOWS)


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 native analog shutdown cycle: ' + detail)


def _matches(state, expected):
    return isinstance(state, dict) and all(type(state.get(k)) is type(v) and state[k] == v
                                          for k, v in expected.items())


def _exact(state, expected):
    return _matches(state, expected) and set(state) == set(expected)


class AnalogShutdownOutputCycle(OpaqueAnalogAudioPowerRead):
    def __init__(self, firmware_data, *, cycle_serial=3, memory_read, registers,
                 authored_power_word, analog_power_snapshot, stop_snapshot,
                 audio_off_snapshot, afe_start_snapshot, prior_read_snapshot,
                 prior_low2_snapshot, zero_snapshot, ff_snapshot,
                 record_partial_clear, enabled=False):
        if type(cycle_serial) is not int or cycle_serial != 3:
            raise ValueError('Only the prospective shutdown cycle3 descriptor is supported')
        callbacks = (audio_off_snapshot, prior_read_snapshot, prior_low2_snapshot,
                     zero_snapshot, ff_snapshot, record_partial_clear)
        if any(not callable(fn) for fn in callbacks):
            raise ValueError('Shutdown cycle requires actual predecessor and publication callbacks')
        super().__init__(firmware_data, memory_read=memory_read, registers=registers,
            analog_power_snapshot=analog_power_snapshot, authored_power_word=authored_power_word,
            afe_start_snapshot=afe_start_snapshot, wt_stop_snapshot=stop_snapshot, enabled=enabled)
        self.cycle_serial = cycle_serial
        self._off, self._prior_read, self._prior_low2 = audio_off_snapshot, prior_read_snapshot, prior_low2_snapshot
        self._zero, self._ff, self._record = zero_snapshot, ff_snapshot, record_partial_clear
        self._phase = None
        self._nonzero_done = self._low2_issued = self._low2_done = False
        self._board_store = self._global_store = False
        self._source_analog = self._fixed_parents = self._last_pc = None
        self._nonzero_history = None

    @property
    def pending(self):
        return self.sequence_pending

    def _code(self):
        if self._phase != 'low2':
            return super()._code()
        for address, size in LOW2_WINDOWS:
            offset = address - 0x08000000
            _guard(self._ordinary(address, size) == self._image[offset:offset + size],
                   'native low-bit tests, same-word echo or caller code changed')

    def _context_for(self, phase):
        source = self._analog() if self._source_analog is None else self._source_analog
        initial_order = isinstance(source, dict) and 'captured_partial_low2_clear' in source
        object_ = self._object_address()
        # Exact prospective descriptor; no count is inferred from serial3.
        _guard(self._ordinary(0x45B74, 8) == bytes.fromhex('0000000001000000')
            and self._ordinary(0x45BAC, 64) == struct.pack('<16I',
                0, 0, 6, 6, *(0x08184AF9, 0x20040, 0x080D97F5, 0) * 3)
            and self._ordinary(0x45B7C, 40) == struct.pack('<10I', *(
                (5, 5, ADDRESS, 0xFF, ADDRESS, 0, ADDRESS, 0xFF, ADDRESS, 0) if initial_order else
                (4, 4, ADDRESS, 0xFF, ADDRESS, 0xFF, ADDRESS, 0, ADDRESS, 0xFF)))
            and self._ordinary(object_, 2) == b'\x02\0'
            and self._ordinary(0x6B63C, 2) == b'\x04\x04',
            'cycle3 descriptor requires native state2, drained ring, AM6/6 and register queue4/4')
        if phase == 'nonzero':
            _guard(self._ordinary(NONZERO_SP + 0x18, 16) == struct.pack('<4I',
                0x45BAC, 1, 0x580002A4, 0x080D9785)
                and self._u32(NONZERO_SP + 0x44) == 0x40003255,
                'native manager/copied-frame return chain changed')
        else:
            _guard(self._u32(LOW2_SP + 0x20) == 0x45B74
                and self._u32(LOW2_SP + 0x34) == 0x080E9673
                and self._u32(LOW2_SP + 0x54) == 0x081D79E1
                and self._u32(LOW2_SP + 0x5C) == 0x08101AE3,
                'native L1AUDIO driver/configuration return chain changed')

    def _context(self):
        return self._context_for(self._phase)

    def _object_address(self):
        state = self._wt()
        request = state.get('request') if isinstance(state, dict) else None
        address = request.get('address') if isinstance(request, dict) else None
        _guard(_matches(request, dict(source='continuously-observed-third-native-store',
            width=1, value=1, pc=0x080E90CE, frame_sp=0x27FE4))
            and type(address) is int and 0 < address-1 < address-1+0x34 <= 0x100000
            and not (address-1) & 3,
            'cycle3 lacks its retained continuously observed third-stop player')
        return address-1

    @staticmethod
    def _publication():
        return dict(cycle_serial=3, address=ADDRESS, width=2, value=0x1C, pc=STORE_PC,
                    source_known_value=0x1F, known_mask=0x1F, unknown_mask=0xFFE0)

    def _metadata(self):
        analog, wt, off, afe, old_read, old_low2, zero, ff = (
            self._analog(), self._wt(), self._off(), self._afe(), self._prior_read(),
            self._prior_low2(), self._zero(), self._ff())
        source = analog if self._source_analog is None else self._source_analog
        initial_order = isinstance(source, dict) and 'captured_partial_low2_clear' in source
        common = dict(enabled=True, firmware_sha256=UNLOCKED_IMAGE_SHA256, sequence_pending=False)
        source_expected = dict(mcu_power_requests=1, pending_analog_power_request=True,
            authored_configuration_word=0xFF, documented_rw_control_mask=0x1F,
            mcu_second_shutdown_low2_clears=1, mcu_second_keytone_zero_requests=1,
            mcu_second_keytone_ff_requests=1)
        if not initial_order:
            source_expected['mcu_pending_ff_restart_requests'] = 1
        for state, expected, name in (
            (source, source_expected, 'source analog'),
            (wt, dict(recorded_native_stop_requests=1, issued_notifications=7,
                completed_native_tick_events=7, event_stage=7, native_state2_observed=True,
                invalidating_stop_write=None, next_deadline=None), 'continuously observed native stop'),
            (off, dict(issued=True, completed=True, board_store_validated=True,
                global_store_observed=True, known_mask=3, unknown_mask=0xFFFC, representative=0,
                address=0x5800037E, read_pc=0x080D9856, store_pc=0x080D985C,
                clobber_gate=0x080D978A), 'completed audio-off clear'),
            (afe, dict(mcu_start_requests=1, pending_engine_request=True, mcu_configuration_reads=1,
                mcu_configuration_reasserts=1, shared_operation_bus_word=1), 'original pending AFE'),
            (old_read, dict(issued=True, completed=True, known_mask=0x1F, unknown_mask=0xFFE0,
                representative=0x1F, address=ADDRESS, read_pc=NONZERO_PC), 'prior nonzero proof'),
            (old_low2, dict(issued=True, completed=True, board_store_validated=True,
                global_store_observed=True, known_mask=0x1F, unknown_mask=0xFFE0,
                representative=0x1C, address=ADDRESS, read_pc=LOW2_PC, store_pc=STORE_PC), 'prior low2 proof'),
            (zero, dict(mcu_zero_requests=1, pending_power_request=True, representative=0,
                known_mask=0x1F, unknown_mask=0xFFE0), 'second-tone zero'),
            (ff, dict(mcu_ff_requests=1, pending_power_request=True, authored_bus_word=0xFF,
                representative=0x1F, known_mask=0x1F, unknown_mask=0xFFE0), 'second-tone FF')):
            _guard(_matches(state, common | expected), 'actual ' + name + ' history is absent or changed')
        first = dict(address=ADDRESS, width=2, value=0xFF, pc=0x080D8EAA)
        zero_word = dict(first, value=0)
        old_partial = dict(address=ADDRESS, width=2, value=0x1C, pc=STORE_PC,
                           source_known_value=0x1F, known_mask=0x1F, unknown_mask=0xFFE0)
        source_records = [
            ('captured_request', first),
            ('captured_second_shutdown_low2_clear', old_partial),
            ('captured_second_keytone_zero', zero_word), ('captured_second_keytone_ff', first)]
        if initial_order:
            source_records += [('captured_partial_low2_clear', old_partial),
                ('captured_second_queued_zero', zero_word), ('captured_third_queued_ff', first)]
            _guard(all(type(source.get(k)) is int and source[k] == 1 for k in
                ('mcu_partial_low2_clears', 'mcu_second_queued_zero_requests', 'mcu_third_queued_ff_requests'))
                and 'mcu_pending_ff_restart_requests' not in source and 'captured_pending_ff_restart' not in source,
                'original-cleanup analog prefix is incomplete or mixed with a restart')
        else:
            source_records.append(('captured_pending_ff_restart', first))
        _guard(all(_exact(source.get(key), expected) for key, expected in source_records)
            and _exact(source.get('partial_control_word'), dict(representative=0x1F, known_mask=0x1F, unknown_mask=0xFFE0))
            and not any(k in source for k in ('mcu_shutdown_cycle_low2_clears', 'captured_shutdown_cycle_low2'))
            and (initial_order or not any(k in source for k in ('captured_partial_low2_clear',
                'captured_second_queued_zero', 'captured_third_queued_ff'))),
            'source analog history is mixed with another ordering or future publication')
        for state, expected in ((zero, zero_word), (ff, first)):
            request = state.get('captured_request')
            _guard(isinstance(request, dict) and set(request) == set(expected) | {'proof'}
                and _matches(request, expected) and isinstance(request.get('proof'), dict),
                'queued output capture or typed provenance is missing')
        zp, fp = zero['captured_request']['proof'], ff['captured_request']['proof']
        for proof, fields in ((zp, ('keytone_request_sha256', 'keytone_sleep_call_sha256',
                                  'source_analog_history_sha256', 'predecessor_history_sha256')),
                              (fp, ('keytone_request_sha256', 'keytone_sleep_call_sha256',
                                    'zero_request_sha256', 'source_analog_zero_history_sha256',
                                    'predecessor_history_sha256'))):
            _guard(all(type(proof.get(k)) is str and len(proof[k]) == 64
                and all(c in '0123456789abcdef' for c in proof[k]) for k in fields)
                and type(proof.get('keytone_request_write_ordinal')) is int
                and proof['keytone_request_write_ordinal'] > 0,
                'typed actual request/wait/source-history digests are required')
        _guard(fp.get('zero_request_sha256') == _digest(zero['captured_request'])
            and all(type(zp.get(k)) is type(fp.get(k)) and zp.get(k) == fp.get(k)
                for k in ('keytone_request_sha256', 'keytone_sleep_call_sha256', 'keytone_request_write_ordinal')),
            'queued zero/FF no longer bind the same actual native request/wait')
        before_ff = deepcopy(source)
        for key in ('mcu_second_keytone_ff_requests', 'captured_second_keytone_ff'):
            before_ff.pop(key)
        before_ff.update(authored_configuration_word=0,
            partial_control_word=dict(representative=0, known_mask=0x1F, unknown_mask=0xFFE0))
        _guard(fp.get('source_analog_zero_history_sha256') == _digest(before_ff),
               'source FF does not preserve the exact previously captured zero authority')
        before_zero = deepcopy(before_ff)
        for key in ('mcu_second_keytone_zero_requests', 'captured_second_keytone_zero'):
            before_zero.pop(key)
        before_zero.update(authored_configuration_word=0x1C,
            partial_control_word=dict(representative=0x1C, known_mask=0x1F, unknown_mask=0xFFE0))
        _guard(zp.get('source_analog_history_sha256') == _digest(before_zero)
            and type(fp.get('keytone_observed_write_count')) is int
            and fp['keytone_observed_write_count'] >= fp['keytone_request_write_ordinal']
            and type(fp.get('known_gain_word')) is int and fp['known_gain_word'] == 0x44,
            'the source zero/FF chain or actual known gain/cursor changed')
        request = wt.get('request')
        stop_byte = self._object_address() + 1
        _guard(_matches(request, dict(source='continuously-observed-third-native-store',
            address=stop_byte, width=1, value=1, pc=0x080E90CE, frame_sp=0x27FE4))
            and isinstance(request.get('parents'), dict) and request['parents'].get('analog') == _digest(source),
            'fresh stop request does not bind this intact source analog history')
        for key, expected in (
            ('captured_native_stop_clear', dict(address=stop_byte, width=1, value=0, pc=0x0813D390)),
            ('captured_native_control3', dict(address=0x5800041C, width=2, value=3, pc=0x080DCCA8)),
            ('captured_pending_vbi839', dict(address=0x80320004, width=2, value=0x839, pc=0x080D9844))):
            _guard(_exact(wt.get(key), expected), 'actual stop/command3/VBI839 output history changed')
        _guard(isinstance(wt.get('virtual_inputs'), list) and len(wt['virtual_inputs']) == 7
            and all(_matches(row, dict(ordinal=n+1, logical_source=31, mailbox=0x58000008,
                notification=19, control=2 if n < 6 else 0)) for n, row in enumerate(wt['virtual_inputs'])),
            'the seven spent stop inputs changed')
        expected_analog = deepcopy(source)
        if self._global_store:
            expected_analog.update(authored_configuration_word=0x1C, mcu_shutdown_cycle_low2_clears=1,
                captured_shutdown_cycle_low2=[self._publication()],
                partial_control_word=dict(representative=0x1C, known_mask=0x1F, unknown_mask=0xFFE0))
        _guard(analog == expected_analog and type(self._word()) is int
            and self._word() == (0x1C if self._global_store else 0xFF),
            'current analog authority lost old records, reserved uncertainty or accepted-store provenance')
        fixed = _digest((wt, off, afe, old_read, old_low2, zero, ff))
        _guard(self._fixed_parents is None or fixed == self._fixed_parents,
               'immutable predecessor histories changed during the native proof')
        return _digest((analog, wt, off, afe, old_read, old_low2, zero, ff)), fixed

    def read_override(self, address, width, *, pc, sp=None, r2=None):
        if address != ADDRESS or not self.enabled or self._low2_done:
            return None
        wt = self._wt()
        if not (isinstance(wt, dict) and wt.get('native_state2_observed') is True):
            return None
        _guard(not self.sequence_pending, 'another analog read occurred while unknown bits were live')
        phase = 'low2' if self._nonzero_done else 'nonzero'
        expected_pc, expected_sp = (LOW2_PC, LOW2_SP) if phase == 'low2' else (NONZERO_PC, NONZERO_SP)
        _guard(all(type(v) is int for v in (address, width, pc, sp))
            and (address, width, pc, sp) == (ADDRESS, 2, expected_pc, expected_sp),
            'only the exact next native halfword proof is supported')
        entry = tuple(self._regs(n) for n in range(15))
        expected = ({0: 4, 1: 0x80500200, 2: 0, 3: 0, 4: 0x45BA4, 5: 0x45B24,
                     6: 0, 7: 0, 13: LOW2_SP, 14: 0x081AD6EB} if phase == 'low2'
                    else {0: 0x80000300, 1: 0x80500200, 2: 0, 4: 0x45B74,
                          5: 0x45B64, 6: 0, 13: NONZERO_SP})
        _guard(all(type(v) is int for v in entry) and self._regs(15) == pc
            and all(entry[n] == value for n, value in expected.items())
            and (r2 is None or type(r2) is int and r2 == 0), 'native registers or caller operands changed')
        if phase == 'low2':
            for a, size in LOW2_WINDOWS:
                offset = a - 0x08000000
                _guard(self._ordinary(a, size) == self._image[offset:offset+size], 'native low2 code changed')
        else:
            super()._code()
        self._context_for(phase)
        parents = self._metadata()
        source = deepcopy(self._analog()) if self._source_analog is None else self._source_analog
        frame = self._ordinary(expected_sp, 0x60 if phase == 'low2' else 0x48)
        self._phase, self._entry, self._frame, self._parents = phase, entry, frame, parents
        self._source_analog = source
        self._fixed_parents = parents[1]
        if phase == 'low2':
            self._low2_issued = True
        else:
            self._issued = True
        self._step = 0
        return 0x1F  # Known controls only; upper11 never become a readback result.

    def _unchanged_low2(self):
        self._code()
        self._context()
        _guard(self._ordinary(LOW2_SP, 0x60) == self._frame and self._metadata() == self._parents,
               'native L1AUDIO frame or output history changed while unknown bits were live')

    def observe_instruction(self, pc, *, r0=None, r1=None, r2=None, cpsr=None, sp=None):
        if not self.sequence_pending:
            return
        if self._phase == 'nonzero':
            super().observe_instruction(pc, r0=r0, r1=r1, r2=r2, cpsr=cpsr, sp=sp)
            if not self.sequence_pending:
                self._nonzero_done = True
                self._nonzero_history = dict(read_pc=NONZERO_PC, clobber_gate=NONZERO_PATH[-1],
                    source_analog_history_sha256=_digest(self._source_analog),
                    predecessor_history_sha256=self._parents[0])
            return
        step, expected = self._step, list(self._entry)
        expected[0] = 0x1F if step < 6 else 7 if step == 6 else 0x1C if step < 9 else 0x80500200 if step < 11 else ADDRESS
        expected[2] = 0 if step == 0 else 0xC0000000 if step < 3 else 0xF0000000 if step == 3 else 3
        if step >= 10:
            expected[3] = LOW2_SP
        flags = 0x60000033 if step == 0 else 0xA0000033 if step < 4 else 0x20000033 if step < 7 else 0x33 if step < 11 else 0x80000033
        _guard(all(type(v) is int for v in (pc, r0, r1, r2, cpsr, sp)) and pc == LOW2_PATH[step]
            and self._regs(15) == pc and tuple(self._regs(n) for n in range(15)) == tuple(expected)
            and (r0, r1, r2, sp, cpsr) == (expected[0], expected[1], expected[2], LOW2_SP, flags),
            'unknown bits escaped the exact low2 tests, echo or register/flag clobbers')
        self._unchanged_low2()
        if step >= 8:
            _guard(self._board_store and self._global_store, 'both accepted store observations are required')
        self._last_pc = pc
        if step == len(LOW2_PATH)-1:
            self._low2_done, self._step = True, None
        else:
            self._step += 1

    def _store(self, address, width, value, pc, sp):
        _guard(self._phase == 'low2' and self.sequence_pending and self._last_pc == STORE_PC
            and all(type(v) is int for v in (address, width, value, pc, sp))
            and (address, width, value, pc, sp) == (ADDRESS, 2, 0x1C, STORE_PC, LOW2_SP),
            'only this exact native same-word low2 echo may be stored')
        self._unchanged_low2()

    def write_override(self, address, width, value, *, pc, sp=None):
        if not self.sequence_pending:
            return False
        self._store(address, width, value, pc, sp)
        _guard(not self._board_store, 'duplicate Board low2-store observation')
        self._board_store = True
        return True

    def observe_guest_write(self, address, size, value, *, pc):
        if not self.sequence_pending:
            return
        self._store(address, size, value, pc, self._regs(13))
        _guard(not self._global_store, 'duplicate global low2-store observation')
        self._record(cycle_serial=self.cycle_serial, value=0x1C, pc=STORE_PC)
        self._global_store = True
        self._parents = self._metadata()

    def snapshot(self):
        return dict(enabled=self.enabled, firmware_sha256=UNLOCKED_IMAGE_SHA256,
            policy='MCU OUTPUT CONFINEMENT: native analog shutdown proofs; upper11 stay opaque',
            cycle_serial=self.cycle_serial, sequence_pending=self.sequence_pending,
            nonzero_read=dict(issued=self._issued, completed=self._nonzero_done,
                read_pc=NONZERO_PC, clobber_gate=NONZERO_PATH[-1], proof=deepcopy(self._nonzero_history)),
            low2_clear=dict(issued=self._low2_issued, completed=self._low2_done,
                read_pc=LOW2_PC, store_pc=STORE_PC, clobber_gate=LOW2_PATH[-1],
                board_store_validated=self._board_store, global_store_observed=self._global_store),
            source_analog_history_sha256=None if self._source_analog is None else _digest(self._source_analog),
            known_mask=0x1F if self._issued else 0, unknown_mask=0xFFE0 if self._issued else 0xFFFF,
            representative=(0x1C if self._global_store else 0x1F) if self._issued else None,
            pending_engine_request='original pending AFE history retained; no physical execution supplied',
            future_cycles_zero_reads_replies_irqs='unsupported; this descriptor permits only cycle3')

    def trace_snapshot(self):
        return self.snapshot()
