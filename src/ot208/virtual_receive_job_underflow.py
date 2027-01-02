"""Default-off virtual underflow test continuation for one identified MCU job.

Publication is not a physical sample or a DSP response. MCU request history,
native queues, conversion, filters and pending requests keep their own owners.
"""
import copy
import hashlib
import json
import struct

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256
from .virtual_receive_underflow import COPIES, READ_PCS, READ_OFFSETS
from .virtual_deferred_receive_underflow import READS as DEFERRED_READS
from .dsp_runtime_request import JOB, JOB_WRAP, JOB_TARGET, JOB_CALLBACKS, JOB_WINDOWS


IMMEDIATE_PCS = tuple(READ_PCS)
DEFERRED_PCS = tuple(row[1] for row in DEFERRED_READS)
RESULT_ADDRESSES = frozenset(0x500000A0 + 32 * slot + offset
                            for slot in range(4) for offset in READ_OFFSETS)
CODE_WINDOWS = (*JOB_WINDOWS, (0x081834E8, 0x1CC), (0x08183654, 0x80),
                (0x080EE570, 0x88), (0x080EE368, 0xBC), (0x080EF274, 0x50),
                (0x0818FEC8, 0x94), (0x080EBF14, 0x54),
                (0x081984B4, 0x24), (0x081A1F64, 0x68), (0x080EDE10, 0x274))
# Exact copied flag reset, conditional marker enqueue and native DTIRQ gating.
# The empty-source branch supplies no new timing credit or completion.
EMPTY_COPIES = ((0x40001820, 0x0827DDB0, 0x48),
                (0x40003200, 0x0827F790, 0xE4),
                (0x400036D8, 0x0827FC68, 0x30))
CHANNEL_ROWS = ((1, 0, 0), (125, 0, 0), (174, 850, 0),
                (473, 338, 124), (548, 338, 124))
AUDIO_FLAG_CODE_WINDOWS = ((0x080EAA64, 0x1C), (0x080D9F48, 0x54),
                           (0x080D97CC, 0x2C))
AUDIO_ACTIVE_CODE_WINDOWS = ((0x080D9650, 0x164), (0x08184AF8, 0x10C))
AUDIO_ACTIVE_COPIES = (*EMPTY_COPIES[:2], (0x40004A2C, 0x08280FBC, 12))


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 virtual receive-job underflow input: ' + detail)


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def channel_for(logical_serial):
    """The identified native job maps its zero-based548 cursor through these rows."""
    cursor = (logical_serial - 1) % JOB_WRAP
    return cursor + next(offset for limit, offset, _ in CHANNEL_ROWS if cursor < limit)


class VirtualReceiveJobUnderflowInputs:
    def __init__(self, firmware_data, *, memory_read, registers, request_query,
                 initial_policy_snapshot, deferred_policy_snapshot, marker_snapshot,
                 timing_snapshot, device_clock=None, enabled=False,
                 afe_start_snapshot=None, vbi_notification_snapshot=None, cancellation_snapshot=None):
        if type(enabled) is not bool:
            raise ValueError('Virtual receive-job underflow enable must be boolean')
        if not isinstance(firmware_data, (bytes, bytearray, memoryview)):
            raise ValueError('Virtual receive-job underflow requires the external unlocked image')
        self._image = bytes(firmware_data)
        if len(self._image) != 0x400000 or hashlib.sha256(self._image).hexdigest() != UNLOCKED_IMAGE_SHA256:
            raise ValueError('Virtual receive-job underflow unlocked image identity mismatch')
        if any(not callable(callback) for callback in (memory_read, registers, request_query,
                initial_policy_snapshot, deferred_policy_snapshot, marker_snapshot, timing_snapshot)):
            raise ValueError('Virtual receive-job underflow requires real memory/register, request and policy/timing callbacks')
        if device_clock is not None and not callable(device_clock):
            raise ValueError('Virtual receive-job underflow clock must be callable or None')
        self.enabled, self._read, self._regs = enabled, memory_read, registers
        self._query, self._initial, self._deferred = request_query, initial_policy_snapshot, deferred_policy_snapshot
        self._marker, self._timing, self._clock = marker_snapshot, timing_snapshot, device_clock
        self._serial, self._stage, self._words = 5, 0, 0
        self._prefix_digest = self._triplet_request_digest = self._prefix_history_digest = None
        self._early_request_digests = {}
        self._batch = self._triplet = self._last_job = self._latest = None
        self._last_tick = self._first_tick = None
        self._afe_start = self._vbi_notification = None
        self.configure_cancellation_snapshot(cancellation_snapshot)
        self._following = None
        if afe_start_snapshot is not None or vbi_notification_snapshot is not None:
            self.configure_audio_active_provenance(afe_start_snapshot=afe_start_snapshot,
                vbi_notification_snapshot=vbi_notification_snapshot)

    def configure_audio_active_provenance(self, *, afe_start_snapshot, vbi_notification_snapshot):
        """Attach actual output owners without resetting any approved-input history."""
        if (not callable(afe_start_snapshot) or not callable(vbi_notification_snapshot)
                or getattr(self, '_afe_start', None) is not None
                or getattr(self, '_vbi_notification', None) is not None):
            raise ValueError('Receive audio-state provenance requires one fresh paired AFE/VBI callback binding')
        self._afe_start, self._vbi_notification = afe_start_snapshot, vbi_notification_snapshot

    @property
    def sequence_pending(self):
        return False

    def configure_cancellation_snapshot(self, callback=None):
        """Retain the actual native cancellation separately from every input."""
        if callback is not None and not callable(callback):
            raise ValueError('Native receive cancellation snapshot must be callable or None')
        self._cancellation = callback

    def configure_following_requests_snapshot(self, callback=None):
        if callback is not None and not callable(callback):
            raise ValueError('Following MCU-only request snapshot must be callable or None')
        self._following = callback

    def _ordinary(self, address, size):
        _guard(type(address) is int and type(size) is int and size > 0 and any(
            start <= address < address + size <= end for start, end in (
                (0, 0x100000), (0x08000000, 0x08400000), (0x40000000, 0x4000A000))),
            'guard source is outside bounded ordinary memory')
        data = self._read(address, size)
        _guard(isinstance(data, (bytes, bytearray, memoryview)) and len(data) == size,
               'ordinary-memory capture is incomplete')
        return bytes(data)

    def _words_at(self, address, count):
        return struct.unpack('<' + 'I' * count, self._ordinary(address, 4 * count))

    def _code(self, empty_boundary=False):
        for address, size in (*CODE_WINDOWS, (0x0826DBBE, 1), (0x0826DE30, 4),
                              (0x0826EA28, 60), (0x08236ECC, 0x3C), (0x08236F20, 0x30)):
            offset = address - 0x08000000
            _guard(self._ordinary(address, size) == self._image[offset:offset + size],
                   'native job/consumer/converter/queue code or ROM table changed')
        for destination, source, size in (*COPIES, *(EMPTY_COPIES if empty_boundary else ())):
            offset = source - 0x08000000
            _guard(self._ordinary(destination, size) == self._image[offset:offset + size],
                   'copied native dispatcher/filter code changed')
        _guard(self._ordinary(0x0826DBBE, 1) == b'\x01'
               and self._ordinary(0x0826DE30, 4) == struct.pack('<i', -6000),
               'only the characterized ordering and native normalization are admitted')
        _guard(self._ordinary(0x6ACC4, 60) == b''.join(struct.pack('<3I', *row) for row in CHANNEL_ROWS),
               'identified job channel cursor mapping changed')

    def _completed_prefix(self):
        initial, deferred = self._initial(), self._deferred()
        if not (isinstance(initial, dict) and initial.get('issued_test_words') == 9
                and isinstance(deferred, dict) and deferred.get('issued_test_words') == 3):
            return None
        _guard(all(state.get('enabled') is True and state.get('firmware_sha256') == UNLOCKED_IMAGE_SHA256
                   and state.get('sequence_pending') is False for state in (initial, deferred))
               and type(initial.get('issued_test_words')) is int
               and type(deferred.get('issued_test_words')) is int
               and initial.get('delivered_test_triplets') == 3
               and deferred.get('source_request_sequence') == 4
               and deferred.get('source_batch') == 1 and deferred.get('source_slot') == 3,
               'the separately approved first four triplets must have their actual owners and provenance')
        _guard(type(initial.get('last_device_tick')) is int and type(deferred.get('last_device_tick')) is int
               and initial['last_device_tick'] < deferred['last_device_tick'],
               'the first-batch deferred input must follow its immediate input epoch')
        if self._prefix_digest is None:
            records = []
            for serial in range(1, 9):
                result = self._query(serial)
                _guard(isinstance(result, dict) and isinstance(result.get('request'), dict)
                       and result.get('requested_logical_serial') == serial,
                       'the first eight actual MCU records are required once to bind prior approval history')
                records.append(result['request'])
            first_digest = _digest(records[:4])
            _guard(first_digest == initial.get('pending_request_digest')
                   and _digest(records) == deferred.get('pending_request_digest'),
                   'completed finite providers are not tied to this actual request history')
            self._prefix_digest, self._prefix_history_digest = first_digest, _digest(records)
            self._early_request_digests = {serial: _digest(records[serial - 1]) for serial in range(5, 9)}
        _guard(initial.get('pending_request_digest') == self._prefix_digest
               and deferred.get('pending_request_digest') == self._prefix_history_digest,
               'completed first-four policy history changed')
        return initial, deferred

    def _cancellation_proof(self):
        if self._cancellation is None:return None
        snapshot=self._cancellation()
        if not isinstance(snapshot,dict) or snapshot.get('native_entry') is None:return None
        from .native_receive_job_cancellation import validated_cancellation, digest
        source=snapshot['native_entry'];count=source.get('source_request_count')
        _guard(type(count) is int and 8<=count<=JOB_TARGET and count%4==0,
            'native cancellation lost its exact old output prefix')
        records=[self._query(serial).get('request') for serial in range(1,count+1)]
        pre=validated_cancellation(snapshot,records)
        _guard(pre['source_initial_sha256']==digest(self._initial())
            and pre['source_deferred_sha256']==digest(self._deferred())
            and pre['source_input_words']<=self._words
            and pre['first_drain_logical_serial']<=self._serial<=pre['effective_target'],
            'only the original native in-flight tail receives its remaining approved test words')
        return snapshot,pre

    def _request_proof(self, cancellation=None):
        state = self._query(self._serial)
        _guard(isinstance(state, dict) and state.get('firmware_sha256') == UNLOCKED_IMAGE_SHA256
               and state.get('enabled') is True and state.get('pending') is True
               and state.get('sequence_pending') is False and state.get('job_batches_enabled') is True
               and type(state.get('native_request_limit')) is int and state['native_request_limit'] == JOB_TARGET
               and state.get('first_four_request_digest') == self._prefix_digest
               and type(state.get('requested_logical_serial')) is int
               and state['requested_logical_serial'] == self._serial,
               'one actual captured request from the selected identified-job owner is required')
        count = state.get('request_count')
        target=JOB_TARGET if cancellation is None else cancellation[1]['effective_target']
        _guard(type(count) is int and self._serial <= count <= target and count % 4 == 0
               and all(type(state.get(key)) is int and state[key] == count
                       for key in ('pending_request_count', 'record_count'))
               and all(type(state.get(key)) is int and state[key] == count // 4
                       for key in ('captured_batch_count', 'complete_mcu_output_batches')),
               'a complete actual MCU batch must exist and every captured request must stay pending')
        job = state.get('identified_job')
        _guard(isinstance(job, dict) and all(type(job.get(key)) is int and job[key] == value
               for key, value in dict(address=JOB, wrap=JOB_WRAP, target=JOB_TARGET).items())
               and job.get('callbacks') == list(JOB_CALLBACKS),
               'the request owner identifies a different job')
        request = state.get('request')
        batch, slot = divmod(self._serial - 1, 4)
        expected = dict(sequence=self._serial, logical_serial=self._serial, batch=batch + 1,
            slot=slot, queue_ring_index=slot, address=0x5000008A + 4 * slot, width=2,
            command=3, pc=0x080EE04E, queue_producer=4 * (batch + 1), queue_consumer=self._serial,
            queue_record_address=0xBB628 + 12 * slot)
        _guard(isinstance(request, dict) and all(type(request.get(key)) is int and request[key] == value
            for key, value in expected.items()), 'captured logical request, batch, slot or native command changed')
        for key in ('queue_record_sha256', 'native_frame_sha256'):
            value = request.get(key)
            _guard(type(value) is str and len(value) == 64 and all(c in '0123456789abcdef' for c in value),
                   'captured request lost native queue/frame provenance')
        if self._serial >= 9:
            native = request.get('native_job')
            _guard(isinstance(native, dict)
                   and all(type(native.get(key)) is int for key in ('address', 'issued', 'pending_job_producer', 'consumed'))
                   and native.get('address') == JOB
                   and native.get('issued') == request['queue_producer']
                   and native.get('pending_job_producer') == native.get('issued')
                   and type(native.get('consumed')) is int
                   and 0 <= native['consumed'] <= self._serial - 1 < native['issued'],
                   'later requests require their actual native identified-job admission proof')
            if cancellation is not None and self._serial>cancellation[1]['source_request_count']:
                _guard(native.get('effective_target')==target
                    and native.get('native_cancellation_sha256')==_digest(cancellation[0]),
                    'post-cancel output must retain the same actual finite native cancellation receipt')
        digest = _digest(request)
        _guard(self._serial not in self._early_request_digests
               or digest == self._early_request_digests[self._serial],
               'the finite-prefix request differs from its validated historical record')
        _guard(self._stage == 0 or digest == self._triplet_request_digest,
               'captured request changed during one test triplet')
        words = request.get('bsi_data_words')
        port = 0x80220068 + 0x10 * slot
        _guard(isinstance(words, dict) and not (port in words and str(port) in words),
               'captured MCU gain-code word is absent or ambiguous')
        gain_code = words.get(port, words.get(str(port)))
        _guard(type(gain_code) is int and 0 <= gain_code <= 0xFFFFFFFF,
               'captured MCU gain-code word is not a known raw32-bit request')
        return count, slot, digest, gain_code

    def _gain_proof(self, gain_code, *, logical_serial=None):
        channel = channel_for(self._serial if logical_serial is None else logical_serial)
        band = 2 if channel <= 124 or channel >= 975 else 3
        row = 1 if gain_code & 0x1000 else 0
        offset = 0x08236F20 + 0x18 * (band - 2) + 12 * row
        base = self._words_at(offset + 4, 1)[0]
        adjustment = struct.unpack('<h', self._ordinary(offset + 8, 2))[0]
        quotient = (gain_code >> 7) & 0x1F
        _guard(base == (0x1005 if row else 5)
               and adjustment == (140 if band == 2 else 148) + 160 * row
               and gain_code == (base | (quotient << 7))
               and 2 <= quotient <= (8 if row else 21),
               'stored MCU gain code is outside the verified native quantization rows')
        table = self._ordinary(0x4065C + 0x34 * band, 0x34)
        entries = [struct.unpack_from('<hb', table, 4 * index) for index in range(13)]
        _guard(entries[-1][0] == -1 and all(0 <= entries[index][0] < entries[index + 1][0]
               for index in range(11)), 'native gain-correction table is malformed or lacks its bounded sentinel')
        correction = next(value for limit, value in entries if limit < 0 or limit >= channel)
        table_digest = hashlib.sha256(table).hexdigest()
        _guard(self._stage == 0 or table_digest == self._triplet['gain_table_digest'],
               'native gain-correction provenance changed during one test triplet')
        return 24 * quotient - adjustment + 12 - correction, table_digest

    def _following_proof(self,cancellation,count):
        if (cancellation is None or self._serial!=cancellation[1]['effective_target']
                or self._words_at(0xBB624,1)[0]==count):return None
        _guard(self._following is not None and self._serial==count
            and self._words==3*(count-5)+self._stage,
            'the final old triplet requires the separate following MCU output owner')
        snapshot=self._following()
        # This path runs for only the three final old words. Future job words
        # use their own one-record queries; no mutable-history cache is assumed.
        source_digest=_digest([self._query(serial)['request'] for serial in range(1,count+1)])
        if self._stage:
            _guard(self._triplet.get('following_output_epoch_sha256')==_digest(snapshot)
                and self._triplet.get('following_original_request_history_sha256')==source_digest,
                'one final old triplet changed its actual following output history')
        from .dsp_runtime_request_epoch import validated_output_batch
        end,last_tick=validated_output_batch(snapshot,original_request_history_sha256=source_digest,
            last_original_request_sha256=_digest(self._query(count)['request']),cancellation_snapshot=cancellation[0])
        _guard(self._clock is not None and last_tick<self._clock(), 'old tail cannot precede the actual following commits')
        return dict(snapshot=snapshot,global_output_end=end,source_digest=source_digest)

    def _job_proof(self, count, cancellation=None, following=None):
        words = self._words_at(JOB, 11)
        target=JOB_TARGET if cancellation is None else cancellation[1]['effective_target']
        if cancellation is not None:
            from .native_receive_job_cancellation import validate_live_drain
            validate_live_drain(self._read,cancellation[1],following_output_end=(following['global_output_end'] if following else None))
        _guard(words[:5] == (*JOB_CALLBACKS, JOB_WRAP, target) and words[10] & 0xFF == 0
               and (cancellation is not None or self._ordinary(0x6AE5C, 8) == struct.pack('<2I', JOB, 0x1583D0)),
               'identified job callbacks, wrap, target, flags or timer credit source changed')
        issued, consumed, limit, issue_index, consume_index = words[5:10]
        queue = self._words_at(0x45850, 25)
        result = queue[23]
        _guard(queue[:4] == (0, 0, 0, 0) and (cancellation is not None or queue[4] == (0 if issued == JOB_TARGET else JOB))
               and (cancellation is not None or issued == queue[5]) and consumed == queue[6] == queue[24]
               and 0 <= consumed <= result < count <= issued <= target
               and result == self._serial - 1 and issued - consumed <= 16 and result - consumed < 4,
               'native job/result counters do not identify the next bounded request or FIFO has no space')
        output_producer=queue[5] if cancellation is not None else issued
        output_consumer=following['global_output_end'] if following else count
        _guard(self._words_at(0xBB620, 2) == (output_producer, output_consumer) and 0 <= output_producer - output_consumer <= 4,
               'actual MCU request ring counters differ from issued job/captured output history')
        _guard(limit in range(JOB_WRAP, JOB_TARGET + 1, JOB_WRAP) and issued <= limit
               and issue_index == issued % JOB_WRAP and consume_index == consumed % JOB_WRAP
               and all(queue[7 + index % 16] == JOB for index in range(consumed, issued)),
               'native credit plateau, wrap cursor or unread job FIFO provenance changed')
        state = dict(issued=issued, consumed=consumed, issue_limit=limit, result_producer=result)
        if self._last_job is not None:
            _guard(all(state[key] >= self._last_job[key] for key in state),
                   'native job or result history regressed/restarted')
        _guard(self._ordinary(0x458B4 + 6 * ((result - 1) % 4), 6) == struct.pack('<3H', 0, 0, 2),
               'the preceding native callback has not produced its actual underflow record')
        if self._words == 0:
            _guard(result == 4 and consumed == 3
                   and self._ordinary(0x458B4, 24) == struct.pack('<3H', 0, 0, 2) * 4
                   and self._ordinary(0xBAA2C, 8) == struct.pack('<4h', *([-887] * 4)),
                   'the first four native queue/filter results must already exist')
        if cancellation is not None:
            state.update(native_cancellation_sha256=_digest(cancellation[0]),effective_target=target)
        if following is not None:
            state.update(following_output_epoch_sha256=_digest(following['snapshot']),global_output_consumer=output_consumer)
        return state

    def _empty_boundary_proof(self, count, slot, job):
        if self._ordinary(0xBB5F2, 1) != b'\x00':
            return False
        _guard(slot == 3 and self._serial in range(JOB_WRAP, JOB_TARGET + 1, JOB_WRAP)
               and count == self._serial == job['issued'] == job['issue_limit']
               and job['consumed'] == job['result_producer'] == self._serial - 1
               and self._words_at(0xBB620, 2) == (count, count)
               and self._ordinary(0xBB57C, 2) == struct.pack('<H', 0x3006),
               'empty scheduling is only supported for the final deferred input at an exhausted native credit boundary')
        return True

    def _marker_observation(self, marker):
        pending = marker.get('pending_request')
        names = ('observed_native_requests', 'superseded_unconsumed_requests', 'accepted_write_barrier')
        _guard(all(type(marker.get(key)) is int and marker[key] >= 0 for key in names)
               and marker.get('pending_request_eligible') is True and isinstance(pending, dict)
               and pending.get('consumed') is False
               and all(type(pending.get(key)) is int and pending[key] > 0
                       for key in ('serial', 'owner_write_count', 'producer_sp'))
               and pending['serial'] == marker['observed_native_requests']
               and marker['observed_native_requests'] == marker['issued_test_inputs']
                   + marker['superseded_unconsumed_requests'] + 1
               and pending['owner_write_count'] > marker['accepted_write_barrier']
               and not pending['producer_sp'] & 3
               and 0x40000000 <= pending['producer_sp'] < 0x4000A000,
               'fresh frame-marker consumer history requires its actual eligible unconsumed native request')
        return dict(marker_count=marker['issued_test_inputs'], request_serial=pending['serial'],
            owner_write_count=pending['owner_write_count'], accepted_barrier=marker['accepted_write_barrier'],
            superseded=marker['superseded_unconsumed_requests'])

    def _audio_marker_history_proof(self, marker, epoch, batch, slot, active_audio, omitted_marker,
                                    empty_audio=False):
        """Account for one proved omitted callback, without altering marker counts."""
        previous = self._triplet
        history = previous.get('audio_marker_history') if isinstance(previous, dict) else None
        required = batch + (slot == 3)
        if history is None and marker['issued_test_inputs'] >= required and not empty_audio:
            return None  # Every old context retains its unchanged marker floor.
        _guard(active_audio and not omitted_marker,
               'only the established MCU audio context can account for its single marker omission')
        observation = self._marker_observation(marker)
        _guard(not empty_audio or isinstance(history, dict),
               'empty audio scheduling requires the actual retained marker-consumption history')
        if history is None:
            # A held owner has no invented historical counter/token cache. Bind
            # its *current* observation to the actual exported completed
            # omitted triplet and exact next native deferred callback instead.
            latest = self._latest
            _guard(self._stage == 0 and slot == 3 and isinstance(previous, dict)
                   and previous.get('coexisting_active_audio_state') is True
                   and previous.get('audio_marker_omitted') is True
                   and isinstance(latest, dict)
                   and all(type(latest.get(key)) is int and latest[key] == value
                       for key, value in dict(logical_serial=self._serial - 1, batch=batch, slot=2, stage=2, value=0).items())
                   and latest.get('coexisting_mcu_audio_state10') is True
                   and latest.get('native_marker_omitted_in_transition') is True
                   and type(latest.get('device_tick')) is int and latest['device_tick'] == self._last_tick
                   and self._batch is not None and self._batch['number'] == batch
                   and previous['epoch'] == self._batch['epoch']
                   and epoch == tuple(value + 1 for value in previous['epoch'])
                   and observation['marker_count'] == required - 1,
                   'one missing frame-marker consumer requires the actual immediately preceding omitted audio epoch')
            anchor = dict(verified_omission_count=1, completed_omitted_serial=latest['logical_serial'],
                completed_omitted_epoch=list(previous['epoch']), first_normal_serial=self._serial,
                first_normal_epoch=list(epoch), first_observed_marker_count=observation['marker_count'])
            return dict(anchor=anchor, last_epoch=list(epoch), **observation)
        _guard(isinstance(history, dict) and isinstance(history.get('anchor'), dict)
               and history['anchor'].get('verified_omission_count') == 1
               and type(history['anchor'].get('verified_omission_count')) is int
               and isinstance(history.get('last_epoch'), list) and len(history['last_epoch']) == 3
               and all(type(value) is int for value in history['last_epoch'])
               and all(type(history.get(key)) is int and history[key] >= 0 for key in observation),
               'the retained single-omission marker proof is incomplete')
        anchor = history['anchor']
        _guard(all(type(anchor.get(key)) is int for key in
                   ('completed_omitted_serial', 'first_normal_serial', 'first_observed_marker_count'))
               and 4 < anchor['completed_omitted_serial'] < anchor['first_normal_serial'] <= JOB_TARGET
               and anchor['first_normal_serial'] == anchor['completed_omitted_serial'] + 1
               and anchor['first_normal_serial'] % 4 == 0
               and anchor['first_observed_marker_count'] == anchor['first_normal_serial'] // 4
               and all(isinstance(anchor.get(key), list) and len(anchor[key]) == 3
                       and all(type(value) is int for value in anchor[key])
                       for key in ('completed_omitted_epoch', 'first_normal_epoch'))
               and anchor['first_normal_epoch'] == [value + 1 for value in anchor['completed_omitted_epoch']]
               and history['last_epoch'][0] >= anchor['first_normal_epoch'][0]
               and history['marker_count'] >= anchor['first_observed_marker_count'],
               'the retained marker anchor is not the one demonstrated audio omission')
        prior_epoch = tuple(history['last_epoch'])
        if epoch == prior_epoch:
            _guard(all(observation[key] == history[key] for key in observation),
                   'one callback epoch changed its actual marker count/request/consumption history')
        elif slot == 0 and previous.get('empty_boundary'):
            boundary = self._serial - 1
            frames = epoch[0] - prior_epoch[0]
            _guard(self._stage == 0 and boundary in range(JOB_WRAP, JOB_TARGET, JOB_WRAP)
                   and self._latest['logical_serial'] == boundary and self._latest['stage'] == 2
                   and self._last_job == dict(issued=boundary, consumed=boundary - 1,
                                             issue_limit=boundary, result_producer=boundary - 1)
                   and frames > 0 and epoch[2] == prior_epoch[2] + 1
                   and observation['marker_count'] == history['marker_count'] == batch - 1
                   and observation['request_serial'] == history['request_serial'] + frames
                   and observation['superseded'] == history['superseded'] + frames
                   and observation['accepted_barrier'] == history['accepted_barrier']
                   and observation['owner_write_count'] > history['owner_write_count'],
                   'the first batch after empty credit requires the actual unconsumed marker replacements')
        else:
            timing_advance = (epoch == (prior_epoch[0] + 1, prior_epoch[1] + 1, prior_epoch[2])
                if empty_audio else epoch[0] > prior_epoch[0] and epoch[2] > prior_epoch[2])
            _guard(self._stage == 0 and timing_advance
                   and observation['marker_count'] == history['marker_count'] + 1
                   and observation['request_serial'] == history['request_serial'] + 1
                   and observation['superseded'] == history['superseded']
                   and observation['accepted_barrier'] >= history['owner_write_count']
                   and observation['owner_write_count'] > observation['accepted_barrier'],
                   'a later audio epoch requires actual consumption of the previous marker and one fresh native request')
        _guard(observation['marker_count'] >= required - 1,
               'the proven single omission cannot account for additional missing marker consumers')
        return dict(anchor=dict(history['anchor']), last_epoch=list(epoch), **observation)

    def _timing_proof(self, initial, deferred, batch, slot, empty_boundary=False,
                      active_audio=False, omitted_marker=False):
        timing = self._timing()
        expected = dict(wrap=4999, register_bias=0, event_validation_position=4939,
                        event_enable1=0, instructions_per_qbit=32, epoch_instruction=0)
        _guard(isinstance(timing, dict) and all(type(timing.get(key)) is int and timing[key] == value
            for key, value in expected.items()), 'the observed TDMA clock/configuration is required')
        events = timing.get('timed_events')
        request = events.get('dsp_interrupt_request') if isinstance(events, dict) else None
        counts = request.get('event_counts') if isinstance(request, dict) else None
        _guard(isinstance(events, dict) and events.get('enabled') == (0x3006 if empty_boundary else 0x3007)
               and isinstance(request, dict) and request.get('enabled') is (not empty_boundary)
               and request.get('asserted') is False and request.get('pulse_end_qbit') is None
               and all(type(request.get(key)) is int and request[key] == 2
                       for key in ('programmed_position', 'active_position'))
               and isinstance(counts, dict) and type(counts.get('asserted')) is int
               and type(counts.get('withdrawn')) is int and counts['asserted'] == counts['withdrawn']
               and counts['asserted'] >= 3,
               'actual DSP timing requests and withdrawals with an inactive pulse are required')
        total, tick, counter = events.get('total_qbits'), timing.get('last_instruction'), timing.get('counter')
        validation = events.get('validation_count')
        _guard(type(total) is int and type(tick) is int and type(counter) is int
               and total == tick // 32 and total % 5000 == counter and 3382 <= counter < 4941
               and type(validation) is int and validation == total // 5000 + 1
               and tick > deferred['last_device_tick']
               and (self._last_tick is None or tick >= self._last_tick),
               'test triplet crossed or regressed its native callback/clock epoch')
        if self._clock is not None:
            now = self._clock()
            _guard(type(now) is int and now == tick, 'device clock and TDMA epoch disagree')
        epoch = (total // 5000, validation, counts['withdrawn'])
        if self._stage:
            _guard(epoch == self._triplet['epoch']
                   and empty_boundary is self._triplet.get('empty_boundary', False),
                   'one triplet must remain in its actual callback epoch and scheduling mode')
        elif slot < 3:
            if slot == 0:
                prior = self._batch['epoch'] if self._batch is not None else (
                    initial['last_device_tick'] // 32 // 5000,
                    initial['last_device_tick'] // 32 // 5000 + 1, 2)
                _guard(epoch[0] > prior[0] and epoch[2] > prior[2],
                       'a new immediate batch needs a fresh actual timing request/withdrawal epoch')
            else:
                _guard(self._batch is not None and self._batch['number'] == batch
                       and epoch == self._batch['epoch'], 'three immediate results must share their native epoch')
        else:
            _guard(self._batch is not None and self._batch['number'] == batch,
                   'deferred slot3 lost its earlier immediate batch')
            previous = self._batch['epoch']
            if empty_boundary:
                _guard(epoch == (previous[0] + 1, previous[1] + 1, previous[2]),
                       'empty deferred boundary must retain its actual prior request/withdrawal and next native frame')
            else:
                _guard(epoch[0] > previous[0] and epoch[2] > previous[2],
                       'deferred slot3 requires its own later actual timing request/withdrawal')
        marker = self._marker()
        _guard(isinstance(marker, dict) and marker.get('enabled') is True
               and marker.get('firmware_sha256') == UNLOCKED_IMAGE_SHA256
               and marker.get('sequence_pending') is False and marker.get('repeated_requests_enabled') is True
               and type(marker.get('issued_test_inputs')) is int
               and type(marker.get('consumed_observed_requests')) is int
               and marker['issued_test_inputs'] == marker.get('consumed_observed_requests'),
               'the actual guarded frame-marker consumer history must precede this native callback')
        empty_audio = empty_boundary and active_audio
        history = self._audio_marker_history_proof(marker, epoch, batch, slot, active_audio, omitted_marker,
            empty_audio)
        return tick, epoch, history

    def _audio_active_proof(self):
        """Ordinary MCU state10 is not AFE/DSP completion or audio output."""
        pending_off = self._ordinary(0xBB544, 12) == struct.pack('<HHII', 2, 0x1002, 5000, 256)
        if pending_off:
            self._audio_pending_off_proof()
        afe_callback, vbi_callback = getattr(self, '_afe_start', None), getattr(self, '_vbi_notification', None)
        _guard(callable(afe_callback) and callable(vbi_callback),
               'MCU audio-state10 requires actual pending AFE and VBI output owners')
        _guard(pending_off or (self._ordinary(0x45BAC, 24) == struct.pack('<6I', 0x10, 0, 1, 1, 0x08184AF9, 0x20040)
               and self._ordinary(0x45B78, 1) == b'\0' and self._ordinary(0xBB4C0, 1) == b'\x01'),
               'MCU audio-state10 requires the exact consumed first packet and native marker-byte postcondition')
        afe, notification = afe_callback(), vbi_callback()
        for state, expected in ((afe, dict(enabled=True, firmware_sha256=UNLOCKED_IMAGE_SHA256,
                mcu_start_requests=1, pending_engine_request=True, mcu_configuration_reads=1,
                mcu_configuration_reasserts=1, shared_operation_bus_word=1)),
                (notification, dict(enabled=True, firmware_sha256=UNLOCKED_IMAGE_SHA256,
                    mcu_notification_requests=1, pending_notification=True))):
            _guard(isinstance(state, dict) and all(type(state.get(key)) is type(value) and state[key] == value
                for key, value in expected.items()), 'the real MCU AFE/VBI requests must both remain pending')
        for key, expected in (
                ('captured_start', dict(address=0x80400020, width=2, value=1, pc=0x081845A2)),
                ('captured_configuration_read', dict(address=0x80400024, width=2, value=0x900, pc=0x081845A4)),
                ('captured_configuration_reassert', dict(address=0x80400024, width=2, value=0x900, pc=0x081845B0))):
            record = afe.get(key)
            _guard(isinstance(record, dict) and record == expected
                   and all(type(record.get(field)) is int for field in expected),
                   'actual AFE request/read/reassert provenance changed')
        record = notification.get('captured_request')
        expected = dict(address=0x80320004, width=2, value=0x838, pc=0x08184B86)
        _guard(isinstance(record, dict) and all(type(record.get(key)) is int and record[key] == value
               for key, value in expected.items()) and isinstance(record.get('proof'), dict)
               and record['proof'].get('afe_start_pending') is True,
               'actual pending VBI notification was not tied to the AFE request')
        for address, size in AUDIO_ACTIVE_CODE_WINDOWS:
            offset = address - 0x08000000
            _guard(self._ordinary(address, size) == self._image[offset:offset + size],
                   'native audio-manager state return or callback state producer changed')
        for destination, source, size in AUDIO_ACTIVE_COPIES:
            offset = source - 0x08000000
            _guard(self._ordinary(destination, size) == self._image[offset:offset + size],
                   'copied audio flag/marker producer, copy-reset code or audio-manager thunk changed')

    def _audio_active_epoch_proof(self, active, omitted_marker, epoch, slot):
        if not active:
            _guard(self._triplet is None or not self._triplet.get('coexisting_active_audio_state', False),
                   'the established MCU audio-state10 scheduling context disappeared')
            return
        previous = self._triplet
        if self._stage:
            return  # The common triplet epoch and context guards already bind this word.
        _guard(previous is not None and self._latest is not None
               and self._latest.get('logical_serial') == self._serial - 1,
               'MCU audio-state10 needs the immediately preceding approved native result')
        if previous.get('coexisting_active_audio_state', False):
            if epoch == previous['epoch']:
                _guard(omitted_marker is previous.get('audio_marker_omitted', False),
                       'one native callback epoch changed its audio transition marker scheduling')
            if omitted_marker:
                _guard(previous.get('audio_marker_omitted', False) and epoch == previous['epoch'],
                       'omitted-marker scheduling is restricted to the actual audio transition epoch')
        else:
            _guard(omitted_marker and slot == 3 and previous.get('coexisting_audio_request', False)
                   and self._latest.get('slot') == 2
                   and epoch == tuple(value + 1 for value in previous['epoch']),
                   'the first MCU audio-state10 callback must follow its actual pending-request transition')

    def _audio_pending_off_proof(self):
        _guard(False, 'queued WT shutdown requires its separately bound actual job2 source')

    def _audio_stopped_proof(self):
        _guard(False, 'native stopped/omitted-marker transition requires its actual job2 source')

    def _audio_followup_pending_proof(self):
        _guard(False, 'new Wood enqueue requires its actual job2 programming source')

    def _context(self, pc, sp, count, slot, expected_gain, empty_boundary=False, following=None):
        immediate = slot < 3
        _guard(type(sp) is int and not sp & 3 and 0x40000000 <= sp and sp + 0x80 <= 0x4000A000,
               'native caller frame is outside bounded SRAM')
        if immediate:
            first_sp = sp
            expected = {0: 0x500000A0 + 32 * slot, 1: 0xBB544,
                        2: 0x500000A0 if self._stage == 0 else 0,
                        3: READ_OFFSETS[self._stage], 4: slot, 5: 3}
            if self._stage == 2:
                expected[6] = 0
            for offset, value in ((0x14, 0xB9F28), (0x18, 0xB9EE8), (0x2C, 0x400018D1)):
                _guard(self._words_at(sp + offset, 1)[0] == value, 'native immediate caller frame/return changed')
        else:
            first_sp = sp if self._stage == 0 else self._triplet['first_sp']
            _guard(sp == first_sp - (0x14 if self._stage else 0),
                   'native deferred stack allocation changed')
            expected = {0: 0x50000100, 1: 0x60 if self._stage == 0 else 0,
                        3: READ_OFFSETS[self._stage]}
            if self._stage:
                expected[2] = 1
            if self._stage == 2:
                expected[5] = 0
            _guard(self._words_at(first_sp + 0x10, 1)[0] == 0x400018D1,
                   'native deferred caller return changed')
        expected.update({13: sp, 15: pc})
        _guard(all(type(self._regs(n)) is int and self._regs(n) == value for n, value in expected.items()),
               'native read operands, slot, loop bound or prior test-word dependency changed')
        if self._stage:
            _guard(first_sp == self._triplet['first_sp'], 'one triplet changed its native frame')
        flags = self._ordinary(0xBB544, 12)
        fifo = self._words_at(0xB9E3C, 2)
        stopped_audio = (not empty_boundary and flags == struct.pack('<HHII', 0, 2, 5000, 256)
                         and (fifo[0] - fifo[1] == 2 or isinstance(self._triplet, dict)
                              and self._triplet.get('stopped_audio_proof') is not None))
        if stopped_audio:
            self._audio_stopped_proof()
        coexisting_audio_request = not empty_boundary and flags == struct.pack('<HHII', 2, 2, 5000, 256)
        pending_audio_off = not empty_boundary and flags == struct.pack('<HHII', 2, 0x1002, 5000, 256)
        empty_audio = empty_boundary and flags == struct.pack('<HHII', 0, 0x1000, 5000, 256)
        active_audio = empty_audio or pending_audio_off or (not empty_boundary and flags == struct.pack('<HHII', 0, 0x1002, 5000, 256))
        if active_audio:
            self._audio_active_proof()
        if empty_audio:
            _guard(slot == 3 and count == self._serial
                   and self._words == 3 * (self._serial - 5) + self._stage
                   and self._triplet is not None
                   and self._triplet.get('coexisting_active_audio_state') is True
                   and self._triplet.get('audio_marker_omitted') is False
                   and isinstance(self._triplet.get('audio_marker_history'), dict),
                   'the empty credit interval requires its actual active audio history')
            if not self._stage:
                _guard(self._triplet.get('empty_boundary') is False and self._latest is not None
                       and all(type(self._latest.get(key)) is int and self._latest[key] == value
                           for key, value in dict(logical_serial=self._serial - 1, slot=2, stage=2).items())
                       and self._latest.get('coexisting_mcu_audio_state10') is True,
                   'empty audio scheduling lost its actual preceding immediate result')
        if coexisting_audio_request:
            if self._ordinary(0x45BAC, 24) != struct.pack('<6I', 0, 0, 1, 0, 0x08184AF9, 0x00020040):
                self._audio_followup_pending_proof()
            _guard(self._ordinary(0xBB4C0, 1) == b'\x00',
                   'coexisting current flag2 requires its actual pending native audio request')
            for address, size in AUDIO_FLAG_CODE_WINDOWS:
                offset = address - 0x08000000
                _guard(self._ordinary(address, size) == self._image[offset:offset + size],
                       'native pending-audio enqueue/current-flag producer code changed')
        if self._stage:
            _guard(coexisting_audio_request is self._triplet.get('coexisting_audio_request', False),
                   'one triplet changed its pending-audio/current-flag provenance')
            _guard(active_audio is self._triplet.get('coexisting_active_audio_state', False),
                   'one triplet changed its MCU audio-state10 provenance')
        _guard(self._ordinary(0xBB5FC, 4) == bytes(range(4))
               and self._ordinary(0xBB5F2, 1) == (b'\x00' if empty_boundary else b'\x04')
               and flags == struct.pack('<HHII', 2 if coexisting_audio_request or pending_audio_off else 0,
                                        0x1000 if empty_audio else 0 if empty_boundary else 0x1002 if active_audio else 2,
                                        5000, 256)
               and self._ordinary(0xB9F20, 8) == struct.pack('<2I', 0x0819A761, 0x080EF275)
               and self._words_at(0xB9F3C, 1)[0] == 0x080EE571,
               'native batch shape, flags, filler, result callback or converter changed')
        channels = struct.unpack('<4H', self._ordinary(0xBB5F4, 8))
        gains = struct.unpack('<4h', self._ordinary(0xBB600, 8))
        expected_channels = tuple(channel_for(count - 3 + index) for index in range(4))
        if following is not None:
            _guard(not immediate and slot==3 and self._serial==following['snapshot']['global_output_base'],
                'following outputs cannot transfer ownership of a new input')
            expected_channels=tuple(channel_for(index+1) for index in range(4))
            expected_gains=[]
            for index,row in enumerate(following['snapshot']['requests']):
                words=row['bsi_data_words'];port=0x80220068+0x10*index
                code=words.get(port,words.get(str(port)))
                expected_gains.append(self._gain_proof(code,logical_serial=index+1)[0])
            _guard(gains==tuple(expected_gains), 'following native gain array lost its own accepted output provenance')
        _guard(channels == expected_channels, 'current native channel array is not the latest captured request batch')
        batch = (self._serial - 1) // 4 + 1
        if immediate:
            _guard(count == 4 * batch and channels[slot] == channel_for(self._serial),
                   'immediate native array is not this logical request batch')
            _guard(gains[slot] == expected_gain,
                   'native current gain does not match this historical MCU request code/correction')
            if slot or self._stage:
                _guard(self._batch is not None and channels == self._batch['channels']
                       and gains == self._batch['gains'], 'native immediate batch parameters changed during publication')
            _guard(self._ordinary(0xBB61C, 4) == struct.pack('<Hh', channels[3], gains[3]),
                   'deferred saved channel/gain were not copied from this native immediate batch')
        else:
            _guard(self._batch is not None and self._batch['number'] == batch
                   and count in (4 * batch, min(JOB_TARGET, 4 * (batch + 1)))
                   and self._ordinary(0xBB61C, 4) == struct.pack('<Hh',
                       self._batch['channels'][3], self._batch['gains'][3])
                   and self._batch['gains'][3] == expected_gain,
                   'deferred channel/gain do not belong to the saved earlier logical request batch')
        producer, consumer = fifo
        omitted_marker = (active_audio or stopped_audio) and producer - consumer == 2
        _guard(0 < consumer <= producer and producer - consumer == (1 if empty_boundary else 2 if omitted_marker else 3),
               'native callback FIFO capacity/consumed prefix changed')
        def record(index):
            return self._words_at(0xB9E44 + 8 * (index % 16), 2)
        expected_tail = (((0, 0),) if empty_boundary else (
            ((0, 0), (0x08183655, 3)) if immediate and omitted_marker else
            ((0x08183581, 6), (0, 0)) if omitted_marker else
            ((0x08197419, 0), (0, 0), (0x08183655, 3)) if immediate else
            ((0x08183581, 6), (0x08197419, 0), (0, 0))))
        _guard(record(consumer - 1) == ((0x08183581, 6) if immediate else (0x08183655, 3))
               and tuple(record(consumer + index) for index in range(len(expected_tail))) == expected_tail,
               'native callback ring does not identify this immediate/deferred invocation')
        self._code(empty_boundary)
        if self._stage:
            _guard(omitted_marker is self._triplet.get('audio_marker_omitted', False),
                   'one triplet changed its native marker scheduling mode')
        return first_sp, channels, gains, coexisting_audio_request, active_audio, omitted_marker

    def read_override(self, address, width, *, pc, sp, r2=None):
        if not self.enabled or pc not in (*IMMEDIATE_PCS, *DEFERRED_PCS) or address not in RESULT_ADDRESSES:
            return None
        prefix = self._completed_prefix()
        if prefix is None:
            return None
        _guard(self._serial <= JOB_TARGET, 'the identified job test-input limit is exhausted')
        slot = (self._serial - 1) % 4
        expected_pc = (IMMEDIATE_PCS if slot < 3 else DEFERRED_PCS)[self._stage]
        _guard(type(address) is int and address == 0x500000A0 + 32 * slot + READ_OFFSETS[self._stage]
               and type(width) is int and width == 2 and type(pc) is int and pc == expected_pc,
               'only the next logical request exact ordered halfword reads are admitted')
        cancellation = self._cancellation_proof()
        count, slot, request_digest, gain_code = self._request_proof(cancellation)
        following = self._following_proof(cancellation,count)
        job = self._job_proof(count,cancellation,following)
        empty_boundary = self._empty_boundary_proof(count, slot, job)
        expected_gain, gain_table_digest = self._gain_proof(gain_code)
        first_sp, channels, gains, coexisting_audio_request, active_audio, omitted_marker = self._context(
            pc, sp, count, slot, expected_gain, empty_boundary,following)
        batch = (self._serial - 1) // 4 + 1
        tick, epoch, marker_history = self._timing_proof(*prefix, batch, slot, empty_boundary,
            active_audio, omitted_marker)
        self._audio_active_epoch_proof(active_audio, omitted_marker, epoch, slot)
        if self._stage == 0:
            self._triplet = dict(first_sp=first_sp, epoch=epoch, gain_table_digest=gain_table_digest,
                                 empty_boundary=empty_boundary, coexisting_audio_request=coexisting_audio_request,
                                 coexisting_active_audio_state=active_audio, audio_marker_omitted=omitted_marker,
                                 audio_marker_history=marker_history)
            self._triplet_request_digest = request_digest
            if following is not None:
                self._triplet.update(following_output_epoch_sha256=_digest(following['snapshot']),
                    following_original_request_history_sha256=following['source_digest'],
                    following_global_output_end=following['global_output_end'])
            if slot == 0:
                self._batch = dict(number=batch, channels=channels, gains=gains, epoch=epoch)
        else:
            self._triplet['audio_marker_history'] = marker_history
        self._latest = dict(logical_serial=self._serial, batch=batch, slot=slot, stage=self._stage,
            address=address, pc=pc, value=0, channel=channel_for(self._serial),
            gain=(gains[slot] if slot < 3 else self._batch['gains'][3]), device_tick=tick,
            empty_scheduling_boundary=empty_boundary, coexisting_pending_mcu_audio_request=coexisting_audio_request,
            coexisting_mcu_audio_state10=active_audio, native_marker_omitted_in_transition=omitted_marker,
            single_audio_marker_omission_accounted=marker_history is not None)
        self._last_job, self._last_tick = job, tick
        if self._first_tick is None:
            self._first_tick = tick
        self._words += 1
        self._stage += 1
        if self._stage == 3:
            self._stage = 0
            self._serial += 1
        return 0

    def write_override(self, address, width, value, *, pc, sp=None):
        return False

    def snapshot(self):
        return dict(enabled=self.enabled, firmware_sha256=UNLOCKED_IMAGE_SHA256,
            policy='EMULATOR POLICY: explicit virtual underflow continuation for one identified native job',
            selection='intrinsic default off; explicit whole-job profile selection required',
            classification='deliberate raw0/0/0 test words; physical samples, no-signal meanings and companion semantics UNKNOWN',
            identified_job=dict(address=JOB, wrap=JOB_WRAP, target=JOB_TARGET, callbacks=list(JOB_CALLBACKS)),
            issued_test_words=self._words, published_triplets=self._words // 3,
            first_logical_serial=5, next_logical_serial=self._serial, next_word_index=self._stage,
            latest_input=None if self._latest is None else dict(self._latest),
            first_device_tick=self._first_tick, last_device_tick=self._last_tick,
            first_four_request_digest=self._prefix_digest,
            native_job_state=None if self._last_job is None else dict(self._last_job),
            **(dict(audio_marker_accounting=copy.deepcopy(self._triplet['audio_marker_history']))
               if self._triplet is not None and self._triplet.get('audio_marker_history') is not None else {}),
            sequence_pending=False, pending_requests='all actual captured requests remain pending',
            dsp_completion_readiness_acknowledgements_irqs='not supplied',
            strict_boundary='only logical requests5..2740 of this job; other jobs/results/consumers unsupported')

    def trace_snapshot(self):
        return self.snapshot()
