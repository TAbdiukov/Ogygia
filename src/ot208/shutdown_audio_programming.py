"""One separate native shutdown-asset programming request.

The MIDI resource and MED caller differ from Wood_mid. CPU FIR/configuration
and native queue outputs retain their original exact algorithms; no playback
idle/start reply, DSP result or shutdown completion is synthesized.
"""
from copy import deepcopy
from hashlib import sha256
import struct

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256
from .native_audio_programming_epoch import NativeAudioProgrammingEpoch
from .audio_programming_cycle import (AM_BASE, PRODUCER, CONSUMER, OPERATION,
    CONFIGURATION, MED_SP, FIR_PC, SOURCE, DESTINATION, _digest, _matches, _ProgrammingOperation,
    VBI_PORT,VBI_PC,VBI_SP,PREFIX_OUTPUTS,IDLE_ROW,CODE_WINDOWS,COPIES)
from .opaque_afe_audio_operation_reassert import (PATH as OP_PATH, READ_PC as OP_READ_PC,
    FRAME_SP as OP_SP)
from .analog_shutdown_queued_zero import RELEASED_SHUTDOWN, shutdown_asset_player


ASSET_ADDRESS, ASSET_SIZE, TRACK_COUNT = 0x0828AC8E, 0x355, 7
CATALOG_ROW, RESOURCE_ID = 0x08292AA8, 0x99
PROGRAM_SERIAL, SHUTDOWN_SERIAL = 13, 12


def guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 shutdown audio programming: ' + detail)


class _ShutdownProgrammingOperation(_ProgrammingOperation):
    """Separate, initially unissued operation owner; source bit0 is zero.

    The next actual consumer must be inspected before this owner admits an
    echo. Its independently serialized future-stage fields are present now.
    """
    def read_override(self, address, width, *, pc, sp=None, r2=None):
        if self.sequence_pending or address != OPERATION:
            return super().read_override(address, width, pc=pc, sp=sp, r2=r2)
        if not self.enabled or self._issued:
            return None
        guard(self._program._phase == 'operation' and self._program._dequeue is not None,
              'new known-bit0=0 operation needs this actual consumed AM25 token')
        guard(all(type(value) is int for value in (address,width,pc,sp))
            and (address,width,pc,sp) == (OPERATION,2,OP_READ_PC,OP_SP),
            'only the actual new halfword operation OR1 consumer is established')
        entry = tuple(self._regs(n) for n in range(15))
        expected = {0:0,1:OPERATION,2:0x80000320,3:4,4:0,5:2,6:64,7:64,
                    13:OP_SP,14:0x08184B37}
        guard(all(type(value) is int for value in entry) and self._regs(15) == pc
            and all(entry[n] == value for n,value in expected.items())
            and (r2 is None or type(r2) is int and r2 == entry[2]),
            'native shutdown operation operands or callback return changed')
        self._code();self._context()
        parents = self._metadata()
        self._entry,self._frame,self._parents = entry,self._ordinary(OP_SP,0x48),parents
        self._issued,self._step = True,0
        return 0  # Only authored R/W bit0 is zero; upper15 remain opaque.

    def observe_instruction(self, pc, *, r0=None,r1=None,r2=None,cpsr=None,sp=None):
        if not self.sequence_pending:return
        step,expected = self._step,list(self._entry)
        expected[2] = 0 if step < 2 else 1 if step < 4 else 0x240 if step == 5 else 0x900
        if step >= 1:expected[3] = 1
        if step >= 9:expected[0] = 0x900
        flags = 0x40000033 if step in (7,8) else 0x33
        guard(all(type(value) is int for value in (pc,r0,r1,r2,cpsr,sp))
            and pc == OP_PATH[step] and self._regs(15) == pc
            and tuple(self._regs(n) for n in range(15)) == tuple(expected)
            and (r0,r1,r2,cpsr,sp) == (expected[0],OPERATION,expected[2],flags,OP_SP),
            'unknown operation lanes escaped the exact OR1/configuration/register/flags clobber path')
        self._unchanged()
        if step >= 3:guard(self._board_op and self._global_op,'OP echo lacks both real store observations')
        if step >= 4:guard(self._config_read,'known configuration read did not clobber the opaque register')
        if step >= 10:guard(self._board_config and self._global_config,'configuration echo lacks both store observations')
        self._last_pc = pc
        if step == len(OP_PATH)-1:self._completed,self._step = True,None
        else:self._step += 1

    def _publish(self):
        if self._board_op and self._global_op:
            self.backing[OPERATION] = 1  # Representative only; upper15 stay unknown.

    def write_override(self, address,width,value,*,pc,sp=None):
        result = super().write_override(address,width,value,pc=pc,sp=sp)
        self._publish()
        return result

    def observe_guest_write(self,address,size,value,*,pc):
        result = super().observe_guest_write(address,size,value,pc=pc)
        self._publish()
        return result

    def snapshot(self):
        state = super().snapshot()
        published = self._board_op and self._global_op
        state.update(policy='CPU OUTPUT CONFINEMENT: new known-bit0=0 OR1; upper15 opaque',
            source_known_bit0=0,representative=1 if published else 0 if self._issued else None,
            operation_partial_word=dict(representative=1,known_mask=1,unknown_mask=0xFFFE) if published else None)
        return state


class NativeShutdownAudioProgramming(NativeAudioProgrammingEpoch):
    def __init__(self, image, afe_backing, *, memory_read, registers,
                 previous_programming_snapshots, stop_snapshot, off_snapshot,
                 analog_shutdown_snapshot, shutdown_zero_snapshot, virtual_off_snapshot,
                 afe_clear_snapshot, analog_power_snapshot, afe_start_snapshot,
                 sherif_snapshot, sherif_words, sherif_write_count, device_clock, enabled=False):
        callbacks = (shutdown_zero_snapshot, virtual_off_snapshot, afe_clear_snapshot)
        if any(not callable(fn) for fn in callbacks):
            raise ValueError('Shutdown audio requires its independently retained zero/input/clear owners')
        super().__init__(image, afe_backing, cycle_serial=PROGRAM_SERIAL,
            memory_read=memory_read, registers=registers,
            previous_programming_snapshots=previous_programming_snapshots,
            third_wt_snapshot=stop_snapshot, third_audio_off_snapshot=off_snapshot,
            analog_shutdown_snapshot=analog_shutdown_snapshot,
            analog_power_snapshot=analog_power_snapshot, afe_start_snapshot=afe_start_snapshot,
            sherif_snapshot=sherif_snapshot, sherif_words=sherif_words,
            sherif_write_count=sherif_write_count, device_clock=device_clock, enabled=enabled)
        self._zero, self._virtual_off, self._afe_clear = callbacks
        self._operation = _ShutdownProgrammingOperation(image, afe_backing, program=self)
        self._shutdown_descriptor = None
        self._successor_power=None
        self._successor_stop=None
        self._final_afe=None

    def configure_final_afe_successor(self,callback):
        if not callable(callback)or self._final_afe is not None:raise ValueError('Final AFE successor must be independently bound once')
        self._final_afe=callback

    def _retained_afe(self,afe):
        from .shutdown_final_cleanup import retained_afe_view
        receipt=self._final_afe()if self._final_afe is not None else None
        result,word=retained_afe_view(afe,self.backing.get(OPERATION),receipt)
        return result,word,receipt

    def _med_snapshot(self):
        result=super()._med_snapshot()
        if self._final_afe is not None:
            _,word,receipt=self._retained_afe(self._afe())
            if receipt is not None:
                guard(self._phase=='complete'and word==1,'final AFE view requires this completed native program')
                result['shared_pending_operation_word']=1
        return result

    def configure_native_stop_successor(self,callback):
        if not callable(callback) or self._successor_stop is not None:
            raise ValueError('Shutdown programming requires its distinct later native stop')
        self._successor_stop=callback

    def _retained_stop(self):
        from .virtual_shutdown_wt_stop import retained_stop_view,checked_retirement
        receipt=self._successor_stop() if self._successor_stop is not None else None
        if receipt is not None:
            checked_retirement(receipt)
            guard(receipt['source_programming_request_sha256']==_digest(self._request),
                  'later native stop belongs to another programming source')
        return retained_stop_view(self._wt(),receipt)

    def configure_native_power_successor(self,callback):
        if not callable(callback) or self._successor_power is not None:
            raise ValueError('Shutdown programming successor requires one independent actual output owner')
        self._successor_power=callback

    def _retained_analog(self):
        from .analog_shutdown_audio_ff import retained_zero_view
        return retained_zero_view(self._analog(),self.backing.get(0x80500208),
            self._successor_power() if self._successor_power is not None else None)

    def _ready(self):
        zero, selected, clear = self._zero(), self._virtual_off(), self._afe_clear()
        return (_matches(zero, dict(mcu_shutdown_zero_requests=1, representative=0))
            and _matches(selected, dict(issued_test_inputs=1))
            and _matches(clear, dict(completed=True, sequence_pending=False)))

    def _queue_source(self):
        zero = self._zero()
        record = zero.get('captured_request')
        proof = record.get('proof') if type(record) is dict else None
        guard(type(proof) is dict and type(proof.get('cycle_serial')) is int
              and proof['cycle_serial'] >= 4, 'shutdown asset lost its actual queued-zero epoch')
        serial = proof['cycle_serial']
        released = proof.get('purpose') == RELEASED_SHUTDOWN
        cursor = proof.get('native_am_cursor_after') if released else 24
        queue = proof.get('native_register_queue_after')
        guard(type(cursor) is int and 0 <= cursor < 0xFFFFFFFF
            and type(queue) is list and len(queue) == 10
            and all(type(word) is int and 0 <= word <= 0xFFFFFFFF for word in queue)
            and queue[0] == queue[1], 'shutdown asset lost the drained register and AM queues')
        return serial, cursor, queue, released, shutdown_asset_player(zero)

    def _asset_descriptor(self):
        header = self._ordinary(ASSET_ADDRESS, 14)
        guard(header == b'MThd\0\0\0\x06\0\x01\0\x07\x01\xe0',
              'the actual format1/seven-track/division480 SMF header changed')
        row = self._ordinary(CATALOG_ROW, 56)
        guard(row == self._fir._image[CATALOG_ROW-0x08000000:CATALOG_ROW-0x08000000+56]
            and struct.unpack_from('<3I', row) == (ASSET_ADDRESS, ASSET_SIZE, 0x11)
            and row[12:28] == b'Feeling_Off_mid\0'
            and struct.unpack_from('<I', row, 52)[0] == RESOURCE_ID,
            'the admitted resource99 immutable external catalog/source changed')
        if self._phase != 'complete':
            # Admission must inspect the actual packet. After all native
            # outputs finish, that temporary MED allocation is legitimately
            # reused; the independently recorded descriptor remains history.
            guard(self._u32(0xFE10) == 0x08292A38 and self._u32(0x8330) == 0x62374
                and self._ordinary(0x62374+22, 2) == bytes((RESOURCE_ID, 2))
                and self._ordinary(0x10E68+4, 4) == b'\x99\x02\x04\x04',
                'the actual resource99 context/local parameter request is missing')
        return dict(asset_address=ASSET_ADDRESS, asset_size=ASSET_SIZE,
            asset_sha256=sha256(self._ordinary(ASSET_ADDRESS, ASSET_SIZE)).hexdigest(),
            smf_format=1, smf_track_count=TRACK_COUNT, smf_division=480,
            med_frame_sp=MED_SP, native_player=0x1C54C, parameter_block=0x1C9EC,
            saved_returns=[0x081B6389, 0x081B623F, 0x081B6713],
            native_shutdown_request_header=0x240000,
            resource_id=RESOURCE_ID, resource_catalog_row=CATALOG_ROW,
            resource_type=0x11, resource_name='Feeling_Off_mid', native_argument=2,
            purpose='STRONG INFERENCE: sound requested during native long-End shutdown; physical playback UNKNOWN')

    def _code(self):
        super()._code()
        for address, size in ((0x081B6158, 0xEC), (0x081B6304, 0x8C), (0x081B66E0, 0x38)):
            offset = address - 0x08000000
            guard(self._ordinary(address, size) == self._fir._image[offset:offset + size],
                  'native shutdown asset/parser/media request caller changed')

    def _parents(self):
        serial, _, _, _, player = self._queue_source()
        previous, stop, off, shutdown, analog, afe = (self._previous(), self._wt(), self._off(),
            self._shutdown(), self._analog(), self._afe())
        afe,retained_operation,afe_receipt=self._retained_afe(afe)
        stop=self._retained_stop()
        analog,physical_power_word=self._retained_analog()
        zero, selected, clear = self._zero(), self._virtual_off(), self._afe_clear()
        common = dict(enabled=True, firmware_sha256=UNLOCKED_IMAGE_SHA256, sequence_pending=False)
        counts = dict(fir=serial, med=serial-1, operation=serial-1, vbi=serial)
        operation_word = 1 if self._operation._board_op and self._operation._global_op else 0
        guard(type(previous) is dict and set(previous) == set(counts)
            and all(isinstance(previous[key], (tuple, list)) and len(previous[key]) == count
                    for key, count in counts.items()),
            'every earlier independent programming job must remain present in order')
        fixed = deepcopy(previous)
        expected_fir = [dict(index=n, address=DESTINATION+2*n, width=2,
            value=int.from_bytes(self._fir._source[2*n:2*n+2], 'little'), pc=FIR_PC) for n in range(16)]
        for row in previous['fir']:
            guard(_matches(row, common | dict(captured_halfwords=16, mcu_copy_stores_complete=True,
                source_address=SOURCE, destination_start=DESTINATION, copy_store_pc=FIR_PC))
                and row.get('captured_writes') == expected_fir
                and row.get('source_sha256') == sha256(self._fir._source).hexdigest(),
                'an earlier sixteen-word native FIR copy was changed or reset')
        accesses = [dict(direction=d, address=CONFIGURATION, width=2, value=v, pc=p)
            for d, p, v in (('read', 0x080D8FDE, 0x900), ('write', 0x080D8FE6, 0x100),
                           ('read', 0x080D8FE8, 0x100), ('write', 0x080D8FF0, 0x900))]
        for index, row in enumerate(previous['med']):
            # Completed programming jobs already validate and expose their
            # historical pending word. Only the two earlier live MED owners
            # still expose the separately validated final-clear value.
            expected_word = self.backing[OPERATION] if index < 2 else 1
            guard(_matches(row, common | dict(completed=True, mcu_configuration_reads=2,
                mcu_configuration_writes=2, shared_configuration_word=self._known_configuration(),
                shared_pending_operation_word=expected_word)) and row.get('captured_accesses') == accesses,
                'earlier MED records or the actual retained configuration/cleared operation changed')
            # Live shared latches are not the historical producer's bus values.
            # Normalize only those two derived fields for its immutable receipt.
            fixed['med'][index].update(shared_configuration_word=0x900, shared_pending_operation_word=1)
        for row in previous['operation']:
            guard(_matches(row, common | dict(issued=True, completed=True,
                known_mask=1, unknown_mask=0xFFFE, operation_board_store_validated=True,
                operation_global_store_observed=True, configuration_read_verified=True,
                configuration_board_store_validated=True, configuration_global_store_observed=True))
                and row.get('operation_partial_word') == dict(representative=1, known_mask=1, unknown_mask=0xFFFE),
                'an earlier actual OR1/configuration/clobber receipt changed')
        for index, row in enumerate(previous['vbi']):
            if 'captured_notification' not in row:
                guard(_matches(row, common | dict(mcu_notification_requests=1, pending_notification=True))
                    and _matches(row.get('captured_request'), dict(address=0x80320004,
                        width=2, value=0x838, pc=0x08184B86)), 'an earlier pending notification changed')
                continue
            guard(_matches(row, common | dict(completed=True, phase='complete', invalidating_native_observation=None)),
                  'an earlier programming/notification history is incomplete')
            normalized = fixed['vbi'][index]
            if afe_receipt is not None:
                guard(_matches(row.get('med'), dict(shared_pending_operation_word=retained_operation)),
                      'earlier notification lost its sealed MED operation word')
            normalized['med'].update(shared_configuration_word=0x900, shared_pending_operation_word=1)
            normalized.pop('observed_absolute_writes', None)
            proof = row.get('captured_notification', {}).get('proof')
            guard(type(proof) is dict and all(proof.get(key) == _digest(normalized[source])
                for key, source in (('request_sha256', 'captured_native_request'),
                    ('enqueue_sha256', 'captured_am_enqueue'), ('dequeue_sha256', 'captured_am_dequeue'),
                    ('fir_sha256', 'fir'), ('med_sha256', 'med'), ('operation_sha256', 'operation'))),
                'earlier notification was detached from its actual producer receipts')
        guard(_matches(stop, common | dict(cycle_serial=serial, issued_notifications=7,
                completed_native_tick_events=7, native_state2_observed=True))
            and stop.get('invalidating_stop_write') == dict(address=player+1, width=1, value=0, pc=0x080E8F50)
            and _matches(stop.get('request'), dict(frame_sp=0x27FEC, cycle_serial=serial,
                source='continuously-observed-native-stop-cycle'))
            and _matches(off, common | dict(cycle_serial=serial, completed=True))
            and off.get('stop_request_sha256') == _digest(stop['request'])
            and _matches(shutdown, common | dict(cycle_serial=serial, representative=0x1C,
                known_mask=31, unknown_mask=0xFFE0))
            and shutdown.get('low2_clear', {}).get('completed') is True
            and _matches(zero, common | dict(mcu_shutdown_zero_requests=1, representative=0,
                known_mask=31, unknown_mask=0xFFE0))
            and zero.get('captured_request') == analog.get('captured_shutdown_zero')
            and _matches(selected, common | dict(issued_test_inputs=1))
            and selected.get('input', {}).get('zero_request_sha256') == _digest(zero['captured_request'])
            and _matches(clear, common | dict(issued=True, completed=True,
                operation_board_store_validated=True, operation_global_store_observed=True,
                ordinary_flag_store_observed=True, known_mask=1, unknown_mask=0xFFFE))
            and clear.get('operation_partial_word') == dict(representative=0, known_mask=1, unknown_mask=0xFFFE),
            'this asset requires the actual shutdown12/zero/selected-input/partial-clear provenance')
        guard(_matches(analog, common | dict(authored_configuration_word=0,
                mcu_shutdown_zero_requests=1, documented_rw_control_mask=31))
            and analog.get('partial_control_word') == dict(representative=0, known_mask=31, unknown_mask=0xFFE0)
            and _matches(afe, common | dict(mcu_start_requests=1, pending_engine_request=True,
                mcu_configuration_reads=1, mcu_configuration_reasserts=1, shared_operation_bus_word=operation_word))
            and all(type(self.backing.get(address)) is int
                and (retained_operation if address==OPERATION else self.backing[address]) == value
                for address, value in {0x80400000: 0, OPERATION: operation_word,
                    CONFIGURATION: self._known_configuration(), 0x80500208: physical_power_word}.items()),
            'shutdown analog0/unknown11 or operation0/unknown15 authority changed')
        source_afe = deepcopy(afe);source_afe['shared_operation_bus_word'] = 0
        result = _digest((fixed, stop, off, shutdown, zero, selected, clear, analog, source_afe, self._asset_descriptor()))
        guard(self._parents_hash is None or result == self._parents_hash,
              'actual shutdown asset sources changed after its first accepted output')
        return result

    def _med_context(self):
        _, cursor, expected_queue, released, player = self._queue_source()
        if released:
            source = (self._u32(0x6B624) == player and self._ordinary(0x12748, 4) == bytes(4)
                and self._ordinary(player+0x14, 20) == struct.pack('<5I',
                    0x1C54C, 0x081B58D9, 0x1C9EC, 0x0813D2F9, 0x0813D36D))
        else:
            source = self._ordinary(0x127D8, 24) == struct.pack('<6I', 0x240000, 0, 0x082929AC, 0x84, 0x11, 0)
        guard(self._u32(0x40006594) == 0x280AC
            and self._ordinary(0x280AC+0xC, 8) == struct.pack('<I', 0x5441534B)+b'MED\0'
            and self._ordinary(player, 4) == b'\x03\0\x01\x64'
            and self._ordinary(0x1C9EC, 12) == struct.pack('<3I', ASSET_ADDRESS, ASSET_SIZE, 1)
            and self._u32(0x1C54C+8) == 0x0828ACED
            and self._ordinary(0x1C54C+0x234, 64) == bytes(64)
            and source
            and self._ordinary(MED_SP+0x14, 8) == struct.pack('<2I', 0x1C54C, TRACK_COUNT)
            and self._u32(MED_SP+0x24) == player
            and self._u32(MED_SP+0x64) == 0x081B6389
            and self._ordinary(MED_SP+0x7C, 12) == struct.pack('<3I', ASSET_ADDRESS, ASSET_SIZE, 2)
            and self._u32(MED_SP+0x9C) == 0x081B623F
            and self._u32(MED_SP+0xA4) == 0x10E68
            and self._u32(MED_SP+0xB4) == 0x081B6713
            and self._ordinary(0x96A38, 8) == bytes.fromhex('0000000000010000')
            and self._ordinary(0x712C6, 4) == bytes(4),
            'actual shutdown SMF parser/asset/seven-track/MED caller differs from the stale Wood request')
        am, queue = self._ordinary(AM_BASE, 80), self._ordinary(0x45B7C, 40)
        guard(am[:16] == struct.pack('<4I', 0, 0, cursor, cursor)
            and self._ordinary(0x45B74, 8) == bytes.fromhex('0001000000000000')
            and queue == struct.pack('<10I', *expected_queue),
            'the drained zero queue and completed AM cursor must remain unchanged during MED setup')
        if self._native_am_before is not None:
            guard((am, queue) == (self._native_am_before, self._native_register_queue_before),
                  'captured actual shutdown programming queue baseline changed')
        self._code()

    def write_override(self, address, width, value, *, pc, sp=None):
        fresh = self._request is None
        accepted = super().write_override(address, width, value, pc=pc, sp=sp)
        if accepted and fresh and self._request is not None:
            serial, cursor, _, _, _ = self._queue_source()
            self._native_am_before = self._ordinary(AM_BASE, 80)
            self._native_register_queue_before = self._ordinary(0x45B7C, 40)
            self._native_am_cursor = cursor
            self._native_am_slot = AM_BASE + 16 + 8 * (cursor & 7)
            self.cycle_serial = serial+1
            self._shutdown_descriptor = self._asset_descriptor()
            self._request.update(source='continuously-observed-native-shutdown-asset-first-FIR-store',
                cycle_serial=self.cycle_serial, shutdown_asset=deepcopy(self._shutdown_descriptor))
        return accepted

    def read_override(self, address, width, *, pc, sp=None, r2=None):
        if self.enabled and address == OPERATION and self._request is not None and not self.sequence_pending:
            guard(self._phase == 'operation' and self._dequeue is not None and not self._operation._issued,
                  'new known-bit0=0 operation requires one actual consumed AM25 token and unused echo')
        return super().read_override(address, width, pc=pc, sp=sp, r2=r2)

    def _callback_context(self):
        guard(self._enqueue is not None and self._dequeue is not None and self._invalid is None,
              'new operation requires this actual enqueue/dequeue, not a held callback')
        expected = bytearray(self._native_am_before)
        _, cursor, _, _, player = self._queue_source()
        struct.pack_into('<2I',expected,8,cursor+1,cursor+1)
        struct.pack_into('<2I',expected,self._native_am_slot-AM_BASE,0x08184AF9,0x20040)
        guard(self._ordinary(AM_BASE,80) == bytes(expected)
            and self._ordinary(0x45B74,8) == bytes.fromhex('0001000000000000')
            and self._ordinary(0x45B7C,40) == self._native_register_queue_before
            and self._ordinary(player,4) == b'\x03\0\x01\x64'
            and self._ordinary(0x1C9EC,12) == struct.pack('<3I',ASSET_ADDRESS,ASSET_SIZE,1)
            and self._ordinary(0x1C54C+0x234,64) == bytes(64)
            and self._ordinary(OP_SP+0x14,20) == struct.pack('<5I',AM_BASE,1,0x580002A4,0,0x080D977F)
            and self._u32(OP_SP+0x44) == 0x40003255,
            'new consumed shutdown-asset callback, exact native frame or drained zero queue changed')
        self._code()

    def _operation_metadata(self):
        guard(self._request is not None and len(self._fir._writes) == 16 and len(self._med_records) == 4
            and self._enqueue is not None and self._dequeue is not None and self._invalid is None
            and self._phase in ('operation','prefix','complete'),
            'operation lacks this complete continuously observed programming and native queue token')
        self._parents()
        guard(self._enqueue.get('request_sha256') == _digest(self._request)
            and self._dequeue.get('enqueue_sha256') == _digest(self._enqueue)
            and self._dequeue_store is not None and self._dequeue['store'] == self._dequeue_store
            and self._enqueue.get('stores') == self._queue_stores and len(self._queue_stores) == 3,
            'operation request, three real enqueue stores or native consumer receipt changed')
        med = self._med_snapshot();med['shared_pending_operation_word'] = 0
        return _digest((self._parents_hash,self._request,self._fir_snapshot(),med,self._enqueue,self._dequeue))

    def operation_authority(self):
        """Derived accepted-CPU receipt; no new history, input or callback execution."""
        op = self._operation
        if not (op._completed and op._board_op and op._global_op and op._board_config and op._global_config):
            return None
        return dict(source='continuously-observed-native-shutdown-asset-operation',program_serial=self.cycle_serial,
            address=OPERATION,width=2,value=1,pc=0x081845A2,known_mask=1,unknown_mask=0xFFFE,
            source_clear_sha256=_digest(self._afe_clear()),request_sha256=_digest(self._request),
            enqueue_sha256=_digest(self._enqueue),dequeue_sha256=_digest(self._dequeue),
            clobber_gate=0x08184B36,board_store_validated=True,global_store_observed=True,
            configuration_board_store_validated=True,configuration_global_store_observed=True)

    def _notification_proof(self, sp):
        guard(self._phase == 'prefix' and self._invalid is None and self._request is not None
            and self._notification is None and not self.sequence_pending,
            'notification requires this actual complete shutdown programming callback')
        entry = self._operation._entry
        guard(type(entry) is tuple and len(entry) == 15,
              'notification lost its actual earlier callback register frame')
        expected = {0:0x838,1:0x80320000,2:10,3:10,4:0x360,5:2,6:64,7:64,
            8:entry[8],9:entry[9],10:0x400054B0,11:entry[11],12:0x080D9651,
            13:VBI_SP,14:0x08184B83,15:VBI_PC}
        guard(type(sp) is int and sp == VBI_SP
            and all(type(self._regs(n)) is int and self._regs(n) == value for n,value in expected.items()),
            'Feeling_Off notification operands or preserved native callback registers changed')
        self._callback_context()
        operation = self._operation.snapshot()
        guard(_matches(operation,dict(enabled=True,firmware_sha256=UNLOCKED_IMAGE_SHA256,
                issued=True,completed=True,sequence_pending=False,source_known_bit0=0,
                operation_board_store_validated=True,operation_global_store_observed=True,
                configuration_read_verified=True,configuration_board_store_validated=True,
                configuration_global_store_observed=True,known_mask=1,unknown_mask=0xFFFE,representative=1))
            and operation.get('operation_partial_word') == dict(representative=1,known_mask=1,unknown_mask=0xFFFE)
            and self._operation._last_pc == 0x08184B36
            and self._operation._parents == self._operation_metadata()
            and self._operation._frame == self._ordinary(VBI_SP,0x48),
            'new known0 operation store/configuration/clobber or saved callback frame changed')
        for address,size in CODE_WINDOWS:
            offset=address-0x08000000
            guard(self._ordinary(address,size) == self._fir._image[offset:offset+size],
                  'native idle parameters or notification source changed')
        for destination,source,size in COPIES:
            offset=source-0x08000000
            guard(self._ordinary(destination,size) == self._fir._image[offset:offset+size],
                  'copied native callback dispatcher changed')
        state,words,stamp=self._sherif(),self._words(),self._stamp()
        guard(_matches(state,dict(enabled=True,active=True,firmware_sha256=UNLOCKED_IMAGE_SHA256))
            and type(words) is dict and all(type(address) is int and 0 <= address <= 0xFFFFFFFF
                and type(value) is int and 0 <= value <= 0xFFFF for address,value in words.items()),
            'actual full-known MCU map is missing or ill typed')
        word_hash=sha256(b''.join(struct.pack('<IH',a,v)for a,v in sorted(words.items()))).hexdigest()
        guard(type(state.get('known_word_count')) is int and state['known_word_count'] == len(words)
            and state.get('full_known_words_sha256') == word_hash and type(words.get(0x5800041C)) is int
            and words[0x5800041C] == 3, 'current native control3/map changed; no start reply is inferred')
        guard(len(self._prefix_records) == len(PREFIX_OUTPUTS),
              'all nine actual native parameter stores must precede notification')
        prefix,recent_prefix,last=[],[],self._dequeue
        for index,(address,value,pc) in enumerate(PREFIX_OUTPUTS):
            if value is None:
                value=struct.unpack_from('<3H',self._fir._image,IDLE_ROW-0x08000000)[index-5]
            expected_row=dict(address=address,width=2,value=value,pc=pc)
            row=self._prefix_records[index]
            guard(_matches(row,expected_row) and set(row) == set(expected_row)|{'device_tick','kernel_clock','sherif_write_count'}
                and all(type(row[k]) is int for k in ('device_tick','kernel_clock','sherif_write_count'))
                and row['device_tick'] > last['device_tick'] and row['kernel_clock'] == self._dequeue['kernel_clock']
                and row['sherif_write_count'] == last['sherif_write_count']+1
                and type(words.get(address)) is int and words[address] == value,
                'fresh ordered parameter values, absolute cursor or native callback chronology changed')
            prefix.append(expected_row);recent_prefix.append(dict(operation='write',address=address,width=2,pc=pc));last=row
        recent=state.get('recent')
        guard(type(recent) is list and len(recent) >= 10
            and recent[-10] == dict(operation='read',address=0x50000230,width=2)
            and recent[-9:] == recent_prefix
            and type(state.get('counts')) is dict and type(state['counts'].get('writes')) is int
            and state['counts']['writes'] == self._observed_writes == last['sherif_write_count'] == stamp['sherif_write_count']
            and stamp['device_tick'] > last['device_tick'] and stamp['kernel_clock'] == self._dequeue['kernel_clock'],
            'real frame-control read/nine-store suffix or uninterrupted final cursor changed')
        return dict(cycle_serial=self.cycle_serial,request_sha256=_digest(self._request),enqueue_sha256=_digest(self._enqueue),
            dequeue_sha256=_digest(self._dequeue),fir_sha256=_digest(self._fir_snapshot()),
            med_sha256=_digest(self._med_snapshot()),operation_sha256=_digest(operation),
            predecessor_history_sha256=self._parents_hash,source_analog_history_sha256=self._source_analog_hash,
            third_stop_history_sha256=self._third_stop_hash,native_parameter_prefix=prefix,
            native_prefix_final_write_count=last['sherif_write_count'],sherif_known_words_sha256=word_hash,
            sherif_known_word_count=len(words),retained_mcu_playback_control=3,**stamp)

    def snapshot(self):
        result = super().snapshot()
        result.update(policy='CPU OUTPUT ONLY: one distinct shutdown SMF/FIR/MED/native AM request',
            shutdown_asset=deepcopy(self._shutdown_descriptor),
            later_operation_and_start_reply='one bounded known0 OR1 echo; start replies and physical completion remain diagnostic')
        return result

    def validate_state(self):
        def check(condition, detail):
            if not condition:
                raise ValueError('Invalid OT208 shutdown audio programming: ' + detail)
        expected_serial = PROGRAM_SERIAL if self._request is None else self._queue_source()[0]+1
        check(type(self.enabled) is bool and type(self.cycle_serial) is int and self.cycle_serial == expected_serial
            and type(self._fir._writes) is list and len(self._fir._writes) <= 16
            and type(self._med_records) is list and len(self._med_records) <= 4
            and type(self._queue_stores) is list and len(self._queue_stores) <= 3,
            'typed finite programming fields changed')
        check(self._operation.backing is self.backing and self._operation._program is self
            and type(self._prefix_records) is list and len(self._prefix_records) <= 9
            and self._invalid is None and all(type(value) is bool for value in
                (self._operation._issued,self._operation._completed,self._operation._board_op,
                 self._operation._global_op,self._operation._config_read,self._operation._board_config,
                 self._operation._global_config)), 'operation authority or finite parameter prefix changed')
        if not self._operation._issued:
            check(not any((self._operation._completed,self._operation._board_op,self._operation._global_op,
                    self._operation._config_read,self._operation._board_config,self._operation._global_config))
                and all(value is None for value in (self._operation._entry,self._operation._frame,
                    self._operation._parents,self._operation._last_pc,self._operation._step)),
                'unissued operation cannot contain a fabricated accepted store or clobber')
        if self._request is None:
            check(self._phase == 'unissued' and self._fir._writes == [] and self._med_records == []
                and self._queue_stores == [] and self._enqueue is self._dequeue is self._dequeue_store is None
                and self._shutdown_descriptor is None and not self._operation._issued
                and self._notification is None and self._prefix_records == []
                and all(value is None for value in (self._native_am_before,
                    self._native_register_queue_before, self._native_am_cursor, self._native_am_slot,
                    self._parents_hash, self._source_analog_hash, self._third_stop_hash)),
                'unissued observer contains invented asset or queue provenance')
            return
        check(self.enabled and type(self._request) is dict
            and _matches(self._request, dict(source='continuously-observed-native-shutdown-asset-first-FIR-store',
                cycle_serial=expected_serial, address=DESTINATION, width=2, value=0x88, pc=FIR_PC, frame_sp=MED_SP))
            and type(self._shutdown_descriptor) is dict
            and self._request.get('shutdown_asset') == self._shutdown_descriptor
            and self._shutdown_descriptor == self._asset_descriptor()
            and self._request.get('predecessor_history_sha256') == self._parents_hash
            and self._source_analog_hash == _digest(self._retained_analog()[0])
            and self._third_stop_hash == _digest(self._retained_stop()),
            'first store lost the actual selected resource and independent shutdown source')
        expected_fir = [dict(index=n, address=DESTINATION+2*n, width=2,
            value=int.from_bytes(self._fir._source[2*n:2*n+2], 'little'), pc=FIR_PC)
            for n in range(len(self._fir._writes))]
        _, cursor, queue, _, _ = self._queue_source()
        slot = AM_BASE+16+8*(cursor&7)
        check(self._fir._writes == expected_fir
            and type(self._native_am_before) is bytes and len(self._native_am_before) == 80
            and struct.unpack_from('<4I', self._native_am_before) == (0, 0, cursor, cursor)
            and type(self._native_register_queue_before) is bytes and len(self._native_register_queue_before) == 40
            and self._native_register_queue_before == struct.pack('<10I', *queue)
            and self._native_am_cursor == cursor and self._native_am_slot == slot,
            'finite FIR records or captured native queue baseline changed')
        med = [dict(direction=d, address=CONFIGURATION, width=2, value=v, pc=p)
            for d, p, v in (('read', 0x080D8FDE, 0x900), ('write', 0x080D8FE6, 0x100),
                           ('read', 0x080D8FE8, 0x100), ('write', 0x080D8FF0, 0x900))]
        check(self._med_records == med[:len(self._med_records)]
            and (not self._med_records or len(self._fir._writes) == 16),
            'known configuration accesses were reset, reordered or borrowed')
        phase = ('fir' if len(self._fir._writes) < 16 else 'med' if len(self._med_records) < 4
            else 'await-enqueue' if self._enqueue is None else 'await-dequeue' if self._dequeue is None
            else 'complete' if self._notification is not None else 'prefix' if self._operation._completed else 'operation')
        check(self._phase == phase and (self._dequeue_store is None or self._enqueue is not None),
              'native programming phase skipped a finite earlier stage')
        expected_stores = ((slot, 0x08184AF9, 0x080D9F86),
            (slot+4, 0x20040, 0x080D9F88), (PRODUCER, cursor+1, 0x080D9F8E))
        check(all(_matches(row, dict(address=address, width=4, value=value, pc=pc,
            frame_sp=0x27F6C)) for row, (address, value, pc) in zip(self._queue_stores, expected_stores))
            and (not self._queue_stores or len(self._med_records) == 4),
            'native enqueue stores lack this job and original ordered opcodes')
        if self._enqueue is not None:
            check(len(self._queue_stores) == 3 and self._enqueue.get('stores') == self._queue_stores
                and self._enqueue.get('request_sha256') == _digest(self._request)
                and _matches(self._enqueue, dict(cycle_serial=expected_serial, producer_before=cursor,
                    producer_after=cursor+1, consumer_before=cursor)), 'native enqueue commit lost its three real stores')
        if self._dequeue is not None:
            check(self._enqueue is not None and self._dequeue_store is not None
                and self._dequeue.get('store') == self._dequeue_store
                and self._dequeue.get('enqueue_sha256') == _digest(self._enqueue)
                and _matches(self._dequeue, dict(cycle_serial=expected_serial, producer=cursor+1,
                    consumer_before=cursor, consumer_after=cursor+1)), 'native dequeue commit lost its actual producer token')
        op = self._operation
        if op._issued:
            check(self._dequeue is not None and op._completed and op._step is None
                and op._board_op and op._global_op and op._config_read and op._board_config and op._global_config
                and op._last_pc == 0x08184B36 and op._parents == self._operation_metadata()
                and type(op._entry) is tuple and len(op._entry) == 15
                and type(op._frame) is bytes and len(op._frame) == 0x48,
                'known0 OR1 lacks its accepted stores/configuration clobber and original native frame')
        check(not self._prefix_records or op._completed,
              'native parameters preceded the bounded operation echo')
        if self._notification is not None:
            proof=self._notification.get('proof')
            check(len(self._prefix_records) == 9 and _matches(self._notification,
                dict(address=VBI_PORT,width=2,value=0x838,pc=VBI_PC)) and type(proof) is dict
                and proof.get('cycle_serial') == expected_serial and all(proof.get(key) == _digest(source)
                    for key,source in (('request_sha256',self._request),('enqueue_sha256',self._enqueue),
                        ('dequeue_sha256',self._dequeue),('fir_sha256',self._fir_snapshot()),
                        ('med_sha256',self._med_snapshot()),('operation_sha256',op.snapshot()))),
                'notification lost its nine native stores or independent source/queue/clobber receipts')
        try:
            self._parents()
        except Trap as error:
            raise ValueError(str(error)) from error
