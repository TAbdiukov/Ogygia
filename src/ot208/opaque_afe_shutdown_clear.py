"""One native AAFEON clear: bit0 known, the upper15 lanes remain opaque.

The separately selected commanded-off input chooses the native zero branch.
This owner supplies no second hardware result: only the previously authored
R/W bit0 is represented, echoed to the same word, then clobbered in ARM code.
"""
from copy import deepcopy
from hashlib import sha256
import json
import struct

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256


ADDRESS, READ_PC, STORE_PC, FRAME_SP = 0x80400020, 0x080D8EF8, 0x080D8EFE, 0x40005C14
FLAG_ADDRESS, FLAG_PC, GATE_PC = 0x45B78, 0x080D8F00, 0x080D978A
KNOWN_MASK, UNKNOWN_MASK = 1, 0xFFFE
PATH = (0x080D8EFA, 0x080D8EFC, STORE_PC, FLAG_PC, 0x080D8F02,
        0x080D8F04, 0x080D9784, 0x080D9786, 0x080D9788, GATE_PC)
WINDOWS = ((0x080D8E20, 0x104), (0x080D9650, 0x164))
COPIES = ((0x40003200, 0x0827F790, 0xE4), (0x40004A2C, 0x08280FBC, 0xC))


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 opaque AFE shutdown clear: ' + detail)


def exact_fields(record, expected):
    return type(record) is dict and all(type(record.get(k)) is type(v) and record[k] == v
                                        for k, v in expected.items())


class OpaqueAFEShutdownClear:
    def __init__(self, image, backing, *, memory_read, registers, virtual_off_snapshot,
                 latest_operation_snapshot, analog_power_snapshot, afe_start_snapshot, enabled=False):
        if type(enabled) is not bool:
            raise ValueError('Opaque AFE shutdown enable must be boolean')
        if not isinstance(image, (bytes, bytearray, memoryview)):
            raise ValueError('Opaque AFE shutdown requires the external unlocked image')
        self._image = bytes(image)
        if len(self._image) != 0x400000 or sha256(self._image).hexdigest() != UNLOCKED_IMAGE_SHA256:
            raise ValueError('Opaque AFE shutdown unlocked image identity mismatch')
        callbacks = (memory_read, registers, virtual_off_snapshot, latest_operation_snapshot,
                     analog_power_snapshot, afe_start_snapshot)
        if not isinstance(backing, dict) or any(not callable(fn) for fn in callbacks):
            raise ValueError('Opaque AFE shutdown requires shared backing and retained native owners')
        self.enabled, self.backing = enabled, backing
        self._read, self._regs, self._off, self._operation, self._analog, self._afe = callbacks
        self._issued = self._completed = self._board_store = self._global_store = self._flag_store = False
        self._step = self._entry = self._frame = self._parents = self._last_pc = None
        self._successor_snapshot = None
        self._successor_power = None

    def configure_native_power_successor(self,callback):
        if not callable(callback) or self._successor_power is not None:
            raise ValueError('AFE-clear power successor requires its independent actual output')
        self._successor_power=callback

    def configure_native_successor(self, snapshot):
        """Bind a host-only prospective CPU receipt, never reconstructed history."""
        if not callable(snapshot) or self._successor_snapshot is not None:
            raise ValueError('AFE shutdown successor requires one fresh native receipt callback')
        self._successor_snapshot = snapshot

    @property
    def sequence_pending(self):
        return self._step is not None

    def _ordinary(self, address, size):
        guard(type(address) is int and type(size) is int and size > 0 and any(
            begin <= address < address + size <= end for begin, end in
            ((0, 0x100000), (0x08000000, 0x08400000), (0x40000000, 0x4000A000))),
            'proof must be bounded ordinary memory')
        data = self._read(address, size)
        guard(isinstance(data, (bytes, bytearray, memoryview)) and len(data) == size,
              'native proof bytes are incomplete')
        return bytes(data)

    def _code(self):
        for address, size in WINDOWS:
            offset = address - 0x08000000
            guard(self._ordinary(address, size) == self._image[offset:offset + size],
                  'native delayed-zero clear or caller code changed')
        for destination, source, size in COPIES:
            offset = source - 0x08000000
            guard(self._ordinary(destination, size) == self._image[offset:offset + size],
                  'copied native frame dispatcher changed')

    def _context(self):
        flags = bytes.fromhex('0000000000000000' if self._flag_store else '0000000001000000')
        zero = self._analog().get('captured_shutdown_zero')
        proof = zero.get('proof', {}) if type(zero) is dict else {}
        queue = proof.get('native_register_queue_after')
        off = self._off()
        serial = off.get('input', {}).get('cycle_serial')
        guard(type(queue) is list and len(queue) == 10 and type(serial) is int
            and queue[1] == queue[0] and all(type(word) is int and 0 <= word <= 0xFFFFFFFF for word in queue),
            'shutdown clear lost the native queued-zero receipt')
        cursor = proof.get('native_am_cursor_after', queue[0] + 1)
        guard(type(cursor) is int and 0 < cursor <= 0xFFFFFFFF, 'shutdown clear lost the consumed AM cursor')
        guard(self._ordinary(0x45B74, 8) == flags
            and self._ordinary(0x45BAC, 16) == struct.pack('<4I', 0, 0, cursor, cursor)
            and self._ordinary(0x45B7C, 40) == struct.pack('<10I', *queue)
            and self._ordinary(FRAME_SP, 0x28) == struct.pack('<10I',
                0xBB5E4, 0xBB5C4, 0xBB5A4, 0xBB564, 0x80500208, 0,
                0x45BAC, 1, 0x580002A4, 0x080D9785)
            and self._ordinary(FRAME_SP + 0x44, 4) == struct.pack('<I', 0x40003255),
            'shutdown queue, flag or exact native saved frame changed')

    def _metadata(self):
        off, operation, analog, afe = self._off(), self._operation(), self._analog(), deepcopy(self._afe())
        guard(all(type(state) is dict for state in (off, operation, analog, afe)),
              'actual retained shutdown owners are missing')
        from .analog_shutdown_audio_ff import retained_zero_view
        analog,_=retained_zero_view(analog,self.backing.get(0x80500208),
            self._successor_power() if self._successor_power is not None else None)
        request, power = off.get('input'), off.get('captured_native_power_output')
        zero = analog.get('captured_shutdown_zero')
        serial = zero.get('proof', {}).get('cycle_serial') if type(zero) is dict else None
        guard(type(serial) is int and serial >= 4, 'shutdown input lost its native audio epoch')
        expected_word = 0 if self._global_store and self._board_store else 1
        if self.backing.get(ADDRESS) != expected_word:
            callback = getattr(self, '_successor_snapshot', None)
            successor = callback() if callable(callback) else None
            guard(self._completed and expected_word == 0 and self.backing.get(ADDRESS) == 1
                and exact_fields(successor, dict(source='continuously-observed-native-shutdown-asset-operation',
                    program_serial=serial+1,address=ADDRESS,width=2,value=1,pc=0x081845A2,
                    known_mask=1,unknown_mask=0xFFFE,clobber_gate=0x08184B36,
                    board_store_validated=True,global_store_observed=True,
                    configuration_board_store_validated=True,configuration_global_store_observed=True))
                and successor.get('source_clear_sha256') == digest(self.snapshot())
                and all(type(successor.get(key)) is str and len(successor[key]) == 64
                    and all(c in '0123456789abcdef' for c in successor[key])
                    for key in ('request_sha256','enqueue_sha256','dequeue_sha256')),
                'a later operation1 requires its separate actual producer/store/clobber receipt')
            expected_word = 1
        guard(off.get('enabled') is True and type(off.get('issued_test_inputs')) is int
            and off['issued_test_inputs'] == 1
            and exact_fields(request, dict(address=0x80500208, width=2, value=0, pc=0x080D8EE8, cycle_serial=serial))
            and exact_fields(power, dict(address=0x80000318, width=2, value=0x1000, pc=0x080D8EF2))
            and power.get('virtual_input_sha256') == digest(request)
            and type(request.get('source_history_sha256')) is str
            and len(request['source_history_sha256']) == 64
            and off.get('source_history_sha256') == request['source_history_sha256']
            and exact_fields(zero, dict(address=0x80500208, width=2, value=0, pc=0x080D8EAA))
            and request.get('zero_request_sha256') == digest(zero)
            and type(request.get('device_tick')) is int and type(power.get('device_tick')) is int
            and power['device_tick'] >= request['device_tick'] >= zero.get('proof', {}).get('device_tick', -1)
            and all(type(power.get(k)) is str and len(power[k]) == 64 for k in
                    ('before_power_sha256', 'after_power_sha256')),
            'single selected zero and the accepted native W1S output must share actual provenance')
        guard(exact_fields(operation, dict(cycle_serial=serial))
            and operation.get('operation', {}).get('completed') is True
            and exact_fields(operation['operation'].get('operation_partial_word'),
                dict(representative=1, known_mask=1, unknown_mask=0xFFFE))
            and analog.get('authored_configuration_word') == 0
            and type(analog.get('mcu_shutdown_zero_requests')) is int
            and analog['mcu_shutdown_zero_requests'] == 1
            and exact_fields(analog.get('partial_control_word'), dict(representative=0, known_mask=31, unknown_mask=0xFFE0))
            and afe.get('pending_engine_request') is True
            and afe.get('mcu_start_requests') == 1
            and type(self.backing.get(ADDRESS)) is int
            and self.backing[ADDRESS] == expected_word
            and afe.get('shared_operation_bus_word') == self.backing[ADDRESS],
            'only the retained MCU R/W bit0 may be cleared; unknown upper15 are not a full word')
        # This is the sole derived live field; every original request record is
        # compared unchanged, including all spent virtual input histories.
        afe['shared_operation_bus_word'] = 1
        return off, operation, analog, afe

    def _unchanged(self):
        self._code()
        self._context()
        guard(self._ordinary(FRAME_SP, 0x48) == self._frame
            and digest(self._metadata()) == self._parents,
            'native frame or original shutdown histories changed while reserved bits were live')

    def read_override(self, address, width, *, pc, sp=None, r2=None):
        if not self.enabled or address != ADDRESS or self._issued:
            return None
        off = self._off()
        if not isinstance(off, dict) or off.get('captured_native_power_output') is None:
            return None  # Earlier boot/read owners retain their existing strict behavior.
        guard(all(type(v) is int for v in (address, width, pc, sp))
            and (address, width, pc, sp) == (ADDRESS, 2, READ_PC, FRAME_SP),
            'only the exact following native halfword clear is selected')
        self._code()
        self._context()
        parents = self._metadata()
        entry = tuple(self._regs(n) for n in range(16))
        source = parents[0]['input'].get('entry_registers')
        guard(type(source) is list and len(source) == 16 and all(type(v) is int for v in source),
              'the actual preceding selected consumer lost its register frame')
        expected = source[:]
        expected[0], expected[1], expected[15] = ADDRESS, 0x1000, READ_PC
        guard(all(type(v) is int for v in entry) and entry == tuple(expected)
            and (r2 is None or type(r2) is int and r2 == 0),
            'AFE read did not immediately follow the unchanged native W1S branch')
        self._entry, self._frame, self._parents = entry, self._ordinary(FRAME_SP, 0x48), digest(parents)
        self._issued, self._step = True, 0
        return 1  # Known AAFEON only; this representative is not physical full-word readback.

    def observe_instruction(self, pc, *, r0=None, r1=None, r2=None, cpsr=None, sp=None):
        if not self.sequence_pending:
            return
        step, expected = self._step, list(self._entry)
        expected[1] = 1 if step == 0 else 0
        if step >= 5:
            expected[13] = FRAME_SP + 0x18
        if step >= 6:
            expected[4:7], expected[13] = [0x45BAC, 1, 0x580002A4], FRAME_SP + 0x28
        if step >= 8:
            expected[0] = 1
        expected[15] = PATH[step]
        flags = (0x80000033 if step == 0 else 0x60000033 if step in (1, 9)
                 else 0x33 if step == 8 else 0x40000033)
        guard(all(type(v) is int for v in (pc, r0, r1, r2, cpsr, sp)) and pc == PATH[step]
            and tuple(self._regs(n) for n in range(16)) == tuple(expected)
            and (r0, r1, r2, cpsr, sp) == (expected[0], expected[1], expected[2], flags, expected[13]),
            'unknown AFE lanes escaped the same-port clear/register/flags clobber path')
        if step >= 3:
            guard(self._board_store and self._global_store, 'native AFE store lacks both observations')
        if step >= 4:
            guard(self._flag_store, 'native ordinary flag clear was not observed')
        self._unchanged()
        self._last_pc = pc
        if step == len(PATH) - 1:
            self._completed, self._step = True, None
        else:
            self._step += 1

    def _store(self, address, width, value, pc, sp):
        guard(self.sequence_pending and all(type(v) is int for v in (address, width, value, pc, sp))
            and (address, width, value, pc, sp) == (ADDRESS, 2, 0, STORE_PC, FRAME_SP)
            and self._last_pc == STORE_PC, 'only the native same-port bit0-clear store is supported')
        self._unchanged()

    def _publish(self):
        if self._board_store and self._global_store:
            self.backing[ADDRESS] = 0  # Representative only; upper15 remain unknown.

    def write_override(self, address, width, value, *, pc, sp=None):
        if not self.sequence_pending:
            return False
        self._store(address, width, value, pc, sp)
        guard(not self._board_store, 'duplicate Board store observation')
        self._board_store = True
        self._publish()
        return True

    def observe_guest_write(self, address, size, value, *, pc):
        if not self.sequence_pending:
            return
        if address == FLAG_ADDRESS:
            guard(all(type(v) is int for v in (address, size, value, pc))
                and (address, size, value, pc) == (FLAG_ADDRESS, 1, 0, FLAG_PC)
                and self._last_pc == FLAG_PC and not self._flag_store
                and self._board_store and self._global_store,
                'only the exact ordinary shutdown flag store may follow the partial clear')
            self._unchanged()
            self._flag_store = True
            return
        self._store(address, size, value, pc, self._regs(13))
        guard(not self._global_store, 'duplicate global store observation')
        self._global_store = True
        self._publish()

    def snapshot(self):
        return dict(enabled=self.enabled, firmware_sha256=UNLOCKED_IMAGE_SHA256,
            policy='CPU OUTPUT ONLY: native AAFEON bit0 clear; upper15 remain opaque',
            address=ADDRESS, read_pc=READ_PC, store_pc=STORE_PC, clobber_gate=GATE_PC,
            issued=self._issued, completed=self._completed, sequence_pending=self.sequence_pending,
            operation_board_store_validated=self._board_store, operation_global_store_observed=self._global_store,
            ordinary_flag_store_observed=self._flag_store, source_history_sha256=self._parents,
            operation_partial_word=(dict(representative=0, known_mask=1, unknown_mask=0xFFFE)
                                    if self._board_store and self._global_store else None),
            known_mask=1 if self._issued else 0, unknown_mask=0xFFFE if self._issued else 0xFFFF,
            representative=0 if self._board_store and self._global_store else 1 if self._issued else None,
            physical_engine_samples_irqs_completion='UNKNOWN; no hardware result supplied',
            later_operation_reads_requests='unsupported; diagnostic')

    trace_snapshot = snapshot

    def validate_state(self):
        def check(condition, detail):
            if not condition:
                raise ValueError('Invalid OT208 opaque AFE shutdown clear: ' + detail)
        check(all(type(v) is bool for v in (self.enabled, self._issued, self._completed,
            self._board_store, self._global_store, self._flag_store)), 'flags must be boolean')
        if not self._issued:
            check(not any((self._completed, self._board_store, self._global_store, self._flag_store))
                and all(v is None for v in (self._step, self._entry, self._frame, self._parents, self._last_pc)),
                'unissued owner contains invented clear history')
            return
        check(self.enabled and type(self._entry) is tuple and len(self._entry) == 16
            and all(type(v) is int for v in self._entry) and type(self._frame) is bytes
            and len(self._frame) == 0x48 and type(self._parents) is str and len(self._parents) == 64,
            'issued clear lost its original frame or predecessors')
        check((self._step is None and self._completed and self._last_pc == GATE_PC
            and self._board_store and self._global_store and self._flag_store)
            or (type(self._step) is int and 0 <= self._step < len(PATH) and not self._completed),
            'clear instruction sequence is incomplete or reordered')
        check(not self._flag_store or self._board_store and self._global_store,
              'ordinary flag clear lacks its accepted same-port output')
        check(digest(self._metadata()) == self._parents, 'retained partial clear history changed')
