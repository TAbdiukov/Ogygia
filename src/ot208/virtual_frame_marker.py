"""Opt-in explicit virtual input for an exact native frame-marker check.

The user approved this input for unlocked bring-up. It is not a recovered
DSP completion or algorithm; the MCU-authored word stays1. Strict is default.
"""
import hashlib

from phoneemu.errors import Trap
from .provisioning import UNLOCKED_SHA256
from .opaque_frame_marker import (CALLEE as PRODUCER, CALLEE_SOURCE as PRODUCER_SOURCE,
    CALLEE_SIZE as PRODUCER_SIZE, CALLER as FRAME_CALLER, CALLER_SOURCE as FRAME_CALLER_SOURCE,
    CALLER_SIZE as FRAME_CALLER_SIZE)
from .opaque_bfe_backup import CALLER, CALLER_SOURCE, CALLER_SIZE, SAVED_RETURN, OUTER_RETURN


ADDRESS, READ_PC, CONSUMER, CONSUMER_SIZE = 0x50000232, 0x0819741E, 0x08197418, 0x98
VIRTUAL_VALUE = 0x1234
REQUEST_PC = 0x400032B0


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 virtual frame marker: ' + detail)


class VirtualFrameMarkerInput:
    def __init__(self, firmware_data, *, memory_read, registers, marker_snapshot,
                 sherif_snapshot, known_words, word_known_mask, failure_snapshot,
                 backup_snapshot, enabled=False):
        if type(enabled) is not bool:
            raise ValueError('Virtual frame-marker enable must be boolean')
        if not isinstance(firmware_data, (bytes, bytearray, memoryview)):
            raise ValueError('Virtual frame marker requires the external unlocked image')
        self._image = bytes(firmware_data)
        if len(self._image) != 0x400000 or hashlib.sha256(self._image).hexdigest() != UNLOCKED_SHA256:
            raise ValueError('Virtual frame-marker unlocked image identity mismatch')
        callbacks = (memory_read, registers, marker_snapshot, sherif_snapshot, known_words,
                     word_known_mask, failure_snapshot, backup_snapshot)
        if any(not callable(fn) for fn in callbacks):
            raise ValueError('Virtual frame marker requires ordinary memory and explicit native provenance callbacks')
        self.enabled, self._read, self._regs = enabled, memory_read, registers
        self._marker, self._sherif = marker_snapshot, sherif_snapshot
        self._words, self._mask = known_words, word_known_mask
        self._failure, self._backup = failure_snapshot, backup_snapshot
        self._issued = False
        self._sp = None
        self.configure_repeated_requests()

    def configure_repeated_requests(self, enabled=False):
        """Keep first-use strict unless explicitly enabled; never replay a store.

        A held object's current accepted-write counter can establish a barrier,
        never a new request. Passive observation can run before this option is
        enabled, so future real CPU stores are not lost while paused.
        """
        if type(enabled) is not bool:
            raise ValueError('Repeated virtual frame requests require an explicit boolean')
        self._issued_count = max(getattr(self, '_issued_count', 0), int(self._issued))
        self._request_count = getattr(self, '_request_count', 0)
        self._consumed_requests = getattr(self, '_consumed_requests', 0)
        self._superseded_requests = getattr(self, '_superseded_requests', 0)
        self._request = getattr(self, '_request', None)
        self._request_valid = getattr(self, '_request_valid', False)
        self._last_owner_write_count = getattr(self, '_last_owner_write_count', None)
        self._request_barrier = getattr(self, '_request_barrier', None)
        self._last_sp = getattr(self, '_last_sp', None)
        if self._last_sp is None:
            self._last_sp = self._sp
        if self.enabled and self._issued and self._request_barrier is None:
            self._request_barrier = self._owner_writes(self._sherif())
        self._allow_repeated = enabled

    @staticmethod
    def _owner_writes(state):
        counts = state.get('counts') if isinstance(state, dict) else None
        count = counts.get('writes') if isinstance(counts, dict) else None
        _guard(type(count) is int and count >= 0,
               'accepted authoritative SHERIF write count is unavailable')
        return count

    @property
    def sequence_pending(self):
        return False  # This would be an explicit virtual known input, never an opaque scalar.

    @staticmethod
    def _matches(state, expected):
        return isinstance(state, dict) and all(type(state.get(k)) is type(v) and state[k] == v
                                               for k, v in expected.items())

    def _ordinary(self, address, size):
        _guard(any(start <= address < address + size <= end for start, end in (
            (0, 0x100000), (0x08000000, 0x08400000), (0x40000000, 0x4000A000))),
               'guard source is outside bounded ordinary memory')
        data = self._read(address, size)
        _guard(isinstance(data, (bytes, bytearray, memoryview)) and len(data) == size,
               'ordinary-memory capture is incomplete')
        return bytes(data)

    def _unchanged(self, address, size):
        offset = address - 0x08000000
        _guard(self._ordinary(address, size) == self._image[offset:offset + size],
               'native producer/consumer or required literal changed')

    def _copied(self, address, source, size):
        self._unchanged(source, size)
        offset = source - 0x08000000
        _guard(self._ordinary(address, size) == self._image[offset:offset + size],
               'copied native producer/caller changed')

    def _provenance(self, sp):
        _guard(self._matches(self._marker(), dict(enabled=True, issued=True, sequence_pending=False,
            discarded_register_and_flags_verified=True, board_store_validated=True, global_store_observed=True)),
            'the actual native400032B0 full1 store and discarded first debug read are required')
        owner = self._sherif()
        _guard(self._matches(owner, dict(enabled=True, active=True, firmware_sha256=UNLOCKED_SHA256)),
            'active authoritative known-MCU SHERIF is required')
        words, mask = self._words(), self._mask(ADDRESS)
        _guard(isinstance(words, dict) and type(words.get(ADDRESS)) is int and words[ADDRESS] == 1
               and type(mask) is int and mask == 0xFFFF,
               'the authoritative actual MCU marker must still be fully known1')
        fault = self._failure()
        _guard(self._matches(fault, dict(enabled=True, firmware_sha256=UNLOCKED_SHA256,
            issued_test_words=3, frame_sp=sp - 0x40, sequence_pending=False)),
            'completed separate virtual-failure inputs in the matching callback frame are required')
        expected_values = ((0x500000B0, 0x080EB408, 0x7FFF),
                           (0x500000B6, 0x080EB410, 0), (0x500000B8, 0x080EB414, 0))
        rows = fault.get('values')
        _guard(isinstance(rows, list) and len(rows) == 3 and all(
            isinstance(row, dict) and all(type(row.get(k)) is int and row[k] == value
                for k, value in zip(('address', 'pc', 'value'), expected))
            for row, expected in zip(rows, expected_values)),
            'virtual calibration-failure provenance differs from the exact separate input sequence')
        backup = self._backup()
        _guard(self._matches(backup, dict(enabled=True, issued=True, sequence_pending=False,
            discarded_register_and_flags_verified=True, initial_stores_observed=2,
            unknown_byte_mask=2, unknown_bit_mask=0xE000, known_overwrite_bytes=0)),
            'the completed native backup must retain its unknown CALRCOUT RAM lanes')
        _guard(self._matches(backup.get('failure_restore'), dict(enabled=True, issued=True,
            sequence_pending=False, discarded_register_verified=True, board_echo_validated=True,
            global_echo_observed=True, persistent_unknown_lanes_preserved=True, read_pc=0x080EB4AE)),
            'the separate bounded native failure RO restore must have completed')
        return owner

    def observe_native_request(self, address, width, value, *, pc, sp=None):
        """Observe after the authoritative owner accepts this actual CPU store.

        This method never writes shared memory or derives an event from value1.
        A repeated input requires a distinct accepted native store counter.
        """
        if not self.enabled or address != ADDRESS:
            return False
        # Any later observed marker store must establish its own proof. A
        # rejected observation cannot leave an older token usable on resume.
        self._request_valid = False
        _guard(type(address) is int and type(width) is int and width == 2
               and type(value) is int and value == 1 and type(pc) is int and pc == REQUEST_PC,
               'new request is not the exact native full1 halfword store')
        _guard(type(sp) is int and not sp & 3 and 0x40000000 <= sp
               and sp + 0x30 <= 0x4000A000,
               'native request producer frame is outside bounded SRAM')
        expected = {0: 1, 1: VIRTUAL_VALUE, 4: 0xBB468, 5: 0xBB4B8,
                    6: 0x50000220, 13: sp, 15: REQUEST_PC}
        _guard(all(type(self._regs(n)) is int and self._regs(n) == expected_value
                   for n, expected_value in expected.items()),
               'native request producer source registers changed')
        for destination, source, size in ((PRODUCER, PRODUCER_SOURCE, PRODUCER_SIZE),
                (FRAME_CALLER, FRAME_CALLER_SOURCE, FRAME_CALLER_SIZE)):
            self._copied(destination, source, size)
        _guard(int.from_bytes(self._ordinary(sp + 0x14, 4), 'little') == 0x400017FB
               and int.from_bytes(self._ordinary(sp + 0x2C, 4), 'little') == 0x0819A267,
               'new request belongs to an unsupported producer/caller frame')
        owner = self._sherif()
        _guard(self._matches(owner, dict(enabled=True, active=True, firmware_sha256=UNLOCKED_SHA256)),
               'new request requires active authoritative known-MCU SHERIF')
        count = self._owner_writes(owner)
        recent = owner.get('recent')
        _guard(isinstance(recent, list) and len(recent) > 0
               and self._matches(recent[-1], dict(operation='write', address=ADDRESS,
                                                 width=2, pc=REQUEST_PC)),
               'new request was not the latest accepted authoritative native write')
        words, mask = self._words(), self._mask(ADDRESS)
        _guard(isinstance(words, dict) and type(words.get(ADDRESS)) is int and words[ADDRESS] == 1
               and type(mask) is int and mask == 0xFFFF,
               'new request must retain the actual fully known MCU1')
        barriers = [barrier for barrier in (self._last_owner_write_count, self._request_barrier)
                    if barrier is not None]
        _guard(not self._issued or self._request_barrier is not None,
               'held first-use proof requires an accepted-write barrier before observing new requests')
        _guard(count > 0 and all(count > barrier for barrier in barriers),
               'duplicate or replayed accepted-write counter cannot establish a new request')
        if self._request is not None and not self._request['consumed']:
            self._superseded_requests += 1
        self._request_count += 1
        self._request = dict(serial=self._request_count, owner_write_count=count,
                             producer_sp=sp, consumed=False)
        self._last_owner_write_count = count
        self._request_valid = True
        return True

    def read_override(self, address, width, *, pc, sp, r2=None):
        if not self.enabled or address != ADDRESS or pc != READ_PC:
            return None  # All other sites continue to see the unchanged strict data owner.
        _guard(type(address) is int and type(pc) is int and type(width) is int and width == 2
               and (not self._issued or self._allow_repeated),
               'only one exact native halfword test input is available without explicit verified-request reuse')
        if self._issued:
            _guard(self._request_valid and self._request is not None and not self._request['consumed']
                   and self._request_barrier is not None
                   and self._request['owner_write_count'] > self._request_barrier,
                   'repeated input requires a new actual observed native request')
        _guard(type(sp) is int and not sp & 3 and 0x40000040 <= sp and sp + 0x30 <= 0x4000A000,
               'native frame-marker consumer frame is outside bounded SRAM')
        expected = {0: 0x50000220, 1: CONSUMER | 1, 3: 0x12, 4: 0xB9E28, 5: 1,
                    6: 0x08230D24, 7: 0x08230C28, 13: sp, 14: SAVED_RETURN}
        _guard(all(type(self._regs(n)) is int and self._regs(n) == value for n, value in expected.items()),
               'native essential consumer source/callback registers changed')
        owner = self._provenance(sp)
        owner_count = self._owner_writes(owner) if 'counts' in owner else None
        if self._issued:
            _guard(owner_count is not None and owner_count >= self._request['owner_write_count']
                   and owner_count >= self._request_barrier,
                   'accepted-write history regressed after the observed native request')
        self._unchanged(CONSUMER, CONSUMER_SIZE)
        for destination, source, size in ((PRODUCER, PRODUCER_SOURCE, PRODUCER_SIZE),
                (FRAME_CALLER, FRAME_CALLER_SOURCE, FRAME_CALLER_SIZE), (CALLER, CALLER_SOURCE, CALLER_SIZE)):
            self._copied(destination, source, size)
        _guard(int.from_bytes(self._ordinary(sp + 4, 4), 'little') == SAVED_RETURN
               and int.from_bytes(self._ordinary(sp + 0x2C, 4), 'little') == OUTER_RETURN,
               'native consumer belongs to an unsupported dispatcher/caller frame')
        _guard(self._ordinary(0x459EC, 2) == b'\x0C\0'
               and self._ordinary(0x459C8, 2) == b'\xFF\x7F'
               and self._ordinary(0x459B8, 2) == b'\0\0'
               and self._ordinary(0x459BE, 2) == b'\0\0'
               and self._ordinary(0xB9E36, 2) == b'\0\0' and self._ordinary(0x5FA0, 2) == b'\0\0',
               'native state12, virtual-failure shadows, disabled trace or clear override guard changed')
        if not self._issued:
            self._sp = sp  # Preserve the initial consumer proof.
        self._issued, self._last_sp = True, sp
        self._issued_count += 1
        # Older first-use fixtures need no counter to retain their contract.
        # A later reuse configuration must establish the counter barrier.
        if owner_count is not None:
            self._request_barrier = owner_count
        if self._request_valid and self._request is not None and not self._request['consumed']:
            self._request['consumed'] = True
            self._consumed_requests += 1
        return VIRTUAL_VALUE  # Deliberate test input; no recovered DSP producer or algorithm is claimed.

    def write_override(self, address, width, value, *, pc, sp=None):
        return False  # Never replace the authoritative MCU word or intercept another request.

    def snapshot(self):
        return dict(policy='EMULATOR POLICY: explicit virtual frame-marker input', enabled=self.enabled,
                    selection='explicit frame_control_policy=virtual-input; default strict',
                    classification='deliberate virtual test input; not recovered DSP completion or algorithm',
                    firmware_sha256=UNLOCKED_SHA256, issued_test_inputs=self._issued_count,
                    address=ADDRESS, read_pc=READ_PC, value=VIRTUAL_VALUE, frame_sp=self._sp,
                    sequence_pending=False, authoritative_mcu_word='unchanged fully known1',
                    physical_dsp_producer='UNKNOWN',
                    repeated_requests_enabled=self._allow_repeated,
                    observed_native_requests=self._request_count,
                    consumed_observed_requests=self._consumed_requests,
                    superseded_unconsumed_requests=self._superseded_requests,
                    last_consumer_frame_sp=self._last_sp,
                    accepted_write_barrier=self._request_barrier,
                    pending_request=(dict(self._request) if self._request is not None else None),
                    pending_request_eligible=self._request_valid and self._request is not None
                                             and not self._request['consumed'],
                    physical_completion_irqs_and_algorithms='not implemented; explicit virtual accepted-value input only',
                    expected_native_branch='compare1234 returns without the independent marker assertion')
