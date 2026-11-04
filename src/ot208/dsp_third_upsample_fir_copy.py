"""One third MCU FIR copy after the separately guarded second stop.

Only the native16-H16 output loop is retained. Earlier copies, uncertainty and
spent hardware-input histories remain separate; no DSP execution is supplied.
"""
import hashlib
import json
import struct

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256
from .dsp_upsample_fir_copy import (
    DSPUpsampleFIRCopy, DESTINATION, SOURCE, WORD_COUNT, STORE_PC, FRAME_SP)
from .dsp_second_upsample_fir_copy import WINDOWS
from . import third_tone_native_request as native_request


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 third native upsampling FIR copy: ' + detail)


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def _matches(state, expected):
    return isinstance(state, dict) and all(type(state.get(key)) is type(value)
        and state[key] == value for key, value in expected.items())


class DSPThirdUpsampleFIRCopy:
    def __init__(self, firmware_data, *, memory_read, registers, first_copy_snapshot,
                 second_copy_snapshot, analog_power_snapshot, second_low2_clear_snapshot,
                 second_wt_snapshot, afe_start_snapshot, enabled=False):
        if type(enabled) is not bool:
            raise ValueError('Third FIR-copy capture enable must be boolean')
        if any(not callable(fn) for fn in (memory_read, registers, first_copy_snapshot,
                second_copy_snapshot, analog_power_snapshot, second_low2_clear_snapshot,
                second_wt_snapshot, afe_start_snapshot)):
            raise ValueError('Third FIR copy requires actual native and preserved predecessor callbacks')
        self._copy = DSPUpsampleFIRCopy(firmware_data, memory_read=memory_read,
                                      registers=registers, enabled=True)
        self.enabled, self._read, self._regs = enabled, memory_read, registers
        self._first, self._second = first_copy_snapshot, second_copy_snapshot
        self._analog, self._low2 = analog_power_snapshot, second_low2_clear_snapshot
        self._wt, self._afe = second_wt_snapshot, afe_start_snapshot
        self._parents = None
        self._initial_followup_request = None

    @property
    def sequence_pending(self):
        return False

    def _ordinary(self, address, size):
        return self._copy._ordinary(address, size)

    def _context(self,proof=None):
        initial=proof is not None
        handle=proof['handle_address']if initial else 0x12748
        request=proof['med_request_address']if initial else 0x127D8
        queue=((4,3,0x80500208,255,0x80500208,0,0x80500208,255,0x80500208,0)if initial else
            (3,2,0x80500208,255,0x80500208,255,0x80500208,0,0,0))
        if initial:
            _guard(self._ordinary(0x6B624,4)==struct.pack('<I',handle),
                'registered third-tone object changed after its first store')
        _guard(self._ordinary(0x45B74, 8) == bytes.fromhex('0001000001000000')
            and self._ordinary(0x45B7C, 40) == struct.pack('<10I',*queue)
            and self._ordinary(0x45BAC, 48) == struct.pack('<12I',
                0, 0, 4, 4, 0x08184AF9, 0x20040, 0x080D97F5, 0,
                0x08184AF9, 0x20040, 0x080D97F5, 0),
            'native flags, retained FF/FF/pending-zero queue or consumed AM4/4 packets changed')
        _guard(self._ordinary(0x40006594, 4) == struct.pack('<I', 0x280AC)
            and self._ordinary(0x280AC + 0xC, 8) == struct.pack('<I', 0x5441534B) + b'MED\0'
            and self._ordinary(handle, 4) == b'\x03\0\x01\x64'
            and self._ordinary(handle + 0x14, 12) == struct.pack('<3I', 0x1C54C, 0x081B58D9, 0x1C9EC)
            and self._ordinary(0x1C9EC, 12) == struct.pack('<3I', 0x082929AC, 0x84, 1)
            and self._ordinary(FRAME_SP + 0x14, 8) == struct.pack('<2I', 0x1C54C, 3)
            and self._ordinary(FRAME_SP + 0x24, 4) == struct.pack('<I', handle),
            'fresh native MED playing handle, active Wood_mid parameters or open frame changed')
        _guard(native_request.request_matches(self,request,proof)
            and self._ordinary(0x1C54C + 8, 4) == struct.pack('<I', 0x082929EE)
            and self._ordinary(FRAME_SP + 0x8C, 0x14) == struct.pack('<5I',
                0x082929AC, 2, 0x84, 0x11, 0x081B62D3)
            and self._ordinary(FRAME_SP + 0xA4, 4) == struct.pack('<I', request),
            'third native MED asset/length/format and originating request frame changed')
        for address, size in WINDOWS + ((0x080D9740, 0x52), (0x080D9048, 0xC), (0x081844F4, 0xC)):
            offset = address - 0x08000000
            _guard(self._ordinary(address, size) == self._copy._image[offset:offset + size],
                'native new-open, stop, flag producer or MED caller code changed')

    def _metadata(self,proof=None):
        first, second, analog, low2, wt, afe = (
            self._first(), self._second(), self._analog(), self._low2(), self._wt(), self._afe())
        expected_writes = [dict(index=n, address=DESTINATION + 2 * n, width=2,
            value=int.from_bytes(self._copy._source[2 * n:2 * n + 2], 'little'), pc=STORE_PC)
            for n in range(WORD_COUNT)]
        for state, name in ((first, 'first'), (second, 'second')):
            _guard(_matches(state, dict(enabled=True, firmware_sha256=UNLOCKED_IMAGE_SHA256,
                captured_halfwords=16, mcu_copy_stores_complete=True, source_address=SOURCE,
                source_sha256=hashlib.sha256(self._copy._source).hexdigest(),
                destination_start=DESTINATION, copy_store_pc=STORE_PC, sequence_pending=False))
                and state.get('captured_writes') == expected_writes
                and all(all(type(row.get(k)) is int for k in row) for row in state['captured_writes']),
                'the intact ' + name + '16 source-derived copy records are required')
        if proof is not None:
            native_request.validate(self,proof,wt)
            native_request.validate_cleanup(proof,analog,low2,wt,afe)
            parents=_digest((first,second,analog,low2,wt,afe))
            _guard(parents==proof['source_history_sha256']
                and (self._parents is None or self._parents==parents),
                'actual initial-order predecessors changed during third FIR copy')
            return parents
        _guard(isinstance(second.get('first_copy_and_predecessor_history_sha256'), str)
            and len(second['first_copy_and_predecessor_history_sha256']) == 64
            and isinstance(second.get('pending_analog_ff_before_cleanup'), dict),
            'the actual preceding second-copy phase proof is absent')
        phase = second['pending_analog_ff_before_cleanup']
        phase_expected = dict(phase='pending-firstFF-before-native-idle-refresh',
            flags_address=0x45B74, flags_hex='0001000101000000',
            register_queue_address=0x45B7C, register_queue_words=[1, 1, 0x80500208, 0xFF, 0, 0],
            authored_bus_word=0xFF, documented_rw_control_mask=0x1F, unknown_mask=0xFFE0)
        _guard(_matches(phase, phase_expected)
            and all(type(word) is int for word in phase['register_queue_words'])
            and set(phase) == set(phase_expected) | {
                'original_analog_snapshot_sha256', 'unissued_low2_snapshot_sha256'}
            and all(isinstance(phase.get(key), str) and len(phase[key]) == 64
                and all(character in '0123456789abcdef' for character in phase[key])
                for key in ('original_analog_snapshot_sha256', 'unissued_low2_snapshot_sha256')),
            'the preserved second-copy pendingFF phase proof was changed or mixed with cleanup')
        for state, expected, name in (
            (analog, dict(mcu_power_requests=1, pending_analog_power_request=True,
                authored_configuration_word=0x1C, documented_rw_control_mask=0x1F,
                mcu_pending_ff_restart_requests=1, mcu_second_shutdown_low2_clears=1), 'retained FF/FF/second1C output'),
            (low2, dict(issued=True, completed=True, board_store_validated=True,
                global_store_observed=True, address=0x80500208, read_pc=0x081842AC,
                store_pc=0x081842BC, clobber_gate=0x081842C4,
                known_mask=0x1F, unknown_mask=0xFFE0, representative=0x1C), 'completed second low2 clear'),
            (wt, dict(recorded_native_stop_requests=1, issued_notifications=7,
                completed_native_tick_events=7, event_stage=7, native_state2_observed=True), 'completed second stop'),
            (afe, dict(mcu_start_requests=1, pending_engine_request=True, mcu_configuration_reads=1,
                mcu_configuration_reasserts=1, shared_operation_bus_word=1), 'original pending AFE start')):
            _guard(_matches(state, dict(enabled=True, firmware_sha256=UNLOCKED_IMAGE_SHA256,
                    sequence_pending=False) | expected), 'actual ' + name + ' history is absent or changed')
        _guard(not any(key in analog for key in ('mcu_partial_low2_clears', 'captured_partial_low2_clear',
            'mcu_second_queued_zero_requests', 'captured_second_queued_zero',
            'mcu_third_queued_ff_requests', 'captured_third_queued_ff')),
            'this ordering must not invent the earlier alternate partial/zero/thirdFF history')
        for record, expected in (
            (analog.get('captured_request'), dict(address=0x80500208, width=2, value=0xFF, pc=0x080D8EAA)),
            (analog.get('captured_pending_ff_restart'), dict(address=0x80500208, width=2, value=0xFF, pc=0x080D8EAA)),
            (analog.get('captured_second_shutdown_low2_clear'), dict(address=0x80500208, width=2,
                value=0x1C, pc=0x081842BC, source_known_value=0x1F, known_mask=0x1F, unknown_mask=0xFFE0)),
            (wt.get('invalidating_stop_write'), dict(address=0x12749, width=1, value=0, pc=0x080E8F50)),
            (wt.get('captured_native_control3'), dict(address=0x5800041C, width=2, value=3, pc=0x080DCCA8)),
            (wt.get('captured_pending_vbi839'), dict(address=0x80320004, width=2, value=0x839, pc=0x080D9844))):
            _guard(_matches(record, expected) and set(record) == set(expected),
                'the new native open or preserved second-stop/analog output record changed')
        _guard(analog.get('partial_control_word') == dict(representative=0x1C, known_mask=0x1F, unknown_mask=0xFFE0)
            and _matches(wt.get('request'), dict(source='continuously-observed-second-native-store',
                address=0x12749, width=1, value=1, pc=0x080E90CE, frame_sp=0x27FE4))
            and isinstance(wt.get('virtual_inputs'), list) and len(wt['virtual_inputs']) == 7
            and all(_matches(row, dict(ordinal=n + 1, logical_source=31, mailbox=0x58000008,
                notification=19, control=2 if n < 6 else 0)) for n, row in enumerate(wt['virtual_inputs'])),
            'known-bit masks or the seven distinct spent second-stop inputs changed')
        parents = _digest((first, second, analog, low2, wt, afe))
        if self._parents is not None:
            _guard(parents == self._parents, 'predecessor histories changed during the third copy')
        return parents

    def write_override(self, address, width, value, *, pc, sp=None):
        if not self.enabled:
            return False
        owned = type(address) is int and DESTINATION <= address < DESTINATION + 2 * WORD_COUNT
        if pc != STORE_PC and not owned:
            return False
        first, second, wt = self._first(), self._second(), self._wt()
        if not (isinstance(first, dict) and first.get('mcu_copy_stores_complete') is True
                and isinstance(second, dict) and second.get('mcu_copy_stores_complete') is True
                and isinstance(wt, dict) and wt.get('native_state2_observed') is True):
            return False  # Earlier loops retain their original, separate owners.
        _guard(len(self._copy._writes) < WORD_COUNT,
            'the third bounded copy is complete; a fourth invocation remains unsupported')
        descriptor=self._initial_followup_request
        if descriptor is None and native_request.initial_order(self._analog()):
            descriptor=native_request.capture(self,wt,address=address,width=width,value=value,pc=pc,sp=sp)
        self._context(descriptor)
        parents = self._metadata(descriptor)
        accepted = self._copy.write_override(address, width, value, pc=pc, sp=sp)
        if accepted and self._parents is None:
            self._parents = parents
            self._initial_followup_request = descriptor
        return accepted

    def read_override(self, address, width, *, pc=None, sp=None, r2=None):
        return None

    def snapshot(self):
        copy_state = self._copy.snapshot()
        state = dict(enabled=self.enabled, firmware_sha256=UNLOCKED_IMAGE_SHA256,
            classification='CONFIRMED third native MCU FIR output after second-stop software cleanup',
            scope='one additional16-H16 copy only; first and second histories remain separate',
            source_address=SOURCE, source_size=32, source_sha256=copy_state['source_sha256'],
            destination_start=DESTINATION, copy_store_pc=STORE_PC,
            captured_halfwords=copy_state['captured_halfwords'],
            mcu_copy_stores_complete=copy_state['mcu_copy_stores_complete'],
            captured_writes=copy_state['captured_writes'], predecessor_history_sha256=self._parents,
            phase='second-stop-low2-cleared-before-pending-zero-dequeue',
            pending_register_queue='3/2 with FF,FF,zero; zero remains pending, never dequeued by host',
            sequence_pending=False, physical_dsp_memory_readback='UNKNOWN; no reads supplied',
            dsp_execution_results_acknowledgements_irqs='unimplemented; no new input or completion supplied',
            further_copies_and_queued_zero='unsupported; diagnostic')
        if self._initial_followup_request is not None:
            from copy import deepcopy
            state.update(initial_followup_request=deepcopy(self._initial_followup_request),
                phase='initial-order-second-stop-low2-cleared-before-pending-zero-dequeue',
                pending_register_queue='4/3 with FF,zero,FF,zero; last zero remains pending')
        return state

    def trace_snapshot(self):
        return self.snapshot()
