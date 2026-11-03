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
    CONFIGURATION, MED_SP, FIR_PC, SOURCE, DESTINATION, _digest, _matches, _ProgrammingOperation)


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
    def read_override(self, address, width, **context):
        if address == OPERATION:
            guard(False, 'shutdown source-bit0 operation is unvisited; no inherited known1 read is permitted')
        return None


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

    def _ready(self):
        zero, selected, clear = self._zero(), self._virtual_off(), self._afe_clear()
        return (_matches(zero, dict(mcu_shutdown_zero_requests=1, representative=0))
            and _matches(selected, dict(issued_test_inputs=1))
            and _matches(clear, dict(completed=True, sequence_pending=False)))

    def _asset_descriptor(self):
        header = self._ordinary(ASSET_ADDRESS, 14)
        guard(header == b'MThd\0\0\0\x06\0\x01\0\x07\x01\xe0',
              'the actual format1/seven-track/division480 SMF header changed')
        row = self._ordinary(CATALOG_ROW, 56)
        guard(self._u32(0xFE10) == 0x08292A38
            and row == self._fir._image[CATALOG_ROW-0x08000000:CATALOG_ROW-0x08000000+56]
            and struct.unpack_from('<3I', row) == (ASSET_ADDRESS, ASSET_SIZE, 0x11)
            and row[12:28] == b'Feeling_Off_mid\0'
            and struct.unpack_from('<I', row, 52)[0] == RESOURCE_ID
            and self._u32(0x8330) == 0x62374
            and self._ordinary(0x62374+22, 2) == bytes((RESOURCE_ID, 2))
            and self._ordinary(0x10E68+4, 4) == b'\x99\x02\x04\x04',
            'the actual resource99 catalog/context/local parameter request is missing')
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
        previous, stop, off, shutdown, analog, afe = (self._previous(), self._wt(), self._off(),
            self._shutdown(), self._analog(), self._afe())
        zero, selected, clear = self._zero(), self._virtual_off(), self._afe_clear()
        common = dict(enabled=True, firmware_sha256=UNLOCKED_IMAGE_SHA256, sequence_pending=False)
        counts = dict(fir=12, med=11, operation=11, vbi=12)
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
            guard(_matches(row, common | dict(completed=True, mcu_configuration_reads=2,
                mcu_configuration_writes=2, shared_configuration_word=self._known_configuration(),
                shared_pending_operation_word=0)) and row.get('captured_accesses') == accesses,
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
            normalized['med'].update(shared_configuration_word=0x900, shared_pending_operation_word=1)
            normalized.pop('observed_absolute_writes', None)
            proof = row.get('captured_notification', {}).get('proof')
            guard(type(proof) is dict and all(proof.get(key) == _digest(normalized[source])
                for key, source in (('request_sha256', 'captured_native_request'),
                    ('enqueue_sha256', 'captured_am_enqueue'), ('dequeue_sha256', 'captured_am_dequeue'),
                    ('fir_sha256', 'fir'), ('med_sha256', 'med'), ('operation_sha256', 'operation'))),
                'earlier notification was detached from its actual producer receipts')
        guard(_matches(stop, common | dict(cycle_serial=12, issued_notifications=7,
                completed_native_tick_events=7, native_state2_observed=True))
            and stop.get('invalidating_stop_write') == dict(address=0x12749, width=1, value=0, pc=0x080E8F50)
            and _matches(stop.get('request'), dict(frame_sp=0x27FEC, cycle_serial=12,
                source='continuously-observed-native-stop-cycle'))
            and _matches(off, common | dict(cycle_serial=12, completed=True))
            and off.get('stop_request_sha256') == _digest(stop['request'])
            and _matches(shutdown, common | dict(cycle_serial=12, representative=0x1C,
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
                mcu_configuration_reads=1, mcu_configuration_reasserts=1, shared_operation_bus_word=0))
            and all(type(self.backing.get(address)) is int and self.backing[address] == value
                for address, value in {0x80400000: 0, OPERATION: 0,
                    CONFIGURATION: self._known_configuration(), 0x80500208: 0}.items()),
            'shutdown analog0/unknown11 or operation0/unknown15 authority changed')
        result = _digest((fixed, stop, off, shutdown, zero, selected, clear, analog, afe, self._asset_descriptor()))
        guard(self._parents_hash is None or result == self._parents_hash,
              'actual shutdown asset sources changed after its first accepted output')
        return result

    def _med_context(self):
        guard(self._u32(0x40006594) == 0x280AC
            and self._ordinary(0x280AC+0xC, 8) == struct.pack('<I', 0x5441534B)+b'MED\0'
            and self._ordinary(0x12748, 4) == b'\x03\0\x01\x64'
            and self._ordinary(0x1C9EC, 12) == struct.pack('<3I', ASSET_ADDRESS, ASSET_SIZE, 1)
            and self._u32(0x1C54C+8) == 0x0828ACED
            and self._ordinary(0x1C54C+0x234, 64) == bytes(64)
            and self._ordinary(0x127D8, 24) == struct.pack('<6I', 0x240000, 0, 0x082929AC, 0x84, 0x11, 0)
            and self._ordinary(MED_SP+0x14, 8) == struct.pack('<2I', 0x1C54C, TRACK_COUNT)
            and self._u32(MED_SP+0x24) == 0x12748
            and self._u32(MED_SP+0x64) == 0x081B6389
            and self._ordinary(MED_SP+0x7C, 12) == struct.pack('<3I', ASSET_ADDRESS, ASSET_SIZE, 2)
            and self._u32(MED_SP+0x9C) == 0x081B623F
            and self._u32(MED_SP+0xA4) == 0x10E68
            and self._u32(MED_SP+0xB4) == 0x081B6713
            and self._ordinary(0x96A38, 8) == bytes.fromhex('0000000000010000')
            and self._ordinary(0x712C6, 4) == bytes(4),
            'actual shutdown SMF parser/asset/seven-track/MED caller differs from the stale Wood request')
        am, queue = self._ordinary(AM_BASE, 80), self._ordinary(0x45B7C, 40)
        guard(self._ordinary(AM_BASE, 16) == struct.pack('<4I', 0, 0, 24, 24)
            and self._ordinary(0x45B74, 8) == bytes.fromhex('0001000000000000')
            and queue == struct.pack('<10I', 23, 23, 0x80500208, 0,
                0x80500208, 0xFF, 0x80500208, 0, 0x80500208, 0xFF),
            'this real drained zero queue and completed AM24/24 must remain unchanged during MED setup')
        if self._native_am_before is not None:
            guard((am, queue) == (self._native_am_before, self._native_register_queue_before),
                  'captured actual shutdown programming queue baseline changed')
        self._code()

    def write_override(self, address, width, value, *, pc, sp=None):
        fresh = self._request is None
        accepted = super().write_override(address, width, value, pc=pc, sp=sp)
        if accepted and fresh and self._request is not None:
            self._native_am_before = self._ordinary(AM_BASE, 80)
            self._native_register_queue_before = self._ordinary(0x45B7C, 40)
            self._native_am_cursor = 24
            self._native_am_slot = AM_BASE + 16
            self._shutdown_descriptor = self._asset_descriptor()
            self._request.update(source='continuously-observed-native-shutdown-asset-first-FIR-store',
                cycle_serial=PROGRAM_SERIAL, shutdown_asset=deepcopy(self._shutdown_descriptor))
        return accepted

    def read_override(self, address, width, *, pc, sp=None, r2=None):
        if self.enabled and address == OPERATION and self._request is not None:
            guard(False, 'new known-bit0=0 operation request remains diagnostic until its actual consumer is checked')
        return super().read_override(address, width, pc=pc, sp=sp, r2=r2)

    def snapshot(self):
        result = super().snapshot()
        result.update(policy='CPU OUTPUT ONLY: one distinct shutdown SMF/FIR/MED/native AM request',
            shutdown_asset=deepcopy(self._shutdown_descriptor),
            later_operation_and_start_reply='diagnostic; no start input or physical completion supplied')
        return result

    def validate_state(self):
        def check(condition, detail):
            if not condition:
                raise ValueError('Invalid OT208 shutdown audio programming: ' + detail)
        check(type(self.enabled) is bool and self.cycle_serial == PROGRAM_SERIAL
            and type(self._fir._writes) is list and len(self._fir._writes) <= 16
            and type(self._med_records) is list and len(self._med_records) <= 4
            and type(self._queue_stores) is list and len(self._queue_stores) <= 3,
            'typed finite programming fields changed')
        check(self._operation.backing is self.backing and self._operation._program is self
            and not self._operation._issued and self._notification is None
            and self._prefix_records == [] and self._invalid is None,
            'unvisited operation/start or notification behavior cannot be reconstructed')
        if self._request is None:
            check(self._phase == 'unissued' and self._fir._writes == [] and self._med_records == []
                and self._queue_stores == [] and self._enqueue is self._dequeue is self._dequeue_store is None
                and self._shutdown_descriptor is None
                and all(value is None for value in (self._native_am_before,
                    self._native_register_queue_before, self._native_am_cursor, self._native_am_slot,
                    self._parents_hash, self._source_analog_hash, self._third_stop_hash)),
                'unissued observer contains invented asset or queue provenance')
            return
        check(self.enabled and type(self._request) is dict
            and _matches(self._request, dict(source='continuously-observed-native-shutdown-asset-first-FIR-store',
                cycle_serial=13, address=DESTINATION, width=2, value=0x88, pc=FIR_PC, frame_sp=MED_SP))
            and type(self._shutdown_descriptor) is dict
            and self._request.get('shutdown_asset') == self._shutdown_descriptor
            and self._shutdown_descriptor == self._asset_descriptor()
            and self._request.get('predecessor_history_sha256') == self._parents_hash
            and self._source_analog_hash == _digest(self._analog())
            and self._third_stop_hash == _digest(self._wt()),
            'first store lost the actual selected resource and independent shutdown source')
        expected_fir = [dict(index=n, address=DESTINATION+2*n, width=2,
            value=int.from_bytes(self._fir._source[2*n:2*n+2], 'little'), pc=FIR_PC)
            for n in range(len(self._fir._writes))]
        check(self._fir._writes == expected_fir
            and type(self._native_am_before) is bytes and len(self._native_am_before) == 80
            and struct.unpack_from('<4I', self._native_am_before) == (0, 0, 24, 24)
            and type(self._native_register_queue_before) is bytes and len(self._native_register_queue_before) == 40
            and struct.unpack_from('<2I', self._native_register_queue_before) == (23, 23)
            and self._native_am_cursor == 24 and self._native_am_slot == AM_BASE+16,
            'finite FIR records or captured native queue baseline changed')
        med = [dict(direction=d, address=CONFIGURATION, width=2, value=v, pc=p)
            for d, p, v in (('read', 0x080D8FDE, 0x900), ('write', 0x080D8FE6, 0x100),
                           ('read', 0x080D8FE8, 0x100), ('write', 0x080D8FF0, 0x900))]
        check(self._med_records == med[:len(self._med_records)]
            and (not self._med_records or len(self._fir._writes) == 16),
            'known configuration accesses were reset, reordered or borrowed')
        phase = ('fir' if len(self._fir._writes) < 16 else 'med' if len(self._med_records) < 4
            else 'await-enqueue' if self._enqueue is None else 'await-dequeue' if self._dequeue is None else 'operation')
        check(self._phase == phase and (self._dequeue_store is None or self._enqueue is not None),
              'native programming phase skipped a finite earlier stage')
        expected_stores = ((AM_BASE+16, 0x08184AF9, 0x080D9F86),
            (AM_BASE+20, 0x20040, 0x080D9F88), (PRODUCER, 25, 0x080D9F8E))
        check(all(_matches(row, dict(address=address, width=4, value=value, pc=pc,
            frame_sp=0x27F6C)) for row, (address, value, pc) in zip(self._queue_stores, expected_stores))
            and (not self._queue_stores or len(self._med_records) == 4),
            'native enqueue stores lack this job and original ordered opcodes')
        if self._enqueue is not None:
            check(len(self._queue_stores) == 3 and self._enqueue.get('stores') == self._queue_stores
                and self._enqueue.get('request_sha256') == _digest(self._request)
                and _matches(self._enqueue, dict(cycle_serial=13, producer_before=24,
                    producer_after=25, consumer_before=24)), 'native enqueue commit lost its three real stores')
        if self._dequeue is not None:
            check(self._enqueue is not None and self._dequeue_store is not None
                and self._dequeue.get('store') == self._dequeue_store
                and self._dequeue.get('enqueue_sha256') == _digest(self._enqueue)
                and _matches(self._dequeue, dict(cycle_serial=13, producer=25,
                    consumer_before=24, consumer_after=25)), 'native dequeue commit lost its actual producer token')
        try:
            self._parents()
        except Trap as error:
            raise ValueError(str(error)) from error
