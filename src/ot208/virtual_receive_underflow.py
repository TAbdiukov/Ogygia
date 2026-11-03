"""Default-off explicit receive underflow test words for one native pass.

All three raw words are deliberately virtual zero. They are not physical
samples, recovered DSP output, a no-signal value, or an acknowledgement.
"""
import hashlib
import json
import struct

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256
from . import receive_cold_job_context as cold_job


READ_PCS = (0x081835CE, 0x081835E6, 0x081835EA)
READ_OFFSETS = (0x10, 0x16, 0x18)
READS = tuple((0x500000A0 + 32 * slot + offset, pc, 0)
              for slot in range(3) for offset, pc in zip(READ_OFFSETS, READ_PCS))
DEFERRED_WORDS = (0x50000110, 0x50000116, 0x50000118)
CODE_WINDOWS = ((0x08183580, 0xB8), (0x080EE368, 0xBC),
                (0x080EE570, 0x88), (0x080EF274, 0x50))
COPIES = ((0x400017A4, 0x0827DD34, 0x38), (0x40001868, 0x0827DDF8, 0xA4),
          (0x4000230C, 0x0827E89C, 0x90))


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 virtual receive underflow input: ' + detail)


class VirtualReceiveUnderflowInputs:
    def __init__(self, firmware_data, *, memory_read, registers, request_snapshot,
                 timing_snapshot, device_clock=None, enabled=False):
        if type(enabled) is not bool:
            raise ValueError('Virtual receive underflow enable must be boolean')
        if not isinstance(firmware_data, (bytes, bytearray, memoryview)):
            raise ValueError('Virtual receive underflow requires the external unlocked image')
        self._image = bytes(firmware_data)
        if len(self._image) != 0x400000 or hashlib.sha256(self._image).hexdigest() != UNLOCKED_IMAGE_SHA256:
            raise ValueError('Virtual receive underflow unlocked image identity mismatch')
        if any(not callable(fn) for fn in (memory_read, registers, request_snapshot, timing_snapshot)):
            raise ValueError('Virtual receive underflow requires ordinary memory/register and request/timing callbacks')
        if device_clock is not None and not callable(device_clock):
            raise ValueError('Virtual receive underflow device clock must be callable or None')
        self.enabled, self._read, self._regs = enabled, memory_read, registers
        self._request, self._timing, self._clock = request_snapshot, timing_snapshot, device_clock
        self._next = 0
        self._verified_prior_records = 0
        self._sp = self._first_tick = self._last_tick = self._request_digest = None
        self._cold_context = None

    @property
    def sequence_pending(self):
        return False  # Explicit known test inputs; never an opaque CPU value.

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
        for address, size in CODE_WINDOWS:
            offset = address - 0x08000000
            _guard(self._ordinary(address, size) == self._image[offset:offset + size],
                   'native consumer, conversion or queue code changed')
        for address, source, size in COPIES:
            offset = source - 0x08000000
            _guard(self._ordinary(address, size) == self._image[offset:offset + size],
                   'copied native dispatcher or conversion helper changed')
        for address, size in ((0x0826DBBE, 1), (0x0826DE30, 4), (0x0826EA28, 60)):
            offset = address - 0x08000000
            _guard(self._ordinary(address, size) == self._image[offset:offset + size],
                   'native byte-order, normalization or limit table changed')
        _guard(self._ordinary(0x0826DBBE, 1) == b'\x01'
               and struct.unpack('<i', self._ordinary(0x0826DE30, 4))[0] == -6000,
               'only the observed native result ordering and normalization are supported')

    def _requests(self):
        state = self._request()
        _guard(isinstance(state, dict) and state.get('firmware_sha256') == UNLOCKED_IMAGE_SHA256
               and type(state.get('request_count')) is int and state['request_count'] == 4
               and type(state.get('pending_request_count')) is int and state['pending_request_count'] == 4
               and state.get('pending') is True and state.get('sequence_pending') is False,
               'all four actual native command3 requests must remain pending')
        requests = state.get('requests')
        _guard(isinstance(requests, list) and len(requests) == 4, 'native request records are incomplete')
        for slot, request in enumerate(requests):
            expected = dict(sequence=slot + 1, slot=slot, address=0x5000008A + 4 * slot,
                width=2, command=3, pc=0x080EE04E, queue_producer=4, queue_consumer=slot + 1)
            _guard(isinstance(request, dict) and all(type(request.get(k)) is int and request[k] == value
                   for k, value in expected.items()), 'native request slot, command or queue provenance changed')
            record_hash = request.get('queue_record_sha256')
            _guard(type(record_hash) is str and len(record_hash) == 64
                   and all(character in '0123456789abcdef' for character in record_hash),
                   'the pending request lacks its already validated MCU queue provenance')
        # The MCU has queued four more records by this consumer. The pending
        # owner's earlier record hashes are history, not the now-reused ring.
        _guard(self._ordinary(0xBB620, 8) == struct.pack('<2I', 8, 4),
               'another MCU request queue epoch is unsupported')
        digest = hashlib.sha256(json.dumps(requests, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
        _guard(self._request_digest is None or digest == self._request_digest,
               'pending request history changed during the test pass')
        return digest

    def _timing_proof(self, cold=None):
        timing = self._timing()
        _guard(isinstance(timing, dict) and all(type(timing.get(k)) is int and timing[k] == value
            for k, value in dict(wrap=4999, register_bias=0, event_validation_position=4939,
                event_enable1=0, instructions_per_qbit=32, epoch_instruction=0).items()),
            'the captured instruction-clock TDMA configuration is required')
        events = timing.get('timed_events')
        _guard(isinstance(events, dict) and type(events.get('enabled')) is int and events['enabled'] == 0x3007
               and type(events.get('validation_count')) is int
               and (cold is not None or events['validation_count'] == 677),
               'only the observed native TDMA validation epoch is supported')
        request = events.get('dsp_interrupt_request')
        _guard(isinstance(request, dict) and request.get('enabled') is True
               and request.get('asserted') is False and request.get('pulse_end_qbit') is None
               and type(request.get('programmed_position')) is int and request['programmed_position'] == 2
               and type(request.get('active_position')) is int and request['active_position'] == 2
               and request.get('event_counts') == dict(asserted=2, withdrawn=2),
               'actual native timing request/withdrawal evidence is required; not a DSP acknowledgement')
        counter, total, tick = timing.get('counter'), events.get('total_qbits'), timing.get('last_instruction')
        _guard(type(counter) is int and 3382 <= counter < 4941 and type(total) is int
               and (cold is not None or total // 5000 == 676) and total % 5000 == counter and type(tick) is int and tick >= 0
               and total == tick // 32,
               'test words cannot cross the observed callback frame or validation boundary')
        if self._clock is not None:
            now = self._clock()
            _guard(type(now) is int and now == tick, 'device clock and TDMA snapshot disagree')
        _guard(self._last_tick is None or tick >= self._last_tick, 'device timing regressed during the test pass')
        if cold is not None:
            return cold_job.timing_context(self, timing, cold)
        return tick

    def _context(self, slot, stage, pc, sp, *, cold=None):
        _guard(type(sp) is int and not sp & 3 and 0x40000000 <= sp and sp + 0x70 <= 0x4000A000
               and (self._sp is None or sp == self._sp), 'native immediate-consumer frame changed')
        expected = {0: 0x500000A0 + 32 * slot, 1: 0xBB544, 2: 0x500000A0 if stage == 0 else 0,
            3: READ_OFFSETS[stage], 4: slot, 5: 3, 6: 0xBB544 if slot == 0 and stage < 2 else 0,
            7: 0x08230C28 if slot == 0 else 0x080EE571, 8: 1, 9: 0, 10: 0x400054B0,
            11: 0x2948C, 12: (0x400017A5 if slot == 0 else 0 if slot == 1 else 2),
            13: sp, 14: 0x081835AD if slot == 0 else 0x080EF2B7, 15: pc}
        if cold is not None:
            # Unchanged native receive/conversion code never reads these
            # inherited high registers. Bind their actual values to the live
            # interrupted task/FIFO frame instead of the old capture literals.
            for register in (8, 9, 11): expected.pop(register)
        _guard(all(type(self._regs(n)) is int and self._regs(n) == value for n, value in expected.items()),
               'native slot, stage or captured callback registers changed')
        for offset, value in ((0x14, 0xB9F28), (0x18, 0xB9EE8), (0x1C, 0xB9E28), (0x20, 1),
            (0x24, 0x08230D24), (0x28, 0x08230C28), (0x2C, 0x400018D1), (0x54, 0x400017B3), (0x6C, 0x0819A267)):
            _guard(self._u32(sp + offset) == value, 'native caller frame or callback pointer changed')
        _guard(self._ordinary(0xBB5F2, 1) == b'\x04'
               and self._ordinary(0xBB5FC, 4) == bytes(range(4))
               and self._ordinary(0xBB5F4, 8) == struct.pack('<4H', 0, 1, 2, 3)
               and self._ordinary(0xBB600, 8) == struct.pack('<4H', 168, 168, 168, 168)
               and self._ordinary(0xBB61C, 4) == struct.pack('<2H', 3, 168),
               'native batch count, slots, channels, gain or deferred record changed')
        _guard(self._ordinary(0xBB544, 12) == struct.pack('<HHII', 0, 2, 5000, 256),
               'native frame flags/wrap configuration changed')
        _guard(self._u32(0xB9F3C) == 0x080EE571 and self._u32(0xB9F24) == 0x080EF275,
               'native conversion or six-byte queue function pointer changed')
        _guard(self._ordinary(0x45864, 8) == struct.pack('<2I', 8, 0)
               and self._ordinary(0x4586C, 32) == struct.pack('<8I', *([0x444CC] * 8))
               and self._ordinary(0x444CC, 28) == struct.pack('<7I',
                    0x080E3845, 0x081A63A5, 0x080F8289, 0x224, 0xAB4, 8, 0),
               'the actual native result-context job and callback batch changed')
        if cold is None:
            _guard(self._u32(0xB9E3C) == 0x123 and self._u32(0xB9E40) == 0x120
                   and self._ordinary(0xB9EBC, 8) == struct.pack('<2I', 0x08183581, 6)
                   and self._ordinary(0xB9E54, 8) == struct.pack('<2I', 0x08183655, 3),
                   'actual argument6 callback and separate deferred-slot3 scheduling are required')
        else:
            cold = cold_job.callback_context(self, sp, cold)
        _guard(self._u32(0x458AC) == slot and self._u32(0x458B0) == 0,
               'preceding native six-byte queue records are not the prepared underflow test results')
        if slot:
            _guard(self._ordinary(0x458B4, 6 * slot) == struct.pack('<3H', 0, 0, 2) * slot,
                   'preceding native six-byte queue payloads changed')
        expected_filters = tuple(-887 if index < slot else -608 for index in range(4))
        _guard(self._ordinary(0xBAA2C, 8) == struct.pack('<4h', *expected_filters),
               'native filter effects do not match the prepared underflow test prefix')
        self._code()
        return cold

    def read_override(self, address, width, *, pc, sp, r2=None):
        if not self.enabled or pc not in READ_PCS or address not in {item[0] for item in READS}:
            return None
        _guard(self._next < len(READS), 'the single three-entry test pass was already supplied')
        expected_address, expected_pc, value = READS[self._next]
        _guard(type(address) is int and address == expected_address and type(width) is int and width == 2
               and type(pc) is int and pc == expected_pc, 'only the exact nine ordered native halfword reads are supported')
        slot, stage = divmod(self._next, 3)
        request_source = self._request()
        cold = cold_job.request_source(request_source)
        if cold is None:
            # This separate registered-task proof supplies no BPI setup ledger,
            # word, request credit or timing event. It only binds native callers.
            cold = cold_job.registered.request_source(request_source,
                task_address=self._u32(0x40006594))
        _guard(self._cold_context is None or cold is not None, 'a sealed cold descriptor lost its original native request source')
        _guard(cold is None or self._next == 0 or self._cold_context is not None,
            'missing cold first-input history cannot be reconstructed after an issued word')
        cold = self._context(slot, stage, pc, sp, cold=cold)
        digest = self._requests()
        if cold is None:
            tick = self._timing_proof()
        else:
            cold, tick = self._timing_proof(cold)
            _guard(cold['request_digest'] == digest, 'cold descriptor detached from the four actual pending commands')
        self._request_digest, self._sp = digest, sp
        if self._first_tick is None:
            self._first_tick = tick
        self._last_tick = tick
        self._verified_prior_records = slot
        if cold is not None:
            self._cold_context = cold
        self._next += 1
        return value

    def write_override(self, address, width, value, *, pc, sp=None):
        return False

    def snapshot(self):
        result = dict(enabled=self.enabled, firmware_sha256=UNLOCKED_IMAGE_SHA256,
            policy='EMULATOR POLICY: explicit virtual receive underflow test triplets',
            selection='default off; finite pass separately approved and explicitly selected by the unlocked profile',
            classification='deliberate raw0/0/0 test inputs, not physical measurements, no-signal values or recovered outputs',
            issued_test_words=self._next, delivered_test_triplets=self._next // 3,
            verified_prior_native_records=self._verified_prior_records,
            values=[dict(address=address, pc=pc, value=value) for address, pc, value in READS],
            frame_sp=self._sp, first_device_tick=self._first_tick, last_device_tick=self._last_tick,
            pending_request_digest=self._request_digest, sequence_pending=False,
            deferred_slot3=dict(addresses=list(DEFERRED_WORDS), policy='unsupported; no override'),
            native_effect='normalization -750, return category2, queue/filter changes executed only by unchanged firmware',
            dsp_completion_readiness_irqs='not supplied; four command3 requests remain pending',
            physical_radio_state_and_companion_field_meanings='UNKNOWN')
        if self._cold_context is not None:
            result['native_cold_receive_context'] = cold_job.snapshot(self._cold_context)
        return result
