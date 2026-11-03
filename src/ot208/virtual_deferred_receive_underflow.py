"""Default-off explicit zero triplet for the first deferred receive callback.

This separate test policy supplies no physical sample, DSP reply or completion.
The approved immediate nine-word policy is neither extended nor re-used here.
"""
import hashlib
import json
import struct

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256
from . import receive_cold_job_context as cold_job
from .virtual_receive_underflow import COPIES


READS = ((0x50000110, 0x0818365E, 0), (0x50000116, 0x08183676, 0),
         (0x50000118, 0x0818367A, 0))
CODE_WINDOWS = ((0x08183654, 0x80), (0x080EE570, 0x88),
                (0x080EE368, 0xBC), (0x080EF274, 0x50))


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 virtual deferred receive underflow input: ' + detail)


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


class VirtualDeferredReceiveUnderflowInputs:
    def __init__(self, firmware_data, *, memory_read, registers, request_snapshot,
                 initial_policy_snapshot, timing_snapshot, marker_snapshot,
                 device_clock=None, enabled=False):
        if type(enabled) is not bool:
            raise ValueError('Virtual deferred receive underflow enable must be boolean')
        if not isinstance(firmware_data, (bytes, bytearray, memoryview)):
            raise ValueError('Virtual deferred receive underflow requires the external unlocked image')
        self._image = bytes(firmware_data)
        if len(self._image) != 0x400000 or hashlib.sha256(self._image).hexdigest() != UNLOCKED_IMAGE_SHA256:
            raise ValueError('Virtual deferred receive underflow unlocked image identity mismatch')
        if any(not callable(callback) for callback in (memory_read, registers, request_snapshot,
                initial_policy_snapshot, timing_snapshot, marker_snapshot)):
            raise ValueError('Virtual deferred receive underflow requires memory/register and real policy/timing callbacks')
        if device_clock is not None and not callable(device_clock):
            raise ValueError('Virtual deferred receive underflow clock must be callable or None')
        self.enabled, self._read, self._regs = enabled, memory_read, registers
        self._request, self._initial, self._timing = request_snapshot, initial_policy_snapshot, timing_snapshot
        self._marker, self._clock = marker_snapshot, device_clock
        self._next = 0
        self._first_sp = self._first_tick = self._last_tick = self._pending_digest = None

    @property
    def sequence_pending(self):
        return False

    def _ordinary(self, address, size):
        _guard(type(address) is int and type(size) is int and size > 0 and any(
            start <= address < address + size <= end for start, end in (
                (0, 0x100000), (0x08000000, 0x08400000), (0x40000000, 0x4000A000))),
            'guard source is outside bounded ordinary memory')
        data = self._read(address, size)
        _guard(isinstance(data, (bytes, bytearray, memoryview)) and len(data) == size,
               'ordinary-memory capture is incomplete')
        return bytes(data)

    def _u32(self, address):
        return int.from_bytes(self._ordinary(address, 4), 'little')

    def _code(self):
        for address, size in (*CODE_WINDOWS, (0x0826DBBE, 1), (0x0826DE30, 4), (0x0826EA28, 60)):
            offset = address - 0x08000000
            _guard(self._ordinary(address, size) == self._image[offset:offset + size],
                   'native deferred consumer, conversion, queue or table changed')
        for destination, source, size in COPIES:
            offset = source - 0x08000000
            _guard(self._ordinary(destination, size) == self._image[offset:offset + size],
                   'copied native dispatcher/filter code changed')
        _guard(self._ordinary(0x0826DBBE, 1) == b'\x01'
               and self._ordinary(0x0826DE30, 4) == struct.pack('<i', -6000),
               'only the characterized ordering and native normalization are admitted')

    def _policy_proof(self):
        initial = self._initial()
        _guard(isinstance(initial, dict) and initial.get('firmware_sha256') == UNLOCKED_IMAGE_SHA256
               and initial.get('enabled') is True and initial.get('sequence_pending') is False
               and type(initial.get('issued_test_words')) is int and initial['issued_test_words'] == 9
               and type(initial.get('delivered_test_triplets')) is int and initial['delivered_test_triplets'] == 3
               and type(initial.get('frame_sp')) is int and initial['frame_sp'] == 0x40005C1C,
               'the separately approved first nine-word input must already be complete')
        state = self._request()
        expected = dict(request_count=8, pending_request_count=8,
                        captured_batch_count=2, complete_mcu_output_batches=2)
        limit = state.get('native_request_limit') if isinstance(state, dict) else None
        job_capability = state.get('job_batches_enabled', False) if isinstance(state, dict) else None
        _guard(isinstance(state, dict) and state.get('firmware_sha256') == UNLOCKED_IMAGE_SHA256
               and state.get('enabled') is True
               and state.get('pending') is True and state.get('sequence_pending') is False
               and state.get('second_batch_enabled') is True and all(
                   type(state.get(key)) is int and state[key] == value for key, value in expected.items())
               and type(limit) is int and type(job_capability) is bool
               and ((limit == 8 and job_capability is False)
                    or (limit == 2740 and job_capability is True)),
               'all eight actual MCU requests must remain pending in their two captured batches')
        requests = state.get('requests')
        _guard(isinstance(requests, list) and len(requests) == 8, 'pending native request records are incomplete')
        for index, request in enumerate(requests):
            slot, batch = index % 4, index // 4 + 1
            fields = dict(sequence=index + 1, slot=slot, address=0x5000008A + 4 * slot,
                width=2, command=3, pc=0x080EE04E, queue_producer=4 * batch,
                queue_consumer=index + 1, queue_record_address=0xBB628 + 12 * slot)
            if batch == 2:
                fields.update(logical_serial=index + 1, batch=2, queue_ring_index=slot)
            _guard(isinstance(request, dict) and all(type(request.get(key)) is int and request[key] == value
                for key, value in fields.items()), 'native pending request order/batch provenance changed')
            record_hash = request.get('queue_record_sha256')
            _guard(type(record_hash) is str and len(record_hash) == 64
                   and all(character in '0123456789abcdef' for character in record_hash),
                   'pending request lost its original queue provenance')
        _guard(_digest(requests[:4]) == initial.get('pending_request_digest'),
               'deferred slot3 is not tied to the original four requests and approved input prefix')
        cold_job.initial_descriptor(initial, state)
        pending_digest = _digest(requests)
        _guard(self._pending_digest is None or pending_digest == self._pending_digest,
               'pending request history changed during the deferred triplet')
        marker = self._marker()
        marker_fields = dict(issued_test_inputs=2, consumed_observed_requests=2,
                             frame_sp=0x40005C44, address=0x50000232,
                             read_pc=0x0819741E, value=0x1234)
        _guard(isinstance(marker, dict) and marker.get('firmware_sha256') == UNLOCKED_IMAGE_SHA256
               and marker.get('enabled') is True and marker.get('sequence_pending') is False
               and marker.get('repeated_requests_enabled') is True
               and all(type(marker.get(key)) is int and marker[key] == value
                       for key, value in marker_fields.items()),
               'the separately guarded second frame-marker input is required; it is not DSP completion')
        return initial, pending_digest

    def _timing_proof(self, initial):
        timing = self._timing()
        cold = cold_job.initial_descriptor(initial, self._request())
        expected = dict(wrap=4999, register_bias=0, event_validation_position=4939,
                        event_enable1=0, instructions_per_qbit=32, epoch_instruction=0)
        _guard(isinstance(timing, dict) and all(type(timing.get(key)) is int and timing[key] == value
            for key, value in expected.items()), 'the observed TDMA clock/configuration is required')
        events = timing.get('timed_events')
        _guard(isinstance(events, dict) and type(events.get('enabled')) is int and events['enabled'] == 0x3007
               and type(events.get('validation_count')) is int
               and events['validation_count'] == (678 if cold is None else cold['validation_count']+1),
               'only the captured deferred callback validation epoch is admitted')
        request = events.get('dsp_interrupt_request')
        counts = request.get('event_counts') if isinstance(request, dict) else None
        _guard(isinstance(request, dict) and request.get('enabled') is True and request.get('asserted') is False
               and request.get('pulse_end_qbit') is None
               and type(request.get('programmed_position')) is int and request['programmed_position'] == 2
               and type(request.get('active_position')) is int and request['active_position'] == 2
               and isinstance(counts, dict) and set(counts) == {'asserted', 'withdrawn'}
               and all(type(counts.get(key)) is int and counts[key] == 3 for key in counts),
               'the third actual timing request/withdrawal is required, without a DSP-ready claim')
        counter, total, tick = timing.get('counter'), events.get('total_qbits'), timing.get('last_instruction')
        old_tick = initial.get('last_device_tick')
        _guard(type(counter) is int and 3382 <= counter < 4941 and type(total) is int
               and total // 5000 == (677 if cold is None else cold['tdma_frame']+1)
               and total % 5000 == counter and type(tick) is int
               and total == tick // 32 and type(old_tick) is int and 0 <= old_tick < tick
               and (self._last_tick is None or tick >= self._last_tick),
               'deferred test words crossed or regressed their captured frame/clock epoch')
        if self._clock is not None:
            now = self._clock()
            _guard(type(now) is int and now == tick, 'device clock and deferred TDMA epoch disagree')
        if cold is not None:
            cold_job.request_pair(timing, cold['tdma_frame']+1)
        return tick

    def _context(self, pc, sp):
        cold = cold_job.initial_descriptor(self._initial(), self._request())
        first_sp = sp if self._next == 0 else self._first_sp
        expected_sp = first_sp if self._next == 0 else first_sp - 0x14
        _guard(type(sp) is int and not sp & 3 and first_sp == 0x40005C38 and sp == expected_sp,
               'native deferred PUSH/SUB frame differs from the actual three-read context')
        values = {0: 0x50000100, 1: 0x60 if self._next == 0 else 0,
            2: 0x123 if self._next == 0 else 1, 3: (0x10, 0x16, 0x18)[self._next],
            4: 0xB9E28, 5: 0 if self._next == 2 else 1, 6: 0x08230D24, 7: 0x08230C28,
            8: 0xFF, 9: 0x1C54C, 10: 0x400054B0, 11: 0x21F24,
            12: 0x400017A5, 13: sp, 14: 0x400018D1, 15: pc}
        if cold is not None:
            values[2] = cold['fifo_producer'] if self._next == 0 else 1
            for register in (8, 9, 11): values.pop(register)
        _guard(all(type(self._regs(n)) is int and self._regs(n) == value for n, value in values.items()),
               'native deferred slot or captured per-read registers changed')
        for offset, value in ((0, 0xB9E28), (4, 1), (8, 0x08230D24), (0xC, 0x08230C28),
                              (0x10, 0x400018D1), (0x38, 0x400017B3), (0x50, 0x0819A267)):
            _guard(self._u32(first_sp + offset) == value, 'deferred caller frame/return changed')
        _guard(self._ordinary(0xBB61C, 4) == struct.pack('<2H', 3, 168)
               and self._ordinary(0xBB5F4, 8) == struct.pack('<4H', 4, 5, 6, 7)
               and self._ordinary(0xBB5FC, 4) == bytes(range(4))
               and self._ordinary(0xBB600, 8) == struct.pack('<4H', 168, 168, 168, 168)
               and self._ordinary(0xBB544, 12) == struct.pack('<HHII', 0, 2, 5000, 256)
               and self._ordinary(0xBB620, 8) == struct.pack('<2I', 12, 8),
               'saved first-batch channel/gain or newer native request epoch changed')
        _guard(self._u32(0xB9F3C) == 0x080EE571 and self._u32(0xB9F24) == 0x080EF275,
               'native conversion or result queue function changed')
        if cold is None:
            _guard(self._ordinary(0xB9E3C, 8) == struct.pack('<2I', 0x126, 0x123)
                   and self._ordinary(0xB9E54, 32) == struct.pack('<8I',
                       0x08183655, 3, 0x08183581, 6, 0x08197419, 0, 0, 0),
                   'the actual old deferred FIFO record and following new batch/delimiter changed')
        else:
            cold_job.deferred_callback_context(self, cold)
        _guard(self._ordinary(0x45864, 8) == struct.pack('<2I', 12, 3)
               and self._ordinary(0x4586C, 48) == struct.pack('<12I', *([0x444CC] * 12))
               and self._ordinary(0x444CC, 28) == struct.pack('<7I',
                   0x080E3845, 0x081A63A5, 0x080F8289, 0x224, 0xAB4, 12, 3),
               'native job/context progress changed before the deferred input')
        _guard(self._ordinary(0x458AC, 8) == struct.pack('<2I', 3, 3)
               and self._ordinary(0x458B4, 18) == struct.pack('<3H', 0, 0, 2) * 3
               and self._ordinary(0xBAA2C, 8) == struct.pack('<4h', -887, -887, -887, -608)
               and self._ordinary(0x1CD54, 16) == struct.pack('<8H', 6550, 6550, 6550, 0, 0, 0, 0, 0),
               'the actual first-three native queue/filter/aggregator effects are required')
        self._code()
        return first_sp

    def read_override(self, address, width, *, pc, sp, r2=None):
        if not self.enabled or pc not in {item[1] for item in READS} or address not in {item[0] for item in READS}:
            return None
        _guard(self._next < 3, 'the single first-batch deferred triplet was already supplied')
        target, read_pc, value = READS[self._next]
        _guard(type(address) is int and address == target and type(width) is int and width == 2
               and type(pc) is int and pc == read_pc, 'only three exact ordered deferred halfword reads are admitted')
        first_sp = self._context(pc, sp)
        initial, digest = self._policy_proof()
        tick = self._timing_proof(initial)
        self._first_sp, self._pending_digest = first_sp, digest
        if self._first_tick is None:
            self._first_tick = tick
        self._last_tick, self._next = tick, self._next + 1
        return value

    def write_override(self, address, width, value, *, pc, sp=None):
        return False

    def snapshot(self):
        return dict(enabled=self.enabled, firmware_sha256=UNLOCKED_IMAGE_SHA256,
            policy='EMULATOR POLICY: explicit virtual first-batch deferred underflow triplet',
            selection='default off; new separate approval required before live selection',
            classification='deliberate raw0/0/0 test words, not physical samples, no-signal values or recovered DSP output',
            issued_test_words=self._next, values=[dict(address=a, pc=pc, value=v) for a, pc, v in READS],
            first_read_sp=self._first_sp, companion_sp=None if self._first_sp is None else self._first_sp - 0x14,
            first_device_tick=self._first_tick, last_device_tick=self._last_tick,
            pending_request_digest=self._pending_digest, source_request_sequence=4, source_batch=1, source_slot=3,
            sequence_pending=False, dsp_completion_readiness_irqs='not supplied; all eight requests remain pending',
            native_effect='unchanged callback computes category2 and updates the saved channel3 filter/result queue',
            strict_future_boundary='new immediate batch and every future deferred invocation remain unsupported')
