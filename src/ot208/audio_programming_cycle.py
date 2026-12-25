"""One native fourth audio-programming job, with fresh AM7 provenance.

FIR/configuration outputs are CPU-authored; operation unknown lanes may only
return to the same word. No status, DSP completion, IRQ or tone reply exists.
All future-stage fields are present from construction for coherent archives.
"""
import copy
import hashlib
import json
import struct
from types import MethodType

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256
from .dsp_upsample_fir_copy import DSPUpsampleFIRCopy, DESTINATION, SOURCE, STORE_PC as FIR_PC, FRAME_SP as MED_SP
from .afe_med_configuration_cycle import CONFIGURATION, OPERATION, STEPS as MED_STEPS, RETURN_PC as MED_RETURN
from .opaque_afe_audio_operation_reassert import (OpaqueAFEAudioOperationReassert, COPIES,
    READ_PC, PATH, FRAME_SP as OP_FRAME_SP)
from .vbi_pending_audio_notification import (PREFIX_OUTPUTS, IDLE_ROW, CODE_WINDOWS,
    PORT as VBI_PORT, STORE_PC as VBI_PC, FRAME_SP as VBI_SP)
from . import programming_cycle_request as native_request


AM_BASE, PRODUCER, CONSUMER = 0x45BAC, 0x45BB4, 0x45BB8
QUEUE_FUNCTION, QUEUE_ARGUMENT = 0x45BEC, 0x45BF0
ENQUEUE_PCS = (0x080D9F86, 0x080D9F88, 0x080D9F8E)
ENQUEUE_COMMIT, DEQUEUE_PC, DEQUEUE_COMMIT = 0x080D9F90, 0x080D977A, 0x080D977C
ENQUEUE_SP, MANAGER_SP = 0x27F6C, 0x40005C3C


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 native audio programming cycle4: ' + detail)


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def _matches(state, expected):
    return isinstance(state, dict) and all(type(state.get(k)) is type(v) and state[k] == v
                                          for k, v in expected.items())


class _ProgrammingOperation(OpaqueAFEAudioOperationReassert):
    """Reuse the exact known-bit0/clobber algorithm with one job's context."""
    def __init__(self, firmware_data, backing_dict, *, program):
        super().__init__(firmware_data, backing_dict, memory_read=program._read, registers=program._regs,
            second_fir_snapshot=program._fir_snapshot, med_cycle_snapshot=program._med_snapshot,
            afe_start_snapshot=program._afe, analog_power_snapshot=program._analog,
            wt_stop_snapshot=program._wt, enabled=True)
        self._program = program

    def _pending_ff_proof(self, *unused):
        return None

    def _context(self, pending_ff=False):
        _guard(pending_ff is False, 'this job cannot adopt an older pendingFF scheduling phase')
        self._program._callback_context()

    def _metadata(self):
        return self._program._operation_metadata()

    def _starts_from_zero(self):
        from .game_midi_request import KEY, MENU_KEY
        request = getattr(self._program, '_request', None) or {}
        return KEY in request or MENU_KEY in request

    def _read_from_zero(self, address, width, *, pc, sp, r2):
        _guard(self._program._phase == 'operation' and self._program._dequeue is not None,
              'new known-bit0=0 operation needs this actual consumed native audio token')
        _guard(all(type(value) is int for value in (address,width,pc,sp))
            and (address,width,pc,sp) == (OPERATION,2,READ_PC,OP_FRAME_SP),
            'only the actual new halfword operation OR1 consumer is established')
        entry = tuple(self._regs(n) for n in range(15))
        expected = {0:0,1:OPERATION,2:0x80000320,3:4,4:0,5:2,6:64,7:64,
                    13:OP_FRAME_SP,14:0x08184B37}
        _guard(all(type(value) is int for value in entry) and self._regs(15) == pc
            and all(entry[n] == value for n,value in expected.items())
            and (r2 is None or type(r2) is int and r2 == entry[2]),
            'native operation operands or callback return changed')
        self._code();self._context()
        parents = self._metadata()
        self._entry,self._frame,self._parents = entry,self._ordinary(OP_FRAME_SP,0x48),parents
        self._issued,self._step = True,0
        return 0  # Only authored R/W bit0 is zero; upper15 remain opaque.

    def _observe_from_zero(self, pc, r0, r1, r2, cpsr, sp):
        step,expected = self._step,list(self._entry)
        expected[2] = 0 if step < 2 else 1 if step < 4 else 0x240 if step == 5 else 0x900
        if step >= 1:expected[3] = 1
        if step >= 9:expected[0] = 0x900
        flags = 0x40000033 if step in (7,8) else 0x33
        _guard(all(type(value) is int for value in (pc,r0,r1,r2,cpsr,sp))
            and pc == PATH[step] and self._regs(15) == pc
            and tuple(self._regs(n) for n in range(15)) == tuple(expected)
            and (r0,r1,r2,cpsr,sp) == (expected[0],OPERATION,expected[2],flags,OP_FRAME_SP),
            'unknown operation lanes escaped the exact OR1/configuration/register/flags clobber path')
        self._unchanged()
        if step >= 3:_guard(self._board_op and self._global_op,'OP echo lacks both real store observations')
        if step >= 4:_guard(self._config_read,'known configuration read did not clobber the opaque register')
        if step >= 10:_guard(self._board_config and self._global_config,'configuration echo lacks both store observations')
        self._last_pc = pc
        if step == len(PATH)-1:self._completed,self._step = True,None
        else:self._step += 1

    def _tone_configuration(self):
        if getattr(self, "_early_sos_tone", False):
            return True
        request=self._program._request
        return (isinstance(request,dict) and 'pending_native_tone_source' in request)

    def read_override(self,address,width,*,pc,sp=None,r2=None):
        if self._starts_from_zero() and not self.sequence_pending and address == OPERATION:
            if not self.enabled or self._issued:
                return None
            return self._read_from_zero(address, width, pc=pc, sp=sp, r2=r2)
        if not self._tone_configuration() or not self.sequence_pending:
            return super().read_override(address,width,pc=pc,sp=sp,r2=r2)
        _guard(all(type(v)is int for v in(address,width,pc,sp))
            and (address,width,pc,sp)==(CONFIGURATION,2,0x081845A4,0x40005C14)
            and self._last_pc==pc and not self._config_read and self._board_op and self._global_op
            and (r2 is None or type(r2)is int and r2==1),
            'only the following known93C read may clobber the operation register')
        self._unchanged();self._config_read=True
        return 0x93C

    def observe_instruction(self,pc,*,r0=None,r1=None,r2=None,cpsr=None,sp=None):
        if self._starts_from_zero() and self.sequence_pending:
            return self._observe_from_zero(pc, r0, r1, r2, cpsr, sp)
        if not self._tone_configuration() or not self.sequence_pending:
            return super().observe_instruction(pc,r0=r0,r1=r1,r2=r2,cpsr=cpsr,sp=sp)
        from .opaque_afe_audio_operation_reassert import PATH
        step=self._step;expected=list(self._entry)
        expected[2]=1 if step<4 else 0x24F if step==5 else 0x93C
        if step>=1:expected[3]=1
        if step>=9:expected[0]=0x93C
        flags=0x40000033 if step in(7,8) else 0x33
        _guard(all(type(v)is int for v in(pc,r0,r1,r2,cpsr,sp)) and pc==PATH[step]
            and self._regs(15)==pc and tuple(self._regs(n)for n in range(15))==tuple(expected)
            and (r0,r1,r2,sp,cpsr)==(expected[0],OPERATION,expected[2],0x40005C14,flags),
            'unknown operation bits escaped the known93C native clobber path')
        self._unchanged()
        if step>=3:_guard(self._board_op and self._global_op,'operation echo lacks both actual store observations')
        if step>=4:_guard(self._config_read,'actual known93C read has not clobbered the operation register')
        if step>=10:_guard(self._board_config and self._global_config,'configuration reassert lacks both actual observations')
        self._last_pc=pc
        if step==len(PATH)-1:self._completed,self._step=True,None
        else:self._step+=1

    def _store(self,address,width,value,pc,sp):
        if not self._tone_configuration():return super()._store(address,width,value,pc,sp)
        operation=pc==0x081845A2
        expected=(OPERATION,2,1,0x081845A2,0x40005C14) if operation else (CONFIGURATION,2,0x93C,0x081845B0,0x40005C14)
        _guard(self.sequence_pending and all(type(v)is int for v in(address,width,value,pc,sp))
            and (address,width,value,pc,sp)==expected and self._last_pc==pc,
            'only the same-word OR1 and actual known93C reassert stores are supported')
        self._unchanged()
        return operation

    def _publish_from_zero(self):
        if self._starts_from_zero() and self._board_op and self._global_op:
            self.backing[OPERATION] = 1  # Authored bit0; unknown upper15 are still opaque.

    def write_override(self, address, width, value, *, pc, sp=None):
        accepted = super().write_override(address, width, value, pc=pc, sp=sp)
        self._publish_from_zero()
        return accepted

    def observe_guest_write(self, address, size, value, *, pc):
        accepted = super().observe_guest_write(address, size, value, pc=pc)
        self._publish_from_zero()
        return accepted

    def snapshot(self):
        state=super().snapshot()
        if self._starts_from_zero():
            published = self._board_op and self._global_op
            state.update(policy='CPU OUTPUT CONFINEMENT: new known-bit0=0 OR1; upper15 opaque',
                source_known_bit0=0, representative=1 if published else 0 if self._issued else None,
                operation_partial_word=dict(representative=1, known_mask=1, unknown_mask=0xFFFE) if published else None)
        if self._tone_configuration():
            state['effects']='same-word partial echo and known93C configuration only; original pending-start history unchanged'
        return state


class NativeAudioProgrammingCycle:
    hook_pcs = (*ENQUEUE_PCS, ENQUEUE_COMMIT, DEQUEUE_PC, DEQUEUE_COMMIT)

    def __init__(self, firmware_data, afe_backing, *, memory_read, registers,
                 previous_programming_snapshots, third_wt_snapshot, third_audio_off_snapshot,
                 analog_shutdown_snapshot, analog_power_snapshot, afe_start_snapshot,
                 sherif_snapshot, sherif_words, sherif_write_count, device_clock, enabled=False):
        if type(enabled) is not bool:
            raise ValueError('Audio programming-cycle enable must be boolean')
        callbacks = (memory_read, registers, previous_programming_snapshots, third_wt_snapshot,
            third_audio_off_snapshot, analog_shutdown_snapshot, analog_power_snapshot,
            afe_start_snapshot, sherif_snapshot, sherif_words, sherif_write_count, device_clock)
        if not isinstance(afe_backing, dict) or any(not callable(fn) for fn in callbacks):
            raise ValueError('Audio programming requires shared AFE backing and complete actual source/cursor callbacks')
        self.enabled, self.backing, self._read, self._regs = enabled, afe_backing, memory_read, registers
        self._previous, self._wt, self._off = previous_programming_snapshots, third_wt_snapshot, third_audio_off_snapshot
        self._shutdown, self._analog, self._afe = analog_shutdown_snapshot, analog_power_snapshot, afe_start_snapshot
        self._sherif, self._words, self._write_count, self._clock = sherif_snapshot, sherif_words, sherif_write_count, device_clock
        self._fir = DSPUpsampleFIRCopy(firmware_data, memory_read=memory_read, registers=registers, enabled=True)
        self._operation = _ProgrammingOperation(firmware_data, afe_backing, program=self)
        self._request = self._parents_hash = self._source_analog_hash = self._third_stop_hash = None
        self._med_records = []
        self._queue_stores = []
        self._enqueue = self._dequeue_store = self._dequeue = None
        self._observed_writes = None
        self._prefix_records = []
        self._notification = self._invalid = None
        self._phase = 'unissued'

    @property
    def sequence_pending(self):
        return self._operation.sequence_pending

    def _ordinary(self, address, size):
        return self._fir._ordinary(address, size)

    def _u32(self, address):
        return struct.unpack('<I', self._ordinary(address, 4))[0]

    def _stamp(self):
        tick, count = self._clock(), self._write_count()
        _guard(type(tick) is int and tick >= 0 and type(count) is int and count >= 1,
            'actual device clock or absolute SHERIF cursor is unavailable')
        return dict(device_tick=tick, kernel_clock=self._u32(0x40005ED8), sherif_write_count=count)

    def _ready(self):
        return (_matches(self._wt(), dict(issued_notifications=7, native_state2_observed=True))
            and _matches(self._shutdown(), dict(cycle_serial=3, representative=0x1C, sequence_pending=False))
            and _matches(self._shutdown().get('low2_clear'), dict(completed=True)))

    def _known_configuration(self):
        return 0x100 if len(self._med_records) in (2, 3) else 0x900

    def _parents(self):
        previous, wt, off, shutdown, analog, afe = self._previous(), self._wt(), self._off(), self._shutdown(), self._analog(), self._afe()
        _guard(isinstance(previous, dict) and set(previous) == {'fir', 'med', 'operation', 'vbi'}
            and all(isinstance(previous[k], (tuple, list)) and len(previous[k]) == count
                for k, count in (('fir', 3), ('med', 2), ('operation', 2), ('vbi', 3))),
            'exact earlier3FIR/2MED/2OP/3VBI source histories are required')
        common = dict(enabled=True, firmware_sha256=UNLOCKED_IMAGE_SHA256, sequence_pending=False)
        expected_fir = [dict(index=n, address=DESTINATION+2*n, width=2,
            value=int.from_bytes(self._fir._source[2*n:2*n+2], 'little'), pc=FIR_PC) for n in range(16)]
        for state in previous['fir']:
            _guard(_matches(state, common | dict(captured_halfwords=16, mcu_copy_stores_complete=True,
                source_address=SOURCE, destination_start=DESTINATION, copy_store_pc=FIR_PC))
                and state.get('captured_writes') == expected_fir
                and all(all(type(row.get(k)) is int for k in row) for row in state['captured_writes'])
                and state.get('source_sha256') == hashlib.sha256(self._fir._source).hexdigest(),
                'earlier native FIR words, source provenance or finite count changed')
        accesses = [dict(direction=d, address=CONFIGURATION, width=2, value=v, pc=p) for d, p, v in MED_STEPS]
        for state in previous['med']:
            _guard(_matches(state, common | dict(completed=True, mcu_configuration_reads=2,
                mcu_configuration_writes=2, shared_pending_operation_word=1,
                shared_configuration_word=self._known_configuration()))
                and state.get('captured_accesses') == accesses
                and all(all(type(row.get(k)) is type(v) for k, v in expected.items())
                    for row, expected in zip(state['captured_accesses'], accesses)),
                'earlier MED records or actual shared R/W configuration source changed')
        for state in previous['operation']:
            _guard(_matches(state, common | dict(completed=True, issued=True, known_mask=1, unknown_mask=0xFFFE))
                and _matches(state.get('operation_partial_word'), dict(representative=1, known_mask=1, unknown_mask=0xFFFE)),
                'earlier operation records or unknown upper15 were changed')
        for state in previous['vbi']:
            _guard(_matches(state, common | dict(mcu_notification_requests=1, pending_notification=True))
                and _matches(state.get('captured_request'), dict(address=VBI_PORT, width=2, value=0x838, pc=VBI_PC)),
                'an earlier pending838 was replaced or falsely completed')
        for state, expected, label in (
            (wt, dict(recorded_native_stop_requests=1, issued_notifications=7, completed_native_tick_events=7,
                event_stage=7, native_state2_observed=True), 'completed third stop'),
            (off, dict(issued=True, completed=True, known_mask=3, unknown_mask=0xFFFC,
                board_store_validated=True, global_store_observed=True), 'third audio-off clear'),
            (shutdown, dict(cycle_serial=3, known_mask=0x1F, unknown_mask=0xFFE0, representative=0x1C), 'cycle3 analog shutdown'),
            (analog, dict(mcu_power_requests=1, pending_analog_power_request=True, authored_configuration_word=0x1C,
                mcu_shutdown_cycle_low2_clears=1, mcu_second_keytone_zero_requests=1,
                mcu_second_keytone_ff_requests=1), 'retained ledger3 analog controls'),
            (afe, dict(mcu_start_requests=1, pending_engine_request=True, mcu_configuration_reads=1,
                mcu_configuration_reasserts=1, shared_operation_bus_word=1), 'original pending AFE')):
            _guard(_matches(state, common | expected), 'actual ' + label + ' source is absent or changed')
        initial_order = native_request.initial_order(self, previous=previous)
        stop_byte = native_request.handle(self, previous=previous, wt=wt) + 1 if initial_order else 0x12749
        _guard(_matches(wt.get('invalidating_stop_write'), dict(address=stop_byte, width=1, value=0, pc=0x080E8F50))
            and _matches(wt.get('request'), dict(source='continuously-observed-third-native-store'))
            and _matches(shutdown.get('nonzero_read'), dict(issued=True, completed=True))
            and _matches(shutdown.get('low2_clear'), dict(issued=True, completed=True,
                board_store_validated=True, global_store_observed=True))
            and _matches(analog.get('partial_control_word'), dict(representative=0x1C, known_mask=0x1F, unknown_mask=0xFFE0))
            and analog.get('captured_shutdown_cycle_low2') == [dict(cycle_serial=3, address=0x80500208,
                width=2, value=0x1C, pc=0x081842BC, source_known_value=0x1F, known_mask=0x1F, unknown_mask=0xFFE0)],
            'new native open or completed same-word shutdown/ledger3 provenance changed')
        _guard(all(type(self.backing.get(a)) is int and self.backing[a] == value for a, value in
            {0x80400000: 0, OPERATION: 1, CONFIGURATION: self._known_configuration(), 0x80500208: 0x1C}.items()),
            'actual shared authored AFE words or opaque analog representative changed')
        # The hash normalizes only the MED configuration word. Copy those
        # rows and leave the rest of the histories in their original owners.
        normalized = dict(previous, med=[dict(state, shared_configuration_word=0x900)
                                         for state in previous['med']])
        result = _digest((normalized, wt, off, shutdown, analog, afe))
        if self._parents_hash is not None:
            _guard(result == self._parents_hash, 'immutable programming/source/input histories changed during this job')
        return result

    def _code(self):
        for address, size in ((0x080D97B4, 0x40), (0x080D8FDC, 0x1C), (0x080D9F48, 0x50),
            (0x080D9740, 0x52), (0x08187EFC, 0x27C), (0x080E8F38, 0x34)):
            offset = address-0x08000000
            _guard(self._ordinary(address, size) == self._fir._image[offset:offset+size],
                'native copy/configuration/new-open/AM enqueue/dequeue code changed')

    def _med_context(self):
        if native_request.initial_order(self):
            player=native_request.handle(self)
            native_request.live_med_context(self)
            _guard(self._u32(0x40006594)==0x280AC
                and self._ordinary(0x280AC+0xC,8)==struct.pack('<I',0x5441534B)+b'MED\0'
                and self._u32(0x6B624)==player and self._ordinary(player,4)==b'\x03\0\x01\x64'
                and self._ordinary(0x1C9EC,12)==struct.pack('<3I',0x082929AC,0x84,1)
                and self._u32(0x1C54C+8)==0x082929EE and self._ordinary(0x1C54C+0x234,64)==bytes(64)
                and self._ordinary(0x45BAC,64)==struct.pack('<16I',0,0,6,6,
                    *(0x08184AF9,0x20040,0x080D97F5,0)*3)
                and self._ordinary(0x45B74,8)==bytes.fromhex('0001000001000000')
                and self._ordinary(0x45B7C,40)==struct.pack('<10I',6,5,
                    0x80500208,0xFF,0x80500208,0,0x80500208,0xFF,0x80500208,0),
                'actual original-order MED/player/AM6/pending-zero6:5 source changed')
            self._code()
            return
        _guard(self._u32(0x40006594) == 0x280AC
            and self._ordinary(0x280AC+0xC, 8) == struct.pack('<I', 0x5441534B)+b'MED\0'
            and self._ordinary(0x12748, 4) == b'\x03\0\x01\x64'
            and self._ordinary(0x1C9EC, 12) == struct.pack('<3I', 0x082929AC, 0x84, 1)
            and self._ordinary(0x127D8, 24) == struct.pack('<6I', 0x240001, 0, 0x082929AC, 0x84, 0x11, 0)
            and self._u32(0x1C54C+8) == 0x082929EE and self._ordinary(0x1C54C+0x234, 64) == bytes(64)
            and self._ordinary(MED_SP+0x14, 8) == struct.pack('<2I', 0x1C54C, 3)
            and self._u32(MED_SP+0x24) == 0x12748
            and self._ordinary(MED_SP+0x8C, 20) == struct.pack('<5I', 0x082929AC, 2, 0x84, 0x11, 0x081B62D3)
            and self._u32(MED_SP+0xA4) == 0x127D8,
            'actual fresh MED Wood_mid asset/null channels/caller frame changed')
        _guard(self._ordinary(0x45BAC, 64) == struct.pack('<16I', 0, 0, 6, 6,
            0x08184AF9, 0x20040, 0x080D97F5, 0, 0x08184AF9, 0x20040, 0x080D97F5, 0,
            0x08184AF9, 0x20040, 0x080D97F5, 0)
            and self._ordinary(0x45B74, 8) == bytes.fromhex('0001000001000000')
            and self._ordinary(0x45B7C, 40) == struct.pack('<10I', 5, 4,
                0x80500208, 0, 0x80500208, 0xFF, 0x80500208, 0, 0x80500208, 0xFF),
            'actual consumed AM6/6 or wrapped pending-zero5/4 queue/flags changed')
        self._code()

    def _fir_snapshot(self):
        return self._fir.snapshot()

    def _med_snapshot(self):
        state = dict(enabled=self.enabled, firmware_sha256=UNLOCKED_IMAGE_SHA256,
            completed=len(self._med_records) == 4, captured_accesses=copy.deepcopy(self._med_records),
            mcu_configuration_reads=sum(r['direction'] == 'read' for r in self._med_records),
            mcu_configuration_writes=sum(r['direction'] == 'write' for r in self._med_records),
            shared_configuration_word=self.backing.get(CONFIGURATION), shared_pending_operation_word=self.backing.get(OPERATION),
            sequence_pending=False)
        if self._notification is not None and (type(state['shared_pending_operation_word']) is not int
                or state['shared_pending_operation_word'] != 1):
            # A closed job retains the source hashed by its actual838 output.
            # A later CPU stop changes the shared latch, not that past source.
            operation = self._operation.snapshot()
            notification = self._notification
            last = self._med_records[-1] if self._med_records else None
            _guard(type(state['shared_pending_operation_word']) is int
                and state['shared_pending_operation_word'] == 0
                and _matches(operation, dict(issued=True, completed=True,
                    operation_board_store_validated=True, operation_global_store_observed=True,
                    configuration_read_verified=True, configuration_board_store_validated=True,
                    configuration_global_store_observed=True))
                and _matches(operation.get('operation_partial_word'), dict(
                    representative=1, known_mask=1, unknown_mask=0xFFFE))
                and len(self._med_records) == 4
                and _matches(last, dict(direction='write', address=CONFIGURATION,
                    width=2, pc=0x080D8FF0))
                and type(last.get('value')) is int and last['value'] in (0x900, 0x93C)
                and _matches(notification, dict(address=VBI_PORT, width=2, value=0x838, pc=VBI_PC))
                and type(notification.get('proof')) is dict,
                'closed MED history requires its actual completed operation and notification')
            historical = dict(state, shared_configuration_word=last['value'],
                shared_pending_operation_word=1)
            _guard(_digest(historical) == notification['proof'].get('med_sha256'),
                'closed MED source differs from the digest captured by its original838 output')
            state['shared_pending_operation_word'] = 1
        return state

    def _admit_med(self, direction, address, width, value, pc, sp):
        index = len(self._med_records)
        _guard(self._request is not None and index < 4 and len(self._fir._writes) == 16
            and self._invalid is None, 'MED programming lacks its actual complete fourth FIR request')
        expected = MED_STEPS[index]
        _guard(all(type(v) is int for v in (address, width, value, pc, sp))
            and (address, width, direction, pc, value, sp) == (CONFIGURATION, 2, *expected, MED_SP),
            'only the actual ordered native H16 known900/100/900 programming cycle is supported')
        r1, r2 = ((SOURCE+32, DESTINATION+32), (0x100, 0xC00), (0x100, 0xC00), (0x900, 0x800))[index]
        regs = {0: CONFIGURATION, 1: r1, 2: r2, 3: 0x88, 4: 64, 5: 2, 13: MED_SP, 14: MED_RETURN|1, 15: pc}
        _guard(all(type(self._regs(n)) is int and self._regs(n) == v for n, v in regs.items()),
            'native fourth MED operands/endpoints/caller changed')
        self._med_context()
        self._parents()
        if direction == 'write': self.backing[CONFIGURATION] = value
        self._med_records.append(dict(direction=direction, address=address, width=width, value=value, pc=pc))
        self._phase = 'await-enqueue' if len(self._med_records) == 4 else 'med'

    def read_override(self, address, width, *, pc, sp=None, r2=None):
        if not self.enabled: return None
        if not self.sequence_pending and address not in (CONFIGURATION, OPERATION, VBI_PORT): return None
        if not self._ready(): return None
        if self.sequence_pending:
            return self._operation.read_override(address, width, pc=pc, sp=sp, r2=r2)
        if address == VBI_PORT and self._request is not None:
            _guard(False, 'notification readback, self-clear, delivery and acknowledgement remain UNKNOWN')
        if address == CONFIGURATION and len(self._med_records) < 4 and self._request is not None:
            value = MED_STEPS[len(self._med_records)][2]
            _guard(r2 is None or type(r2) is int and r2 == self._regs(2), 'read operands disagree with actual CPU')
            self._admit_med('read', address, width, value, pc, sp)
            return value  # Previously MCU-authored R/W word, never operation status.
        if address == OPERATION and self._request is not None:
            _guard(self._phase == 'operation' and self._dequeue is not None and not self._operation._issued
                and self._invalid is None, 'one fresh actual consumed AM7 token is required for its finite operation echo')
            return self._operation.read_override(address, width, pc=pc, sp=sp, r2=r2)
        if self._request is not None and pc in tuple(row[1] for row in MED_STEPS):
            _guard(False, 'this finite MED configuration cycle is spent; held later programming is unsupported')
        return None

    def write_override(self, address, width, value, *, pc, sp=None):
        if not self.enabled: return False
        candidate = (pc in (FIR_PC, VBI_PC) or type(address) is int and DESTINATION <= address < DESTINATION+32
                     or address in (CONFIGURATION, OPERATION, VBI_PORT))
        if not self.sequence_pending and not candidate: return False
        if not self._ready(): return False
        if self.sequence_pending:
            return self._operation.write_override(address, width, value, pc=pc, sp=sp)
        if pc == FIR_PC or type(address) is int and DESTINATION <= address < DESTINATION+32:
            _guard(self._invalid is None and self._notification is None and len(self._fir._writes) < 16,
                'this finite fourth copy is spent or invalid; later jobs remain diagnostic')
            self._med_context()
            parents = self._parents()
            stamp = self._stamp() if self._request is None else None
            proof=(native_request.capture(self,address=address,width=width,value=value,pc=pc,sp=sp,
                predecessor_history_sha256=parents) if self._request is None and native_request.initial_order(self) else None)
            accepted = self._fir.write_override(address, width, value, pc=pc, sp=sp)
            if accepted and self._request is None:
                self._parents_hash, self._source_analog_hash, self._third_stop_hash = parents, _digest(self._analog()), _digest(self._wt())
                self._observed_writes = self._write_count()
                self._request = dict(source='continuously-observed-fourth-first-FIR-store', cycle_serial=4,
                    address=address, width=width, value=value, pc=pc, frame_sp=sp,
                    frame_sha256=hashlib.sha256(self._ordinary(MED_SP, 0xB0)).hexdigest(),
                    predecessor_history_sha256=parents, source_analog_history_sha256=self._source_analog_hash,
                    third_stop_history_sha256=self._third_stop_hash, **stamp)
                if proof is not None:
                    self._request['initial_followup_request']=proof
            self._phase = 'med' if len(self._fir._writes) == 16 else 'fir'
            return accepted
        if address == CONFIGURATION and len(self._med_records) < 4 and self._request is not None:
            self._admit_med('write', address, width, value, pc, sp)
            return True
        if (address == VBI_PORT or pc == VBI_PC) and self._request is not None:
            _guard(self._notification is None and all(type(v) is int for v in (address, width, value, pc))
                and (address, width, value, pc) == (VBI_PORT, 2, 0x838, VBI_PC),
                'only one exact fourth native H16 notification838 is supported; later jobs remain diagnostic')
            proof = self._notification_proof(sp)
            self._notification = dict(address=address, width=width, value=value, pc=pc, proof=proof)
            self._phase = 'complete'
            return True
        return False

    def observe_native_request(self, address, width, value, *, pc, sp=None):
        total = self._write_count()
        _guard(type(total) is int and total >= 1, 'accepted SHERIF write has no absolute integer cursor')
        if self._request is None:
            self._observed_writes = total
            return False
        if self._observed_writes is None or total != self._observed_writes+1:
            self._invalid = dict(reason='accepted SHERIF observer gap', actual_count=total)
            _guard(False, 'accepted SHERIF continuity was lost; no history reconstruction')
        self._observed_writes = total
        if self._phase == 'prefix':
            index = len(self._prefix_records)
            _guard(index < len(PREFIX_OUTPUTS), 'this one native nine-store parameter prefix is spent')
            expected_address, expected_value, expected_pc = PREFIX_OUTPUTS[index]
            if expected_value is None:
                expected_value = struct.unpack_from('<3H', self._fir._image, IDLE_ROW-0x08000000)[index-5]
            _guard(all(type(v) is int for v in (address, width, value, pc, sp))
                and (address, width, value, pc) == (expected_address, 2, expected_value, expected_pc)
                and self._regs(15) == pc and self._regs(13) == sp,
                'only this fresh actual ordered native H16 parameter/idle prefix may precede838')
            self._callback_context()
            self._parents()
            self._prefix_records.append(dict(address=address, width=width, value=value, pc=pc, **self._stamp()))
            return True
        return False

    def observe_native_store(self, address, width, value, *, pc, sp=None):
        if self._request is None or self._notification is not None: return False
        _guard(type(address) is int and type(width) is int and width > 0, 'ordinary AM observer address/width is invalid')
        targets = (QUEUE_FUNCTION, QUEUE_ARGUMENT, PRODUCER, CONSUMER)
        if not any(address < target+4 and target < address+width for target in targets): return False
        _guard(all(type(v) is int for v in (value, pc, sp)) and width == 4 and self._invalid is None
            and self._regs(15) == pc and self._regs(13) == sp,
            'only exact actual native word AM stores have ownership')
        self._code()
        self._parents()
        stamp = self._stamp()
        if address != CONSUMER:
            index = len(self._queue_stores)
            expected = ((QUEUE_FUNCTION, 0x08184AF9, ENQUEUE_PCS[0]),
                        (QUEUE_ARGUMENT, 0x20040, ENQUEUE_PCS[1]), (PRODUCER, 7, ENQUEUE_PCS[2]))
            _guard(self._phase == 'await-enqueue' and self._enqueue is None and index < 3
                and len(self._fir._writes) == 16 and len(self._med_records) == 4
                and (address, value, pc) == expected[index] and sp == ENQUEUE_SP,
                'fresh native function/argument/producer6-to7 stores must occur once, in order')
            r0 = 7 if index == 2 else AM_BASE+6*8
            regs = {0: r0, 4: 0x08184AF9, 5: 0x20040, 7: AM_BASE,
                    10: 0x274B0, 11: 0x280A4, 13: ENQUEUE_SP, 14: 0x080D9F5B}
            _guard(all(type(self._regs(n)) is int and self._regs(n) == v for n, v in regs.items())
                and self._u32(0x40006594) == 0x280AC
                and self._u32(PRODUCER) == self._u32(CONSUMER) == 6
                and self._ordinary(ENQUEUE_SP+20, 20) == struct.pack('<5I', 64, 2, 0x08247F90, 0, 0x080D97DD)
                and self._u32(QUEUE_FUNCTION) == (0 if index == 0 else 0x08184AF9)
                and self._u32(QUEUE_ARGUMENT) == (0x20040 if index == 2 else 0),
                'actual MED enqueue caller, empty next slot or pre-store producer/consumer changed')
            frame = hashlib.sha256(self._ordinary(ENQUEUE_SP, 40)).hexdigest()
            if index:
                _guard(frame == self._queue_stores[0]['frame_sha256']
                    and stamp['device_tick'] >= self._queue_stores[-1]['device_tick']
                    and stamp['kernel_clock'] == self._queue_stores[0]['kernel_clock'],
                    'enqueue frame or critical-section chronology changed between real stores')
            self._queue_stores.append(dict(address=address, width=width, value=value, pc=pc,
                frame_sp=sp, frame_sha256=frame, **stamp))
            return True
        _guard(self._phase == 'await-dequeue' and self._enqueue is not None and self._dequeue_store is None
            and self._dequeue is None and (value, pc, sp) == (7, DEQUEUE_PC, MANAGER_SP),
            'consumer7 requires this same actual new producer token and one fresh native dequeue')
        regs = {0: 0x20040, 1: 0x08184AF9, 2: 7, 4: AM_BASE, 5: 1, 13: MANAGER_SP}
        _guard(all(type(self._regs(n)) is int and self._regs(n) == v for n, v in regs.items())
            and self._u32(PRODUCER) == 7 and self._u32(CONSUMER) == 6
            and self._u32(QUEUE_FUNCTION) == 0x08184AF9 and self._u32(QUEUE_ARGUMENT) == 0x20040
            and self._u32(MANAGER_SP+0x1C) == 0x40003255
            and stamp['device_tick'] > self._enqueue['device_tick'],
            'actual callback/argument, pre-dequeue6 or native copied-frame caller changed')
        self._dequeue_store = dict(address=address, width=width, value=value, pc=pc, frame_sp=sp,
            frame_sha256=hashlib.sha256(self._ordinary(sp, 32)).hexdigest(),
            enqueue_sha256=_digest(self._enqueue), **stamp)
        return True

    def observe_native_instruction(self, pc):
        if self._request is None or self._notification is not None or pc not in self.hook_pcs: return False
        _guard(type(pc) is int and self._regs(15) == pc and self._invalid is None,
            'native queue observer is not at its real instruction or has lost history')
        if pc in ENQUEUE_PCS or pc == DEQUEUE_PC:
            return False  # The ordinary global-store observer captures the actual opcode's store.
        self._code()
        self._parents()
        stamp = self._stamp()
        if pc == ENQUEUE_COMMIT:
            _guard(self._phase == 'await-enqueue' and len(self._queue_stores) == 3 and self._enqueue is None
                and self._regs(13) == ENQUEUE_SP and self._u32(PRODUCER) == 7 and self._u32(CONSUMER) == 6
                and self._u32(QUEUE_FUNCTION) == 0x08184AF9 and self._u32(QUEUE_ARGUMENT) == 0x20040
                and hashlib.sha256(self._ordinary(ENQUEUE_SP, 40)).hexdigest() == self._queue_stores[0]['frame_sha256']
                and stamp['device_tick'] >= self._queue_stores[-1]['device_tick']
                and stamp['kernel_clock'] == self._queue_stores[0]['kernel_clock'],
                'held AM7 cannot reconstruct missing native slot/argument/producer-store commit history')
            self._enqueue = dict(source='continuously-observed-native-AM6-to7-enqueue', cycle_serial=4,
                callback=0x08184AF9, argument=0x20040, queue_function=QUEUE_FUNCTION, queue_argument=QUEUE_ARGUMENT,
                producer_before=6, producer_after=7, consumer_before=6, commit_pc=pc,
                request_sha256=_digest(self._request), stores=copy.deepcopy(self._queue_stores), **stamp)
            self._phase = 'await-dequeue'
            return True
        _guard(self._phase == 'await-dequeue' and self._enqueue is not None and self._dequeue_store is not None
            and self._dequeue is None and self._regs(13) == MANAGER_SP
            and self._u32(PRODUCER) == self._u32(CONSUMER) == 7
            and self._regs(0) == 0x20040 and self._regs(1) == 0x08184AF9
            and self._dequeue_store['enqueue_sha256'] == _digest(self._enqueue)
            and stamp['device_tick'] >= self._dequeue_store['device_tick'],
            'held consumed AM7 cannot reconstruct a missing actual dequeue/commit')
        self._dequeue = dict(source='continuously-observed-native-AM6-to7-dequeue', cycle_serial=4,
            callback=0x08184AF9, argument=0x20040, producer=7, consumer_before=6, consumer_after=7,
            commit_pc=pc, enqueue_sha256=_digest(self._enqueue), store=copy.deepcopy(self._dequeue_store), **stamp)
        self._phase = 'operation'
        return True

    def _operation_metadata(self):
        _guard(self._request is not None and len(self._fir._writes) == 16 and len(self._med_records) == 4
            and self._enqueue is not None and self._dequeue is not None and self._invalid is None
            and self._phase in ('operation', 'prefix'), 'operation has no complete continuously observed programming/enqueue/dequeue token')
        self._parents()
        _guard(self._enqueue.get('request_sha256') == _digest(self._request)
            and self._dequeue.get('enqueue_sha256') == _digest(self._enqueue)
            and self._dequeue_store is not None and self._dequeue['store'] == self._dequeue_store
            and self._enqueue.get('stores') == self._queue_stores
            and len(self._queue_stores) == 3,
            'native request, three queue stores or consumed-callback token changed')
        med = self._med_snapshot()
        if self._operation._starts_from_zero():
            med['shared_pending_operation_word'] = 0
        return _digest((self._parents_hash, self._request, self._fir_snapshot(), med,
            self._enqueue, self._dequeue))

    def _callback_context(self):
        initial_order=native_request.initial_order(self)
        if initial_order:
            _,proof=native_request.from_request(self)
            player=proof['handle_address']
        else:
            player=0x12748
        _guard(self._enqueue is not None and self._dequeue is not None and self._invalid is None
            and self._u32(PRODUCER) == self._u32(CONSUMER) == 7
            and self._ordinary(AM_BASE, 72) == struct.pack('<18I', 0, 0, 7, 7,
                0x08184AF9, 0x20040, 0x080D97F5, 0, 0x08184AF9, 0x20040, 0x080D97F5, 0,
                0x08184AF9, 0x20040, 0x080D97F5, 0, 0x08184AF9, 0x20040)
            and self._ordinary(0x45B74, 8) == bytes.fromhex('0001000000000000')
            and self._ordinary(0x45B7C, 40) == struct.pack('<10I', *(
                (6,5,0x80500208,0xFF,0x80500208,0,0x80500208,0xFF,0x80500208,0) if initial_order else
                (5,4,0x80500208,0,0x80500208,0xFF,0x80500208,0,0x80500208,0xFF)))
            and self._ordinary(player, 4) == b'\x03\0\x01\x64'
            and self._ordinary(0x1C9EC, 12) == struct.pack('<3I', 0x082929AC, 0x84, 1)
            and self._ordinary(0x1C54C+0x234, 64) == bytes(64)
            and self._ordinary(0x40005C14+0x14, 20) == struct.pack('<5I', AM_BASE, 1, 0x580002A4, 0, 0x080D977F)
            and self._u32(0x40005C14+0x44) == 0x40003255,
            'actual consumed seventh callback, saved native caller, active asset or pending-zero5/4 changed')
        self._code()

    def observe_instruction(self, pc, **context):
        pending = self.sequence_pending
        result = self._operation.observe_instruction(pc, **context)
        if pending and self._operation._completed:
            self._phase = 'prefix'
        return result

    def _notification_proof(self, sp):
        _guard(self._phase == 'prefix' and self._invalid is None and self._request is not None
            and self._notification is None and not self.sequence_pending,
            '838 requires this actual completed fourth programming/callback job')
        expected = {0: 0x838, 1: 0x80320000, 2: 10, 3: 10, 4: 0x360, 5: 2, 6: 0x40, 7: 0x40,
            8: 0x13, 9: 1, 10: 0x400054B0, 11: 0x40007BD4, 12: 0x080D9651,
            13: VBI_SP, 14: 0x08184B83, 15: VBI_PC}
        _guard(type(sp) is int and sp == VBI_SP
            and all(type(self._regs(n)) is int and self._regs(n) == value for n, value in expected.items()),
            'actual fourth838 operands, seventh callback or native caller changed')
        self._callback_context()
        operation = self._operation.snapshot()
        _guard(_matches(operation, dict(enabled=True, firmware_sha256=UNLOCKED_IMAGE_SHA256,
            issued=True, completed=True, sequence_pending=False, operation_board_store_validated=True,
            operation_global_store_observed=True, configuration_read_verified=True,
            configuration_board_store_validated=True, configuration_global_store_observed=True,
            known_mask=1, unknown_mask=0xFFFE, representative=1))
            and _matches(operation.get('operation_partial_word'), dict(representative=1, known_mask=1, unknown_mask=0xFFFE))
            and self._operation._last_pc == 0x08184B36
            and self._operation._parents == self._operation_metadata()
            and self._operation._frame == self._ordinary(VBI_SP, 0x48),
            'same-word OP echo, both accepted stores, native clobber or original callback frame changed')
        for address, size in CODE_WINDOWS:
            offset = address-0x08000000
            _guard(self._ordinary(address, size) == self._fir._image[offset:offset+size],
                'native fourth838/idle/WTDMA source code or row changed')
        for destination, source, size in COPIES:
            offset = source-0x08000000
            _guard(self._ordinary(destination, size) == self._fir._image[offset:offset+size],
                'actual copied native callback caller or ARM thunk changed')
        state, words, stamp = self._sherif(), self._words(), self._stamp()
        _guard(_matches(state, dict(enabled=True, active=True, firmware_sha256=UNLOCKED_IMAGE_SHA256))
            and isinstance(words, dict) and all(type(a) is int and 0 <= a <= 0xFFFFFFFF
                and type(v) is int and 0 <= v <= 0xFFFF for a, v in words.items()),
            'active authoritative MCU map is absent or contains partial/ill-typed values')
        word_hash = hashlib.sha256(b''.join(struct.pack('<IH', a, v) for a, v in sorted(words.items()))).hexdigest()
        _guard(type(state.get('known_word_count')) is int and state['known_word_count'] == len(words)
            and state.get('full_known_words_sha256') == word_hash
            and type(words.get(0x5800041C)) is int and words[0x5800041C] == 3,
            'full known map or actual retained MCUcontrol3 changed; no idle/readiness reply is inferred')
        _guard(len(self._prefix_records) == len(PREFIX_OUTPUTS),
            'all nine actual accepted prefix stores must have been observed continuously')
        prefix, recent_prefix = [], []
        last = self._dequeue
        for index, (address, value, pc) in enumerate(PREFIX_OUTPUTS):
            if value is None:
                value = struct.unpack_from('<3H', self._fir._image, IDLE_ROW-0x08000000)[index-5]
            expected_row = dict(address=address, width=2, value=value, pc=pc)
            row = self._prefix_records[index]
            _guard(_matches(row, expected_row) and set(row) == set(expected_row) | {'device_tick', 'kernel_clock', 'sherif_write_count'}
                and all(type(row[k]) is int for k in ('device_tick', 'kernel_clock', 'sherif_write_count'))
                and row['device_tick'] > last['device_tick']
                and row['kernel_clock'] == self._dequeue['kernel_clock']
                and row['sherif_write_count'] == last['sherif_write_count']+1
                and type(words.get(address)) is int and words[address] == value,
                'fresh prefix order, exact source values, absolute cursors or callback chronology changed')
            prefix.append(expected_row)
            recent_prefix.append(dict(operation='write', address=address, width=2, pc=pc))
            last = row
        recent = state.get('recent')
        _guard(isinstance(recent, list) and len(recent) >= 10
            and recent[-10] == dict(operation='read', address=0x50000230, width=2)
            and recent[-9:] == recent_prefix
            and all(all(type(row.get(k)) is int for k in ('address', 'width', 'pc')) for row in recent[-9:])
            and isinstance(state.get('counts'), dict) and type(state['counts'].get('writes')) is int
            and state['counts']['writes'] == self._observed_writes == last['sherif_write_count'] == stamp['sherif_write_count']
            and stamp['device_tick'] > last['device_tick']
            and stamp['kernel_clock'] == self._dequeue['kernel_clock'],
            'fresh frame-control read/nine-store suffix or continuously observed final cursor changed')
        return dict(cycle_serial=4, request_sha256=_digest(self._request), enqueue_sha256=_digest(self._enqueue),
            dequeue_sha256=_digest(self._dequeue), fir_sha256=_digest(self._fir_snapshot()),
            med_sha256=_digest(self._med_snapshot()), operation_sha256=_digest(operation),
            predecessor_history_sha256=self._parents_hash, source_analog_history_sha256=self._source_analog_hash,
            third_stop_history_sha256=self._third_stop_hash, native_parameter_prefix=prefix,
            native_prefix_final_write_count=last['sherif_write_count'], sherif_known_words_sha256=word_hash,
            sherif_known_word_count=len(words), retained_mcu_playback_control=3, **stamp)

    def observe_guest_write(self, address, size, value, *, pc):
        return self._operation.observe_guest_write(address, size, value, pc=pc)

    def snapshot(self):
        return self._snapshot(copy.deepcopy)

    def _snapshot(self, copy_record):
        return dict(enabled=self.enabled, firmware_sha256=UNLOCKED_IMAGE_SHA256,
            policy='CPU OUTPUT CONFINEMENT: one fourth programming job; no DSP status, completion, IRQ or tone inputs',
            cycle_serial=4, phase=self._phase, completed=self._notification is not None,
            sequence_pending=self.sequence_pending, captured_native_request=copy_record(self._request),
            fir=self._fir_snapshot(), med=self._med_snapshot(), operation=self._operation.snapshot(),
            captured_am_enqueue=copy_record(self._enqueue), captured_am_dequeue=copy_record(self._dequeue),
            captured_notification=copy_record(self._notification), native_am_store_history=copy_record(self._queue_stores),
            captured_am_dequeue_store=copy_record(self._dequeue_store), prefix_stores=copy_record(self._prefix_records),
            predecessor_history_sha256=self._parents_hash, source_analog_history_sha256=self._source_analog_hash,
            third_stop_history_sha256=self._third_stop_hash, observed_absolute_writes=self._observed_writes,
            invalidating_native_observation=copy_record(self._invalid),
            future_jobs_playback_inputs_and_physical_completion='unsupported; diagnostic; no missing-token adoption')

    def trace_snapshot(self):
        return self.snapshot()


_PROGRAMMING_SNAPSHOT = NativeAudioProgrammingCycle.snapshot


def live_programming_snapshot(snapshot):
    """Borrow standard programming records for an immediate, read-only proof."""
    from .native_audio_programming_epoch import NativeAudioProgrammingEpoch
    if (type(snapshot) is MethodType and snapshot.__func__ is _PROGRAMMING_SNAPSHOT
            and type(snapshot.__self__) in (NativeAudioProgrammingCycle, NativeAudioProgrammingEpoch)):
        return snapshot.__self__._snapshot(lambda value: value)
    return snapshot()
