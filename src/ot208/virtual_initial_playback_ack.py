"""One explicitly selected virtual initial playback-control test input.

The MCU-authored control word stays1. No DSP engine, samples, interrupt,
physical timing or recovered playback response is implemented by this class.
The user approved this single deliberately virtual value2 after verified
request/wait provenance. Intrinsic defaults remain disabled.
"""
import copy
import hashlib
import json
import struct

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256


ADDRESS, REQUEST_PC, READ_PC = 0x5800041C, 0x08188108, 0x08188112
PRECONDITION_PC = 0x081880E6
FRAME_SP, MED_TCB, KERNEL_CLOCK = 0x27FA4, 0x280AC, 0x40005ED8
CAPTURED_POLL_ITERATION = 1
CODE_WINDOWS = ((0x08187EFC, 0x27C), (0x0816CC50, 0x24),
                (0x081D4458, 0xC), (0x081AB5C0, 0x24), (0x08101B04, 0x28))
SAVED_RETURNS = ((0xC, 0x0816CC6D), (0x18, 0x0813D2F9),
                 (0x1C, 0x0813D36D), (0x34, 0x080E8FD5), (0x54, 0x081B6389))


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 virtual initial playback acknowledgment: ' + detail)


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


class VirtualInitialPlaybackAck:
    def __init__(self, firmware_data, *, memory_read, registers, authored_word,
                 sherif_snapshot, afe_start_snapshot, vbi_snapshot, device_clock, enabled=False):
        if type(enabled) is not bool:
            raise ValueError('Virtual playback acknowledgment enable must be boolean')
        if not isinstance(firmware_data, (bytes, bytearray, memoryview)):
            raise ValueError('Virtual playback acknowledgment requires the external unlocked image')
        self._image = bytes(firmware_data)
        if len(self._image) != 0x400000 or hashlib.sha256(self._image).hexdigest() != UNLOCKED_IMAGE_SHA256:
            raise ValueError('Virtual playback acknowledgment unlocked image identity mismatch')
        callbacks = (memory_read, registers, authored_word, sherif_snapshot,
                     afe_start_snapshot, vbi_snapshot, device_clock)
        if any(not callable(callback) for callback in callbacks):
            raise ValueError('Virtual playback acknowledgment requires native provenance callbacks')
        self.enabled, self._read, self._regs = enabled, memory_read, registers
        self._word, self._sherif, self._afe, self._vbi = authored_word, sherif_snapshot, afe_start_snapshot, vbi_snapshot
        self._clock = device_clock
        self._request = self._issued = None
        self._invalidated_write = None
        self._last_total_writes = None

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
               'ordinary-memory provenance is incomplete')
        return bytes(data)

    def _u32(self, address):
        return struct.unpack('<I', self._ordinary(address, 4))[0]

    def _clock_state(self):
        tick = self._clock()
        _guard(type(tick) is int and tick >= 0, 'device tick is unavailable or invalid')
        return tick, self._u32(KERNEL_CLOCK)

    def _context(self, pc, sp, *, poll, initial_pending_poll=False):
        iteration = (0 if initial_pending_poll else CAPTURED_POLL_ITERATION) if poll else 0
        if poll:
            _guard(type(iteration) is int and (iteration == 0 if initial_pending_poll else 1 <= iteration < 20),
                   'the real native subsequent poll context has not been characterized')
        expected = {0: 0x58000400 if poll else 1, 4: 0x2BD if poll else 0x58000400,
                    5: iteration, 6: 0x08247F90, 7: 0, 11: MED_TCB - 8,
                    13: FRAME_SP, 15: READ_PC if poll else REQUEST_PC}
        if poll and not initial_pending_poll:
            expected.update({1: 0x40006594, 2: 0x20, 3: 2, 8: 0, 9: 0,
                             10: 0x274B0, 12: 0x081AB889, 14: 0x08101B23})
        _guard(type(pc) is int and pc == expected[15] and type(sp) is int and sp == FRAME_SP
               and all(type(self._regs(register)) is int and self._regs(register) == value
                       for register, value in expected.items()),
               'native MED request/poll operands, iteration, frame or caller changed')
        _guard(self._u32(0x40006594) == MED_TCB
               and self._ordinary(MED_TCB + 0xC, 8) == struct.pack('<I', 0x5441534B) + b'MED\0'
               and self._u32(MED_TCB + 0x24) == 0x274B0
               and self._u32(MED_TCB + 0x30) == 0xBF8,
               'the current ordinary native task is not the captured MED owner')
        if poll and not initial_pending_poll:
            _guard(self._ordinary(MED_TCB + 0x18, 1) == b'\0'
                   and self._u32(MED_TCB + 0x74) == 0
                   and self._u32(MED_TCB + 0x7C) == 0
                   and self._u32(MED_TCB + 0x80) == MED_TCB,
                   'the actual MED wait timer is not expired and the task runnable at its subsequent poll')
        _guard(all(self._u32(FRAME_SP + offset) == value for offset, value in SAVED_RETURNS),
               'native MED parent/dispatcher return chain changed')
        _guard(self._ordinary(0x45BAC, 24) == struct.pack('<6I', 0x10, 0, 1, 1, 0x08184AF9, 0x20040),
               'the first initial audio queue entry is not consumed with its native software state')
        for address, size in CODE_WINDOWS:
            offset = address - 0x08000000
            _guard(self._ordinary(address, size) == self._image[offset:offset + size],
                   'live native request/wait/sleep/caller code changed')
        return hashlib.sha256(self._ordinary(FRAME_SP, 0x60)).hexdigest()

    def _predecessors(self):
        afe, vbi = self._afe(), self._vbi()
        for state, fields, name in ((afe, dict(mcu_start_requests=1, pending_engine_request=True,
                mcu_configuration_reads=1, mcu_configuration_reasserts=1, shared_operation_bus_word=1), 'AFE'),
                (vbi, dict(mcu_notification_requests=1, pending_notification=True), 'VBI')):
            _guard(isinstance(state, dict) and state.get('enabled') is True
                   and state.get('firmware_sha256') == UNLOCKED_IMAGE_SHA256
                   and state.get('sequence_pending') is False
                   and all(type(state.get(key)) is type(value) and state[key] == value
                           for key, value in fields.items()),
                   'the actual pending ' + name + ' output predecessor is incomplete or changed')
        for key, record in (
                ('captured_start', dict(address=0x80400020, width=2, value=1, pc=0x081845A2)),
                ('captured_configuration_read', dict(address=0x80400024, width=2, value=0x900, pc=0x081845A4)),
                ('captured_configuration_reassert', dict(address=0x80400024, width=2, value=0x900, pc=0x081845B0))):
            candidate = afe.get(key)
            _guard(isinstance(candidate, dict) and candidate == record
                   and all(type(candidate.get(field)) is int for field in record),
                   'the initial AFE output/read/reassert history is not exact')
        notification = vbi.get('captured_request')
        _guard(isinstance(notification, dict) and all(type(notification.get(key)) is int
               and notification[key] == value for key, value in
               dict(address=0x80320004, width=2, value=0x838, pc=0x08184B86).items()),
               'the captured native VBI notification is not the first0838 output')
        return _digest(afe), _digest(vbi)

    def _history(self, *, at_store=False, observed_token=None):
        known = self._word()
        _guard(isinstance(known, (tuple, list)) and len(known) == 2
               and all(type(value) is int for value in known) and tuple(known) == (1, 0xFFFF),
               'authoritative MCU control1 must remain fully known and unchanged')
        state = self._sherif()
        counts = state.get('counts') if isinstance(state, dict) else None
        recent = state.get('recent') if isinstance(state, dict) else None
        total = counts.get('writes') if isinstance(counts, dict) else None
        _guard(isinstance(state, dict) and state.get('enabled') is True and state.get('active') is True
               and state.get('firmware_sha256') == UNLOCKED_IMAGE_SHA256
               and type(total) is int and total >= 1 and isinstance(recent, list) and 1 <= len(recent) <= 64
               and all(isinstance(row, dict) and isinstance(row.get('operation'), str) for row in recent),
               'authoritative SHERIF ownership/write history is unavailable')
        own = [(index, row) for index, row in enumerate(recent)
               if isinstance(row, dict) and row.get('address') == ADDRESS]
        if observed_token is not None and not any(row.get('operation') == 'write' for _, row in own):
            # This exception is available only to a token captured at the real
            # store. The Board must observe every later accepted SHERIF write;
            # any rewrite of this word permanently invalidates that token.
            _guard(observed_token['source'] == 'observed-native-store'
                   and self._invalidated_write is None and not at_store
                   and [row.get('operation') for _, row in own] in ([], ['read'])
                   and all(type(row.get('width')) is int and row['width'] == 2 for _, row in own)
                   and len(recent) == 64 and total >= observed_token['total_writes']
                   and total >= self._last_total_writes,
                   'the observed request lost continuous ownership or bounded-history rollover proof')
            return observed_token['write_ordinal'], total
        expected_ops = ['read', 'write'] if at_store else ['read', 'write', 'read']
        _guard([row.get('operation') for _, row in own] == expected_ops
               and all(type(row.get('width')) is int and row['width'] == 2 for _, row in own),
               'the retained initial control read/request/pending-read history is missing or changed')
        index, request = own[1]
        _guard(type(request.get('pc')) is int and request['pc'] == REQUEST_PC,
               'the retained MCU control request came from another native producer')
        trailing = sum(row.get('operation') == 'write' for row in recent[index + 1:]
                       if isinstance(row, dict))
        ordinal = total - trailing
        _guard(ordinal >= 1, 'the native control request lost its monotonic write ordinal')
        return ordinal, total

    def observe_native_request(self, address, width, value, *, pc, sp=None):
        """Observe every accepted SHERIF write, after authoritative capture.

        A source-cold token is valid only while this observer remains connected
        to every write. Any later write to this word invalidates it, including
        another write of1; a rolled-off request cannot hide a rewrite.
        """
        if address != ADDRESS:
            return False
        if self._request is not None or self._issued is not None:
            self._invalidated_write = dict(address=address, width=width, value=value, pc=pc)
            return False
        if pc != REQUEST_PC:
            # DSPSYN_Init legitimately authors0 long before the first request.
            # Such initialization creates neither a request nor input credit.
            return False
        _guard(self._invalidated_write is None,
               'an earlier write already invalidated the single initial request')
        _guard(type(address) is int and type(width) is int and width == 2
               and type(value) is int and value == 1,
               'the native producer is not the exact halfword request1')
        frame = self._context(pc, sp, poll=False)
        ordinal, total = self._history(at_store=True)
        afe, vbi = self._predecessors()
        tick, kernel = self._clock_state()
        self._request = dict(source='observed-native-store', write_ordinal=ordinal,
            total_writes=total, frame_sha256=frame, afe_sha256=afe, vbi_sha256=vbi,
            captured_device_tick=tick, captured_kernel_clock=kernel)
        self._last_total_writes = total
        return True

    def capture_existing_request(self):
        """One explicit held-state bind; no input and no invented request age."""
        _guard(type(self.enabled) is bool and self.enabled is False,
               'held-state capture must be reviewed while the virtual input is disabled')
        _guard(self._request is None and self._issued is None,
               'held-state capture is one-shot and cannot reset an earlier request/input')
        frame = self._context(self._regs(15), self._regs(13), poll=True)
        ordinal, total = self._history()
        afe, vbi = self._predecessors()
        tick, kernel = self._clock_state()
        self._request = dict(source='verified-held-poll', write_ordinal=ordinal,
            total_writes=total, frame_sha256=frame, afe_sha256=afe, vbi_sha256=vbi,
            captured_device_tick=tick, captured_kernel_clock=kernel)
        self._last_total_writes = total
        return copy.deepcopy(self._request)

    def read_override(self, address, width, *, pc, sp=None, r2=None):
        if address != ADDRESS:
            return None
        if self._issued is not None:
            _guard(False, 'later playback status reads are outside the single prepared test input')
        if not self.enabled:
            return None
        if (self._request is None and type(self.enabled) is bool and self.enabled is True
                and type(address) is int and type(width) is int and width == 2
                and type(pc) is int and pc == PRECONDITION_PC):
            # Before the native request, the firmware checks its established
            # MCU control0. Delegate this exact read to KnownMCUSherif; do not
            # create a request, supply a value or consume test-input credit.
            return None
        _guard(type(self.enabled) is bool and self.enabled is True
               and type(address) is int and type(width) is int and width == 2
               and type(pc) is int and pc == READ_PC and self._request is not None,
               'only the exact native acknowledgment poll with an observed request is a candidate')
        _guard(self._invalidated_write is None,
               'a later native write invalidated the initial request')
        if self._request['source'] == 'observed-native-store' and self._regs(5) == 0:
            # The initial real poll may read its established MCU request1. This
            # owner returns no value and spends no input credit at that point.
            frame = self._context(pc, sp, poll=True, initial_pending_poll=True)
            ordinal, total = self._history(at_store=True)
            afe, vbi = self._predecessors()
            token = self._request
            _guard(frame == token['frame_sha256'] and ordinal == token['write_ordinal']
                   and total >= self._last_total_writes and afe == token['afe_sha256'] and vbi == token['vbi_sha256'],
                   'the initial pending poll changed its actual MCU request binding')
            self._last_total_writes = total
            return None
        frame = self._context(pc, sp, poll=True)
        token = self._request
        ordinal, total = self._history(observed_token=token if token['source'] == 'observed-native-store' else None)
        afe, vbi = self._predecessors()
        tick, kernel = self._clock_state()
        _guard(frame == token['frame_sha256'] and ordinal == token['write_ordinal']
               and total >= self._last_total_writes and afe == token['afe_sha256'] and vbi == token['vbi_sha256'],
               'the actual native request/frame/predecessor binding changed')
        if token['source'] == 'verified-held-poll':
            _guard(tick == token['captured_device_tick'] and kernel == token['captured_kernel_clock'],
                   'the held candidate left its exact verified native poll epoch')
        else:
            _guard(tick > token['captured_device_tick']
                   and kernel == token['captured_kernel_clock'] + 2 * CAPTURED_POLL_ITERATION,
                   'the candidate requires the actual source-defined native sleep progress')
        self._issued = dict(address=address, width=width, value=2, pc=pc,
            iteration=CAPTURED_POLL_ITERATION, device_tick=tick, kernel_clock=kernel)
        self._last_total_writes = total
        return 2  # Deliberate virtual test value; not recovered DSP readiness.

    def write_override(self, address, width, value, *, pc, sp=None):
        return False  # MCU word1 belongs to the authoritative SHERIF owner.

    def snapshot(self):
        return dict(enabled=self.enabled, firmware_sha256=UNLOCKED_IMAGE_SHA256,
            policy='EMULATOR POLICY: one explicitly selected virtual initial playback test2',
            actual_poll_iteration=CAPTURED_POLL_ITERATION,
            recorded_native_requests=int(self._request is not None), issued_test_inputs=int(self._issued is not None),
            request=copy.deepcopy(self._request), latest_input=copy.deepcopy(self._issued),
            invalidating_native_write=copy.deepcopy(self._invalidated_write),
            sequence_pending=False, authoritative_mcu_word='1 preserved; never overwritten by test2',
            physical_dsp_playback_samples_irqs_completion='UNKNOWN; unimplemented; no such behavior supplied',
            subsequent_playback_status='unsupported; diagnostic after the single test input')

    def trace_snapshot(self):
        return self.snapshot()
