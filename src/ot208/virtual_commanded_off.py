"""One explicit virtual zero after the native delayed shutdown command.

The MCU-authored low5 zero does not establish a whole-halfword zero. This
separate policy supplies that single test input without changing its authority
or claiming analog/DSP completion. Subsequent outputs are recorded, not faked.
"""
from copy import deepcopy
from hashlib import sha256
import json
import struct

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256
from .analog_shutdown_queued_zero import live_released_shutdown_player, released_shutdown_player


ADDRESS, READ_PC, FRAME_SP = 0x80500208, 0x080D8EE8, 0x40005C14
POWER_ADDRESS, POWER_PC, POWER_VALUE = 0x80000318, 0x080D8EF2, 0x1000


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 virtual commanded-off input: ' + detail)


class VirtualCommandedOffInput:
    def __init__(self, image, *, memory_read, registers, shutdown_zero_snapshot,
                 stop_snapshot, off_snapshot, shutdown_snapshot, program_snapshot,
                 tone_snapshot, analog_power_snapshot, authored_power_word,
                 afe_start_snapshot, latest_operation_snapshot, power_snapshot,
                 device_clock, enabled=False):
        if type(enabled) is not bool:
            raise ValueError('Virtual commanded-off enable must be boolean')
        self._image = bytes(image)
        if len(self._image) != 0x400000 or sha256(self._image).hexdigest() != UNLOCKED_IMAGE_SHA256:
            raise ValueError('Virtual commanded-off needs the external unlocked image')
        callbacks = (memory_read, registers, shutdown_zero_snapshot, stop_snapshot,
            off_snapshot, shutdown_snapshot, program_snapshot, tone_snapshot,
            analog_power_snapshot, authored_power_word, afe_start_snapshot,
            latest_operation_snapshot, power_snapshot, device_clock)
        if any(not callable(fn) for fn in callbacks):
            raise ValueError('Virtual commanded-off needs actual continuously retained owners')
        (self._read, self._regs, self._zero, self._stop, self._off, self._shutdown,
            self._program, self._tone, self._analog, self._word, self._afe,
            self._operation, self._power, self._clock) = callbacks
        self.enabled = enabled
        self._input = self._sources = self._power_output = None
        self._successor_power=None
        self._successor_stop=None

    def configure_native_stop_successor(self,callback):
        if not callable(callback) or self._successor_stop is not None:
            raise ValueError('Commanded-off input requires its distinct later stop receipt')
        self._successor_stop=callback

    def configure_native_power_successor(self,callback):
        if not callable(callback) or self._successor_power is not None:
            raise ValueError('Commanded-off successor requires one independent actual output owner')
        self._successor_power=callback

    @property
    def sequence_pending(self):
        return False

    def _ordinary(self, address, size):
        guard(type(address) is int and type(size) is int and size > 0 and any(
            begin <= address < address + size <= end for begin, end in
            ((0, 0x100000), (0x08000000, 0x08400000), (0x40000000, 0x4000A000))),
            'proof must be bounded ordinary memory')
        data = self._read(address, size)
        guard(isinstance(data, (bytes, bytearray, memoryview)) and len(data) == size,
              'native proof bytes are incomplete')
        return bytes(data)

    def _code_context(self, *, stopped_player=None):
        released = released_shutdown_player(self._stop()) if stopped_player is None else None
        if stopped_player is None:
            stopped_player = 0x12748
        for address, size in ((0x080D8E20, 0x104), (0x080D9650, 0x164)):
            offset = address - 0x08000000
            guard(self._ordinary(address, size) == self._image[offset:offset + size],
                  'native delayed-zero producer, consumer or shutdown callback changed')
        for destination, source, size in ((0x40003200, 0x0827F790, 0xE4),
                                          (0x40004A2C, 0x08280FBC, 0xC)):
            offset = source - 0x08000000
            guard(self._ordinary(destination, size) == self._image[offset:offset + size],
                  'copied native dispatcher or IRQ caller changed')
        guard(self._ordinary(0x96A38, 8) == bytes.fromhex('0000000000010000')
            and self._ordinary(0x712C6, 4) == bytes(4)
            and (self._ordinary(stopped_player, 2) == b'\x02\0' if released is None
                 else live_released_shutdown_player(self._ordinary, self._image, released))
            and self._ordinary(0x45B74, 8) == bytes.fromhex('0000000001000000')
            and self._ordinary(FRAME_SP + 0x18, 16) == struct.pack('<4I', 0x45BAC, 1, 0x580002A4, 0x080D9785),
            'native shutdown flags, stopped object, cleared screens or callback frame changed')

    def _metadata(self):
        sources = dict(zero=self._zero(), stop=self._stop(), off=self._off(),
            shutdown=self._shutdown(), program=self._program(), tone=self._tone(),
            analog=self._analog(), afe=self._afe(), operation=self._operation(), power=self._power())
        zero, stop, off, shutdown = (sources[key] for key in ('zero', 'stop', 'off', 'shutdown'))
        analog, afe, operation = (sources[key] for key in ('analog', 'afe', 'operation'))
        record = zero.get('captured_request')
        serial = stop.get('cycle_serial')
        guard(type(serial) is int and serial >= 4 and type(record) is dict
            and zero.get('mcu_shutdown_zero_requests') == 1 and zero.get('representative') == 0
            and zero.get('known_mask') == 0x1F and zero.get('unknown_mask') == 0xFFE0
            and record == analog.get('captured_shutdown_zero')
            and record.get('proof', {}).get('cycle_serial') == serial
            and record['proof'].get('stop_request_sha256') == digest(stop.get('request'))
            and record['proof'].get('stop_history_sha256') == digest(stop)
            and record['proof'].get('shutdown_history_sha256') == digest(shutdown),
            'current zero must retain this exact continuously observed shutdown request')
        guard(stop.get('native_state2_observed') is True and stop.get('issued_notifications') == 7
            and stop.get('completed_native_tick_events') == 7
            and (stop.get('invalidating_stop_write') is None or released_shutdown_player(stop) is not None)
            and stop.get('request', {}).get('frame_sp') == 0x27FEC
            and off.get('completed') is True and off.get('stop_request_sha256') == digest(stop['request'])
            and shutdown.get('low2_clear', {}).get('completed') is True
            and shutdown.get('cycle_serial') == serial
            and sources['program'].get('phase') == 'unissued'
            and sources['tone'].get('issued_test_inputs') == 0
            and sources['tone'].get('native_sleep_call') is None,
            'the actual stop, unknown-preserving cleanup or unused next start differs')
        guard(type(self._word()) is int and self._word() == 0
            and analog.get('authored_configuration_word') == 0
            and analog.get('partial_control_word') == dict(representative=0, known_mask=31, unknown_mask=0xFFE0)
            and afe.get('pending_engine_request') is True and afe.get('shared_operation_bus_word') == 1
            and type(operation) is dict and operation.get('cycle_serial') == serial
            and operation.get('operation', {}).get('completed') is True
            and operation['operation'].get('operation_partial_word') == dict(representative=1, known_mask=1, unknown_mask=0xFFFE),
            'MCU control authority or last completed native AAFEON producer changed')
        before = record['proof'].get('native_register_queue_after')
        guard(type(before) is list and len(before) == 10 and all(type(v) is int for v in before)
            and self._ordinary(0x45B7C, 40) == struct.pack('<10I', *before)
            and before[0] == before[1]
            and self._ordinary(0x45BAC, 16) == struct.pack('<4I', 0, 0,
                stop['am_cursor_before'] + 1, stop['am_cursor_before'] + 1),
            'native delayed zero queue or completed AM dequeue changed')
        return sources

    def read_override(self, address, width, *, pc, sp=None, r2=None):
        if not self.enabled or address != ADDRESS or self._input is not None:
            return None
        if self._zero().get('mcu_shutdown_zero_requests') != 1:
            return None  # Initial boot and previous partial consumers retain their own guards.
        guard(all(type(v) is int for v in (address, width, pc, sp))
            and (address, width, pc, sp) == (ADDRESS, 2, READ_PC, FRAME_SP),
            'only the exact native post-command halfword test is selected')
        self._code_context()
        sources = self._metadata()
        entry = tuple(self._regs(n) for n in range(16))
        expected = {0: 0x80000300, 1: 0x80500200, 2: 0, 3: FRAME_SP,
            4: 0x45B74, 5: 0x45B64, 6: 0, 7: 0, 8: 0x24, 9: 8,
            10: 0x400054B0, 11: 0x2948C, 12: 0x080D9651,
            13: FRAME_SP, 14: 0x080D9785, 15: READ_PC}
        if released_shutdown_player(sources['stop']) is not None:
            expected.update({8: 0x7B, 9: 0})
        guard(all(type(v) is int for v in entry) and all(entry[n] == value for n, value in expected.items())
            and (r2 is None or type(r2) is int and r2 == 0),
            'native delayed-shutdown consumer operands or exact frame differ')
        tick = self._clock()
        guard(type(tick) is int and tick >= sources['zero']['captured_request']['proof']['device_tick'],
              'input cannot predate its actual MCU zero output')
        self._sources = deepcopy(sources)
        self._input = dict(address=ADDRESS, width=2, value=0, pc=READ_PC,
            device_tick=tick, cycle_serial=sources['stop']['cycle_serial'],
            entry_registers=list(entry), source_history_sha256=digest(sources),
            zero_request_sha256=digest(sources['zero']['captured_request']))
        return 0  # Deliberate virtual input; upper11 physical readback stays unknown.

    def preflight_native_power_output(self, address, width, value, *, pc, sp=None):
        if self._input is None or self._power_output is not None:
            return False
        if address != POWER_ADDRESS:
            return False
        guard(all(type(v) is int for v in (address, width, value, pc, sp))
            and (address, width, value, pc, sp) == (POWER_ADDRESS, 2, POWER_VALUE, POWER_PC, FRAME_SP),
            'expected only the unchanged native halfword power-gate set')
        self._code_context()
        guard(self._metadata() == self._sources, 'request or power configuration changed after the virtual test')
        expected = list(self._input['entry_registers'])
        expected[1], expected[15] = POWER_VALUE, POWER_PC
        guard(tuple(self._regs(n) for n in range(16)) == tuple(expected),
              'native power-gate store did not follow the exact selected zero branch')
        return True

    def observe_native_power_output(self, address, width, value, *, pc, sp=None):
        if self._input is None or self._power_output is not None or address != POWER_ADDRESS:
            return
        # Called only after PowerGates accepted its documented native W1S.
        expected = deepcopy(self._sources['power'])
        expected['canonical_registers'][0x80000308] |= POWER_VALUE
        expected['con4_echo']['pending_con2_value'] = None
        expected['con4_clear_echo']['pending_set2_zero'] = False
        expected['con4_clear_echo']['pending_clr2_request'] = None
        guard((address, width, value, pc, sp) == (POWER_ADDRESS, 2, POWER_VALUE, POWER_PC, FRAME_SP)
            and self._power() == expected, 'native W1S publication differs from documented configuration retention')
        tick = self._clock()
        guard(type(tick) is int and tick >= self._input['device_tick'],
              'native power output cannot predate the selected input')
        self._power_output = dict(address=address, width=width, value=value, pc=pc,
            virtual_input_sha256=digest(self._input), before_power_sha256=digest(self._sources['power']),
            after_power_sha256=digest(expected), device_tick=tick)

    def snapshot(self):
        return dict(enabled=self.enabled, firmware_sha256=UNLOCKED_IMAGE_SHA256,
            policy='VIRTUAL INPUT: one commanded-off test0; no physical analog/DSP completion',
            issued_test_inputs=int(self._input is not None), input=deepcopy(self._input),
            captured_native_power_output=deepcopy(self._power_output),
            source_history_sha256=digest(self._sources) if self._sources is not None else None,
            retained_control_known_mask=0x1F, retained_control_unknown_mask=0xFFE0,
            physical_readback_irq_dsp_completion='UNKNOWN; no completion or IRQ supplied', sequence_pending=False)

    trace_snapshot = snapshot

    def validate_state(self):
        def check(condition, detail):
            if not condition:
                raise ValueError('Invalid OT208 virtual commanded-off input: ' + detail)
        check(type(self.enabled) is bool, 'policy must be boolean')
        if self._input is None:
            check(self._sources is None and self._power_output is None, 'unissued owner contains reply provenance')
            return
        check(self.enabled and type(self._sources) is dict and type(self._input) is dict
            and set(self._sources) == {'zero', 'stop', 'off', 'shutdown', 'program', 'tone',
                                     'analog', 'afe', 'operation', 'power'}
            and all(type(value) is dict for value in self._sources.values())
            and self._input.get('source_history_sha256') == digest(self._sources)
            and self._input.get('zero_request_sha256') == digest(self._sources['zero']['captured_request'])
            and self._input.get('cycle_serial') == self._sources['stop'].get('cycle_serial')
            and all(type(self._input.get(k)) is int and self._input[k] == v for k, v in
                dict(address=ADDRESS, width=2, value=0, pc=READ_PC).items())
            and type(self._input.get('entry_registers')) is list and len(self._input['entry_registers']) == 16
            and all(type(v) is int for v in self._input['entry_registers'])
            and type(self._input.get('device_tick')) is int
            and self._input['device_tick'] >= self._sources['zero']['captured_request']['proof']['device_tick'],
            'single input lost its exact retained zero/native consumer history')
        current_stop = deepcopy(self._stop())
        if self._successor_stop is not None:
            from .virtual_shutdown_wt_stop import retained_stop_view
            current_stop=retained_stop_view(current_stop,self._successor_stop())
        from .analog_shutdown_audio_ff import retained_zero_view
        try:
            analog,physical_word=retained_zero_view(self._analog(),self._word(),
                self._successor_power() if self._successor_power is not None else None)
        except Trap as error:raise ValueError(str(error))from error
        # A later real MED open retires the old WT token without rewriting its
        # seven spent events. Retain that append-only observation separately
        # from the immutable input-time source, rather than rebasing history.
        invalidation = current_stop.get('invalidating_stop_write')
        original_stop = self._sources['stop']
        original_invalidation = original_stop.get('invalidating_stop_write')
        if invalidation != original_invalidation:
            released = released_shutdown_player(original_stop)
            stop_byte = 0x12749 if released is None else released + 1
            check((original_invalidation is None or released is not None)
                and type(invalidation) is dict
                and invalidation == dict(address=stop_byte, width=1, value=0, pc=0x080E8F50)
                and all(type(value) is int for value in invalidation.values()),
                'later stop retirement is not the observed native MED open')
            current_stop['invalidating_stop_write'] = original_invalidation
        check(current_stop == self._sources['stop']
            and all(current() == self._sources[key] for key, current in
            (('zero', self._zero), ('off', self._off),
             ('shutdown', self._shutdown), ('analog', lambda:analog), ('operation', self._operation)))
            and self._program().get('phase') == 'unissued'
            and self._tone().get('issued_test_inputs') == 0
            and self._tone().get('native_sleep_call') is None,
            'retained virtual input borrowed another native request or revised earlier history')
        check(analog.get('captured_shutdown_zero') == self._sources['zero']['captured_request']
            and analog.get('partial_control_word') == dict(representative=0, known_mask=31, unknown_mask=0xFFE0)
            and self._word() == physical_word, 'virtual input changed physical control authority')
        if self._power_output is not None:
            expected_power = deepcopy(self._sources['power'])
            expected_power['canonical_registers'][0x80000308] |= POWER_VALUE
            expected_power['con4_echo']['pending_con2_value'] = None
            expected_power['con4_clear_echo']['pending_set2_zero'] = False
            expected_power['con4_clear_echo']['pending_clr2_request'] = None
            check(type(self._power_output) is dict and self._power_output.get('virtual_input_sha256') == digest(self._input)
                and self._power_output.get('before_power_sha256') == digest(self._sources['power'])
                and self._power_output.get('after_power_sha256') == digest(expected_power)
                and type(self._power_output.get('device_tick')) is int
                and self._power_output['device_tick'] >= self._input['device_tick']
                and all(type(self._power_output.get(k)) is int and self._power_output[k] == v for k, v in
                    dict(address=POWER_ADDRESS, width=2, value=POWER_VALUE, pc=POWER_PC).items()),
                'native W1S record is detached from the selected input')
