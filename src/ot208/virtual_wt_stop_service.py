"""Disabled, deliberate WT19 test input for the first native playing stop.

This is a proposed virtual convention, not recovered DSP behavior. Seven
state-gated notifications/control reads exercise unchanged native software.
No sample computation, physical interrupt timing or engine completion exists.
"""
import copy
import hashlib
import json
import struct

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256
from .wt_stop_object import object_address, validate_startup_allocation


STOP_PC, STOP_COMMIT_PC = 0x080E90CE, 0x080E90D0
OBJECT, STOP_BYTE, FRAME_SP, MED_TCB = 0x12748, 0x12749, 0x27FE4, 0x280AC
CONTROL, MAILBOX, STATUS = 0x5800041C, 0x58000008, 0x80320010
TICK_END, TASK_END, HISR_END = 0x080DCC7E, 0x080DCD36, 0x080E94C0
END_STORE, END_COMMIT = 0x0813D328, 0x0813D32A
VBI_STOP = 0x80320004
CODE_WINDOWS = ((0x080E908C, 0x94), (0x080E9BAC, 0xBC), (0x080D9048, 0xC),
                (0x080F1090, 0x148), (0x080E9418, 0xAC),
                (0x080DCBB0, 0x298), (0x0813D2F8, 0x410),
                (0x081CA38C, 0xA8), (0x08184ACC, 0x20),
                (0x080D97F4, 0x84), (0x080D9F48, 0xB0))
READ_SEQUENCE = ((STATUS, 0x080E9BB6, 0),
                 (0x58000004, 0x080E9BBC, 0),
                 (MAILBOX, 0x080E9BDE, 19),
                 (0x5800000A, 0x080E9BF0, 0),
                 (0x5800000C, 0x080E9BFC, 0),
                 (CONTROL, 0x080DCBB6, None))
OWNED_READS = frozenset(row[0] for row in READ_SEQUENCE)


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 virtual first WT stop service: ' + detail)


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


class VirtualWTStopService:
    hook_pcs = (STOP_PC, STOP_COMMIT_PC, TICK_END, TASK_END, HISR_END,
                END_STORE, END_COMMIT)

    def __init__(self, firmware_data, *, memory_read, registers,
                 initial_ack_snapshot, afe_start_snapshot, vbi_snapshot,
                 analog_power_snapshot, sherif_snapshot, authored_word,
                 device_clock, on_irq, enabled=False):
        if type(enabled) is not bool:
            raise ValueError('Virtual WT stop enable must be boolean')
        if not isinstance(firmware_data, (bytes, bytearray, memoryview)):
            raise ValueError('Virtual WT stop requires the external unlocked image')
        self._image = bytes(firmware_data)
        if len(self._image) != 0x400000 or hashlib.sha256(self._image).hexdigest() != UNLOCKED_IMAGE_SHA256:
            raise ValueError('Virtual WT stop unlocked image identity mismatch')
        callbacks = (memory_read, registers, initial_ack_snapshot, afe_start_snapshot,
                     vbi_snapshot, analog_power_snapshot, sherif_snapshot,
                     authored_word, device_clock, on_irq)
        if any(not callable(callback) for callback in callbacks):
            raise ValueError('Virtual WT stop requires actual native provenance and IRQ callbacks')
        self.enabled, self._read, self._regs = enabled, memory_read, registers
        self._ack, self._afe, self._vbi = initial_ack_snapshot, afe_start_snapshot, vbi_snapshot
        self._analog, self._sherif, self._word = analog_power_snapshot, sherif_snapshot, authored_word
        self._clock, self._on_irq = device_clock, on_irq
        self._pre = self._request = self._invalid = None
        self._saw_store = False
        self._event = self._completed = self._stage = 0
        self._tick_done = self._hisr_done = self._task_done = False
        self._clear = self._control_stop = self._vbi_stop = None
        self._native_clear = None
        self._deadline = self._last_tick = None
        self._inputs = []
        self._end_store = self._native_state2 = False

    @property
    def sequence_pending(self):
        # These are ordinary, separately observed native boundaries, not an
        # opaque instruction sequence requiring a CPU single-step barrier.
        return False

    def _ordinary(self, address, size):
        _guard(type(address) is int and type(size) is int and size > 0 and any(
            begin <= address < address + size <= end for begin, end in
            ((0, 0x100000), (0x08000000, 0x08400000), (0x40000000, 0x4000A000))),
            'provenance lies outside ordinary bounded memory')
        data = self._read(address, size)
        _guard(isinstance(data, (bytes, bytearray, memoryview)) and len(data) == size,
               'ordinary provenance is incomplete')
        return bytes(data)

    def _u32(self, address):
        return struct.unpack('<I', self._ordinary(address, 4))[0]

    def _u16(self, address):
        return struct.unpack('<H', self._ordinary(address, 2))[0]

    def _known_control(self, value):
        state = self._word(CONTROL)
        _guard(isinstance(state, (tuple, list)) and len(state) == 2
               and all(type(word) is int for word in state)
               and tuple(state) == (value, 0xFFFF),
               'the actual fully known MCU playback control changed')

    def _tick(self):
        tick = self._clock()
        _guard(type(tick) is int and tick >= 0 and (self._last_tick is None or tick >= self._last_tick),
               'device clock regressed or is unavailable')
        return tick

    def _code(self):
        for address, size in CODE_WINDOWS:
            offset = address - 0x08000000
            _guard(self._ordinary(address, size) == self._image[offset:offset + size],
                   'native request, ISR, task, stop or completion code changed')

    def _registered(self):
        self._registered_player()
        validate_startup_allocation(self, self._object_address())

    def _registered_player(self):
        object_ = self._object_address()
        _guard(self._ordinary(0xE5D8 + 31, 1) == b'\x1F'
               and self._ordinary(0x40005FA4 + 31 * 12, 12)
                   == struct.pack('<3I', 31, 0x080E9BAD, 0x08230CFC)
               and self._u16(0xFC90) == 19 and self._u32(0xFC80) == 0x080DCBB1
               and self._u32(0xFC98) == 0 and self._u32(0xFC00) == 0x080DCD15
               and self._u32(0x6B624) == object_,
               'installed CIRQ31/WT19/HISR/task/object registration changed')
        _guard(self._ordinary(object_ + 8, 0x20) == struct.pack('<8I',
            0, 0, 0x7FFFFFFF, 0x1C54C, 0x081B58D9, 0x1C9EC, 0x0813D2F9, 0x0813D36D)
               and self._u16(object_ + 0x28) == 1,
               'the actual first native synth object or callbacks changed')
    def _object_address(self):
        return object_address(self)

    def _parents(self):
        ack, afe, vbi, analog = self._ack(), self._afe(), self._vbi(), self._analog()
        for state, expected, label in (
            (ack, dict(recorded_native_requests=1, issued_test_inputs=1), 'spent initial test2'),
            (afe, dict(mcu_start_requests=1, pending_engine_request=True,
                       mcu_configuration_reads=1, mcu_configuration_reasserts=1,
                       shared_operation_bus_word=1), 'pending AFE start'),
            (vbi, dict(mcu_notification_requests=1, pending_notification=True), 'pending VBI output'),
            (analog, dict(mcu_power_requests=1, pending_analog_power_request=True,
                          authored_configuration_word=255), 'pending analog output')):
            _guard(isinstance(state, dict) and state.get('enabled') is True
                   and state.get('firmware_sha256') == UNLOCKED_IMAGE_SHA256
                   and state.get('sequence_pending') is False
                   and all(type(state.get(k)) is type(v) and state[k] == v for k, v in expected.items()),
                   'actual ' + label + ' predecessor is missing or changed')
        inp = ack.get('latest_input')
        _guard(isinstance(inp, dict) and all(type(inp.get(k)) is int and inp[k] == v
               for k, v in dict(address=CONTROL, width=2, value=2, pc=0x08188112, iteration=1).items())
               and isinstance(ack.get('request'), dict)
               and ack['request'].get('source') == 'observed-native-store',
               'the first playback test input lacks its continuously observed native request')
        invalid = ack.get('invalidating_native_write')
        expected_invalid = self._control_stop
        _guard((invalid is None and expected_invalid is None)
               or (isinstance(invalid, dict) and expected_invalid is not None
                   and invalid == expected_invalid
                   and all(type(invalid.get(key)) is int for key in expected_invalid)),
               'the spent initial reply was followed by an unaccounted control rewrite')
        return dict(initial_ack_request=_digest(ack['request']), initial_ack_input=_digest(inp),
                    afe=_digest(afe), vbi=_digest(vbi), analog=_digest(analog))

    def _first_context(self, *, committed):
        object_ = self._object_address()
        expected = {0: 1, 4: object_, 5: 0x1C54C, 6: 0, 7: 0x082482D8,
                    13: FRAME_SP, 15: STOP_COMMIT_PC if committed else STOP_PC}
        _guard(all(type(self._regs(r)) is int and self._regs(r) == v for r, v in expected.items())
               and self._u32(0x40006594) == MED_TCB
               and self._ordinary(MED_TCB + 0xC, 8) == struct.pack('<I', 0x5441534B) + b'MED\0',
               'native first playing-stop operands, MED task or frame changed')
        _guard(self._ordinary(object_, 2) == (b'\x03\x01' if committed else b'\x03\0')
               and self._ordinary(0x6B63C, 2) == b'\0\0'
               and self._ordinary(0x6B578, 8) == struct.pack('<4H', 1, 0, 6, 0)
               and all(self._u32(FRAME_SP + off) == value for off, value in
                   ((0x24, 0x081B5EA9), (0x4C, 0x0810BEC9), (0x64, 0x081B6761)))
               and self._u32(0x46510) == 0x080E9195
               and self._u32(0x293E8) == 0x08030E65,
               'native key-down/service parent, stop byte or untouched synth ring changed')
        _guard(self._ordinary(0x45BAC, 24) == struct.pack('<6I', 0x10, 0, 1, 1, 0x08184AF9, 0x20040),
               'the first native audio queue/software state changed')
        self._registered()
        self._code()
        self._known_control(1)
        return self._parents()

    def observe_native_store(self, address, width, value, *, pc, sp=None):
        """Passive hook for every store overlapping the one-byte stop flag."""
        _guard(type(address) is int and type(width) is int and width > 0,
               'ordinary store observer address or width is invalid')
        if self._pre is None and self._request is None:
            return False
        stop_byte = self._object_address() + 1
        if not (address <= stop_byte < address + width):
            return False
        _guard(type(value) is int and type(pc) is int,
               'ordinary stop-byte value or PC is not an integer')
        if self._request is not None:
            # The real producer clears this stop flag while creating FFFE.
            if (address, width, value, pc) == (stop_byte, 1, 0, 0x0813D390) and self._event == 1:
                _guard(self._stage == 7 and self._tick_done and self._native_clear is None
                       and self._ordinary(stop_byte - 1, 2) == b'\x03\x01',
                       'native commanded-stop flag clear was replayed or lacks its actual producer')
                self._native_clear = dict(address=address, width=width, value=value, pc=pc)
                return False
            self._invalid = dict(address=address, width=width, value=value, pc=pc)
            return False
        if self._pre is None:
            return False
        _guard((address, width, value, pc, sp) == (stop_byte, 1, 1, STOP_PC, FRAME_SP),
               'the observed native stop store is not the exact one-byte first request')
        _guard(self._ordinary(stop_byte, 1) == b'\0' and not self._saw_store,
               'stop store was replayed or its original flag was not clear')
        self._saw_store = True
        return True

    def observe_native_instruction(self, pc):
        """Observe selected real instructions; never call a firmware function."""
        _guard(type(pc) is int and self._regs(15) == pc, 'instruction observer is not at its real PC')
        if pc == STOP_PC:
            if (self._pre is not None and self._request is None and not self._saw_store
                    and self._tick() == self._pre['device_tick']
                    and self._u32(0x40005ED8) == self._pre['kernel_tick']
                    and tuple(self._regs(r) for r in range(16)) == self._pre['registers']
                    and self._first_context(committed=False) == self._pre['parents']):
                # A debugger can stop before this instruction, then resume at
                # exactly the same unexecuted instruction. This is one native
                # pre-store observation, not a second accepted stop request.
                return True
            if self._request is not None or self._pre is not None:
                self._invalid = dict(pc=pc, reason='repeated playing stop')
                return False
            ack = self._ack()
            if not isinstance(ack, dict) or ack.get('issued_test_inputs') != 1:
                return False
            parents = self._first_context(committed=False)
            self._pre = dict(device_tick=self._tick(), parents=parents,
                kernel_tick=self._u32(0x40005ED8),
                registers=tuple(self._regs(r) for r in range(16)))
            return True
        if pc == STOP_COMMIT_PC and self._pre is not None and self._request is None:
            parents = self._first_context(committed=True)
            _guard(self._saw_store and parents == self._pre['parents'],
                   'continuous real stop-store observation or predecessor ownership was lost')
            tick = self._tick()
            _guard(tick >= self._pre['device_tick'], 'native stop commit predates its real store')
            self._request = dict(source='continuously-observed-native-store', address=self._object_address() + 1,
                width=1, value=1, pc=STOP_PC, frame_sp=FRAME_SP,
                store_device_tick=self._pre['device_tick'], commit_device_tick=tick,
                parents=parents)
            self._deadline = tick + 1
            self._last_tick = tick
            return True
        if not self._event or self._invalid is not None:
            return False
        if pc == TICK_END and self._stage == 7 and not self._tick_done:
            self._after_tick()
            self._tick_done = True
        elif pc == HISR_END and self._tick_done and not self._hisr_done:
            _guard(self._u16(0xFCA8) == 0, 'another native notification is pending at HISR return')
            self._hisr_done = True
        elif pc == TASK_END and self._event == 1 and self._tick_done and not self._task_done:
            self._progress(2)
            self._task_done = True
        elif pc == END_STORE and self._event == 7 and self._stage == 7:
            object_ = self._object_address()
            _guard(self._regs(4) == object_ and self._regs(6) == 2
                   and self._ordinary(object_, 2) == b'\x05\0'
                   and self._regs(14) == 0x081CA423,
                   'state2 is not the native commanded-stop end-handler branch')
            self._end_store = True
        elif pc == END_COMMIT and self._end_store:
            _guard(self._ordinary(self._object_address(), 2) == b'\x02\0'
                   and self._u16(0x45BAC) == 0
                   and self._u32(0x45BB4) == self._u32(0x45BB8) == 2
                   and self._vbi_stop is not None,
                   'native state2 lacks its actually drained queued shutdown output')
            self._native_state2 = True
        else:
            return False
        if (self._completed < self._event and self._tick_done and self._hisr_done
                and (self._event != 1 or self._task_done)):
            self._completed = self._event
            if self._event < 7:
                self._deadline = self._tick() + 1
        return True

    def _progress(self, event):
        object_ = self._object_address()
        self._registered()
        self._code()
        _guard(self._request is not None and self._invalid is None,
               'fresh native stop provenance is absent or invalidated')
        _guard(self._parents() == self._request['parents'],
               'initial playback/output predecessor changed during the proposed service')
        expected_ring = (0, 0) if event == 1 else (min(event - 2, 4), 4)
        _guard(tuple(self._ordinary(0x6B63C, 2)) == expected_ring
               and self._ordinary(object_, 2) == (b'\x03\x01' if event == 1 else b'\x05\0')
               and self._ordinary(0x6B578, 8) == struct.pack('<4H',
                   1 if event == 1 else 0, 0 if event == 1 else 1, 6,
                   0 if event in (1, 7) else 0xFFFE),
               'native stop producer, four-slot buffer progress or ending token changed')
        if event > 1:
            _guard(self._native_clear is not None,
                   'the first native command producer did not actually clear its stop flag')
        self._known_control(3 if event == 7 else 1)
        if event == 7:
            _guard(self._control_stop is not None, 'native control3 store was not continuously observed')

    def _after_tick(self):
        if self._event == 1:
            self._progress(1)
        elif self._event < 6:
            self._progress(self._event + 1)
        elif self._event == 6:
            self._progress(7)
        else:
            _guard(self._ordinary(self._object_address(), 2) == b'\x05\0'
                   and self._ordinary(0x6B63C, 2) == b'\x04\x04'
                   and self._u16(0x6B57A) == 1,
                   'native idle notification lost its actual ending token')

    def next_deadline(self):
        return self._deadline if self.enabled and self._request is not None and self._completed == self._event else None

    def advance(self, now=None):
        if not self.enabled:
            return False
        _guard(type(self.enabled) is bool, 'enable flag is not boolean')
        tick = self._tick()
        _guard(now is None or type(now) is int and now == tick, 'advance time is not the actual device clock')
        if self._deadline is None or tick < self._deadline or self._completed != self._event:
            return False
        event = self._event + 1
        _guard(event <= 7, 'the finite seven-notification policy is exhausted')
        self._progress(event)
        _guard(self._u16(0xFCA8) == 0, 'another native DSP notification is still pending')
        # This one nominal tick after verified software progress is an explicit
        # virtual scheduling convention, never an inferred DSP sample period.
        self._on_irq()
        self._last_tick = tick
        self._event, self._stage = event, 0
        self._tick_done = self._hisr_done = self._task_done = False
        self._clear = None
        self._deadline = None
        self._inputs.append(dict(ordinal=event, device_tick=tick, logical_source=31,
                                 mailbox=MAILBOX, notification=19, control=0 if event == 7 else 2))
        return True

    def read_override(self, address, width, *, pc, sp=None, r2=None):
        if address not in OWNED_READS:
            return None
        if not self._event:
            # In particular, the initial acknowledged-start policy retains
            # its own request and single test2 scope during source-cold boot.
            _guard(not self.enabled or self._request is None,
                   'a native service read preceded its first state-gated notification')
            return None
        _guard(self.enabled is True and self._invalid is None and self._stage < 7,
               'future, disabled or retired DSP service read is unsupported')
        stage_to_read = {0: 0, 1: 1, 2: 2, 4: 3, 5: 4, 6: 5}
        _guard(self._stage in stage_to_read, 'native mailbox clear is required before later reads')
        expected_address, expected_pc, value = READ_SEQUENCE[stage_to_read[self._stage]]
        _guard(type(address) is int and type(width) is int and width == 2
               and type(pc) is int and (address, pc) == (expected_address, expected_pc)
               and self._regs(15) == pc, 'MMIO width, native ISR/tick PC or ordered lane changed')
        self._registered()
        self._code()
        _guard(self._parents() == self._request['parents'],
               'native output/initial-reply provenance changed before this virtual input')
        expected_base = 0x58000400 if address == CONTROL else 0x58000000
        if address != STATUS:
            _guard(self._regs(5) == expected_base,
                   'native mailbox/control base operand changed')
        else:
            _guard(self._regs(0) == 0x80320000, 'native status base operand changed')
        value = (0 if self._event == 7 else 2) if value is None else value
        self._stage += 1
        return value

    @staticmethod
    def _unexpected(detail):
        _guard(False, detail)

    def write_override(self, address, width, value, *, pc, sp=None):
        if address not in (MAILBOX, CONTROL, VBI_STOP):
            return False
        if not self._event:
            return False
        _guard(self.enabled is True and self._invalid is None,
               'disabled or invalidated service cannot accept further output')
        _guard(all(type(item) is int for item in (address, width, value, pc))
               and self._regs(15) == pc,
               'native output PC, width or value is not the actual integer bus request')
        self._code()
        _guard(self._parents() == self._request['parents'],
               'actual native output predecessor changed during this service')
        if address == MAILBOX:
            _guard((address, width, value, pc, self._stage) == (MAILBOX, 2, 0, 0x080E9BEE, 3),
                   'only the actual native consumed-mailbox halfword clear is owned')
            self._clear = dict(address=address, width=width, value=value, pc=pc)
            self._stage = 4
            return True
        if address == CONTROL:
            _guard((width, value, pc, self._event, self._stage) == (2, 3, 0x080DCCA8, 6, 7)
                   and self._control_stop is None,
                   'only the single native stop command3 after the empty buffer is supported')
            self._progress(6)
            _guard(self._regs(0) == 3 and self._regs(5) == 0x58000400,
                   'native stop command3 operands changed')
            self._control_stop = dict(address=address, width=width, value=value, pc=pc)
            return False  # The authoritative MCU SHERIF owner must capture3.
        _guard((width, value, pc, self._event, self._stage) == (2, 0x839, 0x080D9844, 7, 7)
               and self._vbi_stop is None
               and self._ordinary(0x45BAC, 16) == struct.pack('<4I', 0, 0, 2, 2)
               and self._ordinary(0x45B78, 1) == b'\x01'
               and self._u32(0x45BC4) == 0x080D97F5 and self._u32(0x45BC8) == 0,
               'only the exact first dequeued native shutdown notification839 is supported')
        self._code()
        _guard(type(sp) is int and sp == self._regs(13)
               and 0x400054B0 <= sp < sp + 40 <= 0x40005CB0
               and self._regs(0) == 0 and self._regs(1) == 0x839
               and self._regs(2) == 0x80320000 and self._regs(4) == 0x45BAC
               and self._u32(sp) == 0x45BAC and self._u32(sp + 4) == 0x080D977F
               and self._u32(sp + 36) == 0x40003255,
               'native queued shutdown callback, frame or output operands changed')
        self._vbi_stop = dict(address=address, width=width, value=value, pc=pc)
        return True  # Capture an authored pending output, never a reply/IRQ.

    def snapshot(self):
        return self._snapshot(copy.deepcopy)

    def _snapshot(self, copy_record):
        return dict(enabled=self.enabled, firmware_sha256=UNLOCKED_IMAGE_SHA256,
            policy='PROPOSED EMULATOR POLICY: bounded seven-event first WT stop test input',
            recorded_native_stop_requests=int(self._request is not None),
            request=copy_record(self._request), invalidating_stop_write=copy_record(self._invalid),
            issued_notifications=self._event, completed_native_tick_events=self._completed,
            event_stage=self._stage, virtual_inputs=copy_record(self._inputs),
            captured_native_stop_clear=copy_record(self._native_clear),
            captured_native_control3=copy_record(self._control_stop),
            captured_pending_vbi839=copy_record(self._vbi_stop),
            native_state2_observed=self._native_state2, next_deadline=self.next_deadline(),
            sequence_pending=False,
            virtual_convention='H16 status0; mailboxes04/0A/0C=0; mailbox08=19; six control2 then one0; one nominal tick after verified native progress',
            physical_dsp_mailbox_status_timing_samples_completion='UNKNOWN; no DSP engine or physical completion implemented',
            guest_state_writes='none; native IRQ/HISR/task/queue/end-handler execute unchanged',
            subsequent_notifications_restarts_reads='unsupported; all eight-or-later events and other contexts remain diagnostic')
