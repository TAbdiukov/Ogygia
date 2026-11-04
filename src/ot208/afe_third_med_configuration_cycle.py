"""One third-MED authored AFE configuration cycle, without engine status."""
import copy
import hashlib
import json
import struct

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256
from .afe_med_configuration_cycle import CONFIGURATION, OPERATION, FRAME_SP, STEPS, RETURN_PC, WINDOWS
from .dsp_upsample_fir_copy import DESTINATION, SOURCE, WORD_COUNT, STORE_PC
from . import third_tone_native_request as native_request


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 third MED AFE configuration cycle: ' + detail)


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def _matches(state, expected):
    return isinstance(state, dict) and all(type(state.get(k)) is type(v) and state[k] == v
                                          for k, v in expected.items())


def _sha(value):
    return isinstance(value, str) and len(value) == 64 and all(c in '0123456789abcdef' for c in value)


class AFEThirdMEDConfigurationCycle:
    def __init__(self, firmware_data, backing_dict, *, memory_read, registers,
                 third_fir_snapshot, previous_cycle_snapshot, analog_power_snapshot,
                 second_low2_snapshot, second_wt_snapshot, afe_start_snapshot, enabled=False):
        if type(enabled) is not bool:
            raise ValueError('Third MED AFE configuration enable must be boolean')
        if not isinstance(firmware_data, (bytes, bytearray, memoryview)):
            raise ValueError('Third MED AFE configuration requires the external unlocked image')
        self._image = bytes(firmware_data)
        if len(self._image) != 0x400000 or hashlib.sha256(self._image).hexdigest() != UNLOCKED_IMAGE_SHA256:
            raise ValueError('Third MED AFE configuration unlocked image identity mismatch')
        callbacks = (memory_read, registers, third_fir_snapshot, previous_cycle_snapshot,
                     analog_power_snapshot, second_low2_snapshot, second_wt_snapshot, afe_start_snapshot)
        if not isinstance(backing_dict, dict) or any(not callable(fn) for fn in callbacks):
            raise ValueError('Third MED AFE configuration requires shared backing and actual native parents')
        self.enabled, self.backing, self._read, self._regs = enabled, backing_dict, memory_read, registers
        self._third, self._previous = third_fir_snapshot, previous_cycle_snapshot
        self._analog, self._low2, self._wt, self._afe = (
            analog_power_snapshot, second_low2_snapshot, second_wt_snapshot, afe_start_snapshot)
        self._records, self._parents = [], None

    @property
    def sequence_pending(self):
        return False  # Only retained, authored R/W configuration is published.

    def _ordinary(self, address, size):
        _guard(type(address) is int and type(size) is int and size > 0 and any(
            begin <= address < address + size <= end for begin, end in
            ((0, 0x100000), (0x08000000, 0x08400000), (0x40000000, 0x4000A000))),
            'native proof source is outside bounded ordinary memory')
        data = self._read(address, size)
        _guard(isinstance(data, (bytes, bytearray, memoryview)) and len(data) == size,
               'ordinary-memory provenance is incomplete')
        return bytes(data)

    def _ready(self):
        third = self._third()
        return isinstance(third, dict) and third.get('mcu_copy_stores_complete') is True

    def _context(self, stage, pc, sp):
        request,proof=native_request.from_fir(self,self._wt(),self._third())
        handle=proof['handle_address']if proof is not None else 0x12748
        queue=((4,3,0x80500208,255,0x80500208,0,0x80500208,255,0x80500208,0)if proof is not None else
            (3,2,0x80500208,255,0x80500208,255,0x80500208,0,0,0))
        r1, r2 = ((SOURCE + 32, DESTINATION + 32), (0x100, 0xC00),
                  (0x100, 0xC00), (0x900, 0x800))[stage]
        expected = {0: CONFIGURATION, 1: r1, 2: r2, 3: 0x88, 4: 0x40, 5: 2,
                    13: FRAME_SP, 14: RETURN_PC | 1, 15: pc}
        _guard(type(sp) is int and sp == FRAME_SP and all(
            type(self._regs(n)) is int and self._regs(n) == v for n, v in expected.items()),
            'native configuration operands, third FIR endpoints or MED caller changed')
        _guard(self._ordinary(FRAME_SP, 16) == struct.pack('<4I', 0x6B634, 0, 0, 0x08188097)
            and self._ordinary(FRAME_SP + 0x14, 0x1C) == struct.pack('<7I',
                0x1C54C, 3, 0x0816CC6D, 0x6B5F4, handle, 0x0813D2F9, 0x0813D36D)
            and self._ordinary(FRAME_SP + 0x8C, 0x14) == struct.pack('<5I',
                0x082929AC, 2, 0x84, 0x11, 0x081B62D3)
            and self._ordinary(FRAME_SP + 0xA4, 4) == struct.pack('<I', request),
            'native MED frame, asset, parser or return chain changed')
        _guard(self._ordinary(0x40006594, 4) == struct.pack('<I', 0x280AC)
            and self._ordinary(0x280AC + 0xC, 8) == struct.pack('<I', 0x5441534B) + b'MED\0'
            and native_request.request_matches(self,request,proof)
            and self._ordinary(handle, 4) == b'\x03\0\x01\x64'
            and self._ordinary(handle + 0x14, 12) == struct.pack('<3I', 0x1C54C, 0x081B58D9, 0x1C9EC)
            and self._ordinary(0x1C9EC, 12) == struct.pack('<3I', 0x082929AC, 0x84, 1)
            and self._ordinary(0x1C54C + 8, 4) == struct.pack('<I', 0x082929EE),
            'current MED task, playing handle or active Wood_mid parameters changed')
        _guard(self._ordinary(0x45B74, 8) == bytes.fromhex('0001000001000000')
            and self._ordinary(0x45B7C, 40) == struct.pack('<10I',*queue)
            and self._ordinary(0x45BAC, 48) == struct.pack('<12I',
                0, 0, 4, 4, 0x08184AF9, 0x20040, 0x080D97F5, 0,
                0x08184AF9, 0x20040, 0x080D97F5, 0),
            'native flags, consumed AM4/4 or FF/FF/pending-zero queue3/2 changed')
        for address, size in WINDOWS + ((0x080D9740, 0x52), (0x080D9048, 0xC), (0x081844F4, 0xC)):
            offset = address - 0x08000000
            _guard(self._ordinary(address, size) == self._image[offset:offset + size],
                   'native configuration helper, flag producer, new-open or MED caller code changed')

    def _metadata(self, stage):
        third, previous, analog, low2, wt, afe = (
            self._third(), self._previous(), self._analog(), self._low2(), self._wt(), self._afe())
        current = 0x100 if stage in (2, 3) else 0x900
        expected_accesses = [dict(direction=d, address=CONFIGURATION, width=2, value=v, pc=p)
                             for d, p, v in STEPS]
        expected_writes = [dict(index=n, address=DESTINATION + 2 * n, width=2,
            value=int.from_bytes(self._image[SOURCE - 0x08000000 + 2*n:SOURCE - 0x08000000 + 2*n + 2], 'little'),
            pc=STORE_PC) for n in range(WORD_COUNT)]
        descriptor=third.get('initial_followup_request')if isinstance(third,dict)else None
        if descriptor is not None:
            native_request.from_fir(self,wt,third)
            native_request.validate_cleanup(descriptor,analog,low2,wt,afe)
            _guard(_matches(third,dict(enabled=True,firmware_sha256=UNLOCKED_IMAGE_SHA256,
                captured_halfwords=16,mcu_copy_stores_complete=True,source_address=SOURCE,
                destination_start=DESTINATION,copy_store_pc=STORE_PC,sequence_pending=False))
                and type(third.get('captured_writes'))is list and len(third['captured_writes'])==16
                and all(native_request._exact(row,wanted)for row,wanted in zip(third['captured_writes'],expected_writes))
                and third.get('source_sha256')==hashlib.sha256(self._image[SOURCE-0x08000000:SOURCE-0x08000000+32]).hexdigest(),
                'initial-order third copy is not its complete actual ROM-derived16 stores')
            _guard(_matches(previous,dict(enabled=True,firmware_sha256=UNLOCKED_IMAGE_SHA256,
                sequence_pending=False,mcu_configuration_reads=2,mcu_configuration_writes=2,completed=True,
                address=CONFIGURATION,shared_configuration_word=current,shared_pending_operation_word=1))
                and type(previous.get('captured_accesses'))is list and len(previous['captured_accesses'])==4
                and all(native_request._exact(row,wanted)for row,wanted in zip(previous['captured_accesses'],expected_accesses))
                and _sha(previous.get('predecessor_history_sha256'))
                and 'pending_analog_ff_before_cleanup'not in previous,
                'the actual earlier initial-order MED records changed or imported pending-FF history')
            _guard(all(type(self.backing.get(a))is int and self.backing[a]==v for a,v in
                {0x80400000:0,OPERATION:1,CONFIGURATION:current,0x80500208:28}.items()),
                'actual retained AFE/analog configuration backing changed')
            historical_previous=dict(previous,shared_configuration_word=0x900)
            parents=_digest((third,historical_previous,analog,low2,wt,afe))
            _guard(self._parents is None or self._parents==parents,
                'initial-order predecessor histories changed during the third MED cycle')
            return parents
        for state, expected, name in (
            (third, dict(captured_halfwords=16, mcu_copy_stores_complete=True,
                source_address=SOURCE, destination_start=DESTINATION, copy_store_pc=STORE_PC,
                phase='second-stop-low2-cleared-before-pending-zero-dequeue'), 'completed third FIR'),
            (previous, dict(mcu_configuration_reads=2, mcu_configuration_writes=2, completed=True,
                address=CONFIGURATION, shared_configuration_word=current, shared_pending_operation_word=1), 'previous complete configuration cycle'),
            (analog, dict(mcu_power_requests=1, pending_analog_power_request=True,
                authored_configuration_word=0x1C, documented_rw_control_mask=0x1F,
                mcu_pending_ff_restart_requests=1, mcu_second_shutdown_low2_clears=1), 'retained FF/FF/second1C output'),
            (low2, dict(issued=True, completed=True, board_store_validated=True, global_store_observed=True,
                address=0x80500208, read_pc=0x081842AC, store_pc=0x081842BC, clobber_gate=0x081842C4,
                known_mask=0x1F, unknown_mask=0xFFE0, representative=0x1C), 'completed second low2 clear'),
            (wt, dict(recorded_native_stop_requests=1, issued_notifications=7, completed_native_tick_events=7,
                event_stage=7, native_state2_observed=True), 'spent second software stop'),
            (afe, dict(mcu_start_requests=1, pending_engine_request=True, mcu_configuration_reads=1,
                mcu_configuration_reasserts=1, shared_operation_bus_word=1), 'original pending AFE start')):
            _guard(_matches(state, dict(enabled=True, firmware_sha256=UNLOCKED_IMAGE_SHA256,
                sequence_pending=False) | expected), 'actual ' + name + ' predecessor is missing or changed')
        _guard(third.get('captured_writes') == expected_writes
            and all(all(type(row.get(k)) is int for k in row) for row in third['captured_writes'])
            and third.get('source_sha256') == hashlib.sha256(
                self._image[SOURCE-0x08000000:SOURCE-0x08000000+32]).hexdigest()
            and _sha(third.get('predecessor_history_sha256')),
            'completed third16 source-derived outputs or predecessor digest changed')
        _guard(previous.get('captured_accesses') == expected_accesses
            and all(all(type(row.get(k)) is type(v) for k, v in expected.items())
                for row, expected in zip(previous['captured_accesses'], expected_accesses))
            and _sha(previous.get('predecessor_history_sha256'))
            and isinstance(previous.get('pending_analog_ff_before_cleanup'), dict),
            'the previous four configuration records or original pendingFF provenance changed')
        phase = previous['pending_analog_ff_before_cleanup']
        phase_expected = dict(phase='pending-firstFF-before-native-idle-refresh',
            flags_address=0x45B74, flags_hex='0001000101000000',
            register_queue_address=0x45B7C, register_queue_words=[1, 1, 0x80500208, 0xFF, 0, 0],
            authored_bus_word=0xFF, documented_rw_control_mask=0x1F, unknown_mask=0xFFE0)
        _guard(_matches(phase, phase_expected)
            and all(type(v) is int for v in phase['register_queue_words'])
            and set(phase) == set(phase_expected) | {
                'original_analog_snapshot_sha256', 'unissued_low2_snapshot_sha256'}
            and _sha(phase.get('original_analog_snapshot_sha256'))
            and _sha(phase.get('unissued_low2_snapshot_sha256')),
            'the old cycle pendingFF history was lost or mixed with later cleanup')
        for record, expected in (
            (analog.get('captured_request'), dict(address=0x80500208, width=2, value=0xFF, pc=0x080D8EAA)),
            (analog.get('captured_pending_ff_restart'), dict(address=0x80500208, width=2, value=0xFF, pc=0x080D8EAA)),
            (analog.get('captured_second_shutdown_low2_clear'), dict(address=0x80500208, width=2,
                value=0x1C, pc=0x081842BC, source_known_value=0x1F, known_mask=0x1F, unknown_mask=0xFFE0)),
            (wt.get('invalidating_stop_write'), dict(address=0x12749, width=1, value=0, pc=0x080E8F50)),
            (wt.get('captured_native_control3'), dict(address=0x5800041C, width=2, value=3, pc=0x080DCCA8)),
            (wt.get('captured_pending_vbi839'), dict(address=0x80320004, width=2, value=0x839, pc=0x080D9844)),
            (afe.get('captured_start'), dict(address=OPERATION, width=2, value=1, pc=0x081845A2)),
            (afe.get('captured_configuration_read'), dict(address=CONFIGURATION, width=2, value=0x900, pc=0x081845A4)),
            (afe.get('captured_configuration_reassert'), dict(address=CONFIGURATION, width=2, value=0x900, pc=0x081845B0))):
            _guard(_matches(record, expected) and set(record) == set(expected),
                   'the preserved native stop/analog or original AFE records changed')
        _guard(analog.get('partial_control_word') == dict(representative=0x1C, known_mask=0x1F, unknown_mask=0xFFE0)
            and not any(k in analog for k in ('mcu_partial_low2_clears', 'captured_partial_low2_clear',
                'mcu_second_queued_zero_requests', 'captured_second_queued_zero',
                'mcu_third_queued_ff_requests', 'captured_third_queued_ff'))
            and _matches(wt.get('request'), dict(source='continuously-observed-second-native-store',
                address=0x12749, width=1, value=1, pc=0x080E90CE, frame_sp=0x27FE4))
            and isinstance(wt.get('virtual_inputs'), list) and len(wt['virtual_inputs']) == 7
            and all(_matches(row, dict(ordinal=n+1, logical_source=31, mailbox=0x58000008,
                notification=19, control=2 if n < 6 else 0)) for n, row in enumerate(wt['virtual_inputs'])),
            'partial analog uncertainty or distinct spent second-stop input history changed')
        _guard(all(type(self.backing.get(a)) is int and self.backing[a] == v for a, v in
            {0x80400000: 0, OPERATION: 1, CONFIGURATION: current, 0x80500208: 0x1C}.items()),
            'shared pending operation, retained configuration or unknown-preserving analog word changed')
        # The previous owner's shared word is a live view of this SAME latch.
        # Freeze its historical records at900; validate the actual stage value above.
        historical_previous = dict(previous, shared_configuration_word=0x900)
        parents = _digest((third, historical_previous, analog, low2, wt, afe))
        if self._parents is not None:
            _guard(parents == self._parents, 'predecessor histories changed during the third cycle')
        return parents

    def _admit(self, direction, address, width, value, pc, sp):
        stage = len(self._records)
        _guard(all(type(v) is int for v in (address, width, value, pc))
            and address == CONFIGURATION and width == 2
            and (direction, pc, value) == STEPS[stage],
            'only the ordered native read900/write100/read100/write900 cycle is supported')
        self._context(stage, pc, sp)
        parents = self._metadata(stage)
        if direction == 'write':
            self.backing[CONFIGURATION] = value
        self._records.append(dict(direction=direction, address=address, width=width, value=value, pc=pc))
        if self._parents is None:
            self._parents = parents

    def read_override(self, address, width, *, pc, sp=None, r2=None):
        if not self.enabled or address != CONFIGURATION or len(self._records) == len(STEPS) or not self._ready():
            return None
        _guard(r2 is None or type(r2) is int and r2 == self._regs(2), 'read operands disagree with the real CPU')
        value = STEPS[len(self._records)][2]
        self._admit('read', address, width, value, pc, sp)
        return value

    def write_override(self, address, width, value, *, pc, sp=None):
        if not self.enabled or len(self._records) == len(STEPS) or not self._ready():
            return False
        if address != CONFIGURATION and pc not in (STEPS[1][1], STEPS[3][1]):
            return False
        self._admit('write', address, width, value, pc, sp)
        return True

    def snapshot(self):
        state = dict(enabled=self.enabled, firmware_sha256=UNLOCKED_IMAGE_SHA256,
            classification='CONFIRMED one native third-MED authored R/W AFE configuration cycle; engine state UNKNOWN',
            address=CONFIGURATION, mcu_configuration_reads=sum(r['direction'] == 'read' for r in self._records),
            mcu_configuration_writes=sum(r['direction'] == 'write' for r in self._records),
            captured_accesses=copy.deepcopy(self._records), completed=len(self._records) == len(STEPS),
            shared_configuration_word=self.backing.get(CONFIGURATION),
            shared_pending_operation_word=self.backing.get(OPERATION), predecessor_history_sha256=self._parents,
            phase='second-stop-low2-cleared-before-pending-zero-dequeue', sequence_pending=False,
            physical_operation_stabilization_samples_irqs_dsp_replies='UNKNOWN; none supplied',
            further_configuration_operations_starts_and_queued_zero='unsupported; diagnostic')
        if self._records:
            proof=self._third().get('initial_followup_request')
            if proof is not None:
                state.update(initial_followup_request=copy.deepcopy(proof),
                    phase='initial-order-second-stop-low2-cleared-before-pending-zero-dequeue')
        return state

    def trace_snapshot(self):
        return self.snapshot()
