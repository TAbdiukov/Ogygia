"""Capture bounded MCU runtime requests; never execute or answer the DSP.

Command3 is observed after native receive-associated parameter setup. Its
algorithm, acknowledgement protocol and result layout remain UNKNOWN.
"""
import hashlib
import json
import struct

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256
from .bsi import BASE as BSI_BASE, CONTROL_OFFSETS, PASSIVE_TIMED_SLOT_CONTROLS
from .dsp_calibration import INVALIDATED_START, INVALIDATED_END, MODE_WORD, MODE_READ_PC


REQUEST_PC = 0x080EE04E
COMMAND_BASE = 0x5000008A
COMMAND_SLOTS = tuple(COMMAND_BASE + 4 * index for index in range(4))
ROW, ROW_SIZE = 0x0826E924, 10
CALLER, CALLER_SIZE = 0x080EDE10, 0x274
RETIRED_BOOT_RANGES = ((0x50000000, 0x50000004), (0x58000002, 0x58000004))
# Native receive consumers use three exact halfwords per32-byte slot.
# Slot3 extends beyond the earlier command7 staging retirement at+FE.
# These addresses establish reads, not their DSP producer or field meanings.
RECEIVE_RESULT_WORDS = tuple(0x50000000 + offset + 32 * slot
    for slot in range(4) for offset in (0xB0, 0xB6, 0xB8))
RECEIVE_RESULT_RANGES = tuple((address, address + 2) for address in RECEIVE_RESULT_WORDS)
JOB = 0x444CC
JOB_WRAP, JOB_TARGET = 548, 2740
JOB_CALLBACKS = (0x080E3845, 0x081A63A5, 0x080F8289)
JOB_QUEUE = 0x45850
JOB_WINDOWS = ((0x081834E8, 0x98), (0x0819A760, 0x94),
               (0x0819A7F4, 0xE4), (0x0819A8D8, 0x44),
               (0x080E3844, 0x1C), (0x081A63A4, 0x54), (0x080F8288, 0x1C),
               (0x0819A740, 0x20), (0x0819BA3C, 0x24))
BPI_GAP_WINDOWS = ((0x080EC448, 0x1C), (0x080EC464, 0xB0),
                   (0x08192768, 0x4C), (0x081927B4, 0x0C),
                   (0x080E57F8, 0x34), (0x081985E4, 0x50))
BPI_CREDIT_BOUNDARIES = tuple(range(JOB_WRAP, JOB_TARGET, JOB_WRAP))
BPI_CREDIT_GAP = (
    (0x80230000, 2, 14), (0x802300B0, 2, 0xFFFF),
    (0x802300B4, 2, 0xFFFF), (0x802300B8, 2, 0x3FFF),
    (0x80230000, 2, 15), (0x802300AC, 2, 0),
    (0x80230000, 2, 14), (0x802300B0, 2, 0xFFFF),
    (0x802300B4, 2, 0xFFFF), (0x802300B8, 2, 0x3FFF))
# Complete native startup ledger observed on a cold reset with retained NVRAM.
# Two copied initializers, enable reassertion, then two ordinary immediate/
# enable calls precede the first receive prefix. These are CPU outputs only.
_BPI_COLD_SETUP = (
    *BPI_CREDIT_GAP[4:], *BPI_CREDIT_GAP[1:4],
    *BPI_CREDIT_GAP[4:], *BPI_CREDIT_GAP[1:4],
    *BPI_CREDIT_GAP[:4], *BPI_CREDIT_GAP[4:], *BPI_CREDIT_GAP[4:])
_BPI_INITIAL_FIELDS = ('initial_setup_data_writes', 'initial_control_writes',
    'initial_event_enable_writes', 'initial_opaque_enable_writes', 'native_initial_history_sha256')


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 DSP runtime request: ' + detail)


class DSPRuntimeRequestCapture:
    def __init__(self, firmware_data, *, memory_read, registers, peer_snapshot,
                 bsi_snapshot, bpi_snapshot, tdma_enable_snapshot, enabled=False,
                 configuration_snapshot=None, fresh_mode_readback=None, allow_second_batch=False,
                 allow_job_batches=False, cancellation_snapshot=None):
        if type(enabled) is not bool:
            raise ValueError('DSP runtime request capture enable must be boolean')
        if type(allow_second_batch) is not bool:
            raise ValueError('DSP second-batch capture selection must be boolean')
        if type(allow_job_batches) is not bool:
            raise ValueError('DSP identified-job capture selection must be boolean')
        if not isinstance(firmware_data, (bytes, bytearray, memoryview)):
            raise ValueError('DSP runtime request capture requires the external unlocked image')
        self._image = bytes(firmware_data)
        if len(self._image) != 0x400000 or hashlib.sha256(self._image).hexdigest() != UNLOCKED_IMAGE_SHA256:
            raise ValueError('DSP runtime request capture unlocked image identity mismatch')
        if any(not callable(callback) for callback in (
                memory_read, registers, peer_snapshot, bsi_snapshot, bpi_snapshot, tdma_enable_snapshot)):
            raise ValueError('DSP runtime request capture requires ordinary memory/register and request metadata callbacks')
        if ((configuration_snapshot is None) != (fresh_mode_readback is None)
                or configuration_snapshot is not None and (
                    not callable(configuration_snapshot) or not callable(fresh_mode_readback))):
            raise ValueError('Runtime fresh mode readback requires paired callable configuration snapshot/readback callbacks')
        self.enabled, self._read, self._regs = enabled, memory_read, registers
        self._peer, self._bsi, self._bpi = peer_snapshot, bsi_snapshot, bpi_snapshot
        self._tdma_enables = tdma_enable_snapshot
        self._requests, self._sp = [], None
        self._first_four_request_digest = None
        self._allow_second_batch = allow_second_batch
        self._allow_job_batches, self._job_state = allow_job_batches, None
        self.blocked_reads = 0
        self._mode_callbacks = ((configuration_snapshot, fresh_mode_readback)
                                if configuration_snapshot is not None else None)
        self._mode_binding_at_request, self._mode_baseline = None, None
        self.fresh_mode_reads = 0
        self.configure_cancellation_snapshot(cancellation_snapshot)

    def configure_cancellation_snapshot(self, callback=None):
        """Bind the independent CPU receipt; it never creates request credit."""
        if callback is not None and not callable(callback):
            raise ValueError('Native receive cancellation snapshot must be callable or None')
        self._cancellation = callback

    def configure_second_batch(self, enabled=False):
        """Select only one further MCU batch; never reset or complete a request.

        Held objects require their actual first four admissions. Constructor
        selection records intent earlier, but cannot bypass those admissions.
        """
        if type(enabled) is not bool:
            raise ValueError('DSP second-batch capture selection must be boolean')
        if enabled:
            _guard(len(self._requests) == 4 or (
                getattr(self, '_allow_second_batch', False) and 4 < len(self._requests) <= 8),
                'held second-batch selection requires all four earlier native requests')
        self._allow_second_batch = enabled

    def configure_job_batches(self, enabled=False):
        """Opt in to one identified native MCU job, without resetting history."""
        if type(enabled) is not bool:
            raise ValueError('DSP identified-job capture selection must be boolean')
        if enabled:
            _guard(len(self._requests) == 8 or (
                getattr(self, '_allow_job_batches', False) and 8 < len(self._requests) <= JOB_TARGET),
                'held identified-job selection requires all eight earlier native requests')
        self._allow_job_batches = enabled

    def _request_limit(self):
        return (JOB_TARGET if getattr(self, '_allow_job_batches', False)
                else 8 if getattr(self, '_allow_second_batch', False) else 4)

    @property
    def sequence_pending(self):
        return False  # MCU output capture introduces no opaque CPU register.

    def _ordinary(self, address, size):
        _guard(type(address) is int and type(size) is int and size > 0 and any(
            start <= address < address + size <= end for start, end in (
                (0, 0x100000), (0x08000000, 0x08400000), (0x40000000, 0x4000A000))),
            'provenance is outside bounded ordinary memory')
        data = self._read(address, size)
        _guard(isinstance(data, (bytes, bytearray, memoryview)) and len(data) == size,
               'ordinary-memory capture is incomplete')
        return bytes(data)

    def _code(self, address, size):
        offset = address - 0x08000000
        _guard(self._ordinary(address, size) == self._image[offset:offset + size],
               'native receive caller or row changed')

    def _context(self, address, sp, *, logical_offset=0):
        _guard(type(logical_offset) is int and logical_offset >= 0, 'native global request cursor is invalid')
        serial = logical_offset + len(self._requests)
        limit = self._request_limit()
        _guard(serial < limit,
               'the bounded request prefix is already captured; another MCU batch is not selected/supported')
        batch, index = divmod(serial, 4)
        _guard(type(sp) is int and not sp & 3 and 0x40000000 <= sp and sp + 0x80 <= 0x4000A000,
               'native request frame is outside bounded SRAM')
        _guard(self._sp is None or sp == self._sp, 'another caller frame cannot reuse the pending batch')
        expected = {0: 3, 1: 0x50000080 + 4 * index, 2: 0x50000080,
                    4: index, 5: index, 6: index, 7: 0xBB544, 12: 0x080EDE11,
                    13: sp, 14: 0x080EE047, 15: REQUEST_PC}
        _guard(address == COMMAND_SLOTS[index] and all(
            type(self._regs(register)) is int and self._regs(register) == value
            for register, value in expected.items()), 'native request registers, slot or prefix order changed')
        self._code(CALLER, CALLER_SIZE)
        self._code(ROW, ROW_SIZE)
        _guard(self._ordinary(ROW, ROW_SIZE) == bytes((0, 1, 2, 3, 0, 2, 4, 6, 9, 99)),
               'only the observed bounded four-window row is supported')
        _guard(self._ordinary(0xBB58A, 1) == b'\0' and self._ordinary(0xBB5B8, 1) == b'\0'
               and self._ordinary(0xBB5F0, 1) == b'\0', 'native row selector or special mode changed')
        frame = self._ordinary(sp, 0x80)
        for offset, value in ((0x28, ROW + 5 + index), (0x2C, ROW + 1 + index),
                              (0x38, 0xBB5C4), (0x64, 0xBB5D4), (0x68, 0xBB5E4),
                              (0x7C, 0x40003575)):
            _guard(struct.unpack_from('<I', frame, offset)[0] == value,
                   'native row pointers or saved caller frame changed')
        producer, consumer = struct.unpack('<2I', self._ordinary(0xBB620, 8))
        _guard(producer == 4 * (batch + 1) and consumer == serial + 1,
               'actual bounded MCU queue producer/consumed prefix changed')
        record = self._ordinary(0xBB628 + 12 * index, 12)
        _guard(frame[0x18:0x24] == record, 'native dequeued record differs from the current frame')
        _guard(self._ordinary(0x45A28, 1) == bytes((index,))
               and self._ordinary(0x45A2A, 1) == bytes((index,)),
               'native published parameter indices differ from this request')
        return serial, batch, index, frame, record, producer, consumer

    def _job_proof(self, serial, producer):
        """Validate ordinary native job/FIFO state; never infer a DSP reply."""
        for address, size in JOB_WINDOWS:
            self._code(address, size)
        _guard(self._ordinary(0xB9F20, 8) == struct.pack('<2I', 0x0819A761, 0x080EF275),
               'identified-job native queue filler/result callbacks changed')
        words = struct.unpack('<11I', self._ordinary(JOB, 0x2C))
        cancellation = None
        if self._cancellation is not None:
            from .native_receive_job_cancellation import validated_cancellation, validate_live_drain, digest
            state = self._cancellation()
            cancellation = validated_cancellation(state, self._requests)
            if cancellation is not None:
                _guard(cancellation['source_request_count'] <= serial < cancellation['effective_target'],
                    'cancelled original-job output credit is exhausted; replacement jobs remain strict')
                validate_live_drain(self._read, cancellation)
        target = JOB_TARGET if cancellation is None else cancellation['effective_target']
        _guard(words[:5] == (*JOB_CALLBACKS, JOB_WRAP, target) and words[10] & 0xFF == 0,
               'identified native job callbacks, wrap, target or active flags changed')
        _guard(cancellation is not None or self._ordinary(0x6AE5C, 8) == struct.pack('<2I', JOB, 0x1583D0),
               'identified job timer/credit source changed')
        issued, consumed, issue_limit, issue_index, consume_index = words[5:10]
        queue = struct.unpack('<25I', self._ordinary(JOB_QUEUE, 0x64))
        active = queue[:5]
        _guard(active[:4] == (0, 0, 0, 0)
               and (cancellation is not None or active[4] == (0 if producer == JOB_TARGET else JOB)),
               'another active job or an unsupported terminal job unlink changed the producer')
        _guard(issued == producer == queue[5] and consumed == queue[6] == queue[24]
               and 0 <= consumed <= serial < issued <= target
               and 1 <= issued - consumed <= 16,
               'identified job and pending/result FIFO counters disagree or exceed native capacity')
        result_producer = queue[23]
        _guard(consumed <= result_producer <= serial and result_producer - consumed <= 4,
               'native result FIFO producer/consumer is unbounded or predates its captured MCU requests')
        _guard(issue_limit in range(JOB_WRAP, JOB_TARGET + 1, JOB_WRAP) and issued <= issue_limit
               and issue_index == issued % JOB_WRAP and consume_index == consumed % JOB_WRAP,
               'native job issue limit or exact producer/consumer wrap index changed')
        pending = queue[7:23]
        _guard(all(pending[index % 16] == JOB for index in range(consumed, issued)),
               'the unread native pending-job FIFO contains a different job')
        state = dict(address=JOB, issued=issued, consumed=consumed, issue_limit=issue_limit,
            issue_index=issue_index, consume_index=consume_index,
            pending_job_producer=queue[5], pending_job_consumer=queue[6],
            result_fifo_producer=result_producer, result_fifo_consumer=queue[24],
            scheduling_retired=producer == JOB_TARGET)
        if cancellation is not None:
            state.update(native_cancellation_sha256=digest(self._cancellation()),effective_target=target)
        previous = getattr(self, '_job_state', None)
        if previous is not None:
            _guard(all(state[key] >= previous[key] for key in (
                'issued', 'consumed', 'issue_limit', 'pending_job_producer',
                'pending_job_consumer', 'result_fifo_producer', 'result_fifo_consumer')),
                'native identified-job/FIFO history regressed or restarted')
        return state

    @staticmethod
    def _bpi_store_rows(words):
        return [dict(address=address, width=2, value=words[address]) for address in sorted(words)]

    @staticmethod
    def _bpi_recent_suffix(bpi, expected):
        recent = bpi.get('recent_writes')
        _guard(isinstance(recent, list) and len(expected) <= len(recent) <= 64
               and all(isinstance(row, dict) and all(type(row.get(key)) is int
                       for key in ('address', 'width', 'value')) for row in recent[-len(expected):])
               and recent[-len(expected):] == expected,
               'the exact ordered native BPI gap/five-store prefix is missing or changed')

    @staticmethod
    def _bpi_history_digest(rows):
        return hashlib.sha256(json.dumps(rows, sort_keys=True, separators=(',', ':')).encode()).hexdigest()

    def _initial_bpi_fields(self, words):
        rows = [dict(address=address, width=width, value=value) for address, width, value in _BPI_COLD_SETUP]
        rows += self._bpi_store_rows(words)
        return rows, dict(initial_setup_data_writes=sum(row[0] == 0x802300AC for row in _BPI_COLD_SETUP),
            initial_control_writes=sum(row[0] == 0x80230000 for row in _BPI_COLD_SETUP),
            initial_event_enable_writes=sum(row[0] in (0x802300B0, 0x802300B4, 0x802300B8) for row in _BPI_COLD_SETUP),
            initial_opaque_enable_writes=sum(row[0] == 0x802300B8 for row in _BPI_COLD_SETUP),
            native_initial_history_sha256=self._bpi_history_digest(rows))

    def _cold_initial_bpi_prefix(self, bpi, words, job):
        _guard(getattr(self, '_allow_job_batches', False) and not self._requests
            and isinstance(job, dict) and all(type(job.get(key)) is int and job[key] == value for key, value in
                dict(address=JOB, issued=4, consumed=0, issue_limit=JOB_WRAP, issue_index=4, consume_index=0).items()),
            'a new initial BPI ledger requires the original fresh native job and request0')
        rows, fields = self._initial_bpi_fields(words)
        _guard(bpi.get('recent_writes') == rows and len(rows) < 64,
            'the complete native initial BPI ledger must precede the exact first five stores')
        self._bpi_recent_suffix(bpi, rows)
        expected = dict(data_writes=fields['initial_setup_data_writes'] + len(words),
            control_writes=fields['initial_control_writes'], event_enable_writes=fields['initial_event_enable_writes'],
            opaque_enable_writes=fields['initial_opaque_enable_writes'], pin_drive_configuration=7, immediate_output=0)
        _guard(all(type(bpi.get(key)) is int and bpi[key] == value for key, value in expected.items())
            and bpi.get('active_slots') == {}, 'native initial BPI counters do not describe the complete recorded outputs')
        for address, size in BPI_GAP_WINDOWS: self._code(address, size)
        return dict(logical_serial=1, previous_data_writes=fields['initial_setup_data_writes'],
            data_writes=bpi['data_writes'], receive_prefix_data_writes=5, intervening_data_writes=0,
            accounted_intervening_data_writes=0, gap_after_logical_serial=0, **fields,
            scope='complete native initial BPI output ledger and fresh prefix; absolute counts retained, no hardware response')

    def _retained_initial_bpi_fields(self):
        first = self._requests[0] if self._requests else None
        proof = first.get('bpi_prefix_proof') if isinstance(first, dict) else None
        if not isinstance(proof, dict) or not any(key in proof for key in _BPI_INITIAL_FIELDS):
            return None
        words = first.get('bpi_data_words')
        _guard(isinstance(words, dict) and set(words) == {0x80230004+4*n for n in (0, 1, 2, 3, 35)}
            and all(type(value) is int and 0 <= value <= 0x3FF for value in words.values()),
            'the retained first native BPI prefix was replaced or changed')
        _, fields = self._initial_bpi_fields(words)
        expected = dict(sequence=1, logical_serial=1, batch=1, slot=0, queue_ring_index=0,
            address=COMMAND_SLOTS[0], width=2, command=3, pc=REQUEST_PC, queue_producer=4, queue_consumer=1)
        job = first.get('native_job')
        _guard(all(type(first.get(key)) is int and first[key] == value for key, value in expected.items())
            and isinstance(job, dict) and all(type(job.get(key)) is int and job[key] == value for key, value in
                dict(address=JOB, issued=4, consumed=0, issue_limit=JOB_WRAP, issue_index=4, consume_index=0).items())
            and all(type(proof.get(key)) is type(value) and proof[key] == value for key, value in fields.items())
            and all(type(proof.get(key)) is int and proof[key] == value for key, value in
                dict(logical_serial=1, previous_data_writes=fields['initial_setup_data_writes'],
                    data_writes=fields['initial_setup_data_writes']+5, receive_prefix_data_writes=5,
                    intervening_data_writes=0, accounted_intervening_data_writes=0, gap_after_logical_serial=0).items()),
            'the immutable first native BPI baseline/proof cannot be reconstructed or replaced')
        return fields

    def _bpi_prefix_proof(self, bpi, words, serial, job):
        """Account for exact bounded native credit gaps, never rebase a counter."""
        if serial < 4 and not getattr(self, '_allow_job_batches', False):
            return None  # Preserve the separately bounded original four-request contract.
        total = bpi.get('data_writes')
        _guard(type(total) is int and total >= 0,
               'each extended request requires its fresh five-store native BPI prefix')
        if serial == 0 and total != 10:
            return self._cold_initial_bpi_prefix(bpi, words, job)
        initial = self._retained_initial_bpi_fields() if serial else None
        previous = self._requests[-1] if serial else None
        cursor = previous.get('bpi_prefix_proof') if previous is not None else None
        _guard(initial is None or cursor is not None,
            'the actual initial BPI baseline requires every later accepted absolute cursor')
        current_rows = self._bpi_store_rows(words)
        recent = bpi.get('recent_writes')
        gap_visible = serial in BPI_CREDIT_BOUNDARIES and isinstance(recent, list) and any(
            isinstance(row, dict) and row.get('address') == 0x802300AC for row in recent)
        if cursor is not None:
            _guard(isinstance(cursor, dict) and type(cursor.get('logical_serial')) is int
                   and cursor['logical_serial'] == serial
                   and type(cursor.get('data_writes')) is int and cursor['data_writes'] >= 0
                   and type(cursor.get('gap_after_logical_serial')) is int
                   and (cursor['gap_after_logical_serial'] in BPI_CREDIT_BOUNDARIES
                        or (initial is not None and cursor['gap_after_logical_serial'] == 0))
                   and cursor['gap_after_logical_serial'] < serial
                   and type(cursor.get('accounted_intervening_data_writes')) is int
                   and (1 <= cursor['accounted_intervening_data_writes'] <= (
                       cursor['gap_after_logical_serial'] // JOB_WRAP)
                       or (initial is not None and cursor['accounted_intervening_data_writes'] == 0
                           and cursor['gap_after_logical_serial'] == 0)),
                   'the prior accepted absolute BPI cursor or bounded credit-gap history changed')
            previous_total = cursor['data_writes']
            accounted = cursor['accounted_intervening_data_writes']
            previous_gap = cursor['gap_after_logical_serial']
            if initial is not None:
                _guard(all(type(cursor.get(key)) is type(value) and cursor[key] == value for key, value in initial.items())
                    and previous_total == initial['initial_setup_data_writes']+5*serial+accounted,
                    'the actual initial BPI anchor or retained absolute cursor changed')
                if total == previous_total+5 and not gap_visible:
                    _guard(all(type(bpi.get(key)) is int and bpi[key] == value for key, value in dict(
                        control_writes=initial['initial_control_writes']+3*accounted,
                        event_enable_writes=initial['initial_event_enable_writes']+6*accounted,
                        opaque_enable_writes=initial['initial_opaque_enable_writes']+2*accounted).items()),
                        'the independently commanded initial BPI control history changed')
            if total == previous_total + 5 and not gap_visible:
                self._bpi_recent_suffix(bpi, current_rows)
                return dict(cursor, logical_serial=serial + 1,
                            previous_data_writes=previous_total, data_writes=total,
                            intervening_data_writes=0)
        else:
            previous_total, accounted, previous_gap = 5 * (serial + 1), 0, 0
            if total == previous_total + 5 and not gap_visible:
                return None  # The original absolute-count proof remains unchanged.
        _guard(getattr(self, '_allow_job_batches', False) and serial in BPI_CREDIT_BOUNDARIES
               and serial > previous_gap and accounted < len(BPI_CREDIT_BOUNDARIES)
               and total == previous_total + 1 + 5
               and isinstance(job, dict) and job['address'] == JOB
               and (job['issued'], job['consumed'], job['issue_limit'],
                    job['issue_index'], job['consume_index']) == (serial + 4, serial, serial + JOB_WRAP, 4, 0),
               'each extended request requires its fresh five-store native BPI prefix; another output gap is unproved')
        expected = dict(sequence=serial, logical_serial=serial, batch=serial // 4, slot=3,
            queue_ring_index=3, address=COMMAND_SLOTS[3], width=2, command=3,
            pc=REQUEST_PC, queue_producer=serial, queue_consumer=serial)
        _guard(isinstance(previous, dict) and all(type(previous.get(key)) is int and previous[key] == value
               for key, value in expected.items()), 'the actual last exhausted-credit request must anchor the BPI gap')
        prior_job = previous.get('native_job')
        _guard(isinstance(prior_job, dict) and all(type(prior_job.get(key)) is int and prior_job[key] == value
               for key, value in dict(address=JOB, issued=serial, issue_limit=serial, issue_index=0).items())
               and isinstance(previous.get('bpi_data_words'), dict)
               and set(previous['bpi_data_words']) == {0x80230004 + 4 * slot for slot in (12, 13, 14, 15, 38)}
               and all(type(value) is int and 0 <= value <= 0x3FF for value in previous['bpi_data_words'].values()),
               'the immutable exhausted-credit admission lacks its original native job/BPI proof')
        new_accounted = accounted + 1
        _guard(all(type(bpi.get(key)) is int and bpi[key] == value for key, value in
                   dict(control_writes=(12 if initial is None else initial['initial_control_writes']) + 3 * new_accounted,
                        event_enable_writes=(27 if initial is None else initial['initial_event_enable_writes']) + 6 * new_accounted,
                        opaque_enable_writes=(9 if initial is None else initial['initial_opaque_enable_writes']) + 2 * new_accounted,
                        pin_drive_configuration=7, immediate_output=0).items())
               and bpi.get('active_slots') == {},
               'the independently commanded BPI output/control history changed')
        for address, size in BPI_GAP_WINDOWS:
            self._code(address, size)
        gap_rows = [dict(address=address, width=width, value=value)
                    for address, width, value in BPI_CREDIT_GAP]
        history = self._bpi_store_rows(previous['bpi_data_words']) + gap_rows + current_rows
        self._bpi_recent_suffix(bpi, history)
        digest = lambda value: hashlib.sha256(json.dumps(
            value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
        return dict(logical_serial=serial + 1, previous_data_writes=previous_total,
            data_writes=total, receive_prefix_data_writes=5, intervening_data_writes=1,
            accounted_intervening_data_writes=new_accounted, gap_after_logical_serial=serial,
            native_gap_history_sha256=digest(history), anchor_request_sha256=digest(previous), **(initial or {}),
            scope='exact bounded native credit-gap BPI output; no counter rebase or hardware response')

    def _parameters(self, index, serial, job=None):
        peer = self._peer()
        _guard(isinstance(peer, dict) and peer.get('firmware_sha256') == UNLOCKED_IMAGE_SHA256
               and peer.get('phase') == 'complete' and peer.get('completed_control_exchange') is True
               and type(peer.get('post_ready_table_applied')) is int and peer['post_ready_table_applied'] == 129
               and peer.get('post_ready_table_complete') is True,
               'the actual completed boot exchange and post-ready MCU configuration are required')
        enables = self._tdma_enables()
        _guard(isinstance(enables, dict) and all(type(enables.get(port)) is int and enables[port] == 0
            for port in (0x80200158, 0x8020015C)), 'actual TDMA BSI enable banks must remain known zero')
        bsi, bpi = self._bsi(), self._bpi()
        _guard(isinstance(bsi, dict) and bsi.get('control') == 0xA7 and bsi.get('pair_count') == 44,
               'native BSI write-bank configuration changed')
        capture = bsi.get('passive_timed_slot_configuration')
        _guard(isinstance(capture, dict) and capture.get('enabled') is True
               and capture.get('selected_bank') == 'write'
               and type(capture.get('control_write_count')) is int
               and capture['control_write_count'] == 5 * (serial + 1),
               'each request requires its complete five-control native BSI prefix')
        controls, words = bsi.get('write_controls'), bsi.get('data_registers')
        _guard(isinstance(controls, dict) and isinstance(words, dict)
               and set(controls) == {BSI_BASE + offset for offset in CONTROL_OFFSETS}
               and all(type(word) is int and (word == 20 or (
                   port - BSI_BASE in PASSIVE_TIMED_SLOT_CONTROLS
                   and word == PASSIVE_TIMED_SLOT_CONTROLS[port - BSI_BASE]))
                   for port, word in controls.items()), 'complete known BSI write-bank capture is unavailable')
        slots = (3 * index, 3 * index + 1, 3 * index + 2, 12 + 2 * index, 13 + 2 * index)
        bsi_words = {}
        for slot in slots:
            offset = 4 + 8 * slot
            _guard(type(controls.get(BSI_BASE + offset)) is int
                   and controls[BSI_BASE + offset] == PASSIVE_TIMED_SLOT_CONTROLS[offset]
                   and type(words.get(BSI_BASE + offset + 4)) is int
                   and 0 <= words[BSI_BASE + offset + 4] <= 0xFFFFFFFF,
                   'one of the five current native BSI control/data pairs is incomplete')
            bsi_words[BSI_BASE + offset + 4] = words[BSI_BASE + offset + 4]
        _guard(isinstance(bpi, dict) and type(bpi.get('petev')) is int
               and bpi['petev'] == 0 and isinstance(bpi.get('write_slots'), dict),
               'native BPI write-bank capture is unavailable')
        bpi_words = {}
        for slot in (*range(4 * index, 4 * index + 4), 35 + index):
            value = bpi['write_slots'].get(slot)
            _guard(type(value) is int and 0 <= value <= 0x3FF,
                   'one of the five current native BPI parameter stores is incomplete')
            bpi_words[0x80230004 + 4 * slot] = value
        return bsi_words, bpi_words, self._bpi_prefix_proof(bpi, bpi_words, serial, job)

    def _configuration_proof(self):
        state = self._mode_callbacks[0]()
        expected = dict(firmware_sha256=UNLOCKED_IMAGE_SHA256, writes=12, expected_writes=12,
            complete=True, parent_writes=18, parent_expected_writes=18, parent_configuration_complete=True,
            runtime_zero_mode_configured=True, runtime_zero_mode_pending_index=0)
        _guard(isinstance(state, dict) and all(type(state.get(key)) is type(value) and state[key] == value
            for key, value in expected.items()), 'complete native configuration and zero-mode provenance are required')
        calls, writes = state.get('runtime_zero_mode_calls'), state.get('runtime_zero_mode_validated_requests')
        _guard(type(calls) is int and calls >= 0 and type(writes) is int and writes == 4 * calls,
               'zero-mode producer counts do not establish complete four-store calls')
        return calls, writes

    def _fresh_mode_value(self, width, *, pc, sp, r2):
        callbacks = getattr(self, '_mode_callbacks', None)
        baseline = getattr(self, '_mode_baseline', None)
        _guard(type(width) is int and width == 2 and baseline is not None
               and callbacks is getattr(self, '_mode_binding_at_request', None),
               'fresh mode readback requires the original pre-first-request baseline and callback binding')
        calls, writes = self._configuration_proof()
        old_calls, old_writes = baseline
        _guard(calls > old_calls and writes - old_writes == 4 * (calls - old_calls),
               'no complete post-first-request native zero-mode producer establishes A2')
        # This direct delegate retains the existing calibration owner's full
        # getter/code/register/frame/current-word guards. Never call Board.read.
        value = callbacks[1](MODE_WORD, width, pc=pc, sp=sp, r2=r2)
        _guard(type(value) is int and value == 0, 'delegated native mode getter did not establish exact MCU word zero')
        _guard(self._configuration_proof() == (calls, writes),
               'native zero-mode provenance changed during the delegated getter')
        self.fresh_mode_reads = getattr(self, 'fresh_mode_reads', 0) + 1
        return value

    def write_override(self, address, width, value, *, pc, sp=None):
        if not self.enabled or pc != REQUEST_PC:
            return False
        _guard(type(address) is int and type(width) is int and width == 2
               and type(value) is int and value == 3,
               'only the exact native halfword command3 is supported')
        serial, batch, index, frame, record, producer, consumer = self._context(address, sp)
        job = self._job_proof(serial, producer) if getattr(self, '_allow_job_batches', False) else None
        bsi_words, bpi_words, bpi_prefix = self._parameters(index, serial, job)
        baseline = (self._configuration_proof() if serial == 0 and self._mode_callbacks is not None else None)
        self._requests.append(dict(sequence=serial + 1, logical_serial=serial + 1,
            batch=batch + 1, slot=index, queue_ring_index=index, address=address, width=2,
            command=3, pc=REQUEST_PC, frame_sp=sp, queue_producer=producer, queue_consumer=consumer,
            queue_record_address=0xBB628 + 12 * index, queue_record_sha256=hashlib.sha256(record).hexdigest(),
            native_frame_sha256=hashlib.sha256(frame).hexdigest(),
            bsi_data_words=bsi_words, bpi_data_words=bpi_words, state='pending; DSP execution unsupported'))
        if job is not None:
            self._requests[-1]['native_job'] = dict(job)
            self._job_state = job
        if bpi_prefix is not None:
            self._requests[-1]['bpi_prefix_proof'] = dict(bpi_prefix)
        self._sp = sp
        if serial == 0:
            self._mode_baseline = baseline
            self._mode_binding_at_request = self._mode_callbacks
        if serial == 3:
            self._cache_first_four_request_digest()
        return True

    def read_override(self, address, width, *, pc=None, sp=None, r2=None):
        if not self._requests or type(address) is not int:
            return None
        if (address == MODE_WORD and pc == MODE_READ_PC
                and getattr(self, '_mode_callbacks', None) is not None):
            return self._fresh_mode_value(width, pc=pc, sp=sp, r2=r2)
        ranges = ((INVALIDATED_START, INVALIDATED_END), *RETIRED_BOOT_RANGES,
                  *RECEIVE_RESULT_RANGES)
        if type(width) is not int or width <= 0:
            _guard(not any(start <= address < end for start, end in ranges),
                   'invalid access to retired DSP command/status data')
            return None
        if any(address < end and start < address + width for start, end in ranges):
            self.blocked_reads += 1
            raise Trap('OT208 DSP runtime request is pending without an implemented DSP response: '
                       f'address={address:#010x}, width={width}; prior boot/calibration words are not fresh results')
        return None

    @staticmethod
    def _copy_request(request):
        copied = dict(request, bsi_data_words=dict(request['bsi_data_words']),
                      bpi_data_words=dict(request['bpi_data_words']))
        if 'native_job' in request:
            copied['native_job'] = dict(request['native_job'])
        if 'bpi_prefix_proof' in request:
            copied['bpi_prefix_proof'] = dict(request['bpi_prefix_proof'])
        return copied

    def _cache_first_four_request_digest(self):
        """Bind only stored MCU history, including for held older objects."""
        if getattr(self, '_first_four_request_digest', None) is None and len(self._requests) >= 4:
            self._first_four_request_digest = hashlib.sha256(json.dumps(
                self._requests[:4], sort_keys=True, separators=(',', ':')).encode()).hexdigest()
        return getattr(self, '_first_four_request_digest', None)

    def _snapshot_metadata(self):
        count = len(self._requests)
        return dict(enabled=self.enabled, firmware_sha256=UNLOCKED_IMAGE_SHA256,
            classification='CONFIRMED MCU-authored receive-setup-associated request capture',
            request_count=count, pending_request_count=count,
            second_batch_enabled=getattr(self, '_allow_second_batch', False),
            job_batches_enabled=getattr(self, '_allow_job_batches', False),
            native_request_limit=self._request_limit(),
            identified_job=dict(address=JOB, wrap=JOB_WRAP, target=JOB_TARGET,
                callbacks=list(JOB_CALLBACKS),
                last_validated_state=(dict(self._job_state) if getattr(self, '_job_state', None) is not None else None),
                scope='ordinary MCU queue/job counters only; no DSP execution or completion inferred'),
            captured_batch_count=(count + 3) // 4, complete_mcu_output_batches=count // 4,
            sequence_pending=False, command_slots=list(COMMAND_SLOTS), frame_sp=self._sp,
            pending=bool(count), blocked_reads=self.blocked_reads,
            invalidated_command_buffer_range=[INVALIDATED_START, INVALIDATED_END] if count else None,
            invalidation_scope='preserves prior command7 staging retirement; not a recovered command3 result layout',
            retired_boot_control_ranges=[list(extent) for extent in RETIRED_BOOT_RANGES] if count else [],
            receive_result_word_addresses=list(RECEIVE_RESULT_WORDS),
            retired_receive_result_word_addresses=list(RECEIVE_RESULT_WORDS) if count else [],
            receive_result_word_scope=(
                'CONFIRMED native halfword consumers: B0/B6/B8 plus32-byte slot stride for slots0..3; '
                'DSP producer, field meanings, validity/error sentinels and physical measurements UNKNOWN'),
            historical_boot_acknowledgements='retired after runtime request; never replayed by this owner',
            fresh_mode_readback=dict(configured=getattr(self, '_mode_callbacks', None) is not None,
                baseline=None if getattr(self, '_mode_baseline', None) is None else list(self._mode_baseline),
                reads=getattr(self, 'fresh_mode_reads', 0), address=MODE_WORD, pc=MODE_READ_PC,
                scope='only complete post-first-request MCU zero-mode producer plus existing full native getter guard; '
                      'no DSP acknowledgement or pending-request completion'),
            dsp_execution_acknowledgements_readiness_results_irqs='unsupported',
            command3_algorithm_and_result_layout='UNKNOWN',
            timeout_or_completion='not implemented or inferred',
            source_scope='one native caller frame; default four requests, optional second batch or explicitly '
                         'identified finite2740-output native job; no inferred DSP completion')

    def snapshot(self):
        return dict(self._snapshot_metadata(),
                    requests=[self._copy_request(request) for request in self._requests])

    def trace_snapshot(self):
        """Bounded event metadata: copy only the latest captured MCU output."""
        return dict(self._snapshot_metadata(), record_count=len(self._requests),
                    latest_request=self._copy_request(self._requests[-1]) if self._requests else None)

    def request_snapshot_for(self, logical_serial):
        """Return metadata and one detached historical request, without guest reads.

        A positive one-based serial beyond captured history returns request=None.
        This is MCU output provenance, never a DSP result or a fresh input.
        """
        if type(logical_serial) is not int or logical_serial <= 0:
            raise ValueError('DSP request query requires a positive integer logical serial')
        count = len(self._requests)
        return dict(self._snapshot_metadata(), record_count=count,
            requested_logical_serial=logical_serial,
            first_four_request_digest=self._cache_first_four_request_digest(),
            request=self._copy_request(self._requests[logical_serial - 1]) if logical_serial <= count else None)
